"""What a column of a members import can fill (template "members v1").

One list, so a later package (custom fields, units, appointments) adds
targets here and nowhere else. Each target names:

- kind: how a cell is read (rows.py::read_cell).
- group: the field group (app/teams/fields.py) a viewer needs to see the
  value; None for the key and for ignored columns.
- where: which record part it writes, and so which shared write function
  applies it (rows.py, service.py).
- aliases: column headings that suggest it, from TEAM-MANAGEMENT-NOTES.md
  6.2 and Brad's column list (TEAM-ROSTER-DATA-POINTS.md section 1). A
  suggestion is only a suggestion; the importer confirms the mapping.

Never add a target that grants, invites, links an account, changes a
sharing choice or verifies anything (the import invariant, __init__.py).
"""
import re
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from app.teams import access as A
from app.teams.background_check import LEGACY_ANSWERS
from app.teams.constants import BACKGROUND_CHECK, DEPLOYMENT, DISPOSITIONS, PARTICIPATION, STAGES
from app.teams.fields import FIELD_GROUPS

TEMPLATE_KIND = "members"
TEMPLATE_VERSIONS = ("v1",)
TEMPLATE_MARKER = "# ectlogger-teams-template"


@dataclass(frozen=True)
class Target:
    key: str
    label: str
    kind: str  # text, email, yesno, date, issued_date, training_date, choice, participation, stage, unit, title, unit_number, key, ignore
    where: Optional[str]  # profile, membership, number, unit, title, custom, issued, training, or None
    aliases: Tuple[str, ...] = ()
    choices: Tuple[str, ...] = ()
    # A team field (where "custom"): its id, and its choices' own labels
    # (same order as choices) in place of choice_label.
    field_id: Optional[int] = None
    choice_labels: Tuple[str, ...] = ()
    # Other words a cell may hold for a choice, as (text, code) pairs: an old
    # answer that still means something ("Yes" for an approved background check).
    synonyms: Tuple[Tuple[str, str], ...] = ()

    @property
    def group(self) -> Optional[str]:
        if self.where == "equipment":
            return A.SKILLS
        if self.where == "radio_plan":
            return "radio_plan"
        if self.where == "custom":
            return CUSTOM_GROUP
        if self.where == "issued":
            return ISSUED_GROUP
        if self.where == "training":
            return TRAINING_GROUP
        if self.where == "unit":
            return A.ROSTER
        if self.where == "title":
            return A.IDENTITY
        return FIELD_GROUPS.get(self.key)


def _t(key, label, kind, where, aliases=(), choices=(), synonyms=()):
    return Target(key, label, kind, where, tuple(aliases), tuple(choices), synonyms=tuple(synonyms))


