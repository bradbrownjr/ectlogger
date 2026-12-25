"""Training: the team's course list, its own courses, and members' training
records (app/teams/training.py; TEAM-MANAGEMENT-NOTES.md 5.9 and 5.16).

The list and the team's own courses are read through
access.may_see_training_list and changed through access.may_manage_training
under the team's write lock. A member's records are read through
access.may_see_training_records (the staff note through
may_see_training_notes) and changed through may_manage_training_records
(staff) or may_add_own_training / may_change_training_record (the member on
their own record while a record is still reported).

Every change takes a version and answers 409 when someone else changed it
first: the team's training choice (start_version) for a starting point, the
row's own version for a list row or a team course, and the member record's
version for a record, as issued items do. Something of another team or
another record answers 404.

History rows name the course only, never a certificate number or a note.

Tasks (a Task Book line, or the team's own) are items like courses: on the
list, and recorded and signed off through the same records. Level
completion records (Task Book pp. 8, 12, 14) are read through
access.may_see_training_levels and written through may_manage_training_levels
(staff over the record: the EC and the EC's designees), only on a list from
the ARES Task Book; their history names the level and outcome, never the
comments.

A record may carry one certificate file (a PDF, or a JPG or PNG photo):
uploaded with a new record (with-certificate, one request, so a refused file
leaves no record), or attached, replaced and removed on an existing one, and
downloaded through its own route as an attachment. The checks and storage
are the team library's (app/teams/library.py: check_upload with
CERTIFICATE_TYPES, store_file, remove_files after the commit). Who may do
each is access.py (may_attach_training_certificate,
may_change_training_certificate, may_download_training_certificate). History
names the course, never the file name.
"""
import json

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy import select

from app import schemas as S
from app.models import TeamTrainingCourse, TeamTrainingLevelRecord, TeamTrainingRecord, TeamTrainingRequirement
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_members import _member
from app.teams import access as A
from app.teams import library as L
from app.teams import training as T
from app.teams.decisions import with_decision
from app.teams.history import record_team_history
from app.teams.members import bump_membership, check_version, require_member_rule
from app.teams.review import review_settings, soon_days, today_utc
from app.teams.training_catalog import ITEMS, STARTING_POINTS, starting_point_response

router = APIRouter()

ROW_NOT_FOUND = "Course not on the list."
COURSE_NOT_FOUND = "Course not found."
RECORD_NOT_FOUND = "Training record not found."
ARCHIVED_COURSE = "This course is archived. Choose another."
LEVEL_NOT_FOUND = "Level record not found."
CERTIFICATE_NOT_FOUND = "Certificate not found."
CERTIFICATE_FILE = "PDF, JPG or PNG, 20 MB at most"
NOT_TASK_BOOK = "Level sign-offs are for a training list from the ARES Task Book."


# ========== LOADING ==========

async def _own_course(db, team_id, course_id) -> TeamTrainingCourse:
    course = await db.scalar(select(TeamTrainingCourse).where(
        TeamTrainingCourse.id == course_id, TeamTrainingCourse.team_id == team_id))
    if course is None:
        raise HTTPException(404, COURSE_NOT_FOUND)
    return course


async def _course_ref(db, team_id, course_key, course_id, *, open_only: bool):
    """(ref, CourseInfo) for a course a request names: a built-in key, or one
    of this team's own courses. open_only refuses an archived team course."""
    if course_key is not None:
        info = T.builtin_info(course_key)
        if info is None:
            raise HTTPException(422, "Choose a course from the list.")
        return info.ref, info
    course = await _own_course(db, team_id, course_id)
    if open_only and course.archived_at is not None:
        raise HTTPException(400, ARCHIVED_COURSE)
    info = T.own_info(course)
    return info.ref, info


def _row(reqs, row_id) -> TeamTrainingRequirement:
    row = next((r for r in reqs if r.id == row_id), None)
    if row is None:
        raise HTTPException(404, ROW_NOT_FOUND)
    return row


async def _list_response(db, team, access) -> S.TeamTrainingList:
    settings = await T.training_settings(db, team.id)
    own = await T.own_courses(db, team.id)
    infos = T.course_infos(own)
    manage = A.may_manage_training(access)
    reqs = await T.requirements(db, team.id)
    return S.TeamTrainingList(
        start=settings[T.START_KEY], task_book_edition=settings[T.EDITION_KEY],
        start_version=T.start_version(settings) if manage else None,
        courses=[infos[("key", c.key)].response for c in ITEMS],
        own_courses=[T.own_course_response(c) for c in own],
        starting_points=[starting_point_response(s) for s in STARTING_POINTS],
        requirements=[T.requirement_response(r, infos.get(T.course_ref(r)), infos) for r in reqs],
        may_manage=manage,
        task_book_tasks_offered=manage and T.is_task_book(settings) and not T.has_task_book_tasks(reqs),
    )


