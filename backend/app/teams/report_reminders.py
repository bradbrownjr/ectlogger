"""The email to an ARES team's administrators while last month's report (ARRL
Form 2, teams/monthly_report.py) isn't marked as submitted (Brad, 2026-12-23).

Once a day, beside the record review reminders (teams/review.py). The first
goes out when the month is over by the team's clock, then one a week until
somebody marks the month, or the next month takes its place. A team gets none
while it has never used the report and recorded nothing that month.
"""
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import Team, TeamGrant, TeamMembership, TeamMonthlySubmission, TeamPolicySetting, User
from app.teams import hours as H
from app.teams.constants import GRANT_TEAM_ADMIN, TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.locks import lock_team
from app.teams.maintenance import local_day
from app.teams.policy import REGISTER

REMINDER_ACTOR = "ECTLogger"
REMIND_EVERY = timedelta(days=7)


async def _settings(db, team_id):
    keys = ("report.reminders", "timezone")
    found = {key: json.loads(value) for key, value in await db.execute(
        select(TeamPolicySetting.key, TeamPolicySetting.value)
        .where(TeamPolicySetting.team_id == team_id, TeamPolicySetting.key.in_(keys)))}
    return [found.get(key, REGISTER[key].default) for key in keys]


async def month_waiting(db, team, now):
    """The first day of last month when its report is due a reminder, or None."""
    wanted, zone = await _settings(db, team.id)
    if wanted is not True or team.archived_at is not None or team.kind != "team" or "ares" not in json.loads(team.programs):
        return None
    this_month = local_day(now, zone).replace(day=1)
    if team.report_reminded_at is not None:
        last = team.report_reminded_at
        last = last.replace(tzinfo=timezone.utc) if last.tzinfo is None else last
        # An hour's grace, so a daily job that runs a little early doesn't skip a day.
        if local_day(last, zone) >= this_month and now - last < REMIND_EVERY - timedelta(hours=1):
            return None
    end = this_month - timedelta(days=1)
    month = end.replace(day=1)
    marked = (await db.execute(select(TeamMonthlySubmission.month, TeamMonthlySubmission.reopened_at)
                               .where(TeamMonthlySubmission.team_id == team.id))).all()
    if any(found == month.strftime("%Y-%m") and reopened is None for found, reopened in marked):
        return None
    if not marked and not await H.load_activities(db, team.id, zone, month, end, now):
        return None
    return month


async def _administrators(db, team_id):
    """[(address, unsubscribe token)]: accounts that administer the team now and take email."""
    return [tuple(row) for row in await db.execute(
        select(User.email, User.unsubscribe_token)
        .join(TeamMembership, TeamMembership.user_id == User.id)
        .where(TeamMembership.team_id == team_id, TeamMembership.stage.in_(TEAMMATE_STAGES), User.is_active,
               User.email_notifications.is_not(False), User.email.is_not(None),
               TeamMembership.id.in_(select(TeamGrant.membership_id).where(
                   TeamGrant.kind == GRANT_TEAM_ADMIN, TeamGrant.revoked_at.is_(None))))
        .order_by(User.id))]


async def send_report_reminders(db, now=None):
    """Send what is due. Returns {team id: emails}. As teams/review.py does,
    each team is its own transaction, recorded before anything is sent."""
    from app.config import settings
    from app.email.team_report import send_report_reminder
    from app.logger import logger

    if not settings.email_enabled:
        return {}
    now = now or datetime.now(timezone.utc)
    sent = {}
    for team_id in (await db.scalars(select(Team.id).order_by(Team.id))).all():
        try:
            team = await lock_team(db, team_id)
            month = await month_waiting(db, team, now) if team is not None else None
            people = await _administrators(db, team_id) if month else []
            if not people:
                await db.rollback()
                continue
            team.report_reminded_at, name = now, team.name
            record_team_history(db, team_id, "report.monthly_reminded", None,
                                details={"month": month.strftime("%Y-%m")}, actor_label=REMINDER_ACTOR)
            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.error("TEAMS", f"Monthly report reminder failed for team {team_id}: {type(exc).__name__}")
            continue
        for address, token in people:
            await send_report_reminder(address, team_id, name, month, token)
        sent[team_id] = len(people)
    return sent
