"""Emails about a deployment (Brad, 2026-12-24): when it opens, when a change
asks people to answer again, and when it closes.

An email is one more way to be told. It is never recorded as reaching someone
or as an answer, and nobody leaves the call list because of it.

Sent to people on the version in force who are on the team, have a linked
account that takes email, and haven't turned these off
(User.notify_team_deployments). A record with no account gets a call instead:
it has no switch to turn them off with.

Each person's row says when an email was tried and when one went out. A try is
committed before the first email leaves, so the request and the five-minute
job never send the same one twice. One that fails leaves emailed_at as it was.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Team, TeamCallout, TeamCalloutRecipient, TeamCalloutRevision, TeamMemberProfile, TeamMembership, User,
)
from app.teams import county_leaders
from app.teams.constants import TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.locks import lock_team

ACTOR = "ECTLogger"
# One that never went out, after a restart or an outage, is not sent hours late.
FRESH = timedelta(minutes=30)


@dataclass(frozen=True)
class CalloutNotice:
    """What one email says. what: opened, changed or closed. Never the
    instructions, which stay on the page behind sign-in."""
    what: str
    team_id: int
    team: str
    callout_id: int
    title: str
    stage: str
    exercise: bool
    answer_by: datetime | None
    zone: str


def carry(callout, recipients, stage, asks_again):
    """For a new version's people: who has been emailed about what it says
    already. A version that asks again starts over. Closing is emailed to those
    who were told it was open."""
    before = {row.membership_id: row for row in callout.audience}
    for person in recipients:
        old = before.get(person["membership_id"])
        if old is None or (asks_again and stage != "closed"):
            continue
        person["emailed_at"] = old.emailed_at
        if stage != "closed" or old.emailed_at is None:
            person["email_tried_at"] = old.email_tried_at or datetime.now(timezone.utc)
    return recipients


async def _claim(db, team, callout_id, now):
    """Mark what is due as tried. Returns (revision, [(recipient id, address, token, what)])."""
    from app.teams.review import reminder_address
    revision = await db.scalar(select(TeamCalloutRevision).where(TeamCalloutRevision.callout_id == callout_id)
                               .order_by(TeamCalloutRevision.number.desc()).limit(1))
    rows = (await db.execute(
        select(TeamCalloutRecipient, TeamMembership, User, TeamMemberProfile)
        .join(TeamMembership, TeamMembership.id == TeamCalloutRecipient.membership_id)
        .join(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamCalloutRecipient.revision_id == revision.id, TeamCalloutRecipient.email_tried_at.is_(None),
               TeamMembership.stage.in_(TEAMMATE_STAGES), User.notify_team_deployments.is_(True))
        .order_by(TeamCalloutRecipient.id))).all()
    told = set((await db.scalars(
        select(TeamCalloutRecipient.membership_id).join(
            TeamCalloutRevision, TeamCalloutRevision.id == TeamCalloutRecipient.revision_id)
        .where(TeamCalloutRevision.callout_id == callout_id, TeamCalloutRecipient.emailed_at.is_not(None)))).all())
    # A county's leader is emailed only while the section may still name them.
    leaders = await county_leaders.load_people(db, team.id, {m.id for _, m, _, _ in rows if m.team_id != team.id})
    found, addresses = [], set()
    for recipient, membership, user, profile in rows:
        if membership.id in leaders and not leaders[membership.id].on_team:
            continue
        since = max(revision.created_at, recipient.added_at or revision.created_at)
        if now - since > FRESH or (revision.stage == "closed" and membership.id not in told):
            continue
        recipient.email_tried_at = now
        address, token = await reminder_address(db, membership, user, profile)
        # Two records sharing an address get one email, counted on the first.
        if address and address.strip().lower() not in addresses:
            addresses.add(address.strip().lower())
            what = "closed" if revision.stage == "closed" else "changed" if membership.id in told else "opened"
            found.append((recipient.id, address, token, what))
    return revision, found


async def send_callout_emails(db, callout_id, now=None):
    """Send what is due about one deployment. Returns how many went out."""
    from app.config import settings
    from app.email.team_callout import send_callout_notice
    from app.teams.planned_emails import team_zone

    if not settings.email_enabled:
        return 0
    now = now or datetime.now(timezone.utc)
    team_id = await db.scalar(select(TeamCallout.team_id).where(TeamCallout.id == callout_id))
    team = await lock_team(db, team_id) if team_id is not None else None
    if team is None or team.archived_at is not None:
        await db.rollback()
        return 0
    revision, people = await _claim(db, team, callout_id, now)
    exercise = await db.scalar(select(TeamCallout.exercise).where(TeamCallout.id == callout_id))
    base = dict(team_id=team.id, team=team.name, callout_id=callout_id, title=revision.title, stage=revision.stage,
                exercise=exercise, answer_by=revision.answer_by, zone=await team_zone(db, team.id))
    number = revision.number
    await db.commit()
    sent = []
    for recipient_id, address, token, what in people:
        if await send_callout_notice(address, CalloutNotice(what=what, **base), token):
            sent.append(recipient_id)
    if sent:
        team = await lock_team(db, team_id)
        for row in await db.scalars(select(TeamCalloutRecipient).where(TeamCalloutRecipient.id.in_(sent))):
            row.emailed_at = datetime.now(timezone.utc)
        record_team_history(db, team_id, "callout.emailed", None, actor_label=ACTOR, details={
            "callout_id": callout_id, "name": base["title"], "number": number, "exercise": exercise, "people": len(sent)})
        await db.commit()
    return len(sent)


async def in_own_session(bind, send, row_id, what):
    from app.logger import logger
    try:
        async with AsyncSession(bind, expire_on_commit=False) as db:
            await send(db, row_id)
    except Exception as exc:
        logger.error("TEAMS", f"Emails about {what} {row_id} failed ({type(exc).__name__})")


async def _send_later(bind, callout_id):
    await in_own_session(bind, send_callout_emails, callout_id, "deployment")


def schedule_callout_emails(background_tasks: BackgroundTasks, db, callout_id):
    """Send once the response has gone out, in a session of its own, as
    services/net_closure.py::schedule_net_log does."""
    background_tasks.add_task(_send_later, db.bind, callout_id)


async def send_waiting(db, now=None):
    """The five-minute job: what a restart left unsent."""
    from app.config import settings
    if not settings.email_enabled:
        return 0
    now = now or datetime.now(timezone.utc)
    # An untried row on a new version, or for somebody added in the last while.
    ids = (await db.scalars(
        select(TeamCalloutRevision.callout_id).distinct()
        .join(TeamCalloutRecipient, TeamCalloutRecipient.revision_id == TeamCalloutRevision.id)
        .join(TeamCallout, TeamCallout.id == TeamCalloutRevision.callout_id)
        .join(Team, Team.id == TeamCallout.team_id)
        .where(Team.archived_at.is_(None), TeamCalloutRecipient.email_tried_at.is_(None),
               (TeamCalloutRevision.created_at >= now - FRESH) | (TeamCalloutRecipient.added_at >= now - FRESH)))).all()
    await db.rollback()
    return sum([await send_callout_emails(db, callout_id, now) for callout_id in ids])
