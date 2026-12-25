"""One import row: its values, its match, its preview and its outcome.

Everything here is computed from the row's cells, the batch's mapping, the
reviewer's decision and a TeamState loaded once per batch (load_state), so
the preview the importer sees and what commit applies come from the same
function (service.py runs evaluate_rows again under the team lock).

Row outcomes, one scheme for the life of a batch:

  draft      create     a new record will be made
             update     an existing record will change
             unchanged  an existing record matches, and nothing will change
             unmapped   uploaded; no mapping saved yet
             review     the row may be an existing person; the importer decides
             skip       the importer chose to leave the row out
             error      a cell or the row cannot be used; nothing from it applies
  committed  created, updated, unchanged, skipped, error,
             conflict   accepted, but the record or the team changed after the
                        preview, so nothing from the row was applied
             review     left undecided, so not applied
  reversed   reversed   what the row did was undone
             kept       some or all of it was left, because it changed since

Values are never written to messages: a message names the column and the
problem only.

Decided rules (TEAM-MANAGEMENT-NOTES.md 5.11, the M2-1 brief):
- A blank cell is unknown: it never sets, changes or clears anything.
- update_policy "fill_blanks" applies only "set" (the record is blank);
  "update" also applies "change" (the record differs). A "change" not
  applied is listed as "differs, not changed".
- create, update and unchanged rows are accepted unless skipped; review
  rows apply only once decided; error rows never apply.
- A unit or title is added beside the record's others, never in place of
  them: with no unit (title) it is "set", with others it is "change".
"""
import json
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, List, Optional

from pydantic import ValidationError
from sqlalchemy import select

from app import schemas as S
from app.models import TeamExternalKey, TeamIssuedItem, TeamMembership, TeamTrainingRecord, TeamUnit, TeamUnitNumber
from app.teams import access as A
from app.teams.constants import MAX_UNIT_NUMBER
from app.teams.fields import FIELD_GROUPS, may_write_field
from app.teams import custom_fields as C
from app.teams.imports.targets import (
    ACCOUNT_FIELDS, ISSUED_TARGETS, TARGETS, Mapping, Target, custom_target, label_for, normalize, training_course_key,
    training_target, value_key,
)
from app.teams.issued_items import MAX_NUMBER, MAX_SIZE, current_of_kind, item_problem, item_values
from app.teams.members import _is_current, live_grants, load_team_targets, now
from app.teams.people import display_callsign, display_name
from app.utils_csv import unprotect_cell

KEY_KIND = "member"
MAX_KEY = 200
YES = {"y", "yes", "true", "1", "x"}
NO = {"n", "no", "false", "0"}
DATE_FORMATS = ("YYYY-MM-DD", "M/D/YYYY", "D/M/YYYY")
UPDATE_POLICIES = ("fill_blanks", "update")
# Values that mean "not known" on a record, so a file value fills them ("set").
BLANK_VALUES = (None, "", [], "unknown")
# An imported title is recorded waiting for a team administrator's review
# (members.py::add_appointment pending=True; TEAM-MANAGEMENT-NOTES.md 5.11).
OWN_RECORD_NOTE = "Not imported on your own record. Another leader records this about you."
PENDING_NOTE = "Pending review: a team administrator approves it before it counts as a title."


# ========== TEAM STATE ==========

@dataclass
class TeamState:
    """What every row is checked against, loaded in a fixed number of
    queries whatever the team's size."""
    access: A.TeamAccess
    records: dict  # load_team_targets: id -> (membership, user, profile, target, appointments, assignments, invite)
    keys: Dict[str, int]  # source key -> record id, in the batch's namespace
    record_keys: Dict[int, str]  # record id -> its key in the namespace
    units: Dict[int, TeamUnit]  # active units
    ledger: Dict[int, Optional[int]]  # every issued unit number -> record id (None once removed)
    today: date
    # Match suggestions (rows.py::_suggestions): record ids by primary
    # callsign, by the email the team's record shows, and by full name,
    # each casefolded; and each record's name and callsign to show.
    by_callsign: Dict[str, list] = field(default_factory=dict)
    by_email: Dict[str, list] = field(default_factory=dict)
    by_name: Dict[str, list] = field(default_factory=dict)
    labels: Dict[int, tuple] = field(default_factory=dict)
    # What a column can fill on this team: TARGETS, then one "custom:<key>"
    # target per active team field. The team's fields by id (archived ones
    # too, for reversal) and each record's values {record id: {field id: row}}.
    targets: Dict[str, Target] = field(default_factory=lambda: dict(TARGETS))
    custom_fields: Dict[int, object] = field(default_factory=dict)
    custom_values: Dict[int, dict] = field(default_factory=dict)
    # Each record's issued items, oldest first {record id: [TeamIssuedItem]}.
    issued: Dict[int, list] = field(default_factory=dict)
    # Training, once the team has chosen it: each record's training records
    # {record id: [TeamTrainingRecord]}, and the built-in course keys on the
    # team's list in order (the template's training columns).
    training: Dict[int, list] = field(default_factory=dict)
    adopted_courses: List[str] = field(default_factory=list)
    # The records holding a live grant (access.may_change_stage).
    granted: set = field(default_factory=set)

    def index(self):
        for record_id, (membership, user, profile, *_rest) in self.records.items():
            name, callsign = display_name(membership, user, profile), display_callsign(membership, user, profile)
            self.labels[record_id] = (name, callsign)
            if callsign:
                self.by_callsign.setdefault(callsign.strip().casefold(), []).append(record_id)
            # The address the record shows staff. A sign-in address the member keeps from
            # the team never makes a match, or a file of guesses would find it.
            own = profile is not None and profile.email_mode == "own"
            address = (profile.email if own else user.email if user else None) or ""
            if address.strip():
                self.by_email.setdefault(address.strip().casefold(), []).append(record_id)
            if name:
                self.by_name.setdefault(" ".join(name.split()).casefold(), []).append(record_id)
        return self


