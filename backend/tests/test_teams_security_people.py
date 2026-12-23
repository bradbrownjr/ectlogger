"""The people half of the Teams security review (December 2026). Each finding
has the request that must be refused, or the value that must not be sent, and
a control showing the ordinary use still works. The number in a test's name
is the finding's.

Synthetic data only: example.com and example.org addresses, 555-01xx numbers.
"""
import json
import time
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app import schemas as S
from app.models import (
    AuditEvent, TeamApplication, TeamCustomField, TeamGrant, TeamHistory, TeamMemberProfile, TeamMembership,
    TeamPolicySetting, TeamUnit, TeamUnitAssignment, User, UserEmail, UserRole,
)
from app.teams import access as A
from app.teams.constants import APPLICATIONS_PER_DAY, MAX_UNIT_NUMBER
from app.teams.service import create_team
from tests import test_teams_custody as custody, test_teams_import as I, test_teams_library as L
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
ABOUT = {"state": "answered", "values": {"first_name": "Sam", "interests": "Nets"}}


# ========== HELPERS ==========

async def make(db, key, role=UserRole.USER, **extra):
    user = User(email=f"{key}@example.com", callsign=f"N1{key.upper()[:6]}", name=key.title(), role=role,
                is_active=True, schedule_age_bypass=True, **extra)
    db.add(user)
    await db.flush()
    return user


async def member(db, team, user, stage="active", unit=None, grant=None, **profile):
    row = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, stage_changed_at=NOW,
                         created_at=NOW)
    db.add(row)
    await db.flush()
    profile.setdefault("email_mode", "account" if user else "own")
    db.add(TeamMemberProfile(membership_id=row.id, **profile))
    if unit is not None:
        db.add(TeamUnitAssignment(membership_id=row.id, unit_id=unit.id, created_at=NOW))
    if grant:
        db.add(TeamGrant(membership_id=row.id, kind=grant, unit_id=unit.id if unit and grant == "roster_manager" else None,
                         granted_at=NOW))
    await db.flush()
    return row


class World:
    pass


@pytest.fixture
async def w(db, client):
    """A team with its owner, a second administrator, a roster manager over the
    whole team and one over a unit, an ordinary member and somebody outside."""
    w = World()
    w.db, w.client = db, client
    w.u = {k: await make(db, k) for k in ("owner", "second", "unitmgr", "wholerm", "plain", "outsider")}
    w.team = await create_team(db, w.u["owner"], name="County")
    w.team.discoverable = True
    unit = TeamUnit(team_id=w.team.id, name="Shelters", level=0, sort_order=0, created_at=NOW)
    db.add(unit)
    await db.flush()
    w.m = {
        "owner": await db.scalar(select(TeamMembership).where(TeamMembership.user_id == w.u["owner"].id)),
        "second": await member(db, w.team, w.u["second"], unit=unit, grant="team_admin"),
        "unitmgr": await member(db, w.team, w.u["unitmgr"], unit=unit, grant="roster_manager"),
        "wholerm": await member(db, w.team, w.u["wholerm"], grant="roster_manager"),
        "plain": await member(db, w.team, w.u["plain"], unit=unit),
    }
    await db.commit()
    w.T = w.team.id
    w.m = {k: row.id for k, row in w.m.items()}
    return w


async def ask(w, method, path, who, body=None):
    user = w.u[who] if isinstance(who, str) else who
    kwargs = {"headers": auth_headers(user)} if user else {}
    if body is not None:
        kwargs["json"] = body
    return await w.client.request(method, "/api/teams" + path, **kwargs)


async def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


async def read(w, key, who):
    return await ok(await ask(w, "GET", f"/{w.T}/members/{w.m[key]}", who))


async def stage(w, key, who, to, **extra):
    version = (await read(w, key, who))["version"]
    return await ask(w, "PATCH", f"/{w.T}/members/{w.m[key]}/membership", who, {"version": version, "stage": to, **extra})


async def apply(w, who="outsider", contact=None, status=201):
    answers = {"about": ABOUT, **({"contact": contact} if contact else {})}
    return await ok(await ask(w, "POST", f"/{w.T}/applications", who,
                              {"submit": True, "data_use_accepted": True, "answers": answers}), status)


async def approve(w, application, who, stage="active", **extra):
    return await ask(w, "POST", f"/{w.T}/applications/{application['id']}/approve", who,
                     {"version": application["version"], "next_step": "meeting", "stage": stage, **extra})


async def grants(w, key):
    return set(await w.db.scalars(select(TeamGrant.kind).where(
        TeamGrant.membership_id == w.m[key], TeamGrant.revoked_at.is_(None))))


# ========== A1, C5: STAGES THAT SWITCH PERMISSIONS ON OR OFF ==========

