"""
Demo nets (services/demo_nets.py) and deleting a net with everything in it
(services/net_purge.py).

People tested the app with throwaway nets named "z..." that stayed in the
history and the statistics. A schedule of type 'demo' makes nets that work
like any other, stay out of the club's record, email their log only to
whoever closed them, and delete themselves a day after they close.

The purge test builds one row in every table that hangs off a net, from the
models themselves, so a table added later is covered with no change here.
"""
import datetime as dt_module
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import (
    BigInteger, Boolean, Date, DateTime, Enum, Float, Integer, Numeric, String, Text, Time,
    func, insert, select,
)

from app.encrypted_types import EncryptedText
from app.database import Base
from app.types import UTCDateTime
from sqlalchemy import JSON
from app.models import (
    ChatImage, CheckIn, Frequency, Net, NetRole, NetStatus, NetTemplate,
    NetTemplateSubscription, StationStatus, User, UserRole, net_template_frequencies,
)
from app.ncs_reminder_service import NCSReminderService
from app.services import net_closure, net_purge
from app.services.demo_nets import (
    DEMO_CONVERSION_REFUSED, DEMO_LIFETIME, DEMO_SUBSCRIBE_REFUSED, DELETE_DEMO_ONLY,
)
from app.services.net_from_template import build_net_from_template
from tests.conftest import auth_headers
from tests.test_net_auto_close import _patched_session_local


# ========== HELPERS ==========

async def _template(db, owner, schedule_type="demo", name="Try It Out") -> NetTemplate:
    freq = Frequency(frequency="146.520", mode="FM", description="Simplex")
    db.add(freq)
    await db.flush()
    template = NetTemplate(name=name, owner_id=owner.id, schedule_type=schedule_type, schedule_config="{}")
    db.add(template)
    await db.flush()
    await db.execute(net_template_frequencies.insert().values(template_id=template.id, frequency_id=freq.id))
    await db.commit()
    await db.refresh(template)
    return template


async def _demo_net(client, db, owner, template=None) -> int:
    template = template or await _template(db, owner)
    resp = await client.post(f"/api/templates/{template.id}/create-net", headers=auth_headers(owner))
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


async def _set(db, net_id, **fields) -> Net:
    net = await db.get(Net, net_id)
    for key, value in fields.items():
        setattr(net, key, value)
    await db.commit()
    return net


async def _gone(db, net_id) -> bool:
    return (await db.execute(select(Net.id).where(Net.id == net_id))).first() is None


async def _user(db, email, callsign, **fields) -> User:
    user = User(email=email, callsign=callsign, role=UserRole.USER, is_active=True, **fields)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


def _naive(value) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value


@pytest.fixture()
def broadcasts(monkeypatch):
    """Every WebSocket message the server sends during the test."""
    from app.main import manager
    sent = []

    async def _record(message, net_id, *args, **kwargs):
        sent.append((net_id, message))

    monkeypatch.setattr(manager, "broadcast", _record)
    return sent


@pytest.fixture()
def mailed(monkeypatch):
    """Addresses each closing log went to."""
    from app.email_service import EmailService
    sent = []

    async def _record(*args, email=None, **kwargs):
        sent.append(email)

    monkeypatch.setattr(EmailService, "send_net_log", staticmethod(_record))
    monkeypatch.setattr(EmailService, "send_ics309_log", staticmethod(_record))
    return sent


@pytest.fixture()
def file_dirs(tmp_path, monkeypatch):
    """Chat images and net logos in a scratch folder."""
    import app.routers.chat as chat_router
    import app.services.net_logos as net_logos
    images = tmp_path / "chat_images"
    logos = tmp_path / "net_logos"
    images.mkdir()
    logos.mkdir()
    monkeypatch.setattr(chat_router, "UPLOADS_DIR", images)
    monkeypatch.setattr(net_logos, "NET_LOGO_DIR", logos)
    return images, logos


