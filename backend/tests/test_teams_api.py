"""Teams HTTP permissions, lifecycle, and disclosure."""
import json
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models import (
    AuditEvent, TeamAppointment, TeamGrant, TeamHistory, TeamMemberProfile, TeamMembership,
    TeamPolicySetting, TeamSectionLink, TeamUnit, TeamUnitAssignment, User,
)
from app.teams.policy import REGISTER, TRAINING_KEYS
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)


async def _membership(db, team, user=None, stage="active", **profile_values):
    membership = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, created_at=NOW)
    db.add(membership)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=membership.id, **profile_values))
    return membership


async def _request(client, method, path, user, body=None):
    kwargs = {"headers": auth_headers(user)} if user is not None else {}
    if body is not None:
        kwargs["json"] = body
    return await client.request(method, "/api/teams" + path, **kwargs)


@pytest_asyncio.fixture()
async def teams(db, owner):
    county = await create_team(db, owner, name="County", country="US", programs=["ares"])
    section = await create_team(db, owner, name="Section", kind="section")
    db.add(TeamUnit(team_id=county.id, name="County unit", created_at=NOW))
    db.add(TeamSectionLink(team_id=county.id, section_team_id=section.id, status="pending", requested_at=NOW))
    await db.commit()
    return county, section


def _writes(county, section):
    return [
        ("PATCH", f"/{county.id}", {"version": 1, "name": "County renamed"}),
        ("POST", f"/{county.id}/archive", {"version": 1}),
        ("POST", f"/{county.id}/restore", {"version": 1}),
        ("PUT", f"/{county.id}/settings/tag_board.tablet_search", {"version": 1, "value": False}),
        ("POST", f"/{county.id}/units", {"name": "Unit"}),
        ("PATCH", f"/{county.id}/units/1", {"version": 1, "name": "Unit renamed"}),
        ("POST", f"/{county.id}/units/1/archive", {"version": 1}),
        ("POST", f"/{county.id}/grants", {"membership_id": 1, "kind": "team_admin"}),
        ("DELETE", f"/{county.id}/grants/1", {"version": 1}),
        ("POST", f"/{county.id}/section-link", {"section_team_id": section.id}),
        ("POST", f"/{county.id}/section-link/end", {"version": 1, "link_id": 1}),
        *(("POST", f"/{section.id}/section-links/1/{action}", {"version": 1}) for action in ("accept", "decline", "end")),
    ]


def _reads(county, section):
    return [
        ("GET", f"/{county.id}{suffix}", None)
        for suffix in ("", "/settings", "/units", "/grants", "/section-share")
    ] + [("GET", f"/{section.id}/section-links", None)]


@pytest.mark.parametrize("viewer", ["guest", "stranger", "other_team"])
async def test_hidden_team_endpoints_return_404(client, db, teams, other, viewer):
    county, section = teams
    user = None if viewer == "guest" else other
    if viewer == "other_team":
        await create_team(db, other, name="Another team")
        await db.commit()
    for method, path, body in _reads(county, section) + _writes(county, section):
        response = await _request(client, method, path, user, body)
        assert response.status_code == 404, (method, path, response.text)


@pytest.mark.parametrize("viewer", ["member", "revoked", "historical", "roster_manager", "title", "support"])
async def test_team_writes_require_a_live_grant(client, db, teams, other, admin, viewer):
    county, section = teams
    user = admin if viewer == "support" else other
    if viewer != "support":
        for team in teams:
            # A historical member may still read a discoverable page.
            team.discoverable = True
            membership = await _membership(db, team, user, "historical" if viewer == "historical" else "active")
            if viewer in {"revoked", "historical", "roster_manager"}:
                db.add(TeamGrant(
                    membership_id=membership.id, kind="roster_manager" if viewer == "roster_manager" else "team_admin",
                    granted_at=NOW, revoked_at=NOW if viewer == "revoked" else None,
                ))
            elif viewer == "title":
                db.add(TeamAppointment(membership_id=membership.id, title="EC", created_at=NOW))
        await db.commit()

    for method, path, body in _writes(county, section):
        response = await _request(client, method, path, user, body)
        assert response.status_code == 403, (method, path, response.text)

    if viewer == "support":
        for method, path, body in _reads(county, section):
            response = await _request(client, method, path, user, body)
            assert response.status_code == 200, (path, response.text)
        listing = await _request(client, "GET", "", user)
        assert listing.json() == {"my_teams": [], "other_teams": []}
        events = (await db.scalars(select(AuditEvent))).all()
        assert [event.action for event in events] == ["team.support_read"] * 6
        assert {json.loads(event.details)["what"] for event in events} == {
            "team page", "settings", "units", "grants", "section share", "section links",
        }


