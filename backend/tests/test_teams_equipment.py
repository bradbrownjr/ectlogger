"""Member equipment: personal items shared between stations (teams/equipment.py,
routers/teams_equipment.py, routers/teams_stations.py; TEAM-MANAGEMENT-NOTES.md
5.9, roadmap M3-3).

Who reads and changes items and who reads a serial number; the lines derived
from items two stations share, both ways; an out-of-service item in the
station search (the one match rule, never "does not match"); a swapped item
asking for a retest; a member with no items reading exactly as before; another
member's item ids refused; removing an item a station uses; and a history that
never holds a serial number. Every route's refusals for other teams are in
test_teams_gate.py."""
import json
from datetime import datetime, timezone

import pytest
from sqlalchemy import select, text

from app.models import TeamHistory, TeamMemberEquipment, TeamStationEquipment
from app.teams import access as A
from tests.conftest import auth_headers
from tests.test_team_access import acc, target
from tests.test_teams_station_capabilities import add_station, add_test, combo_id, groups, member, search
from tests.test_teams_stations import call, world

pytestmark = pytest.mark.asyncio
SERIAL = "SN-4F2A-0099"
NOTE = "Bought used, firmware 1.07"
REASON = "Final amp failed, at the repair shop"


async def add_item(client, team, rec, user, expect=201, **body):
    body = {"category": "radio", "make_model": "Yaesu FT-991A", **body}
    response = await call(client, "POST", f"/{team.id}/members/{rec.id}/equipment", user, body)
    assert response.status_code == expect, response.text
    return response.json()


async def record(client, team, rec, user):
    response = await call(client, "GET", f"/{team.id}/members/{rec.id}", user)
    assert response.status_code == 200, response.text
    return response.json()


# ========== ADDING, CHANGING AND REMOVING ==========

async def test_member_adds_changes_and_removes_an_item(client, db, owner):
    team, users, recs = await world(db, owner)
    user, rec = users["member"], recs["member"]
    item = await add_item(client, team, rec, user, serial=SERIAL, note=NOTE)
    assert item["status"] == "in_service" and item["version"] == 1 and item["used_by"] == []
    assert item["serial"] == SERIAL and item["note"] == NOTE
    assert item["confirmed_on"] == datetime.now(timezone.utc).date().isoformat()

    shown = await record(client, team, rec, user)
    assert [i["make_model"] for i in shown["equipment"]] == ["Yaesu FT-991A"]
    path = f"/{team.id}/members/{rec.id}/equipment/{item['id']}"

    stale = await call(client, "PATCH", path, user, {"version": 2, "note": "x"})
    assert stale.status_code == 409
    broken = await call(client, "PATCH", path, user, {"version": 1, "status": "out_of_service",
                                                      "out_of_service_reason": REASON})
    assert broken.status_code == 200 and broken.json()["version"] == 2
    assert broken.json()["status"] == "out_of_service" and broken.json()["out_of_service_reason"] == REASON
    unchanged = await call(client, "PATCH", path, user, {"version": 2, "note": NOTE})
    assert unchanged.json()["version"] == 2
    # A reason goes with an out-of-service item only; putting it back clears the old one.
    refused = await call(client, "PATCH", path, user, {"version": 2, "status": "in_service",
                                                       "out_of_service_reason": REASON})
    assert refused.status_code == 422
    fixed = await call(client, "PATCH", path, user, {"version": 2, "status": "in_service"})
    assert fixed.status_code == 200 and fixed.json()["out_of_service_reason"] is None
    assert (await call(client, "PATCH", path, user, {"version": 3, "category": None})).status_code == 422
    assert (await call(client, "PATCH", path, user, {"version": 3, "make_model": None})).status_code == 422
    assert (await call(client, "PATCH", path, user, {"version": 3, "extra": 1})).status_code == 422
    # A bad category, a blank make and model, and a reason on a new in-service item.
    assert (await add_item(client, team, rec, user, expect=422, category="boat"))
    assert (await add_item(client, team, rec, user, expect=422, make_model="   "))
    assert (await add_item(client, team, rec, user, expect=422, out_of_service_reason="why"))

    removed = await call(client, "DELETE", path, user, {"version": 3})
    assert removed.status_code == 200
    assert "equipment" not in await record(client, team, rec, user)
    assert (await call(client, "DELETE", path, user, {"version": 3})).status_code == 404

    # History names the category, make and model and the fields changed, never the serial, note or reason.
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("membership.equipment_%"))
                             .order_by(TeamHistory.id))).all()
    assert [r.action for r in rows] == ["membership.equipment_added"] + ["membership.equipment_changed"] * 2 + [
        "membership.equipment_removed"]
    assert json.loads(rows[0].details)["make_model"] == "Yaesu FT-991A"
    assert json.loads(rows[1].details)["fields"] == ["status", "out_of_service_reason"]
    assert json.loads(rows[2].details)["fields"] == ["status", "out_of_service_reason"]
    everything = " ".join(r.details for r in rows)
    for private in (SERIAL, NOTE, REASON):
        assert private not in everything


