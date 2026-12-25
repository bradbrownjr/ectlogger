"""County capability reads, sharing boundaries and exports with synthetic data."""
import csv
import io
import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy import event, select

from app.models import (
    AuditEvent, Team, TeamLocation, TeamMemberEquipment, TeamMembership, TeamPolicySetting, TeamSectionCounty,
    TeamSectionLink, TeamStationCombination, TeamStationConfig, TeamStationEquipment, TeamStationTest, TeamUnit,
)
from app.teams import access as A, section_capabilities as C, stations
from app.teams.service import create_team
from tests.test_teams_custom_fields import NOW, _record, build, call

pytestmark = pytest.mark.asyncio
DAY = date(2026, 12, 14)
PRIVATE_STATION = "Lake Mast Private"
PRIVATE = ("KC1MEMB", "Member", PRIVATE_STATION, "Portable Backup Private", "Private test endpoint", "Private power note",
           "Private radio item")
VOICE = dict(band="60m", mode="SSB", function=None, path=None)
CLIENT = dict(band="40m", mode="VARA", function="winlink_client", path="rf_gateway")
FULL_SEARCH = dict(bands=["60m"], modes=["SSB"])
COMMON_LABELS = ["HF voice", "HF Winlink", "VHF/UHF FM voice", "DMR", "D-STAR", "System Fusion", "Packet", "APRS",
                 "GMRS", "Winlink RMS gateway"]


def _line(combination, result=None):
    return {**combination, "result": result, "tested_on": DAY.isoformat() if result else None}


async def _station(db, member, name, *, lines=(), bands=None, modes=None, power=("battery",), worked=False):
    row = TeamStationConfig(
        membership_id=member.id, name=name, kind="portable", created_at=NOW,
        bands=json.dumps(bands if bands is not None else sorted({line["band"] for line in lines})),
        modes=json.dumps(modes if modes is not None else sorted({line["mode"] for line in lines})),
        power_sources=json.dumps(power), max_power_watts=182.7, notes="Private power note",
    )
    db.add(row)
    await db.flush()
    for line in lines:
        combo = TeamStationCombination(station_id=row.id, created_at=NOW, **line)
        db.add(combo)
        await db.flush()
        if worked:
            snapshot = stations.setup_snapshot(stations.station_response(row), line)
            db.add(TeamStationTest(station_id=row.id, combination_id=combo.id, tested_on=DAY, result="worked",
                                   endpoint="Private test endpoint", created_at=NOW, setup=stations.stored_setup(snapshot)))
    return row


def _eoc(db, team, name, lines, power="fixed", **overrides):
    row = TeamLocation(team_id=team.id, name=name, radio_capabilities=json.dumps(lines), created_at=NOW, backup_power=power,
                       address="Restricted location address", notes="Restricted location notes", shares_station=True,
                       **({"location_type": "eoc", "is_supported": True} | overrides))
    db.add(row)
    return row


@pytest_asyncio.fixture
async def world(db, owner):
    team, member, users, _ = await build(db, owner)
    leader = users["section_lead"]
    link = await db.scalar(select(TeamSectionLink).where(TeamSectionLink.team_id == team.id))
    section = await db.get(Team, link.section_team_id)
    county = TeamSectionCounty(section_team_id=section.id, team_id=team.id, name="Pine County", fields="{}")
    local = TeamSectionCounty(section_team_id=section.id, name="Alder County", fields=json.dumps({
        "ec": "Local private contact",
        "eoc_radio": {"lines": [_line(CLIENT, "worked")], "backup_power": "fixed", "shares_station": True},
    }))
    db.add_all([county, local])
    # Three matching stations and multiple bands count as one active person.
    first = await _station(db, member, PRIVATE_STATION, lines=(VOICE, CLIENT))
    item = TeamMemberEquipment(membership_id=member.id, category="radio", make_model="Private radio item",
                               confirmed_on=DAY, created_at=NOW)
    db.add(item)
    await db.flush()
    db.add(TeamStationEquipment(station_id=first.id, equipment_id=item.id))
    await _station(db, member, "Portable Backup Private", lines=(VOICE, CLIENT))
    await _station(db, member, "Third radio", lines=(VOICE, CLIENT), worked=True)
    teammate = await db.scalar(select(TeamMembership).where(TeamMembership.team_id == team.id,
                                                           TeamMembership.user_id == users["teammate"].id))
    await _station(db, teammate, "List of one", bands=["60m"], modes=["SSB"], power=("grid",))
    manager = await db.scalar(select(TeamMembership).where(TeamMembership.team_id == team.id,
                                                          TeamMembership.user_id == users["roster_mgr"].id))
    await _station(db, manager, "Broad lists", bands=["60m", "2m"], modes=["SSB", "FM voice"], power=())
    for stage in ("trainee", "reserve", "historical"):
        other = await _record(db, team, stage=stage)
        await _station(db, other, stage, lines=(VOICE, CLIENT), worked=True)
    _eoc(db, team, "Station House", [_line(VOICE, "failed"), _line(CLIENT, "partial")])
    _eoc(db, team, "Unstaffed EOC", [_line(VOICE, "worked")], is_supported=False)
    _eoc(db, team, "Shelter", [_line(VOICE, "worked")], location_type="shelter")
    _eoc(db, team, "Archived EOC", [_line(VOICE, "worked")], archived_at=NOW)
    await db.commit()
    return SimpleNamespace(team=team, section=section, leader=leader, users=users, link=link, county=county, local=local,
                           path=f"/{section.id}/capabilities")


