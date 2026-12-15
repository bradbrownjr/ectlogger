"""Member stations and the roster's station search (teams/stations.py,
routers/teams_stations.py). Who reads and changes stations, unknown versus
none, one station versus several lines, the Not stated group, and a stale
version. Combinations, tests and the acceptance scenarios are in
test_teams_station_capabilities.py.
Every route's refusals for other viewers are in test_teams_gate.py."""
import json
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models import TeamGrant, TeamHistory, TeamMemberProfile, TeamMembership, TeamUnit, TeamUnitAssignment, User
from app.teams.service import create_team
from app.teams.stations import Requirement, search_member
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)


async def _user(db, key):
    user = User(email=f"{key}@example.test", callsign=f"N1{key[:4].upper()}", name=key.title(), is_active=True)
    db.add(user)
    await db.flush()
    return user


async def _record(db, team, user=None, *, unit=None, stage="active", **profile):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, created_at=NOW)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, email_mode="account" if user else "own", **profile))
    if unit is not None:
        db.add(TeamUnitAssignment(membership_id=member.id, unit_id=unit.id, is_primary=True, created_at=NOW))
    await db.flush()
    return member


async def world(db, owner):
    team = await create_team(db, owner, name="County")
    team.discoverable = True
    north = TeamUnit(team_id=team.id, name="North", created_at=NOW)
    south = TeamUnit(team_id=team.id, name="South", created_at=NOW)
    db.add_all([north, south])
    await db.flush()
    users = {k: await _user(db, k) for k in ("member", "mate", "unitmgr", "section")}
    member = await _record(db, team, users["member"], unit=north)
    mate = await _record(db, team, users["mate"], unit=north, share_with_team=True)
    mgr = await _record(db, team, users["unitmgr"], unit=north)
    db.add(TeamGrant(membership_id=mgr.id, kind="roster_manager", unit_id=north.id, granted_at=NOW))
    southerner = await _record(db, team, first_name="Sam", last_name="South", unit=south)
    await db.commit()
    return team, users, {"member": member, "mate": mate, "mgr": mgr, "south": southerner}


async def call(client, method, path, user, data=None):
    kwargs = {"headers": auth_headers(user) if user else {}}
    if data is not None:
        kwargs["json"] = data
    return await client.request(method, "/api/teams" + path, **kwargs)


HOME = {"kind": "home", "name": "Home station", "bands": ["40m", "80m", "2m"], "modes": ["SSB", "FM voice"],
        "power_sources": ["grid", "battery"], "backup_hours": 12, "max_power_watts": 100,
        "antenna": "Dipole", "notes": "FT-991A, also deployable"}


async def test_member_adds_edits_and_removes_own_station(client, db, owner):
    team, users, recs = await world(db, owner)
    path = f"/{team.id}/members/{recs['member'].id}/stations"
    created = await call(client, "POST", path, users["member"], {**HOME, "bands": ["2m", "40m", "80m", "2m"]})
    assert created.status_code == 201, created.text
    station = created.json()
    # Stored in the fixed list's order, each band once.
    assert station["bands"] == ["80m", "40m", "2m"]
    assert station["status"] == "reported" and station["version"] == 1

    record = (await call(client, "GET", f"/{team.id}/members/{recs['member'].id}", users["member"])).json()
    assert [s["name"] for s in record["stations"]] == ["Home station"]
    assert "skills" in record["write_groups"]

    sid = station["id"]
    stale = await call(client, "PATCH", f"{path}/{sid}", users["member"], {"version": 2, "name": "Shack"})
    assert stale.status_code == 409
    changed = await call(client, "PATCH", f"{path}/{sid}", users["member"], {"version": 1, "name": "Shack", "modes": []})
    assert changed.status_code == 200 and changed.json()["version"] == 2 and changed.json()["modes"] == []
    unchanged = await call(client, "PATCH", f"{path}/{sid}", users["member"], {"version": 2, "name": "Shack"})
    assert unchanged.json()["version"] == 2
    bad = await call(client, "POST", path, users["member"], {"kind": "home", "name": "X", "bands": ["11m"]})
    assert bad.status_code == 422
    null_list = await call(client, "PATCH", f"{path}/{sid}", users["member"], {"version": 2, "bands": None})
    assert null_list.status_code == 422

    removed = await call(client, "DELETE", f"{path}/{sid}", users["member"], {"version": 2})
    assert removed.status_code == 200

    # History names fields only, never a value.
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("membership.station_%"))
                             .order_by(TeamHistory.id))).all()
    assert [r.action for r in rows] == ["membership.station_added", "membership.station_updated",
                                        "membership.station_removed"]
    assert json.loads(rows[1].details)["fields"] == ["name", "modes"]
    text = " ".join(r.details for r in rows)
    assert "Shack" not in text and "FT-991A" not in text and "Dipole" not in text


