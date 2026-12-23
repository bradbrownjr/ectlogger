"""Team radio plans from a CSV file, one row per plan line
(TEAM-ACTIVATION-CALLOUTS.md 5.14, M3B-7).

An import only ever writes a draft, through radio_plans.write_draft. Nothing
here adopts, so what a file says reaches no member view, printed card or
net's plan channels until someone adopts it. The one thing written outside
the draft is a new entry in the shared frequency list for a channel the list
doesn't have, added the way "New frequency" adds it.

- Plans are matched by name. A plan's lines are taken whole: an error on any
  row holds back that plan, and only that plan. Skipping a row skips its plan.
- The plan's own text is read from its first row in the file.
- A draft beside an adopted plan copies the listening windows, which a file
  can't hold, and any plan text the file leaves blank.
- Channels are checked by FrequencyCreate (services/channel_plan.py's offset,
  tone and bandwidth rules) and matched by check_duplicate_frequency, so a
  near match is a note and never a merge.

evaluate_rows is a coroutine, since the duplicate check asks the database.
"""
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from app import schemas as S
from app.audit import record_event
from app.models import Frequency, TeamImportRow
from app.services import frequency_merge
from app.services.channel_plan import PLAN_ROLES
from app.services.frequency_entries import check_duplicate_frequency, new_frequency
from app.teams import access as A
from app.teams import radio_plans as RP
from app.teams.history import record_team_history
from app.teams.imports import rows as R
from app.teams.imports.equipment import _csv, _issue
from app.teams.imports.targets import TARGETS as MEMBER_TARGETS, TEMPLATE_MARKER, Mapping, Target
from app.teams.imports.templates import TEMPLATE_VERSION

record_column = TeamImportRow.record_id  # the plan
CONFLICT_SUBJECT = "radio plan or shared frequency list"
# RadioPlanContent's limit on lines.
MAX_LINES = 12
MAX_DEPENDENCIES = 4

METHODS = ("radio", "telephone", "winlink", "other")
PLAN_TEXT = ("purpose", "start_when", "if_unheard", "switch_authority")
# A line's own fields beyond its role, method, channel and detail.
LINE_FIELDS = ("switch_when", "tested_on", "test_result")

TARGETS = {t.key: t for t in (
    Target("plan", "Plan name", "text", "radio_plan", aliases=("Plan",)),
    Target("order", "Order", "text", "radio_plan"),
    Target("role", "Role", "choice", "radio_plan", aliases=("PACE role", "PACE"),
           choices=PLAN_ROLES, choice_labels=tuple(r.capitalize() for r in PLAN_ROLES)),
    Target("kind", "Method", "choice", "radio_plan", choices=METHODS,
           choice_labels=tuple(m.capitalize() for m in METHODS)),
    Target("frequency", "Frequency", "text", "radio_plan", aliases=("Frequency (MHz)",)),
    Target("mode", "Mode", "choice", "radio_plan", choices=S.FREQUENCY_MODES, choice_labels=S.FREQUENCY_MODES),
    Target("network", "Network", "text", "radio_plan", aliases=("Room",)),
    Target("talkgroup", "Talkgroup", "text", "radio_plan"),
    Target("description", "Description", "text", "radio_plan"),
    Target("offset", "Offset", "text", "radio_plan", aliases=("Offset (MHz)",)),
    Target("tx_tone", "TX tone", "text", "radio_plan"),
    Target("rx_tone", "RX tone", "text", "radio_plan"),
    Target("bandwidth", "Bandwidth", "text", "radio_plan", aliases=("N/W",)),
    Target("detail", "Detail", "text", "radio_plan", aliases=("Number or address",)),
    Target("depends_on", "Depends on", "text", "radio_plan"),
    Target("switch_when", "Switch to it when", "text", "radio_plan", aliases=("Switch when",)),
    Target("tested_on", "Last tested", "date", "radio_plan"),
    Target("test_result", "Test result", "text", "radio_plan"),
    Target("purpose", "Purpose", "text", "radio_plan", aliases=("For",)),
    Target("start_when", "Start listening", "text", "radio_plan", aliases=("When to start",)),
    Target("if_unheard", "If nobody is heard", "text", "radio_plan"),
    Target("switch_authority", "Who may order a switch", "text", "radio_plan", aliases=("Who may switch",)),
    MEMBER_TARGETS["ignore"],
)}


