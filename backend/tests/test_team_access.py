"""Who may do what on a team (app/teams/access.py).

The rules are pure, so most cases build a TeamAccess directly. The loader is
tested against real rows: which grants count, unit scope, lifecycle
suppression, the section link, and admin mode. The API probes (revoked
grants, altered team ids) are the M1 gate and live with the endpoints.
"""
import json
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models import (Team, TeamGrant, TeamHistory, TeamMemberProfile, TeamMembership, TeamPolicySetting,
                        TeamSectionLink, TeamUnit, User, UserRole)
from app.teams import access as A
from app.teams.policy import REGISTER
from app.teams.service import create_team
from tests.conftest import in_admin_mode

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


def acc(**kw) -> A.TeamAccess:
    base = dict(team_id=1, discoverable=False, archived=False, is_section_team=False, signed_in=True, user_id=9)
    base.update(kw)
    return A.TeamAccess(**base)


def target(**kw) -> A.MemberTarget:
    base = dict(membership_id=50, stage="active")
    base.update(kw)
    return A.MemberTarget(**base)


# =============================================================================
# PURE RULES
# =============================================================================

def test_hidden_team_shows_nothing_to_strangers():
    stranger = acc()
    assert not A.may_see_public_page(stranger)
    assert not A.may_see_members_view(stranger)
    assert not A.may_see_directory(stranger)
    assert not A.may_apply(stranger, None)
    assert A.member_read_groups(stranger, target()) == frozenset()


def test_discoverable_team_shows_public_page_and_apply_but_no_roster():
    visitor = acc(discoverable=True, signed_in=False, user_id=None)
    assert A.may_see_public_page(visitor)
    assert not A.may_see_directory(visitor)
    assert not A.may_apply(visitor, None)  # applying needs an account
    assert A.may_apply(acc(discoverable=True), None)
    assert A.may_apply(acc(discoverable=True), "external")
    assert not A.may_apply(acc(discoverable=True), "interested")
    assert not A.may_apply(acc(discoverable=True, archived=True), None)


@pytest.mark.parametrize("stage", ["interested", "historical", "external"])
def test_non_teammate_stages_see_no_directory(stage):
    a = acc(membership_id=50, stage=stage)
    assert not A.may_see_members_view(a)
    assert not A.may_see_directory(a)
    # Their own record is still theirs.
    assert A.member_read_groups(a, target(stage=stage)) == A.SELF_GROUPS
    # Nobody else's.
    assert A.member_read_groups(a, target(membership_id=51)) == frozenset()


def test_teammate_directory_shows_contact_only_with_consent():
    a = acc(membership_id=50, stage="active")
    assert A.may_see_directory(a)
    assert A.member_read_groups(a, target(membership_id=51)) == {A.IDENTITY}
    assert A.member_read_groups(a, target(membership_id=51, share_with_team=True)) == {A.IDENTITY, A.CONTACT}
    # Only teammates are listed: not applicants, historical or external records.
    for stage in ("interested", "historical", "external"):
        assert A.member_read_groups(a, target(membership_id=51, stage=stage, share_with_team=True)) == frozenset()
    # The team can turn the directory off for members.
    hidden = acc(membership_id=50, stage="active", roster_visible_to_members=False)
    assert not A.may_see_directory(hidden)
    assert A.member_read_groups(hidden, target(membership_id=51)) == frozenset()


def test_member_writes_own_fields_and_requests_reviewed_ones():
    a = acc(membership_id=50, stage="active")
    me = target(membership_id=50)
    assert A.member_write_groups(a, me) == A.SELF_EDITABLE
    assert A.RESTRICTED not in A.member_read_groups(a, me)  # never the staff note
    assert A.may_request_change(a, me)
    assert A.may_confirm_record(a, me)
    assert not A.may_manage_member(a, me)
    assert A.member_write_groups(a, target(membership_id=51)) == frozenset()


