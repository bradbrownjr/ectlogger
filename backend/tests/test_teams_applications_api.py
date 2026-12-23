"""HTTP coverage for application privacy and review."""
import re

import pytest

from app.models import TeamMembership
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio


_VERSIONED = re.compile(r"^(/\d+/applications)/(?:(mine)/(submit|withdraw)|(\d+)/(approve|decline))$")


async def call(client, method, path, user, body=None):
    """Send a request; decisions carry the application version the caller just read."""
    args = {"headers": auth_headers(user)}
    match = _VERSIONED.match(path)
    if match and "version" not in (body or {}):
        read = match.group(1) + "/" + (match.group(2) or match.group(4))
        loaded = await client.get("/api/teams" + read, **args)
        if loaded.status_code == 200:
            body = {**(body or {}), "version": loaded.json()["version"]}
    if body is not None:
        args["json"] = body
    return await client.request(method, "/api/teams" + path, **args)


def answers():
    return {
        "about": {"state": "answered", "values": {"first_name": "Pat", "interests": "Radio"}},
        "contact": {"state": "private", "values": {"email": "hidden@example.test"}},
        "participation": {"state": "answered", "values": {"deployment": "willing", "participation": ["home"]}},
        "training": {"state": "skipped", "values": {"course": "not copied"}},
    }


