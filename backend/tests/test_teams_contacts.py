"""The Contacts page: stations, members, and post offices for mail with no internet
(app/teams/contacts.py, routers/teams_contacts.py).

Pinned:
- the section reads a team's list on its county sheet, and not when the sheet
  isn't shared; a leader's own nodes and packet address need their consent
- a node is unconfirmed until someone writes down the day
- the team's callsign is public with the team; its stations are read and shared
  like its nodes
- a member with no list of their own uses the team's
- the members' part shows details only for a member who shares them with the
  team, whoever is reading, staff included
Synthetic data only.
"""
import io

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from app.models import TeamHistory, TeamMembership, TeamMemberProfile
from tests.test_teams_county_sheets import counties, maine, profile_of
from tests.test_teams_custom_fields import call

pytestmark = pytest.mark.asyncio
FIRST = {"callsign": "w1pine-10", "kind": "winlink", "reach": "145.050 MHz packet", "place": "Pine Hill", "check": "Top of the hour",
         "no_internet_on": "2026-12-01", "no_internet_by": "W1PINE", "tested_on": None}
SECOND = {"callsign": "W1OAK", "kind": "pickup"}


async def test_the_list_is_kept_in_order_and_shown_to_the_section(client, db, owner):
    team, section, sec, users, _ = await maine(client, db, owner)
    path = f"/{team.id}/contacts"
    empty = (await call(client, "GET", path, users["member"])).json()
    assert (empty["version"], empty["nodes"], empty["may_edit"]) == (0, [], False)
    saved = await call(client, "PUT", path, owner, {"version": 0, "nodes": [SECOND, FIRST]})
    assert saved.status_code == 200, saved.text
    assert [node["callsign"] for node in saved.json()["nodes"]] == ["W1OAK", "W1PINE-10"]
    assert (await call(client, "PUT", path, owner, {"version": 0, "nodes": []})).status_code == 409
    # The same list again is no change.
    assert (await call(client, "PUT", path, owner, {"version": 1, "nodes": saved.json()["nodes"]})).json()["version"] == 1
    assert [row.details for row in await db.scalars(select(TeamHistory).where(TeamHistory.action == "team.post_offices_changed"))] == [
        '{"nodes": ["W1OAK", "W1PINE-10"]}']

    rows, _ = await counties(client, section, sec)
    assert [node["callsign"] for node in rows[team.name]["sheet"]["post_offices"]] == ["W1OAK", "W1PINE-10"]
    book = load_workbook(io.BytesIO((await call(client, "GET", f"/{section.id}/counties/workbook", sec)).content))
    cells = {line[0].value: line[1].value for line in book.worksheets[1].iter_rows()}
    assert cells["Post offices"].splitlines() == [
        "1. W1OAK (Winlink radio-only pickup station), not confirmed to work without internet",
        "2. W1PINE-10 (Winlink post office), 145.050 MHz packet, Pine Hill, checked Top of the hour, works without internet, confirmed 2026-12-01 by W1PINE"]


async def test_who_reads_and_changes_it(client, db, owner):
    team, section, sec, users, _ = await maine(client, db, owner)
    path, body = f"/{team.id}/contacts", {"version": 0, "nodes": [FIRST]}
    # The section reads it on the county sheet, not here.
    assert [(await call(client, "GET", path, user)).status_code for user in (owner, users["member"], sec, users["stranger"])][:2] == [200, 200]
    for user in (sec, users["stranger"], None):
        assert (await call(client, "GET", path, user)).status_code in (403, 404)
    for user in (users["member"], sec, users["stranger"], None):
        assert (await call(client, "PUT", path, user, body)).status_code in (401, 403, 404)
    assert (await call(client, "PUT", path, owner, body)).status_code == 200
    settings = (await call(client, "GET", f"/{team.id}/settings", owner)).json()
    version = next(s["version"] for s in settings if s["key"] == "section_share.county_sheet")
    await call(client, "PUT", f"/{team.id}/settings/section_share.county_sheet", owner, {"value": False, "version": version})
    assert "W1PINE-10" not in (await counties(client, section, sec))[1]


@pytest.mark.parametrize("node", [
    {"callsign": "", "kind": "winlink"}, {"callsign": "W1PINE", "kind": "relay"}, {"callsign": "W1 PINE", "kind": "bbs"},
    {"callsign": "W1PINE", "kind": "bbs", "password": "x"}])
