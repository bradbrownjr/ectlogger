"""Import batches: upload, mapping, decisions, commit, reverse, downloads
and retention. The router (routers/teams_imports.py) checks who may act
(access.may_import) and holds the team write lock; everything here runs
inside that lock and adds to the caller's transaction.

Commit and reverse write records only through the hand edit's own
functions (app/teams/members.py): new_member_record, write_profile_fields,
change_stage, assign_number, assign_unit, add_appointment,
remove_unit_assignment, clear_unit_number; app/teams/issued_items.py's
add_item and change_item; and app/teams/training.py's add_record. Each accepted row runs in its
own savepoint, so a row that fails part way leaves nothing behind.
"""
import csv
import io
import json
from datetime import date, timedelta
from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update

from app.models import (
    TeamAppointment, TeamExternalKey, TeamImportBatch, TeamImportRow, TeamIssuedItem, TeamMembership,
    TeamTrainingRecord, TeamUnitAssignment,
)
from app.teams import access as A
from app.teams.constants import DISPOSITIONS, PARTICIPATION, STAGES
from app.teams import custom_fields as C
from app.teams.custom_fields import apply_values
from app.teams.history import record_team_history
from app.teams.imports import rows as R
from app.teams.imports.csvfile import parse_csv
from app.teams.issued_items import ITEM_FIELDS, add_item, change_item, history_details
from app.teams.imports.targets import (
    ISSUED_TARGETS, MAPPED_KINDS, TARGETS, TEMPLATE_KIND, Mapping, label_for, suggest_columns, suggest_stage, value_key,
)
from app.teams.members import (
    add_appointment, assign_number, assign_unit, bump_membership, change_stage, check_new_record_units,
    clear_unit_number, new_member_record, now, profile_changes, remove_unit_assignment, require_member_rule,
    write_profile_fields,
)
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
    if kind != TEMPLATE_KIND:
        raise HTTPException(422, "Choose a kind of import this team can use.")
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
    for number, cells in parsed.rows:
        db.add(TeamImportRow(batch_id=batch.id, row_number=number, outcome="unmapped", messages="[]",
                             raw=json.dumps({"cells": cells, "problem": parsed.problems.get(number)})))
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

def _check_value(target, value, state):
    """A value map entry for target, as stored, or raise 422."""
    if value is None:
        return None  # treat this source value as blank: unknown, sets nothing
    kind = target.kind
    if kind == "stage":
        if not isinstance(value, dict) or set(value) - {"stage", "historical_disposition", "participation"}:
            raise HTTPException(422, "A status value means a stage, and may add a disposition or participation.")
        stage = value.get("stage")
        disposition = value.get("historical_disposition")
        participation = value.get("participation")
        if stage not in STAGES:
            raise HTTPException(422, "Choose a listed stage.")
        if disposition is not None and (stage != "historical" or disposition not in DISPOSITIONS):
            raise HTTPException(422, "Why they left goes with the Former stage only.")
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
    results = R.evaluate_rows(inputs, headers, mapping, state)
    for row, result in zip(rows, results):
        row.outcome = result.outcome
        row.key_value = result.key_value
        row.messages = json.dumps(result.messages)
        row.membership_id = result.membership_id
        row.match_membership_id = result.match_membership_id
        row.target_version = result.target_version
        row.target_profile_version = result.target_profile_version
        row.changes = json.dumps(result.preview(), default=str)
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
        state = await R.load_state(db, batch.team_id, batch.namespace, state.access)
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
    match = data.match_membership_id if data.decision == "accept" else None
    if match is not None and match not in state.records:
        raise HTTPException(404, "Member not found.")
    keyed = state.keys.get(row.key_value) if row.key_value else None
    if keyed is not None and keyed in state.records and match not in (None, keyed):
        raise HTTPException(409, "This row's key already names a record.")
    row.decision = data.decision
    row.match_membership_id = keyed if keyed is not None and data.decision == "accept" else match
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

def _key_row(db, batch, result, record_id):
    if result.new_key and result.key_value:
        db.add(TeamExternalKey(team_id=batch.team_id, namespace=batch.namespace, kind=R.KEY_KIND,
                               key=result.key_value, record_id=record_id, batch_id=batch.id, created_at=now()))


