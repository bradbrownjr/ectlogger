"""Station combinations, station tests and the requirement search
(teams/stations.py, routers/teams_stations.py; TEAM-MANAGEMENT-NOTES.md 5.9
and 5.10, roadmap M3-1).

The acceptance scenarios 1, 2, 5, 9 and 10 of 5.10 as written; ALL versus
ANY; the same-station rule; broad lists giving "needs confirmation" and not
"matches" when a combination is asked, except where a list of one band or
one mode names the pairing; not stated never "does not match"; what asks
for a retest; who reads, records and reviews tests, nobody reviewing their
own. Every route's refusals for other teams are in test_teams_gate.py."""
import json
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import TeamHistory, TeamStationCombination, TeamStationTest
from app.teams.stations import (
    CONFIRM, MATCH, NO, Requirement, evaluate_line, readiness, search_member, setup_snapshot, stored_setup,
)
from tests.conftest import auth_headers
from tests.test_teams_stations import _record, call, world

pytestmark = pytest.mark.asyncio
TODAY = date.today()
DAY = timedelta(days=1)


# ========== HELPERS ==========

async def add_station(client, team, rec, user, **body):
    body.setdefault("name", body.get("kind", "home").title())
    response = await call(client, "POST", f"/{team.id}/members/{rec.id}/stations", user, body)
    assert response.status_code == 201, response.text
    return response.json()


def combo_id(station, band, mode, function=None, path=None):
    return next(c["id"] for c in station["combinations"]
                if (c["band"], c["mode"], c["function"], c["path"]) == (band, mode, function, path))


async def add_test(client, team, rec, user, station, cid, *, expect=201, **body):
    body = {"combination_id": cid, "tested_on": TODAY.isoformat(), "result": "worked", **body}
    response = await call(client, "POST", f"/{team.id}/members/{rec.id}/stations/{station['id']}/tests", user, body)
    assert response.status_code == expect, response.text
    return response.json()


async def search(client, team, user, **query):
    response = await client.get(f"/api/teams/{team.id}/roster/station-search", params={"q": json.dumps(query)},
                                headers=auth_headers(user))
    assert response.status_code == 200, response.text
    return response.json()


def groups(result):
    return {m["membership_id"]: m["group"] for m in result["members"]}


def member(result, rec):
    return next(m for m in result["members"] if m["membership_id"] == rec.id)


async def extra(db, team, first, **profile):
    rec = await _record(db, team, first_name=first, **profile)
    await db.commit()
    return rec


# ========== READINESS (pure) ==========

def _station(sid=1, kind="home", bands=(), modes=(), sources=(), hours=None, watts=None, combos=(), antenna=None):
    station = {"id": sid, "name": f"S{sid}", "kind": kind, "bands": list(bands), "modes": list(modes),
               "power_sources": list(sources), "backup_hours": hours, "max_power_watts": watts, "antenna": antenna}
    station["combinations"] = []
    for n, (band, mode, function, path, tests) in enumerate(combos, start=1):
        values = {"band": band, "mode": mode, "function": function, "path": path}
        station["combinations"].append({"id": sid * 100 + n, **values,
                                        "readiness": readiness(tests, setup_snapshot(station, values))})
    return station


def _test(n, day, result="worked", status="reported", setup=None):
    return SimpleNamespace(id=n, tested_on=day, result=result, status=status, setup=setup)


def test_readiness_states():
    station = _station(bands=["40m"], modes=["VARA"], antenna="Dipole")
    values = {"band": "40m", "mode": "VARA", "function": "messages", "path": None}
    now = setup_snapshot(station, values)
    setup = stored_setup(now)
    assert readiness([], now)["state"] == "not_tested"
    worked = _test(1, TODAY - 9 * DAY, setup=setup)
    assert readiness([worked], now) == {"state": "worked", "worked_on": TODAY - 9 * DAY, "reviewed": False,
                                        "last_tested_on": TODAY - 9 * DAY, "changed": []}
    # A newer failure shows; the older success stays as worked_on.
    failed = _test(2, TODAY - 5 * DAY, "failed", setup=setup)
    assert readiness([worked, failed], now)["state"] == "failed"
    assert readiness([worked, failed], now)["worked_on"] == TODAY - 9 * DAY
    assert readiness([_test(3, TODAY, "partial", setup=setup)], now)["state"] == "partial"
    # A changed antenna after a worked test asks for a retest and names what changed.
    moved = setup_snapshot({**station, "antenna": "End-fed"}, values)
    assert readiness([worked], moved)["state"] == "retest"
    assert readiness([worked], moved)["changed"] == ["antenna"]
    # Renaming the station or changing its notes is not part of the setup.
    assert setup_snapshot({**station, "name": "Shack", "notes": "x"}, values) == now
    # Reviewed: a reviewed worked test with no failure since it.
    reviewed = _test(4, TODAY - 20 * DAY, status="reviewed", setup=setup)
    assert readiness([reviewed, _test(5, TODAY, setup=setup)], now)["reviewed"] is True
    assert readiness([reviewed, failed, _test(5, TODAY, setup=setup)], now)["reviewed"] is False