async def test_application_submission_approval_and_private_sections(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    path = f"/{team.id}/applications"
    draft = await call(client, "POST", path, other, {"answers": answers()})
    assert draft.status_code == 201, draft.text
    assert draft.json()["answers"]["contact"] == {"state": "private", "values": {}}
    assert (await call(client, "POST", path, other, {"answers": answers()})).status_code == 409
    assert (await call(client, "GET", f"/{team.id}/roster", other)).status_code == 404
    assert (await call(client, "POST", path + "/mine/submit", other, {"data_use_accepted": False})).status_code == 422
    submitted = await call(client, "POST", path + "/mine/submit", other, {"data_use_accepted": True})
    assert submitted.status_code == 200
    applications = (await call(client, "GET", path, owner)).json()
    assert applications[0]["sections"]["contact"] == "private"
    application_id = draft.json()["id"]
    assert (await call(client, "POST", f"{path}/{application_id}/approve", owner, {})).status_code == 422
    approved = await call(client, "POST", f"{path}/{application_id}/approve", owner, {
        "next_step": "orientation", "stage": "trainee",
    })
    assert approved.status_code == 200, approved.text
    roster = await call(client, "GET", f"/{team.id}/roster", other)
    assert roster.status_code == 200
    member = await db.get(TeamMembership, approved.json()["membership_id"])
    assert member.user_id == other.id and member.stage == "trainee"
    mine = (await call(client, "GET", path + "/mine", other)).json()
    assert "decision_note" not in mine


async def test_altered_application_ids_and_decline_note(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    foreign = await create_team(db, owner, name="Other")
    team.discoverable = foreign.discoverable = True
    await db.commit()
    draft = await call(client, "POST", f"/{team.id}/applications", other, {
        "answers": answers(), "submit": True, "data_use_accepted": True,
    })
    app_id = draft.json()["id"]
    assert (await call(client, "GET", f"/{foreign.id}/applications/{app_id}", owner)).status_code == 404
    declined = await call(client, "POST", f"/{team.id}/applications/{app_id}/decline", owner, {"note": "staff"})
    assert declined.status_code == 200
    mine = await call(client, "GET", f"/{team.id}/applications/mine", other)
    assert mine.json()["status"] == "declined" and "decision_note" not in mine.json()
    # A declined applicant may apply again; the new application is the one they see.
    again = await call(client, "POST", f"/{team.id}/applications", other, {"answers": answers()})
    assert again.status_code == 201
    mine = await call(client, "GET", f"/{team.id}/applications/mine", other)
    assert mine.json()["id"] == again.json()["id"] and mine.json()["status"] == "draft"


async def test_application_link_requires_unlinked_same_team_record(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    foreign = await create_team(db, owner, name="Other")
    team.discoverable = True
    await db.commit()
    draft = await call(client, "POST", f"/{team.id}/applications", other, {
        "answers": answers(), "submit": True, "data_use_accepted": True,
    })
    app_id = draft.json()["id"]
    local = await call(client, "POST", f"/{team.id}/members", owner, {"first_name": "Pat"})
    linked = await call(client, "POST", f"/{foreign.id}/members", owner, {"first_name": "Foreign"})
    path = f"/{team.id}/applications/{app_id}/approve"
    body = {"next_step": "mentor", "stage": "active"}
    result = await call(client, "POST", path, owner, {**body, "link_membership_id": linked.json()["id"]})
    assert result.status_code == 404
    result = await call(client, "POST", path, owner, {**body, "link_membership_id": local.json()["id"]})
    assert result.status_code == 200 and result.json()["membership_id"] == local.json()["id"]


async def test_application_notices_go_to_an_address_the_account_signs_in_with(client, db, owner, other, monkeypatch):
    from sqlalchemy import select
    from app.models import TeamMemberProfile
    from app.routers import teams_applications

    team = await create_team(db, owner, name="County")
    team.discoverable = True
    membership = await db.scalar(select(TeamMembership).where(
        TeamMembership.team_id == team.id, TeamMembership.user_id == owner.id))
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == membership.id))
    profile.email_mode = "own"
    profile.email = "team-admin@example.com"
    await db.commit()

    notices = []

    async def notice(address, team, kind, **kwargs):
        notices.append((address, kind, kwargs.get("next_step")))

    # The team address is not one of the account's, so staff could have set it (security finding A6).

    monkeypatch.setattr(teams_applications, "send_application_notice", notice)
    submitted = await call(client, "POST", f"/{team.id}/applications", other, {
        "answers": answers(), "submit": True, "data_use_accepted": True,
    })
    assert submitted.status_code == 201
    assert notices == [(owner.email, "submitted", None)]
    approved = await call(client, "POST", f"/{team.id}/applications/{submitted.json()['id']}/approve",
                          owner, {"stage": "active", "next_step": "training"})
    assert approved.status_code == 200
    assert notices[-1] == (other.email, "approved", "training")


async def test_application_patch_preserves_other_sections_and_checks_version(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    path = f"/{team.id}/applications"
    created = await call(client, "POST", path, other, {"answers": answers()})
    assert created.status_code == 201
    changed = await call(client, "PATCH", path + "/mine", other, {
        "version": 1, "answers": {"training": {"state": "private", "values": {"course": "secret"}}},
    })
    assert changed.status_code == 200
    assert changed.json()["answers"]["about"]["values"]["first_name"] == "Pat"
    assert changed.json()["answers"]["training"] == {"state": "private", "values": {}}
    stale = await call(client, "PATCH", path + "/mine", other, {"version": 1})
    assert stale.status_code == 409


async def test_support_reads_applications_and_cannot_decide(client, db, owner, other, admin):
    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    application = await call(client, "POST", f"/{team.id}/applications", other, {
        "answers": answers(), "submit": True, "data_use_accepted": True,
    })
    app_id = application.json()["id"]
    assert (await call(client, "GET", f"/{team.id}/applications", admin)).status_code == 200
    assert (await call(client, "GET", f"/{team.id}/applications/{app_id}", admin)).status_code == 200
    denied = await call(client, "POST", f"/{team.id}/applications/{app_id}/approve", admin, {
        "version": 2, "stage": "active", "next_step": "training",
    })
    assert denied.status_code == 403
    from sqlalchemy import select
    from app.models import AuditEvent
    events = (await db.scalars(select(AuditEvent).where(AuditEvent.action == "team.support_read"))).all()
    assert len(events) == 2


async def test_already_linked_record_cannot_be_claimed(client, db, owner, other):
    from sqlalchemy import select

    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    created = await call(client, "POST", f"/{team.id}/applications", other, {
        "answers": answers(), "submit": True, "data_use_accepted": True,
    })
    linked = await db.scalar(select(TeamMembership).where(TeamMembership.team_id == team.id,
                                                          TeamMembership.user_id == owner.id))
    response = await call(client, "POST", f"/{team.id}/applications/{created.json()['id']}/approve", owner, {
        "stage": "trainee", "next_step": "mentor", "link_membership_id": linked.id,
    })
    assert response.status_code == 409


async def test_older_private_values_are_never_returned_or_copied(client, db, owner, other):
    import json
    from app.models import TeamApplication, TeamMemberProfile
    from sqlalchemy import select

    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    created = await call(client, "POST", f"/{team.id}/applications", other, {
        "answers": answers(), "submit": True, "data_use_accepted": True,
    })
    application = await db.get(TeamApplication, created.json()["id"])
    saved = json.loads(application.answers)
    saved["contact"]["values"] = {"email": "private@example.com", "phone": "555-0100"}
    application.answers = json.dumps(saved)
    await db.commit()

    response = await call(client, "GET", f"/{team.id}/applications/{application.id}", owner)
    assert response.json()["answers"]["contact"]["values"] == {}
    approved = await call(client, "POST", f"/{team.id}/applications/{application.id}/approve", owner, {
        "stage": "active", "next_step": "training",
    })
    profile = await db.scalar(select(TeamMemberProfile).where(
        TeamMemberProfile.membership_id == approved.json()["membership_id"]))
    assert profile.phone_cell is None and profile.email is None


async def test_application_phone_fills_an_empty_cell_number(client, db, owner, other):
    from app.models import TeamMemberProfile
    from sqlalchemy import select

    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    sections = answers()
    sections["contact"] = {"state": "answered", "values": {"phone": "555-0100"}}
    created = await call(client, "POST", f"/{team.id}/applications", other, {
        "answers": sections, "submit": True, "data_use_accepted": True,
    })
    approved = await call(client, "POST", f"/{team.id}/applications/{created.json()['id']}/approve", owner, {
        "stage": "active", "next_step": "mentor",
    })
    assert approved.status_code == 200
    profile = await db.scalar(select(TeamMemberProfile).where(
        TeamMemberProfile.membership_id == approved.json()["membership_id"]))
    assert profile.phone_cell == "555-0100" and profile.phone_home is None
    assert approved.json()["answers"]["contact"]["values"]["phone"] == "555-0100"


async def test_a_failed_notice_does_not_fail_the_decision(client, db, owner, other, monkeypatch):
    from app.email import team_applications as notices

    async def broken(**kwargs):
        raise ConnectionError("mail server down")

    monkeypatch.setattr(notices, "send_email", broken)
    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    created = await call(client, "POST", f"/{team.id}/applications", other, {
        "answers": answers(), "submit": True, "data_use_accepted": True,
    })
    assert created.status_code == 201
    approved = await call(client, "POST", f"/{team.id}/applications/{created.json()['id']}/approve", owner, {
        "stage": "trainee", "next_step": "orientation",
    })
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"


async def test_approve_with_the_reviewers_own_next_step(client, db, owner, other, monkeypatch):
    from app.email import team_applications as email

    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    sent = []

    async def capture(**kwargs):
        sent.append(kwargs)

    # The real notice builds the email; only the send is captured.
    monkeypatch.setattr(email, "send_email", capture)
    submitted = await call(client, "POST", f"/{team.id}/applications", other, {
        "answers": answers(), "submit": True, "data_use_accepted": True,
    })
    path = f"/{team.id}/applications/{submitted.json()['id']}/approve"
    # "other" needs wording; a blank note is refused.
    blank = await call(client, "POST", path, owner, {"stage": "trainee", "next_step": "other", "next_step_note": "  "})
    assert blank.status_code == 422
    approved = await call(client, "POST", path, owner, {
        "stage": "trainee", "next_step": "other", "next_step_note": "Come to the radio room on Saturday",
    })
    assert approved.status_code == 200
    assert approved.json()["next_step_note"] == "Come to the radio room on Saturday"
    approval = sent[-1]
    assert approval["to_email"] == other.email
    assert "Your next step: Come to the radio room on Saturday" in approval["html_content"]


async def test_a_listed_next_step_drops_any_note(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    submitted = await call(client, "POST", f"/{team.id}/applications", other, {
        "answers": answers(), "submit": True, "data_use_accepted": True,
    })
    approved = await call(client, "POST", f"/{team.id}/applications/{submitted.json()['id']}/approve", owner, {
        "stage": "trainee", "next_step": "meeting", "next_step_note": "stray text",
    })
    assert approved.status_code == 200
    assert approved.json()["next_step"] == "meeting" and approved.json()["next_step_note"] is None


async def test_unsubmitted_application_hidden_from_staff(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    path = f"/{team.id}/applications"
    draft = (await call(client, "POST", path, other, {"answers": answers()})).json()
    staff_path = f"{path}/{draft['id']}"
    for status in ("draft", "withdrawn"):
        if status == "withdrawn":
            draft = (await call(client, "POST", path + "/mine/withdraw", other)).json()
        for method, suffix, body in (("GET", "", None), ("POST", "/approve", {"stage": "active", "next_step": "mentor"}),
                                     ("POST", "/decline", {})):
            response = await call(client, method, staff_path + suffix, owner,
                                  {**body, "version": draft["version"]} if body is not None else None)
            assert response.status_code == 404, (status, suffix, response.text)


async def test_only_submitted_applications_write_history(client, db, owner, other):
    from sqlalchemy import select
    from app.models import TeamHistory

    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    path = f"/{team.id}/applications"
    for submit in (False, True):
        assert (await call(client, "POST", path, other, {"answers": answers()})).status_code == 201
        updated = await call(client, "PATCH", path + "/mine", other, {
            "version": 1, "answers": answers(), "submit": submit, "data_use_accepted": submit})
        assert updated.status_code == 200
        assert (await call(client, "POST", path + "/mine/withdraw", other)).status_code == 200
    actions = await db.scalars(select(TeamHistory.action).where(
        TeamHistory.team_id == team.id, TeamHistory.action.like("application.%")).order_by(TeamHistory.id))
    assert actions.all() == ["application.submitted", "application.withdrawn"]


@pytest.mark.parametrize("method,suffix", [("PATCH", "/mine"), ("POST", "/mine/submit")])
async def test_saved_draft_rechecks_eligibility(client, db, owner, other, method, suffix):
    from app.teams.members import now

    team = await create_team(db, owner, name="County")
    team.discoverable = True
    await db.commit()
    path = f"/{team.id}/applications"
    assert (await call(client, "POST", path, other, {"answers": answers()})).status_code == 201
    db.add(TeamMembership(team_id=team.id, user_id=other.id, stage="active", created_at=now()))
    await db.commit()
    body = {"version": 1, "data_use_accepted": True}
    if method == "PATCH":
        body["submit"] = True
    response = await call(client, method, path + suffix, other, body)
    assert response.status_code == 403 and response.json()["detail"] == "You cannot apply to this team."
    mine = (await call(client, "GET", path + "/mine", other)).json()
    assert mine["status"] == "draft" and mine["version"] == 1


@pytest.mark.parametrize("address,used", [
    ("team-admin@example.com", False),   # a team address the account never signs in with
    ("Owner-Backup@example.com", True),  # the account's own backup sign-in address
])
async def test_administrator_notices_use_only_the_accounts_own_addresses(db, owner, monkeypatch, address, used):
    """Staff can type a team address, so an administrator's notices go there
    only when the account signs in with it too, else to the sign-in address
    (security finding A6). Both get the personal unsubscribe link."""
    from sqlalchemy import select
    from app.email import team_applications, team_member_invites
    from app.models import TeamMemberProfile, UserEmail
    from app.teams.administrators import administrator_addresses

    owner.unsubscribe_token = "personal-token"
    db.add(UserEmail(user_id=owner.id, email="owner-backup@example.com"))
    team = await create_team(db, owner, name="County")
    membership = await db.scalar(select(TeamMembership).where(
        TeamMembership.team_id == team.id, TeamMembership.user_id == owner.id))
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == membership.id))
    profile.email_mode, profile.email = "own", address
    await db.commit()

    recipients = [pair async for pair in administrator_addresses(db, team.id)]
    assert recipients == [(address if used else owner.email, "personal-token")]

    sent = []

    async def fake_send(**kwargs):
        sent.append(kwargs)

    monkeypatch.setattr(team_applications, "send_email", fake_send)
    monkeypatch.setattr(team_member_invites, "send_email", fake_send)
    for to, token in recipients:
        await team_applications.send_application_notice(to, team, "submitted", applicant="Pat",
                                                        unsubscribe_token=token)
        await team_member_invites.send_held_notice(to, team, "KC1NEW", "pat@example.com", token)
    for message in sent:
        assert message.get("unsubscribe_token") == "personal-token"
        assert "personal-token" in message["html_content"]
        assert "team record" not in message["html_content"]
