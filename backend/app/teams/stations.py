"""Member stations: the ways a member can operate, the combinations that
work on each, the dated tests of those combinations, and the roster's
search over them (TEAM-MANAGEMENT-NOTES.md 5.9 and 5.10, M3).

Stations, combinations and tests are read and changed like skills
(access.may_see_stations and friends): the member and roster staff in scope;
never teammates or section leadership.

Unknown stays unknown. An empty band, mode or power-source list means the
member has not said, so a search never reads it as "cannot". A member with
no stations lands in "Not stated", never "Does not match", and a station
whose list for an asked part is empty counts as not stated for that part.

Combinations are what the member says works, and only that: "this exact
pairing works here". A pairing is never inferred from the station's broad
band and mode lists (a station listing 2m and 20m, FM and SSB does not show
that 2m SSB works), and a combination's absence never says "cannot": a
missing combination makes a result weaker ("Needs confirmation"), never
"Does not match". Only a stated station fact rules a station out: its kind,
a band or mode list that leaves the asked value out, its power sources, or
its maximum power.

Equipment (teams/equipment.py) is the member's list of physical items, and a
station lists the ones it uses. A station with no items is read, tested and
searched exactly as before: every key and snapshot field added here is left
out when it would be empty. A station using an out-of-service item turns a
line it would otherwise match into "needs confirmation", never "does not
match" (the same rule, not a second one).
"""
import json
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

from sqlalchemy import select

from app.teams.equipment import out_of_service, shared_lines, station_item

# ========== FIXED LISTS ==========
# Stored values; the app shows them as written. The order is the order shown.
STATION_KINDS = ("home", "vehicle", "portable", "deployable")
BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m", "2m", "1.25m",
         "70cm", "33cm", "23cm", "GMRS", "MURS")
MODES = ("FM voice", "SSB", "CW", "AM", "DMR", "D-STAR", "System Fusion", "P25", "Packet", "APRS", "Winlink",
         "VARA", "JS8Call", "FT8", "fldigi/NBEMS")
POWER_SOURCES = ("grid", "battery", "generator", "solar", "vehicle")
# Power sources that keep a station on the air when the grid is down.
BACKUP_SOURCES = ("battery", "generator", "solar", "vehicle")
STATION_STATUSES = ("reported",)  # what works is per combination, from its tests

# What a combination is for (5.9 "Capabilities are combinations"). The app
# labels them: Voice net control, Relay, Message origination and delivery,
# Winlink client, Winlink RMS gateway, Packet BBS, APRS, Other.
FUNCTIONS = ("net_control", "relay", "messages", "winlink_client", "winlink_rms", "packet_bbs", "aprs", "other")
WINLINK_FUNCTIONS = ("winlink_client", "winlink_rms")
# How a Winlink session travelled (5.9 "Demonstrated Station Readiness"): a
# Telnet success is not RF readiness, and an RF gateway success is not proof
# that direct station-to-station works. Labels: Telnet (internet), RF to a
# gateway, RF peer-to-peer.
PATHS = ("telnet", "rf_gateway", "rf_peer")
COMBINATION_FIELDS = ("band", "mode", "function", "path")
MAX_COMBINATIONS = 40

TEST_RESULTS = ("worked", "partial", "failed")
TEST_STATUSES = ("reported", "reviewed")
TEST_FIELDS = ("tested_on", "result", "path", "endpoint", "notes")
# What a test was done against, beside the combination's own fields and
# whether its band and mode were on the station's lists. A later difference
# means the combination needs a retest. Only what bears on the combination:
# adding 6m to a station does not ask its 2m FM combination for a retest,
# removing 2m does. The station's name, kind, notes and backup hours are not
# part of it either. The items the station uses are (EQUIPMENT_KEY): swapping
# the radio asks for a retest.
SETUP_STATION_FIELDS = ("max_power_watts", "power_sources", "antenna")
EQUIPMENT_KEY = "equipment"
# Snapshot keys for "the combination's band (mode) is on the station's list",
# reported as a change to the station's bands (modes) when it no longer is.
LISTED = {"band_listed": "bands", "mode_listed": "modes"}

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


def is_winlink(mode, function) -> bool:
    """A Winlink combination: its function is a Winlink one or its mode is
    Winlink. Only these carry a path."""
    return function in WINLINK_FUNCTIONS or mode == "Winlink"


