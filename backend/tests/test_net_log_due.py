"""The wait between a net closing and its log going out (app/services/net_log_due.py).

Pinned:
- closing emails nobody for five minutes; then the log goes once, as it stands
- Undo puts the net back with nobody emailed and nothing for the next log to
  replace, and is refused once the log has gone
- Send now and archiving send it at once, deleting the net sends nothing
- a held log, an imported log and a log sent again don't wait
- the question about check-out times waits with the log
"""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import AuditEvent, ChatMessage, CheckIn, Net, NetStatus, NetTemplate
from app.ncs_reminder_service import NCSReminderService
from app.services import long_stays, net_log_due
from app.services.net_closure import archive_earlier_nets
from app.services.net_log_due import release_due_log, send_due_logs
from tests.conftest import auth_headers
from tests.test_net_reopen import check_in, do, mail, ran, row  # noqa: F401 (mail is a fixture)

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def waits(close_log_wait, monkeypatch):
    assert close_log_wait == timedelta(minutes=5)
    monkeypatch.setattr(net_log_due, "CLOSE_LOG_WAIT", close_log_wait)


def later(minutes=6):
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)


async def actions(db, net_id):
    return (await db.scalars(select(AuditEvent.action).where(AuditEvent.net_id == net_id).order_by(AuditEvent.id))).all()


