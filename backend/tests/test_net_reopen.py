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
    net.close_recorded_at = datetime.utcnow() - timedelta(hours=25)
    await db.commit()
    assert "24 hours" in (await do(client, owner, net_id, "reopen", 400))["detail"]
    for status in (NetStatus.ARCHIVED, NetStatus.CANCELLED, NetStatus.SCHEDULED):
        net.status, net.closed_at, net.close_recorded_at = status, datetime.utcnow(), datetime.utcnow()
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
    monkeypatch.setattr(net_closure, "schedule_net_log", lambda tasks, session, *a, **k: held.append((session.bind, a, k)))
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen")
    bind, a, k = held[0]
    await net_closure._send_net_log_by_id(bind, *a, **k)
    assert mail == []


async def test_a_demo_net_is_not_deleted_while_it_is_back(client, db, owner, mail):
    net_id = await ran(client, db, owner, is_demo=True)
    await do(client, owner, net_id, "close")
    assert (await row(db, net_id)).delete_after
    await do(client, owner, net_id, "reopen")
    assert (await row(db, net_id)).delete_after is None
    assert await db.scalar(select(User.id))


# ========== A log goes out once, for the close it belongs to ==========

@pytest.fixture
def waiting(monkeypatch):
    """Log emails that are scheduled but haven't gone yet; run one with go()."""
    jobs = []
    monkeypatch.setattr(net_closure, "schedule_net_log",
                        lambda tasks, session, *a, **k: jobs.append((session.bind, a, k)))

    async def go(n):
        bind, a, k = jobs[n]
        await net_closure._send_net_log_by_id(bind, *a, **k)
    go.jobs = jobs
    return go


async def test_reopened_before_the_log_went_out_still_sends_one(client, db, owner, mail, waiting):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen")
    await waiting(0)
    assert mail == []
    closed = await do(client, owner, net_id, "close")  # nothing changed, but nobody has the log
    assert len(waiting.jobs) == 2 and closed["log_replaces_sent_at"] is None
    await waiting(0)
    assert mail == []
    await waiting(1)
    await waiting(1)
    assert len(mail) == 1


async def test_an_old_log_email_never_sends_a_held_log(client, db, owner, mail, waiting):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen")
    await check_in(client, owner, net_id, "N1NEW")
    await do(client, owner, net_id, "close", body={"hold_log": True})
    await waiting(0)
    assert mail == [] and (await row(db, net_id)).log_held_since


async def test_two_people_reopening_at_once(client, db, owner, mail, monkeypatch):
    from app.services import net_reopen
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    real, answers = net_reopen.reopened_too_often, []

    async def slow(session, net):
        monkeypatch.setattr(net_reopen, "reopened_too_often", real)
        answers.append(await client.post(f"/api/nets/{net_id}/reopen", headers=auth_headers(owner)))
        return await real(session, net)
    monkeypatch.setattr(net_reopen, "reopened_too_often", slow)
    second = await client.post(f"/api/nets/{net_id}/reopen", headers=auth_headers(owner))
    assert (answers[0].status_code, second.status_code) == (200, 409)
    assert len((await db.scalars(select(AuditEvent.id).where(AuditEvent.action == "net.reopened"))).all()) == 1
    assert (await row(db, net_id)).status == NetStatus.ACTIVE


@pytest.mark.parametrize("before, after", [
    (dict(topic_of_week_enabled=True, topic_of_week_prompt="Old?"), dict(topic_of_week_prompt="New?")),
    (dict(poll_enabled=True, poll_question="Old?"), dict(poll_question="New?")),
    (dict(), dict(ics309_enabled=True)),
    (dict(report_sections='["figures"]'), dict(report_sections='["figures", "chat_log"]')),
])
async def test_a_change_the_email_shows_sends_a_new_one(client, db, owner, mail, before, after):
    net_id = await ran(client, db, owner, **before)
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen")
    net = await row(db, net_id)
    for key, value in after.items():
        setattr(net, key, value)
    await db.commit()
    await do(client, owner, net_id, "close")
    assert len(mail) == 2


@pytest.fixture
def as_production(prod_db):
    """Requests get a session that never autoflushes, as production's do."""
    from app.database import get_db
    from app.main import app
    before = app.dependency_overrides.get(get_db)

    async def session():
        prod_db.expire_all()
        yield prod_db
    app.dependency_overrides[get_db] = session
    yield
    app.dependency_overrides[get_db] = before


@pytest.mark.parametrize("values", [
    dict(), dict(ics309_enabled=True), dict(report_sections='["figures", "chat_log", "report_link", "announcements"]'),
    dict(ics309_enabled=True, report_sections='["figures", "chat_log", "ics309_log"]'),
    dict(propagation_logging_enabled=True, traffic_enabled=True),
])
async def test_nothing_changed_with_an_ncs_who_never_came(client, db, owner, other, mail, as_production, values):
    net_id = await ran(client, db, owner, **values)
    db.add(NetRole(net_id=net_id, user_id=other.id, role="NCS"))
    await db.commit()
    await do(client, owner, net_id, "close")
    first = len(mail)
    assert first
    await do(client, owner, net_id, "reopen")
    await do(client, owner, net_id, "close")
    assert len(mail) == first