# ========== MATCH RULES (pure) ==========

def test_a_failed_last_test_never_matches():
    line = Requirement(band="40m", mode="VARA")
    setup = stored_setup(setup_snapshot(_station(1, "home", ["40m"], ["VARA"]),
                                        {"band": "40m", "mode": "VARA", "function": None, "path": None}))
    failed = [_station(1, "home", ["40m"], ["VARA"], combos=[("40m", "VARA", None, None,
                                                               [_test(1, TODAY, "failed", setup=setup)])])]
    found = evaluate_line(failed, line)
    assert found["result"] == CONFIRM
    # Another combination on the same record that has not failed still matches.
    both = failed + [_station(2, "portable", ["40m"], ["VARA"], combos=[("40m", "VARA", None, None, [])])]
    assert evaluate_line(both, line)["result"] == MATCH
    partial = [_station(3, "home", ["40m"], ["VARA"], combos=[("40m", "VARA", None, None,
                                                                [_test(2, TODAY, "partial", setup=setup)])])]
    assert evaluate_line(partial, line)["result"] == MATCH


def test_same_station_rule_and_broad_lists():
    line = Requirement(kinds=("portable",), band="2m", mode="FM voice", power="battery")
    # Portable 2m FM on grid, and a battery at home: no single station has all of it.
    split = [_station(1, "portable", ["2m"], ["FM voice"], ["grid"], combos=[("2m", "FM voice", None, None, [])]),
             _station(2, "home", ["2m"], ["FM voice"], ["battery"], combos=[("2m", "FM voice", None, None, [])])]
    assert evaluate_line(split, line)["result"] == NO
    together = [_station(3, "portable", ["2m"], ["FM voice"], ["battery"], combos=[("2m", "FM voice", None, None, [])])]
    found = evaluate_line(together, line)
    assert found["result"] == MATCH and found["stations"][0]["combination_ids"] == [301]
    # Only the broad lists show 2m with FM: needs confirmation, never a match.
    lists = [_station(4, "portable", ["2m", "20m"], ["FM voice", "SSB"], ["battery"])]
    found = evaluate_line(lists, line)
    assert found["result"] == CONFIRM and found["lists_only"] and found["no_combination"]
    # 2m SSB is not inferred from 2m FM plus 20m SSB.
    crossed = [_station(5, "home", ["2m", "20m"], ["FM voice", "SSB"],
                        combos=[("2m", "FM voice", None, None, []), ("20m", "SSB", None, None, [])])]
    assert evaluate_line(crossed, Requirement(band="2m", mode="SSB"))["lists_only"] is True
    # A line asking no pairing reads the lists, as the old Can do did.
    assert evaluate_line(lists, Requirement(band="2m"))["result"] == MATCH


def test_not_stated_is_never_does_not_match():
    silent = _station(1, "portable")  # no lists, no power
    found = evaluate_line([silent], Requirement(band="2m", mode="FM voice", power="battery", min_watts=50))
    assert found["result"] == CONFIRM
    assert found["unstated"] == ["band", "mode", "power", "watts"]
    assert search_member([], [Requirement(band="2m")])["group"] == "not_stated"
    # A blank function on an otherwise matching combination: not stated.
    blank = _station(2, "home", ["2m"], ["Packet"], combos=[("2m", "Packet", None, None, [])])
    found = evaluate_line([blank], Requirement(band="2m", mode="Packet", function="relay"))
    assert (found["result"], found["unstated"], found["no_combination"]) == (CONFIRM, ["function"], False)
    # A stated fact rules it out: kind, a list leaving the value out, power, watts.
    stated = _station(3, "home", ["40m"], ["SSB"], ["grid"], watts=5)
    assert evaluate_line([stated], Requirement(kinds=("vehicle",)))["missing"] == ["kind"]
    assert evaluate_line([stated], Requirement(band="2m", power="backup", min_watts=10))["missing"] == \
        ["band", "power", "watts"]
    # Backup hours of zero states "no backup power".
    assert evaluate_line([_station(4, hours=0)], Requirement(power="battery"))["result"] == NO
    assert evaluate_line([_station(5, hours=6)], Requirement(power="backup"))["result"] == MATCH
    assert evaluate_line([_station(6, hours=6)], Requirement(power="battery"))["unstated"] == ["power"]


