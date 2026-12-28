"""Team announcements (app/teams/announcements.py).

Pinned: who sends and who reads; that the sender never learns who hid or read
one; that the email carries the whole message, cleaned, once to each address,
and to nobody who turned it off; that a county's leader stops with the link;
and the limit. Synthetic data only.
"""
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import func, select, update

from app.models import (
    Team, TeamAnnouncement, TeamAnnouncementRecipient, TeamHistory, TeamMemberProfile, TeamMembership, User,
)
from app.teams import announcements as N
from app.teams.deletion import purge_due_teams
from tests.conftest import auth_headers
from tests.test_section_check_ins import w  # noqa: F401
from tests.test_teams_county_leaders import LEADERS, ask, c, unlink  # noqa: F401  (a section with two county teams)
from tests.test_teams_custom_fields import call

pytestmark = pytest.mark.asyncio
SUBJECT, MESSAGE = "MECN at 0900", "On **3.940** MHz.\n\nBring a <b>log</b> [plan](https://example.com/plan) [x](javascript:alert(1))"
NOW = "/announcements-now"


@pytest_asyncio.fixture
async def a(c):  # noqa: F811
    c.admin, c.path = c.users["team_admin"], f"/{c.team.id}/announcements"
    return c


@pytest.fixture
def outbox(monkeypatch):
    sent = []

    async def fake(to_email, subject, html_content, unsubscribe_token=None, unsubscribe_list=None, **_):
        if fake.broken:
            raise OSError("no route")
        sent.append(dict(to=to_email, subject=subject, html=html_content, list=unsubscribe_list))
        return True
    fake.broken = False
    monkeypatch.setattr("app.email.team_announcement.send_email", fake)
    monkeypatch.setattr("app.config.settings.email_enabled", True)
    sent_by.fake = fake
    return sent


def sent_by():
    return sent_by.fake


async def say(a, user=None, status=201, path=None, **extra):
    page = await ask(a, "POST", path or a.path, user or a.admin,
                     {"subject": SUBJECT, "message": MESSAGE, "audience": {"kind": "team"}, **extra}, status)
    return page["announcements"][0] if status == 201 else page


async def member_id(a, key):
    return await a.db.scalar(select(TeamMembership.id).where(
        TeamMembership.team_id == a.team.id, TeamMembership.user_id == a.users[key].id))


# ========== WHO SENDS AND WHO READS ==========

async def test_the_people_it_names_read_it_and_nobody_else(a):
    row = await say(a, audience={"kind": "people", "membership_ids": [await member_id(a, "member")]}, exercise=True)
    assert row["audience"]["people"] == 1 and row["sent_by"] and row["exercise"]
    mine = await ask(a, "GET", a.path, a.users["member"])
    assert [r["subject"] for r in mine["announcements"]] == [SUBJECT] and mine["announcements"][0]["audience"] is None
    assert not mine["may_send"] and not mine["announcements"][0]["may_delete"]
    assert [r["message"] for r in await ask(a, "GET", NOW, a.users["member"])] == [MESSAGE]
    assert (await ask(a, "GET", a.path, a.users["teammate"]))["announcements"] == []
    for user in (a.users["teammate"], a.users["stranger"], a.lead, a.users["support"]):
        assert await ask(a, "GET", NOW, user) == []
        assert (await call(a.client, "POST", f"{a.path}/{row['id']}/hide", user)).status_code == 404
    for user in (a.users["stranger"], a.lead, a.users["support"], None):
        assert (await call(a.client, "GET", a.path, user)).status_code in (401, 403, 404)
    assert (await call(a.client, "GET", NOW, None)).json() == []


async def test_who_may_send(a):
    body = {"subject": SUBJECT, "message": MESSAGE, "audience": {"kind": "team"}}
    for key in ("teammate", "stranger", "support"):
        assert (await call(a.client, "POST", a.path, a.users[key], body)).status_code in (403, 404), key
    # A unit's manager reaches their unit and no further.
    await say(a, a.users["unit_in"], 403)
    row = await say(a, a.users["unit_in"], audience={"kind": "people", "membership_ids": [await member_id(a, "member")]})
    assert row["may_delete"]
    assert (await call(a.client, "DELETE", f"{a.path}/{row['id']}", a.users["roster_mgr"])).status_code == 403
    for bad in ({"subject": " "}, {"message": ""}, {"message": "x" * 5001}, {"show_days": 31}):
        assert (await call(a.client, "POST", a.path, a.admin, {**body, **bad})).status_code == 422, bad
    # It becomes an email's subject, so it is one line.
    assert (await say(a, subject="Net\r\nBcc: x@example.com"))["subject"] == "Net Bcc: x@example.com"
    a.team.archived_at = datetime.now(timezone.utc)
    await a.db.commit()
    assert (await call(a.client, "POST", a.path, a.admin, body)).status_code == 403
    assert (await call(a.client, "DELETE", f"{a.path}/{row['id']}", a.admin)).status_code == 403


