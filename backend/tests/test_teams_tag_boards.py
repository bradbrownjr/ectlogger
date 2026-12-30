"""M1A Part 1. Synthetic Teams and separate SQLite connections for races."""
import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app
from app.models import (
    Net, NetStatus, TeamAppointment, TeamAsset, TeamHistory, TeamLocation, TeamMemberProfile,
    TeamMembership, TeamMemberTag, TeamMemberTagEvent, TeamPolicySetting, TeamTagBoard, TeamUnit, User,
)
from app.teams import tag_boards as boards
from app.teams.review import _remind_team
from app.teams.service import create_team
from tests.conftest import auth_headers
from tests.test_teams_custom_fields import NOW, _record, build, call

pytestmark = pytest.mark.asyncio
MOBILE = {"mobile": True}
HALL = {"place_text": "Hall A"}


async def request(client, method, path, user, body=None, status=200):
    result = await call(client, method, path, user, body)
    assert result.status_code == status, (path, result.text)
    return result.json()


async def opened(client, team, user, **extra):
    path = f"/{team.id}/tag-boards"
    result = await request(client, "POST", path, user, {"name": "Practice", **extra}, 201)
    return f"{path}/{result['id']}", result


async def start(client, path, user, mid, *, channel="radio", kind="in", place=HALL, status=200, **extra):
    return await request(client, "POST", path + "/tags", user, {
        "kind": kind, "channel": channel, "membership_id": mid, "place": place, **extra}, status)


async def change(client, path, user, row, kind, channel="radio", status=200, **extra):
    return await request(client, "POST", path + "/tags", user, {
        "kind": kind, "channel": channel, "membership_id": row["membership_id"], "member_tag_id": row["id"],
        "version": row["version"], **extra}, status)


async def setting(client, team, user, key, value, status=200):
    return await request(client, "PUT", f"/{team.id}/settings/{key}", user, {"version": 1, "value": value}, status)


# ========== SCANNING THE QR CODE ==========

async def test_scanning_the_code_tags_nobody_in(client, db, owner):
    """The code opens the activity's page. Every read that page makes leaves the
    board as it was: only pressing Tag me in tags somebody in (Brad, 2026-12-24)."""
    team, _, users, _ = await build(db, owner)
    path, board = await opened(client, team, owner)
    code = await request(client, "GET", path + "/code", owner)
    assert code["url"].endswith(f"/teams/{team.id}/activities/{board['id']}")
    count = lambda model: select(func.count()).select_from(model)  # noqa: E731
    before = [await db.scalar(count(model)) for model in (TeamMemberTag, TeamMemberTagEvent)]
    readers = 0
    for user in (owner, *users.values()):
        for read in ("", "/header", "/code", ""):
            readers += (await call(client, "GET", path + read, user)).status_code == 200
        await call(client, "GET", f"/{team.id}/tag-boards", user)
    assert readers > 4
    assert [await db.scalar(count(model)) for model in (TeamMemberTag, TeamMemberTagEvent)] == before


# ========== AUTHORITY AND PRIVACY ==========

