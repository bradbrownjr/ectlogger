"""Team asset maintenance plans, work history, due queue and private evidence."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select

from app import schemas as S
from app.models import (TeamLibraryItem, TeamMaintenanceDeferral, TeamMaintenanceDocument, TeamMaintenancePlan,
                        TeamMaintenanceRecord, TeamMaintenanceTask, TeamMaintenanceTemplate, TeamMaintenanceVersion)
from app.routers.teams_assets import _about, _people, _team_asset, person_label
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A, assets as R, custody as C, library as L, maintenance as M
from app.teams.history import record_team_history
from app.teams.members import check_version, now

router = APIRouter()
ITEM = "/{team_id}/assets/{asset_id}/maintenance"
TEAM = "/{team_id}/maintenance"


def fields(row, names):
    return {name: getattr(row, name) for name in names}


async def item_for(db, team_id, asset_id, user, *, write=False, rule=A.may_see_equipment):
    team, access = await _team_for(db, team_id, user, rule, write=write)
    assets = await R.team_assets(db, team_id)
    item = await _team_asset(assets, asset_id)
    if write and item.archived_at:
        raise HTTPException(409, "Restore this item before changing its maintenance.")
    return team, access, assets, item


def log(db, team_id, user, action, item=None, task=None, template=None):
    """Write one asset.maintenance_* history row naming the item, task or
    template, never findings, measurements or notes. Callers assign the
    full action name, so tests/test_team_history_labels.py can read it."""
    details = _about(item) if item else {}
    if task:
        details.update(task=task.name, task_id=task.task_id)
    if template:
        details.update(template=template.name)
    record_team_history(db, team_id, action, user, details=details)


async def plan_for(db, asset_id):
    return await db.scalar(select(TeamMaintenancePlan).where(TeamMaintenancePlan.asset_id == asset_id))


async def task_for(db, team_id, asset_id, task_id, *, archived=False):
    state = (await M.states(db, team_id, [asset_id], archived=archived)).get(task_id)
    if state is None:
        raise HTTPException(404, "Maintenance task not found.")
    return state


def allow(value):
    if not value:
        raise HTTPException(403, "You do not have permission for this maintenance action.")


@router.get(ITEM + "/readiness")
async def readiness(team_id: int, asset_id: int, db: Db, user: Viewer):
    """Names of tasks needing attention, and of checks due before the next
    checkout, on the item and on each live component (the checkout dialog
    shows the second list; it never blocks)."""
    team, access, assets, item = await item_for(db, team_id, asset_id, user)
    components = C.subtree(assets, item)
    states = await M.states(db, team_id, [item.id, *(a.id for a in components)])
    needs, before = {}, {}
    for s in states.values():
        if s.needs_attention:
            needs.setdefault(s.task.asset_id, []).append(s.version.name)
        if s.before_checkout:
            before.setdefault(s.task.asset_id, []).append(s.version.name)
    await _support_read(db, access, user, team, "equipment readiness", A.may_see_equipment)
    return dict(tasks=needs.get(item.id, []), before_checkout=before.get(item.id, []),
                components=[dict(asset_id=a.id, name=a.name, tasks=needs.get(a.id, []), before_checkout=before.get(a.id, []))
                            for a in components if a.id in needs or a.id in before])


async def assignment_names(db, team_id, rows):
    """Name only the assignments visible in this response, in one roster lookup."""
    people = await _people(db, team_id, (row[key] for row in rows for key in ("responsible_id", "backup_id")))
    for row in rows:
        row["responsible_name"] = person_label(people.get(row["responsible_id"]))
        row["backup_name"] = person_label(people.get(row["backup_id"]))


@router.get(ITEM)
async def plan(team_id: int, asset_id: int, db: Db, user: Viewer):
    """Plan, current tasks, last attempts and return-to-service warnings."""
    team, access, assets, item = await item_for(db, team_id, asset_id, user)
    states = (await M.states(db, team_id, [asset_id])).values()
    holder = C.holder_of(assets, item)
    def can_read(a):
        return A.may_read_maintenance_plan(a, (s.version for s in states), holder)
    allow(can_read(access))
    waiver = await plan_for(db, asset_id)
    tasks = []
    for s in states:
        if A.may_read_maintenance_task(access, s.version, holder):
            tasks.append({**fields(s.version, S.MaintenanceTaskInput.model_fields), **s.summary(), "version_id": s.version.id,
                          "may_record": A.may_record_maintenance(access, s.version),
                          "deferral_reason": s.deferral.reason if s.deferral else None})
    await assignment_names(db, team_id, tasks)
    await _support_read(db, access, user, team, "maintenance plan", A.may_read_maintenance_staff
                        if A.may_read_maintenance_staff(access) else can_read)
    return dict(state="tasks" if states else "no_scheduled_maintenance" if waiver else "not_reviewed",
                reason=waiver.reason if waiver else None, review_on=waiver.review_on if waiver else None, tasks=tasks)


@router.put(ITEM)
async def set_plan(team_id: int, asset_id: int, data: S.MaintenancePlanInput, db: Db, user: Viewer):
    """Record the exemption and its review date, or return an empty plan to unreviewed."""
    team, _, _, item = await item_for(db, team_id, asset_id, user, write=True, rule=A.may_edit_equipment)
    if await M.states(db, team.id, [asset_id]):
        raise HTTPException(409, "Archive the item's tasks first.")
    waiver = await plan_for(db, asset_id)
    if data.state == "not_reviewed":
        if waiver:
            await db.delete(waiver)
    else:
        waiver = waiver or TeamMaintenancePlan(asset_id=asset_id)
        waiver.reason, waiver.review_on = data.reason, data.review_on
        db.add(waiver)
    action = "asset.maintenance_plan_changed"
    log(db, team_id, user, action, item)
    await db.commit()
    return {"state": data.state}


async def save_version(db, team_id, user, item, data, task=None, open_triggers=()):
    for mid in (data.responsible_id, data.backup_id):
        await M.check_member(db, team_id, mid, active=True)
    if data.library_item_id is not None:
        ref = await db.get(TeamLibraryItem, data.library_item_id)
        if ref is None or ref.team_id != team_id or ref.status != "adopted" or ref.visibility == "staff":
            raise HTTPException(422, "Choose a team library document members can read.")
    if task is None:
        task = TeamMaintenanceTask(team_id=team_id, asset_id=item.id, version=1, archived=False)
        db.add(task)
        await db.flush()
        waiver = await plan_for(db, item.id)
        if waiver:
            await db.delete(waiver)
    else:
        task.version += 1
    version = TeamMaintenanceVersion(task_id=task.id, number=task.version, recorded_by_id=user.id,
                                     recorded_at=now(), **data.model_dump())
    db.add(version)
    await M.open_pre_checkout(db, team_id, task.id, data.triggers, open_triggers)
    action = "asset.maintenance_task_saved"
    log(db, team_id, user, action, item, version)
    await db.commit()
    return dict(task_id=task.id, version=task.version)


@router.post(ITEM + "/tasks", status_code=201)
async def create_task(team_id: int, asset_id: int, data: S.MaintenanceTaskInput, db: Db, user: Viewer):
    """Start a task with its first immutable version."""
    _, _, _, item = await item_for(db, team_id, asset_id, user, write=True, rule=A.may_edit_equipment)
    return await save_version(db, team_id, user, item, data)


@router.put(ITEM + "/tasks/{task_id}")
async def edit_task(team_id: int, asset_id: int, task_id: int, version: int, data: S.MaintenanceTaskInput, db: Db, user: Viewer):
    """Save a new edition if the editor's version is current."""
    _, _, _, item = await item_for(db, team_id, asset_id, user, write=True, rule=A.may_edit_equipment)
    s = await task_for(db, team_id, asset_id, task_id)
    check_version(s.task, version)
    return await save_version(db, team_id, user, item, data, s.task, s.open_triggers)


