"""Roster import: upload a CSV, map its columns, review the preview, commit,
and reverse (TEAM-MANAGEMENT-NOTES.md 5.11). The rules are in
app/teams/imports/; this file checks who may act and holds the team write
lock around every write.

Who: access.may_import_kind, using the stored kind for a batch. Support access (a site
administrator in admin mode) is refused on every route except the list of
imports, which it reads like other support reads, with no values.

Every write takes the batch's version and returns the new one; a stale
version is 409. Nothing here sends email, invites, links an account,
grants a permission or changes a sharing choice.
"""
import json
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import select

from app import schemas as S
from app.models import TeamImportBatch, TeamImportRow, TeamPolicySetting, User
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.routers.teams_export import download_headers
from app.teams import access as A
from app.teams.history import record_team_history
from app.teams.imports.kinds import import_kind
from app.teams.imports import service as I
from app.teams.imports.csvfile import MAX_BYTES
from app.teams.people import account_label
from app.teams.policy import settings_dict

router = APIRouter()


def _no_store(response: Response) -> None:
    """An import's reads hold restricted source values (the file's cells): no
    browser or proxy may keep a copy (the downloads already say so)."""
    response.headers["Cache-Control"] = "no-store"


async def _importer(db, team_id, user, kind, *, write=False):
    return await _team_for(db, team_id, user, lambda a: A.may_import_kind(a, kind), write=write)


async def _batch(db, team_id, user, batch_id, *, write=False):
    """Check the stored kind before returning any source values or allowing a write."""
    team, access = await _team_for(db, team_id, user, A.may_import_any, write=write)
    batch = await db.scalar(select(TeamImportBatch).where(
        TeamImportBatch.id == batch_id, TeamImportBatch.team_id == team.id))
    if batch is None:
        raise HTTPException(404, "Import not found.")
    if not A.may_import_kind(access, batch.kind):
        raise HTTPException(403, "You do not have permission for this kind of import.")
    return team, access, batch


async def _labels(db, batches):
    ids = {i for b in batches for i in (b.created_by_id, b.committed_by_id, b.reversed_by_id) if i}
    users = (await db.scalars(select(User).where(User.id.in_(ids)))).all() if ids else []
    return {u.id: account_label(u) for u in users}


async def _purge_days(db, team):
    rows = (await db.scalars(select(TeamPolicySetting).where(TeamPolicySetting.team_id == team.id))).all()
    return settings_dict(rows)["retention.import_source_days"]


def _summary(batch, labels, days):
    """A batch without any value from the file: who, when, file name, kind,
    status and counts."""
    counts = json.loads(batch.counts or "{}")
    purge_after = None
    if batch.committed_at is not None and batch.purged_at is None and type(days) is int and days > 0:
        purge_after = batch.committed_at + timedelta(days=days)
    return {
        "id": batch.id, "kind": batch.kind, "status": batch.status, "source_name": batch.source_name,
        "namespace": batch.namespace, "template_version": batch.template_version,
        "created_at": batch.created_at, "created_by": labels.get(batch.created_by_id),
        "committed_at": batch.committed_at, "committed_by": labels.get(batch.committed_by_id),
        "reversed_at": batch.reversed_at, "reversed_by": labels.get(batch.reversed_by_id),
        "purged": batch.purged_at is not None, "source_purge_after": purge_after,
        "counts": counts, "reconciled": I.reconciles(counts), "version": batch.version,
    }


async def _detail(db, team, batch, access):
    """The batch, its mapping (or the suggested one), what still needs a
    value map, the first rows as uploaded, and the targets to choose from."""
    rows = await I.batch_rows(db, batch)
    handler = import_kind(batch.kind)
    state = await handler.load_state(db, team.id, batch.namespace, access)
    headers = json.loads(batch.headers)
    notes = await I.own_notes(db, batch, access)
    result = _summary(batch, await _labels(db, [batch]), await _purge_days(db, team))
    result.update(
        headers=headers,
        key_column=batch.key_column,
        mapping=json.loads(batch.mapping) if batch.mapping else None,
        suggested_mapping=I.suggested_mapping(headers, state.targets),
        value_needs=I.value_needs(batch, rows, state),
        sample_rows=[{"row_number": r.row_number, "cells": I.row_cells(r, notes)}
                     for r in rows[:I.SAMPLE_ROWS] if r.raw is not None],
        targets=I.targets_list(state),
    )
    preview_detail = getattr(handler, "preview_detail", None)
    if preview_detail:
        result.update(preview_detail(rows, state))
    return result


# ========== BATCHES ==========