def combination_problem(entry) -> Optional[str]:
    """The first rule a combination breaks, in words, or None. entry: a dict
    with band, mode, function and path."""
    if entry.get("band") not in BANDS:
        return "Choose a listed band."
    if entry.get("mode") not in MODES:
        return "Choose a listed mode."
    if entry.get("function") is not None and entry["function"] not in FUNCTIONS:
        return "Choose a listed function."
    if entry.get("path") is not None:
        if entry["path"] not in PATHS:
            return "Choose a listed path."
        if not is_winlink(entry.get("mode"), entry.get("function")):
            return "Only a Winlink combination has a path."
    return None


def combination_key(entry) -> tuple:
    return tuple(entry.get(field) for field in COMBINATION_FIELDS)


def combination_values(row) -> dict:
    return {field: getattr(row, field) for field in COMBINATION_FIELDS}


def station_response(station, items=()):
    """The station's own fields. The member page adds its combinations and
    tests (station_detail); the search adds its combinations
    (station_with_combinations). items: the equipment rows it uses, listed as
    `equipment` only when there are any."""
    base = {
        "id": station.id, "kind": station.kind, "name": station.name,
        "bands": json.loads(station.bands), "modes": json.loads(station.modes),
        "max_power_watts": station.max_power_watts, "power_sources": json.loads(station.power_sources),
        "backup_hours": station.backup_hours, "antenna": station.antenna, "notes": station.notes,
        "status": station.status, "updated_at": station.updated_at or station.created_at,
        "version": station.version,
    }
    if items:
        base[EQUIPMENT_KEY] = [station_item(item) for item in items]
    return base


def stored_value(field, value):
    return json.dumps(value) if field in LIST_FIELDS else value


def changed_fields(station, values):
    """The fields in `values` whose stored value differs, in STATION_FIELDS order."""
    return [field for field in STATION_FIELDS
            if field in values and getattr(station, field) != stored_value(field, values[field])]


# ========== TESTS AND READINESS (5.9 "Demonstrated Station Readiness") ==========
# A combination's readiness, derived from its tests at read time, newest test
# first (tested_on, then the order entered):
#   not_tested  no test of this combination
#   failed      the newest test failed (an older success stays in the history)
#   partial     the newest test partly worked
#   retest      the newest test worked, but the setup it was done on has
#               changed since (it differs from the snapshot the test stored)
#   worked      the newest test worked on the setup as it is now
# There is no expiry: no test ages out on its own (5.9: do not invent one).
#
# Why a stored snapshot and not the station's version: the version moves on
# every edit, so renaming a station or fixing a typo in its notes would ask
# for a retest. The snapshot holds only what the test was done against, and
# putting a setup back as it was brings the test back.

def setup_snapshot(station: dict, combination: dict) -> dict:
    """What a test of `combination` on `station` (a station_response dict) is
    done against."""
    snapshot = {field: station[field] for field in SETUP_STATION_FIELDS}
    # Left out with no items, so a station without them stores what it always did.
    ids = sorted(item["id"] for item in station.get(EQUIPMENT_KEY, ()))
    if ids:
        snapshot[EQUIPMENT_KEY] = ids
    snapshot.update({field: combination[field] for field in COMBINATION_FIELDS})
    snapshot["band_listed"] = combination["band"] in station["bands"]
    snapshot["mode_listed"] = combination["mode"] in station["modes"]
    return snapshot


def stored_setup(snapshot: dict) -> str:
    return json.dumps(snapshot, sort_keys=True)


def newest_first(tests):
    return sorted(tests, key=lambda t: (t.tested_on, t.id), reverse=True)


def setup_changes(stored: str, current: dict) -> list:
    """What changed since a test's stored snapshot that bears on it, as
    station or combination field names, in a fixed order. The band or mode
    leaving the station's list counts; joining it does not."""
    then = json.loads(stored)
    changed = [LISTED[key] for key in LISTED if then.get(key) and not current.get(key)]
    changed += [field for field in (*SETUP_STATION_FIELDS, EQUIPMENT_KEY, *COMBINATION_FIELDS)
                if then.get(field) != current.get(field)]
    return changed