async def load_state(db, team_id, namespace, access) -> TeamState:
    keys = {}
    record_keys = {}
    for key, record_id in await db.execute(select(TeamExternalKey.key, TeamExternalKey.record_id).where(
            TeamExternalKey.team_id == team_id, TeamExternalKey.namespace == namespace,
            TeamExternalKey.kind == KEY_KIND)):
        keys[key] = record_id
        record_keys[record_id] = key
    units = {u.id: u for u in (await db.scalars(select(TeamUnit).where(
        TeamUnit.team_id == team_id, TeamUnit.archived_at.is_(None)))).all()}
    ledger = dict((await db.execute(select(TeamUnitNumber.number, TeamUnitNumber.membership_id).where(
        TeamUnitNumber.team_id == team_id))).all())
    fields = await C.load_fields(db, team_id)
    targets = dict(TARGETS)
    # Training columns only once the team has chosen its training (targets.py "TRAINING").
    from app.teams import training as T
    from app.teams.training_catalog import COURSES, COURSES_BY_KEY
    training, adopted = {}, []
    if (await T.training_settings(db, team_id))[T.START_KEY] is not None:
        # Built-in courses only: a task (training_catalog.TASKS) is never an import column.
        for course in COURSES:
            target = training_target(course)
            targets[target.key] = target
        for row in await T.requirements(db, team_id):
            if row.course_key in COURSES_BY_KEY and row.course_key not in adopted:
                adopted.append(row.course_key)
        for record in (await db.scalars(select(TeamTrainingRecord).join(
                TeamMembership, TeamMembership.id == TeamTrainingRecord.membership_id).where(
                TeamMembership.team_id == team_id).order_by(TeamTrainingRecord.id))).all():
            training.setdefault(record.membership_id, []).append(record)
    for team_field in fields:
        # An archived field is never imported into (it is not a target).
        if team_field.archived_at is None:
            target = custom_target(team_field)
            targets[target.key] = target
    issued = {}
    for item in (await db.scalars(select(TeamIssuedItem).join(
            TeamMembership, TeamMembership.id == TeamIssuedItem.membership_id).where(
            TeamMembership.team_id == team_id).order_by(TeamIssuedItem.id))).all():
        issued.setdefault(item.membership_id, []).append(item)
    records = await load_team_targets(db, team_id)
    return TeamState(access=access, records=records, granted=set(await db.scalars(live_grants(select(
                         TeamMembership.id).where(TeamMembership.team_id == team_id)))), keys=keys, issued=issued,
                     training=training, adopted_courses=adopted,
                     record_keys=record_keys, units=units, ledger=ledger, today=now().date(), targets=targets,
                     custom_fields={f.id: f for f in fields},
                     custom_values=await C.load_team_values(db, team_id) if fields else {}).index()


def unit_path(state: TeamState, unit_id: int) -> str:
    names, seen, unit = [], set(), state.units.get(unit_id)
    while unit is not None and unit.id not in seen:
        seen.add(unit.id)
        names.append(unit.name)
        unit = state.units.get(unit.parent_id)
    return " / ".join(reversed(names))


def resolve_unit(state: TeamState, text: str):
    """(unit id, None) or (None, problem). A name matches when exactly one
    active unit has it; a path "Parent / Child" walks down from a top-level
    unit. Never creates a unit."""
    parts = [p.strip().casefold() for p in text.split("/") if p.strip()]
    if not parts:
        return None, "No unit has this name."
    if len(parts) == 1:
        found = [u.id for u in state.units.values() if u.name.strip().casefold() == parts[0]]
        if len(found) == 1:
            return found[0], None
        if found:
            return None, "More than one unit has this name. Use its path, like District / Town."
        return None, "No unit has this name."
    found = [u for u in state.units.values() if u.parent_id is None or u.parent_id not in state.units]
    unit = None
    for part in parts:
        matches = [u for u in found if u.name.strip().casefold() == part]
        if len(matches) != 1:
            return None, "No unit has this path."
        unit = matches[0]
        found = [u for u in state.units.values() if u.parent_id == unit.id]
    return unit.id, None


# ========== READING CELLS ==========