async def test_a1_a_roster_manager_cannot_switch_somebodys_permissions(w):
    # Off: the unit's manager moves an administrator out of the teammate stages.
    refused = await stage(w, "second", "unitmgr", "interested")
    assert refused.status_code == 403 and refused.json()["detail"] == A.STAGE_NEEDS_ADMIN
    assert (await ask(w, "GET", f"/{w.T}/grants", "second")).status_code == 200
    assert (await read(w, "second", "unitmgr"))["actions"]["stage_needs_admin"] is True
    # Between teammate stages nothing is switched, and a record without a permission is theirs to change.
    assert (await stage(w, "second", "unitmgr", "reserve")).status_code == 200
    assert "stage_needs_admin" not in (await read(w, "plain", "unitmgr"))["actions"]
    assert (await stage(w, "plain", "unitmgr", "interested")).status_code == 200
    # An administrator may, and only an administrator may switch them on again.
    assert "stage_needs_admin" not in (await read(w, "second", "owner"))["actions"]
    assert (await stage(w, "second", "owner", "interested")).status_code == 200
    assert (await stage(w, "second", "unitmgr", "active")).status_code == 403
    assert (await stage(w, "second", "owner", "active")).status_code == 200


async def test_a1_approving_an_application_follows_the_same_rule(w):
    await ok(await stage(w, "second", "owner", "external"))
    application = await apply(w, "second")
    refused = await approve(w, application, "wholerm")
    assert refused.status_code == 403 and refused.json()["detail"] == A.STAGE_NEEDS_ADMIN
    row = await w.db.scalar(select(TeamApplication).where(TeamApplication.id == application["id"]))
    assert row.status == "pending"
    # An approval that switches nothing, and the administrator's own.
    other = await apply(w)
    assert (await approve(w, other, "wholerm")).status_code == 200
    assert (await approve(w, application, "owner")).status_code == 200
    assert (await ask(w, "GET", f"/{w.T}/grants", "second")).status_code == 200


async def test_a1_linking_an_account_to_a_record_with_permissions(w):
    held = await member(w.db, w.team, None, grant="team_admin", first_name="Sam")
    bare = await member(w.db, w.team, None, first_name="Sam")
    await w.db.commit()
    application = await apply(w)
    refused = await approve(w, application, "wholerm", link_membership_id=held.id)
    assert refused.status_code == 403 and refused.json()["detail"] == A.STAGE_NEEDS_ADMIN
    assert (await approve(w, application, "wholerm", link_membership_id=bare.id)).status_code == 200


@pytest.fixture
async def imports(w):
    """A former administrator whose permission is waiting, and a member without one."""
    w.u["exadmin"], w.u["bea"] = await make(w.db, "exadmin"), await make(w.db, "bea")
    w.m["exadmin"] = (await member(w.db, w.team, w.u["exadmin"], stage="interested", grant="team_admin")).id
    w.m["bea"] = (await member(w.db, w.team, w.u["bea"], stage="interested")).id
    await w.db.commit()
    return w


async def stage_import(w, who):
    """Both people set to Active in one file, each row matched to its record."""
    batch = await I.mapped(w.client, w.team, w.u[who], I.csv_bytes("Call,Stage", "N1EXADMI,Active", "N1BEA,Active"),
                           {"Call": "callsign", "Stage": "stage"}, update_policy="update",
                           value_maps={"stage": {"Active": {"stage": "active"}}})
    rows = []
    for row, key in zip(await I.rows_of(w.client, w.team, w.u[who], batch["id"]), ("exadmin", "bea")):
        batch["version"], rows[len(rows):] = (lambda body: (body["version"], [body["row"]]))(await ok(await ask(
            w, "PUT", f"/{w.T}/imports/{batch['id']}/rows/{row['id']}", who,
            {"version": batch["version"], "decision": "accept", "match_membership_id": w.m[key]})))
    return batch, rows


async def test_a1_an_import_blocks_the_row_at_preview(imports):
    w = imports
    batch, rows = await stage_import(w, "wholerm")
    assert [row["outcome"] for row in rows] == ["error", "update"]
    assert rows[0]["messages"] == [{"column": "Stage", "text": A.STAGE_NEEDS_ADMIN}]
    done = await I.commit(w.client, w.team, w.u["wholerm"], batch)
    assert done["counts"] == {"rows": 2, "error": 1, "updated": 1}
    assert (await read(w, "exadmin", "owner"))["stage"] == "interested"
    assert (await read(w, "bea", "owner"))["stage"] == "active"
    # The administrator's own import may.
    batch, rows = await stage_import(w, "owner")
    assert rows[0]["outcome"] == "update"


async def test_a1_undoing_an_import_leaves_such_a_stage_alone(imports):
    w = imports
    batch, _ = await stage_import(w, "owner")
    done = await I.commit(w.client, w.team, w.u["owner"], batch)
    undone = await ask(w, "POST", f"/{w.T}/imports/{batch['id']}/reverse", "wholerm", {"version": done["version"]})
    assert undone.status_code == 200, undone.text
    assert (await read(w, "exadmin", "owner"))["stage"] == "active"
    assert (await read(w, "bea", "owner"))["stage"] == "interested"


# ========== A2: NOBODY READS WHAT STAFF WROTE ABOUT THEM ==========