async def _request(client, world, *, search=None, suffix="", user="section_lead", **params):
    if search is not None:
        params["q"] = json.dumps(search)
    return await call(client, "GET", world.path + suffix, world.users.get(user), params=params)


async def _page(client, world, **kwargs):
    response = await _request(client, world, **kwargs)
    assert response.status_code == 200, response.text
    return response.json()


def _county(page, name="Pine County"):
    return next(row for row in page["counties"] if row["name"] == name)


def _counts(reported, tested, needs_confirmation, not_stated):
    return dict(reported=reported, tested=tested, needs_confirmation=needs_confirmation, not_stated=not_stated)


async def test_exact_response_and_csv_share_only_counts_and_eocs(client, db, world, caplog):
    response = await _request(client, world, search=FULL_SEARCH)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    made_on = date.fromisoformat(data["made_on"])
    assert abs((made_on - NOW.date()).days) <= 1
    assert data == {
        "section_name": "Section", "made_on": made_on.isoformat(),
        "headings": [{"label": "Search results", "definition": "60m · SSB"}],
        "counties": [
            {"name": "Pine County", "county_id": world.county.id, "team_id": world.team.id, "member_status": "shared",
             "active_members": 6, "cells": [{"members": _counts(2, 1, 1, 3), "eocs": [
                 {"name": "Station House", "backup_power": "fixed", "status": "reported",
                  "lines": [{**_line(VOICE, "failed"), "status": "reported"}]}]}]},
            {"name": "Alder County", "county_id": world.local.id, "team_id": None, "member_status": "no_team",
             "active_members": None, "cells": [{"members": None, "eocs": []}]},
        ],
    }
    world.county.name = "=Pine County"
    await db.commit()
    download = await _request(client, world, search=FULL_SEARCH, suffix=".csv")
    assert download.status_code == 200 and download.headers["cache-control"] == "no-store"
    rows = list(csv.DictReader(io.StringIO(download.content.decode("utf-8-sig"))))
    assert rows == [
        {"County": "'=Pine County", "Capability": "Search results", "Definition": "60m · SSB", "Members": "Reported",
         "Reported": "2", "Tested": "1", "Not sure": "1", "Not stated": "3", "Active members": "6",
         "EOCs": "Station House · Reported · Fixed backup power · 60m · SSB (Reported, Last test failed Dec 14, 2026)",
         "Filters": "", "Made on": f"{made_on:%b} {made_on.day}, {made_on.year}"},
        {"County": "Alder County", "Capability": "Search results", "Definition": "60m · SSB", "Members": "No team on ECTLogger",
         "Reported": "", "Tested": "", "Not sure": "", "Not stated": "", "Active members": "",
         "EOCs": "None reported", "Filters": "", "Made on": f"{made_on:%b} {made_on.day}, {made_on.year}"},
    ]
    # Match case for the member's name, which is also part of the heading "Members".
    for secret in (*PRIVATE, "182.7", "Restricted location", "Unstaffed EOC", "Archived EOC", "Shelter", "Local private contact"):
        assert secret not in response.text.replace('"active_members"', "")
        assert secret not in download.text.replace("Active members", "").replace("Members", "")
        assert secret not in caplog.text