def parse_date(text: str, date_format: str):
    """(date, None) or (None, problem). ISO dates always; M/D/YYYY or
    D/M/YYYY only when the importer chose that format. A slash date with no
    format chosen is refused, never guessed. Digits are ASCII 0-9 only:
    a regex \\d also takes other scripts' digits, which int() converts."""
    if re.fullmatch(r"[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}", text):
        try:
            y, m, d = (int(p) for p in text.split("-"))
            return date(y, m, d), None
        except ValueError:
            return None, "Enter a real date."
    match = re.fullmatch(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})", text)
    if match is None:
        return None, "Enter a date like 2026-12-08."
    a, b, y = (int(p) for p in match.groups())
    if date_format == "M/D/YYYY":
        month, day = a, b
    elif date_format == "D/M/YYYY":
        month, day = b, a
    else:
        return None, "Choose the date format."
    try:
        return date(y, month, day), None
    except ValueError:
        return None, "Enter a real date."


def _choice(target, text):
    key = normalize(text)
    for code in target.choices:
        if key in (normalize(code), normalize(label_for(target, code))):
            return code
    for word, code in target.synonyms:
        if key == normalize(word):
            return code
    return None


def recognize(target, text):
    """The value a cell means without a value map, or None when it needs one."""
    if target.kind == "yesno":
        key = text.strip().casefold()
        return True if key in YES else False if key in NO else None
    if target.kind == "choice":
        return _choice(target, text)
    if target.kind == "participation":
        found = []
        for part in re.split(r"[,;/]", text):
            if not part.strip():
                continue
            code = _choice(target, part)
            if code is None:
                return None
            if code not in found:
                found.append(code)
        return found or None
    return None


_MISSING = object()


@dataclass
class ReadRow:
    values: Dict[str, object] = field(default_factory=dict)  # target -> typed value
    columns: Dict[str, str] = field(default_factory=dict)  # target -> the column it came from
    errors: List[dict] = field(default_factory=list)
    key_value: Optional[str] = None
    not_imported: List[str] = field(default_factory=list)  # headers kept only in raw


def _error(read, column, text):
    read.errors.append({"column": column, "text": text})


def _schema_errors(read, schema, values, extra=None, *, always=False):
    """Validate through the hand edit's own schema, and report each failing
    field against its column. Messages come from the error type, never the
    error text, which can quote the value. Returns the values that passed,
    as the schema left them."""
    if not values and not always:
        return {}
    try:
        model = schema.model_validate({**(extra or {}), **values})
    except ValidationError as exc:
        bad = set()
        for err in exc.errors(include_input=False, include_url=False):
            loc = err.get("loc") or ()
            name = loc[0] if loc else None
            if name not in values:
                # A rule over several fields (TeamMemberCreate's own checks):
                # its text is ours, never the value.
                context = (err.get("ctx") or {}).get("error")
                text = str(context) if context else "This row cannot be used."
                _error(read, "", text.rstrip(".") + ".")
                bad.update(values)
                continue
            bad.add(name)
            _error(read, read.columns.get(name, ""), _problem(name, err))
        return {k: v for k, v in values.items() if k not in bad}
    return {k: getattr(model, k) for k in values}


def _problem(name, err):
    kind = err.get("type", "")
    ctx = err.get("ctx") or {}
    if name == "email":
        return "Enter an email address of up to 255 characters."
    if kind == "string_too_long":
        return f"Enter up to {ctx.get('max_length')} characters."
    if kind == "literal_error":
        return "Choose a listed value."
    if kind.startswith("date"):
        return "Enter a date like 2026-12-08."
    if kind == "less_than_equal":
        return f"Enter a whole number from 1 to {ctx.get('le')}."
    if kind in ("greater_than_equal", "int_type", "int_parsing"):
        return "Enter a whole number from 1."
    return "This value cannot be used here."


def source_cell(cell: str) -> str:
    """A cell as the import reads it. Every CSV this app writes (a roster
    export, an import's corrections file, reference keys) protects a cell
    that starts like a formula with a leading ' (utils_csv.spreadsheet_cell);
    undo exactly that, so such a file imports back as the values it held
    rather than with a ' on a phone number like +1 207 555 0101."""
    return unprotect_cell(cell).strip()