@router.get("/{team_id}/imports", dependencies=[Depends(_no_store)])
async def list_imports(team_id: int, db: Db, user: Viewer):
    """Imports, newest first, with no values from the files:
    [{id, kind, status, source_name, namespace, template_version,
    created_at, created_by, committed_at, committed_by, reversed_at,
    reversed_by, purged, source_purge_after, counts, reconciled, version}]."""
    team, access = await _team_for(db, team_id, user, A.may_list_imports)
    batches = (await db.scalars(select(TeamImportBatch).where(TeamImportBatch.team_id == team.id)
                                .order_by(TeamImportBatch.created_at.desc(), TeamImportBatch.id.desc()))).all()
    batches = [b for b in batches if A.may_list_imports(access, b.kind)]
    labels = await _labels(db, batches)
    days = await _purge_days(db, team)
    await _support_read(db, access, user, team, "imports", A.may_import_any)
    return [_summary(b, labels, days) for b in batches]


@router.post("/{team_id}/imports", status_code=201)
async def upload_import(team_id: int, db: Db, user: Viewer, file: UploadFile = File(...),
                        kind: str = Form("members"), namespace: str | None = Form(None)):
    """Upload a CSV (multipart: file, kind=members, namespace optional,
    default "Roster spreadsheet"). Limits: 2 MB (413), 2,000 data rows, 60
    columns, 2,000 characters a cell (422). Returns the batch detail (see
    get_import) with every row "unmapped" and a suggested mapping."""
    team, access = await _importer(db, team_id, user, kind, write=True)
    data = await file.read(MAX_BYTES + 1)
    batch = await I.create_batch(db, team, user, filename=file.filename, data=data, kind=kind, namespace=namespace)
    result = await _detail(db, team, batch, access)
    await db.commit()
    return result


@router.get("/{team_id}/imports/reference-keys.csv")
async def reference_keys(team_id: int, db: Db, user: Viewer, namespace: str = Query(..., min_length=1, max_length=100),
                         kind: str = "members"):
    """Records of this kind with their keys in `namespace` (blank if none)
    and identifying fields. Recorded in the team history."""
    team, access = await _importer(db, team_id, user, kind)
    handler = import_kind(kind)
    state = await handler.load_state(db, team.id, namespace.strip(), access)
    body, count = handler.reference_keys_csv(state)
    record_team_history(db, team.id, "import.keys_exported", user, None,
                        {"namespace": namespace.strip(), "rows": count})
    await db.commit()
    prefix = "reference-keys" if kind == "members" else f"{kind}-reference-keys"
    return Response(body, media_type="text/csv", headers=download_headers(team, prefix + "-{day}.csv"))


@router.get("/{team_id}/imports/template.csv")
async def import_template(team_id: int, db: Db, user: Viewer, example: bool = Query(False), kind: str = "members"):
    """Download the selected kind's blank template or synthetic example in UTF-8."""
    team, access = await _importer(db, team_id, user, kind)
    handler = import_kind(kind)
    state = await handler.load_state(db, team.id, I.DEFAULT_NAMESPACE, access)
    suffix = f"{kind}-example.csv" if example else f"{kind}-template.csv"
    return Response(handler.template_csv(state, example), media_type="text/csv; charset=utf-8",
                    headers=download_headers(team, suffix))


@router.get("/{team_id}/imports/{batch_id}", dependencies=[Depends(_no_store)])
async def get_import(team_id: int, batch_id: int, db: Db, user: Viewer):
    """The batch summary plus: headers; key_column; mapping (null until
    saved); suggested_mapping {columns, key_column, date_format,
    update_policy, value_maps}; value_needs [{target, column, values:
    [{value, rows, mapped, maps_to, suggestion}], more}]; sample_rows (the
    first 5, as uploaded; none once purged); targets [{key, label, kind,
    group, choices}], including the team's active fields as "custom:<key>"
    (group "team_fields")."""
    team, access, batch = await _batch(db, team_id, user, batch_id)
    return await _detail(db, team, batch, access)


