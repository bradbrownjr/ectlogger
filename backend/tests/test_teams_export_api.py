"""Roster CSV exports, the own-record download, and 409 answers for stale Teams edits."""
import csv
import io
import json
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models import (
    TeamAppointment, TeamApplication, TeamChangeRequest, TeamGrant, TeamHistory, TeamMemberProfile,
    TeamMembership, TeamPolicySetting, TeamSectionLink, TeamUnit, TeamUnitAssignment, User, UserRole,
)
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
STALE = "Someone else changed this. Reload to see their change."


async def call(client, method, path, user, body=None):
    kwargs = {"headers": auth_headers(user)}
    if body is not None:
        kwargs["json"] = body
    return await client.request(method, "/api/teams" + path, **kwargs)


def parse(response):
    """Decode a CSV download into its header row and its data rows."""
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    return rows[0], rows[1:]


async def add_member(db, team, user=None, stage="active", units=(), **profile):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, created_at=NOW)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, **profile))
    for unit in units:
        db.add(TeamUnitAssignment(membership_id=member.id, unit_id=unit.id, created_at=NOW))
    await db.flush()
    return member


@pytest_asyncio.fixture()
async def roster(db, owner, other):
    """A team with two units, a shared and an unshared teammate, and a former member."""
    # A linked record takes its name and callsign from the account.
    owner.name, other.name = "Owen Owner", "Olive Other"
    team = await create_team(db, owner, name="Cumberland County ARES", programs=["ares"])
    north = TeamUnit(team_id=team.id, name="North", created_at=NOW)
    south = TeamUnit(team_id=team.id, name="South", created_at=NOW)
    db.add_all([north, south])
    await db.flush()
    # `other` is a teammate who manages the North unit only.
    manager = await add_member(db, team, other, units=[north], first_name="Olive", last_name="Other",
                               callsign="KC1OTH", email_mode="own", email="olive@example.test",
                               phone_cell="555-0101", share_with_team=False)
    db.add(TeamGrant(membership_id=manager.id, kind="roster_manager", unit_id=north.id, granted_at=NOW))
    shared = await add_member(db, team, units=[north], first_name="Sam", last_name="Shared", callsign="N1SAM",
                              email_mode="own", email="sam@example.test", phone_cell="555-0102",
                              phone_home="555-0103", address="1 Private Way", share_with_team=True)
    unshared = await add_member(db, team, units=[south], first_name="Una", last_name="Unshared", callsign="N1UNA",
                                email_mode="own", email="una@example.test", phone_cell="555-0104",
                                share_with_team=False)
    former = await add_member(db, team, stage="historical", first_name="Fred", last_name="Former", callsign="N1FRD",
                              email_mode="own", email="fred@example.test", share_with_team=True)
    await db.commit()
    return team, {"north": north, "south": south, "manager": manager, "shared": shared,
                  "unshared": unshared, "former": former}


@pytest_asyncio.fixture()
async def teammate(db, roster):
    """A plain teammate who may see the directory and nothing more."""
    team, _ = roster
    user = User(email="mate@test.com", name="Tim Mate", callsign="KC1MTE", role=UserRole.USER, is_active=True)
    db.add(user)
    await db.flush()
    await add_member(db, team, user, first_name="Tim", last_name="Mate", callsign="KC1MTE",
                     email_mode="own", email="tim@example.test", share_with_team=False)
    await db.commit()
    return user


def export_path(team, kind, suffix="export.csv", fields=None, **query):
    parts = [f"kind={kind}"] + ([f"fields={fields}"] if fields else [])
    parts += [f"{key}={value}" for key, value in query.items()]
    return f"/{team.id}/roster/{suffix}?" + "&".join(parts)


# ========== COLUMNS AND ROWS ==========

async def test_directory_and_staff_exports_offer_different_columns(client, roster, owner, teammate):
    team, _ = roster
    directory = await call(client, "GET", export_path(team, "directory", "export/preview"), teammate)
    staff = await call(client, "GET", export_path(team, "staff", "export/preview"), owner)
    assert directory.status_code == staff.status_code == 200
    directory_keys = {col["key"] for col in directory.json()["available"]}
    staff_keys = {col["key"] for col in staff.json()["available"]}
    assert {"name", "callsign", "titles", "email", "phone_cell"} <= directory_keys
    assert not directory_keys & {"address", "stage", "units", "deployment", "skills", "background_check"}
    assert {"address", "stage", "units", "deployment", "skills", "background_check"} <= staff_keys
    # The staff note, the historical disposition and invite data are never offered.
    assert not staff_keys & {"staff_note", "historical_disposition", "invite", "invite_status"}
    assert [col["key"] for col in directory.json()["columns"]] == [
        "name", "callsign", "titles", "unit_number", "email", "phone_cell"]
    assert [col["key"] for col in staff.json()["columns"]] == [
        "name", "callsign", "stage", "units", "unit_number", "email", "phone_cell", "deployment"]
    assert "address" not in {col["key"] for col in staff.json()["columns"]}
    assert {col["group"] for col in staff.json()["available"]} >= {"identity", "roster", "contact", "address"}


