"""Equipment maintenance schedules and work history (TEAM-ASSETS-CUSTODY.md 5.13).

A task keeps its identity across edits. Each edition is a full snapshot. Work
and corrections point at that snapshot. Replaying qualifying records lets a
correction undo a pass without rewriting a due date or taking custody.
"""
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select

from app.models import (TeamAsset, TeamMaintenanceDeferral, TeamMaintenanceRecord, TeamMaintenanceTask,
                        TeamMaintenanceTrigger, TeamMaintenanceVersion, TeamMembership, TeamPolicySetting)
from app.teams import access as A
from app.teams.history import record_team_history
from app.teams.members import now
from app.teams.policy import REGISTER
from app.teams.training import add_months

BUILTINS = (("power", "Battery capacity check"), ("radio", "Radio functional check"),
            ("cable", "Connector and feed-line inspection"), ("antenna", "Antenna system sweep"),
            ("power", "Power supply check"), ("power", "Generator service"))
PRE_CHECKOUT = "before_checkout"
MEMBER_REFUSED = "Choose a member of this team."


def opened_by(event) -> set:
    """Triggers a custody event opens. A pre-checkout check opens when the
    item comes back into stock, so it is done before the next checkout.
    Read from where the item went from and to, not the route that recorded
    it (M3A-G (d), (e)): a transfer from a member to a shelf is a return, and
    a correction from out for repair to a place is back from repair."""
    back = event.to_kind in ("location", "member", "in_kit")
    if event.from_kind == "out_for_repair" and back:
        return {"after_repair", PRE_CHECKOUT}
    if event.from_kind == "member" and event.to_kind in ("location", "in_kit"):
        return {"after_return", PRE_CHECKOUT}
    if event.from_kind == "missing" and back:
        return {PRE_CHECKOUT}
    return set()


def local_day(instant, zone):
    # Stored naive instants are UTC. Convert the instant before taking the
    # date, including on either side of a daylight-saving clock change.
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(ZoneInfo(zone)).date()


async def team_zone(db, team_id):
    # The team's own time zone setting (policy.py "timezone").
    saved = await db.scalar(select(TeamPolicySetting.value).where(
        TeamPolicySetting.team_id == team_id, TeamPolicySetting.key == "timezone"))
    return json.loads(saved) if saved is not None else REGISTER["timezone"].default


async def team_day(db, team_id, instant=None):
    return local_day(instant or datetime.now(timezone.utc), await team_zone(db, team_id))


def next_due(due, done, count, unit, mode):
    """Advance one interval. Fixed work satisfies one calendar slot, even when late."""
    base = due if mode == "fixed" else done
    try:
        if unit in ("months", "years"):
            # As for training renewals, clamp to the last available day.
            # The clamped due date itself anchors the following fixed interval.
            return add_months(base, count * (12 if unit == "years" else 1))
        return base + timedelta(days=count * (7 if unit == "weeks" else 1))
    except (ValueError, OverflowError):
        raise HTTPException(422, "The next due date is outside the calendar.")


def due_status(today, due, reminder, target=None):
    if due is None:
        return "not_scheduled"
    if target and today <= target:
        return "deferred"
    days = ((target or due) - today).days
    if days < 0:
        return "overdue"
    return "due_soon" if days <= reminder else "ok"


@dataclass
class TaskState:
    task: TeamMaintenanceTask
    version: TeamMaintenanceVersion
    calendar: date | None
    trigger: TeamMaintenanceTrigger | None
    open_triggers: list
    before_checkout: bool
    last: TeamMaintenanceRecord | None
    passed: TeamMaintenanceRecord | None
    deferral: TeamMaintenanceDeferral | None
    due: date | None
    status: str

    @property
    def needs_attention(self):
        return self.version.impact != "advisory" and (self.status == "overdue" or self.failed)

    @property
    def failed(self):
        return self.last is not None and self.last.result == "fail"

    def summary(self):
        return dict(task_id=self.task.id, asset_id=self.task.asset_id, version=self.version.number,
                    name=self.version.name, impact=self.version.impact, status=self.status, due_on=self.due,
                    target_on=self.deferral.target_on if self.deferral else None,
                    last_result=self.last.result if self.last else None,
                    last_passed=self.passed.done_on if self.passed else None,
                    last_tried=self.last.done_on if self.last and self.last.result != "pass" else None)