async def test_common_grid_and_own_preview(client, world):
    grid = await _page(client, world)
    assert [heading["label"] for heading in grid["headings"]] == COMMON_LABELS
    assert "60m" in grid["headings"][0]["definition"]
    assert "6m, 2m, 1.25m, 70cm" in grid["headings"][2]["definition"]
    county = _county(grid)
    assert county["cells"][0]["members"] == _counts(2, 1, 1, 3)
    assert county["cells"][1]["members"] == _counts(1, 1, 2, 3)
    eoc = county["cells"][1]["eocs"][0]
    assert eoc["status"] == "reported"
    assert {(line["mode"], line["status"], line["result"]) for line in eoc["lines"]} == {
        ("SSB", "not_sure", "failed"), ("VARA", "reported", "partial")}
    assert _county(grid, "Alder County")["cells"][1]["eocs"] == [
        {"name": "Alder County EOC", "backup_power": "fixed", "status": "tested",
         "lines": [{**_line(CLIENT, "worked"), "status": "tested"}]}]
    for user in (world.users["team_admin"], world.leader):
        preview = await call(client, "GET", f"/{world.team.id}/section-share", user)
        assert preview.status_code == 200
        assert preview.json()["capabilities"] == {
            "headings": grid["headings"], "counts": [cell["members"] for cell in county["cells"]], "active_members": 6,
        }
    skipped = await call(client, "GET", f"/{world.team.id}/section-share?include_capabilities=false", world.leader)
    assert "capabilities" not in skipped.json()
    exported = await _request(client, world, suffix=".csv", backup_power="true", tested="true")
    rows = list(csv.DictReader(io.StringIO(exported.content.decode("utf-8-sig"))))
    assert len(rows) == 20
    assert all(row["Filters"] == "On backup power · Tested only" for row in rows)


async def test_common_matching_edges(client, db, world):
    other = await _record(db, world.team)
    lines = (
        dict(VOICE, band="160m"), dict(VOICE, band="6m"), dict(VOICE, band="10m", mode="Winlink"),
        dict(CLIENT, band="17m", mode="fldigi/NBEMS"),
        dict(CLIENT, band="2m", path=None, mode="FM voice", function=None),
        dict(CLIENT, band="70cm", path=None, mode="FM voice", function=None),
        dict(VOICE, band="33cm", mode="FM voice"),
        *(dict(VOICE, band="2m", mode=mode) for mode in ("DMR", "D-STAR", "System Fusion", "Packet", "APRS")),
        dict(VOICE, band="GMRS", mode="FM voice"), dict(CLIENT, function="winlink_rms", band="70cm"),
    )
    await _station(db, other, "Modes example", lines=lines, worked=True)
    await db.commit()
    baseline = _county(await _page(client, world))
    assert [cell["members"]["reported"] for cell in baseline["cells"]] == [3, 2, 1, 1, 1, 1, 1, 1, 1, 1]
    # Outside the two band ranges, and a Winlink use without an HF band.
    for line, index in [(dict(VOICE, band="6m"), 0), (dict(VOICE, band="33cm", mode="FM voice"), 2),
                        (dict(CLIENT, band="2m"), 1)]:
        member = await _record(db, world.team)
        await _station(db, member, "Outside the range", lines=(line,), worked=True)
        await db.commit()
        assert _county(await _page(client, world))["cells"][index]["members"]["reported"] == baseline["cells"][index]["members"]["reported"]


@pytest.mark.parametrize("key", (C.SHARE, C.site_radio.SHARE_SETTING))
async def test_each_share_switch_is_independent(client, db, world, key):
    assert _county(await _page(client, world))["cells"][0]["eocs"] is not None
    setting = await db.scalar(select(TeamPolicySetting).where(TeamPolicySetting.team_id == world.team.id,
                                                             TeamPolicySetting.key == key))
    updated = await call(client, "PUT", f"/{world.team.id}/settings/{key}", world.users["team_admin"],
                         {"value": False, "version": setting.version})
    assert updated.status_code == 200, updated.text
    pine = _county(await _page(client, world))
    cell = pine["cells"][0]
    if key == C.SHARE:
        assert pine["member_status"] == "not_shared"
        assert pine["active_members"] is None and cell["members"] is None
        assert cell["eocs"][0]["name"] == "Station House"
        own = await call(client, "GET", f"/{world.team.id}/section-share", world.users["team_admin"])
        assert "capabilities" not in own.json()
    else:
        assert cell["eocs"] is None and pine["member_status"] == "shared"
        assert cell["members"] == _counts(2, 1, 1, 3)