# ========== THE TEAM'S LIST ==========

@router.get("/{team_id}/training", response_model=S.TeamTrainingList)
async def get_training(team_id: int, db: Db, user: Viewer):
    """The built-in catalog with its program tags, the starting points, the
    team's own courses and the team's list. Teammates and staff read it (a
    member needs the list and the links); strangers, applicants, former
    members, section leadership and signed-out visitors get 403 (404 for a
    hidden team)."""
    team, access = await _team_for(db, team_id, user, A.may_see_training_list)
    response = await _list_response(db, team, access)
    if A.note_support_read(db, access, user, team, "training list", rule=A.may_see_training_list):
        await db.commit()
    return response


@router.put("/{team_id}/training/start", response_model=S.TeamTrainingList)
async def choose_start(team_id: int, data: S.TeamTrainingStart, db: Db, user: Viewer):
    """Apply a starting point at the team's training version (start_version;
    409 otherwise). It replaces the team's list ("blank" clears it) and
    never touches a member's records. The app confirms first when the list
    has rows."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    settings = await T.training_settings(db, team.id)
    if T.start_version(settings) != data.version:
        raise HTTPException(409, "The training list changed since you loaded it. Reload and try again.")
    previous = settings[T.START_KEY]
    await T.apply_start(db, team.id, data.start, settings, user)
    details = with_decision({"start": data.start, "previous": previous}, team, T.START_KEY, data.reason)
    record_team_history(db, team.id, "training.start_chosen", user, details=details)
    await db.commit()
    return await _list_response(db, team, access)


@router.post("/{team_id}/training/requirements", response_model=S.TeamTrainingRequirementResponse, status_code=201)
async def add_requirement(team_id: int, data: S.TeamTrainingRequirementCreate, db: Db, user: Viewer):
    """Add a course to the list, last in its level. Request: course_key or
    course_id, and optionally level and required. A course already on the
    list at that level answers 409."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    ref, info = await _course_ref(db, team.id, data.course_key, data.course_id, open_only=True)
    reqs = await T.requirements(db, team.id)
    if T.find_requirement(reqs, ref, data.level) is not None:
        raise HTTPException(409, "That course is already on the list at that level.")
    row = TeamTrainingRequirement(
        team_id=team.id, course_key=data.course_key, course_id=data.course_id, level=data.level,
        level_order=T.level_order_for(reqs, data.level), sort_order=max((r.sort_order for r in reqs), default=-1) + 1,
        required=data.required, created_at=T.now(), created_by_id=user.id, version=1)
    db.add(row)
    await db.flush()
    record_team_history(db, team.id, "training.requirement_added", user,
                        details=T.course_details(info, ref, level=row.level, required=row.required))
    await db.commit()
    return T.requirement_response(row, info)


@router.post("/{team_id}/training/requirements/task-book-tasks", response_model=S.TeamTrainingList)
async def add_task_book_tasks(team_id: int, db: Db, user: Viewer):
    """Add the ARES Task Book's task rows, with their R/O/E, to a list that
    came from the Task Book before tasks existed: each after its level's
    courses, Basic's R tasks ticked Required. Rows already on the list are
    left as they are, so a second call adds nothing. A list that did not
    come from the Task Book answers 400."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    if not T.is_task_book(await T.training_settings(db, team.id)):
        raise HTTPException(400, "The Task Book's tasks are for a training list from the ARES Task Book.")
    added = T.add_task_book_tasks(db, team.id, await T.requirements(db, team.id), user)
    if added:
        record_team_history(db, team.id, "training.task_book_tasks_added", user, details={"count": added})
        await db.commit()
    return await _list_response(db, team, access)


@router.put("/{team_id}/training/requirements/order", response_model=S.TeamTrainingList)
async def order_requirements(team_id: int, data: S.TeamTrainingOrder, db: Db, user: Viewer):
    """Set the order of the list. ids must name every row once (409 when the
    list changed since it was read). Levels keep their own order; rows move
    within them."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    rows = {r.id: r for r in await T.requirements(db, team.id)}
    if len(data.ids) != len(set(data.ids)) or set(data.ids) != set(rows):
        raise HTTPException(409, "The list changed since you loaded it. Reload and try again.")
    moved = False
    for position, row_id in enumerate(data.ids):
        if rows[row_id].sort_order != position:
            rows[row_id].sort_order = position
            T.touch(rows[row_id], user)
            moved = True
    if moved:
        record_team_history(db, team.id, "training.requirement_reordered", user, details={"count": len(rows)})
        await db.commit()
    return await _list_response(db, team, access)