@pytest.mark.usefixtures("owner_may_create")
async def test_discovery_create_edit_and_archive(client, db, owner, other):
    assert (await _request(client, "POST", "", None, {"name": "County"})).status_code == 401
    for invalid in ({"name": " "}, {"name": "a" * 201}, {"country": "us"}, {"programs": ["invented"]}):
        assert (await _request(client, "POST", "", owner, {"name": "County", **invalid})).status_code == 422

    response = await _request(client, "POST", "", owner, {
        "name": " County ", "description": "County team", "country": "CA", "programs": ["acs", "acs"],
    })
    assert response.status_code == 201, response.text
    team = response.json()
    team_id = team["id"]
    path = f"/{team_id}"
    assert team["name"] == "County" and team["programs"] == ["acs"]
    assert team["stats"] == {"member_count": 1, "hours_this_month": None, "hours_this_year": None}
    assert not team["discoverable"] and team["actions"]["manage_grants"]
    section = await _request(client, "POST", "", owner, {"name": "Section", "kind": "section"})
    assert section.status_code == 201 and section.json()["actions"]["answer_section_link"]

    listing = (await _request(client, "GET", "", owner)).json()
    assert [row["stage"] for row in listing["my_teams"]] == ["active", "active"]
    assert listing["other_teams"] == []

    # Teammate counts omit historical records and count a trainee once.
    existing = await db.get(TeamMembership, 1)
    db.add(TeamMembership(team_id=existing.team_id, stage="trainee", created_at=NOW))
    db.add(TeamMembership(team_id=existing.team_id, stage="historical", created_at=NOW))
    await db.commit()

    edited = await _request(client, "PATCH", path, owner, {"version": team["version"], "discoverable": True, "country": None, "callsign": "ws1ec"})
    assert edited.status_code == 200 and edited.json()["version"] == team["version"] + 1
    stale = await _request(client, "PATCH", path, owner, {"version": team["version"], "name": "Stale"})
    assert stale.status_code == 409
    assert stale.json()["detail"] == "Someone else changed this. Reload to see their change."
    for viewer in (None, other):
        public = (await _request(client, "GET", path, viewer)).json()
        assert set(public) == {"id", "name", "callsign", "kind", "description", "region", "country", "programs",
                               "discoverable", "archived", "actions"}
        assert public["callsign"] == "WS1EC"  # on a public team's page and in the list
        assert public["country"] is None and public["actions"]["apply"] == (viewer is not None)
        assert not public["actions"]["see_members_view"]
        listing = (await _request(client, "GET", "", viewer)).json()
        assert listing["my_teams"] == []
        assert [row["id"] for row in listing["other_teams"]] == [team_id]
        assert listing["other_teams"][0]["member_count"] == 2
        assert listing["other_teams"][0]["callsign"] == "WS1EC"

    version = edited.json()["version"]
    archived = await _request(client, "POST", path + "/archive", owner, {"version": version})
    assert archived.status_code == 200 and archived.json()["archived"]
    assert (await _request(client, "GET", path, other)).status_code == 404
    assert (await _request(client, "GET", "", other)).json()["other_teams"] == []
    restored = await _request(client, "POST", path + "/restore", owner, {"version": archived.json()["version"]})
    assert restored.status_code == 200 and not restored.json()["archived"]
    assert (await _request(client, "GET", path, other)).status_code == 200

    history = (await db.scalars(select(TeamHistory).where(TeamHistory.team_id == team_id).order_by(TeamHistory.id))).all()
    assert [row.action for row in history] == ["team.created", "team.updated", "team.archived", "team.restored"]
    assert json.loads(history[1].details) == {"changes": {"discoverable": [False, True], "country": ["CA", None], "callsign": [None, "WS1EC"]}}
    events = (await db.scalars(select(AuditEvent).where(AuditEvent.target_id == team_id).order_by(AuditEvent.id))).all()
    assert [row.action for row in events] == ["team.created", "team.archived", "team.restored"]


