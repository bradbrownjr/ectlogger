"""A team's hours for a period. app/teams/hours.py decides what counts."""
import csv
import io
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select

from app import schemas as S
from app.models import TeamMembership, TeamTimeEntry, TeamUnitAssignment
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_export import download_headers
from app.teams import access as A
from app.teams import cert_report
from app.teams import hours as H
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.teams.members import check_version, load_member, member_target
from app.utils_csv import spreadsheet_cell

router = APIRouter()

CSV_COLUMNS = (
    "Date", "Activity", "Activity ID", "Net ID", "Tag board IDs", "Member ID", "Name", "Callsign", "Member type",
    "Counted", "Source", "Minutes", "Hours", "Net minutes", "Tag board minutes", "Reported minutes", "Already counted minutes",
    "Travel minutes", "Reason",
)
SOURCES = {H.NET: "Net", H.BOARD: "Tag board", H.REPORTED: "Reported"}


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
            sources = [name for name, minutes in (("Net", row.net_minutes), ("Tag board", row.board_minutes),
                                                       ("Reported", row.reported_minutes))
                       if minutes]
            yield [*about, row.person["membership_id"], row.person["name"], row.person["callsign"],
                   "External guest" if row.external else "Team", "Yes", " and ".join(sources), row.minutes,
                   f"{row.minutes / 60:.2f}", row.net_minutes, row.board_minutes, row.reported_minutes,
                   row.overlap_here_minutes + row.overlap_elsewhere_minutes, row.travel_minutes, ""]
        for entry in (*activity.missing, *activity.unresolved):
            yield [*about, entry["membership_id"], entry["name"], entry["callsign"], "", "No",
                   SOURCES[entry["source"]], "", "", "", "", "", "", "", entry["message"]]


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
    result = H.report(activities, zone, membership_id=mine)
    await _mark_changeable(db, access, [entry for activity in result["activities"] for entry in activity["entries"]])
    return dict(period=period, first_day=first, last_day=last, timezone=zone, team_name=team.name,
                as_of=instant.astimezone(ZoneInfo(zone)),
                actions={"export_csv": A.may_see_team_hours(access), "monthly_report": A.may_see_monthly_report(access),
                         "log_time": A.may_log_time(access),
                         # Sent only where there is one (teams/cert_report.py).
                         **({"cert_report": True} if cert_report.applies(team) and A.may_see_cert_report(access) else {})},
                **result)


# ========== TIME A MEMBER PUT IN ON THEIR OWN ==========

async def _mark_changeable(db, access, entries):
    """may_change on each entry, by the rule the endpoints below apply."""
    ids = {entry["membership_id"] for entry in entries}
    units = {}
    for row in (await db.scalars(select(TeamUnitAssignment).where(TeamUnitAssignment.membership_id.in_(ids)))).all():
        units.setdefault(row.membership_id, []).append(row)
    today = datetime.now(timezone.utc).date()
    targets = {member.id: member_target(member, None, units.get(member.id, []), today) for member in (
        await db.scalars(select(TeamMembership).where(TeamMembership.id.in_(ids)))).all()}
    for entry in entries:
        entry["may_change"] = A.may_change_time_entry(access, targets[entry["membership_id"]])


def _apply(entry, data, zone):
    """Put the form's day and times on the entry. The clock is the team's."""
    now = datetime.now(timezone.utc)
    entry.what, entry.purpose, entry.day = " ".join(data.what.split()), data.purpose, data.day
    entry.travel_minutes = data.travel_minutes
    if data.start is None:
        entry.started_at = entry.ended_at = None
        entry.minutes, upcoming = data.minutes, data.day > local_day(now, zone)
    else:
        last = data.day + timedelta(days=data.end <= data.start)
        entry.started_at, entry.ended_at = (datetime.combine(day, at, ZoneInfo(zone)).astimezone(timezone.utc)
                                            for day, at in ((data.day, data.start), (last, data.end)))
        # On the night the clocks go forward an end can fall before its start.
        entry.minutes = max(int((entry.ended_at - entry.started_at).total_seconds()) // 60, 0)
        upcoming = entry.ended_at > now
        if not entry.minutes:
            raise HTTPException(422, "The start and the end are the same.")
    if upcoming:
        raise HTTPException(422, "That time hasn't happened yet.")


async def _entry(db, team, access, entry_id, version):
    """(entry, its member) for somebody who may change it. Anyone else, and any
    id that is not this team's, gets the same answer."""
    entry = await db.get(TeamTimeEntry, entry_id)
    if entry is None or entry.team_id != team.id:
        raise HTTPException(404, "Time entry not found.")
    member, _, _, target = await load_member(db, team.id, entry.membership_id, access)
    if not A.may_change_time_entry(access, target):
        raise HTTPException(404, "Time entry not found.")
    check_version(entry, version)
    return entry, member


def _details(entry):
    return {"name": entry.what, "day": entry.day.isoformat(), "minutes": entry.minutes}


@router.post("/{team_id}/hours/entries", status_code=204)
async def log_time(team_id: int, data: S.TimeEntryInput, db: Db, user: Viewer):
    """Add time the signed-in member put in on their own. It counts at once."""
    team, access = await _team_for(db, team_id, user, A.may_log_time, write=True)
    entry = TeamTimeEntry(team_id=team.id, membership_id=access.membership_id, created_at=datetime.now(timezone.utc))
    _apply(entry, data, access.team_timezone)
    db.add(entry)
    record_team_history(db, team.id, "hours.time_logged", user, await db.get(TeamMembership, access.membership_id),
                        _details(entry))
    await db.commit()


@router.put("/{team_id}/hours/entries/{entry_id}", status_code=204)
async def change_time(team_id: int, entry_id: int, data: S.TimeEntryUpdate, db: Db, user: Viewer):
    """Correct an entry: your own, or a member's you manage."""
    team, access = await _team_for(db, team_id, user, A.may_see_hours, write=True)
    entry, member = await _entry(db, team, access, entry_id, data.version)
    was = _details(entry)
    _apply(entry, data, access.team_timezone)
    entry.version += 1
    entry.updated_at, entry.updated_by_id = datetime.now(timezone.utc), user.id
    record_team_history(db, team.id, "hours.time_changed", user, member, {**_details(entry), "was": was})
    await db.commit()


@router.delete("/{team_id}/hours/entries/{entry_id}", status_code=204)
async def remove_time(team_id: int, entry_id: int, version: int, db: Db, user: Viewer):
    """Take an entry out of the hours. What it said stays in the team's history."""
    team, access = await _team_for(db, team_id, user, A.may_see_hours, write=True)
    entry, member = await _entry(db, team, access, entry_id, version)
    record_team_history(db, team.id, "hours.time_removed", user, member, _details(entry))
    await db.delete(entry)
    await db.commit()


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
