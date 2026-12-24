"""Team coverage (app/teams/coverage.py, routers/teams_coverage.py; roadmap
M4-5): which of the team's locations reach each other, read from its nets and
from results typed in.

The net used here is shaped like the one it was asked for (a closed SET with
an EOC, shelters and heard reports, linked to the team afterward). Pinned:
- matching works on a closed net whose log was sent, and changes nothing on it
- direction is never guessed, and a pair with no result is "untested"
- the newest result wins, and an older two-way one is still mentioned
- a teammate never reads the name of a location the team doesn't staff, and
  never a wrong status because one was left out
Synthetic data only.
"""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models import (
    AuditEvent, CanHearReport, CheckIn, CoverageAccess, CoverageSite, Frequency, Net, NetStatus, StationStatus, TeamHistory,
    TeamLocation,
)
from app.teams.coverage import coverage_position, location_from_site
from tests.conftest import auth_headers
from tests.test_admin_mode import _enroll, _headers, _open
from tests.test_teams_custom_fields import call
from tests.test_teams_locations import HIDDEN, _location, world

pytestmark = pytest.mark.asyncio
DAY = datetime(2026, 10, 24, 14, 0)


async def drill(db, team, owner, *, day=DAY, status=NetStatus.CLOSED, linked=True, demo=False):
    """EOC and shelter hear each other; the POD hears only the shelter, which
    hears it back; the annex is heard by the EOC and hears nothing."""
    channel = await db.scalar(select(Frequency).where(Frequency.frequency == "146.520"))
    if channel is None:
        channel = Frequency(frequency="146.520", mode="FM")
        db.add(channel)
    net = Net(name="Simulated Emergency Test", owner_id=owner.id, team_id=team.id if linked else None, status=status,
              started_at=day, closed_at=day + timedelta(hours=3), log_sent_at=day + timedelta(hours=4), log_revision=0,
              propagation_logging_enabled=True, is_demo=demo)
    db.add(net)
    await db.flush()
    names = {"eoc": ("County EOC", "eoc", True), "school": ("Riverside School Shelter", "shelter", True),
             "pod": ("Hillside pod", "pod", False), "annex": ("Town Annex", "office", True)}
    sites = {key: CoverageSite(net_id=net.id, name=name, site_type=kind, is_supported=ok, notes="site-note")
             for key, (name, kind, ok) in names.items()}
    db.add_all(sites.values())
    await db.flush()
    rows = {key: CheckIn(net_id=net.id, callsign=f"W1{key[:3].upper()}", name="", location="", coverage_site_id=site.id,
                         status=StationStatus.CHECKED_IN, checked_in_at=day, frequency_id=channel.id)
            for key, site in sites.items()}
    rows["school"].radio_placement, rows["school"].radio_model, rows["school"].power = "installed", "FT-991A", "50W"
    db.add_all(rows.values())
    await db.flush()
    for a, b in (("eoc", "school"), ("school", "eoc"), ("school", "pod"), ("pod", "school"), ("eoc", "annex")):
        db.add(CanHearReport(net_id=net.id, reporter_check_in_id=rows[a].id, heard_check_in_id=rows[b].id,
                             frequency_id=channel.id, reported_at=day))
    await db.commit()
    return net.id, {key: site.id for key, site in sites.items()}, {key: row.id for key, row in rows.items()}


async def matched(client, db, owner):
    team, users, ids = await world(db, owner)
    net_id, sites, rows = await drill(db, team, owner)
    response = await call(client, "PUT", f"/{team.id}/coverage/nets/{net_id}", owner, {"matches": [
        {"site_id": sites["eoc"], "location_id": ids["eoc"]}, {"site_id": sites["school"], "location_id": ids["school"]},
        {"site_id": sites["pod"], "location_id": ids["hidden"]}, {"site_id": sites["annex"], "add": True}]})
    assert response.status_code == 200, response.text
    ids["annex"] = next(s["team_location_id"] for s in response.json()["sites"] if s["id"] == sites["annex"])
    return team, users, ids, net_id, sites, rows


