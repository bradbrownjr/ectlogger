"""
Skip dates on a recurring schedule (GitHub #25): list, add, edit, remove, and
copy from another schedule. The rule math lives in services/skip_dates.py.

Reading is public like the schedule and its calendar. Changing needs the
same permission as editing the schedule (check_template_permission). Every
change goes in the activity log, and the pending net's duty NCS is resynced,
since on a schedule whose rotation waits a new skip date moves later dates.
"""
from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import field_changes, record_schedule_event
from app.database import get_db
from app.dependencies import get_current_user, get_current_user_optional
from app.models import NetTemplate, ScheduleSkipDate, User
from app.permissions import check_template_permission
from app.routers.ncs_rotation import resync_pending_duty_ncs
from app.routers.ncs_schedule import calculate_schedule_dates, template_utc_to_local
from app.schemas import (
    ScheduleSkipDateIn,
    ScheduleSkipDateResponse,
    ScheduleSkipDatesCopyRequest,
    ScheduleSkipDatesResponse,
)
from app.services.skip_dates import (
    MAX_SKIP_DATES_PER_SCHEDULE,
    rule_dates_between,
    same_rule,
)

router = APIRouter()

RULE_FIELDS = ("label", "rule", "on_date", "month", "day", "weekday", "nth")
RECURRING_TYPES = ("daily", "weekly", "monthly")
NOT_RECURRING = "Skip dates are for schedules that repeat."
TOO_MANY = f"A schedule can have up to {MAX_SKIP_DATES_PER_SCHEDULE} skip dates."


async def _template_or_404(db: AsyncSession, template_id: int) -> NetTemplate:
    template = (await db.execute(
        select(NetTemplate).where(NetTemplate.id == template_id)
    )).scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    return template


async def _editable_template(db: AsyncSession, template_id: int, user: User) -> NetTemplate:
    template = await _template_or_404(db, template_id)
    if not await check_template_permission(db, template, user):
        raise HTTPException(status_code=403, detail="Not authorized to update this template")
    return template


async def _rules(db: AsyncSession, template_id: int) -> List[ScheduleSkipDate]:
    return list((await db.execute(
        select(ScheduleSkipDate).where(ScheduleSkipDate.template_id == template_id).order_by(ScheduleSkipDate.id)
    )).scalars().all())


def _local_today(template: NetTemplate) -> date:
    return template_utc_to_local(template, datetime.utcnow()).date()


def _response(rule: ScheduleSkipDate, today: date, net_dates: set) -> ScheduleSkipDateResponse:
    next_dates = rule_dates_between(rule, today, today + timedelta(days=365))
    return ScheduleSkipDateResponse(
        id=rule.id, template_id=rule.template_id, label=rule.label, rule=rule.rule,
        on_date=rule.on_date, month=rule.month, day=rule.day, weekday=rule.weekday, nth=rule.nth,
        next_dates=next_dates,
        skipped_net_dates=[d for d in next_dates if d in net_dates],
    )


async def _list_response(db: AsyncSession, template: NetTemplate, can_edit: bool) -> ScheduleSkipDatesResponse:
    today = _local_today(template)
    start = datetime(today.year, today.month, today.day)
    net_dates = {d.date() for d in calculate_schedule_dates(template, start, months_ahead=12)}
    rules = [_response(rule, today, net_dates) for rule in await _rules(db, template.id)]
    # Soonest first; dates that have passed (or land nowhere this year) last.
    rules.sort(key=lambda r: (r.next_dates[0] if r.next_dates else date.max, r.label.lower()))
    return ScheduleSkipDatesResponse(
        template_id=template.id,
        rotation_skip_mode=template.rotation_skip_mode or "sit_out",
        can_edit=can_edit,
        skip_dates=rules,
    )


def _event_details(rule) -> dict:
    return {key: getattr(rule, key) for key in RULE_FIELDS if getattr(rule, key) is not None}