async def test_the_serial_is_encrypted_at_rest(client, db, owner):
    team, users, recs = await world(db, owner)
    await add_item(client, team, recs["member"], users["member"], serial=SERIAL)
    stored = (await db.execute(text("SELECT serial FROM team_member_equipment"))).scalar()
    assert stored.startswith("enc1:") and SERIAL not in stored
    row = await db.scalar(select(TeamMemberEquipment).execution_options(populate_existing=True))
    assert row.serial == SERIAL


async def test_a_list_holds_a_limited_number_of_items(client, db, owner, monkeypatch):
    from app.routers import teams_equipment
    monkeypatch.setattr(teams_equipment, "MAX_EQUIPMENT", 2)
    team, users, recs = await world(db, owner)
    for _ in range(2):
        await add_item(client, team, recs["member"], users["member"])
    assert "up to 2" in (await add_item(client, team, recs["member"], users["member"], expect=422))["detail"]
    # Another member's list is counted on its own.
    await add_item(client, team, recs["mate"], users["mate"])


# ========== WHO READS AND CHANGES ==========

async def test_who_reads_and_changes_items_and_serials(client, db, owner):
    team, users, recs = await world(db, owner)
    member_path = f"/{team.id}/members/{recs['member'].id}"
    south_path = f"/{team.id}/members/{recs['south'].id}"
    await add_item(client, team, recs["member"], users["member"], serial=SERIAL, note=NOTE)
    await add_item(client, team, recs["south"], owner, serial="SOUTH-SERIAL")

    # The member reads their own item and its serial.
    own = await record(client, team, recs["member"], users["member"])
    assert own["equipment"][0]["serial"] == SERIAL and own["equipment"][0]["note"] == NOTE
    # Roster staff over the record read it too, the owner (whole team) and the North unit manager.
    for staff in (owner, users["unitmgr"]):
        seen = await record(client, team, recs["member"], staff)
        assert seen["equipment"][0]["serial"] == SERIAL
    # The unit manager covers North, not South: no equipment, no write.
    assert "equipment" not in await record(client, team, recs["south"], users["unitmgr"])
    refused = await call(client, "POST", south_path + "/equipment", users["unitmgr"],
                         {"category": "radio", "make_model": "Nope"})
    assert refused.status_code == 403
    # A teammate reads and changes nothing, even where the record is shared with the team.
    assert "equipment" not in await record(client, team, recs["member"], users["mate"])
    assert (await call(client, "POST", member_path + "/equipment", users["mate"],
                       {"category": "radio", "make_model": "Nope"})).status_code == 403
    # A member cannot reach another member's item through their own record.
    south_item = (await record(client, team, recs["south"], owner))["equipment"][0]
    moved = await call(client, "PATCH", f"{member_path}/equipment/{south_item['id']}", users["member"],
                       {"version": 1, "note": "mine"})
    assert moved.status_code == 404
    # Staff may add and change for the member; the answer carries the serial they may read.
    changed = await call(client, "PATCH", f"{member_path}/equipment/{own['equipment'][0]['id']}", owner,
                         {"version": 1, "note": "Checked by staff"})
    assert changed.status_code == 200 and changed.json()["serial"] == SERIAL
    # A stranger with no record on the team sees nothing and writes nothing.
    outsider = users["section"]
    assert (await call(client, "GET", member_path, outsider)).status_code in (403, 404)
    assert (await call(client, "POST", member_path + "/equipment", outsider,
                       {"category": "radio", "make_model": "Nope"})).status_code in (403, 404)
    # The roster never carries equipment.
    roster = (await call(client, "GET", f"/{team.id}/roster", owner)).json()
    assert all("equipment" not in row for row in roster["members"])


