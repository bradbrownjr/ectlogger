"""Two requests changing one net at the same moment (services/net_claim.py).

Each test lets a second request in at the point where the first has read the
net and not yet written to it. Sessions are separate and on a file, with
production's settings: the shared in-memory connection the other tests use
can't show one session working from an older copy than another.
"""
import shutil
from datetime import datetime, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import get_db
from app.main import app
from app.models import AuditEvent, CanHearReport, CheckIn, Contact, Net, NetRole, NetStatus
from app.routers import check_ins, nets_core, nets_export
from app.services import net_closure, net_log_hold, net_purge
from app.services.net_claim import reload_net
from app.services.net_reopen import log_digest
from tests.conftest import auth_headers
from tests.test_net_reopen import check_in, do, ran, row

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def factory(_schema_file, tmp_path, monkeypatch):
    shutil.copy(_schema_file, tmp_path / "test.db")
    eng = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test.db")
    monkeypatch.setattr(net_purge, "_chat_images_dir", lambda: tmp_path / "images")
    yield async_sessionmaker(eng, expire_on_commit=False, autoflush=False)
    await eng.dispose()


@pytest_asyncio.fixture
async def db(factory):
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(factory):
    async def session():
        async with factory() as s:
            yield s
    app.dependency_overrides[get_db] = session
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def mail(monkeypatch):
    """Each log email in full: subject, body and attachments."""
    from app.email import net_logs
    sent = []

    async def fake(email, rendered, unsubscribe_token=None):
        sent.append(f"{rendered.subject}\n{rendered.html}\n{rendered.attachments}")
    monkeypatch.setattr(net_logs, "_send", fake)
    return sent


@pytest.fixture
def first(monkeypatch):
    """first(module, name, meanwhile): run *meanwhile* once, just before the
    first call to that function."""
    def patch(module, name, meanwhile):
        real = getattr(module, name)

        async def later(*a, **k):
            monkeypatch.setattr(module, name, real)
            await meanwhile()
            return await real(*a, **k)
        monkeypatch.setattr(module, name, later)
    return patch


async def put(client, user, net_id, expect=200, **values):
    r = await client.put(f"/api/nets/{net_id}", json=values, headers=auth_headers(user))
    assert r.status_code == expect, r.text
    return r.json()


async def test_a_net_reopened_as_it_is_deleted_stays(client, db, owner, mail, first):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")

    async def meanwhile():
        await do(client, owner, net_id, "reopen")
        await check_in(client, owner, net_id, "N1NEW")
    first(nets_export, "purge_net", meanwhile)
    r = await client.delete(f"/api/nets/{net_id}?expected_status=closed", headers=auth_headers(owner))
    assert r.status_code == 409
    assert (await row(db, net_id)).status == NetStatus.ACTIVE
    assert len((await db.scalars(select(CheckIn).where(CheckIn.net_id == net_id))).all()) == 4


async def test_send_log_never_sends_a_later_hold(client, db, owner, mail, first):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close", body={"hold_log": True})

    async def meanwhile():
        await do(client, owner, net_id, "reopen")
        await check_in(client, owner, net_id, "N1NEW")
        await do(client, owner, net_id, "close", body={"hold_log": True})
    first(nets_core, "release_held_log", meanwhile)
    await do(client, owner, net_id, "send-log", 409)
    net = await row(db, net_id)
    assert net.log_held_since and net.log_sent_at is None and mail == []
    await do(client, owner, net_id, "send-log")
    assert len(mail) == 1 and "N1NEW" in mail[0]


async def test_an_email_holds_only_its_own_closing(client, db, owner, mail, first):
    """Reopened and held again after its email was due and before it was read."""
    net_id = await ran(client, db, owner)

    async def meanwhile():
        await do(client, owner, net_id, "reopen")
        await client.post(f"/api/chat/nets/{net_id}/messages", json={"message": "PRIVATEHELD"}, headers=auth_headers(owner))
        await do(client, owner, net_id, "close", body={"hold_log": True})
    first(net_closure, "_take_net_log", meanwhile)
    await do(client, owner, net_id, "close")
    assert mail == [] and (await row(db, net_id)).log_held_since


async def test_two_people_closing_at_once(client, db, owner, mail, first):
    net_id = await ran(client, db, owner)

    async def meanwhile():
        await do(client, owner, net_id, "close")
    first(nets_core, "claim_net", meanwhile)
    await do(client, owner, net_id, "close", 409, {"hold_log": True})
    net = await row(db, net_id)
    assert net.log_held_since is None and net.log_emailed_at and len(mail) == 1
    assert len((await db.scalars(select(AuditEvent).where(AuditEvent.action == "net.closed"))).all()) == 1