@router.get(ITEM + "/tasks/{task_id}/versions")
async def versions(team_id: int, asset_id: int, task_id: int, db: Db, user: Viewer):
    """Read the instructions retained with earlier work."""
    team, access, assets, item = await item_for(db, team_id, asset_id, user)
    s = await task_for(db, team_id, asset_id, task_id, archived=True)
    rule = lambda a: A.may_read_maintenance_task(a, s.version, C.holder_of(assets, item))
    allow(rule(access))
    rows = (await db.scalars(select(TeamMaintenanceVersion).where(TeamMaintenanceVersion.task_id == task_id)
                             .order_by(TeamMaintenanceVersion.number.desc()))).all()
    await _support_read(db, access, user, team, "maintenance task versions", rule)
    return [dict(**fields(v, S.MaintenanceTaskInput.model_fields), id=v.id, version=v.number) for v in rows]


@router.post(ITEM + "/tasks/{task_id}/archive")
async def archive_task(team_id: int, asset_id: int, task_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Remove a task from the queue and keep its records and editions."""
    _, _, _, item = await item_for(db, team_id, asset_id, user, write=True, rule=A.may_edit_equipment)
    s = await task_for(db, team_id, asset_id, task_id)
    check_version(s.task, data.version)
    s.task.archived = True
    action = "asset.maintenance_task_archived"
    log(db, team_id, user, action, item, s.version)
    await db.commit()
    return {"archived": True}


@router.post(ITEM + "/tasks/{task_id}/deferrals")
async def defer(team_id: int, asset_id: int, task_id: int, data: S.MaintenanceDeferralInput, db: Db, user: Viewer):
    """Keep the original due date and append a revised target and reason."""
    _, _, _, item = await item_for(db, team_id, asset_id, user, write=True, rule=A.may_edit_equipment)
    s = await task_for(db, team_id, asset_id, task_id)
    if data.due_on != s.due or data.target_on <= data.due_on:
        raise HTTPException(409, "Choose a target after the task's current due date.")
    trigger_id = s.trigger.id if s.trigger and s.trigger.opened_on == s.due and s.due != s.calendar else None
    db.add(TeamMaintenanceDeferral(task_id=task_id, trigger_id=trigger_id, recorded_by_id=user.id,
                                   recorded_at=now(), **data.model_dump()))
    action = "asset.maintenance_deferred"
    log(db, team_id, user, action, item, s.version)
    await db.commit()
    return data


def template_data(row):
    return dict(**fields(row, S.MaintenanceTemplateInput.model_fields), id=row.id, version=row.version)


def builtin_templates():
    return [dict(**S.MaintenanceTemplateInput(category=category, name=name).model_dump(), id=-i, version=1)
            for i, (category, name) in enumerate(M.BUILTINS, 1)]


async def template_for(db, team_id, template_id):
    row = await db.get(TeamMaintenanceTemplate, template_id)
    if row is None or row.team_id != team_id or row.archived:
        raise HTTPException(404, "Template not found.")
    return row


@router.get(TEAM + "/templates")
async def templates(team_id: int, db: Db, user: Viewer):
    """Team templates and starting names with no prescribed interval."""
    team, access = await _team_for(db, team_id, user, A.may_read_maintenance_staff)
    rows = await db.scalars(select(TeamMaintenanceTemplate).where(TeamMaintenanceTemplate.team_id == team_id,
                            TeamMaintenanceTemplate.archived.is_(False)).order_by(TeamMaintenanceTemplate.name))
    await _support_read(db, access, user, team, "maintenance templates", A.may_read_maintenance_staff)
    return builtin_templates() + [template_data(r) for r in rows]


@router.post(TEAM + "/templates", status_code=201)
async def add_template(team_id: int, data: S.MaintenanceTemplateInput, db: Db, user: Viewer):
    """Save a team-owned category template."""
    await _team_for(db, team_id, user, A.may_edit_equipment, write=True)
    row = TeamMaintenanceTemplate(team_id=team_id, archived=False, version=1, **data.model_dump())
    db.add(row)
    action = "asset.maintenance_template_added"
    log(db, team_id, user, action, template=row)
    await db.commit()
    return template_data(row)


@router.put(TEAM + "/templates/{template_id}")
async def edit_template(team_id: int, template_id: int, version: int, data: S.MaintenanceTemplateInput, db: Db, user: Viewer):
    """Change the template for future copies."""
    await _team_for(db, team_id, user, A.may_edit_equipment, write=True)
    row = await template_for(db, team_id, template_id)
    check_version(row, version)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    row.version += 1
    action = "asset.maintenance_template_changed"
    log(db, team_id, user, action, template=row)
    await db.commit()
    return template_data(row)


@router.post(TEAM + "/templates/{template_id}/archive")
async def archive_template(team_id: int, template_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Archive a team template."""
    await _team_for(db, team_id, user, A.may_edit_equipment, write=True)
    row = await template_for(db, team_id, template_id)
    check_version(row, data.version)
    row.archived = True
    action = "asset.maintenance_template_archived"
    log(db, team_id, user, action, template=row)
    await db.commit()
    return {"archived": True}


@router.post(ITEM + "/apply-template", status_code=201)
async def apply_template(team_id: int, asset_id: int, data: S.MaintenanceApply, db: Db, user: Viewer):
    """Copy instructions and schedule onto one item."""
    _, _, _, item = await item_for(db, team_id, asset_id, user, write=True, rule=A.may_edit_equipment)
    choices = {t["id"]: t for t in builtin_templates()}
    t = choices.get(data.template_id) or template_data(await template_for(db, team_id, data.template_id))
    if t["category"] != item.category:
        raise HTTPException(422, "Choose a template for this equipment category.")
    if t["interval_count"] and not data.first_due_on:
        raise HTTPException(422, "Give the first due date.")
    task = S.MaintenanceTaskInput(**{k: t[k] for k in S.MaintenanceDefinition.model_fields}, first_due_on=data.first_due_on)
    return await save_version(db, team_id, user, item, task)


async def record_for(db, asset_id, record_id):
    record = await db.get(TeamMaintenanceRecord, record_id)
    if record is None or record.asset_id != asset_id:
        raise HTTPException(404, "Work record not found.")
    return record


async def record_access(db, team_id, asset_id, task_id, access, *, write, archived=True):
    state = await task_for(db, team_id, asset_id, task_id, archived=archived) if task_id is not None else None
    version = state.version if state else None
    rule = A.may_record_maintenance if write else A.may_read_maintenance_record
    allow(rule(access, version))
    return state


async def save_work(db, team_id, user, access, item, data, original=None):
    task_id = original.task_id if original else data.task_id
    s = await record_access(db, team_id, item.id, task_id, access, write=True, archived=original is not None)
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
    await M.check_member(db, team_id, data.performer_id)
    if data.done_on > await M.team_day(db, team_id):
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
        M.next_due(calendar, data.done_on, version.interval_count, version.interval_unit, version.mode)
    record = TeamMaintenanceRecord(asset_id=item.id, version_id=version.id if version else None,
                                   corrects_id=original.id if original else None,
                                   calendar_due_on=calendar, trigger_id=trigger_id, recorded_by_id=user.id,
                                   recorded_at=now(), **data.model_dump(exclude={"version_id"}))
    db.add(record)
    if original:
        action = "asset.maintenance_work_corrected"
    else:
        action = "asset.maintenance_work_recorded"
    log(db, team_id, user, action, item, s.version if s else None)
    await db.commit()
    return {"record_id": record.id, "version_id": record.version_id}


@router.post(ITEM + "/records", status_code=201)
async def record_work(team_id: int, asset_id: int, data: S.MaintenanceWork, db: Db, user: Viewer):
    """Append a scheduled attempt or unscheduled repair, with its performer and recorder."""
    _, access, _, item = await item_for(db, team_id, asset_id, user, write=True)
    return await save_work(db, team_id, user, access, item, data)


@router.post(ITEM + "/records/{record_id}/corrections", status_code=201)
async def correct_work(team_id: int, asset_id: int, record_id: int, data: S.MaintenanceWork, db: Db, user: Viewer):
    """Append a replacement attempt under the original task edition."""
    _, access, _, item = await item_for(db, team_id, asset_id, user, write=True)
    original = await record_for(db, asset_id, record_id)
    return await save_work(db, team_id, user, access, item, data, original)


@router.get(ITEM + "/records")
async def work_history(team_id: int, asset_id: int, db: Db, user: Viewer):
    """Dated work and its evidence, including superseded rows, scoped to the reader's tasks."""
    team, access, _, item = await item_for(db, team_id, asset_id, user)
    states = await M.states(db, team_id, [asset_id], archived=True)
    visible = [i for i, s in states.items() if A.may_read_maintenance_record(access, s.version)]
    staff = A.may_read_maintenance_staff(access)
    allow(A.may_read_maintenance_history(access, (state.version for state in states.values())))
    query = select(TeamMaintenanceRecord, TeamMaintenanceVersion.name).outerjoin(
        TeamMaintenanceVersion, TeamMaintenanceVersion.id == TeamMaintenanceRecord.version_id).where(TeamMaintenanceRecord.asset_id == asset_id)
    if not staff:
        query = query.where(TeamMaintenanceRecord.task_id.in_(visible))
    rows = (await db.execute(query.order_by(TeamMaintenanceRecord.done_on.desc(), TeamMaintenanceRecord.id.desc()))).all()
    docs = {}
    for doc in await db.scalars(select(TeamMaintenanceDocument).where(
            TeamMaintenanceDocument.record_id.in_([record.id for record, _ in rows])).order_by(TeamMaintenanceDocument.id)):
        docs.setdefault(doc.record_id, []).append(fields(doc, ("id", "file_name", "content_type", "size")))
    await _support_read(db, access, user, team, "maintenance work history", A.may_read_maintenance_staff)
    people = await _people(db, team_id, (record.performer_id for record, _ in rows))
    corrected = {record.corrects_id for record, _ in rows}
    result = []
    for record, task_name in rows:
        state = states.get(record.task_id)
        may_correct = (item.archived_at is None and record.id not in corrected
                       and A.may_record_maintenance(access, state.version if state else None))
        result.append(dict(**fields(record, S.MaintenanceWork.model_fields), task_name=task_name,
                           performer_label=person_label(people.get(record.performer_id)) or record.performer_name,
                           **fields(record, ("id", "corrects_id", "recorded_by_id", "recorded_at")),
                           documents=docs.get(record.id, []), may_correct=may_correct))
    return result


@router.post(ITEM + "/records/{record_id}/documents", status_code=201)
async def attach(team_id: int, asset_id: int, record_id: int, db: Db, user: Viewer, file: Annotated[UploadFile, File()]):
    """Add private PDF, JPG or PNG evidence to one work record."""
    _, access, _, item = await item_for(db, team_id, asset_id, user, write=True)
    record = await record_for(db, asset_id, record_id)
    s = await record_access(db, team_id, asset_id, record.task_id, access, write=True)
    name = L.clean_file_name(file.filename)
    content = await L.read_upload(file)
    ext, mime = L.check_upload(name, content, L.CERTIFICATE_TYPES, L.CERTIFICATE_REFUSED)
    pending = L.PendingFile(team_id, ext, content, L.MAINTENANCE_DOCUMENT_DIR)
    try:
        doc = TeamMaintenanceDocument(record_id=record.id, stored_name=pending.stored_name, file_name=name,
                                      content_type=mime, size=pending.size, sha256=pending.sha256,
                                      recorded_by_id=user.id, recorded_at=now())
        db.add(doc)
        action = "asset.maintenance_document_added"
        log(db, team_id, user, action, item, s.version if s else None)
        await db.flush()
        pending.keep()
        await db.commit()
    except BaseException:
        pending.discard()
        pending.final.unlink(missing_ok=True)
        raise
    return {"id": doc.id}


@router.get(ITEM + "/records/{record_id}/documents/{document_id}")
async def download(team_id: int, asset_id: int, record_id: int, document_id: int, db: Db, user: Viewer):
    """Download one authorized evidence file as a private, uncached attachment."""
    team, access, _, _ = await item_for(db, team_id, asset_id, user)
    record = await record_for(db, asset_id, record_id)
    s = await record_access(db, team_id, asset_id, record.task_id, access, write=False)
    doc = await db.get(TeamMaintenanceDocument, document_id)
    if doc is None or doc.record_id != record.id:
        raise HTTPException(404, "Document not found.")
    path = L.file_path(team_id, doc.stored_name, L.MAINTENANCE_DOCUMENT_DIR)
    if not path.is_file():
        raise HTTPException(404, "Document not found.")
    await _support_read(db, access, user, team, "maintenance document",
                        lambda a: A.may_read_maintenance_record(a, s.version if s else None))
    return FileResponse(path, media_type=doc.content_type, headers={
        "Content-Disposition": L.content_disposition(doc.file_name), "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"})


@router.get(TEAM + "/queue")
@router.get(TEAM + "/work-list")
async def queue(team_id: int, db: Db, user: Viewer, asset_id: int | None = None, kit_id: int | None = None,
                location_id: int | None = None, holder_id: int | None = None, responsible_id: int | None = None,
                name: str = "", due_from: date | None = None, due_to: date | None = None, last_result: str | None = None):
    """Staff work list with effective holder and location, instructions and acceptance criteria."""
    team, access = await _team_for(db, team_id, user, A.may_read_maintenance_staff)
    assets = await R.team_assets(db, team_id)
    events = await C.current_events(db, team_id)
    rows = []
    for s in (await M.states(db, team_id)).values():
        item = assets[s.task.asset_id]
        outer = R.outermost(assets, item)
        place = C.assignment_of(outer, events)
        due = s.deferral.target_on if s.deferral else s.due
        if ((asset_id is not None and item.id != asset_id)
                or (kit_id is not None and kit_id not in [item.id, *(k.id for k in C.ancestors(assets, item))])
                or (location_id is not None and place.location_id != location_id)
                or (holder_id is not None and outer.held_by_membership_id != holder_id)
                or (responsible_id is not None and responsible_id != s.version.responsible_id)
                or name.casefold() not in s.version.name.casefold()
                or (due_from and (due is None or due < due_from)) or (due_to and (due is None or due > due_to))
                or (last_result and (s.last is None or s.last.result != last_result))):
            continue
        rows.append(dict(**s.summary(), asset_name=item.name, procedure=s.version.procedure,
                         acceptance=s.version.acceptance, responsible_id=s.version.responsible_id,
                         backup_id=s.version.backup_id, location_id=place.location_id, holder_id=outer.held_by_membership_id))
    await assignment_names(db, team_id, rows)
    await _support_read(db, access, user, team, "maintenance work list", A.may_read_maintenance_staff)
    return sorted(rows, key=lambda r: (r["target_on"] or r["due_on"] or date.max, r["asset_name"], r["name"]))