def test_serial_and_equipment_rules():
    """The pure rules: the item and its serial follow the record's skills and restricted groups."""
    t = target()
    own, staff = acc(membership_id=50, stage="active"), acc(roster_whole_team=True)
    support, mate = acc(is_support_admin=True), acc(stage="active", membership_id=51)
    stranger = acc()
    for viewer in (own, staff, support):
        assert A.may_see_member_equipment(viewer, t)
        assert A.may_see_member_equipment_serials(viewer, t)
    for viewer in (mate, stranger):
        assert not A.may_see_member_equipment(viewer, t)
        assert not A.may_see_member_equipment_serials(viewer, t)
    # The member and staff change; support access never writes.
    assert A.may_change_member_equipment(own, t) and A.may_change_member_equipment(staff, t)
    assert not A.may_change_member_equipment(support, t) and not A.may_change_member_equipment(mate, t)
    # Staff outside the record's units read neither the item nor its serial.
    outside = acc(roster_units=frozenset({1}))
    assert not A.may_see_member_equipment(outside, target(unit_ids=frozenset({2})))
    assert not A.may_see_member_equipment_serials(outside, target(unit_ids=frozenset({2})))


# ========== WHAT DEPLOYING COSTS ==========

async def brads_stations(client, team, rec, user):
    """Brad's example as synthetic data: an FT-991A and a laptop shared by the
    home station and the go kit, an FT-817ND only the go kit uses, a truck radio."""
    radio = await add_item(client, team, rec, user, make_model="Yaesu FT-991A", serial=SERIAL)
    laptop = await add_item(client, team, rec, user, category="computer", make_model="Laptop")
    qrp = await add_item(client, team, rec, user, make_model="Yaesu FT-817ND")
    truck_radio = await add_item(client, team, rec, user, make_model="Dual-band truck radio")
    home = await add_station(client, team, rec, user, kind="home", name="Home station",
                             item_ids=[radio["id"], laptop["id"]])
    kit = await add_station(client, team, rec, user, kind="deployable", name="Go kit",
                            item_ids=[radio["id"], laptop["id"], qrp["id"]])
    truck = await add_station(client, team, rec, user, kind="vehicle", name="Truck", item_ids=[truck_radio["id"]])
    return {"radio": radio, "laptop": laptop, "qrp": qrp, "truck_radio": truck_radio}, home, kit, truck


async def stations_of(client, team, rec, user):
    return {s["name"]: s for s in (await record(client, team, rec, user))["stations"]}


