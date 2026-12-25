"""Named locations: the places a team supports or works from (TEAM-MANAGEMENT-
NOTES.md 5.6 "Named locations"; TEAM-ROSTER-DATA-POINTS.md section 5).

Who reads and changes them is in access.py (may_see_locations,
may_see_location_details, may_manage_locations); routers/teams_locations.py is
the only writer, and routers/teams_assets.py reads the list to name an item's
usual place.

Decided rules (Brad, 2026-12-16):
- A published list of possible shelters sends people to closed ones
  (Cumberland County EMA, 2026-10-21). A member reads only the supported
  locations, by name, type and what works by radio from them (site_radio.py);
  every address, coordinate, note and detail,
  and every location the team does not staff, is for team staff. Coverage
  may show a supported location at a rounded position, without the original
  coordinate text (coverage.py, 2026-12-24).
- A name is unique within the team, compared with case folded and archived
  rows counted, so a restored location can never collide with a new one.
- An import never changes a location that already has the name: it is
  listed as "already on the list" and skipped, and a name used twice in the
  file keeps its first row.
- An equipment item's usual place is a location or free text, never both.
  An archived location stays on the items that already have it and cannot be
  picked for another.
- The free text already on equipment is not converted to locations: the
  design forbids matching places by their text.
- History rows name the location and the fields changed, never a value.
"""
import json
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select

from app.teams import site_radio

# ========== FIXED LISTS ==========
# Stored values, in the order the app shows them (frontend/src/utils/teamLocations.ts).
LOCATION_TYPES = ("eoc", "ema_office", "shelter", "pod", "staging", "hospital", "fire_station",
                  "warming_cooling", "repeater_site", "other")
LOCATION_FIELDS = ("name", "location_type", "address", "coordinates", "notes", "details", "is_supported",
                   "backup_power", "radio_position", "antenna_options", "installed_radio",
                   "radio_capabilities", "shares_station")
# Setting up a radio there. Staff only, as the notes are.
RADIO_FIELDS = ("backup_power", "radio_position", "antenna_options", "installed_radio")
# One import, and one team's whole list, are capped so a hostile or mistaken file stays bounded.
MAX_IMPORT_ROWS = 500
MAX_TEAM_LOCATIONS = 1000

NAME_TAKEN = "A location with that name is already on the list."
NAME_TAKEN_ARCHIVED = "A location with that name is archived. Restore it, or choose another name."
LIST_FULL = f"A team can list at most {MAX_TEAM_LOCATIONS} locations. Archive some before adding more."


def now():
    return datetime.now(timezone.utc)


# ========== READS ==========

async def team_locations(db, team_id) -> dict:
    """Every location of the team, archived included, by id."""
    from app.models import TeamLocation
    rows = (await db.scalars(select(TeamLocation).where(TeamLocation.team_id == team_id))).all()
    return {row.id: row for row in rows}


def sort_key(location):
    return (location.archived_at is not None, location.name.casefold(), location.id)


def member_can_read(location) -> bool:
    """What a member (no grant on the team) may be told exists."""
    return bool(location.is_supported) and location.archived_at is None


def parse_details(location) -> dict | None:
    if not location.details:
        return None
    try:
        value = json.loads(location.details)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


# ========== RESPONSES ==========

def location_response(location, *, details: bool) -> dict:
    """One location as the list sends it. details: whether this viewer reads
    the address, coordinates, notes and extra columns
    (access.may_see_location_details)."""
    return {
        "id": location.id, "name": location.name, "location_type": location.location_type,
        "is_supported": bool(location.is_supported), "archived": location.archived_at is not None,
        "radio_capabilities": site_radio.read_lines(location.radio_capabilities),
        "shares_station": location.shares_station,
        "address": location.address if details else None,
        "coordinates": location.coordinates if details else None,
        "notes": location.notes if details else None,
        "details": parse_details(location) if details else None,
        **{field: getattr(location, field) if details else None for field in RADIO_FIELDS},
        "created_at": location.created_at if details else None,
        "updated_at": location.updated_at if details else None,
        "version": location.version,
    }


def choice_list(locations) -> list[dict]:
    """The places an equipment item may be kept at: not archived, by name."""
    return [{"id": loc.id, "name": loc.name, "location_type": loc.location_type}
            for loc in sorted(locations.values(), key=sort_key) if loc.archived_at is None]


