"""Section attendance through the API, using synthetic teams and sign-ins."""
import json
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import event, func, select, text

from app.models import (
    AuditEvent, TeamAppointment, TeamMemberTag, TeamPolicySetting, TeamSectionCounty, TeamSectionLink,
    TeamSectionMeetingCounty, TeamTagBoard,
)
from app.teams import access as A, section_meetings as M
from app.teams.deletion import purge_due_teams
from app.teams.service import create_team
from tests.test_teams_custom_fields import _record, build, call

pytestmark = pytest.mark.asyncio
NOW = datetime(2026, 11, 1, 1, tzinfo=timezone.utc)
MONTH = "?month=2026-11"


@pytest_asyncio.fixture
async def meeting_world(db, owner):
    team, member, users, _ = await build(db, owner)
    leader = users["section_lead"]
    section = await db.scalar(select(TeamSectionLink.section_team_id).where(TeamSectionLink.team_id == team.id))
    link = await db.scalar(select(TeamSectionLink).where(TeamSectionLink.team_id == team.id))
    link.accepted_at = NOW - timedelta(days=1)
    link.requested_at = link.accepted_at
    zone = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == section, TeamPolicySetting.key == "timezone"))
    zone.value = json.dumps("America/New_York")
    # The meeting's local date is October 31, although its UTC date is November 1.
    first = TeamTagBoard(team_id=section, name="October meeting", opened_at=NOW, closed_at=NOW, kind="meeting")
    second = TeamTagBoard(team_id=section, name="November meeting", opened_at=NOW + timedelta(days=14), kind="meeting")
    earlier = TeamTagBoard(team_id=section, name="Earlier meeting", opened_at=NOW - timedelta(days=330),
                           closed_at=NOW - timedelta(days=330), kind="meeting", logged_at=NOW)
    drill = TeamTagBoard(team_id=section, name="Drill", opened_at=NOW, kind="drill")
    old = TeamTagBoard(team_id=section, name="Old", opened_at=NOW - timedelta(days=370), kind="meeting")
    county = TeamSectionCounty(section_team_id=section, team_id=team.id, name="Pine County", fields="{}")
    local_fields = json.dumps({"contact": "Example, kc1memb"})
    others = [TeamSectionCounty(section_team_id=section, name=name, fields=fields, vacant=vacant) for name, fields, vacant in
              (("York", local_fields, False), ("Waldo", local_fields, True), ("Knox", "{}", True))]
    db.add_all([first, second, earlier, drill, old, county, *others])
    await db.flush()
    attendee = await _record(db, SimpleNamespace(id=section), users["member"])
    db.add(TeamAppointment(membership_id=member.id, title="EC", starts_on=date(2026, 10, 1),
                           ends_on=date(2026, 10, 31), created_at=NOW))
    db.add(TeamAppointment(membership_id=member.id, title="AEC", starts_on=date(2026, 11, 20), created_at=NOW))
    for board in (first, second):
        db.add(TeamMemberTag(board_id=board.id, membership_id=attendee.id, ordinal=1, state="in", in_at=NOW))
    await db.commit()
    return SimpleNamespace(team=team, member=member, users=users, leader=leader, section=section, link=link, first=first,
                           second=second, earlier=earlier, drill=drill, county=county, attendee=attendee,
                           path=f"/{section}/meeting-attendance")


def county_on(page, name):
    return next(county for county in page["counties"] if county["name"] == name)


async def read(client, world, user=None, query=MONTH):
    response = await call(client, "GET", world.path + query, user or world.leader)
    assert response.status_code == 200, response.text
    return response.json()


