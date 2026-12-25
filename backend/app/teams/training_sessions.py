"""Training attached to one date of an activity, and credit from its visits."""
from fastapi import HTTPException
from sqlalchemy import and_, case, func, select

from app.models import TeamMemberTag, TeamTrainingRecord
from app.teams import access as A
from app.teams import training as T
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.teams.members import bump_membership

DENIED = "Permission denied (may_manage_training_records)."
MISSING_CHOICE = "Choose whether to keep or remove the training credit."


def _course(ref, info):
    return dict(T.ref_entry(ref), name=info.label)


def _course_is_open(info):
    return info is not None and info.response["kind"] == "course" and not info.response["retired"]


async def choices(db, access):
    """The team's list comes first, in its own order."""
    from app.teams import tag_boards as boards

    infos = T.course_infos(await T.own_courses(db, access.team_id))
    reqs = await T.requirements(db, access.team_id)
    refs = dict.fromkeys([ref for row in reqs for ref in T.row_refs(row)] + list(infos))
    people = await boards._people(db, access)
    return dict(courses=[_course(ref, infos[ref]) for ref in refs if _course_is_open(infos.get(ref))],
                trainers=[identity for _, target, identity in people.values() if target.stage in A.TEAMMATE_STAGES])


async def fields(db, access, purposes, data, current=None):
    """Validate newly chosen references. An archived course can stay on its date."""
    from app.teams import tag_boards as boards

    if "training" not in purposes:
        return None
    if "training_session" not in data.model_fields_set:
        return current
    entry = data.training_session
    if entry is None:
        return None
    refs = list(dict.fromkeys(T.course_ref(course) for course in entry.courses))
    retained = {T.ref_of(course) for course in (current or {}).get("courses", [])}
    if refs:
        infos = T.course_infos(await T.own_courses(db, access.team_id))
        if any(ref not in infos or infos[ref].response["kind"] != "course"
               or (ref not in retained and not _course_is_open(infos[ref])) for ref in refs):
            raise HTTPException(422, "Choose a course from this team's training list or the catalog.")
    ids = list(dict.fromkeys(entry.trainer_ids))
    if ids:
        people = await boards._people(db, access, ids)
        old_ids = (current or {}).get("trainer_ids", [])
        if any(id_ not in people or (people[id_][1].stage not in A.TEAMMATE_STAGES and id_ not in old_ids)
               for id_ in ids):
            raise HTTPException(422, "Choose trainers from this team's members.")
    if not (refs or ids or entry.trainer_name or entry.trainer_organization):
        return None
    return dict(courses=[T.ref_entry(ref) for ref in refs], trainer_ids=ids,
                trainer_name=entry.trainer_name, trainer_organization=entry.trainer_organization)


async def sessions(db, access, activities):
    """Resolve the names for a list of dates in bulk."""
    from app.teams import tag_boards as boards

    stored = {row.id: row.training_session for row in activities
              if row.training_session and "training" in (row.purposes or [])}
    if not stored:
        return {}
    ids = {id_ for row in stored.values() for id_ in row["trainer_ids"]}
    people = await boards._people(db, access, ids) if ids else {}
    infos = T.course_infos(await T.own_courses(db, access.team_id))
    result = {}
    for activity_id, row in stored.items():
        refs = [T.ref_of(course) for course in row["courses"]]
        trainers = [people[id_][2] for id_ in row["trainer_ids"] if id_ in people]
        result[activity_id] = dict(row, courses=[_course(ref, infos[ref]) for ref in refs if ref in infos],
                                   trainer_ids=[person["membership_id"] for person in trainers], trainers=trainers)
    return result


def _arrivals(board, *, only_confirmed=False):
    from app.teams import tag_boards as boards

    visit = TeamMemberTag
    counted = boards.COUNTED if only_confirmed else (visit.voided_at.is_(None),)
    return (visit.board_id == board.id, visit.in_at.is_not(None), visit.state != "en_route", *counted)


async def _candidates(db, access, board):
    """One row per person. A listed member trainer can teach without a visit."""
    from app.teams import tag_boards as boards

    visit = TeamMemberTag
    arrivals = dict((await db.execute(
        select(visit.membership_id, func.max(case((and_(*boards.COUNTED), 1), else_=0)))
        .where(*_arrivals(board)).group_by(visit.membership_id))).all())
    trainers = set((board.training_session or {}).get("trainer_ids", []))
    ids = arrivals.keys() | trainers
    people = await boards._people(db, access, ids) if ids else {}
    return {id_: (member, target, dict(identity, confirmed=bool(arrivals.get(id_)) or id_ in trainers,
                                       taught=id_ in trainers))
            for id_, (member, target, identity) in people.items()}


