"""A team's post offices for mail with no internet (app/teams/post_offices.py)."""
from fastapi import APIRouter

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams import post_offices

router = APIRouter()


@router.get("/{team_id}/post-offices", response_model=S.TeamPostOfficesResponse)
async def read_post_offices(team_id: int, db: Db, user: Viewer):
    """The team's stations, and its nodes in the order to try them."""
    team, access = await _team_for(db, team_id, user, A.may_see_radio_plans)
    result = await post_offices.read(db, team, access)
    await _support_read(db, access, user, team, "post offices", A.may_see_radio_plans)
    return result


@router.put("/{team_id}/post-offices", response_model=S.TeamPostOfficesResponse)
async def save_post_offices(team_id: int, data: S.TeamPostOfficesUpdate, db: Db, user: Viewer):
    """Replace the lists."""
    team, access = await _team_for(db, team_id, user, A.may_edit_radio_plans, write=True)
    await post_offices.save(db, team, user, data)
    result = await post_offices.read(db, team, access)
    await db.commit()
    return result