async def read(client, team, user):
    response = await call(client, "GET", f"/{team.id}/coverage", user)
    assert response.status_code == 200, response.text
    return response.json(), {row["name"]: row for row in response.json()["locations"]}


# ========== MATCHING ==========

async def test_a_closed_net_can_be_linked_and_its_sites_matched_afterward(client, db, owner):
    team, _, ids = await world(db, owner)
    net_id, sites, rows = await drill(db, team, owner, linked=False)
    assert (await call(client, "GET", f"/{team.id}/coverage/nets", owner)).json() == []
    linked = await client.put(f"/api/nets/{net_id}", json={"team_id": team.id}, headers=auth_headers(owner))
    assert linked.status_code == 200, linked.text
    net = (await call(client, "GET", f"/{team.id}/coverage/nets", owner)).json()[0]
    assert net["date"] == "2026-10-24"
    suggested = {s["name"]: s["suggested_location_id"] for s in net["sites"]}
    # The same name in other capitals is offered; "County EOC" isn't "Example County EOC".
    assert suggested == {"County EOC": None, "Riverside School Shelter": ids["school"], "Hillside pod": None, "Town Annex": None}
    # Nothing counts until a person matches it.
    assert all(row["status"] in ("hub", "untested") for row in (await read(client, team, owner))[0]["locations"])
    response = await call(client, "PUT", f"/{team.id}/coverage/nets/{net_id}", owner,
                          {"matches": [{"site_id": sites["school"], "location_id": ids["school"]}, {"site_id": sites["annex"], "add": True}]})
    assert response.status_code == 200, response.text
    stored = await db.get(Net, net_id, populate_existing=True)
    assert (stored.status, stored.log_revision) == (NetStatus.CLOSED, 0)
    annex = await db.scalar(select(TeamLocation).where(TeamLocation.name == "Town Annex"))
    assert (annex.location_type, annex.is_supported, annex.notes) == ("ema_office", True, "site-note")
    actions = (await db.scalars(select(TeamHistory.action).where(TeamHistory.team_id == team.id))).all()
    assert "team.coverage_sites_matched" in actions and "team.location_added" in actions


@pytest.mark.parametrize("site, expected", [
    (dict(address="3 School St", location="Standish, ME"), ("3 School St, Standish, ME", None)),
    (dict(address="3 School St, Standish, ME 04084", location="Standish, ME"), ("3 School St, Standish, ME 04084", None)),
    (dict(location="Standish, ME"), ("Standish, ME", None)),
    (dict(address="3 School St", location="FN43rs"), ("3 School St", "FN43rs")),
    (dict(location="FN43rs", latitude=43.7, longitude=-70.5), (None, "43.7, -70.5")),
])
async def test_a_site_added_to_the_list_keeps_its_town(site, expected):
    values = location_from_site(CoverageSite(name="Gym", site_type="shelter", is_supported=True, **site), private=True)
    assert (values["address"], values["coordinates"]) == expected
    hidden = location_from_site(CoverageSite(name="Gym", site_type="shelter", notes="Key", **site), private=False)
    assert hidden["notes"] is None and "School St" not in (hidden["address"] or "")


async def test_matches_are_checked(client, db, owner):
    team, users, ids, net_id, sites, _ = await matched(client, db, owner)
    path = f"/{team.id}/coverage/nets/{net_id}"

    async def put(*matches):
        return (await call(client, "PUT", path, owner, {"matches": list(matches)})).status_code
    assert await put({"site_id": sites["annex"], "location_id": ids["eoc"]}) == 400  # two sites, one location
    assert await put({"site_id": sites["annex"], "location_id": ids["old"]}) == 400  # archived
    assert await put({"site_id": 9999, "location_id": ids["eoc"]}) == 400
    assert await put({"site_id": sites["annex"], "add": True}) == 409  # its name is on the list by now
    assert await put({"site_id": sites["annex"], "location_id": None}) == 200
    assert (await db.get(CoverageSite, sites["annex"], populate_existing=True)).team_location_id is None
    assert (await call(client, "PUT", path, users["member"], {"matches": [{"site_id": sites["annex"]}]})).status_code == 403


