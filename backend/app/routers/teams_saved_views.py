"""A team's saved roster views (app/teams/saved_views.py; roadmap M3-5).

The list is its own read, not part of the roster response: the roster answer is
shared with members and the teammate directory, and only roster staff use
views. A team that never saved one gets an empty list and an unchanged page.

Every read goes through access.may_see_saved_views (a support administrator's
read is logged). Saving goes through access.may_save_view under the team's
write lock; changing or deleting through access.may_change_saved_view (whoever
saved it, or a team administrator) at the view's version (409 otherwise). A
view of another team answers 404. The stored search is validated by
schemas.TeamStationSearch, the schema the station search reads.

History rows name the view only, never the question it asks.
"""
from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import schemas as S
from app.models import TeamSavedView
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams import saved_views as V
from app.teams.history import record_team_history
from app.teams.members import check_version

router = APIRouter()

NOT_FOUND = "View not found."
NAME_TAKEN = "This team already has a view with that name."
LIMIT_REACHED = f"A team can keep {V.MAX_VIEWS} saved views. Delete one first."


async def _view(db, team_id, view_id) -> TeamSavedView:
    view = await db.scalar(select(TeamSavedView).where(TeamSavedView.id == view_id, TeamSavedView.team_id == team_id))
    if view is None:
        raise HTTPException(404, NOT_FOUND)
    return view


async def _changeable(db, team_id, view_id, user):
    """The view, if this viewer may change it: 403 otherwise (a roster staff
    member who did not save it and does not administer the team)."""
    team, access = await _team_for(db, team_id, user, A.may_save_view, write=True)
    view = await _view(db, team.id, view_id)
    if not A.may_change_saved_view(access, view.created_by_id):
        raise HTTPException(403, "Only whoever saved this view, or a team administrator, can change it.")
    return team, access, view


async def _response(db, access, view) -> S.TeamSavedViewResponse:
    rows = await V.team_views(db, view.team_id)
    saver = next((s for v, s in rows if v.id == view.id), None)
    return V.view_response(view, saver, access)


async def _commit(db):
    try:
        await db.commit()
    except IntegrityError as exc:  # the unique name: two saves at the same moment
        await db.rollback()
        raise HTTPException(409, NAME_TAKEN) from exc


@router.get("/{team_id}/roster/views", response_model=S.TeamSavedViewList)
async def list_views(team_id: int, db: Db, user: Viewer):
    """Roster staff: the team's saved views by name, each with its question,
    who saved it and whether this viewer may change it. Members, teammates,
    section leadership and strangers get 403 (404 for a hidden team)."""
    team, access = await _team_for(db, team_id, user, A.may_see_saved_views)
    response = S.TeamSavedViewList(
        views=[V.view_response(view, saver, access) for view, saver in await V.team_views(db, team.id)],
        may_save=A.may_save_view(access), limit=V.MAX_VIEWS)
    await _support_read(db, access, user, team, "saved roster views", A.may_see_saved_views)
    return response


@router.post("/{team_id}/roster/views", response_model=S.TeamSavedViewResponse, status_code=201)
async def save_view(team_id: int, data: S.TeamSavedViewCreate, db: Db, user: Viewer):
    """Save a view: name (unique in the team, case aside), builtin (a roster
    chip id) and optionally search (a TeamStationSearch). 409 for a taken
    name, 422 for a search the station search would refuse, 400 at the limit."""
    team, access = await _team_for(db, team_id, user, A.may_save_view, write=True)
    if await V.view_count(db, team.id) >= V.MAX_VIEWS:
        raise HTTPException(400, LIMIT_REACHED)
    if await V.name_taken(db, team.id, data.name):
        raise HTTPException(409, NAME_TAKEN)
    view = TeamSavedView(team_id=team.id, name=data.name, name_key=V.name_key(data.name), builtin=data.builtin,
                         search=V.search_json(data.search), created_at=V.now(), created_by_id=user.id, version=1)
    db.add(view)
    await db.flush()
    record_team_history(db, team.id, "team.view_saved", user, details=V.details(view))
    await _commit(db)
    return await _response(db, access, view)


@router.patch("/{team_id}/roster/views/{view_id}", response_model=S.TeamSavedViewResponse)
async def change_view(team_id: int, view_id: int, data: S.TeamSavedViewUpdate, db: Db, user: Viewer):
    """Rename a view or change its question at its version (409 otherwise).
    Send only what changes; search null clears the search."""
    team, access, view = await _changeable(db, team_id, view_id, user)
    check_version(view, data.version)
    sent = data.model_fields_set
    was, builtin, search = view.name, view.builtin, view.search
    if "name" in sent and data.name != view.name:
        if await V.name_taken(db, team.id, data.name, except_id=view.id):
            raise HTTPException(409, NAME_TAKEN)
        view.name, view.name_key = data.name, V.name_key(data.name)
    if "builtin" in sent:
        view.builtin = data.builtin
    if "search" in sent:
        view.search = V.search_json(data.search)
    if (view.name, view.builtin, view.search) == (was, builtin, search):
        return await _response(db, access, view)  # nothing changed: no new version, no history row
    V.touch(view, user)
    record_team_history(db, team.id, "team.view_changed", user, details=V.details(view, was=was if was != view.name else None))
    await _commit(db)
    return await _response(db, access, view)


@router.delete("/{team_id}/roster/views/{view_id}", status_code=204)
async def delete_view(team_id: int, view_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Delete a view at its version (409 otherwise). A link to it then opens All."""
    team, access, view = await _changeable(db, team_id, view_id, user)
    check_version(view, data.version)
    record_team_history(db, team.id, "team.view_deleted", user, details=V.details(view))
    await db.delete(view)
    await db.commit()
