"""Defaults for a new team and the administrator's Getting started checklist."""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import (
    Team, TeamGrant, TeamLibraryItem, TeamMemberInvite, TeamMembership, TeamPolicySetting, TeamSectionLink,
)
from app.teams import access as A
from app.teams.constants import COUNTRY_CODES, GRANT_ROSTER_MANAGER
from app.teams.policy import default_unit_levels
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.filterwarnings("ignore::pytest.PytestWarning")
pytestmark = [pytest.mark.asyncio]
NOW = datetime.now(timezone.utc)


async def _levels(db, team):
    row = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == "unit_level_names"))
    return json.loads(row.value), json.loads(row.default_value)


# ========== UNIT LEVEL DEFAULTS ==========

async def test_new_team_levels_follow_its_kind(db, owner):
    county = await create_team(db, owner, name="County")
    section = await create_team(db, owner, name="Section", kind="section")
    assert await _levels(db, county) == (["Group"],) * 2
    assert await _levels(db, section) == (["District", "County"],) * 2
    assert default_unit_levels("unknown") == default_unit_levels("team")


async def test_settings_endpoint_reports_the_teams_own_default(client, db, owner):
    section = await create_team(db, owner, name="Section", kind="section")
    await db.commit()
    rows = (await client.get(f"/api/teams/{section.id}/settings", headers=auth_headers(owner))).json()
    levels = next(r for r in rows if r["key"] == "unit_level_names")
    assert levels["value"] == levels["default"] == ["District", "County"]


# ========== TEAM TIME ZONE ==========

async def _zone(db, team):
    row = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == "timezone"))
    return json.loads(row.value), json.loads(row.default_value)


@pytest.mark.usefixtures("owner_may_create")
async def test_new_team_takes_the_creators_time_zone(client, db, owner):
    r = await client.post("/api/teams", headers=auth_headers(owner), json={"name": "T", "timezone": "America/New_York"})
    assert r.status_code in (200, 201), r.text
    team = await db.get(Team, r.json()["id"])
    assert await _zone(db, team) == ("America/New_York",) * 2
    # An unknown name falls back to the creator's profile zone, then UTC.
    owner.timezone = "America/Chicago"
    assert await _zone(db, await create_team(db, owner, name="P", timezone="Mars/Base")) == ("America/Chicago",) * 2
    owner.timezone = None
    assert await _zone(db, await create_team(db, owner, name="U")) == ("UTC",) * 2


async def test_time_zone_setting_takes_only_a_known_zone(client, db, owner):
    team = await create_team(db, owner, name="T", timezone="America/New_York")
    await db.commit()
    url = f"/api/teams/{team.id}/settings/timezone"
    bad = await client.put(url, headers=auth_headers(owner), json={"version": 1, "value": "Eastern"})
    assert bad.status_code == 422, bad.text
    ok = await client.put(url, headers=auth_headers(owner), json={"version": 1, "value": "America/Denver"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["value"] == "America/Denver"


async def test_existing_team_keeps_its_stored_levels(db, owner):
    from app.teams.policy import settings_dict
    team = await create_team(db, owner, name="Old")
    row = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == "unit_level_names"))
    row.value = row.default_value = json.dumps(["Section", "District or county", "Local group"])
    await db.commit()
    rows = (await db.scalars(select(TeamPolicySetting).where(TeamPolicySetting.team_id == team.id))).all()
    assert settings_dict(rows)["unit_level_names"] == ["Section", "District or county", "Local group"]


# ========== COUNTRY ==========

@pytest.mark.usefixtures("owner_may_create")
async def test_country_must_be_a_listed_iso_code(client, owner):
    for bad in ("ZZ", "XX", "us", "USA"):
        r = await client.post("/api/teams", headers=auth_headers(owner), json={"name": "T", "country": bad})
        assert r.status_code == 422, bad
    r = await client.post("/api/teams", headers=auth_headers(owner), json={"name": "T", "country": "CA"})
    assert r.status_code == 201 and r.json()["country"] == "CA"


def test_country_list_matches_the_frontend_copy():
    text = (Path(__file__).resolve().parents[2] / "frontend/src/utils/teamPlaces.ts").read_text()
    match = re.search(r"COUNTRY_CODES = `([^`]*)`", text)
    assert match and set(match.group(1).split()) == set(COUNTRY_CODES) and len(COUNTRY_CODES) == 249