async def test_meeting_window_and_current_title(client, db, meeting_world):
    w = meeting_world
    page = await read(client, w)
    section = (await call(client, "GET", f"/{w.section}", w.leader)).json()
    assert section["actions"]["see_section_meeting_attendance"]
    ordinary = (await call(client, "GET", f"/{w.team.id}", w.users["team_admin"])).json()
    assert "see_section_meeting_attendance" not in ordinary["actions"]
    assert [row["id"] for row in page["meetings"]] == [w.second.id, w.first.id, w.earlier.id]
    assert [row["open"] for row in page["meetings"]] == [True, False, False]
    assert page["meetings"][1]["date"] == "2026-10-31"
    pine = county_on(page, "Pine County")
    assert [cell["status"] for cell in pine["cells"]] == ["not_recorded", "present", "not_recorded"]
    assert pine["cells"][1]["who"] == [{"name": "Member", "callsign": "KC1MEMB", "titles": ["EC"]}]
    assert (pine["attended"], pine["counted"]) == (1, 3)
    assert [county_on(page, name)["attended"] for name in ("York", "Waldo", "Knox")] == [2, 2, 0]
    assert county_on(page, "Knox")["cells"][0]["status"] == "no_ec"
    assert county_on(page, "Knox")["counted"] == 0
    assert (await read(client, w, query=""))["month"] == M.local_day(datetime.now(timezone.utc), page["timezone"]).strftime("%Y-%m")
    assert (await call(client, "GET", w.path + "?month=wrong", w.leader)).status_code == 422


async def test_visit_and_appointment_filters(client, db, meeting_world):
    w = meeting_world
    db.add(TeamAppointment(membership_id=w.member.id, title="Pending title", pending_since=NOW, created_at=NOW))
    unrelated = await _record(db, SimpleNamespace(id=w.section), w.users["teammate"])
    db.add(TeamMemberTag(board_id=w.second.id, membership_id=unrelated.id, ordinal=1, state="in", in_at=NOW))
    db.add(TeamAppointment(membership_id=w.member.id, title="Backup leader", starts_on=date(2026, 11, 1), created_at=NOW))
    original = await db.scalar(select(TeamMemberTag).where(TeamMemberTag.board_id == w.second.id))
    original.in_at = None
    original.state = "en_route"
    db.add_all([
        TeamMemberTag(board_id=w.second.id, membership_id=w.attendee.id, ordinal=2, state="out", in_at=NOW, pending=True),
        TeamMemberTag(board_id=w.second.id, membership_id=w.attendee.id, ordinal=3, state="out", in_at=NOW, voided_at=NOW),
    ])
    await db.commit()
    page = await read(client, w)
    assert "KC1TMAT" not in json.dumps(page)
    assert "Pending title" not in json.dumps(page)
    assert county_on(page, "Pine County")["cells"][0]["status"] == "not_recorded"
    original.state, original.in_at = "in", NOW
    await db.commit()
    assert county_on(await read(client, w), "Pine County")["cells"][0]["who"][0]["titles"] == ["Backup leader"]


async def test_identity_requires_account_or_primary_callsign(client, db, meeting_world):
    w = meeting_world
    original = await db.scalar(select(TeamMemberTag).where(TeamMemberTag.board_id == w.first.id))
    original.voided_at = NOW
    stranger = w.users["stranger"]
    stranger.callsign, stranger.name = w.users["member"].callsign.lower(), w.users["member"].name
    other = await _record(db, SimpleNamespace(id=w.section), stranger)
    db.add(TeamMemberTag(board_id=w.first.id, membership_id=other.id, ordinal=1, state="in", in_at=NOW))
    blank = await _record(db, w.team, first_name="Blank")
    blank_arrival = await _record(db, SimpleNamespace(id=w.section), first_name="Blank")
    db.add_all([TeamAppointment(membership_id=blank.id, title="EC", created_at=NOW),
                TeamMemberTag(board_id=w.first.id, membership_id=blank_arrival.id, ordinal=1, state="in", in_at=NOW)])
    await db.commit()
    assert county_on(await read(client, w), "Pine County")["cells"][1]["status"] == "not_recorded"
    guest = await _record(db, SimpleNamespace(id=w.section), first_name="Guest", callsign="kc1memb")
    db.add(TeamMemberTag(board_id=w.first.id, membership_id=guest.id, ordinal=1, state="in", in_at=NOW))
    await db.commit()
    cell = county_on(await read(client, w), "Pine County")["cells"][1]
    assert cell["count"] == 1 and cell["who"][0]["name"] == "Member"


