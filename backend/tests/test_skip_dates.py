"""
Skip dates (GitHub #25): the rule math, what a skipped date does to the NCS
rotation, and the API.

The rotation cases use Ken's schedule shape (Mondays, a rotation) with the
two dates he asked for: Jan 18 and Feb 15, 2027, the 3rd Mondays of January
and February.
"""
import json
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from app.models import (
    AuditEvent,
    NCSRotationMember,
    NCSScheduleOverride,
    NetTemplate,
    ScheduleSkipDate,
)
from app.routers.ncs_schedule import calculate_schedule_dates, compute_anchored_ncs_schedule
from app.services.skip_dates import (
    SkipRule,
    SkipSet,
    rule_date_in_year,
    rule_dates_between,
    validate_rule,
)
from tests.conftest import auth_headers


# ========== RULE MATH ==========

def _rule(kind, **fields):
    return SkipRule(label="x", rule=kind, **fields)


def test_one_date():
    rule = _rule("date", on_date=date(2027, 1, 18))
    assert rule_date_in_year(rule, 2027) == date(2027, 1, 18)
    assert rule_date_in_year(rule, 2028) is None


def test_yearly_and_feb_29():
    assert rule_date_in_year(_rule("yearly", month=12, day=25), 2026) == date(2026, 12, 25)
    leap = _rule("yearly", month=2, day=29)
    assert rule_date_in_year(leap, 2028) == date(2028, 2, 29)
    assert rule_date_in_year(leap, 2027) is None


@pytest.mark.parametrize("month, weekday, nth, year, expected", [
    (1, 0, 3, 2027, date(2027, 1, 18)),   # MLK Day
    (2, 0, 3, 2027, date(2027, 2, 15)),   # Presidents' Day
    (5, 0, -1, 2027, date(2027, 5, 31)),  # Memorial Day, last Monday
    (11, 3, 4, 2026, date(2026, 11, 26)), # US Thanksgiving, 4th Thursday
    (9, 0, 1, 2026, date(2026, 9, 7)),    # Labour Day
    (3, 0, 5, 2026, date(2026, 3, 30)),   # a 5th Monday that exists
    (2, 0, 5, 2027, None),                # Feb 2027 has four Mondays
])
def test_nth_weekday(month, weekday, nth, year, expected):
    assert rule_date_in_year(_rule("nth_weekday", month=month, weekday=weekday, nth=nth), year) == expected


@pytest.mark.parametrize("year, expected", [
    (2026, date(2026, 5, 18)),
    (2027, date(2027, 5, 24)),  # May 24 is itself a Monday
    (2028, date(2028, 5, 22)),
])
def test_weekday_on_or_before_victoria_day(year, expected):
    rule = _rule("weekday_before", month=5, day=24, weekday=0)
    assert rule_date_in_year(rule, year) == expected


def test_dates_between_spans_years():
    rule = _rule("yearly", month=1, day=1)
    assert rule_dates_between(rule, date(2026, 12, 3), date(2027, 12, 3)) == [date(2027, 1, 1)]
    assert rule_dates_between(rule, date(2026, 1, 1), date(2028, 1, 1)) == [
        date(2026, 1, 1), date(2027, 1, 1), date(2028, 1, 1),
    ]


@pytest.mark.parametrize("kind, fields, message", [
    ("weekly", {}, "Choose how the date repeats."),
    ("date", {}, "Choose a date."),
    ("yearly", {"day": 1}, "Choose a month."),
    ("yearly", {"month": 13, "day": 1}, "Choose a month."),
    ("yearly", {"month": 4, "day": 31}, "That month doesn't have that day."),
    ("weekday_before", {"month": 2, "day": 29, "weekday": 0}, "That month doesn't have that day."),
    ("nth_weekday", {"month": 1, "weekday": 7, "nth": 1}, "Choose a day of the week."),
    ("nth_weekday", {"month": 1, "weekday": 0, "nth": 0}, "Choose which week of the month."),
    ("nth_weekday", {"month": 1, "weekday": 0, "nth": 6}, "Choose which week of the month."),
])
def test_validate_rule_rejects(kind, fields, message):
    args = {"on_date": None, "month": None, "day": None, "weekday": None, "nth": None, **fields}
    with pytest.raises(ValueError, match=message):
        validate_rule(kind, **args)


def test_validate_rule_accepts_feb_29_yearly():
    validate_rule("yearly", None, 2, 29, None, None)