async def test_a2_staff_do_not_read_their_own_staff_note(w):
    note = f"/{w.T}/members/{w.m['unitmgr']}/staff-note"
    saved = await ok(await ask(w, "PATCH", note, "owner", {"version": 1, "staff_note": "PRIVATE-ABOUT-YOU"}))
    await ok(await ask(w, "POST", f"/{w.T}/members/{w.m['unitmgr']}/follow-ups", "owner",
                       {"version": saved["version"], "method": "phone", "outcome": "no_answer", "note": "FU-NOTE"}), 201)
    own = await ask(w, "GET", f"/{w.T}/members/{w.m['unitmgr']}", "unitmgr")
    assert "PRIVATE-ABOUT-YOU" not in own.text and "FU-NOTE" not in own.text
    assert not {"staff_note", "historical_disposition", "follow_ups"} & own.json().keys()
    assert "restricted" not in own.json()["write_groups"]
    assert "PRIVATE-ABOUT-YOU" not in (await ask(w, "GET", f"/{w.T}/roster", "unitmgr")).text
    version = own.json()["version"]
    assert (await ask(w, "PATCH", note, "unitmgr", {"version": version, "staff_note": "Fine"})).status_code == 403
    # Other staff read it, and the same person still writes a note on somebody else.
    theirs = await read(w, "unitmgr", "wholerm")
    assert theirs["staff_note"] == "PRIVATE-ABOUT-YOU" and theirs["follow_ups"][0]["note"] == "FU-NOTE"
    assert (await ask(w, "PATCH", f"/{w.T}/members/{w.m['plain']}/staff-note", "unitmgr",
                      {"version": 1, "staff_note": "Has a trailer"})).status_code == 200


async def test_a2_a_sole_administrator_is_no_exception(w):
    solo = await create_team(w.db, w.u["outsider"], name="Solo")
    await w.db.commit()
    mine = await w.db.scalar(select(TeamMembership.id).where(TeamMembership.team_id == solo.id))
    path = f"/{solo.id}/members/{mine}"
    assert "staff_note" not in await ok(await ask(w, "GET", path, "outsider"))
    assert (await ask(w, "PATCH", path + "/staff-note", "outsider", {"version": 1, "staff_note": "Me"})).status_code == 403


async def test_a2_an_import_neither_shows_nor_writes_it(w):
    """Another leader's file holds a note about the reader."""
    await ok(await ask(w, "PATCH", f"/{w.T}/members/{w.m['wholerm']}/staff-note", "owner",
                       {"version": 1, "staff_note": "OLD-NOTE"}))
    batch = await I.mapped(w.client, w.team, w.u["owner"], I.csv_bytes("Call,Note", "N1WHOLER,NEW-NOTE", "N1PLAIN,Peer note"),
                           {"Call": "callsign", "Note": "staff_note"}, update_policy="update")
    path = f"/{w.T}/imports/{batch['id']}"
    # Not matched yet, only suggested.
    assert "NEW-NOTE" not in (await ask(w, "GET", path + "/rows", "wholerm")).text
    for row, key in zip(await I.rows_of(w.client, w.team, w.u["owner"], batch["id"]), ("wholerm", "plain")):
        batch["version"] = (await ok(await ask(w, "PUT", f"{path}/rows/{row['id']}", "owner", {
            "version": batch["version"], "decision": "accept", "match_membership_id": w.m[key]})))["version"]
    seen = [await ask(w, "GET", path + "/rows", "wholerm"), await ask(w, "GET", path, "wholerm")]
    assert all("NEW-NOTE" not in r.text and "OLD-NOTE" not in r.text for r in seen)
    assert "Peer note" in seen[0].text and "NEW-NOTE" in (await ask(w, "GET", path + "/rows", "owner")).text
    # Committed by the person it is about: their own note stays as it was, the other row applies.
    await I.commit(w.client, w.team, w.u["wholerm"], batch)
    assert "NEW-NOTE" not in (await ask(w, "GET", path + "/rows", "wholerm")).text
    assert (await read(w, "wholerm", "owner"))["staff_note"] == "OLD-NOTE"
    assert (await read(w, "plain", "owner"))["staff_note"] == "Peer note"


# ========== A3: THE SIGN-IN ADDRESS IS THE MEMBER'S TO SHARE ==========

async def test_a3_only_the_member_can_have_the_team_use_their_sign_in_address(w):
    profile = await w.db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == w.m["plain"]))
    profile.email_mode, profile.email = "own", "alias@example.org"
    await w.db.commit()
    path = f"/{w.T}/members/{w.m['plain']}/profile"
    refused = await ask(w, "PATCH", path, "unitmgr", {"version": 1, "email_mode": "account"})
    assert refused.status_code == 403 and "plain@example.com" not in refused.text
    before = await read(w, "plain", "unitmgr")
    assert before["email"] == "alias@example.org" and "use_account_email" not in before["actions"]
    # Staff still correct the team's address; the member may choose the sign-in one.
    staff = await ok(await ask(w, "PATCH", path, "unitmgr", {"version": 1, "email": "new@example.org"}))
    assert staff["email"] == "new@example.org"
    mine = await read(w, "plain", "plain")
    assert mine["actions"]["use_account_email"] is True
    after = await ok(await ask(w, "PATCH", path, "plain", {"version": mine["profile_version"], "email_mode": "account"}))
    assert after["email"] == "plain@example.com"


