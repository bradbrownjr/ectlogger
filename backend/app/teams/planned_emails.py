"""Emails about a team's planned activities (roadmap M1A-13; Brad, 2026-12-23):
one up to a week ahead when whoever planned it asks who's coming, one the day
before, and one when a date people knew about is moved, cancelled or put back.

Sent to teammates with a linked account that takes email and hasn't turned
these off (User.notify_team_activities, or the link in the email). A record
with no account gets none: it has no switch to turn them off with.

planned.py writes down what changed. This sends it once the plan has been left
alone for SETTLE, so several edits make one email. Each plan is its own
transaction under the team lock, recorded before anything is sent, as in
teams/review.py: a crash never sends one twice.
"""
import asyncio
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select

from app.models import (
    Team, TeamActivitySeries, TeamLocation, TeamMemberProfile, TeamMembership, TeamPlannedActivity,
    TeamPlannedAnswer, TeamPolicySetting, User,
)
from app.teams import planned
from app.teams.constants import TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.locks import lock_team
from app.teams.planned_answers import not_coming
from app.teams.policy import REGISTER

ACTOR = "ECTLogger"
AHEAD = timedelta(hours=24)
# How far ahead the team is asked who's coming, when whoever planned it chose to ask.
ASK_AHEAD = timedelta(days=7)
SETTLE = timedelta(minutes=10)
# This close to the start, a change goes out at once.
URGENT = timedelta(hours=2)


@dataclass(frozen=True)
class PlannedNotice:
    """What one email says. what: asked, reminder, moved, place, cancelled or restored."""
    what: str
    team_id: int
    team: str
    planned_id: int
    name: str
    kind: str
    starts_at: datetime
    ends_at: datetime
    zone: str
    place: str | None
    moved_from: datetime | None
    # The rest of a repeating activity was cancelled with it.
    all_cancelled: bool
    # Whether it asks who's coming, and whether people answered for the time before it moved.
    ask: bool = False
    answered_before: bool = False


def due(plan, now):
    """What to send about this plan now, or None."""
    if plan.board_id is not None or plan.ends_at <= now:
        return None
    soonest = min(plan.starts_at, plan.moved_from or plan.starts_at)
    wait = timedelta(0) if soonest - now <= URGENT else SETTLE
    if plan.notice is not None:
        return plan.notice if now - plan.notice_at >= wait else None
    if (plan.cancelled_at is None and plan.reminded_at is None and now < plan.starts_at <= now + AHEAD
            and now - plan.created_at >= wait):
        return "reminder"
    if (plan.ask_answers and plan.asked_at is None and plan.cancelled_at is None
            and now + AHEAD < plan.starts_at <= now + ASK_AHEAD and now - plan.created_at >= wait):
        return "asked"
    return None


async def team_zone(db, team_id):
    value = await db.scalar(select(TeamPolicySetting.value).where(
        TeamPolicySetting.team_id == team_id, TeamPolicySetting.key == "timezone"))
    return json.loads(value) if value is not None else REGISTER["timezone"].default


async def _people(db, team_id, without=()):
    """[(address, unsubscribe token or None)], one per address."""
    from app.teams.review import reminder_address
    rows = (await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .join(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team_id, TeamMembership.stage.in_(TEAMMATE_STAGES),
               User.notify_team_activities.is_(True))
        .order_by(TeamMembership.id))).all()
    found = {}
    for membership, user, profile in rows:
        if membership.id in without:
            continue
        address, token = await reminder_address(db, membership, user, profile)
        if address:
            found.setdefault(address.strip().lower(), (address, token))
    return list(found.values())


async def _prepare(db, team, plan, now):
    """Record what is due for a plan. Returns (notice, people), or None."""
    what = due(plan, now)
    if what is None:
        return None
    place = plan.place_text
    if place is None and plan.location_id is not None:
        place = await db.scalar(select(TeamLocation.name).where(TeamLocation.id == plan.location_id))
    ended = None
    if what == "cancelled" and plan.series_id is not None:
        ended = await db.scalar(select(TeamActivitySeries.ended_at).where(TeamActivitySeries.id == plan.series_id))
    notice = PlannedNotice(
        what=what, team_id=team.id, team=team.name, planned_id=plan.id, name=plan.name, kind=plan.kind,
        starts_at=plan.starts_at, ends_at=plan.ends_at, zone=await team_zone(db, team.id), place=place,
        moved_from=plan.moved_from if what == "moved" else None, all_cancelled=ended is not None,
        ask=plan.ask_answers and what != "cancelled",
        answered_before=what == "moved" and await db.scalar(select(TeamPlannedAnswer.id).where(
            TeamPlannedAnswer.planned_id == plan.id).limit(1)) is not None)
    if notice.ask:
        plan.asked_at = now  # whatever the email is about, it asks
    # Inside the last day, news of a change says all the reminder would.
    # Further off, the new date gets a reminder of its own.
    if what not in ("cancelled", "asked"):
        plan.reminded_at = now if plan.starts_at <= now + AHEAD else None
    plan.notice = plan.notice_at = plan.moved_from = None
    people = await _people(db, team.id, await not_coming(db, plan) if what == "reminder" else ())
    if people:
        record_team_history(db, team.id, "team.planned_activity_emailed", None, actor_label=ACTOR, details={
            "planned_id": plan.id, "name": plan.name, "what": what, "sent": len(people)})
    return notice, people