def test_unit_scoped_manager_edits_only_in_scope():
    a = acc(membership_id=50, stage="active", roster_units=frozenset({10}))
    inside = target(membership_id=60, unit_ids=frozenset({10}))
    outside = target(membership_id=61, unit_ids=frozenset({11}))
    no_unit = target(membership_id=62)
    assert A.may_manage_member(a, inside)
    assert A.member_read_groups(a, inside) == A.ALL_GROUPS
    assert not A.may_manage_member(a, outside)
    assert A.member_read_groups(a, outside) == {A.IDENTITY, A.ROSTER}
    assert not A.may_manage_member(a, no_unit)
    assert A.may_see_full_roster(a)
    assert A.may_create_member_record(a)
    # Team-wide actions stay with whole-team staff.
    assert not A.may_review_applications(a)
    assert not A.may_manage_grants(a)
    assert not A.may_change_settings(a)


def test_whole_team_roster_manager_is_not_team_admin():
    a = acc(membership_id=50, stage="active", roster_whole_team=True)
    assert A.may_manage_member(a, target(membership_id=60))
    assert A.may_review_applications(a)
    assert not A.may_manage_grants(a)
    assert not A.may_change_settings(a)
    assert not A.may_edit_team(a)
    assert A.may_export_staff_roster(a)


def test_section_leader_reads_only_the_share():
    share_on = {k: True for k in REGISTER if k.startswith("section_share.")}
    a = acc(user_id=99, is_section_leader=True)
    assert A.may_see_section_share(a)
    assert A.may_see_public_page(a)
    assert not A.may_see_members_view(a)
    assert not A.may_see_directory(a)
    assert not A.may_see_full_roster(a)
    assert A.member_read_groups(a, target(), share_on) == {A.IDENTITY}
    assert A.member_read_groups(a, target(share_with_section=True), share_on) == {A.IDENTITY, A.CONTACT}
    # Sharing with the team is not sharing with the section.
    assert A.member_read_groups(a, target(share_with_team=True), share_on) == {A.IDENTITY}
    # Member list off: only leaders, and only while leadership is shared.
    share_leaders = dict(share_on, **{"section_share.member_list": False})
    assert A.member_read_groups(a, target(), share_leaders) == frozenset()
    assert A.member_read_groups(a, target(is_leader=True), share_leaders) == {A.IDENTITY}
    nothing = dict(share_leaders, **{"section_share.leadership": False})
    assert A.member_read_groups(a, target(is_leader=True), nothing) == frozenset()
    # Never a historical or applicant record.
    assert A.member_read_groups(a, target(stage="interested"), share_on) == frozenset()
    assert A.member_write_groups(a, target()) == frozenset()


def test_support_admin_reads_record_fields_and_changes_nothing():
    a = acc(user_id=1, is_support_admin=True)
    assert A.may_see_members_view(a) and A.may_see_full_roster(a) and A.may_see_history(a)
    assert A.member_read_groups(a, target()) == A.RECORD_GROUPS
    for rule in (A.may_edit_team, A.may_change_settings, A.may_manage_units, A.may_manage_grants,
                 A.may_review_applications, A.may_create_member_record, A.may_link_section, A.may_export_directory, A.may_export_staff_roster):
        assert not rule(a), rule.__name__
    assert not A.may_manage_member(a, target())
    assert A.member_write_groups(a, target()) == frozenset()


def test_archived_team_refuses_writes_but_admin_may_restore():
    a = acc(membership_id=50, stage="active", is_team_admin=True, archived=True)
    assert A.may_edit_team(a)  # restore
    for rule in (A.may_change_settings, A.may_manage_units, A.may_manage_grants, A.may_review_applications,
                 A.may_create_member_record, A.may_link_section):
        assert not rule(a), rule.__name__
    assert not A.may_manage_member(a, target(membership_id=60))
    assert not A.may_request_change(a, target(membership_id=50))


def test_section_team_cannot_link_upward_and_only_its_admin_answers():
    section_admin = acc(is_section_team=True, membership_id=50, stage="active", is_team_admin=True)
    assert not A.may_link_section(section_admin)
    assert A.may_answer_section_link(section_admin)
    assert not A.may_answer_section_link(acc(is_section_team=False, is_team_admin=True, membership_id=50, stage="active"))
    assert not A.may_answer_section_link(acc(is_section_team=True, membership_id=50, stage="active", roster_whole_team=True))