def readiness(tests, current: dict) -> dict:
    """One combination's readiness from its tests (any order) and its current
    setup (setup_snapshot). worked_on: the newest worked test's date, also
    when a newer test failed. reviewed: a worked test reviewed by staff
    stands behind "worked", with no other result and no setup change since
    it. changed: the setup fields that differ from the newest test's."""
    tests = newest_first(tests)
    if not tests:
        return {"state": "not_tested", "worked_on": None, "reviewed": False, "last_tested_on": None, "changed": []}
    newest = tests[0]
    changed = setup_changes(newest.setup, current)
    worked = next((t for t in tests if t.result == "worked"), None)
    if newest.result != "worked":
        state = newest.result
    else:
        state = "retest" if changed else "worked"
    reviewed = False
    if state == "worked":
        for test in tests:
            if test.result != "worked" or setup_changes(test.setup, current):
                break
            if test.status == "reviewed":
                reviewed = True
                break
    return {"state": state, "worked_on": worked.tested_on if worked else None, "reviewed": reviewed,
            "last_tested_on": newest.tested_on, "changed": changed}


def test_gap(ready: dict, reviewed_only: bool) -> Optional[str]:
    """Why a combination is not demonstrated for a search, or None when it
    is: its readiness state, or "not_reviewed" when Reviewed only is asked
    and no reviewed worked test stands behind it."""
    if ready["state"] != "worked":
        return ready["state"]
    if reviewed_only and not ready["reviewed"]:
        return "not_reviewed"
    return None


# The closest gap first, when no combination is demonstrated.
GAP_ORDER = ("not_reviewed", "retest", "partial", "failed", "not_tested")


def tested_combination(test) -> dict:
    """The combination a test was done on (band, mode, function, path), from
    the test's own setup, so a removed combination's tests still say what
    they were."""
    tested = json.loads(test.setup)
    return {field: tested.get(field) for field in COMBINATION_FIELDS}


def test_response(test, *, labels, may_change):
    """One test as the member page shows it."""
    return {
        "id": test.id, "combination_id": test.combination_id, "combination": tested_combination(test),
        "tested_on": test.tested_on, "result": test.result, "path": test.path, "endpoint": test.endpoint,
        "notes": test.notes, "status": test.status, "recorded_by": labels.get(test.created_by_id),
        "reviewed_by": labels.get(test.reviewed_by_id) if test.status == "reviewed" else None,
        "reviewed_at": test.reviewed_at if test.status == "reviewed" else None,
        "may_change": may_change(test), "version": test.version,
    }


def test_problem(values, combination: dict, *, today) -> Optional[str]:
    """The first rule a test's fields break, in words, or None. values: the
    fields being set; combination: the combination tested."""
    tested_on = values.get("tested_on")
    if tested_on is not None and tested_on > today + timedelta(days=1):  # a member ahead of UTC can enter their today
        return "The date can't be in the future."
    path = values.get("path")
    if path is not None:
        if not is_winlink(combination["mode"], combination["function"]):
            return "Only a test of a Winlink combination has a path."
        if combination["path"] is not None and path != combination["path"]:
            return "This combination names a different path. Add a combination for this path to test it."
    return None


def test_details(station, test) -> dict:
    """History for a test: the station and the combination tested, and the
    result. Never the endpoint or the notes."""
    return {"station_id": station.id, "station": station.name, "test_id": test.id,
            "combination": tested_combination(test), "result": test.result}


# ========== LOADING ==========

async def load_stations(db, membership_ids) -> dict:
    """{membership id: [(station row, [combination rows], [test rows])]},
    stations and combinations in id order, in three queries whatever the
    number of members."""
    from app.models import TeamStationCombination, TeamStationConfig, TeamStationTest
    ids = list(membership_ids)
    if not ids:
        return {}
    stations = (await db.scalars(select(TeamStationConfig).where(
        TeamStationConfig.membership_id.in_(ids)).order_by(TeamStationConfig.id))).all()
    station_ids = [s.id for s in stations]
    combos, tests = {}, {}
    if station_ids:
        for row in (await db.scalars(select(TeamStationCombination).where(
                TeamStationCombination.station_id.in_(station_ids)).order_by(TeamStationCombination.id))).all():
            combos.setdefault(row.station_id, []).append(row)
        for row in (await db.scalars(select(TeamStationTest).where(
                TeamStationTest.station_id.in_(station_ids)).order_by(TeamStationTest.id))).all():
            tests.setdefault(row.station_id, []).append(row)
    found = {}
    for station in stations:
        found.setdefault(station.membership_id, []).append(
            (station, combos.get(station.id, []), tests.get(station.id, [])))
    return found


def station_with_combinations(station, combos, tests, items=()) -> dict:
    """station_response plus each combination with its readiness."""
    base = station_response(station, items)
    by_combo = {}
    for test in tests:
        by_combo.setdefault(test.combination_id, []).append(test)
    base["combinations"] = []
    for combo in combos:
        values = combination_values(combo)
        base["combinations"].append({
            "id": combo.id, **values,
            "readiness": readiness(by_combo.get(combo.id, []), setup_snapshot(base, values)),
        })
    return base