@pytest.mark.parametrize("contact, shown", [
    ({"state": "private"}, None),
    ({"state": "skipped"}, None),
    ({"state": "answered", "values": {"phone": "207-555-0142"}}, None),
    ({"state": "answered", "values": {"email": "home@example.org"}}, "home@example.org"),
    ({"state": "answered", "values": {"email": "Outsider@example.com"}}, "outsider@example.com"),
])
async def test_a3_approving_shows_only_the_address_the_applicant_gave(w, contact, shown):
    application = await apply(w, contact=contact)
    made = await ok(await approve(w, application, "wholerm"))
    record = await ask(w, "GET", f"/{w.T}/members/{made['membership_id']}", "wholerm")
    assert record.json()["email"] == shown
    if shown != "outsider@example.com":
        assert "outsider@example.com" not in record.text and record.json()["email_mode"] == "own"


async def test_a3_linking_an_account_keeps_the_address_staff_had(w):
    """An invite answered with a backup address: staff knew that one, not the sign-in address."""
    from app.models import TeamMemberInvite
    from app.routers.teams_claims import _link
    w.db.add(UserEmail(user_id=w.u["outsider"].id, email="backup@example.org"))
    seen = {}
    for address in ("backup@example.org", "Outsider@example.com"):
        row = await member(w.db, w.team, None, first_name="Sam", email=address)
        invite = TeamMemberInvite(membership_id=row.id, email=address.lower(), token_hash=address.ljust(64, "x")[:64],
                                  sent_at=NOW, expires_at=NOW + timedelta(days=7), sent_by_id=w.u["owner"].id)
        w.db.add(invite)
        await w.db.flush()
        profile = await w.db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == row.id))
        _link(w.db, row, profile, invite, w.u["outsider"], w.u["outsider"], "invite")
        seen[address] = profile.email_mode, profile.email
        row.user_id = None  # one record per account on a team
        await w.db.flush()
    assert seen["backup@example.org"] == ("own", "backup@example.org")
    assert seen["Outsider@example.com"][0] == "account"


# ========== A4: APPLICATIONS PER DAY ==========

async def test_a4_a_few_applications_a_day(w, monkeypatch):
    import app.routers.teams_applications as routes
    sent = []

    async def notice(address, team, kind, **kwargs):
        sent.append(address)

    monkeypatch.setattr(routes, "send_application_notice", notice)
    body = {"submit": True, "data_use_accepted": True, "answers": {"about": ABOUT}}
    mine = f"/{w.T}/applications/mine"
    for _ in range(APPLICATIONS_PER_DAY):
        made = await ok(await ask(w, "POST", f"/{w.T}/applications", "outsider", body), 201)
        await ok(await ask(w, "POST", mine + "/withdraw", "outsider", {"version": made["version"]}))
    told = len(sent)
    refused = await ask(w, "POST", f"/{w.T}/applications", "outsider", body)
    assert refused.status_code == 429 and "Try again tomorrow" in refused.json()["detail"]
    # A draft is still theirs to write; both ways of sending it are held to the same count.
    draft = await ok(await ask(w, "POST", f"/{w.T}/applications", "outsider", {"answers": {"about": ABOUT}}), 201)
    send = {"version": draft["version"], "data_use_accepted": True}
    assert (await ask(w, "POST", mine + "/submit", "outsider", send)).status_code == 429
    assert (await ask(w, "PATCH", mine, "outsider", {**send, "submit": True})).status_code == 429
    assert len(sent) == told
    # Somebody else, and the same person a day later.
    newcomer = await make(w.db, "newcomer")
    await w.db.commit()
    await ok(await ask(w, "POST", f"/{w.T}/applications", newcomer, body), 201)
    for row in await w.db.scalars(select(TeamApplication).where(TeamApplication.submitted_at.is_not(None))):
        row.submitted_at = NOW - timedelta(days=1, minutes=5)
    await w.db.commit()
    await ok(await ask(w, "POST", mine + "/submit", "outsider", send))


# ========== A5: CLEARING CONTACT DETAILS ==========

async def test_a5_clearing_contact_details_clears_the_application(w):
    given = {"state": "answered", "values": {"email": "home@example.org", "phone": "207-555-0142"}}
    application = await apply(w, contact=given)
    keeps = await apply(w, await _extra(w, "keeps"), contact=given)
    made = await ok(await approve(w, application, "owner"))
    w.m["new"] = made["membership_id"]
    await ok(await stage(w, "new", "owner", "historical", historical_disposition="left", historical_on="2026-12-01"))
    left = await read(w, "new", "owner")
    assert left["actions"]["clear_contact"] is True
    cleared = await ok(await ask(w, "POST", f"/{w.T}/members/{w.m['new']}/clear-contact", "owner", {"version": left["version"]}))
    assert "clear_contact" not in cleared["actions"]
    answers = (await ok(await ask(w, "GET", f"/{w.T}/applications/{application['id']}", "wholerm")))["answers"]
    assert answers["contact"]["values"] == {} and answers["about"]["values"]["first_name"] == "Sam"
    stored = dict((await w.db.execute(select(TeamApplication.id, TeamApplication.answers))).all())
    assert "0142" not in stored[application["id"]] and "0142" in stored[keeps["id"]]