# ========== EVERY CREATION PATH MAKES A DEMO NET ==========

@pytest.mark.asyncio
async def test_create_net_from_demo_schedule_is_demo(client, db, owner):
    before = datetime.utcnow()
    template = await _template(db, owner)
    resp = await client.post(f"/api/templates/{template.id}/create-net", headers=auth_headers(owner))
    body = resp.json()
    assert body["is_demo"] is True
    assert body["template_schedule_type"] is None or body["template_schedule_type"] == "demo"
    delete_after = _naive(body["delete_after"])
    assert before + DEMO_LIFETIME <= delete_after <= datetime.utcnow() + DEMO_LIFETIME

    listed = (await client.get("/api/nets/", headers=auth_headers(owner))).json()
    assert [n["is_demo"] for n in listed if n["id"] == body["id"]] == [True]


@pytest.mark.asyncio
async def test_real_schedule_net_is_not_demo(client, db, owner):
    template = await _template(db, owner, schedule_type="ad_hoc")
    body = (await client.post(f"/api/templates/{template.id}/create-net", headers=auth_headers(owner))).json()
    assert body["is_demo"] is False
    assert body["delete_after"] is None


@pytest.mark.asyncio
async def test_build_net_from_template_sets_demo(db, owner):
    """The scheduler's auto-create path shares build_net_from_template."""
    demo = build_net_from_template(await _template(db, owner), owner_id=owner.id, status=NetStatus.DRAFT,
                                   scheduled_start_time=None, topic_of_week_prompt=None)
    real = build_net_from_template(await _template(db, owner, "weekly", "Weekly"), owner_id=owner.id,
                                   status=NetStatus.DRAFT, scheduled_start_time=None, topic_of_week_prompt=None)
    assert demo.is_demo is True and demo.delete_after is not None
    assert real.is_demo is False and real.delete_after is None


@pytest.mark.asyncio
async def test_clone_of_demo_net_is_demo(client, db, owner):
    net_id = await _demo_net(client, db, owner)
    clone = (await client.post(f"/api/nets/{net_id}/clone", headers=auth_headers(owner))).json()
    assert clone["is_demo"] is True and clone["delete_after"] is not None

    plain = (await client.post("/api/nets/", json={"name": "Real"}, headers=auth_headers(owner))).json()
    plain_clone = (await client.post(f"/api/nets/{plain['id']}/clone", headers=auth_headers(owner))).json()
    assert plain_clone["is_demo"] is False


# ========== CLOSING ==========

@pytest.mark.asyncio
async def test_close_moves_delete_after_and_mails_only_the_closer(client, db, owner, other, mailed):
    template = await _template(db, owner)
    net_id = await _demo_net(client, db, owner, template)
    # Everyone who would get a real net's log: the manager (owner), a
    # subscriber, an active Logger, and the distribution list.
    ncs = await _user(db, "ncs@test.com", "KC1NCS")
    db.add(NetTemplateSubscription(template_id=template.id, user_id=other.id))
    db.add(NetRole(net_id=net_id, user_id=ncs.id, role="NCS", is_active=True))
    await _set(db, net_id, status=NetStatus.ACTIVE, distribution_list="group@example.com")

    resp = await client.post(f"/api/nets/{net_id}/close", headers=auth_headers(ncs))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert _naive(body["delete_after"]) == _naive(body["closed_at"]) + DEMO_LIFETIME
    assert mailed == ["ncs@test.com"]