async def test_auto_close_leaves_a_net_just_closed_by_hand(client, db, owner, mail, first, factory, monkeypatch):
    from app import ncs_reminder_service as auto
    monkeypatch.setattr(auto, "AsyncSessionLocal", factory)
    net_id = await ran(client, db, owner, auto_close_after_minutes=60)
    old = (datetime.utcnow() - timedelta(hours=3)).isoformat(" ")
    await db.execute(text("update check_ins set checked_in_at=:t, updated_at=:t"), {"t": old})
    await db.execute(text("update chat_messages set created_at=:t"), {"t": old})
    await db.execute(text("update nets set started_at=:t"), {"t": old})
    await db.commit()

    async def meanwhile():
        await do(client, owner, net_id, "close")
    first(auto, "claim_net", meanwhile)
    await auto.NCSReminderService()._check_and_close_inactive_nets()
    said = [m for m in (await db.execute(text("select message from chat_messages where is_system"))).scalars() if "closed" in m]
    assert len(mail) == 1 and said == [f"Net has been closed by {owner.callsign}"]


async def test_a_log_that_could_not_be_read_was_not_sent(client, db, owner, mail, monkeypatch):
    net_id = await ran(client, db, owner)
    real = net_closure.load_net_log

    async def fail(*a, **k):
        monkeypatch.setattr(net_closure, "load_net_log", real)
        raise RuntimeError("temporary read failure")
    monkeypatch.setattr(net_closure, "load_net_log", fail)
    await do(client, owner, net_id, "close")
    assert mail == [] and (await row(db, net_id)).log_emailed_at is None
    await do(client, owner, net_id, "reopen")
    await do(client, owner, net_id, "close")
    assert len(mail) == 1


async def test_a_log_goes_out_even_when_it_cannot_be_compared(client, db, owner, mail, monkeypatch):
    from app.services import net_reopen

    def fail(log):
        raise TypeError("unreadable")
    net_id = await ran(client, db, owner)
    monkeypatch.setattr(net_reopen, "_digest", fail)
    await do(client, owner, net_id, "close")
    net = await row(db, net_id)
    assert len(mail) == 1 and net.log_emailed_at and net.log_emailed_digest is None
    await do(client, owner, net_id, "reopen")
    await do(client, owner, net_id, "close")
    assert len(mail) == 2


