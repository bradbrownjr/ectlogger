"""Member stations (home, vehicle, portable, deployable), their combinations
and station tests, and the roster's station search (TEAM-MANAGEMENT-NOTES.md
5.9, 5.10; app/teams/stations.py).

Read and changed like skills (access.may_see_stations and friends): the
member on their own record and roster staff over it. The member page lists
a record's stations (members.py::member_response); these routes add, change
and remove one, its combinations (inside the station edit, at the station's
version) and its tests, and search the roster.

History rows name the fields changed, never their values; a test's history
names the station and the combination tested and the result, never the
endpoint or the notes.

A station's items (item_ids, the whole list) are the member's own equipment
(routers/teams_equipment.py); the station read lists them and the lines
derived from the ones it shares (teams/equipment.py).
"""
from fastapi import APIRouter, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy import delete, select, update

from app import schemas as S
from app.models import (
    TeamMemberEquipment, TeamStationCombination, TeamStationConfig, TeamStationEquipment, TeamStationTest,
)
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.routers.teams_members import _member
from app.teams import access as A
from app.teams import training as T
from app.teams.equipment import load_equipment
from app.teams.history import record_team_history
from app.teams.members import check_version, load_team_targets, now, require_member_rule
from app.teams.review import today_utc
from app.teams.stations import (
    COMBINATION_FIELDS, CONFIRM, MATCH, NO, STATION_FIELDS, TEST_FIELDS, Requirement, changed_fields,
    combination_key, combination_problem, combination_values, load_stations, search_member, setup_snapshot,
    station_details, station_response, station_with_combinations, stored_setup, stored_value, test_details,
    test_problem, tested_combination,
)

router = APIRouter()

NOT_ON_STATION = "A combination is not on this station."
NOT_ON_LIST = "An item is not on this member's equipment list."
# The station routes send what the station has: a field that would be empty
# (equipment, shared) is left out, so a station with no items reads as before.
STATION = dict(response_model=S.TeamStationResponse, response_model_exclude_unset=True)


async def _record(db, team_id, membership_id, user, *, write=False):
    team, access, member, _, _, target = await _member(db, team_id, membership_id, user, write=write)
    return team, access, member, target


async def _writable(db, team_id, membership_id, user):
    """The record, if this viewer may change its stations; 403 otherwise."""
    team, access, member, target = await _record(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_change_stations)
    return team, access, member, target


async def _station(db, member, station_id):
    station = await db.scalar(select(TeamStationConfig).where(
        TeamStationConfig.id == station_id, TeamStationConfig.membership_id == member.id))
    if station is None:
        raise HTTPException(404, "Station not found.")
    return station


async def _test(db, station, test_id):
    test = await db.scalar(select(TeamStationTest).where(
        TeamStationTest.id == test_id, TeamStationTest.station_id == station.id))
    if test is None:
        raise HTTPException(404, "Test not found.")
    return test


async def _detail(db, access, target, station):
    """The station as the member page shows it, for this viewer."""
    rows = (await load_stations(db, [station.membership_id])).get(station.membership_id, [])
    _, by_station = await load_equipment(db, [station.membership_id])
    _, _, tests = next(row for row in rows if row[0].id == station.id)
    labels = await T.account_labels(db, [t.created_by_id for t in tests] + [t.reviewed_by_id for t in tests])
    return station_details(rows, by_station, labels=labels, only=station.id,
                           may_change=lambda test: A.may_change_station_test(access, target, test))[0]


# ========== ITEMS (item_ids on the station) ==========

async def _check_items(db, member, item_ids) -> list:
    """The ids as a list of each once, in the order sent; 422 when any is not
    on this member's own equipment list (another member's, or none)."""
    ids = list(dict.fromkeys(item_ids))
    if ids:
        found = set((await db.scalars(select(TeamMemberEquipment.id).where(
            TeamMemberEquipment.membership_id == member.id, TeamMemberEquipment.id.in_(ids)))).all())
        if found != set(ids):
            raise HTTPException(422, NOT_ON_LIST)
    return ids


