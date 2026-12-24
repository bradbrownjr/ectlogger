"""Import batches: upload, mapping, decisions, commit, reverse, downloads
and retention. The router (routers/teams_imports.py) checks who may act
(access.may_import_kind) and holds the team write lock; everything here runs
inside that lock and adds to the caller's transaction.

Each kind supplies its writes. Independent rows run in savepoints. Kinds
that share a record across rows can write their revalidated groups together.
"""
import csv
import inspect
import io
import json
from dataclasses import dataclass
from datetime import timedelta
from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm.attributes import flag_modified

from app.models import TeamImportBatch, TeamImportRow
from app.teams import access as A
from app.teams.constants import DISPOSITIONS, PARTICIPATION, STAGES
from app.teams.custom_fields import column_key, load_fields
from app.teams.fields import FIELD_GROUPS
from app.teams.history import record_team_history
from app.teams.imports import rows as R
from app.teams.imports.csvfile import parse_csv
from app.teams.imports.kinds import import_kind
from app.teams.imports.targets import MAPPED_KINDS, TARGETS, Mapping, label_for, suggest_columns, suggest_stage, value_key
from app.teams.members import add_appointment, now
from app.utils import resolve_display_tz, to_display_tz
from app.utils_csv import spreadsheet_cell

DEFAULT_NAMESPACE = "Roster spreadsheet"
DRAFT_DAYS = 14  # an unsent draft batch is deleted, file and all, after this many days
SAMPLE_ROWS = 5
MAX_LISTED_VALUES = 200  # distinct values listed per column for value maps


def _loads(text, default):
    return json.loads(text) if text else default


def _raw(row):
    """{"cells": [...], "problem": text or None}, or None once purged."""
    return json.loads(row.raw) if row.raw is not None else None


def batch_mapping(batch) -> Optional[Mapping]:
    data = _loads(batch.mapping, None)
    return Mapping.from_json(data) if data is not None else None


async def batch_rows(db, batch) -> List[TeamImportRow]:
    return list((await db.scalars(select(TeamImportRow).where(TeamImportRow.batch_id == batch.id)
                                  .order_by(TeamImportRow.row_number, TeamImportRow.id))).all())


def check_draft(batch, version=None):
    if version is not None and batch.version != version:
        raise HTTPException(409, "Someone else changed this import. Reload to see their change.")
    if batch.status == "committed":
        raise HTTPException(409, "This import was already committed.")
    if batch.status == "reversed":
        raise HTTPException(409, "This import was reversed.")


# ========== UPLOAD ==========

async def create_batch(db, team, actor, *, filename, data, kind, namespace) -> TeamImportBatch:
    """Read the file and store a draft batch, one row per data row with its
    cells encrypted. No preview yet: every row is "unmapped" until the
    importer saves a mapping."""
    handler = import_kind(kind)
    parsed = parse_csv(data, kind)
    name = (filename or "").strip()[-200:] or "Uploaded file"
    batch = TeamImportBatch(team_id=team.id, kind=kind, template_version=parsed.template_version,
                            source_name=name, namespace=(namespace or "").strip() or DEFAULT_NAMESPACE,
                            headers=json.dumps(parsed.headers), status="draft",
                            counts=json.dumps(R.counts("unmapped" for _ in parsed.rows)),
                            created_by_id=actor.id, created_at=now(), version=1)
    if len(batch.namespace) > 100:
        raise HTTPException(422, "Enter a namespace of up to 100 characters.")
    db.add(batch)
    await db.flush()
    rows = [dict(batch_id=batch.id, row_number=number, outcome="unmapped", messages="[]",
                 raw=json.dumps({"cells": cells, "problem": parsed.problems.get(number)}))
            for number, cells in parsed.rows]
    if rows and getattr(handler, "write_grouped", None):
        await db.execute(insert(TeamImportRow), rows)
    else:
        db.add_all(TeamImportRow(**values) for values in rows)
    await db.flush()
    return batch


