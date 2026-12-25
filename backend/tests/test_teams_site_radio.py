"""What works by radio from a location, and what a section reads of it
(app/teams/site_radio.py; roadmap M1C-3).

Pinned:
- a section reads a supported EOC's name, lines, backup power and SHARES, and
  no other field or location, only while the link is active and the team
  shares it
- a member reads what works from a supported location, and no staff detail
- a location with nothing stated is "not stated", never "no"
- a line can't be a test with no result, a future date, or listed twice
Synthetic data only.
"""
import io
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook
from sqlalchemy import select, text

from app.models import TeamHistory, TeamLocation, TeamSectionLink
from tests.test_teams_county_sheets import counties, maine
from tests.test_teams_custom_fields import call

pytestmark = pytest.mark.asyncio
VOICE = {"band": "2m", "mode": "FM voice", "function": "net_control", "tested_on": "2026-11-04", "result": "worked"}
WINLINK = {"band": "40m", "mode": "VARA", "function": "winlink_client", "path": "rf_gateway"}
FULL = {**dict.fromkeys(("function", "path", "tested_on", "result")), **WINLINK}
STAFF_ONLY = {"address": "12 Example Rd", "coordinates": "43.1001, -70.2002", "notes": "Gate code 5150",
              "radio_position": "North closet", "antenna_options": "Roof mast", "installed_radio": "Model 9100",
              "details": {"Generator": "20 kW propane"}}


async def add(client, team, user, name="Example County EOC", **values):
    body = {"name": name, "location_type": "eoc", "is_supported": True, **values}
    response = await call(client, "POST", f"/{team.id}/locations", user, body)
    assert response.status_code == 201, response.text
    return response.json()


async def share(client, team, owner, value):
    settings = (await call(client, "GET", f"/{team.id}/settings", owner)).json()
    version = next(s["version"] for s in settings if s["key"] == "section_share.eoc_radio")
    response = await call(client, "PUT", f"/{team.id}/settings/section_share.eoc_radio", owner, {"value": value, "version": version})
    assert response.status_code == 200, response.text


# ========== THE SECTION ==========

async def test_the_section_reads_a_supported_eoc_and_nothing_else(client, db, owner):
    team, section, sec, _, link = await maine(client, db, owner)
    lines = [WINLINK, VOICE]
    await add(client, team, owner, radio_capabilities=lines, shares_station=True, backup_power="fixed", **STAFF_ONLY)
    await add(client, team, owner, "Town EOC nobody staffs", radio_capabilities=lines, is_supported=False)
    await add(client, team, owner, "Riverside shelter", location_type="shelter", radio_capabilities=lines)
    old = await add(client, team, owner, "Old EOC", radio_capabilities=lines)
    await call(client, "POST", f"/{team.id}/locations/{old['id']}/archive", owner, {"version": old["version"]})
    rows, body = await counties(client, section, sec)
    row = rows[team.name]
    # The whole of what crosses, so a field added later has to be added here too.
    assert row["sheet"]["eocs"] == [{
        "name": "Example County EOC", "lines": [FULL, {**dict.fromkeys(("path",)), **VOICE}],
        "backup_power": "fixed", "shares_station": True}]
    assert "eoc_radio" not in row["missing"]
    for hidden in ("Town EOC", "Riverside", "Old EOC", "12 Example Rd", "43.1001", "5150", "North closet", "Roof mast", "9100", "propane"):
        assert hidden not in body
    # The list itself stays closed to the section.
    assert (await call(client, "GET", f"/{team.id}/locations", sec)).status_code == 403
    (await db.get(TeamSectionLink, link.id, populate_existing=True)).status = "ended"
    await db.commit()
    assert "Example County EOC" not in (await counties(client, section, sec))[1]


async def test_not_shared_is_said_and_is_not_a_gap(client, db, owner):
    team, section, sec, _, _ = await maine(client, db, owner)
    await add(client, team, owner, radio_capabilities=[VOICE])
    await share(client, team, owner, False)
    rows, body = await counties(client, section, sec)
    assert rows[team.name]["sheet"]["eocs"] is None and "eoc_radio" not in rows[team.name]["missing"]
    assert "Example County EOC" not in body
    book = load_workbook(io.BytesIO((await call(client, "GET", f"/{section.id}/counties/workbook", sec)).content))
    assert ("EOC radio", "Not shared") in [(r[0].value, r[1].value) for r in book[team.name].iter_rows()]


async def test_an_eoc_with_nothing_stated_is_a_gap(client, db, owner):
    team, section, sec, _, _ = await maine(client, db, owner)
    assert "eoc_radio" in (await counties(client, section, sec))[0][team.name]["missing"]
    await add(client, team, owner, radio_capabilities=[])
    row = (await counties(client, section, sec))[0][team.name]
    assert row["sheet"]["eocs"] == [{"name": "Example County EOC", "lines": [], "backup_power": None, "shares_station": None}]
    assert "eoc_radio" in row["missing"]


