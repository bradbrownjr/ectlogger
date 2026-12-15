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
"""
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app import schemas as S
from app.models import TeamTrainingCourse, TeamTrainingRecord, TeamTrainingRequirement
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_members import _member
from app.teams import access as A
from app.teams import training as T
from app.teams.history import record_team_history
from app.teams.members import bump_membership, check_version, require_member_rule
from app.teams.review import review_settings, soon_days, today_utc
from app.teams.training_catalog import COURSES, STARTING_POINTS, starting_point_response

router = APIRouter()

ROW_NOT_FOUND = "Course not on the list."
COURSE_NOT_FOUND = "Course not found."
RECORD_NOT_FOUND = "Training record not found."
ARCHIVED_COURSE = "This course is archived. Choose another."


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
    return S.TeamTrainingList(
        start=settings[T.START_KEY], task_book_edition=settings[T.EDITION_KEY],
        start_version=T.start_version(settings) if manage else None,
        courses=[infos[("key", c.key)].response for c in COURSES],
        own_courses=[T.own_course_response(c) for c in own],
        starting_points=[starting_point_response(s) for s in STARTING_POINTS],
        requirements=[T.requirement_response(r, infos.get(T.course_ref(r))) for r in await T.requirements(db, team.id)],
        may_manage=manage,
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
    record_team_history(db, team.id, "training.start_chosen", user, details={"start": data.start, "previous": previous})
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
    """Tick or untick Required, or move the row to another level (null for
    none), at the row's version (409 otherwise). The source's R/E/O stays."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    reqs = await T.requirements(db, team.id)
    row = _row(reqs, row_id)
    check_version(row, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    if "level" in values and values["level"] != row.level:
        clash = T.find_requirement(reqs, T.course_ref(row), values["level"])
        if clash is not None:
            raise HTTPException(409, "That course is already on the list at that level.")
        row.level_order = T.level_order_for([r for r in reqs if r.id != row.id], values["level"])
    changed = T.apply_changes(row, values, ("required", "level"))
    info = T.course_infos(await T.own_courses(db, team.id)).get(T.course_ref(row))
    if changed:
        T.touch(row, user)
        record_team_history(db, team.id, "training.requirement_changed", user,
                            details=T.course_details(info, T.course_ref(row), level=row.level, fields=changed,
                                                     required=row.required))
        await db.commit()
    return T.requirement_response(row, info)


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
    """Add a course of the team's own. Request: name, and optionally
    description, url (http or https) and renewal_months. It is not put on
    the list; add it there separately."""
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
    A field sent as null is cleared; one left out stays."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    course = await _own_course(db, team.id, course_id)
    if course.archived_at is not None:
        raise HTTPException(400, ARCHIVED_COURSE)
    check_version(course, data.version)
    changed = T.apply_changes(course, data.model_dump(exclude_unset=True, exclude={"version"}), T.COURSE_FIELDS)
    if changed:
        T.touch(course, user)
        record_team_history(db, team.id, "training.course_changed", user,
                            details={"course_id": course.id, "course": course.name, "fields": changed})
        await db.commit()
    return T.own_course_response(course)


@router.post("/{team_id}/training/courses/{course_id}/archive", response_model=S.TeamTrainingCourseResponse)
async def archive_course(team_id: int, course_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Take a team course out of the picker. Members' records of it stay.
    A course still on the list answers 409: remove it from the list first."""
    team, access = await _team_for(db, team_id, user, A.may_manage_training, write=True)
    course = await _own_course(db, team.id, course_id)
    check_version(course, data.version)
    if course.archived_at is None:
        if any(r.course_id == course.id for r in await T.requirements(db, team.id)):
            raise HTTPException(409, "Remove this course from the list first.")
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


def _record_response(record, records, infos, access, target, today, soon):
    ref = T.course_ref(record)
    same = [r for r in records if T.course_ref(r) == ref]
    response = T.record_response(record, infos.get(ref), notes=A.may_see_training_notes(access, target), today=today,
                                 soon_days=soon, counts=T.newest(same) is record)
    response["may_change"] = A.may_change_training_record(access, target, record)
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
    named = {T.course_ref(r) for r in records} | {T.course_ref(r) for r in reqs}
    ordered = sorted(records, key=lambda r: (r.completed_on is None, -(r.completed_on.toordinal() if r.completed_on else 0), -r.id))
    response = S.TeamMemberTraining(
        start=(await T.training_settings(db, team.id))[T.START_KEY],
        records=[_record_response(r, records, infos, access, target, today, soon) for r in ordered],
        courses=[infos[ref].response for ref in sorted(named, key=str) if ref in infos],
        levels=summary["levels"],
        missing=[_required_response(ref, infos) for ref in summary["missing"]],
        due_soon=[_required_response(ref, infos) for ref in summary["due_soon"]],
        may_add=A.may_manage_training_records(access, target) or A.may_add_own_training(access, target),
        may_check=A.may_manage_training_records(access, target),
        version=member.version,
    )
    if A.note_support_read(db, access, user, team, "training records",
                           rule=lambda other: A.may_see_training_records(other, target)):
        await db.commit()
    return response


async def _result(db, team_id, member, record, access, target):
    reqs, infos, today, soon = await _context(db, team_id)
    records = await _records(db, member)
    return {"record": _record_response(record, records, infos, access, target, today, soon), "version": member.version}


@router.post("/{team_id}/members/{membership_id}/training", response_model=S.TeamTrainingRecordResult, status_code=201)
async def add_training_record(team_id: int, membership_id: int, data: S.TeamTrainingRecordCreate, db: Db, user: Viewer):
    """Record a course on a member at the record's version. Staff add it as
    checked; the member on their own record adds it as reported, and may not
    write the staff note. A date left out stays unknown."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user, write=True)
    staff = A.may_manage_training_records(access, target)
    if not staff and not A.may_add_own_training(access, target):
        raise HTTPException(403, "You do not have permission for this member action.")
    check_version(member, data.version)
    values = data.model_dump(include=set(T.RECORD_FIELDS), exclude_none=True)
    if "note" in values and not staff:
        raise HTTPException(403, "Only team staff write the note.")
    problem = T.record_problem(values, today=today_utc())
    if problem:
        raise HTTPException(422, problem)
    ref, info = await _course_ref(db, team.id, data.course_key, data.course_id, open_only=True)
    record = T.add_record(db, member, ref, values, status="checked" if staff else "reported", actor=user)
    await db.flush()
    record_team_history(db, team.id, "membership.training_added", user, member, T.course_details(info, ref))
    await db.commit()
    return await _result(db, team.id, member, record, access, target)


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
    The member may remove their own only while it is reported."""
    team, access, member, target = await _member_training(db, team_id, membership_id, user, write=True)
    record = await _record(db, member, record_id)
    if not A.may_change_training_record(access, target, record):
        raise HTTPException(403, "Only team staff remove a checked record.")
    check_version(member, data.version)
    infos = T.course_infos(await T.own_courses(db, team.id))
    ref = T.course_ref(record)
    details = T.course_details(infos.get(ref), ref)
    await db.delete(record)
    bump_membership(member, user)
    record_team_history(db, team.id, "membership.training_removed", user, member, details)
    await db.commit()
    return {"version": member.version}