@dataclass
class State:
    access: A.TeamAccess
    db: object
    plans: List[RP.Plan]  # every plan of the team, archived ones too
    shared: List[Frequency]  # the shared list, for near matches
    today: object
    # What commit or reversal has already done for a plan, which spans rows.
    written: dict = field(default_factory=dict)  # plan key -> the draft, or the refusal
    removed: dict = field(default_factory=dict)  # plan id -> why its draft was kept, or None
    targets = TARGETS


@dataclass
class PlanRow(R.RowResult):
    number: int = 0  # the file's row
    plan_key: str = ""
    skipped: bool = False
    values: dict = field(default_factory=dict)
    line: Optional[S.RadioPlanEntryInput] = None
    channel: Optional[S.FrequencyCreate] = None  # radio lines
    shared: Optional[Frequency] = None  # the shared entry the channel matches


@dataclass
class PlanWrite:
    """A plan's draft as commit saves it, the same object on each of its rows."""
    key: str
    plan_id: Optional[int]  # None: a new plan
    name: str
    text: dict
    windows: list
    lines: List[PlanRow]  # in PACE order


async def load_state(db, team_id, namespace, access):
    """namespace is unused: plans are matched by name, not by a source key."""
    return State(access, db, await RP.load_plans(db, team_id),
                 list(await db.scalars(select(Frequency).order_by(Frequency.id))), RP.now().date())


def _plan_key(name: str) -> str:
    return " ".join((name or "").split()).casefold()


# ========== ONE ROW ==========

def _problem(key, err) -> str:
    """A schema refusal in words that never repeat the cell."""
    kind = err.get("type", "")
    if key == "offset":
        return "Give the offset in MHz with a + or - sign, like -0.600 or +5.000. 0 or blank is simplex."
    if key in ("tx_tone", "rx_tone"):
        return "Enter a tone on the standard lists: CTCSS like 100.0, DCS like D023, or a P25 NAC like NAC 293."
    if key == "bandwidth":
        return "Enter N (narrow) or W (wide)."
    if key == "depends_on":
        if kind == "too_long":
            return f"Name up to {MAX_DEPENDENCIES} things the line depends on."
        return "Enter up to 50 characters for each thing it depends on."
    if kind == "string_too_long":
        return f"Enter up to {err['ctx']['max_length']} characters."
    return "This value cannot be used here."


def _column(read, mapping, key) -> str:
    return read.columns.get(key) or mapping.column_for(key) or TARGETS[key].label


def _check(result, read, mapping, schema, fields, rename=None):
    """Validate through the hand edit's own schema, reporting each refusal
    against its column. Returns the model, or None."""
    try:
        return schema(**fields)
    except ValidationError as exc:
        for err in exc.errors(include_input=False, include_url=False):
            loc = err.get("loc") or ()
            if loc:
                key = (rename or {}).get(loc[0], loc[0])
                _issue(result, _column(read, mapping, key), _problem(key, err))
            elif schema is S.FrequencyCreate:
                _issue(result, _column(read, mapping, "frequency"), "Give a frequency or a network.")
            else:
                _issue(result, _column(read, mapping, "detail"), str(err["ctx"]["error"]) + ".")
        return None