def suggested_mapping(headers, targets=None) -> dict:
    """targets: the team's (TeamState.targets), so a heading naming a team
    field is suggested too; TARGETS if left out."""
    columns = suggest_columns(headers, targets)
    key_column = next((h for h, t in columns.items() if t == "key"), None)
    return {"columns": columns, "key_column": key_column, "date_format": "YYYY-MM-DD",
            "update_policy": "fill_blanks", "value_maps": {}}


# ========== MAPPING ==========

def _prepare_grouped_row_updates(rows):
    """Use the same UPDATE columns even when accepted and rejected rows
    alternate. SQLAlchemy can send the resulting updates as one batch."""
    fields = ("raw", "outcome", "key_value", "messages", "decision", "membership_id", "match_membership_id",
              "record_id", "target_version", "target_profile_version", "changes")
    for row in rows:
        for field in fields:
            flag_modified(row, field)


def _check_value(target, value, state):
    """A value map entry for target, as stored, or raise 422."""
    if value is None:
        return None  # treat this source value as blank: unknown, sets nothing
    kind = target.kind
    if kind == "stage":
        if not isinstance(value, dict) or set(value) - {"stage", "historical_disposition", "participation"}:
            raise HTTPException(422, "A status value means a member status, and may add a disposition or participation.")
        stage = value.get("stage")
        disposition = value.get("historical_disposition")
        participation = value.get("participation")
        if stage not in STAGES:
            raise HTTPException(422, "Choose a listed member status.")
        if disposition is not None and (stage != "historical" or disposition not in DISPOSITIONS):
            raise HTTPException(422, "Why they left goes with the Former status only.")
        if participation is not None and (not isinstance(participation, list)
                                          or any(p not in PARTICIPATION for p in participation)):
            raise HTTPException(422, "Choose listed participation settings.")
        return {k: v for k, v in (("stage", stage), ("historical_disposition", disposition),
                                  ("participation", participation)) if v is not None}
    if kind == "yesno":
        if type(value) is not bool:
            raise HTTPException(422, "A yes or no value means yes, no, or blank.")
        return value
    if kind == "choice":
        if value not in target.choices:
            raise HTTPException(422, f"Choose a listed value for {target.label}.")
        return value
    if kind == "participation":
        if not isinstance(value, list) or not value or any(p not in PARTICIPATION for p in value):
            raise HTTPException(422, "Choose listed participation settings.")
        return list(dict.fromkeys(value))
    if kind == "unit":
        if type(value) is not int or value not in state.units:
            raise HTTPException(422, "Choose an active unit of this team.")
        return value
    raise HTTPException(422, f"{target.label} takes no value map.")


def check_mapping(batch, data, state) -> Mapping:
    headers = _loads(batch.headers, [])
    columns = {}
    for header, target in data.columns.items():
        if header not in headers:
            raise HTTPException(422, "Map only the file's own columns.")
        if target not in state.targets:
            # Includes a team field that is archived or removed: never imported into.
            raise HTTPException(422, "Choose a listed field for each column.")
        columns[header] = target
    if data.key_column is not None:
        if data.key_column not in headers:
            raise HTTPException(422, "Choose one of the file's columns for the key.")
        if columns.get(data.key_column, "key") != "key":
            raise HTTPException(422, "The key column cannot also hold another field.")
        columns[data.key_column] = "key"
    used = {}
    for header, target in columns.items():
        if target != "ignore" and target in used:
            raise HTTPException(422, f"Map only one column to {state.targets[target].label}.")
        used[target] = header
    value_maps = {}
    for target_key, values in data.value_maps.items():
        target = state.targets.get(target_key)
        if target is None or target.kind not in MAPPED_KINDS:
            raise HTTPException(422, "Value maps are for status, yes or no, choice and unit columns.")
        value_maps[target_key] = {value_key(source): _check_value(target, value, state)
                                  for source, value in values.items()}
    return Mapping(columns=columns, key_column=used.get("key"), date_format=data.date_format,
                   update_policy=data.update_policy, value_maps=value_maps)