async def test_list_membership_stages_and_visibility(client, db, owner, other):
    historical = await create_team(db, owner, name="Historical")
    external = await create_team(db, owner, name="External")
    hidden = await create_team(db, owner, name="Hidden")
    archived = await create_team(db, owner, name="Archived")
    for team in (historical, external, archived):
        team.discoverable = True
    archived.archived_at = NOW
    for team, stage in ((historical, "historical"), (external, "external"),
                        (hidden, "interested"), (archived, "reserve")):
        await _membership(db, team, other, stage)
    await db.commit()

    listing = (await _request(client, "GET", "", other)).json()
    assert [(row["name"], row["stage"]) for row in listing["my_teams"]] == [
        ("Archived", "reserve"), ("Historical", "historical"),
    ]
    assert [row["name"] for row in listing["other_teams"]] == ["External"]
    assert listing["other_teams"][0]["actions"]["apply"]


async def test_settings_show_saved_defaults_and_validate_json_types(client, db, teams, owner):
    county, _ = teams
    path = f"/{county.id}/settings"
    row = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == county.id, TeamPolicySetting.key == "needs_attention_days",
    ))
    row.default_value = "14"
    await db.commit()
    response = await _request(client, "GET", path, owner)
    settings = {row["key"]: row for row in response.json()}
    assert settings.keys() == REGISTER.keys()
    assert settings["needs_attention_days"]["default"] == 14
    assert settings["needs_attention_days"]["value"] == 30
    # The training choice is made on Manage > Training, which also replaces the course list.
    assert all(row["may_change"] is (key not in TRAINING_KEYS) for key, row in settings.items())
    assert (await _request(client, "PUT", f"{path}/training.start", owner,
                           {"version": 1, "value": "blank"})).status_code == 409
    invalid = {"tag_board.tablet_search": 1, "needs_attention_days": True, "unit_number_start": True,
               "unit_number_label": None, "unit_level_names": ["Area", 9]}
    for key, value in invalid.items():
        assert (await _request(client, "PUT", f"{path}/{key}", owner, {"version": 1, "value": value})).status_code == 422
    assert (await _request(client, "PUT", f"{path}/unknown", owner, {"version": 1, "value": True})).status_code == 404
    for version, value in ((1, 120), (2, None)):
        saved = await _request(client, "PUT", f"{path}/unit_number_start", owner, {"version": version, "value": value})
        assert saved.status_code == 200 and saved.json()["value"] == value and saved.json()["version"] == version + 1
    history = (await db.scalars(select(TeamHistory).where(
        TeamHistory.action == "team.setting_changed",
    ).order_by(TeamHistory.id))).all()
    assert [json.loads(row.details) for row in history] == [
        {"changes": {"unit_number_start": [None, 120]}}, {"changes": {"unit_number_start": [120, None]}},
    ]


