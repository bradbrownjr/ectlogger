"""Import member stations and their equipment links."""
import json
from dataclasses import dataclass

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from app import schemas as S
from app.models import (TeamExternalKey, TeamImportRow, TeamMemberEquipment, TeamMembership,
                        TeamStationConfig, TeamStationEquipment, TeamStationCombination, TeamStationTest)
from app.teams import access as A, stations as T, station_writes as W
from app.teams.imports import rows as R
from app.teams.imports.equipment import _csv, _dependency, _issue, decide
from app.teams.imports.targets import TARGETS as MEMBER_TARGETS, TEMPLATE_MARKER, Target
from app.teams.members import load_team_targets, now

record_column = TeamImportRow.record_id
TARGETS = {t.key: t for t in (
    Target("member_key", "Member key", "text", None),
    Target("key", "Station key", "key", None),
    Target("name", "Name", "text", "equipment"),
    Target("kind", "Station type", "choice", "equipment", choices=T.STATION_KINDS),
    Target("bands", "Bands", "text", "equipment"),
    Target("modes", "Modes", "text", "equipment"),
    Target("max_power_watts", "Most power (W)", "text", "equipment"),
    Target("power_sources", "Power sources", "text", "equipment"),
    Target("backup_hours", "Backup hours", "text", "equipment"),
    Target("antenna", "Antenna", "text", "equipment"),
    Target("notes", "Notes", "text", "equipment"),
    Target("item_ids", "Equipment", "text", "equipment"),
    MEMBER_TARGETS["ignore"],
)}


@dataclass
class State:
    access: object
    records: dict
    member_keys: dict
    station_keys: dict
    item_keys: dict
    stations: dict
    items: dict
    links: dict
    combinations: dict
    targets = TARGETS

    def writable(self, member_id):
        return member_id in self.records and A.may_change_stations(self.access, self.records[member_id][3])


async def load_state(db, team_id, namespace, access):
    keys = {"member": {}, "station": {}, "equipment": {}}
    for kind, key, ident in await db.execute(select(
        TeamExternalKey.kind, TeamExternalKey.key, TeamExternalKey.record_id).where(
        TeamExternalKey.team_id == team_id, TeamExternalKey.namespace == namespace,
        TeamExternalKey.kind.in_(keys))):
        keys[kind][key] = ident
    stations = list((await db.scalars(select(TeamStationConfig).join(TeamMembership).where(
        TeamMembership.team_id == team_id).order_by(TeamStationConfig.id))).all())
    items = list((await db.scalars(select(TeamMemberEquipment).join(TeamMembership).where(
        TeamMembership.team_id == team_id))).all())
    ids = [s.id for s in stations]
    links = {s.id: [] for s in stations}
    combinations = {s.id: [] for s in stations}
    if ids:
        for link in (await db.scalars(select(TeamStationEquipment).where(
                TeamStationEquipment.station_id.in_(ids)))).all():
            links[link.station_id].append(link.equipment_id)
        for combo in (await db.scalars(select(TeamStationCombination).where(
                TeamStationCombination.station_id.in_(ids)).order_by(TeamStationCombination.id))).all():
            combinations[combo.station_id].append(combo)
    return State(access, await load_team_targets(db, team_id), keys["member"], keys["station"],
                 keys["equipment"], {s.id: s for s in stations}, {i.id: i for i in items}, links, combinations)


def _values(station, links):
    if not station:
        return {}
    values = T.station_response(station)
    return {**{f: values[f] for f in T.STATION_FIELDS}, "item_ids": list(links)}


def _evaluate(cells, decision, problem, headers, mapping, state):
    read = R.read_row(cells, headers, mapping, state)
    member_key = read.values.pop("member_key", None)
    member_id = state.member_keys.get(member_key)
    result = R.RowResult("create", key_value=read.key_value, membership_id=member_id,
                         messages=read.errors, not_imported=read.not_imported)
    if member_id not in state.records:
        return _dependency(result, mapping.column_for("member_key") or "Member key",
                           "Member key not found. Import this member in the same namespace first.", member_key, "member")
    if not state.writable(member_id):
        return _issue(result, "", "You cannot change this member's stations.", "skip")
    if problem:
        _issue(result, "", problem)
    if not read.key_value:
        _issue(result, mapping.key_column or "Station key", "Enter a station key.")
    if result.messages:
        result.outcome = "error"
        return result
    station = state.stations.get(state.station_keys.get(read.key_value))
    if station is None and read.key_value in state.station_keys:
        return _issue(result, mapping.key_column, "The station for this key no longer exists.")
    if station and station.membership_id != member_id:
        return _issue(result, mapping.key_column, "This station key belongs to another member.")
    if decision == "skip":
        result.outcome = "skip"
        return result
    values = read.values
    for name, allowed in T.LIST_FIELDS.items():
        if name in values:
            parts = [p.strip() for p in values[name].split(";") if p.strip()]
            target = Target(name, name, "choice", None, choices=allowed,
                            choice_labels=tuple(v if name != "power_sources" else v.capitalize() for v in allowed))
            decoded = [R.recognize(target, part) for part in parts]
            if not decoded or None in decoded:
                _issue(result, read.columns[name], "Choose listed values separated by semicolons.")
            else:
                values[name] = T.ordered(decoded, allowed)
    if "item_ids" in values:
        ids = []
        for key in (v.strip() for v in values["item_ids"].split(";")):
            if not key:
                continue
            item = state.items.get(state.item_keys.get(key))
            if item is None:
                _dependency(result, read.columns["item_ids"], "Item key not found. Import the equipment first.", key, "item")
            elif item.membership_id != member_id:
                _dependency(result, read.columns["item_ids"], "This item belongs to another member.", key, "item_other")
            elif item.id not in ids:
                ids.append(item.id)
        if not ids:
            _issue(result, read.columns["item_ids"], "Enter one or more item keys.")
        values["item_ids"] = ids
    if result.messages:
        result.outcome = "error"
        return result
    # The key-to-item mapping can change without changing the station version.
    # Keep the resolved ids with the preview so commit detects that change.
    result.record_created_at = json.dumps([
        station.created_at.isoformat() if station else None,
        sorted(values.get("item_ids", [])),
    ])
    old = _values(station, state.links.get(station.id, [])) if station else {}
    write = {k: v for k, v in values.items()
             if k == "item_ids" or old.get(k) in (None, "", []) or mapping.update_policy == "update"}
    try:
        if station:
            result.record_id, result.target_version = station.id, station.version
            data = S.TeamStationUpdate(version=station.version, **write)
        else:
            data = S.TeamStationCreate(**write)
        write = data.model_dump(exclude_unset=True, exclude={"version"})
    except ValidationError as exc:
        for err in exc.errors(include_input=False, include_url=False):
            name = err["loc"][0]
            _issue(result, read.columns.get(name, TARGETS[name].label),
                   "Enter a value." if err["type"] == "missing" else R._problem(name, err))
        return result
    result.apply = {k: v for k, v in write.items()
                    if (set(old.get(k, [])) != set(v) if k == "item_ids" else old.get(k) != v)}
    for key in dict.fromkeys([*values, *result.apply]):
        current, value = old.get(key), write.get(key, values[key])
        result.items.append({"field": key, "label": TARGETS[key].label, "current": current, "new": value,
                             "action": "same" if current == value else "set" if current is None else "change",
                             "applied": key in result.apply})
    if station:
        result.outcome = "update" if result.apply else "unchanged"
    return result