def read_row(cells, headers, mapping: Mapping, state: TeamState, *, keep_unknown=False) -> ReadRow:
    read = ReadRow()
    maps = {target: {value_key(k): v for k, v in m.items()} for target, m in mapping.value_maps.items()}
    stage_extra = {}
    for header, cell in zip(headers, cells):
        cell = source_cell(cell)
        key = mapping.columns.get(header)
        if key is None or key == "ignore":
            if cell:
                read.not_imported.append(header)
            continue
        if not cell:
            continue  # blank means unknown: it never sets or clears anything
        target = state.targets.get(key)
        if target is None:
            # A team field archived or removed since the mapping was saved.
            _error(read, header, "This team field is no longer in use. Choose what this column holds again.")
            continue
        read.columns[key] = header
        if target.kind == "key":
            if len(cell) > MAX_KEY:
                _error(read, header, f"Enter a key of up to {MAX_KEY} characters.")
            else:
                read.key_value = cell
            continue
        if target.kind in ("text", "email", "title", "number"):
            read.values[key] = cell  # a team field's number is checked in validate
            continue
        if target.kind == "date":
            value, problem = parse_date(cell, mapping.date_format)
            if problem:
                _error(read, header, problem)
            else:
                read.values[key] = value
            continue
        if target.kind == "issued_date":
            # A date, or yes (issued, date unknown) or no (sets nothing).
            answer = cell.casefold()
            if answer in YES:
                read.values[key] = True
            elif answer not in NO:
                value, problem = parse_date(cell, mapping.date_format)
                if problem:
                    _error(read, header, problem if problem != "Enter a date like 2026-12-08." else
                           "Enter a date like 2026-12-08, or yes.")
                else:
                    read.values[key] = value
            continue
        if target.kind == "training_date":
            from app.teams import training as T
            session = T.imported_session(cell)
            if session is not None:
                completed = session["completed_on"]
                if completed is not None and completed > state.today + timedelta(days=1):
                    _error(read, header, "The date can't be in the future.")
                else:
                    read.values[key] = session
                continue
            # A date (completed then), or yes (completed, date unknown). No adds
            # nothing, like a blank cell: an import never removes a record.
            answer = cell.casefold()
            if answer in YES:
                read.values[key] = True
            elif answer not in NO:
                value, problem = parse_date(cell, mapping.date_format)
                if problem:
                    _error(read, header, "Enter a date like 2026-12-08, or yes.")
                elif value > state.today + timedelta(days=1):
                    _error(read, header, "The date can't be in the future.")
                else:
                    read.values[key] = value
            continue
        if target.kind == "unit_number":
            if not re.fullmatch(r"[0-9]{1,9}", cell):  # ASCII digits only, as in parse_date
                _error(read, header, "Enter a whole number from 1.")
            else:
                read.values[key] = int(cell)
            continue
        mapped = maps.get(key, {}).get(value_key(cell), _MISSING)
        if target.kind == "unit":
            if mapped is not _MISSING:
                if mapped is not None and mapped not in state.units:
                    _error(read, header, "This unit was archived. Choose another.")
                elif mapped is not None:
                    read.values[key] = mapped
                continue
            unit_id, problem = resolve_unit(state, cell)
            if problem:
                _error(read, header, problem)
            else:
                read.values[key] = unit_id
            continue
        if target.kind == "stage":
            if mapped is _MISSING:
                _error(read, header, "Choose what this status means.")
            elif mapped is not None:
                read.values["stage"] = mapped["stage"]
                stage_extra = mapped
            continue
        value = recognize(target, cell)
        if value is None:
            if mapped is _MISSING:
                _error(read, header, "Choose what this value means.")
                continue
            value = mapped
        if target.kind == "choice" and value in BLANK_VALUES and not keep_unknown:
            # "Unknown" (deployment, background check) is what a record holds
            # when nothing is known: like a blank cell, it sets and clears
            # nothing, so it never replaces a known answer.
            continue
        if value is not None:
            read.values[key] = value

    # A status mapping can carry a disposition and a participation setting
    # (Silent Key: historical, silent_key; ISS: active, home). A column of
    # its own says the same thing more directly, so it wins.
    stage_column = read.columns.get("stage", "")
    if stage_extra.get("historical_disposition") and "historical_disposition" not in read.values:
        read.values["historical_disposition"] = stage_extra["historical_disposition"]
        read.columns["historical_disposition"] = stage_column
    if stage_extra.get("participation"):
        merged = list(read.values.get("participation") or [])
        merged += [p for p in stage_extra["participation"] if p not in merged]
        read.values["participation"] = merged
        read.columns.setdefault("participation", stage_column)
    return read


def validate(read: ReadRow, state: TeamState):
    """Check the read values with the schemas the hand edits use: the
    profile edit, the membership edit, the unit number and the title. A team
    field's value goes through the profile edit's own check for it
    (custom_fields.parse_value) and becomes its canonical text."""
    groups = {"profile": {}, "membership": {}}
    custom = {}
    issued = {}
    training = {}
    for key, value in read.values.items():
        target = state.targets[key]
        if target.where == "issued":
            limit = {"number": MAX_NUMBER, "size": MAX_SIZE}.get(ISSUED_TARGETS[key][1])
            if limit and len(value) > limit:
                _error(read, read.columns.get(key, ""), f"Enter up to {limit} characters.")
            else:
                issued[key] = value
            continue
        if target.where == "training":
            training[key] = value
            continue
        if target.where == "custom":
            try:
                custom[key] = C.parse_value(state.custom_fields[target.field_id], value)
            except ValueError as exc:
                _error(read, read.columns.get(key, ""), str(exc))
            continue
        where = target.where
        if where in groups:
            groups[where][key] = value
    profile = _schema_errors(read, S.TeamProfileUpdate, groups["profile"], {"version": 1})
    membership = _schema_errors(read, S.TeamMembershipUpdate, groups["membership"], {"version": 1})
    values = {**profile, **membership}
    if "unit_number" in read.values:
        read.columns["number"] = read.columns.get("unit_number", "")
        if _schema_errors(read, S.TeamNumberUpdate, {"number": read.values["unit_number"]}, {"version": 1}):
            values["unit_number"] = read.values["unit_number"]
    if "title" in read.values:
        title = _schema_errors(read, S.TeamAppointmentCreate, {"title": read.values["title"]}, {"version": 1})
        if title:
            values["title"] = title["title"].strip()
    if "unit" in read.values:
        values["unit"] = read.values["unit"]
    values.update(custom)
    values.update(issued)
    values.update(training)
    read.values = values