async def test_shared_items_give_taken_from_and_used_by_lines(client, db, owner):
    team, users, recs = await world(db, owner)
    items, home, kit, truck = await brads_stations(client, team, recs["member"], users["member"])
    stations = await stations_of(client, team, recs["member"], users["member"])
    # The go kit lists what it takes from the home station, in the item list's order.
    assert stations["Go kit"]["shared"] == {"taken_from": [
        {"station_id": home["id"], "station": "Home station", "kind": "home",
         "items": ["Yaesu FT-991A", "Laptop"]}], "used_by": [], "also_used_by": []}
    # The home station lists what the kit uses of it.
    assert stations["Home station"]["shared"] == {"used_by": [
        {"station_id": kit["id"], "station": "Go kit", "kind": "deployable",
         "items": ["Yaesu FT-991A", "Laptop"]}], "taken_from": [], "also_used_by": []}
    # A station sharing nothing has no lines; its own items still list, without serial or note.
    assert "shared" not in stations["Truck"]
    assert [i["make_model"] for i in stations["Truck"]["equipment"]] == ["Dual-band truck radio"]
    assert all(set(i) == {"id", "category", "make_model", "status", "out_of_service_reason"}
               for i in stations["Go kit"]["equipment"])
    # The station routes return the same lines for the one station.
    path = f"/{team.id}/members/{recs['member'].id}/stations/{kit['id']}"
    same = await call(client, "PATCH", path, users["member"], {"version": 1, "name": "Go kit"})
    assert same.json()["shared"] == stations["Go kit"]["shared"]

    # Each item says which stations use it.
    used = {i["make_model"]: [s["name"] for s in i["used_by"]]
            for i in (await record(client, team, recs["member"], users["member"]))["equipment"]}
    assert used == {"Yaesu FT-991A": ["Home station", "Go kit"], "Laptop": ["Home station", "Go kit"],
                    "Yaesu FT-817ND": ["Go kit"], "Dual-band truck radio": ["Truck"]}

    # Derived on read: take the radio off the kit and the lines follow.
    path = f"/{team.id}/members/{recs['member'].id}/stations/{kit['id']}"
    patched = await call(client, "PATCH", path, users["member"], {"version": 1, "item_ids": [items["laptop"]["id"]]})
    assert patched.status_code == 200, patched.text
    assert patched.json()["shared"]["taken_from"][0]["items"] == ["Laptop"]
    emptied = await call(client, "PATCH", path, users["member"], {"version": 2, "item_ids": []})
    assert "equipment" not in emptied.json() and "shared" not in emptied.json()
    home_now = (await stations_of(client, team, recs["member"], users["member"]))["Home station"]
    assert "shared" not in home_now and len(home_now["equipment"]) == 2


async def test_every_other_pair_that_shares_gets_an_also_used_by_line(client, db, owner):
    """Only a kit going out takes items from a fixed station. A home station and a vehicle that trade a
    radio, or two kits that share an antenna, just say they share it, on both stations."""
    team, users, recs = await world(db, owner)
    user, rec = users["member"], recs["member"]
    radio = await add_item(client, team, rec, user)
    for kind, name in (("home", "Home"), ("vehicle", "Truck"), ("deployable", "Kit A"), ("portable", "Kit B")):
        await add_station(client, team, rec, user, kind=kind, name=name, item_ids=[radio["id"]])
    stations = await stations_of(client, team, rec, user)

    def names(station, key):
        return [line["station"] for line in stations[station]["shared"][key]]

    # Both kits take it from both fixed stations; the fixed stations are used by both kits.
    assert names("Kit A", "taken_from") == ["Home", "Truck"] and names("Kit B", "taken_from") == ["Home", "Truck"]
    assert names("Truck", "used_by") == ["Kit A", "Kit B"] and names("Home", "used_by") == ["Kit A", "Kit B"]
    # The rest are "also used by", both directions: home and truck, kit and kit.
    assert names("Home", "also_used_by") == ["Truck"] and names("Truck", "also_used_by") == ["Home"]
    assert names("Kit A", "also_used_by") == ["Kit B"] and names("Kit B", "also_used_by") == ["Kit A"]
    # No pair is listed twice, and a fixed station's "also used by" never names a kit.
    assert stations["Kit A"]["shared"]["used_by"] == [] and stations["Home"]["shared"]["taken_from"] == []
    assert stations["Truck"]["shared"]["also_used_by"][0]["items"] == ["Yaesu FT-991A"]
    assert stations["Truck"]["shared"]["also_used_by"][0]["kind"] == "home"


async def test_removing_a_station_keeps_the_items(client, db, owner):
    team, users, recs = await world(db, owner)
    items, home, kit, _ = await brads_stations(client, team, recs["member"], users["member"])
    path = f"/{team.id}/members/{recs['member'].id}/stations/{kit['id']}"
    assert (await call(client, "DELETE", path, users["member"], {"version": 1})).status_code == 200
    assert len((await record(client, team, recs["member"], users["member"]))["equipment"]) == 4
    links = (await db.scalars(select(TeamStationEquipment.station_id))).all()
    assert kit["id"] not in links and links.count(home["id"]) == 2


# ========== ANOTHER MEMBER'S ITEMS ==========

