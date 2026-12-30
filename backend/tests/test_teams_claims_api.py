"""API tests for record-bound invites, scoped review and claim collisions (5.3, 8)."""
import asyncio
import hashlib
import json
import re
from datetime import datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from app.database import Base
from app.models import (
    NetTemplate, TeamGrant, TeamHistory, TeamInvite, TeamMemberInvite, TeamMemberProfile,
    TeamMembership, TeamUnit, User, UserEmail,
)
from app.routers.teams_claims import _limiter
from app.teams.members import now
from app.teams.service import create_team
from app.utils import format_net_date
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
ROOT = "/api/teams"


@pytest_asyncio.fixture()
async def engine(tmp_path):
    """Separate connections are needed to exercise simultaneous HTTP transactions."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'claims.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture()
def mail(monkeypatch):
    messages = []

    async def capture(**kwargs):
        messages.append(kwargs)

    monkeypatch.setattr("app.email.team_member_invites.send_email", capture)
    return messages


@pytest.fixture(autouse=True)
def reset_lookup_budget():
    _limiter.reset()


@pytest_asyncio.fixture()
async def team(db, owner):
    team = await create_team(db, owner, name="County <ARES>")
    await db.commit()
    return team


async def record(client, team, owner, **fields):
    result = await client.post(f"{ROOT}/{team.id}/members", headers=auth_headers(owner),
                               json={"first_name": "Dana", **fields})
    assert result.status_code == 201, result.text
    assert "invite" not in result.json()
    return f"{ROOT}/{team.id}/members/{result.json()['id']}"


async def send(client, path, owner, mail, email=None):
    result = await client.post(path + "/invite", headers=auth_headers(owner), json={"email": email})
    assert result.status_code == 201, result.text
    invite = result.json()
    assert set(invite) == {"id", "email", "sent_at", "expires_at", "status"}
    assert invite["status"] == "open"
    token = re.search(r'/teams/invite/([A-Za-z0-9_-]+)"', mail[-1]["html_content"])[1]
    return invite, f"{ROOT}/invites/{token}"


async def history(db, path):
    member_id = int(path.rsplit("/", 1)[1])
    return (await db.scalars(select(TeamHistory).where(TeamHistory.membership_id == member_id)
                             .order_by(TeamHistory.id))).all()


async def test_tm03_primary_claim_preserves_record_number_stage_and_history(client, db, team, owner, other, mail):
    path = await record(client, team, owner, stage="reserve")
    number = await client.post(path + "/unit-number", headers=auth_headers(owner), json={"number": 403, "version": 1})
    assert number.status_code == 200
    original = [row.id for row in await history(db, path)]
    invite, link = await send(client, path, owner, mail, other.email.upper())
    sent = datetime.fromisoformat(invite["sent_at"])
    expires = datetime.fromisoformat(invite["expires_at"])
    assert expires - sent == timedelta(days=14)
    message = mail[0]
    assert message["subject"] == f"{owner.callsign} invited you to join {team.name}"
    assert message["to_email"] == invite["email"] == other.email
    assert f"{owner.callsign} is inviting you to join County &lt;ARES&gt; on" in message["html_content"]
    assert f"This link works once and expires on {format_net_date(expires, long=True)}." in message["html_content"]
    assert ">Join County &lt;ARES&gt;</a>" in message["html_content"]
    token = link.rsplit("/", 1)[1]
    stored = await db.get(TeamMemberInvite, invite["id"])
    assert stored.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert token not in json.dumps(invite)
    public = await client.get(link)
    assert public.json() == dict(team_id=team.id, team_name=team.name, status="open", expires_at=invite["expires_at"])
    assert (await client.get(link, headers=auth_headers(other))).json() == {**public.json(), "email_matches": True}
    assert (await client.get(link, headers=auth_headers(owner))).json() == {**public.json(), "email_matches": False}
    assert (await client.get(ROOT + "/invites/missing")).status_code == 404
    assert (await client.post(ROOT + "/invites/missing/claim", headers=auth_headers(other))).status_code == 404
    assert (await client.post(link + "/claim")).status_code == 401
    before = (await client.get(path, headers=auth_headers(owner))).json()
    assert before["invite"] == invite and not before["has_account"]
    claimed = await client.post(link + "/claim", headers=auth_headers(other))
    assert claimed.status_code == 200 and claimed.json()["status"] == "linked"
    after = (await client.get(path, headers=auth_headers(owner))).json()
    assert after["has_account"] and after["callsign"] == other.callsign
    assert after["stage"] == "reserve" and after["unit_number"] == 403 and after["version"] == before["version"] + 1
    assert after["invite"]["status"] == "used" and after["email_mode"] == "own" and after["email"] is None
    assert "invite" not in (await client.get(path, headers=auth_headers(other))).json()
    assert "email_matches" not in (await client.get(link, headers=auth_headers(other))).json()
    await db.refresh(stored)
    assert stored.used_at and stored.used_by_id == other.id
    rows = await history(db, path)
    assert [r.id for r in rows[:len(original)]] == original
    assert [r.action for r in rows] == ["membership.created", "membership.unit_number_changed",
                                        "invite.sent", "membership.claimed"]
    assert json.loads(rows[-2].details) == {"invite_id": invite["id"]}
    assert json.loads(rows[-1].details) == {"invite_id": invite["id"], "how": "invite", "record_callsign": None,
                                            "account_callsign": other.callsign}


async def test_confirmed_backup_and_changed_callsign(client, db, team, owner, other, mail):
    db.add(UserEmail(user_id=other.id, email="backup@test.com"))
    await db.commit()
    path = await record(client, team, owner, callsign="OLD1C", email="BackUp@test.com")
    _, link = await send(client, path, owner, mail)
    assert (await client.get(link, headers=auth_headers(other))).json()["email_matches"]
    assert (await client.post(link + "/claim", headers=auth_headers(other))).json()["status"] == "linked"
    after = (await client.get(path, headers=auth_headers(owner))).json()
    # Staff knew the backup address only, so linking doesn't show them the sign-in address (security finding A3).
    assert (after["email"], after["email_mode"], after["callsign"]) == ("BackUp@test.com", "own", other.callsign)
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == after["id"]))
    assert profile.callsign == "OLD1C" and profile.first_name == "Dana"
    assert json.loads((await history(db, path))[-1].details)["record_callsign"] == "OLD1C"


async def test_send_refusals_replacement_revocation_and_expiry(client, db, team, owner, other, mail):
    staff_member = await db.scalar(select(TeamMembership.id).where(TeamMembership.user_id == owner.id))
    historical = await record(client, team, owner, stage="historical", historical_disposition="left",
                              historical_on="2026-12-08", email=other.email)
    path = await record(client, team, owner)
    for target in (f"{ROOT}/{team.id}/members/{staff_member}", historical, path):
        result = await client.post(target + "/invite", json={}, headers=auth_headers(owner))
        assert result.status_code == 400 and isinstance(result.json()["detail"], str)
    _, old_link = await send(client, path, owner, mail, other.email)
    second, new_link = await send(client, path, owner, mail, other.email)
    assert (await client.get(old_link)).json()["status"] == "revoked"
    assert (await client.get(path, headers=auth_headers(owner))).json()["invite"] == second
    revoked = await client.post(path + f"/invite/{second['id']}/revoke", headers=auth_headers(owner))
    assert revoked.status_code == 200 and revoked.json()["status"] == "revoked"
    assert (await history(db, path))[-1].action == "invite.revoked"
    for link in (old_link, new_link):
        assert (await client.post(link + "/claim", headers=auth_headers(other))).status_code == 410
    third, link = await send(client, path, owner, mail, other.email)
    invite = await db.get(TeamMemberInvite, third["id"])
    invite.expires_at = now() - timedelta(seconds=1)
    await db.commit()
    assert (await client.get(link)).json()["status"] == "expired"
    assert (await client.post(link + "/claim", headers=auth_headers(other))).status_code == 410


@pytest.mark.parametrize("decision", ["approve", "decline"])
async def test_held_review_and_audit(client, db, team, owner, other, mail, decision):
    other.name = "Pat"
    await db.commit()
    # A callsign shared with the record grants nothing when the addresses differ.
    path = await record(client, team, owner, callsign=other.callsign, email="family@test.com", stage="active")
    invite, link = await send(client, path, owner, mail)
    result = await client.post(link + "/claim", headers=auth_headers(other))
    assert result.json()["status"] == "held" and "review" in result.json()["message"]
    assert (await client.post(link + "/claim", headers=auth_headers(other))).status_code == 410
    assert (await client.get(link, headers=auth_headers(other))).json()["status"] == "held"
    assert len(mail) == 2 and mail[-1]["to_email"] == owner.email
    assert mail[-1]["subject"] == f"Account to confirm on {team.name}"
    assert f"{other.callsign} used the invite sent to family@test.com, but signed in with a different address." in mail[-1]["html_content"]
    assert f'/teams/{team.id}/roster"' in mail[-1]["html_content"]
    claims = f"{ROOT}/{team.id}/claims"
    [held] = (await client.get(claims, headers=auth_headers(owner))).json()
    assert held == dict(invite_id=invite["id"], membership_id=int(path.rsplit("/", 1)[1]), record_name="Dana",
                        record_callsign=other.callsign, claimant_name=other.name, claimant_callsign=other.callsign,
                        claimant_email=other.email, invite_email=invite["email"], held_at=held["held_at"], version=1)
    assert datetime.fromisoformat(held["held_at"]).tzinfo
    assert not (await client.get(path, headers=auth_headers(owner))).json()["has_account"]
    review = f"{claims}/{invite['id']}/{decision}"
    assert (await client.post(review, headers=auth_headers(owner), json={"version": 2})).status_code == 409
    decided = await client.post(review, headers=auth_headers(owner), json={"version": 1})
    assert decided.status_code == 200, decided.text
    approved = decision == "approve"
    assert decided.json()["status"] == ("used" if approved else "declined")
    assert (await client.get(claims, headers=auth_headers(owner))).json() == []
    assert (await client.post(link + "/claim", headers=auth_headers(other))).status_code == 410
    final = (await client.get(path, headers=auth_headers(owner))).json()
    assert final["has_account"] == approved and final["email_mode"] == "own" and final["email"] == "family@test.com"
    stored = await db.get(TeamMemberInvite, invite["id"])
    assert stored.claim_decided_at and stored.claim_decided_by_id == owner.id
    rows = (await history(db, path))[2:]
    assert [r.action for r in rows] == ["invite.claim_held", *(["membership.claimed"] if approved else []),
                                        "invite.claim_decided"]
    assert all("@" not in (r.details or "") and "@" not in (r.actor_label or "") for r in rows)
    if approved:
        assert json.loads(rows[1].details)["how"] == "reviewed"
    else:
        await send(client, path, owner, mail, other.email)


@pytest.mark.parametrize("collision", ["record_linked", "record_historical", "existing_member"])
@pytest.mark.parametrize("review", [False, True])
async def test_collision_refused_at_claim_and_again_at_review(client, db, team, owner, other, admin, mail,
                                                             collision, review):
    path = await record(client, team, owner, stage="active")
    if collision == "record_linked" and not review:
        earlier, earlier_link = await send(client, path, owner, mail, "first@test.com")
        assert (await client.post(earlier_link + "/claim", headers=auth_headers(admin))).json()["status"] == "held"
    invite, link = await send(client, path, owner, mail, "elsewhere@test.com" if review else other.email)
    if review:
        assert (await client.post(link + "/claim", headers=auth_headers(other))).json()["status"] == "held"
    if collision == "record_historical":
        changed = await client.patch(path + "/membership", headers=auth_headers(owner),
                                     json={"version": 1, "stage": "historical", "historical_disposition": "left",
                                           "historical_on": "2026-12-08"})
        assert changed.status_code == 200
    elif collision == "record_linked":
        # Another valid invitation links the same record before the held review.
        if review:
            _, second = await send(client, path, owner, mail, admin.email)
            assert (await client.post(second + "/claim", headers=auth_headers(admin))).json()["status"] == "linked"
        else:
            approved = await client.post(f"{ROOT}/{team.id}/claims/{earlier['id']}/approve",
                                         headers=auth_headers(owner), json={"version": 1})
            assert approved.status_code == 200
    else:
        db.add(TeamMembership(team_id=team.id, user_id=other.id, stage="historical", created_at=now()))
        await db.commit()
    if review:
        version = (await client.get(path, headers=auth_headers(owner))).json()["version"]
        refused = await client.post(f"{ROOT}/{team.id}/claims/{invite['id']}/approve",
                                    headers=auth_headers(owner), json={"version": version})
    else:
        refused = await client.post(link + "/claim", headers=auth_headers(other))
    assert refused.status_code == 409, refused.text
    if collision == "existing_member":
        assert refused.json()["detail"] == "Your account is already on this team's roster. Ask a team lead to combine the two records."
    rows = await history(db, path)
    assert rows[-1].action == "invite.claim_refused" and "@" not in rows[-1].details
    assert json.loads(rows[-1].details)["invite_id"] == invite["id"]


async def test_concurrent_double_claim_consumed_once(client, db, team, owner, other, mail):
    path = await record(client, team, owner)
    _, link = await send(client, path, owner, mail, other.email)
    results = await asyncio.gather(*(client.post(link + "/claim", headers=auth_headers(other)) for _ in range(2)))
    assert sorted(r.status_code for r in results) == [200, 410]
    assert "used" in next(r for r in results if r.status_code == 410).json()["detail"]
    assert [row.action for row in await history(db, path)].count("membership.claimed") == 1


async def test_deleted_claimant_declined_before_account_id_reuse(client, db, team, owner, admin, other, mail):
    other.callsign = None
    await db.commit()
    path = await record(client, team, owner)
    invite, link = await send(client, path, owner, mail, "family@test.com")
    assert (await client.post(link + "/claim", headers=auth_headers(other))).json()["status"] == "held"
    assert (await client.delete(f"/api/users/{other.id}", headers=auth_headers(admin))).status_code == 204
    stored = await db.get(TeamMemberInvite, invite["id"])
    assert stored.used_by_id is None and stored.claim_decided_by_id == admin.id and stored.claim_decided_at
    assert (await client.get(link)).json()["status"] == "declined"
    assert (await client.get(f"{ROOT}/{team.id}/claims", headers=auth_headers(owner))).json() == []
    held, decision = (await history(db, path))[-2:]
    # No callsign and no name: a plain phrase, never the sign-in address (teams/people.py::account_label).
    assert held.actor_label == "An account without a callsign" and "@" not in held.details
    assert decision.action == "invite.claim_decided"


async def test_review_scope_and_cross_team_ids(client, db, team, owner, other, admin, mail):
    viewer = User(email="reviewer@test.com", callsign="W1STA", is_active=True)
    db.add(viewer)
    await db.flush()
    viewer_member = TeamMembership(team_id=team.id, user_id=viewer.id, stage="active", created_at=now())
    unit = TeamUnit(team_id=team.id, name="North", created_at=now())
    foreign = await create_team(db, owner, name="Elsewhere")
    db.add_all([viewer_member, unit])
    await db.commit()
    managed = await record(client, team, owner, stage="active", units=[unit.id])
    outside = await record(client, team, owner, stage="active")
    invite, link = await send(client, outside, owner, mail, "family@test.com")
    await client.post(link + "/claim", headers=auth_headers(other))
    claims = f"{ROOT}/{team.id}/claims"
    review = f"{claims}/{invite['id']}"
    revoke = outside + f"/invite/{invite['id']}/revoke"
    for viewer_before_grant in (viewer, admin):
        h = auth_headers(viewer_before_grant)
        assert (await client.post(outside + "/invite", headers=h, json={})).status_code == 403
        assert (await client.get(claims, headers=h)).status_code == 403
        assert "invite" not in (await client.get(outside, headers=h)).json()
        for action in ("approve", "decline"):
            assert (await client.post(f"{review}/{action}", headers=h, json={"version": 1})).status_code == 403
    db.add(TeamGrant(membership_id=viewer_member.id, kind="roster_manager", unit_id=unit.id, granted_at=now()))
    await db.commit()
    h = auth_headers(viewer)
    assert (await client.get(claims, headers=h)).json() == []
    assert "invite" not in (await client.get(outside, headers=h)).json()
    assert (await client.post(outside + "/invite", headers=h, json={})).status_code == 403
    assert (await client.post(revoke, headers=h)).status_code == 403
    assert (await client.post(review + "/approve", headers=h, json={"version": 1})).status_code == 403
    inside_invite, inside_link = await send(client, managed, viewer, mail, "second@test.com")
    await client.post(inside_link + "/claim", headers=auth_headers(other))
    [inside] = (await client.get(claims, headers=h)).json()
    assert inside["invite_id"] == inside_invite["id"]
    assert (await client.post(f"{claims}/{inside['invite_id']}/approve", headers=h,
                              json={"version": inside["version"]})).status_code == 200
    for route, data in ((outside + "/invite", {}), (revoke, {}), (review + "/approve", {"version": 1})):
        wrong = route.replace(f"{ROOT}/{team.id}/", f"{ROOT}/{foreign.id}/")
        assert (await client.post(wrong, headers=auth_headers(owner), json=data)).status_code == 404


async def test_invite_budget_combines_schedule_and_roster_sends(client, db, team, owner, mail):
    template = NetTemplate(name="Net", owner_id=owner.id)
    db.add(template)
    await db.flush()
    def schedule_send(address):
        return TeamInvite(template_id=template.id, callsign="W1ABC", invited_by_id=owner.id,
                          email=address, sent_at=now())
    db.add_all([schedule_send("family+one@test.com"), schedule_send("family@test.com")])
    await db.commit()
    path = await record(client, team, owner)
    _, link = await send(client, path, owner, mail, "family+two@test.com")
    refused = await client.post(path + "/invite", headers=auth_headers(owner), json={"email": "family@test.com"})
    assert refused.status_code == 429 and len(mail) == 1
    assert (await client.get(link)).json()["status"] == "open"
    db.add_all([schedule_send(f"person{n}@test.com") for n in range(22)])
    await db.commit()
    refused = await client.post(path + "/invite", headers=auth_headers(owner), json={"email": "fresh@test.com"})
    assert refused.status_code == 429 and len(mail) == 1


async def test_public_lookup_rate_limit(client):
    for _ in range(30):
        assert (await client.get(ROOT + "/invites/unknown")).status_code == 404
    assert (await client.get(ROOT + "/invites/different")).status_code == 429