def _read(number, cells, decision, problem, headers, mapping, state) -> PlanRow:
    read = R.read_row(cells, headers, mapping, state)
    values = read.values
    result = PlanRow("create", messages=read.errors, not_imported=read.not_imported, number=number,
                     skipped=decision == "skip", values=values)
    if read.errors:
        result.outcome = "error"
    if problem:
        _issue(result, "", problem)
    name = values.get("plan", "")
    result.plan_key = _plan_key(name)
    if not name:
        _issue(result, _column(read, mapping, "plan"), "Enter the plan's name.")
    # A value read_row could not read already has its message.
    unread = {message["column"] for message in read.errors}

    def missing(key):
        return key not in values and read.columns.get(key) not in unread

    if missing("role"):
        _issue(result, _column(read, mapping, "role"), "Choose Primary, Alternate, Contingency or Emergency.")
    order = values.get("order")
    if order is not None:
        if order.isascii() and order.isdigit() and 1 <= int(order) <= 999:
            values["order"] = int(order)
        else:
            _issue(result, read.columns["order"], "Enter a whole number from 1 to 999.")
            values.pop("order")

    # A blank Method is a radio line, as in the editor.
    method = values.get("kind", "radio")
    radio = method == "radio"
    if radio and "detail" in values:
        _issue(result, read.columns["detail"], "Leave this blank on a radio line. It is for the other methods.")
    given = [key for key in RP.CHANNEL_FIELDS if key in read.columns]
    if not radio and given:
        _issue(result, read.columns[given[0]], "Leave the radio columns blank on a line that isn't radio.")

    depends = [part.strip() for part in values.get("depends_on", "").split(";") if part.strip()]
    # frequency_id is a placeholder: commit puts the shared entry's id there.
    result.line = _check(result, read, mapping, S.RadioPlanEntryInput, dict(
        role=values.get("role", "primary"), kind=method, frequency_id=0 if radio else None,
        detail=None if radio else values.get("detail"), depends_on=depends,
        **{key: values.get(key) for key in LINE_FIELDS}))
    # The plan's name and text, against the editor's own limits.
    _check(result, read, mapping, S.RadioPlanContent,
           dict(name=name or "Plan", **{key: values.get(key) for key in PLAN_TEXT}), rename={"name": "plan"})

    if radio:
        if missing("mode"):
            _issue(result, _column(read, mapping, "mode"), "Choose a mode.")
        # A missing mode has its message; "Other" lets the rest of the channel be checked.
        result.channel = _check(result, read, mapping, S.FrequencyCreate, dict(
            {key: values.get(key) for key in RP.CHANNEL_FIELDS}, mode=values.get("mode", "Other")))
    return result


# ========== ONE PLAN ==========

def _signature(role, method, frequency_id, channel, line) -> tuple:
    return (role, method, frequency_id, channel, line.detail, list(line.depends_on),
            line.switch_when, line.tested_on, line.test_result)


def _new_signature(row) -> tuple:
    shared = row.shared
    channel = None
    if row.channel is not None:
        channel = RP.channel_of(shared) if shared is not None else "new"
    return _signature(row.line.role, row.line.kind, shared.id if shared is not None else None, channel, row.line)


def _pace_order(row):
    order = row.values.get("order")
    return RP.role_rank(row.line.role), order is None, order or 0, row.number


def _matching_plan(lines, mapping, state):
    """The team's plan these rows name, or None for a new one. Refuses the
    rows when the name can't be written to."""
    key = lines[0].plan_key
    found = [plan for plan in state.plans
             if key in {_plan_key(v.name) for v in (plan.adopted, plan.draft) if v is not None}]
    live = [plan for plan in found if plan.row.archived_at is None]
    refusal = None
    if len(live) > 1:
        refusal = "Two plans have this name. Rename one first."
    elif live and live[0].draft is not None:
        refusal = "This plan has a draft. Adopt or discard it first."
    elif found and not live:
        refusal = "This plan is archived. Restore it first."
    if refusal:
        for row in lines:
            _issue(row, mapping.column_for("plan") or TARGETS["plan"].label, refusal)
    return live[0] if len(live) == 1 else None


def _check_plan_text(lines, mapping):
    """The plan's text is its first row's: a later row may repeat it or leave
    it blank."""
    first = lines[0]
    for key in PLAN_TEXT:
        given = first.values.get(key)
        for row in lines[1:]:
            value = row.values.get(key)
            if value and value != given:
                _issue(row, mapping.column_for(key) or TARGETS[key].label,
                       f"Row {first.number} holds the plan's text. Make this match it, or leave it blank." if given else
                       f"Put this on the plan's first row, row {first.number}.")


def _near_note(channel, shared) -> str:
    """Why a channel that looks like a shared entry is not that entry."""
    wanted = frequency_merge.duplicate_key(channel)
    near = [f for f in shared if wanted is not None and frequency_merge.duplicate_key(f) == wanted]
    if not near:
        return "Adds a new entry to the shared frequency list."

    def differs(entry):
        found = []
        for name in RP.CHANNEL_FIELDS:
            ours, theirs = (getattr(channel, name) or "").strip(), (getattr(entry, name) or "").strip()
            if name == "description":
                ours, theirs = ours.casefold(), theirs.casefold()
            if name != "bandwidth" and ours != theirs:
                found.append(TARGETS[name].label)
        return found

    closest = min(near, key=lambda entry: (len(differs(entry)), entry.id))
    label = " ".join(p for p in (closest.frequency or closest.network, closest.mode, closest.talkgroup) if p)
    if closest.description:
        label += f", {closest.description}"
    names = ", ".join(differs(closest))
    return (f"Not the same as the shared entry {label}{'. It differs in: ' + names if names else ''}. "
            "Adds a new entry to the shared frequency list.")