def test_all_versus_any():
    stations = [_station(1, "home", ["2m"], ["FM voice"], combos=[("2m", "FM voice", None, None, [])]),
                _station(2, "vehicle", ["40m"], ["SSB"], combos=[("40m", "SSB", None, None, [])])]
    home_fm = Requirement(kinds=("home",), band="2m", mode="FM voice")
    truck_ssb = Requirement(kinds=("vehicle",), band="40m", mode="SSB")
    six = Requirement(band="6m")
    # Each line holds on one station; different lines may use different stations.
    assert search_member(stations, [home_fm, truck_ssb], join="all")["group"] == "matches"
    assert search_member(stations, [home_fm, six], join="all")["group"] == "does_not_match"
    assert search_member(stations, [home_fm, six], join="any")["group"] == "matches"
    lists_only = Requirement(band="40m", mode="FM voice")
    assert search_member(stations, [lists_only, six], join="any")["group"] == "does_not_match"
    assert search_member(stations, [lists_only, home_fm], join="all")["group"] == "does_not_match"
    # Training is required on top of the lines whatever the join.
    trained_out = {"result": NO, "missing": 1, "unchecked": 0}
    assert search_member(stations, [home_fm, six], join="any", training=trained_out)["group"] == "does_not_match"
    assert search_member([], [home_fm], training={"result": CONFIRM})["group"] == "not_stated"


# ========== A LIST OF ONE NAMES THE PAIRING ==========

def test_one_band_or_one_mode_names_the_pairing():
    """Band and mode from the lists alone need confirmation, except when the
    band list has one band or the mode list one mode: then the lists say
    which pairing they mean (the member's report, not an inference)."""
    one_band = [_station(1, "home", ["2m"], ["FM voice", "APRS"])]
    found = evaluate_line(one_band, Requirement(band="2m", mode="FM voice"))
    assert (found["result"], found["from_lists"], found["no_combination"]) == (MATCH, True, False)
    one_mode = [_station(2, "home", ["2m", "70cm"], ["FM voice"])]
    assert evaluate_line(one_mode, Requirement(band="70cm", mode="FM voice"))["result"] == MATCH
    crossed = [_station(3, "home", ["2m", "70cm"], ["FM voice", "DMR"])]
    found = evaluate_line(crossed, Requirement(band="70cm", mode="DMR"))
    assert (found["result"], found["lists_only"], found["from_lists"]) == (CONFIRM, True, False)
    # Not when a function or a test is asked: those need a combination.
    assert evaluate_line(one_band, Requirement(band="2m", mode="FM voice", function="relay"))["result"] == CONFIRM
    assert evaluate_line(one_band, Requirement(band="2m", mode="FM voice"), tested=True)["test"] == "not_tested"
    # A combination's band does not count as the station's list.
    shown = [_station(4, "home", [], ["FM voice"], combos=[("2m", "APRS", None, None, [])])]
    assert evaluate_line(shown, Requirement(band="2m", mode="FM voice"))["result"] == CONFIRM


# ========== ACCEPTANCE SCENARIOS (5.10) ==========

async def _start_training(client, team, owner):
    listing = (await call(client, "GET", f"/{team.id}/training", owner)).json()
    assert (await call(client, "PUT", f"/{team.id}/training/start", owner,
                       {"version": listing["start_version"], "start": "blank"})).status_code == 200
    assert (await call(client, "POST", f"/{team.id}/training/requirements", owner,
                       {"course_key": "is-100", "required": True})).status_code == 201


async def _version(client, team, rec, user):
    return (await call(client, "GET", f"/{team.id}/members/{rec.id}", user)).json()["version"]


