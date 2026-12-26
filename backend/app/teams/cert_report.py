"""Maine's annual CERT report (roadmap M4-7).

MEMA's CERT Guidebook, January 2025, "Local and County EMA Director & the CERT
Team Leader Responsibilities": "An Annual CERT Registration (Appendix D) and
Annual reports are due submitted to the State CERT Coordinator no later than
July 31st of each year." The report covers the previous 12 months' exercises
and deployments, training completed and scheduled for next year, and a roster
of current members with date of birth, address, certifications, unit and
duties. It also says "Maine Community Emergency Response Teams may include
CERT, ARES, RACES, and CART teams."
https://www.maine.gov/mema/sites/maine.gov.mema/files/inline-files/CERT%20Guidebook.doc

MEMA publishes no form for this part, so the layout is ECTLogger's own.

Everything is read from records that already exist: nothing is saved, edited or
sent, and the coordinator edits the spreadsheet. Who was there and for how long
comes from teams/hours.py, and what kind of activity it was from the monthly
report's default_row, so the figures agree with those pages. ECTLogger keeps no
date of birth, so that column is empty.
"""
import io
import json
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select

from app.models import (
    DrillPlan, TeamActivitySeries, TeamExercise, TeamLocation, TeamPlannedActivity, TeamTagBoard, TeamUnit,
)
from app.teams import exercises as E
from app.teams import hours as H
from app.teams import monthly_report as R
from app.teams import training as T
from app.teams.constants import PROGRAMS, TEAMMATE_STAGES
from app.teams.maintenance import local_day
from app.teams.members import _is_current, load_team_targets
from app.teams.people import display_callsign, display_name
from app.utils_csv import spreadsheet_cell

# The guidebook's kinds of team that constants.PROGRAMS has. It has no CART.
CERT_PROGRAMS = ("ares", "races", "cert")
MAINE = ("me", "maine")

EXERCISE, DEPLOYMENT, TRAINING, NET = "Exercise", "Deployment", "Training", "Net"
EMERGENCY_ROW, UNCLASSIFIED_ROW = "12", "15"
STAGE_LABELS = {"trainee": "Trainee", "active": "Active", "reserve": "Reserve"}
REPEAT_LABELS = {"weekly": "Every week", "two_weeks": "Every two weeks", "monthly": "Every month",
                 "quarterly": "Every three months", "yearly": "Every year"}

# (key, heading) of the download's Roster sheet. The keys go in the team history.
ROSTER_COLUMNS = (
    ("name", "Name"), ("callsign", "Callsign"), ("status", "Member status"), ("date_of_birth", "Date of birth"),
    ("address", "Street address"), ("town", "Town"), ("county", "County"),
    ("certifications", "Certifications"), ("unit", "Unit"), ("duties", "Duties"),
)
ADDRESS_FIELDS = ("address", "town", "county")


def applies(team) -> bool:
    """Whether the team has this report at all: a Maine team, not a section, with
    one of the programs the guidebook names. Who may read it is
    access.may_see_cert_report."""
    return (team.kind != "section" and (team.country or "").strip().upper() == "US"
            and (team.region or "").strip().casefold() in MAINE
            and bool(set(json.loads(team.programs)).intersection(CERT_PROGRAMS)))


# ========== THE TWO YEARS ==========

def periods(ending: date):
    """(first day, ending) of the 12 months reported, and (first, last) of the 12
    that follow. A 29 February with no match a year away becomes the 28th."""
    return (T.add_months(ending, -12) + timedelta(days=1), ending), (ending + timedelta(days=1), T.add_months(ending, 12))


# ========== ACTIVITIES ==========

def activity_type(row, kinds):
    """The type shown for an activity the monthly report would count in `row`,
    or None for one it leaves off."""
    if row == R.OFF_ROW:
        return None
    if row == EMERGENCY_ROW or "activation" in kinds:
        return DEPLOYMENT
    if row == R.NET_ROW:
        return NET
    if row == UNCLASSIFIED_ROW:
        return "Other"
    # "Training events" reads "Training", "Exercises" reads "Exercise".
    return R.CATEGORIES[row].removesuffix(" events").removesuffix("s")