async def test_a_match_counts_only_while_the_net_is_the_teams(client, db, owner):
    team, _, _, net_id, _, _ = await matched(client, db, owner)
    assert (await read(client, team, owner))[1]["Riverside School shelter"]["status"] == "two_way"
    (await db.get(Net, net_id)).team_id = None
    await db.commit()
    assert (await read(client, team, owner))[1]["Riverside School shelter"]["status"] == "untested"


@pytest.mark.parametrize("extra", [dict(demo=True), dict(status=NetStatus.DRAFT), dict(status=NetStatus.CANCELLED)])
async def test_demo_and_unrun_nets_are_left_out(client, db, owner, extra):
    team, _, _ = await world(db, owner)
    await drill(db, team, owner, **extra)
    assert (await call(client, "GET", f"/{team.id}/coverage/nets", owner)).json() == []


# ========== WHAT IT SAYS ==========

async def test_status_of_each_location(client, db, owner):
    team, _, ids, net_id, _, _ = await matched(client, db, owner)
    body, rows = await read(client, team, owner)
    assert body["has_hub"] and body["may_manage"]
    assert {name: row["status"] for name, row in rows.items()} == {
        "Example County EOC": "hub", "Riverside School shelter": "two_way", HIDDEN: "relay", "Town Annex": "one_way"}
    assert rows[HIDDEN]["relays"] == ["Riverside School shelter"]
    school = rows["Riverside School shelter"]
    path = next(p for p in school["paths"] if p["to_location_id"] == ids["eoc"])
    assert (path["result"], path["channel"], path["tested_on"], path["net_id"]) == ("two_way", "146.520 FM", "2026-10-24", net_id)
    assert path["radios"] == [{"callsign": "W1SCH", "radio_placement": "installed", "radio_model": "FT-991A", "power": "50W"}]
    # The radio belongs to the shelter's end, so the EOC's view of the path doesn't claim it.
    back = next(p for p in rows["Example County EOC"]["paths"] if p["to_location_id"] == ids["school"])
    assert back["radios"] == []
    assert [p["result"] for p in rows["Town Annex"]["paths"]] == ["heard_by"]


async def test_a_teammate_reads_supported_locations_and_the_same_status(client, db, owner):
    team, users, _, _, _, _ = await matched(client, db, owner)
    response = await call(client, "GET", f"/{team.id}/coverage", users["member"])
    assert HIDDEN not in response.text and "site-note" not in response.text
    body = response.json()
    assert not body["may_manage"] and not body["may_see_details"]
    assert {row["name"]: row["status"] for row in body["locations"]} == {
        "Example County EOC": "hub", "Riverside School shelter": "two_way", "Town Annex": "one_way"}
    assert all(row["coordinates"] is None for row in body["locations"])