async def test_scenario_1_portable_2m_fm_on_battery_with_checked_training(client, db, owner):
    """Active members with checked team-required training and portable 2m
    FM on battery power. Home-only 2m FM does not match. (The county and
    field-willing parts are the roster's own filters, applied beside this
    search on the roster page.)"""
    team, users, recs = await world(db, owner)
    await _start_training(client, team, owner)
    fm = [{"band": "2m", "mode": "FM voice"}]
    ready = await extra(db, team, "Ready")
    home_only = await extra(db, team, "Homer")
    split = await extra(db, team, "Split")
    broad = await extra(db, team, "Broad")
    untrained = await extra(db, team, "Untrained")
    no_station = await extra(db, team, "Nostation")
    await add_station(client, team, ready, owner, kind="portable", power_sources=["battery"], combinations=fm)
    await add_station(client, team, home_only, owner, kind="home", power_sources=["battery"], combinations=fm)
    await add_station(client, team, split, owner, kind="portable", power_sources=["grid"], combinations=fm)
    await add_station(client, team, split, owner, kind="home", power_sources=["battery"])
    await add_station(client, team, broad, owner, kind="portable", bands=["2m", "70cm"], modes=["FM voice", "DMR"],
                      power_sources=["battery"])
    await add_station(client, team, untrained, owner, kind="portable", power_sources=["battery"], combinations=fm)
    # The member reports their own course: recorded, not yet checked.
    await add_station(client, team, recs["member"], users["member"], kind="portable", power_sources=["battery"],
                      combinations=fm)
    for rec, user in ((ready, owner), (home_only, owner), (split, owner), (broad, owner), (no_station, owner),
                      (recs["member"], users["member"])):
        added = await call(client, "POST", f"/{team.id}/members/{rec.id}/training", user,
                           {"version": await _version(client, team, rec, owner), "course_key": "is-100"})
        assert added.status_code == 201, added.text

    line = {"kinds": ["portable"], "band": "2m", "mode": "FM voice", "power": "battery"}
    result = await search(client, team, owner, lines=[line], training="checked")
    found = groups(result)
    assert found[ready.id] == "matches"
    assert found[home_only.id] == "does_not_match"
    assert member(result, home_only)["lines"][0]["missing"] == ["kind"]
    assert found[split.id] == "does_not_match"  # the battery is at home, the 2m FM radio is portable
    assert found[broad.id] == "needs_confirmation"
    assert member(result, broad)["lines"][0]["lists_only"] is True
    assert found[untrained.id] == "does_not_match"
    assert member(result, untrained)["training"] == {"result": "no", "missing": 1, "unchecked": 0}
    assert found[recs["member"].id] == "needs_confirmation"
    assert member(result, recs["member"])["training"]["unchecked"] == 1
    # No stations: not stated, unless their training already rules them out.
    assert found[no_station.id] == "not_stated"
    assert found[recs["south"].id] == "does_not_match"
    # Recorded is enough when checked is not asked.
    recorded = groups(await search(client, team, owner, lines=[line], training="recorded"))
    assert recorded[recs["member"].id] == "matches"


async def test_scenario_2_home_hf_digital_relay_on_backup_power(client, db, owner):
    """Home-based operators able to relay on 40m VARA with backup power. A
    volunteer unable to deploy remains eligible."""
    team, users, recs = await world(db, owner)
    relay = [{"band": "40m", "mode": "VARA", "function": "relay"}]
    unable = await extra(db, team, "Unable", deployment="unable")
    grid = await extra(db, team, "Grid")
    blank = await extra(db, team, "Blank")
    lists = await extra(db, team, "Lists")
    await add_station(client, team, unable, owner, kind="home", power_sources=["grid", "generator"],
                      combinations=relay)
    await add_station(client, team, grid, owner, kind="home", power_sources=["grid"], combinations=relay)
    await add_station(client, team, blank, owner, kind="home", power_sources=["solar"],
                      combinations=[{"band": "40m", "mode": "VARA"}])
    await add_station(client, team, lists, owner, kind="home", bands=["40m"], modes=["VARA"], backup_hours=8)
    line = {"kinds": ["home"], "band": "40m", "mode": "VARA", "function": "relay", "power": "backup"}
    result = await search(client, team, owner, lines=[line])
    found = groups(result)
    assert found[unable.id] == "matches"
    assert found[grid.id] == "does_not_match" and member(result, grid)["lines"][0]["missing"] == ["power"]
    assert found[blank.id] == "needs_confirmation" and member(result, blank)["lines"][0]["unstated"] == ["function"]
    assert found[lists.id] == "needs_confirmation"
    assert member(result, lists)["lines"][0]["no_combination"] is True