async def test_a5_a_contact_answer_alone_is_something_left_to_clear(w):
    from app.teams.retention import clear_contact_details
    application = await apply(w, contact={"state": "answered", "values": {"phone": "207-555-0142"}})
    made = await ok(await approve(w, application, "owner"))
    row = await w.db.get(TeamMembership, made["membership_id"])
    profile = await w.db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == row.id))
    row.stage, profile.phone_cell, profile.phone_home, profile.email = "historical", None, None, None
    await w.db.commit()
    assert await clear_contact_details(w.db, row, profile, w.u["owner"], how="staff") is True
    await w.db.commit()
    assert await clear_contact_details(w.db, row, profile, w.u["owner"], how="staff") is False


async def _extra(w, key):
    user = await make(w.db, key)
    await w.db.commit()
    return user


# ========== A6: ADMINISTRATOR NOTICES ==========

async def test_a6_an_administrators_mail_cannot_be_redirected(w, monkeypatch):
    import app.routers.teams_applications as routes
    sent = []

    async def notice(address, team, kind, **kwargs):
        sent.append(address)

    monkeypatch.setattr(routes, "send_application_notice", notice)
    await ok(await ask(w, "PATCH", f"/{w.T}/members/{w.m['second']}/profile", "unitmgr",
                       {"version": 1, "email_mode": "own", "email": "mine@example.org"}))
    await apply(w)
    assert "mine@example.org" not in sent and "second@example.com" in sent
    # An address of their own is used.
    w.db.add(UserEmail(user_id=w.u["second"].id, email="mine@example.org"))
    await w.db.commit()
    sent.clear()
    await apply(w, await _extra(w, "another"))
    assert "mine@example.org" in sent and "second@example.com" not in sent


# ========== A7: A SECTION'S LINKS ==========

async def test_a7_section_members_see_only_links_they_may_open(w):
    boss, trainee = await make(w.db, "boss"), await make(w.db, "trainee")
    section = await create_team(w.db, boss, name="Section", kind="section")
    section.discoverable = True
    await member(w.db, section, trainee, stage="trainee")
    open_team = await create_team(w.db, w.u["outsider"], name="Open County")
    open_team.discoverable = True
    w.team.discoverable = False
    await w.db.commit()
    links = f"/{section.id}/section-links"

    async def names(who):
        return [row["name"] for row in await ok(await ask(w, "GET", links, who))]

    for team, who in ((w.T, "owner"), (open_team.id, "outsider")):
        await ok(await ask(w, "POST", f"/{team}/section-link", who, {"section_team_id": section.id}), 201)
    assert await names(trainee) == [] and await names(boss) == ["County", "Open County"]
    for row in await ok(await ask(w, "GET", links, boss)):
        await ok(await ask(w, "POST", f"/{section.id}/section-links/{row['id']}/accept", boss, {"version": row["version"]}))
    assert await names(trainee) == ["Open County"] and await names(boss) == ["County", "Open County"]


# ========== A8: MERGING ACCOUNTS ==========

@pytest.mark.parametrize("kept_stage, moved", [("active", True), ("interested", False)])
async def test_a8_a_merge_keeps_what_the_person_could_do(db, prod_db, kept_stage, moved):
    from app.services.account_merge import merge_accounts
    old, new = await make(db, "olda"), await make(db, "newa")
    team = await create_team(db, old, name="Solo")
    kept = await member(db, team, new, stage=kept_stage, grant="library_editor")
    source = await db.scalar(select(TeamMembership.id).where(TeamMembership.user_id == old.id))
    db.add(TeamGrant(membership_id=source, kind="library_editor", granted_at=NOW))
    await db.commit()
    await merge_accounts(prod_db, await prod_db.get(User, old.id), await prod_db.get(User, new.id))
    await prod_db.commit()
    live = (await db.execute(select(TeamGrant.membership_id, TeamGrant.kind).where(TeamGrant.revoked_at.is_(None)))).all()
    # library_editor is on both, so it is not given twice.
    assert sorted(live) == [(kept.id, kind) for kind in (["library_editor", "team_admin"] if moved else ["library_editor"])]
    given = [json.loads(row) for row in await db.scalars(select(TeamHistory.details).where(
        TeamHistory.action == "team.grant_given", TeamHistory.membership_id == kept.id))]
    assert [(d["kind"], d["how"]) for d in given] == ([("team_admin", "account_merged")] if moved else [])


# ========== A9: SUPPORT ACCESS TO TEAM FIELDS ==========