async def _create_record(db, team, batch, result, state, actor):
    apply = result.apply
    membership_values = apply["membership"]
    unit_ids = [apply["unit"]] if "unit" in apply else []
    await check_new_record_units(db, team.id, state.access, membership_values["stage"], unit_ids)
    member, profile = await new_member_record(
        db, team.id, actor, stage=membership_values["stage"],
        historical_disposition=membership_values.get("historical_disposition"),
        historical_on=membership_values.get("historical_on"), joined_on=membership_values.get("joined_on"),
        profile_fields=apply["profile"], unit_ids=unit_ids)
    record_team_history(db, team.id, "member.imported", actor, member, {"batch_id": batch.id})
    applied = {name: [None, R.plain(value)] for name, value in {**apply["profile"], **membership_values}.items()}
    refs = {}
    if "unit_number" in apply:
        await assign_number(db, member, apply["unit_number"], actor)
        applied["unit_number"] = [None, apply["unit_number"]]
    if "title" in apply:
        # Recorded waiting for review: an import never approves an appointment (5.11).
        appointment = await add_appointment(db, member, {"title": apply["title"]}, actor, pending=True)
        applied["title"] = [None, appointment.title]
        refs["appointment_id"] = appointment.id
        refs["pending"] = ["title"]
    if apply.get("custom"):
        # A new record: its first values take no extra profile version.
        await apply_values(db, member.id, {}, _custom_writes(state, apply["custom"]), actor)
        applied.update({name: [None, value] for name, value in apply["custom"].items()})
    if apply.get("issued"):
        refs["issued"] = await _apply_issued(db, team, member, apply["issued"], state, actor, applied)
    if apply.get("training"):
        refs["training"] = await _apply_training(db, team, member, apply["training"], actor, applied)
    await db.flush()
    if unit_ids:
        refs["assignment_id"] = await db.scalar(select(TeamUnitAssignment.id).where(
            TeamUnitAssignment.membership_id == member.id))
        applied["unit"] = [None, R.unit_path(state, unit_ids[0])]
    _key_row(db, batch, result, member.id)
    return member, profile, {"applied": applied, **refs}


async def _update_record(db, team, batch, result, state, actor):
    membership, _user, profile = state.records[result.membership_id][:3]
    apply = result.apply
    applied, refs = {}, {}
    # The writes that can refuse (change_stage keeps the last administrator)
    # go first; the savepoint around the row undoes any write before a refusal.
    if apply["membership"]:
        old = {name: R.plain(getattr(membership, name)) for name in apply["membership"]}
        await change_stage(db, membership, dict(apply["membership"]), actor)
        applied.update({name: [old[name], R.plain(value)] for name, value in apply["membership"].items()})
    if "unit_number" in apply:
        old = membership.unit_number
        await assign_number(db, membership, apply["unit_number"], actor)
        applied["unit_number"] = [old, apply["unit_number"]]
    if "unit" in apply:
        unit = state.units[apply["unit"]]
        scoped = A.MemberTarget(membership_id=membership.id, stage=membership.stage, unit_ids=frozenset({unit.id}))
        require_member_rule(state.access, scoped, A.may_manage_member)
        assignment = await assign_unit(db, membership, unit, False, actor)
        applied["unit"] = [None, R.unit_path(state, unit.id)]
        refs["assignment_id"] = assignment.id
    if "title" in apply:
        appointment = await add_appointment(db, membership, {"title": apply["title"]}, actor, pending=True)
        applied["title"] = [None, appointment.title]
        refs["appointment_id"] = appointment.id
        refs["pending"] = ["title"]
    fields = profile_changes(profile, apply["profile"]) if apply["profile"] else []
    custom = apply.get("custom", {})
    if fields or custom:
        old = {name: getattr(profile, name) for name in fields}
        old["participation"] = json.loads(old["participation"]) if "participation" in old else None
        # One profile version for the profile fields and team fields together.
        write_profile_fields(profile, apply["profile"], fields, actor)
        applied.update({name: [R.plain(old[name]), R.plain(apply["profile"][name])] for name in fields})
    if custom:
        existing = state.custom_values.setdefault(membership.id, {})
        old = {name: (existing[fid].value if fid in existing else None)
               for name, fid in ((n, state.targets[n].field_id) for n in custom)}
        await apply_values(db, membership.id, existing, _custom_writes(state, custom), actor)
        applied.update({name: [old[name], value] for name, value in custom.items()})
    if apply.get("issued"):
        refs["issued"] = await _apply_issued(db, team, membership, apply["issued"], state, actor, applied)
    if apply.get("training"):
        refs["training"] = await _apply_training(db, team, membership, apply["training"], actor, applied)
    if _builtin(applied) or _custom_labels(state, applied):
        details = {"fields": _builtin(applied), "how": "import", "batch_id": batch.id}
        if _custom_labels(state, applied):
            details["custom_fields"] = _custom_labels(state, applied)
        record_team_history(db, team.id, "member.updated", actor, membership, details)
    _key_row(db, batch, result, membership.id)
    await db.flush()
    return membership, profile, {"applied": applied, **refs}


