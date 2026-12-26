"""
Long stays nobody ended (services/long_stays.py): who is asked about, what an
answer saves, and that a net without one closes as it always did.

The two-day event these are written around runs Saturday 9 AM to Sunday
evening, December 19 and 20, 2026, Eastern time (UTC-5).
"""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.models import (
    AuditEvent, CheckIn, CheckInRevision, Net, NetRole, NetStatus, NetTemplate, StationStatus, User,
)
from app.services import long_stays, net_closure
from app.services.long_stays import ask_about_long_stays, people_to_ask, row_states
from tests.conftest import auth_headers

EASTERN = ZoneInfo("America/New_York")


def sat(hour, minute=0):
    return datetime(2026, 12, 19, hour, minute, tzinfo=EASTERN).astimezone(timezone.utc)


def sun(hour, minute=0):
    return datetime(2026, 12, 20, hour, minute, tzinfo=EASTERN).astimezone(timezone.utc)


# ========== THE RULE, OVER PLAIN ROWS ==========

_ids = iter(range(1, 100000))


def row(at, out=None, callsign="W1AW", user_id=None, **fields):
    return SimpleNamespace(
        id=next(_ids), callsign=callsign, user_id=user_id, name=None, checked_in_at=at, checked_out_at=out,
        status=StationStatus.CHECKED_OUT if out else StationStatus.CHECKED_IN, time_not_recorded=False,
        stay_confirmed_at=None, **fields)


def event(start=None, end=None):
    return SimpleNamespace(started_at=start or sat(9), scheduled_start_time=None, closed_at=end or sun(18),
                           status=NetStatus.CLOSED)


def test_checked_out_both_days_asks_nobody():
    assert people_to_ask(event(), [row(sat(9), sat(17)), row(sun(8), sun(15))]) == []


def test_forgot_saturday_and_never_came_back():
    rows = [row(sat(9, 30), user_id=7), row(sat(10), sat(16), callsign="K1ABC")]
    [person] = people_to_ask(event(), rows, [(7, sat(16, 40)), (8, sun(12))])
    [stay] = person.stays
    assert person.callsign == "W1AW"
    assert stay.duration == timedelta(hours=32, minutes=30)
    assert (stay.last_heard_at, stay.last_heard_in, stay.suggested_at) == (sat(16, 40), "chat", sat(16, 40))


def test_forgot_saturday_back_sunday_and_checked_out():
    """Sunday's check-out was stamped on Saturday's row too."""
    saturday, sunday = row(sat(9), sun(15), user_id=7), row(sun(8), sun(15), user_id=7)
    states = row_states(event(), [saturday, sunday])
    assert states[saturday.id].state == "assumed" and states[sunday.id].state == "stated"
    [person] = people_to_ask(event(), [saturday, sunday], [(7, sat(16)), (7, sun(9))])
    [stay] = person.stays
    assert [r.id for r in stay.rows] == [saturday.id]
    # Sunday's activity says nothing about when Saturday ended
    assert stay.suggested_at == sat(16)
    assert stay.latest_at == sun(8)


def test_moving_on_sunday_ends_saturdays_row_but_does_not_state_it():
    saturday, sunday = row(sat(20), sun(9) + timedelta(milliseconds=800)), row(sun(9), sun(12))
    [person] = people_to_ask(event(), [saturday, sunday])
    assert [r.id for r in person.stays[0].rows] == [saturday.id]
    assert person.stays[0].suggested_at == sat(20)


def test_long_shift_with_rechecks_and_one_check_out_is_trusted():
    """Checking out stamps the earlier rows too, but nobody forgot anything."""
    rows = [row(sat(8), sat(21, 30)), row(sat(13), sat(21, 30)), row(sat(17), sat(21, 30))]
    assert people_to_ask(event(start=sat(8)), rows) == []
    # Moved to another place at the end of the same day
    rows = [row(sat(8), sat(21)), row(sat(13), sat(21)), row(sat(18), sat(21)), row(sat(21), sat(22))]
    assert people_to_ask(event(start=sat(8)), rows) == []


def test_a_night_between_rechecks_still_asks_about_every_saturday_row():
    rows = [row(sat(9), sun(15)), row(sat(12), sun(15)), row(sun(8), sun(15))]
    [person] = people_to_ask(event(), rows)
    assert {r.id for r in person.stays[0].rows} == {rows[0].id, rows[1].id}
    assert person.stays[0].suggested_at == sat(12)


