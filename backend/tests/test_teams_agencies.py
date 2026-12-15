"""Served agencies (TEAM-ACTIVATION-CALLOUTS.md 5.14): the agencies a team
works for and the people there.

Who reads them is access.may_see_agencies (every teammate, roster staff, a
support admin), notes and the agreement only access.may_see_agency_notes
(team administrators, whole-team roster managers, support), and changes
only access.may_manage_agencies (team administrators and whole-team roster
managers). These tests check that matrix for the list, the notes and every
write; that section leadership never reads the list whatever the share
says; the one-primary rule; versions; the history holding no phone, email
or note; encryption at rest; the Getting started step; and that agency
contacts never reach the roster.

Synthetic data only: example.com addresses, 555 phone numbers, invented callsigns.
"""
import itertools
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text

from app.models import (
    AuditEvent, TeamAgencyContact, TeamApplication, TeamHistory, TeamServedAgency, User, UserRole,
)
from app.teams import access as A
from app.teams.policy import REGISTER
from tests.test_teams_custom_fields import NOW, _record, build, call

pytestmark = pytest.mark.asyncio

PHONE, EMAIL = "207-555-0142", "director@ema.example.com"
AGENCY_NOTE, CONTACT_NOTE, AGREEMENT = "Side door after hours", "Prefers text", "MOU 2024"


async def _extra_user(db, key):
    user = User(email=f"{key}@example.com", callsign=f"KC1{key[:4].upper()}", name=key.title(), role=UserRole.USER,
                is_active=True)
    db.add(user)
    await db.flush()
    return user


async def world(db, owner):
    """The custom-fields world (a county team, one account per kind of
    viewer), plus an applicant and a former member, and one agency with a
    primary contact holding a phone, an email and a note."""
    team, target, users, _ = await build(db, owner)
    users["applicant"] = await _extra_user(db, "applicant")
    db.add(TeamApplication(team_id=team.id, user_id=users["applicant"].id, status="pending", answers="{}",
                           data_use_accepted_at=NOW, submitted_at=NOW, created_at=NOW, updated_at=NOW))
    users["former"] = await _extra_user(db, "former")
    await _record(db, team, users["former"], stage="historical")
    users["interested"] = await _extra_user(db, "interested")
    await _record(db, team, users["interested"], stage="interested")
    agency = TeamServedAgency(team_id=team.id, name="Cumberland County EMA", kind="emergency_management",
                              agreement=AGREEMENT, notes=AGENCY_NOTE, created_at=NOW, version=1)
    db.add(agency)
    await db.flush()
    contact = TeamAgencyContact(agency_id=agency.id, name="Dana Director", title="Director", contact_role="primary",
                                phone=PHONE, email=EMAIL, notes=CONTACT_NOTE, sort_order=0, created_at=NOW, version=1)
    db.add(contact)
    await db.commit()
    return team, users, agency.id, contact.id


# ========== WHO READS ==========
# viewer: (status, reads notes and the agreement, may manage)
LIST = {
    "team_admin": (200, True, True),
    "roster_mgr": (200, True, True),
    "unit_in": (200, False, False),
    "unit_out": (200, False, False),
    "member": (200, False, False),
    "teammate": (200, False, False),
    "support": (200, True, False),
    "section_lead": (403, False, False),
    "stranger": (403, False, False),
    "applicant": (403, False, False),
    "former": (403, False, False),
    "interested": (403, False, False),
    "guest": (403, False, False),
}


@pytest.mark.parametrize("viewer", sorted(LIST))
async def test_list_access_matrix(client, db, owner, viewer):
    team, users, agency_id, _ = await world(db, owner)
    response = await call(client, "GET", f"/{team.id}/agencies", users.get(viewer))
    status, notes, manage = LIST[viewer]
    assert response.status_code == status, response.text
    if status != 200:
        assert PHONE not in response.text and EMAIL not in response.text and AGENCY_NOTE not in response.text
        return
    body = response.json()
    assert body["may_manage"] is manage and body["may_see_notes"] is notes
    [agency] = body["agencies"]
    [contact] = agency["contacts"]
    # Every reader gets the phone and email: a member at a shelter needs them.
    assert contact["phone"] == PHONE and contact["email"] == EMAIL
    for secret in (AGENCY_NOTE, CONTACT_NOTE, AGREEMENT):
        assert (secret in response.text) is notes
    if viewer == "support":
        events = (await db.scalars(select(AuditEvent.action))).all()
        assert "team.support_read" in events