async def test_units_validate_scope_depth_cycles_and_assignments(client, db, teams, owner):
    county, section = teams
    path = f"/{county.id}/units"
    # This test walks three levels; a new team of kind "team" starts with one (test_team_defaults.py).
    for team_id in (county.id, section.id):
        row = await db.scalar(select(TeamPolicySetting).where(
            TeamPolicySetting.team_id == team_id, TeamPolicySetting.key == "unit_level_names"))
        row.value = json.dumps(["Section", "District or county", "Local group"])
    await db.commit()

    async def new_unit(name, parent_id=None, team_path=path):
        response = await _request(client, "POST", team_path, owner, {"name": name, "parent_id": parent_id})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    foreign = await new_unit("Foreign", team_path=f"/{section.id}/units")
    roof = await new_unit("Roof")
    root = await new_unit("Root")
    child = await new_unit("Child", root)
    grandchild = await new_unit("Grandchild", child)

    for method, suffix, body in [
        ("POST", "", {"name": "Wrong parent", "parent_id": foreign}),
        ("PATCH", f"/{foreign}", {"version": 1, "name": "Wrong unit"}),
        ("POST", f"/{foreign}/archive", {"version": 1}),
    ]:
        assert (await _request(client, method, path + suffix, owner, body)).status_code == 404

    for target in (root, child, roof):
        # Self and descendant moves make a cycle. Moving under roof exceeds the depth.
        assert (await _request(client, "PATCH", f"{path}/{root}", owner, {"version": 1, "parent_id": target})).status_code == 400
    response = await _request(client, "PATCH", f"{path}/{child}", owner, {"version": 1, "parent_id": None})
    assert response.status_code == 200 and response.json()["version"] == 2
    listing = (await _request(client, "GET", path, owner)).json()
    assert {row["id"]: row["level"] for row in listing}[grandchild] == 1
    # Moving a branch also changes its descendants, so their saved copies are stale.
    assert {row["id"]: row["version"] for row in listing}[grandchild] == 2
    assert (await _request(client, "POST", f"{path}/{child}/archive", owner, {"version": 2})).status_code == 409

    assignment = TeamUnitAssignment(membership_id=1, unit_id=grandchild, created_at=NOW)
    db.add(assignment)
    await db.commit()
    grandchild_version = {row["id"]: row["version"] for row in (await _request(client, "GET", path, owner)).json()}[grandchild]
    assert (await _request(client, "POST", f"{path}/{grandchild}/archive", owner, {"version": grandchild_version})).status_code == 409
    assignment.ends_on = (NOW - timedelta(days=1)).date()
    await db.commit()
    assert (await _request(client, "POST", f"{path}/{grandchild}/archive", owner, {"version": grandchild_version})).status_code == 200
    assert (await _request(client, "POST", path, owner, {"name": "New", "parent_id": grandchild})).status_code == 400


async def test_grants_scope_last_administrator_and_history(client, db, teams, owner, other):
    county, section = teams
    path = f"/{county.id}/grants"
    historical = await _membership(db, county, stage="historical")
    teammate = await _membership(db, county, other, first_name="Old name", callsign="OLD")
    # A grant goes only on a record with an account (test_grant_requires_linked_account).
    pat = User(email="pat@test.com", callsign="N1PAT", name="Pat Lee", is_active=True)
    db.add(pat)
    await db.flush()
    record = await _membership(db, county, pat)
    foreign_unit = TeamUnit(team_id=section.id, name="Foreign", created_at=NOW)
    db.add(foreign_unit)
    await db.commit()

    assert (await _request(client, "DELETE", f"{path}/2", owner, {"version": 1})).status_code == 404
    assert (await _request(client, "POST", path, owner, {"membership_id": 2, "kind": "team_admin"})).status_code == 404
    assert (await _request(client, "POST", path, owner, {
        "membership_id": teammate.id, "kind": "roster_manager", "unit_id": foreign_unit.id,
    })).status_code == 404
    for payload in ({"membership_id": historical.id, "kind": "team_admin"},
                    {"membership_id": teammate.id, "kind": "team_admin", "unit_id": 1}):
        assert (await _request(client, "POST", path, owner, payload)).status_code == 400

    # A live grant on a historical record cannot help satisfy the last-admin rule.
    db.add(TeamGrant(membership_id=historical.id, kind="team_admin", granted_at=NOW))
    await db.commit()
    denied = await _request(client, "DELETE", f"{path}/1", owner, {"version": 1})
    assert denied.status_code == 409 and denied.json()["detail"] == "A team needs at least one administrator."

    for membership, kind, callsign in [(teammate, "team_admin", other.callsign), (record, "roster_manager", "N1PAT")]:
        added = await _request(client, "POST", path, owner, {"membership_id": membership.id, "kind": kind})
        assert added.status_code == 201, added.text
        assert added.json()["callsign"] == callsign and added.json()["granted_by_id"] == owner.id
    assert (await _request(client, "DELETE", f"{path}/1", other, {"version": 1})).status_code == 204
    revoked = await db.get(TeamGrant, 1)
    assert revoked.revoked_at is not None and revoked.revoked_by_id == other.id

    grants = (await _request(client, "GET", path, other)).json()
    assert 1 not in {grant["id"] for grant in grants}
    by_member = {grant["membership_id"]: grant for grant in grants}
    assert by_member[record.id]["name"] == "Pat Lee"
    assert by_member[teammate.id]["name"] == other.name
    events = (await db.scalars(select(AuditEvent).order_by(AuditEvent.id))).all()
    assert [event.action for event in events] == ["team.grant_given", "team.grant_given", "team.grant_revoked"]
    history = (await db.scalars(select(TeamHistory).where(TeamHistory.team_id == county.id)
                                .order_by(TeamHistory.id))).all()
    assert [row.action for row in history[1:]] == [event.action for event in events]