async def _apply_items(db, station, ids) -> bool:
    """Make the station's items `ids` (checked by _check_items): link the new
    ones, unlink those left out. True when anything changed."""
    links = (await db.scalars(select(TeamStationEquipment).where(
        TeamStationEquipment.station_id == station.id))).all()
    have = {link.equipment_id: link for link in links}
    changed = False
    for item_id in ids:
        if item_id not in have:
            db.add(TeamStationEquipment(station_id=station.id, equipment_id=item_id))
            changed = True
    for item_id, link in have.items():
        if item_id not in ids:
            await db.delete(link)
            changed = True
    return changed


# ========== COMBINATIONS (inside the station edit) ==========

def _check_combinations(incoming, existing_ids):
    """422 for the first combination that breaks a rule, before anything is written."""
    keys, kept = set(), set()
    for entry in incoming:
        problem = combination_problem(entry)
        if problem:
            raise HTTPException(422, problem)
        key = combination_key(entry)
        if key in keys:
            raise HTTPException(422, "A combination is listed twice.")
        keys.add(key)
        if entry.get("id") is not None:
            if entry["id"] not in existing_ids or entry["id"] in kept:
                raise HTTPException(422, NOT_ON_STATION)
            kept.add(entry["id"])


async def _apply_combinations(db, station, incoming) -> bool:
    """Make the station's combinations the incoming list: keep (and change)
    those named by id, add the rest, remove any left out. A removed
    combination's tests stay in the station's history, no longer pointing
    at it (SQLite here does not apply ON DELETE SET NULL). True when
    anything changed."""
    existing = (await db.scalars(select(TeamStationCombination).where(
        TeamStationCombination.station_id == station.id).order_by(TeamStationCombination.id))).all()
    by_id = {row.id: row for row in existing}
    _check_combinations(incoming, set(by_id))
    changed = False
    kept = set()
    for entry in incoming:
        values = {field: entry.get(field) for field in COMBINATION_FIELDS}
        if entry.get("id") is None:
            db.add(TeamStationCombination(station_id=station.id, created_at=now(), **values))
            changed = True
            continue
        row = by_id[entry["id"]]
        kept.add(row.id)
        if combination_values(row) != values:
            for field, value in values.items():
                setattr(row, field, value)
            changed = True
    for row in existing:
        if row.id not in kept:
            await db.execute(update(TeamStationTest).where(TeamStationTest.combination_id == row.id)
                             .values(combination_id=None))
            await db.delete(row)
            changed = True
    return changed


# ========== STATIONS ==========

@router.post("/{team_id}/members/{membership_id}/stations", status_code=201, **STATION)
async def add_station(team_id: int, membership_id: int, data: S.TeamStationCreate, db: Db, user: Viewer):
    """Add a station to a record. Every field but kind and name is optional;
    a list left empty means not stated. combinations: what works on it, if
    the member knows yet. item_ids: the member's equipment it uses, if any."""
    team, access, member, target = await _writable(db, team_id, membership_id, user)
    values = data.model_dump(exclude_unset=True)
    combinations = values.pop("combinations", None) or []
    if any(entry.get("id") is not None for entry in combinations):
        raise HTTPException(422, NOT_ON_STATION)
    _check_combinations(combinations, set())
    item_ids = await _check_items(db, member, values.pop("item_ids", None) or [])
    station = TeamStationConfig(membership_id=member.id, status="reported", created_at=now(), created_by_id=user.id,
                                bands="[]", modes="[]", power_sources="[]", version=1)
    for field in STATION_FIELDS:
        if field in values:
            setattr(station, field, stored_value(field, values[field]))
    db.add(station)
    await db.flush()
    if combinations:
        await _apply_combinations(db, station, combinations)
    if item_ids:
        await _apply_items(db, station, item_ids)
    fields = ([f for f in STATION_FIELDS if f in values] + (["combinations"] if combinations else [])
              + (["equipment"] if item_ids else []))
    record_team_history(db, team.id, "membership.station_added", user, member,
                        {"station_id": station.id, "fields": fields})
    await db.commit()
    return await _detail(db, access, target, station)