async def test_scenario_5_confirmed_60m_ssb_and_former_members(client, db, owner):
    """Confirmed 60m SSB without treating "80-10m (ex. 60/30)" as evidence.
    Former records are never searched (the design's "explicit historical
    search" is not part of this slice); reserve only when asked."""
    team, users, recs = await world(db, owner)
    hf = ["80m", "40m", "20m", "17m", "15m", "12m", "10m"]
    sixty = [{"band": "60m", "mode": "SSB"}]
    broad = await extra(db, team, "Broad")
    listed = await extra(db, team, "Listed")
    tested = await extra(db, team, "Tested")
    untested = await extra(db, team, "Untested")
    former = await extra(db, team, "Former")
    reserve = await extra(db, team, "Reserve")
    await add_station(client, team, broad, owner, kind="home", bands=hf, modes=["SSB"])
    await add_station(client, team, listed, owner, kind="home", bands=hf + ["60m"], modes=["SSB"])
    for rec in (tested, untested, former, reserve):
        station = await add_station(client, team, rec, owner, kind="home", combinations=sixty)
        if rec is not untested:
            await add_test(client, team, rec, owner, station, combo_id(station, "60m", "SSB"))
    for rec, stage in ((former, "historical"), (reserve, "reserve")):
        rec.stage = stage
    await db.commit()

    line = {"band": "60m", "mode": "SSB"}
    result = await search(client, team, owner, lines=[line], tested=True)
    found = groups(result)
    assert found[broad.id] == "does_not_match"
    assert found[listed.id] == "needs_confirmation" and member(result, listed)["lines"][0]["lists_only"]
    assert found[tested.id] == "matches"
    assert found[untested.id] == "needs_confirmation" and member(result, untested)["lines"][0]["test"] == "not_tested"
    assert former.id not in found and reserve.id not in found
    widened = groups(await search(client, team, owner, lines=[line], tested=True, include=["reserve", "trainee"]))
    assert widened[reserve.id] == "matches" and former.id not in widened
    # Without Tested only, a combination is enough.
    assert groups(await search(client, team, owner, lines=[line]))[untested.id] == "matches"


async def test_scenario_9_battery_rf_peer_to_peer_winlink(client, db, owner):
    """Battery-powered RF peer-to-peer message delivery: a setup shown only
    through Telnet or an RF gateway is not a confirmed match; it needs the
    requested test."""
    team, users, recs = await world(db, owner)
    client_rf = {"band": "2m", "mode": "VARA", "function": "winlink_client"}
    gateway_only = await extra(db, team, "Gateway")
    peer_untested = await extra(db, team, "Untested")
    peer_tested = await extra(db, team, "Peer")
    no_path = await extra(db, team, "Nopath")
    station = await add_station(client, team, gateway_only, owner, kind="portable", power_sources=["battery"],
                                combinations=[{**client_rf, "path": "telnet"}, {**client_rf, "path": "rf_gateway"}])
    for path in ("telnet", "rf_gateway"):
        await add_test(client, team, gateway_only, owner, station, combo_id(station, "2m", "VARA", "winlink_client", path))
    await add_station(client, team, peer_untested, owner, kind="portable", power_sources=["battery"],
                      combinations=[{**client_rf, "path": "rf_peer"}])
    station = await add_station(client, team, peer_tested, owner, kind="portable", power_sources=["battery"],
                                combinations=[{**client_rf, "path": "rf_peer"}])
    test = await add_test(client, team, peer_tested, owner, station,
                          combo_id(station, "2m", "VARA", "winlink_client", "rf_peer"), endpoint="N0CALL-7")
    assert test["tests"][0]["path"] == "rf_peer"  # the combination's path
    station = await add_station(client, team, no_path, owner, kind="portable", power_sources=["battery"],
                                combinations=[client_rf])
    await add_test(client, team, no_path, owner, station, combo_id(station, "2m", "VARA", "winlink_client"),
                   path="rf_peer")

    line = {"function": "winlink_client", "path": "rf_peer", "power": "battery"}
    result = await search(client, team, owner, lines=[line], tested=True)
    found = groups(result)
    assert found[peer_tested.id] == "matches"
    assert found[gateway_only.id] == "needs_confirmation"
    gateway_line = member(result, gateway_only)["lines"][0]
    assert gateway_line["no_combination"] and gateway_line["test"] == "not_tested"
    assert found[peer_untested.id] == "needs_confirmation"
    assert member(result, peer_untested)["lines"][0]["test"] == "not_tested"
    assert found[no_path.id] == "needs_confirmation"
    assert member(result, no_path)["lines"][0]["unstated"] == ["path"]