def _note(row, text):
    row.messages.append({"column": "", "text": text})


def _preview_items(row):
    unchanged = row.outcome == "unchanged"
    shown = dict(row.values)
    # As they will be saved: "-0.6" reads "-0.600".
    if row.channel is not None:
        shown.update({key: getattr(row.channel, key) for key in RP.CHANNEL_FIELDS if key in shown})
    if row.line is not None and "depends_on" in shown:
        shown["depends_on"] = list(row.line.depends_on)
    for key, value in shown.items():
        item = {"field": key, "label": TARGETS[key].label, "current": value if unchanged else None, "new": value,
                "action": "same" if unchanged else "set", "applied": not unchanged}
        if row.shared is not None and key == ("frequency" if "frequency" in shown else "network"):
            item["note"] = "Uses an entry already in the shared list"
        row.items.append(item)


async def _evaluate_plan(lines, mapping, state):
    plan = _matching_plan(lines, mapping, state)
    _check_plan_text(lines, mapping)
    if len(lines) > MAX_LINES:
        for row in lines:
            _issue(row, "", f"A plan holds up to {MAX_LINES} lines. The file gives this one {len(lines)}.")
    bad = next((row for row in lines if row.outcome == "error"), None)
    if bad is not None:
        for row in lines:
            if row.outcome != "error":
                _issue(row, "", f"Fix row {bad.number} first. A plan is imported whole.")
        return

    for row in lines:
        if row.channel is None:
            continue
        row.shared = await check_duplicate_frequency(state.db, row.channel)
        if row.shared is None:
            _note(row, _near_note(row.channel, state.shared))
        elif row.channel.bandwidth and row.channel.bandwidth != row.shared.bandwidth:
            _note(row, "The shared entry has a different bandwidth, or none. The plan uses the shared entry as it is.")

    first = lines[0]
    adopted = plan.adopted if plan is not None else None
    name = adopted.name if adopted is not None else first.values["plan"]
    # A blank cell never erases what the adopted plan says.
    text = {key: first.values.get(key) or (getattr(adopted, key) if adopted is not None else None) for key in PLAN_TEXT}
    ordered = sorted(lines, key=_pace_order)
    entries = plan.entries.get(adopted.id, []) if adopted is not None else []
    unchanged = (adopted is not None
                 and all(text[key] == getattr(adopted, key) for key in PLAN_TEXT)
                 and [_new_signature(row) for row in ordered]
                 == [_signature(e.role, e.kind, e.frequency_id, e.channel, e) for e in entries])
    write = PlanWrite(first.plan_key, plan.row.id if plan is not None else None, name, text,
                      list(adopted.windows) if adopted is not None else [], ordered)
    # Everything the preview rests on, the same on every row, so commit holds
    # back the whole plan if any of it changed.
    fingerprint = json.dumps([
        plan.row.created_at.isoformat() if plan is not None else None,
        [adopted.id, adopted.version] if adopted is not None else None,
        [[row.shared.id, RP.channel_of(row.shared)] if row.shared is not None else None for row in ordered],
    ])
    if adopted is not None:
        _note(first, "The file matches the adopted plan, so no draft is made." if unchanged else
              f"Saves a draft beside the adopted plan, which stays in force. The draft has the file's lines "
              f"({len(lines)}); the adopted plan has {len(entries)}. Listening windows and blank plan text "
              f"are copied from it.")
    for row in lines:
        row.outcome = "unchanged" if unchanged else "create"
        row.record_id = write.plan_id
        row.record_created_at = fingerprint
        row.target_version = adopted.version if adopted is not None else None
        row.apply = {"plan": write}