async def test_item_ids_must_be_the_same_members(client, db, owner):
    team, users, recs = await world(db, owner)
    theirs = await add_item(client, team, recs["mate"], users["mate"])
    mine = await add_item(client, team, recs["member"], users["member"])
    base = f"/{team.id}/members/{recs['member'].id}/stations"
    for actor in (users["member"], owner):  # the member, and staff acting for them
        refused = await call(client, "POST", base, actor, {"kind": "home", "name": "H", "item_ids": [theirs["id"]]})
        assert refused.status_code == 422 and "equipment list" in refused.json()["detail"]
    missing = await call(client, "POST", base, users["member"], {"kind": "home", "name": "H", "item_ids": [9999]})
    assert missing.status_code == 422 and missing.json()["detail"] == refused.json()["detail"]
    station = await add_station(client, team, recs["member"], users["member"], kind="home", name="Home",
                                item_ids=[mine["id"], mine["id"]])  # each once
    assert [i["id"] for i in station["equipment"]] == [mine["id"]]
    bad = await call(client, "PATCH", f"{base}/{station['id']}", users["member"],
                     {"version": 1, "item_ids": [mine["id"], theirs["id"]]})
    assert bad.status_code == 422
    assert (await call(client, "PATCH", f"{base}/{station['id']}", users["member"],
                       {"version": 1, "item_ids": None})).status_code == 422
    # Nothing was linked, and the station was not touched.
    assert (await db.scalars(select(TeamStationEquipment.equipment_id))).all() == [mine["id"]]
    again = await stations_of(client, team, recs["member"], users["member"])
    assert again["Home"]["version"] == 1
    # The other member's own list is untouched.
    assert (await record(client, team, recs["mate"], users["mate"]))["equipment"][0]["used_by"] == []


# ========== REMOVING AN ITEM A STATION USES ==========

async def test_removing_an_item_a_station_uses_asks_first(client, db, owner):
    team, users, recs = await world(db, owner)
    items, home, kit, _ = await brads_stations(client, team, recs["member"], users["member"])
    path = f"/{team.id}/members/{recs['member'].id}/equipment/{items['radio']['id']}"
    refused = await call(client, "DELETE", path, users["member"], {"version": 1})
    assert refused.status_code == 409
    assert "Home station" in refused.json()["detail"] and "Go kit" in refused.json()["detail"]
    assert len((await record(client, team, recs["member"], users["member"]))["equipment"]) == 4

    removed = await call(client, "DELETE", path, users["member"], {"version": 1, "unlink_stations": True})
    assert removed.status_code == 200, removed.text
    stations = await stations_of(client, team, recs["member"], users["member"])
    for name in ("Home station", "Go kit"):
        assert "Yaesu FT-991A" not in [i["make_model"] for i in stations[name]["equipment"]]
        assert stations[name]["version"] == 2  # a changed station is read again
    assert stations["Go kit"]["shared"]["taken_from"][0]["items"] == ["Laptop"]
    # History: the item removed names the stations it came off, and each station is logged changed.
    removed_row = (await db.scalars(select(TeamHistory).where(
        TeamHistory.action == "membership.equipment_removed"))).one()
    details = json.loads(removed_row.details)
    assert details["unlinked_stations"] == ["Home station", "Go kit"] and details["make_model"] == "Yaesu FT-991A"
    updated = [json.loads(r.details) for r in (await db.scalars(select(TeamHistory).where(
        TeamHistory.action == "membership.station_updated")))]
    assert [d["fields"] for d in updated] == [["equipment"], ["equipment"]]
    assert SERIAL not in " ".join(r.details for r in (await db.scalars(select(TeamHistory))).all() if r.details)


# ========== THE SEARCH ==========