async def test_a_county_with_no_team_here(client, db, owner):
    _, section, sec, _, _ = await maine(client, db, owner)
    path = f"/{section.id}/counties"
    typed = {"lines": [VOICE], "backup_power": "generator_inlet", "shares_station": False}
    response = await call(client, "POST", path, sec, {"name": "North County", "fields": {"eoc_radio": typed}})
    assert response.status_code == 201 or response.status_code == 200, response.text
    row = (await counties(client, section, sec))[0]["North County"]
    assert row["section_fields"]["eoc_radio"] == {**typed, "lines": [{"path": None, **VOICE}]} and "eoc_radio" not in row["missing"]
    # A county saved before this existed reads as not stated.
    await db.execute(text("UPDATE team_section_counties SET fields = '{\"ec\": \"Old EC\"}'"))
    await db.commit()
    row = (await counties(client, section, sec))[0]["North County"]
    assert row["section_fields"]["eoc_radio"] == {"lines": [], "backup_power": None, "shares_station": None}
    assert "eoc_radio" in row["missing"]


async def test_the_workbook_says_it_in_words(client, db, owner):
    team, section, sec, _, _ = await maine(client, db, owner)
    await add(client, team, owner, radio_capabilities=[VOICE, WINLINK], backup_power="generator_spot")
    book = load_workbook(io.BytesIO((await call(client, "GET", f"/{section.id}/counties/workbook", sec)).content))
    said = next(r[1].value for r in book[team.name].iter_rows() if r[0].value == "EOC radio")
    assert said.split("\n") == [
        "Example County EOC", "40m VARA (Winlink client, RF to a gateway): not tested",
        "2m FM voice (Voice net control): worked 2026-11-04", "Backup power: Place for a portable generator", "SHARES: Not stated"]


# ========== THE TEAM ==========

async def test_a_member_reads_what_works_and_no_staff_detail(client, db, owner):
    team, _, _, users, _ = await maine(client, db, owner)
    await add(client, team, owner, radio_capabilities=[VOICE], shares_station=False, backup_power="fixed", **STAFF_ONLY)
    await add(client, team, owner, "Hidden EOC", radio_capabilities=[VOICE], is_supported=False)
    [seen] = (await call(client, "GET", f"/{team.id}/locations", users["member"])).json()["locations"]
    assert (seen["name"], seen["shares_station"], seen["radio_capabilities"][0]["band"]) == ("Example County EOC", False, "2m")
    assert all(seen[field] is None for field in ("backup_power", *STAFF_ONLY))


async def test_changing_it(client, db, owner):
    team, _, _, users, _ = await maine(client, db, owner)
    row = await add(client, team, owner)
    assert (row["radio_capabilities"], row["shares_station"]) == ([], None)
    path = f"/{team.id}/locations/{row['id']}"
    change = {"version": 1, "radio_capabilities": [VOICE], "shares_station": True}
    assert (await call(client, "PATCH", path, users["member"], change)).status_code == 403
    saved = (await call(client, "PATCH", path, owner, change)).json()
    assert saved["version"] == 2
    # The same again changes nothing, and neither does an edit of another field.
    assert (await call(client, "PATCH", path, owner, {**change, "version": 2})).json()["version"] == 2
    renamed = (await call(client, "PATCH", path, owner, {"version": 2, "name": "County EOC"})).json()
    assert (renamed["version"], renamed["radio_capabilities"]) == (3, saved["radio_capabilities"])
    cleared = (await call(client, "PATCH", path, owner, {"version": 3, "radio_capabilities": [], "shares_station": None})).json()
    assert (cleared["version"], cleared["radio_capabilities"], cleared["shares_station"]) == (4, [], None)
    assert (await db.scalar(select(TeamLocation.radio_capabilities).where(TeamLocation.id == row["id"]))) is None
    # History names the fields and never what they say.
    details = [h.details for h in await db.scalars(select(TeamHistory).where(TeamHistory.action == "team.location_changed").order_by(TeamHistory.id))]
    assert "radio_capabilities" in details[0] and not any("2m" in d for d in details)


async def test_the_lines_are_encrypted(client, db, owner):
    team, *_ = await maine(client, db, owner)
    await add(client, team, owner, radio_capabilities=[VOICE])
    raw = await db.scalar(text("SELECT radio_capabilities FROM team_locations"))
    assert raw and "FM voice" not in raw


@pytest.mark.parametrize("lines, says", [
    ([{**VOICE, "result": None}], "both a date and a result"),
    ([{**VOICE, "tested_on": None}], "both a date and a result"),
    ([{**VOICE, "tested_on": str(date.today() + timedelta(days=9))}], "in the future"),
    ([VOICE, {**VOICE, "tested_on": None, "result": None}], "listed twice"),
    ([{**VOICE, "path": "telnet"}], "Only a Winlink"),
    ([{**VOICE, "band": "11m"}], "listed band"),
    ([{**VOICE, "radio": "Model 9100"}], "Extra inputs"),
    ([{"band": band, "mode": mode} for band in ("2m", "6m", "10m") for mode in (
        "FM voice", "SSB", "CW", "AM", "DMR", "D-STAR", "P25", "Packet", "APRS", "VARA", "FT8", "JS8Call", "Winlink", "System Fusion")], "at most 40"),
])
async def test_what_a_line_may_say(client, db, owner, lines, says):
    team, *_ = await maine(client, db, owner)
    response = await call(client, "POST", f"/{team.id}/locations", owner, {"name": "EOC", "radio_capabilities": lines})
    assert response.status_code == 422 and says in response.text