def evaluate_rows(inputs, headers, mapping, state):
    results = [_evaluate(cells, decision, problem, headers, mapping, state)
               for _, cells, decision, _, problem in inputs]
    for group in R._groups([r for r in results if r.outcome not in ("error", "skip")], lambda r: r.key_value):
        for result in group:
            _issue(result, mapping.key_column, "Another row in this file has the same key.")
    return results


async def create_record(db, team, batch, result, state, actor):
    member = state.records[result.membership_id][0]
    station = await W.add_station(db, team, member, S.TeamStationCreate(**result.apply), actor)
    db.add(TeamExternalKey(team_id=team.id, namespace=batch.namespace, kind="station", key=result.key_value,
                           record_id=station.id, batch_id=batch.id, created_at=now()))
    result.record_id = station.id
    return member.id, station.version, None, {"applied": {k: [None, v] for k, v in result.apply.items()},
                                             "created_at": station.created_at.isoformat()}


async def update_record(db, team, batch, result, state, actor):
    station = state.stations[result.record_id]
    member = state.records[station.membership_id][0]
    old = _values(station, state.links[station.id])
    changes = {"applied": {k: [old[k], v] for k, v in result.apply.items()},
               "created_at": station.created_at.isoformat()}
    await W.change_station(db, team, member, station,
                           S.TeamStationUpdate(version=station.version, **result.apply), actor)
    return member.id, station.version, None, changes


async def reverse_row(db, team, batch, row, state, actor):
    if row.outcome not in ("created", "updated"):
        return
    station = state.stations.get(row.record_id)
    changes = json.loads(row.changes)
    reason = None
    if not state.writable(row.membership_id):
        reason = "You cannot change this member's stations."
    elif (station is None or station.membership_id != row.membership_id or station.version != row.target_version
          or state.station_keys.get(row.key_value) != station.id
          or station.created_at.isoformat() != changes["created_at"]):
        reason = "This station changed after the import, so it was kept."
    elif row.outcome == "created":
        has_tests = await db.scalar(select(TeamStationTest.id).where(TeamStationTest.station_id == station.id).limit(1))
        if has_tests or state.combinations[station.id]:
            reason = "This station has combinations or tests, so it was kept."
        else:
            await W.remove_station(db, team, state.records[row.membership_id][0], station, actor)
    else:
        previous = {k: pair[0] for k, pair in changes["applied"].items()}
        try:
            await W.change_station(db, team, state.records[row.membership_id][0], station,
                                   S.TeamStationUpdate(version=station.version, **previous), actor)
        except HTTPException:
            reason = "The station's earlier equipment is no longer available, so it was kept."
    row.outcome = "kept" if reason else "reversed"
    if reason:
        row.messages = json.dumps([{"column": "", "text": reason}])


def template_csv(state, example):
    rows = [[f"{TEMPLATE_MARKER} stations v1"], [t.label for t in TARGETS.values() if t.kind != "ignore"]]
    if example:
        rows += [["example-001", "station-001", "Home", "Home", "2m; 70cm", "FM voice",
                  "50", "Grid; Battery", "8", "Example antenna", "", "radio-001"]]
    return _csv(rows)


def reference_keys_csv(state):
    members = {v: k for k, v in state.member_keys.items()}
    keys = {v: k for k, v in state.station_keys.items()}
    rows = [["Member key", "Station key", "Name", "Station type"]]
    for station in state.stations.values():
        if state.writable(station.membership_id):
            rows.append([members.get(station.membership_id, ""), keys.get(station.id, ""),
                         station.name, station.kind.capitalize()])
    return _csv(rows), len(rows) - 1