async def test_policy_defaults_old_team_and_grants(client, db, owner):
    team, target, users, _ = await build(db, owner)
    keys = {"tag_board.check_minutes": 60, "tag_board.en_route": True, "tag_board.who_may_open": "members", "retention.tag_whereabouts_days": None}
    scope = (TeamPolicySetting.team_id == team.id, TeamPolicySetting.key.in_(keys))
    assert {r.key: json.loads(r.value) for r in await db.scalars(select(TeamPolicySetting).where(*scope))} == keys
    # Simulate a team made before these settings. An appointment grants nothing.
    await db.execute(delete(TeamPolicySetting).where(*scope))
    db.add(TeamAppointment(membership_id=target.id, title="EC", created_at=NOW))
    await db.commit()
    settings = await request(client, "GET", f"/{team.id}/settings", owner)
    assert {r["key"]: r["value"] for r in settings if r["key"] in keys} == keys
    await setting(client, team, owner, "tag_board.who_may_open", "everyone", 422)
    await setting(client, team, owner, "tag_board.en_route", 0, 422)
    for bad in (-1, 1441, True, None, "60"):
        await setting(client, team, owner, "tag_board.check_minutes", bad, 422)
    await setting(client, team, owner, "retention.tag_whereabouts_days", -1, 422)
    await setting(client, team, owner, "tag_board.who_may_open", "staff")
    await setting(client, team, owner, "tag_board.en_route", False)
    root = f"/{team.id}/tag-boards"
    for key in ("member", "unit_in", "unit_out", "roster_mgr", "team_admin"):
        can_open = key != "member"
        listing = await request(client, "GET", root, users[key])
        assert listing["actions"]["open"] is can_open
        if not can_open:
            await request(client, "POST", root, users[key], {"name": "Practice"}, 403)
    path, board = await opened(client, team, users["unit_out"])
    assert not board["actions"]["en_route"] and board["actions"]["close"]
    assert not board["actions"]["assisted_en_route"]
    await start(client, path, owner, target.id, kind="en_route", status=403)
    # The new keeper covers this board, including records outside their unit.
    await start(client, path, users["unit_out"], target.id)


@pytest.mark.parametrize("stage", ["trainee", "reserve", "active"])
async def test_teammate_can_open_and_hand_over(client, db, owner, other, stage):
    team = await create_team(db, owner, name="Team")
    member = await _record(db, team, other, stage=stage)
    offline = await _record(db, team, first_name="Unlinked")
    await db.commit()
    path, board = await opened(client, team, other, authorized_by_name="Casey", authorized_by_role="Duty officer",
                               authorized_by_agency="County", incident_label="Storm")
    assert board["opened_by_id"] == board["keeper_id"] == other.id
    assert (board["authorized_by_name"], board["authorized_by_role"], board["authorized_by_agency"]) == (
        "Casey", "Duty officer", "County")
    assert board["actions"]["handover"]
    detail = await request(client, "GET", path, other)
    recipient = detail["keeper_choices"][0]["membership_id"]
    assert len(detail["keeper_choices"]) == 1
    for invalid in (member.id, offline.id):
        await request(client, "POST", path + "/handover", other, {"membership_id": invalid, "briefing": "Ready"}, 422)
    await request(client, "POST", path + "/handover", other, {"membership_id": recipient, "briefing": " "}, 422)
    after = await request(client, "POST", path + "/handover", other,
                          {"membership_id": recipient, "briefing": "Blue door", "effective_at": board["opened_at"]})
    assert after["keeper_id"] == owner.id and after["opened_by_id"] == other.id
    # No longer the keeper, they read it like any teammate.
    assert not after["actions"]["close"] and after["actions"]["see_people"]
    await request(client, "POST", path + "/close", other, {}, 403)
    event, = (await request(client, "GET", path, owner))["handovers"]
    assert event["note"] == "Blue door" and event["at"] == board["opened_at"]
    assert event["from_keeper_id"] == other.id and event["to_keeper_id"] == owner.id
    await request(client, "POST", path + "/handover", owner, {"membership_id": member.id, "briefing": "Next shift"})
    assert (await request(client, "GET", path, other))["keeper_id"] == other.id


