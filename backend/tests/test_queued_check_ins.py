"""Check-ins entered while the connection was down (services/queued_check_ins.py,
routers/check_ins.py::create_check_in).

The rules pinned here:

- the same entry sent twice is logged once
- an entry is logged at the time it was typed, by its age and never by the
  device's clock
- a station somebody else logged meanwhile stays one check-in with the
  earlier time; blanks are filled, and what differs is handed back
- another place or frequency, or a check-out in between, is a check-in of its
  own, and a station that has since left isn't put back on the air
- a check-in made with a connection behaves as it always has
"""
import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app
from app.models import ChatMessage, CheckIn, CheckInRevision, Frequency, Net, NetRole, NetStatus, StationStatus, User
from app.services.queued_check_ins import as_utc, entered_time, opened_at, waited_label
from tests.conftest import auth_headers
from tests.test_site_coverage import SITES, _net

MINUTE = 60


def _entry(minutes=None, **body):
    """One entry as the device sends it; minutes: how long it waited."""
    sent = {"callsign": "KC1HILL", "client_id": str(uuid.uuid4()), **body}
    if minutes is not None:
        sent["queued_seconds"] = minutes * MINUTE
    return sent


async def _send(client, net, user, entry):
    return await client.post(f"/api/check-ins/nets/{net.id}/check-ins", json=entry, headers=auth_headers(user))


async def _running_net(db, owner, hours=3):
    net, _, _ = await _net(db, owner)
    net.started_at = datetime.now(UTC) - timedelta(hours=hours)
    net.created_at = net.started_at - timedelta(days=1)  # as a schedule makes them
    await db.commit()
    return net


async def _rows(db, net):
    return (await db.execute(
        select(CheckIn).where(CheckIn.net_id == net.id).order_by(CheckIn.checked_in_at)
        .execution_options(populate_existing=True)
    )).scalars().all()


async def _logged(db, net, minutes_ago, out_minutes_ago=None, **values):
    """A row already in the log, checked in (and out) this long ago."""
    now = datetime.now(UTC)
    row = CheckIn(**{
        "net_id": net.id, "callsign": "KC1HILL", "name": "", "location": "",
        "status": StationStatus.CHECKED_IN, "checked_in_at": now - timedelta(minutes=minutes_ago), **values,
    })
    if out_minutes_ago is not None:
        row.status = StationStatus.CHECKED_OUT
        row.checked_out_at = now - timedelta(minutes=out_minutes_ago)
    db.add(row)
    await db.commit()
    return row


def _ago(value) -> float:
    return (datetime.now(UTC) - as_utc(value)).total_seconds() / MINUTE


# ========== When it was entered ==========

def test_entered_time():
    now = datetime(2026, 12, 26, 1, 0, tzinfo=UTC)
    opened = now - timedelta(hours=1)
    assert entered_time(None, opened, now) is None
    assert entered_time(600, opened, now) == now - timedelta(minutes=10)
    # From before the net opened: the device's clock was wrong, so not used
    assert entered_time(7200, opened, now) is None
    assert entered_time(1e18, opened, now) is None


def test_opened_at():
    start = datetime(2026, 12, 26, 0, 0, tzinfo=UTC)
    net = Net(created_at=start - timedelta(days=1), scheduled_start_time=start, auto_lobby_minutes=30)
    # Nothing says when: the net's own row is all there is
    assert opened_at(net, None) == net.created_at
    # Opened by hand, which checks in whoever opened it; then started
    first = start - timedelta(minutes=50)
    assert opened_at(net, first.replace(tzinfo=None)) == first
    net.started_at = start
    assert opened_at(net, first) == first
    assert opened_at(net, None) == start
    # Opened itself, with nobody checked in until after the start
    net.lobby_opened_automatically = True
    assert opened_at(net, start + timedelta(minutes=5)) == start - timedelta(minutes=30)


def test_waited_label():
    now = datetime(2026, 12, 26, 1, 0, tzinfo=UTC)
    assert waited_label(now - timedelta(seconds=59), now) is None
    assert waited_label(now - timedelta(minutes=1), now) == "1 minute"
    assert waited_label(now - timedelta(minutes=119), now) == "119 minutes"
    assert waited_label(now - timedelta(minutes=150), now) == "2 hours"


# ========== Once each ==========

@pytest.mark.asyncio
async def test_sent_twice_is_logged_once(client, db, owner):
    net = await _running_net(db, owner)
    entry = _entry(10)
    first = await _send(client, net, owner, entry)
    again = await _send(client, net, owner, entry)
    assert first.status_code == again.status_code == 201, again.text
    assert first.json()["id"] == again.json()["id"]
    assert len(await _rows(db, net)) == 1
    chat = (await db.execute(select(ChatMessage.message).where(ChatMessage.net_id == net.id))).scalars().all()
    assert len([m for m in chat if "has checked in" in m]) == 1