@pytest.mark.asyncio
async def test_closing_log_recipients_for_demo_net(db, owner, other):
    template = await _template(db, owner)
    net = build_net_from_template(template, owner_id=owner.id, status=NetStatus.CLOSED,
                                  scheduled_start_time=None, topic_of_week_prompt=None)
    db.add(net)
    await db.commit()
    db.add(NetTemplateSubscription(template_id=template.id, user_id=other.id))
    await db.commit()

    closer = await _user(db, "closer@test.com", "KC1CLS")
    assert await net_closure.closing_log_recipients(db, net, closer) == [("closer@test.com", closer)]
    # Background close (auto-close) has no closer: the net's manager.
    assert await net_closure.closing_log_recipients(db, net) == [("owner@test.com", owner)]
    # The closer's own close-email setting still applies.
    closer.notify_net_close = False
    await db.commit()
    assert await net_closure.closing_log_recipients(db, net, closer) == []


@pytest.mark.asyncio
async def test_close_and_delete_demo_net(client, db, owner, mailed, broadcasts):
    template = await _template(db, owner)
    net_id = await _demo_net(client, db, owner, template)
    await _set(db, net_id, status=NetStatus.ACTIVE)
    db.add(CheckIn(net_id=net_id, name="Pat", location="Gorham, ME", callsign="KC1OWN", status=StationStatus.CHECKED_IN))
    await db.commit()

    resp = await client.post(f"/api/nets/{net_id}/close", json={"delete_demo": True}, headers=auth_headers(owner))
    assert resp.status_code == 204
    assert resp.content == b""
    assert await _gone(db, net_id)
    assert (await db.execute(select(func.count(CheckIn.id)).where(CheckIn.net_id == net_id))).scalar() == 0
    assert mailed == []
    deleted = [m for n, m in broadcasts if m["type"] == "net_deleted"]
    assert deleted == [{"type": "net_deleted", "data": {"net_id": net_id, "template_id": template.id}}]


@pytest.mark.asyncio
async def test_delete_demo_refused_on_real_net(client, db, owner, mailed):
    net_id = (await client.post("/api/nets/", json={"name": "Real"}, headers=auth_headers(owner))).json()["id"]
    await _set(db, net_id, status=NetStatus.ACTIVE)
    resp = await client.post(f"/api/nets/{net_id}/close", json={"delete_demo": True}, headers=auth_headers(owner))
    assert resp.status_code == 400
    assert resp.json()["detail"] == DELETE_DEMO_ONLY
    assert (await db.get(Net, net_id)).status == NetStatus.ACTIVE


@pytest.mark.asyncio
async def test_delete_demo_action_and_delete_endpoint(client, db, owner, other, broadcasts):
    net_id = await _demo_net(client, db, owner)
    logger_user = await _user(db, "logger@test.com", "KC1LOG")
    db.add(NetRole(net_id=net_id, user_id=logger_user.id, role="LOGGER", is_active=True))
    await _set(db, net_id, status=NetStatus.ACTIVE)

    def actions(user):
        return client.get(f"/api/nets/{net_id}", headers=auth_headers(user))

    # Running: no delete yet, for anyone.
    assert (await actions(owner)).json()["actions"]["delete_demo"] is False

    await _set(db, net_id, status=NetStatus.CLOSED, closed_at=datetime.utcnow())
    assert (await actions(owner)).json()["actions"]["delete_demo"] is True
    assert (await actions(logger_user)).json()["actions"]["delete_demo"] is True
    assert (await actions(other)).json()["actions"]["delete_demo"] is False

    # A Logger can't change a real net's lifecycle, but may delete a demo net.
    assert (await client.delete(f"/api/nets/{net_id}", headers=auth_headers(other))).status_code == 403
    assert (await client.delete(f"/api/nets/{net_id}", headers=auth_headers(logger_user))).status_code == 204
    assert await _gone(db, net_id)
    assert any(m["type"] == "net_deleted" for _, m in broadcasts)


@pytest.mark.asyncio
async def test_real_net_has_no_delete_demo_action(client, db, owner):
    net_id = (await client.post("/api/nets/", json={"name": "Real"}, headers=auth_headers(owner))).json()["id"]
    await _set(db, net_id, status=NetStatus.CLOSED)
    assert (await client.get(f"/api/nets/{net_id}", headers=auth_headers(owner))).json()["actions"]["delete_demo"] is False