TARGETS: Dict[str, Target] = {t.key: t for t in (
    _t("first_name", "First name", "text", "profile", ("FIRST NAME", "First", "Given name")),
    _t("last_name", "Last name", "text", "profile", ("LAST NAME", "Last", "Surname", "Family name")),
    _t("callsign", "Callsign", "text", "profile", ("HAM CALL", "Ham Call Sign", "Call Sign", "Amateur callsign", "Call")),
    _t("gmrs_callsign", "GMRS callsign", "text", "profile", ("GMRS CALL", "GMRS Call Sign")),
    _t("unit_number", "Unit number", "unit_number", "number", ("EMA #", "EMA Call #", "EMA Call Number", "Unit no")),
    _t("email", "Email", "email", "profile", ("EMAIL", "E-mail", "Email address")),
    _t("phone_cell", "Cell phone", "text", "profile", ("CELL PHONE", "Cell number", "Cell", "Mobile phone")),
    _t("phone_home", "Home phone", "text", "profile", ("HOME PHONE", "Home number")),
    _t("ok_to_text", "OK to text", "yesno", "profile", ("OKAY TO TEXT?", "Okay to text")),
    _t("ok_to_call", "OK to call", "yesno", "profile", ("Okay to call?",)),
    _t("address", "Street address", "text", "profile", ("ADDRESS", "Street")),
    _t("town", "Town", "text", "profile", ("Town", "City")),
    _t("county", "County", "text", "profile", ("COUNTY",)),
    _t("stage", "Member status", "stage", "membership", ("STATUS", "Stage", "Membership status")),
    _t("historical_disposition", "Why they left", "choice", "membership",
       ("Disposition", "Reason left", "Historical disposition"),
       DISPOSITIONS),
    _t("historical_on", "Date left", "date", "membership", ("Historical date",)),
    _t("joined_on", "Date joined", "date", "membership", ("Joined", "Join date")),
    _t("deployment", "Deployment", "choice", "profile", ("Deployment",), DEPLOYMENT),
    _t("participation", "Participation", "participation", "profile", ("Participation",), PARTICIPATION),
    _t("skills", "Skills", "text", "profile", ("Background", "Skills")),
    _t("license_class", "License class", "text", "profile", ("License class", "License", "FCC license class")),
    _t("winlink_address", "Winlink address", "text", "profile", ("Winlink address", "Winlink")),
    _t("packet_address", "Packet address", "text", "profile", ("Packet address", "Packet BBS address", "Home BBS")),
    _t("other_memberships", "Other memberships", "text", "profile", ("Other team memberships", "Other memberships")),
    # The step. The older Yes and No answers still import: Yes is Approved, No is Not started
    # (the roster's own old export held them). Never the form, a date of birth or a result.
    _t("background_check", "Background check", "choice", "profile", ("Background check",), BACKGROUND_CHECK,
       tuple(LEGACY_ANSWERS.items())),
    _t("background_check_sent_on", "Background check sent", "date", "profile", ("Background check sent",)),
    _t("background_check_submitted_on", "Background check submitted", "date", "profile", ("Background check submitted",)),
    _t("background_check_on", "Background check approved", "date", "profile",
       ("Background check date", "Background check approved")),
    _t("unit", "Unit", "unit", "unit", ("Unit", "Group")),
    _t("title", "Title", "title", "title", ("Title", "Position", "Appointment")),
    _t("staff_note", "Staff note", "text", "profile", ("Staff note",)),
    # Issued items (ISSUED_TARGETS below). A date column also takes yes or no:
    # "Badge (received when?)" is often answered "Yes" with no date.
    _t("badge_issued", "Badge issued", "issued_date", "issued", ("Badge (received when?)", "Badge received")),
    _t("badge_number", "Badge number", "text", "issued", ("Badge no", "ID card number")),
    _t("shirt_issued", "Uniform shirt issued", "issued_date", "issued",
       ("Uniform Shirt (received and when?)", "Shirt issued", "Shirt received")),
    _t("shirt_size", "Shirt size", "text", "issued", ("Shirt size",)),
    _t("vest_issued", "Vest issued", "issued_date", "issued", ("Vest received",)),
    _t("door_access", "Door access", "yesno", "issued", ("Door access (Key holder?)", "Key holder")),
    _t("door_access_issued", "Door access issued", "issued_date", "issued", ("Door access date", "Key issued")),
    _t("key", "Source key", "key", None, ("Key", "Member ID", "Record key")),
    _t("ignore", "Do not import", "ignore", None),
)}

# ========== ISSUED ITEMS ==========
# Each issued-item target fills one field of the member's current item of a
# kind (app/teams/issued_items.py): {target: (kind, field)}. field None is
# the yes/no that the item is held at all. rows.py::_issued reads them.
ISSUED_GROUP = "issued_items"
ISSUED_TARGETS = {
    "badge_issued": ("id_badge", "issued_on"),
    "badge_number": ("id_badge", "number"),
    "shirt_issued": ("uniform_shirt", "issued_on"),
    "shirt_size": ("uniform_shirt", "size"),
    "vest_issued": ("vest", "issued_on"),
    "door_access": ("door_access", None),
    "door_access_issued": ("door_access", "issued_on"),
}

# ========== TRAINING ==========
# One target per built-in course (app/teams/training_catalog.py), keyed
# "training:<course key>" and offered under "Training", with the catalog's
# aliases as headings. Built per team (rows.py::load_state) and only once the
# team has chosen its training, so a team that never chose imports exactly
# as before. A cell holds a date (completed then) or yes (completed, date
# unknown); blank and no add nothing. rows.py::_training reads them.
TRAINING_GROUP = "training"
TRAINING_PREFIX = "training:"


def training_target(course) -> Target:
    return Target(TRAINING_PREFIX + course.key, course.code, "training_date", "training",
                  (course.code, course.title, *course.aliases))


def training_course_key(target_key: str) -> str:
    return target_key[len(TRAINING_PREFIX):]


# ========== TEAM FIELDS ==========
# A team's own fields (app/teams/custom_fields.py) are targets too, one per
# active field, keyed "custom:<key>" and offered under "Team fields". They
# are built per team (rows.py::load_state) and never added to TARGETS.
CUSTOM_GROUP = "team_fields"
# A team field's kind, as the import reads a cell of it (rows.py::read_row).
CUSTOM_KINDS = {"text": "text", "choice": "choice", "yes_no": "yesno", "date": "date", "number": "number"}


