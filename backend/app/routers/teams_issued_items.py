"""Issued items on a member record: add, change, mark returned, remove
(app/teams/issued_items.py; TEAM-ROSTER-DATA-POINTS.md sections 2 to 4).

Changed only by roster staff over the record (access.may_manage_issued_items);
the member page lists them (members.py::member_response) to staff and to the
member on their own record. Each route takes the record's version, as every
Staff tab action does, and moves it.

History rows name the kind only, never the size, number or note.
"""
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app import schemas as S
from app.models import TeamIssuedItem
from app.routers.teams_core import Db, Viewer
from app.routers.teams_members import _member
from app.teams import access as A
from app.teams.history import record_team_history
from app.teams.issued_items import (
    add_item, change_item, history_details, item_problem, item_response, item_values,
)
from app.teams.members import bump_membership, check_version, now, require_member_rule

router = APIRouter()


async def _managed(db, team_id, membership_id, user, version):
    team, access, member, _, _, target = await _member(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_manage_issued_items)
    check_version(member, version)
    return team, member


async def _item(db, member, item_id):
    item = await db.scalar(select(TeamIssuedItem).where(
        TeamIssuedItem.id == item_id, TeamIssuedItem.membership_id == member.id))
    if item is None:
        raise HTTPException(404, "Item not found.")
    return item


def _check(kind, values):
    problem = item_problem(kind, values)
    if problem:
        raise HTTPException(422, problem)


def _result(item, member):
    return {"item": item_response(item, notes=True), "version": member.version}


@router.post("/{team_id}/members/{membership_id}/issued-items", status_code=201, response_model=S.TeamIssuedItemResult)
async def add_issued_item(team_id: int, membership_id: int, data: S.TeamIssuedItemCreate, db: Db, user: Viewer):
    """Record an item issued to a member. Request: the record's version, the
    kind, and any of name (required for other), size (shirt, vest, helmet),
    number (ID badge, door access), issued_on, returned_on and note. An issue
    date left out stays unknown. Response: the item and the record's new version."""
    team, member = await _managed(db, team_id, membership_id, user, data.version)
    values = data.model_dump(exclude={"version", "kind"}, exclude_none=True)
    _check(data.kind, values)
    item = add_item(db, member, data.kind, values, user, now())
    await db.flush()
    record_team_history(db, team.id, "membership.item_issued", user, member, history_details(item))
    await db.commit()
    return _result(item, member)


@router.patch("/{team_id}/members/{membership_id}/issued-items/{item_id}", response_model=S.TeamIssuedItemResult)
async def change_issued_item(team_id: int, membership_id: int, item_id: int, data: S.TeamIssuedItemUpdate,
                             db: Db, user: Viewer):
    """Change an item's fields at the record's version. A field sent as null
    is cleared; one left out stays. The kind does not change."""
    team, member = await _managed(db, team_id, membership_id, user, data.version)
    item = await _item(db, member, item_id)
    values = data.model_dump(exclude={"version"}, exclude_unset=True)
    _check(item.kind, {**item_values(item), **values})
    if change_item(db, member, item, values, user, now()):
        record_team_history(db, team.id, "membership.item_changed", user, member, history_details(item))
        await db.commit()
    return _result(item, member)


@router.post("/{team_id}/members/{membership_id}/issued-items/{item_id}/return", response_model=S.TeamIssuedItemResult)
async def return_issued_item(team_id: int, membership_id: int, item_id: int, data: S.TeamIssuedItemReturn,
                             db: Db, user: Viewer):
    """Mark an item returned on a date. The item stays on the record."""
    team, member = await _managed(db, team_id, membership_id, user, data.version)
    item = await _item(db, member, item_id)
    if item.returned_on is not None:
        raise HTTPException(409, "This item was already returned.")
    _check(item.kind, {**item_values(item), "returned_on": data.returned_on})
    change_item(db, member, item, {"returned_on": data.returned_on}, user, now())
    record_team_history(db, team.id, "membership.item_returned", user, member, history_details(item))
    await db.commit()
    return _result(item, member)


@router.delete("/{team_id}/members/{membership_id}/issued-items/{item_id}", response_model=S.TeamIssuedItemResult)
async def remove_issued_item(team_id: int, membership_id: int, item_id: int, data: S.TeamVersion,
                             db: Db, user: Viewer):
    """Remove an item recorded by mistake. An item that came back is marked
    returned instead, so the record keeps it."""
    team, member = await _managed(db, team_id, membership_id, user, data.version)
    item = await _item(db, member, item_id)
    details = history_details(item)
    await db.delete(item)
    bump_membership(member, user)
    record_team_history(db, team.id, "membership.item_removed", user, member, details)
    await db.commit()
    return {"version": member.version}
