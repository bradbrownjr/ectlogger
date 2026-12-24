"""Activities planned ahead: list, plan, change, cancel and start
(app/teams/planned.py)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Query

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_tag_boards import _commit_and_broadcast
from app.teams import access as A
from app.teams import planned, planned_answers
from app.teams import tag_boards as boards

router = APIRouter(prefix="/{team_id}/planned-activities")


async def _plan_for(db, team_id, planned_id, user, *, write=False):
    team, access = await _team_for(db, team_id, user, A.may_see_tag_boards, write=write)
    return access, await planned.get_plan(db, team.id, planned_id)


async def _current(db, team_id, user):
    """The viewer's access, with each series' next date made."""
    _, access = await _team_for(db, team_id, user, A.may_see_tag_boards)
    if not access.archived and await planned.needs_roll(db, team_id):
        _, access = await _team_for(db, team_id, user, A.may_see_tag_boards, write=True)
        await planned.roll(db, access)
        await db.commit()
    return access


async def _changed(db, access):
    """Make the next date if one is due, commit, and have open lists read again."""
    from app.main import tag_list_manager
    await planned.roll(db, access)
    await db.commit()
    await tag_list_manager.broadcast(
        dict(type="tag_boards_changed", timestamp=datetime.now(timezone.utc).isoformat()), access.team_id)


async def _answer(db, access, plan):
    result = (await planned.responses(db, access, [plan]))[0]
    await _changed(db, access)
    return result


# ========== READS ==========

@router.get("", response_model=S.TeamPlannedList)
async def list_plans(team_id: int, db: Db, user: Viewer):
    """What is coming up, soonest first."""
    return await planned.list_plans(db, await _current(db, team_id, user))


@router.get("/{planned_id}", response_model=S.TeamPlannedDetail)
async def read_plan(team_id: int, planned_id: int, db: Db, user: Viewer):
    """One planned activity, and the open activity its address leads to."""
    access = await _current(db, team_id, user)
    return await planned.detail(db, access, await planned.get_plan(db, team_id, planned_id))


@router.get("/{planned_id}/code", response_model=S.TeamTagBoardCode)
async def plan_code(team_id: int, planned_id: int, db: Db, user: Viewer):
    """Its address and QR code, to print before the day."""
    access, plan = await _plan_for(db, team_id, planned_id, user)
    return planned.code(access, plan)


# ========== WRITES ==========

@router.post("", response_model=S.TeamPlannedResponse, status_code=201)
async def plan_activity(team_id: int, data: S.TeamPlannedFields, db: Db, user: Viewer):
    """Plan an activity, once or repeating."""
    _, access = await _team_for(db, team_id, user, A.may_plan_activity, write=True)
    return await _answer(db, access, await planned.plan_activity(db, access, user, data))


@router.put("/{planned_id}", response_model=S.TeamPlannedResponse)
async def change_plan(team_id: int, planned_id: int, data: S.TeamPlannedChange, db: Db, user: Viewer):
    """Change one date, or that date and every later one."""
    access, plan = await _plan_for(db, team_id, planned_id, user, write=True)
    await planned.change_plan(db, access, plan, user, data)
    return await _answer(db, access, plan)


@router.post("/{planned_id}/cancel", response_model=S.TeamPlannedResponse)
async def cancel_plan(team_id: int, planned_id: int, data: S.TeamPlannedCancel, db: Db, user: Viewer):
    """Cancel one date, or that date and every later one."""
    access, plan = await _plan_for(db, team_id, planned_id, user, write=True)
    await planned.cancel_plan(db, access, plan, user, data)
    return await _answer(db, access, plan)


@router.post("/{planned_id}/restore", response_model=S.TeamPlannedResponse)
async def restore_plan(team_id: int, planned_id: int, data: S.TeamPlannedVersion, db: Db, user: Viewer):
    """Put back a cancelled date."""
    access, plan = await _plan_for(db, team_id, planned_id, user, write=True)
    await planned.restore_plan(db, access, plan, user, data)
    return await _answer(db, access, plan)


@router.delete("/{planned_id}", status_code=204)
async def remove_plan(team_id: int, planned_id: int, db: Db, user: Viewer, version: int = Query(ge=1)):
    """Take a date that passed without being started off the list."""
    access, plan = await _plan_for(db, team_id, planned_id, user, write=True)
    await planned.remove_plan(db, access, plan, user, version)
    await _changed(db, access)


@router.put("/{planned_id}/answer", response_model=S.TeamPlannedDetail)
async def answer_plan(team_id: int, planned_id: int, data: S.TeamPlannedAnswerInput, db: Db, user: Viewer):
    """Say whether you are coming, or take it back. It is not attendance."""
    access, plan = await _plan_for(db, team_id, planned_id, user, write=True)
    await planned_answers.answer(db, access, plan, data.answer)
    result = await planned.detail(db, access, plan)
    await _changed(db, access)
    return result


@router.post("/{planned_id}/start", response_model=S.TeamTagBoardHeader)
async def start_plan(team_id: int, planned_id: int, data: S.TeamPlannedStart, db: Db, user: Viewer):
    """Start it now. Whoever does runs it. The conflict is the one for starting any activity."""
    access, plan = await _plan_for(db, team_id, planned_id, user, write=True)
    board, opened = await planned.start_plan(db, access, plan, user, data.seen_open_ids)
    if opened:
        await planned.roll(db, access)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board, meetings=opened)
    return result