async def _apply_issued(db, team, membership, plan, state, actor, applied) -> dict:
    """Write a row's issued items (rows.py::_issued) and add each target it
    filled to `applied` as [old, new]. Returns, per kind, what reversal
    needs: the item, whether this import made it, and the fields' old and
    new values."""
    refs = {}
    current = {item.id: item for item in state.issued.get(membership.id, [])}
    for kind, step in plan.items():
        if step["item_id"] is None:
            item = add_item(db, membership, kind, step["values"], actor, now())
            await db.flush()
            record_team_history(db, team.id, "membership.item_issued", actor, membership,
                                history_details(item, "import"))
            old = {}
        else:
            item = current[step["item_id"]]
            old = {name: R.plain(getattr(item, name)) for name in step["values"]}
            change_item(db, membership, item, step["values"], actor, now())
            record_team_history(db, team.id, "membership.item_changed", actor, membership,
                                history_details(item, "import"))
        for name, value in step["names"].items():
            item_field = ISSUED_TARGETS[name][1]
            applied[name] = [old.get(item_field) if item_field else None, R.plain(value)]
        refs[kind] = {"item_id": item.id, "created": step["item_id"] is None, "old": old,
                      "new": {name: R.plain(value) for name, value in step["values"].items()}}
    return refs


async def _restore_issued(db, membership, changes, applied, actor):
    """Undo a row's issued items, as profile fields are undone: a field still
    holding the imported value goes back to what it was, and an item the
    import made is removed while every field is still as the import set it.
    Anything changed since stays. Returns (restored target names, conflict
    target names)."""
    def typed(name, value):
        return date.fromisoformat(value) if name in ("issued_on", "returned_on") and value else value

    restored, conflicts = [], []
    for kind, ref in changes.get("issued", {}).items():
        names = [n for n in applied if n in ISSUED_TARGETS and ISSUED_TARGETS[n][0] == kind]
        item = await db.get(TeamIssuedItem, ref["item_id"])
        if item is None or item.membership_id != membership.id:
            conflicts += names
            continue
        if ref["created"]:
            if all(R.plain(getattr(item, name)) == ref["new"].get(name) for name in ITEM_FIELDS):
                await db.delete(item)
                bump_membership(membership, actor)
                restored += names
            else:
                conflicts += names
            continue
        back = {name: typed(name, ref["old"][name]) for name in ref["new"]
                if R.plain(getattr(item, name)) == ref["new"][name]}
        change_item(db, membership, item, back, actor, now())
        for name in names:
            item_field = ISSUED_TARGETS[name][1]
            (restored if item_field in back else conflicts).append(name)
    return restored, conflicts


async def _apply_training(db, team, membership, plan, actor, applied) -> dict:
    """Add a row's training records (rows.py::_training), each reported, and
    add each column to `applied` as [None, value]. Returns {target name:
    record id}, what reversal needs."""
    from app.teams import training as T
    from app.teams.imports.targets import training_course_key
    refs = {}
    for name, completed in plan.items():
        ref = ("key", training_course_key(name))
        record = T.add_record(db, membership, ref, {"completed_on": completed}, status="reported", actor=actor)
        await db.flush()
        record_team_history(db, team.id, "membership.training_added", actor, membership,
                            T.course_details(T.builtin_info(ref[1]), ref, how="import"))
        applied[name] = [None, R.plain(completed) if completed is not None else True]
        refs[name] = record.id
    return refs


