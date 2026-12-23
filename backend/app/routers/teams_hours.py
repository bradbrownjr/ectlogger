"""A team's hours for a period. app/teams/hours.py decides what counts."""
import csv
import io
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Response

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_export import download_headers
from app.teams import access as A
from app.teams import hours as H
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.utils_csv import spreadsheet_cell

router = APIRouter()

CSV_COLUMNS = (
    "Date", "Activity", "Activity ID", "Net ID", "Tag board IDs", "Member ID", "Name", "Callsign", "Member type",
    "Counted", "Source", "Minutes", "Hours", "Net minutes", "Tag board minutes", "Already counted minutes",
    "Travel minutes", "Reason",
)


async def _activities(db, team_id, zone, period):
    """(period as dates, first day, last day, the instant read, activities).

    period is what the page keeps in its address: nothing for this month,
    "last-month" and "this-year" so a saved link moves with the calendar, or
    anything hours.parse_period reads. All "this" and "last" are by the day in
    the team's time zone."""
    instant = datetime.now(timezone.utc)
    today = local_day(instant, zone)
    if not period:
        period = today.strftime("%Y-%m")
    elif period == "last-month":
        period = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    elif period == "this-year":
        period = str(today.year)
    try:
        first, last = H.parse_period(period)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return period, first, last, instant, await H.load_activities(db, team_id, zone, first, last, instant)


def _csv_rows(activities):
    """One row per person per activity, then each entry whose time is not in
    the hours, with no figures. Minutes are whole; hours are those minutes."""
    for activity in activities:
        about = [activity.day.isoformat(), activity.name, activity.key, activity.net_id,
                 "; ".join(str(board_id) for board_id in activity.board_ids)]
        for row in sorted(activity.people, key=lambda row: row.person["membership_id"]):
            sources = [name for name, minutes in (("Net", row.net_minutes), ("Tag board", row.board_minutes))
                       if minutes]
            yield [*about, row.person["membership_id"], row.person["name"], row.person["callsign"],
                   "External guest" if row.external else "Team", "Yes", " and ".join(sources), row.minutes,
                   f"{row.minutes / 60:.2f}", row.net_minutes, row.board_minutes,
                   row.overlap_here_minutes + row.overlap_elsewhere_minutes, row.travel_minutes, ""]
        for entry in (*activity.missing, *activity.unresolved):
            yield [*about, entry["membership_id"], entry["name"], entry["callsign"], "", "No",
                   "Net" if entry["source"] == H.NET else "Tag board", "", "", "", "", "", "", entry["message"]]


@router.get("/{team_id}/hours", response_model=S.TeamHoursResponse, response_model_exclude_unset=True)
async def team_hours(team_id: int, db: Db, user: Viewer, period: str | None = None):
    """Totals, then each activity with its people. period: 2026-12, 2026-Q4, 2026,
    2026-01-15..2026-02-03, last-month or this-year, in the team's time zone;
    this month when left out. Staff get everyone. A teammate gets the team
    totals and their own rows."""
    team, access = await _team_for(db, team_id, user, A.may_see_hours)
    zone = access.team_timezone
    period, first, last, instant, activities = await _activities(db, team.id, zone, period)
    mine = None if A.may_see_team_hours(access) else access.membership_id
    return dict(period=period, first_day=first, last_day=last, timezone=zone, team_name=team.name,
                as_of=instant.astimezone(ZoneInfo(zone)),
                actions={"export_csv": A.may_see_team_hours(access), "monthly_report": A.may_see_monthly_report(access)},
                **H.report(activities, zone, membership_id=mine))


@router.get("/{team_id}/hours.csv")
async def team_hours_csv(team_id: int, db: Db, user: Viewer, period: str | None = None):
    """The same period as a spreadsheet, for staff. Recorded in the team's history."""
    team, access = await _team_for(db, team_id, user, A.may_see_team_hours)
    period, _, _, _, activities = await _activities(db, team.id, access.team_timezone, period)
    rows = list(_csv_rows(activities))
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    writer.writerows([spreadsheet_cell(value) for value in row] for row in rows)
    record_team_history(db, team.id, "roster.hours_exported", user, details={"period": period, "rows": len(rows)})
    await db.commit()
    return Response(buffer.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers=download_headers(team, f"hours-{period}-{{day}}.csv"))
