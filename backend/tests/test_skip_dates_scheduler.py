"""
The background scheduler never acts on its own for a skipped occurrence.

An occurrence is skipped when a schedule's skip rule lands on its local date,
when the NCS rotation has a "cancel" for that date (an NCSScheduleOverride with
no replacement), or when a CANCELLED net sits in its slot. One check decides
it (services/skip_dates.py::is_skipped_occurrence) and every loop asks it.

Until 2026-12-03 the loops only knew about a CANCELLED Net row. A rotation
cancel from Staff > Schedule stopped the NCS duty reminder and nothing else:
the day before, the scheduler still created the net, and the 1-hour reminder
still went to staff and subscribers. The three rotation-cancel tests here
failed on main before the fix.
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

import app.ncs_reminder_service as svc_module
from app.models import (
    NCSReminderLog,
    NCSRotationMember,
    NCSScheduleOverride,
    Net,
    NetStatus,
    NetTemplate,
    NetTemplateSubscription,
    ScheduleSkipDate,
    TemplateStaff,
)
from app.ncs_reminder_service import NCSReminderService
from tests.conftest import auth_headers

# 2026-03-08 14:00 UTC is a Sunday (2nd of the month, not a 5th week).
_SCHEDULED = datetime(2026, 3, 8, 14, 0)


class _patched:
    """Point the service's own session factory at the test session and pin
    its clock, so the real loop methods can run against fixtures."""

    def __init__(self, db, now: datetime):
        self._db = db
        self._now = now

    async def __aenter__(self):
        db = self._db
        now = self._now

        class _FakeSessionLocal:
            def __call__(self):
                return self

            async def __aenter__(self_inner):
                return db

            async def __aexit__(self_inner, *exc):
                return False

        class _FixedDatetime(datetime):
            @classmethod
            def utcnow(cls):
                return now

        self._orig_session = svc_module.AsyncSessionLocal
        self._orig_dt = svc_module.datetime
        svc_module.AsyncSessionLocal = _FakeSessionLocal()
        svc_module.datetime = _FixedDatetime
        return self

    async def __aexit__(self, *exc):
        svc_module.AsyncSessionLocal = self._orig_session
        svc_module.datetime = self._orig_dt
        return False


async def _template(db, owner_id: int) -> NetTemplate:
    template = NetTemplate(
        name="Skip Test Net",
        owner_id=owner_id,
        schedule_type="weekly",
        schedule_config='{"time": "14:00", "day_of_week": 0, "timezone": "UTC"}',
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        is_active=True,
    )
    db.add(template)
    await db.flush()
    db.add(NCSRotationMember(template_id=template.id, user_id=owner_id, position=1, is_active=True))
    await db.commit()
    return template


async def _cancel_rotation_date(db, template: NetTemplate, owner_id: int) -> None:
    db.add(NCSScheduleOverride(
        template_id=template.id,
        scheduled_date=_SCHEDULED,
        original_user_id=owner_id,
        replacement_user_id=None,
        reason="Holiday",
    ))
    await db.commit()


async def _nets(db, template_id):
    return (await db.execute(select(Net).where(Net.template_id == template_id))).scalars().all()


# ========== ROTATION CANCEL (failed on main) ==========

@pytest.mark.asyncio
async def test_rotation_cancel_stops_auto_create(db, owner):
    template = await _template(db, owner.id)
    await _cancel_rotation_date(db, template, owner.id)

    async with _patched(db, datetime(2026, 3, 7, 14, 0)):
        await NCSReminderService()._check_and_auto_create_nets()

    assert await _nets(db, template.id) == [], "a net was auto-created for a cancelled date"


@pytest.mark.asyncio
async def test_rotation_cancel_stops_subscriber_reminder(db, owner, other):
    template = await _template(db, owner.id)
    other.email_notifications = True
    other.notify_net_reminder = True
    db.add(NetTemplateSubscription(template_id=template.id, user_id=other.id))
    await db.commit()
    await _cancel_rotation_date(db, template, owner.id)

    async with _patched(db, datetime(2026, 3, 8, 13, 0)):
        await NCSReminderService()._check_and_send_subscriber_reminders()

    logs = (await db.execute(select(NCSReminderLog))).scalars().all()
    assert logs == [], "a subscriber was reminded about a cancelled date"


@pytest.mark.asyncio
async def test_rotation_cancel_stops_staff_reminder_and_its_auto_create(db, owner, other):
    template = await _template(db, owner.id)
    other.email_notifications = True
    db.add(TemplateStaff(template_id=template.id, user_id=other.id, is_active=True))
    await db.commit()
    await _cancel_rotation_date(db, template, owner.id)

    async with _patched(db, datetime(2026, 3, 8, 13, 0)):
        await NCSReminderService()._check_and_send_staff_reminders()

    logs = (await db.execute(select(NCSReminderLog))).scalars().all()
    assert logs == [], "staff were reminded about a cancelled date"
    assert await _nets(db, template.id) == [], "the staff reminder created a net for a cancelled date"


# ========== CONTROL ==========

@pytest.mark.asyncio
async def test_unskipped_date_still_auto_creates(db, owner):
    """The same setup with no cancel creates the net."""
    template = await _template(db, owner.id)

    async with _patched(db, datetime(2026, 3, 7, 14, 0)):
        await NCSReminderService()._check_and_auto_create_nets()

    assert len(await _nets(db, template.id)) == 1


# ========== SKIP RULES ==========

async def _skip_rule(db, template: NetTemplate) -> None:
    db.add(ScheduleSkipDate(template_id=template.id, label="Spring break", rule="date", on_date=_SCHEDULED.date()))
    await db.commit()


@pytest.mark.asyncio
async def test_skip_rule_stops_auto_create(db, owner):
    template = await _template(db, owner.id)
    await _skip_rule(db, template)

    async with _patched(db, datetime(2026, 3, 7, 14, 0)):
        await NCSReminderService()._check_and_auto_create_nets()

    assert await _nets(db, template.id) == []


@pytest.mark.asyncio
async def test_skip_rule_stops_ncs_reminder(db, owner):
    template = await _template(db, owner.id)
    owner.email_notifications = True
    await db.commit()

    # Control first: without the rule the NCS gets the 1-hour reminder.
    async with _patched(db, datetime(2026, 3, 8, 13, 0)):
        await NCSReminderService()._check_and_send_ncs_reminders()
    assert len((await db.execute(select(NCSReminderLog))).scalars().all()) == 1

    other_template = await _template(db, owner.id)
    await _skip_rule(db, other_template)
    async with _patched(db, datetime(2026, 3, 8, 13, 0)):
        await NCSReminderService()._check_and_send_ncs_reminders()
    logs = (await db.execute(
        select(NCSReminderLog).where(NCSReminderLog.template_id == other_template.id)
    )).scalars().all()
    assert logs == []


@pytest.mark.asyncio
async def test_skip_rule_stops_auto_lobby_and_list_reminder(db, owner):
    """A net already sitting in a skipped slot (made before the date was
    skipped, or by hand) gets no lobby opened and no list email on its own."""
    from app.services.distribution_list import send_due_list_reminders

    # lobby_open_due reads the real clock, so this net starts 10 minutes from now.
    start = datetime.utcnow().replace(second=0, microsecond=0) + timedelta(minutes=10)

    async def _net_for(template):
        net = Net(
            name=template.name, owner_id=owner.id, template_id=template.id,
            status=NetStatus.SCHEDULED, scheduled_start_time=start,
            auto_lobby_minutes=30, distribution_list="list@example.com",
        )
        db.add(net)
        await db.commit()
        return net

    skipped_template = await _template(db, owner.id)
    skipped = await _net_for(skipped_template)
    db.add(ScheduleSkipDate(template_id=skipped_template.id, label="Spring break", rule="date",
                            on_date=start.date()))
    open_template = await _template(db, owner.id)
    control = await _net_for(open_template)
    await db.commit()

    assert await send_due_list_reminders(db, now=start - timedelta(hours=1)) == 1  # the control net only
    await db.refresh(skipped)
    assert skipped.list_reminder_sent_at is None

    async with _patched(db, datetime.utcnow()):
        await NCSReminderService()._check_and_auto_open_lobbies()
    await db.refresh(skipped)
    await db.refresh(control)
    assert skipped.status == NetStatus.SCHEDULED
    assert control.status == NetStatus.LOBBY


@pytest.mark.asyncio
async def test_create_net_still_works_on_a_skipped_date(client, db, owner):
    """Create Net is a person asking for the net: a skip date never blocks it."""
    template = await _template(db, owner.id)
    await _skip_rule(db, template)
    res = await client.post(
        f"/api/templates/{template.id}/create-net",
        json={"scheduled_start_time": _SCHEDULED.replace(tzinfo=timezone.utc).isoformat()},
        headers=auth_headers(owner),
    )
    assert res.status_code in (200, 201), res.text
    assert len(await _nets(db, template.id)) == 1