async def test_hiding_is_private_and_showing_ends(a):
    row = await say(a, show_days=1)
    before = await ask(a, "GET", a.path, a.admin)
    await ask(a, "POST", f"{a.path}/{row['id']}/hide", a.users["teammate"], status=204)
    assert await ask(a, "GET", NOW, a.users["teammate"]) == [] and len(await ask(a, "GET", NOW, a.users["member"])) == 1
    assert await ask(a, "GET", a.path, a.admin) == before  # nothing about it for the sender
    assert len((await ask(a, "GET", a.path, a.users["teammate"]))["announcements"]) == 1  # still on the page
    await a.db.execute(update(TeamAnnouncement).values(show_until=datetime.now(timezone.utc) - timedelta(minutes=1)))
    await a.db.commit()
    assert await ask(a, "GET", NOW, a.users["member"]) == []


async def test_deleting_and_history(a):
    row = await say(a)
    await ask(a, "DELETE", f"{a.path}/{row['id']}", a.admin, status=204)
    assert await ask(a, "GET", NOW, a.users["member"]) == []
    assert not await a.db.scalar(select(func.count(TeamAnnouncementRecipient.id)))
    rows = (await a.db.scalars(select(TeamHistory).where(TeamHistory.action.like("announcement.%")))).all()
    assert {r.action for r in rows} == {"announcement.sent", "announcement.deleted"}
    assert all(SUBJECT in r.details and "3.940" not in r.details for r in rows)


async def test_a_day_has_a_limit_that_deleting_does_not_lift(a, monkeypatch):
    monkeypatch.setattr(N, "A_DAY", 2)
    row = await say(a)
    await say(a)
    await ask(a, "DELETE", f"{a.path}/{row['id']}", a.admin, status=204)
    assert "24 hours" in await say(a, status=429)
    await a.db.execute(update(TeamHistory).values(created_at=datetime.now(timezone.utc) - timedelta(hours=25)))
    await a.db.commit()
    await say(a)


async def test_pages(a, monkeypatch):
    monkeypatch.setattr(N, "A_PAGE", 2)
    ids = [(await say(a, subject=f"Number {i}"))["id"] for i in range(5)]
    for user in (a.admin, a.users["member"]):
        seen, before = [], None
        while True:
            page = await ask(a, "GET", a.path + (f"?before={before}" if before else ""), user)
            seen += [r["id"] for r in page["announcements"]]
            before = page["before"]
            if before is None:
                break
        assert seen == ids[::-1]


# ========== EMAIL ==========

async def test_the_email_has_the_message(a, outbox):
    row = await say(a, exercise=True, subject="Net <time>")
    assert len(outbox) == len({mail["to"] for mail in outbox}) and a.users["stranger"].email not in {m["to"] for m in outbox}
    mail = next(m for m in outbox if m["to"] == a.users["member"].email)
    assert mail["subject"].startswith("EXERCISE: ") and "not a real emergency" in mail["html"]
    assert "<strong>3.940</strong>" in mail["html"] and "https://example.com/plan" in mail["html"]
    assert "Net &lt;time&gt;" in mail["html"] and "<b>log" not in mail["html"] and 'href="javascript' not in mail["html"]
    assert f"/teams/{a.team.id}/announcements" in mail["html"]
    page = (await ask(a, "GET", a.path, a.admin))["announcements"][0]["audience"]
    assert page["emailed"] == len(outbox) and page["sending"] == 0
    assert "Avery Paper" in [p["name"] for p in page["not_emailed"]]  # a record with no account
    before = len(outbox)
    assert await N.send_waiting(a.db) == 0 and len(outbox) == before  # once
    assert row["id"]