async def _restore_training(db, team, membership, changes, actor):
    """Remove the training records a row added, each while it is still as
    the import made it (reported, never edited). One a person changed or
    checked since stays. Returns (restored target names, conflict names)."""
    from app.teams import training as T
    restored, conflicts = [], []
    for name, record_id in changes.get("training", {}).items():
        record = await db.get(TeamTrainingRecord, record_id)
        if record is None or record.membership_id != membership.id or record.status != "reported" or record.version != 1:
            conflicts.append(name)
            continue
        ref = T.course_ref(record)
        await db.delete(record)
        bump_membership(membership, actor)
        record_team_history(db, team.id, "membership.training_removed", actor, membership,
                            T.course_details(T.builtin_info(ref[1]) if ref[0] == "key" else None, ref, how="import"))
        restored.append(name)
    return restored, conflicts


def _custom_writes(state, values) -> dict:
    """{field id: value} from {"custom:<key>": value}."""
    return {state.targets[name].field_id: value for name, value in values.items()}


def _custom_field_for(state, name):
    """The team field a "custom:<key>" name refers to, archived included, or
    None once it is removed."""
    key = name[len(C.PREFIX):]
    return next((f for f in state.custom_fields.values() if f.key == key), None)


def _builtin(names) -> list:
    """Built-in field names, without team fields (named by label) and
    training columns (each has its own membership.training_* row)."""
    from app.teams.imports.targets import TRAINING_PREFIX
    return sorted(name for name in names if not name.startswith((C.PREFIX, TRAINING_PREFIX)))


def _custom_labels(state, names) -> list:
    """The labels (never the values) of the team fields among `names`, as a
    hand edit's history row names them; a removed field by its key."""
    return sorted(_target_label(state, name) for name in names if name.startswith(C.PREFIX))


async def commit_batch(db, team, batch, version, state, actor) -> dict:
    """Apply every accepted row. The preview is computed again under the team
    lock: a row whose record or outcome changed since the importer saw it
    becomes a conflict and is not applied. Returns the counts."""
    check_draft(batch, version)
    _require_mapping(batch)
    rows = await batch_rows(db, batch)
    stored = {row.id: (row.outcome, row.membership_id, row.target_version, row.target_profile_version)
              for row in rows}
    stored_messages = {row.id: row.messages for row in rows}
    results = await recompute(db, batch, state, rows=rows)
    final = []
    for row, result in zip(rows, results):
        outcome, membership_id, version_seen, profile_version_seen = stored[row.id]
        messages = json.loads(row.messages)
        if outcome == "error":
            # Never applied, whatever the team looks like now.
            row.outcome, row.messages = "error", stored_messages[row.id]
            final.append("error")
            continue
        if outcome in ("skip", "review"):
            row.outcome = "skipped" if outcome == "skip" else "review"
            final.append(row.outcome)
            continue
        if result.outcome == "error" or (result.outcome, result.membership_id, result.target_version,
                                         result.target_profile_version) != (outcome, membership_id, version_seen,
                                                                            profile_version_seen):
            row.outcome = "conflict"
            row.messages = json.dumps(messages if result.outcome == "error" else [
                {"column": "", "text": "The roster changed after the preview, so this row was not applied."}])
            final.append("conflict")
            continue
        try:
            async with db.begin_nested():
                if outcome == "create":
                    member, profile, changes = await _create_record(db, team, batch, result, state, actor)
                else:
                    member, profile, changes = await _update_record(db, team, batch, result, state, actor)
        except HTTPException as exc:
            # The savepoint undid the row's writes. Its detail is the hand
            # edit's own fixed wording ("Unit 412 was issued before..."), never
            # a contact value.
            row.outcome = "conflict"
            row.messages = json.dumps([{"column": "", "text": str(exc.detail)}])
            final.append("conflict")
            continue
        row.membership_id = member.id
        row.target_version, row.target_profile_version = member.version, profile.version
        row.changes = json.dumps(changes, default=str)
        row.outcome = ("created" if outcome == "create" else "updated" if changes["applied"] else "unchanged")
        final.append(row.outcome)
    for row in rows:
        if row.outcome not in ("created", "updated", "unchanged"):
            row.changes = None  # nothing was applied; the cells stay in raw until retention
    counts = R.counts(final)
    batch.counts = json.dumps(counts)
    batch.status = "committed"
    batch.committed_at, batch.committed_by_id = now(), actor.id
    record_team_history(db, team.id, "import.committed", actor, None,
                        {"batch_id": batch.id, "kind": batch.kind, "counts": counts})
    return counts


def reconciles(counts) -> bool:
    return sum(v for k, v in counts.items() if k not in ("rows", "reversal")) == counts.get("rows", 0)