async def test_a_teammate_gets_blanks_for_contacts_that_are_not_shared(client, roster, teammate):
    team, _ = roster
    header, rows = parse(await call(client, "GET", export_path(team, "directory"), teammate))
    assert header == ["Name", "Callsign", "Titles", "Unit number", "Email", "Cell phone"]
    by_name = {row[0]: row for row in rows}
    # Former members are not teammates, so the directory leaves them out.
    assert {"Olive Other", "Sam Shared", "Una Unshared", "Tim Mate"} <= set(by_name)
    assert "Fred Former" not in by_name
    assert by_name["Sam Shared"][4:] == ["sam@example.test", "555-0102"]
    assert by_name["Una Unshared"][4:] == ["", ""]
    assert by_name["Olive Other"][4:] == ["", ""]


async def test_a_teammate_cannot_export_the_full_roster_or_other_columns(client, roster, teammate, db):
    team, _ = roster
    assert (await call(client, "GET", export_path(team, "staff"), teammate)).status_code == 403
    assert (await call(client, "GET", export_path(team, "staff", "export/preview"), teammate)).status_code == 403
    for column in ("address", "stage", "units", "staff_note", "deployment"):
        response = await call(client, "GET", export_path(team, "directory", fields=f"name,{column}"), teammate)
        assert response.status_code == 422, column
    assert (await db.scalars(select(TeamHistory).where(TeamHistory.action == "roster.exported"))).all() == []


async def test_a_unit_manager_exports_only_their_unit(client, roster, other):
    team, parts = roster
    header, rows = parse(await call(client, "GET", export_path(
        team, "staff", fields="name,callsign,units,email,address"), other))
    assert header == ["Name", "Callsign", "Units", "Email", "Street address"]
    # North holds the manager and Sam. Una is in South, and Fred is in no unit.
    assert {row[0] for row in rows} == {"Olive Other", "Sam Shared"}
    sam = next(row for row in rows if row[0] == "Sam Shared")
    assert sam == ["Sam Shared", "N1SAM", "North", "sam@example.test", "1 Private Way"]
    preview = (await call(client, "GET", export_path(team, "staff", "export/preview"), other)).json()
    assert preview["rows"] == 2


async def test_a_manager_sees_the_whole_team_and_filters_only_narrow(client, roster, owner):
    team, parts = roster
    header, rows = parse(await call(client, "GET", export_path(team, "staff", fields="name,stage"), owner))
    assert {row[0] for row in rows} >= {"Olive Other", "Sam Shared", "Una Unshared", "Fred Former"}
    _, historical = parse(await call(client, "GET", export_path(
        team, "staff", fields="name,stage", stage="historical"), owner))
    assert historical == [["Fred Former", "Historical"]]
    _, south = parse(await call(client, "GET", export_path(
        team, "staff", fields="name,units", unit_id=parts["south"].id), owner))
    assert south == [["Una Unshared", "South"]]
    assert (await call(client, "GET", export_path(team, "staff", stage="invented"), owner)).status_code == 422


async def test_a_unit_filter_cannot_widen_a_unit_managers_rows(client, roster, other):
    team, parts = roster
    _, rows = parse(await call(client, "GET", export_path(
        team, "staff", fields="name,units", unit_id=parts["south"].id), other))
    assert rows == []


async def test_a_changed_team_id_is_not_found(client, db, roster, owner, other):
    team, _ = roster
    other_team = await create_team(db, owner, name="Another team")
    await db.commit()
    for user in (other,):
        for suffix in ("export.csv", "export/preview"):
            assert (await call(client, "GET", export_path(other_team, "staff", suffix), user)).status_code == 404
            assert (await call(client, "GET", export_path(other_team, "directory", suffix), user)).status_code == 404
    assert (await call(client, "GET", "/99999/roster/export.csv?kind=staff", owner)).status_code == 404
    assert (await call(client, "GET", f"/{team.id}/roster/export.csv?kind=bogus", owner)).status_code == 422


