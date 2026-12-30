"""Asking members to check their team record, one or many at once (Brad, 2026-12-30).

A member with no account gets an invite to create one and link it to their
record. A member with an account gets an email asking them to check their
status, availability and equipment. Both open the record, where Confirm record
answers the request; staff confirming it for them answers it too.

Only trainee, active and reserve members are asked: nobody else can open their
own record. Each skipped member has a reason, so a lead knows whom to call.

An ask is committed before its email leaves, and update_ask_emailed_at is
written when the mail server takes it. One that failed, or that a restart
lost, therefore reads as not sent and can be asked again at once.
"""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import secrets

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EmailBlock, TeamInvite, TeamMemberInvite, TeamMemberProfile, TeamMembership
from app.teams import access as A
from app.teams.constants import TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.invites import invite_status, record_invite_history, token_hash
from app.teams.people import display_name
from app.teams.review import reminder_address
from app.utils import normalize_email

# Emails to addresses on the sender's own rosters, all teams together, in 24 hours.
ASKS_PER_DAY = 250
ASK_AGAIN = timedelta(hours=24)
# Long enough for a full day's emails to leave one at a time.
SENDING = timedelta(hours=1)
INVITE_LIFE = timedelta(days=14)


def _aware(value):
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value


def ask_status(member, at=None) -> str | None:
    """Where the latest ask stands: "waiting" (emailed, record not confirmed
    since), "sending", "not_sent", or None when there is nothing to answer."""
    asked, confirmed = _aware(member.update_asked_at), _aware(member.last_confirmed_at)
    if asked is None or (confirmed is not None and confirmed >= asked):
        return None
    if member.update_ask_emailed_at is not None:
        return "waiting"
    return "sending" if (at or datetime.now(timezone.utc)) - asked < SENDING else "not_sent"


def asked_recently(member, at) -> bool:
    """Asked within a day, by an email that went out or is on its way."""
    asked = _aware(member.update_asked_at)
    if asked is None:
        return False
    return at - asked < (ASK_AGAIN if member.update_ask_emailed_at is not None else SENDING)


# ========== WHO GETS WHAT ==========

@dataclass
class Ask:
    member: TeamMembership
    kind: str | None = None      # "invite", "ask", or None when skipped
    reason: str | None = None    # why it was skipped
    address: str | None = None
    unsubscribe: str | None = None
    name: str | None = None      # first name, for the greeting


def first_name(member, user, profile) -> str:
    if user is None and profile is not None and profile.first_name:
        return profile.first_name.strip()
    parts = (display_name(member, user, profile) or "").split()
    return parts[0] if parts else ""


async def asked_today(db, sender, at) -> int:
    """How many roster emails this account has started in 24 hours, on every team."""
    since = at - timedelta(days=1)
    invites = await db.scalar(select(func.count(TeamMemberInvite.id)).where(
        TeamMemberInvite.sent_by_id == sender.id, TeamMemberInvite.from_record.is_(True),
        TeamMemberInvite.sent_at >= since))
    asks = await db.scalar(select(func.count(TeamMembership.id)).where(
        TeamMembership.update_asked_by_id == sender.id, TeamMembership.update_asked_at >= since,
        TeamMembership.user_id.is_not(None)))
    return invites + asks


async def _mailboxes_today(db, at) -> Counter:
    """Invites each mailbox got in 24 hours, from everyone, schedules included."""
    from app.services.callsign_people import mailbox
    since = at - timedelta(days=1)
    found = Counter()
    for model in (TeamInvite, TeamMemberInvite):
        found.update(mailbox(email) for email in await db.scalars(select(model.email).where(model.sent_at >= since)))
    return found


async def plan(db, access, targets, ids, sender, at) -> list[Ask]:
    """One Ask per id, in roster order. targets: members.py::load_team_targets.
    The caller has checked that the viewer may manage every id."""
    from app.services.callsign_people import INVITES_PER_ADDRESS_PER_DAY, mailbox
    blocked = set(await db.scalars(select(EmailBlock.email)))
    mailboxes = await _mailboxes_today(db, at)
    left = ASKS_PER_DAY - await asked_today(db, sender, at)
    found = []
    for mid in sorted(ids):
        member, user, profile, _, _, _, invite = targets[mid]
        row = Ask(member, name=first_name(member, user, profile))
        found.append(row)
        if member.user_id is not None and member.user_id == sender.id:
            row.reason = "self"
        elif member.stage not in TEAMMATE_STAGES:
            row.reason = "stage"
        elif invite is not None and invite_status(invite) == "held":
            row.reason = "held"
        elif asked_recently(member, at):
            row.reason = "recent"
        elif user is not None and (not user.is_active or user.email_notifications is False):
            row.reason = "email_off"
        if row.reason:
            continue
        if user is not None:
            address, row.unsubscribe = await reminder_address(db, member, user, profile)
        else:
            address = profile.email if profile is not None else None
        if not address:
            row.reason = "no_email"
        elif normalize_email(address) in blocked:
            row.reason = "blocked"
        elif user is None and mailboxes[mailbox(address)] >= INVITES_PER_ADDRESS_PER_DAY:
            row.reason = "address_limit"
        elif left <= 0:
            row.reason = "daily_limit"
        if row.reason:
            continue
        left -= 1
        row.kind, row.address = ("ask" if user is not None else "invite"), normalize_email(address)
        if user is None:
            mailboxes[mailbox(address)] += 1
    return found