# ========== REVERSE ==========

async def _remove_created(db, team, batch, row, actor) -> bool:
    """Remove a record this import created, if nothing happened to it since:
    the versions commit left, no account, and no invite, grant, change
    request or application. Its unit number stays in the ledger, retired."""
    from app.services.net_purge import _delete_rows
    from app.models import TeamMemberProfile
    membership = await db.get(TeamMembership, row.membership_id) if row.membership_id else None
    if membership is None or membership.team_id != team.id:
        return False
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == membership.id))
    if (membership.user_id is not None or membership.version != row.target_version
            or profile is None or profile.version != row.target_profile_version):
        return False
    # Anything else that points at the record (found from the foreign keys,
    # so a table added later is covered) means the record was used, so it
    # stays: an invite, grant, application, a library item it owns... Only
    # the record's own rows, the history, this import's rows and the unit
    # number ledger may point at it.
    from app.services.net_purge import references_to
    own = {"team_member_profiles", "team_appointments", "team_unit_assignments",
           "team_history", "team_import_rows", "team_unit_numbers", "team_custom_values", "team_issued_items",
           "team_training_records"}
    for ref in references_to("team_memberships", False):
        if ref.table.name in own:
            continue
        if await db.scalar(select(ref.column).where(ref.column == membership.id).limit(1)) is not None:
            return False
    changes = _loads(row.changes, {})
    for model, ref in ((TeamAppointment, "appointment_id"), (TeamUnitAssignment, "assignment_id")):
        ids = set((await db.scalars(select(model.id).where(model.membership_id == membership.id))).all())
        if ids - {changes.get(ref)}:
            return False
    record_team_history(db, team.id, "member.import_reversed", actor, membership,
                        {"batch_id": batch.id, "removed": True})
    await db.flush()
    await db.execute(delete(TeamExternalKey).where(
        TeamExternalKey.team_id == team.id, TeamExternalKey.kind == R.KEY_KIND,
        TeamExternalKey.record_id == membership.id))
    from app.database import Base
    # SQLite here enforces no foreign keys, so the record's own rows go by its
    # foreign keys (as a net's do, services/net_purge.py): profile, unit
    # assignments and titles are deleted; the history and the unit number
    # ledger keep their rows with no record.
    await _delete_rows(db, Base.metadata.tables["team_memberships"], {membership.id}, {})
    db.expunge(membership)
    db.expunge(profile)
    return True