async def test_limited_header_and_self_channel(client, db, owner):
    team, target, users, _ = await build(db, owner)
    path, board = await opened(client, team, owner, incident_label="Storm", authorized_by_name="Private name")
    member = users["member"]
    await start(client, path, owner, board["my_membership_id"], note="Private note")
    for user in (None, users["section_lead"], users["stranger"], users["support"]):
        await request(client, "GET", path + "/header", user, status=403)
    header = await request(client, "GET", path + "/header", member)
    # The list says whether there are notes. Their text and files come with the one activity,
    # and so does its training. None is sent, so a page drops the courses or credit once they are removed.
    assert header.pop("training_session") is None and header.pop("training_credit") is None
    assert not header["actions"].pop("give_training_credit")
    record = ("notes", "notes_version", "written_on", "completed_by", "position", "objectives",
              "went_well", "to_improve", "not_met_reason", "other", "follow_up", "report_version", "files", "agenda")
    assert {key: value for key, value in header.items() if key not in record} == (
        await request(client, "GET", f"/{team.id}/tag-boards", member))["boards"][0]
    assert header["in_count"] == 1 and header["actions"]["tag_in"] and header["actions"]["see_people"]
    # A teammate who isn't there still sees who is, and can change nothing.
    seen = await request(client, "GET", path, member)
    assert seen["tags"][0]["place"] == "Hall A" and not seen["tag_choices"]
    assert not any(seen["tags"][0]["actions"].values())
    await start(client, path, member, board["my_membership_id"], channel="self", status=403)
    await start(client, path, owner, target.id, channel="self", status=403)
    await start(client, path, member, target.id, status=403)
    row = await start(client, path, member, target.id, channel="self", kind="en_route")
    assert row["actions"]["tag_in"] and not row["actions"]["edit"]
    detail = await request(client, "GET", path, member)
    assert detail["actions"]["see_people"] and not detail["actions"]["tag_in"]
    assert detail["tags"][0]["place"] == "Hall A" and not detail["tag_choices"]
    assert not any(detail["tags"][0]["actions"].values())
    row = await change(client, path, member, row, "in", "self")
    assert row["actions"]["tag_out"] and row["actions"]["move"]
    await request(client, "PATCH", f"{path}/tags/{row['id']}", member,
                  {"channel": "self", "version": row["version"], "travel_minutes": 5}, 403)
    row = await change(client, path, member, row, "out", "self", travel_minutes=12)
    assert all(e["channel"] == "self" and e["recorded_by_id"] == member.id for e in row["events"])
    assert (await request(client, "GET", path, member))["actions"]["tag_in"]


async def test_unit_scope_and_void_keeps_ordinal(client, db, owner):
    team, target, users, _ = await build(db, owner)
    path, _ = await opened(client, team, owner)
    north, south = users["unit_in"], users["unit_out"]
    for user, allowed in ((north, True), (south, False), (users["roster_mgr"], True)):
        detail = await request(client, "GET", path, user)
        assert (target.id in {r["membership_id"] for r in detail["tag_choices"]}) is allowed
        assert detail["actions"]["close"] is (user == users["roster_mgr"])
    await start(client, path, south, target.id, status=403)
    first = await start(client, path, north, target.id)
    assert first["actions"]["void"] and first["actions"]["edit"]
    url = f"{path}/tags/{first['id']}"
    assert not any((await request(client, "GET", path, south))["tags"][0]["actions"].values())
    await change(client, path, south, first, "out", status=403)
    await request(client, "PATCH", url, south, {"version": 1, "channel": "phone", "travel_minutes": 1}, 403)
    reason = {"version": 1, "channel": "phone", "reason": "Wrong name"}
    await request(client, "POST", url + "/void", south, reason, 403)
    await request(client, "POST", url + "/void", north, {**reason, "reason": " "}, 422)
    struck = await request(client, "POST", url + "/void", north, reason)
    assert struck["voided_at"] and struck["id"] == first["id"] and struck["events"][-1]["note"] == "Wrong name"
    assert not any(struck["actions"].values())
    # Open, every teammate reads it. Closed, only those who were there and those who keep it.
    await request(client, "GET", path, users["member"])
    second = await start(client, path, north, target.id)
    assert second["id"] != first["id"] and second["ordinal"] == 2
    scoped = await request(client, "GET", path, north)
    assert scoped["actions"]["add_guest"] and not scoped["actions"]["add_guest_without_unit"]
    assert len(scoped["guest_unit_ids"]) == 1
    await request(client, "POST", path + "/guests", north, {"name": "Helper"}, 403)
    for name, status in (("North", 201), ("South", 403)):
        unit = await db.scalar(select(TeamUnit.id).where(TeamUnit.team_id == team.id, TeamUnit.name == name))
        await request(client, "POST", path + "/guests", north, {"name": "Helper", "unit_id": unit}, status)
    assert await db.scalar(select(TeamHistory.id).where(TeamHistory.action == "team.member_tag_voided"))