# ========== EXPIRY JOB ==========

async def _raw_net(db, owner, *, is_demo=True, template=None, **fields) -> int:
    net = Net(name=fields.pop("name", "Demo"), owner_id=owner.id, is_demo=is_demo,
              template_id=template.id if template else None, **fields)
    db.add(net)
    await db.commit()
    return net.id


@pytest.mark.asyncio
async def test_expiry_job(db, owner, broadcasts):
    now = datetime.utcnow()
    template = await _template(db, owner)
    expired = await _raw_net(db, owner, template=template, status=NetStatus.CLOSED,
                             closed_at=now - timedelta(hours=25), delete_after=now - timedelta(hours=1))
    archived = await _raw_net(db, owner, status=NetStatus.ARCHIVED, delete_after=now - timedelta(minutes=1))
    not_yet = await _raw_net(db, owner, status=NetStatus.CLOSED, delete_after=now + timedelta(hours=1))
    busy = await _raw_net(db, owner, status=NetStatus.ACTIVE, started_at=now - timedelta(hours=30),
                          delete_after=now - timedelta(hours=5))
    db.add(CheckIn(net_id=busy, name="Pat", location="Gorham, ME", callsign="KC1OWN", status=StationStatus.CHECKED_IN,
                   checked_in_at=now - timedelta(minutes=10)))
    abandoned = await _raw_net(db, owner, status=NetStatus.LOBBY, started_at=now - timedelta(hours=25),
                               delete_after=now - timedelta(hours=1))
    real = await _raw_net(db, owner, is_demo=False, status=NetStatus.CLOSED, delete_after=now - timedelta(hours=1))
    await db.commit()

    # A demo schedule more than a day old with no nets left goes; one with a
    # net, or a new one, stays.
    empty_old = await _template(db, owner, name="Empty old")
    empty_old.created_at = now - timedelta(hours=25)
    template.created_at = now - timedelta(hours=25)
    kept_with_net = await _template(db, owner, name="Has a net")
    kept_with_net.created_at = now - timedelta(hours=25)
    young = await _template(db, owner, name="New")
    weekly = await _template(db, owner, "weekly", "Weekly")
    weekly.created_at = now - timedelta(days=30)
    await db.commit()
    await _raw_net(db, owner, template=kept_with_net, status=NetStatus.CLOSED, delete_after=now + timedelta(hours=2))

    async with _patched_session_local(db):
        await NCSReminderService()._check_and_purge_demo_nets()

    for net_id in (expired, archived, abandoned):
        assert await _gone(db, net_id), net_id
    for net_id in (not_yet, busy, real):
        assert not await _gone(db, net_id), net_id

    remaining = set((await db.execute(select(NetTemplate.id))).scalars().all())
    # The expired net's schedule emptied this tick, so it goes too.
    assert empty_old.id not in remaining and template.id not in remaining
    assert {kept_with_net.id, young.id, weekly.id} <= remaining
    assert {m["data"]["net_id"] for _, m in broadcasts if m["type"] == "net_deleted"} == {expired, archived, abandoned}


# ========== SCHEDULE TYPE CHANGES ==========

@pytest.mark.asyncio
async def test_demo_schedule_converts_to_real_but_not_back(client, db, owner):
    template = await _template(db, owner)
    net_id = await _demo_net(client, db, owner, template)
    headers = auth_headers(owner)

    weekly = {"schedule_type": "weekly", "schedule_config": {"day_of_week": 3, "week_of_month": [], "time": "19:00"}}
    resp = await client.put(f"/api/templates/{template.id}", json=weekly, headers=headers)
    assert resp.status_code == 200 and resp.json()["schedule_type"] == "weekly"
    # The net it already made is still a demo net.
    assert (await client.get(f"/api/nets/{net_id}", headers=headers)).json()["is_demo"] is True

    resp = await client.put(f"/api/templates/{template.id}", json={"schedule_type": "demo"}, headers=headers)
    assert resp.status_code == 400
    assert resp.json()["detail"] == DEMO_CONVERSION_REFUSED

    # Saving a demo schedule as a demo is not a change.
    other_demo = await _template(db, owner, name="Still demo")
    resp = await client.put(f"/api/templates/{other_demo.id}", json={"schedule_type": "demo", "name": "Renamed"},
                            headers=headers)
    assert resp.status_code == 200


