"""Import combinations for stations identified by their source keys."""
import json

from fastapi import HTTPException
from sqlalchemy import select

from app import schemas as S
from app.models import TeamImportRow, TeamStationCombination, TeamStationTest
from app.teams import stations as T, station_writes as W
from app.teams.imports import rows as R, stations
from app.teams.imports.equipment import _csv, _dependency, _issue, decide
from app.teams.imports.targets import TARGETS as MEMBER_TARGETS, TEMPLATE_MARKER, Target

record_column = TeamImportRow.record_id
FUNCTION_LABELS = ("Voice net control", "Relay", "Message origination and delivery", "Winlink client",
                   "Winlink RMS gateway", "Packet BBS", "APRS", "Other")
PATH_LABELS = ("Telnet (internet)", "RF to a gateway", "RF peer-to-peer")
TARGETS = {t.key: t for t in (
    Target("station_key", "Station key", "text", None),
    Target("band", "Band", "choice", "equipment", choices=T.BANDS, choice_labels=T.BANDS),
    Target("mode", "Mode", "choice", "equipment", choices=T.MODES, choice_labels=T.MODES),
    Target("function", "Used for", "choice", "equipment", choices=T.FUNCTIONS, choice_labels=FUNCTION_LABELS),
    Target("path", "Winlink path", "choice", "equipment", choices=T.PATHS, choice_labels=PATH_LABELS),
    MEMBER_TARGETS["ignore"],
)}


async def load_state(db, team_id, namespace, access):
    state = await stations.load_state(db, team_id, namespace, access)
    state.targets = TARGETS
    return state


def _evaluate(cells, decision, problem, headers, mapping, state):
    read = R.read_row(cells, headers, mapping, state)
    key = read.values.pop("station_key", None)
    station = state.stations.get(state.station_keys.get(key))
    result = R.RowResult("create", key_value=key, messages=read.errors, not_imported=read.not_imported)
    if station is None:
        return _dependency(result, mapping.column_for("station_key") or "Station key",
                           "Station key not found. Import the station in the same namespace first.", key, "station")
    result.membership_id = station.membership_id
    result.record_id = station.id
    result.record_created_at = station.created_at.isoformat()
    result.target_version = station.version
    if not state.writable(station.membership_id):
        return _issue(result, "", "You cannot change this member's stations.", "skip")
    if problem:
        _issue(result, "", problem)
    if not read.values.get("band"):
        _issue(result, mapping.column_for("band") or "Band", "Choose a listed band.")
    if not read.values.get("mode"):
        _issue(result, mapping.column_for("mode") or "Mode", "Choose a listed mode.")
    if result.messages:
        result.outcome = "error"
        return result
    values = {field: read.values.get(field) for field in T.COMBINATION_FIELDS}
    problem = T.combination_problem(values)
    if problem:
        return _issue(result, "", problem)
    if decision == "skip":
        result.outcome = "skip"
        return result
    result.apply = values
    existing = any(T.combination_key(T.combination_values(c)) == T.combination_key(values)
                   for c in state.combinations[station.id])
    result.outcome = "unchanged" if existing else "create"
    for key, value in values.items():
        if value is not None:
            result.items.append({"field": key, "label": TARGETS[key].label, "current": value if existing else None,
                                 "new": value, "action": "same" if existing else "set", "applied": not existing})
    return result


def evaluate_rows(inputs, headers, mapping, state):
    results = [_evaluate(cells, decision, problem, headers, mapping, state)
               for _, cells, decision, _, problem in inputs]
    live = [r for r in results if r.outcome not in ("error", "skip")]
    for group in R._groups(live, lambda r: (r.record_id, *T.combination_key(r.apply))):
        for result in group:
            _issue(result, "", "Another row in this file has the same combination.")
    counts = {station_id: len(combinations) for station_id, combinations in state.combinations.items()}
    for result in results:
        if result.outcome == "create":
            counts[result.record_id] += 1
            if counts[result.record_id] > T.MAX_COMBINATIONS:
                _issue(result, "", f"A station holds up to {T.MAX_COMBINATIONS} combinations.")
    return results


async def create_record(db, team, batch, result, state, actor):
    station = state.stations[result.record_id]
    member = state.records[station.membership_id][0]
    existing = (await db.scalars(select(TeamStationCombination).where(
        TeamStationCombination.station_id == station.id).order_by(TeamStationCombination.id))).all()
    incoming = [{"id": c.id, **T.combination_values(c)} for c in existing] + [result.apply]
    await W.change_station(db, team, member, station,
                           S.TeamStationUpdate(version=station.version, combinations=incoming), actor)
    await db.flush()
    created = await db.scalar(select(TeamStationCombination).where(
        TeamStationCombination.station_id == station.id).order_by(TeamStationCombination.id.desc()).limit(1))
    return member.id, station.version, None, {"applied": {"combination": [None, result.apply]},
                                               "combination_id": created.id,
                                               "created_at": station.created_at.isoformat()}


async def update_record(db, team, batch, result, state, actor):
    station = state.stations[result.record_id]
    return station.membership_id, station.version, None, {"applied": {}}


async def reverse_row(db, team, batch, row, state, actor):
    if row.outcome != "created":
        return
    station = state.stations.get(row.record_id)
    changes = json.loads(row.changes)
    reason = None
    if not state.writable(row.membership_id):
        reason = "You cannot change this member's stations."
    elif (station is None or station.membership_id != row.membership_id or station.version != row.target_version
          or state.station_keys.get(row.key_value) != station.id
          or station.created_at.isoformat() != changes["created_at"]):
        reason = "This station changed after the import, so the combination was kept."
    else:
        combo = await db.get(TeamStationCombination, changes["combination_id"])
        tested = await db.scalar(select(TeamStationTest.id).where(
            TeamStationTest.combination_id == changes["combination_id"]).limit(1))
        if combo is None or combo.station_id != station.id or T.combination_values(combo) != changes["applied"]["combination"][1] or tested:
            reason = "This combination changed or was tested, so it was kept."
        else:
            existing = (await db.scalars(select(TeamStationCombination).where(
                TeamStationCombination.station_id == station.id).order_by(TeamStationCombination.id))).all()
            incoming = [{"id": c.id, **T.combination_values(c)} for c in existing if c.id != combo.id]
            await W.change_station(db, team, state.records[row.membership_id][0], station,
                                   S.TeamStationUpdate(version=station.version, combinations=incoming), actor)
            await db.flush()
    row.outcome = "kept" if reason else "reversed"
    if reason:
        row.messages = json.dumps([{"column": "", "text": reason}])


def template_csv(state, example):
    rows = [[f"{TEMPLATE_MARKER} capabilities v1"], [t.label for t in TARGETS.values() if t.kind != "ignore"]]
    if example:
        rows += [["station-001", "2m", "FM voice", "Relay", ""],
                 ["station-001", "2m", "Winlink", "Winlink client", "RF to a gateway"]]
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