async def test_an_unknown_column_is_refused(client, roster, owner):
    team, _ = roster
    for suffix in ("export.csv", "export/preview"):
        assert (await call(client, "GET", export_path(team, "staff", suffix, fields="name,nonsense"), owner)).status_code == 422


async def test_the_staff_note_is_refused_and_never_exported(client, db, roster, owner):
    team, parts = roster
    parts["shared"].staff_note = "SECRET NOTE"
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == parts["shared"].id))
    profile.staff_note = "SECRET NOTE"
    await db.commit()
    refused = await call(client, "GET", export_path(team, "staff", fields="name,staff_note"), owner)
    assert refused.status_code == 422 and "SECRET NOTE" not in refused.text
    everything = (await call(client, "GET", export_path(team, "staff", "export/preview"), owner)).json()["available"]
    response = await call(client, "GET", export_path(team, "staff", fields=",".join(c["key"] for c in everything)), owner)
    assert response.status_code == 200 and "SECRET NOTE" not in response.text


async def test_a_support_admin_cannot_export(client, roster, admin, owner):
    team, _ = roster
    for kind in ("directory", "staff"):
        for suffix in ("export.csv", "export/preview"):
            response = await call(client, "GET", export_path(team, kind, suffix), admin)
            assert response.status_code == 403, (kind, suffix)
    assert (await call(client, "GET", f"/{team.id}/me/export.json", admin)).status_code == 403
    actions = (await call(client, "GET", f"/{team.id}/roster", admin)).json()["actions"]
    assert not actions["export_directory"] and not actions["export_staff_roster"]


async def test_actions_follow_the_export_rules(client, roster, owner, other, teammate):
    team, _ = roster
    seen = {}
    for name, user in (("owner", owner), ("unit manager", other), ("teammate", teammate)):
        actions = (await call(client, "GET", f"/{team.id}/roster", user)).json()["actions"]
        seen[name] = (actions["export_directory"], actions["export_staff_roster"])
    assert seen == {"owner": (True, True), "unit manager": (True, True), "teammate": (True, False)}


async def test_a_stranger_is_told_nothing(client, db, roster, owner):
    team, _ = roster
    stranger = User(email="stranger@test.com", callsign="KC1STR", role=UserRole.USER, is_active=True)
    db.add(stranger)
    await db.commit()
    assert (await client.get(f"/api/teams/{team.id}/roster/export.csv?kind=directory")).status_code in (401, 403, 404)
    assert (await call(client, "GET", export_path(team, "directory"), stranger)).status_code == 404


# ========== CSV SAFETY, FILE NAME AND HISTORY ==========

async def test_formula_cells_are_neutralized(client, db, roster, owner):
    team, _ = roster
    for name in ("=SUM(A1)", "+1", "-1", "@cmd", "\tX"):
        await add_member(db, team, first_name=name, last_name="Cell", callsign="N1X")
    await db.commit()
    _, rows = parse(await call(client, "GET", export_path(team, "staff", fields="first_name"), owner))
    cells = {row[0] for row in rows}
    assert {"'=SUM(A1)", "'+1", "'-1", "'@cmd", "'\tX"} <= cells
    assert not any(cell.startswith(("=", "+", "-", "@", "\t")) for cell in cells)


async def test_download_name_and_headers(client, roster, owner):
    team, _ = roster
    response = await call(client, "GET", export_path(team, "directory"), owner)
    disposition = response.headers["content-disposition"]
    day = datetime.now(timezone.utc).strftime("%Y-")
    assert disposition.startswith('attachment; filename="cumberland-county-ares-directory-' + day)
    assert disposition.endswith('.csv"')
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["cache-control"] == "no-store"


async def test_history_records_the_scope_and_never_a_value(client, db, roster, owner):
    team, parts = roster
    response = await call(client, "GET", export_path(
        team, "staff", fields="name,email,address", stage="active", unit_id=parts["north"].id), owner)
    assert response.status_code == 200
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "roster.exported"))).all()
    assert len(rows) == 1
    details = json.loads(rows[0].details)
    assert details == {"kind": "staff", "fields": ["name", "email", "address"], "rows": 2,
                       "stage": ["active"], "unit_id": [parts["north"].id]}
    text = rows[0].details + (rows[0].actor_label or "")
    for value in ("sam@example.test", "1 Private Way", "555-0102", "owner@test.com"):
        assert value not in text