@pytest.mark.parametrize("state", ("pending", "ended", "archived"))
async def test_unavailable_link_shares_nothing(client, db, world, state):
    assert _county(await _page(client, world))["member_status"] == "shared"
    if state == "archived":
        world.team.archived_at = NOW
    else:
        world.link.status = state
    await db.commit()
    pine = _county(await _page(client, world))
    assert pine["member_status"] == "not_shared" and pine["active_members"] is None
    assert all(cell == {"members": None, "eocs": None} for cell in pine["cells"])
    preview = await call(client, "GET", f"/{world.team.id}/section-share", world.users["team_admin"])
    assert preview.status_code == 200
    assert preview.json()["capabilities"] is None
    exported = await _request(client, world, suffix=".csv")
    assert "Station House" not in exported.text and "Not shared" in exported.text


async def test_backup_power_and_tested_only_are_independent(client, db, world):
    for name, power in (("Fixed", "fixed"), ("Spot", "generator_spot"), ("Inlet", "generator_inlet"),
                        ("Unknown", None), ("Unavailable", "none")):
        _eoc(db, world.team, name, [_line(VOICE, "worked")], power=power)
    _eoc(db, world.team, "Blank", [], power="fixed")
    await db.commit()
    backups = _county(await _page(client, world, backup_power="true"))["cells"][0]
    assert backups["members"] == _counts(1, 1, 1, 3)
    assert {eoc["name"]: eoc["status"] for eoc in backups["eocs"]} == {
        "Fixed": "tested", "Spot": "not_sure", "Inlet": "not_sure", "Unknown": "not_sure",
        "Unavailable": "none_reported", "Blank": "not_stated", "Station House": "reported",
    }
    tested = _county(await _page(client, world, tested="true"))["cells"][0]
    assert tested["members"] == _counts(2, 1, 2, 3)
    eocs = {eoc["name"]: eoc for eoc in tested["eocs"]}
    assert eocs["Station House"]["lines"] == [] and eocs["Station House"]["status"] == "none_reported"
    assert eocs["Unavailable"]["status"] == "tested"
    # Station House's lines were reported, so with only tests shown it can't read "None reported".
    tested_csv = (await _request(client, world, suffix=".csv", tested="true")).text
    assert "Station House · None tested" in tested_csv and "None reported" not in tested_csv
    csv_response = await _request(client, world, suffix=".csv", backup_power="true")
    for phrase in ("Needs a generator brought in", "Backup power not stated", "Backup power unavailable", "Fixed backup power"):
        assert phrase in csv_response.text


async def test_search_uses_any_pair_and_every_other_part(client, db, world):
    _eoc(db, world.team, "Missing path", [_line(dict(CLIENT, path=None), "worked")])
    _eoc(db, world.team, "Missing use", [_line(dict(CLIENT, mode="Winlink", function=None), "worked")])
    _eoc(db, world.team, "Wrong path", [_line(dict(CLIENT, path="telnet"), "worked")])
    _eoc(db, world.team, "Wrong use", [_line(dict(CLIENT, function="winlink_rms"), "worked")])
    _eoc(db, world.team, "Wrong band", [_line(dict(CLIENT, band="2m"), "worked")])
    await db.commit()
    query = dict(bands=["all_hf", "70cm"], modes=["Winlink", "VARA"], function="winlink_client", path="rf_gateway",
                 tested=True, backup_power=True)
    data = await _page(client, world, search=query)
    assert [row["name"] for row in data["counties"]] == ["Pine County", "Alder County"]
    pine, alder = (row["cells"][0] for row in data["counties"])
    assert pine["members"] == _counts(1, 1, 0, 3)
    assert {eoc["name"]: eoc["status"] for eoc in pine["eocs"]} == {
        "Station House": "none_reported", "Missing path": "not_sure", "Missing use": "not_sure"}
    assert alder["members"] is None and alder["eocs"][0]["status"] == "tested"
    # A Winlink match can't borrow the mode from a different line or from the broad lists.
    unmatched = await _page(client, world, search=dict(query, modes=["SSB"]))
    unmatched_pine = _county(unmatched)["cells"][0]
    assert [(eoc["name"], eoc["status"]) for eoc in unmatched_pine["eocs"]] == [("Station House", "none_reported")]
    assert unmatched_pine["members"]["reported"] == 0
    assert _county(unmatched, "Alder County")["cells"][0]["eocs"] == []