async def test_a9_reading_the_team_fields_through_admin_mode_is_logged(w):
    site_admin = await make(w.db, "siteadm", role=UserRole.ADMIN, mfa_enabled=True)
    await member(w.db, w.team, site_admin, stage="interested")
    w.db.add(TeamCustomField(team_id=w.T, key="secret", label="Staff only", kind="text", choices="[]", audience="staff",
                             editors="staff", exportable=True, contact_detail=False, sort_order=0, created_at=NOW, version=1))
    await w.db.commit()

    async def logged():
        return await w.db.scalar(select(func.count(AuditEvent.id)).where(AuditEvent.action == "team.support_read"))

    await ok(await ask(w, "GET", f"/{w.T}/custom-fields", "owner"))
    assert await logged() == 0
    assert [f["label"] for f in await ok(await ask(w, "GET", f"/{w.T}/custom-fields", site_admin))] == ["Staff only"]
    assert await logged() == 1


# ========== A10, A11, A12: WHAT A FIELD ACCEPTS ==========

@pytest.mark.parametrize("schema, field, extra", [
    (S.TeamProfileUpdate, "skills", {"version": 1}),
    (S.TeamProfileUpdate, "other_memberships", {"version": 1}),
    (S.TeamProfileUpdate, "address", {"version": 1}),
    (S.TeamProfileUpdate, "staff_note", {"version": 1}),
    (S.TeamNoteUpdate, "staff_note", {"version": 1}),
    (S.TeamChangeCreate, "note", {"field": "stage", "proposed": "reserve"}),
    (S.TeamApplicationDecline, "note", {"version": 1}),
    (S.TeamCreate, "description", {"name": "County"}),
    (S.TeamUpdate, "description", {"version": 1, "name": "County"}),
])
async def test_a10_long_text_has_a_limit(schema, field, extra):
    with pytest.raises(ValidationError) as caught:
        schema(**extra, **{field: "x" * 4001})
    assert caught.value.errors()[0]["type"] == "string_too_long"
    assert len(getattr(schema(**extra, **{field: "x" * 4000}), field)) == 4000


async def test_a11_a_unit_number_has_a_ceiling(w):
    path = f"/{w.T}/members/{w.m['plain']}/unit-number"
    for number in (MAX_UNIT_NUMBER + 1, 2 ** 63 - 1):
        assert (await ask(w, "POST", path, "unitmgr", {"version": 1, "number": number})).status_code == 422
        asked = await ask(w, "POST", f"/{w.T}/members/{w.m['plain']}/change-requests", "plain",
                          {"field": "unit_number", "proposed": number})
        assert asked.status_code in (400, 422)
        assert (await ask(w, "PUT", f"/{w.T}/settings/unit_number_start", "owner",
                          {"value": number, "version": 0})).status_code in (400, 422)
    # The last number is a number; the one after it is not made up.
    assert (await ask(w, "POST", path, "unitmgr", {"version": 1, "number": MAX_UNIT_NUMBER})).status_code == 200
    following = await ask(w, "POST", f"/{w.T}/members/{w.m['second']}/unit-number", "owner", {"version": 1})
    assert following.status_code == 409 and "Enter the number" in following.json()["detail"]


async def test_a11_an_import_holds_the_same_ceiling(w):
    batch = await I.mapped(w.client, w.team, w.u["owner"],
                           I.csv_bytes("First,Number", f"Over,{MAX_UNIT_NUMBER + 1}", f"Last,{MAX_UNIT_NUMBER}"),
                           {"First": "first_name", "Number": "unit_number"})
    rows = await I.rows_of(w.client, w.team, w.u["owner"], batch["id"])
    assert [row["outcome"] for row in rows] == ["error", "create"]
    assert rows[0]["messages"][0]["text"] == "Enter a whole number from 1 to 999999."


@pytest.mark.parametrize("name", ["County\nReply-To: evil@example.org", "County\rBcc: x", "A\tB", "A\x00B", "A\u2028B"])
async def test_a12_a_team_name_is_one_line(w, name):
    assert (await ask(w, "POST", "", "outsider", {"name": name})).status_code == 422


async def test_a12_an_ordinary_name_and_a_subject_on_one_line(w):
    from app.email.base import _build_message
    made = await ok(await ask(w, "POST", "", "outsider", {"name": " York County ARES\u00ae, Éire \U0001F4FB "}), 201)
    assert made["name"] == "York County ARES\u00ae, Éire \U0001F4FB"
    message = _build_message("a@example.org", "Link your account to A\r\nReply-To: evil@example.org", "<p>x</p>")
    assert message["Subject"] == "Link your account to A Reply-To: evil@example.org" and "evil" not in (message["Reply-To"] or "")


# ========== A13: CHANGE REQUEST IDS ==========

async def test_a13_a_change_request_id_says_nothing_about_itself(w):
    peer = await _extra(w, "peer")
    await member(w.db, w.team, peer)
    await w.db.commit()
    base = f"/{w.T}/members/{w.m['plain']}/change-requests/"
    made = await ok(await ask(w, "POST", base.rstrip("/"), "plain", {"field": "stage", "proposed": "reserve"}), 201)
    real, missing = [await ask(w, "POST", f"{base}{i}/withdraw", peer) for i in (made["id"], 9999)]
    assert (real.status_code, real.text) == (missing.status_code, missing.text) and real.status_code in (403, 404)
    assert (await ask(w, "POST", f"{base}{made['id']}/withdraw", "plain")).status_code == 200


