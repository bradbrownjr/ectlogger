"""Versioned antenna configurations and their test evidence (TEAM-ASSETS-CUSTODY 5.13)."""
import json
from collections import defaultdict
from dataclasses import dataclass, field

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.orm import defer

from app import schemas as S
from app.models import (TeamAntennaSweep, TeamAntennaSystem, TeamAntennaSystemVersion,
                        TeamAsset, TeamAssetCustodyEvent, TeamLibraryItem, TeamMaintenanceRecord, TeamMaintenanceTask,
                        TeamMaintenanceVersion)
from app.teams import access as A, assets as R, custody as C, locations, maintenance as M
from app.teams.history import record_team_history
from app.teams.members import now


def setup_snapshot(data, assets, places):
    """Freeze labels, including the place name, when issuing an edition."""
    return dict(components=[{key: getattr(assets[i], key) for key in ("id", "name", "category", "make", "model")}
                            for i in sorted(data.component_ids)],
                location_id=data.location_id, location_name=places[data.location_id].name if data.location_id else None,
                place=data.place, installation=data.installation)


def setup_changed(old, new):
    def identity(snapshot):
        return ({a["id"] for a in snapshot["components"]}, snapshot["location_id"],
                snapshot["place"], snapshot["installation"])
    return identity(old) != identity(new)


async def save_setup(db, team_id, user, data, system=None, previous=None):
    assets = await R.team_assets(db, team_id)
    places = await locations.team_locations(db, team_id)
    old = json.loads(previous.snapshot) if previous else {}
    locations.check_asset_location(places, data.location_id, old.get("location_id"))
    R.check_parent(assets, None, data.kit_id)
    if any(i not in assets or i == data.kit_id for i in data.component_ids):
        raise HTTPException(422, "Choose components from this team's equipment, separate from the kit.")
    snapshot = setup_snapshot(data, assets, places)
    if system is None:
        system = TeamAntennaSystem(team_id=team_id, version=0)
        db.add(system)
    system.name, system.notes, system.kit_id = data.name, data.notes, data.kit_id
    system.version += 1
    await db.flush()
    if previous is None or setup_changed(old, snapshot):
        previous = TeamAntennaSystemVersion(system_id=system.id, number=previous.number + 1 if previous else 1,
                                            snapshot=json.dumps(snapshot), changed_by_id=user.id, changed_at=now())
        db.add(previous)
        await db.flush()
    return system, previous


def effective_sweeps(rows):
    """Newest test first. A correction retains its original same-day position."""
    roots = {}
    corrected = set()
    for row in sorted(rows, key=lambda r: r.id):
        roots[row.id] = roots.get(row.corrects_id, row.id)
        corrected.add(row.corrects_id)
    return sorted((r for r in rows if r.id not in corrected),
                  key=lambda r: (r.tested_on, roots[r.id]), reverse=True)


def comparison_partner(sweep, effective):
    """Candidates are already ordered and accessible. An earlier fallback cannot use a later test."""
    others = [r for r in effective if r.id != sweep.id and r.version_id == sweep.version_id]
    baseline = next((r for r in others if r.purpose == "baseline"), None)
    earlier = effective[effective.index(sweep) + 1:]
    return baseline or next((r for r in earlier if r.version_id == sweep.version_id), next(iter(earlier), None))


def compare(left, right):
    """Full outer alignment on recorded MHz. Never interpolate or assign a result."""
    differences = []
    if left["version"] != right["version"]:
        differences.append(f"Different setup (version {left['version']} and version {right['version']})")
    for key, label in (("measurement_point", "measurement point"), ("instrument", "instrument")):
        if left[key] != right[key]:
            differences.append(f"Different {label}")
    if any(left[k] != right[k] for k in ("antenna_position_height", "feed_line_arrangement",
                                         "tuner_state", "weather_surroundings")):
        differences.append("Different conditions")
    a, b = ({r["frequency_mhz"]: r for r in side["readings"]} for side in (left, right))
    aligned = [dict(frequency_mhz=f, left=a.get(f), right=b.get(f)) for f in sorted(a.keys() | b.keys())]
    return dict(left=left, right=right, differences=differences, readings=aligned)


