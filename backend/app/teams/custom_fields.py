"""Team fields (TEAM-MANAGEMENT-NOTES.md 5.11, last paragraph): a team's own
typed fields for local facts (door access, IaR account, shirt issued,
apparel size), their values on each record, and the checks both go through.

Who reads or writes a value is decided in app/teams/access.py
(custom_field_read, custom_field_write) and nowhere here. This module checks
values, loads definitions and values, and writes values; the callers
(routers/teams_custom_fields.py, routers/teams_members.py,
routers/teams_export.py, app/teams/imports/) apply the rules.

Unknown is not false (section 10): no value row means unknown, and a yes/no
field is three-state (yes, no, unknown). Nothing here defaults a value.
"""
import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Dict, Iterable, List, Optional

from sqlalchemy import delete, func, select

from app.models import TeamCustomField, TeamCustomValue, TeamHistory, TeamMembership
from app.teams import access as A

KINDS = ("text", "choice", "yes_no", "date", "number")
AUDIENCES = ("staff", "member", "team")
EDITORS = ("staff", "member")
MAX_FIELDS = 30  # unarchived fields per team
MAX_CHOICES = 50
MAX_TEXT = 500
MAX_DIGITS = 15  # significant digits in a number
KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
CODE_PATTERN = re.compile(r"^[a-z0-9_]{1,40}$")
NUMBER_PATTERN = re.compile(r"^-?\d+(\.\d+)?$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# A team field's column and import target key: "custom:<key>". The prefix
# keeps a team's key from ever naming a built-in field.
PREFIX = "custom:"
YES_NO_DISPLAY = {"yes": "Yes", "no": "No"}


def now():
    return datetime.now(timezone.utc)


def column_key(field) -> str:
    return PREFIX + field.key


def choices_of(field) -> List[dict]:
    return json.loads(field.choices or "[]")


def slug(label: str) -> str:
    """A key made from a label: "Door access?" becomes "door_access"."""
    text = re.sub(r"[^a-z0-9]+", "_", (label or "").casefold()).strip("_")[:40].rstrip("_")
    if not text or not text[0].isalpha():
        text = ("field_" + text)[:40].rstrip("_")
    return text


# ========== VALUES ==========

def parse_value(field, value) -> str:
    """The canonical text stored for `value` in `field`, or ValueError with a
    plain message that never repeats the value. None is not accepted here:
    the caller treats it as clearing the value.

    text: trimmed, 1 to 500 characters. choice: a current code. yes_no:
    "yes" or "no" (true or false accepted). date: YYYY-MM-DD only. number:
    a finite decimal, at most 15 significant digits, written plainly (no
    thousands separators or exponent are guessed)."""
    kind = field.kind
    if kind == "text":
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Enter some text, or clear the value.")
        text = value.strip()
        if len(text) > MAX_TEXT:
            raise ValueError(f"Enter up to {MAX_TEXT} characters.")
        return text
    if kind == "choice":
        codes = [c["code"] for c in choices_of(field)]
        if not isinstance(value, str) or value not in codes:
            raise ValueError("Choose a listed value.")
        return value
    if kind == "yes_no":
        if value is True or value == "yes":
            return "yes"
        if value is False or value == "no":
            return "no"
        raise ValueError("Choose yes or no, or clear the value.")
    if kind == "date":
        if isinstance(value, date) and not isinstance(value, datetime):
            return value.isoformat()
        if not isinstance(value, str) or not DATE_PATTERN.match(value):
            raise ValueError("Enter a date like 2026-12-08.")
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            raise ValueError("Enter a real date.") from None
    if kind == "number":
        if isinstance(value, bool):
            raise ValueError("Enter a number.")
        if isinstance(value, (int, float)):
            value = repr(value) if isinstance(value, float) else str(value)
        if not isinstance(value, str) or not NUMBER_PATTERN.match(value.strip()):
            raise ValueError("Enter a number, like 12 or 3.5, with no commas.")
        try:
            number = Decimal(value.strip())
        except InvalidOperation:
            raise ValueError("Enter a number, like 12 or 3.5, with no commas.") from None
        if not number.is_finite() or len(number.as_tuple().digits) > MAX_DIGITS:
            raise ValueError(f"Enter a number of up to {MAX_DIGITS} digits.")
        text = format(number, "f")
        return "0" if text in ("-0", "") else text
    raise ValueError("This field cannot hold a value.")


def display(field, value: Optional[str]) -> Optional[str]:
    """A stored value in the words the record shows: a choice's label,
    "Yes" or "No"; anything else as stored. None stays None (unknown)."""
    if value is None:
        return None
    if field.kind == "choice":
        return next((c["label"] for c in choices_of(field) if c["code"] == value), value)
    if field.kind == "yes_no":
        return YES_NO_DISPLAY.get(value, value)
    return value


# ========== LOADING ==========

async def load_fields(db, team_id) -> List[TeamCustomField]:
    """Every field of the team, archived included, in display order: active
    fields by sort order, then archived ones."""
    return list((await db.scalars(select(TeamCustomField).where(TeamCustomField.team_id == team_id).order_by(
        TeamCustomField.archived_at.is_not(None), TeamCustomField.sort_order, TeamCustomField.id))).all())


async def load_values(db, membership_ids: Iterable[int]) -> Dict[int, Dict[int, TeamCustomValue]]:
    """{membership id: {field id: value row}} for the given records."""
    ids = list(membership_ids)
    found: Dict[int, Dict[int, TeamCustomValue]] = {}
    if not ids:
        return found
    for row in (await db.scalars(select(TeamCustomValue).where(TeamCustomValue.membership_id.in_(ids)))).all():
        found.setdefault(row.membership_id, {})[row.field_id] = row
    return found


async def load_team_values(db, team_id) -> Dict[int, Dict[int, TeamCustomValue]]:
    """{membership id: {field id: value row}} for every record on the team."""
    found: Dict[int, Dict[int, TeamCustomValue]] = {}
    rows = await db.scalars(select(TeamCustomValue).join(
        TeamMembership, TeamMembership.id == TeamCustomValue.membership_id).where(TeamMembership.team_id == team_id))
    for row in rows.all():
        found.setdefault(row.membership_id, {})[row.field_id] = row
    return found


async def field_in_use(db, field_id) -> bool:
    return await db.scalar(select(TeamCustomValue.id).where(TeamCustomValue.field_id == field_id).limit(1)) is not None


async def fields_in_use(db, field_ids) -> set:
    ids = list(field_ids)
    if not ids:
        return set()
    return set((await db.scalars(select(TeamCustomValue.field_id).where(
        TeamCustomValue.field_id.in_(ids)).distinct())).all())


async def codes_in_use(db, field_id) -> set:
    return set((await db.scalars(select(TeamCustomValue.value).where(
        TeamCustomValue.field_id == field_id).distinct())).all())


async def active_count(db, team_id) -> int:
    return await db.scalar(select(func.count(TeamCustomField.id)).where(
        TeamCustomField.team_id == team_id, TeamCustomField.archived_at.is_(None)))


async def key_was_used(db, team_id, key) -> bool:
    """A key is never reused: one held by a field now, or by one removed
    before (its custom_field.removed history row keeps the key)."""
    if await db.scalar(select(TeamCustomField.id).where(
            TeamCustomField.team_id == team_id, TeamCustomField.key == key).limit(1)) is not None:
        return True
    for details in (await db.scalars(select(TeamHistory.details).where(
            TeamHistory.team_id == team_id, TeamHistory.action == "custom_field.removed"))).all():
        if details and json.loads(details).get("key") == key:
            return True
    return False


# ========== THE RECORD'S VALUES ==========

def record_values(access, target, fields, values: Dict[int, TeamCustomValue]) -> List[dict]:
    """[{field_id, key, label, help, kind, value, display, archived,
    contact_detail, editable, choices?}] for the fields this viewer reads on record t
    (access.custom_field_read), in display order. Unknown is value null. An
    editable choice field carries its choices, for the form."""
    result = []
    for field in fields:
        if not A.custom_field_read(access, target, field):
            continue
        row = values.get(field.id)
        value = row.value if row is not None else None
        editable = A.custom_field_write(access, target, field)
        item = {"field_id": field.id, "key": field.key, "label": field.label, "help": field.help,
                "kind": field.kind, "value": value, "display": display(field, value),
                "archived": field.archived_at is not None, "contact_detail": bool(field.contact_detail),
                "editable": editable}
        if editable and field.kind == "choice":
            item["choices"] = choices_of(field)
        result.append(item)
    return result


async def apply_values(db, membership_id, existing: Dict[int, TeamCustomValue],
                       values: Dict[int, Optional[str]], actor) -> List[int]:
    """Write each changed value of `values` ({field id: canonical text or
    None to clear}) on one record. Returns the field ids that changed. Adds
    to the caller's transaction and takes no profile version: the caller
    does (members.py::write_profile_fields), so one edit takes one."""
    changed = []
    for field_id, value in values.items():
        row = existing.get(field_id)
        if value is None:
            if row is not None:
                await db.delete(row)
                existing.pop(field_id, None)
                changed.append(field_id)
            continue
        if row is None:
            row = TeamCustomValue(membership_id=membership_id, field_id=field_id, value=value,
                                  updated_by_id=actor.id if actor else None, updated_at=now())
            db.add(row)
            existing[field_id] = row
            changed.append(field_id)
        elif row.value != value:
            row.value, row.updated_by_id, row.updated_at = value, actor.id if actor else None, now()
            changed.append(field_id)
    return changed


def _contact_fields():
    return select(TeamCustomField.id).where(TeamCustomField.contact_detail.is_(True))


async def has_contact_values(db, membership_id) -> bool:
    """Whether the record holds a value of a field marked contact_detail."""
    return await db.scalar(select(TeamCustomValue.id).where(
        TeamCustomValue.membership_id == membership_id, TeamCustomValue.field_id.in_(_contact_fields()),
    ).limit(1)) is not None


async def clear_contact_values(db, membership_id) -> None:
    """Delete the record's values of fields marked contact_detail, archived
    ones included, with the other contact details
    (retention.py::clear_contact_details). Other fields' values stay, like
    skills."""
    await db.execute(delete(TeamCustomValue).where(
        TeamCustomValue.membership_id == membership_id, TeamCustomValue.field_id.in_(_contact_fields())))
