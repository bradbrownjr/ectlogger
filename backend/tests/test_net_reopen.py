"""Reopening a net closed by mistake (app/services/net_reopen.py).

Pinned:
- it carries on: same start time, check-ins and roles, no second "net is
  starting" email, and the inactivity timer starts over
- whoever may close it may reopen it, for 24 hours
- the next log says it replaces the one that went out, and none goes out when
  nothing in the log changed
- closing a net that was never reopened is unchanged
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import AuditEvent, ChatMessage, CheckIn, CheckInRevision, Net, NetRole, NetStatus, User
from app.ncs_reminder_service import NCSReminderService
from app.services import net_closure
from app.services.net_closure import compute_auto_close_at
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio


@pytest.fixture
def mail(monkeypatch):
    """What each log email said: (subject, html)."""
    from app.email import net_logs
    sent = []

    async def fake(email, rendered, unsubscribe_token=None):
        sent.append((rendered.subject, rendered.html))
    monkeypatch.setattr(net_logs, "_send", fake)
    return sent


async def ran(client, db, owner, callsigns=("W1AW", "K1ABC"), **values):
    """A net started an hour ago with stations on it."""
    created = await client.post("/api/nets/", json={"name": "Weekly Net"}, headers=auth_headers(owner))
    net_id = created.json()["id"]
    await client.post(f"/api/nets/{net_id}/start", headers=auth_headers(owner))
    net = await db.get(Net, net_id, populate_existing=True)
    net.started_at = datetime.utcnow().replace(microsecond=0) - timedelta(hours=1)
    for key, value in values.items():
        setattr(net, key, value)
    await db.commit()
    for callsign in callsigns:
        await check_in(client, owner, net_id, callsign)
    return net_id


async def check_in(client, user, net_id, callsign):
    r = await client.post(f"/api/check-ins/nets/{net_id}/check-ins", json={"callsign": callsign}, headers=auth_headers(user))
    assert r.status_code in (200, 201), r.text
    return r.json()


async def do(client, user, net_id, action, status=200, body=None):
    r = await client.post(f"/api/nets/{net_id}/{action}", json=body, headers=auth_headers(user))
    assert r.status_code == status, r.text
    return r.json()


async def row(db, net_id):
    return await db.get(Net, net_id, populate_existing=True)


async def test_it_carries_on(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    net = await row(db, net_id)
    started, announced = net.started_at, net.start_notification_sent_at
    roles = len((await db.scalars(select(NetRole).where(NetRole.net_id == net_id))).all())
    await do(client, owner, net_id, "close")
    body = await do(client, owner, net_id, "reopen")
    assert body["status"] == "active" and body["closed_at"] is None and body["log_sent_at"] is None and body["reopened_at"]
    net = await row(db, net_id)
    assert (net.started_at, net.start_notification_sent_at) == (started, announced)
    assert len((await db.scalars(select(NetRole).where(NetRole.net_id == net_id))).all()) == roles
    # No extra check-in for whoever reopened it, unlike Start
    assert len((await db.scalars(select(CheckIn).where(CheckIn.net_id == net_id))).all()) == 3
    said = (await db.scalars(select(ChatMessage.message).where(ChatMessage.net_id == net_id).order_by(ChatMessage.id.desc()))).first()
    assert said == f"Net reopened by {owner.callsign}"
    assert await db.scalar(select(AuditEvent.id).where(AuditEvent.action == "net.reopened"))
    await check_in(client, owner, net_id, "N1NEW")  # stations can check in again


async def test_the_next_log_says_it_replaces_the_first(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    assert len(mail) == 1 and mail[0][0].startswith("📻 Net Log: ") and "replaces" not in mail[0][1]
    first = (await row(db, net_id)).log_sent_at
    await do(client, owner, net_id, "reopen")
    await check_in(client, owner, net_id, "N1NEW")
    closed = await do(client, owner, net_id, "close")
    assert len(mail) == 2 and mail[1][0].startswith("📻 Corrected Net Log: ")
    assert f"This log replaces the one sent {first:%Y-%m-%d %H:%M}" in mail[1][1] and "N1NEW" in mail[1][1]
    assert closed["log_replaces_sent_at"] and closed["log_revision"] == 0 and closed["log_sent_at"] > closed["reopened_at"]
    # Sent again later, it still says so
    await do(client, owner, net_id, "resend-log", 202, {"to": "subscribers"})
    assert len(mail) == 3 and "replaces the one sent" in mail[2][1]


async def test_no_second_log_when_nothing_changed(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    first = await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen")
    again = await do(client, owner, net_id, "close")
    assert len(mail) == 1
    assert again["closed_at"][:19] == first["closed_at"][:19] and again["log_replaces_sent_at"] is None
    assert again["log_sent_at"] < again["reopened_at"]
    # And once more, this time with something new
    await do(client, owner, net_id, "reopen")
    await client.post(f"/api/chat/nets/{net_id}/messages", json={"message": "73 all"}, headers=auth_headers(owner))
    await do(client, owner, net_id, "close")
    assert len(mail) == 2


async def test_the_ics309_says_so_too(client, db, owner, mail):
    net_id = await ran(client, db, owner, ics309_enabled=True)
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen")
    await check_in(client, owner, net_id, "N1NEW")
    await do(client, owner, net_id, "close")
    assert mail[1][0].startswith("📋 Corrected ICS-309") and "replaces the one sent" in mail[1][1]


async def test_corrections_to_the_first_log_are_set_aside(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    rows = (await client.get(f"/api/check-ins/nets/{net_id}/check-ins", headers=auth_headers(owner))).json()

    async def fix(name):
        r = await client.put(f"/api/check-ins/check-ins/{rows[-1]['id']}", json={"name": name}, headers=auth_headers(owner))
        assert r.status_code == 200, r.text
    await fix("Pat")
    assert (await row(db, net_id)).log_revision == 1
    await do(client, owner, net_id, "reopen")
    live = (await client.get(f"/api/check-ins/nets/{net_id}/check-ins", headers=auth_headers(owner))).json()
    assert not any(r.get("corrected") for r in live)
    # Corrected since it was sent, so a new one goes even with no other change
    await do(client, owner, net_id, "close")
    assert len(mail) == 2
    await fix("Robin")
    revisions = (await client.get(f"/api/nets/{net_id}/revisions", headers=auth_headers(owner))).json()
    assert [r["number"] for r in revisions] == [0, 1] and revisions[1]["summary"] == "name"
    fixed = [r for r in (await client.get(f"/api/check-ins/nets/{net_id}/check-ins", headers=auth_headers(owner))).json() if r.get("corrected")]
    assert [r["original_values"]["name"] for r in fixed] == ["Pat"]
    assert len((await db.scalars(select(CheckInRevision).where(CheckInRevision.net_id == net_id))).all()) == 2  # both kept


async def test_finishing_the_log_later(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close", body={"hold_log": True})
    assert (await do(client, owner, net_id, "reopen"))["log_held_since"] is None
    closed = await do(client, owner, net_id, "close")
    assert len(mail) == 1 and closed["log_replaces_sent_at"] is None  # none went out before
    await do(client, owner, net_id, "reopen")
    await do(client, owner, net_id, "close", body={"hold_log": True})  # asked for, so it is held
    assert (await row(db, net_id)).log_held_since and len(mail) == 1
    await do(client, owner, net_id, "send-log")
    assert len(mail) == 2 and "replaces the one sent" in mail[1][1]


async def test_who_and_when(client, db, owner, other, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "reopen", 400)  # still running
    await do(client, owner, net_id, "close")
    await do(client, other, net_id, "reopen", 403)
    db.add(NetRole(net_id=net_id, user_id=other.id, role="LOGGER"))
    await db.commit()
    await do(client, other, net_id, "reopen")
    await do(client, owner, net_id, "close")
    net = await row(db, net_id)
    net.closed_at = datetime.utcnow() - timedelta(hours=25)
    await db.commit()
    assert "24 hours" in (await do(client, owner, net_id, "reopen", 400))["detail"]
    for status in (NetStatus.ARCHIVED, NetStatus.CANCELLED, NetStatus.SCHEDULED):
        net.status, net.closed_at = status, datetime.utcnow()
        await db.commit()
        await do(client, owner, net_id, "reopen", 400)


async def test_not_over_and_over(client, db, owner, mail):
    """Each changed log emails the net's list, so a loop is refused."""
    net_id = await ran(client, db, owner)
    for _ in range(5):
        await do(client, owner, net_id, "close")
        await do(client, owner, net_id, "reopen")
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen", status=429)


