"""Append antenna test evidence without creating maintenance work."""
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete, select

from app import schemas as S
from app.models import (
    TeamAntennaSweep, TeamAntennaSweepDocument, TeamAntennaSystem, TeamExternalKey, TeamImportRow, TeamMembership,
)
from app.teams import access as A, maintenance as M, sweeps as W
from app.teams.imports import rows as R
from app.teams.imports.equipment import _csv, _dependency, _issue, decide
from app.teams.imports.targets import TARGETS as MEMBER_TARGETS, TEMPLATE_MARKER, Target, label_for
from app.teams.imports.templates import EXAMPLE_VALUES, TEMPLATE_VERSION
from app.teams.members import now

record_column = TeamImportRow.record_id
KEY_KIND = "sweep"
CONFLICT_SUBJECT = "antenna system or sweep"

# Only these input fields pass through to AntennaSweepInput. References and readings
# are resolved separately. Task, document, library and review ids are never targets.
FIELDS = (
    Target("tested_on", "Date tested", "date", "equipment", aliases=("Tested on",)),
    Target("operator_name", "Operator name", "text", "equipment"),
    Target("purpose", "Purpose", "choice", "equipment",
           choices=("baseline", "periodic", "after_repair", "changed_setup")),
    Target("instrument", "Instrument", "text", "equipment", aliases=("Instrument make and model",)),
    Target("calibration", "Calibration or reference", "text", "equipment"),
    Target("measurement_point", "Measurement point", "text", "equipment"),
    Target("start_mhz", "Start (MHz)", "text", "equipment"),
    Target("end_mhz", "End (MHz)", "text", "equipment"),
    Target("sample_spacing_khz", "Sample spacing (kHz)", "text", "equipment"),
    Target("antenna_position_height", "Antenna position and height", "text", "equipment"),
    Target("feed_line_arrangement", "Feed line arrangement", "text", "equipment"),
    Target("tuner_state", "Tuner or matching state", "text", "equipment"),
    Target("weather_surroundings", "Weather and surroundings", "text", "equipment"),
    Target("limit_from", "Limit from", "text", "equipment"),
    Target("result", "Result", "choice", "equipment", choices=("pass", "fail", "inconclusive")),
    Target("summary", "Summary", "text", "equipment"),
    Target("source", "Source", "text", "equipment"),
)
TARGETS = {t.key: t for t in (
    Target("key", "Sweep key", "key", None),
    Target("system", "Antenna system", "text", "equipment"),
    Target("operator", "Operator", "text", "equipment", aliases=("Member key",)),
    *FIELDS,
    Target("readings", "Readings", "text", "equipment"),
    Target("upper_limit", "Upper SWR limit", "text", "equipment"),
    MEMBER_TARGETS["ignore"],
)}


@dataclass
class State:
    access: A.TeamAccess
    systems: dict
    by_name: dict
    members: dict
    keys: dict
    sweeps: dict
    zone: str
    today: date
    protected: dict = field(default_factory=dict)
    targets = TARGETS


async def load_state(db, team_id, namespace, access):
    systems = await W.load_systems(db, team_id, archived=True)
    by_name = defaultdict(list)
    sweeps = {}
    for system in systems.values():
        # Archived systems still have history, but cannot receive a test.
        if system.system.archived_at is None:
            by_name[system.system.name.strip().casefold()].append(system)
        sweeps.update((row.id, row) for row in system.sweeps)
    keys = {KEY_KIND: {}, R.KEY_KIND: {}}
    for kind, key, ident in await db.execute(select(
            TeamExternalKey.kind, TeamExternalKey.key, TeamExternalKey.record_id).where(
                TeamExternalKey.team_id == team_id, TeamExternalKey.namespace == namespace,
                TeamExternalKey.kind.in_(keys))):
        keys[kind][key] = ident
    member_ids = set(await db.scalars(select(TeamMembership.id).where(TeamMembership.team_id == team_id)))
    members = {key: i for key, i in keys[R.KEY_KIND].items() if i in member_ids}
    # load_systems defers evidence. Fetch the keyed tests together for equality checks.
    known = set(keys[KEY_KIND].values()).intersection(sweeps)
    if known:
        rows = await db.scalars(select(TeamAntennaSweep).where(TeamAntennaSweep.id.in_(known)))
        sweeps.update((row.id, row) for row in rows)
    zone = await M.team_zone(db, team_id)
    return State(access, systems, by_name, members, keys[KEY_KIND], sweeps, zone, M.local_day(now(), zone))


# ========== PREVIEW ==========

def setup_on(system, tested_on, zone):
    """Use the last edition on the team's test day, or the oldest known setup for earlier paper logs."""
    return next((v for v in reversed(system.versions) if M.local_day(v.changed_at, zone) <= tested_on),
                system.versions[0])