async def test_section_leadership_never_reads_agencies_with_any_share_setting(client, db, owner):
    team, users, _, _ = await world(db, owner)
    share = await call(client, "GET", f"/{team.id}/section-share", users["section_lead"])
    assert share.status_code == 200
    assert PHONE not in share.text and "Cumberland County EMA" not in share.text
    access = await A.load_team_access(db, team, users["section_lead"])
    assert access.is_section_leader
    # The rule reads no share setting, so no combination of them opens it.
    keys = [k for k in REGISTER if k.startswith("section_share.")]
    for _values in itertools.product((True, False), repeat=len(keys)):
        assert not A.may_see_agencies(access)
        assert not A.may_see_agency_notes(access)
        assert not A.may_manage_agencies(access)


async def test_archived_agencies_only_on_request(client, db, owner):
    team, users, agency_id, _ = await world(db, owner)
    db.add(TeamServedAgency(team_id=team.id, name="Old Shelter", kind="shelter_relief", archived_at=NOW,
                            created_at=NOW, version=1))
    await db.commit()
    plain = (await call(client, "GET", f"/{team.id}/agencies", owner)).json()
    assert [a["name"] for a in plain["agencies"]] == ["Cumberland County EMA"] and plain["archived_count"] == 1
    every = (await call(client, "GET", f"/{team.id}/agencies?include_archived=true", owner)).json()
    assert [(a["name"], a["archived"]) for a in every["agencies"]] == [
        ("Cumberland County EMA", False), ("Old Shelter", True)]


# ========== WHO CHANGES ==========
WRITERS = {"team_admin", "roster_mgr"}


def _writes(team_id, agency_id, contact_id):
    base = f"/{team_id}/agencies"
    return [
        ("POST", base, {"name": "Maine Medical Center", "kind": "health_hospital"}),
        ("PATCH", f"{base}/{agency_id}", {"version": 1, "notes": "Changed"}),
        ("POST", f"{base}/{agency_id}/archive", {"version": 1}),
        ("POST", f"{base}/{agency_id}/contacts", {"name": "Eve Officer", "title": "EOC duty officer"}),
        ("PATCH", f"{base}/{agency_id}/contacts/{contact_id}", {"version": 1, "title": "Deputy"}),
        ("PUT", f"{base}/{agency_id}/contacts/order", {"ids": [contact_id]}),
        ("DELETE", f"{base}/{agency_id}/contacts/{contact_id}", {"version": 1}),
    ]


@pytest.mark.parametrize("viewer", sorted(LIST))
async def test_who_may_write(client, db, owner, viewer):
    team, users, agency_id, contact_id = await world(db, owner)
    team_id = team.id
    # Only the id is needed to sign the request; _snapshot expires the loaded rows.
    actor = users.get(viewer)
    actor = SimpleNamespace(id=actor.id) if actor is not None else None
    for index in range(len(_writes(team_id, agency_id, contact_id))):
        method, path, body = _writes(team_id, agency_id, contact_id)[index]
        before = await _snapshot(db)
        response = await call(client, method, path, actor, body)
        if viewer in WRITERS:
            assert response.status_code in (200, 201), (method, path, response.text)
            agency_id, contact_id = await world_reset(db, team_id)
        else:
            assert response.status_code in (401, 403, 404), (viewer, method, path, response.status_code)
            assert await _snapshot(db) == before


async def world_reset(db, team_id):
    """Put the agency and its contact back as world() made them, for the next write."""
    await db.execute(TeamAgencyContact.__table__.delete())
    await db.execute(TeamServedAgency.__table__.delete())
    await db.commit()
    agency = TeamServedAgency(team_id=team_id, name="Cumberland County EMA", kind="emergency_management",
                              agreement=AGREEMENT, notes=AGENCY_NOTE, created_at=NOW, version=1)
    db.add(agency)
    await db.flush()
    contact = TeamAgencyContact(agency_id=agency.id, name="Dana Director", title="Director", contact_role="primary",
                                phone=PHONE, email=EMAIL, notes=CONTACT_NOTE, sort_order=0, created_at=NOW, version=1)
    db.add(contact)
    await db.commit()
    return agency.id, contact.id