# ========== C2: THE GUIDE'S ADDRESS CHECK ==========

async def test_c2_a_long_line_is_checked_in_time():
    from app.teams.guides import EMAIL
    for line in ("a" * 100_000, "a.b" * 33_000, "@" * 100_000, "a@" * 50_000, "a@" + "b-" * 50_000, "a@" + "b" * 100_000):
        started = time.perf_counter()
        assert EMAIL.search(line) is None
        assert time.perf_counter() - started < 0.5, line[:6]
    for line in ("Write to dana@example.org for the key", "x.y+z@mail.example.co.uk", "a" * 100_000 + " me@example.org"):
        assert EMAIL.search(line)


# ========== C3: A LIBRARY ITEM'S OWNER ==========

async def test_c3_a_new_owner_is_on_the_team_now(client, db):
    w = await L.build(db)
    item = await L.add_item(client, w, as_user="editor")
    path, version = f"/api/teams/{w.T}/library/{item['id']}", item["version"]
    unknown = await client.patch(path, headers=L.headers(w.u["editor"]), json={"version": version, "owner_membership_id": 9999})
    for key in ("interested", "historical"):
        for role in ("owner_membership_id", "deputy_membership_id"):
            refused = await client.patch(path, headers=L.headers(w.u["editor"]), json={"version": version, role: w.m[key].id})
            assert refused.status_code == unknown.status_code == 400
        assert refused.json()["detail"].replace("deputy", "owner") == unknown.json()["detail"].replace("deputy", "owner")
    done = await client.patch(path, headers=L.headers(w.u["editor"]),
                              json={"version": version, "owner_membership_id": w.m["teammate"].id})
    assert done.status_code == 200 and done.json()["owner"]["membership_id"] == w.m["teammate"].id
    # They leave: teammates no longer read the name, staff do, and the item can still be saved.
    (await db.get(TeamMembership, w.m["teammate"].id)).stage = "historical"
    await db.commit()
    assert (await client.get(path, headers=L.headers(w.u["editor"]))).json()["owner"] is None
    assert (await client.get(path, headers=L.headers(w.u["roster"]))).json()["owner"]["membership_id"] == w.m["teammate"].id
    kept = await client.patch(path, headers=L.headers(w.u["editor"]), json={
        "version": done.json()["version"], "title": "New", "owner_membership_id": w.m["teammate"].id})
    assert kept.status_code == 200, kept.text


# ========== C6: THE IMPORT'S EMAIL MATCH ==========

async def test_c6_a_guessed_sign_in_address_matches_nobody(w):
    for key, mode, address in (("hidden", "own", "team-only@example.com"), ("blank", "own", None), ("shared", "account", None)):
        await member(w.db, w.team, await make(w.db, key), email_mode=mode, email=address)
    await w.db.commit()
    guesses = ("hidden@example.com", "blank@example.com", "team-only@example.com", "shared@example.com")
    batch = await I.mapped(w.client, w.team, w.u["wholerm"],
                           I.csv_bytes("First,Last,Email", *(f"Zed{i},Nobody,{g}" for i, g in enumerate(guesses))),
                           {"First": "first_name", "Last": "last_name", "Email": "email"})
    rows = await I.rows_of(w.client, w.team, w.u["wholerm"], batch["id"])
    assert [bool(row["suggestions"]) for row in rows] == [False, False, True, True]


# ========== C7: TITLES IN THE HISTORY ==========

async def test_c7_support_history_names_no_library_item(client, db):
    w = await L.build(db)
    await L.add_item(client, w, title="STAFF-TITLE", visibility="staff")
    await L.add_item(client, w, title="DRAFT-TITLE", status="draft")
    url = f"/api/teams/{w.T}/history"
    support = await client.get(url, headers=L.headers(w.u["site_admin"]))
    admin = await client.get(url, headers=L.headers(w.u["admin"]))
    assert support.status_code == admin.status_code == 200
    assert "STAFF-TITLE" not in support.text and "DRAFT-TITLE" not in support.text
    assert "STAFF-TITLE" in admin.text and "DRAFT-TITLE" in admin.text
    assert [e["action"] for e in support.json()["entries"]] == [e["action"] for e in admin.json()["entries"]]


async def test_c7_support_history_names_no_radio_plan_or_handed_over_item(w):
    site_admin = await make(w.db, "siteadm", role=UserRole.ADMIN, mfa_enabled=True)
    for action, details in (("radio_plan.draft_saved", {"title": "PLAN-NAME", "name": "PLAN-NAME", "number": 2}),
                            ("membership.handed_over", {"count": 1, "to": "N1PLAIN", "library": [{"title": "ITEM-NAME"}]})):
        w.db.add(TeamHistory(team_id=w.T, action=action, actor_label="N1OWNER", details=json.dumps(details), created_at=NOW))
    await w.db.commit()
    support = await ask(w, "GET", f"/{w.T}/history", site_admin)
    admin = await ask(w, "GET", f"/{w.T}/history", "owner")
    assert "PLAN-NAME" not in support.text and "ITEM-NAME" not in support.text and '"count":1' in support.text
    assert "PLAN-NAME" in admin.text and "ITEM-NAME" in admin.text