@router.patch("/{team_id}/training/requirements/{row_id}", response_model=S.TeamTrainingRequirementResponse)
async def update_requirement(team_id: int, row_id: int, data: S.TeamTrainingRequirementUpdate, db: Db, user: Viewer):
    """Tick or untick Required, move the row to another level (null for
    none), or set the items accepted in its place (accepts: the whole list,
    empty or null for none; each a built-in key or one of the team's own
    items, not archived when newly added, never the row's own item), at the
    row's version (409 otherwise). The source's R/E/O stays."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    reqs = await T.requirements(db, team.id)
    row = _row(reqs, row_id)
    check_version(row, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version", "accepts"})
    if "level" in values and values["level"] != row.level:
        clash = T.find_requirement(reqs, T.course_ref(row), values["level"])
        if clash is not None:
            raise HTTPException(409, "That course is already on the list at that level.")
        row.level_order = T.level_order_for([r for r in reqs if r.id != row.id], values["level"])
    changed = T.apply_changes(row, values, ("required", "level"))
    if "accepts" in data.model_fields_set:
        accepts = await _accepts(db, team.id, row, data.accepts or [])
        stored = json.dumps([T.ref_entry(ref) for ref in accepts]) if accepts else None
        if stored != row.accepts:
            row.accepts = stored
            changed.append("accepts")
    infos = T.course_infos(await T.own_courses(db, team.id))
    info = infos.get(T.course_ref(row))
    if changed:
        T.touch(row, user)
        details = T.course_details(info, T.course_ref(row), level=row.level, fields=changed, required=row.required)
        if "accepts" in changed:
            details["accepts"] = [infos[ref].label for ref in T.accepted_refs(row) if ref in infos]
        record_team_history(db, team.id, "training.requirement_changed", user, details=details)
        await db.commit()
    return T.requirement_response(row, info, infos)


async def _accepts(db, team_id, row, entries) -> list:
    """The refs a row may accept, in order, without repeats. An item already
    accepted may stay though archived since; a newly added one must be open."""
    current = set(T.accepted_refs(row))
    refs = []
    for entry in entries:
        ref = ("key", entry.course_key) if entry.course_key is not None else ("own", entry.course_id)
        if ref == T.course_ref(row):
            raise HTTPException(422, "A course cannot be accepted in its own place.")
        if ref in refs:
            continue
        await _course_ref(db, team_id, entry.course_key, entry.course_id, open_only=ref not in current)
        refs.append(ref)
    return refs


@router.delete("/{team_id}/training/requirements/{row_id}", response_model=S.TeamVersion)
async def remove_requirement(team_id: int, row_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Take a course off the list at its version. Members' records stay."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    row = _row(await T.requirements(db, team.id), row_id)
    check_version(row, data.version)
    info = T.course_infos(await T.own_courses(db, team.id)).get(T.course_ref(row))
    details = T.course_details(info, T.course_ref(row), level=row.level)
    version = row.version
    await db.delete(row)
    record_team_history(db, team.id, "training.requirement_removed", user, details=details)
    await db.commit()
    return {"version": version}


# ========== THE TEAM'S OWN COURSES ==========

@router.post("/{team_id}/training/courses", response_model=S.TeamTrainingCourseResponse, status_code=201)
async def add_course(team_id: int, data: S.TeamTrainingCourseCreate, db: Db, user: Viewer):
    """Add an item of the team's own. Request: name, and optionally kind
    (course, the default, or task), category (a task's only), description,
    url (http or https) and renewal_months (a course's only). It is not put
    on the list; add it there separately."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    course = TeamTrainingCourse(team_id=team.id, **data.model_dump(), created_at=T.now(), created_by_id=user.id,
                                version=1)
    db.add(course)
    await db.flush()
    record_team_history(db, team.id, "training.course_added", user, details={"course_id": course.id, "course": course.name})
    await db.commit()
    return T.own_course_response(course)


@router.patch("/{team_id}/training/courses/{course_id}", response_model=S.TeamTrainingCourseResponse)
async def update_course(team_id: int, course_id: int, data: S.TeamTrainingCourseUpdate, db: Db, user: Viewer):
    """Change the supplied fields at the course's version (409 otherwise).
    A field sent as null is cleared; one left out stays. kind changes a
    course to a task or back; the result must still have a category only on
    a task and no renewal on a task (422). Members' records stay."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    course = await _own_course(db, team.id, course_id)
    if course.archived_at is not None:
        raise HTTPException(400, ARCHIVED_COURSE)
    check_version(course, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    shape = {f: values.get(f, getattr(course, f)) for f in ("kind", "category", "renewal_months")}
    if shape["kind"] != "task" and shape["category"] is not None:
        raise HTTPException(422, "Only a task has a category.")
    if shape["kind"] == "task" and shape["renewal_months"] is not None:
        raise HTTPException(422, "A task does not expire. Clear the renewal first.")
    changed = T.apply_changes(course, values, T.COURSE_FIELDS)
    if changed:
        T.touch(course, user)
        record_team_history(db, team.id, "training.course_changed", user,
                            details={"course_id": course.id, "course": course.name, "fields": changed})
        await db.commit()
    return T.own_course_response(course)


@router.post("/{team_id}/training/courses/{course_id}/archive", response_model=S.TeamTrainingCourseResponse)
async def archive_course(team_id: int, course_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Take a team course out of the picker. Members' records of it stay.
    A course still on the list, or accepted in place of a row on it,
    answers 409: take it off there first."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    course = await _own_course(db, team.id, course_id)
    check_version(course, data.version)
    if course.archived_at is None:
        reqs = await T.requirements(db, team.id)
        if any(r.course_id == course.id for r in reqs):
            raise HTTPException(409, "Remove this course from the list first.")
        if any(("own", course.id) in T.accepted_refs(r) for r in reqs):
            raise HTTPException(409, "This course is accepted in place of another on the list. Take it off there first.")
        course.archived_at, course.archived_by_id = T.now(), user.id
        T.touch(course, user)
        record_team_history(db, team.id, "training.course_archived", user,
                            details={"course_id": course.id, "course": course.name})
        await db.commit()
    return T.own_course_response(course)


# ========== A MEMBER'S RECORDS ==========

async def _member_training(db, team_id, membership_id, user, *, write=False):
    team, access, member, _, _, target = await _member(db, team_id, membership_id, user, write=write)
    require_member_rule(access, target, A.may_see_training_records)
    return team, access, member, target


async def _record(db, member, record_id) -> TeamTrainingRecord:
    record = await db.scalar(select(TeamTrainingRecord).where(
        TeamTrainingRecord.id == record_id, TeamTrainingRecord.membership_id == member.id))
    if record is None:
        raise HTTPException(404, RECORD_NOT_FOUND)
    return record


async def _context(db, team_id):
    """(the team's list, course infos, today, due-soon days)."""
    reqs = await T.requirements(db, team_id)
    infos = T.course_infos(await T.own_courses(db, team_id))
    return reqs, infos, today_utc(), soon_days(await review_settings(db, team_id))


def _record_response(record, records, infos, access, target, today, soon, labels):
    ref = T.course_ref(record)
    same = [r for r in records if T.course_ref(r) == ref]
    response = T.record_response(record, infos.get(ref), notes=A.may_see_training_notes(access, target), today=today,
                                 soon_days=soon, counts=T.newest(same) is record,
                                 checked_by=labels.get(record.checked_by_id))
    response["may_change"] = A.may_change_training_record(access, target, record)
    if record.session_name is not None:
        response["session"] = T.session_source(record, link=A.may_see_tag_boards(access))
    return response


def _required_response(ref, infos):
    kind, value = ref
    info = infos.get(ref)
    return {"course_key": value if kind == "key" else None, "course_id": value if kind == "own" else None,
            "course": info.response if info else None}


async def _records(db, member):
    return (await T.records_for(db, [member.id])).get(member.id, [])


@router.get("/{team_id}/members/{membership_id}/training", response_model=S.TeamMemberTraining)
async def member_training(team_id: int, membership_id: int, db: Db, user: Viewer):
    """A member's training records, newest first per course, with each one's
    expiry, what they still need at the team's first level, what is due
    soon, and progress per level. Staff over the record (with the staff
    note) and the member on their own record (without it); nobody else."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user)
    reqs, infos, today, soon = await _context(db, team.id)
    records = await _records(db, member)
    summary = T.member_summary(reqs, records, infos, today, soon)
    named = {T.course_ref(r) for r in records} | {ref for r in reqs for ref in T.row_refs(r)}
    ordered = sorted(records, key=lambda r: (r.completed_on is None, -(r.completed_on.toordinal() if r.completed_on else 0), -r.id))
    settings = await T.training_settings(db, team.id)
    levels = (await T.level_records_for(db, [member.id])).get(member.id, []) \
        if A.may_see_training_levels(access, target) else []
    labels = await T.account_labels(db, [r.checked_by_id for r in records] + [r.signed_by_id for r in levels])
    sign = A.may_manage_training_levels(access, target)
    response = S.TeamMemberTraining(
        start=settings[T.START_KEY],
        records=[_record_response(r, records, infos, access, target, today, soon, labels) for r in ordered],
        courses=[infos[ref].response for ref in sorted(named, key=str) if ref in infos],
        levels=summary["levels"],
        missing=[_required_response(ref, infos) for ref in summary["missing"]],
        due_soon=[_required_response(ref, infos) for ref in summary["due_soon"]],
        may_add=A.may_manage_training_records(access, target) or A.may_add_own_training(access, target),
        may_check=A.may_manage_training_records(access, target),
        task_book_level=T.task_book_level(levels),
        level_records=[T.level_record_response(r, labels.get(r.signed_by_id), may_change=sign) for r in levels],
        may_sign_levels=sign and T.is_task_book(settings),
        version=member.version,
    )
    if A.note_support_read(db, access, user, team, "training records",
                           rule=lambda other: A.may_see_training_records(other, target)):
        await db.commit()
    return response


async def _result(db, team_id, member, record, access, target):
    reqs, infos, today, soon = await _context(db, team_id)
    records = await _records(db, member)
    labels = await T.account_labels(db, [record.checked_by_id])
    return {"record": _record_response(record, records, infos, access, target, today, soon, labels),
            "version": member.version}


async def _checked_new_record(db, team, access, member, target, data):
    """Check a new record's request; returns (staff, values, ref, info).
    Writes nothing."""
    staff = A.may_manage_training_records(access, target)
    if not staff and not A.may_add_own_training(access, target):
        raise HTTPException(403, "You do not have permission for this member action.")
    check_version(member, data.version)
    values = data.model_dump(include=set(T.RECORD_FIELDS), exclude_none=True)
    if "note" in values and not staff:
        raise HTTPException(403, "Only team staff write the note.")
    if not staff and sum(r.status == "reported" for r in await _records(db, member)) >= T.MAX_REPORTED:
        raise HTTPException(409, f"You have {T.MAX_REPORTED} courses waiting for team staff to check. "
                                 "Ask them to check those before you add more.")
    problem = T.record_problem(values, today=today_utc())
    if problem:
        raise HTTPException(422, problem)
    ref, info = await _course_ref(db, team.id, data.course_key, data.course_id, open_only=True)
    return staff, values, ref, info


@router.post("/{team_id}/members/{membership_id}/training", response_model=S.TeamTrainingRecordResult, status_code=201)
async def add_training_record(team_id: int, membership_id: int, data: S.TeamTrainingRecordCreate, db: Db, user: Viewer):
    """Record a course on a member at the record's version. Staff add it as
    checked; the member on their own record adds it as reported, and may not
    write the staff note. A date left out stays unknown."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user, write=True)
    staff, values, ref, info = await _checked_new_record(db, team, access, member, target, data)
    record = T.add_record(db, member, ref, values, status="checked" if staff else "reported", actor=user)
    await db.flush()
    record_team_history(db, team.id, "membership.training_added", user, member, T.course_details(info, ref))
    await db.commit()
    return await _result(db, team.id, member, record, access, target)


# ========== CERTIFICATES ==========

async def _certificate_upload(file) -> tuple:
    """(cleaned file name, bytes, extension, content type) of an allowed
    certificate, else 413 (over 20 MB), 400 (empty) or 415 (not a PDF, JPG
    or PNG, or content that does not match its extension)."""
    file_name = L.clean_file_name(file.filename)
    content = await L.read_upload(file)
    ext, content_type = L.check_upload(file_name, content, L.CERTIFICATE_TYPES, L.CERTIFICATE_REFUSED)
    return file_name, content, ext, content_type


def _parse_record(data: str) -> S.TeamTrainingRecordCreate:
    try:
        return S.TeamTrainingRecordCreate.model_validate_json(data)
    except ValidationError as exc:
        raise HTTPException(422, jsonable_encoder(exc.errors(include_url=False, include_context=False)))


@router.post("/{team_id}/members/{membership_id}/training/with-certificate",
             response_model=S.TeamTrainingRecordResult, status_code=201)
async def add_training_record_with_certificate(
    team_id: int, membership_id: int, db: Db, user: Viewer,
    file: Annotated[UploadFile, File(description=CERTIFICATE_FILE)],
    data: Annotated[str, Form(description="The record's fields as JSON (TeamTrainingRecordCreate)")],
):
    """Add a record and its certificate in one request (multipart: `file`
    and `data`), under the same rules as adding a record. Either both are
    saved or neither: a refused file (415, 413, 400) adds no record."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user, write=True)
    fields = _parse_record(data)
    staff, values, ref, info = await _checked_new_record(db, team, access, member, target, fields)
    file_name, content, ext, content_type = await _certificate_upload(file)
    pending = await L.store_file(db, team.id, ext, content, L.CERTIFICATE_DIR)
    try:
        record = T.add_record(db, member, ref, values, status="checked" if staff else "reported", actor=user)
        T.set_certificate(record, team.id, pending, file_name, content_type, user)
        await db.flush()
        record_team_history(db, team.id, "membership.training_added", user, member, T.course_details(info, ref))
        record_team_history(db, team.id, "membership.training_certificate_added", user, member,
                            T.course_details(info, ref))
        await db.commit()
    except BaseException:
        pending.discard()
        raise
    pending.keep()
    return await _result(db, team.id, member, record, access, target)


@router.post("/{team_id}/members/{membership_id}/training/{record_id}/certificate",
             response_model=S.TeamTrainingRecordResult)
async def put_training_certificate(
    team_id: int, membership_id: int, record_id: int, db: Db, user: Viewer,
    file: Annotated[UploadFile, File(description=CERTIFICATE_FILE)],
    version: Annotated[int, Form(ge=1, description="The member record's version")],
):
    """Attach a certificate to a record, or replace the one it has
    (multipart: `file` and `version`, the member record's version). Attach:
    staff over the record, or the member on their own. Replace: staff, or
    the member on their own record while it is still reported. The record's
    status does not change. A replaced file is deleted after the commit."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user, write=True)
    record = await _record(db, member, record_id)
    replacing = record.certificate_stored_name is not None
    allowed = (A.may_change_training_certificate(access, target, record) if replacing
               else A.may_attach_training_certificate(access, target, record))
    if not allowed:
        raise HTTPException(403, "Only team staff change the certificate on a checked record."
                            if replacing else "You do not have permission for this member action.")
    check_version(member, version)
    file_name, content, ext, content_type = await _certificate_upload(file)
    pending = await L.store_file(db, team.id, ext, content, L.CERTIFICATE_DIR, replacing=record.certificate_size or 0)
    try:
        old = T.set_certificate(record, team.id, pending, file_name, content_type, user)
        T.touch(record, user)
        bump_membership(member, user)
        infos = T.course_infos(await T.own_courses(db, team.id))
        ref = T.course_ref(record)
        action = "membership.training_certificate_replaced" if replacing else "membership.training_certificate_added"
        record_team_history(db, team.id, action, user, member, T.course_details(infos.get(ref), ref))
        await db.commit()
    except BaseException:
        pending.discard()
        raise
    pending.keep()
    L.remove_files([old] if old is not None else [])
    return await _result(db, team.id, member, record, access, target)


@router.delete("/{team_id}/members/{membership_id}/training/{record_id}/certificate",
               response_model=S.TeamTrainingRecordResult)
async def remove_training_certificate(team_id: int, membership_id: int, record_id: int, data: S.TeamVersion,
                                      db: Db, user: Viewer):
    """Take a record's certificate off, at the member record's version. Staff,
    or the member on their own record while it is still reported. The file
    is deleted from disk after the commit; the record stays."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user, write=True)
    record = await _record(db, member, record_id)
    if not A.may_change_training_certificate(access, target, record):
        raise HTTPException(403, "Only team staff change the certificate on a checked record.")
    if record.certificate_stored_name is None:
        raise HTTPException(404, CERTIFICATE_NOT_FOUND)
    check_version(member, data.version)
    old = T.clear_certificate(record, team.id)
    T.touch(record, user)
    bump_membership(member, user)
    infos = T.course_infos(await T.own_courses(db, team.id))
    ref = T.course_ref(record)
    record_team_history(db, team.id, "membership.training_certificate_removed", user, member,
                        T.course_details(infos.get(ref), ref))
    await db.commit()
    L.remove_files([old])
    return await _result(db, team.id, member, record, access, target)


@router.get("/{team_id}/members/{membership_id}/training/{record_id}/certificate")
async def download_training_certificate(team_id: int, membership_id: int, record_id: int, db: Db, user: Viewer):
    """The certificate's bytes, as an attachment named as uploaded, for
    whoever reads the record's training (the member and staff over the
    record; a support administrator's read is logged). Never shown inline
    or cached; the type is the one stored at upload."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user)
    require_member_rule(access, target, A.may_download_training_certificate)
    record = await _record(db, member, record_id)
    path = T.certificate_path(team.id, record)
    if path is None or not path.is_file():
        raise HTTPException(404, CERTIFICATE_NOT_FOUND)
    if A.note_support_read(db, access, user, team, "training certificate",
                           rule=lambda other: A.may_download_training_certificate(other, target)):
        await db.commit()
    return FileResponse(path, media_type=record.certificate_content_type, headers={
        "Content-Disposition": L.content_disposition(record.certificate_file_name),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    })


@router.post("/{team_id}/members/{membership_id}/training/check-all", response_model=S.TeamTrainingRecordResult)
async def check_all_training(team_id: int, membership_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Mark every reported record on the member checked, at the record's version."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_manage_training_records)
    check_version(member, data.version)
    infos = T.course_infos(await T.own_courses(db, team.id))
    changed = False
    for record in await _records(db, member):
        if T.check_record(member, record, user):
            changed = True
            ref = T.course_ref(record)
            record_team_history(db, team.id, "membership.training_checked", user, member,
                                T.course_details(infos.get(ref), ref))
    if changed:
        await db.commit()
    return {"version": member.version}


@router.patch("/{team_id}/members/{membership_id}/training/{record_id}", response_model=S.TeamTrainingRecordResult)
async def change_training_record(team_id: int, membership_id: int, record_id: int, data: S.TeamTrainingRecordUpdate,
                                 db: Db, user: Viewer):
    """Change a record's date, certificate number or (staff) note at the
    member record's version. A field sent as null is cleared. The member may
    change their own only while it is reported; a checked record stays
    checked when staff change it."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user, write=True)
    record = await _record(db, member, record_id)
    if not A.may_change_training_record(access, target, record):
        raise HTTPException(403, "Only team staff change a checked record.")
    check_version(member, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    if "note" in values and not A.may_manage_training_records(access, target):
        raise HTTPException(403, "Only team staff write the note.")
    problem = T.record_problem(values, today=today_utc())
    if problem:
        raise HTTPException(422, problem)
    if T.change_record(member, record, values, user):
        infos = T.course_infos(await T.own_courses(db, team.id))
        ref = T.course_ref(record)
        record_team_history(db, team.id, "membership.training_changed", user, member,
                            T.course_details(infos.get(ref), ref))
        await db.commit()
    return await _result(db, team.id, member, record, access, target)


@router.post("/{team_id}/members/{membership_id}/training/{record_id}/check", response_model=S.TeamTrainingRecordResult)
async def check_training_record(team_id: int, membership_id: int, record_id: int, data: S.TeamVersion,
                                db: Db, user: Viewer):
    """Mark one reported record checked, at the member record's version."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_manage_training_records)
    record = await _record(db, member, record_id)
    check_version(member, data.version)
    if T.check_record(member, record, user):
        infos = T.course_infos(await T.own_courses(db, team.id))
        ref = T.course_ref(record)
        record_team_history(db, team.id, "membership.training_checked", user, member,
                            T.course_details(infos.get(ref), ref))
        await db.commit()
    return await _result(db, team.id, member, record, access, target)


@router.delete("/{team_id}/members/{membership_id}/training/{record_id}", response_model=S.TeamTrainingRecordResult)
async def remove_training_record(team_id: int, membership_id: int, record_id: int, data: S.TeamVersion,
                                 db: Db, user: Viewer):
    """Remove a record entered by mistake, at the member record's version.
    The member may remove their own only while it is reported. Its
    certificate file is deleted from disk after the removal commits."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user, write=True)
    record = await _record(db, member, record_id)
    if not A.may_change_training_record(access, target, record):
        raise HTTPException(403, "Only team staff remove a checked record.")
    check_version(member, data.version)
    infos = T.course_infos(await T.own_courses(db, team.id))
    ref = T.course_ref(record)
    details = T.course_details(infos.get(ref), ref)
    # Its certificate goes with it, from disk once the removal has committed.
    certificate = T.certificate_path(team.id, record)
    await db.delete(record)
    bump_membership(member, user)
    record_team_history(db, team.id, "membership.training_removed", user, member, details)
    await db.commit()
    L.remove_files([certificate] if certificate is not None else [])
    return {"version": member.version}


# ========== TASK BOOK LEVEL COMPLETION RECORDS ==========
# Task Book pp. 8, 12 and 14: "The Individual is recommended as certified for
# this level" or "is in need of additional training". The Task Book says the
# approving EC should meet or exceed the level they sign; the app does not
# check that, and signs whatever the member's items say (the Task Book lets
# an EC substitute prior experience).

async def _level_record(db, member, level_id) -> TeamTrainingLevelRecord:
    record = await db.scalar(select(TeamTrainingLevelRecord).where(
        TeamTrainingLevelRecord.id == level_id, TeamTrainingLevelRecord.membership_id == member.id))
    if record is None:
        raise HTTPException(404, LEVEL_NOT_FOUND)
    return record


def _signed_on_problem(values) -> None:
    signed = values.get("signed_on")
    if signed is not None and signed > today_utc() + timedelta(days=1):
        raise HTTPException(422, "The date can't be in the future.")


async def _level_result(db, member, record, sign):
    levels = (await T.level_records_for(db, [member.id])).get(member.id, [])
    response = None
    if record is not None:
        labels = await T.account_labels(db, [record.signed_by_id])
        response = T.level_record_response(record, labels.get(record.signed_by_id), may_change=sign)
    return {"level_record": response, "task_book_level": T.task_book_level(levels), "version": member.version}


async def _member_levels(db, team_id, membership_id, user):
    team, access, member, target = await _member_training(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_manage_training_levels)
    return team, member


@router.post("/{team_id}/members/{membership_id}/training/levels", response_model=S.TeamTrainingLevelRecordResult,
             status_code=201)
async def sign_training_level(team_id: int, membership_id: int, data: S.TeamTrainingLevelRecordCreate, db: Db,
                              user: Viewer):
    """Sign a member's Task Book level at the member record's version.
    Request: level (Basic, Intermediate or Advanced), signed_on, outcome
    (recommended or needs_training), optional comments. Staff over the
    record only, on a list from the ARES Task Book (400 otherwise); a level
    already signed answers 409 (change that record instead)."""
    team, member = await _member_levels(db, team_id, membership_id, user)
    check_version(member, data.version)
    if not T.is_task_book(await T.training_settings(db, team.id)):
        raise HTTPException(400, NOT_TASK_BOOK)
    _signed_on_problem({"signed_on": data.signed_on})
    if await db.scalar(select(TeamTrainingLevelRecord.id).where(
            TeamTrainingLevelRecord.membership_id == member.id, TeamTrainingLevelRecord.level == data.level)):
        raise HTTPException(409, "This level is already signed. Change that record instead.")
    record = TeamTrainingLevelRecord(
        membership_id=member.id, level=data.level, signed_on=data.signed_on, signed_by_id=user.id,
        outcome=data.outcome, comments=data.comments, created_at=T.now(), created_by_id=user.id, version=1)
    db.add(record)
    bump_membership(member, user)
    await db.flush()
    record_team_history(db, team.id, "membership.training_level_signed", user, member, T.level_details(record))
    await db.commit()
    return await _level_result(db, member, record, True)


@router.patch("/{team_id}/members/{membership_id}/training/levels/{level_id}",
              response_model=S.TeamTrainingLevelRecordResult)
async def change_training_level(team_id: int, membership_id: int, level_id: int,
                                data: S.TeamTrainingLevelRecordUpdate, db: Db, user: Viewer):
    """Change a level record's date, outcome or comments (null clears them)
    at the member record's version. A new date or outcome makes the person
    changing it the signer."""
    team, member = await _member_levels(db, team_id, membership_id, user)
    record = await _level_record(db, member, level_id)
    check_version(member, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    _signed_on_problem(values)
    changed = T.apply_changes(record, values, T.LEVEL_FIELDS)
    if changed:
        if {"signed_on", "outcome"} & set(changed):
            record.signed_by_id = user.id
        T.touch(record, user)
        bump_membership(member, user)
        record_team_history(db, team.id, "membership.training_level_changed", user, member, T.level_details(record))
        await db.commit()
    return await _level_result(db, member, record, True)


@router.delete("/{team_id}/members/{membership_id}/training/levels/{level_id}",
               response_model=S.TeamTrainingLevelRecordResult)
async def remove_training_level(team_id: int, membership_id: int, level_id: int, data: S.TeamVersion, db: Db,
                                user: Viewer):
    """Remove a level record entered by mistake, at the member record's version."""
    team, member = await _member_levels(db, team_id, membership_id, user)
    record = await _level_record(db, member, level_id)
    check_version(member, data.version)
    details = T.level_details(record)
    await db.delete(record)
    bump_membership(member, user)
    record_team_history(db, team.id, "membership.training_level_removed", user, member, details)
    await db.commit()
    return await _level_result(db, member, None, True)