def custom_target(field) -> Target:
    """The import target for one team field: its label as an alias, so a
    column headed with the label is suggested."""
    from app.teams.custom_fields import choices_of, column_key
    choices = choices_of(field)
    return Target(column_key(field), field.label, CUSTOM_KINDS[field.kind], "custom", (field.label, field.key),
                  tuple(c["code"] for c in choices), field.id, tuple(c["label"] for c in choices))


def label_for(target: Target, code: str) -> str:
    """A choice code in words: a team field's own label, else the code's."""
    if code in target.choices and target.choice_labels:
        return target.choice_labels[target.choices.index(code)]
    return choice_label(code)


# Targets whose source values need a value map when they are not recognized
# (stage: always). rows.py::needs_value_map decides per value.
MAPPED_KINDS = ("stage", "yesno", "choice", "participation", "unit")

# A record linked to an account takes these from the account, never the file.
ACCOUNT_FIELDS = ("first_name", "last_name", "callsign", "gmrs_callsign")


def normalize(text: str) -> str:
    """A heading or value compared case-insensitively, ignoring punctuation
    and spacing: "OKAY TO TEXT?" and "okay to text" are the same."""
    return re.sub(r"[\W_]+", "", text or "").casefold()


def value_key(text: str) -> str:
    """A source value as value maps key it: trimmed, inner spaces collapsed,
    case-insensitive. Punctuation counts ("S.K." is not "SK")."""
    return " ".join((text or "").split()).casefold()


def suggest_columns(headers, targets=None) -> Dict[str, str]:
    """{header: target} for headings that name a target, each target at most
    once (the first heading that names it). targets: the team's own (TARGETS
    plus its team fields, rows.py::TeamState.targets); TARGETS if left out.
    A built-in target's name wins over a team field with the same name,
    except an issued item's or a training course's: a team that made its own
    "Shirt size" or "IS-100" field before those were built in keeps getting it."""
    lookup = {}
    for target in sorted((targets or TARGETS).values(), key=lambda t: t.where in ("issued", "training")):
        if target.kind == "ignore":
            continue
        for name in (target.label, target.key, *target.aliases):
            lookup.setdefault(normalize(name), target.key)
    suggested, used = {}, set()
    for header in headers:
        target = lookup.get(normalize(header))
        if target is not None and target not in used:
            suggested[header] = target
            used.add(target)
    return suggested


def choice_label(code: str) -> str:
    return code.replace("_", " ").capitalize()


# ========== STAGE VALUE SUGGESTIONS ==========
# TEAM-ROSTER-DATA-POINTS.md section 2: Active and Reserve are stages; ISS
# (independent support station) is a participation setting on an active
# member; Silent Key is a historical disposition. Anything else is the
# importer's to say: "Inactive" could be reserve or historical, so it gets
# no suggestion.
_STAGE_SUGGESTIONS = {
    "silentkey": {"stage": "historical", "historical_disposition": "silent_key"},
    "sk": {"stage": "historical", "historical_disposition": "silent_key"},
    "former": {"stage": "historical"},
    "iss": {"stage": "active", "participation": ["home"]},
    "independentsupportstation": {"stage": "active", "participation": ["home"]},
}


def suggest_stage(value: str) -> Optional[dict]:
    key = normalize(value)
    if key in _STAGE_SUGGESTIONS:
        return dict(_STAGE_SUGGESTIONS[key])
    for stage in STAGES:
        if key == normalize(stage):
            return {"stage": stage}
    return None


@dataclass
class Mapping:
    """A batch's saved mapping (TeamImportBatch.mapping), checked by
    service.py::check_mapping before it is stored."""
    columns: Dict[str, str] = field(default_factory=dict)  # header -> target key
    key_column: Optional[str] = None
    date_format: str = "YYYY-MM-DD"  # or "M/D/YYYY", "D/M/YYYY"
    update_policy: str = "fill_blanks"  # or "update"
    value_maps: Dict[str, Dict[str, object]] = field(default_factory=dict)  # target -> {value_key: mapped}

    def to_json(self) -> dict:
        return {"columns": self.columns, "key_column": self.key_column, "date_format": self.date_format,
                "update_policy": self.update_policy, "value_maps": self.value_maps}

    @classmethod
    def from_json(cls, data: dict) -> "Mapping":
        return cls(columns=dict(data.get("columns") or {}), key_column=data.get("key_column"),
                   date_format=data.get("date_format") or "YYYY-MM-DD",
                   update_policy=data.get("update_policy") or "fill_blanks",
                   value_maps={k: dict(v) for k, v in (data.get("value_maps") or {}).items()})

    def column_for(self, target: str) -> Optional[str]:
        for header, key in self.columns.items():
            if key == target:
                return header
        return None
