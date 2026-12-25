"""Training: the team's adopted course list, its own courses, and each
member's training records (TEAM-MANAGEMENT-NOTES.md 5.9 and 5.16; roadmap
M3-2). The built-in catalog and the starting points are code
(training_catalog.py). Who reads and changes what is access.py (may_see_training_list,
may_manage_training, may_see_training_records and friends);
routers/teams_training.py is the only writer.

Decided rules (Brad, 2026-12-15, and the design notes):
- A starting point fills the list; the team lead unticks what does not
  apply and adds any other course. Applying one replaces the list and never
  touches a member's records. Choosing "blank" clears the list.
- A record's completed_on may be unknown (an imported "Yes"); nothing fills
  one in. A member may hold several records for one course (renewals); the
  newest completed_on counts, and an undated record counts only when the
  course has no dated one.
- Items are courses or tasks (a Task Book line: "Serve as Net Control").
  A task is recorded and signed off through the same record (reported by
  the member, "checked" when staff sign it off); it never expires and is
  never an import column.
- A level is never computed as "reached" from items. A member's Task Book
  level is the highest level with a "recommended" level completion record
  (Task Book pp. 8, 12, 14), which staff write; signing one is allowed
  whatever the member's items say (the Task Book lets an EC substitute
  prior experience). Progress is shown per level as items recorded.
- A list row may accept other items in its place ("counts as"): missing,
  due soon and the per-level counts take the row's item or any accepted
  one, the newest record across them counting. None by default.
- Derived, never stored: expires_on (completed_on + the course's renewal
  months; none when either is unknown), missing required, due soon, and the
  per-level counts.
- History rows name the course only, never a certificate number or a note;
  a level record's history names the level and outcome, never comments.
- A record may carry one certificate file (a PDF or a JPG or PNG photo),
  checked and stored by app/teams/library.py under CERTIFICATE_DIR. It goes
  with its record, stays when the member leaves, and is deleted with the
  member's other training only when staff tick that box while removing a
  former member's contact details (retention.delete_training). History
  names the course, never the file name. Attaching does not change the
  record's status.
"""
import json
import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import delete, select

from app.teams.training_catalog import (
    ITEMS_BY_KEY, STARTING_POINTS_BY_KEY, TASK_BOOK_LEVELS, TASK_BOOK_START, TASK_BOOK_TASK_ROWS, course_response,
)

STATUSES = ("reported", "checked")
RECORD_FIELDS = ("completed_on", "certificate_number", "note")
COURSE_FIELDS = ("kind", "category", "name", "description", "url", "renewal_months")
MAX_REPORTED = 50  # courses on one record waiting for staff to check, added by the member
LEVEL_OUTCOMES = ("recommended", "needs_training")
LEVEL_FIELDS = ("signed_on", "outcome", "comments")
START_KEY, EDITION_KEY = "training.start", "training.task_book_edition"


def now():
    return datetime.now(timezone.utc)


def add_months(day: date, months: int) -> date:
    """`day` moved by whole months, kept to the last day of a shorter month
    (Jan 31 plus one month is Feb 28 or 29)."""
    total = day.month - 1 + months
    year, month = day.year + total // 12, total % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


# ========== COURSES ==========
# A course is named by ("key", built-in key) or ("own", course id).

def course_ref(row) -> tuple:
    return ("key", row.course_key) if row.course_key is not None else ("own", row.course_id)


def ref_of(entry: dict) -> tuple:
    """A {"course_key": ...} or {"course_id": ...} entry as a ref."""
    return ("key", entry["course_key"]) if entry.get("course_key") is not None else ("own", entry["course_id"])


def ref_entry(ref) -> dict:
    kind, value = ref
    return {"course_key": value} if kind == "key" else {"course_id": value}


def accepted_refs(row) -> list:
    """The items a list row accepts in its place, in the order chosen."""
    raw = getattr(row, "accepts", None)
    return [ref_of(entry) for entry in json.loads(raw)] if raw else []


def row_refs(row) -> list:
    """The row's own item, then the ones it accepts."""
    return [course_ref(row), *accepted_refs(row)]