def station_detail(station, combos, tests, *, labels, may_change, items=()) -> dict:
    """The member page's station: its fields, its combinations with their
    readiness, and its tests newest first (a removed combination's tests
    included, named by what was tested)."""
    detail = station_with_combinations(station, combos, tests, items)
    detail["tests"] = [test_response(t, labels=labels, may_change=may_change) for t in newest_first(tests)]
    return detail


def station_details(rows, by_station, *, labels, may_change, only=None) -> list:
    """The member page's stations (station_detail each, from load_stations
    rows), with the items each uses and, where stations share items, the
    derived `shared` lines (equipment.shared_lines). by_station: {station id:
    [item rows]} from equipment.load_equipment. only: one station's id, when
    a route returns just that station (its lines still need the others)."""
    bases = [station_response(station, by_station.get(station.id, [])) for station, _, _ in rows]
    lines = shared_lines(bases)
    found = []
    for station, combos, tests in rows:
        if only is not None and station.id != only:
            continue
        detail = station_detail(station, combos, tests, labels=labels, may_change=may_change,
                                items=by_station.get(station.id, []))
        if station.id in lines:
            detail["shared"] = lines[station.id]
        found.append(detail)
    return found


# ========== THE LIST RULE ==========

OK, UNSTATED, MISSING = "ok", "unstated", "missing"


def list_check(stated, asked, shown=()) -> str:
    """Asked values against a stated list: OK when every asked value is on
    it (or shown by a combination), UNSTATED when the list is empty, MISSING
    when the stated list leaves one out."""
    if not asked or set(asked) <= set(stated) | set(shown):
        return OK
    return UNSTATED if not stated else MISSING


# ========== REQUIREMENT SEARCH (5.10) ==========
# Each requirement line is a set of parts that must all hold on the SAME
# station. Lines are joined by ALL or ANY. Per line and station the result is
# MATCH, CONFIRM (could match, weaker evidence) or NO (a stated fact rules it
# out); a member takes their best station per line, then the join decides.
#
# Station facts, whatever the line asks:
#   kind     always stated: another kind is NO
#   band,    on the station's list or shown by one of its combinations: ok;
#   mode     list empty: unstated; list stated without it: NO
#   power    "battery": battery is a power source; "backup": any of
#            battery, generator, solar or vehicle is, or backup hours above
#            zero. Sources stated without it, or backup hours of zero: NO.
#            Nothing stated: unstated
#   watts    maximum power at least the asked watts: ok; below: NO; not
#            stated: unstated
# Any unstated part makes the line CONFIRM, never NO.
#
# A line "asks for a combination" when it names a band and a mode together
# (a pairing), a function or a Winlink path, or when Tested only is on. Then
# only a combination on the station holding every asked part answers it:
#   - such a combination (tested and current where Tested only asks)  MATCH
#   - such a combination whose tests fall short         CONFIRM: test gap
#   - a combination holding every asked part it states, with the function
#     or path left blank                                CONFIRM: unstated
#   - none                                              CONFIRM: no_combination
#     (and lists_only too when the station's lists state both the asked
#     band and mode: only the broad lists show the pairing)
#   - none, but the station's band list has one band or its mode list one
#     mode, and both hold the asked ones, with no function, path or test
#     asked: the lists already name the pairing      MATCH: from_lists
#     (bands [2m], modes [FM voice, APRS] is "2m FM voice"; bands [2m,
#     70cm], modes [FM voice, DMR] does not say 70cm DMR works)
# A line asking no combination (a band alone, a mode alone, a kind, power,
# watts) is answered by the station's facts above, as the old Can do search
# answered from the lists.

MATCH, CONFIRM, NO = "match", "confirm", "no"
RANK = {NO: 0, CONFIRM: 1, MATCH: 2}
FIELD_ORDER = ("kind", "band", "mode", "function", "path", "power", "watts")
POWER_NEEDS = ("battery", "backup")


@dataclass(frozen=True)
class Requirement:
    """One requirement line. Every part is optional; the parts set must all
    hold on one station."""
    kinds: tuple = ()
    band: Optional[str] = None
    mode: Optional[str] = None
    function: Optional[str] = None
    path: Optional[str] = None
    power: Optional[str] = None      # "battery" or "backup"
    min_watts: Optional[float] = None

    def combination_parts(self) -> dict:
        return {field: getattr(self, field) for field in COMBINATION_FIELDS if getattr(self, field) is not None}

    def asks_combination(self, tested: bool) -> bool:
        return bool(self.band and self.mode) or self.function is not None or self.path is not None or tested

    def is_empty(self) -> bool:
        return not self.kinds and not self.combination_parts() and self.power is None and self.min_watts is None


