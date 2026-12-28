"""Something a team tells people that asks for no answer, such as the time of
tomorrow's net (Brad, 2026-12-28). A deployment is for when an answer matters.

- It goes to whoever a deployment could go to, worked out once when it is sent
  (callouts.resolve_audience), a section's county leaders included.
- The email carries the whole message. A text never goes out about one.
- The app shows it to them until show_until, or until they hide it. The sender
  is never told who read or hid one.
- It can't be edited, since the email has gone. A correction is another one.

A county's leader stops seeing a section's when the section may no longer name
them (teams/county_leaders.py). Email is sent as a deployment's is: a try is
committed before the first one leaves, so none goes twice (callout_emails.py).
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import Team, TeamAnnouncement, TeamAnnouncementRecipient, TeamHistory, TeamMemberProfile, TeamMembership, User
from app.teams import access as A, callouts as C, county_leaders
from app.teams.callout_emails import ACTOR, FRESH, in_own_session
from app.teams.constants import TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.locks import lock_team
from app.teams.people import account_label

MISSING = "Announcement not found."
A_DAY, A_PAGE, IN_THE_APP = 20, 50, 5


# ========== SENDING ==========

async def send(db, team, access, user, data):
    since = C.now() - timedelta(days=1)
    # From the history, so deleting one doesn't make room for another.
    if await db.scalar(select(func.count(TeamHistory.id)).where(
            TeamHistory.team_id == team.id, TeamHistory.action == "announcement.sent", TeamHistory.created_at >= since)) >= A_DAY:
        raise HTTPException(429, f"A team can send {A_DAY} announcements in 24 hours. Try again later.")
    units, people = await C.resolve_audience(db, access, data.audience)
    row = TeamAnnouncement(
        team_id=team.id, subject=data.subject, message=data.message, exercise=data.exercise,
        audience_kind=data.audience.kind, audience_units=units, sent_at=C.now(), sent_by_id=user.id,
        sent_by_label=account_label(user), show_until=C.now() + timedelta(days=data.show_days))
    db.add(row)
    await db.flush()
    db.add_all([TeamAnnouncementRecipient(announcement_id=row.id, membership_id=person.member.id) for person in people])
    record_team_history(db, team.id, "announcement.sent", user, details={
        "name": row.subject, "exercise": row.exercise, "people": len(people)})
    return row


async def delete(db, team, access, user, announcement_id):
    row = await db.get(TeamAnnouncement, announcement_id)
    if row is None or row.team_id != team.id:
        raise HTTPException(404, MISSING)
    if not A.may_delete_announcement(access, row):
        raise HTTPException(403, "Only whoever sent it or a team administrator can delete an announcement.")
    for recipient in await db.scalars(select(TeamAnnouncementRecipient).where(
            TeamAnnouncementRecipient.announcement_id == row.id)):  # SQLite's foreign keys are off here
        await db.delete(recipient)
    await db.delete(row)
    record_team_history(db, team.id, "announcement.deleted", user, details={"name": row.subject})


# ========== READING ==========

def _theirs():
    """An announcement, the person's row on it and the record it named."""
    return (select(TeamAnnouncement, TeamAnnouncementRecipient, TeamMembership, Team.name)
            .join(TeamAnnouncementRecipient, TeamAnnouncementRecipient.announcement_id == TeamAnnouncement.id)
            .join(TeamMembership, TeamMembership.id == TeamAnnouncementRecipient.membership_id)
            .join(Team, Team.id == TeamAnnouncement.team_id)
            .where(TeamMembership.stage.in_(TEAMMATE_STAGES)).order_by(TeamAnnouncement.id.desc()))


async def _still_theirs(db, rows):
    """Without a section's to a county's leader it may no longer name."""
    named, others = {}, {}
    for row, _, member, _ in rows:
        if member.team_id != row.team_id:
            others.setdefault(row.team_id, set()).add(member.id)
    for section_id, ids in others.items():
        named[section_id] = await county_leaders.load_people(db, section_id, ids)
    return [found for found in rows
            if found[2].team_id == found[0].team_id or named[found[0].team_id][found[2].id].on_team]