def test_overnight_shift_with_its_own_check_out_is_trusted():
    assert people_to_ask(event(), [row(sat(18), sun(9))]) == []


def test_both_days_forgotten_are_two_stays_on_one_line():
    saturday, sunday = row(sat(9)), row(sun(5))
    [person] = people_to_ask(event(end=sun(20)), [saturday, sunday])
    assert [[r.id for r in s.rows] for s in person.stays] == [[saturday.id], [sunday.id]]
    assert person.stays[0].latest_at == sun(5)


def test_an_afternoon_recheck_ends_with_the_morning_row():
    morning, afternoon = row(sat(9)), row(sat(14))
    [person] = people_to_ask(event(end=sat(23)), [morning, afternoon])
    [stay] = person.stays
    assert {r.id for r in stay.rows} == {morning.id, afternoon.id}
    assert stay.earliest_at == stay.suggested_at == sat(14)


def test_a_move_keeps_its_own_time_when_the_next_row_is_answered():
    shelter, home = row(sat(9), sat(11)), row(sat(11))
    [person] = people_to_ask(event(), [shelter, home])
    [stay] = person.stays
    assert [r.id for r in stay.rows] == [home.id]


def test_exactly_twelve_hours_is_not_long():
    assert people_to_ask(event(end=sat(21)), [row(sat(9))]) == []
    assert len(people_to_ask(event(end=sat(21) + timedelta(seconds=1)), [row(sat(9))])) == 1


def test_time_before_the_net_started_does_not_count():
    """Checked in two days early, as on net 137."""
    early = row(sat(9) - timedelta(days=2))
    assert people_to_ask(event(end=sat(15)), [early]) == []


def test_daylight_saving_counts_real_hours():
    # Clocks went back on November 1, 2026: 8 PM to 7:30 AM is 12.5 hours
    start = datetime(2026, 10, 31, 20, tzinfo=EASTERN).astimezone(timezone.utc)
    fall = datetime(2026, 11, 1, 7, 30, tzinfo=EASTERN).astimezone(timezone.utc)
    assert len(people_to_ask(event(start, fall), [row(start)])) == 1
    # and forward on March 8: 8 PM to 8:30 AM is 11.5 hours
    start = datetime(2026, 3, 7, 20, tzinfo=EASTERN).astimezone(timezone.utc)
    spring = datetime(2026, 3, 8, 8, 30, tzinfo=EASTERN).astimezone(timezone.utc)
    assert people_to_ask(event(start, spring), [row(start)]) == []


def test_one_person_under_two_callsigns_is_one_line():
    rows = [row(sat(9), user_id=7), row(sat(9, 5), callsign="WRXX123", user_id=7), row(sat(9, 6), callsign="w1aw")]
    assert len(people_to_ask(event(), rows)) == 1


def test_a_check_out_clicked_after_the_close_states_nothing():
    late = row(sat(9), sun(18) + timedelta(days=1))
    state = row_states(event(), [late])[late.id]
    assert state.state == "assumed" and state.ended_at == sun(18)


def test_a_station_added_with_no_time_is_never_asked_about():
    added = row(sun(18))
    added.time_not_recorded = True
    assert people_to_ask(event(), [added]) == []


# ========== OVER THE API ==========

@pytest.fixture()
def sent_logs(monkeypatch):
    sent = []

    async def _fake_send(db, net, **kwargs):
        sent.append(net.id)

    monkeypatch.setattr(net_closure, "send_net_log", _fake_send)
    return sent


@pytest.fixture()
def questions(monkeypatch):
    """Every check-out times email, as (address, subject, html)."""
    import app.email.long_stays as email
    sent = []

    async def _record(to_email, subject, html_content, unsubscribe_token=None, **_):
        sent.append((to_email, subject, html_content))

    monkeypatch.setattr(email, "send_email", _record)
    return sent


NOW = datetime.now(timezone.utc).replace(microsecond=0)  # one clock for a whole test


@pytest.fixture(autouse=True)
def _read_the_clock():
    """Read for each test: the file is loaded minutes before its tests run in
    a long suite, and an email that says 28h 0m would say 28h 7m."""
    global NOW
    NOW = datetime.now(timezone.utc).replace(microsecond=0)