@pytest.mark.asyncio
async def test_sent_again_after_the_net_closed_is_still_received(client, db, owner):
    """The first send arrived and its answer was lost; the net has closed since."""
    net = await _running_net(db, owner)
    entry = _entry()
    assert (await _send(client, net, owner, entry)).status_code == 201
    net.status, net.closed_at = NetStatus.CLOSED, datetime.now(UTC)
    await db.commit()
    assert (await _send(client, net, owner, {**entry, "queued_seconds": 60})).status_code == 201
    assert len(await _rows(db, net)) == 1


@pytest_asyncio.fixture()
async def race(client, tmp_path):
    """Separate connections to a file: the in-memory database the other tests
    use has a single one, so nothing there can wait its turn."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'race.db'}")
    sessions = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)

    async def independent_db():
        async with sessions() as session:
            yield session

    original = app.dependency_overrides[get_db]
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    app.dependency_overrides[get_db] = independent_db
    try:
        async with sessions() as session:
            first = User(email="first@example.com", callsign="KC1ONE", is_active=True)
            second = User(email="second@example.com", callsign="KC1TWO", is_active=True)
            session.add_all([first, second])
            await session.commit()
            net = await _running_net(session, first)
            session.add(NetRole(net_id=net.id, user_id=second.id, role="LOGGER"))
            await session.commit()
            yield net, first, second, session
    finally:
        app.dependency_overrides[get_db] = original
        await engine.dispose()


@pytest.mark.asyncio
async def test_two_devices_at_once_log_one_station_once(client, race):
    net, first, second, session = race
    answers = await asyncio.gather(
        _send(client, net, first, _entry(20)), _send(client, net, second, _entry(12)),
    )
    assert [a.status_code for a in answers] == [201, 201]
    assert sorted(a.json()["merged"] for a in answers) == [False, True]
    [row] = await _rows(session, net)
    assert _ago(row.checked_in_at) == pytest.approx(20, abs=0.5)


@pytest.mark.asyncio
async def test_one_entry_sent_from_two_windows_at_once_is_logged_once(client, race):
    net, first, _, session = race
    entry = _entry(20)
    answers = await asyncio.gather(*(_send(client, net, first, entry) for _ in range(3)))
    assert [a.status_code for a in answers] == [201, 201, 201]
    assert len({a.json()["id"] for a in answers}) == 1
    assert len(await _rows(session, net)) == 1


# ========== At the time it was typed ==========

@pytest.mark.asyncio
async def test_logged_when_it_was_typed(client, db, owner):
    net = await _running_net(db, owner)
    answer = await _send(client, net, owner, _entry(25, name="Hill"))
    assert answer.status_code == 201
    assert answer.json()["merged"] is False
    [row] = await _rows(db, net)
    assert _ago(row.checked_in_at) == pytest.approx(25, abs=0.5)
    assert row.status == StationStatus.CHECKED_IN and not row.is_recheck
    chat = (await db.execute(select(ChatMessage.message).where(ChatMessage.net_id == net.id))).scalars().all()
    assert any("has checked in" in m and "(entered 25 minutes ago without a connection)" in m for m in chat)


@pytest.mark.asyncio
async def test_a_wrong_device_clock_logs_it_now(client, db, owner):
    net = await _running_net(db, owner, hours=1)
    assert (await _send(client, net, owner, _entry(60 * 24 * 365))).status_code == 201
    [row] = await _rows(db, net)
    assert _ago(row.checked_in_at) < 1


@pytest.mark.asyncio
async def test_never_logged_before_the_net_opened(client, db, owner):
    """The net was made a day ahead, so a device clock corrected by a few
    hours while the entry waited still falls after it was created."""
    net = await _running_net(db, owner, hours=1)
    assert (await _send(client, net, owner, _entry(5 * 60))).status_code == 201
    [row] = await _rows(db, net)
    assert _ago(row.checked_in_at) < 1


# ========== Somebody else logged the station ==========

@pytest.mark.asyncio
async def test_logged_later_by_somebody_else_takes_the_earlier_time(client, db, owner):
    net = await _running_net(db, owner)
    await _logged(db, net, 5, name="Robert", notes="")
    answer = (await _send(client, net, owner, _entry(
        15, name="Bob", location="Gorham, ME", notes="Needs relief", status="has_traffic"))).json()
    assert answer["merged"] is True
    assert answer["differences"] == [
        {"field": "name", "logged": "Robert", "entered": "Bob"},
        {"field": "status", "logged": "checked_in", "entered": "has_traffic"},
    ]
    [row] = await _rows(db, net)
    assert _ago(row.checked_in_at) == pytest.approx(15, abs=0.5)
    assert (row.name, row.location, row.notes) == ("Robert", "Gorham, ME", "Needs relief")
    assert row.status == StationStatus.CHECKED_IN


@pytest.mark.asyncio
async def test_logged_earlier_by_somebody_else_keeps_its_time(client, db, owner):
    net = await _running_net(db, owner)
    await _logged(db, net, 30, name="Hill")
    answer = (await _send(client, net, owner, _entry(15, name=" hill "))).json()
    assert (answer["merged"], answer["differences"]) == (True, [])
    [row] = await _rows(db, net)
    assert _ago(row.checked_in_at) == pytest.approx(30, abs=0.5)


@pytest.mark.asyncio
async def test_merged_into_a_station_that_has_since_checked_out(client, db, owner):
    net = await _running_net(db, owner)
    await _logged(db, net, 30, out_minutes_ago=5)
    assert (await _send(client, net, owner, _entry(15))).json()["merged"] is True
    [row] = await _rows(db, net)
    assert row.status == StationStatus.CHECKED_OUT
    assert _ago(row.checked_out_at) == pytest.approx(5, abs=0.5)


@pytest.mark.asyncio
async def test_custom_fields_fill_and_differ(client, db, owner):
    net = await _running_net(db, owner)
    await _logged(db, net, 5, custom_fields='{"shift": "Day"}')
    answer = (await _send(client, net, owner, _entry(9, custom_fields={"shift": "Night", "unit": "4"}))).json()
    assert answer["custom_fields"] == {"shift": "Day", "unit": "4"}
    assert answer["differences"] == [{"field": "shift", "logged": "Day", "entered": "Night"}]


@pytest.mark.asyncio
async def test_a_participant_cannot_change_somebody_elses_check_in(client, db, owner, other):
    net = await _running_net(db, owner)
    await _logged(db, net, 5)
    answer = await _send(client, net, other, _entry(15, name="Wrong"))
    assert answer.status_code == 400
    assert "already checked in" in answer.json()["detail"]
    [row] = await _rows(db, net)
    assert row.name == "" and _ago(row.checked_in_at) == pytest.approx(5, abs=0.5)


@pytest.mark.asyncio
async def test_a_station_logged_by_voice_joins_its_own_entry(client, db, owner, other):
    net = await _running_net(db, owner)
    await _logged(db, net, 5, callsign=other.callsign, user_id=other.id)
    answer = await _send(client, net, other, _entry(15, callsign=other.callsign, notes="On battery"))
    assert answer.status_code == 201 and answer.json()["merged"] is True
    [row] = await _rows(db, net)
    assert row.notes == "On battery"


@pytest.mark.asyncio
async def test_a_role_asked_for_is_refused_as_with_a_connection(client, db, owner):
    net = await _running_net(db, owner)
    await _logged(db, net, 5, callsign=owner.callsign, user_id=owner.id)
    answer = await _send(client, net, owner, _entry(15, callsign=owner.callsign, self_role_choice="logger"))
    assert answer.status_code == 400


@pytest.mark.asyncio
async def test_joining_a_check_in_on_a_sent_log_is_a_numbered_correction(client, db, owner):
    net = await _running_net(db, owner)
    await _logged(db, net, 5)
    net.log_sent_at, net.log_revision = datetime.now(UTC), 0
    await db.commit()
    assert (await _send(client, net, owner, _entry(15))).status_code == 201
    await db.refresh(net)
    assert net.log_revision == 1
    assert len((await db.execute(select(CheckInRevision))).scalars().all()) == 1


# ========== A check-in of its own ==========

@pytest.mark.asyncio
async def test_checked_out_in_between_is_a_recheck(client, db, owner):
    net = await _running_net(db, owner)
    await _logged(db, net, 40, out_minutes_ago=30)
    assert (await _send(client, net, owner, _entry(15))).json()["merged"] is False
    first, second = await _rows(db, net)
    assert second.is_recheck and second.status == StationStatus.CHECKED_IN
    assert _ago(second.checked_in_at) == pytest.approx(15, abs=0.5)


@pytest.mark.asyncio
async def test_before_a_station_checked_out_and_came_back(client, db, owner):
    """Typed while the station's first stay was running, with a second one
    since: it belongs to the first."""
    net = await _running_net(db, owner)
    first = await _logged(db, net, 60, out_minutes_ago=40)
    await _logged(db, net, 20, is_recheck=True, parent_check_in_id=first.id)
    assert (await _send(client, net, owner, _entry(50, notes="Late"))).json()["id"] == first.id
    rows = await _rows(db, net)
    assert [r.notes for r in rows] == ["Late", None]


@pytest.mark.asyncio
async def test_another_frequency_is_its_own_check_in_and_leaves_with_the_station(client, db, owner):
    net = await _running_net(db, owner)
    one, two = (await db.execute(select(Frequency).order_by(Frequency.id))).scalars().all()
    await _logged(db, net, 30, out_minutes_ago=5, frequency_id=one.id)
    assert (await _send(client, net, owner, _entry(15, frequency_id=two.id))).json()["merged"] is False
    _, second = await _rows(db, net)
    assert second.frequency_id == two.id
    assert second.status == StationStatus.CHECKED_OUT
    assert _ago(second.checked_out_at) == pytest.approx(5, abs=0.5)


async def _two_sites(client, net, owner):
    sites = (await client.put(
        f"/api/nets/{net.id}/coverage-sites", json=SITES, headers=auth_headers(owner))).json()
    return sites[0]["id"], sites[1]["id"]


@pytest.mark.asyncio
async def test_an_earlier_place_ends_when_the_station_was_logged_at_the_next(client, db, owner):
    net = await _running_net(db, owner)
    a, b = await _two_sites(client, net, owner)
    await _logged(db, net, 5, coverage_site_id=b, operating_position="B")
    assert (await _send(client, net, owner, _entry(20, coverage_site_id=a))).json()["merged"] is False
    first, second = await _rows(db, net)
    assert (first.coverage_site_id, first.status) == (a, StationStatus.CHECKED_OUT)
    assert as_utc(first.checked_out_at) == as_utc(second.checked_in_at)
    assert second.status == StationStatus.CHECKED_IN


@pytest.mark.asyncio
async def test_a_move_ends_the_earlier_place_when_it_was_typed(client, db, owner):
    net = await _running_net(db, owner)
    a, b = await _two_sites(client, net, owner)
    await _logged(db, net, 60, coverage_site_id=a, operating_position="A")
    assert (await _send(client, net, owner, _entry(20, coverage_site_id=b))).status_code == 201
    first, second = await _rows(db, net)
    assert first.status == StationStatus.CHECKED_OUT
    assert _ago(first.checked_out_at) == pytest.approx(20, abs=0.5)
    assert second.status == StationStatus.CHECKED_IN


@pytest.mark.asyncio
async def test_a_move_two_people_logged_happened_when_the_first_did(client, db, owner):
    """At A, then logged at B with a connection; the queued entry says it was
    at B sooner. One check-in at B, and A ends when it starts."""
    net = await _running_net(db, owner)
    a, b = await _two_sites(client, net, owner)
    await _logged(db, net, 60, out_minutes_ago=10, coverage_site_id=a, operating_position="A")
    await _logged(db, net, 10, coverage_site_id=b, operating_position="B")
    assert (await _send(client, net, owner, _entry(20, coverage_site_id=b))).json()["merged"] is True
    first, second = await _rows(db, net)
    assert _ago(first.checked_out_at) == pytest.approx(20, abs=0.5)
    assert _ago(second.checked_in_at) == pytest.approx(20, abs=0.5)


# ========== The net has closed ==========

@pytest.mark.asyncio
async def test_a_closed_net_refuses_it_with_the_reason(client, db, owner):
    net = await _running_net(db, owner)
    net.status, net.closed_at = NetStatus.CLOSED, datetime.now(UTC)
    await db.commit()
    answer = await _send(client, net, owner, _entry(15))
    assert (answer.status_code, answer.json()["detail"]) == (400, "This net has closed.")


@pytest.mark.asyncio
async def test_a_held_log_takes_it_at_its_time_unless_the_net_had_closed(client, db, owner):
    net = await _running_net(db, owner)
    closed = datetime.now(UTC) - timedelta(minutes=10)
    net.status, net.closed_at, net.log_held_since = NetStatus.CLOSED, closed, closed
    await db.commit()
    assert (await _send(client, net, owner, _entry(5))).status_code == 400
    assert (await _send(client, net, owner, _entry(15))).status_code == 201
    [row] = await _rows(db, net)
    assert _ago(row.checked_in_at) == pytest.approx(15, abs=0.5) and not row.time_not_recorded


# ========== With a connection, nothing changed ==========

@pytest.mark.asyncio
async def test_with_a_connection_a_duplicate_is_still_refused(client, db, owner):
    net = await _running_net(db, owner)
    assert (await _send(client, net, owner, _entry())).status_code == 201
    answer = await _send(client, net, owner, _entry())
    assert (answer.status_code, answer.json()["detail"]) == (400, "KC1HILL is already checked in")
    assert (await _send(client, net, owner, {"callsign": "K1NOID"})).status_code == 201
    assert (await _send(client, net, owner, {"callsign": "K2NOID"})).status_code == 201
