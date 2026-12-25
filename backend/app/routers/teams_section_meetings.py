"""County attendance at a section's meetings."""
import csv
import io
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_export import download_headers
from app.routers.teams_monthly_report import _month
from app.teams import access as A, section_meetings as M
from app.teams.maintenance import local_day
from app.utils_csv import spreadsheet_cell

router = APIRouter()
ATTENDANCE = "/{section_id}/meeting-attendance"
ENTRY = ATTENDANCE + "/{board_id}/counties"


async def _open(db, section_id, user, month, *, write=False):
    rule = A.may_manage_section_meeting_attendance if write else A.may_see_section_meeting_attendance
    section, access = await _team_for(db, section_id, user, rule, write=write)
    today = local_day(datetime.now(timezone.utc), access.team_timezone)
    return section, access, _month(month or today.strftime("%Y-%m"), today)


async def _read(db, section, access, user, month):
    data = await M.build(db, section, access, user, month)
    A.note_support_read(db, access, user, section, "section meeting attendance", rule=A.may_see_section_meeting_attendance)
    await db.commit()
    return data


@router.get(ATTENDANCE, response_model=S.SectionMeetingAttendance)
async def meeting_attendance(section_id: int, db: Db, user: Viewer, month: str | None = None):
    """Return the county grid for the year ending in the selected month."""
    section, access, month = await _open(db, section_id, user, month)
    return await _read(db, section, access, user, month)


@router.get(ATTENDANCE + ".csv")
async def meeting_attendance_csv(section_id: int, db: Db, user: Viewer, month: str | None = None):
    """Download that same grid as a spreadsheet."""
    section, access, month = await _open(db, section_id, user, month)
    content = await _read(db, section, access, user, month)
    buffer = io.StringIO(newline="")
    csv.writer(buffer).writerows([spreadsheet_cell(value) for value in row] for row in M.csv_rows(content))
    return Response(buffer.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers=download_headers(section, f"meeting-attendance-{month}-{{day}}.csv"))


@router.put(ENTRY, response_model=S.SectionMeetingAttendance)
async def enter_attendance(section_id: int, board_id: int, data: S.SectionMeetingEntry, db: Db,
                           user: Viewer, month: str | None = None):
    """Save a section-entered representative and return the refreshed grid."""
    section, access, month = await _open(db, section_id, user, month, write=True)
    await M.save_entry(db, section, user, board_id, data)
    return await _read(db, section, access, user, month)


@router.delete(ENTRY + "/{county_id}", response_model=S.SectionMeetingAttendance)
async def remove_attendance(section_id: int, board_id: int, county_id: int, db: Db, user: Viewer,
                            version: Annotated[int, Query(ge=1)], month: str | None = None):
    """Remove a section-entered representative and return the refreshed grid."""
    section, access, month = await _open(db, section_id, user, month, write=True)
    await M.remove_entry(db, section, user, board_id, county_id, version)
    return await _read(db, section, access, user, month)
