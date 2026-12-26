"""Maine's annual CERT report: the page and its spreadsheet.
app/teams/cert_report.py works out what is in it."""
import re
from datetime import date, datetime, timezone

from fastapi import APIRouter, HTTPException, Response

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_county_sheets import XLSX
from app.routers.teams_export import download_headers
from app.teams import access as A
from app.teams import cert_report as R
from app.teams.history import record_team_history
from app.teams.maintenance import local_day

router = APIRouter()

REPORT = "/{team_id}/cert-report"
EARLIEST = date(2000, 1, 1)


def _ending(text, today):
    """YYYY-MM-DD, today when left out."""
    if not text:
        return today
    try:
        day = date.fromisoformat(text) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else None
    except ValueError:
        day = None
    if day is None or day < EARLIEST:
        raise HTTPException(422, "Choose a date, such as 2026-06-30.")
    if day > today:
        raise HTTPException(422, "Choose today or an earlier date.")
    return day


async def _open(db, team_id, user, ending):
    """(team, access, ending day, now). A team with no such report answers 404
    before anything is said about who may read one."""
    team, access = await _team_for(db, team_id, user)
    if not R.applies(team):
        raise HTTPException(404, "Not Found")
    if not A.may_see_cert_report(access):
        raise HTTPException(403, "You do not have permission for this team action.")
    instant = datetime.now(timezone.utc)
    return team, access, _ending(ending, local_day(instant, access.team_timezone)), instant


@router.get(REPORT, response_model=S.TeamCertReport)
async def cert_report(team_id: int, db: Db, user: Viewer, ending: str | None = None):
    """The 12 months ending on `ending` (today when left out), with no addresses."""
    team, access, day, instant = await _open(db, team_id, user, ending)
    return await R.build(db, team, access.team_timezone, day, instant)


@router.get(REPORT + ".xlsx")
async def cert_report_workbook(team_id: int, db: Db, user: Viewer, ending: str | None = None):
    """The same report with the roster's addresses, as a spreadsheet. The team
    history gets the roster's column names and row count, never a value."""
    team, access, day, instant = await _open(db, team_id, user, ending)
    content = await R.build(db, team, access.team_timezone, day, instant, addresses=True)
    data = R.workbook(content)
    record_team_history(db, team.id, "report.cert_exported", user, details={
        "ending": content["ending"], "fields": [key for key, _ in R.ROSTER_COLUMNS], "rows": len(content["roster"])})
    await db.commit()
    return Response(data, media_type=XLSX, headers=download_headers(team, f"cert-report-{day}-{{day}}.xlsx"))