async def test_the_log_goes_once_after_five_minutes(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    closed = await do(client, owner, net_id, "close")
    due = datetime.fromisoformat(closed["log_due_at"].replace("Z", "+00:00"))
    due = due if due.tzinfo else due.replace(tzinfo=timezone.utc)
    assert timedelta(minutes=4) < due - datetime.now(timezone.utc) <= timedelta(minutes=5)
    assert closed["status"] == "closed" and closed["log_sent_at"] is None and closed["log_held_since"] is None
    assert await send_due_logs(db) == 0 and mail == []
    assert await send_due_logs(db, later()) == 1 and len(mail) == 1
    net = await row(db, net_id)
    assert net.log_due_at is None and net.log_due_user_id is None
    assert net.log_sent_at and net.log_emailed_at and net.log_revision == 0
    assert await send_due_logs(db, later()) == 0 and len(mail) == 1


async def test_a_fix_made_in_the_wait_is_in_the_log_and_not_numbered(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    rows = (await client.get(f"/api/check-ins/nets/{net_id}/check-ins", headers=auth_headers(owner))).json()

    async def rename(name):
        r = await client.put(f"/api/check-ins/check-ins/{rows[-1]['id']}", json={"name": name}, headers=auth_headers(owner))
        assert r.status_code == 200, r.text
    await rename("Patricia")
    assert not (await row(db, net_id)).log_revision
    await send_due_logs(db, later())
    assert "Patricia" in mail[0][1] and (await row(db, net_id)).log_revision == 0
    await rename("Patrick")
    assert (await row(db, net_id)).log_revision == 1


async def test_undo_tells_nobody(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    started = (await row(db, net_id)).started_at
    for _ in range(6):  # more often than a net may be reopened in a day
        await do(client, owner, net_id, "close")
        undone = await do(client, owner, net_id, "reopen", body={"undo": True})
    assert undone["status"] == "active" and undone["log_due_at"] is None and undone["closed_at"] is None
    assert (await row(db, net_id)).started_at == started
    assert await send_due_logs(db, later()) == 0 and mail == []
    said = await actions(db, net_id)
    assert said.count("net.close_undone") == 6 and "net.reopened" not in said
    # The next log is an ordinary first one
    await do(client, owner, net_id, "close")
    await send_due_logs(db, later())
    assert len(mail) == 1 and mail[0][0].startswith("📻 Net Log: ") and "replaces" not in mail[0][1]
    # And from here it is a reopening, which counts
    await do(client, owner, net_id, "reopen", 409, {"undo": True})
    assert (await row(db, net_id)).status == NetStatus.CLOSED
    await do(client, owner, net_id, "reopen")
    assert "net.reopened" in await actions(db, net_id)


async def test_undo_that_loses_to_the_log_is_refused(client, db, owner, mail, monkeypatch):
    """The log goes out between the page's Undo being read and the net being taken."""
    from app.services import net_reopen
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    real = net_reopen.claim_reopen

    async def sent_first(session, net):
        await send_due_logs(db, later())
        return await real(session, net)
    monkeypatch.setattr(net_reopen, "claim_reopen", sent_first)
    await do(client, owner, net_id, "reopen", 409, {"undo": True})
    net = await row(db, net_id)
    assert net.status == NetStatus.CLOSED and net.log_sent_at and net.close_recorded_at and len(mail) == 1


async def test_only_net_control_can_undo_or_send_now(client, db, owner, other, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    await do(client, other, net_id, "reopen", 403, {"undo": True})
    await do(client, other, net_id, "send-log", 403)
    assert (await client.post(f"/api/nets/{net_id}/reopen", json={"undo": True})).status_code in (401, 403)
    assert mail == [] and (await row(db, net_id)).log_due_at


async def test_send_now(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    sent = await do(client, owner, net_id, "send-log")
    assert sent["log_due_at"] is None and sent["log_sent_at"] and len(mail) == 1
    await do(client, owner, net_id, "send-log", 400)
    assert await send_due_logs(db, later()) == 0 and len(mail) == 1
    assert "net.log_sent" in await actions(db, net_id)


async def test_archiving_sends_it(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    archived = await do(client, owner, net_id, "archive")
    assert archived["status"] == "archived" and archived["log_due_at"] is None and len(mail) == 1
    net = await row(db, net_id)
    assert net.log_sent_at and net.log_revision == 0 and net.log_emailed_at
    assert await send_due_logs(db, later()) == 0 and len(mail) == 1
    # Archived again after that, it sends nothing more
    await do(client, owner, net_id, "unarchive")
    await do(client, owner, net_id, "archive")
    assert len(mail) == 1


async def test_deleting_the_net_sends_nothing(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    r = await client.delete(f"/api/nets/{net_id}?expected_status=closed", headers=auth_headers(owner))
    assert r.status_code == 204, r.text
    assert await send_due_logs(db, later()) == 0 and mail == []


async def test_archived_by_the_schedules_next_net_it_still_goes(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    schedule = NetTemplate(name="Weekly", owner_id=owner.id, schedule_type="ad_hoc", schedule_config="{}")
    db.add(schedule)
    await db.flush()
    net = await row(db, net_id)
    net.template_id = schedule.id
    await db.commit()
    await do(client, owner, net_id, "close")
    following = Net(name="Next", owner_id=owner.id, template_id=net.template_id, status=NetStatus.SCHEDULED)
    db.add(following)
    await db.commit()
    await row(db, net_id)  # as closed, not as this session last saw it
    assert await archive_earlier_nets(db, following) == 1
    assert (await row(db, net_id)).status == NetStatus.ARCHIVED and mail == []
    assert await send_due_logs(db, later()) == 1 and len(mail) == 1
    assert (await row(db, net_id)).log_sent_at


async def test_a_held_log_does_not_wait(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    held = await do(client, owner, net_id, "close", body={"hold_log": True})
    assert held["log_held_since"] and held["log_due_at"] is None
    assert await send_due_logs(db, later()) == 0 and mail == []
    await do(client, owner, net_id, "send-log")
    assert len(mail) == 1


async def test_sending_it_again_waits_its_turn(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "resend-log", 400, {"to": "subscribers"})
    # A copy of their own is not the log going out
    await do(client, owner, net_id, "resend-log", 202, {"to": "me"})
    net = await row(db, net_id)
    assert len(mail) == 1 and net.log_sent_at is None and net.log_due_at
    await send_due_logs(db, later())
    assert len(mail) == 2


async def test_a_reclose_with_nothing_changed_has_nothing_to_wait_for(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    await send_due_logs(db, later())
    await do(client, owner, net_id, "reopen")
    again = await do(client, owner, net_id, "close")
    assert again["log_due_at"] is None and again["log_sent_at"] < again["reopened_at"]
    # Changed, it waits, and still replaces the one that went
    await do(client, owner, net_id, "reopen")
    await check_in(client, owner, net_id, "N1NEW")
    assert (await do(client, owner, net_id, "close"))["log_due_at"]
    await send_due_logs(db, later())
    assert len(mail) == 2 and mail[1][0].startswith("📻 Corrected Net Log: ")


async def test_undoing_a_second_close_keeps_what_the_first_log_said(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    await send_due_logs(db, later())
    await do(client, owner, net_id, "reopen")
    await check_in(client, owner, net_id, "N1NEW")
    await do(client, owner, net_id, "close")
    await do(client, owner, net_id, "reopen", body={"undo": True})
    await do(client, owner, net_id, "close")
    await send_due_logs(db, later())
    assert len(mail) == 2 and "replaces the one sent" in mail[1][1]


async def test_a_net_that_closes_itself_waits_too(client, db, owner, mail):
    from tests.test_net_auto_close import _patched_session_local
    net_id = await ran(client, db, owner, auto_close_after_minutes=60)
    net = await row(db, net_id)
    old = datetime.utcnow() - timedelta(hours=3)
    net.started_at = old
    for c in (await db.scalars(select(CheckIn).where(CheckIn.net_id == net_id))).all():
        c.checked_in_at = c.updated_at = old
    for m in (await db.scalars(select(ChatMessage).where(ChatMessage.net_id == net_id))).all():
        m.created_at = old
    await db.commit()
    async with _patched_session_local(db):
        await NCSReminderService()._check_and_close_inactive_nets()
    net = await row(db, net_id)
    assert net.status == NetStatus.CLOSED and net.log_due_at and mail == []
    await send_due_logs(db, later())
    assert len(mail) == 1


async def test_check_out_times_are_asked_about_with_the_log(client, db, owner, mail, monkeypatch):
    asked = []

    async def fake(bind, by_user):
        asked.append(by_user)
    monkeypatch.setattr(long_stays, "_send_questions", fake)
    net_id = await ran(client, db, owner)
    net = await row(db, net_id)
    net.started_at = datetime.utcnow() - timedelta(hours=20)
    for c in (await db.scalars(select(CheckIn).where(CheckIn.net_id == net_id))).all():
        c.checked_in_at = net.started_at
    await db.commit()
    await do(client, owner, net_id, "close")
    assert (await row(db, net_id)).long_stays_asked_at is None and asked == []
    await do(client, owner, net_id, "reopen", body={"undo": True})  # doesn't use the question up
    await do(client, owner, net_id, "close")
    await send_due_logs(db, later())
    assert (await row(db, net_id)).long_stays_asked_at and asked == [{owner.id: [net_id]}]


async def test_a_demo_nets_log_goes_to_whoever_closed_it(client, db, owner, other, mail, monkeypatch):
    from app.email import net_logs
    to = []

    async def fake(email, rendered, unsubscribe_token=None):
        to.append(email)
    monkeypatch.setattr(net_logs, "_send", fake)
    net_id = await ran(client, db, owner, is_demo=True)
    await do(client, owner, net_id, "close")
    net = await row(db, net_id)
    net.log_due_user_id = other.id  # an admin's or a co-manager's close
    await db.commit()
    await send_due_logs(db, later())
    assert to == [other.email]


async def test_one_failure_does_not_hold_up_the_rest(client, db, owner, mail, monkeypatch):
    first, second = await ran(client, db, owner), await ran(client, db, owner)
    for net_id in (first, second):
        await do(client, owner, net_id, "close")
    real = net_log_due.release_due_log

    async def fails_once(session, net, **values):
        if net.id == first:
            raise RuntimeError("database is locked")
        return await real(session, net, **values)
    monkeypatch.setattr(net_log_due, "release_due_log", fails_once)
    assert await send_due_logs(db, later()) == 1 and len(mail) == 1
    assert (await row(db, first)).log_due_at  # tried again on the next round
    monkeypatch.setattr(net_log_due, "release_due_log", real)
    assert await send_due_logs(db, later()) == 1 and len(mail) == 2


async def test_two_senders_send_it_once(client, db, owner, engine, mail):
    from sqlalchemy.ext.asyncio import AsyncSession
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    async with AsyncSession(engine, expire_on_commit=False) as one:
        stale = await one.get(Net, net_id)
        await one.commit()
        await send_due_logs(db, later())
        assert not await release_due_log(one, stale)
        await one.rollback()
    assert len(mail) == 1


async def test_the_loop_starts_and_stops():
    service = net_log_due.LogDueService()
    await service.start()
    await asyncio.sleep(0)
    await service.stop()
    assert service._task is None