async def test_a_bad_node_is_refused(client, db, owner, node):
    team, *_ = await maine(client, db, owner)
    assert (await call(client, "PUT", f"/{team.id}/contacts", owner, {"version": 0, "nodes": [node]})).status_code == 422


async def test_a_node_is_listed_once(client, db, owner):
    team, *_ = await maine(client, db, owner)
    twice = [FIRST, {"callsign": "W1PINE-10", "kind": "winlink"}]
    assert (await call(client, "PUT", f"/{team.id}/contacts", owner, {"version": 0, "nodes": twice})).status_code == 422
    both = [FIRST, {"callsign": "W1PINE-10", "kind": "bbs"}]  # one node can be both
    assert (await call(client, "PUT", f"/{team.id}/contacts", owner, {"version": 0, "nodes": both})).status_code == 200


# ========== THE TEAM'S CALLSIGN AND STATIONS ==========
STATION = {"callsign": "w1pine", "use": "EOC radio room, when activated", "winlink_address": "W1PINE@winlink.org",
           "packet_address": "w1pine@w1pine.#area.me.usa.noam"}


async def test_the_team_lists_its_stations(client, db, owner):
    team, section, sec, users, _ = await maine(client, db, owner)
    path = f"/{team.id}/contacts"
    saved = await call(client, "PUT", path, owner, {"version": 0, "nodes": [FIRST], "stations": [STATION, {"callsign": "W1PINE/HF"}]})
    assert saved.status_code == 200, saved.text
    assert [station["callsign"] for station in saved.json()["stations"]] == ["W1PINE", "W1PINE/HF"]
    assert saved.json()["stations"][0]["packet_address"] == "W1PINE@W1PINE.#AREA.ME.USA.NOAM"
    # A page that doesn't send stations leaves them alone.
    kept = (await call(client, "PUT", path, owner, {"version": 1, "nodes": []})).json()
    assert (len(kept["stations"]), kept["nodes"], kept["version"]) == (2, [], 2)
    assert len((await call(client, "GET", path, users["member"])).json()["stations"]) == 2

    version = (await call(client, "GET", f"/{team.id}", owner)).json()["version"]
    assert (await call(client, "PATCH", f"/{team.id}", owner, {"version": version, "callsign": "w1pine"})).status_code == 200
    rows, _ = await counties(client, section, sec)
    sheet = rows[team.name]["sheet"]
    assert (sheet["team_callsign"], [station["callsign"] for station in sheet["stations"]]) == ("W1PINE", ["W1PINE", "W1PINE/HF"])
    book = load_workbook(io.BytesIO((await call(client, "GET", f"/{section.id}/counties/workbook", sec)).content))
    cells = {line[0].value: line[1].value for line in book.worksheets[1].iter_rows()}
    assert cells["Team"] == f"{team.name} (W1PINE)"
    assert cells["Stations"].splitlines() == [
        "W1PINE, EOC radio room, when activated, Winlink W1PINE@winlink.org, packet W1PINE@W1PINE.#AREA.ME.USA.NOAM", "W1PINE/HF"]
    # They stay back with the sheet.
    settings = (await call(client, "GET", f"/{team.id}/settings", owner)).json()
    version = next(s["version"] for s in settings if s["key"] == "section_share.county_sheet")
    await call(client, "PUT", f"/{team.id}/settings/section_share.county_sheet", owner, {"value": False, "version": version})
    assert "W1PINE/HF" not in (await counties(client, section, sec))[1]


@pytest.mark.parametrize("stations", [
    [{"callsign": ""}], [{"callsign": "W1 PINE"}], [{"callsign": "W1PINE", "password": "x"}], [{"callsign": "W1PINE", "packet_address": "W1PINE"}],
    [{"callsign": "W1PINE"}, {"callsign": "w1pine"}], [{"callsign": "W1PINE", "name": "Pine"}, {"callsign": "W1OAK", "name": "pine "}],
    [{"callsign": "W1PINE", "email": "eoc"}], [{"callsign": "W1PINE", "desks": [{"name": ""}]}],
    [{"callsign": "W1PINE", "desks": [{"name": "HF"}, {"name": "hf"}]}], [{"callsign": "W1PINE", "extensions": [{"service": "", "extension": "10"}]}],
    [{"callsign": "W1PINE", "extensions": [{"service": "Hams Over IP", "extension": "10 0"}]}]])