# ========== ROTATION ==========

_MLK = SkipRule(label="MLK Day", rule="nth_weekday", month=1, weekday=0, nth=3)
_PRES = SkipRule(label="Presidents' Day", rule="nth_weekday", month=2, weekday=0, nth=3)


def _monday_template(**extra) -> NetTemplate:
    """Mondays 19:00 UTC, anchored on Monday 2026-11-30, three operators."""
    template = NetTemplate(
        id=1,
        name="Monday Net",
        schedule_type="weekly",
        schedule_config=json.dumps({"time": "19:00", "day_of_week": 1, "timezone": "UTC"}),
        created_at=datetime(2026, 11, 30, tzinfo=timezone.utc),
        rotation_skip_mode=extra.pop("rotation_skip_mode", "sit_out"),
        rotation_skip_mode_since=extra.pop("rotation_skip_mode_since", None),
        **extra,
    )
    return template


def _members():
    return [
        NCSRotationMember(template_id=1, callsign=cs, position=i, is_active=True)
        for i, cs in enumerate(["W1AAA", "W1BBB", "W1CCC"], start=1)
    ]


def _assignments(template, skips=None, overrides=()):
    dates = calculate_schedule_dates(template, datetime(2026, 12, 7), months_ahead=3)
    dates = [d for d in dates if d < datetime(2027, 3, 1)]
    schedule = compute_anchored_ncs_schedule(template, dates, _members(), list(overrides), skips)
    return {
        e.date.date(): (e.skip_label if e.is_skipped else ("cancelled" if e.is_cancelled else e.user_callsign))
        for e in schedule
    }


def test_no_skips_is_unchanged_by_an_empty_skip_set():
    template = _monday_template()
    assert _assignments(template) == _assignments(template, SkipSet())


def test_sit_out_operator_on_duty_misses_the_date():
    template = _monday_template()
    plain = _assignments(template)
    skipped = _assignments(template, SkipSet(rules=[_MLK, _PRES]))
    assert skipped[date(2027, 1, 18)] == "MLK Day"
    assert skipped[date(2027, 2, 15)] == "Presidents' Day"
    # Every other date keeps its operator.
    for day, who in plain.items():
        if day not in (date(2027, 1, 18), date(2027, 2, 15)):
            assert skipped[day] == who


def test_wait_moves_everyone_after_to_the_next_date():
    template = _monday_template(rotation_skip_mode="wait",
                                rotation_skip_mode_since=datetime(2026, 12, 3))
    plain = _assignments(_monday_template())
    waited = _assignments(template, SkipSet(rules=[_MLK]))
    assert waited[date(2027, 1, 18)] == "MLK Day"
    # The operator due on Jan 18 takes Jan 25, and so on down the line.
    assert waited[date(2027, 1, 25)] == plain[date(2027, 1, 18)]
    assert waited[date(2027, 2, 1)] == plain[date(2027, 1, 25)]
    # Dates before the skip don't move.
    for day in plain:
        if day < date(2027, 1, 18):
            assert waited[day] == plain[day]


def test_switching_to_wait_never_moves_a_date_by_itself():
    """Skips before the switch already happened as sit-out; recounting them
    would move every later operator the moment the manager switched."""
    past_cancel = NCSScheduleOverride(
        id=9, template_id=1, scheduled_date=datetime(2026, 12, 7, 19, 0), reason="Snow",
    )
    rules = SkipSet(rules=[SkipRule(label="Old", rule="date", on_date=date(2026, 12, 14))])
    before = _assignments(_monday_template(), rules, [past_cancel])
    after = _assignments(
        _monday_template(rotation_skip_mode="wait", rotation_skip_mode_since=datetime(2026, 12, 20)),
        rules, [past_cancel],
    )
    assert before == after


def test_wait_also_holds_for_a_rotation_cancel():
    cancel = NCSScheduleOverride(
        id=9, template_id=1, scheduled_date=datetime(2027, 1, 4, 19, 0), reason="Holiday",
    )
    plain = _assignments(_monday_template())
    waited = _assignments(
        _monday_template(rotation_skip_mode="wait", rotation_skip_mode_since=datetime(2026, 12, 3)),
        SkipSet(), [cancel],
    )
    assert waited[date(2027, 1, 4)] == "cancelled"
    assert waited[date(2027, 1, 11)] == plain[date(2027, 1, 4)]


