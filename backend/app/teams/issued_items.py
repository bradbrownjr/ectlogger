"""Issued items: what the team issued to a member (TEAM-ROSTER-DATA-POINTS.md
sections 2 to 4: door access, the uniform shirt, the badge, the CERT kit,
vest and helmet, an ID card).

A custody record, built in so a team administrator never has to make team
fields for these. Who reads and changes them is in access.py
(may_see_issued_items, may_see_issued_item_notes, may_manage_issued_items).

Decided rules:
- An unknown issue date stays unknown: nothing fills one in, for any path.
- An item with a return date is returned. Its row stays, as the record of
  what was issued; Remove is for an item recorded by mistake.
- number is a badge or card number, never a door code (hub section 8).
- History rows name the kind only, never the size, number or note.
- Retention keeps issued items and their notes: they are a custody record,
  and the retention rules clear only a former member's contact details.

A hand edit (routers/teams_issued_items.py) and a roster import
(imports/rows.py, imports/service.py) write through the same functions here.
"""
from datetime import timedelta


# ========== FIXED LISTS ==========
# Stored values, in the order the app shows them.
ISSUED_KINDS = ("id_badge", "uniform_shirt", "vest", "helmet", "door_access", "kit", "other")
KIND_LABELS = {
    "id_badge": "ID badge", "uniform_shirt": "Uniform shirt", "vest": "Safety vest", "helmet": "Helmet",
    "door_access": "Door access", "kit": "Team kit", "other": "Other",
}
SIZED_KINDS = ("uniform_shirt", "vest", "helmet")
NUMBERED_KINDS = ("id_badge", "door_access")
# Offered as a list on the form; any other short text is accepted too.
SIZES = ("XS", "S", "M", "L", "XL", "2XL", "3XL", "4XL")
# Every field an edit may set, in the order history and the import name them.
ITEM_FIELDS = ("name", "size", "number", "issued_on", "returned_on", "note")
MAX_NAME, MAX_SIZE, MAX_NUMBER, MAX_NOTE = 60, 20, 40, 500


def item_problem(kind, values) -> str | None:
    """The first rule `values` (an item's fields after the change) breaks,
    in words, or None. The same rules for a hand edit and an import."""
    if kind not in ISSUED_KINDS:
        return "Choose a listed item."
    if kind == "other" and not values.get("name"):
        return "Enter what the item is."
    if values.get("size") and kind not in SIZED_KINDS:
        return "A size goes with a shirt, vest or helmet only."
    if values.get("number") and kind not in NUMBERED_KINDS:
        return "A number goes with an ID badge or door access only."
    issued, returned = values.get("issued_on"), values.get("returned_on")
    from app.teams.review import today_utc
    latest = today_utc() + timedelta(days=1)  # a lead ahead of UTC can still enter their own today
    if (issued and issued > latest) or (returned and returned > latest):
        return "The date can't be in the future."
    if issued and returned and returned < issued:
        return "The return date is before the issue date."
    return None


def item_values(item) -> dict:
    return {field: getattr(item, field) for field in ITEM_FIELDS}


def item_response(item, *, notes: bool) -> dict:
    """One item as the member page and the own-record download send it.
    notes: whether this viewer reads the staff note (access.may_see_issued_item_notes)."""
    result = {
        "id": item.id, "kind": item.kind, "name": item.name, "size": item.size, "number": item.number,
        "issued_on": item.issued_on, "returned_on": item.returned_on, "version": item.version,
    }
    if notes:
        result["note"] = item.note
    return result


def is_current(item) -> bool:
    return item.returned_on is None


def current_of_kind(items, kind):
    """The member's current (not returned) item of `kind` an import updates:
    the first one recorded. A second one added by hand is left alone."""
    return next((i for i in sorted(items, key=lambda i: i.id) if i.kind == kind and is_current(i)), None)


# ========== EXPORT CELLS ==========

def export_text(item) -> str:
    """One item in a roster export cell: "L, issued 2026-03-04"."""
    parts = [p for p in (item.name, item.size, f"No. {item.number}" if item.number else None) if p]
    parts.append(f"issued {item.issued_on.isoformat()}" if item.issued_on else "issue date unknown")
    return ", ".join(parts)


# ========== WRITES ==========
# Each adds to the caller's transaction and moves the record's version, so
# an open page or an import preview sees the record changed.
# The caller writes the history row (history_details: the kind, never a
# value), and checks permission, the record's version and item_problem first.

def _touch(membership, actor):
    from app.teams.members import bump_membership  # members.py imports this module
    bump_membership(membership, actor)


def add_item(db, membership, kind, values, actor, now):
    from app.models import TeamIssuedItem
    item = TeamIssuedItem(membership_id=membership.id, kind=kind, created_at=now, created_by_id=actor.id, version=1)
    for field in ITEM_FIELDS:
        if field in values:
            setattr(item, field, values[field])
    db.add(item)
    _touch(membership, actor)
    return item


def history_details(item, how=None) -> dict:
    details = {"item_id": item.id, "kind": item.kind}
    if how:
        details["how"] = how
    return details


def change_item(db, membership, item, values, actor, now):
    """Write the fields in `values` that differ. Returns the changed field
    names; nothing is written when none differ."""
    changed = [f for f in ITEM_FIELDS if f in values and getattr(item, f) != values[f]]
    if not changed:
        return []
    for field in changed:
        setattr(item, field, values[field])
    item.version += 1
    item.updated_at, item.updated_by_id = now, actor.id
    _touch(membership, actor)
    return changed