def derive(task, versions, records, triggers, deferrals, today):
    """Use work date for newest result, and the satisfied slot for cadence.
    A correction replaces its predecessor wherever that attempt was used."""
    corrected = {r.corrects_id for r in records}
    # Two attempts on the same day keep their entry order. Correcting the
    # earlier attempt does not make it the most recent test.
    original = {}
    for r in records:
        original[r.id] = original[r.corrects_id] if r.corrects_id else r.id
    effective = sorted((r for r in records if r.id not in corrected), key=lambda r: (r.done_on, original[r.id]))
    passes = [r for r in effective if r.result == "pass"]
    # Correcting a pass may reopen a trigger while a later one is pending.
    # They form one job, satisfied together by the next qualifying attempt.
    last_closed = max((r.trigger_id for r in passes if r.trigger_id), default=0)
    pending = [t for t in triggers if t.id > last_closed]
    # Only after_return and after_repair have a due date.
    dated = [t for t in pending if t.kind != PRE_CHECKOUT]
    trigger = dated[0] if dated else None
    before_checkout = any(t.kind == PRE_CHECKOUT for t in pending)
    # A new first date starts a new calendar. Edits to instructions alone
    # preserve its progress. Each completion advances under its own edition.
    calendar = None
    previous = None
    for v in versions:
        if previous is None or v.first_due_on != previous.first_due_on:
            calendar = v.first_due_on
        for r in sorted((r for r in passes if r.version_id == v.id and r.calendar_due_on),
                        key=lambda r: (r.calendar_due_on, r.id)):
            if r.calendar_due_on == calendar:
                calendar = next_due(calendar, r.done_on, v.interval_count, v.interval_unit, v.mode) if v.interval_count else None
        previous = v
    due = min((d for d in (calendar, trigger.opened_on if trigger else None) if d), default=None)
    # A second return on the same date is a new job once the first was done.
    trigger_id = trigger.id if trigger and trigger.opened_on == due and calendar != due else None
    deferral = next((d for d in reversed(deferrals) if d.due_on == due and d.trigger_id == trigger_id), None)
    v = versions[-1]
    status = due_status(today, due, v.reminder_days, deferral.target_on if deferral else None)
    if before_checkout and status in ("ok", "not_scheduled"):
        # A dated due that is close or late says more; otherwise the open
        # pre-checkout check is what this task is waiting on.
        status = "before_checkout"
    return TaskState(task, v, calendar, trigger, pending, before_checkout, effective[-1] if effective else None,
                     passes[-1] if passes else None, deferral, due, status)


async def states(db, team_id, asset_ids=None, *, archived=False):
    """Batch-load the queue or a single item and its contents."""
    query = select(TeamMaintenanceTask).join(TeamAsset).where(TeamMaintenanceTask.team_id == team_id)
    if not archived:
        query = query.where(TeamMaintenanceTask.archived.is_(False), TeamAsset.archived_at.is_(None))
    if asset_ids is not None:
        query = query.where(TeamMaintenanceTask.asset_id.in_(asset_ids))
    tasks = (await db.scalars(query.order_by(TeamMaintenanceTask.id))).all()
    if not tasks:
        return {}
    ids = [t.id for t in tasks]

    async def grouped(model):
        groups = defaultdict(list)
        rows = await db.scalars(select(model).where(model.task_id.in_(ids)).order_by(model.id))
        for row in rows:
            groups[row.task_id].append(row)
        return groups

    versions = await grouped(TeamMaintenanceVersion)
    records = await grouped(TeamMaintenanceRecord)
    triggers = await grouped(TeamMaintenanceTrigger)
    deferrals = await grouped(TeamMaintenanceDeferral)
    today = await team_day(db, team_id)
    return {t.id: derive(t, versions[t.id], records[t.id], triggers[t.id], deferrals[t.id], today) for t in tasks}


async def check_service(db, team_id, asset_id):
    failed = [s.version.name for s in (await states(db, team_id, [asset_id])).values()
              if s.version.impact == "blocking" and s.failed]
    if failed:
        raise HTTPException(409, "Failed maintenance: " + ", ".join(failed))


async def custody_triggers(db, team_id, moved_ids, event):
    """Open each task's triggers for a custody event, in its transaction.
    One open job per task and kind: a second event while one is open adds nothing."""
    kinds = opened_by(event)
    if not kinds:
        return
    day = None
    for s in (await states(db, team_id, moved_ids)).values():
        for kind in kinds & set(s.version.triggers):
            if not any(t.kind == kind for t in s.open_triggers):
                day = day or await team_day(db, team_id, event.happened_at)
                db.add(TeamMaintenanceTrigger(task_id=s.task.id, event_id=event.id, kind=kind, opened_on=day))