def _item(row, team_name, **extra):
    return dict(id=row.id, team=dict(id=row.team_id, name=team_name), subject=row.subject, message=row.message,
                exercise=row.exercise, sent_at=row.sent_at, sent_by=row.sent_by_label, show_until=row.show_until, **extra)


async def in_the_app(db, user):
    """What to show this person now, on any page and for any team."""
    # County leaders the section may no longer name are taken out below, so read a few more than are shown.
    rows = (await db.execute(_theirs().where(
        TeamMembership.user_id == user.id, TeamAnnouncementRecipient.hidden_at.is_(None),
        TeamAnnouncement.show_until > C.now(), Team.archived_at.is_(None)).limit(IN_THE_APP * 4))).all()
    return [_item(row, name) for row, _, _, name in (await _still_theirs(db, rows))[:IN_THE_APP]]


async def hide(db, user, team_id, announcement_id):
    rows = (await db.scalars(
        select(TeamAnnouncementRecipient).join(TeamMembership, TeamMembership.id == TeamAnnouncementRecipient.membership_id)
        .join(TeamAnnouncement, TeamAnnouncement.id == TeamAnnouncementRecipient.announcement_id)
        .where(TeamAnnouncement.id == announcement_id, TeamAnnouncement.team_id == team_id,
               TeamMembership.user_id == user.id))).all()
    if not rows:
        raise HTTPException(404, MISSING)
    for row in rows:
        row.hidden_at = row.hidden_at or C.now()


async def page(db, access, before):
    """Staff: all of the team's, with whom each went to. Everyone: the ones
    sent to them, a section's included when they lead this team."""
    staff = A.may_read_every_callout(access)
    earlier = [TeamAnnouncement.id < before] if before is not None else []
    rows = (await db.execute(_theirs().where(
        TeamMembership.id == access.membership_id, *earlier).limit(A_PAGE + 1))).all()
    found = {row.id: (row, name) for row, _, _, name in await _still_theirs(db, rows)}
    ends = [rows[A_PAGE - 1][0].id] if len(rows) > A_PAGE else []
    if staff:
        name = await db.scalar(select(Team.name).where(Team.id == access.team_id))
        all_of_them = (await db.scalars(select(TeamAnnouncement).where(
            TeamAnnouncement.team_id == access.team_id, *earlier).order_by(TeamAnnouncement.id.desc()).limit(A_PAGE + 1))).all()
        found |= {row.id: (row, name) for row in all_of_them}
        ends += [all_of_them[A_PAGE - 1].id] if len(all_of_them) > A_PAGE else []
    # Two lists, each cut at a page: go no further back than the nearer cut.
    last = max(ends) if ends else None
    shown = [found[i] for i in sorted(found, reverse=True) if last is None or i >= last]
    about = await _whom(db, access, [row for row, _ in shown if staff and row.team_id == access.team_id])
    return dict(
        announcements=[_item(row, name, audience=about.get(row.id),
                             may_delete=row.team_id == access.team_id and A.may_delete_announcement(access, row))
                       for row, name in shown],
        before=last, may_send=A.may_open_callouts(access), timezone=access.team_timezone)


async def _whom(db, access, rows):
    """{announcement id: whom it went to}. Why somebody wasn't emailed is not
    said: it may be their own choice."""
    sent = {}
    for recipient in await db.scalars(select(TeamAnnouncementRecipient).where(
            TeamAnnouncementRecipient.announcement_id.in_([row.id for row in rows]))):
        sent.setdefault(recipient.announcement_id, []).append(recipient)
    people = await C.load_people(db, access, {r.membership_id for held in sent.values() for r in held}) if sent else {}
    found = {}
    for row in rows:
        held = sorted(sent.get(row.id, []), key=lambda r: people[r.membership_id].order)
        waiting = [r for r in held if r.email_tried_at is None and C.now() - row.sent_at < FRESH]
        found[row.id] = dict(
            kind=row.audience_kind, groups=[unit["name"] for unit in row.audience_units], people=len(held),
            emailed=sum(r.emailed_at is not None for r in held), sending=len(waiting),
            not_emailed=[people[r.membership_id].identity for r in held if r.emailed_at is None and r not in waiting])
    return found