def hours_ago(hours):
    return NOW - timedelta(hours=hours)


def utc(value):
    value = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


async def _net(db, owner, started=30, status=NetStatus.ACTIVE, **fields):
    net = Net(name="Field Day", owner_id=owner.id, status=status, started_at=hours_ago(started), **fields)
    db.add(net)
    await db.flush()
    db.add(NetRole(net_id=net.id, user_id=owner.id, role="NCS"))
    await db.commit()
    return net


async def _station(db, net, callsign, checked_in, out=None, user=None):
    check_in = CheckIn(
        net_id=net.id, callsign=callsign, name="Pat", location="Windham, ME", user_id=user.id if user else None,
        checked_in_at=hours_ago(checked_in), checked_out_at=hours_ago(out) if out is not None else None,
        status=StationStatus.CHECKED_OUT if out is not None else StationStatus.CHECKED_IN)
    db.add(check_in)
    await db.commit()
    return check_in


async def _open_net(db, owner, **fields):
    """The owner (NCS) checked in and out; W1AW checked in 28 hours ago and
    was never checked out."""
    net = await _net(db, owner, **fields)
    await _station(db, net, owner.callsign, 29, 2, user=owner)
    return net, await _station(db, net, "W1AW", 28)


async def _fresh(db, model, id_):
    return (await db.execute(select(model).where(model.id == id_)
                             .execution_options(populate_existing=True))).scalar_one()


async def _close(client, net, user, **body):
    return await client.post(f"/api/nets/{net.id}/close", json=body, headers=auth_headers(user))


async def _list(client, net, user, **params):
    return await client.get(f"/api/nets/{net.id}/long-stays", params=params, headers=auth_headers(user))


async def _answer(client, net, user, **body):
    return await client.post(f"/api/nets/{net.id}/long-stays", json=body, headers=auth_headers(user))


@pytest.mark.asyncio
async def test_close_with_answers(client, db, owner, sent_logs, questions):
    net, station = await _open_net(db, owner)
    other_station = await _station(db, net, "K1ABC", 27)
    body = (await _list(client, net, owner)).json()
    assert [p["callsign"] for p in body["people"]] == ["K1ABC", "W1AW"]
    assert body["can_change_end"] is True

    resp = await _close(client, net, owner, long_stays=[
        {"check_in_ids": [station.id], "checked_out_at": hours_ago(22).isoformat()},
        {"check_in_ids": [other_station.id], "whole_time": True},
    ])
    assert resp.status_code == 200, resp.text
    net = await _fresh(db, Net, net.id)
    station, other_station = await _fresh(db, CheckIn, station.id), await _fresh(db, CheckIn, other_station.id)
    assert utc(station.checked_out_at) == hours_ago(22)
    assert utc(other_station.checked_out_at) == utc(net.closed_at)
    for answered in (station, other_station):
        assert answered.status == StationStatus.CHECKED_OUT
        assert answered.stay_confirmed_at is not None and answered.stay_confirmed_by_id == owner.id
    assert net.long_stays_asked_at is not None
    assert net.log_revision == 0            # before the log went out, so no correction
    assert questions == [] and sent_logs == [net.id]
    assert (await _list(client, net, owner)).json()["people"] == []


@pytest.mark.asyncio
async def test_close_without_answers_asks_by_email_once(client, db, owner, other, sent_logs, questions):
    template = NetTemplate(name="Weekly", owner_id=other.id)
    db.add(template)
    await db.flush()
    net, station = await _open_net(db, owner, template_id=template.id)
    resp = await _close(client, net, owner)
    assert resp.status_code == 200 and resp.json()["long_stays_asked"] is True
    # The closer is also the net's manager: one email each
    assert sorted(q[0] for q in questions) == sorted([owner.email, other.email])
    _to, subject, html = questions[0]
    assert subject.startswith("Check-out times to confirm: Field Day - ")
    assert "1 station has more than" in html and "W1AW" in html and "28h 0m" in html
    assert f"/nets/{net.id}?long_stays=1" in html
    station = await _fresh(db, CheckIn, station.id)
    assert station.checked_out_at is None and station.status == StationStatus.CHECKED_IN

    questions.clear()
    net = await _fresh(db, Net, net.id)
    assert await ask_about_long_stays(db, [net]) == []
    assert questions == []


