"""Asking members to check their record, one or many at once (app/teams/update_requests.py)."""
import re
from datetime import timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.email import base
from app.models import EmailBlock, TeamGrant, TeamHistory, TeamMemberInvite, TeamMemberProfile, TeamMembership, TeamUnit, TeamUnitAssignment
from app.teams import update_requests as U
from app.teams.members import now
from app.teams.service import create_team
from tests.conftest import auth_headers
from tests.test_teams_agencies import _extra_user

pytestmark = pytest.mark.asyncio


@pytest.fixture()
def mail(monkeypatch):
    """Every email, and whether the mail server takes it."""
    box = type("Box", (list,), {"takes": True})()

    async def capture(**kwargs):
        box.append(kwargs)
        if box.takes == "raises":
            raise OSError("no route")
        return box.takes

    monkeypatch.setattr("app.email.team_member_invites.send_email", capture)
    return box


@pytest_asyncio.fixture()
async def team(db, owner):
    owner.name = "Brad Example"
    team = await create_team(db, owner, name="Pine <ARES>")
    await db.commit()
    return team


async def add(db, team, user=None, stage="active", email=None, first="Dana"):
    row = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, created_at=now())
    db.add(row)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=row.id, first_name=None if user else first, email=email,
                             email_mode="account" if user and not email else "own"))
    await db.commit()
    return row.id


async def ask(client, team, user, ids, send=True, status=200):
    result = await client.post(f"/api/teams/{team.id}/members/ask-update", headers=auth_headers(user),
                               json={"membership_ids": ids, "send": send})
    assert result.status_code == status, result.text
    return result.json()


async def get(client, team, user, mid):
    return (await client.get(f"/api/teams/{team.id}/members/{mid}", headers=auth_headers(user))).json()


def reasons(result):
    return {row["membership_id"]: row["reason"] for row in result["skipped"]}


async def test_preview_sends_nothing_then_each_gets_the_right_email(client, db, team, owner, other, mail):
    new, joined = await add(db, team, email="dana@example.test"), await add(db, team, other)
    preview = await ask(client, team, owner, [new, joined], send=False)
    assert (preview["sent"], preview["invites"], preview["asks"], preview["skipped"]) == (False, 1, 1, [])
    assert preview["reply_to"] == owner.email
    assert not mail and await db.scalar(select(func.count(TeamMemberInvite.id))) == 0
    assert "update_ask_status" not in await get(client, team, owner, new)

    result = await ask(client, team, owner, [new, joined])
    assert result == {**preview, "sent": True}
    invite, request = mail
    sender = f"Brad Example ({owner.callsign})"
    assert all(m["reply_to"] == (sender, owner.email) for m in mail)
    assert invite["to_email"] == "dana@example.test" and invite["subject"] == f"{sender} invited you to join Pine <ARES>"
    html = invite["html_content"]
    assert "Hi Dana," in html and "keep the team organized" in html and "Pine &lt;ARES&gt;" in html and "/teams/invite/" in html
    assert request["to_email"] == other.email and f"/teams/{team.id}/members/{joined}" in request["html_content"]
    assert request["unsubscribe_token"] == other.unsubscribe_token and "invite/" not in request["html_content"]
    for mid in (new, joined):
        assert (await get(client, team, owner, mid))["update_ask_status"] == "waiting"
    actions = set(await db.scalars(select(TeamHistory.action).where(TeamHistory.team_id == team.id)))
    assert {"invite.sent", "membership.update_asked"} <= actions


async def test_the_member_is_told_and_confirming_answers_it(client, db, team, owner, other, mail):
    mid = await add(db, team, other)
    await ask(client, team, owner, [mid])
    items = (await client.get(f"/api/teams/{team.id}/attention", headers=auth_headers(other))).json()
    rows = items["items"] if isinstance(items, dict) else items
    assert [row["membership_id"] for row in rows if row["kind"] == "own_asked"] == [mid]
    row = await get(client, team, other, mid)
    done = await client.post(f"/api/teams/{team.id}/members/{mid}/confirm", headers=auth_headers(other),
                             json={"version": row["version"]})
    assert done.status_code == 200
    assert "update_ask_status" not in await get(client, team, owner, mid)
    items = (await client.get(f"/api/teams/{team.id}/attention", headers=auth_headers(other))).json()
    assert "own_asked" not in str(items)


async def test_an_invited_person_links_and_is_shown_their_record(client, db, team, owner, other, mail):
    mid = await add(db, team, email=other.email)
    await ask(client, team, owner, [mid])
    token = re.search(r"/teams/invite/([\w-]+)", mail[0]["html_content"])[1]
    claimed = await client.post(f"/api/teams/invites/{token}/claim", headers=auth_headers(other))
    assert claimed.json() == {"status": "linked", "membership_id": mid}
    assert (await get(client, team, other, mid))["update_ask_status"] == "waiting"