@pytest.mark.parametrize("field", ["notify_team_announcements", "email_notifications", "is_active"])
async def test_no_email_to_those_who_turned_it_off(a, outbox, field):
    await a.db.execute(update(User).where(User.id == a.users["member"].id).values({field: False}))
    await a.db.commit()
    await say(a)
    assert outbox and a.users["member"].email not in {mail["to"] for mail in outbox}
    page = (await ask(a, "GET", a.path, a.admin))["announcements"][0]["audience"]
    # Named with the others, with nothing about why.
    assert any(set(p) == {"membership_id", "name", "callsign", "county"} for p in page["not_emailed"])
    assert await member_id(a, "member") in [p["membership_id"] for p in page["not_emailed"]]


async def test_its_own_unsubscribe(a, outbox):
    user = a.users["member"]
    user.unsubscribe_token = "synthetic-token"
    await a.db.commit()
    await say(a)
    assert next(m for m in outbox if m["to"] == user.email)["list"] == "team_announcements"
    got = await a.client.get("/api/auth/unsubscribe?token=synthetic-token&list=team_announcements")
    assert got.status_code == 200
    await a.db.refresh(user)
    assert (user.notify_team_announcements, user.notify_team_deployments, user.email_notifications) == (False, True, True)
    saved = await a.client.put("/api/users/me", json={"notify_team_announcements": True}, headers=auth_headers(user))
    assert saved.json()["notify_team_announcements"] is True


async def test_a_restart_and_a_failure(a, outbox, monkeypatch):
    monkeypatch.setattr(N, "schedule_emails", lambda *_: None)
    first = await say(a)
    assert (await ask(a, "GET", a.path, a.admin))["announcements"][0]["audience"]["sending"] > 0
    assert await N.send_waiting(a.db) == len(outbox) > 0
    second = await say(a)
    late = datetime.now(timezone.utc) + timedelta(minutes=31)
    outbox.clear()
    assert await N.send_waiting(a.db, late) == 0 and not outbox  # hours late is worse than not at all
    sent_by().broken = True
    assert await N.send_emails(a.db, second["id"]) == 0
    sent_by().broken = False
    assert await N.send_emails(a.db, second["id"]) == 0 and first["id"] != second["id"]


async def test_two_records_with_one_address_get_one(a, outbox):
    for key in ("member", "teammate"):
        await a.db.execute(update(TeamMemberProfile).where(TeamMemberProfile.membership_id == await member_id(a, key))
                           .values(email_mode="own", email="shared@example.com"))
    await a.db.commit()
    await say(a)
    assert [m["to"] for m in outbox].count("shared@example.com") == 1


# ========== A SECTION'S, TO ITS COUNTIES' LEADERS ==========

async def test_county_leaders(a, outbox):
    row = await say(a, a.lead, path=f"/{a.section}/announcements", audience=LEADERS)
    assert row["audience"]["groups"] == ["County leaders"] and row["audience"]["people"] == 3
    assert sorted(m["to"] for m in outbox) == sorted([a.ec.email, a.oak_ec.email])
    # The link opens their own team's page, where it is listed.
    assert f"/teams/{a.team.id}/announcements" in next(m for m in outbox if m["to"] == a.ec.email)["html"]
    listed = (await ask(a, "GET", a.path, a.ec))["announcements"]
    assert [(r["id"], r["team"]["id"], r["audience"], r["may_delete"]) for r in listed] == [(row["id"], a.section, None, False)]
    assert (await ask(a, "GET", a.path, a.admin))["announcements"] == []  # not their administrator's
    assert (await call(a.client, "GET", f"/{a.section}/announcements", a.ec)).status_code in (403, 404)
    assert [r["id"] for r in await ask(a, "GET", NOW, a.ec)] == [row["id"]]
    await unlink(a)
    await a.db.commit()
    assert await ask(a, "GET", NOW, a.ec) == [] and (await ask(a, "GET", a.path, a.ec))["announcements"] == []
    assert [r["id"] for r in await ask(a, "GET", NOW, a.oak_ec)] == [row["id"]]
    await say(a, status=422, audience=LEADERS)


async def test_download_and_team_deletion(a):
    await say(a)
    rows = await N.own_download(a.db, await member_id(a, "member"))
    assert [(r["subject"], r["message"]) for r in rows] == [(SUBJECT, MESSAGE)]
    team = await a.db.get(Team, a.team.id)
    team.archived_at = team.delete_after = datetime.now(timezone.utc) - timedelta(days=1)
    await a.db.commit()
    assert await purge_due_teams(a.db, datetime.now(timezone.utc)) == [a.team.id]
    assert not await a.db.scalar(select(func.count(TeamAnnouncement.id)))
    assert not await a.db.scalar(select(func.count(TeamAnnouncementRecipient.id)))