async def test_section_link_targets_scope_and_transitions(client, db, owner, other):
    county = await create_team(db, owner, name="County")
    section = await create_team(db, other, name="Section", kind="section")
    second_section = await create_team(db, other, name="Other section", kind="section")
    ordinary = await create_team(db, owner, name="Ordinary")
    ordinary.discoverable = True
    await db.commit()
    request_path = f"/{county.id}/section-link"

    failures = []
    for target_id in (county.id, section.id, ordinary.id, 9999):
        response = await _request(client, "POST", request_path, owner, {"section_team_id": target_id})
        assert response.status_code == 404
        failures.append(response.json())
    assert failures == [{"detail": "Section team not found."}] * 4

    # A teammate may select a hidden section, and admin mode alone cannot do that.
    await _membership(db, section, owner)
    await db.commit()
    requested = await _request(client, "POST", request_path, owner, {"section_team_id": section.id})
    assert requested.status_code == 201 and requested.json()["status"] == "pending"
    assert (await _request(client, "POST", request_path, owner, {"section_team_id": section.id})).status_code == 409
    link_id = requested.json()["id"]
    link_path = f"/{section.id}/section-links/{link_id}"
    for action in ("accept", "decline", "end"):
        assert (await _request(client, "POST", f"/{second_section.id}/section-links/{link_id}/{action}",
                               other, {"version": 1})).status_code == 404
    links = (await _request(client, "GET", f"/{section.id}/section-links", other)).json()
    # A pending request names a hidden county the section can't open yet.
    assert links == [requested.json()] and links[0]["may_open"] is False
    accepted = await _request(client, "POST", link_path + "/accept", other, {"version": 1})
    assert accepted.status_code == 200 and accepted.json()["accepted_at"] is not None
    # Once active, the section's administrator is the county's section leadership.
    links = (await _request(client, "GET", f"/{section.id}/section-links", other)).json()
    assert links[0]["may_open"] is True
    assert (await _request(client, "POST", link_path + "/decline", other, {"version": 2})).status_code == 409
    assert (await _request(client, "GET", f"/{county.id}", owner)).json()["section"] == {
        "id": section.id, "name": section.name,
    }
    assert (await _request(client, "POST", request_path + "/end", owner, {"version": 2, "link_id": link_id})).json()["status"] == "ended"

    # Once both teams are public, a visitor can see the active section on the county page.
    section.discoverable = True
    county.discoverable = True
    await db.commit()
    for action, expected in (("decline", "declined"), ("end", "ended")):
        result = await _request(client, "POST", request_path, owner, {"section_team_id": section.id})
        assert result.status_code == 201
        path = f"/{section.id}/section-links/{result.json()['id']}"
        if action == "end":
            assert (await _request(client, "POST", path + "/accept", other, {"version": 1})).status_code == 200
            assert (await _request(client, "GET", f"/{county.id}", None)).json()["section"]["id"] == section.id
        answer = await _request(client, "POST", f"{path}/{action}", other,
                                {"version": 2 if action == "end" else 1})
        assert answer.status_code == 200 and answer.json()["status"] == expected
        assert answer.json()["ended_at"] is not None
    links = (await _request(client, "GET", f"/{section.id}/section-links", other)).json()
    assert links == []
    events = (await db.scalars(select(AuditEvent).order_by(AuditEvent.id))).all()
    assert len(events) == 8
    histories = (await db.scalars(select(TeamHistory).where(TeamHistory.action.in_(
        ("team.section_linked", "team.section_unlinked"),
    )).order_by(TeamHistory.id))).all()
    for index, event in enumerate(events):
        pair = histories[2 * index:2 * index + 2]
        assert {row.team_id for row in pair} == {county.id, section.id}
        assert all(row.action == event.action and json.loads(row.details) == json.loads(event.details) for row in pair)