# =============================================================================
# LOADER, AGAINST REAL ROWS
# =============================================================================

async def _user(db, email, callsign, role=UserRole.USER):
    u = User(email=email, callsign=callsign, role=role, is_active=True)
    db.add(u)
    await db.flush()
    return u


async def _member(db, team, user, stage="active", grants=()):
    m = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, created_at=NOW)
    db.add(m)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=m.id))
    for kind, unit_id, descend, revoked in grants:
        db.add(TeamGrant(membership_id=m.id, kind=kind, unit_id=unit_id, include_descendants=descend,
                         granted_at=NOW, revoked_at=NOW if revoked else None))
    await db.flush()
    return m


@pytest.mark.asyncio
async def test_create_team_seeds_register_and_admin(db, owner):
    team = await create_team(db, owner, name="Example County ARES", country="US", region="Maine",
                             programs=["ares", "races"])
    await db.commit()
    keys = set((await db.execute(select(TeamPolicySetting.key).where(TeamPolicySetting.team_id == team.id))).scalars())
    assert keys == set(REGISTER)
    assert team.discoverable is False
    a = await A.load_team_access(db, team, owner)
    assert a.is_team_admin and a.is_teammate
    assert (await db.execute(select(TeamHistory.action).where(TeamHistory.team_id == team.id))).scalars().all() == ["team.created"]
    with pytest.raises(ValueError):
        await create_team(db, owner, name="X", programs=["not-a-program"])


@pytest.mark.asyncio
async def test_loader_counts_only_live_grants_of_teammates(db, owner, other):
    team = await create_team(db, owner, name="T")
    await _member(db, team, other, stage="active", grants=[("team_admin", None, False, True)])
    await db.commit()
    a = await A.load_team_access(db, team, other)
    assert a.is_teammate and not a.is_team_admin  # revoked

    # A historical member's grants are suppressed.
    m = (await db.execute(select(TeamMembership).where(TeamMembership.user_id == other.id))).scalar_one()
    db.add(TeamGrant(membership_id=m.id, kind="team_admin", granted_at=NOW))
    m.stage = "historical"
    await db.commit()
    a = await A.load_team_access(db, team, other)
    assert not a.is_team_admin and not a.is_teammate
    m.stage = "reserve"
    await db.commit()
    assert (await A.load_team_access(db, team, other)).is_team_admin


@pytest.mark.asyncio
async def test_membership_on_one_team_grants_nothing_on_another(db, owner, other):
    team_a = await create_team(db, owner, name="A")
    team_b = await create_team(db, other, name="B")
    await db.commit()
    a = await A.load_team_access(db, team_b, owner)
    assert a.membership_id is None and not a.is_team_admin and not a.is_teammate
    assert not A.may_see_members_view(a)


@pytest.mark.asyncio
async def test_unit_grants_expand_descendants_only_when_asked(db, owner, other):
    team = await create_team(db, owner, name="T")
    other_team = await create_team(db, owner, name="Other")
    await db.flush()
    county = TeamUnit(team_id=team.id, name="County", created_at=NOW)
    db.add(county)
    await db.flush()
    town = TeamUnit(team_id=team.id, parent_id=county.id, name="Town", level=1, created_at=NOW)
    foreign = TeamUnit(team_id=other_team.id, name="Elsewhere", created_at=NOW)
    db.add_all([town, foreign])
    await db.flush()
    m = await _member(db, team, other, grants=[("roster_manager", county.id, False, False)])
    await db.commit()
    a = await A.load_team_access(db, team, other)
    assert a.roster_units == {county.id}

    db.add(TeamGrant(membership_id=m.id, kind="roster_manager", unit_id=county.id, include_descendants=True, granted_at=NOW))
    # A grant naming another team's unit covers nothing here.
    db.add(TeamGrant(membership_id=m.id, kind="roster_manager", unit_id=foreign.id, include_descendants=True, granted_at=NOW))
    await db.commit()
    a = await A.load_team_access(db, team, other)
    assert a.roster_units == {county.id, town.id}
    assert not a.roster_whole_team