async def open_pre_checkout(db, team_id, task_id, triggers, open_triggers=()):
    """A task added with, or given, the pre-checkout trigger is due before
    the item's next checkout from now on."""
    if PRE_CHECKOUT in triggers and not any(t.kind == PRE_CHECKOUT for t in open_triggers):
        db.add(TeamMaintenanceTrigger(task_id=task_id, event_id=None, kind=PRE_CHECKOUT,
                                      opened_on=await team_day(db, team_id)))


async def check_member(db, team_id, membership_id, *, active=False):
    if membership_id is None:
        return None
    from app.teams.constants import TEAMMATE_STAGES
    member = await db.get(TeamMembership, membership_id)
    if member is None or member.team_id != team_id or (active and member.stage not in TEAMMATE_STAGES):
        raise HTTPException(422, MEMBER_REFUSED)
    return member


async def check_named(db, team_id, access, membership_id, kept=None):
    """The performer of work or operator of a sweep is someone this writer may
    name. A member they may not name reads the same as an unknown id. kept:
    who the record being corrected already names, which its reader can see."""
    member = await check_member(db, team_id, membership_id)
    if member is not None and membership_id != kept \
            and not A.may_name_equipment_member(access, member.id, member.stage):
        raise HTTPException(422, MEMBER_REFUSED)


async def append_work(db, team_id, user, access, item, s, data, original=None):
    """Append authorized work and history in the caller's transaction."""
    task_id = original.task_id if original else data.task_id
    if original and data.task_id != task_id:
        raise HTTPException(422, "Keep the task on the record being corrected.")
    version = s.version if s else None
    if original and original.version_id:
        version = await db.get(TeamMaintenanceVersion, original.version_id)
    if data.version_id is not None and (version is None or data.version_id != version.id):
        if not data.past_record or original or s is None:
            raise HTTPException(409, "Check the task version before recording work.")
        version = await db.get(TeamMaintenanceVersion, data.version_id)
        if version is None or version.task_id != s.task.id:
            raise HTTPException(422, "Choose a version of this task.")
    await check_named(db, team_id, access, data.performer_id, original.performer_id if original else None)
    if data.done_on > await team_day(db, team_id):
        raise HTTPException(422, "Work cannot be dated in the future.")
    if original:
        if await db.scalar(select(TeamMaintenanceRecord.id).where(TeamMaintenanceRecord.corrects_id == original.id)):
            raise HTTPException(409, "Correct the newest correction to this record.")
        calendar, trigger_id, due = original.calendar_due_on, original.trigger_id, original.due_on
    else:
        due = s.due if s else None
        # A trigger before a later calendar date does not consume that slot.
        # An earlier calendar completion can also close an already open trigger.
        calendar = s.calendar if s and s.calendar == due else None
        # Pre-checkout jobs opened on or before the work date close with it too.
        trigger_id = max((t.id for t in s.open_triggers if t.opened_on <= data.done_on), default=None) if s else None
        if data.past_record and s and (data.due_on != due or version.id != s.version.id):
            # Imported history can name an earlier edition or a completed
            # slot. It changes the calendar only when it satisfies that slot.
            due = data.due_on
            calendar = due if version and version.first_due_on else None
            trigger_id = None
        elif s and due is not None and calendar is None and trigger_id is None:
            raise HTTPException(422, "The work date is before the handoff that opened this task.")
    if data.due_on != due:
        raise HTTPException(409, "The due date has changed. Check the task before recording work.")
    if calendar and data.result == "pass" and version.interval_count:
        next_due(calendar, data.done_on, version.interval_count, version.interval_unit, version.mode)
    record = TeamMaintenanceRecord(asset_id=item.id, version_id=version.id if version else None,
                                   corrects_id=original.id if original else None,
                                   calendar_due_on=calendar, trigger_id=trigger_id, recorded_by_id=user.id,
                                   recorded_at=now(), **data.model_dump(exclude={"version_id"}))
    db.add(record)
    if original:
        action = "asset.maintenance_work_corrected"
    else:
        action = "asset.maintenance_work_recorded"
    details = {"asset_id": item.id, "name": item.name}
    if s:
        details.update(task=s.version.name, task_id=s.task.id)
    record_team_history(db, team_id, action, user, details=details)
    await db.flush()
    return record
