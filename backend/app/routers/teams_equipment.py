"""A member's personal equipment: add, change and remove an item
(app/teams/equipment.py; TEAM-MANAGEMENT-NOTES.md 5.9).

Read and changed like stations (access.may_see_member_equipment and
may_change_member_equipment): the member on their own record and roster staff over
it. The member page lists a record's items (members.py::member_response);
which stations use an item is set from the station (item_ids on the station
routes), not here. Each item carries its own version, as a station does.

History rows name the category and the make and model, and the fields
changed; never the serial, the note or the reason.

Removing an item a station uses is refused with 409 naming the stations,
unless the request says unlink_stations: true. Refusing by default keeps a
removal from quietly changing a station (its setup, its test readiness and
its "taken from" lines all depend on its items); the flag is one confirmed
request instead of making the member edit every station first, which would
be a lot of friction for a radio that moved to another one.
"""
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app import schemas as S
from app.models import TeamMemberEquipment
from app.routers.teams_members import _member
from app.routers.teams_core import Db, Viewer
from app.teams import access as A
from app.teams.equipment import MAX_EQUIPMENT, equipment_response
from app.teams.equipment_writes import add_item, change_item, remove_item, stations_using, update_values
from app.teams.members import check_version, require_member_rule

router = APIRouter()

RESPONSE = dict(response_model=S.TeamEquipmentResponse, response_model_exclude_unset=True)


async def _writable(db, team_id, membership_id, user):
    """The record, if this viewer may change its equipment; 403 otherwise."""
    team, access, member, _, _, target = await _member(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_change_member_equipment)
    return team, access, member, target


async def _item(db, member, item_id):
    item = await db.scalar(select(TeamMemberEquipment).where(
        TeamMemberEquipment.id == item_id, TeamMemberEquipment.membership_id == member.id))
    if item is None:
        raise HTTPException(404, "Item not found.")
    return item


async def _result(db, access, target, member, item):
    used, _ = await stations_using(db, item, member)
    return equipment_response(item, serial=A.may_see_member_equipment_serials(access, target), used_by=used)


@router.post("/{team_id}/members/{membership_id}/equipment", status_code=201, **RESPONSE)
async def add_equipment(team_id: int, membership_id: int, data: S.TeamEquipmentCreate, db: Db, user: Viewer):
    """Add an item to a member's list. category and make_model are required;
    serial, note and a reason (out-of-service items only) are optional. The
    confirmed date is today. At most MAX_EQUIPMENT items per member."""
    team, access, member, target = await _writable(db, team_id, membership_id, user)
    item = await add_item(db, team, member, data, user, limit=MAX_EQUIPMENT)
    await db.commit()
    return await _result(db, access, target, member, item)


@router.patch("/{team_id}/members/{membership_id}/equipment/{item_id}", **RESPONSE)
async def change_equipment(team_id: int, membership_id: int, item_id: int, data: S.TeamEquipmentUpdate,
                           db: Db, user: Viewer):
    """Change an item at the version the editor saw (409 if it changed
    since). A field sent as null is cleared (category, make_model and status
    cannot be). Putting an item back in service clears its reason. Saving a
    change sets the confirmed date to today."""
    team, access, member, target = await _writable(db, team_id, membership_id, user)
    item = await _item(db, member, item_id)
    check_version(item, data.version)
    if change_item(db, team, member, item, update_values(item, data), user):
        await db.commit()
    return await _result(db, access, target, member, item)


@router.delete("/{team_id}/members/{membership_id}/equipment/{item_id}")
async def remove_equipment(team_id: int, membership_id: int, item_id: int, data: S.TeamEquipmentRemove,
                           db: Db, user: Viewer):
    """Remove an item at the version the editor saw. An item a station uses
    is refused with 409 naming the stations; with unlink_stations true it is
    taken off each of them first (each station's version moves, so its
    setup, its test readiness and its lines are read again)."""
    team, _, member, _ = await _writable(db, team_id, membership_id, user)
    item = await _item(db, member, item_id)
    check_version(item, data.version)
    await remove_item(db, team, member, item, user, unlink_stations=data.unlink_stations)
    await db.commit()
    return {"id": item_id}
