"""Member stations: the ways a member can operate, and the roster's Can do
search over them (TEAM-MANAGEMENT-NOTES.md 5.9 and 5.10, M3).

A station configuration is read and changed like skills (access.SKILLS):
the member and roster staff in scope; never teammates or section
leadership. Everything a station says is reported (entered by the member or
staff): nothing here is tested or verified yet.

Unknown stays unknown. An empty band, mode or power-source list means the
member has not said, so a search never reads it as "cannot". The roster
search puts a member with no stations in a "Not stated" group instead of
dropping them, and a station whose list for an asked dimension is empty
counts as "not stated" for that dimension, not as a miss.
"""
import json

# ========== FIXED LISTS ==========
# Stored values; the app shows them as written. The order is the order shown.
STATION_KINDS = ("home", "vehicle", "portable", "deployable")
BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m", "2m", "1.25m",
         "70cm", "33cm", "23cm", "GMRS", "MURS")
MODES = ("FM voice", "SSB", "CW", "AM", "DMR", "D-STAR", "System Fusion", "P25", "Packet", "APRS", "Winlink",
         "VARA", "JS8Call", "FT8", "fldigi/NBEMS")
POWER_SOURCES = ("grid", "battery", "generator", "solar", "vehicle")
STATION_STATUSES = ("reported",)  # tested and verified arrive with station tests (5.9)

LIST_FIELDS = {"bands": BANDS, "modes": MODES, "power_sources": POWER_SOURCES}
# Every field a station edit may set, in the order history names them.
STATION_FIELDS = ("kind", "name", "bands", "modes", "max_power_watts", "power_sources", "backup_hours",
                  "antenna", "notes")


def ordered(values, allowed):
    """A chosen list in the fixed list's order, each value once. Raises
    ValueError naming the first value that is not on the list."""
    chosen = set()
    for value in values:
        if value not in allowed:
            raise ValueError(f"{value} is not a listed choice.")
        chosen.add(value)
    return [value for value in allowed if value in chosen]


def station_response(station):
    return {
        "id": station.id, "kind": station.kind, "name": station.name,
        "bands": json.loads(station.bands), "modes": json.loads(station.modes),
        "max_power_watts": station.max_power_watts, "power_sources": json.loads(station.power_sources),
        "backup_hours": station.backup_hours, "antenna": station.antenna, "notes": station.notes,
        "status": station.status, "updated_at": station.updated_at or station.created_at,
        "version": station.version,
    }


def stored_value(field, value):
    return json.dumps(value) if field in LIST_FIELDS else value


def changed_fields(station, values):
    """The fields in `values` whose stored value differs, in STATION_FIELDS order."""
    return [field for field in STATION_FIELDS
            if field in values and getattr(station, field) != stored_value(field, values[field])]


# ========== CAN DO SEARCH (5.10) ==========
# Results for one member: "match" (with the stations that matched),
# "not_stated" (the member has no stations, or what could match is unknown),
# or "no" (what they stated rules it out).

def _station_result(station, bands, modes):
    """One station against the asked bands and modes: "match", "unknown" (a
    stated list never rules it out, but an asked dimension is not stated),
    or "no"."""
    unknown = False
    for asked, stated in ((bands, station["bands"]), (modes, station["modes"])):
        if not asked:
            continue
        if not stated:
            unknown = True
        elif not set(asked) <= set(stated):
            return "no"
    return "unknown" if unknown else "match"


def match_member(stations, *, bands=(), modes=(), kinds=(), together=True):
    """(result, matched stations) for one member's stations (station_response
    dicts). together=True: one station must have every asked band and mode.
    together=False: the member's stations between them. kinds narrows the
    stations considered; a member with stations but none of those kinds is
    "no", since kind is always stated."""
    if not stations:
        return "not_stated", []
    candidates = [s for s in stations if not kinds or s["kind"] in kinds]
    if not candidates:
        return "no", []
    if together:
        results = [(_station_result(s, bands, modes), s) for s in candidates]
        matched = [s for result, s in results if result == "match"]
        if matched:
            return "match", matched
        return ("not_stated" if any(result == "unknown" for result, _ in results) else "no"), []
    # Across stations: each asked value must be on some station.
    unknown = False
    for asked, key in ((bands, "bands"), (modes, "modes")):
        if not asked:
            continue
        stated = set().union(*(s[key] for s in candidates))
        if not set(asked) <= stated:
            # A miss is unknown while some station has not stated this list.
            if any(not s[key] for s in candidates):
                unknown = True
            else:
                return "no", []
    if unknown:
        return "not_stated", []
    if not bands and not modes:
        return "match", candidates
    asked = set(bands) | set(modes)
    return "match", [s for s in candidates if asked & (set(s["bands"]) | set(s["modes"]))]