@dataclass(frozen=True)
class CourseInfo:
    """What the app shows about a course, built-in or the team's own."""
    ref: tuple
    response: dict
    renewal_months: Optional[int]
    label: str  # for history: the code and title, or the team course's name


def builtin_info(key: str) -> Optional[CourseInfo]:
    c = ITEMS_BY_KEY.get(key)
    if c is None:
        return None
    label = f"{c.code} {c.title}" if c.code else c.title
    return CourseInfo(("key", key), {"id": None, **course_response(c)}, c.renewal_months, label)


def own_info(course) -> CourseInfo:
    return CourseInfo(("own", course.id), {
        "id": course.id, "key": None, "kind": course.kind, "category": course.category, "code": None,
        "title": course.name, "issuer": None,
        "description": course.description, "url": course.url, "programs": [], "renewal_months": course.renewal_months,
        "retired": course.archived_at is not None,
    }, course.renewal_months, course.name)


def course_infos(own_courses) -> dict:
    """{ref: CourseInfo} for every built-in course and the team's own."""
    infos = {("key", key): builtin_info(key) for key in ITEMS_BY_KEY}
    infos.update({("own", c.id): own_info(c) for c in own_courses})
    return infos


def own_course_response(course) -> dict:
    return {
        "id": course.id, "kind": course.kind, "category": course.category, "name": course.name,
        "description": course.description, "url": course.url,
        "renewal_months": course.renewal_months, "archived": course.archived_at is not None, "version": course.version,
    }


# ========== READS ==========

async def own_courses(db, team_id):
    from app.models import TeamTrainingCourse
    return (await db.scalars(select(TeamTrainingCourse).where(TeamTrainingCourse.team_id == team_id)
                             .order_by(TeamTrainingCourse.id))).all()


def requirement_sort_key(row):
    return (row.level_order, row.sort_order, row.id)


async def requirements(db, team_id):
    """The team's list, in display order: by level, then position."""
    from app.models import TeamTrainingRequirement
    rows = (await db.scalars(select(TeamTrainingRequirement).where(TeamTrainingRequirement.team_id == team_id))).all()
    return sorted(rows, key=requirement_sort_key)


async def training_settings(db, team_id) -> dict:
    """{training.start: value, training.task_book_edition: value, "row": the
    start row or None}. A team with no row reads null (not chosen)."""
    import json
    from app.models import TeamPolicySetting
    rows = {r.key: r for r in (await db.scalars(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team_id, TeamPolicySetting.key.in_((START_KEY, EDITION_KEY))))).all()}
    return {
        START_KEY: json.loads(rows[START_KEY].value) if START_KEY in rows else None,
        EDITION_KEY: json.loads(rows[EDITION_KEY].value) if EDITION_KEY in rows else None,
        "rows": rows,
    }


def start_version(settings) -> int:
    """The version a starting-point change is checked against: the start
    row's, or 1 for a team with no row (as the Settings page reads it)."""
    row = settings["rows"].get(START_KEY)
    return row.version if row is not None else 1


async def records_for(db, membership_ids):
    """{membership id: [records]} in id order."""
    from app.models import TeamTrainingRecord
    if not membership_ids:
        return {}
    found = {}
    for record in (await db.scalars(select(TeamTrainingRecord).where(
            TeamTrainingRecord.membership_id.in_(membership_ids)).order_by(TeamTrainingRecord.id))).all():
        found.setdefault(record.membership_id, []).append(record)
    return found


# ========== DERIVED ==========

def expires_on(record, renewal_months: Optional[int]) -> Optional[date]:
    if record.completed_on is None or not renewal_months:
        return None
    return add_months(record.completed_on, renewal_months)


def newest(records):
    """The record that counts for a course: the newest completed_on; an
    undated record only when none is dated (then the newest entered)."""
    if not records:
        return None
    return max(records, key=lambda r: (r.completed_on is not None, r.completed_on or date.min, r.id))


def _by_course(records):
    grouped = {}
    for record in records:
        grouped.setdefault(course_ref(record), []).append(record)
    return grouped