async def test_section_share_respects_settings_and_consent_for_every_viewer(client, db, owner, other, admin):
    county = await create_team(db, owner, name="County")
    section = await create_team(db, other, name="Section", kind="section")
    db.add(TeamSectionLink(team_id=county.id, section_team_id=section.id, status="active", requested_at=NOW))
    consented = await _membership(
        db, county, first_name="Pat", last_name="Lee", callsign="N1PAT", email="pat@test.com",
        phone_cell="555-0100", address="private", share_with_section=True, email_mode="own",
    )
    withheld = await _membership(
        db, county, first_name="Taylor", email="withheld@test.com", share_with_team=True,
    )
    historical = await _membership(db, county, first_name="Former member", stage="historical", share_with_section=True)
    db.add_all([
        TeamAppointment(membership_id=consented.id, title="EC", created_at=NOW),
        TeamAppointment(membership_id=withheld.id, title="Former AEC", created_at=NOW,
                        ends_on=(NOW - timedelta(days=2)).date()),
        TeamAppointment(membership_id=historical.id, title="EC", created_at=NOW),
    ])
    county.discoverable = True
    await db.commit()
    assert "section" not in (await _request(client, "GET", f"/{county.id}", None)).json()

    path = f"/{county.id}/section-share"
    for user in (owner, other, admin):
        response = await _request(client, "GET", path, user)
        assert response.status_code == 200
        share = response.json()
        assert [row["name"] for row in share["leadership"]] == ["Pat Lee"]
        rows = {row["name"]: row for row in share["member_list"]}
        assert set(rows) == {owner.name, "Pat Lee", "Taylor"}
        assert rows["Pat Lee"]["contact"]["email"] == "pat@test.com"
        assert rows["Pat Lee"]["titles"] == ["EC"]
        assert rows["Taylor"]["titles"] == []
        assert set(rows["Taylor"]) == {"name", "callsign", "titles"}
        assert '"address"' not in response.text and "withheld@test.com" not in response.text
        assert share["meeting_attendance"] == []
        assert all(share[key] is None for key in ("monthly_report", "net_participation", "deputy_named"))
        # Capabilities are totals for the whole team, never a person.
        assert set(share["exercises"]) == {"name", "status", "finished", "planned", "took_part", "messages_passed", "exercises"}
        assert (share["exercises"]["status"], share["exercises"]["exercises"]) == ("shared", [])
        capabilities = share["capabilities"]
        assert set(capabilities) == {"active_members", "headings", "counts"}
        assert capabilities["active_members"] == 3
        assert len(capabilities["counts"]) == len(capabilities["headings"])
        assert all(row == {"reported": 0, "tested": 0, "needs_confirmation": 0, "not_stated": 3}
                   for row in capabilities["counts"])

    settings = f"/{county.id}/settings/section_share."
    for key in ("member_list", "deputy_named", "monthly_report", "meeting_attendance", "capabilities", "exercises", "net_participation"):
        assert (await _request(client, "PUT", settings + key, owner, {"version": 1, "value": False})).status_code == 200
    assert set((await _request(client, "GET", path, other)).json()) == {"leadership"}
    assert (await _request(client, "PUT", settings + "leadership", owner, {"version": 1, "value": False})).status_code == 200
    assert (await _request(client, "GET", path, other)).json() == {}


