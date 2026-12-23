"""A team's open actions (app/teams/open_actions.py;
TEAM-ACTIVATION-CALLOUTS.md 5.18).

Who may do what is access.py "OPEN ACTIONS". Writes take the team's write
lock and the action's version. Team history names the action by what it says,
which every reader of the list sees, and never how it was closed.
"""
from fastapi import APIRouter, HTTPException

from app import schemas as S
from app.models import TeamOpenAction
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams import open_actions as O
from app.teams.history import record_team_history
from app.teams.members import check_version
from app.teams.people import account_label

router = APIRouter()
ACTIONS = "/{team_id}/open-actions"
ACTION = ACTIONS + "/{action_id}"
NOT_FOUND = "Open action not found."


async def _action(db, team_id, action_id) -> TeamOpenAction:
    row = await db.get(TeamOpenAction, action_id)
    if row is None or row.team_id != team_id:
        raise HTTPException(404, NOT_FOUND)
    return row


def _about(row, **extra) -> dict:
    return {"action_id": row.id, "name": row.what, **extra}


@router.get(ACTIONS, response_model=S.OpenActionList)
async def list_open_actions(team_id: int, db: Db, user: Viewer):
    """Open actions, soonest due first, then closed ones, newest first. Every
    teammate reads them. A link is named only when the viewer may open it, and
    the holder only to directory viewers and the holder."""
    team, access = await _team_for(db, team_id, user, A.may_see_open_actions)
    rows = await O.responses(db, access, await O.team_actions(db, team.id))
    response = S.OpenActionList(open=[r for r in rows if r.closed_at is None],
                                closed=[r for r in rows if r.closed_at is not None],
                                may_add=A.may_manage_open_actions(access))
    await _support_read(db, access, user, team, "open actions", A.may_see_open_actions)
    return response


@router.get(ACTIONS + "/options", response_model=S.OpenActionOptions)
async def open_action_options(team_id: int, db: Db, user: Viewer):
    """What the form offers: the teammates who can have an action, and what it
    can link to that this person may open."""
    team, access = await _team_for(db, team_id, user, A.may_manage_open_actions)
    links = await O.readable_links(db, access)
    return S.OpenActionOptions(people=await O.teammates(db, team.id) if A.may_see_directory(access) else None,
                               links=sorted(links.values(), key=lambda link: (list(O.LINKS).index(link.kind),
                                                                              link.title.casefold(), link.id)))


@router.post(ACTIONS, response_model=S.OpenActionResponse, status_code=201)
async def add_open_action(team_id: int, data: S.OpenActionCreate, db: Db, user: Viewer):
    """Add an action. Team administrators, whole-team roster managers and library editors."""
    team, access = await _team_for(db, team_id, user, A.may_manage_open_actions, write=True)
    row = TeamOpenAction(team_id=team.id, created_at=O.now(), created_by_id=user.id,
                         created_by_label=account_label(user), version=1)
    await O.save(db, access, row, data.model_dump())
    db.add(row)
    await db.flush()
    record_team_history(db, team.id, "open_action.added", user, details=_about(row))
    await db.commit()
    return (await O.responses(db, access, [row]))[0]


@router.patch(ACTION, response_model=S.OpenActionResponse)
async def update_open_action(team_id: int, action_id: int, data: S.OpenActionUpdate, db: Db, user: Viewer):
    """Change the supplied fields. Once closed, only the retest date and result."""
    team, access = await _team_for(db, team_id, user, A.may_manage_open_actions, write=True)
    row = await _action(db, team.id, action_id)
    check_version(row, data.version)
    changed = await O.save(db, access, row, data.model_dump(exclude_unset=True, exclude={"version"}))
    if changed:
        row.version += 1
        record_team_history(db, team.id, "open_action.changed", user, details=_about(row, fields=changed))
    await db.commit()
    return (await O.responses(db, access, [row]))[0]


@router.post(ACTION + "/close", response_model=S.OpenActionResponse)
async def close_open_action(team_id: int, action_id: int, data: S.OpenActionClose, db: Db, user: Viewer):
    """Close an action, saying how. Whoever may change it, or the person who
    has it. What it links to is not changed."""
    team, access = await _team_for(db, team_id, user, A.may_see_open_actions, write=True)
    row = await _action(db, team.id, action_id)
    if not A.may_close_open_action(access, row):
        if row.closed_at is not None and (A.may_manage_open_actions(access) or A.has_open_action(access, row)):
            raise HTTPException(409, "This action is already closed. Reload to see how.")
        raise HTTPException(403, "Only the person who has this action, or team staff who keep the list, can close it.")
    check_version(row, data.version)
    O.close(row, data.how, user)
    record_team_history(db, team.id, "open_action.closed", user, details=_about(row))
    await db.commit()
    return (await O.responses(db, access, [row]))[0]