async def recompute(db, batch, state, *, rows=None) -> List[R.RowResult]:
    """Evaluate every row against the team as it is and store each preview.
    Takes a new batch version."""
    mapping = batch_mapping(batch)
    rows = rows if rows is not None else await batch_rows(db, batch)
    headers = _loads(batch.headers, [])
    inputs = []
    for row in rows:
        raw = _raw(row)
        inputs.append((row.row_number, raw["cells"], row.decision, row.match_membership_id, raw.get("problem")))
    handler = import_kind(batch.kind)
    results = handler.evaluate_rows(inputs, headers, mapping, state)
    if inspect.isawaitable(results):  # a kind whose preview asks the database
        results = await results
    for row, result in zip(rows, results):
        raw = _raw(row)
        raw.pop("dependency_errors", None)
        if result.dependency_errors:
            raw["dependency_errors"] = result.dependency_errors
        row.raw = json.dumps(raw)
        row.outcome = result.outcome
        row.key_value = result.key_value
        row.messages = json.dumps(result.messages)
        row.membership_id = result.membership_id
        row.match_membership_id = result.match_membership_id
        row.record_id = result.record_id
        row.target_version = result.target_version
        row.target_profile_version = result.target_profile_version
        row.changes = json.dumps(result.preview(), default=str)
    if getattr(handler, "write_grouped", None):
        _prepare_grouped_row_updates(rows)
    batch.counts = json.dumps(R.counts(r.outcome for r in results))
    batch.version += 1
    return results


async def set_mapping(db, batch, data, state):
    """Save the mapping and recompute the preview. Decisions made under the
    old mapping are cleared: the rows they judged may now read differently."""
    check_draft(batch, data.version)
    mapping = check_mapping(batch, data, state)
    if data.namespace and data.namespace.strip() != batch.namespace:
        batch.namespace = data.namespace.strip()
        state = await import_kind(batch.kind).load_state(db, batch.team_id, batch.namespace, state.access)
    batch.mapping = json.dumps(mapping.to_json())
    batch.key_column = mapping.key_column
    rows = await batch_rows(db, batch)
    for row in rows:
        row.decision = None
        row.match_membership_id = None
    await recompute(db, batch, state, rows=rows)


def _require_mapping(batch):
    if batch.mapping is None:
        raise HTTPException(409, "Choose what each column holds first.")


async def decide_row(db, batch, row, data, state):
    """Record the importer's decision and recompute. Any row may be decided:
    skipping one of two rows that name the same key or record lets the
    other through, and a row whose cells are wrong stays an error, never
    applied, whatever is decided."""
    check_draft(batch, data.version)
    _require_mapping(batch)
    kind = import_kind(batch.kind)
    kind.decide(row, data, state)
    spread = getattr(kind, "spread_decision", None)
    if spread:  # a choice that covers other rows of the same record
        spread(batch, row, await batch_rows(db, batch))
    await recompute(db, batch, state)


async def accept_suggested(db, batch, version, state) -> int:
    """Accept every review row whose one suggestion matched on callsign or
    email (rows.py preselects only those). Returns how many."""
    check_draft(batch, version)
    _require_mapping(batch)
    rows = await batch_rows(db, batch)
    accepted = 0
    for row in rows:
        if row.outcome == "review" and row.decision is None and row.match_membership_id is not None:
            row.decision = "accept"
            accepted += 1
    await recompute(db, batch, state, rows=rows)
    return accepted


# ========== COMMIT ==========

