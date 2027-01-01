"""
A new NCS rotation order that begins on a picked date, and one-for-one trades
(W1BKW, 2027-01-01).

Dates are relative to today, because the routes refuse a start in the past.
"""
import json
from datetime import date, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models import (
    NCSPreviousRotationMember, NCSRotationMember, NCSScheduleOverride, Net, NetCallsignRole, NetStatus, NetTemplate,
)
from app.routers.ncs_schedule import template_local_to_utc
from tests.conftest import auth_headers

OLD = ["K1AAA", "K1BBB", "K1CCC"]


class Schedule:
    def __init__(self, client, template, headers):
        self.client, self.id, self.headers = client, template.id, headers
        self.base = f"/api/templates/{template.id}/ncs-rotation"

    async def call(self, method, path, expect=None, **body):
        res = await getattr(self.client, method)(f"{self.base}{path}", headers=self.headers,
                                                 **({"json": body} if body else {}))
        assert res.status_code == expect if expect else res.status_code < 300, res.text
        return res.json() if res.content else None

    async def entries(self):
        return (await self.call("get", "/schedule"))["schedule"]

    async def order(self, n=8):
        return [e["user_callsign"] for e in (await self.entries())[:n]]

    async def member_ids(self):
        return {m["user_callsign"]: m["id"] for m in await self.call("get", "/members")}

    async def reorder(self, *callsigns):
        ids = await self.member_ids()
        await self.call("put", "/members/reorder", member_ids=[ids[c] for c in callsigns])

    async def start(self, day, expect=None):
        return await self.call("put", "/start-date", expect, start_date=day)


@pytest_asyncio.fixture()
async def schedule(client, db, owner):
    """A weekly net whose rotation has run for ten weeks: three operators, next
    up is K1BBB. It meets three days from now, so today is never a net day."""
    net_day = date.today() + timedelta(days=3)
    template = NetTemplate(
        name="Weekly", owner_id=owner.id, schedule_type="weekly", is_active=True,
        schedule_config=json.dumps({"time": "19:30", "day_of_week": (net_day.weekday() + 1) % 7,
                                    "timezone": "America/New_York"}),
        rotation_anchor_date=datetime.combine(net_day - timedelta(weeks=10), datetime.min.time()),
    )
    db.add(template)
    await db.commit()
    await db.refresh(template)
    db.add_all([NCSRotationMember(template_id=template.id, callsign=c, position=i, is_active=True)
                for i, c in enumerate(OLD, start=1)])
    await db.commit()
    s = Schedule(client, template, auth_headers(owner))
    s.db, s.template = db, template
    assert await s.order(4) == ["K1BBB", "K1CCC", "K1AAA", "K1BBB"]
    return s


async def test_earlier_dates_keep_the_old_order(schedule):
    days = [e["date"][:10] for e in await schedule.entries()]
    await schedule.start(days[3])
    # Changes after picking the date: one leaves, one joins, the order turns round.
    await schedule.call("delete", f"/members/{(await schedule.member_ids())['K1BBB']}")
    await schedule.call("post", "/members", callsign="K1NEW")
    await schedule.reorder("K1NEW", "K1CCC", "K1AAA")
    assert await schedule.order() == ["K1BBB", "K1CCC", "K1AAA", "K1NEW", "K1CCC", "K1AAA", "K1NEW", "K1CCC"]
    assert (await schedule.call("get", "/schedule"))["rotation_start_date"] == days[3]


async def test_picking_the_date_after_the_changes_works_too(schedule):
    days = [e["date"][:10] for e in await schedule.entries()]
    await schedule.reorder("K1CCC", "K1BBB", "K1AAA")
    await schedule.reorder("K1CCC", "K1AAA", "K1BBB")
    assert await schedule.order(3) == ["K1CCC", "K1AAA", "K1BBB"]  # no date: the next net, as before
    await schedule.start(days[2])
    assert await schedule.order(5) == ["K1BBB", "K1CCC", "K1CCC", "K1AAA", "K1BBB"]


async def test_going_back_without_changes_restores_every_date(schedule):
    before = await schedule.order()
    days = [e["date"][:10] for e in await schedule.entries()]
    await schedule.start(days[2])
    await schedule.start(days[4])
    await schedule.start(None)
    assert await schedule.order() == before


async def test_going_back_after_a_change_starts_at_the_next_net(schedule):
    days = [e["date"][:10] for e in await schedule.entries()]
    await schedule.start(days[2])
    await schedule.reorder("K1CCC", "K1BBB", "K1AAA")
    await schedule.start(None)
    assert await schedule.order(3) == ["K1CCC", "K1BBB", "K1AAA"]