async def test_search_orders_tested_then_reported_then_name(client, db, world):
    for name, result in (("Balsam County", None), ("Ash County", None), ("Yew County", "worked")):
        db.add(TeamSectionCounty(section_team_id=world.section.id, name=name, fields=json.dumps({
            "eoc_radio": {"lines": [_line(VOICE, result)], "backup_power": "fixed"},
        })))
    await db.commit()
    result = await _page(client, world, search=FULL_SEARCH)
    assert [row["name"] for row in result["counties"]] == [
        "Pine County", "Yew County", "Ash County", "Balsam County", "Alder County"]


@pytest.mark.parametrize("q", ("{", "{}", "[]", '{"bands":["private invalid value"]}', '{"modes":["Moon"]}',
                                json.dumps({"bands": ["2m"] * 19}), json.dumps({"modes": ["FM voice"] * 16}),
                                '{"path":"cable"}', '{"function":"invalid"}', '{"tested":1}', '{"extra":true}', "x" * 6001))
async def test_query_validation(client, world, q):
    for suffix in ("", ".csv"):
        response = await _request(client, world, q=q, suffix=suffix)
        assert response.status_code == 422
        assert "private invalid value" not in response.text
    assert (await _request(client, world, search=FULL_SEARCH)).status_code == 200


async def test_query_count_and_support_reads(client, db, world):
    access = await A.load_team_access(db, world.section, world.leader)
    connection = (await db.connection()).sync_connection
    queries = []
    prepared = []
    prepare = stations.station_with_combinations

    def listen(_conn, _cursor, statement, _params, _context, _many):
        queries.append(statement.split()[0])

    async def measured():
        queries.clear()
        event.listen(connection, "before_cursor_execute", listen)
        try:
            await C.build(db, world.section, access, world.leader, C.COMMON, backup_power=False, tested=False,
                          searching=False, made_on=DAY)
        finally:
            event.remove(connection, "before_cursor_execute", listen)
        return queries[:]

    def prepare_once(row, *args):
        prepared.append(row.id)
        return prepare(row, *args)

    with patch.object(stations, "station_with_combinations", side_effect=prepare_once):
        assert await measured() == ["SELECT"] * 12
        assert len(prepared) == len(set(prepared)) == 5
    for index in range(6):
        team = await create_team(db, world.leader, name=f"County {index}")
        db.add(TeamSectionLink(team_id=team.id, section_team_id=world.section.id, status="active", requested_at=NOW))
        for person in range(3):
            await _station(db, await _record(db, team), f"Station {person}", lines=(VOICE, CLIENT), worked=True)
        _eoc(db, team, f"County {index} EOC", [_line(VOICE, "worked")])
    await db.flush()
    assert await measured() == ["SELECT"] * 12
    await db.commit()
    assert not (await db.scalars(select(AuditEvent).where(AuditEvent.action == "team.support_read"))).all()
    support = await _request(client, world, user="support", suffix=".csv", search=FULL_SEARCH)
    assert support.status_code == 200
    notes = (await db.scalars(select(AuditEvent).where(AuditEvent.action == "team.support_read"))).all()
    assert len(notes) == len({note.target_id for note in notes}) == 8
    assert all(json.loads(note.details) == {"what": "section capabilities"} for note in notes)


async def test_read_permissions_match_the_section_action(client, db, world):
    unit = TeamUnit(team_id=world.section.id, name="North", created_at=NOW)
    db.add(unit)
    await db.flush()
    await _record(db, world.section, world.users["roster_mgr"], grants=[("roster_manager", None)])
    await _record(db, world.section, world.users["unit_in"], units=[unit], grants=[("roster_manager", unit)])
    await _record(db, world.section, world.users["teammate"])
    await db.commit()
    world.section.discoverable = True
    await db.commit()
    for actor in ("section_lead", "roster_mgr", "unit_in", "teammate", "stranger", "team_admin", "guest", "support"):
        allowed = actor in ("section_lead", "roster_mgr", "support")
        detail = await call(client, "GET", f"/{world.section.id}", world.users.get(actor))
        assert detail.status_code == 200
        assert detail.json()["actions"]["see_section_capabilities"] == allowed
        for suffix in ("", ".csv"):
            response = await _request(client, world, suffix=suffix, user=actor, search=FULL_SEARCH)
            assert (response.status_code == 200) == allowed
    assert (await call(client, "GET", f"/{world.team.id}/capabilities", world.users["team_admin"])).status_code == 403
    detail = (await call(client, "GET", f"/{world.team.id}", world.users["team_admin"])).json()
    assert "see_section_capabilities" not in detail["actions"]