async def options(db, access, board):
    if not A.may_give_activity_training_credit(access, board):
        raise HTTPException(403, DENIED)
    session = (await sessions(db, access, [board])).get(board.id)
    candidates = await _candidates(db, access, board)
    return dict(courses=session["courses"] if session else [],
                people=[person for _, target, person in candidates.values()
                        if A.may_manage_training_records(access, target)])


async def _credits(db, board, membership_id=None):
    record = TeamTrainingRecord
    query = select(record).where(record.session_board_id == board.id).order_by(record.id)
    if membership_id is not None:
        query = query.where(record.membership_id == membership_id)
    return (await db.scalars(query)).all()


async def credit_people(db, access, board):
    from app.teams import tag_boards as boards

    ids = (await db.scalars(select(TeamTrainingRecord.membership_id).where(
        TeamTrainingRecord.session_board_id == board.id).distinct())).all()
    return await boards._people(db, access, ids) if ids else {}


def visible_credit(access, people):
    return dict(count=len(people), people=[identity for _, target, identity in people.values()
                                       if A.may_see_training_records(access, target)])


async def summary(db, access, board):
    return visible_credit(access, await credit_people(db, access, board))


async def give_credit(db, access, board, user, data):
    """Write under the team lock, shared with attendance corrections."""
    from app.teams import tag_boards as boards

    if not A.may_give_activity_training_credit(access, board):
        raise HTTPException(403, DENIED)
    ids = list(dict.fromkeys(data.membership_ids))
    people = await boards._people(db, access, ids)
    if any(id_ not in people or not A.may_manage_training_records(access, people[id_][1]) for id_ in ids):
        raise HTTPException(403, DENIED)
    candidates = await _candidates(db, access, board)
    if any(id_ not in candidates or not candidates[id_][2]["confirmed"] for id_ in ids):
        raise HTTPException(422, "Choose people with a confirmed arrival or listed trainers.")
    session = (await sessions(db, access, [board])).get(board.id)
    allowed = {T.ref_of(course): course["name"] for course in session["courses"]} if session else {}
    refs = list(dict.fromkeys(T.course_ref(course) for course in data.courses))
    if any(ref not in allowed for ref in refs):
        raise HTTPException(422, "Choose courses listed for this session.")
    existing = {(record.membership_id, T.course_ref(record)) for record in await _credits(db, board)}
    day = local_day(board.opened_at, access.team_timezone)
    for id_ in ids:
        member, _, person = candidates[id_]
        for ref in refs:
            if (id_, ref) in existing:
                continue
            record = T.add_record(db, member, ref, {"completed_on": day}, status="checked", actor=user)
            record.session_board_id, record.session_name = board.id, board.name
            record.session_date, record.session_taught = day, person["taught"]
            record_team_history(db, board.team_id, "membership.training_checked", user, member,
                                dict(T.ref_entry(ref), course=allowed[ref], board_id=board.id, taught=person["taught"]))
    await db.flush()
    return await summary(db, access, board)


async def _last_arrival_credits(db, board, visit):
    # Pending claims and visits that never arrived did not contribute credit.
    if visit.pending or visit.in_at is None or visit.state == "en_route":
        return []
    credits = await _credits(db, board, visit.membership_id)
    if not credits:
        return []
    other = await db.scalar(select(TeamMemberTag.id).where(
        *_arrivals(board, only_confirmed=True), TeamMemberTag.membership_id == visit.membership_id,
        TeamMemberTag.id != visit.id).limit(1))
    return [] if other is not None else credits


async def after_void(db, access, board, visit, target, *, credits=None):
    if credits is None:
        credits = await _last_arrival_credits(db, board, visit)
    if not credits:
        return None
    may_remove = all(A.may_change_training_record(access, target, record) for record in credits)
    names = []
    if A.may_see_training_records(access, target):
        infos = T.course_infos(await T.own_courses(db, access.team_id))
        names = [infos[ref].label for record in credits if (ref := T.course_ref(record)) in infos]
    return dict(count=len(credits), courses=names, may_remove=may_remove)


async def correct_credit(db, access, board, user, visit, person, remove):
    """Return the effect of voiding and certificates to unlink after commit."""
    member, target, _ = person
    credits = await _last_arrival_credits(db, board, visit)
    effect = await after_void(db, access, board, visit, target, credits=credits)
    if remove and not A.may_manage_training_records(access, target):
        raise HTTPException(403, DENIED)
    if effect and effect["may_remove"] and remove is None:
        raise HTTPException(409, {"code": "training_credit_choice", "message": MISSING_CHOICE})
    files = []
    if remove and credits:
        infos = T.course_infos(await T.own_courses(db, access.team_id))
        for record in credits:
            path = T.certificate_path(board.team_id, record)
            if path is not None:
                files.append(path)
            await db.delete(record)
            ref = T.course_ref(record)
            record_team_history(db, board.team_id, "membership.training_removed", user, member,
                                T.course_details(infos.get(ref), ref, board_id=board.id))
        bump_membership(member, user)
    return effect, files