@pytest.mark.asyncio
async def test_skipped_then_answered_from_the_link_is_one_correction(client, db, owner, sent_logs, questions):
    net, station = await _open_net(db, owner)
    recheck = await _station(db, net, "W1AW", 27)
    second = await _station(db, net, "K1ABC", 26)
    await _close(client, net, owner)
    assert (await _fresh(db, Net, net.id)).log_revision == 0

    resp = await _answer(client, net, owner, answers=[
        {"check_in_ids": [station.id, recheck.id], "checked_out_at": hours_ago(20).isoformat()},
        {"check_in_ids": [second.id], "whole_time": True},
    ])
    assert resp.status_code == 200, resp.text
    assert resp.json()["people"] == []
    assert (await _fresh(db, Net, net.id)).log_revision == 1
    changes = (await db.execute(select(CheckInRevision).where(CheckInRevision.net_id == net.id))).scalars().all()
    assert {c.check_in_id for c in changes} == {station.id, recheck.id, second.id}
    assert {c.revision for c in changes} == {1}
    # Neither asked again nor mailed the log again
    assert sent_logs == [net.id] and len(questions) == 1


@pytest.mark.asyncio
async def test_whole_time_keeps_a_copied_check_out(client, db, owner, sent_logs, questions):
    """Back the next day and checked out 2 hours ago: the whole time ends then."""
    net = await _net(db, owner)
    first, back = await _station(db, net, owner.callsign, 28, 2, owner), await _station(db, net, owner.callsign, 5, 2, owner)
    await _close(client, net, owner)
    resp = await _answer(client, net, owner, answers=[{"check_in_ids": [first.id], "whole_time": True}])
    assert resp.json()["people"] == []
    first = await _fresh(db, CheckIn, first.id)
    assert utc(first.checked_out_at) == hours_ago(2) and first.stay_confirmed_at is not None
    assert (await _fresh(db, CheckIn, back.id)).stay_confirmed_at is None
    # The figure in the log did not change, so neither did its revision
    assert (await _fresh(db, Net, net.id)).log_revision == 0


@pytest.mark.asyncio
async def test_the_real_check_out_path_copies_and_is_asked_about(client, db, owner, sent_logs, questions):
    """Through update_check_in: the station's Check out button acts on its
    oldest open row, and the newer one gets the same time."""
    net = await _net(db, owner)
    saturday = await _station(db, net, owner.callsign, 28, user=owner)
    await _station(db, net, owner.callsign, 4, user=owner)
    resp = await client.put(f"/api/check-ins/check-ins/{saturday.id}", json={"status": "checked_out"},
                            headers=auth_headers(owner))
    assert resp.status_code == 200
    [person] = (await _list(client, net, owner)).json()["people"]
    assert person["stays"][0]["check_in_ids"] == [saturday.id]


@pytest.mark.asyncio
async def test_back_on_the_air_clears_the_answer(client, db, owner, sent_logs, questions):
    net, station = await _open_net(db, owner)
    await _close(client, net, owner, long_stays=[{"check_in_ids": [station.id], "whole_time": True}])
    await client.put(f"/api/check-ins/check-ins/{station.id}", json={"name": "Hiram"}, headers=auth_headers(owner))
    assert (await _fresh(db, CheckIn, station.id)).stay_confirmed_at is not None
    await client.put(f"/api/check-ins/check-ins/{station.id}", json={"status": "checked_in"}, headers=auth_headers(owner))
    station = await _fresh(db, CheckIn, station.id)
    assert station.stay_confirmed_at is None and station.stay_confirmed_by_id is None


# ---------- When the net ended ----------

@pytest.mark.asyncio
async def test_earlier_end_at_close_fixes_who_it_fixes(client, db, owner, sent_logs, questions):
    net, station = await _open_net(db, owner)
    end = hours_ago(20)
    preview = (await _list(client, net, owner, ended_at=end.isoformat())).json()
    assert preview["people"] == []
    assert preview["check_outs_after_end"] == 1   # the owner's, 2 hours ago
    assert (await _fresh(db, Net, net.id)).status == NetStatus.ACTIVE

    resp = await _close(client, net, owner, ended_at=end.isoformat(), hold_log=True)
    assert resp.status_code == 200, resp.text
    net = await _fresh(db, Net, net.id)
    assert utc(net.closed_at) == end
    rows = (await db.execute(select(CheckIn).where(CheckIn.net_id == net.id)
                             .execution_options(populate_existing=True))).scalars().all()
    assert all(r.checked_out_at is None or utc(r.checked_out_at) <= end for r in rows)
    # The held log's daily reminder counts from the closing, not the end
    assert utc(net.log_held_since) > hours_ago(1)
    assert questions == [] and net.long_stays_asked_at is not None


