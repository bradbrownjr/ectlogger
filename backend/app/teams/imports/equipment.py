"""Import a member's personal equipment using member and item keys in one namespace."""
import csv
import io
import json
from collections import Counter
from dataclasses import dataclass
from datetime import date

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from app import schemas as S
from app.models import TeamExternalKey, TeamImportRow, TeamMemberEquipment, TeamMembership
from app.teams import access as A
from app.teams import equipment as E
from app.teams import equipment_writes as W
from app.teams.imports import rows as R
from app.teams.imports.targets import TARGETS as MEMBER_TARGETS, TEMPLATE_MARKER, Target, label_for
from app.teams.imports.templates import EXAMPLE_VALUES, TEMPLATE_VERSION
from app.teams.members import load_team_targets, now
from app.utils_csv import spreadsheet_cell

record_column = TeamImportRow.record_id
TARGETS = {t.key: t for t in (
    Target("member_key", "Member key", "text", None),
    Target("key", "Item key", "key", None),
    Target("category", "Category", "choice", "equipment", choices=E.CATEGORIES),
    Target("make_model", "Make and model", "text", "equipment"),
    Target("serial", "Serial number", "text", "equipment"),
    Target("status", "Status", "choice", "equipment", choices=E.STATUSES),
    Target("out_of_service_reason", "Out of service reason", "text", "equipment"),
    Target("note", "Note", "text", "equipment"),
    MEMBER_TARGETS["ignore"],
)}


@dataclass
class State:
    access: A.TeamAccess
    records: dict
    member_keys: dict
    item_keys: dict
    items: dict
    counts: Counter
    targets = TARGETS

    def writable(self, member_id):
        return member_id in self.records and A.may_change_member_equipment(self.access, self.records[member_id][3])


async def load_state(db, team_id, namespace, access):
    keys = {"member": {}, "equipment": {}}
    for kind, key, ident in await db.execute(select(
            TeamExternalKey.kind, TeamExternalKey.key, TeamExternalKey.record_id).where(
                TeamExternalKey.team_id == team_id, TeamExternalKey.namespace == namespace,
                TeamExternalKey.kind.in_(keys))):
        keys[kind][key] = ident
    items = (await db.scalars(select(TeamMemberEquipment).join(TeamMembership).where(
        TeamMembership.team_id == team_id).order_by(TeamMemberEquipment.id))).all()
    return State(access, await load_team_targets(db, team_id), keys["member"], keys["equipment"],
                 {item.id: item for item in items}, Counter(item.membership_id for item in items))


def decide(row, data, state):
    if data.match_membership_id is not None:
        raise HTTPException(422, "Choose the member by their member key in the file.")
    row.decision = data.decision


def _issue(result, column, message, outcome="error"):
    result.messages.append({"column": column, "text": message})
    result.outcome = outcome
    return result


def _evaluate(cells, decision, problem, headers, mapping, state):
    read = R.read_row(cells, headers, mapping, state)
    member_id = state.member_keys.get(read.values.pop("member_key", None))
    result = R.RowResult("create", key_value=read.key_value, membership_id=member_id,
                         not_imported=read.not_imported, messages=read.errors)
    if member_id not in state.records:
        return _issue(result, mapping.column_for("member_key") or "Member key",
                      "Member key not found. Import this member in the same namespace first.")
    if not state.writable(member_id):
        return _issue(result, "", "You cannot change this member's equipment.", "skip")
    if problem:
        _issue(result, "", problem)
    if not read.key_value:
        _issue(result, mapping.key_column or "Item key", "Enter an item key.")
    if result.messages:
        result.outcome = "error"
        return result
    item = state.items.get(state.item_keys.get(read.key_value))
    if item is None and read.key_value in state.item_keys:
        return _issue(result, mapping.key_column, "The item for this key no longer exists.")
    if item and item.membership_id != member_id:
        return _issue(result, mapping.key_column, "This item key belongs to another member.")
    if decision == "skip":
        result.outcome = "skip"
        return result

    values = read.values
    old = E.equipment_values(item) if item else {}
    write = {key: value for key, value in values.items()
             if old.get(key) in (None, "") or mapping.update_policy == "update"}
    try:
        if item:
            result.record_id, result.target_version = item.id, item.version
            result.record_created_at = item.created_at.isoformat()
            data = S.TeamEquipmentUpdate(version=item.version, **write)
            write = W.update_values(item, data)
            if (item.out_of_service_reason and "out_of_service_reason" not in values
                    and write.get("out_of_service_reason", item.out_of_service_reason) is None):
                return _issue(result, read.columns.get("status", "Status"),
                              "Clear the out of service reason on the item before changing its status.")
        else:
            data = S.TeamEquipmentCreate(**write)
            write = W.create_values(data)
    except ValidationError as exc:
        for err in exc.errors(include_input=False, include_url=False):
            key = err["loc"][0]
            _issue(result, read.columns.get(key, TARGETS[key].label),
                   "Enter a value." if err["type"] == "missing" else R._problem(key, err))
        return result
    except HTTPException as exc:
        return _issue(result, "", exc.detail)

    result.apply = {key: value for key, value in write.items() if old.get(key) != value}
    for key in dict.fromkeys([*values, *result.apply]):
        value = values.get(key, write.get(key))
        current = old.get(key)
        result.items.append({"field": key, "label": TARGETS[key].label, "current": current, "new": value,
                             "action": "same" if current == value else "set" if current is None else "change",
                             "applied": key in result.apply})
    if item:
        result.outcome = "update" if result.apply else "unchanged"
    return result