async def test_a_preview_writes_nothing_and_returns_no_values(client, db, roster, owner):
    team, _ = roster
    before = len((await db.scalars(select(TeamHistory))).all())
    response = await call(client, "GET", export_path(team, "staff", "export/preview"), owner)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"columns", "rows", "available"} and isinstance(body["rows"], int)
    for value in ("sam@example.test", "1 Private Way", "Sam"):
        assert value not in response.text
    assert len((await db.scalars(select(TeamHistory))).all()) == before


# ========== OWN RECORD ==========

async def test_own_record_download_has_no_staff_note_and_no_history(client, db, roster, other):
    team, parts = roster
    manager = parts["manager"]
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == manager.id))
    profile.staff_note = "PRIVATE STAFF NOTE"
    db.add(TeamAppointment(membership_id=manager.id, title="EC", created_at=NOW))
    db.add(TeamChangeRequest(membership_id=manager.id, field="title", proposed='"AEC"', status="pending",
                             requested_at=NOW, requested_by_id=other.id))
    db.add(TeamApplication(team_id=team.id, user_id=other.id, status="declined", answers="{}",
                           decision_note="PRIVATE DECISION NOTE", created_at=NOW, updated_at=NOW))
    await db.commit()
    response = await call(client, "GET", f"/{team.id}/me/export.json", other)
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"] and ".json" in response.headers["content-disposition"]
    body = response.json()
    assert set(body) == {"membership", "profile", "appointments", "unit_assignments", "applications",
                         "change_requests"}
    assert body["membership"]["stage"] == "active"
    assert body["profile"]["email"] == "olive@example.test"
    assert [a["title"] for a in body["appointments"]] == ["EC"]
    assert len(body["unit_assignments"]) == 1 and len(body["change_requests"]) == 1
    assert "PRIVATE STAFF NOTE" not in response.text and "PRIVATE DECISION NOTE" not in response.text
    assert "staff_note" not in response.text and "decision_note" not in response.text
    history = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "member.self_exported"))).all()
    assert len(history) == 1 and history[0].membership_id == manager.id
    assert "olive@example.test" not in (history[0].details or "")


async def test_own_record_download_works_for_a_historical_member(client, db, roster, owner, other):
    team, parts = roster
    parts["manager"].stage = "historical"
    await db.commit()
    response = await call(client, "GET", f"/{team.id}/me/export.json", other)
    assert response.status_code == 200, response.text
    assert response.json()["membership"]["stage"] == "historical"


async def test_own_record_download_needs_a_membership(client, db, roster, teammate):
    team, _ = roster
    stranger = User(email="nobody@test.com", callsign="KC1NOB", role=UserRole.USER, is_active=True)
    db.add(stranger)
    await db.commit()
    assert (await call(client, "GET", f"/{team.id}/me/export.json", stranger)).status_code == 404
    assert (await call(client, "GET", "/99999/me/export.json", stranger)).status_code == 404
    # Someone else's id has no route: a member only ever reads their own record.
    assert (await client.get(f"/api/teams/{team.id}/me/export.json")).status_code in (401, 403, 404)


# ========== STALE EDITS: ONE 409 PER ENDPOINT THAT TAKES A VERSION ==========

async def stale(client, method, path, user, body=None):
    response = await call(client, method, path, user, {"version": 99, **(body or {})})
    assert response.status_code == 409, (method, path, response.status_code, response.text)
    assert response.json()["detail"] == STALE, (method, path)


async def test_stale_team_edits_return_409(client, db, owner, other):
    county = await create_team(db, owner, name="County")
    section = await create_team(db, other, name="Section", kind="section")
    unit = TeamUnit(team_id=county.id, name="Unit", created_at=NOW)
    db.add(unit)
    await db.flush()
    link = TeamSectionLink(team_id=county.id, section_team_id=section.id, status="pending", requested_at=NOW)
    db.add(link)
    await db.commit()
    await db.refresh(link)
    base = f"/{county.id}"
    await stale(client, "PATCH", base, owner, {"name": "New"})
    await stale(client, "POST", base + "/archive", owner)
    await stale(client, "POST", base + "/restore", owner)
    await stale(client, "PUT", base + "/settings/needs_attention_days", owner, {"value": 20})
    await stale(client, "PATCH", f"{base}/units/{unit.id}", owner, {"name": "Renamed"})
    await stale(client, "POST", f"{base}/units/{unit.id}/archive", owner)
    grant = await db.scalar(select(TeamGrant).where(TeamGrant.kind == "team_admin"))
    await stale(client, "DELETE", f"{base}/grants/{grant.id}", owner)
    await stale(client, "POST", f"/{section.id}/section-links/{link.id}/accept", other)
    await stale(client, "POST", f"/{section.id}/section-links/{link.id}/decline", other)
    await stale(client, "POST", f"/{section.id}/section-links/{link.id}/end", other)
    await stale(client, "POST", base + "/section-link/end", owner, {"link_id": link.id})
    # A link id the county never saw is not found, so a replacement link cannot be ended by mistake.
    missing = await call(client, "POST", base + "/section-link/end", owner, {"version": 1, "link_id": 9999})
    assert missing.status_code == 404
    # The saved settings row is created at version 1 on first change, then counts up.
    saved = await call(client, "PUT", base + "/settings/needs_attention_days", owner, {"version": 1, "value": 20})
    assert saved.status_code == 200 and saved.json()["version"] == 2
    row = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == county.id, TeamPolicySetting.key == "needs_attention_days"))
    await db.refresh(row)
    assert row.version == 2