async def own_download(db, membership_id):
    """What the member was sent, for "Download my record"."""
    return [dict(team=name, subject=row.subject, message=row.message, exercise=row.exercise, sent_at=row.sent_at)
            for row, _, _, name in await db.execute(_theirs().where(TeamMembership.id == membership_id))]


# ========== EMAIL ==========

@dataclass(frozen=True)
class AnnouncementEmail:
    team: str
    subject: str
    message: str
    exercise: bool
    sent_by: str


async def _claim(db, row, now):
    """Mark everyone as tried. Returns [(recipient id, address, token, the team whose page they open)]."""
    from app.teams.review import reminder_address
    held = (await db.execute(
        select(TeamAnnouncementRecipient, TeamMembership, User, TeamMemberProfile)
        .join(TeamMembership, TeamMembership.id == TeamAnnouncementRecipient.membership_id)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamAnnouncementRecipient.announcement_id == row.id, TeamAnnouncementRecipient.email_tried_at.is_(None))
        .order_by(TeamAnnouncementRecipient.id))).all()
    leaders = await county_leaders.load_people(db, row.team_id, {m.id for _, m, _, _ in held if m.team_id != row.team_id})
    found, addresses = [], set()
    for recipient, member, user, profile in held:
        recipient.email_tried_at = now
        on_team = leaders[member.id].on_team if member.id in leaders else member.stage in TEAMMATE_STAGES
        # A record with no account has no switch to turn these off with, so it gets none.
        if not on_team or user is None or not user.notify_team_announcements:
            continue
        address, token = await reminder_address(db, member, user, profile)
        if address and address.strip().lower() not in addresses:
            addresses.add(address.strip().lower())
            found.append((recipient.id, address, token, member.team_id))
    return found


async def send_emails(db, announcement_id, now=None):
    """Email what is due about one. Returns how many went out."""
    from app.config import settings
    from app.email.team_announcement import send_announcement

    if not settings.email_enabled:
        return 0
    now = now or datetime.now(timezone.utc)
    team_id = await db.scalar(select(TeamAnnouncement.team_id).where(TeamAnnouncement.id == announcement_id))
    team = await lock_team(db, team_id) if team_id is not None else None
    row = await db.get(TeamAnnouncement, announcement_id, populate_existing=True) if team is not None else None
    if row is None or team.archived_at is not None or now - row.sent_at > FRESH:
        await db.rollback()
        return 0
    letter = AnnouncementEmail(team.name, row.subject, row.message, row.exercise, row.sent_by_label)
    people = await _claim(db, row, now)
    await db.commit()
    sent = [recipient_id for recipient_id, address, token, page_of in people
            if await send_announcement(address, letter, page_of, token)]
    if sent:
        await lock_team(db, team_id)
        for recipient in await db.scalars(select(TeamAnnouncementRecipient).where(TeamAnnouncementRecipient.id.in_(sent))):
            recipient.emailed_at = datetime.now(timezone.utc)
        record_team_history(db, team_id, "announcement.emailed", None, actor_label=ACTOR, details={
            "name": letter.subject, "exercise": letter.exercise, "people": len(sent)})
        await db.commit()
    return len(sent)


def schedule_emails(background, db, announcement_id):
    background.add_task(in_own_session, db.bind, send_emails, announcement_id, "announcement")


async def send_waiting(db, now=None):
    """The five-minute job: what a restart left unsent."""
    from app.config import settings
    if not settings.email_enabled:
        return 0
    now = now or datetime.now(timezone.utc)
    ids = (await db.scalars(
        select(TeamAnnouncement.id).distinct()
        .join(TeamAnnouncementRecipient, TeamAnnouncementRecipient.announcement_id == TeamAnnouncement.id)
        .where(TeamAnnouncementRecipient.email_tried_at.is_(None), TeamAnnouncement.sent_at >= now - FRESH))).all()
    await db.rollback()
    return sum([await send_emails(db, announcement_id, now) for announcement_id in ids])