def _current(record, renewal, today) -> bool:
    """A course counts as done when its newest record has not expired."""
    if record is None:
        return False
    ends = expires_on(record, renewal)
    return ends is None or ends >= today


def member_summary(reqs, records, infos, today: date, soon_days: int) -> dict:
    """What a member's records add up to against the team's list. A row is
    met by a record of its own item or of any item it accepts; the newest
    record across them counts, expiring by its own item's renewal.
    missing     required rows at the team's first level (or with no level)
                with no such record, or only an expired one (the row's ref);
    due_soon    rows whose counting record expires within soon_days (the
                team's Due soon setting);
    levels      per level, in order: required_total / required_done (rows
                the team ticked Required) and listed_total / listed_done
                (every row), so the app can say "Basic: 2 of 3 required"."""
    grouped = _by_course(records)

    def renewal(ref):
        info = infos.get(ref)
        return info.renewal_months if info else None

    def counting(row):
        return newest([r for ref in row_refs(row) for r in grouped.get(ref, [])])

    def done(row):
        record = counting(row)
        return _current(record, renewal(course_ref(record)) if record else None, today)

    levelled = [r.level_order for r in reqs if r.level is not None]
    first = min(levelled) if levelled else None
    missing = []
    for row in reqs:
        ref = course_ref(row)
        at_first = row.level is None or row.level_order == first
        if row.required and at_first and ref not in missing and not done(row):
            missing.append(ref)
    due_soon = []
    horizon = today + timedelta(days=soon_days)
    for row in reqs:
        ref, record = course_ref(row), counting(row)
        ends = expires_on(record, renewal(course_ref(record))) if record else None
        if ends is not None and today <= ends <= horizon and ref not in due_soon:
            due_soon.append(ref)
    levels = []
    for row in reqs:
        if not levels or (levels[-1]["level"], levels[-1]["level_order"]) != (row.level, row.level_order):
            levels.append({"level": row.level, "level_order": row.level_order, "required_total": 0,
                           "required_done": 0, "listed_total": 0, "listed_done": 0})
        group, is_done = levels[-1], done(row)
        group["listed_total"] += 1
        group["listed_done"] += is_done
        if row.required:
            group["required_total"] += 1
            group["required_done"] += is_done
    return {"missing": missing, "due_soon": due_soon, "levels": levels}


def record_response(record, info: Optional[CourseInfo], *, notes: bool, today: date, soon_days: int,
                    counts: bool, checked_by: Optional[str] = None) -> dict:
    """One record as the member page sends it. notes: whether this viewer
    reads the staff note (access.may_see_training_notes). counts: whether
    this is the course's newest record (the one that counts). checked_by:
    who checked or signed it off (account_label), for a checked record."""
    ends = expires_on(record, info.renewal_months if info else None)
    result = {
        "id": record.id, "course_key": record.course_key, "course_id": record.course_id,
        "completed_on": record.completed_on, "certificate_number": record.certificate_number,
        "status": record.status, "checked_at": record.checked_at,
        "checked_by": checked_by if record.status == "checked" else None, "expires_on": ends,
        "expired": ends is not None and ends < today,
        "due_soon": ends is not None and today <= ends <= today + timedelta(days=soon_days),
        "current": counts, "version": record.version,
    }
    if notes:
        result["note"] = record.note
    result["certificate"] = certificate_response(record)
    return result


# ========== CERTIFICATES ==========

def certificate_response(record) -> Optional[dict]:
    """The record's certificate as the app shows it, or None. Never the
    stored name."""
    if record.certificate_stored_name is None:
        return None
    return {"file_name": record.certificate_file_name, "content_type": record.certificate_content_type,
            "size": record.certificate_size, "uploaded_at": record.certificate_uploaded_at}


def certificate_path(team_id: int, record):
    """Where the record's certificate is on disk, or None when it has none."""
    from app.teams import library as L
    if record.certificate_stored_name is None:
        return None
    return L.file_path(team_id, record.certificate_stored_name, L.CERTIFICATE_DIR)