def _readings(read, result):
    text = read.values.get("readings", "")
    limit = read.values.get("upper_limit")
    column = read.columns.get("readings", "Readings")
    readings = []
    for pair in text.split(";"):
        parts = pair.split("=")
        if len(parts) != 2:
            _issue(result, column, "Enter MHz=SWR pairs like 7.040=1.3; 7.150=1.2.")
            break
        try:
            readings.append(S.SweepReading(frequency_mhz=parts[0].strip(), swr=parts[1].strip(), upper_limit=limit))
        except ValidationError as exc:
            for err in exc.errors(include_input=False):
                if err["loc"][0] == "upper_limit":
                    _issue(result, read.columns["upper_limit"], "Enter an upper SWR limit of 1 or more.")
                else:
                    _issue(result, column, "Enter MHz above zero and SWR of 1 or more.")
            break
    return readings


def _same(row, system, data):
    # Compare typed evidence, not CSV spelling or an edition selected again years later.
    saved = dict(json.loads(row.evidence), tested_on=row.tested_on, purpose=row.purpose,
                 result=row.result, operator_id=row.operator_id, task_id=row.task_id)
    return row.system_id == system.system.id and saved == data.model_dump(exclude={"outcome_note"})


def _evaluate(cells, decision, problem, headers, mapping, state):
    read = R.read_row(cells, headers, mapping, state)
    values = read.values
    result = R.RowResult("create", key_value=read.key_value, messages=read.errors, not_imported=read.not_imported)
    if decision == "skip":
        result.outcome = "skip"
        return result
    if problem:
        _issue(result, "", problem)
    if not read.key_value:
        _issue(result, mapping.key_column or "Sweep key", "Enter a sweep key.")
    name = values.get("system", "")
    systems = state.by_name.get(name.casefold(), [])
    column = read.columns.get("system", "Antenna system")
    if not systems:
        return _dependency(result, column, "Add the antenna system to this team first.", name, "system")
    if len(systems) > 1:
        return _dependency(result, column, "Two antenna systems have this name. Rename one first.", name, "system")
    system = systems[0]
    if not A.may_record_sweep(state.access, system.system, system.holders):
        return _issue(result, column, "You cannot record a sweep on this antenna system.")
    operator = values.get("operator")
    result.membership_id = state.members.get(operator)
    if operator and result.membership_id is None:
        _dependency(result, read.columns["operator"], "Import the member in this namespace first.", operator, "member")
    for key in ("readings", "upper_limit", "start_mhz", "end_mhz", "sample_spacing_khz"):
        if "," in values.get(key, ""):
            _issue(result, read.columns[key], "Use a decimal point, not a decimal comma. For example, 7.040.")
    if result.messages:
        result.outcome = "error"
        return result
    readings = _readings(read, result)
    if result.messages:
        return result
    fields = {t.key: values[t.key] for t in FIELDS if t.key in values}
    # Every imported test is a past record. A file cannot select a maintenance task.
    fields.setdefault("source", "CSV import")
    try:
        data = S.AntennaSweepInput(**fields, operator_id=result.membership_id, readings=readings,
                                   past_record=True, task_id=None)
    except ValidationError as exc:
        for err in exc.errors(include_input=False, include_url=False):
            if not err["loc"]:
                _issue(result, "", str(err["ctx"]["error"]))
                continue
            key = err["loc"][0]
            message = "Enter a value." if err["type"] == "missing" else R._problem(key, err)
            if key in ("start_mhz", "end_mhz", "sample_spacing_khz") and err["type"] != "missing":
                message = "Enter a number above zero."
            _issue(result, read.columns.get(key, TARGETS[key].label), message)
        return result
    if data.tested_on > state.today:
        return _issue(result, read.columns["tested_on"], "A sweep cannot be dated in the future.")

    # Freeze the resolved system and edition for the engine's concurrent-change check.
    setup = setup_on(system, data.tested_on, state.zone)
    result.apply = dict(system=system, setup=setup, data=data)
    result.record_created_at = json.dumps([system.system.id, setup.id, setup.changed_at.isoformat()])
    result.target_version = setup.id
    if result.key_value in state.keys:
        row = state.sweeps.get(state.keys[result.key_value])
        if row is None:
            return _issue(result, mapping.key_column, "The sweep for this key no longer exists.")
        if not _same(row, system, data):
            return _issue(result, mapping.key_column, "Correct this sweep on its page.")
        result.outcome = "unchanged"
        result.record_id = row.id
        result.target_version = row.version_id
        result.record_created_at = row.recorded_at.isoformat()
    for key, value in values.items():
        creating = result.outcome == "create"
        result.items.append(dict(field=key, label=TARGETS[key].label, current=None if creating else value,
                                 new=value, action="set" if creating else "same", applied=creating))
    return result


def evaluate_rows(inputs, headers, mapping, state):
    results = [_evaluate(cells, decision, problem, headers, mapping, state)
               for _, cells, decision, _, problem in inputs]
    for group in R._groups([r for r in results if r.outcome != "skip"], lambda r: r.key_value):
        for result in group:
            _issue(result, mapping.key_column, "Another row in this file has the same key.")
    return results


# ========== WRITES AND REVERSAL ==========

