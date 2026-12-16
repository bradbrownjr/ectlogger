"""Saved roster views (roadmap M3-5; TEAM-MANAGEMENT-NOTES.md TM-04).

A view is a team's named roster question: one built-in view plus, optionally,
a station search stored as the JSON of schemas.TeamStationSearch, the schema
the station search endpoint itself reads. Nothing about a member is stored.

Who may list, save and change is in access.py (may_see_saved_views,
may_save_view, may_change_saved_view); routers/teams_saved_views.py is the
only writer. History rows (team.view_saved, view_changed, view_deleted) hold
the view's name only, never its question.
"""
from datetime import datetime, timezone

from sqlalchemy import func, select

from app import schemas as S
from app.models import TeamSavedView, User
from app.teams import access as A
from app.teams.people import account_label

MAX_VIEWS = 50


def now():
    return datetime.now(timezone.utc)


def name_key(name: str) -> str:
    """What makes two names the same: case does not count."""
    return name.casefold()


def search_json(search) -> str | None:
    """The question as stored: the shared schema's own JSON, or None."""
    return search.model_dump_json() if search is not None else None


def details(view, *, was: str | None = None) -> dict:
    """The history details: the view's name (and the old one on a rename)."""
    return {"name": view.name, **({"was": was} if was else {})}


async def view_count(db, team_id) -> int:
    return await db.scalar(select(func.count()).select_from(TeamSavedView).where(TeamSavedView.team_id == team_id))


async def name_taken(db, team_id, name, *, except_id=None) -> bool:
    query = select(TeamSavedView.id).where(TeamSavedView.team_id == team_id, TeamSavedView.name_key == name_key(name))
    if except_id is not None:
        query = query.where(TeamSavedView.id != except_id)
    return await db.scalar(query.limit(1)) is not None


async def team_views(db, team_id):
    """[(view, saver)] by name, then id; saver is None once the account is gone."""
    rows = (await db.execute(
        select(TeamSavedView, User).outerjoin(User, User.id == TeamSavedView.created_by_id)
        .where(TeamSavedView.team_id == team_id))).all()
    return sorted(rows, key=lambda row: (row[0].name_key, row[0].id))


def read_search(stored):
    """(search, needs_update). A stored search that no longer validates is read
    as no search and flagged, never dropped or rewritten on read: Save changes
    by someone who can change the view replaces it."""
    if not stored:
        return None, False
    try:
        return S.TeamStationSearch.model_validate_json(stored), False
    except ValueError:  # pydantic's ValidationError and bad JSON both
        return None, True


def view_response(view, saver, access) -> S.TeamSavedViewResponse:
    search, needs_update = read_search(view.search)
    return S.TeamSavedViewResponse(
        id=view.id, name=view.name, builtin=view.builtin, search=search, needs_update=needs_update,
        saved_by=account_label(saver), saved_at=view.created_at, updated_at=view.updated_at, version=view.version,
        can_change=A.may_change_saved_view(access, view.created_by_id),
    )


def touch(view, actor):
    view.version += 1
    view.updated_at = now()
    view.updated_by_id = actor.id