async def test_team_detail_shows_its_own_pending_link_only_to_link_managers(client, db, owner, other):
    county = await create_team(db, owner, name="County")
    section = await create_team(db, other, name="Section", kind="section")
    county.discoverable = True
    section.discoverable = True
    await db.commit()
    assert "section_link" not in (await _request(client, "GET", f"/{county.id}", owner)).json()
    requested = await _request(client, "POST", f"/{county.id}/section-link", owner, {"section_team_id": section.id})
    assert requested.status_code == 201
    # The team administrator sees the pending request after a reload.
    detail = (await _request(client, "GET", f"/{county.id}", owner)).json()
    assert detail["section_link"]["status"] == "pending" and detail["section_link"]["name"] == "Section"
    assert "section" not in detail
    # A visitor and the section's own administrator do not get the county's link state.
    assert "section_link" not in (await _request(client, "GET", f"/{county.id}", None)).json()
    assert "section_link" not in (await _request(client, "GET", f"/{county.id}", other)).json()
    link = detail["section_link"]
    await _request(client, "POST", f"/{county.id}/section-link/end", owner, {"version": link["version"], "link_id": link["id"]})
    assert "section_link" not in (await _request(client, "GET", f"/{county.id}", owner)).json()


async def test_grant_requires_linked_account(client, db, teams, owner):
    county, _ = teams
    record = await _membership(db, county)
    await db.commit()
    response = await _request(client, "POST", f"/{county.id}/grants", owner,
                              {"membership_id": record.id, "kind": "team_admin"})
    assert response.status_code == 400
    assert response.json()["detail"] == "Link an account to this record before giving it a permission."


@pytest.mark.parametrize("linked", [True, False], ids=["inactive", "unlinked"])
async def test_last_admin_needs_usable_replacement(client, db, teams, owner, other, linked):
    county, _ = teams
    member = await _membership(db, county, other if linked else None)
    other.is_active = False
    db.add(TeamGrant(membership_id=member.id, kind="team_admin", granted_at=NOW))
    await db.commit()
    current = await db.scalar(select(TeamGrant).join(TeamMembership).where(
        TeamMembership.team_id == county.id, TeamMembership.user_id == owner.id))
    result = await _request(client, "DELETE", f"/{county.id}/grants/{current.id}", owner, {"version": current.version})
    assert result.status_code == 409 and result.json()["detail"] == "A team needs at least one administrator."


async def test_visitors_see_no_drafts_and_cancelled_nets_only_until_their_date(client, db, owner, other):
    from datetime import datetime, timedelta, timezone
    from app.models import Net, NetStatus, TeamMembership
    from app.teams.service import create_team
    team = await create_team(db, owner, name="Listed")
    team.discoverable = True
    now = datetime.now(timezone.utc)
    for name, status, start in (("Draft", NetStatus.DRAFT, now + timedelta(days=2)), ("Undated", NetStatus.CANCELLED, None),
                                ("Coming", NetStatus.SCHEDULED, now + timedelta(days=2)),
                                ("Called off", NetStatus.CANCELLED, now + timedelta(days=2)),
                                ("Long past", NetStatus.CANCELLED, now - timedelta(days=2)),
                                ("Ran", NetStatus.CLOSED, now - timedelta(days=3))):
        db.add(Net(name=name, owner_id=owner.id, status=status, team_id=team.id, scheduled_start_time=start))
    await db.commit()

    async def names(user):
        response = await client.get(f"/api/teams/{team.id}/linked", headers=auth_headers(user) if user else {})
        assert response.status_code == 200, response.text
        return {net["name"] for net in response.json()["nets"]}
    everything = {"Draft", "Undated", "Coming", "Called off", "Long past", "Ran"}
    assert await names(None) == await names(other) == {"Coming", "Called off", "Ran"}
    assert await names(owner) == everything
    db.add(TeamMembership(team_id=team.id, user_id=other.id, stage="active", created_at=now, stage_changed_at=now))
    await db.commit()
    assert await names(other) == everything