@pytest.mark.asyncio
async def test_unit_cycle_does_not_hang(db, owner, other):
    team = await create_team(db, owner, name="T")
    await db.flush()
    u1 = TeamUnit(team_id=team.id, name="One", created_at=NOW)
    db.add(u1)
    await db.flush()
    u2 = TeamUnit(team_id=team.id, name="Two", parent_id=u1.id, created_at=NOW)
    db.add(u2)
    await db.flush()
    u1.parent_id = u2.id  # a cycle the API refuses, written directly
    await _member(db, team, other, grants=[("roster_manager", u1.id, True, False)])
    await db.commit()
    assert (await A.load_team_access(db, team, other)).roster_units == {u1.id, u2.id}


@pytest.mark.asyncio
async def test_section_leadership_needs_an_active_link_and_a_whole_team_grant(db, owner, other):
    county = await create_team(db, owner, name="County")
    section = await create_team(db, other, name="Section", kind="section")
    await db.commit()
    link = TeamSectionLink(team_id=county.id, section_team_id=section.id, status="pending", requested_at=NOW)
    db.add(link)
    await db.commit()
    assert not (await A.load_team_access(db, county, other)).is_section_leader
    link.status = "active"
    await db.commit()
    assert (await A.load_team_access(db, county, other)).is_section_leader

    # A plain member of the section team is not its leadership.
    plain = await _user(db, "plain@test.com", "KC1PLN")
    await _member(db, section, plain)
    await db.commit()
    assert not (await A.load_team_access(db, county, plain)).is_section_leader

    # A "section" link to an ordinary team grants nothing.
    ordinary = await create_team(db, plain, name="Ordinary")
    await db.flush()
    db.add(TeamSectionLink(team_id=county.id, section_team_id=ordinary.id, status="active", requested_at=NOW))
    await db.commit()
    assert not (await A.load_team_access(db, county, plain)).is_section_leader

    link.status = "ended"
    await db.commit()
    assert not (await A.load_team_access(db, county, other)).is_section_leader


@pytest.mark.asyncio
async def test_admin_role_alone_grants_no_team_access(db, owner, admin):
    team = await create_team(db, owner, name="T")
    await db.commit()
    assert not (await A.load_team_access(db, team, admin)).is_support_admin
    a = await A.load_team_access(db, team, in_admin_mode(admin))
    assert a.is_support_admin and not a.is_team_admin


@pytest.mark.asyncio
async def test_support_read_is_logged_only_when_admin_mode_was_the_reason(db, owner, admin):
    from app.models import AuditEvent
    team = await create_team(db, owner, name="T")
    await db.commit()
    support = await A.load_team_access(db, team, in_admin_mode(admin))
    A.note_support_read(db, support, admin, team, "roster")
    own = await A.load_team_access(db, team, owner)
    A.note_support_read(db, own, owner, team, "roster")
    await db.commit()
    events = (await db.execute(select(AuditEvent).where(AuditEvent.action == "team.support_read"))).scalars().all()
    assert len(events) == 1 and events[0].target_id == team.id


@pytest.mark.asyncio
async def test_signed_out_access(db, owner):
    team = await create_team(db, owner, name="T")
    team.discoverable = True
    await db.commit()
    a = await A.load_team_access(db, team, None)
    assert not a.signed_in and A.may_see_public_page(a) and not A.may_see_directory(a)


# =============================================================================
# ACCOUNTS
# =============================================================================

@pytest.mark.asyncio
async def test_deleted_account_leaves_a_record_and_no_access_for_a_reused_id(db, owner, other):
    from app.teams.accounts import unlink_deleted_account
    other.name = "Dana Whitfield"
    team = await create_team(db, owner, name="T")
    m = await _member(db, team, other, grants=[("team_admin", None, False, False)])
    await db.commit()
    await unlink_deleted_account(db, other, owner)
    await db.commit()
    await db.refresh(m)
    assert m.user_id is None
    profile = (await db.execute(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == m.id))).scalar_one()
    assert (profile.first_name, profile.last_name, profile.callsign) == ("Dana", "Whitfield", "KC1OTH")
    assert profile.email_mode == "own" and profile.email == "other@test.com"
    # Same id, new person: no membership, no grant.
    assert (await A.load_team_access(db, team, other)).membership_id is None