async def create_record(db, team, batch, result, state, actor):
    system = result.apply["system"]
    row = await W.record_sweep(db, system, actor, state.access, result.apply["data"], setup=result.apply["setup"])
    db.add(TeamExternalKey(team_id=team.id, namespace=batch.namespace, kind=KEY_KIND, key=result.key_value,
                           record_id=row.id, batch_id=batch.id, created_at=now()))
    result.record_id = row.id
    return result.membership_id, row.version_id, None, {
        "applied": {item["field"]: [None, item["new"]] for item in result.items},
        "created_at": row.recorded_at.isoformat(),
    }


async def update_record(db, team, batch, result, state, actor):
    """A matched test can only be unchanged. Corrections belong on the sweep page."""
    return result.membership_id, result.target_version, None, {"applied": {}, "created_at": result.record_created_at}


async def reversal_order(db, team, rows, state):
    """Protect evidence referenced by surviving tests, including other kept rows in this batch."""
    attached = set(await db.scalars(select(TeamAntennaSweepDocument.sweep_id).join(TeamAntennaSweep)
                                   .join(TeamAntennaSystem).where(TeamAntennaSystem.team_id == team.id)))
    candidates = set()
    for entry in rows:
        if entry.outcome != "created":
            continue
        row = state.sweeps.get(entry.record_id)
        if (not row or state.keys.get(entry.key_value) != row.id or row.version_id != entry.target_version
                or row.recorded_at.isoformat() != json.loads(entry.changes)["created_at"]
                or row.task_id is not None or row.record_id is not None):
            state.protected[entry.record_id] = "The sweep changed after the import."
        elif row.id in attached:
            state.protected[row.id] = "This sweep has an attachment."
        elif not A.may_manage_antenna_system(state.access, state.systems[row.system_id].system):
            state.protected[row.id] = "You cannot change this antenna system."
        else:
            candidates.add(row.id)

    for system in state.systems.values():
        if not any(r.id in candidates for r in system.sweeps):
            continue
        effective = W.effective_sweeps(system.sweeps)
        for row in system.sweeps:
            if row.corrects_id in candidates:
                state.protected[row.corrects_id] = "This sweep has a correction."
        # Comparisons are computed on demand. Follow the same default partner links,
        # starting only from tests that will remain after this reversal.
        pending = [r for r in effective if r.id not in candidates or r.id in state.protected]
        while pending:
            partner = W.comparison_partner(pending.pop(), effective)
            if partner and partner.id in candidates and partner.id not in state.protected:
                state.protected[partner.id] = "Another sweep uses this one for comparison."
                pending.append(partner)
    return rows


async def reverse_row(db, team, batch, row, state, actor):
    if row.outcome != "created":
        return
    reason = state.protected.get(row.record_id)
    if reason:
        row.outcome = "kept"
        row.messages = json.dumps([{"column": "", "text": reason}])
        return
    await db.execute(delete(TeamExternalKey).where(TeamExternalKey.team_id == team.id,
                     TeamExternalKey.kind == KEY_KIND, TeamExternalKey.record_id == row.record_id))
    await db.delete(state.sweeps[row.record_id])
    row.outcome = "reversed"


def reversal_details(rows, state):
    return {"removed_sweep_ids": [r.record_id for r in rows if r.outcome == "reversed"]}


# ========== DOWNLOADS ==========

EXAMPLES = (
    dict(key="sweep-001", system="Example dipole", tested_on="2025-04-06", operator=EXAMPLE_VALUES["key"][0],
         purpose="Baseline", instrument="Example analyzer", calibration="Open, short and load",
         measurement_point="Radio end", start_mhz="7.000", end_mhz="7.300", sample_spacing_khz="10",
         antenna_position_height="Centre at 10 m", feed_line_arrangement="20 m coax", tuner_state="Bypassed",
         weather_surroundings="Dry", readings="7.040=1.3; 7.150=1.2", upper_limit="2", limit_from="Field guide",
         result="Pass", summary="Both readings below the limit", source="Example log"),
    dict(key="sweep-002", system="Example dipole", tested_on="2025-05-01", operator_name="Alex Reed",
         purpose="After repair", instrument="Example analyzer", measurement_point="Feed point",
         start_mhz="7.000", end_mhz="7.300", readings="7.150=2.4", result="Inconclusive"),
)


def template_csv(state, example):
    targets = [t for t in state.targets.values() if t.kind != "ignore"]
    rows = [[f"{TEMPLATE_MARKER} sweeps {TEMPLATE_VERSION}"], [t.label for t in targets]]
    if example:
        rows.extend([row.get(t.key, "") for t in targets] for row in EXAMPLES)
    return _csv(rows)


def reference_keys_csv(state):
    keys = {i: key for key, i in state.keys.items()}
    rows = [["Sweep key", "Antenna system", "Date tested", "Purpose", "Result"]]
    for system in state.systems.values():
        for row in W.effective_sweeps(system.sweeps):
            if A.may_read_sweep(state.access, system.holders, row, system.task_version(row)):
                rows.append([keys.get(row.id, ""), system.system.name, row.tested_on.isoformat(),
                             label_for(TARGETS["purpose"], row.purpose), label_for(TARGETS["result"], row.result)])
    return _csv(rows), len(rows) - 1