# ========== RECORDING IT ==========

async def mint_invite(db, member, email, sender, at, *, from_record):
    """A new invite for a record, ending any that is still open. Returns
    (invite, token); only the token's hash is stored."""
    for previous in await db.scalars(select(TeamMemberInvite).where(
            TeamMemberInvite.membership_id == member.id, TeamMemberInvite.used_at.is_(None),
            TeamMemberInvite.revoked_at.is_(None), TeamMemberInvite.expires_at > at)):
        previous.revoked_at = at
        record_invite_history(db, member, previous, "invite.revoked", sender, reason="replaced")
    token = secrets.token_urlsafe(32)
    invite = TeamMemberInvite(membership_id=member.id, email=email, token_hash=token_hash(token), sent_at=at,
                              expires_at=at + INVITE_LIFE, sent_by_id=sender.id, from_record=from_record)
    db.add(invite)
    await db.flush()
    # The address lives on the invite row; history never holds a contact value (8).
    record_invite_history(db, member, invite, "invite.sent", sender)
    return invite, token


def mark_asked(member, sender, at):
    member.update_asked_at, member.update_asked_by_id, member.update_ask_emailed_at = at, sender.id, None


async def reply_address(db, access, sender) -> str:
    """Where a member's reply goes: the address the team holds for the
    sender, else the one they sign in with."""
    profile = await db.scalar(select(TeamMemberProfile).where(
        TeamMemberProfile.membership_id == access.membership_id)) if access.membership_id is not None else None
    return profile.email if profile is not None and profile.email_mode == "own" and profile.email else sender.email


def sender_name(sender) -> str:
    """The person's name with their callsign, which members know them by."""
    name = " ".join((sender.name or "").split())
    if name and sender.callsign and sender.callsign.upper() not in name.upper():
        return f"{name} ({sender.callsign})"
    return name or sender.callsign or "A team lead"


@dataclass(frozen=True)
class Outgoing:
    membership_id: int
    asked_at: datetime | None    # None: an invite to someone who can't open their record yet
    address: str
    name: str
    token: str | None = None     # an invite's link
    expires_at: datetime | None = None
    unsubscribe: str | None = None


async def record_asks(db, asks, sender, at) -> list[Outgoing]:
    out = []
    for row in asks:
        if row.kind is None:
            continue
        mark_asked(row.member, sender, at)
        token = expires = None
        if row.kind == "invite":
            invite, token = await mint_invite(db, row.member, row.address, sender, at, from_record=True)
            expires = invite.expires_at
        else:
            record_team_history(db, row.member.team_id, "membership.update_asked", sender, row.member)
        out.append(Outgoing(row.member.id, at, row.address, row.name, token, expires, row.unsubscribe))
    return out


# ========== SENDING ==========

async def send_asks(bind, team_id, team_name, sender, reply_to, outgoing):
    """After the response, one at a time, in a session of its own. A failure
    is logged and leaves that member's ask as not sent."""
    from app.email.team_member_invites import send_member_invite, send_update_request
    from app.logger import logger
    for mail in outgoing:
        try:
            if mail.token:
                sent = await send_member_invite(mail.address, team_name, sender, mail.token, mail.expires_at,
                                                name=mail.name, reply_to=reply_to, teammate=mail.asked_at is not None)
            else:
                sent = await send_update_request(mail.address, team_id, team_name, sender, mail.membership_id,
                                                 name=mail.name, reply_to=reply_to, unsubscribe_token=mail.unsubscribe)
            if sent and mail.asked_at is not None:
                async with AsyncSession(bind) as db:
                    # Only this ask: a later one has its own email.
                    await db.execute(update(TeamMembership).where(
                        TeamMembership.id == mail.membership_id, TeamMembership.update_asked_at == mail.asked_at,
                    ).values(update_ask_emailed_at=datetime.now(timezone.utc)))
                    await db.commit()
        except Exception as exc:
            logger.error("EMAIL", f"Team {team_id}: email to member {mail.membership_id} failed ({type(exc).__name__})")