def set_certificate(record, team_id: int, pending, file_name: str, content_type: str, actor):
    """Point the record at an uploaded file (library.PendingFile) and return
    the path of the one it replaces, or None. The caller commits, keeps the
    pending file, then removes the old path (library.remove_files)."""
    old = certificate_path(team_id, record)
    record.certificate_stored_name = pending.stored_name
    record.certificate_file_name = file_name
    record.certificate_content_type = content_type
    record.certificate_size = pending.size
    record.certificate_uploaded_at = now()
    record.certificate_uploaded_by_id = actor.id
    return old


def clear_certificate(record, team_id: int):
    """Take the certificate off the record; returns its path to remove after
    the commit."""
    old = certificate_path(team_id, record)
    for column in ("stored_name", "file_name", "content_type", "size", "uploaded_at", "uploaded_by_id"):
        setattr(record, f"certificate_{column}", None)
    return old


def own_certificate(record, info: Optional[CourseInfo]) -> dict:
    """A certificate in the member's own JSON download: which course, the
    file's name and size and when it was uploaded, never the bytes."""
    return {"course": info.label if info else None, "file_name": record.certificate_file_name,
            "size": record.certificate_size, "uploaded_at": record.certificate_uploaded_at}


def session_source(record, *, link=False):
    if record.session_name is None:
        return None
    result = dict(name=record.session_name, date=record.session_date, taught=bool(record.session_taught))
    if link and record.session_board_id is not None:
        result["board_id"] = record.session_board_id
    return result


def session_export_text(completed_on, session_name, session_date, session_taught):
    """A roster cell that can carry the record and its session into an import."""
    completed = completed_on.isoformat() if completed_on else "date unknown"
    prefix = "Taught at" if session_taught else "From"
    return f"{completed} ({prefix} {session_name}, {session_date.isoformat()})"


def imported_session(text):
    """Read the provenance suffix of a roster export. It carries no board ID."""
    import re
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}|date unknown) \((From|Taught at) (.{1,200}), (\d{4}-\d{2}-\d{2})\)",
                         text, flags=re.DOTALL)
    if match is None:
        return None
    completed, how, name, day = match.groups()
    try:
        return dict(completed_on=None if completed == "date unknown" else date.fromisoformat(completed),
                    session_name=name, session_date=date.fromisoformat(day), session_taught=how == "Taught at")
    except ValueError:
        return None


def export_text(record, renewal_months: Optional[int], today: date) -> str:
    """The newest record in a roster export cell: "2026-03-04", "date
    unknown", or "expired 2026-01-02" (the expiry date)."""
    ends = expires_on(record, renewal_months)
    if record.session_name is not None:
        return session_export_text(record.completed_on, record.session_name, record.session_date, record.session_taught)
    if record.completed_on is None:
        return "date unknown"
    if ends is not None and ends < today:
        return f"expired {ends.isoformat()}"
    return record.completed_on.isoformat()


def own_download(record, info: Optional[CourseInfo]) -> dict:
    """A record in the member's own JSON download: never the staff note."""
    return {
        "course_key": record.course_key, "course_id": record.course_id,
        "course": info.label if info else None, "completed_on": record.completed_on,
        "expires_on": expires_on(record, info.renewal_months if info else None),
        "certificate_number": record.certificate_number, "status": record.status, "checked_at": record.checked_at,
        **({"session": session_source(record)} if record.session_name is not None else {}),
    }


def requirement_response(row, info: Optional[CourseInfo], infos: Optional[dict] = None) -> dict:
    """infos: every course info, to describe the accepted items."""
    accepts = []
    for ref in accepted_refs(row):
        other = (infos or {}).get(ref)
        accepts.append({**ref_entry(ref), "course": other.response if other else None})
    return {
        "id": row.id, "course_key": row.course_key, "course_id": row.course_id, "level": row.level,
        "level_order": row.level_order, "sort_order": row.sort_order, "source_designation": row.source_designation,
        "required": row.required, "course": info.response if info else None, "accepts": accepts,
        "version": row.version,
    }