async def test_a_bad_station_is_refused(client, db, owner, stations):
    team, *_ = await maine(client, db, owner)
    assert (await call(client, "PUT", f"/{team.id}/contacts", owner, {"version": 0, "nodes": [], "stations": stations})).status_code == 422


async def test_two_stations_share_a_callsign_and_list_their_desks(client, db, owner):
    team, section, sec, _, _ = await maine(client, db, owner)
    pine = {"name": "W1PINE Pine Hill", "callsign": "W1PINE", "email": "eoc@example.org", "phone": "207-555-0101",
            "extensions": [{"service": "Hams Over IP", "extension": "0100"}],
            "desks": [{"name": "HF", "callsign": "w1pine/hf", "winlink_address": "W1PINE-1@winlink.org"}, {"name": "VHF and UHF"}]}
    saved = await call(client, "PUT", f"/{team.id}/contacts", owner, {
        "version": 0, "nodes": [], "stations": [pine, {"name": "W1PINE Oak Street", "callsign": "W1PINE"}]})
    assert saved.status_code == 200, saved.text
    first, second = saved.json()["stations"]
    assert (first["extensions"][0]["extension"], [desk["callsign"] for desk in first["desks"]], second["name"]) == (
        "0100", ["W1PINE/HF", ""], "W1PINE Oak Street")
    # Saving what was read back is no change.
    assert (await call(client, "PUT", f"/{team.id}/contacts", owner, {"version": 1, "nodes": [], "stations": [first, second]})).json()["version"] == 1
    book = load_workbook(io.BytesIO((await call(client, "GET", f"/{section.id}/counties/workbook", sec)).content))
    cells = {line[0].value: line[1].value for line in book.worksheets[1].iter_rows()}
    assert cells["Stations"].splitlines() == [
        "W1PINE Pine Hill, eoc@example.org, 207-555-0101, Hams Over IP 0100",
        "  HF, W1PINE/HF, Winlink W1PINE-1@winlink.org", "  VHF and UHF", "W1PINE Oak Street"]


# ========== THE MEMBERS' PART ==========

async def test_a_member_is_reached_only_by_what_they_share(client, db, owner):
    team, _, sec, users, _ = await maine(client, db, owner)
    path = f"/{team.id}/contacts/members"
    extensions = [{"service": "Hams Over IP", "extension": "10023"}, {"service": "HamGate PBX", "extension": "44"}]
    saved = await _patch(client, db, team, users["member"], email_mode="own", email="n1mem@example.org", phone_cell="207-555-0199",
                         winlink_address="N1MEM@winlink.org", packet_address="N1MEM@W1PINE", ham_extensions=extensions, share_with_team=False)
    assert saved.status_code == 200, saved.text
    assert saved.json()["ham_extensions"] == extensions

    async def seen(user):
        response = await call(client, "GET", path, user)
        assert response.status_code == 200, response.text
        return next(row for row in response.json() if row["id"] == saved.json()["id"]), response.text

    for user in (users["member"], owner):
        row, text = await seen(user)
        assert not row["shared"] and row["callsign"]
        assert not any(value in text for value in ("n1mem@example.org", "0199", "N1MEM@", "10023"))
    assert (await _patch(client, db, team, users["member"], share_with_team=True)).status_code == 200
    for user in (users["member"], owner):
        row, _ = await seen(user)
        assert (row["shared"], row["email"], row["phone_cell"], row["winlink_address"], row["packet_address"], row["ham_extensions"]) == (
            True, "n1mem@example.org", "207-555-0199", "N1MEM@winlink.org", "N1MEM@W1PINE", extensions)
    for user in (sec, users["stranger"], None):
        assert (await call(client, "GET", path, user)).status_code in (403, 404)
    # An empty list is no list, and the same extension is listed once.
    assert (await _patch(client, db, team, users["member"], ham_extensions=[])).json()["ham_extensions"] is None
    assert (await _patch(client, db, team, users["member"], ham_extensions=[extensions[0]] * 2)).status_code == 422


async def test_someone_who_left_is_not_listed(client, db, owner):
    team, _, _, users, _ = await maine(client, db, owner)
    member = await profile_of(db, team, users["member"])
    member_id = member.id
    (await db.get(TeamMembership, member_id)).stage = "historical"
    await db.commit()
    assert member_id not in [row["id"] for row in (await call(client, "GET", f"/{team.id}/contacts/members", owner)).json()]