# ========== KEPT OUT OF THE CLUB'S RECORD ==========

async def _demo_and_real_closed(db, owner):
    """One closed real net and one closed demo net, each with KC1OWN
    checked in and owned by owner."""
    started = datetime.now(timezone.utc) - timedelta(days=1)
    ids = []
    for is_demo, name in ((False, "Real Net"), (True, "Demo Net")):
        net_id = await _raw_net(db, owner, is_demo=is_demo, name=name, status=NetStatus.CLOSED,
                                started_at=started, closed_at=started + timedelta(hours=1))
        db.add(CheckIn(net_id=net_id, name="Pat", location="Portland, ME", callsign="KC1OWN",
                       status=StationStatus.CHECKED_IN, checked_in_at=started))
        ids.append(net_id)
    await db.commit()
    return ids


@pytest.mark.asyncio
async def test_global_and_geo_statistics_leave_demo_out(client, db, owner):
    await _demo_and_real_closed(db, owner)
    data = (await client.get("/api/statistics/global?days=0")).json()
    assert data["total_nets"] == 1
    assert data["total_check_ins"] == 1
    assert data["window_nets"] == 1 and data["window_check_ins"] == 1
    assert [o["nets_attended"] for o in data["top_operators"]] == [1]
    assert sum(p["value"] for p in data["check_ins_over_time"]) == 1
    regions = (await client.get("/api/statistics/checkin-map")).json()["regions"]
    assert [r["count"] for r in regions] == [1]


@pytest.mark.asyncio
async def test_user_statistics_and_participation_leave_demo_out(client, db, owner):
    real_id, demo_id = await _demo_and_real_closed(db, owner)
    stats = (await client.get(f"/api/statistics/users/{owner.id}", headers=auth_headers(owner))).json()
    assert stats["nets_participated"] == 1 and stats["total_check_ins"] == 1
    assert stats["nets_as_ncs"] == 1
    assert [n["net_id"] for n in stats["nets_as_ncs_list"]] == [real_id]

    popup = (await client.get(f"/api/users/{owner.id}/popup")).json()
    assert popup["unique_nets"] == 1

    from app.routers.templates_core import count_nets_participated
    assert await count_nets_participated(db, owner) == 1


@pytest.mark.asyncio
async def test_converted_schedule_statistics_leave_demo_nets_out(client, db, owner):
    template = await _template(db, owner, "weekly", "Converted")
    started = datetime.now(timezone.utc) - timedelta(days=1)
    for is_demo in (False, True):
        await _raw_net(db, owner, is_demo=is_demo, template=template, status=NetStatus.CLOSED, started_at=started)
    data = (await client.get(f"/api/statistics/templates/{template.id}?days=0")).json()
    assert data["total_instances"] == 1

    demo_template = await _template(db, owner, name="Demo page")
    await _raw_net(db, owner, template=demo_template, status=NetStatus.CLOSED, started_at=started)
    assert (await client.get(f"/api/statistics/templates/{demo_template.id}?days=0")).json()["total_instances"] == 1


@pytest.mark.asyncio
async def test_demo_net_own_statistics_page_works(client, db, owner):
    _, demo_id = await _demo_and_real_closed(db, owner)
    resp = await client.get(f"/api/statistics/nets/{demo_id}")
    assert resp.status_code == 200
    assert resp.json()["total_check_ins"] == 1