async def test_a_lobby_closed_twice_sends_one_log(client, db, owner, mail):
    net_id = await ran(client, db, owner, status=NetStatus.LOBBY, started_at=None,
                       scheduled_start_time=datetime.utcnow() + timedelta(minutes=20))
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen")
    await do(client, owner, net_id, "close")
    assert len(mail) == 1


async def test_a_pause_after_reopening(client, db, owner, mail):
    """Reopened with its NCS checked out, it is paused. The time away belongs to
    a new log only: one that still stands keeps the figures it had."""
    net_id = await ran(client, db, owner)
    mine = (await db.scalars(select(CheckIn).where(CheckIn.net_id == net_id, CheckIn.user_id == owner.id))).first()
    mine.status = "CHECKED_OUT"
    net = await row(db, net_id)
    net.total_paused_seconds = 120
    await db.commit()
    await do(client, owner, net_id, "close")
    assert (await do(client, owner, net_id, "reopen"))["paused_at"]
    closed = await do(client, owner, net_id, "close")
    assert (closed["paused_at"], closed["total_paused_seconds"], len(mail)) == (None, 120, 1)


async def test_the_24_hours_count_from_the_closing(client, db, owner, mail):
    """Not from the end time, which can be edited."""
    net_id = await ran(client, db, owner)
    closed = await do(client, owner, net_id, "close")
    assert closed["reopen_until"]
    net = await row(db, net_id)
    net.close_recorded_at = datetime.utcnow() - timedelta(hours=25)
    await db.commit()
    for end in (datetime.utcnow(), datetime.utcnow() + timedelta(days=365)):
        r = await client.put(f"/api/nets/{net_id}", json={"closed_at": end.isoformat()}, headers=auth_headers(owner))
        assert r.status_code == 200, r.text
        await do(client, owner, net_id, "reopen", 400)
    net = await row(db, net_id)
    net.close_recorded_at = datetime.utcnow() + timedelta(days=1)
    await db.commit()
    await do(client, owner, net_id, "reopen", 400)


async def test_a_held_log_reopened_as_it_was_about_to_send_itself(client, db, owner, mail, monkeypatch):
    """The scheduler read the net as held; by its turn it is running again."""
    from app.services import net_log_hold
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close", body={"hold_log": True})
    net = await row(db, net_id)
    net.log_hold_send_at = datetime.utcnow() - timedelta(minutes=1)
    await db.commit()
    from sqlalchemy import update
    execute, seen = db.execute, []

    async def then_reopen(statement, *a, **k):
        result = await execute(statement, *a, **k)
        if not seen:
            seen.append(1)
            await execute(update(Net).where(Net.id == net_id).values(status=NetStatus.ACTIVE, log_held_since=None)
                          .execution_options(synchronize_session=False))
        return result
    monkeypatch.setattr(db, "execute", then_reopen)
    assert await net_log_hold.send_due_held_logs(db) == 0
    monkeypatch.undo()
    net = await row(db, net_id)
    assert net.log_sent_at is None and net.status == NetStatus.ACTIVE


async def test_a_correction_that_was_waiting_when_the_net_reopened(client, db, owner, mail):
    """It read a sent log, then the net reopened: an ordinary edit now."""
    from sqlalchemy import update
    from app.services.log_corrections import lock_sent_log, record_check_in_changes, snapshot_check_in
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    net = await row(db, net_id)
    station = (await db.scalars(select(CheckIn).where(CheckIn.net_id == net_id))).first()
    before = snapshot_check_in(station)
    await db.execute(update(Net).where(Net.id == net_id).values(status=NetStatus.ACTIVE, log_sent_at=None, log_revision=None)
                     .execution_options(synchronize_session=False))
    await lock_sent_log(db, net)
    station.name = "Pat"
    assert await record_check_in_changes(db, net, owner, [(station, before, "edit")]) is None
    await db.commit()
    assert not (await db.scalars(select(CheckInRevision.id))).all()


# ========== What an open page does while a net reopens ==========

async def test_a_delete_confirmed_before_the_net_reopened(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    url = f"/api/nets/{net_id}"
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen")
    # A page from before the status was sent, then one that shows it closed
    for asked in (url, f"{url}?expected_status=closed"):
        r = await client.delete(asked, headers=auth_headers(owner))
        assert r.status_code == 409 and "reopened" in r.json()["detail"]
    assert await row(db, net_id)
    assert (await client.delete(f"{url}?expected_status=active", headers=auth_headers(owner))).status_code == 204


@pytest.mark.parametrize("query, status", [("", 204), ("?expected_status=active", 204), ("?expected_status=closed", 409)])
async def test_deleting_a_running_net_still_works(client, db, owner, mail, query, status):
    net_id = await ran(client, db, owner)
    assert (await client.delete(f"/api/nets/{net_id}{query}", headers=auth_headers(owner))).status_code == status


async def test_reopening_refetches_the_check_ins(client, db, owner, mail, monkeypatch):
    from app.main import manager
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    sent = []

    async def heard(message, *a, **k):
        sent.append(message["type"])
    monkeypatch.setattr(manager, "broadcast", heard)
    await do(client, owner, net_id, "reopen")
    assert {"net_status_change", "status_change"} <= set(sent)
