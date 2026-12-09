"""HTTP coverage for team member access and reviewed changes."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models import TeamGrant, TeamMemberProfile, TeamMembership, TeamUnit, TeamUnitAssignment, User
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)


async def setup_team(db, owner, other):
    team = await create_team(db, owner, name="County")
    team.discoverable = True
    member = TeamMembership(team_id=team.id, user_id=other.id, stage="active", created_at=NOW)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, share_with_team=False))
    await db.commit()
    return team, member


async def request(client, method, path, user, data=None):
    kwargs = {"headers": auth_headers(user)}
    if data is not None:
        kwargs["json"] = data
    return await client.request(method, "/api/teams" + path, **kwargs)


async def test_directory_profile_consent_and_version(client, db, owner, other):
    team, member = await setup_team(db, owner, other)
    root = f"/{team.id}"
    created = await request(client, "POST", root + "/members", owner, {
        "first_name": "Pat", "stage": "historical",
    })
    assert created.status_code == 422
    created = await request(client, "POST", root + "/members", owner, {
        "first_name": "Pat", "email": "pat@example.com", "stage": "interested",
    })
    assert created.status_code == 201, created.text
    record_id = created.json()["id"]
    directory = await request(client, "GET", root + "/roster", other)
    assert directory.status_code == 200
    assert record_id not in [row["id"] for row in directory.json()["members"]]
    staff = (await request(client, "GET", root + "/roster", owner)).json()
    assert record_id in [row["id"] for row in staff["members"]]

    path = f"{root}/members/{member.id}/profile"
    denied = await request(client, "PATCH", path, other, {"version": 1, "stage": "historical", "phone_cell": "111"})
    assert denied.status_code == 403
    stale = await request(client, "PATCH", path, other, {"version": 2, "phone_cell": "111"})
    assert stale.status_code == 409
    changed = await request(client, "PATCH", path, other, {"version": 1, "phone_cell": "111"})
    assert changed.status_code == 200
    assert (await db.get(User, other.id)).email == other.email
    denied = await request(client, "PATCH", path, owner, {"version": 2, "share_with_team": True})
    assert denied.status_code == 400
    granted = await request(client, "PATCH", path, owner, {
        "version": 2, "share_with_team": True, "at_member_request": True,
    })
    assert granted.status_code == 200
    assert granted.json()["share_changed_reason"] == "member_request"
    without_account = await request(client, "PATCH", f"{root}/members/{record_id}/profile", owner, {
        "version": 1, "email_mode": "account",
    })
    assert without_account.status_code == 400


async def test_administrator_stage_numbers_and_requests(client, db, owner, other):
    team, member = await setup_team(db, owner, other)
    root = f"/{team.id}"
    owner_membership = await db.scalar(select(TeamMembership).where(
        TeamMembership.team_id == team.id, TeamMembership.user_id == owner.id))
    blocked = await request(client, "PATCH", f"{root}/members/{owner_membership.id}/membership", owner, {
        "version": 1, "stage": "historical", "historical_disposition": "left", "historical_on": "2026-12-08",
    })
    assert blocked.status_code == 409
    number = f"{root}/members/{member.id}/unit-number"
    assert (await request(client, "POST", number, owner, {"version": 1})).status_code == 400
    assert (await request(client, "PUT", root + "/settings/unit_number_start", owner, {"version": 1, "value": 403})).status_code == 200
    issued = await request(client, "POST", number, owner, {"version": 1})
    assert issued.status_code == 200 and issued.json()["unit_number"] == 403
    replaced = await request(client, "POST", number, owner, {"version": 2})
    assert replaced.json()["unit_number"] == 404
    reused = await request(client, "POST", number, owner, {"version": 3, "number": 403})
    assert reused.status_code == 409
    change = await request(client, "POST", f"{root}/members/{member.id}/change-requests", other, {
        "field": "title", "proposed": {"title": "AEC"},
    })
    assert change.status_code == 201
    approved = await request(client, "POST", f"{root}/members/{member.id}/change-requests/{change.json()['id']}/approve",
                             owner, {"version": 3})
    assert approved.status_code == 200, approved.text
    details = await request(client, "GET", f"{root}/members/{member.id}", other)
    assert details.json()["titles"] == ["AEC"]


async def test_scoped_manager_sees_all_and_changes_only_scope(client, db, owner, other):
    team, member = await setup_team(db, owner, other)
    unit = TeamUnit(team_id=team.id, name="District", created_at=NOW)
    db.add(unit)
    await db.flush()
    db.add(TeamGrant(membership_id=member.id, kind="roster_manager", unit_id=unit.id, granted_at=NOW))
    db.add(TeamUnitAssignment(membership_id=member.id, unit_id=unit.id, created_at=NOW))
    outsider = TeamMembership(team_id=team.id, stage="historical", historical_disposition="left", created_at=NOW)
    db.add(outsider)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=outsider.id, first_name="Former"))
    await db.commit()
    response = (await request(client, "GET", f"/{team.id}/roster", other)).json()
    roster = response["members"]
    row = next(item for item in roster if item["id"] == outsider.id)
    assert row["stage"] == "historical" and not row["actions"]["manage"]
    assert "historical_disposition" not in row
    # The page offers a scoped manager only their units, and knows who has an account.
    assert response["manages_whole_team"] is False and response["manageable_unit_ids"] == [unit.id]
    assert row["has_account"] is False and "version" in row
    assert next(item for item in roster if item["id"] == member.id)["has_account"] is True
    whole = (await request(client, "GET", f"/{team.id}/roster", owner)).json()
    assert whole["manages_whole_team"] is True and whole["manageable_unit_ids"] == []
    result = await request(client, "PATCH", f"/{team.id}/members/{outsider.id}/membership", other,
                           {"version": 1, "stage": "active"})
    assert result.status_code == 403


async def test_settings_ranges(client, db, owner, other):
    team, _ = await setup_team(db, owner, other)
    path = f"/{team.id}/settings/"
    invalid = {
        "needs_attention_days": [0, 366], "unit_number_start": [0, -1],
        "unit_level_names": [[], [""], ["x" * 61], ["x"] * 7],
        "doctrine_profile": ["x" * 61], "unit_number_label": ["x" * 61],
    }
    for key, values in invalid.items():
        for value in values:
            response = await request(client, "PUT", path + key, owner, {"value": value})
            assert response.status_code == 422, (key, value, response.text)


async def test_cross_team_ids_and_historical_request_cancellation(client, db, owner, other):
    team, member = await setup_team(db, owner, other)
    foreign = await create_team(db, owner, name="Foreign")
    foreign_member = TeamMembership(team_id=foreign.id, stage="active", created_at=NOW)
    db.add(foreign_member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=foreign_member.id))
    await db.commit()
    base = f"/{team.id}/members"
    assert (await request(client, "GET", f"{base}/{foreign_member.id}", owner)).status_code == 404
    for suffix, body, method in (
        ("units/9999", {"version": 1}, "DELETE"),
        ("appointments/9999/end", {"version": 1, "ends_on": "2026-12-08"}, "POST"),
        ("change-requests/9999/approve", {"version": 1}, "POST"),
    ):
        assert (await request(client, method, f"{base}/{member.id}/{suffix}", owner, body)).status_code == 404
    for field, proposed in (("title", "AEC"), ("unit_number", 100)):
        response = await request(client, "POST", f"{base}/{member.id}/change-requests", other,
                                 {"field": field, "proposed": proposed})
        assert response.status_code == 201
    historical = await request(client, "PATCH", f"{base}/{member.id}/membership", owner, {
        "version": 1, "stage": "historical", "historical_disposition": "left", "historical_on": "2026-12-08",
    })
    assert historical.status_code == 200, historical.text
    assert historical.json()["change_requests"] == []
    changes = (await request(client, "GET", f"/{team.id}/change-requests", owner)).json()
    assert changes == []


async def test_number_ledger_survives_member_removal_and_is_team_scoped(client, db, owner, other):
    team, member = await setup_team(db, owner, other)
    foreign = await create_team(db, owner, name="Foreign")
    await db.commit()
    path = f"/{team.id}/members/{member.id}/unit-number"
    assert (await request(client, "POST", path, owner, {"version": 1, "number": 403})).status_code == 200
    await db.delete(member)
    await db.commit()
    new = await request(client, "POST", f"/{team.id}/members", owner, {"first_name": "Pat"})
    new_id = new.json()["id"]
    refused = await request(client, "POST", f"/{team.id}/members/{new_id}/unit-number", owner,
                            {"version": 1, "number": 403})
    assert refused.status_code == 409
    foreign_member = await db.scalar(select(TeamMembership).where(TeamMembership.team_id == foreign.id))
    assigned = await request(client, "POST", f"/{foreign.id}/members/{foreign_member.id}/unit-number", owner,
                             {"version": 1, "number": 403})
    assert assigned.status_code == 200


async def test_last_administrator_change_request_and_private_requests(client, db, owner, other):
    team, _ = await setup_team(db, owner, other)
    member = await db.scalar(select(TeamMembership).where(
        TeamMembership.team_id == team.id, TeamMembership.user_id == owner.id))
    path = f"/{team.id}/members/{member.id}"
    created = await request(client, "POST", path + "/change-requests", owner, {
        "field": "stage", "proposed": {"stage": "historical", "historical_disposition": "left",
                                        "historical_on": "2026-12-08"},
    })
    assert created.status_code == 201
    denied = await request(client, "POST", path + f"/change-requests/{created.json()['id']}/approve",
                           owner, {"version": 1})
    assert denied.status_code == 409
    viewed = await request(client, "GET", path, other)
    assert viewed.status_code == 200 and "change_requests" not in viewed.json()


async def test_directory_contact_only_with_consent(client, db, owner, other):
    team, member = await setup_team(db, owner, other)
    path = f"/{team.id}/members/{member.id}/profile"
    assert (await request(client, "PATCH", path, other, {"version": 1, "phone_cell": "123"})).status_code == 200
    third = await request(client, "POST", f"/{team.id}/members", owner, {"first_name": "Trainee", "stage": "active"})
    assert third.status_code == 201
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id))
    assert profile.phone_cell == "123" and not profile.share_with_team
    # The owner reads as staff. The other member sees staff identity without contact consent.
    roster = (await request(client, "GET", f"/{team.id}/roster", other)).json()["members"]
    owner_member = await db.scalar(select(TeamMembership).where(
        TeamMembership.team_id == team.id, TeamMembership.user_id == owner.id))
    owner_row = next(row for row in roster if row["id"] == owner_member.id)
    assert "email" not in owner_row and "phone_cell" not in owner_row


async def test_related_ids_from_another_team_return_404(client, db, owner, other):
    from app.models import TeamAppointment, TeamChangeRequest

    team, member = await setup_team(db, owner, other)
    foreign = await create_team(db, owner, name="Foreign")
    foreign_member = await db.scalar(select(TeamMembership).where(TeamMembership.team_id == foreign.id))
    unit = TeamUnit(team_id=foreign.id, name="Foreign unit", created_at=NOW)
    db.add(unit)
    await db.flush()
    assignment = TeamUnitAssignment(membership_id=foreign_member.id, unit_id=unit.id, created_at=NOW)
    appointment = TeamAppointment(membership_id=foreign_member.id, title="EC", created_at=NOW)
    change = TeamChangeRequest(membership_id=foreign_member.id, field="title", proposed='"AEC"',
                               status="pending", requested_at=NOW)
    db.add_all([assignment, appointment, change])
    await db.commit()
    base = f"/{team.id}/members/{member.id}"
    requests = [
        ("DELETE", f"{base}/units/{assignment.id}", {"version": 1}),
        ("PATCH", f"{base}/units/{assignment.id}", {"version": 1, "is_primary": True}),
        ("POST", f"{base}/appointments/{appointment.id}/end", {"version": 1, "ends_on": "2026-12-08"}),
        ("POST", f"{base}/change-requests/{change.id}/approve", {"version": 1}),
    ]
    for method, path, body in requests:
        response = await request(client, method, path, owner, body)
        assert response.status_code == 404, (path, response.text)


async def test_section_leader_and_stranger_cannot_read_roster(client, db, owner, other, admin):
    from app.models import TeamSectionLink

    team = await create_team(db, owner, name="County")
    section = await create_team(db, other, name="Section", kind="section")
    team.discoverable = True
    db.add(TeamSectionLink(team_id=team.id, section_team_id=section.id, status="active", requested_at=NOW))
    # An ordinary account is a stranger to both teams.
    stranger = User(email="stranger@example.com", callsign="KC1STR", is_active=True)
    db.add(stranger)
    await db.commit()
    for viewer in (other, stranger):
        response = await request(client, "GET", f"/{team.id}/roster", viewer)
        assert response.status_code == 404


async def test_decline_request_does_not_need_a_membership_version(client, db, owner, other):
    team, member = await setup_team(db, owner, other)
    path = f"/{team.id}/members/{member.id}/change-requests"
    created = await request(client, "POST", path, other, {"field": "title", "proposed": "AEC"})
    result = await request(client, "POST", f"{path}/{created.json()['id']}/decline", owner)
    assert result.status_code == 200 and result.json()["status"] == "declined"


async def test_mark_primary_unit_keeps_one_primary(client, db, owner, other):
    team, member = await setup_team(db, owner, other)
    first = TeamUnit(team_id=team.id, name="North", created_at=NOW)
    second = TeamUnit(team_id=team.id, name="South", created_at=NOW)
    db.add_all([first, second])
    await db.flush()
    a = TeamUnitAssignment(membership_id=member.id, unit_id=first.id, is_primary=True, created_at=NOW)
    b = TeamUnitAssignment(membership_id=member.id, unit_id=second.id, created_at=NOW)
    db.add_all([a, b])
    await db.commit()
    result = await request(client, "PATCH", f"/{team.id}/members/{member.id}/units/{b.id}", owner,
                           {"version": member.version, "is_primary": True})
    assert result.status_code == 200
    await db.refresh(a)
    await db.refresh(b)
    assert b.is_primary and not a.is_primary
    # The member (no grant) cannot do it, and a stale version is refused.
    refused = await request(client, "PATCH", f"/{team.id}/members/{member.id}/units/{a.id}", other,
                            {"version": result.json()["version"], "is_primary": True})
    assert refused.status_code == 403
    stale = await request(client, "PATCH", f"/{team.id}/members/{member.id}/units/{a.id}", owner,
                          {"version": 1, "is_primary": True})
    assert stale.status_code == 409


async def test_create_record_checks_each_unit(client, db, owner, other):
    team, manager = await setup_team(db, owner, other)
    north, south = [TeamUnit(team_id=team.id, name=name, created_at=NOW) for name in ("North", "South")]
    db.add_all([north, south])
    await db.flush()
    db.add(TeamGrant(membership_id=manager.id, kind="roster_manager", unit_id=north.id, granted_at=NOW))
    await db.commit()
    path = f"/{team.id}/members"
    refused = await request(client, "POST", path, other, {"first_name": "Pat", "units": [north.id, south.id]})
    assert refused.status_code == 403 and refused.json()["detail"] == "You do not have permission for this member action."
    created = await request(client, "POST", path, other, {"first_name": "Pat", "units": [north.id]})
    assert created.status_code == 201


@pytest.mark.parametrize("viewer", ["reader", "support", "writer"])
async def test_empty_profile_update(client, db, owner, other, admin, viewer):
    from app.models import TeamHistory

    team, member = await setup_team(db, owner, other)
    if viewer == "reader":
        member = await db.scalar(select(TeamMembership).where(TeamMembership.user_id == owner.id))
    user = admin if viewer == "support" else other
    path = f"/{team.id}/members/{member.id}"
    before = (await request(client, "GET", path, user)).json()
    result = await request(client, "PATCH", path + "/profile", user, {"version": 1})
    if viewer == "writer":
        assert result.status_code == 200 and result.json() == before
    else:
        assert result.status_code == 403
    assert await db.scalar(select(TeamHistory.id).where(TeamHistory.action == "membership.profile_updated")) is None
    assert await db.scalar(select(TeamMemberProfile.version).where(TeamMemberProfile.membership_id == member.id)) == 1


@pytest.mark.parametrize("field,proposed", [
    ("stage", {"stage": "reserve", "joined_on": "2025-01-01"}),
    ("stage", {"stage": "active", "historical_on": None}),
    ("stage", {"stage": "historical", "historical_disposition": "left"}),
    ("stage", {"stage": "unknown"}),
    ("title", {"title": "EC", "appointed_by": "Staff"}),
    ("title", "  "),
    ("unit_number", {"number": 10, "title": "EC"}),
    ("unit_number", False),
])
async def test_change_proposal_validated_on_submission(client, db, owner, other, field, proposed):
    team, member = await setup_team(db, owner, other)
    path = f"/{team.id}/members/{member.id}/change-requests"
    result = await request(client, "POST", path, other, {"field": field, "proposed": proposed})
    assert result.status_code == 422


async def test_approval_revalidates_stored_proposal(client, db, owner, other):
    from app.models import TeamChangeRequest

    team, member = await setup_team(db, owner, other)
    change = TeamChangeRequest(membership_id=member.id, field="stage", requested_at=NOW,
                               proposed='{"stage":"reserve","joined_on":"2025-01-01"}', status="pending")
    db.add(change)
    await db.commit()
    result = await request(client, "POST", f"/{team.id}/members/{member.id}/change-requests/{change.id}/approve",
                           owner, {"version": 1})
    assert result.status_code == 422
    await db.refresh(member)
    assert member.stage == "active" and member.joined_on is None and member.version == 1


async def test_approved_stage_request_writes_what_the_reviewer_sees(client, db, owner, other):
    from datetime import date

    team, member = await setup_team(db, owner, other)
    path = f"/{team.id}/members/{member.id}/change-requests"
    created = await request(client, "POST", path, other, {"field": "stage", "proposed": {
        "stage": "historical", "historical_disposition": "transferred", "historical_on": "2026-11-30"}})
    assert created.status_code == 201, created.text
    # Stored and shown in one shape; these are the only values approval writes.
    assert created.json()["proposed"] == {"stage": "historical", "historical_disposition": "transferred",
                                          "historical_on": "2026-11-30"}
    approved = await request(client, "POST", f"{path}/{created.json()['id']}/approve", owner, {"version": 1})
    assert approved.status_code == 200, approved.text
    await db.refresh(member)
    assert (member.stage, member.historical_disposition, member.historical_on, member.joined_on) == (
        "historical", "transferred", date(2026, 11, 30), None)
