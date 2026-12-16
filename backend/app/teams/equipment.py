"""Member equipment: the physical items a member owns and offers, and the
stations that use them (TEAM-MANAGEMENT-NOTES.md 5.9 "Personal Equipment and
Operating Configurations", roadmap M3-3).

Read and changed like stations, which are read like skills
(access.may_see_member_equipment and friends): the member and roster staff in scope;
never teammates or section leadership. The serial number is read by the member
and roster staff over the record only (access.may_see_member_equipment_serials).
Nothing here changes ownership or custody: an item is the member's, always.
It is not the team's own register (teams/assets.py).

Decided rules:
- A station lists the items it uses (many to many); a station with no items
  works exactly as before, and a member with no items sees no new field
  anywhere (every key added here is left out when it would be empty).
- What deploying costs is derived on read from the shared items, never
  stored (shared_lines): a station that goes out takes items from a home or
  vehicle station; any other pair that shares items just says so.
- Two states only: in_service and out_of_service (with an optional reason).
  A station using an out-of-service item turns a line it would otherwise
  match into "needs confirmation" (stations.evaluate_station), never "does
  not match": whether the broken item was the one the line needs is not
  something the app can know.
- A station test's setup snapshot gains the station's item ids
  (stations.setup_snapshot), so swapping an item asks for a retest. Editing
  an item in place (its make and model) is the same item, so it does not.
- History names the category and the make and model, never the serial, the
  note or the reason.
"""
from sqlalchemy import select

# ========== FIXED LISTS ==========
# Stored values, in the order the app shows them.
CATEGORIES = ("radio", "computer", "interface", "antenna", "mast", "feed_line", "battery", "power_supply", "other")
STATUSES = ("in_service", "out_of_service")
# Every field an edit may set, in the order history names them.
EQUIPMENT_FIELDS = ("category", "make_model", "serial", "note", "status", "out_of_service_reason")
# A station that goes out, and the stations it takes items from or leaves bare.
DEPLOYABLE_KINDS = ("portable", "deployable")
FIXED_KINDS = ("home", "vehicle")
MAX_EQUIPMENT = 100  # items on one member's list


def equipment_problem(values):
    """The first rule an item's fields (after the change) break, in words, or
    None. values: a dict with category, make_model, status and
    out_of_service_reason."""
    if values.get("category") not in CATEGORIES:
        return "Choose a listed category."
    if not values.get("make_model"):
        return "Enter the make and model, or a short description."
    if values.get("status") not in STATUSES:
        return "Choose a listed status."
    if values.get("out_of_service_reason") and values["status"] != "out_of_service":
        return "A reason goes with an out-of-service item only."
    return None


def equipment_values(row) -> dict:
    return {field: getattr(row, field) for field in EQUIPMENT_FIELDS}


def changed_equipment_fields(row, values):
    """The fields in `values` whose stored value differs, in EQUIPMENT_FIELDS order."""
    return [f for f in EQUIPMENT_FIELDS if f in values and getattr(row, f) != values[f]]


def equipment_response(row, *, serial: bool, used_by=()):
    """One item as the member page and the equipment routes show it. The
    serial is left out unless this viewer may read it. used_by: [{id, name}],
    the member's stations that use it (always the member's own, in station
    order)."""
    result = {
        "id": row.id, "category": row.category, "make_model": row.make_model, "note": row.note,
        "status": row.status, "out_of_service_reason": row.out_of_service_reason,
        "confirmed_on": row.confirmed_on, "updated_at": row.updated_at or row.created_at,
        "version": row.version, "used_by": list(used_by),
    }
    if serial:
        result["serial"] = row.serial
    return result


def station_item(row) -> dict:
    """An item as a station lists it: what the station card shows, never the
    serial or the note."""
    return {"id": row.id, "category": row.category, "make_model": row.make_model, "status": row.status,
            "out_of_service_reason": row.out_of_service_reason}