@pytest.mark.asyncio
async def test_calendar_and_feed_leave_demo_out(client, db, owner):
    from app.services.schedule_occurrences import get_occurrences
    soon = datetime.utcnow() + timedelta(days=2)
    await _raw_net(db, owner, is_demo=False, name="Real Upcoming", status=NetStatus.SCHEDULED, scheduled_start_time=soon)
    await _raw_net(db, owner, name="Demo Upcoming", status=NetStatus.SCHEDULED, scheduled_start_time=soon)
    occ = await get_occurrences(db, soon - timedelta(days=1), soon + timedelta(days=1))
    assert [o.name for o in occ] == ["Real Upcoming"]
    feed = (await client.get("/feed/schedule.xml")).text
    assert "Real Upcoming" in feed and "Demo Upcoming" not in feed


@pytest.mark.asyncio
async def test_subscribing_to_demo_schedule_refused(client, db, owner, other):
    template = await _template(db, owner)
    resp = await client.post(f"/api/templates/{template.id}/subscribe", headers=auth_headers(other))
    assert resp.status_code == 400
    assert resp.json()["detail"] == DEMO_SUBSCRIBE_REFUSED


@pytest.mark.asyncio
async def test_no_start_notification_list_or_held_log_reminder(db, owner, monkeypatch):
    from app.email_service import EmailService
    from app.net_start import send_net_start_notifications
    from app.services.distribution_list import find_list_reminder_candidates
    from app.services.net_log_hold import send_due_log_hold_reminders

    notified = []

    async def _record(*args, **kwargs):
        notified.append(args)

    monkeypatch.setattr(EmailService, "send_net_notification", staticmethod(_record))
    monkeypatch.setattr(EmailService, "send_log_hold_reminder", staticmethod(_record))

    now = datetime.utcnow()
    demo_id = await _raw_net(db, owner, status=NetStatus.SCHEDULED, distribution_list="group@example.com",
                             scheduled_start_time=now + timedelta(hours=2))
    await send_net_start_notifications(db, await db.get(Net, demo_id))
    assert notified == []
    assert await find_list_reminder_candidates(db, now) == []

    await _set(db, demo_id, status=NetStatus.CLOSED, log_held_since=now - timedelta(days=2))
    assert await send_due_log_hold_reminders(db) == 0
    assert notified == []

    # The same net, not a demo, gets each of them (the check is the demo flag).
    await _set(db, demo_id, is_demo=False, status=NetStatus.SCHEDULED, log_held_since=None)
    assert [n.id for n in await find_list_reminder_candidates(db, now)] == [demo_id]
    await send_net_start_notifications(db, await db.get(Net, demo_id))
    assert len(notified) == 1


@pytest.mark.asyncio
async def test_demo_schedule_has_no_projected_dates(db, owner):
    from app.routers.ncs_schedule import calculate_schedule_dates
    template = await _template(db, owner)
    template.schedule_config = json.dumps({"time": "19:00", "day_of_week": 3})
    assert calculate_schedule_dates(template, datetime.utcnow(), months_ahead=1) == []


# ========== PURGE LEAVES NOTHING BEHIND ==========

def _tables_hanging_off(root: str):
    """Every table with a foreign-key path to *root*, parents first."""
    reached = {root}
    ordered = []
    for table in Base.metadata.sorted_tables:
        if table.name in reached:
            continue
        if any(fk.column.table.name in reached for c in table.columns for fk in c.foreign_keys):
            reached.add(table.name)
            ordered.append(table)
    return ordered


