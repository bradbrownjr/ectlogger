"""Team equipment, including nested kits and the first observation of custody."""
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cached_property

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete, select, union_all

from app import schemas as S
from app.models import (
    TeamAntennaSystem, TeamAntennaSystemVersion, TeamAsset, TeamAssetCustodyEvent, TeamAssetOwnershipEvent,
    TeamExternalKey, TeamImportRow, TeamMembership,
)
from app.services.net_purge import references_to
from app.teams import access as A, asset_writes as W, assets, custody, locations, ownership as O
from app.teams.constants import ASSET_CATEGORIES, ASSET_CONDITIONS, ASSET_KIT_CATEGORY
from app.teams.imports import rows as R
from app.teams.imports.equipment import _csv, _dependency, _issue, decide
from app.teams.imports.targets import TARGETS as MEMBER_TARGETS, TEMPLATE_MARKER, Target, label_for
from app.teams.imports.templates import EXAMPLE_VALUES, TEMPLATE_VERSION
from app.teams.members import now
from app.teams.review import today_utc

record_column = TeamImportRow.record_id
KEY_KIND = "asset"
CONFLICT_SUBJECT = "equipment register"
MONEY = ("cost_cents", "replacement_value_cents")
OWNERSHIP = {"owner", *O.ACQUISITION_FIELDS}
OBSERVATION = {"in_kit", "held_by", "held_since", "location", "status", "owner"}
TARGETS = {t.key: t for t in (
    Target("key", "Item key", "key", None),
    Target("name", "Name", "text", "equipment", aliases=("Item",)),
    Target("category", "Category", "choice", "equipment", choices=ASSET_CATEGORIES,
           choice_labels=tuple(O.CATEGORY_LABELS[c] for c in ASSET_CATEGORIES)),
    Target("make", "Make", "text", "equipment"),
    Target("model", "Model", "text", "equipment"),
    Target("serial_number", "Serial number", "text", "equipment"),
    Target("asset_tag", "Asset tag", "text", "equipment"),
    Target("condition", "Condition", "choice", "equipment", choices=ASSET_CONDITIONS),
    Target("notes", "Notes", "text", "equipment"),
    Target("in_kit", "In kit", "text", "equipment"),
    Target("held_by", "Held by", "text", "equipment"),
    Target("held_since", "Seen with them on", "date", "equipment"),
    Target("location", "Location", "text", "equipment"),
    Target("status", "Status", "choice", "equipment", choices=("missing", "out_for_repair")),
    Target("owner", "Owner", "text", "equipment"),
    Target("acquired_how", "How acquired", "choice", "equipment", aliases=("How it came in",),
           choices=O.ACQUIRED_HOW, choice_labels=tuple(O.HOW_LABELS[c] for c in O.ACQUIRED_HOW)),
    Target("acquired_on", "Date acquired", "date", "equipment"),
    Target("acquired_from", "Acquired from", "text", "equipment"),
    Target("cost_cents", "Cost", "text", "equipment", aliases=("Cost in dollars",)),
    Target("replacement_value_cents", "Replacement value", "text", "equipment"),
    Target("insured", "Insured", "choice", "equipment", choices=O.INSURED),
    Target("insured_note", "Insurance note", "text", "equipment"),
    Target("funding_source", "Funding source", "text", "equipment"),
    Target("award_number", "Award number", "text", "equipment"),
    Target("federal_share_percent", "Federal share (%)", "text", "equipment"),
    Target("last_inventory_on", "Last inventory", "date", "equipment"),
    MEMBER_TARGETS["ignore"],
)}