async def roster_counts(db, team_id, membership_ids, today: date, soon_days: int) -> dict:
    """{membership id: (missing, due soon)} for the roster, in three queries
    whatever the team's size."""
    reqs = await requirements(db, team_id)
    infos = course_infos(await own_courses(db, team_id))
    records = await records_for(db, membership_ids)
    counts = {}
    for membership_id in membership_ids:
        summary = member_summary(reqs, records.get(membership_id, []), infos, today, soon_days)
        counts[membership_id] = (len(summary["missing"]), len(summary["due_soon"]))
    return counts


async def account_labels(db, user_ids) -> dict:
    """{user id: how the team names the account} (people.account_label:
    callsign, else name; never an address)."""
    from app.models import User
    from app.teams.people import account_label
    ids = {i for i in user_ids if i is not None}
    if not ids:
        return {}
    return {u.id: account_label(u) for u in (await db.scalars(select(User).where(User.id.in_(ids)))).all()}


# ========== TASK BOOK LEVELS ==========

def is_task_book(settings) -> bool:
    """Whether the team's list came from the ARES Task Book, whose levels
    level records sign (other teams' levels are their own groupings)."""
    return settings[START_KEY] == TASK_BOOK_START


async def level_records_for(db, membership_ids) -> dict:
    """{membership id: [level records]} in the Task Book's level order."""
    from app.models import TeamTrainingLevelRecord
    if not membership_ids:
        return {}
    found = {}
    for record in (await db.scalars(select(TeamTrainingLevelRecord).where(
            TeamTrainingLevelRecord.membership_id.in_(membership_ids)))).all():
        found.setdefault(record.membership_id, []).append(record)
    for records in found.values():
        records.sort(key=lambda r: level_rank(r.level))
    return found


def level_rank(level) -> int:
    return TASK_BOOK_LEVELS.index(level) if level in TASK_BOOK_LEVELS else -1


def task_book_level(level_records) -> Optional[str]:
    """The highest level with a "recommended" record, or None. Never
    computed from the member's items."""
    recommended = [r.level for r in level_records if r.outcome == "recommended" and r.level in TASK_BOOK_LEVELS]
    return max(recommended, key=level_rank) if recommended else None


async def roster_levels(db, membership_ids) -> dict:
    """{membership id: Task Book level or None} for the roster."""
    records = await level_records_for(db, membership_ids)
    return {membership_id: task_book_level(records.get(membership_id, [])) for membership_id in membership_ids}


def level_record_response(record, signed_by: Optional[str], *, may_change: bool) -> dict:
    return {
        "id": record.id, "level": record.level, "signed_on": record.signed_on, "signed_by": signed_by,
        "outcome": record.outcome, "comments": record.comments, "may_change": may_change, "version": record.version,
    }


def level_details(record) -> dict:
    """A level record's history details: the level and outcome only."""
    return {"level": record.level, "outcome": record.outcome}


# ========== CHECKS ==========

def record_problem(values, *, today: date) -> Optional[str]:
    """The first rule a record's fields break, in words, or None."""
    done = values.get("completed_on")
    if done is not None and done > today + timedelta(days=1):  # a lead ahead of UTC can still enter their own today
        return "The date can't be in the future."
    return None


def find_requirement(reqs, ref, level):
    return next((r for r in reqs if course_ref(r) == ref and r.level == level), None)


# ========== WRITES ==========
# Each adds to the caller's transaction. The caller checks permission and
# versions first, and writes the history row.

def touch(row, actor):
    row.version += 1
    row.updated_at = now()
    row.updated_by_id = actor.id


def level_order_for(reqs, level) -> int:
    """The position of `level` among the list's levels: the existing one's,
    or after the last for a new level. No level sorts first."""
    if level is None:
        return 0
    found = next((r.level_order for r in reqs if r.level == level), None)
    if found is not None:
        return found
    return max((r.level_order for r in reqs), default=-1) + 1


def set_setting(db, team_id, key, value, rows, actor):
    """Write one training setting row, adding it when the team has none."""
    import json
    from app.models import TeamPolicySetting
    row = rows.get(key)
    if row is None:
        row = TeamPolicySetting(team_id=team_id, key=key, value=json.dumps(None), default_value=json.dumps(None),
                                version=1)
        db.add(row)
        rows[key] = row
    if json.loads(row.value) != value:
        row.value = json.dumps(value)
        row.version += 1
        row.changed_at, row.changed_by_id = now(), actor.id


