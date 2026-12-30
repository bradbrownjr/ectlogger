"""Record review (TEAM-MANAGEMENT-NOTES.md 5.11 "Freshness", 5.1 "Needs
attention"): when a record is due or overdue for review, confirming it, and
the daily reminder to a member whose record is overdue.

The rule, used by the member page, the roster, the Needs attention panel and
the reminder job alike, so they never disagree:

- With the team's review_period_days null (the default, 5.20 "staleness
  shown but unjudged") no record is ever due or overdue, and nothing is sent.
- Only a record in a teammate stage (trainee, active, reserve) is reviewed.
  Interested, external and historical records never are.
- The review counts from the day the record was last confirmed; a record
  never confirmed counts from its joined date, else the day it was created.
  The review date is that day plus review_period_days.
- It is due from needs_attention_days before the review date through the
  review date itself, and overdue from the day after.

Days, not times. A team's dates (joined_on) are calendar days with no time
zone; an instant (last_confirmed_at, created_at) becomes the UTC calendar
day it fell on, and "today" is the UTC date. So a record confirmed at 23:30
Eastern on 1 March counts from 2 March (UTC), and becomes overdue at UTC
midnight, the same moment for every viewer. A team spread over time zones
gets one answer, and the job and the panel agree at any hour.

Never invent a fact (section 10): a record is not marked inactive, and its
stage never changes, because a member did not answer a reminder.
"""
import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Optional, Tuple

from sqlalchemy import select

from app.models import Team, TeamMemberProfile, TeamMembership, TeamPolicySetting, User
from app.teams.constants import REVIEW_REMINDER_INTERVAL_DAYS, TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.locks import lock_team
from app.teams.policy import REGISTER

# Who the history names for a reminder nobody sent by hand.
REVIEW_ACTOR = "ECTLogger"
REVIEW_KEYS = ("review_period_days", "needs_attention_days", "review_reminders")

DUE, OVERDUE = "due", "overdue"


def utc_day(instant: Optional[datetime]) -> Optional[date]:
    """The UTC calendar day an instant fell on. A naive value (SQLite hands
    back what was stored) is already UTC."""
    if instant is None:
        return None
    if instant.tzinfo is not None:
        instant = instant.astimezone(timezone.utc)
    return instant.date()


def today_utc(now: Optional[datetime] = None) -> date:
    return utc_day(now or datetime.now(timezone.utc))


def period_days(settings: Dict[str, object]) -> Optional[int]:
    """review_period_days as a whole number of days, or None. A stored value
    that is not a positive whole number counts as unset, so a bad value
    calls nothing overdue."""
    value = settings.get("review_period_days")
    return value if type(value) is int and value > 0 else None


def soon_days(settings: Dict[str, object]) -> int:
    value = settings.get("needs_attention_days", REGISTER["needs_attention_days"].default)
    return value if type(value) is int and value >= 0 else REGISTER["needs_attention_days"].default


def review_from(membership) -> date:
    """The day the review counts from: last confirmed, else joined, else created."""
    return utc_day(membership.last_confirmed_at) or membership.joined_on or utc_day(membership.created_at)


def review_due_on(membership, period: Optional[int]) -> Optional[date]:
    """The record's review date, or None when it is never reviewed (no
    period set, or not a teammate stage)."""
    if period is None or membership.stage not in TEAMMATE_STAGES:
        return None
    start = review_from(membership)
    return start + timedelta(days=period) if start is not None else None


def review_status(membership, period: Optional[int], soon: int, today: date) -> Tuple[Optional[str], Optional[date]]:
    """(status, review date): status is "overdue", "due", or None."""
    due_on = review_due_on(membership, period)
    if due_on is None:
        return None, None
    if today > due_on:
        return OVERDUE, due_on
    if today >= due_on - timedelta(days=soon):
        return DUE, due_on
    return None, due_on


async def review_settings(db, team_id: int, extra=()) -> Dict[str, object]:
    """The review keys for one team, and any `extra` register keys read in
    the same query (the roster also needs training.start); a key with no
    row reads its register default."""
    keys = (*REVIEW_KEYS, *extra)
    rows = await db.execute(select(TeamPolicySetting.key, TeamPolicySetting.value)
                            .where(TeamPolicySetting.team_id == team_id, TeamPolicySetting.key.in_(keys)))
    found = {key: json.loads(value) for key, value in rows}
    return {key: found.get(key, REGISTER[key].default) for key in keys}


def confirm_record(db, membership, actor, *, via: Optional[str] = None):
    """Record that the member's details were confirmed, by the member
    ("Still correct") or by staff for them. Shared by the confirm route and a
    follow-up whose outcome confirms the record. The caller checks
    may_confirm_record (or may_record_follow_up) and the version."""
    from app.teams.members import bump_membership, now
    membership.last_confirmed_at, membership.last_confirmed_by_id = now(), actor.id
    bump_membership(membership, actor)
    record_team_history(db, membership.team_id, "membership.confirmed", actor, membership,
                        {"via": via} if via else None)


# =============================================================================
# REMINDERS
# =============================================================================
# Once a day, for a team whose administrator turned review_reminders on and
# set a review period: email each member whose record is overdue, once when it
# becomes overdue and then at most every 30 days while it stays overdue.