def exercise_text(row):
    """What was recorded about an exercise, on one line."""
    if row is None:
        return ""
    parts = [E.TYPE_LABELS.get(row.exercise_type, ""), ", ".join(E.MODE_LABELS[mode] for mode in row.modes or ())]
    if row.messages_passed is not None:
        goal = f" of {row.message_goal}" if row.message_goal is not None else ""
        parts.append(f"{row.messages_passed}{goal} messages passed")
    elif row.message_goal is not None:
        parts.append(f"Message goal {row.message_goal}")
    if row.counts_as_exercise:
        parts.append("Counts as an exercise")
    return "; ".join(part for part in parts if part)


async def _activities(db, team_id, zone, first, last, instant):
    """(listed activities, net sessions, team minutes, entries with no time counted)."""
    found = await H.load_activities(db, team_id, zone, first, last, instant)
    board_ids = [board_id for a in found for board_id in a.board_ids]
    net_ids = [a.net_id for a in found if a.net_id is not None]
    boards = {board_id: (purposes, kind) for board_id, purposes, kind in await db.execute(
        select(TeamTagBoard.id, TeamTagBoard.purposes, TeamTagBoard.kind).where(TeamTagBoard.id.in_(board_ids)))}
    drills = set((await db.scalars(select(DrillPlan.net_id).where(DrillPlan.net_id.in_(net_ids)))).all())
    on_board, on_net = {}, {}
    for row in await db.scalars(select(TeamExercise).where(
            or_(TeamExercise.board_id.in_(board_ids), TeamExercise.net_id.in_(net_ids)))):
        if row.board_id is not None:
            on_board[row.board_id] = row
        else:
            on_net[row.net_id] = row

    listed, nets, minutes, unrecorded = [], 0, 0, set()
    for activity in found:
        own = [boards[board_id] for board_id in activity.board_ids if board_id in boards]
        purposes = R.recorded_purposes(activity, [purpose for held, _ in own for purpose in held or []])
        row, _ = R.default_row(activity, purposes, activity.net_id in drills)
        shown = activity_type(row, {kind for _, kind in own})
        if shown is None:
            continue
        nets += activity.net_id is not None and row in R.SESSION_ROWS
        spent = sum(person.minutes for person in activity.team)
        minutes += spent
        unrecorded.update((activity.key, entry["membership_id"], entry["reason"])
                          for entry in (*activity.missing, *activity.unresolved))
        if shown == NET:
            continue  # regular nets are counted, not listed
        detail = next((on_board[board_id] for board_id in activity.board_ids if board_id in on_board),
                      on_net.get(activity.net_id))
        listed.append(dict(key=activity.key, date=activity.day.isoformat(), name=activity.name, type=shown,
                           people=len(activity.team), person_hours=R.one_decimal(spent),
                           details=exercise_text(detail)))
    return listed, nets, minutes, len(unrecorded)


# ========== SCHEDULED TRAINING ==========

async def _scheduled(db, team_id, zone, first, last, infos):
    """Planned training on these days by the team's clock, less cancelled dates.
    A repeating series holds one date at a time, so its row says how often it repeats."""
    start, end = (datetime.combine(day, time(), ZoneInfo(zone)).astimezone(timezone.utc)
                  for day in (first, last + timedelta(days=1)))
    plan, series = TeamPlannedActivity, TeamActivitySeries
    rows = await db.execute(
        select(plan, series.repeat, TeamLocation.name)
        .outerjoin(series, (series.id == plan.series_id) & series.ended_at.is_(None))
        .outerjoin(TeamLocation, TeamLocation.id == plan.location_id)
        .where(plan.team_id == team_id, plan.cancelled_at.is_(None), plan.starts_at >= start, plan.starts_at < end)
        .order_by(plan.starts_at, plan.id))
    result = []
    for one, repeat, location in rows:
        session = one.training_session
        if "training" not in (one.purposes or []) and not session:
            continue
        refs = [T.ref_of(course) for course in (session or {}).get("courses", [])]
        result.append(dict(
            id=one.id, date=local_day(one.starts_at, zone).isoformat(), name=one.name,
            place=location or one.place_text or "",
            courses=", ".join(infos[ref].label for ref in refs if ref in infos),
            repeats=REPEAT_LABELS.get(repeat, "")))
    return result