@router.get("/{template_id}/skip-dates", response_model=ScheduleSkipDatesResponse)
async def list_skip_dates(
    template_id: int,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    """A schedule's skip dates, each with the dates it lands on in the next
    12 months and which of those the schedule meets. Public, like the
    calendar that shows them."""
    template = await _template_or_404(db, template_id)
    can_edit = bool(current_user) and await check_template_permission(db, template, current_user)
    return await _list_response(db, template, can_edit)


@router.post("/{template_id}/skip-dates", response_model=ScheduleSkipDatesResponse,
             status_code=status.HTTP_201_CREATED)
async def add_skip_date(
    template_id: int,
    data: ScheduleSkipDateIn,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add one skip date. Returns the schedule's whole list."""
    template = await _editable_template(db, template_id, current_user)
    if template.schedule_type not in RECURRING_TYPES:
        raise HTTPException(status_code=400, detail=NOT_RECURRING)
    existing = await _rules(db, template_id)
    if len(existing) >= MAX_SKIP_DATES_PER_SCHEDULE:
        raise HTTPException(status_code=400, detail=TOO_MANY)
    rule = ScheduleSkipDate(template_id=template_id, created_by_id=current_user.id, **data.model_dump())
    if any(same_rule(rule, kept) for kept in existing):
        raise HTTPException(status_code=400, detail="This schedule already has that skip date.")
    db.add(rule)
    record_schedule_event(db, "schedule.skip_date_added", current_user, template, details=_event_details(rule))
    await db.commit()
    await resync_pending_duty_ncs(db, template_id, background_tasks)
    return await _list_response(db, template, True)


@router.post("/{template_id}/skip-dates/copy", response_model=ScheduleSkipDatesResponse)
async def copy_skip_dates(
    template_id: int,
    data: ScheduleSkipDatesCopyRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Copy another schedule's skip dates onto this one, leaving out any it
    already has. The person needs to be able to edit both schedules."""
    template = await _editable_template(db, template_id, current_user)
    if template.schedule_type not in RECURRING_TYPES:
        raise HTTPException(status_code=400, detail=NOT_RECURRING)
    if data.from_template_id == template_id:
        raise HTTPException(status_code=400, detail="Choose a different schedule to copy from.")
    source = await _editable_template(db, data.from_template_id, current_user)

    kept = await _rules(db, template_id)
    copied = []
    for rule in await _rules(db, source.id):
        if any(same_rule(rule, mine) for mine in kept):
            continue
        if len(kept) >= MAX_SKIP_DATES_PER_SCHEDULE:
            raise HTTPException(status_code=400, detail=TOO_MANY)
        new_rule = ScheduleSkipDate(
            template_id=template_id, created_by_id=current_user.id,
            **{key: getattr(rule, key) for key in RULE_FIELDS},
        )
        db.add(new_rule)
        kept.append(new_rule)
        copied.append(rule.label)
    if copied:
        record_schedule_event(db, "schedule.skip_dates_copied", current_user, template,
                              details={"from": source.name, "from_id": source.id, "copied": copied})
        await db.commit()
        await resync_pending_duty_ncs(db, template_id, background_tasks)
    return await _list_response(db, template, True)


@router.put("/{template_id}/skip-dates/{skip_id}", response_model=ScheduleSkipDatesResponse)
async def update_skip_date(
    template_id: int,
    skip_id: int,
    data: ScheduleSkipDateIn,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Replace one skip date's label and rule."""
    template = await _editable_template(db, template_id, current_user)
    rules = await _rules(db, template_id)
    rule = next((r for r in rules if r.id == skip_id), None)
    if rule is None:
        raise HTTPException(status_code=404, detail="Skip date not found")
    values = data.model_dump()
    changes = field_changes(rule, values, RULE_FIELDS)
    if changes:
        for key, value in values.items():
            setattr(rule, key, value)
        if any(same_rule(rule, other) for other in rules if other.id != skip_id):
            raise HTTPException(status_code=400, detail="This schedule already has that skip date.")
        record_schedule_event(db, "schedule.skip_date_changed", current_user, template,
                              details={"label": rule.label, "changes": changes})
        await db.commit()
        await resync_pending_duty_ncs(db, template_id, background_tasks)
    return await _list_response(db, template, True)


@router.delete("/{template_id}/skip-dates/{skip_id}", response_model=ScheduleSkipDatesResponse)
async def delete_skip_date(
    template_id: int,
    skip_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove one skip date. Returns the schedule's whole list."""
    template = await _editable_template(db, template_id, current_user)
    rule = (await db.execute(
        select(ScheduleSkipDate).where(ScheduleSkipDate.id == skip_id, ScheduleSkipDate.template_id == template_id)
    )).scalar_one_or_none()
    if rule is None:
        raise HTTPException(status_code=404, detail="Skip date not found")
    record_schedule_event(db, "schedule.skip_date_removed", current_user, template, details=_event_details(rule))
    await db.delete(rule)
    await db.commit()
    await resync_pending_duty_ncs(db, template_id, background_tasks)
    return await _list_response(db, template, True)
