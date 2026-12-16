"""Transaction-local writes shared by member equipment edits and imports."""
from fastapi import HTTPException
from sqlalchemy import delete, func, select

from app.models import TeamExternalKey, TeamMemberEquipment, TeamStationConfig, TeamStationEquipment
from app.teams.equipment import (
    EQUIPMENT_FIELDS, MAX_EQUIPMENT, changed_equipment_fields, equipment_problem, equipment_values,
    history_details, load_equipment, used_by_map,
)
from app.teams.history import record_team_history
from app.teams.members import now
from app.teams.review import today_utc


async def stations_using(db, item, member):
    """The member's stations that use the item, in station order."""
    stations = (await db.scalars(select(TeamStationConfig).where(
        TeamStationConfig.membership_id == member.id).order_by(TeamStationConfig.id))).all()
    _, by_station = await load_equipment(db, [member.id])
    return used_by_map(stations, by_station).get(item.id, []), stations


def _check(values):
    problem = equipment_problem(values)
    if problem:
        raise HTTPException(422, problem)


def create_values(data):
    values = data.model_dump(exclude_unset=True)
    values.setdefault("status", "in_service")
    _check(values)
    return values


async def add_item(db, team, member, data, user, *, limit=MAX_EQUIPMENT):
    values = create_values(data)
    count = await db.scalar(select(func.count(TeamMemberEquipment.id)).where(
        TeamMemberEquipment.membership_id == member.id))
    if count >= limit:
        raise HTTPException(422, f"A list holds up to {limit} items.")
    item = TeamMemberEquipment(membership_id=member.id, created_at=now(), created_by_id=user.id,
                               confirmed_on=today_utc(), version=1,
                               **{field: values.get(field) for field in EQUIPMENT_FIELDS})
    db.add(item)
    await db.flush()
    record_team_history(db, team.id, "membership.equipment_added", user, member, history_details(item))
    return item


def update_values(item, data):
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
    return values


def change_item(db, team, member, item, values, user):
    changed = changed_equipment_fields(item, values)
    if changed:
        for field in changed:
            setattr(item, field, values[field])
        item.version += 1
        item.confirmed_on = today_utc()
        item.updated_at, item.updated_by_id = now(), user.id
        record_team_history(db, team.id, "membership.equipment_changed", user, member,
                            history_details(item, fields=changed))
    return changed


async def remove_item(db, team, member, item, user, *, unlink_stations=False):
    used, stations = await stations_using(db, item, member)
    if used and not unlink_stations:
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
    # External keys point into several tables and cannot cascade on item deletion.
    await db.execute(delete(TeamExternalKey).where(
        TeamExternalKey.team_id == team.id, TeamExternalKey.kind == "equipment", TeamExternalKey.record_id == item.id))
    await db.delete(item)
    record_team_history(db, team.id, "membership.equipment_removed", user, member, details)