def _note_near_in_file(rows):
    """Two new channels in one file that look like the same one."""
    seen = {}
    for row in rows:
        if row.outcome != "create" or row.channel is None or row.shared is not None:
            continue
        key = frequency_merge.duplicate_key(row.channel)
        if key is None:
            continue
        data = row.channel.model_dump(exclude={"bandwidth"})
        data["description"] = (data["description"] or "").casefold()
        number, first = seen.setdefault(key, (row.number, data))
        if first != data:
            _note(row, f"Row {number} gives this frequency and mode with other settings, so each becomes "
                       "its own shared entry.")


async def evaluate_rows(inputs, headers, mapping, state):
    results = [_read(number, cells, decision, problem, headers, mapping, state)
               for number, cells, decision, _, problem in inputs]
    plans: Dict[str, list] = {}
    for row in results:
        if row.plan_key:
            plans.setdefault(row.plan_key, []).append(row)
    for lines in plans.values():
        await _evaluate_plan(lines, mapping, state)
        if any(row.skipped for row in lines):
            for row in lines:
                row.outcome = "skip"
    for row in results:
        if row.skipped:  # a row with no plan name to group by
            row.outcome = "skip"
        _preview_items(row)  # skipped rows too, so they can be opened and included again
    _note_near_in_file(results)
    return results


# ========== DECISIONS ==========

def decide(row, data, state):
    if data.match_membership_id is not None:
        raise HTTPException(422, "Radio plan rows have no member to choose.")
    row.decision = data.decision


def spread_decision(batch, row, rows):
    """A plan is taken whole, so a choice made on one of its rows applies to
    all of them."""
    mapping = Mapping.from_json(json.loads(batch.mapping))
    column = mapping.column_for("plan")
    if column is None:
        return
    index = json.loads(batch.headers).index(column)

    def key_of(item):
        return _plan_key(R.source_cell(json.loads(item.raw)["cells"][index])) if item.raw else ""

    wanted = key_of(row)
    for other in rows:
        if wanted and key_of(other) == wanted:
            other.decision = row.decision


# ========== WRITES ==========

async def _write_plan(db, team, write: PlanWrite, actor) -> dict:
    entries, added = [], []
    for row in write.lines:
        frequency_id = None
        if row.channel is not None:
            # Also finds an entry an earlier line of this import added.
            shared = await check_duplicate_frequency(db, row.channel)
            if shared is None:
                shared = await new_frequency(db, row.channel, actor.id)
                await db.refresh(shared)  # the database sets created_at
                added.append({"id": shared.id, "created_at": shared.created_at.isoformat(),
                              "channel": RP.channel_of(shared)})
            frequency_id = shared.id
        entries.append(row.line.model_copy(update={"frequency_id": frequency_id}))
    if write.plan_id is None:
        plan = await RP.new_plan(db, team.id, actor)
    else:
        plan = (await RP.load_plans(db, team.id, write.plan_id))[0]
    content = S.RadioPlanContent(name=write.name, windows=write.windows, entries=entries, **write.text)
    draft = await RP.write_draft(db, plan, content, actor)
    record_team_history(db, team.id, "radio_plan.draft_saved", actor,
                        details=RP.history_details(plan.row.id, draft))
    return {"plan_id": plan.row.id, "plan_created_at": plan.row.created_at.isoformat(), "version_id": draft.id,
            "version": draft.version, "updated_at": draft.updated_at.isoformat(), "frequencies": added}


async def create_record(db, team, batch, result, state, actor):
    """The first of a plan's rows writes the whole draft; the rest record it."""
    write = result.apply["plan"]
    done = state.written.get(write.key)
    if done is None:
        try:
            done = await _write_plan(db, team, write, actor)
        except HTTPException as exc:
            state.written[write.key] = exc
            raise
        state.written[write.key] = done
    elif isinstance(done, HTTPException):
        raise done
    result.record_id = done["plan_id"]
    return None, done["version"], None, {
        "applied": {item["field"]: [None, item["new"]] for item in result.items},
        "created_at": result.record_created_at, "draft": done,
    }


async def update_record(db, team, batch, result, state, actor):
    """A matched plan can only be unchanged: a change is a new draft."""
    return None, result.target_version, None, {"applied": {}, "created_at": result.record_created_at}


# ========== REVERSAL ==========