@pytest.mark.asyncio
async def test_earlier_end_pulls_check_outs_back_in_one_correction(client, db, owner, sent_logs, questions):
    net, station = await _open_net(db, owner)
    await _close(client, net, owner, long_stays=[{"check_in_ids": [station.id], "whole_time": True}])
    end = hours_ago(10)
    assert (await _answer(client, net, owner, ended_at=end.isoformat())).status_code == 200
    station = await _fresh(db, CheckIn, station.id)
    assert utc(station.checked_out_at) == end and station.stay_confirmed_at is not None
    net = await _fresh(db, Net, net.id)
    assert utc(net.closed_at) == end and net.log_revision == 1


@pytest.mark.asyncio
async def test_edit_net_end_time_pulls_check_outs_back_too(client, db, owner, sent_logs, questions):
    net, station = await _open_net(db, owner)
    await _close(client, net, owner, long_stays=[{"check_in_ids": [station.id], "whole_time": True}])
    end = hours_ago(10)
    resp = await client.put(f"/api/nets/{net.id}", json={"closed_at": end.isoformat()}, headers=auth_headers(owner))
    assert resp.status_code == 200
    assert utc((await _fresh(db, CheckIn, station.id)).checked_out_at) == end
    assert (await _fresh(db, Net, net.id)).log_revision == 1


@pytest.mark.asyncio
async def test_impossible_times_are_refused_and_save_nothing(client, db, owner, sent_logs, questions):
    net, station = await _open_net(db, owner)
    late = await _station(db, net, "K1ABC", 3)
    bad = [
        {"ended_at": hours_ago(-2).isoformat()},      # the future
        {"ended_at": hours_ago(5).isoformat()},       # K1ABC checked in after it
        {"long_stays": [{"check_in_ids": [station.id], "checked_out_at": hours_ago(29).isoformat()}]},
        {"long_stays": [{"check_in_ids": [station.id], "checked_out_at": hours_ago(-1).isoformat()}]},
        {"long_stays": [{"check_in_ids": [999999], "whole_time": True}]},
    ]
    for body in bad:
        assert (await _close(client, net, owner, **body)).status_code == 400, body
    assert (await _close(client, net, owner, long_stays=[{"check_in_ids": [station.id]}])).status_code == 422
    assert (await _fresh(db, Net, net.id)).status == NetStatus.ACTIVE
    assert (await _fresh(db, CheckIn, station.id)).checked_out_at is None
    assert (await _list(client, net, owner, ended_at=hours_ago(5).isoformat())).status_code == 400
    assert late.checked_out_at is None


@pytest.mark.asyncio
async def test_a_time_typed_to_the_minute_fits(client, db, owner, sent_logs, questions):
    net, station = await _open_net(db, owner)
    station.checked_in_at = station.checked_in_at.replace(second=40)
    await db.commit()
    typed = station.checked_in_at.replace(second=0)
    resp = await _close(client, net, owner, long_stays=[{"check_in_ids": [station.id], "checked_out_at": typed.isoformat()}])
    assert resp.status_code == 200, resp.text
    station = await _fresh(db, CheckIn, station.id)
    assert utc(station.checked_out_at) == utc(station.checked_in_at)


# ---------- Who, and two at once ----------

