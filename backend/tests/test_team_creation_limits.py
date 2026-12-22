"""
Creating a team follows the schedule creation limits (M1-8).

One check serves both (services/creation_limits.py): account age, nets
participated in and admin early access are the same, and the daily limit is the
same number counted separately. tests/test_schedule_eligibility.py covers the
schedule side.
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.email_service import EmailService
from app.models import AppSettings, CheckIn, Net, Team
from app.services.creation_limits import SCHEDULE_REQUIREMENTS_NOT_MET
from tests.conftest import auth_headers


async def _age(db, user, days: int):
    user.created_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    await db.commit()


async def _established(db, user):
    """Old enough and checked into a net: meets both requirements."""
    await _age(db, user, 30)
    net = Net(name="Test Net")
    db.add(net)
    await db.flush()
    db.add(CheckIn(net_id=net.id, callsign=user.callsign, name="", location=""))
    await db.commit()


async def _limit(db, per_day: int):
    db.add(AppSettings(id=1, schedule_max_per_day=per_day))
    await db.commit()


async def _ask(client, user, path="/api/teams/eligibility"):
    response = await client.get(path, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    return response.json()


async def _team(client, user, name="County", **body):
    return await client.post("/api/teams", headers=auth_headers(user), json={"name": name, **body})


async def _schedule(client, user, name="Weekly"):
    return await client.post("/api/templates/", headers=auth_headers(user), json={"name": name})


@pytest.fixture
def sent(monkeypatch):
    calls = []

    async def _record(*args, **kwargs):
        calls.append(kwargs or args)

    monkeypatch.setattr(EmailService, "send_early_access_request", staticmethod(_record))
    return calls


# ========== ACCOUNT AGE AND PARTICIPATION ==========

async def test_too_new_and_no_nets_are_refused_like_a_schedule(client, db, owner):
    expected = {
        1: "Your account must be at least 7 days old to create {}. Please wait 6 more day(s).",
        30: "You must participate in at least 1 net(s) before creating {}. You have participated in 0.",
    }
    for days, message in expected.items():
        await _age(db, owner, days)
        for noun, saved, path in (
            ("teams", await _team(client, owner), "/api/teams/eligibility"),
            ("schedules", await _schedule(client, owner), "/api/templates/eligibility"),
        ):
            detail = {"code": SCHEDULE_REQUIREMENTS_NOT_MET, "message": message.format(noun)}
            assert saved.status_code == 403
            assert saved.json()["detail"] == detail
            assert await _ask(client, owner, path) == {"eligible": False, **detail}
    assert (await client.get("/api/teams", headers=auth_headers(owner))).json()["my_teams"] == []


@pytest.mark.parametrize("kind", ["team", "section"])
async def test_established_account_creates_either_kind(client, db, owner, kind):
    await _established(db, owner)

    assert await _ask(client, owner) == {"eligible": True, "message": "", "code": None}
    assert (await _team(client, owner, kind=kind)).status_code == 201


@pytest.mark.parametrize("kind", ["team", "section"])
async def test_new_account_is_refused_either_kind(client, owner, kind):
    assert (await _team(client, owner, kind=kind)).status_code == 403


async def test_early_access_lifts_age_and_participation(client, db, owner):
    assert (await _team(client, owner)).status_code == 403
    owner.schedule_age_bypass = True
    await db.commit()

    assert (await _ask(client, owner))["eligible"] is True
    assert (await _team(client, owner)).status_code == 201


async def test_eligibility_needs_sign_in(client):
    assert (await client.get("/api/teams/eligibility")).status_code == 401


# ========== DAILY LIMIT ==========

async def test_daily_limit_counts_teams_and_schedules_separately(client, db, owner):
    await _established(db, owner)
    await _limit(db, 1)

    assert (await _schedule(client, owner)).status_code == 201
    # A schedule at its limit leaves the team slot open.
    assert (await _team(client, owner)).status_code == 201

    refused = await _team(client, owner, name="Second")
    message = "You have reached the daily limit of 1 teams. Please try again tomorrow."
    assert refused.status_code == 403
    assert refused.json()["detail"] == message
    assert await _ask(client, owner) == {"eligible": False, "message": message, "code": None}
    assert (await _schedule(client, owner, name="Second")).json()["detail"] == \
        "You have reached the daily limit of 1 schedules. Please try again tomorrow."


async def test_early_access_does_not_lift_the_daily_limit(client, db, owner):
    owner.schedule_age_bypass = True
    await db.commit()
    await _limit(db, 1)

    assert (await _team(client, owner)).status_code == 201
    assert (await _team(client, owner, name="Second")).status_code == 403


async def test_yesterdays_team_does_not_count(client, db, owner):
    await _established(db, owner)
    await _limit(db, 1)
    db.add(Team(name="Old", created_by_id=owner.id, created_at=datetime.now(timezone.utc) - timedelta(days=1)))
    await db.commit()

    assert (await _team(client, owner)).status_code == 201


async def test_archived_team_still_counts(client, db, owner):
    await _established(db, owner)
    await _limit(db, 1)
    created = (await _team(client, owner)).json()
    archived = await client.post(f"/api/teams/{created['id']}/archive", headers=auth_headers(owner),
                                 json={"version": created["version"]})
    assert archived.status_code == 200, archived.text

    assert (await _team(client, owner, name="Second")).status_code == 403


# ========== ADMINS ==========

@pytest.mark.real_admin_mode
async def test_admin_bypasses_only_in_admin_mode(client, admin):
    refused = await _team(client, admin)
    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == SCHEDULE_REQUIREMENTS_NOT_MET


async def test_admin_in_admin_mode_creates(client, db, admin):
    await _limit(db, 1)

    assert (await _team(client, admin)).status_code == 201
    assert (await _team(client, admin, name="Second")).status_code == 201


# ========== EARLY ACCESS REQUEST ==========

async def test_team_refusal_can_request_early_access(client, db, owner, admin, sent):
    response = await client.post("/api/templates/early-access-request", headers=auth_headers(owner),
                                 json={"note": "County team", "creating": "teams"})

    assert response.status_code == 200, response.text
    assert [call["to_email"] for call in sent] == [admin.email]


async def test_request_when_not_needed_says_teams(client, db, owner, admin, sent):
    await _established(db, owner)

    response = await client.post("/api/templates/early-access-request", headers=auth_headers(owner),
                                 json={"creating": "teams"})

    assert response.status_code == 400
    assert response.json()["detail"] == "You don't need early access to create teams."
    assert sent == []