async def test_scenario_10_failure_after_success_then_a_change(client, db, owner):
    """A failed test after an earlier success, then the antenna is replaced:
    the history is kept, the failure and the change show, and only a new
    worked test makes the setup demonstrated again."""
    team, users, recs = await world(db, owner)
    rec, user = recs["member"], users["member"]
    station = await add_station(client, team, rec, user, kind="home", bands=["40m"], modes=["VARA"],
                                antenna="Dipole", combinations=[{"band": "40m", "mode": "VARA", "function": "messages"}])
    cid = combo_id(station, "40m", "VARA", "messages")
    await add_test(client, team, rec, user, station, cid, tested_on=(TODAY - 10 * DAY).isoformat())
    station = await add_test(client, team, rec, user, station, cid, tested_on=(TODAY - 5 * DAY).isoformat(),
                             result="failed", notes="No connect")
    ready = station["combinations"][0]["readiness"]
    assert (ready["state"], ready["worked_on"]) == ("failed", (TODAY - 10 * DAY).isoformat())
    line = {"band": "40m", "mode": "VARA", "function": "messages"}
    assert member(await search(client, team, owner, lines=[line], tested=True), rec)["lines"][0]["test"] == "failed"

    path = f"/{team.id}/members/{rec.id}/stations/{station['id']}"
    station = (await call(client, "PATCH", path, user, {"version": station["version"], "antenna": "End-fed"})).json()
    ready = station["combinations"][0]["readiness"]
    assert (ready["state"], ready["changed"]) == ("failed", ["antenna"])
    found = member(await search(client, team, owner, lines=[line], tested=True), rec)["lines"][0]
    assert (found["result"], found["test"], found["changed"]) == ("confirm", "failed", ["antenna"])
    # The new antenna works: demonstrated again, and both older tests stay.
    station = await add_test(client, team, rec, user, station, cid)
    assert station["combinations"][0]["readiness"]["state"] == "worked"
    assert [t["result"] for t in station["tests"]] == ["worked", "failed", "worked"]
    assert member(await search(client, team, owner, lines=[line], tested=True), rec)["group"] == "matches"
    # Adding a band does not bear on 40m VARA; taking 40m off the list does.
    # No date makes a test expire.
    station = (await call(client, "PATCH", path, user, {"version": station["version"], "bands": ["40m", "20m"]})).json()
    assert station["combinations"][0]["readiness"]["state"] == "worked"
    station = (await call(client, "PATCH", path, user, {"version": station["version"], "bands": ["20m"]})).json()
    assert station["combinations"][0]["readiness"]["state"] == "retest"
    found = member(await search(client, team, owner, lines=[line], tested=True), rec)["lines"][0]
    assert (found["test"], found["changed"]) == ("retest", ["bands"])
    # Reviewed only: staff review the newest worked test.
    station = (await call(client, "PATCH", path, user, {"version": station["version"], "bands": ["40m"]})).json()
    assert station["combinations"][0]["readiness"]["state"] == "worked"
    reviewed_only = await search(client, team, owner, lines=[line], reviewed=True)
    assert member(reviewed_only, rec)["lines"][0]["test"] == "not_reviewed"
    newest = station["tests"][0]
    review = await call(client, "POST", f"{path}/tests/{newest['id']}/review", owner, {"version": newest["version"]})
    assert review.status_code == 200 and review.json()["combinations"][0]["readiness"]["reviewed"] is True
    assert member(await search(client, team, owner, lines=[line], reviewed=True), rec)["group"] == "matches"


# ========== COMBINATIONS IN THE STATION EDIT ==========