async def test_share_preview_and_revocation(client, db, owner, meeting_world, monkeypatch):
    from app.routers import teams_core

    class PreviewClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return (NOW + timedelta(days=50)).astimezone(tz)

    monkeypatch.setattr(teams_core, "datetime", PreviewClock)
    w = meeting_world
    path = f"/{w.team.id}/section-share"
    for viewer in (owner, w.leader):
        result = await call(client, "GET", path, viewer)
        assert result.status_code == 200, result.text
        rows = result.json()["meeting_attendance"]
        assert [(row["name"], row["date"], row["count"]) for row in rows] == [("October meeting", "2026-10-31", 1)]
    assert (await call(client, "GET", path, w.users["teammate"])).status_code == 403
    assert "meeting_attendance" not in (await call(client, "GET", path + "?include_meeting_attendance=false", owner)).json()
    policy = await db.scalar(select(TeamPolicySetting).where(TeamPolicySetting.team_id == w.team.id, TeamPolicySetting.key == M.SHARE))
    policy.value = "false"
    await db.commit()
    assert "meeting_attendance" not in (await call(client, "GET", path, owner)).json()
    assert county_on(await read(client, w), "Pine County")["cells"][1]["status"] == "not_shared"
    policy.value, w.link.status = "true", "ended"
    await db.commit()
    assert (await call(client, "GET", path, owner)).json()["meeting_attendance"] == []
    assert (await call(client, "GET", path, w.leader)).status_code == 403
    assert county_on(await read(client, w), "Pine County")["cells"][1]["status"] == "not_recorded"
    w.link.status, w.team.archived_at = "active", NOW
    await db.commit()
    assert (await call(client, "GET", path, owner)).json()["meeting_attendance"] == []
    assert county_on(await read(client, w), "Pine County")["cells"][1]["status"] == "not_recorded"


async def test_manual_entry_priority_version_and_cleanup(client, db, meeting_world):
    w = meeting_world
    path = w.path + f"/{w.first.id}/counties"
    payload = {"county_id": w.county.id, "represented_by": "Entered Example, W1PINE", "version": 0}
    for viewer in (w.users["stranger"], w.users["support"]):
        assert (await call(client, "PUT", path + MONTH, viewer, payload)).status_code in (403, 404)
    wrong = w.path + f"/{w.drill.id}/counties"
    assert (await call(client, "PUT", wrong + MONTH, w.leader, payload)).status_code == 404
    assert (await call(client, "PUT", path + MONTH, w.leader, {**payload, "represented_by": "x" * 201})).status_code == 422
    result = await call(client, "PUT", path + MONTH, w.leader, payload)
    assert result.status_code == 200, result.text
    first = county_on(result.json(), "Pine County")["cells"][1]
    assert first["who"][0]["name"] == "Member" and first["version"] == 1
    assert (await call(client, "PUT", path + MONTH, w.leader, payload)).status_code == 409
    raw = await db.scalar(text("SELECT represented_by FROM team_section_meeting_counties"))
    assert payload["represented_by"] not in raw
    w.link.status = "ended"
    await db.commit()
    fallback = county_on(await read(client, w), "Pine County")["cells"][1]
    assert fallback["status"] == "present" and fallback["represented_by"] == payload["represented_by"]
    remove = path + f"/{w.county.id}"
    assert (await call(client, "DELETE", remove + MONTH + "&version=2", w.leader)).status_code == 409
    assert (await call(client, "DELETE", remove + MONTH + "&version=1", w.leader)).status_code == 200
    assert await db.scalar(select(func.count(TeamMemberTag.id))) == 2
    assert await db.scalar(select(func.count(TeamSectionMeetingCounty.id))) == 0
    assert (await call(client, "PUT", path + MONTH, w.leader, payload)).status_code == 200
    assert (await call(client, "DELETE", f"/{w.section}/counties/{w.county.id}?version=1", w.leader)).status_code in (200, 204)
    assert await db.scalar(select(func.count(TeamSectionMeetingCounty.id))) == 0


