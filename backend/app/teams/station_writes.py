"""Transaction-local station writes shared by edits and imports."""
from fastapi import HTTPException
from sqlalchemy import delete, select, update

from app.models import (TeamExternalKey, TeamMemberEquipment, TeamStationCombination, TeamStationConfig,
                        TeamStationEquipment, TeamStationTest)
from app.teams.history import record_team_history
from app.teams.members import now
from app.teams.stations import (COMBINATION_FIELDS, STATION_FIELDS, changed_fields, combination_key,
                                combination_problem, combination_values, stored_value)

NOT_ON_STATION = "A combination is not on this station."
NOT_ON_LIST = "An item is not on this member's equipment list."


async def _check_items(db, member, item_ids) -> list:
    """The ids as a list of each once, in the order sent; 422 when any is not
    on this member's own equipment list (another member's, or none)."""
    ids = list(dict.fromkeys(item_ids))
    if ids:
        found = set((await db.scalars(select(TeamMemberEquipment.id).where(
            TeamMemberEquipment.membership_id == member.id, TeamMemberEquipment.id.in_(ids)))).all())
        if found != set(ids):
            raise HTTPException(422, NOT_ON_LIST)
    return ids


async def _apply_items(db, station, ids) -> bool:
    """Make the station's items `ids` (checked by _check_items): link the new
    ones, unlink those left out. True when anything changed."""
    links = (await db.scalars(select(TeamStationEquipment).where(
        TeamStationEquipment.station_id == station.id))).all()
    have = {link.equipment_id: link for link in links}
    changed = False
    for item_id in ids:
        if item_id not in have:
            db.add(TeamStationEquipment(station_id=station.id, equipment_id=item_id))
            changed = True
    for item_id, link in have.items():
        if item_id not in ids:
            await db.delete(link)
            changed = True
    return changed


# ========== COMBINATIONS (inside the station edit) ==========

def _check_combinations(incoming, existing_ids):
    """422 for the first combination that breaks a rule, before anything is written."""
    keys, kept = set(), set()
    for entry in incoming:
        problem = combination_problem(entry)
        if problem:
            raise HTTPException(422, problem)
        key = combination_key(entry)
        if key in keys:
            raise HTTPException(422, "A combination is listed twice.")
        keys.add(key)
        if entry.get("id") is not None:
            if entry["id"] not in existing_ids or entry["id"] in kept:
                raise HTTPException(422, NOT_ON_STATION)
            kept.add(entry["id"])


async def _apply_combinations(db, station, incoming) -> bool:
    """Make the station's combinations the incoming list: keep (and change)
    those named by id, add the rest, remove any left out. A removed
    combination's tests stay in the station's history, no longer pointing
    at it (SQLite here does not apply ON DELETE SET NULL). True when
    anything changed."""
    existing = (await db.scalars(select(TeamStationCombination).where(
        TeamStationCombination.station_id == station.id).order_by(TeamStationCombination.id))).all()
    by_id = {row.id: row for row in existing}
    _check_combinations(incoming, set(by_id))
    changed = False
    kept = set()
    for entry in incoming:
        values = {field: entry.get(field) for field in COMBINATION_FIELDS}
        if entry.get("id") is None:
            db.add(TeamStationCombination(station_id=station.id, created_at=now(), **values))
            changed = True
            continue
        row = by_id[entry["id"]]
        kept.add(row.id)
        if combination_values(row) != values:
            for field, value in values.items():
                setattr(row, field, value)
            changed = True
    for row in existing:
        if row.id not in kept:
            await db.execute(update(TeamStationTest).where(TeamStationTest.combination_id == row.id)
                             .values(combination_id=None))
            await db.delete(row)
            changed = True
    return changed


async def add_station(db, team, member, data, user):
    values = data.model_dump(exclude_unset=True)
    combinations = values.pop("combinations", None) or []
    if any(entry.get("id") is not None for entry in combinations):
        raise HTTPException(422, NOT_ON_STATION)
    _check_combinations(combinations, set())
    item_ids = await _check_items(db, member, values.pop("item_ids", None) or [])
    station = TeamStationConfig(membership_id=member.id, status="reported", created_at=now(), created_by_id=user.id,
                                bands="[]", modes="[]", power_sources="[]", version=1)
    for field in STATION_FIELDS:
        if field in values:
            setattr(station, field, stored_value(field, values[field]))
    db.add(station)
    await db.flush()
    if combinations:
        await _apply_combinations(db, station, combinations)
    if item_ids:
        await _apply_items(db, station, item_ids)
    fields = ([f for f in STATION_FIELDS if f in values] + (["combinations"] if combinations else [])
              + (["equipment"] if item_ids else []))
    record_team_history(db, team.id, "membership.station_added", user, member,
                        {"station_id": station.id, "fields": fields})
    return station


async def change_station(db, team, member, station, data, user):
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    for field in ("kind", "name", "bands", "modes", "power_sources", "combinations", "item_ids"):
        if field in values and values[field] is None:
            raise HTTPException(422, f"{field} cannot be null.")
    combinations = values.pop("combinations", None)
    item_ids = values.pop("item_ids", None)
    if item_ids is not None:
        item_ids = await _check_items(db, member, item_ids)
    changed = changed_fields(station, values)
    for field in changed:
        setattr(station, field, stored_value(field, values[field]))
    if combinations is not None and await _apply_combinations(db, station, combinations):
        changed.append("combinations")
    if item_ids is not None and await _apply_items(db, station, item_ids):
        changed.append("equipment")
    if not changed:
        return False
    station.version += 1
    station.updated_at, station.updated_by_id = now(), user.id
    record_team_history(db, team.id, "membership.station_updated", user, member,
                        {"station_id": station.id, "fields": changed})
    return True


async def remove_station(db, team, member, station, user):
    await db.execute(delete(TeamStationTest).where(TeamStationTest.station_id == station.id))
    await db.execute(delete(TeamStationCombination).where(TeamStationCombination.station_id == station.id))
    await db.execute(delete(TeamStationEquipment).where(TeamStationEquipment.station_id == station.id))
    await db.execute(delete(TeamExternalKey).where(
        TeamExternalKey.team_id == team.id, TeamExternalKey.kind == "station", TeamExternalKey.record_id == station.id))
    await db.delete(station)
    record_team_history(db, team.id, "membership.station_removed", user, member, {"station_id": station.id})