async def _remove_draft(db, team, made: dict, actor) -> Optional[str]:
    """Delete the draft the import made, or say why it is kept."""
    found = await RP.load_plans(db, team.id, made["plan_id"])
    plan = found[0] if found and found[0].row.created_at.isoformat() == made["plan_created_at"] else None
    version = next((v for v in plan.versions if v.id == made["version_id"]), None) if plan else None
    if version is None:
        return "This draft has already been discarded."
    if version.state != "draft":
        return "This draft has been adopted, so it was kept."
    if version.version != made["version"] or version.updated_at.isoformat() != made["updated_at"]:
        return "This draft was changed after the import, so it was kept."
    if plan.row.archived_at is not None:
        return "This plan is archived, so its draft was kept."
    record_team_history(db, team.id, "radio_plan.draft_discarded", actor,
                        details=RP.history_details(plan.row.id, version))
    await RP.discard_draft(db, plan)
    await db.flush()
    return None


async def reverse_row(db, team, batch, row, state, actor):
    if row.outcome != "created":
        return
    made = json.loads(row.changes)["draft"]
    if made["plan_id"] not in state.removed:
        state.removed[made["plan_id"]] = await _remove_draft(db, team, made, actor)
    reason = state.removed[made["plan_id"]]
    row.outcome = "kept" if reason else "reversed"
    if reason:
        row.messages = json.dumps([{"column": "", "text": reason}])


async def finish_reversal(db, team, rows, actor):
    """Once the drafts are gone, remove the shared entries this import added
    that nothing uses and nobody has changed."""
    added = {}
    for row in rows:
        made = json.loads(row.changes).get("draft") if row.changes else None
        if made:
            added.update((item["id"], item) for item in made["frequencies"])
    await db.flush()
    for item in added.values():
        frequency = await db.get(Frequency, item["id"])
        if (frequency is None or frequency.created_at.isoformat() != item["created_at"]
                or RP.channel_of(frequency) != item["channel"]
                or await frequency_merge.uses(db, frequency.id)
                or await frequency_merge.in_correction_history(db, frequency.id)):
            continue
        record_event(db, "frequency.deleted", actor, target_type="frequency", target_id=frequency.id,
                     target_label=" ".join(p for p in (frequency.frequency, frequency.mode, frequency.network,
                                                       frequency.talkgroup) if p))
        await db.delete(frequency)
        await db.flush()


def reversal_details(rows, state):
    return {"removed_draft_plan_ids": sorted(i for i, reason in state.removed.items() if reason is None)}


# ========== DOWNLOADS ==========

# Made-up channels and a synthetic number and address (templates.py's rule).
_STORM = "Example storm plan"
EXAMPLES = (
    dict(plan=_STORM, order="1", role="Primary", kind="Radio", frequency="146.940", mode="FM",
         description="Example Hill repeater", offset="-0.600", tx_tone="100.0", depends_on="Example Hill; Commercial power",
         switch_when="No answer after two calls", tested_on="2026-11-01", test_result="Loud and clear",
         purpose="Coastal storms and wide power outages", start_when="When the county EMA calls",
         if_unheard="Call twice, then go to the alternate", switch_authority="Net control"),
    dict(plan=_STORM, order="2", role="Alternate", kind="Radio", frequency="146.550", mode="FM",
         description="Example team simplex"),
    dict(plan=_STORM, order="3", role="Contingency", kind="Telephone", detail="207-555-0142",
         depends_on="Commercial power"),
    dict(plan=_STORM, order="4", role="Emergency", kind="Winlink", detail="W1PINE@winlink.org"),
)


def template_csv(state, example):
    targets = [t for t in state.targets.values() if t.kind != "ignore"]
    rows = [[f"{TEMPLATE_MARKER} radio_plans {TEMPLATE_VERSION}"], [t.label for t in targets]]
    if example:
        rows.extend([row.get(t.key, "") for t in targets] for row in EXAMPLES)
    return _csv(rows)


def reference_keys_csv(state):
    """There are no keys: a file names a plan by its name."""
    rows = [["Plan name", "Status"]]
    for plan in state.plans:
        if plan.row.archived_at is not None:
            status = "Archived"
        elif plan.draft is not None:
            status = "Adopted, with a draft" if plan.adopted is not None else "Draft"
        else:
            status = "Adopted"
        rows.append([plan.name, status])
    return _csv(rows), len(rows) - 1