async def test_combinations_are_edited_with_the_station(client, db, owner):
    team, users, recs = await world(db, owner)
    rec, user = recs["member"], users["member"]
    station = await add_station(client, team, rec, user, kind="home", combinations=[
        {"band": "2m", "mode": "FM voice", "function": "net_control"}, {"band": "40m", "mode": "SSB"}])
    assert station["version"] == 1 and len(station["combinations"]) == 2
    assert all(c["readiness"]["state"] == "not_tested" for c in station["combinations"])
    path = f"/{team.id}/members/{rec.id}/stations/{station['id']}"
    keep = combo_id(station, "2m", "FM voice", "net_control")
    gone = combo_id(station, "40m", "SSB")
    station = await add_test(client, team, rec, user, station, gone, notes="Secret test note", endpoint="K0EMB")

    bad = [
        [{"band": "11m", "mode": "SSB"}],
        [{"band": "2m", "mode": "FM voice", "path": "rf_peer"}],  # a path on a non-Winlink combination
        [{"band": "2m", "mode": "FM voice"}, {"band": "2m", "mode": "FM voice"}],
        [{"id": 999999, "band": "2m", "mode": "FM voice"}],
        [{"band": "2m", "mode": "FM voice", "function": "teleport"}],
    ]
    for combinations in bad:
        refused = await call(client, "PATCH", path, user, {"version": 1, "combinations": combinations})
        assert refused.status_code == 422, (combinations, refused.text)
    assert (await call(client, "PATCH", path, user, {"version": 1, "combinations": None})).status_code == 422

    # Keep one (changed in place, same id), drop one, add one.
    changed = await call(client, "PATCH", path, user, {"version": 1, "combinations": [
        {"id": keep, "band": "2m", "mode": "FM voice", "function": "relay"},
        {"band": "2m", "mode": "Winlink", "path": "rf_gateway"}]})
    assert changed.status_code == 200, changed.text
    station = changed.json()
    assert station["version"] == 2
    assert [(c["id"] == keep, c["function"], c["path"]) for c in station["combinations"]] == \
        [(True, "relay", None), (False, None, "rf_gateway")]
    # The removed combination's test stays in the history, named by what was tested.
    assert station["tests"][0]["combination_id"] is None
    assert station["tests"][0]["combination"] == {"band": "40m", "mode": "SSB", "function": None, "path": None}
    same = await call(client, "PATCH", path, user, {"version": 2, "combinations": [
        {"id": c["id"], "band": c["band"], "mode": c["mode"], "function": c["function"], "path": c["path"]}
        for c in station["combinations"]]})
    assert same.json()["version"] == 2  # nothing changed

    # Removing the station removes its combinations and tests.
    assert (await call(client, "DELETE", path, user, {"version": 2})).status_code == 200
    db.expire_all()
    assert not (await db.scalars(select(TeamStationCombination))).all()
    assert not (await db.scalars(select(TeamStationTest))).all()

    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("membership.station_%"))
                             .order_by(TeamHistory.id))).all()
    assert [r.action for r in rows] == ["membership.station_added", "membership.station_test_added",
                                        "membership.station_updated", "membership.station_removed"]
    assert json.loads(rows[0].details)["fields"] == ["kind", "name", "combinations"]
    assert json.loads(rows[2].details)["fields"] == ["combinations"]
    test_row = json.loads(rows[1].details)
    assert test_row["station"] == "Home" and test_row["combination"]["band"] == "40m"
    text = " ".join(r.details for r in rows)
    assert "Secret test note" not in text and "K0EMB" not in text


# ========== WHO READS AND CHANGES TESTS ==========

async def test_who_records_reviews_and_reads_tests(client, db, owner):
    team, users, recs = await world(db, owner)
    rec, user = recs["member"], users["member"]
    station = await add_station(client, team, rec, user, kind="home", combinations=[{"band": "2m", "mode": "FM voice"}])
    cid = combo_id(station, "2m", "FM voice")
    path = f"/{team.id}/members/{rec.id}/stations/{station['id']}/tests"

    # The member records their own: reported. They cannot review it.
    station = await add_test(client, team, rec, user, station, cid, notes="Member note")
    own = station["tests"][0]
    assert own["status"] == "reported" and own["may_change"] is True and own["recorded_by"] == user.callsign
    assert (await call(client, "POST", f"{path}/{own['id']}/review", user, {"version": 1})).status_code == 403
    assert (await call(client, "PATCH", f"{path}/{own['id']}", user,
                       {"version": 1, "result": "partial"})).status_code == 200
    # Staff over the record record as reviewed; the member cannot change or remove that one.
    station = await add_test(client, team, rec, users["unitmgr"], station, cid, result="failed")
    staff_test = station["tests"][0]
    assert staff_test["status"] == "reviewed" and staff_test["reviewed_by"] == users["unitmgr"].callsign
    for method, suffix, body in (("PATCH", "", {"version": 1, "result": "worked"}), ("DELETE", "", {"version": 1})):
        refused = await call(client, method, f"{path}/{staff_test['id']}{suffix}", user, body)
        assert refused.status_code == 403
    record = (await call(client, "GET", f"/{team.id}/members/{rec.id}", user)).json()
    assert [t["may_change"] for t in record["stations"][0]["tests"]] == [False, True]
    assert record["actions"]["review_station_tests"] is False
    # The unit manager reviews the member's; staff may change a reviewed test, which stays reviewed.
    reviewed = await call(client, "POST", f"{path}/{own['id']}/review", users["unitmgr"], {"version": 2})
    assert reviewed.status_code == 200
    changed = await call(client, "PATCH", f"{path}/{staff_test['id']}", owner, {"version": 1, "notes": "Fixed"})
    assert changed.status_code == 200
    assert next(t for t in changed.json()["tests"] if t["id"] == staff_test["id"])["status"] == "reviewed"
    stale = await call(client, "PATCH", f"{path}/{staff_test['id']}", owner, {"version": 1, "notes": "Again"})
    assert stale.status_code == 409
    # A future date and a path on a non-Winlink combination are refused.
    await add_test(client, team, rec, user, station, cid, expect=422, tested_on=(TODAY + 3 * DAY).isoformat())
    await add_test(client, team, rec, user, station, cid, expect=422, path="rf_peer")
    await add_test(client, team, rec, user, station, 999999, expect=404)

    # A teammate reads no tests and records none; the unit manager cannot reach South's record.
    mate_view = (await call(client, "GET", f"/{team.id}/members/{rec.id}", users["mate"])).json()
    assert "stations" not in mate_view
    assert (await call(client, "POST", path, users["mate"],
                       {"combination_id": cid, "tested_on": TODAY.isoformat(), "result": "worked"})).status_code == 403
    south = await add_station(client, team, recs["south"], owner, kind="home",
                              combinations=[{"band": "2m", "mode": "FM voice"}])
    south_path = f"/{team.id}/members/{recs['south'].id}/stations/{south['id']}/tests"
    assert (await call(client, "POST", south_path, users["unitmgr"],
                       {"combination_id": south["combinations"][0]["id"], "tested_on": TODAY.isoformat(),
                        "result": "worked"})).status_code == 403
    # The staff view carries the member's test notes (read like the station's own notes).
    staff_view = (await call(client, "GET", f"/{team.id}/members/{rec.id}", users["unitmgr"])).json()
    assert any(t["notes"] == "Member note" for t in staff_view["stations"][0]["tests"])
    assert staff_view["actions"]["review_station_tests"] is True
    # Once reviewed, only staff remove it.
    own_now = next(t for t in staff_view["stations"][0]["tests"] if t["id"] == own["id"])
    assert (await call(client, "DELETE", f"{path}/{own['id']}", user, {"version": own_now["version"]})).status_code == 403
    assert (await call(client, "DELETE", f"{path}/{own['id']}", owner, {"version": own_now["version"]})).status_code == 200

    actions = [r.action for r in (await db.scalars(select(TeamHistory).where(
        TeamHistory.action.like("membership.station_test_%")).order_by(TeamHistory.id))).all()]
    assert actions == ["membership.station_test_added", "membership.station_test_changed",
                       "membership.station_test_added", "membership.station_test_reviewed",
                       "membership.station_test_changed", "membership.station_test_removed"]