def _power_check(station, need) -> str:
    if need is None:
        return OK
    sources, hours = station["power_sources"], station["backup_hours"]
    if need == "battery":
        has = "battery" in sources
    else:
        has = any(source in BACKUP_SOURCES for source in sources) or (hours is not None and hours > 0)
    if has:
        return OK
    return MISSING if sources or hours == 0 else UNSTATED


def _watts_check(station, minimum) -> str:
    if minimum is None:
        return OK
    if station["max_power_watts"] is None:
        return UNSTATED
    return OK if station["max_power_watts"] >= minimum else MISSING


def _evidence(station, result, *, combos=(), missing=(), unstated=(), no_combination=False, lists_only=False,
              from_lists=False, test=None, changed=()):
    return {"result": result, "station": station, "combinations": list(combos),
            "missing": [f for f in FIELD_ORDER if f in missing],
            "unstated": [f for f in FIELD_ORDER if f in unstated], "no_combination": no_combination,
            "lists_only": lists_only, "from_lists": from_lists, "test": test, "changed": list(changed),
            "equipment": []}


def _weakness(evidence) -> int:
    """How far a CONFIRM is from a match: fewer and lesser reasons first. A
    combination with a blank function or path, or one whose test falls
    short, is closer than no combination; broad lists showing the pairing
    are closer than nothing."""
    no_combination = 2 if evidence["lists_only"] else 4 if evidence["no_combination"] else 0
    # A known broken item is as far from a match as no combination at all.
    broken = 4 if evidence["equipment"] else 0
    return len(evidence["unstated"]) * 3 + no_combination + broken + (evidence["test"] is not None)


def evaluate_station(station: dict, req: Requirement, *, tested=False, reviewed=False) -> dict:
    """One station (station_with_combinations) against one line: the
    result, the combinations that answered it, and the reasons. A station
    using an out-of-service item can answer a line no better than "needs
    confirmation" (and `equipment` names the items): the app cannot know
    whether the broken item is the one the line needs. A line a stated fact
    already rules out stays "no"."""
    evidence = _station_evidence(station, req, tested=tested, reviewed=reviewed)
    broken = out_of_service(station)
    if broken and evidence["result"] != NO:
        evidence = {**evidence, "result": CONFIRM, "equipment": broken}
    return evidence


def _station_evidence(station: dict, req: Requirement, *, tested=False, reviewed=False) -> dict:
    tested = tested or reviewed
    if req.kinds and station["kind"] not in req.kinds:
        return _evidence(station, NO, missing=["kind"])
    combos = station.get("combinations", [])
    checks = {
        "band": list_check(station["bands"], [req.band] if req.band else [], [c["band"] for c in combos]),
        "mode": list_check(station["modes"], [req.mode] if req.mode else [], [c["mode"] for c in combos]),
        "power": _power_check(station, req.power),
        "watts": _watts_check(station, req.min_watts),
    }
    missing = [f for f, check in checks.items() if check == MISSING]
    if missing:
        return _evidence(station, NO, missing=missing)
    unstated = [f for f, check in checks.items() if check == UNSTATED]
    if not req.asks_combination(tested):
        return _evidence(station, CONFIRM if unstated else MATCH, unstated=unstated)

    asked = req.combination_parts()
    full, partial = [], []
    for combo in combos:
        blank = []
        for field, value in asked.items():
            if combo[field] == value:
                continue
            if combo[field] is None and field in ("function", "path"):
                blank.append(field)
                continue
            break
        else:
            (partial if blank else full).append((combo, blank))

    if full:
        used, test, changed = [c for c, _ in full], None, []
        if tested:
            ready = [c for c in used if test_gap(c["readiness"], reviewed) is None]
            if ready:
                used = ready
            else:
                closest = min(used, key=lambda c: GAP_ORDER.index(test_gap(c["readiness"], reviewed)))
                used, test, changed = [closest], test_gap(closest["readiness"], reviewed), closest["readiness"]["changed"]
        else:
            # A last test that failed is evidence against the setup, not an
            # unknown (5.10 keeps "explicitly incapable" apart from unknown),
            # so it never counts as a match even without Tested only. A
            # partial result still matches, with its chip on the record.
            working = [c for c in used if c["readiness"]["state"] != "failed"]
            if working:
                used = working
            else:
                used, test, changed = [used[0]], "failed", used[0]["readiness"]["changed"]
        return _evidence(station, CONFIRM if unstated or test else MATCH, combos=[c["id"] for c in used],
                         unstated=unstated, test=test, changed=changed)
    if partial:
        combo, blank = min(partial, key=lambda entry: len(entry[1]))
        test = test_gap(combo["readiness"], reviewed) if tested else None
        return _evidence(station, CONFIRM, combos=[combo["id"]], unstated=unstated + blank, test=test,
                         changed=combo["readiness"]["changed"] if test else [])
    # No combination shows it. The station's own lists may still state the band and mode.
    listed = bool(req.band and req.mode) and req.band in station["bands"] and req.mode in station["modes"]
    if listed and not tested and set(asked) == {"band", "mode"} and \
            (len(station["bands"]) == 1 or len(station["modes"]) == 1):
        # One band (or one mode) on the list: the lists already say which
        # pairing they mean, so this is the member's report, not an inference.
        return _evidence(station, CONFIRM if unstated else MATCH, unstated=unstated, from_lists=True)
    return _evidence(station, CONFIRM, unstated=unstated, no_combination=True, lists_only=listed,
                     test="not_tested" if tested else None)