@pytest.mark.asyncio
async def test_only_people_who_can_correct_the_log(client, db, owner, other, sent_logs, questions):
    net, station = await _open_net(db, owner)
    answers = [{"check_in_ids": [station.id], "whole_time": True}]
    assert (await _list(client, net, other)).status_code == 403
    assert (await client.get(f"/api/nets/{net.id}/long-stays")).status_code == 401
    assert (await _answer(client, net, owner, answers=answers)).status_code == 400   # still running
    await _close(client, net, owner)
    assert (await _answer(client, net, other, answers=answers)).status_code == 403
    actions = (await client.get(f"/api/nets/{net.id}", headers=auth_headers(other))).json()["actions"]
    assert actions["confirm_stays"] is False

    # A Logger corrects the log, but only someone who can edit the net moves its end
    db.add(NetRole(net_id=net.id, user_id=other.id, role="LOGGER"))
    await db.commit()
    body = (await _list(client, net, other)).json()
    assert len(body["people"]) == 1 and body["can_change_end"] is False
    assert (await _answer(client, net, other, ended_at=hours_ago(1).isoformat())).status_code == 403
    assert (await _answer(client, net, other, answers=answers)).status_code == 200
    assert (await _fresh(db, CheckIn, station.id)).stay_confirmed_by_id == other.id


@pytest.mark.asyncio
async def test_second_answer_does_not_replace_the_first(client, db, owner, other, sent_logs, questions):
    net, station = await _open_net(db, owner)
    second = await _station(db, net, "K1ABC", 27)
    db.add(NetRole(net_id=net.id, user_id=other.id, role="LOGGER"))
    await db.commit()
    await _close(client, net, owner)
    first = await _answer(client, net, owner, answers=[
        {"check_in_ids": [station.id], "checked_out_at": hours_ago(20).isoformat()}])
    assert first.json()["already_answered"] == []
    # The other person's list still showed both
    resp = await _answer(client, net, other, answers=[
        {"check_in_ids": [station.id], "whole_time": True}, {"check_in_ids": [second.id], "whole_time": True}])
    assert resp.status_code == 200
    assert resp.json()["already_answered"] == ["W1AW"] and resp.json()["people"] == []
    station = await _fresh(db, CheckIn, station.id)
    assert utc(station.checked_out_at) == hours_ago(20) and station.stay_confirmed_by_id == owner.id
    assert (await _fresh(db, CheckIn, second.id)).stay_confirmed_by_id == other.id


@pytest.mark.asyncio
async def test_simultaneous_answers_on_a_real_database(tmp_path, monkeypatch):
    """Two connections at once: one answer is kept, the other is told."""
    import asyncio
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from app.database import Base
    from app.routers.long_stays import answer_long_stays
    from app.schemas import LongStaysRequest
    from app.models import UserRole

    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'two.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as setup:
        manager = User(email="m@example.com", callsign="N1MGR", role=UserRole.USER, is_active=True)
        setup.add(manager)
        await setup.flush()
        net = Net(name="Two", owner_id=manager.id, status=NetStatus.CLOSED, started_at=hours_ago(30),
                  closed_at=hours_ago(1), log_sent_at=hours_ago(1), log_revision=0)
        setup.add(net)
        await setup.flush()
        station = CheckIn(net_id=net.id, callsign="W1AW", name="Pat", location="Windham, ME", checked_in_at=hours_ago(28), status=StationStatus.CHECKED_IN)
        setup.add(station)
        await setup.commit()

    async def answer(hours):
        async with AsyncSession(engine, expire_on_commit=False) as session:
            user = await session.get(User, manager.id)
            return await answer_long_stays(net.id, LongStaysRequest(answers=[
                {"check_in_ids": [station.id], "checked_out_at": hours_ago(hours)}]), user, session)

    results = await asyncio.gather(answer(20), answer(15))
    assert sorted(len(r.already_answered) for r in results) == [0, 1]
    async with AsyncSession(engine) as check:
        assert (await check.get(Net, net.id)).log_revision == 1
        assert len((await check.execute(select(CheckInRevision))).scalars().all()) == 1
    await engine.dispose()


# ---------- Held log, auto-close, demo, imports, old nets ----------

@pytest.mark.asyncio
async def test_answers_while_the_log_is_held_are_not_corrections(client, db, owner, sent_logs, questions):
    net, station = await _open_net(db, owner)
    await _close(client, net, owner, hold_log=True)
    assert len(questions) == 1 and sent_logs == []
    resp = await _answer(client, net, owner, answers=[{"check_in_ids": [station.id], "whole_time": True}])
    assert resp.status_code == 200
    net = await _fresh(db, Net, net.id)
    assert net.log_revision is None and net.log_held_since is not None and sent_logs == []


