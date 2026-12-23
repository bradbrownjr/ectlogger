"""When each person on an open tag board was last heard from, who is overdue,
and who has not answered a roll call (TEAM-ACTIVATION-CALLOUTS.md 5.19).

Read-only. The keeper goes looking for whoever this calls overdue, so the one
failure it must never have is a false "heard from". Anything that can't be
tied to the person is left out, even when that shows someone as overdue who
is fine.

A check-in's user_id is NOT proof of who made it: routers/check_ins.py looks
it up from the callsign, and any signed-in user may type any callsign. The
row's checked_in_by_id is the account that pressed the button. So a check-in
counts only when:

- the person's own account entered it for itself, or
- an account holding an active NCS or Logger role on that net entered it, the
  role was given before the row's time, and the callsign is the person's
  primary one.

NetRole keeps no history of stepping down and back up. A role that is not
active now is therefore not trusted for rows made while it was: those rows
stop counting. Relay operators, and net managers who hold no net role, are
left out for the same reason: nothing on the row says they were net control.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select

from app.models import (
    ChatMessage, CheckIn, NetRole, TeamMemberProfile, TeamMembership, TeamMemberTagEvent, User,
)

ARRIVALS = ("en_route", "in")
# Corrections (edited, expected_out_changed, expected_in_changed, voided)
# change the record, often with nobody on the other end, and
# roll_call_unanswered is the opposite of contact. None of them says the person
# was heard from.
CONTACT_KINDS = (*ARRIVALS, "moved", "heard")
# Anyone in the room can tap anyone's name on a sign-in tablet, so a tap there
# starts a visit and is never proof that the person was heard from.
NOT_CONTACT_CHANNEL = "tablet"


@dataclass(frozen=True)
class Contact:
    at: datetime
    # A tag channel, net_check_in, net_recheck or net_chat. None: not recorded.
    source: str | None


@dataclass(frozen=True)
class Status:
    heard: Contact | None = None
    not_heard: bool = False
    unanswered: bool = False


# Someone who has left, was voided, or is on a closed board.
NO_STATUS = Status()


def _utc(value):
    # Net tables return naive UTC from SQLite.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def is_open(visit):
    return visit.voided_at is None and visit.state in ARRIVALS


def _callsign(value):
    return (value or "").strip().upper() or None


def check_in_counts(row, user_id, callsign, control):
    """Whether this check-in row is contact with the person. control maps each
    current NCS or Logger's user id to when they were given the role."""
    if row.user_id != user_id:
        # Someone else's account, or an account where the roster has none.
        return False
    if user_id is not None and row.checked_in_by_id == user_id:
        return True
    given = control.get(row.checked_in_by_id)
    return (callsign is not None and _callsign(row.callsign) == callsign
            and given is not None and _utc(given) <= _utc(row.checked_in_at))


# ========== THE LINKED NET ==========