async def _restore_updated(db, team, batch, row, state, actor):
    """Put back each field this import changed whose value is still the
    imported one. Returns (restored field names, conflict field names)."""
    record = state.records.get(row.membership_id)
    changes = _loads(row.changes, {})
    applied = changes.get("applied", {})
    if record is None:
        return [], sorted(applied)
    membership, _user, profile = record[:3]
    restored, conflicts = [], []

    def typed(name, value):
        return date.fromisoformat(value) if value and name in TARGETS and TARGETS[name].kind == "date" else value

    # Stage, disposition and date move together, as change_stage applies them.
    stage_fields = [n for n in ("stage", "historical_disposition", "historical_on") if n in applied]
    membership_values = {}
    if stage_fields:
        if all(R.plain(getattr(membership, n)) == applied[n][1] for n in stage_fields):
            membership_values.update({n: typed(n, applied[n][0]) for n in stage_fields})
        else:
            conflicts += stage_fields
    if "joined_on" in applied:
        if R.plain(membership.joined_on) == applied["joined_on"][1]:
            membership_values["joined_on"] = typed("joined_on", applied["joined_on"][0])
        else:
            conflicts.append("joined_on")
    if membership_values:
        try:
            async with db.begin_nested():
                await change_stage(db, membership, membership_values, actor)
            restored += list(membership_values)
        except HTTPException:
            # change_stage keeps the team's last administrator; the savepoint
            # rolled back and expired the record, so read it again.
            conflicts += list(membership_values)
            await db.refresh(membership)

    if "unit_number" in applied:
        old, new = applied["unit_number"]
        if membership.unit_number != new:
            conflicts.append("unit_number")
        elif old is None:
            clear_unit_number(db, membership, actor)
            restored.append("unit_number")
        else:
            # The old number was issued to this record before, so it is its own
            # to have back; assign_number would refuse it as already issued.
            membership.unit_number = old
            bump_membership(membership, actor)
            record_team_history(db, team.id, "membership.unit_number_changed", actor, membership, {"number": old})
            restored.append("unit_number")
    if "unit" in applied:
        assignment = await db.get(TeamUnitAssignment, changes.get("assignment_id") or 0)
        if assignment is None or assignment.membership_id != membership.id or assignment.ends_on is not None:
            conflicts.append("unit")
        else:
            await remove_unit_assignment(db, membership, assignment, actor)
            restored.append("unit")
    if "title" in applied:
        appointment = await db.get(TeamAppointment, changes.get("appointment_id") or 0)
        if (appointment is None or appointment.membership_id != membership.id or appointment.ends_on is not None
                or appointment.title != applied["title"][1] or appointment.pending_since is None):
            # Declined, ended or approved since: a team administrator acted on it, so it stays.
            conflicts.append("title")
        else:
            # An imported title that is undone was never held: removed, not ended.
            await db.delete(appointment)
            bump_membership(membership, actor)
            restored.append("title")

    profile_fields = [n for n in applied if n in TARGETS and TARGETS[n].where == "profile"]
    values = {}
    for name in profile_fields:
        current = getattr(profile, name)
        if name == "participation":
            current = json.loads(current or "[]")
        if R.plain(current) == applied[name][1]:
            values[name] = typed(name, applied[name][0])
        else:
            conflicts.append(name)
    # The team's own fields: each value still the imported one goes back to
    # what it was (no row when it was unknown). A removed field is a conflict.
    custom = {}
    existing = state.custom_values.setdefault(membership.id, {})
    for name in (n for n in applied if n.startswith(C.PREFIX)):
        team_field = _custom_field_for(state, name)
        held = existing.get(team_field.id) if team_field is not None else None
        if team_field is not None and (held.value if held is not None else None) == applied[name][1]:
            custom[team_field.id] = applied[name][0]
            restored.append(name)
        else:
            conflicts.append(name)
    issued_restored, issued_conflicts = await _restore_issued(db, membership, changes, applied, actor)
    restored += issued_restored
    conflicts += issued_conflicts
    training_restored, training_conflicts = await _restore_training(db, team, membership, changes, actor)
    restored += training_restored
    conflicts += training_conflicts
    fields = profile_changes(profile, values)
    if fields or custom:
        write_profile_fields(profile, values, fields, actor)
    if custom:
        await apply_values(db, membership.id, existing, custom, actor)
    restored += list(values)
    details = {"batch_id": batch.id, "fields": _builtin(restored), "conflicts": _builtin(conflicts)}
    if _custom_labels(state, restored + conflicts):
        details["custom_fields"] = _custom_labels(state, restored)
        details["custom_conflicts"] = _custom_labels(state, conflicts)
    record_team_history(db, team.id, "member.import_reversed", actor, membership, details)
    return restored, conflicts


def _target_label(state, name) -> str:
    if name in TARGETS:
        return TARGETS[name].label
    if name in state.targets:
        return state.targets[name].label  # a training column: the course code
    team_field = _custom_field_for(state, name)
    return team_field.label if team_field is not None else name


async def _take_back_key(db, team, batch, row) -> bool:
    """Delete the key this import gave an existing record (a row matched by
    an accepted suggestion). An import is often reversed because a match was
    wrong; a key left behind would send the next import's row to that record
    with no review. Returns whether there was one."""
    if row.membership_id is None:
        return False
    found = await db.execute(delete(TeamExternalKey).where(
        TeamExternalKey.team_id == team.id, TeamExternalKey.batch_id == batch.id,
        TeamExternalKey.record_id == row.membership_id))
    return found.rowcount > 0


APPLIED = ("created", "updated")  # row outcomes that wrote to a record