def test_cancelled_net_shows_as_skipped_with_its_reason():
    skips = SkipSet(cancelled_net_slots=[(datetime(2027, 1, 4, 19, 0), "Ice storm")])
    assert _assignments(_monday_template(), skips)[date(2027, 1, 4)] == "Ice storm"


def test_fifth_week_slot_is_unchanged_by_wait():
    """A fifth Monday with a 5th-week operator pauses the rotation either way."""
    template = _monday_template(
        rotation_skip_mode="wait", rotation_skip_mode_since=datetime(2026, 12, 3),
        fifth_week_callsign="W1FIF",
    )
    # 2027-03-29 is the 5th Monday of March; ask for it directly.
    dates = calculate_schedule_dates(template, datetime(2027, 3, 1), months_ahead=1)
    schedule = compute_anchored_ncs_schedule(template, dates, _members(), [], SkipSet())
    fifth = next(e for e in schedule if e.date.date() == date(2027, 3, 29))
    assert fifth.is_fifth_week and fifth.user_callsign == "W1FIF"


# ========== API ==========

async def _weekly_template(db, owner_id, **extra) -> NetTemplate:
    template = NetTemplate(
        name=extra.pop("name", "Monday Net"),
        owner_id=owner_id,
        schedule_type=extra.pop("schedule_type", "weekly"),
        schedule_config=json.dumps({"time": "19:00", "day_of_week": 1, "timezone": "America/New_York"}),
        is_active=True,
        **extra,
    )
    db.add(template)
    await db.commit()
    await db.refresh(template)
    return template


_MLK_BODY = {"label": "MLK Day", "rule": "nth_weekday", "month": 1, "weekday": 0, "nth": 3}


@pytest.mark.asyncio
async def test_add_list_edit_delete(client, db, owner):
    template = await _weekly_template(db, owner.id)
    url = f"/api/templates/{template.id}/skip-dates"

    res = await client.post(url, json={**_MLK_BODY, "day": 9}, headers=auth_headers(owner))
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["can_edit"] is True
    [rule] = body["skip_dates"]
    assert rule["day"] is None  # a field the rule doesn't use is dropped
    [landed] = rule["next_dates"]  # once in the next 12 months
    assert date.fromisoformat(landed).month == 1 and date.fromisoformat(landed).weekday() == 0
    assert rule["skipped_net_dates"] == [landed]  # and the net meets on Mondays

    # Anyone may read it, signed in or not.
    guest = await client.get(url)
    assert guest.status_code == 200
    assert guest.json()["can_edit"] is False
    assert guest.json()["skip_dates"][0]["label"] == "MLK Day"

    res = await client.put(f"{url}/{rule['id']}", json={**_MLK_BODY, "label": "Martin Luther King Jr. Day"},
                           headers=auth_headers(owner))
    assert res.status_code == 200, res.text
    assert res.json()["skip_dates"][0]["label"] == "Martin Luther King Jr. Day"

    res = await client.delete(f"{url}/{rule['id']}", headers=auth_headers(owner))
    assert res.status_code == 200
    assert res.json()["skip_dates"] == []

    actions = (await db.execute(
        select(AuditEvent.action).where(AuditEvent.template_id == template.id).order_by(AuditEvent.id)
    )).scalars().all()
    assert actions == ["schedule.skip_date_added", "schedule.skip_date_changed", "schedule.skip_date_removed"]