# ========== C8: A DRAFT, AND A STAFF ITEM, SHOWN BY A NUMBER ==========

async def test_c8_a_reader_is_not_told_about_a_draft_or_a_staff_item(client, db):
    w = await L.build(db)
    staff = await L.add_item(client, w, title="Staff", visibility="staff")
    public = await L.add_item(client, w, title="Public", visibility="public")
    page = await L.add_item(client, w, kind="page", title="Page", body="one", url=None, visibility="public")
    old = [await L.add_item(client, w, title=f"Old {i}", status="superseded", superseded_by_id=target["id"], visibility="public")
           for i, target in enumerate((staff, public))]
    path = f"/api/teams/{w.T}/library"
    readers = (None, L.headers(w.u["teammate"]))

    async def seen(url, headers):
        return (await client.get(url, headers=headers or {})).json()

    before = [await seen(f"{path}/{page['id']}", h) for h in readers]
    saved = await client.patch(f"{path}/{page['id']}", headers=L.headers(w.u["admin"]),
                               json={"version": page["version"], "body": "two"})
    assert saved.status_code == 200 and saved.json()["version"] == page["version"] + 1
    assert [await seen(f"{path}/{page['id']}", h) for h in readers] == before
    assert all(item["version"] is None for item in before)
    for h in readers:
        by_id = {item["id"]: item["superseded_by_id"] for item in (await seen(path, h))["items"]}
        assert by_id[old[0]["id"]] is None and by_id[old[1]["id"]] == public["id"]
    editor = {i["id"]: i for i in (await seen(path, L.headers(w.u["editor"])))["items"]}
    assert editor[old[0]["id"]]["superseded_by_id"] == staff["id"]
    assert editor[page["id"]]["version"] == page["version"] + 1


async def test_c8_a_member_confirms_without_the_item_version(client, db):
    """The confirm button sends the version they read (adoption.version_id), which they are still given."""
    w = await L.build(db)
    page = await L.add_item(client, w, kind="page", title="Page", body="one", url=None, visibility="members")
    path = f"/api/teams/{w.T}/library/{page['id']}"
    asked = await client.patch(path, headers=L.headers(w.u["admin"]), json={"version": page["version"], "confirm_requested": True})
    assert asked.status_code == 200, asked.text
    item = (await client.get(path, headers=L.headers(w.u["teammate"]))).json()
    assert item["version"] is None and item["actions"]["confirm"] is True
    done = await client.post(path + "/confirm", headers=L.headers(w.u["teammate"]),
                             json={"version_id": item["adoption"]["version_id"]})
    assert done.status_code == 200, done.text


# ========== C9: NAMES ON KIT GUIDES ==========

async def test_c9_a_guide_names_people_only_with_the_directory_on(client, db):
    w = await custody.build(db)
    kit = await custody.add(client, w, name="Backpack", category="kit")
    url = f"/api/teams/{w.T}/assets/{kit['id']}/guides"

    async def go(method, path, body=None, who="admin"):
        response = await client.request(method, path, headers=custody.headers(w.u[who]), **({"json": body} if body else {}))
        assert response.status_code < 300, response.text
        return response.json()

    guide = await go("POST", url + "/write", {"title": "Field"})
    item = f"/api/teams/{w.T}/library/{guide['item_id']}"
    await go("POST", item + "/adopt", {"version": (await go("GET", item))["version"]})
    listed = (await go("GET", url))["items"][0]
    await go("POST", f"{url}/{guide['id']}/review", {"version": listed.get("version", 1)})
    await go("POST", f"{url}/{guide['id']}/reports", {"problem": "Broken"})

    async def people(who):
        reports = await go("GET", f"{url}/{guide['id']}/reports", who=who)
        rows = reports if isinstance(reports, list) else reports["items"]
        return ((await go("GET", url, who=who))["items"][0]["reviewer_callsign"],
                (await go("GET", f"{url}/{guide['id']}/print", who=who))["reviewer_callsign"], rows[0]["reported_by_id"])

    callsign = await db.scalar(select(User.callsign).where(User.id == w.u["admin"].id))
    assert await people("other") == (callsign, callsign, w.u["admin"].id)
    setting = await db.scalar(select(TeamPolicySetting).where(TeamPolicySetting.team_id == w.T,
                                                              TeamPolicySetting.key == "roster_visible_to_members"))
    if setting is None:
        db.add(TeamPolicySetting(team_id=w.T, key="roster_visible_to_members", value="false", version=1))
    else:
        setting.value = "false"
    await db.commit()
    assert await people("other") == (None, None, None)
    assert await people("admin") == (callsign, callsign, w.u["admin"].id)