async def commit_batch(db, team, batch, version, state, actor) -> dict:
    """Apply every accepted row. The preview is computed again under the team
    lock: a row whose record or outcome changed since the importer saw it
    becomes a conflict and is not applied. Returns the counts."""
    check_draft(batch, version)
    _require_mapping(batch)
    rows = await batch_rows(db, batch)
    stored = {row.id: (row.outcome, row.membership_id, row.record_id, row.target_version, row.target_profile_version)
              for row in rows}
    previews = {row.id: _loads(row.changes, {}) for row in rows}
    stored_messages = {row.id: row.messages for row in rows}
    stored_dependencies = {row.id: _raw(row).get("dependency_errors") for row in rows}
    results = await recompute(db, batch, state, rows=rows)
    kind = import_kind(batch.kind)
    write_grouped = getattr(kind, "write_grouped", None)
    eligible = []
    # The preview stays in file order, but kits must exist before their contents.
    pairs = getattr(kind, "commit_order", zip)(rows, results)
    for row, result in pairs:
        outcome, membership_id, record_id, version_seen, profile_version_seen = stored[row.id]
        messages = json.loads(row.messages)
        if outcome == "error":
            # Never applied, whatever the team looks like now.
            row.outcome, row.messages = "error", stored_messages[row.id]
            raw = _raw(row)
            raw.pop("dependency_errors", None)
            if stored_dependencies[row.id]:
                raw["dependency_errors"] = stored_dependencies[row.id]
            row.raw = json.dumps(raw)
            continue
        if outcome in ("skip", "review"):
            row.outcome = "skipped" if outcome == "skip" or getattr(kind, "SKIP_UNDECIDED", False) else "review"
            continue
        if result.outcome == "skip":
            # A member's write rule may have changed since the preview.
            row.outcome = "skipped"
            continue
        preview = (outcome, membership_id, record_id, version_seen, profile_version_seen,
                   previews[row.id].get("created_at"), previews[row.id].get("context", {}).get("token"))
        current = (result.outcome, result.membership_id, result.record_id, result.target_version,
                   result.target_profile_version, result.record_created_at, result.preview_context.get("token"))
        if result.outcome == "error" or current != preview:
            row.outcome = "conflict"
            subject = getattr(kind, "CONFLICT_SUBJECT", "roster")
            row.messages = json.dumps(messages if result.outcome == "error" else [
                {"column": "", "text": f"The {subject} changed after the preview, so this row was not applied."}])
            continue
        if write_grouped:
            eligible.append((row, result))
            continue
        try:
            async with db.begin_nested():
                write = kind.create_record if outcome == "create" else kind.update_record
                member_id, version_after, profile_version, changes = await write(db, team, batch, result, state, actor)
        except HTTPException as exc:
            # The savepoint undid the row's writes. Its detail is the hand
            # edit's own fixed wording ("Unit 412 was issued before..."), never
            # a contact value.
            row.outcome = "conflict"
            row.messages = json.dumps([{"column": "", "text": str(exc.detail)}])
            continue
        row.membership_id = member_id
        row.record_id = result.record_id
        row.target_version, row.target_profile_version = version_after, profile_version
        row.changes = json.dumps(changes, default=str)
        row.outcome = ("created" if outcome == "create" else "updated" if changes["applied"] else "unchanged")
    if write_grouped:
        await write_grouped(db, team, batch, eligible, state, actor)
    final_version = getattr(kind, "final_version", None)
    for row in rows:
        if row.outcome not in ("created", "updated", "unchanged"):
            row.changes = None  # nothing was applied; the cells stay in raw until retention
        elif final_version:
            row.target_version = final_version(row, state)
    if write_grouped:
        _prepare_grouped_row_updates(rows)
    counts = R.counts(row.outcome for row in rows)
    batch.counts = json.dumps(counts)
    batch.status = "committed"
    batch.committed_at, batch.committed_by_id = now(), actor.id
    record_team_history(db, team.id, "import.committed", actor, None,
                        {"batch_id": batch.id, "kind": batch.kind, "counts": counts})
    return counts


def reconciles(counts) -> bool:
    return sum(v for k, v in counts.items() if k not in ("rows", "reversal")) == counts.get("rows", 0)


# ========== REVERSE ==========

APPLIED = ("created", "updated")  # row outcomes that wrote to a record


