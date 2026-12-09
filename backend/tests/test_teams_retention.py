"""Retention rules, manual contact removal, setting validation, and the team history read."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import (
    AuditEvent, TeamApplication, TeamGrant, TeamHistory, TeamMemberInvite, TeamMemberProfile, TeamMembership,
    TeamPolicySetting, TeamUnit, TeamUnitAssignment, User, UserRole,
)
from app.teams.retention import RETENTION_ACTOR, TeamRetentionService, apply_retention
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
CLOSED, DRAFT, FORMER = "retention.closed_application_days", "retention.draft_application_days", "retention.former_contact_days"
SECRETS = ("pat@example.test", "207-555-0101", "207-555-0102", "12 Main Street", "Waterboro", "York County")


def ago(days):
    return NOW - timedelta(days=days)


async def request(client, method, path, user, body=None, params=None):
    kwargs = {"headers": auth_headers(user)} if user is not None else {}
    if body is not None:
        kwargs["json"] = body
    if params is not None:
        kwargs["params"] = params
    return await client.request(method, "/api/teams" + path, **kwargs)


async def new_team(db, owner, **values):
    team = await create_team(db, owner, **values)
    await db.commit()
    return team


async def make_user(db, n, role=UserRole.USER):
    user = User(email=f"user{n}@test.com", callsign=f"KC1T{n}", name=f"Tester {n}", role=role, is_active=True)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def set_days(db, team, **values):
    """Write retention values straight to the register rows (None keeps)."""
    for key, value in values.items():
        row = await db.scalar(select(TeamPolicySetting).where(
            TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == key))
        row.value = json.dumps(value)
    await db.commit()


async def application(db, team, user, status, *, decided=None, updated=None, created=None):
    row = TeamApplication(team_id=team.id, user_id=user.id, status=status, created_at=created or updated or decided or NOW,
                          updated_at=updated, decided_at=decided)
    db.add(row)
    await db.commit()
    return row.id


async def former_member(db, team, *, days_ago=800, user=None, stage="historical", mode="own", **extra):
    """A record with every contact detail filled in."""
    historical_on = (NOW - timedelta(days=days_ago)).date() if stage == "historical" else None
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, created_at=ago(900),
                            stage_changed_at=ago(days_ago), historical_on=historical_on,
                            historical_disposition="left" if stage == "historical" else None, **extra)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(
        membership_id=member.id, first_name="Pat", last_name="Former", callsign="W1PAT", email_mode=mode,
        email="pat@example.test" if mode == "own" else None, phone_cell="207-555-0101", phone_home="207-555-0102",
        ok_to_text=True, ok_to_call=False, address="12 Main Street", town="Waterboro", county="York County",
        share_with_team=True, deployment="willing"))
    await db.commit()
    return member


async def profile_of(db, member):
    return await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id)
                           .execution_options(populate_existing=True))


async def history(db, team, action=None):
    query = select(TeamHistory).where(TeamHistory.team_id == team.id).order_by(TeamHistory.id)
    if action:
        query = query.where(TeamHistory.action == action)
    return (await db.scalars(query.execution_options(populate_existing=True))).all()


def has_contact(profile):
    return any(getattr(profile, c) is not None for c in
               ("email", "phone_cell", "phone_home", "ok_to_text", "ok_to_call", "address", "town", "county"))


# ========== APPLICATIONS ==========

async def test_closed_applications_boundary_and_what_stays(db, owner):
    team = await new_team(db, owner, name="County")
    users = [await make_user(db, n) for n in range(8)]
    declined_new = await application(db, team, users[0], "declined", decided=ago(364))
    declined_old = await application(db, team, users[1], "declined", decided=ago(366))
    withdrawn_new = await application(db, team, users[2], "withdrawn", updated=ago(364))
    withdrawn_old = await application(db, team, users[3], "withdrawn", updated=ago(366))
    approved = await application(db, team, users[4], "approved", decided=ago(2000))
    pending = await application(db, team, users[5], "pending", updated=ago(2000))
    # A draft is the draft rule's, and a recent draft is not touched by either.
    fresh_draft = await application(db, team, users[6], "draft", updated=ago(1))

    result = await apply_retention(db, NOW)

    left = set((await db.scalars(select(TeamApplication.id))).all())
    assert left == {declined_new, withdrawn_new, approved, pending, fresh_draft}
    assert declined_old not in left and withdrawn_old not in left
    assert result == {team.id: {"applications_deleted": 2, "drafts_deleted": 0, "contacts_cleared": 0, "imports_purged": 0}}


async def test_draft_applications_boundary(db, owner):
    team = await new_team(db, owner, name="County")
    users = [await make_user(db, n) for n in range(4)]
    inside = await application(db, team, users[0], "draft", updated=ago(89))
    past = await application(db, team, users[1], "draft", updated=ago(91))
    # Never edited since created: its creation time counts.
    never_edited = await application(db, team, users[2], "draft", created=ago(120))
    old_pending = await application(db, team, users[3], "pending", updated=ago(500))

    result = await apply_retention(db, NOW)

    assert set((await db.scalars(select(TeamApplication.id))).all()) == {inside, old_pending}
    assert result == {team.id: {"applications_deleted": 0, "drafts_deleted": 2, "contacts_cleared": 0, "imports_purged": 0}}
    assert past and never_edited


async def test_null_keeps_everything_and_other_teams_use_their_own_settings(db, owner):
    keep = await new_team(db, owner, name="Keeps")
    default = await new_team(db, owner, name="Defaults")
    await set_days(db, keep, **{CLOSED: None, DRAFT: None, FORMER: None})
    users = [await make_user(db, n) for n in range(4)]
    for team, a, b in ((keep, users[0], users[1]), (default, users[2], users[3])):
        await application(db, team, a, "declined", decided=ago(2000))
        await application(db, team, b, "draft", updated=ago(2000))
    kept_member = await former_member(db, keep, days_ago=5000)
    default_member = await former_member(db, default, days_ago=5000)

    result = await apply_retention(db, NOW)

    assert set(result) == {default.id}
    assert len((await db.scalars(select(TeamApplication).where(TeamApplication.team_id == keep.id))).all()) == 2
    assert has_contact(await profile_of(db, kept_member))
    assert not has_contact(await profile_of(db, default_member))
    assert await history(db, keep, "retention.applied") == []


async def test_a_team_with_no_retention_rows_reads_the_defaults(db, owner):
    team = await new_team(db, owner, name="Older team")
    for row in (await db.scalars(select(TeamPolicySetting).where(TeamPolicySetting.team_id == team.id))).all():
        if row.key.startswith("retention."):
            await db.delete(row)
    await db.commit()
    user = await make_user(db, 1)
    await application(db, team, user, "draft", updated=ago(91))

    assert (await apply_retention(db, NOW))[team.id]["drafts_deleted"] == 1


async def test_bad_stored_values_delete_nothing(db, owner):
    team = await new_team(db, owner, name="County")
    await set_days(db, team, **{CLOSED: "30", DRAFT: 0, FORMER: True})
    users = [await make_user(db, n) for n in range(2)]
    await application(db, team, users[0], "declined", decided=ago(2000))
    await application(db, team, users[1], "draft", updated=ago(2000))
    member = await former_member(db, team, days_ago=5000)

    assert await apply_retention(db, NOW) == {}
    assert has_contact(await profile_of(db, member))


# ========== FORMER MEMBERS' CONTACT DETAILS ==========

async def test_former_contact_boundary_and_what_stays(db, owner):
    team = await new_team(db, owner, name="County")
    unit = TeamUnit(team_id=team.id, name="North", created_at=NOW)
    db.add(unit)
    inside = await former_member(db, team, days_ago=729)
    past = await former_member(db, team, days_ago=731, unit_number=7, version=3)
    db.add(TeamUnitAssignment(membership_id=past.id, unit_id=unit.id, created_at=NOW))
    await db.commit()

    result = await apply_retention(db, NOW)

    assert result == {team.id: {"applications_deleted": 0, "drafts_deleted": 0, "contacts_cleared": 1, "imports_purged": 0}}
    assert has_contact(await profile_of(db, inside))
    cleared = await profile_of(db, past)
    assert not has_contact(cleared)
    assert (cleared.email_mode, cleared.version) == ("own", 2)
    # What is not contact stays.
    assert (cleared.first_name, cleared.last_name, cleared.callsign) == ("Pat", "Former", "W1PAT")
    assert (cleared.share_with_team, cleared.deployment) == (True, "willing")
    record = await db.scalar(select(TeamMembership).where(TeamMembership.id == past.id)
                             .execution_options(populate_existing=True))
    assert (record.stage, record.unit_number, record.version) == ("historical", 7, 3)
    assert record.historical_on is not None
    assert len((await db.scalars(select(TeamUnitAssignment).where(TeamUnitAssignment.membership_id == past.id))).all()) == 1


async def test_former_contact_counts_from_the_stage_change_when_no_historical_date(db, owner):
    team = await new_team(db, owner, name="County")
    member = await former_member(db, team, days_ago=800)
    member.historical_on = None
    other_member = await former_member(db, team, days_ago=100)
    other_member.historical_on = None
    unknown = await former_member(db, team, days_ago=800)
    unknown.historical_on = unknown.stage_changed_at = None
    await db.commit()

    await apply_retention(db, NOW)

    assert not has_contact(await profile_of(db, member))
    assert has_contact(await profile_of(db, other_member))
    # Nothing says when it ended, so nothing is removed.
    assert has_contact(await profile_of(db, unknown))


async def test_current_members_are_never_touched(db, owner, other):
    team = await new_team(db, owner, name="County")
    # Every stage but historical, each with a very old stage change and full contact details.
    members = [await former_member(db, team, days_ago=5000, stage=stage, user=None)
               for stage in ("interested", "trainee", "active", "reserve", "external")]
    # A member who came back: no longer historical, its old dates were cleared.
    returned = await former_member(db, team, days_ago=5000, stage="active")
    owner_membership = await db.scalar(select(TeamMembership).where(
        TeamMembership.team_id == team.id, TeamMembership.user_id == owner.id))
    owner_profile = await profile_of(db, owner_membership)
    owner_profile.phone_cell = "207-555-0199"
    await db.commit()

    assert await apply_retention(db, NOW) == {}
    for member in (*members, returned):
        assert has_contact(await profile_of(db, member))
    assert (await profile_of(db, owner_membership)).phone_cell == "207-555-0199"
    assert await history(db, team, "member.contact_cleared") == []


async def test_linked_former_member_in_account_mode_stops_following_the_account(db, client, owner, other):
    team = await new_team(db, owner, name="County")
    member = await former_member(db, team, days_ago=800, user=other, mode="account")

    result = await apply_retention(db, NOW)

    assert result[team.id]["contacts_cleared"] == 1
    profile = await profile_of(db, member)
    assert (profile.email_mode, profile.email) == ("own", None)
    shown = await request(client, "GET", f"/{team.id}/members/{member.id}", owner)
    assert shown.status_code == 200
    assert not shown.json().get("email")
    assert shown.json()["callsign"] == other.callsign


async def test_a_cleared_record_is_not_cleared_twice(db, owner, other):
    team = await new_team(db, owner, name="County")
    member = await former_member(db, team, days_ago=800)
    linked = await former_member(db, team, days_ago=800, user=other, mode="account")

    assert (await apply_retention(db, NOW))[team.id]["contacts_cleared"] == 2
    versions = [(await profile_of(db, m)).version for m in (member, linked)]
    rows = len(await history(db, team))

    assert await apply_retention(db, NOW) == {}
    assert [(await profile_of(db, m)).version for m in (member, linked)] == versions
    assert len(await history(db, team)) == rows
    assert len(await history(db, team, "member.contact_cleared")) == 2


async def test_open_invites_are_revoked_and_others_left_alone(db, owner):
    team = await new_team(db, owner, name="County")
    member = await former_member(db, team, days_ago=800)
    kept = await former_member(db, team, days_ago=100)

    def invite(record, token, **values):
        return TeamMemberInvite(membership_id=record.id, email="pat@example.test", token_hash=token * 64,
                                sent_at=ago(5), expires_at=values.pop("expires_at", NOW + timedelta(days=9)), **values)

    open_one = invite(member, "a")
    expired = invite(member, "b", expires_at=ago(1))
    used = invite(member, "c", used_at=ago(2))
    elsewhere = invite(kept, "d")
    db.add_all([open_one, expired, used, elsewhere])
    await db.commit()

    await apply_retention(db, NOW)

    revoked = {i.token_hash[0]: i.revoked_at for i in (await db.scalars(select(TeamMemberInvite))).all()}
    assert revoked["a"] is not None
    assert revoked["b"] is None and revoked["c"] is None and revoked["d"] is None
    # Every invite to the cleared record loses its address; the other record's keeps it.
    emails = {i.token_hash[0]: i.email for i in (await db.scalars(select(TeamMemberInvite))).all()}
    assert emails == {"a": "", "b": "", "c": "", "d": "pat@example.test"}
    rows = await history(db, team, "invite.revoked")
    assert len(rows) == 1
    assert json.loads(rows[0].details) == {"invite_id": open_one.id, "reason": "contact_cleared"}
    assert rows[0].actor_label == RETENTION_ACTOR and rows[0].actor_user_id is None


async def test_archived_teams_are_included(db, owner):
    team = await new_team(db, owner, name="Archived")
    team.archived_at = NOW
    await db.commit()
    member = await former_member(db, team, days_ago=800)

    assert (await apply_retention(db, NOW))[team.id]["contacts_cleared"] == 1
    assert not has_contact(await profile_of(db, member))


async def test_history_rows_name_the_job_and_hold_no_values(db, owner):
    team = await new_team(db, owner, name="County")
    users = [await make_user(db, n) for n in range(2)]
    member = await former_member(db, team, days_ago=800)
    await application(db, team, users[0], "declined", decided=ago(400))
    await application(db, team, users[1], "draft", updated=ago(100))
    before = {row.id for row in await history(db, team)}

    await apply_retention(db, NOW)

    new = [row for row in await history(db, team) if row.id not in before]
    assert [row.action for row in new] == ["member.contact_cleared", "retention.applied"]
    cleared, applied = new
    assert json.loads(cleared.details) == {"how": "retention"} and cleared.membership_id == member.id
    assert json.loads(applied.details) == {"applications_deleted": 1, "drafts_deleted": 1, "contacts_cleared": 1, "imports_purged": 0}
    assert applied.membership_id is None
    for row in new:
        assert (row.actor_label, row.actor_user_id) == (RETENTION_ACTOR, None)
        assert not any(secret in (row.details or "") for secret in SECRETS)
    # The site activity log is not written to by the job.
    assert (await db.scalars(select(AuditEvent).where(AuditEvent.action.like("team.%")))).all() == []


async def test_the_team_history_is_never_pruned(db, owner):
    team = await new_team(db, owner, name="County")
    old = TeamHistory(team_id=team.id, action="team.created", created_at=ago(5000))
    db.add(old)
    await db.commit()

    await apply_retention(db, NOW)

    assert old.id in {row.id for row in await history(db, team)}


async def test_the_service_starts_and_stops(db):
    service = TeamRetentionService()
    await service.start()
    await service.start()
    assert service._task is not None
    await service.stop()
    assert service._task is None


# ========== MANUAL REMOVAL ==========

async def test_staff_can_remove_a_former_members_contact_details(db, client, owner):
    team = await new_team(db, owner, name="County")
    member = await former_member(db, team, days_ago=10)
    db.add(TeamMemberInvite(membership_id=member.id, email="pat@example.test", token_hash="e" * 64,
                            sent_at=ago(1), expires_at=NOW + timedelta(days=13)))
    await db.commit()
    path = f"/{team.id}/members/{member.id}/clear-contact"

    done = await request(client, "POST", path, owner, {"version": 1})

    assert done.status_code == 200, done.text
    body = done.json()
    assert body["version"] == 2 and body["name"] == "Pat Former" and body["callsign"] == "W1PAT"
    assert not any(body.get(k) for k in ("email", "phone_cell", "phone_home", "address", "town", "county"))
    assert body.get("ok_to_text") is None and body.get("ok_to_call") is None
    assert not has_contact(await profile_of(db, member))
    rows = await history(db, team, "member.contact_cleared")
    assert len(rows) == 1 and json.loads(rows[0].details) == {"how": "staff"}
    assert rows[0].actor_user_id == owner.id
    assert not any(secret in (row.details or "") for row in await history(db, team) for secret in SECRETS)
    invite = await db.scalar(select(TeamMemberInvite).where(TeamMemberInvite.token_hash == "e" * 64)
                             .execution_options(populate_existing=True))
    assert invite.revoked_at is not None

    # Nothing left to clear: still a success, and no second history row.
    again = await request(client, "POST", path, owner, {"version": 2})
    assert again.status_code == 200 and again.json()["version"] == 2
    assert len(await history(db, team, "member.contact_cleared")) == 1


async def test_manual_removal_refuses_a_current_member_a_stale_version_and_the_wrong_people(db, client, owner, other):
    team = await new_team(db, owner, name="County")
    current = await former_member(db, team, days_ago=0, stage="active")
    former = await former_member(db, team, days_ago=10)
    teammate = TeamMembership(team_id=team.id, user_id=other.id, stage="active", created_at=NOW)
    db.add(teammate)
    await db.commit()

    refused = await request(client, "POST", f"/{team.id}/members/{current.id}/clear-contact", owner, {"version": 1})
    assert refused.status_code == 400
    assert refused.json()["detail"] == "Only a former member's contact details can be removed."
    assert has_contact(await profile_of(db, current))

    path = f"/{team.id}/members/{former.id}/clear-contact"
    assert (await request(client, "POST", path, owner, {"version": 9})).status_code == 409
    # A teammate cannot even see a former member's record.
    assert (await request(client, "POST", path, other, {"version": 1})).status_code == 404
    assert (await request(client, "POST", path, None, {"version": 1})).status_code in (401, 404)
    assert has_contact(await profile_of(db, former))
    assert await history(db, team, "member.contact_cleared") == []


async def test_a_unit_manager_removes_only_inside_their_units(db, client, owner):
    team = await new_team(db, owner, name="County")
    manager = await make_user(db, 1)
    north = TeamUnit(team_id=team.id, name="North", created_at=NOW)
    south = TeamUnit(team_id=team.id, name="South", created_at=NOW)
    db.add_all([north, south])
    await db.flush()
    membership = TeamMembership(team_id=team.id, user_id=manager.id, stage="active", created_at=NOW)
    db.add(membership)
    await db.flush()
    db.add(TeamGrant(membership_id=membership.id, kind="roster_manager", unit_id=north.id, granted_at=NOW))
    inside = await former_member(db, team, days_ago=10)
    outside = await former_member(db, team, days_ago=10)
    unplaced = await former_member(db, team, days_ago=10)
    db.add(TeamUnitAssignment(membership_id=inside.id, unit_id=north.id, created_at=NOW))
    db.add(TeamUnitAssignment(membership_id=outside.id, unit_id=south.id, created_at=NOW))
    await db.commit()

    for record in (outside, unplaced):
        denied = await request(client, "POST", f"/{team.id}/members/{record.id}/clear-contact", manager, {"version": 1})
        assert denied.status_code in (403, 404)
        assert has_contact(await profile_of(db, record))
    allowed = await request(client, "POST", f"/{team.id}/members/{inside.id}/clear-contact", manager, {"version": 1})
    assert allowed.status_code == 200
    assert not has_contact(await profile_of(db, inside))


async def test_manual_removal_is_refused_on_an_archived_team_and_for_a_support_admin(db, client, owner, admin):
    team = await new_team(db, owner, name="County")
    former = await former_member(db, team, days_ago=10)
    path = f"/{team.id}/members/{former.id}/clear-contact"

    # Admin mode grants no write on a team.
    assert (await request(client, "POST", path, admin, {"version": 1})).status_code == 403
    team.archived_at = NOW
    await db.commit()
    assert (await request(client, "POST", path, owner, {"version": 1})).status_code == 403
    assert has_contact(await profile_of(db, former))


# ========== SETTINGS ==========

@pytest.mark.parametrize("key,default", [(CLOSED, 365), (DRAFT, 90), (FORMER, 730)])
async def test_retention_settings_are_registered_and_validated(db, client, owner, other, key, default):
    team = await new_team(db, owner, name="County")
    db.add(TeamMembership(team_id=team.id, user_id=other.id, stage="active", created_at=NOW))
    await db.commit()
    listed = {row["key"]: row for row in (await request(client, "GET", f"/{team.id}/settings", owner)).json()}
    assert listed[key]["value"] == default and listed[key]["default"] == default and listed[key]["may_change"]
    path = f"/{team.id}/settings/{key}"
    version = listed[key]["version"]

    for bad in (29, 3651, 0, -30, 30.5, "90", True, [], {}):
        refused = await request(client, "PUT", path, owner, {"version": version, "value": bad})
        assert refused.status_code == 422, bad
    assert (await request(client, "PUT", path, other, {"version": version, "value": 60})).status_code == 403

    for good in (30, 3650, None, 200):
        saved = await request(client, "PUT", path, owner, {"version": version, "value": good})
        assert saved.status_code == 200, (good, saved.text)
        assert saved.json()["value"] == good
        version = saved.json()["version"]
    rows = await history(db, team, "team.setting_changed")
    assert json.loads(rows[-1].details) == {"changes": {key: [None, 200]}}


# ========== HISTORY READ ==========

async def test_history_is_newest_first_and_pages(db, client, owner, other):
    team = await new_team(db, owner, name="County")
    member = await former_member(db, team, days_ago=10)
    for n in range(5):
        db.add(TeamHistory(team_id=team.id, membership_id=member.id if n % 2 else None, action=f"membership.updated",
                           actor_label="KC1OWN", details=json.dumps({"fields": [f"f{n}"]}), created_at=ago(10 - n)))
    await db.commit()
    total = len(await history(db, team))

    first = await request(client, "GET", f"/{team.id}/history", owner, params={"limit": 4})
    assert first.status_code == 200, first.text
    body = first.json()
    ids = [e["id"] for e in body["entries"]]
    assert ids == sorted(ids, reverse=True) and len(ids) == 4
    assert body["next_before_id"] == ids[-1]
    assert body["entries"][0]["details"] == {"fields": ["f4"]}
    assert body["entries"][0]["actor_label"] == "KC1OWN"

    seen = list(ids)
    page = body
    while page["next_before_id"]:
        page = (await request(client, "GET", f"/{team.id}/history", owner,
                              params={"limit": 4, "before_id": page["next_before_id"]})).json()
        seen += [e["id"] for e in page["entries"]]
    assert len(seen) == total == len(set(seen)) and seen == sorted(seen, reverse=True)
    assert page["next_before_id"] is None

    # An exact page has no older one.
    exact = (await request(client, "GET", f"/{team.id}/history", owner, params={"limit": 100})).json()
    assert len(exact["entries"]) == total and exact["next_before_id"] is None


async def test_history_names_the_member_and_filters_by_one(db, client, owner):
    team = await new_team(db, owner, name="County")
    member = await former_member(db, team, days_ago=10)
    db.add(TeamHistory(team_id=team.id, membership_id=member.id, action="member.contact_cleared",
                       details=json.dumps({"how": "staff"}), created_at=NOW))
    db.add(TeamHistory(team_id=team.id, membership_id=None, action="team.updated", subject_label="W9OLD (removed)",
                       created_at=NOW))
    await db.commit()

    entries = (await request(client, "GET", f"/{team.id}/history", owner)).json()["entries"]
    by_action = {e["action"]: e for e in entries}
    assert by_action["member.contact_cleared"]["member"] == {"id": member.id, "name": "Pat Former", "callsign": "W1PAT"}
    assert by_action["team.updated"]["member"] == {"id": None, "name": "W9OLD (removed)", "callsign": None}
    assert by_action["team.created"]["member"]["callsign"] == owner.callsign

    only = (await request(client, "GET", f"/{team.id}/history", owner, params={"membership_id": member.id})).json()
    assert [e["action"] for e in only["entries"]] == ["member.contact_cleared"]


async def test_history_access_rules(db, client, owner, other, admin):
    team = await new_team(db, owner, name="County")
    team.discoverable = True
    stranger = await make_user(db, 5)
    db.add(TeamMembership(team_id=team.id, user_id=other.id, stage="active", created_at=NOW))
    manager = await make_user(db, 6)
    roster = TeamMembership(team_id=team.id, user_id=manager.id, stage="active", created_at=NOW)
    db.add(roster)
    await db.flush()
    db.add(TeamGrant(membership_id=roster.id, kind="roster_manager", granted_at=NOW))
    hidden = await new_team(db, owner, name="Hidden")
    await db.commit()
    path = f"/{team.id}/history"

    assert (await request(client, "GET", path, owner)).status_code == 200
    # A teammate, a roster manager and a visitor to the public page may not read it.
    for user in (other, manager, stranger):
        assert (await request(client, "GET", path, user)).status_code == 403
    assert (await request(client, "GET", path, None)).status_code == 403
    # A team the caller cannot see looks like a team that does not exist.
    assert (await request(client, "GET", f"/{hidden.id}/history", stranger)).status_code == 404
    assert (await request(client, "GET", f"/{hidden.id}/history", None)).status_code == 404
    assert (await request(client, "GET", "/99999/history", owner)).status_code == 404
    # Another team's history is not reachable by passing its record id.
    foreign = await former_member(db, hidden, days_ago=10)
    assert (await request(client, "GET", path, owner, params={"membership_id": foreign.id})).json()["entries"] == []
    for bad in ({"limit": 0}, {"limit": 101}, {"before_id": 0}):
        assert (await request(client, "GET", path, owner, params=bad)).status_code == 422


async def test_a_support_admins_history_read_is_logged(db, client, owner, admin):
    team = await new_team(db, owner, name="County")

    read = await request(client, "GET", f"/{team.id}/history", admin)
    assert read.status_code == 200 and read.json()["entries"]
    events = (await db.scalars(select(AuditEvent).where(AuditEvent.action == "team.support_read"))).all()
    assert [json.loads(e.details)["what"] for e in events] == ["history"]
    assert events[0].target_id == team.id

    # The team's own administrator reading it is not a support read.
    await request(client, "GET", f"/{team.id}/history", owner)
    assert len((await db.scalars(select(AuditEvent).where(AuditEvent.action == "team.support_read"))).all()) == 1


async def _invite_only_record(db, team):
    """A historical record whose only address is the one an invite was sent to
    (typed into the invite dialog, never saved on the profile)."""
    member = TeamMembership(team_id=team.id, stage="historical", created_at=ago(900), stage_changed_at=ago(800),
                            historical_on=(NOW - timedelta(days=800)).date(), historical_disposition="left")
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, first_name="Pat", email_mode="own"))
    db.add(TeamMemberInvite(membership_id=member.id, email="pat@example.test", token_hash="f" * 64,
                            sent_at=ago(1), expires_at=NOW + timedelta(days=13)))
    await db.commit()
    return member


async def _invite_of(db):
    return await db.scalar(select(TeamMemberInvite).where(TeamMemberInvite.token_hash == "f" * 64)
                           .execution_options(populate_existing=True))


async def test_retention_clears_an_address_held_only_by_an_invite(db, owner):
    team = await new_team(db, owner, name="County")
    await _invite_only_record(db, team)

    result = await apply_retention(db, NOW)

    invite = await _invite_of(db)
    assert invite.revoked_at is not None and invite.email == ""
    assert result[team.id]["contacts_cleared"] == 1
    # Nothing left: the next day's run changes nothing.
    assert await apply_retention(db, NOW) == {}


async def test_manual_removal_clears_an_address_held_only_by_an_invite(db, client, owner):
    team = await new_team(db, owner, name="County")
    member = await _invite_only_record(db, team)
    path = f"/{team.id}/members/{member.id}/clear-contact"

    done = await request(client, "POST", path, owner, {"version": 1})

    assert done.status_code == 200, done.text
    invite = await _invite_of(db)
    assert invite.revoked_at is not None and invite.email == ""
    assert len(await history(db, team, "member.contact_cleared")) == 1
    again = await request(client, "POST", path, owner, {"version": done.json()["version"]})
    assert again.status_code == 200 and len(await history(db, team, "member.contact_cleared")) == 1


async def test_each_team_is_locked_and_read_at_its_own_turn(db, owner, monkeypatch):
    """A team that switches a rule to Keep while an earlier team is being
    processed is judged by the setting it has at its own turn, read after
    that team's write lock is taken (finding 11)."""
    from sqlalchemy import update
    from app.teams import retention

    first = await new_team(db, owner, name="First")
    second = await new_team(db, owner, name="Second")
    member = await former_member(db, second, days_ago=5000)
    order = []

    real_apply, real_lock = retention._apply_to_team, getattr(retention, "lock_team", None)

    async def lock(session, team_id):
        order.append(("lock", team_id))
        return await real_lock(session, team_id)

    async def apply(session, team_id, settings, now):
        order.append(("apply", team_id))
        if team_id == first.id:
            # Second team's manager sets "Keep" while the first team is processed.
            await session.execute(update(TeamPolicySetting).where(
                TeamPolicySetting.team_id == second.id, TeamPolicySetting.key == FORMER).values(value="null"))
        return await real_apply(session, team_id, settings, now)

    monkeypatch.setattr(retention, "lock_team", lock, raising=False)
    monkeypatch.setattr(retention, "_apply_to_team", apply)
    await apply_retention(db, NOW)

    assert has_contact(await profile_of(db, member))
    assert order == [("lock", first.id), ("apply", first.id), ("lock", second.id), ("apply", second.id)]