async def test_an_out_of_service_item_needs_confirmation_never_does_not_match(client, db, owner):
    team, users, recs = await world(db, owner)
    user, rec = users["member"], recs["member"]
    radio = await add_item(client, team, rec, user)
    antenna = await add_item(client, team, rec, user, category="antenna", make_model="Mobile whip")
    await add_station(client, team, rec, user, kind="home", name="Home", bands=["2m"], modes=["FM voice"],
                      item_ids=[radio["id"], antenna["id"]])
    # A member with the same station and no items, for comparison.
    await add_station(client, team, recs["mate"], users["mate"], kind="home", name="Home", bands=["2m"],
                      modes=["FM voice"])

    async def found():
        result = await search(client, team, owner, lines=[{"band": "2m", "mode": "FM voice"}])
        return member(result, rec), member(result, recs["mate"])

    working, plain = await found()
    assert working["group"] == plain["group"] == "matches" and "equipment" not in working["lines"][0]

    path = f"/{team.id}/members/{rec.id}/equipment/{radio['id']}"
    assert (await call(client, "PATCH", path, user, {"version": 1, "status": "out_of_service",
                                                     "out_of_service_reason": REASON})).status_code == 200
    broken, plain = await found()
    assert broken["group"] == "needs_confirmation" and plain["group"] == "matches"
    line = broken["lines"][0]
    assert (line["result"], line["equipment"]) == ("confirm", ["Yaesu FT-991A"])
    assert REASON not in json.dumps(broken)
    # Another working station of the same member answers the line: the best station counts.
    other = await add_station(client, team, rec, user, kind="vehicle", name="Truck", bands=["2m"],
                              modes=["FM voice"])
    best, _ = await found()
    assert best["group"] == "matches" and [s["name"] for s in best["lines"][0]["stations"]] == ["Truck"]
    await call(client, "DELETE", f"/{team.id}/members/{rec.id}/stations/{other['id']}", user, {"version": 1})
    # A stated fact still rules a line out: a band the station's list leaves out stays "does not match".
    result = await search(client, team, owner, lines=[{"band": "70cm"}])
    assert member(result, rec)["group"] == "does_not_match"
    assert "equipment" not in member(result, rec)["lines"][0]
    # Put back in service and the line matches again, with no equipment reason.
    assert (await call(client, "PATCH", path, user, {"version": 2, "status": "in_service"})).status_code == 200
    back, _ = await found()
    assert back["group"] == "matches" and "equipment" not in back["lines"][0]


async def test_out_of_service_adds_to_another_reason_and_orders_the_closest(client, db, owner):
    team, users, recs = await world(db, owner)
    user, rec = users["member"], recs["member"]
    radio = await add_item(client, team, rec, user)
    await call(client, "PATCH", f"/{team.id}/members/{rec.id}/equipment/{radio['id']}", user,
               {"version": 1, "status": "out_of_service"})
    # Bands not stated (unknown): needs confirmation already, now with the item named too.
    await add_station(client, team, rec, user, kind="home", name="Silent", item_ids=[radio["id"]])
    await add_station(client, team, rec, user, kind="portable", name="Plain")
    result = await search(client, team, owner, lines=[{"band": "2m"}])
    line = member(result, rec)["lines"][0]
    # The station with nothing wrong is the closest to a match.
    assert [s["name"] for s in line["stations"]] == ["Plain"] and "equipment" not in line


# ========== RETEST ==========

async def test_swapping_an_item_asks_for_a_retest(client, db, owner):
    team, users, recs = await world(db, owner)
    user, rec = users["member"], recs["member"]
    old = await add_item(client, team, rec, user, make_model="Yaesu FT-991A")
    new = await add_item(client, team, rec, user, make_model="Icom IC-7300")
    station = await add_station(client, team, rec, user, kind="home", name="Home", bands=["2m"],
                                modes=["FM voice"], item_ids=[old["id"]],
                                combinations=[{"band": "2m", "mode": "FM voice"}])
    cid = combo_id(station, "2m", "FM voice")
    tested = await add_test(client, team, rec, user, station, cid)
    readiness = tested["combinations"][0]["readiness"]
    assert (readiness["state"], readiness["changed"]) == ("worked", [])
    base = f"/{team.id}/members/{rec.id}/stations/{station['id']}"

    # Renaming the item in place is the same item: no retest.
    renamed = await call(client, "PATCH", f"/{team.id}/members/{rec.id}/equipment/{old['id']}", user,
                         {"version": 1, "make_model": "Yaesu FT-991A (rev 2)"})
    assert renamed.status_code == 200
    detail = (await stations_of(client, team, rec, user))["Home"]
    assert detail["combinations"][0]["readiness"]["state"] == "worked"

    swapped = await call(client, "PATCH", base, user, {"version": 1, "item_ids": [new["id"]]})
    assert swapped.status_code == 200, swapped.text
    readiness = swapped.json()["combinations"][0]["readiness"]
    assert (readiness["state"], readiness["changed"]) == ("retest", ["equipment"])
    # Putting the original back brings the test back; so does a search asking for a tested combination.
    back = await call(client, "PATCH", base, user, {"version": 2, "item_ids": [old["id"]]})
    assert back.json()["combinations"][0]["readiness"]["state"] == "worked"
    await call(client, "PATCH", base, user, {"version": 3, "item_ids": [new["id"]]})
    result = await search(client, team, owner, lines=[{"band": "2m", "mode": "FM voice"}], tested=True)
    line = member(result, rec)["lines"][0]
    assert (line["result"], line["test"], line["changed"]) == ("confirm", "retest", ["equipment"])
    # A new test on the new setup is current again.
    again = await add_test(client, team, rec, user, swapped.json(), cid)
    assert again["combinations"][0]["readiness"]["state"] == "worked"


