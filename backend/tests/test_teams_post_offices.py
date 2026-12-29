"""Post offices for mail with no internet, and a member's packet address
(app/teams/post_offices.py, routers/teams_post_offices.py).

Pinned:
- the section reads a team's list on its county sheet, and not when the sheet
  isn't shared; a leader's own nodes and packet address need their consent
- a node is unconfirmed until someone writes down the day
- a member with no list of their own uses the team's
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
    path = f"/{team.id}/post-offices"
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
    path, body = f"/{team.id}/post-offices", {"version": 0, "nodes": [FIRST]}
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
    assert (await call(client, "PUT", f"/{team.id}/post-offices", owner, {"version": 0, "nodes": [node]})).status_code == 422


async def test_a_node_is_listed_once(client, db, owner):
    team, *_ = await maine(client, db, owner)
    twice = [FIRST, {"callsign": "W1PINE-10", "kind": "winlink"}]
    assert (await call(client, "PUT", f"/{team.id}/post-offices", owner, {"version": 0, "nodes": twice})).status_code == 422
    both = [FIRST, {"callsign": "W1PINE-10", "kind": "bbs"}]  # one node can be both
    assert (await call(client, "PUT", f"/{team.id}/post-offices", owner, {"version": 0, "nodes": both})).status_code == 200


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
    made = await call(client, "POST", f"/{section.id}/counties", sec, {"name": "Birch County", "fields": {"post_offices": [FIRST]}})
    assert made.status_code in (200, 201), made.text
    rows, _ = await counties(client, section, sec)
    assert rows["Birch County"]["section_fields"]["post_offices"][0]["no_internet_on"] == "2026-12-01"