# ========== VISITS AND ACCOUNTABILITY ==========

async def test_places_edits_and_separate_travel(client, db, owner):
    team = await create_team(db, owner, name="County")
    other = await create_team(db, owner, name="Other")
    site, archived, foreign = [
        TeamLocation(team_id=t.id, name=name, archived_at=when, created_at=NOW, location_type="eoc")
        for t, name, when in ((team, "East", None), (team, "Old", NOW), (other, "West", None))]
    db.add_all([site, archived, foreign])
    await db.commit()
    path, board = await opened(client, team, owner)
    mid = board["my_membership_id"]
    for place in (None, {}, {"location_id": archived.id}, {"location_id": foreign.id}, {"place_text": " "},
                  {**HALL, **MOBILE}, {**HALL, "location_id": site.id}):
        await start(client, path, owner, mid, place=place, status=422)
    for fields in ({"travel_minutes": -1}, {"travel_minutes": 2.5}, {"channel": "gps"}, {"at": "2026-01-01T11:00"}):
        await start(client, path, owner, mid, status=422, **fields)

    def ago(minutes):
        return (NOW - timedelta(minutes=minutes)).isoformat()

    row = await start(client, path, owner, mid, kind="en_route", place={"location_id": site.id}, at=ago(90))
    assert row["place"] == "East" and row["presence_minutes"] is None
    await start(client, path, owner, mid, status=409)
    await change(client, path, owner, row, "in", at=ago(100), status=422)
    row = await change(client, path, owner, row, "in", at=ago(60), task_label="Setup")
    row = await change(client, path, owner, row, "moved", "phone", place=MOBILE, at=ago(40))
    assert row["mobile"] and row["location_id"] is None
    url = f"{path}/tags/{row['id']}"
    await request(client, "PATCH", url, owner, {"version": 1, "channel": "paper", "task_label": "Stale"}, 409)
    row = await request(client, "PATCH", url, owner, {
        "version": row["version"], "place": HALL, "task_label": "Log", "travel_minutes": 50,
        "channel": "paper", "in_at": ago(55), "note": "From clipboard"})
    assert row["task_label"] == "Log" and row["place"] == "Hall A" and not row["mobile"]
    row = await request(client, "PATCH", url, owner, {
        "version": row["version"], "expected_out_at": ago(30), "channel": "in_person"})
    assert row["overdue"]
    row = await change(client, path, owner, row, "out", at=ago(10))
    assert row["travel_minutes"] == 50 and row["presence_minutes"] == 45 and not row["overdue"]
    assert [e["kind"] for e in row["events"]] == ["en_route", "in", "moved", "edited", "expected_out_changed", "out"]
    assert row["events"][3]["travel_minutes"] == 50 and row["events"][3]["channel"] == "paper"
    await change(client, path, owner, row, "in", status=409)
    second = await start(client, path, owner, mid)
    assert second["ordinal"] == 2 and second["id"] != row["id"]
    raw = (await db.execute(text("SELECT place_text, task_label FROM team_member_tags WHERE id=:id"),
                            {"id": row["id"]})).one()
    assert all(value.startswith("enc1:") for value in raw)
    assert (await db.scalar(text("SELECT note FROM team_member_tag_events WHERE kind='edited'"))).startswith("enc1:")


