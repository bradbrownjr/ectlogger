"""Member matching, downloads and reversible roster writes."""
import csv
import io
import json
from datetime import date

from fastapi import HTTPException
from sqlalchemy import delete, select

from app.models import (
    TeamAppointment, TeamExternalKey, TeamImportRow, TeamIssuedItem, TeamMembership,
    TeamTrainingRecord, TeamUnitAssignment,
)
from app.teams import access as A
from app.teams import custom_fields as C
from app.teams.custom_fields import apply_values
from app.teams.history import record_team_history
from app.teams.imports import rows as R
from app.teams.imports.rows import evaluate_rows, load_state
from app.teams.imports.templates import template_csv
from app.teams.issued_items import ITEM_FIELDS, add_item, change_item, history_details
from app.teams.imports.targets import (
    ISSUED_TARGETS, TARGETS,
)
from app.teams.members import (
    assign_number, assign_unit, bump_membership, change_stage, check_new_record_units,
    clear_unit_number, new_member_record, now, profile_changes, remove_unit_assignment, require_member_rule,
    write_profile_fields,
)
from app.utils_csv import spreadsheet_cell

record_column = TeamImportRow.membership_id


def decide(row, data, state):
    match = data.match_membership_id if data.decision == "accept" else None
    if match is not None and match not in state.records:
        raise HTTPException(404, "Member not found.")
    keyed = state.keys.get(row.key_value) if row.key_value else None
    if keyed is not None and keyed in state.records and match not in (None, keyed):
        raise HTTPException(409, "This row's key already names a record.")
    row.decision = data.decision
    row.match_membership_id = keyed if keyed is not None and data.decision == "accept" else match


async def _pending_title(db, member, title, actor):
    # A title from a spreadsheet always waits for an administrator to review it.
    from app.teams.imports.service import add_appointment
    return await add_appointment(db, member, {"title": title}, actor, pending=True)


def _key_row(db, batch, result, record_id):
    if result.new_key and result.key_value:
        db.add(TeamExternalKey(team_id=batch.team_id, namespace=batch.namespace, kind=R.KEY_KIND,
                               key=result.key_value, record_id=record_id, batch_id=batch.id, created_at=now()))


async def create_record(db, team, batch, result, state, actor):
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
        appointment = await _pending_title(db, member, apply["title"], actor)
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
    return member.id, member.version, profile.version, {"applied": applied, **refs}


async def update_record(db, team, batch, result, state, actor):
    membership, _user, profile = state.records[result.membership_id][:3]
    apply = result.apply
    applied, refs = {}, {}
    # The writes that can refuse (change_stage: the last administrator, permissions)
    # go first; the savepoint around the row undoes any write before a refusal.
    if apply["membership"]:
        old = {name: R.plain(getattr(membership, name)) for name in apply["membership"]}
        await change_stage(db, membership, dict(apply["membership"]), actor, state.access)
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
        appointment = await _pending_title(db, membership, apply["title"], actor)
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
    return membership.id, membership.version, profile.version, {"applied": applied, **refs}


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
    for name, values in plan.items():
        ref = ("key", training_course_key(name))
        session = values if isinstance(values, dict) else None
        completed = session["completed_on"] if session else values
        record = T.add_record(db, membership, ref, {"completed_on": completed}, status="reported", actor=actor)
        if session:
            record.session_name = session["session_name"]
            record.session_date = session["session_date"]
            record.session_taught = session["session_taught"]
        await db.flush()
        record_team_history(db, team.id, "membership.training_added", actor, membership,
                            T.course_details(T.builtin_info(ref[1]), ref, how="import"))
        shown = T.session_export_text(**session) if session else (R.plain(completed) if completed is not None else True)
        applied[name] = [None, shown]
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
    changes = json.loads(row.changes or "{}")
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
    changes = json.loads(row.changes or "{}")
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
                await change_stage(db, membership, membership_values, actor, state.access)
            restored += list(membership_values)
        except HTTPException:
            # change_stage keeps the team's last administrator, and leaves a stage
            # that decides somebody's permissions to an administrator; the savepoint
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


async def reverse_row(db, team, batch, row, state, actor):
    if row.outcome == "created":
        if await _remove_created(db, team, batch, row, actor):
            row.outcome = "reversed"
        else:
            row.outcome = "kept"
            row.messages = json.dumps([{"column": "", "text": "This record changed after the import, so it was kept."}])
    elif row.outcome == "updated":
        restored, conflicts = await _restore_updated(db, team, batch, row, state, actor)
        if conflicts:
            row.outcome = "kept"
            row.messages = json.dumps([{"column": _target_label(state, name),
                                        "text": "Changed after the import, so it was kept."}
                                       for name in conflicts])
        else:
            await _take_back_key(db, team, batch, row)
            row.outcome = "reversed"
    elif row.outcome == "unchanged" and await _take_back_key(db, team, batch, row):
        # The row changed nothing but gave the record its key: that is undone.
        row.outcome = "reversed"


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