async def _refuse_if_newer_import(db, team, batch, actor):
    """Refuse to reverse an import while a newer import, committed and not
    reversed, changed any of the same records. Reversing the older first
    would leave its values behind once the newer is reversed too (the newer
    one puts back what it found). The message names each newer import by its
    file name and day only, in the reverser's own time zone (UTC when they
    have none set)."""
    record = import_kind(batch.kind).record_column
    mine = select(record).where(
        TeamImportRow.batch_id == batch.id, TeamImportRow.outcome.in_(APPLIED),
        record.is_not(None))
    overlap = (TeamImportBatch.kind == batch.kind) & TeamImportBatch.id.in_(
        select(TeamImportRow.batch_id).where(TeamImportRow.outcome.in_(APPLIED), record.in_(mine)))
    if batch.kind == "stations":
        overlap |= (TeamImportBatch.kind == "capabilities") & TeamImportBatch.id.in_(
            select(TeamImportRow.batch_id).where(TeamImportRow.outcome.in_(APPLIED),
                                                TeamImportRow.record_id.in_(mine)))
    if batch.kind == "members":
        # Removing a member also removes their equipment. Let the coordinator
        # reverse the dependent import first, while both batches can still be undone.
        created_members = select(TeamImportRow.membership_id).where(
            TeamImportRow.batch_id == batch.id, TeamImportRow.outcome == "created")
        overlap |= (TeamImportBatch.kind != batch.kind) & TeamImportBatch.id.in_(
            select(TeamImportRow.batch_id).where(TeamImportRow.outcome.in_(APPLIED),
                                                TeamImportRow.membership_id.in_(created_members)))
    newer = (await db.scalars(select(TeamImportBatch).where(
        TeamImportBatch.team_id == team.id, TeamImportBatch.status == "committed",
        TeamImportBatch.id != batch.id, overlap,
        (TeamImportBatch.committed_at > batch.committed_at)
        | ((TeamImportBatch.committed_at == batch.committed_at) & (TeamImportBatch.id > batch.id)),
    ).order_by(TeamImportBatch.committed_at, TeamImportBatch.id))).all()
    if not newer:
        return
    zone = resolve_display_tz(actor)
    names = "; ".join(
        f"{b.source_name}, imported {to_display_tz(b.committed_at, zone).date().isoformat()}"
        + ("" if zone else " (UTC)") for b in newer)
    raise HTTPException(409, f"A newer import changed some of these records. Reverse it first: {names}.")


async def reverse_batch(db, team, batch, version, state, actor) -> dict:
    """Undo a committed import where nothing has happened since (5.11:
    "reversal of untouched imported changes"). A field or record changed
    after the import is left as it is and listed. Its keys go with each
    removed record, and with each existing record it fully restored or left
    unchanged; a kept record keeps its key, since the import's values on it
    still came from that row."""
    if batch.version != version:
        raise HTTPException(409, "Someone else changed this import. Reload to see their change.")
    if batch.status == "draft":
        raise HTTPException(409, "This import has not been committed.")
    if batch.status == "reversed":
        raise HTTPException(409, "This import was already reversed.")
    if batch.purged_at is not None:
        raise HTTPException(409, "This import is too old to reverse.")
    reversed_rows = kept = 0
    rows = await batch_rows(db, batch)
    kind = import_kind(batch.kind)
    reverse_grouped = getattr(kind, "reverse_grouped", None)
    if reverse_grouped:
        await reverse_grouped(db, team, batch, rows, state)
    else:
        await _refuse_if_newer_import(db, team, batch, actor)
    reversal_order = getattr(kind, "reversal_order", None)
    if batch.kind == "capabilities":
        rows.reverse()
    elif reversal_order:
        rows = await reversal_order(db, team, rows, state)
    for index, row in enumerate(rows):
        if not reverse_grouped:
            await kind.reverse_row(db, team, batch, row, state, actor)
        if batch.kind == "capabilities" and row.outcome == "reversed":
            for earlier in rows[index + 1:]:
                if earlier.record_id == row.record_id and earlier.outcome == "created" and earlier.target_version == row.target_version - 1:
                    earlier.target_version = state.stations[row.record_id].version
                    break
        reversed_rows += row.outcome == "reversed"
        kept += row.outcome == "kept"
    finish = getattr(kind, "finish_reversal", None)
    if finish:
        await finish(db, team, rows, actor)
    counts = {**_loads(batch.counts, {}), "reversal": {"reversed": reversed_rows, "kept": kept}}
    batch.counts = json.dumps(counts)
    batch.status = "reversed"
    batch.reversed_at, batch.reversed_by_id = now(), actor.id
    batch.version += 1
    details = {"batch_id": batch.id, "restored": reversed_rows, "conflicts": kept}
    reversal_details = getattr(kind, "reversal_details", None)
    if reversal_details:
        details.update(kind=batch.kind, **reversal_details(rows, state))
    record_team_history(db, team.id, "import.reversed", actor, None, details)
    return counts


