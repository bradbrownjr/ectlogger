"""Teams: asking for a new administrator when the team's own can't act
(app/teams/admin_requests.py). Synthetic data only."""

import pytest
from sqlalchemy import select

from app.models import AuditEvent, TeamAdminRequest, TeamGrant, TeamHistory, TeamMembership
from app.teams import admin_requests as R
from app.teams.administrators import live_administrators
from tests.test_teams_custom_fields import build, call

pytestmark = pytest.mark.asyncio


@pytest.fixture
def outbox(monkeypatch):
    sent = []

    async def fake_send(**kwargs):
        sent.append(kwargs)
    monkeypatch.setattr("app.email.team_admin_requests.send_email", fake_send)
    return sent


class Case:
    def __init__(self, client, db, team, users):
        self.client, self.db, self.team, self.users = client, db, team, users
        self.path = f"/{team.id}/admin-requests"

    async def member_id(self, key):
        return await self.db.scalar(select(TeamMembership.id).where(
            TeamMembership.team_id == self.team.id, TeamMembership.user_id == self.users[key].id))

    async def ask(self, by="member", person="teammate", status=204, **extra):
        body = {"membership_id": await self.member_id(person), "reason": "Not answering for a month", **extra}
        response = await call(self.client, "POST", self.path, self.users[by], body)
        assert response.status_code == status, response.text

    async def state(self, by):
        response = await call(self.client, "GET", self.path, self.users[by])
        assert response.status_code == 200, response.text
        return response.json()

    async def answer(self, by, what, status=204, **body):
        self.forget()
        row = await self.db.scalar(select(TeamAdminRequest).order_by(TeamAdminRequest.id.desc()))
        response = await call(self.client, "POST", f"{self.path}/{row.id}/{what}", self.users[by], {"version": row.version, **body})
        assert response.status_code == status, response.text
        self.forget()

    def forget(self):
        """Read the request again next time: the endpoint changed it in another session."""
        for row in self.db.identity_map.values():
            if isinstance(row, TeamAdminRequest):
                self.db.expire(row)

    async def wait_over(self):
        row = await self.db.scalar(select(TeamAdminRequest))
        row.requested_at -= R.WAIT
        await self.db.commit()

    async def admins(self):
        return await live_administrators(self.db, self.team.id)


@pytest.fixture
async def c(client, db, owner, outbox):
    team, _, users, _ = await build(db, owner)
    return Case(client, db, team, users)


async def test_a_site_administrator_approves_after_the_wait_and_nobody_loses_anything(c, db, outbox):
    old, new = await c.member_id("team_admin"), await c.member_id("teammate")
    await c.ask()
    # The team's administrator, the site's and the section's, each once. Never the reason.
    assert {mail["to_email"] for mail in outbox} == {c.users[key].email for key in ("team_admin", "support", "section_lead")}
    assert not any("month" in mail["html_content"] for mail in outbox)
    pending = (await c.state("support"))["pending"]
    assert pending["may_approve"] and pending["needs_early_reason"] and pending["reason"] == "Not answering for a month"
    await c.answer("support", "approve", 409)
    await c.answer("support", "approve", 409, early_reason=None)
    assert await c.admins() == {old}
    await c.wait_over()
    outbox.clear()
    await c.answer("support", "approve")
    assert await c.admins() == {old, new}
    assert {mail["to_email"] for mail in outbox} == {c.users[key].email for key in ("team_admin", "teammate", "member")}
    assert (await c.state("support"))["pending"] is None
    for table in (TeamHistory, AuditEvent):
        found = set(await db.scalars(select(table.action).where(table.action.like("team.admin_request%"))))
        assert found == {"team.admin_requested", "team.admin_request_approved"}
    # It gave one permission and nothing else: the new administrator works, the site one still only reads.
    assert (await call(c.client, "GET", f"/{c.team.id}/grants", c.users["teammate"])).status_code == 200
    assert (await call(c.client, "POST", f"/{c.team.id}/grants", c.users["support"], {
        "membership_id": await c.member_id("member"), "kind": "team_admin"})).status_code == 403