async def _refuse_if_newer_import(db, team, batch, actor):
    """Refuse to reverse an import while a newer import, committed and not
    reversed, changed any of the same records. Reversing the older first
    would leave its values behind once the newer is reversed too (the newer
    one puts back what it found). The message names each newer import by its
    file name and day only, in the reverser's own time zone (UTC when they
    have none set)."""
    mine = select(TeamImportRow.membership_id).where(
        TeamImportRow.batch_id == batch.id, TeamImportRow.outcome.in_(APPLIED),
        TeamImportRow.membership_id.is_not(None))
    newer = (await db.scalars(select(TeamImportBatch).where(
        TeamImportBatch.team_id == team.id, TeamImportBatch.status == "committed",
        TeamImportBatch.id != batch.id,
        (TeamImportBatch.committed_at > batch.committed_at)
        | ((TeamImportBatch.committed_at == batch.committed_at) & (TeamImportBatch.id > batch.id)),
        TeamImportBatch.id.in_(select(TeamImportRow.batch_id).where(
            TeamImportRow.outcome.in_(APPLIED), TeamImportRow.membership_id.in_(mine))),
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
    await _refuse_if_newer_import(db, team, batch, actor)
    reversed_rows = kept = 0
    for row in await batch_rows(db, batch):
        if row.outcome == "created":
            if await _remove_created(db, team, batch, row, actor):
                row.outcome = "reversed"
                reversed_rows += 1
            else:
                row.outcome = "kept"
                row.messages = json.dumps([{"column": "", "text": "This record changed after the import, so it was kept."}])
                kept += 1
        elif row.outcome == "updated":
            restored, conflicts = await _restore_updated(db, team, batch, row, state, actor)
            if conflicts:
                row.outcome = "kept"
                row.messages = json.dumps([{"column": _target_label(state, name),
                                            "text": "Changed after the import, so it was kept."}
                                           for name in conflicts])
                kept += 1
            else:
                await _take_back_key(db, team, batch, row)
                row.outcome = "reversed"
                reversed_rows += 1
        elif row.outcome == "unchanged" and await _take_back_key(db, team, batch, row):
            # The row changed nothing but gave the record its key: that is undone.
            row.outcome = "reversed"
            reversed_rows += 1
    counts = {**_loads(batch.counts, {}), "reversal": {"reversed": reversed_rows, "kept": kept}}
    batch.counts = json.dumps(counts)
    batch.status = "reversed"
    batch.reversed_at, batch.reversed_by_id = now(), actor.id
    batch.version += 1
    record_team_history(db, team.id, "import.reversed", actor, None,
                        {"batch_id": batch.id, "restored": reversed_rows, "conflicts": kept})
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


def row_response(row) -> dict:
    changes = _loads(row.changes, None)
    raw = _raw(row)
    result = {
        "id": row.id, "row_number": row.row_number, "key_value": row.key_value, "outcome": row.outcome,
        "decision": row.decision, "membership_id": row.membership_id,
        "match_membership_id": row.match_membership_id, "messages": json.loads(row.messages or "[]"),
        "cells": raw["cells"] if raw is not None else None,
    }
    if changes is not None and "items" in changes:
        result.update(items=changes["items"], suggestions=changes["suggestions"],
                      not_imported=changes["not_imported"])
    elif changes is not None:
        result["applied"] = changes.get("applied", {})
        # Fields the import recorded waiting for review (an imported title).
        result["pending_review"] = changes.get("pending", [])
    return result


def corrections_csv(batch, rows) -> bytes:
    """The rows with errors or conflicts, as they were in the file, with a
    first column saying what to fix. Every cell is spreadsheet-safe."""
    headers = _loads(batch.headers, [])
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["Problem", *headers])
    for row in rows:
        if row.outcome not in ("error", "conflict"):
            continue
        raw = _raw(row)
        problems = "; ".join(f"{m['column']}: {m['text']}" if m.get("column") else m["text"]
                             for m in json.loads(row.messages or "[]"))
        writer.writerow([spreadsheet_cell(v) for v in [problems, *raw["cells"]]])
    return buffer.getvalue().encode("utf-8-sig")


def reference_keys_csv(state) -> tuple:
    """One row per record with its key in the namespace (blank if none),
    for a coordinator to fill keys from. Names for a linked record come from
    its account."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["Key", "First name", "Last name", "Callsign", "Unit number"])
    count = 0
    for record_id, (membership, user, profile, *_rest) in state.records.items():
        if membership.user_id is None and profile is not None:
            first, last = profile.first_name, profile.last_name
        else:
            first, _, last = (state.labels[record_id][0] or "").rpartition(" ")
        writer.writerow([spreadsheet_cell(v) for v in (
            state.record_keys.get(record_id, ""), first or "", last or "", state.labels[record_id][1] or "",
            membership.unit_number if membership.unit_number is not None else "")])
        count += 1
    return buffer.getvalue().encode("utf-8-sig"), count


# ========== RETENTION ==========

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