@pytest.mark.asyncio
async def test_merge_keeps_both_records_when_both_accounts_are_on_a_team(db, prod_db, owner, other, admin):
    from app.services.account_merge import merge_accounts
    team = await create_team(db, owner, name="T")
    kept = await _member(db, team, other)
    second = await _user(db, "second@test.com", None)
    dup = await _member(db, team, second, grants=[("roster_manager", None, False, False)])
    await db.commit()
    # The merge runs in a session set up like production's (no autoflush), so
    # the unlink and grant revokes must be flushed before the merge's bulk
    # UPDATE and DELETE statements run.
    source, target = await prod_db.get(User, second.id), await prod_db.get(User, other.id)
    await merge_accounts(prod_db, source, target)
    await prod_db.commit()
    rows = (await prod_db.execute(select(TeamMembership).where(TeamMembership.team_id == team.id))).scalars().all()
    by_id = {r.id: r for r in rows}
    assert by_id[kept.id].user_id == other.id
    assert by_id[dup.id].user_id is None  # kept as a record, not deleted
    live = await prod_db.scalar(select(TeamGrant.id).where(TeamGrant.membership_id == dup.id,
                                                           TeamGrant.revoked_at.is_(None)))
    assert live is None


def test_scoped_manager_reads_own_self_service_fields():
    manager = acc(stage="active", membership_id=50, roster_units=frozenset({1}))
    assert A.member_read_groups(manager, target(unit_ids=frozenset({2}))) == A.SELF_GROUPS


@pytest.mark.asyncio
@pytest.mark.parametrize("child_first", [False, True])
async def test_overlapping_unit_grants_cover_grandchildren(db, owner, child_first):
    team = await create_team(db, owner, name="County")
    units = []
    for name in ("County", "Town", "Station"):
        unit = TeamUnit(team_id=team.id, name=name, parent_id=units[-1] if units else None, created_at=NOW)
        db.add(unit)
        await db.flush()
        units.append(unit.id)
    roots = units[:2]
    if child_first:
        roots.reverse()
    assert await A._expand_units(db, team.id, roots, {units[0]}) == set(units)


@pytest.mark.asyncio
@pytest.mark.parametrize("detach", ["delete", "merge"])
async def test_detaching_account_revokes_grants(db, owner, other, detach):
    from sqlalchemy import func
    from app.services.account_merge import merge_accounts
    from app.teams.accounts import unlink_deleted_account

    team = await create_team(db, owner, name="County")
    member = await _member(db, team, other, grants=[("team_admin", None, False, False),
                                                    ("roster_manager", None, False, False),
                                                    ("roster_manager", None, False, True)])
    await db.commit()
    if detach == "delete":
        await unlink_deleted_account(db, other, owner)
    else:
        await merge_accounts(db, other, owner)
    await db.commit()
    live_unlinked = await db.scalar(select(func.count()).select_from(TeamGrant).join(TeamMembership).where(
        TeamMembership.user_id.is_(None), TeamGrant.revoked_at.is_(None)))
    assert live_unlinked == 0
    # The two live grants are revoked and logged; the one already revoked is left alone.
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.membership_id == member.id,
                                                       TeamHistory.action == "team.grant_revoked"))).all()
    details = [json.loads(row.details) for row in rows]
    assert [(d["kind"], d["how"]) for d in details] == [("team_admin", "account_detached"),
                                                        ("roster_manager", "account_detached")]
    # Linking another account to the record later gives it nothing.
    if detach == "delete":
        newcomer = User(email="new@test.com", callsign="KC1NEW", is_active=True)
        db.add(newcomer)
        await db.flush()
        await db.refresh(member)
        member.user_id = newcomer.id
        await db.commit()
        access = await A.load_team_access(db, team, newcomer)
        assert not access.is_roster_staff