@pytest.mark.asyncio
async def test_auto_close_asks_the_manager(db, owner, sent_logs, questions):
    from app.ncs_reminder_service import NCSReminderService
    from tests.test_net_auto_close import _patched_session_local
    net, station = await _open_net(db, owner, auto_close_after_minutes=60)
    net_id, station_id, email = net.id, station.id, owner.email
    db.expire_all()  # as the scheduler's own session: times as stored, with no zone
    async with _patched_session_local(db):
        await NCSReminderService()._check_and_close_inactive_nets()
    net = await _fresh(db, Net, net_id)
    assert net.status == NetStatus.CLOSED and net.long_stays_asked_at is not None
    assert [q[0] for q in questions] == [email]
    assert (await _fresh(db, CheckIn, station_id)).checked_out_at is None


@pytest.mark.asyncio
async def test_demo_net_is_listed_but_never_emailed(client, db, owner, sent_logs, questions):
    net, _station_row = await _open_net(db, owner, is_demo=True)
    assert len((await _list(client, net, owner)).json()["people"]) == 1
    await _close(client, net, owner)
    assert questions == []
    assert (await _fresh(db, Net, net.id)).long_stays_asked_at is not None


@pytest.mark.asyncio
async def test_demo_net_with_an_earlier_end_is_kept_a_day(client, db, owner, sent_logs, questions):
    net, _station_row = await _open_net(db, owner, is_demo=True)
    await _close(client, net, owner, ended_at=hours_ago(27).isoformat())
    assert utc((await _fresh(db, Net, net.id)).delete_after) > hours_ago(-23)


@pytest.mark.asyncio
async def test_email_turned_off_is_respected(client, db, owner, other, sent_logs, questions):
    template = NetTemplate(name="Weekly", owner_id=other.id)
    db.add(template)
    other.email_notifications = False
    await db.flush()
    net, _station_row = await _open_net(db, owner, template_id=template.id)
    await _close(client, net, owner)
    assert [q[0] for q in questions] == [owner.email]


@pytest.mark.asyncio
async def test_backfilled_net_is_never_asked_about(client, db, owner, sent_logs, questions):
    net = Net(name="Paper", owner_id=owner.id, status=NetStatus.SCHEDULED)
    db.add(net)
    await db.commit()
    start, end = hours_ago(40), hours_ago(10)
    resp = await client.post(
        f"/api/nets/{net.id}/import/csv", headers=auth_headers(owner),
        files={"file": ("log.csv", f"callsign,location,checked_in_at\nW1AW,Windham,{start.isoformat()}\n", "text/csv")},
        data={"net_started_at": start.replace(tzinfo=None).isoformat(), "net_closed_at": end.replace(tzinfo=None).isoformat(),
              "assume_utc": "true", "close_net_on_import": "true", "timezone_name": "UTC"})
    assert resp.status_code == 200 and resp.json()["closed"] is True, resp.text
    assert questions == [] and (await _fresh(db, Net, net.id)).long_stays_asked_at is None


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [NetStatus.CLOSED, NetStatus.ARCHIVED])
async def test_old_net_opens_and_saves_without_any_email(client, db, owner, sent_logs, questions, status):
    """Closed before anyone was asked: no mark on it, but the list works."""
    net, station = await _open_net(db, owner)
    net.status, net.closed_at, net.log_sent_at, net.log_revision = status, hours_ago(1), hours_ago(1), 0
    await db.commit()
    assert (await client.get(f"/api/nets/{net.id}", headers=auth_headers(owner))).json()["long_stays_asked"] is False
    assert len((await _list(client, net, owner)).json()["people"]) == 1
    resp = await _answer(client, net, owner, answers=[
        {"check_in_ids": [station.id], "checked_out_at": hours_ago(20).isoformat()}])
    assert resp.status_code == 200 and resp.json()["people"] == []
    net = await _fresh(db, Net, net.id)
    assert net.log_revision == 1 and net.long_stays_asked_at is None
    assert questions == [] and sent_logs == []
    event = (await db.execute(select(AuditEvent).where(AuditEvent.action == "net.check_out_times_fixed"))).scalar_one()
    assert json.loads(event.details)["rows"] == 1


