"""The team's own history: who changed what, newest first (6.1, 8)."""
import json
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app import schemas as S
from app.models import TeamHistory, TeamMemberProfile, TeamMembership, User
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams.people import display_callsign, display_name

router = APIRouter()


def _details(access, row):
    """A support administrator reads neither the team's drafts nor its staff
    items (access.may_read_library_item, may_see_radio_plan_drafts), and a row
    doesn't say which kind it is about, so none of these rows names one."""
    details = json.loads(row.details) if row.details else None
    if isinstance(details, dict) and not A.may_see_history_titles(access):
        # A handover lists the library items it moved, by title.
        hidden = ("title", "name") if row.action.startswith(("library.", "radio_plan.")) else \
            ("library",) if row.action == "membership.handed_over" else ()
        details = {key: value for key, value in details.items() if key not in hidden}
    return details


def _member(membership, user, profile, row):
    """Who the entry is about: the record's current name and callsign while it
    exists, else the label copied onto the row."""
    if membership is not None:
        return {"id": membership.id, "name": display_name(membership, user, profile),
                "callsign": display_callsign(membership, user, profile)}
    if row.subject_label:
        return {"id": None, "name": row.subject_label, "callsign": None}
    return None


@router.get("/{team_id}/history", response_model=S.TeamHistoryResponse)
async def team_history(
    team_id: int, db: Db, user: Viewer,
    before_id: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    membership_id: Annotated[int | None, Query(ge=1)] = None,
):
    """One page of the team's history, newest first. Pass `before_id` (the
    previous page's next_before_id) for the next older page; `membership_id`
    keeps one record's entries. Details are returned as stored; they hold
    ids, field names and counts, never contact values."""
    team, access = await _team_for(db, team_id, user, A.may_see_history)
    statement = (
        select(TeamHistory, TeamMembership, User, TeamMemberProfile)
        .outerjoin(TeamMembership, TeamMembership.id == TeamHistory.membership_id)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamHistory.team_id == team.id)
    )
    if before_id is not None:
        statement = statement.where(TeamHistory.id < before_id)
    if membership_id is not None:
        statement = statement.where(TeamHistory.membership_id == membership_id)
    # One extra row says whether an older page exists.
    rows = (await db.execute(statement.order_by(TeamHistory.id.desc()).limit(limit + 1))).all()
    page = rows[:limit]
    entries = [{
        "id": row.id, "created_at": row.created_at, "action": row.action, "actor_label": row.actor_label,
        "member": _member(membership, account, profile, row),
        "details": _details(access, row),
    } for row, membership, account, profile in page]
    await _support_read(db, access, user, team, "history", A.may_see_history)
    return {"entries": entries, "next_before_id": page[-1][0].id if len(rows) > limit else None}