async def test_coverage_positions_follow_location_visibility(client, db, owner):
    team, users, ids = await world(db, owner)
    point = await db.get(TeamLocation, ids["eoc"])
    point.coordinates = "43.127891, -70.563217"
    hidden = await db.get(TeamLocation, ids["hidden"])
    hidden.coordinates = "43.449955, -70.661122"
    assert coverage_position(hidden, details=False) is None

    grid_cases = {
        "Subsquare": ("fn43pc", (43 + 2.5 / 24, -72 + 15.5 * 2 / 24)),
        "Extended square": ("FN43pc37", (43 + 2.75 / 24, -72 + 15.35 * 2 / 24)),
        "Broad square": ("FN43", None),
        "Missing subsquare": ("FN4312", None),
        "Address": ("99 Example Road, Sample, ME", None),
        "Out of range": ("91, -181", None),
        "Non-finite": ("NaN, -70", None),
    }
    for name, (coordinates, _) in grid_cases.items():
        location = _location(team, name, "other")
        location.coordinates = coordinates
        db.add(location)
    await db.commit()

    _, staff = await read(client, team, owner)
    assert staff[point.name]["coordinates"] == point.coordinates
    assert staff[point.name]["position"] == dict(lat=43.127891, lon=-70.563217, approximate=False)
    assert staff[HIDDEN]["position"] == dict(lat=43.449955, lon=-70.661122, approximate=False)

    response = await call(client, "GET", f"/{team.id}/coverage", users["member"])
    assert response.status_code == 200
    for secret in (HIDDEN, "43.127891", "-70.563217", "43.449955", "-70.661122", *(case[0] for case in grid_cases.values())):
        assert secret not in response.text
    members = {row["name"]: row for row in response.json()["locations"]}
    assert all(row["coordinates"] is None for row in members.values())
    assert members[point.name]["position"] == dict(lat=43.13, lon=-70.56, approximate=True)

    for name, (_, expected) in grid_cases.items():
        if expected is None:
            assert staff[name]["position"] is None
            assert members[name]["position"] is None
        else:
            lat, lon = expected
            assert staff[name]["position"] == dict(lat=pytest.approx(lat), lon=pytest.approx(lon), approximate=False)
            assert members[name]["position"] == dict(lat=round(lat, 2), lon=round(lon, 2), approximate=True)