# ========== ROSTER AND COMPLETED TRAINING ==========

def _is_course(ref, infos):
    return ref in infos and infos[ref].response["kind"] == "course"


def _certifications(records, level, license_class, infos, today):
    """Courses whose newest record has not expired, the Task Book level and the license."""
    held = {}
    for record in records:
        held.setdefault(T.course_ref(record), []).append(record)
    courses = []
    for ref, own in held.items():
        if not _is_course(ref, infos):
            continue
        ends = T.expires_on(T.newest(own), infos[ref].renewal_months)
        if ends is None or ends >= today:
            courses.append(infos[ref].label)
    courses.sort(key=str.casefold)
    if level:
        courses.append(f"Task Book: {level}")
    if license_class:
        courses.append(f"License: {license_class}")
    return "; ".join(courses)


def _completed(member, records, infos, first, last):
    """One line per course and day, checked when any record of it was checked."""
    lines = {}
    for record in records:
        ref = T.course_ref(record)
        if record.completed_on is None or not first <= record.completed_on <= last or not _is_course(ref, infos):
            continue
        line = lines.setdefault((ref, record.completed_on), dict(
            member, course=infos[ref].label, completed_on=record.completed_on.isoformat(), checked=False))
        line["checked"] = line["checked"] or record.status == "checked"
    return list(lines.values())


async def _people(db, team, infos, first, last, today, addresses):
    """(roster of current members, courses they completed in the period).
    Current means a teammate stage: trainee, active or reserve. addresses is
    True only for the download: the page never carries them."""
    current = [row for row in (await load_team_targets(db, team.id)).values() if row[0].stage in TEAMMATE_STAGES]
    member_ids = [row[0].id for row in current]
    units = dict((await db.execute(select(TeamUnit.id, TeamUnit.name).where(TeamUnit.team_id == team.id))).all())
    records = await T.records_for(db, member_ids)
    levels = {}
    if T.is_task_book(await T.training_settings(db, team.id)):
        levels = await T.level_records_for(db, member_ids)
    programs = set(json.loads(team.programs))
    team_unit = ", ".join(label for key, label in PROGRAMS.items() if key in CERT_PROGRAMS and key in programs)

    roster, completed = [], []
    for membership, user, profile, _, appointments, assignments, _ in current:
        member = dict(membership_id=membership.id, name=display_name(membership, user, profile) or "",
                      callsign=display_callsign(membership, user, profile) or "")
        own = records.get(membership.id, [])
        assigned = sorted((a for a in assignments if _is_current(a, today) and a.unit_id in units),
                          key=lambda a: (not a.is_primary, a.id))
        row = dict(
            member, status=STAGE_LABELS[membership.stage], date_of_birth="",
            certifications=_certifications(own, T.task_book_level(levels.get(membership.id, [])),
                                           profile.license_class if profile else None, infos, today),
            unit=", ".join(dict.fromkeys(units[a.unit_id] for a in assigned)) or team_unit,
            duties=", ".join(dict.fromkeys(a.title for a in appointments if _is_current(a, today))))
        if addresses:
            row.update({field: getattr(profile, field, None) or "" for field in ADDRESS_FIELDS})
        roster.append(row)
        completed += _completed(member, own, infos, first, last)

    def by_name(row):
        given, _, family = row["name"].rpartition(" ")
        return family.casefold(), given.casefold(), row["callsign"].casefold(), row["membership_id"]

    roster.sort(key=by_name)
    completed.sort(key=lambda row: (row["completed_on"], by_name(row), row["course"].casefold()))
    return roster, completed


# ========== THE REPORT ==========