async def test_who_is_skipped_and_why(client, db, team, owner, other, mail):
    off, gone = await _extra_user(db, "off"), await _extra_user(db, "gone")
    off.email_notifications, gone.is_active = False, False
    db.add(EmailBlock(email="bad@example.test", smtp_code=550, smtp_reply="no", blocked_at=now(), skipped_count=0))
    own = await db.scalar(select(TeamMembership.id).where(TeamMembership.user_id == owner.id))
    want = {own: "self", await add(db, team, email="i@example.test", stage="interested"): "stage",
            await add(db, team, email="f@example.test", stage="historical"): "stage",
            await add(db, team): "no_email", await add(db, team, email="bad@example.test"): "blocked",
            await add(db, team, off): "email_off", await add(db, team, gone): "email_off"}
    fine = await add(db, team, other)
    result = await ask(client, team, owner, [*want, fine])
    assert reasons(result) == want and result["asks"] == 1 and len(mail) == 1
    # The same person isn't asked twice in a day; after that they may be.
    assert reasons(await ask(client, team, owner, [fine])) == {fine: "recent"}
    row = await db.get(TeamMembership, fine, populate_existing=True)
    row.update_asked_at = now() - timedelta(hours=25)
    await db.commit()
    assert (await ask(client, team, owner, [fine]))["asks"] == 1


@pytest.mark.parametrize("takes", [False, "raises"])
async def test_an_email_that_did_not_go_out_is_not_called_asked(client, db, team, owner, other, mail, takes):
    first, second = await add(db, team, other), await add(db, team, email="dana@example.test")
    mail.takes = takes
    await ask(client, team, owner, [first, second])
    assert len(mail) == 2  # one failure never stops the rest
    row = await get(client, team, owner, first)
    assert row["update_ask_status"] == "sending"
    for mid in (first, second):
        (await db.get(TeamMembership, mid, populate_existing=True)).update_asked_at = now() - timedelta(hours=2)
    await db.commit()
    assert (await get(client, team, owner, first))["update_ask_status"] == "not_sent"
    mail.takes = True
    again = await ask(client, team, owner, [first, second])
    assert again["asks"] == again["invites"] == 1


async def test_limits(client, db, team, owner, mail, monkeypatch):
    # Four people sharing a mailbox: three invites a day, however it is spelled.
    family = [await add(db, team, email=e) for e in ("f@x.test", "F@x.test", "f+a@x.test", "f+b@x.test")]
    assert reasons(await ask(client, team, owner, family)) == {family[3]: "address_limit"}
    monkeypatch.setattr(U, "ASKS_PER_DAY", 5)
    more = [await add(db, team, email=f"p{n}@example.test") for n in range(4)]
    assert reasons(await ask(client, team, owner, more)) == {more[2]: "daily_limit", more[3]: "daily_limit"}
    # A whole roster invited leaves the limit for typed addresses alone, and the record's own button has the roster's.
    path = f"/api/teams/{team.id}/members/{more[3]}/invite"
    typed = await client.post(path, headers=auth_headers(owner), json={"email": "typed@test.com"})
    assert typed.status_code == 201
    assert (await client.post(path, headers=auth_headers(owner), json={})).status_code == 429


async def test_only_records_the_lead_manages(client, db, team, owner, other, mail):
    unit = TeamUnit(team_id=team.id, name="North", level=1, created_at=now())
    db.add(unit)
    await db.flush()
    lead = await add(db, team, other)
    db.add(TeamGrant(membership_id=lead, kind="roster_manager", unit_id=unit.id, include_descendants=False, granted_at=now()))
    mine, elsewhere = await add(db, team, email="n@example.test"), await add(db, team, email="s@example.test")
    db.add(TeamUnitAssignment(membership_id=mine, unit_id=unit.id, is_primary=True, created_at=now()))
    await db.commit()
    await ask(client, team, other, [mine, elsewhere], status=403)
    assert not mail
    assert (await ask(client, team, other, [mine]))["invites"] == 1
    await ask(client, team, other, [mine, 99999], status=404)
    member = await _extra_user(db, "plain")
    await add(db, team, member)
    await ask(client, team, member, [mine], status=403)


async def test_someone_who_cannot_open_a_record_is_not_told_to_check_it(client, db, team, owner, mail):
    mid = await add(db, team, email="new@example.test", stage="interested")
    sent = await client.post(f"/api/teams/{team.id}/members/{mid}/invite", headers=auth_headers(owner), json={})
    assert sent.status_code == 201
    assert "Confirm record" not in mail[0]["html_content"]
    assert (await db.get(TeamMembership, mid, populate_existing=True)).update_asked_at is None


async def test_reply_goes_to_the_address_the_team_holds_for_the_lead(client, db, team, owner, other, mail):
    own = await db.scalar(select(TeamMembership.id).where(TeamMembership.user_id == owner.id))
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == own))
    profile.email, profile.email_mode = "lead@example.test", "own"
    await db.commit()
    assert (await ask(client, team, owner, [await add(db, team, other)]))["reply_to"] == "lead@example.test"


async def test_reply_to_header_is_one_line_and_defaults_to_the_site():
    message = base._build_message("a@example.test", "Hi", "<p>Hi</p>", reply_to=("Pat\r\nBcc: x@y.test", "pat@example.test"))
    assert "\n" not in message["Reply-To"] and message["Reply-To"].endswith("<pat@example.test>") and message["Bcc"] is None
    assert base._build_message("a@example.test", "Hi", "<p>Hi</p>")["Reply-To"] == base.settings.smtp_from_email