# ========== PREVIEW ==========

@dataclass
class RowResult:
    outcome: str
    messages: List[dict] = field(default_factory=list)
    dependency_errors: List[dict] = field(default_factory=list)
    key_value: Optional[str] = None
    membership_id: Optional[int] = None  # the record the row updates
    match_membership_id: Optional[int] = None
    record_id: Optional[int] = None  # item or configuration within the membership
    record_created_at: Optional[str] = None  # distinguish a replacement when the database reuses an id
    keyed: bool = False
    target_version: Optional[int] = None
    target_profile_version: Optional[int] = None
    items: List[dict] = field(default_factory=list)
    suggestions: List[dict] = field(default_factory=list)
    not_imported: List[str] = field(default_factory=list)
    apply: Dict[str, object] = field(default_factory=dict)  # what commit writes (service.py::_create_record, _update_record)
    new_key: bool = False
    preview_context: Dict[str, object] = field(default_factory=dict)

    def preview(self) -> dict:
        """What the row response shows, stored encrypted while a draft."""
        preview = {"items": self.items, "suggestions": self.suggestions, "not_imported": self.not_imported}
        if self.record_created_at is not None:
            preview["created_at"] = self.record_created_at
        if self.preview_context:
            preview["context"] = self.preview_context
        return preview


def plain(value):
    """A value as JSON holds it: dates as ISO text."""
    if isinstance(value, date):
        return value.isoformat()
    return value


def _same(field_name, current, new):
    if field_name in ("email", "callsign", "gmrs_callsign") and isinstance(current, str) and isinstance(new, str):
        return current.strip().casefold() == new.strip().casefold()
    return plain(current) == plain(new)


def _suggestions(read: ReadRow, state: TeamState) -> List[dict]:
    """Existing records that may be this row's person: same primary
    callsign, same email (as the team's record shows it), or the same whole
    name. Suggestions only; nothing is matched automatically."""
    # The whole name as display_name builds it, so a record known by one name
    # only ("Dee") is found by a row with that one name, and a re-import
    # without keys never makes it again silently. A one-name row is never
    # matched to a two-name record: "Ada" is not "Ada Doe".
    name = " ".join(part for part in (read.values.get("first_name"), read.values.get("last_name")) if part)
    probes = (
        ("callsign", state.by_callsign, (read.values.get("callsign") or "").strip().casefold()),
        ("email", state.by_email, (read.values.get("email") or "").strip().casefold()),
        ("name", state.by_name, " ".join(name.split()).casefold()),
    )
    found = {}
    for by, index, value in probes:
        for record_id in index.get(value, []) if value else []:
            entry = found.setdefault(record_id, {"membership_id": record_id, "name": state.labels[record_id][0],
                                                 "callsign": state.labels[record_id][1], "by": []})
            if by not in entry["by"]:
                entry["by"].append(by)
    return sorted(found.values(), key=lambda entry: entry["membership_id"])


def _versions(result, record):
    membership, _user, profile = record[0], record[1], record[2]
    result.target_version = membership.version
    result.target_profile_version = profile.version if profile is not None else None


# ========== ISSUED ITEMS ==========
# A row creates or updates the member's current item of each kind its
# columns name (issued_items.current_of_kind: the first one still out; a
# second one added by hand is left alone). A blank cell sets nothing, as
# everywhere; "no" never marks an item returned or removes it.
NEVER_RETURNS = "An import never marks an item returned. Mark it returned on the member's record."
RETURNED_ALREADY = "Already recorded, and marked returned."


def _issued(read: ReadRow, state: TeamState, membership_id, result: RowResult, update: bool) -> dict:
    """The preview lines for the row's issued-item columns, and the plan
    commit applies: {kind: {"item_id": id or None (a new item), "values":
    {field: value}, "names": {target: value}}}."""
    by_kind = {}
    for name, value in read.values.items():
        if state.targets[name].where == "issued":
            by_kind.setdefault(ISSUED_TARGETS[name][0], {})[name] = value
    items = state.issued.get(membership_id, []) if membership_id is not None else []
    plan = {}

    def line(name, current, new, action, applied, note=None):
        entry = {"field": name, "label": state.targets[name].label, "current": plain(current), "new": plain(new),
                 "action": action, "applied": applied}
        if note:
            entry["note"] = note
        result.items.append(entry)

    for kind, given in by_kind.items():
        held = {name: value for name, value in given.items()
                if ISSUED_TARGETS[name][1] is None or value is True}  # yes, or no for door access
        values = {ISSUED_TARGETS[name][1]: value for name, value in given.items() if name not in held}
        current = current_of_kind(items, kind)
        if any(value is False for value in held.values()):
            name = next(n for n, v in held.items() if v is False)
            if len(given) > 1:
                _error(read, read.columns.get(name, ""), "This column says no, but the row gives the item's details.")
                continue
            if current is None:
                line(name, None, False, "same", False)
            else:
                line(name, True, False, "change", False, NEVER_RETURNS)
            continue
        if current is None:
            issued_on = values.get("issued_on")
            if issued_on and any(i.kind == kind and i.returned_on and i.issued_on == issued_on for i in items):
                for name, value in given.items():
                    line(name, None, value, "same", False, RETURNED_ALREADY)
                continue
            problem = item_problem(kind, values)
            if problem:
                _error(read, read.columns.get(next(iter(given)), ""), problem)
                continue
            for name, value in given.items():
                line(name, None, value, "set", True)
            plan[kind] = {"item_id": None, "values": values, "names": dict(given)}
            continue
        changed, names = {}, {}
        for name, value in given.items():
            item_field = ISSUED_TARGETS[name][1]
            if name in held:
                line(name, True, value, "same", False)  # the member already holds one
                continue
            now_value = getattr(current, item_field)
            action = "same" if _same(name, now_value, value) else "set" if now_value in BLANK_VALUES else "change"
            applied = action == "set" or (action == "change" and update)
            line(name, now_value, value, action, applied)
            if applied:
                changed[item_field], names[name] = value, value
        if changed:
            problem = item_problem(kind, {**item_values(current), **changed})
            if problem:
                _error(read, read.columns.get(next(iter(names)), ""), problem)
                continue
            plan[kind] = {"item_id": current.id, "values": changed, "names": names}
    return plan