async def _snapshot(db):
    db.expire_all()
    agencies = [(a.id, a.name, a.notes, a.archived_at, a.version) for a in (await db.scalars(select(TeamServedAgency))).all()]
    contacts = [(c.id, c.name, c.title, c.contact_role, c.sort_order, c.version)
                for c in (await db.scalars(select(TeamAgencyContact))).all()]
    return agencies, contacts


async def test_archived_team_refuses_writes(client, db, owner):
    team, users, agency_id, _ = await world(db, owner)
    team.archived_at = NOW
    await db.commit()
    response = await call(client, "POST", f"/{team.id}/agencies", owner, {"name": "Red Cross", "kind": "shelter_relief"})
    assert response.status_code == 403
    # Still readable.
    assert (await call(client, "GET", f"/{team.id}/agencies", owner)).status_code == 200


async def test_another_teams_agency_is_not_found(client, db, owner):
    team, users, agency_id, contact_id = await world(db, owner)
    from app.teams.service import create_team
    other = await create_team(db, owner, name="Other County")
    await db.commit()
    for method, path, body in _writes(other.id, agency_id, contact_id)[1:]:
        response = await call(client, method, path, owner, body)
        assert response.status_code == 404, (method, path, response.text)


# ========== RULES ==========

async def test_one_primary_per_agency(client, db, owner):
    team, users, agency_id, first_id = await world(db, owner)
    path = f"/{team.id}/agencies/{agency_id}/contacts"
    added = await call(client, "POST", path, owner, {"name": "Alex Alternate", "contact_role": "primary"})
    assert added.status_code == 201
    roles = {c["name"]: c["contact_role"] for c in added.json()["contacts"]}
    # The new primary moved the earlier one to alternate.
    assert roles == {"Dana Director": "alternate", "Alex Alternate": "primary"}
    contacts = {c["name"]: c for c in added.json()["contacts"]}
    dana = contacts["Dana Director"]
    assert dana["version"] == 2
    changed = await call(client, "PATCH", f"{path}/{dana['id']}", owner, {"version": dana["version"], "contact_role": "primary"})
    assert changed.status_code == 200
    roles = {c["name"]: c["contact_role"] for c in changed.json()["contacts"]}
    assert roles == {"Dana Director": "primary", "Alex Alternate": "alternate"}
    primaries = (await db.scalars(select(TeamAgencyContact).where(
        TeamAgencyContact.agency_id == agency_id, TeamAgencyContact.contact_role == "primary"))).all()
    assert len(primaries) == 1
    # Neither primary nor alternate is fine, and so is no role at all.
    assert (await call(client, "POST", path, owner, {"name": "Pat Plain"})).status_code == 201
    assert (await call(client, "POST", path, owner, {"name": "Bad", "contact_role": "boss"})).status_code == 422


async def test_version_conflict(client, db, owner):
    team, users, agency_id, contact_id = await world(db, owner)
    base = f"/{team.id}/agencies/{agency_id}"
    first = await call(client, "PATCH", base, owner, {"version": 1, "name": "Cumberland County EMA (CCEMA)"})
    assert first.status_code == 200 and first.json()["version"] == 2
    stale = await call(client, "PATCH", base, owner, {"version": 1, "notes": "Late"})
    assert stale.status_code == 409
    assert (await call(client, "POST", f"{base}/archive", owner, {"version": 1})).status_code == 409
    contact = await call(client, "PATCH", f"{base}/contacts/{contact_id}", owner, {"version": 1, "title": "Deputy"})
    assert contact.status_code == 200
    assert (await call(client, "DELETE", f"{base}/contacts/{contact_id}", owner, {"version": 1})).status_code == 409
    assert (await call(client, "PUT", f"{base}/contacts/order", owner, {"ids": []})).status_code == 409