def _line(result, evidence, reasons=None, *, missing=()):
    reasons = reasons or {}
    return {
        "result": result,
        "stations": [{"id": e["station"]["id"], "name": e["station"]["name"], "kind": e["station"]["kind"],
                      "combination_ids": e["combinations"]} for e in evidence],
        "missing": list(missing),
        "unstated": reasons.get("unstated", []), "no_combination": reasons.get("no_combination", False),
        "lists_only": reasons.get("lists_only", False), "from_lists": reasons.get("from_lists", False),
        "test": reasons.get("test"),
        "changed": reasons.get("changed", []),
        # Only when an out-of-service item was the reason, so a search with none is unchanged.
        **({"equipment": reasons["equipment"]} if reasons.get("equipment") else {}),
    }


def evaluate_line(stations, req: Requirement, *, tested=False, reviewed=False) -> dict:
    """A member's best evidence for one line over their stations (at least
    one). MATCH lists every matching station; CONFIRM the closest one (the
    first in station order on a tie); NO names the stated facts that ruled
    the stations out."""
    found = [evaluate_station(s, req, tested=tested, reviewed=reviewed) for s in stations]
    best = max(RANK[e["result"]] for e in found)
    if best == RANK[MATCH]:
        matched = [e for e in found if e["result"] == MATCH]
        # A combination or a list check outranks a pairing read from a list of one.
        firm = [e for e in matched if not e["from_lists"]]
        return _line(MATCH, firm or matched, {"from_lists": not firm})
    if best == RANK[CONFIRM]:
        closest = min((e for e in found if e["result"] == CONFIRM), key=_weakness)
        return _line(CONFIRM, [closest], closest)
    missing = {f for e in found for f in e["missing"]}
    return _line(NO, [], missing=[f for f in FIELD_ORDER if f in missing])


# Member groups, in the order the roster shows them.
GROUPS = ("matches", "needs_confirmation", "does_not_match", "not_stated")
_GROUP_OF = {MATCH: "matches", CONFIRM: "needs_confirmation", NO: "does_not_match"}


def search_member(stations, reqs, *, join="all", tested=False, reviewed=False, training=None) -> dict:
    """One member's group and reasons. stations: station_with_combinations
    dicts; reqs: Requirement lines (may be empty when only training is
    asked); join: "all" (every line) or "any" (at least one); training:
    None, or this member's training result {"result": MATCH/CONFIRM/NO, ...},
    required on top of the lines whatever the join.

    A member with no stations is "not_stated" when any line is asked, never
    "does_not_match", unless their training rules them out."""
    lines, station_result = [], MATCH
    if reqs:
        if not stations:
            station_result = None
        else:
            lines = [evaluate_line(stations, req, tested=tested, reviewed=reviewed) for req in reqs]
            pick = min if join == "all" else max
            station_result = pick((line["result"] for line in lines), key=RANK.get)
    training_result = training["result"] if training else MATCH
    if training_result == NO:
        group = "does_not_match"
    elif station_result is None:
        group = "not_stated"
    else:
        group = _GROUP_OF[min(station_result, training_result, key=RANK.get)]
    return {"group": group, "lines": lines, "training": training}