# ========== THE SEARCH ROUTE ==========

async def test_search_scope_access_and_validation(client, db, owner):
    team, users, recs = await world(db, owner)
    trainee = await extra(db, team, "Trainee")
    trainee_station = {"kind": "home", "bands": ["2m"]}
    await add_station(client, team, trainee, owner, **trainee_station)
    trainee.stage = "trainee"
    await db.commit()
    line = {"lines": [{"band": "2m"}]}
    found = groups(await search(client, team, owner, **line))
    assert trainee.id not in found
    owner_record = (await call(client, "GET", f"/{team.id}/me", owner)).json()["membership_id"]
    assert set(found) == {recs["member"].id, recs["mate"].id, recs["mgr"].id, recs["south"].id, owner_record}
    assert set(found.values()) == {"not_stated"}
    assert groups(await search(client, team, owner, include=["trainee"], **line))[trainee.id] == "matches"
    # A unit manager searches the records they may read; the rest are counted.
    scoped = await search(client, team, users["unitmgr"], **line)
    assert recs["south"].id not in groups(scoped) and scoped["not_searched"] == 2
    # Only roster staff search.
    q = {"q": json.dumps(line)}
    for viewer in (users["member"], users["mate"], users["section"]):
        response = await client.get(f"/api/teams/{team.id}/roster/station-search", params=q, headers=auth_headers(viewer))
        assert response.status_code == 403
    for bad in ({}, {"lines": [{}]}, {"lines": [{"band": "11m"}]}, {"lines": [{"path": "smoke"}]},
                {"lines": [{"band": "2m"}], "join": "either"}, {"lines": [{"band": "2m"}], "include": ["historical"]}):
        response = await client.get(f"/api/teams/{team.id}/roster/station-search", params={"q": json.dumps(bad)},
                                    headers=auth_headers(owner))
        assert response.status_code == 422, (bad, response.text)
    not_json = await client.get(f"/api/teams/{team.id}/roster/station-search", params={"q": "band=2m"},
                                headers=auth_headers(owner))
    assert not_json.status_code == 422
    # Training needs the team to have chosen its training.
    response = await client.get(f"/api/teams/{team.id}/roster/station-search",
                                params={"q": json.dumps({"training": "recorded"})}, headers=auth_headers(owner))
    assert response.status_code == 422