# ========== TRAINING ==========
# A column adds a record for its course (reported: an import says so, staff
# have not checked it; TEAM-MANAGEMENT-NOTES.md 5.9). A date adds one unless
# the member already has a record of that course with that date; yes adds
# one with no date unless the member has any record of the course. So
# importing the same file again adds nothing, under either update policy:
# an import never changes or removes a training record.
ALREADY_RECORDED = "Already recorded."


def _training(read: ReadRow, state: TeamState, membership_id, result: RowResult) -> dict:
    """The preview lines for the row's training columns, and the plan commit
    applies: each target has a completion date, unknown date, or session data."""
    from app.teams import training as T

    records = state.training.get(membership_id, []) if membership_id is not None else []
    plan = {}
    for name, value in read.values.items():
        if state.targets[name].where != "training":
            continue
        course = training_course_key(name)
        held = [r for r in records if r.course_key == course]
        newest = T.newest(held)
        current = (newest.completed_on or True) if newest is not None else None
        shown_new = plain(value)
        completed = None if value is True else value
        if isinstance(value, dict):
            shown_new = T.session_export_text(**value)
            exists = any(all(getattr(record, field) == item for field, item in value.items()) for record in held)
        else:
            exists = bool(held) if value is True else any(r.completed_on == completed for r in held)
        if newest is not None and newest.session_name is not None:
            current = T.export_text(newest, None, state.today)
        entry = {"field": name, "label": state.targets[name].label, "current": plain(current), "new": shown_new,
                 "action": "same" if exists else "set", "applied": not exists}
        if exists:
            entry["note"] = ALREADY_RECORDED
        result.items.append(entry)
        if not exists:
            plan[name] = value if isinstance(value, dict) else completed
    return plan