@router.delete("/{team_id}/imports/{batch_id}")
async def delete_import(team_id: int, batch_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Delete a draft import, its rows and their cells. A committed import
    stays as the record of what it did."""
    team, _, batch = await _batch(db, team_id, user, batch_id, write=True)
    I.check_draft(batch, data.version)
    for row in await I.batch_rows(db, batch):
        await db.delete(row)
    await db.delete(batch)
    await db.commit()
    return {"id": batch_id}


@router.put("/{team_id}/imports/{batch_id}/mapping")
async def save_mapping(team_id: int, batch_id: int, data: S.TeamImportMapping, db: Db, user: Viewer):
    """Save what each column holds and recompute every row's preview.
    Body: {version, columns: {header: target}, key_column, namespace,
    date_format, update_policy, value_maps: {target: {source value: meaning}}}.
    A stage value means {stage, historical_disposition?, participation?};
    yes/no means true or false; a choice means one of the target's choices;
    participation a list; unit a unit id; null means blank. Clears earlier
    row decisions. Returns the batch detail."""
    team, access, batch = await _batch(db, team_id, user, batch_id, write=True)
    state = await import_kind(batch.kind).load_state(db, team.id, batch.namespace, access)
    await I.set_mapping(db, batch, data, state)
    await db.flush()
    result = await _detail(db, team, batch, access)
    await db.commit()
    return result


# ========== ROWS ==========

@router.get("/{team_id}/imports/{batch_id}/rows", dependencies=[Depends(_no_store)])
async def list_rows(team_id: int, batch_id: int, db: Db, user: Viewer, outcome: str | None = None,
                    offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    """{total, rows: [{id, row_number, key_value, outcome, decision,
    membership_id, match_membership_id, messages: [{column, text}], cells
    (null once purged), and while a draft: items [{field, label, current,
    new, action (set|change|same|account), applied, note?}], suggestions
    [{membership_id, name, callsign, by}], not_imported [header]; once
    committed: applied {field: [old, new]}}]}."""
    team, access, batch = await _batch(db, team_id, user, batch_id)
    query = select(TeamImportRow).where(TeamImportRow.batch_id == batch.id)
    if outcome:
        query = query.where(TeamImportRow.outcome == outcome)
    rows = (await db.scalars(query.order_by(TeamImportRow.row_number, TeamImportRow.id))).all()
    notes = await I.own_notes(db, batch, access)
    return {"total": len(rows), "rows": [I.row_response(r, notes) for r in rows[offset:offset + limit]]}


@router.put("/{team_id}/imports/{batch_id}/rows/{row_id}")
async def decide_row(team_id: int, batch_id: int, row_id: int, data: S.TeamImportRowDecision, db: Db, user: Viewer):
    """Accept or skip one row. accept with match_membership_id updates that
    record; with null it makes a new one. A row whose key already names a
    record can only be accepted for that record. Returns {version, row}."""
    team, access, batch = await _batch(db, team_id, user, batch_id, write=True)
    row = await db.scalar(select(TeamImportRow).where(TeamImportRow.id == row_id, TeamImportRow.batch_id == batch.id))
    if row is None:
        raise HTTPException(404, "Row not found.")
    state = await import_kind(batch.kind).load_state(db, team.id, batch.namespace, access)
    await I.decide_row(db, batch, row, data, state)
    await db.commit()
    return {"version": batch.version, "counts": json.loads(batch.counts), "row": I.row_response(row, await I.own_notes(db, batch, access))}


@router.post("/{team_id}/imports/{batch_id}/rows/accept-suggested")
async def accept_suggested(team_id: int, batch_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Accept every review row whose only suggestion matched on callsign or
    email. Returns {accepted, version, counts}."""
    team, access, batch = await _batch(db, team_id, user, batch_id, write=True)
    state = await import_kind(batch.kind).load_state(db, team.id, batch.namespace, access)
    accepted = await I.accept_suggested(db, batch, data.version, state)
    await db.commit()
    return {"accepted": accepted, "version": batch.version, "counts": json.loads(batch.counts)}


# ========== COMMIT AND REVERSE ==========

@router.post("/{team_id}/imports/{batch_id}/commit")
async def commit_import(team_id: int, batch_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Apply the accepted rows. counts: {rows, created, updated, unchanged,
    skipped, review, error, conflict}; reconciled says they add up to rows.
    A committed import cannot be committed again (409). Returns the batch
    summary."""
    team, access, batch = await _batch(db, team_id, user, batch_id, write=True)
    state = await import_kind(batch.kind).load_state(db, team.id, batch.namespace, access)
    await I.commit_batch(db, team, batch, data.version, state, user)
    await db.commit()
    return _summary(batch, await _labels(db, [batch]), await _purge_days(db, team))


@router.post("/{team_id}/imports/{batch_id}/reverse")
async def reverse_import(team_id: int, batch_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Undo what the import did where nothing changed since. counts gains
    reversal: {reversed, kept}; rows left as they are carry outcome "kept"
    and messages naming the fields. 409 when already reversed, not
    committed, or too old to reverse."""
    team, access, batch = await _batch(db, team_id, user, batch_id, write=True)
    state = await import_kind(batch.kind).load_state(db, team.id, batch.namespace, access)
    await I.reverse_batch(db, team, batch, data.version, state, user)
    await db.commit()
    return _summary(batch, await _labels(db, [batch]), await _purge_days(db, team))


@router.get("/{team_id}/imports/{batch_id}/corrections.csv")
async def corrections(team_id: int, batch_id: int, db: Db, user: Viewer):
    """The rows with errors or conflicts as they were in the file, with a
    first column "Problem". The importer's own data, so no history row."""
    team, access, batch = await _batch(db, team_id, user, batch_id)
    if batch.purged_at is not None:
        raise HTTPException(409, "This import's original rows were deleted under the retention settings.")
    body = I.corrections_csv(batch, await I.batch_rows(db, batch), await I.own_notes(db, batch, access))
    return Response(body, media_type="text/csv", headers=download_headers(team, f"import-{batch.id}-corrections-{{day}}.csv"))