async def test_unlisted_prelink_and_manual_fallback(client, db, meeting_world):
    w = meeting_world
    w.county.team_id = None
    w.link.accepted_at = w.second.opened_at
    await db.commit()
    page = await read(client, w)
    unlisted = county_on(page, w.team.name)
    assert unlisted["county_id"] is None and unlisted["counted"] == 1
    assert [cell["status"] for cell in unlisted["cells"]] == ["not_recorded", "not_linked", "not_linked"]
    policy = await db.scalar(select(TeamPolicySetting).where(TeamPolicySetting.team_id == w.team.id, TeamPolicySetting.key == M.SHARE))
    policy.value = "false"
    await db.commit()
    result = await call(client, "PUT", w.path + f"/{w.first.id}/counties" + MONTH, w.leader,
                        {"team_id": w.team.id, "represented_by": "Pat Example", "version": 0})
    assert result.status_code == 200, result.text
    listed = county_on(result.json(), w.team.name)
    assert listed["county_id"] and listed["attended"] == 1 and listed["counted"] == 1
    assert listed["cells"][1]["represented_by"] == "Pat Example"


async def test_query_count_csv_and_support_audit(client, db, meeting_world):
    w = meeting_world
    from app.models import Team
    section = await db.get(Team, w.section)
    access = await A.load_team_access(db, section, w.leader)
    conn = (await db.connection()).sync_connection
    queries = []

    def count_query(connection, cursor, statement, params, context, many):
        queries.append(statement.split()[0])

    event.listen(conn, "before_cursor_execute", count_query)
    try:
        await M.build(db, section, access, w.leader, "2026-11")
        baseline = queries[:]
    finally:
        event.remove(conn, "before_cursor_execute", count_query)
    linked_ids = [w.team.id]
    for index in range(8):
        team = await create_team(db, w.leader, name=f"County {index}")
        linked_ids.append(team.id)
        db.add_all([TeamSectionLink(team_id=team.id, section_team_id=w.section, status="active", requested_at=NOW),
                    TeamTagBoard(team_id=w.section, name=f"Extra {index}", opened_at=NOW, kind="meeting")])
    await db.flush()
    queries.clear()
    event.listen(conn, "before_cursor_execute", count_query)
    try:
        await M.build(db, section, access, w.leader, "2026-11")
    finally:
        event.remove(conn, "before_cursor_execute", count_query)
    assert queries == baseline == ["SELECT"] * 10
    w.county.name = "=formula"
    await db.commit()
    csv = await call(client, "GET", w.path + ".csv" + MONTH, w.leader)
    assert csv.status_code == 200 and "'=formula" in csv.text and "1 of 11" in csv.text
    admin_page = await read(client, w, w.users["support"])
    assert not admin_page["actions"]["edit"]
    audits = (await db.scalars(select(AuditEvent).where(AuditEvent.action == "team.support_read"))).all()
    ids = [row.target_id for row in audits if json.loads(row.details or "{}").get("what") == "section meeting attendance"]
    assert sorted(ids) == sorted([w.section, *linked_ids])


async def test_purged_section_leaves_no_entries(db, meeting_world):
    from app.models import Team
    w = meeting_world
    db.add(TeamSectionMeetingCounty(board_id=w.first.id, county_id=w.county.id, represented_by="Pat", entered_at=NOW))
    section = await db.get(Team, w.section)
    section.archived_at = section.delete_after = NOW
    await db.commit()
    assert await purge_due_teams(db, NOW) == [w.section]
    assert await db.scalar(select(func.count(TeamSectionMeetingCounty.id))) == 0


async def test_one_ec_can_represent_two_linked_counties(client, db, meeting_world):
    w = meeting_world
    other = await create_team(db, w.leader, name="Twin County")
    ec = await _record(db, other, w.users["member"])
    db.add_all([
        TeamSectionLink(team_id=other.id, section_team_id=w.section, status="active", requested_at=NOW),
        TeamAppointment(membership_id=ec.id, title="EC", created_at=NOW),
    ])
    await db.commit()
    page = await read(client, w)
    for name in ("Pine County", "Twin County"):
        cell = county_on(page, name)["cells"][1]
        assert cell["status"] == "present"
        assert cell["count"] == 1 and cell["who"][0]["callsign"] == "KC1MEMB"