@dataclass
class State:
    access: A.TeamAccess
    targets: dict
    items: dict
    item_keys: dict
    member_keys: dict
    stages: dict
    owners: dict
    places: dict
    events: dict
    protected: set = field(default_factory=set)
    versions: dict = field(default_factory=dict)
    contents: Counter = field(default_factory=Counter)

    @cached_property
    def member_labels(self):
        return {i: key for key, i in self.member_keys.items()}

    @cached_property
    def item_labels(self):
        return {i: key for key, i in self.item_keys.items()}

    @cached_property
    def owners_by_name(self):
        return {o.name.strip().casefold(): o for o in self.owners.values()}


async def load_state(db, team_id, namespace, access):
    keys = {R.KEY_KIND: {}, KEY_KIND: {}}
    for kind, key, ident in await db.execute(select(
            TeamExternalKey.kind, TeamExternalKey.key, TeamExternalKey.record_id).where(
                TeamExternalKey.team_id == team_id, TeamExternalKey.namespace == namespace,
                TeamExternalKey.kind.in_(keys))):
        keys[kind][key] = ident
    stages = dict((await db.execute(select(TeamMembership.id, TeamMembership.stage).where(
        TeamMembership.team_id == team_id))).all())
    ownership = A.may_see_ownership_records(access)
    targets = {k: t for k, t in TARGETS.items() if ownership or k not in OWNERSHIP}
    return State(access, targets, await assets.team_assets(db, team_id), keys[KEY_KIND], keys[R.KEY_KIND], stages,
                 await O.team_owners(db, team_id) if ownership else {}, await locations.team_locations(db, team_id),
                 await custody.current_events(db, team_id))


# ========== PREVIEW ==========

@dataclass
class AssetRow(R.RowResult):
    kit_key: str | None = None
    order: int = 0


def _observation(read, result, state, item, notes):
    """Resolve the file's names and keys. An existing item's assignment is read only."""
    values = read.values
    member_key = values.get("held_by")
    member_id = state.member_keys.get(member_key)
    owner = state.owners_by_name.get(values.get("owner", "").casefold())
    place = locations.find_by_name(state.places, values["location"]) if "location" in values else None
    # A key from another team or namespace is indistinguishable from a missing one.
    if member_key and member_id not in state.stages:
        _dependency(result, read.columns["held_by"], "Member key not found. Import the member in this namespace first.",
                    member_key, "member")
    if "owner" in values and owner is None:
        _dependency(result, read.columns["owner"], "Owner not found. Add the owner to the team's Owners list first.",
                    values["owner"], "owner")
    if "held_since" in values:
        if not member_key:
            _issue(result, read.columns["held_since"], "Use Seen with them on only with Held by.")
        elif values["held_since"] > today_utc():
            _issue(result, read.columns["held_since"], "The day it was seen with them is in the future.")
    if item:
        return {}

    # An away component still names the kit it should be in.
    where = OBSERVATION.intersection(values) - {"owner", "held_since"}
    if not where:
        _issue(result, "", "Say where it is: a kit, a member, a location, or Missing")
    elif len(where) > 1 and where != {"in_kit", "status"}:
        _issue(result, "", "Choose one place or status. Only In kit can go with Missing or Out for repair.")

    write = {}
    if owner:
        O.check_owner_choice(state.owners, owner.id)
        write["owner_id"] = owner.id
    if member_id in state.stages:
        assets.check_holder_stage(state.stages[member_id])
        result.membership_id = member_id
        write.update(held_by_membership_id=member_id, held_since=values.get("held_since", today_utc()))
    if place:
        locations.check_asset_location(state.places, place.id)
        write["usual_location_id"] = place.id
    elif "location" in values:
        write["usual_location"] = values["location"]
        notes["location"] = "This location is not on the team's list. It will be kept as written."
    if "status" in values:
        write["status"] = values["status"]
    return write


def _current(item, state):
    """Compare with the newest event, including the expected kit of an away component."""
    assignment = custody.assignment_of(item, state.events)
    place = state.places.get(assignment.location_id)
    owner = state.owners.get(item.owner_id)
    return {
        "in_kit": state.item_labels.get(assignment.kit_id),
        "held_by": state.member_labels.get(assignment.membership_id),
        "location": place.name if place else assignment.place,
        "owner": owner.name if owner else None,
        "status": item.status,
        "held_since": item.held_since,
    }


