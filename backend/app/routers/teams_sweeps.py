"""Team antenna setups, SWR sweep evidence and comparisons."""
import json
from collections import defaultdict
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select

from app import schemas as S
from app.models import TeamAntennaSweep, TeamAntennaSweepDocument, TeamAsset, TeamLibraryItem
from app.routers.teams_assets import _people, person_label
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A, library as L, locations as LOC, sweeps as W
from app.teams.history import record_team_history
from app.teams.members import check_version, now

router = APIRouter()
SYSTEMS = "/{team_id}/antenna-systems"
SYSTEM = SYSTEMS + "/{system_id}"
SWEEPS = SYSTEM + "/sweeps"
SWEEP = SWEEPS + "/{sweep_id}"


def allow(permitted):
    if not permitted:
        raise HTTPException(403, "You do not have permission for this antenna system action.")


async def context(db, team_id, user, system_id, *, write=False):
    team, access = await _team_for(db, team_id, user, A.may_see_equipment, write=write)
    states = await W.load_systems(db, team_id, system_id=system_id)
    if system_id not in states:
        raise HTTPException(404, "Antenna system not found.")
    return team, access, states[system_id]


def lookup(state, sweep_id):
    row = next((r for r in state.sweeps if r.id == sweep_id), None)
    if row is None:
        raise HTTPException(404, "Sweep not found.")
    return row


def readable(access, state, row):
    return A.may_read_sweep(access, state.holders, row, state.task_version(row))


def setup_view(access, places, version):
    """A setup as saved, naming its team location only to a viewer who may
    read that location, as the register does (teams_assets.py::_place)."""
    snapshot = json.loads(version.snapshot)
    location = places.get(snapshot["location_id"])
    if A.may_see_location_details(access) or (location is not None and LOC.member_can_read(location)):
        return snapshot
    return {**snapshot, "location_id": None, "location_name": None}


def system_view(access, state, places):
    system = state.system
    actions = A.antenna_system_actions(access, state)
    effective = W.effective_sweeps(state.sweeps)
    latest = effective[0] if effective else None
    reasons = W.sweep_needed(state.current.id, latest, state.missing)
    choices = [dict(task_id=t.task_id, asset_id=t.asset_id, name=t.name)
               for t in state.eligible_tasks() if A.may_record_sweep(access, system, state.holders, t)]
    result = dict(id=system.id, name=system.name, latest_sweep_date=latest.tested_on if latest else None,
                  latest_result=latest.result if latest else None, sweep_needed=bool(reasons),
                  actions=actions)
    if actions["read_setup"]:
        result.update(setup_view(access, places, state.current), version=system.version, setup_version=state.current.number,
                      kit_id=system.kit_id, kit_name=state.kit_name, notes=system.notes, reasons=reasons,
                      archived_at=system.archived_at)
    if actions["record_sweep"]:
        result["tasks"] = choices
    return result


async def list_response(db, team, access, user, states):
    places = await LOC.team_locations(db, team.id)
    items = [system_view(access, s, places) for s in states.values()]
    # A support reader gets setup details for all rows. Log a mixed list when
    # even one row depended on support mode.
    await _support_read(db, access, user, team, "antenna systems",
                        lambda a: A.may_see_equipment(a) and all(A.may_read_antenna_setup(a, s.holders)
                                                                  for s in states.values()))
    return dict(items=items, actions={"create": A.may_edit_equipment(access)})


@router.get(SYSTEMS)
async def systems(team_id: int, db: Db, user: Viewer, include_archived: bool = False):
    """List team systems and each viewer's available actions."""
    team, access = await _team_for(db, team_id, user, A.may_see_equipment)
    return await list_response(db, team, access, user, await W.load_systems(db, team_id, archived=include_archived))


@router.get("/{team_id}/assets/{kit_id}/antenna-systems")
async def kit_systems(team_id: int, kit_id: int, db: Db, user: Viewer):
    """List the systems belonging to one team kit."""
    team, access = await _team_for(db, team_id, user, A.may_see_equipment)
    kit = await db.get(TeamAsset, kit_id)
    if kit is None or kit.team_id != team_id or kit.category != "kit":
        raise HTTPException(404, "Kit not found.")
    return await list_response(db, team, access, user, await W.load_systems(db, team_id, kit_id=kit_id))