async def test_sooner_with_a_reason_which_is_kept(c, db):
    await c.ask(person="member")  # themselves
    await c.answer("support", "approve", 422, early_reason="   ")
    await c.answer("support", "approve", early_reason="Silent key, confirmed by the SEC")
    row = await db.scalar(select(TeamAdminRequest))
    assert (row.status, row.early_reason) == ("approved", "Silent key, confirmed by the SEC")
    event = await db.scalar(select(AuditEvent).where(AuditEvent.action == "team.admin_request_approved"))
    assert "Silent key" in event.details


async def test_no_wait_when_no_administrator_can_sign_in(c, db):
    c.users["team_admin"].is_active = False
    await db.commit()
    await c.ask()
    pending = (await c.state("support"))["pending"]
    assert pending["waits_until"] is None and not pending["needs_early_reason"]
    await c.answer("support", "approve")
    assert await c.admins() == {await c.member_id("teammate")}


async def test_the_teams_administrator_can_answer_at_once(c, db):
    await c.ask()
    await c.answer("team_admin", "decline")
    assert len(await c.admins()) == 1
    # The same person waits to ask again. Somebody else needn't.
    await c.ask(status=409)
    await c.ask(by="teammate", person="member")
    await c.answer("team_admin", "approve")
    assert len(await c.admins()) == 2


async def test_giving_the_permission_the_ordinary_way_answers_it(c, db):
    await c.ask()
    given = await call(c.client, "POST", f"/{c.team.id}/grants", c.users["team_admin"], {
        "membership_id": await c.member_id("teammate"), "kind": "team_admin"})
    assert given.status_code == 201, given.text
    assert (await c.state("member"))["pending"] is None


async def test_who_may_ask_see_and_answer(c, db):
    for outsider in ("stranger", "section_lead", "support", "team_admin"):
        await c.ask(by=outsider, status=403)
    await c.ask(person="team_admin", status=422)  # already one
    unlinked = TeamMembership(team_id=c.team.id, stage="active", created_at=c.team.created_at)
    db.add(unlinked)
    await db.commit()
    await c.ask(status=422, membership_id=unlinked.id)
    await c.ask()
    await c.ask(by="teammate", person="member", status=409)  # one at a time
    for outsider in ("stranger", "section_lead"):
        assert (await call(c.client, "GET", c.path, c.users[outsider])).status_code == 403
    for refused in ("member", "teammate", "roster_mgr", "unit_in", "stranger", "section_lead"):
        await c.answer(refused, "approve", 403)
        await c.answer(refused, "decline", 403)
    await c.answer("teammate", "withdraw", 403)
    await c.answer("member", "withdraw")
    await c.answer("support", "approve", 409)
    assert len(await c.admins()) == 1


async def test_somebody_who_left_since_cannot_be_approved(c, db):
    await c.ask()
    member = await db.get(TeamMembership, await c.member_id("teammate"))
    member.stage = "historical"
    await db.commit()
    await c.answer("team_admin", "approve", 409)
    assert await db.scalar(select(TeamGrant.id).where(TeamGrant.membership_id == member.id)) is None


async def test_the_site_list_and_the_second_administrator_line(c, db):
    await c.ask()
    listed = await call(c.client, "GET", "/admin-requests", c.users["support"])
    assert [row["team_name"] for row in listed.json()] == ["County"]
    assert (await call(c.client, "GET", "/admin-requests", c.users["team_admin"])).status_code == 403

    async def kinds(by):
        return {item["kind"] for item in (await call(c.client, "GET", f"/{c.team.id}/attention", c.users[by])).json()["items"]}
    assert "second_admin" in await kinds("team_admin") and "second_admin" not in await kinds("roster_mgr")
    await c.answer("team_admin", "approve")
    assert "second_admin" not in await kinds("team_admin")


async def test_withdrawing_and_asking_again_cannot_send_emails_without_end(c, db, outbox):
    for _ in range(R.REQUESTS_PER_DAY):
        await c.ask()
        await c.answer("member", "withdraw")
    sent = len(outbox)
    assert sent
    await c.ask(status=429)
    assert len(outbox) == sent
    # Somebody else on the team still can.
    await c.ask(by="teammate", person="member")