def _preview_fields(result, values, item, state, notes):
    current = _current(item, state) if item else {}
    for key, value in values.items():
        old = current[key] if key in current else getattr(item, key, None)
        same = old == value
        # A different spelling of the same list entry isn't a handoff.
        if key in ("location", "owner") and old:
            same = old.casefold() == value.casefold()
        if item and key in OBSERVATION and not same:
            notes[key] = ("Changes through an ownership change on the item's page" if key == "owner" else
                          "Changes through a handoff on the item's page")
        entry = {"field": key, "label": TARGETS[key].label, "current": old, "new": value,
                 "action": "same" if same else "set" if old is None else "change",
                 "applied": item is None or key in result.apply}
        if key in MONEY:
            entry.update(current=O.dollars(old) if old is not None else None, new=O.dollars(value))
        if key in notes:
            entry["note"] = notes[key]
        result.items.append(entry)


def _evaluate(cells, decision, problem, headers, mapping, state):
    # Unknown is an explicit answer for condition, insurance and how it was acquired.
    read = R.read_row(cells, headers, mapping, state, keep_unknown=True)
    values = read.values
    result = AssetRow("create", key_value=read.key_value, messages=read.errors, not_imported=read.not_imported,
                      kit_key=values.get("in_kit"))
    if decision == "skip":
        result.outcome = "skip"
        return result
    if problem:
        _issue(result, "", problem)
    if not read.key_value:
        _issue(result, mapping.key_column or "Item key", "Enter an item key.")
    item = state.items.get(state.item_keys.get(read.key_value))
    if item is None and read.key_value in state.item_keys:
        return _issue(result, mapping.key_column, "The item for this key no longer exists.")
    if item:
        result.record_id, result.target_version = item.id, item.version
        if item.archived_at is not None:
            return _issue(result, "", "This item is retired. Restore it before changing it.")

    # Dollar amounts must be exact to the cent. Never round or guess a decimal separator.
    for key in MONEY:
        if key in values:
            if not re.fullmatch(r"\$?[0-9]+(?:\.[0-9]{1,2})?", values[key]):
                return _issue(result, read.columns[key], "Enter dollars and cents like $125.50.")
            values[key] = int(Decimal(values[key].removeprefix("$")) * 100)
    notes = {}
    try:
        write = _observation(read, result, state, item, notes)
        if result.messages:
            result.outcome = "error"
            return result
        for key, value in values.items():
            # An explicit Unknown choice can be filled. Text spelled "unknown" is still text.
            if key in OBSERVATION:
                continue
            old = getattr(item, key, None)
            if mapping.update_policy == "update" or old is None or (TARGETS[key].kind == "choice" and old == "unknown"):
                write[key] = value
        if item:
            data = S.TeamAssetUpdate(version=item.version, **write)
            if "category" in write:
                assets.check_still_a_kit(state.items, item, data.category)
        else:
            data = S.TeamAssetCreate(**write)
        write = data.model_dump(exclude_unset=True, exclude={"version"})
        if not item or OWNERSHIP.intersection(write):
            W.check_acquisition({k: write.get(k, getattr(item, k, None)) for k in O.ACQUISITION_FIELDS}, today_utc())
    except ValidationError as exc:
        for err in exc.errors(include_input=False, include_url=False):
            key = err["loc"][0]
            column = "location" if key == "usual_location" else key
            message = "Enter a value." if err["type"] == "missing" else R._problem(key, err)
            if key in MONEY:
                message = "Enter an amount up to $100,000,000."
            elif key == "federal_share_percent":
                message = "Enter a percentage from 0 to 100."
            _issue(result, read.columns.get(column, TARGETS[column].label), message)
        return result
    except HTTPException as exc:
        return _issue(result, "", exc.detail)

    result.apply = {k: v for k, v in write.items() if not item or getattr(item, k) != v}
    if item:
        result.outcome = "update" if result.apply else "unchanged"
    # As with stations, a reference can change between preview and commit.
    kit = state.items.get(state.item_keys.get(result.kit_key))
    result.record_created_at = json.dumps([
        item.created_at.isoformat() if item else None, write.get("owner_id"), write.get("usual_location_id"),
        (kit.id, kit.version, kit.created_at.isoformat()) if kit else None,
    ])
    # Show normalized numeric values in the preview and in the committed row.
    if "federal_share_percent" in write:
        values["federal_share_percent"] = write["federal_share_percent"]
    _preview_fields(result, values, item, state, notes)
    return result