def evaluate_rows(inputs, headers, mapping, state):
    results = [_evaluate(cells, decision, problem, headers, mapping, state)
               for _, cells, decision, _, problem in inputs]
    live = [r for r in results if r.outcome not in ("error", "skip")]
    for group in R._groups(live, lambda r: r.key_value):
        for r in group:
            _issue(r, mapping.key_column, "Another row in this file has the same key.")
    counts = state.counts.copy()
    for r in results:
        if r.outcome == "create":
            counts[r.membership_id] += 1
            if counts[r.membership_id] > E.MAX_EQUIPMENT:
                _issue(r, "", f"A list holds up to {E.MAX_EQUIPMENT} items.")
    return results


async def create_record(db, team, batch, result, state, actor):
    member = state.records[result.membership_id][0]
    item = await W.add_item(db, team, member, S.TeamEquipmentCreate(**result.apply), actor, limit=E.MAX_EQUIPMENT)
    db.add(TeamExternalKey(team_id=team.id, namespace=batch.namespace, kind="equipment", key=result.key_value,
                           record_id=item.id, batch_id=batch.id, created_at=now()))
    result.record_id = item.id
    return member.id, item.version, None, {"applied": {k: [None, v] for k, v in result.apply.items()},
                                         "created_at": item.created_at.isoformat()}


async def update_record(db, team, batch, result, state, actor):
    item = state.items[result.record_id]
    member = state.records[item.membership_id][0]
    changes = {"applied": {k: [getattr(item, k), v] for k, v in result.apply.items()},
               "confirmed_on": item.confirmed_on.isoformat(),
               "created_at": item.created_at.isoformat()}
    W.change_item(db, team, member, item, result.apply, actor)
    return member.id, item.version, None, changes


async def reverse_row(db, team, batch, row, state, actor):
    if row.outcome not in ("created", "updated"):
        return
    item = state.items.get(row.record_id)
    changes = json.loads(row.changes)
    reason = None
    if not state.writable(row.membership_id):
        reason = "You cannot change this member's equipment."
    elif (item is None or item.membership_id != row.membership_id or item.version != row.target_version
          or state.item_keys.get(row.key_value) != item.id or item.created_at.isoformat() != changes["created_at"]):
        reason = "This item changed after the import, so it was kept."
    else:
        member = state.records[row.membership_id][0]
        if row.outcome == "created":
            try:
                await W.remove_item(db, team, member, item, actor)
            except HTTPException as exc:
                if exc.status_code != 409:
                    raise
                reason = "A station uses this item, so it was kept."
        else:
            previous = {k: pair[0] for k, pair in changes["applied"].items()}
            data = S.TeamEquipmentUpdate(version=item.version, **previous)
            W.change_item(db, team, member, item, W.update_values(item, data), actor)
            item.confirmed_on = date.fromisoformat(changes["confirmed_on"])
    row.outcome = "kept" if reason else "reversed"
    if reason:
        row.messages = json.dumps([{"column": "", "text": reason}])


def _csv(rows):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerows([spreadsheet_cell(v) for v in row] for row in rows)
    return buffer.getvalue().encode("utf-8-sig")


def template_csv(state, example):
    rows = [[f"{TEMPLATE_MARKER} equipment {TEMPLATE_VERSION}"],
            [t.label for t in TARGETS.values() if t.kind != "ignore"]]
    if example:
        alex, priya, _ = EXAMPLE_VALUES["key"]
        rows.extend([[alex, "radio-001", "Radio", "Example portable", "EX-001", "In service", "", ""],
                     [priya, "supply-001", "Power supply", "Example supply", "", "Out of service",
                      "Needs a new cable", "Spare for the portable station"]])
    return _csv(rows)


def reference_keys_csv(state):
    members = {v: k for k, v in state.member_keys.items()}
    keys = {v: k for k, v in state.item_keys.items()}
    rows = [["Member key", "Item key", "Category", "Make and model"]]
    for item in state.items.values():
        if state.writable(item.membership_id):
            rows.append([members.get(item.membership_id, ""), keys.get(item.id, ""),
                         label_for(TARGETS["category"], item.category), item.make_model])
    return _csv(rows), len(rows) - 1