@pytest.mark.real_admin_mode
async def test_admin_mode_grants_staff_positions_for_that_browser(client, db, owner, admin):
    team, _, ids = await world(db, owner)
    hidden = await db.get(TeamLocation, ids["hidden"])
    hidden.coordinates = "43.449955, -70.661122"
    await _enroll(db, admin)

    url = f"/api/teams/{team.id}/coverage"
    headers = _headers(admin)
    refused = await client.get(url, headers=headers)
    assert refused.status_code == 403
    assert HIDDEN not in refused.text and "43.449955" not in refused.text

    assert (await _open(client, headers)).status_code == 200
    response = await client.get(url, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["may_see_details"] and not body["may_manage"]
    row = next(row for row in body["locations"] if row["name"] == HIDDEN)
    assert row["position"] == dict(lat=43.449955, lon=-70.661122, approximate=False)
    assert "team.support_read" in (await db.scalars(select(AuditEvent.action))).all()

    refused = await client.get(url, headers=_headers(admin, "browser-b"))
    assert refused.status_code == 403
    assert HIDDEN not in refused.text and "43.449955" not in refused.text


async def test_a_relay_a_teammate_may_not_know_of_is_not_named(client, db, owner):
    """The annex reaches the EOC only through the unstaffed POD: still "relay"
    to a teammate, with no name, rather than a wrong "no path"."""
    team, users, ids = await world(db, owner)
    for a, b in ((ids["school"], ids["hidden"]), (ids["hidden"], ids["eoc"])):
        response = await call(client, "POST", f"/{team.id}/coverage/results", owner, {
            "from_location_id": a, "to_location_id": b, "result": "two_way", "tested_on": "2025-10-04"})
        assert response.status_code == 201, response.text
    assert (await read(client, team, owner))[1]["Riverside School shelter"]["relays"] == [HIDDEN]
    row = (await read(client, team, users["member"]))[1]["Riverside School shelter"]
    assert (row["status"], row["relays"], row["paths"]) == ("relay", [], [])


async def test_the_newest_result_decides_and_older_ones_stay_listed(client, db, owner):
    team, _, ids, _, _, _ = await matched(client, db, owner)
    entry = {"from_location_id": ids["school"], "to_location_id": ids["eoc"], "channel": "146.520 FM", "note": "New roof"}
    for result, day in (("not_reached", "2024-10-05"), ("heard", "2026-11-30")):
        await call(client, "POST", f"/{team.id}/coverage/results", owner, {**entry, "result": result, "tested_on": day})
    rows = (await read(client, team, owner))[1]
    school = rows["Riverside School shelter"]
    assert (school["status"], school["last_tested"]) == ("one_way", "2026-11-30")
    paths = [p for p in school["paths"] if p["to_location_id"] == ids["eoc"]]
    assert [(p["result"], p["tested_on"]) for p in paths] == [
        ("heard", "2026-11-30"), ("two_way", "2026-10-24"), ("not_reached", "2024-10-05")]
    assert paths[2]["entry_id"] and paths[2]["note"] == "New roof"  # a superseded one can still be corrected
    assert [p["result"] for p in rows["Example County EOC"]["paths"] if p["to_location_id"] == ids["school"]] == ["heard_by", "two_way", "not_reached"]


async def test_a_repeater_tried_without_success_is_said_so(client, db, owner):
    team, _, _, net_id, sites, rows = await matched(client, db, owner)
    repeater = CoverageSite(net_id=net_id, name="Mt Example repeater", site_type="infrastructure")
    db.add(repeater)
    await db.flush()
    db.add(CoverageAccess(net_id=net_id, reporter_check_in_id=rows["annex"], target_site_id=repeater.id, reached=False,
                          note="No tone", reported_at=DAY))
    await db.commit()
    paths = (await read(client, team, owner))[1]["Town Annex"]["paths"]
    tried = next(p for p in paths if p["to_kind"] == "repeater")
    assert (tried["result"], tried["note"]) == ("not_reached", "No tone")

    # Matched to the team's own entry for it, it is still said as a repeater.
    path = f"/{team.id}/coverage/nets/{net_id}"
    response = await call(client, "PUT", path, owner, {"matches": [{"site_id": repeater.id, "add": True}]})
    assert response.status_code == 200, response.text
    listed = next(s["team_location_id"] for s in response.json()["sites"] if s["id"] == repeater.id)
    paths = (await read(client, team, owner))[1]["Town Annex"]["paths"]
    tried = next(p for p in paths if p["to_location_id"] == listed)
    assert (tried["to_kind"], tried["channel"]) == ("repeater", None)


# ========== TYPED IN ==========

async def test_typed_results_are_checked_changed_and_removed(client, db, owner):
    team, users, ids = await world(db, owner)
    path = f"/{team.id}/coverage/results"
    base = {"from_location_id": ids["school"], "to_text": "W1XYZ", "result": "two_way", "tested_on": "2024-10-05",
            "source": "2024 SET report", "power": "5W", "radio_placement": "handheld"}
    for bad in ({"to_location_id": ids["eoc"]}, {"to_text": None}, {"tested_on": "2999-01-01"}, {"result": "maybe"},
                {"to_text": None, "to_location_id": ids["school"]}):
        assert (await call(client, "POST", path, owner, {**base, **bad})).status_code == 422, bad
    assert (await call(client, "POST", path, owner, {**base, "from_location_id": ids["old"]})).status_code == 400
    assert (await call(client, "POST", path, users["member"], base)).status_code == 403
    entry = (await call(client, "POST", path, owner, base)).json()
    shown = (await read(client, team, users["member"]))[1]["Riverside School shelter"]
    assert shown["paths"][0]["source"] == "2024 SET report" and shown["paths"][0]["radios"][0]["power"] == "5W"
    assert shown["status"] == "no_path"  # tested, and nothing reached the EOC
    changed = await call(client, "PUT", f"{path}/{entry['id']}", owner, {**base, "result": "heard", "version": 1})
    assert changed.json()["version"] == 2
    assert (await call(client, "PUT", f"{path}/{entry['id']}", owner, {**base, "version": 1})).status_code == 409
    assert (await call(client, "DELETE", f"{path}/{entry['id']}?version=2", owner)).status_code == 204
    assert (await call(client, "GET", path, owner)).json() == []


# ========== THE NET'S OWN SITE LIST ==========

async def test_team_locations_on_a_nets_sites(client, db, owner):
    team, users, ids = await world(db, owner)
    net = Net(name="Next drill", owner_id=owner.id, team_id=team.id, status=NetStatus.DRAFT)
    loose = Net(name="No team", owner_id=owner.id, status=NetStatus.DRAFT)
    member_net = Net(name="Member's net", owner_id=users["member"].id, team_id=team.id, status=NetStatus.DRAFT)
    db.add_all([net, loose, member_net])
    await db.commit()
    urls = {n.name: f"/api/nets/{n.id}/coverage-sites" for n in (net, loose, member_net)}
    site = {"name": "Riverside School shelter", "location": "Exampleton, ME", "team_location_id": ids["school"]}

    async def put(name, items, user=owner):
        return await client.put(urls[name], json=items, headers=auth_headers(user))
    saved = await put("Next drill", [site])
    assert saved.status_code == 200 and saved.json()[0]["team_location_id"] == ids["school"]
    kept = {**site, "id": saved.json()[0]["id"], "location": "Moved, ME"}
    del kept["team_location_id"]  # a tab opened before the field existed
    assert (await put("Next drill", [kept])).json()[0]["team_location_id"] == ids["school"]
    assert (await put("Next drill", [site, {**site, "name": "Again"}])).status_code == 400
    assert (await put("Next drill", [{**site, "team_location_id": ids["old"]}])).status_code == 400
    assert (await put("No team", [site])).status_code == 403
    # Running a net on the team doesn't open the team's list.
    assert (await put("Member's net", [site], users["member"])).status_code == 403
    guest = (await client.get(urls["Next drill"])).json()
    assert guest and guest[0]["team_location_id"] is None


async def test_radio_on_a_check_in(client, db, owner):
    team, _, _ = await world(db, owner)
    net = Net(name="Live", owner_id=owner.id, status=NetStatus.ACTIVE, started_at=DAY, propagation_logging_enabled=True)
    db.add(net)
    await db.commit()
    body = {"callsign": "W1AAA", "name": "A", "location": "Here", "radio_placement": "mobile", "radio_model": " FTM-300 ", "power": "50W"}
    made = await client.post(f"/api/check-ins/nets/{net.id}/check-ins", json=body, headers=auth_headers(owner))
    assert made.status_code in (200, 201), made.text
    row = made.json()
    assert (row["radio_placement"], row["radio_model"]) == ("mobile", "FTM-300")
    bad = await client.post(f"/api/check-ins/nets/{net.id}/check-ins", json={**body, "radio_placement": "rooftop"}, headers=auth_headers(owner))
    assert bad.status_code == 422
    # The coverage dialog changes only what it sends.
    saved = await client.put(f"/api/nets/{net.id}/can-hear-reports", headers=auth_headers(owner), json={
        "reporter_check_in_id": row["id"], "heard_check_in_ids": [], "frequency_id": None, "radio_placement": "handheld"})
    assert saved.status_code == 200, saved.text
    db.expire_all()
    stored = await db.get(CheckIn, row["id"])
    assert (stored.radio_placement, stored.radio_model, stored.power) == ("handheld", "FTM-300", "50W")
    assert await db.scalar(select(func.count()).select_from(CheckIn)) == 1


async def test_a_locations_radio_details_are_staff_only(client, db, owner):
    team, users, ids = await world(db, owner)
    details = {"backup_power": "generator_inlet", "radio_position": "Stage left, by the window", "antenna_options": "Mast on the gym roof",
               "installed_radio": "TYT TH-9800"}
    changed = await call(client, "PATCH", f"/{team.id}/locations/{ids['school']}", owner, {**details, "version": 1})
    assert changed.status_code == 200 and {k: changed.json()[k] for k in details} == details
    assert (await call(client, "PATCH", f"/{team.id}/locations/{ids['school']}", owner, {"backup_power": "lots", "version": 2})).status_code == 422
    seen = await call(client, "GET", f"/{team.id}/locations", users["member"])
    assert not any(value in seen.text for value in details.values())