# ========== HISTORY DETAILS ==========
# Names only: never an address, a coordinate, a note or an extra column.

def location_details(location, **extra) -> dict:
    return {"location_id": location.id, "name": location.name, **extra}


# ========== CHECKS ==========

def find_by_name(locations, name, *, except_id=None):
    key = name.strip().casefold()
    return next((loc for loc in locations.values() if loc.id != except_id and loc.name.casefold() == key), None)


def check_name(locations, name, *, except_id=None):
    taken = find_by_name(locations, name, except_id=except_id)
    if taken is not None:
        raise HTTPException(400, NAME_TAKEN_ARCHIVED if taken.archived_at is not None else NAME_TAKEN)


def check_room(locations, adding: int = 1):
    if len(locations) + adding > MAX_TEAM_LOCATIONS:
        raise HTTPException(400, LIST_FULL)


def check_asset_location(locations, location_id, current_id=None):
    """The location an item is being pointed at is on this team's list (a
    location of another team looks the same as a missing one) and is not
    archived. An item that already has an archived location may keep it."""
    if location_id is None or location_id == current_id:
        return
    location = locations.get(location_id)
    if location is None:
        raise HTTPException(400, "Choose a location from this team's list.")
    if location.archived_at is not None:
        raise HTTPException(400, f"{location.name} is archived. Choose a location that is in use.")


def settle_usual_place(values: dict, item=None):
    """An item's usual place is a location or free text. When one is being set
    and the other is not sent, the other is cleared; both sent at once is
    refused. `values` is the create or update payload; item is the row being
    changed (None on create). Changes `values` in place."""
    text, ident = values.get("usual_location"), values.get("usual_location_id")
    if text and ident is not None:
        raise HTTPException(400, "Choose a location from the list or type another place, not both.")
    if ident is not None and "usual_location" not in values:
        values["usual_location"] = None
    elif text and "usual_location_id" not in values and (item is None or item.usual_location_id is not None):
        values["usual_location_id"] = None


# ========== WRITES ==========
# Each adds to the caller's transaction. The caller checks permission and
# versions first, and writes the history row.

def new_location(team_id, data, actor):
    """data: schemas.TeamLocationCreate. Every way of adding one ends here."""
    from app.models import TeamLocation
    values = {field: _stored(field, value) for field, value in field_values(data).items()}
    return TeamLocation(team_id=team_id, **values, created_at=now(), created_by_id=actor.id, version=1)


def touch(row, actor):
    row.version += 1
    row.updated_at = now()
    row.updated_by_id = actor.id


def field_values(data, **dump) -> dict:
    """The fields of a TeamLocationCreate or Update (dump: model_dump's own
    arguments), the name trimmed and the radio lines whole, with dates as text."""
    values = data.model_dump(**dump)
    if "name" in values:
        values["name"] = values["name"].strip()
    if values.get("radio_capabilities"):
        values["radio_capabilities"] = [line.model_dump(mode="json") for line in data.radio_capabilities]
    return values


def _stored(field, value):
    if field == "radio_capabilities":
        return site_radio.stored(value)
    return json.dumps(value) if field == "details" and value is not None else value


def _current(row, field):
    if field == "radio_capabilities":
        return site_radio.read_lines(row.radio_capabilities) or None
    return parse_details(row) if field == "details" else getattr(row, field)


def apply_changes(row, values) -> list[str]:
    """Write the fields in `values` that differ; return their names."""
    if "radio_capabilities" in values:  # an empty list is nothing stated
        values = {**values, "radio_capabilities": values["radio_capabilities"] or None}
    changed = [f for f in LOCATION_FIELDS if f in values and _current(row, f) != values[f]]
    for field in changed:
        setattr(row, field, _stored(field, values[field]))
    return changed


# ========== IMPORT ==========

def plan_import(locations, items) -> list[tuple]:
    """[(item, status)] for each row of an agency's list, in file order:
    new, already_on_list (the name is on the team's list, archived or not) or
    repeated (the name appeared earlier in the file)."""
    seen, plan = set(), []
    for item in items:
        key = item.name.strip().casefold()
        if key in seen:
            plan.append((item, "repeated"))
            continue
        seen.add(key)
        plan.append((item, "already_on_list" if find_by_name(locations, item.name) is not None else "new"))
    return plan