@router.get(SYSTEM)
async def system(team_id: int, system_id: int, db: Db, user: Viewer):
    """Read the viewer's summary or full configuration and eligible tasks."""
    team, access, state = await context(db, team_id, user, system_id)
    await _support_read(db, access, user, team, "antenna system", lambda a: A.may_read_antenna_setup(a, state.holders))
    return system_view(access, state, await LOC.team_locations(db, team_id))


@router.get(SYSTEM + "/versions")
async def versions(team_id: int, system_id: int, db: Db, user: Viewer):
    """Read the saved configuration snapshots, newest first."""
    team, access, state = await context(db, team_id, user, system_id)
    rule = lambda a: A.may_read_antenna_setup(a, state.holders)
    allow(rule(access))
    await _support_read(db, access, user, team, "antenna setup versions", rule)
    places = await LOC.team_locations(db, team_id)
    accounts = A.may_see_equipment_accounts(access)
    return [dict(id=v.id, number=v.number, changed_by_id=v.changed_by_id if accounts else None, changed_at=v.changed_at,
                 **setup_view(access, places, v)) for v in reversed(state.versions)]


def history(db, user, system, action, **details):
    record_team_history(db, system.team_id, action, user, details=dict(system_id=system.id, name=system.name, **details))


@router.post(SYSTEMS, status_code=201)
async def create(team_id: int, data: S.AntennaSetup, db: Db, user: Viewer):
    """Create a system and its first setup version."""
    await _team_for(db, team_id, user, A.may_edit_equipment, write=True)
    system, v = await W.save_setup(db, team_id, user, data)
    action = "asset.antenna_system_added"
    history(db, user, system, action, version=v.number)
    await db.commit()
    return dict(id=system.id, version=system.version, setup_version=v.number)


@router.put(SYSTEM)
async def edit(team_id: int, system_id: int, version: int, data: S.AntennaSetup, db: Db, user: Viewer):
    """Replace setup fields using the system's edit version."""
    _, access, state = await context(db, team_id, user, system_id, write=True)
    allow(A.may_manage_antenna_system(access, state.system))
    check_version(state.system, version)
    system, v = await W.save_setup(db, team_id, user, data, state.system, state.current)
    action = "asset.antenna_system_changed"
    history(db, user, system, action, version=v.number)
    await db.commit()
    return dict(id=system.id, version=system.version, setup_version=v.number)


