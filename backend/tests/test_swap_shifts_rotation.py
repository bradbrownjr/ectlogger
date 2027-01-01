"""
Swaps that move the rest of the NCS rotation down one date
(NCSScheduleOverride.shifts_rotation), and swaps that don't.

Uses the UFB net's shape: Sundays, six operators, NB1T kept on for Jan 10.
"""
import json
from datetime import date, datetime

import pytest
from sqlalchemy import select

from app.models import NCSRotationMember, NCSScheduleOverride, NetTemplate
from app.routers.ncs_schedule import calculate_schedule_dates, compute_anchored_ncs_schedule
from app.services.skip_dates import SkipRule, SkipSet
from tests.conftest import auth_headers

ORDER = ["NB1T", "N1STN", "AC1FB", "N1VKQ", "WA1TOM", "KD1ANE"]
CONFIG = json.dumps({"time": "19:30", "day_of_week": 0, "timezone": "America/New_York"})


def _schedule(swaps=(), skips=None, **extra):
    template = NetTemplate(
        id=1, name="UFB", schedule_type="weekly", schedule_config=CONFIG,
        rotation_anchor_date=datetime(2027, 1, 1, 0, 1), **extra,
    )
    members = [NCSRotationMember(id=i, template_id=1, callsign=c, position=i, is_active=True)
               for i, c in enumerate(ORDER, start=1)]
    dates = calculate_schedule_dates(template, datetime(2027, 1, 1), months_ahead=3)
    entries = compute_anchored_ncs_schedule(template, dates, members, list(swaps), skips or SkipSet())
    return {e.date.date(): e.user_callsign for e in entries}


def _swap(day, callsign, shifts):
    return NCSScheduleOverride(id=day.toordinal(), template_id=1, replacement_callsign=callsign,
                               scheduled_date=datetime(day.year, day.month, day.day, 19, 30),
                               shifts_rotation=shifts)


def test_a_plain_swap_changes_only_its_own_date():
    plain = _schedule()
    swapped = _schedule([_swap(date(2027, 1, 10), "NB1T", False)])
    assert {d for d in plain if plain[d] != swapped[d]} == {date(2027, 1, 10)}


def test_a_shifting_swap_moves_everyone_after_down_one():
    plain = _schedule()
    swapped = _schedule([_swap(date(2027, 1, 10), "NB1T", True)])
    days = sorted(plain)
    assert [swapped[d] for d in days[:7]] == ["NB1T", "NB1T", "N1STN", "AC1FB", "N1VKQ", "WA1TOM", "KD1ANE"]
    for before, after in zip(days[1:], days[2:]):
        assert swapped[after] == plain[before]


def test_two_shifting_swaps_add_up():
    swapped = _schedule([_swap(date(2027, 1, 3), "K1AA", True), _swap(date(2027, 1, 17), "K1BB", True)])
    assert [swapped[d] for d in sorted(swapped)[:5]] == ["K1AA", "NB1T", "K1BB", "N1STN", "AC1FB"]


def test_a_shifting_swap_on_a_fifth_week_does_not_hold_twice():
    plain = _schedule(fifth_week_callsign="W1FIF")
    swapped = _schedule([_swap(date(2027, 1, 31), "K1AA", True)], fifth_week_callsign="W1FIF")
    assert plain[date(2027, 1, 31)] == "W1FIF"
    assert {d for d in plain if plain[d] != swapped[d]} == {date(2027, 1, 31)}


def test_skipping_the_date_later_moves_nobody_else():
    skips = SkipSet(rules=[SkipRule(label="Off", rule="date", on_date=date(2027, 1, 10))])
    swap = _swap(date(2027, 1, 10), "NB1T", True)
    held, skipped = _schedule([swap]), _schedule([swap], skips)
    assert {d for d in held if held[d] != skipped[d]} == {date(2027, 1, 10)}


@pytest.mark.asyncio
async def test_api_shift_default_undo_and_cancel(client, db, owner):
    template = NetTemplate(name="UFB", owner_id=owner.id, schedule_type="weekly", schedule_config=CONFIG,
                           is_active=True)
    db.add(template)
    await db.commit()
    await db.refresh(template)
    db.add_all([NCSRotationMember(template_id=template.id, callsign=c, position=i, is_active=True)
                for i, c in enumerate(ORDER, start=1)])
    await db.commit()
    base, headers = f"/api/templates/{template.id}/ncs-rotation", auth_headers(owner)

    async def on_duty():
        client_res = await client.get(f"{base}/schedule", headers=headers)
        return client_res.json()["schedule"]

    before = await on_duty()
    body = {"scheduled_date": before[1]["date"], "replacement_callsign": "K1AA"}

    # Left out, it is this date only.
    res = await client.post(f"{base}/overrides", json=body, headers=headers)
    assert res.status_code == 201, res.text
    assert res.json()["shifts_rotation"] is False
    assert (await on_duty())[2]["user_callsign"] == before[2]["user_callsign"]

    res = await client.post(f"{base}/overrides", json={**body, "shifts_rotation": True}, headers=headers)
    assert res.json()["shifts_rotation"] is True
    after = await on_duty()
    assert after[1]["user_callsign"] == "K1AA" and after[1]["shifts_rotation"] is True
    assert after[2]["user_callsign"] == before[1]["user_callsign"]

    res = await client.delete(f"{base}/overrides/{res.json()['id']}", headers=headers)
    assert res.status_code == 204
    assert [e["user_callsign"] for e in await on_duty()] == [e["user_callsign"] for e in before]

    # A cancel never shifts: what it does is the schedule's skip setting.
    res = await client.post(f"{base}/overrides", json={"scheduled_date": before[1]["date"], "shifts_rotation": True},
                            headers=headers)
    assert res.status_code == 201, res.text
    db.expire_all()
    [row] = (await db.execute(select(NCSScheduleOverride))).scalars().all()
    assert row.shifts_rotation is False