async def test_a_lobby_goes_back_to_a_lobby(client, db, owner, mail):
    net_id = await ran(client, db, owner, status=NetStatus.LOBBY, started_at=None,
                       scheduled_start_time=datetime.utcnow() + timedelta(minutes=20))
    await do(client, owner, net_id, "close")
    body = await do(client, owner, net_id, "reopen")
    assert body["status"] == "lobby" and body["started_at"] is None
    await do(client, owner, net_id, "close")


async def test_the_inactivity_timer_starts_over(client, db, owner, mail):
    net_id = await ran(client, db, owner, auto_close_after_minutes=60)
    for model, column in ((CheckIn, "checked_in_at"), (ChatMessage, "created_at")):
        for item in (await db.scalars(select(model).where(model.net_id == net_id))).all():
            setattr(item, column, datetime.utcnow() - timedelta(hours=3))
            if model is CheckIn:
                item.updated_at = datetime.utcnow() - timedelta(hours=3)
    await db.commit()
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen")
    left = await compute_auto_close_at(db, await row(db, net_id)) - datetime.now(timezone.utc)
    assert timedelta(minutes=58) < left <= timedelta(minutes=60)
    assert NCSReminderService  # the scheduler closes by the same figure (test_net_auto_close.py)


async def test_a_log_still_on_its_way_waits(client, db, owner, mail, monkeypatch):
    """Reopened before the close's own email went: that copy is dropped."""
    held = []
    monkeypatch.setattr(net_closure, "schedule_net_log", lambda tasks, session, *a, **k: held.append((session.bind, *a)))
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen")
    await net_closure._send_net_log_by_id(*held[0])
    assert mail == []


async def test_a_demo_net_is_not_deleted_while_it_is_back(client, db, owner, mail):
    net_id = await ran(client, db, owner, is_demo=True)
    await do(client, owner, net_id, "close")
    assert (await row(db, net_id)).delete_after
    await do(client, owner, net_id, "reopen")
    assert (await row(db, net_id)).delete_after is None
    assert await db.scalar(select(User.id))