async def test_the_teams_callsign_is_on_its_page_and_in_the_list(client, db, owner):
    team, _, _, users, _ = await maine(client, db, owner)
    page = (await call(client, "GET", f"/{team.id}", owner)).json()
    assert page["callsign"] is None
    path = f"/{team.id}"
    assert (await call(client, "PATCH", path, users["member"], {"version": page["version"], "callsign": "W1PINE"})).status_code == 403
    assert (await call(client, "PATCH", path, owner, {"version": page["version"], "callsign": "W1 PINE"})).status_code == 422
    saved = await call(client, "PATCH", path, owner, {"version": page["version"], "callsign": " w1pine ", "discoverable": True})
    assert saved.json()["callsign"] == "W1PINE"
    # Anyone who finds the team in the list reads it, signed in or not.
    for user in (users["member"], users["stranger"], None):
        found = (await call(client, "GET", "", user)).json()
        assert [item["callsign"] for item in found["my_teams"] + found["other_teams"] if item["id"] == team.id] == ["W1PINE"]
    cleared = await call(client, "PATCH", path, owner, {"version": saved.json()["version"], "callsign": None})
    assert cleared.json()["callsign"] is None


# ========== A MEMBER'S OWN ==========

async def _patch(client, db, team, user, actor=None, **values):
    member = await profile_of(db, team, user)
    await db.commit()
    path = f"/{team.id}/members/{member.id}"
    page = (await call(client, "GET", path, actor or user)).json()
    return await call(client, "PATCH", path + "/profile", actor or user, {"version": page["profile_version"], **values})


async def test_a_member_keeps_their_own(client, db, owner):
    team, section, sec, users, _ = await maine(client, db, owner)
    saved = await _patch(client, db, team, users["member"], packet_address=" n1mem @ w1pine.#area.me.usa.noam ", post_offices=[FIRST])
    assert saved.status_code == 200, saved.text
    page = saved.json()
    assert page["packet_address"] == "N1MEM@W1PINE.#AREA.ME.USA.NOAM"
    assert [node["callsign"] for node in page["post_offices"]] == ["W1PINE-10"]
    # An alternate who doesn't share contact details with the section keeps these back too.
    _, text = await counties(client, section, sec)
    assert "N1MEM@" not in text and "W1PINE-10" not in text
    # An empty list is the team's list again.
    again = await _patch(client, db, team, users["member"], post_offices=[])
    assert again.json()["post_offices"] is None
    assert (await db.scalar(select(TeamMemberProfile.post_offices).join(TeamMembership, TeamMembership.id == TeamMemberProfile.membership_id)
                            .where(TeamMembership.user_id == users["member"].id, TeamMembership.team_id == team.id))) is None


async def test_a_leader_who_shares_is_read_by_the_section(client, db, owner):
    team, section, sec, _, _ = await maine(client, db, owner)
    assert (await _patch(client, db, team, owner, packet_address="W1PINE@W1PINE", post_offices=[SECOND])).status_code == 200
    ec = (await counties(client, section, sec))[0][team.name]["sheet"]["leaders"][0]
    assert (ec["packet_address"], ec["post_offices"][0]["callsign"]) == ("W1PINE@W1PINE", "W1OAK")


@pytest.mark.parametrize("address", ["W1PINE", "@W1PINE", "W1PINE@", "W1PINE@A@B", "W1PINE@W1PINE.#A..ME"])
async def test_a_bad_packet_address_is_refused(client, db, owner, address):
    team, *_ = await maine(client, db, owner)
    assert (await _patch(client, db, team, owner, packet_address=address)).status_code == 422


# ========== A COUNTY THE SECTION WRITES DOWN ==========

async def test_the_section_types_a_countys_nodes(client, db, owner):
    _, section, sec, _, _ = await maine(client, db, owner)
    made = await call(client, "POST", f"/{section.id}/counties", sec, {"name": "Birch County", "fields": {"post_offices": [FIRST], "stations": [STATION]}})
    assert made.status_code in (200, 201), made.text
    rows, _ = await counties(client, section, sec)
    assert rows["Birch County"]["section_fields"]["post_offices"][0]["no_internet_on"] == "2026-12-01"
    assert rows["Birch County"]["section_fields"]["stations"][0]["callsign"] == "W1PINE"
