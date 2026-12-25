"""The team's printed binder (app/teams/binder.py)."""
from fastapi import APIRouter

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams import binder

router = APIRouter()


@router.get("/{team_id}/binder", response_model=S.TeamBinderResponse, response_model_exclude_unset=True)
async def read_binder(team_id: int, db: Db, user: Viewer):
    """What goes in it, and the caller's own copies."""
    team, access = await _team_for(db, team_id, user, A.may_see_binder)
    result = await binder.read(db, team, access)
    await _support_read(db, access, user, team, "binder", A.may_see_binder)
    return result


@router.put("/{team_id}/binder", response_model=S.TeamBinderResponse, response_model_exclude_unset=True)
async def save_binder(team_id: int, data: S.TeamBinderUpdate, db: Db, user: Viewer):
    """Choose what goes in the team's binder."""
    team, access = await _team_for(db, team_id, user, A.may_change_binder, write=True)
    await binder.save(db, team, user, data)
    result = await binder.read(db, team, access)
    await db.commit()
    return result


@router.post("/{team_id}/binder/copies", response_model=S.TeamBinderResponse, response_model_exclude_unset=True, status_code=201)
async def binder_made(team_id: int, data: S.TeamBinderCopyInput, db: Db, user: Viewer):
    """Write down that this member made a copy, and what was in it."""
    team, access = await _team_for(db, team_id, user, A.may_print_binder, write=True)
    await binder.made(db, team, access, user, data)
    result = await binder.read(db, team, access)
    await db.commit()
    return result