@router.post(SYSTEM + "/archive")
async def archive(team_id: int, system_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Archive a system while retaining its versions and evidence."""
    _, access, state = await context(db, team_id, user, system_id, write=True)
    allow(A.may_manage_antenna_system(access, state.system))
    check_version(state.system, data.version)
    state.system.archived_at = now()
    state.system.version += 1
    action = "asset.antenna_system_archived"
    history(db, user, state.system, action)
    await db.commit()
    return dict(id=system_id, version=state.system.version)


async def sweep_views(db, team_id, access, state, ids=None):
    """Batch names and attachment metadata only for sweeps the viewer may read."""
    rows = [r for r in state.sweeps if readable(access, state, r)]
    visible = {r.id for r in rows}
    if ids is not None:
        rows = [r for r in rows if r.id in ids]
    selected = [r.id for r in rows]
    docs = defaultdict(list)
    # Fetch the encrypted text only after checking access, in one pass for all selected rows.
    evidence_rows = {i: (json.loads(evidence), note) for i, evidence, note in await db.execute(
        select(TeamAntennaSweep.id, TeamAntennaSweep.evidence, TeamAntennaSweep.outcome_note)
        .where(TeamAntennaSweep.id.in_(selected)))}
    source_ids = {e["limit_library_item_id"] for e, _ in evidence_rows.values() if e["limit_library_item_id"]}
    sources = {}
    if source_ids:
        library = TeamLibraryItem
        references = await db.execute(select(library.id, library.title, library.created_at, library.status, library.visibility)
                                      .where(library.team_id == team_id, library.id.in_(source_ids)))
        sources = {item.id: item for item in references if A.may_read_library_item(access, item)}
    if selected:
        for d in await db.scalars(select(TeamAntennaSweepDocument).where(
                TeamAntennaSweepDocument.sweep_id.in_(selected)).order_by(TeamAntennaSweepDocument.id)):
            docs[d.sweep_id].append(dict(id=d.id, file_name=d.file_name, content_type=d.content_type, size=d.size))
    people = await _people(db, team_id, [r.operator_id for r in rows])
    effective = {r.id for r in W.effective_sweeps(state.sweeps)}
    readable_effective_ids = visible & effective
    editions = {v.id: v.number for v in state.versions}
    accounts = A.may_see_equipment_accounts(access)
    views = {}
    for r in rows:
        evidence, note = evidence_rows[r.id]
        source = sources.get(evidence["limit_library_item_id"])
        created_at = evidence.pop("limit_item_created_at", None)
        if source is not None and source.created_at.isoformat() == created_at:
            evidence["limit_library_title"] = source.title
        else:
            # Library access follows the current item even for a reader of the full sweep.
            evidence["limit_library_item_id"] = None
            evidence["limit_library_title"] = None
        for reading in evidence["readings"]:
            limit = reading["upper_limit"]
            reading["above_limit"] = limit is not None and reading["swr"] > limit
        superseded = r.id not in effective
        actions = A.sweep_actions(access, state, r, superseded, readable_effective_ids)
        actions["upload"] = actions["upload"] and len(docs[r.id]) < L.MAX_RECORD_FILES
        views[r.id] = dict(**evidence, id=r.id, system_id=r.system_id, version=editions[r.version_id],
                           version_id=r.version_id, tested_on=r.tested_on, purpose=r.purpose, result=r.result,
                           operator_id=r.operator_id, operator_label=person_label(people.get(r.operator_id)) or evidence["operator_name"],
                           recorded_by_id=r.recorded_by_id if accounts else None, recorded_at=r.recorded_at,
                           task_id=r.task_id, record_id=r.record_id,
                           corrects_id=r.corrects_id, superseded=superseded, review="reviewed" if r.reviewed_at else "reported",
                           reviewed_at=r.reviewed_at, reviewed_by_id=r.reviewed_by_id if accounts else None, outcome_note=note,
                           attachments=docs[r.id], actions=actions)
    return views


@router.get(SWEEPS)
async def sweeps(team_id: int, system_id: int, db: Db, user: Viewer):
    """List readable evidence, including superseded attempts."""
    team, access, state = await context(db, team_id, user, system_id)
    allow(A.antenna_system_actions(access, state)["list_sweeps"])
    system = system_view(access, state, await LOC.team_locations(db, team_id))
    views = await sweep_views(db, team_id, access, state)
    await _support_read(db, access, user, team, "antenna sweeps", lambda a: A.antenna_system_actions(a, state)["list_sweeps"]
                        and all(readable(a, state, r) for r in state.sweeps))
    return dict(items=sorted(views.values(), key=lambda v: (v["tested_on"], v["id"]), reverse=True),
                actions=system["actions"], tasks=system.get("tasks", []))


@router.get(SWEEP)
async def read_sweep(team_id: int, system_id: int, sweep_id: int, db: Db, user: Viewer):
    """Read one private sweep with its attachment list and review."""
    team, access, state = await context(db, team_id, user, system_id)
    row = lookup(state, sweep_id)
    rule = lambda a: readable(a, state, row)
    allow(rule(access))
    await _support_read(db, access, user, team, "antenna sweep", rule)
    return (await sweep_views(db, team_id, access, state, {sweep_id}))[sweep_id]


@router.post(SWEEPS, status_code=201)
async def record(team_id: int, system_id: int, data: S.AntennaSweepInput, db: Db, user: Viewer):
    """Record a sweep on the current setup and optionally satisfy a component or kit task."""
    _, access, state = await context(db, team_id, user, system_id, write=True)
    row = await W.record_sweep(db, state, user, access, data)
    await db.commit()
    return dict(id=row.id, version_id=row.version_id, record_id=row.record_id)


@router.post(SWEEP + "/corrections", status_code=201)
async def correct(team_id: int, system_id: int, sweep_id: int, data: S.AntennaSweepInput, db: Db, user: Viewer):
    """Append a correction on the original configuration, retaining the original attempt."""
    _, access, state = await context(db, team_id, user, system_id, write=True)
    original = lookup(state, sweep_id)
    allow(A.may_correct_sweep(access, state.system, original, original not in W.effective_sweeps(state.sweeps),
                              state.task_version(original)))
    row = await W.append_sweep(db, state, user, access, data, original)
    action = "asset.sweep_corrected"
    history(db, user, state.system, action, result=row.result, sweep_id=row.id)
    await db.commit()
    return dict(id=row.id, version_id=row.version_id, record_id=row.record_id)


@router.post(SWEEP + "/review")
async def review(team_id: int, system_id: int, sweep_id: int, data: S.SweepReview, db: Db, user: Viewer):
    """Record the staff review and its outcome once."""
    _, access, state = await context(db, team_id, user, system_id, write=True)
    row = lookup(state, sweep_id)
    allow(A.may_review_sweep(access, state.system, row, row not in W.effective_sweeps(state.sweeps)))
    row.reviewed_by_id, row.reviewed_at, row.outcome_note = user.id, now(), data.outcome_note
    action = "asset.sweep_reviewed"
    history(db, user, state.system, action, result=row.result, sweep_id=row.id)
    await db.commit()
    return dict(id=row.id, review="reviewed")


@router.get(SWEEP + "/compare")
async def compare(team_id: int, system_id: int, sweep_id: int, db: Db, user: Viewer, partner_id: int | None = None):
    """Compare two readable, effective sweeps on this system, or select a default partner."""
    team, access, state = await context(db, team_id, user, system_id)
    row = lookup(state, sweep_id)
    allow(readable(access, state, row))
    effective = [r for r in W.effective_sweeps(state.sweeps) if readable(access, state, r)]
    if row not in effective:
        raise HTTPException(409, "Compare the corrected sweep.")
    partner = lookup(state, partner_id) if partner_id is not None else W.comparison_partner(row, effective)
    if partner is None:
        raise HTTPException(404, "No comparison sweep available.")
    allow(readable(access, state, partner))
    if partner == row or not A.may_compare_sweep(partner.id, {r.id for r in effective}):
        raise HTTPException(422, "Choose another current sweep.")
    await _support_read(db, access, user, team, "antenna sweep comparison",
                        lambda a: readable(a, state, row) and readable(a, state, partner))
    views = await sweep_views(db, team_id, access, state, {row.id, partner.id})
    return W.compare(views[row.id], views[partner.id])


@router.post(SWEEP + "/attachments", status_code=201)
async def upload(team_id: int, system_id: int, sweep_id: int, db: Db, user: Viewer, file: Annotated[UploadFile, File()]):
    """Attach a private analyzer export, image or document."""
    _, access, state = await context(db, team_id, user, system_id, write=True)
    row = lookup(state, sweep_id)
    allow(A.may_attach_sweep(access, state.system, row, row not in W.effective_sweeps(state.sweeps)))
    name = L.clean_file_name(file.filename)
    content = await L.read_upload(file)
    ext, mime = L.check_upload(name, content, L.SWEEP_TYPES, "Upload a PDF, PNG, JPG, CSV, TXT, S1P or S2P file.")
    await L.check_file_count(db, TeamAntennaSweepDocument.sweep_id, row.id, "sweep")
    pending = await L.store_file(db, team_id, ext, content, L.MAINTENANCE_DOCUMENT_DIR)
    try:
        doc = TeamAntennaSweepDocument(sweep_id=row.id, stored_name=pending.stored_name, file_name=name,
                                       content_type=mime, size=pending.size, sha256=pending.sha256,
                                       recorded_by_id=user.id, recorded_at=now())
        db.add(doc)
        await db.flush()
        pending.keep()
        await db.commit()
    except BaseException:
        pending.discard()
        pending.final.unlink(missing_ok=True)
        raise
    return dict(id=doc.id)


@router.get(SWEEP + "/attachments/{document_id}")
async def download(team_id: int, system_id: int, sweep_id: int, document_id: int, db: Db, user: Viewer):
    """Download an authorized sweep attachment with a private cache policy."""
    team, access, state = await context(db, team_id, user, system_id)
    row = lookup(state, sweep_id)
    rule = lambda a: readable(a, state, row)
    allow(rule(access))
    doc = await db.get(TeamAntennaSweepDocument, document_id)
    if doc is None or doc.sweep_id != row.id:
        raise HTTPException(404, "Attachment not found.")
    path = L.file_path(team_id, doc.stored_name, L.MAINTENANCE_DOCUMENT_DIR)
    if not path.is_file():
        raise HTTPException(404, "Attachment not found.")
    await _support_read(db, access, user, team, "antenna sweep attachment", rule)
    return FileResponse(path, media_type=doc.content_type, headers={
        "Content-Disposition": L.content_disposition(doc.file_name), "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"})