# ========== KIT DEPENDENCIES ==========

def _kit_order(parents):
    """Parents first. A chain can span all 2,000 rows, so walk it without recursion."""
    ordered, done, cycles = [], set(), set()
    for start in parents:
        path = {}
        node = start
        while node in parents and node not in done:
            # Only the repeated part is a cycle. Rows below it depend on a bad kit.
            if node in path:
                cycles.update(list(path)[path[node]:])
                break
            path[node] = len(path)
            node = parents[node]
        ordered.extend(reversed(path))
        done.update(path)
    return ordered, cycles


def _parents(state):
    return {item.id: custody.assignment_of(item, state.events).kit_id for item in state.items.values()}


def evaluate_rows(inputs, headers, mapping, state):
    results = [_evaluate(cells, decision, problem, headers, mapping, state)
               for _, cells, decision, _, problem in inputs]
    live = [r for r in results if r.outcome != "skip" and r.key_value]
    for group in R._groups(live, lambda r: r.key_value):
        for result in group:
            _issue(result, mapping.key_column, "Another row in this file has the same key.")

    # Existing items use ids (even unkeyed intervening kits), new ones their text keys.
    # Check proposed links even on matched rows, where a move would only be a note.
    parents = _parents(state)
    by_node = {}
    for result in live:
        node = state.item_keys.get(result.key_value, result.key_value)
        by_node[node] = result
        if result.kit_key:
            parents[node] = state.item_keys.get(result.kit_key, result.kit_key)
        else:
            parents.setdefault(node, None)
    ordered, cycles = _kit_order(parents)
    column = mapping.column_for("in_kit") or "In kit"
    for index, node in enumerate(ordered):
        result = by_node.get(node)
        if not result:
            continue
        result.order = index
        if node in cycles:
            _issue(result, column, "These kits form a cycle. A kit cannot be inside itself.")
            continue
        if not result.kit_key or result.outcome == "error":
            continue
        parent = by_node.get(parents[node])
        kit = state.items.get(parents[node])
        if parent and parent.outcome == "error":
            _dependency(result, column, "Fix the kit's row first.", result.kit_key, KEY_KIND)
        elif not kit and not parent:
            _dependency(result, column, "Kit key not found. Add the kit to this file or import it first.",
                        result.kit_key, KEY_KIND)
        elif kit and kit.archived_at is not None:
            _dependency(result, column, "Restore the retired kit first.", result.kit_key, KEY_KIND)
        else:
            category = parent.apply.get("category") if parent else None
            if (category or getattr(kit, "category", None)) != ASSET_KIT_CATEGORY:
                _dependency(result, column, "Choose an item with category Kit.", result.kit_key, KEY_KIND)
    return results


def commit_order(rows, results):
    """A conflict on a kit must also stop the contents that depend on it."""
    by_key = {r.key_value: row for row, r in zip(rows, results) if r.outcome != "skip"}
    for row, result in sorted(zip(rows, results), key=lambda pair: pair[1].order):
        parent = by_key.get(result.kit_key)
        if parent and result.outcome == "create" and parent.outcome not in ("created", "updated", "unchanged"):
            _issue(result, "In kit", "The kit's row was not applied.")
            row.messages = json.dumps(result.messages)
        yield row, result