def history_details(row, **extra) -> dict:
    """History for an item: its category and make and model, never the
    serial, the note or the reason."""
    return {"item_id": row.id, "category": row.category, "make_model": row.make_model, **extra}


# ========== LOADING ==========

async def load_equipment(db, membership_ids):
    """({membership id: [item rows]}, {station id: [item rows]}) for these
    members, items in id order, in two queries whatever the number of
    members. A station's items are those of its own member, by construction
    (the station routes refuse another member's id)."""
    from app.models import TeamMemberEquipment, TeamStationConfig, TeamStationEquipment
    ids = list(membership_ids)
    if not ids:
        return {}, {}
    items = (await db.scalars(select(TeamMemberEquipment).where(
        TeamMemberEquipment.membership_id.in_(ids)).order_by(TeamMemberEquipment.id))).all()
    by_member, by_id = {}, {}
    for item in items:
        by_member.setdefault(item.membership_id, []).append(item)
        by_id[item.id] = item
    by_station = {}
    if items:
        links = (await db.execute(
            select(TeamStationEquipment.station_id, TeamStationEquipment.equipment_id)
            .join(TeamStationConfig, TeamStationConfig.id == TeamStationEquipment.station_id)
            .where(TeamStationConfig.membership_id.in_(ids)).order_by(TeamStationEquipment.equipment_id))).all()
        for station_id, equipment_id in links:
            if equipment_id in by_id:
                by_station.setdefault(station_id, []).append(by_id[equipment_id])
    return by_member, by_station


def used_by_map(stations, by_station) -> dict:
    """{item id: [{id, name} of each station using it]} for one member's
    stations (station rows, in id order)."""
    used = {}
    for station in stations:
        for item in by_station.get(station.id, []):
            used.setdefault(item.id, []).append({"id": station.id, "name": station.name})
    return used


# ========== WHAT DEPLOYING COSTS ==========

def shared_lines(stations) -> dict:
    """{station id: {"taken_from": [...], "used_by": [...], "also_used_by":
    [...]}} for stations that share items, derived from their item lists
    (never stored). stations: dicts with id, name, kind and equipment
    (station_response); a station with no shared item gets no entry. Every
    entry has all three lists, empty where they do not apply.

    taken_from, on a portable or deployable station: for each home or vehicle
    station it shares items with, {station_id, station, kind, items}, the
    items' make and model in the station's item order. "Taken from Home
    station: FT-991A, laptop".
    used_by, on a home or vehicle station: for each portable or deployable
    station that shares items with it, the same shape. "Used by Go kit:
    FT-991A. While the Go kit is out, this station is without it." Only this
    pair says the station is without the items: going out takes them.
    also_used_by, on both stations of any other pair that shares items (a
    home station and a vehicle that trade a radio, two kits that share an
    antenna), the same shape, in both directions. "Also used by Truck:
    FT-991A." Nothing says whether either one takes the item away."""
    found = {}

    def line(owner, other):
        mine = {item["id"] for item in owner.get("equipment", [])}
        both = [item["make_model"] for item in other.get("equipment", []) if item["id"] in mine]
        if not both:
            return None
        return {"station_id": other["id"], "station": other["name"], "kind": other["kind"], "items": both}

    for owner in stations:
        for other in stations:
            if other["id"] == owner["id"]:
                continue
            entry = line(owner, other)
            if entry is None:
                continue
            out, fixed = owner["kind"] in DEPLOYABLE_KINDS, owner["kind"] in FIXED_KINDS
            other_out, other_fixed = other["kind"] in DEPLOYABLE_KINDS, other["kind"] in FIXED_KINDS
            if out and other_fixed:
                key = "taken_from"
            elif fixed and other_out:
                key = "used_by"
            else:
                key = "also_used_by"
            found.setdefault(owner["id"], {"taken_from": [], "used_by": [], "also_used_by": []})[key].append(entry)
    return found


def out_of_service(station: dict) -> list:
    """The make and model of each out-of-service item a station uses, in id order."""
    return [item["make_model"] for item in station.get("equipment", []) if item["status"] == "out_of_service"]
