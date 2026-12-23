"""Guided setup, the hint catalog and the decision log (5.20)."""
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams.decisions import list_decisions
from app.teams.hints import CATALOG_VERSION, hint_response, team_hints
from app.teams.setup import BACKUP_LEADER_TITLE, backup_leader, dismiss, mark_step, setup_state

router = APIRouter()


async def _response(db, team, access):
    return dict(
        **await setup_state(db, team.id), may_change=A.may_change_setup(access), my_membership_id=access.membership_id,
        backup=await backup_leader(db, team.id), backup_title=BACKUP_LEADER_TITLE,
    )


@router.get("/{team_id}/setup", response_model=S.TeamSetupResponse)
async def get_setup(team_id: int, db: Db, user: Viewer):
    """The team's progress through Setup and its backup leader. Team
    administrators only; may_change is false on an archived team."""
    team, access = await _team_for(db, team_id, user, A.may_see_setup)
    return await _response(db, team, access)


@router.put("/{team_id}/setup/steps/{step}", response_model=S.TeamSetupResponse)
async def set_step(
    team_id: int, step: Literal["backup_leader", "appointment", "programs", "names", "access", "training"],
    data: S.TeamSetupStepUpdate, db: Db, user: Viewer,
):
    """Record one step as done or skipped. It saves no team data."""
    team, access = await _team_for(db, team_id, user, A.may_change_setup, write=True)
    await mark_step(db, team.id, step, data.status, user)
    await db.commit()
    return await _response(db, team, access)


@router.post("/{team_id}/setup/dismiss", status_code=204)
async def dismiss_setup(team_id: int, db: Db, user: Viewer):
    """Stop offering Setup on the team page, for every administrator."""
    team, _ = await _team_for(db, team_id, user, A.may_change_setup, write=True)
    await dismiss(db, team.id, user)
    await db.commit()
    return Response(status_code=204)


@router.get("/{team_id}/hints", response_model=S.TeamHintList)
async def get_hints(team_id: int, db: Db, user: Viewer):
    """The hints for the team's programs and country; none without a program."""
    team, access = await _team_for(db, team_id, user, A.may_see_decisions)
    await _support_read(db, access, user, team, "hints", A.may_see_decisions)
    return {"catalog_version": CATALOG_VERSION, "hints": [hint_response(hint) for hint in team_hints(team)]}


@router.get("/{team_id}/decisions", response_model=S.TeamDecisionList)
async def get_decisions(
    team_id: int, db: Db, user: Viewer,
    before_id: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """One page of the decision log, newest first. Nothing changes or removes
    an entry."""
    team, access = await _team_for(db, team_id, user, A.may_see_decisions)
    entries, next_before_id = await list_decisions(db, team.id, before_id, limit)
    await _support_read(db, access, user, team, "decisions", A.may_see_decisions)
    return {"entries": entries, "next_before_id": next_before_id}