# ========== WRITES ==========

async def create_record(db, team, batch, result, state, actor):
    values = result.apply.copy()
    if result.kit_key:
        values["parent_id"] = state.item_keys[result.kit_key]
    item = await W.add_asset(db, team, state.items, S.TeamAssetCreate(**values), actor,
                             owners=state.owners, locations=state.places, source_note=f"Imported from {batch.source_name}")
    db.add(TeamExternalKey(team_id=team.id, namespace=batch.namespace, kind=KEY_KIND, key=result.key_value,
                           record_id=item.id, batch_id=batch.id, created_at=now()))
    state.item_keys[result.key_value] = item.id
    result.record_id = item.id
    # The review shows keys and names, never database ids. Keep the owner id only for reversal.
    return result.membership_id, item.version, None, {
        "applied": {entry["field"]: [None, entry["new"]] for entry in result.items},
        "created_at": item.created_at.isoformat(), "owner_id": item.owner_id,
    }


async def update_record(db, team, batch, result, state, actor):
    item = state.items[result.record_id]
    applied = {entry["field"]: [entry["current"], entry["new"]] for entry in result.items if entry["applied"]}
    if applied:
        await W.change_asset(db, team, state.items, item, S.TeamAssetUpdate(version=item.version, **result.apply), actor)
    return None, item.version, None, {"applied": applied, "created_at": item.created_at.isoformat()}


def final_version(row, state):
    # Adding contents can raise the version after the kit's own row ran.
    return state.items[row.record_id].version


# ========== REVERSAL ==========

def reversal_details(rows, state):
    # Field restorations have asset.changed entries. Keep removal ids after source retention.
    return {"removed_asset_ids": [r.record_id for r in rows
                                  if r.outcome == "reversed" and r.record_id not in state.items]}


async def reversal_order(db, team, rows, state):
    """Freeze versions before removing contents, since removal itself touches the kits."""
    state.versions = {i: item.version for i, item in state.items.items()}
    parents = _parents(state)
    state.contents = Counter(parents.values())
    ordered, _ = _kit_order(parents)
    order = {node: i for i, node in enumerate(ordered)}

    # All foreign keys outside the register and its two histories count as use,
    # including donations, maintenance, guides and antenna systems' kits.
    event, ownership = TeamAssetCustodyEvent, TeamAssetOwnershipEvent
    own = {TeamAsset.__tablename__, event.__tablename__, ownership.__tablename__}
    links = [select(ref.column) for ref in references_to(TeamAsset.__tablename__) if ref.table.name not in own]
    links.extend([
        select(event.asset_id).where(event.kind != "initial"),
        select(event.from_kit_id),
        select(event.to_kit_id).where(event.kind != "initial"),
        select(ownership.asset_id).where((ownership.kind != "acquired") | ownership.corrects_event_id.is_not(None)
                                         | ownership.document_stored_name.is_not(None)),
    ])
    used = union_all(*links).subquery()
    state.protected = set(await db.scalars(select(TeamAsset.id).where(
        TeamAsset.team_id == team.id, TeamAsset.id.in_(select(used.c[0])))))
    # Every setup edition can be referenced by a sweep, including past and archived setups.
    snapshots = await db.scalars(select(TeamAntennaSystemVersion.snapshot).join(TeamAntennaSystem).where(
        TeamAntennaSystem.team_id == team.id))
    for snapshot in snapshots:
        state.protected.update(c["id"] for c in json.loads(snapshot)["components"])
    return sorted(rows, key=lambda row: order.get(row.record_id, -1), reverse=True)