def reminder_due(membership, overdue_since: date, now: datetime) -> bool:
    """True when the member should be reminded today: never reminded during
    this overdue spell (a reminder before it became overdue was for an earlier
    review), or the last reminder was 30 or more days ago."""
    last = membership.last_review_reminder_at
    if last is None or utc_day(last) < overdue_since:
        return True
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return now - last >= timedelta(days=REVIEW_REMINDER_INTERVAL_DAYS)


async def reminder_address(db, membership, user, profile) -> Tuple[Optional[str], Optional[str]]:
    """(address, unsubscribe token) for a reminder, or (None, None) when
    nothing may be sent.

    Teams has no email preference of its own, so a record linked to an
    account follows the account's master email switch
    (User.email_notifications): off, or the account disabled, means no
    reminder. A record with no account has nobody to opt out but the team.
    The address is the team's address for the member (email_mode "account":
    the sign-in address; "own": the profile's). The personal unsubscribe link
    goes only to an address the account signs in with; a team-held address
    may be a shared mailbox and gets the team footer instead
    (email/base.py::get_team_address_footer)."""
    from app.services.account_email import account_addresses
    from app.utils import normalize_email
    if user is not None and (not user.is_active or user.email_notifications is False):
        return None, None
    if profile is not None and profile.email_mode == "account" and user is not None:
        address = user.email
    else:
        address = profile.email if profile is not None else None
    if not address:
        return None, None
    if user is None:
        return address, None
    own = {normalize_email(a) for a in await account_addresses(db, user)}
    return address, user.unsubscribe_token if normalize_email(address) in own else None


async def _remind_team(db, team, now: datetime) -> list:
    """Record this team's reminders under its lock and return what to send
    once the transaction commits: [(address, token, membership id, due on)]."""
    settings = await review_settings(db, team.id)
    period = period_days(settings)
    if settings.get("review_reminders") is not True or period is None or team.archived_at is not None:
        return []
    today = today_utc(now)
    rows = (await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team.id, TeamMembership.stage.in_(TEAMMATE_STAGES))
        .order_by(TeamMembership.id)
    )).all()
    outbox = []
    for membership, user, profile in rows:
        # Without an account they can't open the record the email links to; staff can invite them.
        if user is None:
            continue
        status, due_on = review_status(membership, period, soon_days(settings), today)
        if status != OVERDUE or not reminder_due(membership, due_on + timedelta(days=1), now):
            continue
        address, token = await reminder_address(db, membership, user, profile)
        if address is None:
            continue
        membership.last_review_reminder_at = now
        # No address and nothing from the record: the history is team-visible and permanent.
        record_team_history(db, team.id, "membership.review_reminded", None, membership,
                            {"due_on": due_on.isoformat()}, actor_label=REVIEW_ACTOR)
        outbox.append((address, token, membership.id, due_on))
    return outbox


async def send_review_reminders(db, now: Optional[datetime] = None) -> Dict[int, int]:
    """Send every team's due reminders as of `now`. Returns {team id: sent}.

    Does nothing while outbound email is off (EMAIL_ENABLED=false): a
    reminder recorded but never sent would stop the real one for 30 days.
    Each team is its own transaction under its write lock (teams/locks.py),
    the same one a manager's change takes; the reminders are recorded and
    committed first, then sent, so a crash never sends one twice. A failed
    send is logged and not retried until the next 30-day turn. One team
    failing is rolled back without stopping the others."""
    from app.config import settings as app_settings
    from app.email.team_reviews import send_review_reminder
    from app.logger import logger

    if not app_settings.email_enabled:
        return {}
    now = now or datetime.now(timezone.utc)
    team_ids = (await db.scalars(select(Team.id).order_by(Team.id))).all()
    result: Dict[int, int] = {}
    for team_id in team_ids:
        try:
            team = await lock_team(db, team_id)
            if team is None:
                await db.rollback()
                continue
            outbox = await _remind_team(db, team, now)
            team_name = team.name
            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.error("TEAMS", f"Review reminders failed for team {team_id}: {exc}")
            continue
        for address, token, membership_id, due_on in outbox:
            await send_review_reminder(address, team_id, team_name, membership_id, due_on, token)
        if outbox:
            result[team_id] = len(outbox)
    return result


class TeamReviewReminderService:
    """Once a day in the web service: send_review_reminders, then the monthly
    report's (teams/report_reminders.py). Same shape as
    teams/retention.py::TeamRetentionService, and started beside it."""

    INTERVAL_SECONDS = 24 * 3600

    def __init__(self):
        self._task = None

    async def start(self):
        if self._task is None:
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self):
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self):
        from app.database import AsyncSessionLocal
        from app.logger import logger
        from app.teams.report_reminders import send_report_reminders

        await asyncio.sleep(180)
        while True:
            try:
                async with AsyncSessionLocal() as db:
                    result = await send_review_reminders(db)
                if result:
                    logger.info("TEAMS", f"Review reminders sent for {len(result)} team(s)")
            except Exception as exc:
                logger.error("TEAMS", f"Team review reminders failed: {exc}")
            try:
                async with AsyncSessionLocal() as db:
                    await send_report_reminders(db)
            except Exception as exc:
                logger.error("TEAMS", f"Monthly report reminders failed: {exc}")
            await asyncio.sleep(self.INTERVAL_SECONDS)


team_review_reminder_service = TeamReviewReminderService()