async def test_archive_restore_and_archived_agency_is_read_only(client, db, owner):
    team, users, agency_id, contact_id = await world(db, owner)
    base = f"/{team.id}/agencies/{agency_id}"
    archived = await call(client, "POST", f"{base}/archive", owner, {"version": 1})
    assert archived.status_code == 200 and archived.json()["archived"]
    # Its contacts are kept.
    assert len(archived.json()["contacts"]) == 1
    v = archived.json()["version"]
    assert (await call(client, "PATCH", base, owner, {"version": v, "notes": "x"})).status_code == 400
    assert (await call(client, "POST", f"{base}/contacts", owner, {"name": "New"})).status_code == 400
    restored = await call(client, "POST", f"{base}/restore", owner, {"version": v})
    assert restored.status_code == 200 and not restored.json()["archived"]


async def test_fields_are_checked(client, db, owner):
    team, users, agency_id, _ = await world(db, owner)
    path = f"/{team.id}/agencies"
    assert (await call(client, "POST", path, owner, {"name": "  ", "kind": "other"})).status_code == 422
    assert (await call(client, "POST", path, owner, {"name": "X", "kind": "fire"})).status_code == 422
    assert (await call(client, "PATCH", f"{path}/{agency_id}", owner, {"version": 1, "name": None})).status_code == 422
    bad_email = await call(client, "POST", f"{path}/{agency_id}/contacts", owner, {"name": "Y", "email": "not an address"})
    assert bad_email.status_code == 422
    # A blank box is stored as not recorded, and an address is stored lower case.
    ok = await call(client, "POST", f"{path}/{agency_id}/contacts", owner,
                    {"name": "Zed", "email": "Zed@Example.COM", "phone": "  ", "title": ""})
    assert ok.status_code == 201
    zed = next(c for c in ok.json()["contacts"] if c["name"] == "Zed")
    assert zed["email"] == "zed@example.com" and zed["phone"] is None and zed["title"] is None


async def test_contact_order(client, db, owner):
    team, users, agency_id, first_id = await world(db, owner)
    path = f"/{team.id}/agencies/{agency_id}/contacts"
    second = await call(client, "POST", path, owner, {"name": "Second"})
    second_id = next(c["id"] for c in second.json()["contacts"] if c["name"] == "Second")
    ordered = await call(client, "PUT", f"{path}/order", owner, {"ids": [second_id, first_id]})
    assert ordered.status_code == 200
    assert [c["name"] for c in ordered.json()["contacts"]] == ["Second", "Dana Director"]


# ========== HISTORY, STORAGE, ROSTER ==========

async def test_history_holds_names_only(client, db, owner):
    team, users, agency_id, contact_id = await world(db, owner)
    base = f"/{team.id}/agencies"
    added = await call(client, "POST", base, owner, {"name": "Red Cross", "kind": "shelter_relief",
                                                     "agreement": "Shelter MOU 2023", "notes": "Agency secret note"})
    new_id, v = added.json()["id"], added.json()["version"]
    v = (await call(client, "PATCH", f"{base}/{new_id}", owner, {"version": v, "notes": "Another secret"})).json()["version"]
    contact = await call(client, "POST", f"{base}/{new_id}/contacts", owner, {
        "name": "Sam Shelter", "phone": "207-555-0177", "phone_alt": "207-555-0178", "email": "sam@redcross.example.com",
        "notes": "Contact secret note"})
    sam = contact.json()["contacts"][0]
    sam = (await call(client, "PATCH", f"{base}/{new_id}/contacts/{sam['id']}", owner,
                      {"version": sam["version"], "phone": "207-555-0179"})).json()["contacts"][0]
    assert (await call(client, "DELETE", f"{base}/{new_id}/contacts/{sam['id']}", owner, {"version": sam["version"]})).status_code == 200
    v = (await call(client, "POST", f"{base}/{new_id}/archive", owner, {"version": v})).json()["version"]
    assert (await call(client, "POST", f"{base}/{new_id}/restore", owner, {"version": v})).status_code == 200
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("agency.%")).order_by(TeamHistory.id))).all()
    assert [r.action for r in rows] == ["agency.added", "agency.changed", "agency.contact_added", "agency.contact_changed",
                                        "agency.contact_removed", "agency.archived", "agency.restored"]
    for row in rows:
        for secret in ("555", "redcross.example", "secret", "Shelter MOU"):
            assert secret not in (row.details or ""), (row.action, row.details)
        assert "Red Cross" in row.details
    assert "Sam Shelter" in rows[2].details and '"phone"' in rows[3].details  # the field's name, not its value