async def test_midnight_overdue_and_close_exact_set(client, db, owner, other, monkeypatch):
    team = await create_team(db, owner, name="County", timezone="America/New_York")
    member = await _record(db, team, other)
    offline = await _record(db, team, first_name="Morgan")
    await db.commit()
    clock = datetime(2026, 3, 1, 2, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(boards, "now", lambda: clock)
    path, board = await opened(client, team, owner)
    assert board["date"] == "2026-02-28" and board["opened_at"].endswith("-05:00")
    expected = (clock + timedelta(minutes=1)).isoformat()
    first = await start(client, path, owner, member.id, expected_out_at=expected)
    assert first["in_at"].startswith("2026-02-28") and not first["overdue"]
    await start(client, path, owner, offline.id, kind="en_route", place=MOBILE, expected_out_at=expected)
    clock += timedelta(hours=4)
    detail = await request(client, "GET", path, owner)
    assert (detail["in_count"], detail["en_route_count"], detail["overdue_count"]) == (1, 1, 2)
    assert detail["tags"][1]["overdue"] and not detail["tags"][1]["not_heard"]
    assert detail["tags"][0] == {**first, "overdue": True, "not_heard": True}
    assert await db.scalar(select(func.count()).select_from(TeamMemberTagEvent)) == 2
    assert (await db.get(TeamMemberTag, first["id"])).in_at.hour == 2
    for stale in ([], [member.id], [member.id, offline.id, 9999]):
        conflict = await request(client, "POST", path + "/close", owner, {"acknowledged_membership_ids": stale}, 409)
        people = conflict["detail"]["open_tags"]
        assert {p["membership_id"] for p in people} == {member.id, offline.id}
        assert people[0]["callsign"] == other.callsign and people[0]["place"] == "Hall A"
        assert people[1]["name"] == "Morgan" and people[1]["place"] == "Mobile"
    await change(client, path, owner, detail["tags"][1], "out")
    conflict = await request(client, "POST", path + "/close", owner,
                             {"acknowledged_membership_ids": [member.id, offline.id]}, 409)
    assert [p["membership_id"] for p in conflict["detail"]["open_tags"]] == [member.id]
    closed = await request(client, "POST", path + "/close", owner, {"acknowledged_membership_ids": [member.id]})
    assert closed["closed_with_open_tags"] and not closed["actions"]["close"]
    first, second = (await request(client, "GET", path, other))["tags"]
    assert first["open_at_close"] and first["state"] == "in" and first["out_at"] is None
    assert not first["actions"]["tag_out"] and not second["open_at_close"] and second["presence_minutes"] is None
    await change(client, path, other, first, "out", "self", 403)
    await start(client, path, owner, offline.id, status=403)
    await opened(client, team, owner)
    resolved = await change(client, path, owner, first, "out")
    assert resolved["state"] == "out" and resolved["open_at_close"] and resolved["presence_minutes"] == 240
    assert json.loads(await db.scalar(select(TeamHistory.details).where(
        TeamHistory.action == "team.tag_board_closed")))["acknowledged_membership_ids"] == [member.id]


async def test_guests_and_radio_without_a_net(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    await _record(db, team, other)
    offline = await _record(db, team, first_name="Sky", email="sky@example.com")
    await db.commit()
    root = f"/{team.id}"
    path, _ = await opened(client, team, other)
    guest = await request(client, "POST", path + "/guests", other, {
        "name": "Alex Visitor", "phone": "207-555-0101", "email": "visitor@example.com",
        "agency": "County", "title": "Director"}, 201)
    mid = guest["membership_id"]
    assert (await db.get(TeamMembership, mid)).stage == "external"
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == mid))
    assert (profile.guest_agency, profile.guest_title, profile.phone_cell, profile.email) == (
        "County", "Director", "207-555-0101", "visitor@example.com")
    for ident in (offline.id, mid):
        row = await start(client, path, other, ident, at=(NOW - timedelta(minutes=18)).isoformat())
        assert row["callsign"] is None
        row = await change(client, path, other, row, "out")
        assert len(row["events"]) == 2 and all(
            e["channel"] == "radio" and e["recorded_by_id"] == other.id for e in row["events"])
        assert datetime.fromisoformat(row["events"][0]["at"]) < datetime.fromisoformat(row["events"][0]["recorded_at"])
    assert "visitor@example.com" not in json.dumps(await request(client, "GET", path, other))
    assert (await request(client, "GET", root, owner))["stats"]["member_count"] == 3
    directory = await request(client, "GET", root + "/roster", other)
    assert mid not in {r["id"] for r in directory["members"]}
    export = await call(client, "GET", root + "/roster/export.csv?kind=directory", owner)
    assert export.status_code == 200 and "Alex Visitor" not in export.text
    query = {"lines": [{"band": "2m"}], "include": ["reserve", "trainee"]}
    search = await call(client, "GET", root + "/roster/station-search", owner, params={"q": json.dumps(query)})
    assert search.status_code == 200 and len(search.json()["members"]) == 3
    assert mid not in {r["membership_id"] for r in search.json()["members"]}
    await setting(client, team, owner, "review_period_days", 30)
    await setting(client, team, owner, "review_reminders", True)
    recipients = {r[0] for r in await _remind_team(db, team, NOW + timedelta(days=60))}
    # Sky has no account to confirm a record with, so gets no reminder either.
    assert "other@test.com" in recipients and not recipients & {"sky@example.com", "visitor@example.com"}
    await db.commit()
    closed = await request(client, "POST", path + "/close", other, {})
    assert not closed["closed_with_open_tags"] and await db.scalar(select(Net.id)) is None
    actions = set(await db.scalars(select(TeamHistory.action)))
    assert {"team.tag_guest_added", "team.tag_board_opened", "team.tag_board_closed"} <= actions