# ========== READS AND DOWNLOADS ==========

def value_needs(batch, rows, state) -> List[dict]:
    """Per mapped column that needs one, the distinct source values and what
    each is mapped to. Stage lists every value (a status always needs its
    meaning said); the others list only values not recognized as they are."""
    mapping = batch_mapping(batch)
    if mapping is None:
        return []
    headers = _loads(batch.headers, [])
    needs = []
    for header, key in mapping.columns.items():
        target = state.targets.get(key)
        if target is None or target.kind not in MAPPED_KINDS:
            continue
        index = headers.index(header)
        seen: Dict[str, dict] = {}
        for row in rows:
            raw = _raw(row)
            if raw is None or index >= len(raw["cells"]):
                continue
            cell = R.source_cell(raw["cells"][index])  # as read_row reads it, so a value map keys the same text
            if not cell:
                continue
            if target.kind == "unit":
                recognized = R.resolve_unit(state, cell)[0] is not None
            elif target.kind == "stage":
                recognized = False
            else:
                recognized = R.recognize(target, cell) is not None
            if recognized:
                continue
            entry = seen.setdefault(value_key(cell), {"value": cell, "rows": 0})
            entry["rows"] += 1
        maps = mapping.value_maps.get(key, {})
        values = []
        for vkey, entry in list(seen.items())[:MAX_LISTED_VALUES]:
            values.append({**entry, "mapped": vkey in maps, "maps_to": maps.get(vkey),
                           "suggestion": suggest_stage(entry["value"]) if target.kind == "stage" else None})
        needs.append({"target": key, "column": header, "values": values, "more": len(seen) > MAX_LISTED_VALUES})
    return needs


def targets_list(state=None) -> List[dict]:
    """What a column can fill: the built-in targets, then the team's active
    fields ("custom:<key>", group "team_fields") when state is given."""
    targets = state.targets if state is not None else TARGETS
    return [{"key": t.key, "label": t.label, "kind": t.kind, "group": t.group,
             "choices": [{"value": c, "label": label_for(t, c)} for c in t.choices]} for t in targets.values()]


@dataclass
class OwnNotes:
    """What a reader of an import may not see: the staff-only values its file
    or preview holds about their own record (access.member_read_groups). A
    file another leader uploaded can hold them."""
    membership_id: int
    targets: set
    columns: set  # positions in the file

    def about(self, row) -> bool:
        """Matched to their record, or suggested as a match for it."""
        suggested = {s["membership_id"] for s in (_loads(row.changes, None) or {}).get("suggestions", [])}
        return self.membership_id in {row.membership_id, row.match_membership_id} | suggested


async def own_notes(db, batch, access) -> Optional[OwnNotes]:
    if batch.kind != "members" or access.membership_id is None:
        return None
    targets = {name for name, group in FIELD_GROUPS.items() if group == A.RESTRICTED}
    targets |= {column_key(f) for f in await load_fields(db, batch.team_id) if f.audience == "staff"}
    mapping = batch_mapping(batch)
    columns = {i for i, header in enumerate(_loads(batch.headers, []))
               if mapping is not None and mapping.columns.get(header) in targets}
    return OwnNotes(access.membership_id, targets, columns)