async def _remove(db, team, state, item, actor):
    # SQLite can run without cascades. Delete both initial rows and only this kind's keys.
    for model in (TeamAssetCustodyEvent, TeamAssetOwnershipEvent):
        await db.execute(delete(model).where(model.asset_id == item.id))
    await db.execute(delete(TeamExternalKey).where(
        TeamExternalKey.team_id == team.id, TeamExternalKey.kind == KEY_KIND, TeamExternalKey.record_id == item.id))
    assets.touch_kits(state.items, item, actor.id, now())
    state.contents[custody.assignment_of(item, state.events).kit_id] -= 1
    state.items.pop(item.id)
    await db.delete(item)
    await db.flush()


async def reverse_row(db, team, batch, row, state, actor):
    if row.outcome not in ("created", "updated"):
        return
    item = state.items.get(row.record_id)
    changes = json.loads(row.changes)
    applied = changes["applied"]
    reason = None
    if (not item or state.item_keys.get(row.key_value) != item.id or state.versions[item.id] != row.target_version
            or item.created_at.isoformat() != changes["created_at"]):
        reason = "This item changed after the import, so it was kept."
    elif OWNERSHIP.intersection(applied) and not A.may_see_ownership_records(state.access):
        reason = "You cannot change this item's ownership records."
    elif row.outcome == "created":
        if item.id in state.protected or item.owner_id != changes["owner_id"]:
            reason = "This item has later records or links, so it was kept."
        elif state.contents[item.id]:
            reason = "This kit still has contents, so it was kept."
        else:
            await _remove(db, team, state, item, actor)
    else:
        previous = {k: pair[0] for k, pair in applied.items()}
        # Applied amounts are in dollars, just as they appear in the preview.
        for key in MONEY:
            if previous.get(key) is not None:
                previous[key] = int(Decimal(previous[key]) * 100)
        try:
            await W.change_asset(db, team, state.items, item, S.TeamAssetUpdate(version=item.version, **previous), actor)
        except HTTPException:
            reason = "The earlier values can no longer be used, so this item was kept."
    row.outcome = "kept" if reason else "reversed"
    if reason:
        row.messages = json.dumps([{"column": "", "text": reason}])


# ========== DOWNLOADS ==========

EXAMPLES = (
    dict(key="kit-001", name="Field kit", category="Kit", location="Example Shelter", owner="Example County EMA",
         acquired_how="Grant-funded", acquired_on="2025-03-14", acquired_from="Example Supply", cost_cents="$325.50",
         replacement_value_cents="400.00", insured="Yes", insured_note="Listed with the trailer",
         funding_source="Example grant", award_number="EX-001", federal_share_percent="75", last_inventory_on="2025-06-01"),
    dict(key="radio-001", name="Mobile radio", category="Radio", in_kit="kit-001", make="Icom", model="IC-2730A",
         serial_number="EX-123", asset_tag="001", condition="Good"),
    dict(key="power-001", name="Power supply", category="Power", in_kit="kit-001", status="Out for repair",
         condition="Needs repair", notes="Replace the fuse holder"),
    dict(key="radio-002", name="Handheld", category="Radio", held_by=EXAMPLE_VALUES["key"][0], held_since="2025-05-01"),
    dict(key="antenna-001", name="Portable dipole", category="Antenna", location="Example Shelter"),
    dict(key="cable-001", name="Spare coax", category="Cable", status="Missing"),
)


def template_csv(state, example):
    targets = [t for t in state.targets.values() if t.kind != "ignore"]
    rows = [[f"{TEMPLATE_MARKER} assets {TEMPLATE_VERSION}"], [t.label for t in targets]]
    if example:
        rows.extend([row.get(t.key, "") for t in targets] for row in EXAMPLES)
    return _csv(rows)


def reference_keys_csv(state):
    rows = [["Item key", "Name", "Category", "Asset tag"]]
    for item in sorted(state.items.values(), key=lambda i: i.id):
        rows.append([state.item_labels.get(item.id, ""), item.name, label_for(TARGETS["category"], item.category), item.asset_tag])
    return _csv(rows), len(rows) - 1