async def test_active_net_independence_and_held_kit(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    person = await _record(db, team, other)
    net = Net(team_id=team.id, name="Radio", owner_id=owner.id, status=NetStatus.ACTIVE)
    kit = TeamAsset(team_id=team.id, name="Kit", category="kit", held_by_membership_id=person.id, created_at=NOW)
    db.add_all([net, kit])
    await db.flush()
    db.add(TeamAsset(team_id=team.id, name="Handheld", category="radio", parent_id=kit.id, created_at=NOW))
    await db.commit()
    path, board = await opened(client, team, owner, net_id=net.id)
    assert board["net_id"] == net.id
    visit = await start(client, path, other, person.id, channel="self")
    assert await db.scalar(text("SELECT count(*) FROM check_ins")) == 0
    response = await client.post(f"/api/check-ins/nets/{net.id}/check-ins",
                                 json={"callsign": owner.callsign}, headers=auth_headers(owner))
    assert response.is_success, response.text
    assert await db.scalar(text("SELECT count(*) FROM check_ins")) == 1
    assert await db.scalar(select(func.count()).select_from(TeamMemberTag)) == 1
    assert await db.scalar(select(func.count()).select_from(TeamMemberTagEvent)) == 1
    visit = await change(client, path, other, visit, "out", "self")
    assert set(visit["held_equipment"]) == {"Kit", "Handheld"}
    await db.refresh(kit)
    assert kit.held_by_membership_id == person.id
    await request(client, "POST", path + "/close", owner, {})
    await db.refresh(net)
    assert net.status == NetStatus.ACTIVE


async def test_two_present_at_close_and_late_unit_departure(client, db, owner):
    team, target, users, _ = await build(db, owner)
    path, board = await opened(client, team, users["teammate"])
    await start(client, path, owner, target.id)
    await start(client, path, owner, board["my_membership_id"])
    manager = users["roster_mgr"]
    refused = await request(client, "POST", path + "/close", manager, {}, 409)
    ids = [row["membership_id"] for row in refused["detail"]["open_tags"]]
    assert ids == [target.id, board["my_membership_id"]]
    await request(client, "POST", path + "/close", manager, {"acknowledged_membership_ids": ids[::-1]})
    rows = (await request(client, "GET", path, users["unit_in"]))["tags"]
    assert all(row["open_at_close"] and row["state"] == "in" and not row["out_at"] for row in rows)
    assert rows[0]["actions"]["assisted_out"] and not rows[1]["actions"]["assisted_out"]
    await change(client, path, users["unit_in"], rows[1], "out", status=403)
    await change(client, path, users["unit_in"], rows[0], "out")
    await change(client, path, users["teammate"], rows[1], "out")
    assert (await request(client, "GET", path, owner))["in_count"] == 0


async def test_cross_team_references_and_archived_team(client, db, owner):
    team = await create_team(db, owner, name="One")
    another = await create_team(db, owner, name="Two")
    visitor = await _record(db, another)
    net = Net(team_id=another.id, name="Other team", owner_id=owner.id, status=NetStatus.ACTIVE)
    db.add(net)
    await db.commit()
    root = f"/{team.id}/tag-boards"
    await request(client, "POST", root, owner, {"name": "Practice", "net_id": net.id}, 422)
    path, board = await opened(client, team, owner)
    await start(client, path, owner, visitor.id, status=404)
    await request(client, "POST", path + "/handover", owner,
                  {"membership_id": visitor.id, "briefing": "Ready"}, 404)
    team.archived_at = NOW
    await db.commit()
    assert not (await request(client, "GET", root, owner))["actions"]["open"]
    detail = await request(client, "GET", path, owner)
    assert not detail["actions"]["tag_in"] and not detail["actions"]["tag_others"]
    await start(client, path, owner, board["my_membership_id"], status=403)


# ========== CONCURRENCY AND DATABASE CONSTRAINTS ==========

async def test_partial_index_independent_of_service(db, owner):
    """One open tag per person per board is the database's rule as well. One
    open board per team stopped being one with M1A-11."""
    team = await create_team(db, owner, name="County")
    person = await _record(db, team, first_name="Sam")

    def new_board():
        return TeamTagBoard(team_id=team.id, name="Work", opened_at=NOW)

    board = new_board()
    db.add_all([board, new_board()])
    await db.flush()

    def visit(ordinal, state):
        return TeamMemberTag(board_id=board.id, membership_id=person.id, ordinal=ordinal, state=state, mobile=True)

    first = visit(1, "en_route")
    db.add(first)
    await db.flush()
    with pytest.raises(IntegrityError):
        async with db.begin_nested():
            db.add(visit(2, "in"))
            await db.flush()
    first.voided_at = NOW
    await db.flush()
    db.add_all([visit(2, "out"), visit(3, "in")])
    board.closed_at = NOW
    await db.flush()
    db.add(new_board())
    await db.commit()


async def test_two_real_connections_race_to_open_and_tag(client, tmp_path):
    # An in-memory StaticPool shares a single transaction. Use a file and
    # production autoflush settings so the losing writer sees the commit.
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'race.db'}")
    sessions = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)

    async def independent_db():
        async with sessions() as session:
            yield session

    original = app.dependency_overrides[get_db]
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with sessions() as session:
            user = User(email="radio@example.com", callsign="KC1TEST", is_active=True)
            session.add(user)
            await session.flush()
            team = await create_team(session, user, name="Race")
            await session.commit()
        app.dependency_overrides[get_db] = independent_db
        root = f"/{team.id}/tag-boards"
        results = await asyncio.gather(*(call(client, "POST", root, user, {"name": name}) for name in ("One", "Two")))
        winner, loser = sorted(results, key=lambda r: r.status_code)
        assert (winner.status_code, loser.status_code) == (201, 409)
        board = winner.json()
        assert [item["id"] for item in loser.json()["detail"]["open_activities"]] == [board["id"]]
        path = f"{root}/{board['id']}/tags"
        body = {"kind": "in", "membership_id": board["my_membership_id"], "channel": "self", "place": MOBILE}
        results = await asyncio.gather(*(call(client, "POST", path, user, body) for _ in range(2)))
        assert sorted(r.status_code for r in results) == [200, 409]
        async with sessions() as session:
            for model in (TeamTagBoard, TeamMemberTag, TeamMemberTagEvent):
                assert await session.scalar(select(func.count()).select_from(model)) == 1
    finally:
        app.dependency_overrides[get_db] = original
        await engine.dispose()