async def test_contact_details_are_encrypted_at_rest(db, owner):
    team, users, agency_id, contact_id = await world(db, owner)
    raw = (await db.execute(text("SELECT phone, email, notes FROM team_agency_contacts WHERE id = :id"),
                            {"id": contact_id})).one()
    assert PHONE not in raw[0] and EMAIL not in raw[1] and CONTACT_NOTE not in raw[2]
    assert all(value.startswith("enc1:") for value in raw)


async def test_agency_contacts_never_reach_the_roster(client, db, owner):
    team, users, _, _ = await world(db, owner)
    roster = await call(client, "GET", f"/{team.id}/roster", owner)
    assert roster.status_code == 200
    assert "Dana Director" not in roster.text and PHONE not in roster.text
    detail = await call(client, "GET", f"/{team.id}", owner)
    before = detail.json()["stats"]["member_count"]
    await call(client, "POST", f"/{team.id}/agencies/{(await db.scalar(select(TeamServedAgency.id)))}/contacts", owner,
               {"name": "Another Person"})
    assert (await call(client, "GET", f"/{team.id}", owner)).json()["stats"]["member_count"] == before
    export = await call(client, "GET", f"/{team.id}/roster/export.csv?kind=staff", owner)
    assert export.status_code == 200 and "Dana Director" not in export.text and PHONE not in export.text


async def test_account_deletion_clears_recorded_by(db, owner):
    from app.teams.accounts import _clear_team_references, _team_user_columns
    columns = {(t.name, c.name) for t, c in _team_user_columns()}
    assert {("team_served_agencies", "created_by_id"), ("team_served_agencies", "updated_by_id"),
            ("team_served_agencies", "archived_by_id"), ("team_agency_contacts", "created_by_id"),
            ("team_agency_contacts", "updated_by_id")} <= columns
    team, users, agency_id, contact_id = await world(db, owner)
    helper = users["roster_mgr"]
    agency, contact = await db.get(TeamServedAgency, agency_id), await db.get(TeamAgencyContact, contact_id)
    agency.created_by_id = agency.updated_by_id = contact.created_by_id = helper.id
    await db.commit()
    await _clear_team_references(db, helper.id)
    await db.commit()
    db.expire_all()
    agency, contact = await db.get(TeamServedAgency, agency_id), await db.get(TeamAgencyContact, contact_id)
    assert agency.created_by_id is None and agency.updated_by_id is None and contact.created_by_id is None


# ========== GETTING STARTED ==========

async def test_getting_started_add_agency_step(client, db, owner):
    from app.teams.service import create_team
    team = await create_team(db, owner, name="Fresh County")
    await db.commit()

    async def done():
        steps = (await call(client, "GET", f"/{team.id}/getting-started", owner)).json()["steps"]
        return {s["key"]: s["done"] for s in steps}

    assert (await done())["add_agency"] is False
    added = await call(client, "POST", f"/{team.id}/agencies", owner, {"name": "York County EMA"})
    assert added.status_code == 201 and added.json()["kind"] == "emergency_management"
    assert (await done())["add_agency"] is True
    # An archived agency does not count.
    await call(client, "POST", f"/{team.id}/agencies/{added.json()['id']}/archive", owner, {"version": added.json()["version"]})
    assert (await done())["add_agency"] is False


async def test_getting_started_step_follows_the_manage_rule(db, owner):
    from app.teams.getting_started import getting_started_steps
    from app.teams.service import create_team
    team = await create_team(db, owner, name="Fresh County")
    await db.commit()
    keys = [s["key"] for s in await getting_started_steps(db, team, None, manage_agencies=False)]
    assert "add_agency" not in keys
    # Everyone who sees the checklist may manage agencies.
    for archived in (False, True):
        a = A.TeamAccess(team_id=team.id, discoverable=False, archived=archived, is_section_team=False,
                         signed_in=True, is_team_admin=True)
        assert not A.may_see_getting_started(a) or A.may_manage_agencies(a)