async def _net_contacts(db, board, visits, instant):
    """{tag id: newest Contact} on the board's own net since each tag began.
    A fixed number of queries for the whole board."""
    people = (await db.execute(
        select(TeamMembership.id, TeamMembership.user_id, User.callsign, TeamMemberProfile.callsign)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.id.in_([visit.membership_id for visit in visits])))).all()
    identities = {mid: (user_id, _callsign(account if user_id is not None else roster))
                  for mid, user_id, account, roster in people}
    users = {user_id for user_id, _ in identities.values() if user_id is not None}
    wanted = {callsign for user_id, callsign in identities.values() if user_id is None and callsign}
    # Two current roster records sharing a callsign (a family, a club call)
    # can't be told apart, whether or not both are on this board.
    roster = func.upper(func.trim(TeamMemberProfile.callsign))
    callsigns = set((await db.scalars(
        select(roster).join(TeamMembership, TeamMembership.id == TeamMemberProfile.membership_id).where(
            TeamMembership.team_id == board.team_id, TeamMembership.user_id.is_(None),
            TeamMembership.stage != "historical", roster.in_(wanted),
        ).group_by(roster).having(func.count() == 1))).all())

    control = dict((await db.execute(
        select(NetRole.user_id, func.min(NetRole.assigned_at)).where(
            NetRole.net_id == board.net_id, NetRole.role.in_(("NCS", "LOGGER")),
            NetRole.is_active.is_(True), NetRole.assigned_at.is_not(None),
        ).group_by(NetRole.user_id))).all())
    # A row whose time nobody recorded is stamped with the net's close.
    rows = (await db.execute(
        select(CheckIn.user_id, CheckIn.callsign, CheckIn.checked_in_by_id, CheckIn.checked_in_at, CheckIn.is_recheck)
        .where(CheckIn.net_id == board.net_id, CheckIn.time_not_recorded.is_(False), CheckIn.checked_in_at.is_not(None),
               or_(CheckIn.user_id.in_(users),
                   and_(CheckIn.user_id.is_(None), func.upper(func.trim(CheckIn.callsign)).in_(callsigns)))))).all()
    by_account, by_callsign = defaultdict(list), defaultdict(list)
    for row in rows:
        if row.user_id is not None:
            by_account[row.user_id].append(row)
        else:
            by_callsign[_callsign(row.callsign)].append(row)
    # A chat message needs a sign-in, so its user_id is the author.
    chats = dict((await db.execute(
        select(ChatMessage.user_id, func.max(ChatMessage.created_at)).where(
            ChatMessage.net_id == board.net_id, ChatMessage.user_id.in_(users), ChatMessage.is_system.is_not(True),
        ).group_by(ChatMessage.user_id))).all())

    contacts = {}
    for visit in visits:
        user_id, callsign = identities.get(visit.membership_id, (None, None))
        candidates = by_account[user_id] if user_id is not None else by_callsign[callsign]
        found = [Contact(_utc(row.checked_in_at), "net_recheck" if row.is_recheck else "net_check_in")
                 for row in candidates if check_in_counts(row, user_id, callsign, control)]
        if user_id is not None and chats.get(user_id) is not None:
            found.append(Contact(_utc(chats[user_id]), "net_chat"))
        # An imported log may carry a time that has not come yet.
        began = visit.en_route_at or visit.in_at
        found = [contact for contact in found if (began is None or contact.at > began) and contact.at <= instant]
        if found:
            contacts[visit.id] = max(found, key=lambda contact: contact.at)
    return contacts


# ========== THE BOARD ==========

def _tag_contacts(visit, events):
    """The person's own contact events. A corrected arrival time replaces the
    one first recorded. The visits are read before the events, so an arrival
    saved in between is not on the visit yet: its event's own time stands."""
    return [Contact((getattr(visit, event.kind + "_at") if event.kind in ARRIVALS else None) or event.at, event.channel)
            for event in events if event.kind in CONTACT_KINDS and event.channel != NOT_CONTACT_CHANNEL]


async def load_status(db, board, visits, instant):
    """{tag id: Status} for the open tags among these visits. Empty once the
    board is closed: its timer and roll call end with it."""
    visits = [visit for visit in visits if is_open(visit)]
    if board.closed_at is not None or not visits:
        return {}
    # Named columns only, so no note is decrypted.
    event = TeamMemberTagEvent
    by_tag = defaultdict(list)
    for row in await db.execute(
            select(event.member_tag_id, event.kind, event.at, event.recorded_at, event.channel)
            .where(event.member_tag_id.in_([visit.id for visit in visits])).order_by(event.id)):
        by_tag[row.member_tag_id].append(row)
    net = await _net_contacts(db, board, visits, instant) if board.net_id is not None else {}

    result = {}
    called = board.roll_call_started_at
    for visit in visits:
        events = by_tag[visit.id]
        contacts = _tag_contacts(visit, events) or [Contact(visit.in_at or visit.en_route_at, None)]
        if visit.id in net:
            contacts.append(net[visit.id])
        heard = max(contacts, key=lambda contact: contact.at)
        not_heard = (board.check_minutes > 0 and visit.state == "in"
                     and instant - heard.at > timedelta(minutes=board.check_minutes))
        # A roll call covers whoever was on the board when it started. Three
        # things answer it: "I'm OK", a Heard entry and the linked net.
        unanswered = (
            called is not None and (not events or events[0].recorded_at <= called)
            and not any(item.kind == "heard" and item.at >= called for item in events)
            and not (visit.id in net and net[visit.id].at >= called))
        result[visit.id] = Status(heard, not_heard, unanswered)
    return result