def _diff(read: ReadRow, record, mapping: Mapping, state: TeamState, result: RowResult):
    """The field-by-field preview against an existing record, and what
    commit would apply."""
    membership, user, profile, target, appointments, assignments, _invite = record
    target_record = target
    update = mapping.update_policy == "update"
    write_groups = A.member_write_groups(state.access, target)
    manage = A.may_manage_member(state.access, target)
    values = read.values
    apply = {"profile": {}, "membership": {}}

    def item(name, current, new, action, applied, note=None):
        entry = {"field": name, "label": state.targets[name].label, "current": plain(current), "new": plain(new),
                 "action": action, "applied": applied}
        if note:
            entry["note"] = note
        result.items.append(entry)

    def compare(name, current, new):
        action = "same" if _same(name, current, new) else "set" if current in BLANK_VALUES else "change"
        return action, action == "set" or (action == "change" and update)

    def refuse(name):
        _error(read, read.columns.get(name, ""), "You cannot change this field.")

    # Profile fields.
    for name in TARGETS:
        if name not in values or TARGETS[name].where != "profile":
            continue
        new = values[name]
        if name in ACCOUNT_FIELDS and membership.user_id is not None:
            item(name, None, new, "account", False, "Comes from the member's account.")
            continue
        if name == "email" and profile is not None and profile.email_mode == "account":
            item(name, None, new, "account", False, "This member uses their sign-in address.")
            continue
        if profile is None:
            _error(read, read.columns.get(name, ""), "This record has no details to update.")
            continue
        if FIELD_GROUPS[name] == A.RESTRICTED and A.is_self(state.access, target):
            # Never compared: "same" or "change" would say what the staff note holds.
            item(name, None, new, "account", False, OWN_RECORD_NOTE)
            continue
        current = getattr(profile, name)
        if name == "participation":
            current = json.loads(current or "[]")
        action, applied = compare(name, current, new)
        if applied and not may_write_field(name, write_groups):
            refuse(name)
        item(name, current, new, action, applied)
        if applied:
            apply["profile"][name] = new

    # Stage and membership dates, as change_stage applies them.
    stage_applied = False
    if "stage" in values:
        action, stage_applied = compare("stage", membership.stage, values["stage"])
        item("stage", membership.stage, values["stage"], action, stage_applied)
        if stage_applied:
            apply["membership"]["stage"] = values["stage"]
            if not A.may_change_stage(state.access, membership.stage, values["stage"], membership.id in state.granted):
                _error(read, read.columns.get("stage", ""), A.STAGE_NEEDS_ADMIN)
    historical = (values["stage"] if stage_applied else membership.stage) == "historical"
    for name in ("historical_disposition", "historical_on"):
        if name not in values:
            continue
        current = getattr(membership, name)
        action, applied = compare(name, current, values[name])
        if not historical:
            item(name, current, values[name], action, False, "Applies only to a former record.")
            continue
        item(name, current, values[name], action, applied)
        if applied:
            apply["membership"][name] = values[name]
    if historical:
        disposition = apply["membership"].get("historical_disposition", membership.historical_disposition)
        on = apply["membership"].get("historical_on", membership.historical_on)
        if stage_applied and (disposition is None or on is None):
            _error(read, read.columns.get("stage", ""), "Enter why they left and the date they left.")
    if "joined_on" in values:
        action, applied = compare("joined_on", membership.joined_on, values["joined_on"])
        item("joined_on", membership.joined_on, values["joined_on"], action, applied)
        if applied:
            apply["membership"]["joined_on"] = values["joined_on"]

    if "unit_number" in values:
        new = values["unit_number"]
        if membership.unit_number == new:
            item("unit_number", new, new, "same", False)
        elif new in state.ledger:
            _error(read, read.columns.get("unit_number", ""), "This unit number was issued before and is not reused.")
        else:
            action, applied = compare("unit_number", membership.unit_number, new)
            item("unit_number", membership.unit_number, new, action, applied)
            if applied:
                apply["unit_number"] = new

    if "unit" in values:
        current = [a.unit_id for a in assignments if _is_current(a, state.today)]
        names = [unit_path(state, u) for u in current]
        new = values["unit"]
        action = "same" if new in current else "set" if not current else "change"
        applied = action == "set" or (action == "change" and update)
        item("unit", names, unit_path(state, new), action, applied, "Added beside the member's other units."
             if action == "change" else None)
        if applied:
            apply["unit"] = new

    if "title" in values:
        current = [a.title for a in appointments if _is_current(a, state.today)]
        # A title an earlier import added and still waiting for review is the
        # same title: importing the file again never adds it twice.
        waiting = [a.title for a in appointments if a.pending_since is not None]
        new = values["title"]
        action = ("same" if any(t.casefold() == new.casefold() for t in current + waiting)
                  else "set" if not current else "change")
        applied = action == "set" or (action == "change" and update)
        note = PENDING_NOTE if applied else None
        if action == "change":
            note = "Added beside the member's other titles" + (f". {PENDING_NOTE}" if applied else ".")
        item("title", current, new, action, applied, note)
        if applied:
            apply["title"] = new

    # The team's own fields: a value set where the record has none, changed
    # under "update", each written only where access.custom_field_write allows.
    record_values = state.custom_values.get(membership.id, {})
    for name, new in values.items():
        target = state.targets[name]
        if target.where != "custom":
            continue
        team_field = state.custom_fields[target.field_id]
        if team_field.audience == "staff" and A.is_self(state.access, target_record):
            item(name, None, new, "account", False, OWN_RECORD_NOTE)
            continue
        held = record_values.get(team_field.id)
        current = held.value if held is not None else None
        action, applied = compare(name, current, new)
        if applied and not A.custom_field_write(state.access, target_record, team_field):
            refuse(name)
        item(name, current, new, action, applied)
        if applied:
            apply.setdefault("custom", {})[name] = new

    issued = _issued(read, state, membership.id, result, update)
    if issued:
        apply["issued"] = issued
    training = _training(read, state, membership.id, result)
    if training:
        apply["training"] = training
    if not manage and (apply["membership"] or "unit_number" in apply or "unit" in apply or "title" in apply
                       or issued or training):
        _error(read, "", "You cannot change this record.")
    result.apply = apply
    return any(entry["applied"] for entry in result.items)