async def test_a_station_without_items_stores_the_setup_it_always_did(client, db, owner):
    from app.models import TeamStationTest
    team, users, recs = await world(db, owner)
    station = await add_station(client, team, recs["member"], users["member"], kind="home", name="Home",
                                bands=["2m"], modes=["FM voice"], combinations=[{"band": "2m", "mode": "FM voice"}])
    await add_test(client, team, recs["member"], users["member"], station, combo_id(station, "2m", "FM voice"))
    setup = json.loads((await db.scalar(select(TeamStationTest.setup))))
    assert "equipment" not in setup
    assert set(setup) == {"antenna", "band", "band_listed", "function", "max_power_watts", "mode", "mode_listed",
                          "path", "power_sources"}


# ========== A MEMBER WITH NO ITEMS ==========

STATION_KEYS = {"id", "kind", "name", "bands", "modes", "max_power_watts", "power_sources", "backup_hours",
                "antenna", "notes", "status", "updated_at", "version", "combinations", "tests"}
LINE_KEYS = {"result", "stations", "missing", "unstated", "no_combination", "lists_only", "from_lists", "test",
             "changed"}


async def test_a_member_with_no_items_reads_exactly_as_before(client, db, owner):
    team, users, recs = await world(db, owner)
    user, rec = users["member"], recs["member"]
    station = await add_station(client, team, rec, user, kind="home", name="Home", bands=["2m"], modes=["FM voice"])
    assert set(station) == STATION_KEYS
    shown = await record(client, team, rec, user)
    assert "equipment" not in shown and set(shown["stations"][0]) == STATION_KEYS
    patched = await call(client, "PATCH", f"/{team.id}/members/{rec.id}/stations/{station['id']}", user,
                         {"version": 1, "name": "Shack"})
    assert set(patched.json()) == STATION_KEYS
    result = await search(client, team, owner, lines=[{"band": "2m"}])
    assert set(member(result, rec)["lines"][0]) == LINE_KEYS
    assert set(result) == {"members", "not_searched"}
    downloaded = (await call(client, "GET", f"/{team.id}/me/export.json", user)).json()
    assert "equipment" not in downloaded and set(downloaded["stations"][0]) == STATION_KEYS
    # Having an item that no station uses changes only the member's own list.
    await add_item(client, team, rec, user)
    after = await record(client, team, rec, user)
    assert set(after["stations"][0]) == STATION_KEYS and len(after["equipment"]) == 1


# ========== THE MEMBER'S OWN DOWNLOAD ==========

async def test_own_download_includes_items_with_their_serials(client, db, owner):
    team, users, recs = await world(db, owner)
    items, home, kit, _ = await brads_stations(client, team, recs["member"], users["member"])
    downloaded = await call(client, "GET", f"/{team.id}/me/export.json", users["member"])
    assert downloaded.status_code == 200, downloaded.text
    data = downloaded.json()
    radio = next(i for i in data["equipment"] if i["make_model"] == "Yaesu FT-991A")
    assert radio["serial"] == SERIAL and [s["name"] for s in radio["used_by"]] == ["Home station", "Go kit"]
    named = {s["name"]: s for s in data["stations"]}
    assert named["Go kit"]["shared"]["taken_from"][0]["station"] == "Home station"
    # A station lists items without their serial numbers.
    assert all("serial" not in i for s in data["stations"] for i in s["equipment"])