@pytest.mark.asyncio
async def test_several_nets_make_one_email_for_their_manager(db, owner, other, questions):
    nets = []
    for name, manager in (("Alpha", owner), ("Bravo", owner), ("Charlie", other)):
        net, _station_row = await _open_net(db, manager)
        net.name, net.status, net.closed_at = name, NetStatus.ARCHIVED, hours_ago(1)
        nets.append(net)
    quiet = await _net(db, owner, status=NetStatus.CLOSED, closed_at=hours_ago(1))
    await db.commit()
    assert await ask_about_long_stays(db, nets + [quiet]) == [n.id for n in nets]
    mail = {to: (subject, html) for to, subject, html in questions}
    assert len(questions) == 2
    subject, html = mail[owner.email]
    assert subject == "Check-out times to confirm on 2 nets"
    assert "On 2 nets, stations have more than" in html and "Open each net to enter" in html
    assert "Alpha" in html and "Bravo" in html and "Charlie" not in html
    assert all(f"/nets/{n.id}?long_stays=1" in html for n in nets[:2])
    assert mail[other.email][0].startswith("Check-out times to confirm: Charlie - ")
    assert (await _fresh(db, Net, quiet.id)).long_stays_asked_at is None


# ---------- A net with no long stay closes as it always did ----------

@pytest.mark.asyncio
async def test_ordinary_close_is_byte_identical(client, db, owner, monkeypatch, questions):
    """The same net closed with and without this feature's step: the closing
    emails and every export are the same bytes, and no check-in changed."""
    from app.email_service import EmailService
    from app.email.net_logs import build_net_log_email
    from app.routers import nets_core

    closing = {}

    async def _record(*args, email=None, unsubscribe_token=None, **kwargs):
        closing.setdefault("mail", []).append((email, repr(build_net_log_email(**kwargs))))

    monkeypatch.setattr(EmailService, "send_net_log", staticmethod(_record))

    async def run():
        closing["mail"] = []
        net = await _net(db, owner, started=2)
        await _station(db, net, owner.callsign, 2, 1, user=owner)
        station = await _station(db, net, "W1AW", 1)
        resp = await _close(client, net, owner)
        assert resp.status_code == 200
        # One clock for both runs: the closing time and the system message
        stored = await _fresh(db, Net, net.id)
        stored.closed_at = stored.started_at + timedelta(hours=2)
        exports = [
            (await client.get(f"/api/nets/{net.id}/export/{kind}", headers=auth_headers(owner))).content
            for kind in ("csv", "ics309")
        ]
        rows = (await db.execute(select(CheckIn).where(CheckIn.net_id == net.id)
                                 .execution_options(populate_existing=True))).scalars().all()
        assert stored.long_stays_asked_at is None and all(r.stay_confirmed_at is None for r in rows)
        assert next(r for r in rows if r.id == station.id).checked_out_at is None
        return closing["mail"], exports, net.id

    # Freeze the close, and leave out the "closed by" message the database
    # stamps, so nothing differs but the code path
    class Frozen(datetime):
        @classmethod
        def utcnow(cls):
            return NOW.replace(tzinfo=None)

    async def _no_message(*args, **kwargs):
        return None

    monkeypatch.setattr(net_closure, "datetime", Frozen)
    monkeypatch.setattr("app.main.post_system_message", _no_message)
    with_feature = await run()

    async def _nothing(*args, **kwargs):
        return []

    monkeypatch.setattr(nets_core, "ask_about_long_stays", _nothing)
    without = await run()

    def same(run_result):
        mail, exports, own_id = run_result
        return repr((mail, exports)).replace(f"/nets/{own_id}", "/nets/N")

    assert with_feature[0] and with_feature[1]
    assert same(with_feature) == same(without)
    assert questions == []


@pytest.mark.asyncio
async def test_ordinary_close_reads_no_chat_and_no_rows(client, db, owner, sent_logs, monkeypatch):
    """The ordinary net pays one small query (_could_have_long_stay)."""
    async def _never(*args, **kwargs):
        raise AssertionError("an ordinary close loaded the long-stay data")

    monkeypatch.setattr(long_stays, "load_rows", _never)
    monkeypatch.setattr(long_stays, "load_chats", _never)
    net = await _net(db, owner, started=2)
    await _station(db, net, owner.callsign, 2, user=owner)
    assert (await _close(client, net, owner)).status_code == 200
    assert sent_logs == [net.id]