def kit_departure(asset, kit, assets, moves):
    """Trace the current parent chain backwards until the component was inside the kit.
    Moving an intermediate kit also moves its contents. Unknown history has no invented date.
    """
    chain = [asset.id, *(a.id for a in C.ancestors(assets, asset))]
    if kit.id in chain:
        return None
    parents = {}
    for move in moves:  # newest event first
        parents[move.asset_id] = move.from_kit_id if move.from_kind == "in_kit" else None
        if move.asset_id not in chain:
            continue
        chain = chain[:chain.index(move.asset_id) + 1]
        parent = parents[move.asset_id]
        while parent in assets and parent not in chain:
            chain.append(parent)
            parent = parents.get(parent, assets[parent].parent_id)
        if kit.id in chain:
            return move.happened_at
    return None


def sweep_needed(version_id, latest, missing):
    reasons = []
    if latest is None:
        reasons.append("Not swept")
    elif latest.version_id != version_id:
        reasons.append("Setup changed since the last sweep")
    for item, kit, day in missing:
        reasons.append(f"{item} left {kit} on {day}" if day else f"{item} is outside {kit}")
    return reasons


@dataclass
class SystemState:
    system: TeamAntennaSystem
    versions: list = field(default_factory=list)
    sweeps: list = field(default_factory=list)
    tasks: dict = field(default_factory=dict)
    holders: set = field(default_factory=set)
    missing: list = field(default_factory=list)
    eligible_task_ids: set = field(default_factory=set)
    kit_name: str | None = None

    @property
    def current(self):
        return self.versions[-1]

    def task_version(self, sweep):
        return self.tasks.get(sweep.task_id)

    def eligible_tasks(self):
        return [task for task in self.tasks.values() if task.task_id in self.eligible_task_ids]

    @property
    def asset_ids(self):
        return {a["id"] for a in json.loads(self.current.snapshot)["components"]} | {self.system.kit_id}


async def load_systems(db, team_id, *, system_id=None, kit_id=None, archived=False):
    """Load list inputs in batches. Historical tasks can still authorize reading older sweeps."""
    query = select(TeamAntennaSystem).where(TeamAntennaSystem.team_id == team_id)
    if system_id is not None:
        query = query.where(TeamAntennaSystem.id == system_id)
    elif not archived:
        query = query.where(TeamAntennaSystem.archived_at.is_(None))
    if kit_id is not None:
        query = query.where(TeamAntennaSystem.kit_id == kit_id)
    states = {s.id: SystemState(s) for s in await db.scalars(query.order_by(TeamAntennaSystem.id))}
    if not states:
        return states
    versions = select(TeamAntennaSystemVersion).where(TeamAntennaSystemVersion.system_id.in_(states)).order_by(
        TeamAntennaSystemVersion.number)
    for v in await db.scalars(versions):
        states[v.system_id].versions.append(v)
    sweep_headers = select(TeamAntennaSweep).options(defer(TeamAntennaSweep.evidence), defer(TeamAntennaSweep.outcome_note))
    for sweep in await db.scalars(sweep_headers.where(TeamAntennaSweep.system_id.in_(states))):
        states[sweep.system_id].sweeps.append(sweep)
    assets = await R.team_assets(db, team_id)
    # Lists need only the latest assignment and task name. Replay maintenance
    # schedules only when actually writing linked work.
    task, edition = TeamMaintenanceTask, TeamMaintenanceVersion
    choices = await db.execute(select(task.id.label("task_id"), task.asset_id, task.archived,
                                      edition.name, edition.responsible_id, edition.backup_id)
                               .join(edition, and_(edition.task_id == task.id, edition.number == task.version))
                               .where(task.team_id == team_id).order_by(task.id))
    tasks = {row.task_id: row for row in choices}
    by_asset = defaultdict(list)
    for t in tasks.values():
        by_asset[t.asset_id].append(t)
    moves = []
    if any(s.system.kit_id for s in states.values()):
        event = TeamAssetCustodyEvent
        moves = (await db.execute(select(event.asset_id, event.from_kit_id, event.from_kind, event.happened_at)
                                 .where(event.team_id == team_id, event.to_kind.is_not(None))
                                 .order_by(event.id.desc()))).all()
        zone = await M.team_zone(db, team_id)
    for s in states.values():
        kit = assets.get(s.system.kit_id)
        s.kit_name = kit.name if kit else None
        for i in s.asset_ids - {None}:
            asset = assets[i]
            s.holders.add(C.holder_of(assets, asset))
            if asset.archived_at is None:
                s.tasks.update((t.task_id, t) for t in by_asset[i])
                s.eligible_task_ids.update(t.task_id for t in by_asset[i] if not t.archived)
            if kit and asset.id != kit.id and kit not in C.ancestors(assets, asset):
                left = kit_departure(asset, kit, assets, moves)
                s.missing.append((asset.name, kit.name, M.local_day(left, zone) if left else None))
        for sweep in s.sweeps:
            if sweep.task_id in tasks:
                s.tasks[sweep.task_id] = tasks[sweep.task_id]
    return states