async def test_removing_an_operator_keeps_their_swaps_before_the_start(schedule):
    entries = await schedule.entries()
    await schedule.start(entries[3]["date"][:10])
    for i in (1, 5):
        await schedule.call("post", "/overrides", scheduled_date=entries[i]["date"], replacement_callsign="K1BBB")
    await schedule.call("delete", f"/members/{(await schedule.member_ids())['K1BBB']}")
    after = await schedule.entries()
    assert (after[1]["user_callsign"], after[1]["is_override"]) == ("K1BBB", True)
    assert after[5]["is_override"] is False


async def test_clearing_the_rotation_clears_the_start(schedule):
    await schedule.start((await schedule.entries())[3]["date"][:10])
    await schedule.call("delete", "/members")
    res = await schedule.call("get", "/schedule")
    assert res["schedule"] == [] and res["rotation_start_date"] is None


async def test_a_start_that_has_passed_is_done_with(schedule):
    """Next edit: back to normal, and the order that ran is the one saved."""
    t = schedule.template
    t.rotation_start_date = date.today() - timedelta(days=11)
    t.rotation_anchor_date = template_local_to_utc(
        t, datetime.combine(t.rotation_start_date, datetime.min.time()))
    await schedule.db.commit()
    assert (await schedule.call("get", "/schedule"))["rotation_start_date"] is None
    await schedule.reorder("K1CCC", "K1BBB", "K1AAA")
    await schedule.db.refresh(t)
    assert t.rotation_start_date is None
    saved = (await schedule.db.execute(
        select(NCSPreviousRotationMember.callsign).order_by(NCSPreviousRotationMember.position))).scalars().all()
    assert saved == OLD
    assert await schedule.order(3) == ["K1CCC", "K1BBB", "K1AAA"]


async def test_a_net_already_created_before_the_start_keeps_its_operator(schedule):
    entries = await schedule.entries()
    start_time = template_local_to_utc(schedule.template, datetime.fromisoformat(entries[0]["date"]))
    net = Net(name="Weekly", owner_id=schedule.template.owner_id, template_id=schedule.id,
              status=NetStatus.SCHEDULED, scheduled_start_time=start_time)
    schedule.db.add(net)
    await schedule.db.commit()
    await schedule.start(entries[2]["date"][:10])
    await schedule.reorder("K1CCC", "K1AAA", "K1BBB")
    roles = (await schedule.db.execute(select(NetCallsignRole.callsign).where(
        NetCallsignRole.net_id == net.id))).scalars().all()
    assert roles == ["K1BBB"]


async def test_start_date_limits_and_permission(schedule, other):
    await schedule.start(str(date.today() - timedelta(days=2)), expect=400)
    await schedule.start(str(date.today() + timedelta(days=800)), expect=400)
    schedule.headers = auth_headers(other)
    await schedule.start(str(date.today() + timedelta(days=10)), expect=403)


# ========== TRADES ==========

async def test_trade_swaps_two_turns_and_undoes_both(schedule):
    before = await schedule.entries()
    # K1BBB's date goes to K1AAA, whose next turn is two nets later.
    made = await schedule.call("post", "/overrides", scheduled_date=before[0]["date"],
                               replacement_callsign="K1AAA", trade_date=before[2]["date"])
    assert await schedule.order(5) == ["K1AAA", "K1CCC", "K1BBB", "K1BBB", "K1CCC"]
    after = await schedule.entries()
    assert after[0]["trade_date"] == before[2]["date"] and after[2]["trade_date"] == before[0]["date"]
    assert made["trade_date"] == before[2]["date"]
    # Undo from the other half.
    await schedule.call("delete", f"/overrides/{after[2]['override_id']}")
    assert await schedule.order(5) == [e["user_callsign"] for e in before[:5]]


async def test_trade_is_refused_when_that_turn_is_not_theirs(schedule):
    e = await schedule.entries()
    body = dict(scheduled_date=e[0]["date"], replacement_callsign="K1AAA")
    await schedule.call("post", "/overrides", 409, **body, trade_date=e[1]["date"])
    await schedule.call("post", "/overrides", 409, **body, trade_date=e[0]["date"])
    await schedule.call("post", "/overrides", 400, **body, trade_date=e[2]["date"], shifts_rotation=True)
    assert (await schedule.db.execute(select(NCSScheduleOverride))).scalars().all() == []


async def test_replacing_half_a_trade_leaves_the_other_as_a_swap(schedule):
    e = await schedule.entries()
    await schedule.call("post", "/overrides", scheduled_date=e[0]["date"], replacement_callsign="K1AAA",
                        trade_date=e[2]["date"])
    await schedule.call("post", "/overrides", scheduled_date=e[0]["date"], replacement_callsign="K1CCC")
    after = await schedule.entries()
    assert after[0]["trade_date"] is None and after[2]["trade_date"] is None
    assert after[2]["user_callsign"] == "K1BBB"