async def apply_start(db, team_id, start_key, settings, actor):
    """Replace the team's list with the starting point's rows (none for
    blank) and record the choice. Members' records are never touched."""
    from app.models import TeamTrainingRequirement
    start = STARTING_POINTS_BY_KEY[start_key]
    await db.execute(delete(TeamTrainingRequirement).where(TeamTrainingRequirement.team_id == team_id))
    levels = []
    for position, (key, level, designation, required) in enumerate(start.rows):
        if level is not None and level not in levels:
            levels.append(level)
        db.add(TeamTrainingRequirement(
            team_id=team_id, course_key=key, level=level, level_order=levels.index(level) if level else 0,
            sort_order=position, source_designation=designation, required=required, created_at=now(),
            created_by_id=actor.id, version=1))
    set_setting(db, team_id, START_KEY, start_key, settings["rows"], actor)
    set_setting(db, team_id, EDITION_KEY, start.task_book_edition, settings["rows"], actor)


def has_task_book_tasks(reqs) -> bool:
    """Whether the list holds any built-in task row."""
    return any(r.course_key is not None and ITEMS_BY_KEY.get(r.course_key) is not None
               and ITEMS_BY_KEY[r.course_key].kind == "task" for r in reqs)


def add_task_book_tasks(db, team_id, reqs, actor) -> int:
    """Add the Task Book's task rows the list lacks, each after the courses
    of its level (a level the team renamed or removed comes back at the
    end). Returns how many were added; running it again adds none."""
    from app.models import TeamTrainingRequirement
    known = list(reqs)
    position = max((r.sort_order for r in known), default=-1) + 1
    added = 0
    for key, level, designation, required in TASK_BOOK_TASK_ROWS:
        if find_requirement(known, ("key", key), level) is not None:
            continue
        row = TeamTrainingRequirement(
            team_id=team_id, course_key=key, level=level, level_order=level_order_for(known, level),
            sort_order=position, source_designation=designation, required=required, created_at=now(),
            created_by_id=actor.id, version=1)
        db.add(row)
        known.append(row)
        position += 1
        added += 1
    return added


def apply_changes(row, values, fields) -> list:
    changed = [f for f in fields if f in values and getattr(row, f) != values[f]]
    for field in changed:
        setattr(row, field, values[field])
    return changed


def _touch_membership(membership, actor):
    from app.teams.members import bump_membership  # members.py imports access, which this module does not
    bump_membership(membership, actor)


def add_record(db, membership, ref, values, *, status, actor, at=None):
    """A new record on the member, moving the record's version. Staff add
    records as checked; the member and an import add them as reported."""
    from app.models import TeamTrainingRecord
    at = at or now()
    kind, value = ref
    record = TeamTrainingRecord(
        membership_id=membership.id, course_key=value if kind == "key" else None,
        course_id=value if kind == "own" else None, status=status, created_at=at, created_by_id=actor.id, version=1)
    if status == "checked":
        record.checked_at, record.checked_by_id = at, actor.id
    for field in RECORD_FIELDS:
        if field in values:
            setattr(record, field, values[field])
    db.add(record)
    _touch_membership(membership, actor)
    return record


def change_record(membership, record, values, actor) -> list:
    """Write the fields in `values` that differ; returns their names."""
    changed = apply_changes(record, values, RECORD_FIELDS)
    if changed:
        touch(record, actor)
        _touch_membership(membership, actor)
    return changed


def check_record(membership, record, actor) -> bool:
    """Mark a reported record checked. False when it already was."""
    if record.status == "checked":
        return False
    record.status = "checked"
    record.checked_at, record.checked_by_id = now(), actor.id
    touch(record, actor)
    _touch_membership(membership, actor)
    return True


# ========== HISTORY DETAILS ==========
# The course only: never a certificate number or a note.

def course_details(info: Optional[CourseInfo], ref, **extra) -> dict:
    kind, value = ref
    details = {"course": info.label if info else str(value)}
    details["course_key" if kind == "key" else "course_id"] = value
    details.update(extra)
    return details