@pytest.mark.asyncio
async def test_only_people_who_can_edit_the_schedule(client, db, owner, other):
    template = await _weekly_template(db, owner.id)
    res = await client.post(f"/api/templates/{template.id}/skip-dates", json=_MLK_BODY, headers=auth_headers(other))
    assert res.status_code == 403
    res = await client.post(f"/api/templates/{template.id}/skip-dates", json=_MLK_BODY)
    assert res.status_code in (401, 403)


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [
    {**_MLK_BODY, "label": "   "},
    {**_MLK_BODY, "nth": 7},
    {"label": "x", "rule": "yearly", "month": 2, "day": 30},
    {"label": "x" * 101, "rule": "date", "on_date": "2027-01-18"},
])
async def test_bad_rules_are_refused(client, db, owner, body):
    template = await _weekly_template(db, owner.id)
    res = await client.post(f"/api/templates/{template.id}/skip-dates", json=body, headers=auth_headers(owner))
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_not_for_schedules_that_do_not_repeat(client, db, owner):
    template = await _weekly_template(db, owner.id, schedule_type="ad_hoc")
    res = await client.post(f"/api/templates/{template.id}/skip-dates", json=_MLK_BODY, headers=auth_headers(owner))
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_duplicates_and_the_limit(client, db, owner, monkeypatch):
    template = await _weekly_template(db, owner.id)
    url = f"/api/templates/{template.id}/skip-dates"
    assert (await client.post(url, json=_MLK_BODY, headers=auth_headers(owner))).status_code == 201
    assert (await client.post(url, json=_MLK_BODY, headers=auth_headers(owner))).status_code == 400

    import app.routers.templates_skip_dates as module
    monkeypatch.setattr(module, "MAX_SKIP_DATES_PER_SCHEDULE", 1)
    res = await client.post(url, json={**_MLK_BODY, "label": "Other", "month": 2}, headers=auth_headers(owner))
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_copy_from_another_schedule(client, db, owner, other):
    source = await _weekly_template(db, owner.id, name="Source")
    target = await _weekly_template(db, owner.id, name="Target")
    for body in (_MLK_BODY, {**_MLK_BODY, "label": "Presidents' Day", "month": 2}):
        await client.post(f"/api/templates/{source.id}/skip-dates", json=body, headers=auth_headers(owner))
    await client.post(f"/api/templates/{target.id}/skip-dates", json=_MLK_BODY, headers=auth_headers(owner))

    res = await client.post(f"/api/templates/{target.id}/skip-dates/copy",
                            json={"from_template_id": source.id}, headers=auth_headers(owner))
    assert res.status_code == 200, res.text
    assert sorted(r["label"] for r in res.json()["skip_dates"]) == ["MLK Day", "Presidents' Day"]

    # Copying from a schedule you can't edit is refused.
    theirs = await _weekly_template(db, other.id, name="Theirs")
    res = await client.post(f"/api/templates/{target.id}/skip-dates/copy",
                            json={"from_template_id": theirs.id}, headers=auth_headers(owner))
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_rotation_skip_mode_is_logged_and_dated(client, db, owner):
    template = await _weekly_template(db, owner.id)
    res = await client.put(f"/api/templates/{template.id}", json={"rotation_skip_mode": "wait"},
                           headers=auth_headers(owner))
    assert res.status_code == 200, res.text
    assert res.json()["rotation_skip_mode"] == "wait"
    await db.refresh(template)
    assert template.rotation_skip_mode_since is not None

    res = await client.put(f"/api/templates/{template.id}", json={"rotation_skip_mode": "sit_out"},
                           headers=auth_headers(owner))
    await db.refresh(template)
    assert template.rotation_skip_mode == "sit_out"
    assert template.rotation_skip_mode_since is None

    actions = (await db.execute(
        select(AuditEvent.action).where(AuditEvent.template_id == template.id)
    )).scalars().all()
    assert actions.count("schedule.rotation_skip_mode_changed") == 2

    res = await client.put(f"/api/templates/{template.id}", json={"rotation_skip_mode": "later"},
                           headers=auth_headers(owner))
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_deleting_the_schedule_deletes_its_skip_dates(client, db, owner):
    template = await _weekly_template(db, owner.id)
    await client.post(f"/api/templates/{template.id}/skip-dates", json=_MLK_BODY, headers=auth_headers(owner))
    res = await client.delete(f"/api/templates/{template.id}", headers=auth_headers(owner))
    assert res.status_code == 204
    db.expire_all()
    left = (await db.execute(select(ScheduleSkipDate))).scalars().all()
    assert left == []


@pytest.mark.asyncio
async def test_calendar_strikes_through_a_skipped_date(db, owner):
    from app.services.schedule_occurrences import get_occurrences

    template = await _weekly_template(db, owner.id)
    db.add(ScheduleSkipDate(template_id=template.id, **_MLK_BODY))
    await db.commit()

    occurrences = await get_occurrences(
        db, datetime(2027, 1, 1), datetime(2027, 2, 1), now=datetime(2026, 12, 3),
    )
    mine = {o.start.date(): o for o in occurrences if o.template_id == template.id}
    # 7 PM Eastern on Monday Jan 18 is 00:00 UTC on the 19th.
    assert mine[date(2027, 1, 19)].is_cancelled is True
    assert mine[date(2027, 1, 19)].cancel_reason == "MLK Day"
    assert mine[date(2027, 1, 19)].is_skipped is True
    assert [o for o in mine.values() if o.is_cancelled] == [mine[date(2027, 1, 19)]]
