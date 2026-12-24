"""A team's county information sheet, and a section's directory of them
(app/teams/county_sheets.py)."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _policy_rows, _support_read, _team_for
from app.teams import access as A
from app.teams import county_sheets as sheets
from app.teams.maintenance import local_day
from app.teams.members import now
from app.teams.policy import settings_dict

router = APIRouter()
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ========== A TEAM'S SHEET ==========

async def _sheet(db, team, access):
    settings = settings_dict(await _policy_rows(db, team.id))
    if not (access.is_team_admin or access.roster_whole_team or access.is_support_admin) and not settings["section_share.county_sheet"]:
        raise HTTPException(403, "This team doesn't share its county sheet.")
    return dict(await sheets.team_sheet(db, team, access, settings), may_edit=A.may_manage_county_sheet(access),
                shared=settings["section_share.county_sheet"])


@router.get("/{team_id}/county-sheet", response_model=S.CountySheet)
async def read_sheet(team_id: int, db: Db, user: Viewer):
    """The sheet as the team's section reads it."""
    team, access = await _team_for(db, team_id, user, A.may_see_county_sheet)
    result = await _sheet(db, team, access)
    await _support_read(db, access, user, team, "county sheet", A.may_see_county_sheet)
    return result


@router.put("/{team_id}/county-sheet", response_model=S.CountySheet)
async def save_sheet(team_id: int, data: S.CountySheetUpdate, db: Db, user: Viewer):
    """Save what no other record holds, confirm the sheet, or both."""
    team, access = await _team_for(db, team_id, user, A.may_manage_county_sheet, write=True)
    await sheets.save_sheet(db, team, user, data)
    result = await _sheet(db, team, access)
    await db.commit()
    return result


# ========== A SECTION'S DIRECTORY ==========

async def _directory(db, section, access, user):
    rows = await sheets.directory(db, section, user)
    return dict(counties=rows, may_edit=A.may_manage_counties(access))


@router.get("/{section_id}/counties", response_model=S.SectionDirectory)
async def list_counties(section_id: int, db: Db, user: Viewer):
    """Every county the section covers, with its sheet."""
    section, access = await _team_for(db, section_id, user, A.may_see_counties)
    result = await _directory(db, section, access, user)
    A.note_support_read(db, access, user, section, "counties", rule=A.may_see_counties)
    await db.commit()
    return result


@router.get("/{section_id}/counties/workbook")
async def download_workbook(section_id: int, db: Db, user: Viewer):
    """The directory as a spreadsheet with a tab per county."""
    section, access = await _team_for(db, section_id, user, A.may_see_counties)
    rows = await sheets.directory(db, section, user)
    data = sheets.workbook(section.name, rows, local_day(now(), access.team_timezone), access.team_timezone)
    A.note_support_read(db, access, user, section, "counties workbook", rule=A.may_see_counties)
    await db.commit()
    return Response(data, media_type=XLSX, headers={
        "Content-Disposition": 'attachment; filename="counties.xlsx"', "Cache-Control": "no-store"})


@router.post("/{section_id}/counties", response_model=S.SectionDirectory, status_code=201)
async def add_county(section_id: int, data: S.SectionCountyCreate, db: Db, user: Viewer):
    """Put a county on the section's list."""
    section, access = await _team_for(db, section_id, user, A.may_manage_counties, write=True)
    await sheets.save_county(db, section, user, data)
    result = await _directory(db, section, access, user)
    await db.commit()
    return result


@router.put("/{section_id}/counties/{county_id}", response_model=S.SectionDirectory)
async def change_county(section_id: int, county_id: int, data: S.SectionCountyUpdate, db: Db, user: Viewer):
    """Change a county, which team covers it, or what the section wrote down for it."""
    section, access = await _team_for(db, section_id, user, A.may_manage_counties, write=True)
    await sheets.save_county(db, section, user, data, await sheets.get_county(db, section.id, county_id))
    result = await _directory(db, section, access, user)
    await db.commit()
    return result


@router.delete("/{section_id}/counties/{county_id}", status_code=204)
async def remove_county(section_id: int, county_id: int, db: Db, user: Viewer, version: Annotated[int, Query(ge=1)]):
    """Take a county off the list. A linked team stays linked."""
    section, _ = await _team_for(db, section_id, user, A.may_manage_counties, write=True)
    await sheets.remove_county(db, section, user, await sheets.get_county(db, section.id, county_id), version)
    await db.commit()