async def test_stale_member_edits_return_409(client, db, roster, owner):
    team, parts = roster
    shared = parts["shared"]
    base = f"/{team.id}/members/{shared.id}"
    appointment = TeamAppointment(membership_id=shared.id, title="EC", created_at=NOW)
    db.add(appointment)
    await db.flush()
    assignment = await db.scalar(select(TeamUnitAssignment).where(TeamUnitAssignment.membership_id == shared.id))
    await db.commit()
    await stale(client, "PATCH", base + "/profile", owner, {"phone_cell": "1"})
    await stale(client, "PATCH", base + "/membership", owner, {"stage": "reserve"})
    await stale(client, "POST", base + "/unit-number", owner)
    await stale(client, "DELETE", base + "/unit-number", owner)
    await stale(client, "POST", base + "/appointments", owner, {"title": "AEC"})
    await stale(client, "POST", f"{base}/appointments/{appointment.id}/end", owner, {"ends_on": "2026-12-08"})
    await stale(client, "POST", base + "/units", owner, {"unit_id": parts["south"].id})
    await stale(client, "PATCH", f"{base}/units/{assignment.id}", owner, {"is_primary": True})
    await stale(client, "DELETE", f"{base}/units/{assignment.id}", owner)
    await stale(client, "PATCH", base + "/staff-note", owner, {"staff_note": "x"})
    await stale(client, "POST", base + "/confirm", owner)
    change = TeamChangeRequest(membership_id=shared.id, field="title", proposed='"AEC"', status="pending",
                               requested_at=NOW)
    db.add(change)
    await db.commit()
    await stale(client, "POST", f"{base}/change-requests/{change.id}/approve", owner)


async def test_stale_application_actions_return_409(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    path = f"/{team.id}/applications"
    answers = {
        "about": {"state": "answered", "values": {"first_name": "Pat", "interests": "Radio"}},
        "contact": {"state": "answered", "values": {"email": "pat@example.com"}},
    }
    draft = await call(client, "POST", path, other, {"answers": answers})
    assert draft.status_code == 201, draft.text
    await stale(client, "PATCH", path + "/mine", other, {"answers": answers})
    await stale(client, "POST", path + "/mine/submit", other, {"data_use_accepted": True})
    await stale(client, "POST", path + "/mine/withdraw", other)
    submitted = await call(client, "POST", path + "/mine/submit", other,
                           {"version": draft.json()["version"], "data_use_accepted": True})
    assert submitted.status_code == 200, submitted.text
    app_id = draft.json()["id"]
    await stale(client, "POST", f"{path}/{app_id}/approve", owner, {"next_step": "orientation", "stage": "trainee"})
    await stale(client, "POST", f"{path}/{app_id}/decline", owner, {"note": "no"})
    # The current version is accepted, and a second decision on the same version is not.
    version = submitted.json()["version"]
    declined = await call(client, "POST", f"{path}/{app_id}/decline", owner, {"version": version, "note": "no"})
    assert declined.status_code == 200
    again = await call(client, "POST", f"{path}/{app_id}/decline", owner, {"version": version, "note": "no"})
    assert again.status_code == 409 and again.json()["detail"] == STALE


async def test_coded_values_export_as_the_roster_words(client, db, roster, owner):
    team, parts = roster
    _, rows = parse(await call(client, "GET", export_path(team, "staff", fields="name,stage,deployment"), owner))
    stages = {row[1] for row in rows}
    assert stages <= {"Interested", "Trainee", "Active", "Reserve", "Historical", "External"}
    assert {row[2] for row in rows} <= {"Willing", "Unable", "Not willing", "Conditional", "Unknown", ""}
