"""A team's hours for a period. app/teams/hours.py decides what counts."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A
from app.teams import hours as H
from app.teams.maintenance import local_day

router = APIRouter()


@router.get("/{team_id}/hours", response_model=S.TeamHoursResponse, response_model_exclude_unset=True)
async def team_hours(team_id: int, db: Db, user: Viewer, period: str | None = None):
    """Totals, then each activity with its people. period: 2026-12, 2026-Q4, 2026
    or 2026-01-15..2026-02-03, in the team's time zone; this month when left out.
    Staff get everyone. A teammate gets the team totals and their own rows."""
    team, access = await _team_for(db, team_id, user, A.may_see_hours)
    instant = datetime.now(timezone.utc)
    period = period or local_day(instant, access.team_timezone).strftime("%Y-%m")
    try:
        first, last = H.parse_period(period)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    zone = access.team_timezone
    activities = await H.load_activities(db, team.id, zone, first, last, instant)
    mine = None if A.may_see_team_hours(access) else access.membership_id
    return dict(period=period, first_day=first, last_day=last, timezone=zone,
                as_of=instant.astimezone(ZoneInfo(zone)), **H.report(activities, zone, membership_id=mine))