def _create(read: ReadRow, state: TeamState, result: RowResult):
    """The preview for a new record: every value is set. The new record is
    checked with the hand create's own rules (TeamMemberCreate: a first or
    last name; historical needs its disposition and date)."""
    values = read.values
    base = {k: values[k] for k in ("first_name", "last_name", "stage", "historical_disposition", "historical_on")
            if k in values}
    before = len(read.errors)
    _schema_errors(read, S.TeamMemberCreate, base, always=True)
    if len(read.errors) > before:
        return
    stage = values.get("stage", "interested")
    apply = {"profile": {}, "membership": {"stage": stage}}
    for name in state.targets:
        if name not in values:
            continue
        where = state.targets[name].where
        if where in ("issued", "training"):
            continue  # _issued and _training below
        if where == "profile":
            apply["profile"][name] = values[name]
        elif where == "membership" and name != "stage":
            apply["membership"][name] = values[name]
        elif name == "unit_number":
            if values[name] in state.ledger:
                _error(read, read.columns.get(name, ""), "This unit number was issued before and is not reused.")
                continue
            apply["unit_number"] = values[name]
        elif name in ("unit", "title"):
            apply[name] = values[name]
        elif where == "custom":
            new_record = A.MemberTarget(membership_id=0, stage=stage,
                                        unit_ids=frozenset({values["unit"]}) if "unit" in values else frozenset())
            if not A.custom_field_write(state.access, new_record, state.custom_fields[state.targets[name].field_id]):
                _error(read, read.columns.get(name, ""), "You cannot change this field.")
                continue
            apply.setdefault("custom", {})[name] = values[name]
        new = unit_path(state, values[name]) if name == "unit" else values[name]
        entry = {"field": name, "label": state.targets[name].label, "current": None, "new": plain(new),
                 "action": "set", "applied": True}
        if name == "title":
            entry["note"] = PENDING_NOTE
        result.items.append(entry)
    issued = _issued(read, state, None, result, True)
    if issued:
        apply["issued"] = issued
    training = _training(read, state, None, result)
    if training:
        apply["training"] = training
    if "stage" not in values:
        result.items.append({"field": "stage", "label": TARGETS["stage"].label, "current": None,
                             "new": stage, "action": "set", "applied": True, "note": "The member status a new record starts at."})
    result.apply = apply


def evaluate(row_number, cells, headers, mapping: Mapping, state: TeamState, decision, match_id,
             problem=None) -> RowResult:
    read = read_row(cells, headers, mapping, state)
    if problem:
        _error(read, "", problem)
    validate(read, state)
    result = RowResult(outcome="create", key_value=read.key_value, not_imported=read.not_imported)

    keyed = state.keys.get(read.key_value) if read.key_value else None
    if keyed is not None and keyed not in state.records:
        keyed = None  # the record the key named is gone
    record_id = None
    if keyed is not None:
        result.keyed = True
        record_id = keyed
        result.match_membership_id = keyed
    elif decision == "accept":
        if match_id is not None and match_id not in state.records:
            _error(read, "", "The record chosen for this row is no longer on the roster.")
        else:
            record_id = match_id
            result.match_membership_id = match_id
    else:
        result.suggestions = _suggestions(read, state)
        strong = [s for s in result.suggestions if {"callsign", "email"} & set(s["by"])]
        if len(result.suggestions) == 1 and strong:
            result.match_membership_id = strong[0]["membership_id"]
        elif match_id is not None and any(s["membership_id"] == match_id for s in result.suggestions):
            result.match_membership_id = match_id
        if result.suggestions:
            result.outcome = "review"

    shown = record_id or (result.match_membership_id if result.outcome == "review" else None)
    if shown is not None:
        record = state.records[shown]
        _versions(result, record)
        changes = _diff(read, record, mapping, state, result)
        if record_id is not None:
            result.membership_id = record_id
            result.outcome = "update" if changes else "unchanged"
    elif result.outcome == "create":
        _create(read, state, result)
    else:
        # A review row with nothing preselected shows what a new record would
        # hold. What a new record would lack (a name, say) is not a problem
        # yet: the importer may still match the row to an existing record.
        before = len(read.errors)
        _create(read, state, result)
        del read.errors[before:]

    if read.key_value and not result.keyed:
        result.new_key = True
        holder = result.membership_id
        if holder is not None and holder in state.record_keys:
            _error(read, read.columns.get("key", ""), "This record already has a different key in this namespace.")
    if decision == "skip" and not read.errors:
        result.outcome = "skip"
    if read.errors:
        result.outcome = "error"
    result.messages = read.errors
    return result


def evaluate_rows(inputs, headers, mapping: Mapping, state: TeamState) -> List[RowResult]:
    """Every row of a batch. inputs: (row_number, cells, decision,
    match_membership_id, problem) in file order. Rows that name the same
    key, the same record, or the same new unit number all become errors:
    which of them is right is the importer's to sort out in the file."""
    results = [evaluate(n, cells, headers, mapping, state, decision, match, problem)
               for n, cells, decision, match, problem in inputs]

    def flag(key, column, text):
        live = [r for r in results if r.outcome not in ("error", "skip")]
        for group in _groups(live, key):
            for result in group:
                result.messages.append({"column": column, "text": text})
                result.outcome = "error"

    flag(lambda r: r.key_value, mapping.key_column or "", "Another row in this file has the same key.")
    flag(lambda r: r.membership_id, "", "Another row in this file matches the same record.")
    flag(lambda r: r.apply.get("unit_number") if r.outcome in ("create", "update") else None,
         mapping.column_for("unit_number") or "", "Another row in this file has the same unit number.")
    return results


def _groups(results, key):
    found = {}
    for result in results:
        value = key(result)
        if value is not None:
            found.setdefault(value, []).append(result)
    return [rows for rows in found.values() if len(rows) > 1]


def counts(outcomes) -> Dict[str, int]:
    found = {"rows": 0}
    for outcome in outcomes:
        found[outcome] = found.get(outcome, 0) + 1
        found["rows"] += 1
    return found