async def build(db, team, zone, ending, instant, *, addresses=False):
    """The report for the 12 months ending on `ending`, as plain values. zone is
    the team's time zone name. The same number of queries whatever the size."""
    (first, last), (next_first, next_last) = periods(ending)
    infos = T.course_infos(await T.own_courses(db, team.id))
    activities, nets, minutes, unrecorded = await _activities(db, team.id, zone, first, last, instant)
    roster, completed = await _people(db, team, infos, first, last, local_day(instant, zone), addresses)
    scheduled = await _scheduled(db, team.id, zone, next_first, next_last, infos)
    count = lambda kind: sum(a["type"] == kind for a in activities)  # noqa: E731
    return dict(
        team_name=team.name, timezone=zone, ending=ending.isoformat(),
        first_day=first.isoformat(), last_day=last.isoformat(),
        next_first_day=next_first.isoformat(), next_last_day=next_last.isoformat(),
        summary=dict(members=len(roster), exercises=count(EXERCISE), deployments=count(DEPLOYMENT),
                     training_events=count(TRAINING), nets=nets, person_hours=R.one_decimal(minutes),
                     courses=len(completed)),
        unrecorded=unrecorded, activities=activities, completed=completed, scheduled=scheduled, roster=roster)


# ========== THE WORKBOOK ==========

def workbook(content) -> bytes:
    """The report as .xlsx: Summary, Activities, Training and Roster. content is
    build() with addresses."""
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Alignment, Font

    def cell(value):
        # A control character would stop the file being written. Removed first,
        # so it can't hide a formula start from the guard.
        if isinstance(value, str):
            value = ILLEGAL_CHARACTERS_RE.sub("", value)
        return spreadsheet_cell(value)

    book = Workbook()
    wrap, bold = Alignment(wrap_text=True, vertical="top"), Font(bold=True)

    def fill(sheet, table, widths, headings=()):
        for cells in table:
            sheet.append([cell(value) for value in cells])
        for line in sheet.iter_rows():
            for one in line:
                one.alignment = wrap
                if one.row in headings:
                    one.font = bold
        for letter, width in zip("ABCDEFGHIJ", widths):
            sheet.column_dimensions[letter].width = width

    summary = content["summary"]
    front = book.active
    front.title = "Summary"
    fill(front, [
        ["Annual CERT report"],
        ["Team", content["team_name"]],
        ["Period", f"{content['first_day']} to {content['last_day']}"],
        ["Current members", summary["members"]],
        ["Exercises", summary["exercises"]],
        ["Deployments", summary["deployments"]],
        ["Training events", summary["training_events"]],
        ["Nets", summary["nets"]],
        ["Person-hours", summary["person_hours"]],
        ["Courses completed", summary["courses"]],
    ], (24, 48), headings=(1,))

    sheet = book.create_sheet("Activities")
    fill(sheet, [["Date", "Activity", "Type", "People", "Person-hours", "Exercise details"], *(
        [a["date"], a["name"], a["type"], a["people"], a["person_hours"], a["details"]]
        for a in content["activities"])], (12, 40, 18, 9, 14, 48), headings=(1,))
    sheet.freeze_panes = "A2"

    done = [[row["name"], row["callsign"], row["course"], row["completed_on"], "Yes" if row["checked"] else "No"]
            for row in content["completed"]]
    planned = [[row["date"], row["name"], row["place"], row["courses"], row["repeats"]] for row in content["scheduled"]]
    table = [[f"Completed, {content['first_day']} to {content['last_day']}"],
             ["Name", "Callsign", "Course", "Date completed", "Checked by staff"], *done, [],
             [f"Scheduled, {content['next_first_day']} to {content['next_last_day']}"],
             ["Date", "Activity", "Place", "Courses taught", "Repeats"], *planned]
    second = len(done) + 4  # the Scheduled title's row
    fill(book.create_sheet("Training"), table, (28, 30, 44, 36, 20), headings=(1, 2, second, second + 1))

    sheet = book.create_sheet("Roster")
    fill(sheet, [[label for _, label in ROSTER_COLUMNS],
                 *([row[key] for key, _ in ROSTER_COLUMNS] for row in content["roster"])],
         (28, 12, 14, 14, 32, 18, 16, 60, 24, 24), headings=(1,))
    sheet.freeze_panes = "B2"
    sheet.page_setup.orientation = "landscape"

    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