async def test_status_changes_have_their_own_endpoints(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    await put(client, owner, net_id, 400, status="active")
    await put(client, owner, net_id, status="closed", description="Same status")
    assert (await row(db, net_id)).status == NetStatus.CLOSED


async def test_an_edit_between_the_email_and_reopening_counts(client, db, owner, mail):
    net_id = await ran(client, db, owner, topic_of_week_enabled=True, topic_of_week_prompt="OLDQUESTION")
    await do(client, owner, net_id, "close")
    await put(client, owner, net_id, topic_of_week_prompt="NEWQUESTION")
    await do(client, owner, net_id, "reopen")
    await do(client, owner, net_id, "close")
    assert len(mail) == 2 and "NEWQUESTION" in mail[1]


async def test_an_edit_that_crossed_the_close_is_a_correction(client, db, owner, mail, first):
    net_id = await ran(client, db, owner)
    station = await db.scalar(select(CheckIn).where(CheckIn.callsign == "W1AW"))

    async def meanwhile():
        await do(client, owner, net_id, "close")
    first(check_ins, "lock_sent_log", meanwhile)
    r = await client.put(f"/api/check-ins/check-ins/{station.id}", json={"name": "Pat"}, headers=auth_headers(owner))
    assert r.status_code == 200
    assert (await row(db, net_id)).log_revision == 1 and "Pat" not in mail[0]


async def test_a_log_that_sends_itself_has_the_latest_check_ins(client, db, owner, mail, first, factory):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close", body={"hold_log": True})
    net = await row(db, net_id)
    net.log_hold_send_at = datetime.utcnow() - timedelta(minutes=1)
    await db.commit()

    async def meanwhile():
        await check_in(client, owner, net_id, "N1NEW")
    first(net_closure, "release_held_log", meanwhile)
    async with factory() as session:
        assert await net_log_hold.send_due_held_logs(session) == 1
    assert len(mail) == 1 and "N1NEW" in mail[0]


async def test_a_net_closed_while_reopening_is_not_paused(client, db, owner, mail, first):
    import app.net_pause as net_pause
    net_id = await ran(client, db, owner)
    mine = await db.scalar(select(CheckIn).where(CheckIn.user_id == owner.id))
    mine.status = "CHECKED_OUT"
    await db.commit()
    await do(client, owner, net_id, "close")

    async def meanwhile():
        assert (await row(db, net_id)).paused_at  # saved with the reopening itself
        await do(client, owner, net_id, "close")
    first(net_pause, "broadcast_pause", meanwhile)
    await do(client, owner, net_id, "reopen")
    net = await row(db, net_id)
    assert net.status == NetStatus.CLOSED and net.paused_at is None


async def test_a_pause_worked_out_as_the_net_closed(client, db, owner, mail, first, factory):
    import app.net_pause as net_pause
    net_id = await ran(client, db, owner)
    mine = await db.scalar(select(CheckIn).where(CheckIn.user_id == owner.id))
    mine.status = "CHECKED_OUT"
    await db.commit()

    async def meanwhile():
        await do(client, owner, net_id, "close")
    first(net_pause, "claim_net", meanwhile)
    async with factory() as session:
        await net_pause.sync_net_pause_state(session, net_id)
    assert (await row(db, net_id)).paused_at is None


async def test_the_order_rows_come_back_in_is_not_a_change(client, db, owner, other, mail, factory):
    net_id = await ran(client, db, owner, propagation_logging_enabled=True)
    # Two NCS given in the same second, as on eight real nets
    await check_in(client, other, net_id, other.callsign)
    await db.execute(text("delete from net_roles"))
    when = datetime.utcnow().replace(microsecond=0)
    db.add_all([NetRole(net_id=net_id, user_id=u.id, role="NCS", assigned_at=when) for u in (owner, other)])
    await db.commit()
    rows = (await db.scalars(select(CheckIn).order_by(CheckIn.id))).all()
    for heard in rows[1:]:
        db.add(CanHearReport(net_id=net_id, reporter_check_in_id=rows[0].id, heard_check_in_id=heard.id,
                             reported_at=datetime.utcnow()))
    await db.commit()
    await do(client, owner, net_id, "close")
    digests, orders = set(), []
    for reverse in ("OFF", "ON"):
        async with factory() as session:
            await session.execute(text(f"PRAGMA reverse_unordered_selects={reverse}"))
            log = await net_closure.load_net_log(session, await reload_net(session, net_id))
            digests.add(log_digest(log))
            orders.append([r.heard_check_in_id for r in log.can_hear_reports])
        assert log.ncs_callsign == f"{owner.callsign}, {other.callsign}"
    assert orders[0] == orders[1][::-1] and len(orders[0]) > 1
    assert digests == {(await row(db, net_id)).log_emailed_digest}


async def test_an_ended_net_keeps_an_end_time(client, db, owner, mail):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    await put(client, owner, net_id, 400, closed_at=None)
    await do(client, owner, net_id, "reopen")


@pytest.mark.parametrize("minutes", [-5, 5])
async def test_an_end_time_never_lands_on_a_running_net(client, db, owner, mail, first, minutes):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    end = ((await row(db, net_id)).closed_at + timedelta(minutes=minutes)).isoformat()

    async def meanwhile():
        await do(client, owner, net_id, "reopen")
    first(nets_core, "claim_net", meanwhile)
    await put(client, owner, net_id, 409, closed_at=end)
    await put(client, owner, net_id, 409, closed_at=end)  # and from a page still open on the closed net
    net = await row(db, net_id)
    assert net.status == NetStatus.ACTIVE and net.closed_at is None


async def test_an_import_never_ends_a_net_that_was_just_reopened(client, db, owner, mail, first):
    net_id = await ran(client, db, owner)
    await do(client, owner, net_id, "close")
    end = (await row(db, net_id)).closed_at

    async def meanwhile():
        await do(client, owner, net_id, "reopen")
    first(nets_export, "claim_net", meanwhile)
    times = {"net_started_at": f"{end - timedelta(hours=1):%Y-%m-%dT%H:%M:%S}", "net_closed_at": f"{end:%Y-%m-%dT%H:%M:%S}"}
    r = await client.post(
        f"/api/nets/{net_id}/import/csv", data={"assume_utc": "true", **times},
        files={"file": ("log.csv", b"Callsign,Name,Location\nN1NEW,Pat,Town\n", "text/csv")}, headers=auth_headers(owner))
    assert r.status_code == 409, r.text
    net = await row(db, net_id)
    assert net.closed_at is None
    assert not await db.scalar(select(CheckIn.id).where(CheckIn.callsign == "N1NEW"))


async def test_a_new_callsign_logged_on_two_nets_at_once(client, db, owner, mail, factory, monkeypatch):
    """Both find no saved contact and add one; the second still gets its check-in."""
    net_id = await ran(client, db, owner, callsigns=())
    real = check_ins._sync_contact_location

    async def raced(session, **k):
        execute = session.execute

        async def then_other(statement, *a, **kw):
            result = await execute(statement, *a, **kw)
            monkeypatch.setattr(session, "execute", execute)
            async with factory() as other:
                other.add(Contact(callsign=k["callsign"], name="Pat"))
                await other.commit()
            return result
        monkeypatch.setattr(session, "execute", then_other)
        await real(session, **k)
    monkeypatch.setattr(check_ins, "_sync_contact_location", raced)
    body = await check_in(client, owner, net_id, "N1NEW")
    assert body["callsign"] == "N1NEW"
    assert len((await db.scalars(select(Contact).where(Contact.callsign == "N1NEW"))).all()) == 1


async def test_an_ncs_role_given_at_close_is_kept(client, db, owner, mail):
    """The answer to "Who ran this net?" is saved with the close it was for."""
    net_id = await ran(client, db, owner)
    await db.execute(text("delete from net_roles"))
    await db.commit()
    station = await db.scalar(select(CheckIn).where(CheckIn.user_id == owner.id))
    await do(client, owner, net_id, "close", 400)
    assert (await row(db, net_id)).status == NetStatus.ACTIVE
    await do(client, owner, net_id, "close", body={"ncs_check_in_id": station.id})
    assert await db.scalar(select(NetRole.id).where(NetRole.net_id == net_id, NetRole.role == "NCS"))