def row_cells(row, notes: Optional[OwnNotes]) -> Optional[list]:
    """The row as it was in the file, None once purged."""
    raw = _raw(row)
    if raw is None:
        return None
    if notes is None or not notes.about(row):
        return raw["cells"]
    return ["" if i in notes.columns else cell for i, cell in enumerate(raw["cells"])]


def row_response(row, notes: Optional[OwnNotes]) -> dict:
    changes = _loads(row.changes, None)
    raw = _raw(row)
    result = {
        "id": row.id, "row_number": row.row_number, "key_value": row.key_value, "outcome": row.outcome,
        "decision": "accept" if row.decision == "second" else row.decision, "membership_id": row.membership_id,
        "match_membership_id": row.match_membership_id, "messages": json.loads(row.messages or "[]"),
        "cells": row_cells(row, notes),
    }
    if raw is not None and raw.get("dependency_errors"):
        result["dependency_errors"] = raw["dependency_errors"]
    if changes is not None and "items" in changes:
        items = changes["items"]
        if notes is not None and notes.about(row):
            items = [{**item, "current": None, "new": None} if item["field"] in notes.targets else item
                     for item in items]
        result.update(items=items, suggestions=changes["suggestions"],
                      not_imported=changes["not_imported"])
        if changes.get("context", {}).get("duplicate"):
            result["duplicate_activity"] = True
    elif changes is not None:
        result["applied"] = changes.get("applied", {})
        if notes is not None and notes.about(row):
            result["applied"] = {k: v for k, v in result["applied"].items() if k not in notes.targets}
        # Fields the import recorded waiting for review (an imported title).
        result["pending_review"] = changes.get("pending", [])
    return result


def corrections_csv(batch, rows, notes: Optional[OwnNotes]) -> bytes:
    """The rows with errors or conflicts, as they were in the file, with a
    first column saying what to fix. Every cell is spreadsheet-safe."""
    headers = _loads(batch.headers, [])
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["Problem", *headers])
    for row in rows:
        if row.outcome not in ("error", "conflict"):
            continue
        problems = "; ".join(f"{m['column']}: {m['text']}" if m.get("column") else m["text"]
                             for m in json.loads(row.messages or "[]"))
        writer.writerow([spreadsheet_cell(v) for v in [problems, *row_cells(row, notes)]])
    return buffer.getvalue().encode("utf-8-sig")


async def purge_imports(db, team_id, days, at) -> int:
    """Delete draft batches older than DRAFT_DAYS, and for committed or
    reversed batches committed more than `days` ago (None keeps), clear
    every row's cells and applied changes. Counts and row outcomes stay;
    such a batch can no longer be reversed. Returns how many batches."""
    purged = 0
    drafts = (await db.scalars(select(TeamImportBatch.id).where(
        TeamImportBatch.team_id == team_id, TeamImportBatch.status == "draft",
        TeamImportBatch.created_at < at - timedelta(days=DRAFT_DAYS)))).all()
    if drafts:
        await db.execute(delete(TeamImportRow).where(TeamImportRow.batch_id.in_(drafts)))
        await db.execute(delete(TeamImportBatch).where(TeamImportBatch.id.in_(drafts)))
        purged += len(drafts)
    if days is not None:
        old = (await db.scalars(select(TeamImportBatch.id).where(
            TeamImportBatch.team_id == team_id, TeamImportBatch.status.in_(("committed", "reversed")),
            TeamImportBatch.purged_at.is_(None),
            func.coalesce(TeamImportBatch.committed_at, TeamImportBatch.created_at) < at - timedelta(days=days)
        ))).all()
        if old:
            await db.execute(update(TeamImportRow).where(TeamImportRow.batch_id.in_(old)).values(raw=None, changes=None))
            await db.execute(update(TeamImportBatch).where(TeamImportBatch.id.in_(old)).values(purged_at=at))
            purged += len(old)
    return purged