@pytest.mark.asyncio
async def test_deleting_an_account_clears_every_team_reference_before_its_id_is_reused(client, db, owner, other, admin):
    """SQLite here enforces no foreign key and reuses a deleted account's id
    (no AUTOINCREMENT), so every team column naming the account is cleared
    on delete, or the next account with that id would show as the one who
    gave a permission, confirmed a record, and so on (finding 18)."""
    from sqlalchemy import text
    from app.database import Base
    from app.models import TeamChangeRequest
    from tests.conftest import auth_headers

    team = await create_team(db, other, name="T")  # other: creator, administrator, grantor
    owner_member = await _member(db, team, owner)
    other_member = await db.scalar(select(TeamMembership).where(TeamMembership.user_id == other.id))
    db.add(TeamGrant(membership_id=owner_member.id, kind="team_admin", granted_at=NOW, granted_by_id=other.id))
    owner_member.last_confirmed_by_id = other.id
    db.add(TeamChangeRequest(membership_id=owner_member.id, field="title", proposed='"EC"', status="declined",
                             requested_at=NOW, requested_by_id=owner.id, decided_by_id=other.id))
    await db.commit()
    gone_id = other.id

    response = await client.delete(f"/api/users/{gone_id}", headers=auth_headers(admin))
    assert response.status_code == 204, response.text

    # No team column still names the deleted id.
    for table in Base.metadata.sorted_tables:
        if table.name not in ("teams", "library_references") and not table.name.startswith("team_"):
            continue
        for column in table.columns:
            if any(fk.column.table.name == "users" for fk in column.foreign_keys):
                found = await db.scalar(text(f"SELECT COUNT(*) FROM {table.name} WHERE {column.name} = :id"),
                                        {"id": gone_id})
                assert found == 0, (table.name, column.name)
    # The history keeps its own label for who did what.
    labels = (await db.scalars(select(TeamHistory.actor_label).where(TeamHistory.team_id == team.id))).all()
    assert "KC1OTH" in labels

    # A new account given the same id inherits nothing and is shown as nobody.
    newcomer = User(id=gone_id, email="newcomer@test.com", callsign="KC1NEW", is_active=True)
    db.add(newcomer)
    await db.commit()
    grants = (await client.get(f"/api/teams/{team.id}/grants", headers=auth_headers(owner))).json()
    assert grants and all(g["granted_by"] != "KC1NEW" and g["granted_by_id"] != gone_id for g in grants)
    await db.refresh(other_member)
    assert other_member.user_id is None  # the record stayed, with no account


@pytest.mark.asyncio
@pytest.mark.parametrize("name,label", [("Dana Whitfield", "Dana Whitfield"), (None, "An account without a callsign")])
async def test_team_history_never_names_an_account_by_its_email(client, db, owner, name, label):
    """An unlicensed member (no callsign) is named by their name, else a
    plain phrase, in the team's history and its list of permissions, never by
    their sign-in address (finding 19)."""
    from tests.conftest import auth_headers

    unlicensed = User(email="dana@example.test", callsign=None, name=name, is_active=True)
    db.add(unlicensed)
    await db.flush()
    team = await create_team(db, unlicensed, name="T")
    member = await db.scalar(select(TeamMembership).where(TeamMembership.user_id == unlicensed.id))
    await _member(db, team, owner)
    await db.commit()

    confirmed = await client.post(f"/api/teams/{team.id}/members/{member.id}/confirm",
                                  headers=auth_headers(unlicensed), json={"version": member.version})
    assert confirmed.status_code == 200, confirmed.text
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.team_id == team.id)
                             .execution_options(populate_existing=True))).all()
    assert {row.actor_label for row in rows} == {label}
    assert not any("dana@example.test" in (row.details or "") for row in rows)
    grants = (await client.get(f"/api/teams/{team.id}/grants", headers=auth_headers(unlicensed))).json()
    assert {g["granted_by"] for g in grants} == {label}
