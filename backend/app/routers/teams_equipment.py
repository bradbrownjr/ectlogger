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
from sqlalchemy import delete, func, select

from app import schemas as S
from app.models import TeamMemberEquipment, TeamStationConfig, TeamStationEquipment
from app.routers.teams_members import _member
from app.routers.teams_core import Db, Viewer
from app.teams import access as A
from app.teams.equipment import (
    EQUIPMENT_FIELDS, MAX_EQUIPMENT, changed_equipment_fields, equipment_problem, equipment_response,
    equipment_values, history_details, load_equipment, used_by_map,
)
from app.teams.history import record_team_history
from app.teams.members import check_version, now, require_member_rule
from app.teams.review import today_utc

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


async def _using(db, item, member):
    """The member's stations that use the item, in station order."""
    stations = (await db.scalars(select(TeamStationConfig).where(
        TeamStationConfig.membership_id == member.id).order_by(TeamStationConfig.id))).all()
    _, by_station = await load_equipment(db, [member.id])
    return used_by_map(stations, by_station).get(item.id, []), stations


async def _result(db, access, target, member, item):
    used, _ = await _using(db, item, member)
    return equipment_response(item, serial=A.may_see_member_equipment_serials(access, target), used_by=used)


def _check(values):
    problem = equipment_problem(values)
    if problem:
        raise HTTPException(422, problem)


@router.post("/{team_id}/members/{membership_id}/equipment", status_code=201, **RESPONSE)
async def add_equipment(team_id: int, membership_id: int, data: S.TeamEquipmentCreate, db: Db, user: Viewer):
    """Add an item to a member's list. category and make_model are required;
    serial, note and a reason (out-of-service items only) are optional. The
    confirmed date is today. At most MAX_EQUIPMENT items per member."""
    team, access, member, target = await _writable(db, team_id, membership_id, user)
    values = data.model_dump(exclude_unset=True)
    values.setdefault("status", "in_service")
    _check(values)
    count = await db.scalar(select(func.count(TeamMemberEquipment.id)).where(
        TeamMemberEquipment.membership_id == member.id))
    if count >= MAX_EQUIPMENT:
        raise HTTPException(422, f"A list holds up to {MAX_EQUIPMENT} items.")
    item = TeamMemberEquipment(membership_id=member.id, created_at=now(), created_by_id=user.id,
                               confirmed_on=today_utc(), version=1,
                               **{field: values.get(field) for field in EQUIPMENT_FIELDS})
    db.add(item)
    await db.flush()
    record_team_history(db, team.id, "membership.equipment_added", user, member, history_details(item))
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
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    for field in ("category", "make_model", "status"):
        if field in values and values[field] is None:
            raise HTTPException(422, f"{field} cannot be null.")
    after = {**equipment_values(item), **values}
    # Back in service: the old reason goes with the broken state, unless the
    # request sends one (which equipment_problem refuses).
    if after["status"] == "in_service" and "out_of_service_reason" not in values:
        after["out_of_service_reason"] = values["out_of_service_reason"] = None
    _check(after)
    changed = changed_equipment_fields(item, values)
    if changed:
        for field in changed:
            setattr(item, field, values[field])
        item.version += 1
        item.confirmed_on = today_utc()
        item.updated_at, item.updated_by_id = now(), user.id
        record_team_history(db, team.id, "membership.equipment_changed", user, member,
                            history_details(item, fields=changed))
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
    used, stations = await _using(db, item, member)
    if used and not data.unlink_stations:
        names = ", ".join(station["name"] for station in used)
        raise HTTPException(409, f"This item is used by {names}. Remove it from those stations first, or confirm "
                                 "that it can come off them.")
    details = history_details(item, **({"unlinked_stations": [s["name"] for s in used]} if used else {}))
    if used:
        await db.execute(delete(TeamStationEquipment).where(TeamStationEquipment.equipment_id == item.id))
        for station in stations:
            if station.id in {s["id"] for s in used}:
                station.version += 1
                station.updated_at, station.updated_by_id = now(), user.id
                record_team_history(db, team.id, "membership.station_updated", user, member,
                                    {"station_id": station.id, "fields": ["equipment"]})
    await db.delete(item)
    record_team_history(db, team.id, "membership.equipment_removed", user, member, details)
    await db.commit()
    return {"id": item_id}