# ========== GETTING STARTED ==========

async def _steps(client, team, user):
    r = await client.get(f"/api/teams/{team.id}/getting-started", headers=auth_headers(user))
    return r


def _done(response):
    return {s["key"]: s["done"] for s in response.json()["steps"]}


async def test_who_gets_the_checklist(client, db, owner, other, admin):
    team = await create_team(db, owner, name="County")
    # A teammate who is not an administrator, and an outsider.
    db.add(TeamMembership(team_id=team.id, user_id=other.id, stage="active", created_at=NOW))
    await db.commit()
    assert (await _steps(client, team, owner)).status_code == 200
    assert (await _steps(client, team, other)).status_code == 403
    assert (await client.get(f"/api/teams/{team.id}/getting-started")).status_code in (401, 403, 404)
    # Archived team: nobody.
    team.archived_at = NOW
    await db.commit()
    assert (await _steps(client, team, owner)).status_code == 403


async def test_rule_matches_the_grant_actions(db, owner):
    team = await create_team(db, owner, name="County")
    await db.commit()
    for kwargs in (dict(is_team_admin=True), dict(is_team_admin=False), dict(is_team_admin=True, archived=True)):
        a = A.TeamAccess(team_id=team.id, discoverable=False, archived=kwargs.get("archived", False),
                         is_section_team=False, signed_in=True, is_team_admin=kwargs["is_team_admin"])
        assert A.may_see_getting_started(a) == A.may_manage_grants(a)


async def test_each_step_follows_real_records(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    section = await create_team(db, owner, name="Section", kind="section")
    await db.commit()
    assert _done(await _steps(client, team, owner)) == {
        "add_members": False, "invite_members": False, "name_manager": False,
        "link_section": False, "add_agency": False, "choose_training": False, "add_library": False,
    }

    # A member with no account: members done, invite not.
    record = TeamMembership(team_id=team.id, stage="active", created_at=NOW)
    db.add(record)
    # An interested applicant is not a roster member.
    db.add(TeamMembership(team_id=team.id, stage="interested", created_at=NOW))
    await db.commit()
    done = _done(await _steps(client, team, owner))
    assert done["add_members"] and not done["invite_members"]

    # An invite sent counts, even unanswered.
    db.add(TeamMemberInvite(membership_id=record.id, email="a@example.com", token_hash="h" * 64,
                            sent_at=NOW, expires_at=NOW + timedelta(days=7)))
    await db.commit()
    assert _done(await _steps(client, team, owner))["invite_members"]

    # A grant held by the founder does not count; one held by someone else does.
    assert not _done(await _steps(client, team, owner))["name_manager"]
    helper = TeamMembership(team_id=team.id, user_id=other.id, stage="active", created_at=NOW)
    db.add(helper)
    await db.flush()
    grant = TeamGrant(membership_id=helper.id, kind=GRANT_ROSTER_MANAGER, granted_at=NOW)
    db.add(grant)
    await db.commit()
    assert _done(await _steps(client, team, owner))["name_manager"]
    grant.revoked_at = NOW
    await db.commit()
    assert not _done(await _steps(client, team, owner))["name_manager"]

    # Section: pending or active counts, declined does not.
    link = TeamSectionLink(team_id=team.id, section_team_id=section.id, status="declined", requested_at=NOW)
    db.add(link)
    await db.commit()
    assert not _done(await _steps(client, team, owner))["link_section"]
    link.status = "pending"
    await db.commit()
    assert _done(await _steps(client, team, owner))["link_section"]

    db.add(TeamLibraryItem(team_id=team.id, kind="link", title="Plan", category="procedure",
                           url="https://example.com", created_at=NOW))
    await db.commit()
    assert _done(await _steps(client, team, owner))["add_library"]

    # Training: done once a starting point is chosen, "Start blank" included.
    chosen = await client.put(f"/api/teams/{team.id}/training/start", headers=auth_headers(owner),
                              json={"version": 1, "start": "blank"})
    assert chosen.status_code == 200, chosen.text
    assert _done(await _steps(client, team, owner))["choose_training"]


async def test_section_team_has_no_link_step(client, db, owner):
    section = await create_team(db, owner, name="Section", kind="section")
    await db.commit()
    keys = [s["key"] for s in (await _steps(client, section, owner)).json()["steps"]]
    assert keys == ["add_members", "invite_members", "name_manager", "add_agency", "choose_training", "add_library"]