@router.patch("/{team_id}/members/{membership_id}/stations/{station_id}", **STATION)
async def update_station(team_id: int, membership_id: int, station_id: int, data: S.TeamStationUpdate,
                         db: Db, user: Viewer):
    """Change a station at the version the editor saw (409 if it changed
    since). combinations, when sent, is the whole list (see
    _apply_combinations); item_ids, when sent, is the whole list of the
    member's equipment it uses. A change to either moves the station's
    version too."""
    team, access, member, target = await _writable(db, team_id, membership_id, user)
    station = await _station(db, member, station_id)
    check_version(station, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    for field in ("kind", "name", "bands", "modes", "power_sources", "combinations", "item_ids"):
        if field in values and values[field] is None:
            raise HTTPException(422, f"{field} cannot be null.")
    combinations = values.pop("combinations", None)
    item_ids = values.pop("item_ids", None)
    if item_ids is not None:
        item_ids = await _check_items(db, member, item_ids)
    changed = changed_fields(station, values)
    for field in changed:
        setattr(station, field, stored_value(field, values[field]))
    if combinations is not None and await _apply_combinations(db, station, combinations):
        changed.append("combinations")
    if item_ids is not None and await _apply_items(db, station, item_ids):
        changed.append("equipment")
    if not changed:
        return await _detail(db, access, target, station)
    station.version += 1
    station.updated_at, station.updated_by_id = now(), user.id
    record_team_history(db, team.id, "membership.station_updated", user, member,
                        {"station_id": station.id, "fields": changed})
    await db.commit()
    return await _detail(db, access, target, station)


@router.delete("/{team_id}/members/{membership_id}/stations/{station_id}")
async def remove_station(team_id: int, membership_id: int, station_id: int, data: S.TeamVersion,
                         db: Db, user: Viewer):
    """Remove a station at the version the editor saw, with its combinations,
    tests and item links (removed here: SQLite here does not apply ON DELETE
    CASCADE). The member's items stay on their list."""
    team, _, member, _ = await _writable(db, team_id, membership_id, user)
    station = await _station(db, member, station_id)
    check_version(station, data.version)
    await db.execute(delete(TeamStationTest).where(TeamStationTest.station_id == station.id))
    await db.execute(delete(TeamStationCombination).where(TeamStationCombination.station_id == station.id))
    await db.execute(delete(TeamStationEquipment).where(TeamStationEquipment.station_id == station.id))
    await db.delete(station)
    record_team_history(db, team.id, "membership.station_removed", user, member, {"station_id": station_id})
    await db.commit()
    return {"id": station_id}


# ========== STATION TESTS (5.9 "Demonstrated Station Readiness") ==========

@router.post("/{team_id}/members/{membership_id}/stations/{station_id}/tests", status_code=201, **STATION)
async def add_station_test(team_id: int, membership_id: int, station_id: int, data: S.TeamStationTestCreate,
                           db: Db, user: Viewer):
    """Record a dated test of one of the station's combinations. The member
    records their own as reported; staff over the record record it as
    reviewed. The test keeps the setup it was done on, so a later change
    asks for a retest. On a combination with a path, the test takes it."""
    team, access, member, target = await _record(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_record_station_test)
    station = await _station(db, member, station_id)
    combination = await db.scalar(select(TeamStationCombination).where(
        TeamStationCombination.id == data.combination_id, TeamStationCombination.station_id == station.id))
    if combination is None:
        raise HTTPException(404, "Combination not found.")
    tested = combination_values(combination)
    values = data.model_dump(include=set(TEST_FIELDS), exclude_none=True)
    if tested["path"] is not None:
        values.setdefault("path", tested["path"])
    problem = test_problem(values, tested, today=today_utc())
    if problem:
        raise HTTPException(422, problem)
    _, by_station = await load_equipment(db, [member.id])
    items = by_station.get(station.id, [])
    reviewed = A.may_review_station_tests(access, target)
    at = now()
    test = TeamStationTest(
        station_id=station.id, combination_id=combination.id,
        setup=stored_setup(setup_snapshot(station_response(station, items), tested)),
        status="reviewed" if reviewed else "reported", reviewed_by_id=user.id if reviewed else None,
        reviewed_at=at if reviewed else None, created_at=at, created_by_id=user.id, version=1, **values)
    db.add(test)
    await db.flush()
    record_team_history(db, team.id, "membership.station_test_added", user, member, test_details(station, test))
    await db.commit()
    return await _detail(db, access, target, station)


@router.patch("/{team_id}/members/{membership_id}/stations/{station_id}/tests/{test_id}", **STATION)
async def change_station_test(team_id: int, membership_id: int, station_id: int, test_id: int,
                              data: S.TeamStationTestUpdate, db: Db, user: Viewer):
    """Change a test's date, result, path, endpoint or notes at the version
    the editor saw. The member changes their own only while it is reported;
    a reviewed test stays reviewed when staff change it. The setup it was
    done on does not change."""
    team, access, member, target = await _record(db, team_id, membership_id, user, write=True)
    station = await _station(db, member, station_id)
    test = await _test(db, station, test_id)
    if not A.may_change_station_test(access, target, test):
        raise HTTPException(403, "Only team staff change a reviewed test.")
    check_version(test, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    for field in ("tested_on", "result"):
        if field in values and values[field] is None:
            raise HTTPException(422, f"{field} cannot be null.")
    problem = test_problem(values, tested_combination(test), today=today_utc())
    if problem:
        raise HTTPException(422, problem)
    changed = [field for field in TEST_FIELDS if field in values and getattr(test, field) != values[field]]
    if changed:
        for field in changed:
            setattr(test, field, values[field])
        test.version += 1
        test.updated_at, test.updated_by_id = now(), user.id
        record_team_history(db, team.id, "membership.station_test_changed", user, member,
                            {**test_details(station, test), "fields": changed})
        await db.commit()
    return await _detail(db, access, target, station)


@router.post("/{team_id}/members/{membership_id}/stations/{station_id}/tests/{test_id}/review", **STATION)
async def review_station_test(team_id: int, membership_id: int, station_id: int, test_id: int, data: S.TeamVersion,
                              db: Db, user: Viewer):
    """Mark a reported test reviewed, at its version: staff over the record."""
    team, access, member, target = await _record(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_review_station_tests)
    station = await _station(db, member, station_id)
    test = await _test(db, station, test_id)
    check_version(test, data.version)
    if test.status != "reviewed":
        test.status, test.reviewed_by_id, test.reviewed_at = "reviewed", user.id, now()
        test.version += 1
        test.updated_at, test.updated_by_id = test.reviewed_at, user.id
        record_team_history(db, team.id, "membership.station_test_reviewed", user, member,
                            test_details(station, test))
        await db.commit()
    return await _detail(db, access, target, station)


@router.delete("/{team_id}/members/{membership_id}/stations/{station_id}/tests/{test_id}", **STATION)
async def remove_station_test(team_id: int, membership_id: int, station_id: int, test_id: int, data: S.TeamVersion,
                              db: Db, user: Viewer):
    """Remove a test entered by mistake, at its version. The member removes
    their own only while it is reported."""
    team, access, member, target = await _record(db, team_id, membership_id, user, write=True)
    station = await _station(db, member, station_id)
    test = await _test(db, station, test_id)
    if not A.may_change_station_test(access, target, test):
        raise HTTPException(403, "Only team staff remove a reviewed test.")
    check_version(test, data.version)
    details = test_details(station, test)
    await db.delete(test)
    record_team_history(db, team.id, "membership.station_test_removed", user, member, details)
    await db.commit()
    return await _detail(db, access, target, station)


# ========== THE ROSTER'S STATION SEARCH (5.10) ==========

async def _searched(db, team, access, stages, rule):
    """[(membership id, target)] this viewer searches among the records in
    `stages`, and how many of those they may see but not search (rule
    fails: a unit manager's records outside their units)."""
    searched, not_searched = [], 0
    for membership, _u, _p, target, *_rest in (await load_team_targets(db, team.id)).values():
        if target.stage not in stages:
            continue
        if not A.member_read_groups(access, target):
            continue
        if rule(target):
            searched.append((membership.id, target))
        else:
            not_searched += 1
    return searched, not_searched


def _parse_search(q: str) -> S.TeamStationSearch:
    try:
        return S.TeamStationSearch.model_validate_json(q)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


async def _training_results(db, team_id, membership_ids, mode):
    """{membership id: training result} for training=recorded or checked,
    from what the roster's training counts read (training.member_summary):
    the required courses at the team's first level. recorded: none missing.
    checked: none missing counting only the records staff checked; every
    one recorded but some not yet checked is CONFIRM."""
    if (await T.training_settings(db, team_id))[T.START_KEY] is None:
        raise HTTPException(422, "This team has not chosen its training yet.")
    reqs = await T.requirements(db, team_id)
    infos = T.course_infos(await T.own_courses(db, team_id))
    records = await T.records_for(db, membership_ids)
    today = today_utc()
    results = {}
    for membership_id in membership_ids:
        own = records.get(membership_id, [])
        missing = set(T.member_summary(reqs, own, infos, today, 0)["missing"])
        unchecked = set()
        if mode == "checked":
            checked = [r for r in own if r.status == "checked"]
            unchecked = set(T.member_summary(reqs, checked, infos, today, 0)["missing"]) - missing
        result = NO if missing else CONFIRM if unchecked else MATCH
        results[membership_id] = {"result": result, "missing": len(missing), "unchecked": len(unchecked)}
    return results


@router.get("/{team_id}/roster/station-search", response_model=S.TeamStationSearchResponse,
            response_model_exclude_unset=True)
async def station_search(team_id: int, db: Db, user: Viewer, q: str = Query(..., max_length=6000)):
    """Roster staff: the requirement search (5.10). q is a TeamStationSearch
    as JSON: requirement lines, each holding on one station, joined by all
    or any; Tested only and Reviewed only; which stages besides active
    (reserve, trainee; former never); and optionally the team's required
    training. Every searched record comes back in one group (matches,
    needs_confirmation, does_not_match, not_stated) with its reasons per
    line (stations.search_member). Records in those stages this viewer may
    not search (outside a unit manager's units) are counted."""
    team, access = await _team_for(db, team_id, user, A.may_search_stations)
    search = _parse_search(q)
    stages = {"active", *search.include}

    def rule(other):
        return lambda target: A.may_see_stations(other, target) and (
            search.training is None or A.may_see_training_records(other, target))
    searched, not_searched = await _searched(db, team, access, stages, rule(access))
    ids = [mid for mid, _ in searched]
    training = await _training_results(db, team.id, ids, search.training) if search.training else {}
    loaded = await load_stations(db, ids)
    _, by_station = await load_equipment(db, ids)
    reqs = [Requirement(kinds=tuple(line.kinds), band=line.band, mode=line.mode, function=line.function,
                        path=line.path, power=line.power, min_watts=line.min_watts) for line in search.lines]
    members = []
    for membership_id in ids:
        stations = [station_with_combinations(*row, by_station.get(row[0].id, []))
                    for row in loaded.get(membership_id, [])]
        found = search_member(stations, reqs, join=search.join, tested=search.tested, reviewed=search.reviewed,
                              training=training.get(membership_id))
        members.append({"membership_id": membership_id, **found})

    def same_without_support(other):
        return A.may_search_stations(other) and all(rule(other)(target) for _, target in searched)
    await _support_read(db, access, user, team, "station search", same_without_support)
    return {"members": members, "not_searched": not_searched}