def _value_for(column, n: int):
    kind = column.type
    if isinstance(kind, Enum):
        return list(kind.enum_class)[0] if kind.enum_class else kind.enums[0]
    if isinstance(kind, Boolean):
        return False
    if isinstance(kind, (Integer, BigInteger)):
        return n
    if isinstance(kind, (Float, Numeric)):
        return 1.0
    if isinstance(kind, JSON):
        return []
    if isinstance(kind, UTCDateTime):
        return datetime.now(timezone.utc)  # accepts only aware datetimes
    if isinstance(kind, DateTime):
        return datetime.utcnow()
    if isinstance(kind, Date):
        return date.today()
    if isinstance(kind, Time):
        return dt_module.time(19, 0)
    if isinstance(kind, (String, Text, EncryptedText)):
        return f"x{n}"[: kind.length] if getattr(kind, "length", None) else f"x{n}"
    raise AssertionError(f"No test value for {column.table.name}.{column.name} ({kind!r})")


async def _ensure_row(db, table, made: dict, fixed: dict, overrides: dict) -> int:
    """One row in *table*, made from the models: foreign keys point at rows
    made (or found) for their tables, required columns get a value."""
    if table.name in fixed:
        return fixed[table.name]
    if table.name in made:
        return made[table.name]
    values = {}
    for column in table.columns:
        if column.primary_key and isinstance(column.type, Integer):
            continue
        key = (table.name, column.name)
        if key in overrides:
            values[column.name] = overrides[key]
            continue
        fks = list(column.foreign_keys)
        if fks:
            parent = fks[0].column.table
            if parent.name == table.name:
                continue  # self-reference (a recheck's parent)
            values[column.name] = await _ensure_row(db, parent, made, fixed, overrides)
            continue
        if column.nullable or column.default is not None or column.server_default is not None:
            continue
        values[column.name] = _value_for(column, len(made) + 1)
    result = await db.execute(insert(table).values(**values))
    pk = list(table.primary_key.columns)
    row_id = result.inserted_primary_key[0] if pk else None
    made[table.name] = row_id
    return row_id


async def _dangling_references(db) -> list:
    """(table, column, value) for every foreign key whose row is missing."""
    found = []
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            for fk in column.foreign_keys:
                parent = fk.column.table
                missing = (await db.execute(
                    select(column).where(column.isnot(None), column.notin_(select(fk.column)))
                )).scalars().all()
                found.extend((table.name, column.name, v) for v in missing)
    return found


@pytest.mark.asyncio
async def test_purge_leaves_no_row_behind(db, owner, file_dirs, broadcasts):
    images, logos = file_dirs
    template = await _template(db, owner)
    freq = (await db.execute(select(Frequency))).scalars().first()
    (logos / "logo-test.png").write_bytes(b"png")
    net_id = await _raw_net(db, owner, template=template, status=NetStatus.CLOSED,
                            logo_url="/api/net-logos/logo-test.png")
    (images / str(net_id)).mkdir()
    (images / str(net_id) / "a.png").write_bytes(b"img")
    (images / str(net_id) / "a_thumb.webp").write_bytes(b"img")

    # A net that stays, sharing the frequency, to show the purge stops at the net.
    keep_id = await _raw_net(db, owner, is_demo=False, name="Keep", status=NetStatus.CLOSED)
    db.add(CheckIn(net_id=keep_id, name="Pat", location="Gorham, ME", callsign="KC1KEP", status=StationStatus.CHECKED_IN))
    await db.commit()

    made: dict = {}
    fixed = {"nets": net_id, "users": owner.id, "frequencies": freq.id, "net_templates": template.id}
    overrides = {
        ("chat_images", "image_path"): f"{net_id}/a.png",
        ("chat_images", "thumb_path"): f"{net_id}/a_thumb.webp",
    }
    hanging = _tables_hanging_off("nets")
    assert {"check_ins", "chat_messages", "net_frequencies", "forms", "traffic_log_entries"} <= {t.name for t in hanging}
    for table in hanging:
        await _ensure_row(db, table, made, fixed, overrides)
    await db.commit()
    assert await _dangling_references(db) == []

    net = await db.get(Net, net_id)
    await net_purge.purge_net(db, net, owner, "manual")

    assert await _gone(db, net_id)
    assert await _dangling_references(db) == []
    for table in hanging:
        for column in table.columns:
            if any(fk.column.table.name == "nets" for fk in column.foreign_keys):
                left = (await db.execute(select(func.count()).select_from(table).where(column == net_id))).scalar()
                assert left == 0, f"{table.name}.{column.name} still names the net"
    # Users, frequencies, the schedule and the other net stay.
    assert await db.get(User, owner.id) is not None
    assert (await db.execute(select(Frequency.id).where(Frequency.id == freq.id))).first() is not None
    assert (await db.execute(select(NetTemplate.id).where(NetTemplate.id == template.id))).first() is not None
    assert not await _gone(db, keep_id)
    assert (await db.execute(select(func.count(CheckIn.id)).where(CheckIn.net_id == keep_id))).scalar() == 1
    # Its files went, and the activity log kept a record.
    assert not (images / str(net_id)).exists()
    assert not (logos / "logo-test.png").exists()
    from app.models import AuditEvent
    event = (await db.execute(select(AuditEvent).where(AuditEvent.action == "net.deleted"))).scalar_one()
    assert event.net_id == net_id
    assert json.loads(event.details) == {"status": "closed", "reason": "manual", "demo": True}