async def record_sweep(db, state, user, access, data, *, setup=None):
    """The same permission, append and history entry for hand and imported tests."""
    if not A.may_record_sweep(access, state.system, state.holders, state.tasks.get(data.task_id)):
        raise HTTPException(403, "You do not have permission for this antenna system action.")
    row = await append_sweep(db, state, user, access, data, setup=setup)
    record_team_history(db, state.system.team_id, "asset.sweep_recorded", user,
                        details=dict(system_id=state.system.id, name=state.system.name, result=row.result, sweep_id=row.id))
    return row


async def append_sweep(db, state, user, access, data, original=None, *, setup=None):
    """Append the sweep, and its optional maintenance attempt, under the team write lock."""
    # Corrections stay on the original edition. Imports can supply a dated edition of this system.
    if setup is not None and setup not in state.versions:
        raise HTTPException(422, "Choose a setup from this antenna system.")
    version_id = original.version_id if original else (setup or state.current).id
    staff = A.may_edit_equipment(access)
    if data.outcome_note is not None and not staff:
        raise HTTPException(403, "Equipment staff enter the review outcome.")
    await M.check_named(db, state.system.team_id, access, data.operator_id, original.operator_id if original else None)
    if data.tested_on > await M.team_day(db, state.system.team_id):
        raise HTTPException(422, "A sweep cannot be dated in the future.")
    source_item = None
    if data.limit_library_item_id is not None:
        source_item = await db.get(TeamLibraryItem, data.limit_library_item_id)
        if (source_item is None or source_item.team_id != state.system.team_id
                or not A.may_read_library_item(access, source_item)):
            raise HTTPException(422, "Choose a library item you can read on this team.")
    if original and original.task_id != data.task_id:
        raise HTTPException(422, "Keep the maintenance task on the sweep being corrected.")
    record_id = None
    if data.task_id is not None:
        task = state.tasks.get(data.task_id)
        if task is None or (not original and task.task_id not in state.eligible_task_ids):
            raise HTTPException(422, "Choose a task on the kit or a component.")
        task = (await M.states(db, state.system.team_id, [task.asset_id], archived=original is not None))[task.task_id]
        previous = await db.get(TeamMaintenanceRecord, original.record_id) if original else None
        # The work line already says "Antenna sweep" and the record carries the date.
        count = len(data.readings)
        findings = f"{count} SWR reading{'' if count == 1 else 's'}"
        work = S.MaintenanceWork(task_id=data.task_id, done_on=data.tested_on,
                                 due_on=previous.due_on if previous else task.due,
                                 performer_id=data.operator_id, performer_name=data.operator_name, work="Antenna sweep",
                                 findings=f"{findings}\n{data.summary}".rstrip(), result=data.result,
                                 past_record=data.past_record, source=data.source)
        asset = await db.get(TeamAsset, task.task.asset_id)
        record = await M.append_work(db, state.system.team_id, user, access, asset, task, work, previous)
        record_id = record.id
    metadata = {"tested_on", "purpose", "result", "task_id", "operator_id"}
    evidence = data.model_dump(exclude=metadata | {"outcome_note"})
    if source_item is not None:
        # A deleted library item may release its numeric id on SQLite.
        evidence["limit_item_created_at"] = source_item.created_at.isoformat()
    stamp = now()
    row = TeamAntennaSweep(system_id=state.system.id, version_id=version_id,
                           corrects_id=original.id if original else None, record_id=record_id,
                           evidence=json.dumps(evidence), recorded_by_id=user.id, recorded_at=stamp,
                           reviewed_at=stamp if staff else None, reviewed_by_id=user.id if staff else None,
                           outcome_note=data.outcome_note,
                           **data.model_dump(include=metadata))
    db.add(row)
    await db.flush()
    return row