async def test_who_reads_and_changes_stations(client, db, owner):
    team, users, recs = await world(db, owner)
    south_path = f"/{team.id}/members/{recs['south'].id}"
    assert (await call(client, "POST", south_path + "/stations", owner, HOME)).status_code == 201
    member_path = f"/{team.id}/members/{recs['member'].id}"
    assert (await call(client, "POST", member_path + "/stations", owner, HOME)).status_code == 201

    # A teammate reads neither record's stations and changes nothing.
    mate_view = (await call(client, "GET", member_path, users["mate"])).json()
    assert "stations" not in mate_view
    assert (await call(client, "POST", member_path + "/stations", users["mate"], HOME)).status_code == 403
    # The unit manager covers North: the member's record, not South's.
    assert "stations" in (await call(client, "GET", member_path, users["unitmgr"])).json()
    assert "stations" not in (await call(client, "GET", south_path, users["unitmgr"])).json()
    assert (await call(client, "POST", member_path + "/stations", users["unitmgr"], HOME)).status_code == 201
    assert (await call(client, "POST", south_path + "/stations", users["unitmgr"], HOME)).status_code == 403
    # The roster never carries stations.
    roster = (await call(client, "GET", f"/{team.id}/roster", owner)).json()
    assert all("stations" not in row for row in roster["members"])
    # A member cannot touch another member's station through their own record.
    south_station = (await call(client, "GET", south_path, owner)).json()["stations"][0]
    moved = await call(client, "PATCH", f"{member_path}/stations/{south_station['id']}", users["member"],
                       {"version": 1, "name": "Mine"})
    assert moved.status_code == 404
    # Only roster staff search.
    searched = await client.get(f"/api/teams/{team.id}/roster/station-search", headers=auth_headers(users["member"]),
                                params={"q": json.dumps({"lines": [{"band": "2m"}]})})
    assert searched.status_code == 403


def _s(sid, kind, bands=(), modes=()):
    return {"id": sid, "name": f"S{sid}", "kind": kind, "bands": list(bands), "modes": list(modes),
            "power_sources": [], "backup_hours": None, "max_power_watts": None, "combinations": []}


def _group(stations, *lines, join="all"):
    return search_member(stations, [Requirement(**line) for line in lines], join=join)["group"]


def test_matching_unknown_is_not_none():
    """The old Can do cases, as requirement lines: one line holds on one
    station; one line per value joined by ALL lets stations share the work
    (the old "across stations")."""
    home = _s(1, "home", ["40m"], ["SSB"])
    truck = _s(2, "vehicle", ["2m"], ["FM voice", "DMR"])
    silent = _s(3, "portable")  # bands and modes not stated
    # A band on each of two stations: each line may use a different station.
    assert _group([home, truck], {"band": "40m"}, {"band": "2m"}) == "matches"
    assert _group([home, truck], {"band": "40m", "mode": "DMR"}) == "does_not_match"
    # One band on the list names the pairing: 2m DMR on the truck is the member's report.
    assert _group([home, truck], {"band": "2m", "mode": "DMR"}) == "matches"
    # No stations: not stated. Only unstated lists: needs confirmation, never "no".
    assert _group([], {"band": "2m"}) == "not_stated"
    assert _group([silent], {"band": "2m"}) == "needs_confirmation"
    assert _group([home, silent], {"band": "40m"}, {"band": "2m"}) == "needs_confirmation"
    # A stated list that rules it out is "no".
    assert _group([home], {"band": "2m"}) == "does_not_match"
    # Kind narrows the stations a line may use.
    assert _group([home, truck], {"band": "2m", "kinds": ("home",)}) == "does_not_match"
    assert _group([home, truck], {"kinds": ("vehicle",)}) == "matches"


async def search(client, team, user, **query):
    return await client.get(f"/api/teams/{team.id}/roster/station-search", params={"q": json.dumps(query)},
                            headers=auth_headers(user))


async def test_station_search_lines_and_not_stated(client, db, owner):
    team, users, recs = await world(db, owner)
    root = f"/{team.id}"
    add = lambda rec, body: call(client, "POST", f"{root}/members/{rec.id}/stations", owner, body)
    await add(recs["member"], {"kind": "home", "name": "Home", "bands": ["40m"], "modes": ["SSB"]})
    await add(recs["member"], {"kind": "vehicle", "name": "Truck", "bands": ["2m"], "modes": ["FM voice"]})
    await add(recs["mate"], {"kind": "portable", "name": "Go kit", "bands": ["2m", "40m"], "modes": ["FM voice", "SSB"]})
    # recs["south"] has no stations; the unit manager also has none.

    def found(response):
        assert response.status_code == 200, response.text
        return {m["membership_id"]: m for m in response.json()["members"]}

    # One station with both bands: a line names one band, so ask with a kind that only the go kit has.
    one = found(await search(client, team, owner, lines=[{"band": "2m", "kinds": ["portable"]},
                                                         {"band": "40m", "kinds": ["portable"]}]))
    assert one[recs["mate"].id]["group"] == "matches"
    assert one[recs["mate"].id]["lines"][0]["stations"][0]["name"] == "Go kit"
    owner_record = (await call(client, "GET", f"{root}/me", owner)).json()["membership_id"]
    assert {mid for mid, m in one.items() if m["group"] == "not_stated"} == {recs["south"].id, recs["mgr"].id,
                                                                            owner_record}

    across = found(await search(client, team, owner, lines=[{"band": "2m"}, {"band": "40m"}]))
    assert {mid for mid, m in across.items() if m["group"] == "matches"} == {recs["member"].id, recs["mate"].id}
    member_lines = across[recs["member"].id]["lines"]
    assert [line["stations"][0]["name"] for line in member_lines] == ["Truck", "Home"]

    kinds = found(await search(client, team, owner, lines=[{"band": "2m", "kinds": ["vehicle"]}]))
    assert {mid for mid, m in kinds.items() if m["group"] == "matches"} == {recs["member"].id}

    # A unit manager searches only records they may read; the rest are counted.
    scoped = await search(client, team, users["unitmgr"], lines=[{"band": "2m"}])
    assert recs["south"].id not in found(scoped)
    assert scoped.json()["not_searched"] == 2  # South's record and the owner's, both outside North
    assert (await search(client, team, owner, lines=[{"band": "11m"}])).status_code == 422