@pytest.mark.asyncio
async def test_purge_keeps_a_logo_still_in_use(db, owner, file_dirs, broadcasts):
    _, logos = file_dirs
    (logos / "logo-shared.png").write_bytes(b"png")
    url = "/api/net-logos/logo-shared.png"
    net_id = await _raw_net(db, owner, status=NetStatus.CLOSED, logo_url=url)
    await _raw_net(db, owner, is_demo=False, name="Same logo", status=NetStatus.CLOSED, logo_url=url)
    await net_purge.purge_net(db, await db.get(Net, net_id), None, "expired")
    assert (logos / "logo-shared.png").exists()


@pytest.mark.asyncio
async def test_delete_endpoint_purges_real_net_too(client, db, owner, broadcasts):
    """DELETE /nets/{id} used to leave every row without an ORM cascade."""
    from app.models import NetCallsignRole
    net_id = (await client.post("/api/nets/", json={"name": "Real"}, headers=auth_headers(owner))).json()["id"]
    db.add(NetCallsignRole(net_id=net_id, callsign="KC1ABC", role="NCS"))
    await db.commit()
    assert (await client.delete(f"/api/nets/{net_id}", headers=auth_headers(owner))).status_code == 204
    assert await _gone(db, net_id)
    assert await _dangling_references(db) == []


@pytest.mark.asyncio
async def test_demo_net_never_offers_or_mails_its_list(client, db, owner, mailed):
    net_id = await _demo_net(client, db, owner)
    await _set(db, net_id, status=NetStatus.CLOSED, closed_at=datetime.utcnow(),
               distribution_list="group@example.com")
    body = (await client.get(f"/api/nets/{net_id}", headers=auth_headers(owner))).json()
    assert body["has_distribution_list"] is False
    resp = await client.post(f"/api/nets/{net_id}/resend-log", json={"to": "list"}, headers=auth_headers(owner))
    assert resp.status_code == 400
    # "Subscribers" on a demo net goes to the person asking.
    resp = await client.post(f"/api/nets/{net_id}/resend-log", json={"to": "subscribers"}, headers=auth_headers(owner))
    assert resp.status_code == 202
    assert mailed == ["owner@test.com"]


def test_filed_traffic_goes_only_with_a_demo_net():
    """A net deleted by hand keeps the traffic filed on it (net_id set to
    null); a demo net's purge deletes it."""
    from app.services.net_purge import references_to

    def forms_ref(force):
        return next(r for r in references_to("nets", force) if r.table.name == "forms" and r.column.name == "net_id")

    assert forms_ref(False).set_null is True
    assert forms_ref(True).set_null is False
