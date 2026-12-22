"""A Tag Board's rows as CSV, its printed sign-in sheet and the agency
layouts for that sheet (TEAM-ACTIVATION-CALLOUTS.md 5.19). Mounted ahead of
routers/teams_tag_boards.py, so /tag-boards/sheet-options is never read as a
board id."""
from fastapi import APIRouter, Query, Response

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A
from app.teams import roster_templates as templates
from app.teams import tag_boards as boards
from app.teams import tag_exports as exports

router = APIRouter(prefix="/{team_id}")


# ========== EXPORT AND SIGN-IN SHEET ==========

@router.post("/tag-boards/{board_id}/export")
async def export_board(team_id: int, board_id: int, db: Db, user: Viewer):
    """Download this board's rows as CSV and record the export."""
    team, access = await _team_for(db, team_id, user, A.may_see_tag_boards, write=True)
    board = await boards.get_board(db, team.id, board_id)
    filename, text = await exports.export_board(db, team, access, board, user)
    await db.commit()
    return Response(text.encode("utf-8-sig"), media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})


@router.get("/tag-boards/sheet-options", response_model=S.TeamTagSheetOptions)
async def sheet_options(team_id: int, db: Db, user: Viewer, board_id: int | None = None,
                        name: str | None = Query(None, max_length=200)):
    """The choices for a sign-in sheet: people, layouts and who came last time."""
    team, access = await _team_for(db, team_id, user, A.may_see_tag_boards)
    return await exports.sheet_options(db, team, access, board_id, name)


@router.post("/tag-boards/sheet", response_model=S.TeamTagSheet)
async def sign_in_sheet(team_id: int, data: S.TeamTagSheetRequest, db: Db, user: Viewer):
    """The contents of one sign-in sheet, recorded in the team's history."""
    team, access = await _team_for(db, team_id, user, A.may_see_tag_boards, write=True)
    result = await exports.sheet(db, team, access, user, data)
    await db.commit()
    return result


# ========== SIGN-IN SHEET LAYOUTS ==========

@router.get("/roster-templates", response_model=S.TeamRosterTemplateList)
async def list_templates(team_id: int, db: Db, user: Viewer):
    """Published layouts, and drafts for a team administrator."""
    _, access = await _team_for(db, team_id, user, A.may_see_roster_templates)
    return await templates.list_templates(db, access)


@router.post("/roster-templates", response_model=S.TeamRosterTemplateResponse, status_code=201)
async def add_template(team_id: int, data: S.TeamRosterTemplateWrite, db: Db, user: Viewer):
    """Add a layout. Publishing needs a recorded source."""
    _, access = await _team_for(db, team_id, user, A.may_manage_roster_templates, write=True)
    result = await templates.save_template(db, access, user, data)
    await db.commit()
    return result


@router.put("/roster-templates/{template_id}", response_model=S.TeamRosterTemplateResponse)
async def change_template(team_id: int, template_id: int, data: S.TeamRosterTemplateUpdate, db: Db, user: Viewer):
    """Replace a layout at the version the editor read."""
    _, access = await _team_for(db, team_id, user, A.may_manage_roster_templates, write=True)
    result = await templates.save_template(db, access, user, data, template_id)
    await db.commit()
    return result


@router.delete("/roster-templates/{template_id}", status_code=204)
async def remove_template(team_id: int, template_id: int, db: Db, user: Viewer, version: int = Query(ge=1)):
    """Remove a layout. If it was the team's choice, the sheet goes back to plain."""
    _, access = await _team_for(db, team_id, user, A.may_manage_roster_templates, write=True)
    await templates.delete_template(db, access, user, template_id, version)
    await db.commit()