async def _make_next_dates(db, now):
    """A series lists its next date when somebody looks. Do it for teams nobody has looked at."""
    plan = TeamPlannedActivity
    waiting = select(plan.series_id).where(
        plan.series_id.is_not(None), plan.board_id.is_(None), plan.cancelled_at.is_(None), plan.ends_at > now)
    ids = (await db.scalars(
        select(TeamActivitySeries.team_id).distinct().join(Team, Team.id == TeamActivitySeries.team_id)
        .where(TeamActivitySeries.ended_at.is_(None), Team.archived_at.is_(None),
               TeamActivitySeries.id.not_in(waiting)))).all()
    for team_id in ids:
        team = await lock_team(db, team_id)
        if team is not None and team.archived_at is None:
            await planned.roll(db, SimpleNamespace(team_id=team_id, team_timezone=await team_zone(db, team_id)))
        await db.commit()


async def send_planned_emails(db, now=None):
    """Send what is due. Returns how many emails were handed over."""
    from app.config import settings
    from app.email.team_planned import send_planned_notice
    from app.logger import logger

    if not settings.email_enabled:
        return 0
    now = now or datetime.now(timezone.utc)
    try:
        await _make_next_dates(db, now)
    except Exception as exc:
        await db.rollback()
        logger.error("TEAMS", f"Next dates of repeating activities failed ({type(exc).__name__})")
    plan = TeamPlannedActivity
    waiting = (await db.execute(
        select(plan.id, plan.team_id).join(Team, Team.id == plan.team_id)
        .where(Team.archived_at.is_(None), plan.board_id.is_(None), plan.ends_at > now,
               or_(plan.notice.is_not(None),
                   plan.reminded_at.is_(None) & plan.cancelled_at.is_(None) & (plan.starts_at <= now + AHEAD),
                   plan.ask_answers.is_(True) & plan.asked_at.is_(None) & plan.cancelled_at.is_(None)
                   & (plan.starts_at <= now + ASK_AHEAD)))
        .order_by(plan.id))).all()
    await db.rollback()
    sent = 0
    for planned_id, team_id in waiting:
        try:
            team = await lock_team(db, team_id)
            row = await db.get(plan, planned_id, populate_existing=True)
            ready = await _prepare(db, team, row, now) if team is not None and row is not None else None
            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.error("TEAMS", f"Email about planned activity {planned_id} failed ({type(exc).__name__})")
            continue
        for address, token in ready[1] if ready else ():
            await send_planned_notice(address, ready[0], token)
            sent += 1
    return sent


class PlannedEmailService:
    """Every five minutes in the web service. Same shape as
    teams/tag_digest.py::TagDigestService, and started beside it."""

    INTERVAL_SECONDS = 300

    def __init__(self):
        self._tasks = []

    async def start(self):
        if not self._tasks:
            # Texts apart from emails, so a slow Twilio never holds an email back.
            self._tasks = [asyncio.create_task(self._run_loop(job, name)) for job, name in (
                (self._send_texts, "Deployment texts"), (self._send_emails, "Planned activity emails"))]

    async def stop(self):
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []

    @staticmethod
    async def _send_texts(db):
        from app.teams.callout_texts import send_waiting_texts
        await send_waiting_texts(db)

    @staticmethod
    async def _send_emails(db):
        from app.teams.callout_emails import send_waiting
        from app.teams.announcements import send_waiting as send_waiting_announcements
        await send_waiting(db)  # deployments first: they are the urgent ones
        await send_waiting_announcements(db)
        await send_planned_emails(db)

    async def _run_loop(self, job, name):
        from app.database import AsyncSessionLocal
        from app.logger import logger

        while True:
            await asyncio.sleep(self.INTERVAL_SECONDS)
            try:
                async with AsyncSessionLocal() as db:
                    await job(db)
            except Exception as exc:
                logger.error("TEAMS", f"{name} failed ({type(exc).__name__})")


planned_email_service = PlannedEmailService()
