"""Grouped attendance CSVs. The meeting writer supplies closed boards and visits."""
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from hashlib import sha256
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete, func, insert, or_, select, union_all, update

from app import schemas as S
from app.models import (
    TeamActivityFile, TeamCallout, TeamExercise, TeamExternalKey, TeamImportRow, TeamMemberTag, TeamMemberTagEvent,
    TeamMonthlySubmission, TeamOpenAction, TeamPlannedActivity, TeamSectionMeetingCounty, TeamServiceRequest, TeamTagBoard,
    TeamTagBoardExport,
)
from app.teams import access as A, meetings as M, tag_boards as boards
from app.teams.imports import rows as R
from app.teams.imports.equipment import _csv, _dependency, _issue
from app.teams.imports.targets import TARGETS as MEMBER_TARGETS, TEMPLATE_MARKER, Target, label_for
from app.teams.imports.templates import TEMPLATE_VERSION
from app.teams.members import now

KIND = "past_activities"
KEY_KIND = "activity"
record_column = TeamImportRow.record_id
CONFLICT_SUBJECT = "activity or roster"
SKIP_UNDECIDED = True
CORRECT = "This differs from what the team already has. Correct it on the activity's page."
KINDS = ("meeting", "work_session", "drill", "activation")
PURPOSES = {
    "business_meeting": "Business meeting", "training": "Training", "exercise": "Exercise",
    "equipment_maintenance": "Equipment maintenance", "public_service": "Public service",
    "community_service": "Community service", "emergency": "Emergency", "skywarn": "SKYWARN",
    "other": "Other",
}
TARGETS = {target.key: target for target in (
    Target("key", "Activity key", "key", None),
    Target("name", "Activity name", "text", None, aliases=("Name",)),
    Target("kind", "Kind", "choice", None, choices=KINDS,
           choice_labels=("Meeting", "Work session", "Drill", "Activation")),
    Target("date", "Date", "date", None),
    Target("start", "Start", "text", None),
    Target("end", "End", "text", None),
    Target("place", "Place", "text", None),
    Target("purposes", "Purposes", "text", None),
    Target("member_key", "Member key", "text", None),
    Target("callsign", "Callsign", "text", None),
    Target("in_at", "Time in", "text", None),
    Target("out_at", "Time out", "text", None),
    Target("travel_minutes", "Travel minutes", "text", None),
    Target("note", "Note", "text", None, aliases=("Notes",)),
    MEMBER_TARGETS["ignore"],
)}
ACTIVITY_FIELDS = ("name", "kind", "date", "start", "end", "place", "purposes", "note")
REQUIRED = ACTIVITY_FIELDS[:5]
# The board's own visits and events are checked against the import's snapshot.
# These are all the other incoming board relationships in the models.
BOARD_REFERENCES = (
    TeamActivityFile, TeamCallout, TeamExercise, TeamOpenAction, TeamPlannedActivity, TeamServiceRequest, TeamTagBoardExport,
)


@dataclass
class State:
    access: A.TeamAccess
    zone: ZoneInfo
    instant: datetime
    submitted: set
    people: dict
    callsigns: dict
    members: dict
    keys: dict
    boards: dict
    unkeyed: dict
    visits: dict
    targets = TARGETS


async def load_state(db, team_id, namespace, access):
    people = await boards._people(db, access)
    callsigns = defaultdict(list)
    for mid, (_, _, identity) in people.items():
        if identity["callsign"]:
            callsigns[identity["callsign"].casefold()].append(mid)
    keys, members = {}, {}
    for kind, key, ident in await db.execute(select(
            TeamExternalKey.kind, TeamExternalKey.key, TeamExternalKey.record_id
    ).where(TeamExternalKey.team_id == team_id, TeamExternalKey.namespace == namespace,
            TeamExternalKey.kind.in_((KEY_KIND, R.KEY_KIND)))):
        if kind == KEY_KIND:
            keys[key] = ident
        elif ident in people:
            members[key] = ident

    # An activity with a key from another source is held as a possible
    # duplicate too: this file can't match it by key.
    activities, unkeyed, keyed_ids = {}, defaultdict(list), set(keys.values())
    for board in await db.scalars(select(TeamTagBoard).where(TeamTagBoard.team_id == team_id).order_by(TeamTagBoard.id)):
        activities[board.id] = board
        if board.id not in keyed_ids:
            unkeyed[board.opened_at, board.name.casefold()].append(board.id)
    visits = defaultdict(list)
    if keys:
        for visit in await db.scalars(select(TeamMemberTag).join(TeamTagBoard).where(
                TeamTagBoard.team_id == team_id, TeamTagBoard.id.in_(set(keys.values()))).order_by(TeamMemberTag.id)):
            visits[visit.board_id].append(visit)
    submitted = set(await db.scalars(select(TeamMonthlySubmission.month).where(
        TeamMonthlySubmission.team_id == team_id, TeamMonthlySubmission.reopened_at.is_(None))))
    return State(access, ZoneInfo(access.team_timezone), now(), submitted, people, callsigns, members,
                 keys, activities, unkeyed, visits)


# ========== PREVIEW ==========

def _message(result, text, column=""):
    result.messages.append({"column": column, "text": text})


def _clock(value):
    if not re.fullmatch(r"[0-9]{1,2}:[0-9]{2}", value):
        raise ValueError
    return time(*map(int, value.split(":")))


def _instant(wall, zone):
    """Use the same offset adjustment as the hand form. A missing hour fails
    the round trip at a spring clock change."""
    wall_utc = wall.replace(tzinfo=timezone.utc)
    candidate = wall_utc
    for _ in range(3):
        displayed = candidate.astimezone(zone).replace(tzinfo=None)
        if displayed == wall:
            return candidate
        candidate += wall - displayed
    raise ValueError


def _person_time(value, start, end, side, zone):
    """During the activity if possible, otherwise nearest its start or end."""
    if not value:
        return None
    clock = _clock(value)
    days = [datetime.combine(start.date() + timedelta(days=offset), clock) for offset in (-1, 0, 1, 2)]
    anchor = start if side == "in_at" else end
    during = next((day for day in days if start <= day <= end), None)
    return _instant(during or min(days, key=lambda day: abs(day - anchor)), zone)


@dataclass
class Line:
    number: int
    read: R.ReadRow
    result: R.RowResult
    decision: str | None
    invalid_activity: bool = False


def _read(number, cells, decision, _, problem, *, headers, mapping, state):
    read = R.read_row(cells, headers, mapping, state)
    result = R.RowResult("create", key_value=read.key_value, not_imported=read.not_imported)
    line = Line(number, read, result, decision)
    if problem:
        _issue(result, "", problem)
        return line
    for issue in read.errors:
        _issue(result, issue["column"], issue["text"])
    if read.errors:
        line.invalid_activity = True
    if not read.key_value and not read.errors:
        _issue(result, mapping.key_column or "Activity key", "Enter an activity key.")
    return line


def _activity_values(lines, columns):
    """Normalize the shared fields and name the first contradictory pair in each column."""
    values, origins, conflicts = {}, {}, {}
    invalid = any(line.invalid_activity for line in lines)
    for line in lines:
        for field in ACTIVITY_FIELDS:
            value = line.read.values.get(field)
            if value is None:
                continue
            try:
                if field in ("start", "end"):
                    value = _clock(value)
                if field == "purposes":
                    chosen = {piece.strip().casefold() for piece in value.split(";") if piece.strip()}
                    if not chosen <= {label.casefold() for label in PURPOSES.values()}:
                        raise ValueError("Choose listed purposes, separated by semicolons.")
                    value = [code for code, label in PURPOSES.items() if label.casefold() in chosen]
            except ValueError as exc:
                message = str(exc) if field == "purposes" else "Enter a 24-hour time like 18:30."
                _issue(line.result, columns[field], message)
                invalid = True
                continue
            if field not in values:
                values[field], origins[field] = value, line.number
            elif value != values[field] and field not in conflicts:
                conflicts[field] = f"Rows {origins[field]} and {line.number} give different values for this activity."
    problems = {field: "Enter this value on a row for this activity." for field in REQUIRED if field not in values}
    problems.update(conflicts)
    if invalid:
        problems["key"] = "A row for this activity has an unreadable activity field."
    return values, problems


def _activity_data(values, state, problems):
    day, opens, closes = (values[field] for field in ("date", "start", "end"))
    wall, utc = {}, {}
    for field, clock, next_day in (("start", opens, False), ("end", closes, closes < opens)):
        try:
            wall[field] = datetime.combine(day + timedelta(days=next_day), clock)
            utc[field] = _instant(wall[field], state.zone)
        except (ValueError, OverflowError):
            problems[field] = "Enter a valid date and time in the team's time zone."
    if problems:
        return
    try:
        data = S.PastActivityFields(
            name=values["name"], kind=values["kind"], purposes=values.get("purposes", []),
            place={"place_text": values["place"]} if "place" in values else None, notes=values.get("note"),
            starts_at=utc["start"], ends_at=utc["end"])
        M.past_window(data, state.instant)
    except ValidationError as exc:
        field = exc.errors(include_input=False)[0]["loc"][0]
        problems[field] = "Enter up to 200 characters."
        return
    except HTTPException as exc:
        problems["end"] = exc.detail
        return
    return data, wall["start"], wall["end"]


def _find_person(line, columns, state):
    values, result = line.read.values, line.result
    member_key, callsign = values.get("member_key"), values.get("callsign")
    if member_key:
        member_id = state.members.get(member_key)
        if member_id is None:
            _dependency(result, columns["member_key"], "Member key was not found. Import the members file first.",
                        member_key, "member")
            return
    else:
        matches = state.callsigns.get(callsign.casefold(), []) if callsign else []
        if len(matches) != 1:
            message = ("More than one person has this callsign. Enter a member key." if matches
                       else "Enter a member key or a callsign that belongs to someone on this team.")
            _issue(result, columns["callsign"], message)
            return
        member_id = matches[0]
        _message(result, "Matched by callsign", columns["callsign"])
    _, target, identity = state.people[member_id]
    if not A.may_be_attendee(target):
        _issue(result, columns["member_key" if member_key else "callsign"], "Choose a teammate or guest on this team.")
        return
    result.membership_id = member_id
    return identity


def _visit(line, columns, state, window, board):
    identity = _find_person(line, columns, state)
    if identity is None:
        return
    values, result = line.read.values, line.result
    times = {}
    for field in ("in_at", "out_at"):
        try:
            times[field] = _person_time(values.get(field), *window, field, state.zone)
        except (ValueError, OverflowError):
            _issue(result, columns[field], "Enter a valid 24-hour time in the team's time zone.")
    travel = values.get("travel_minutes")
    if travel is not None and not re.fullmatch(r"[0-9]+", travel):
        _issue(result, columns["travel_minutes"], "Enter a whole number of travel minutes, zero or more.")
    if result.outcome == "error":
        return
    try:
        person = S.MeetingAttendee(membership_id=result.membership_id, **times,
                                   travel_minutes=int(travel) if travel is not None else None)
        result.apply["entry"] = M.past_visit(board, person, state.instant)
        result.apply["identity"] = identity
    except ValidationError:
        _issue(result, columns["travel_minutes"], "Enter travel minutes from 0 to 2147483647.")
    except HTTPException as exc:
        _issue(result, columns["out_at"], exc.detail)


def _no_overlaps(lines, column):
    by_person = defaultdict(list)
    for line in lines:
        if "entry" in line.result.apply:
            by_person[line.result.membership_id].append(line)
    for visits in by_person.values():
        last = None
        for line in sorted(visits, key=lambda row: row.result.apply["entry"][1:3]):
            start, end = line.result.apply["entry"][1:3]
            if last and start < last.result.apply["entry"][2]:
                first, second = sorted((last.number, line.number))
                message = f"This person's visits overlap in rows {first} and {second}."
                _issue(line.result, column, message)
                if last.result.outcome != "error":
                    _issue(last.result, column, message)
            if not last or end > last.result.apply["entry"][2]:
                last = line


def _board_matches(board, data, values):
    if (board.name, board.kind, board.opened_at, board.closed_at) != (
            data.name, data.kind, data.starts_at, data.ends_at):
        return False
    # No place on the activity is not a difference: the team's record settings
    # remove it some days after the close (retention._clear_tag_whereabouts).
    if "place" in values and (board.location_id is not None or board.place_text not in (None, values["place"])):
        return False
    if "purposes" in values:
        purposes = data.purposes or boards.STARTING_PURPOSES.get(data.kind, [])
        if set(purposes) != set(board.purposes or []):
            return False
    return "note" not in values or board.notes == data.notes


# The daily retention pass empties these on any activity closed long enough ago,
# when the team has set a number of days. That is not somebody's change. Nobody can edit
# a closed activity's place, and an edited visit gets a new version and an event.
CLEARED_BY_RETENTION = {"place_text", "location_id", "task_label", "expected_in_at"}


# report_version already protects edits. Keep signatures from before revision 0071 valid.
REPORT_ADDITIONS = {"written_on", "completed_by", "position", "objectives", "not_met_reason", "other"}


def _snapshot(record):
    # Course and trainer details were never in the attendance import. Keep
    # old signatures valid and let reversal detach any later training credit.
    return [getattr(record, column.key) for column in record.__table__.columns
            if column.key not in CLEARED_BY_RETENTION and column.key != "training_session"
            and not (isinstance(record, TeamTagBoard) and column.key in REPORT_ADDITIONS)]


def _signature(*values):
    return sha256(json.dumps(values, default=str, sort_keys=True).encode()).hexdigest()


def _items(result, data, values, zone, board):
    _, start, end, travel = result.apply["entry"]
    identity = result.apply["identity"]
    preview = {**values, "kind": label_for(TARGETS["kind"], data.kind),
               "purposes": "; ".join(PURPOSES[p] for p in data.purposes or boards.STARTING_PURPOSES.get(data.kind, [])),
               "person": " · ".join(part for part in (identity["name"], identity["callsign"]) if part),
               "start": f"{values['start']:%H:%M}", "end": f"{values['end']:%H:%M}",
               "in_at": f"{start.astimezone(zone):%Y-%m-%d %H:%M}",
               "out_at": f"{end.astimezone(zone):%Y-%m-%d %H:%M}", "travel_minutes": travel}
    if result.outcome == "unchanged" and board.place_text is None:
        preview["place"] = None  # removed under the team's record settings
    for field in (*ACTIVITY_FIELDS, "person", "in_at", "out_at", "travel_minutes"):
        value = preview.get(field)
        if value is not None:
            same = result.outcome == "unchanged"
            result.items.append(dict(field=field, label=TARGETS[field].label if field != "person" else "Person",
                                     current=value if same else None, new=value, action="same" if same else "set",
                                     applied=result.outcome in ("create", "update")))


def _preview_group(key, lines, columns, state):
    values, problems = _activity_values(lines, columns)
    activity = _activity_data(values, state, problems) if not problems else None
    if activity is None:
        for line in lines:
            for field, message in problems.items():
                _issue(line.result, columns[field], message)
        return
    data, start, end = activity

    board = state.boards.get(state.keys.get(key))
    previous = state.visits[board.id] if board else []
    if key in state.keys and (not board or not A.may_add_attendees(state.access, board)
                              or not _board_matches(board, data, values)):
        for line in lines:
            _issue(line.result, columns["key"], CORRECT)
        return

    by_person = defaultdict(list)
    for visit in previous:
        if visit.voided_at is None:
            by_person[visit.membership_id].append(visit)
    for line in lines:
        if line.decision == "skip":
            line.result.outcome = "skip"
        elif line.result.outcome != "error":
            _visit(line, columns, state, (start, end), board or SimpleNamespace(
                opened_at=data.starts_at, closed_at=data.ends_at))
    _no_overlaps(lines, columns["in_at"])

    duplicates = state.unkeyed.get((data.starts_at, data.name.casefold()), []) if not board else []
    second = any(line.decision == "second" for line in lines)
    accepted = set()
    writes = 0
    for line in lines:
        result = line.result
        if duplicates and result.outcome == "skip":
            result.preview_context["duplicate"] = True
        if result.outcome in ("error", "skip"):
            continue
        member_id, arrived, left, travel = result.apply["entry"]
        existing = by_person[member_id]
        if existing:
            if not any(not visit.pending and (visit.in_at, visit.out_at) == (arrived, left)
                       and (travel is None or visit.travel_minutes == travel) for visit in existing):
                _issue(result, columns["member_key"], CORRECT)
                continue
            result.outcome = "unchanged"
        elif duplicates and not second:
            result.outcome = "review"
            _message(result, "An activity with this name and start is already on the team. This one is skipped unless you import it as a second activity.")
        else:
            writes += 1
            result.outcome = "update" if board else "create"
        if duplicates:
            result.preview_context["duplicate"] = True
        if result.outcome != "review":
            accepted.add(member_id)
        result.record_id = board.id if board else None
        result.record_created_at = board.logged_at.isoformat() if board else None
        result.apply["data"] = data
        _items(result, data, values, state.zone, board)
    if writes > S.MAX_MEETING_ATTENDEES:
        for line in lines:
            if line.result.outcome in ("create", "update"):
                _issue(line.result, columns["key"], f"Choose up to {S.MAX_MEETING_ATTENDEES} visits per activity in one import.")
        accepted = {line.result.membership_id for line in lines if line.result.outcome == "unchanged"}

    # Hours uses the earlier of the board's start and its first counted arrival.
    # An added early arrival can move an existing activity into another month.
    before = min([data.starts_at, *(visit.in_at for visit in previous
                                   if visit.in_at is not None and visit.voided_at is None and not visit.pending)])
    after = min([before, *(line.result.apply["entry"][1] for line in lines
                          if line.result.outcome in ("create", "update", "review"))])
    reporting_starts = (before, after) if board else (after,)
    touched = {point.astimezone(state.zone).date().isoformat()[:7] for point in reporting_starts}
    submitted = sorted(touched & state.submitted)
    token = _signature(state.zone.key, data.starts_at, data.ends_at, _snapshot(board) if board else None,
                       [_snapshot(v) for v in previous], duplicates, submitted)
    people = len(accepted)
    for line in lines:
        result = line.result
        if submitted:
            result.preview_context["submitted_months"] = submitted
        if result.outcome in ("create", "update", "unchanged", "review"):
            result.preview_context["token"] = _signature(token, result.apply["identity"], result.apply["entry"])
        _message(result, f"{people} {'person' if people == 1 else 'people'} from this file at this activity.")


def evaluate_rows(inputs, headers, mapping, state):
    columns = {target: header for header, target in mapping.columns.items()}
    columns = {field: columns.get(field, target.label) for field, target in TARGETS.items()}
    lines = [_read(*row, headers=headers, mapping=mapping, state=state) for row in inputs]
    groups = defaultdict(list)
    for line, (_, _, _, _, problem) in zip(lines, inputs):
        if line.result.key_value and not problem:
            groups[line.result.key_value].append(line)
    for key, group in groups.items():
        _preview_group(key, group, columns, state)
    return [line.result for line in lines]


def decide(row, data, state):
    if data.match_membership_id is not None:
        raise HTTPException(422, "Choose the person by their member key or callsign in the file.")
    duplicate = json.loads(row.changes or "{}").get("context", {}).get("duplicate")
    row.decision = "second" if duplicate and data.decision == "accept" else data.decision


def spread_decision(batch, row, rows):
    if not json.loads(row.changes or "{}").get("context", {}).get("duplicate"):
        return
    for other in rows:
        if other.key_value == row.key_value and json.loads(other.changes or "{}").get("context", {}).get("duplicate"):
            other.decision = row.decision


def preview_detail(rows, state):
    return dict(timezone=state.zone.key, submitted_months=sorted({
        month for row in rows
        for month in json.loads(row.changes or "{}").get("context", {}).get("submitted_months", [])
    }))


# ========== WRITES AND REVERSAL ==========

async def _events(db, board_ids):
    """A visit can be referenced by an event through either of its foreign keys."""
    visit_boards = select(TeamMemberTag.id, TeamMemberTag.board_id).where(
        TeamMemberTag.board_id.in_(board_ids)).subquery()
    grouped = defaultdict(list)
    for event, visit_board_id in await db.execute(select(TeamMemberTagEvent, visit_boards.c.board_id).outerjoin(
            visit_boards, TeamMemberTagEvent.member_tag_id == visit_boards.c.id).where(
        or_(TeamMemberTagEvent.board_id.in_(board_ids), visit_boards.c.board_id.is_not(None))
    ).order_by(TeamMemberTagEvent.id)):
        grouped[event.board_id].append(event)
        if visit_board_id is not None and visit_board_id != event.board_id:
            grouped[visit_board_id].append(event)
    return grouped


def _activity_signature(board, visits, events):
    return _signature(_snapshot(board), [_snapshot(v) for v in visits], [_snapshot(e) for e in events])


async def write_grouped(db, team, batch, pairs, state, actor):
    """All groups passed preview revalidation under the team write lock.
    Flush the boards, visits and events together inside the same transaction."""
    groups, pending = defaultdict(list), []
    for row, result in pairs:
        if result.outcome == "unchanged":
            row.outcome, row.changes = "unchanged", '{"applied": {}}'
        else:
            groups[result.key_value].append((row, result))
    to_create = {key: entries[0][1].apply["data"] for key, entries in groups.items()
                 if entries[0][1].outcome == "create"}
    created_boards = await M.write_past_boards(db, state.access, actor, to_create.values(), state.instant)
    new = dict(zip(to_create, created_boards))
    if new:
        await db.execute(insert(TeamExternalKey), [
            dict(team_id=team.id, namespace=batch.namespace, kind=KEY_KIND, key=key,
                 record_id=board.id, batch_id=batch.id, created_at=state.instant) for key, board in new.items()
        ])
    for key, entries in groups.items():
        board = new.get(key)
        if board is None:
            board = state.boards[entries[0][1].record_id]
        ordinals = {}
        for visit in state.visits[board.id]:
            ordinals[visit.membership_id] = max(visit.ordinal, ordinals.get(visit.membership_id, 0))
        pending.append((board, [r.apply["entry"] for _, r in entries], ordinals))
    visits = await M.write_past_visits(db, actor, pending, "paper", state.instant)
    events = await _events(db, [board.id for board, _, _ in pending]) if pending else {}
    for (key, entries), (board, _, _), created in zip(groups.items(), pending, visits):
        snapshot = _activity_signature(board, state.visits[board.id] + created, events[board.id])
        for index, ((row, result), visit) in enumerate(zip(entries, created)):
            row.record_id = board.id
            row.outcome = "created" if key in new else "updated"
            changes = {"applied": {item["field"]: [None, item["new"]] for item in result.items}, "visit": visit.id}
            if index == 0:
                changes["snapshot"] = snapshot
            row.changes = json.dumps(changes, default=str)


async def reverse_grouped(db, team, batch, rows, state):
    groups = defaultdict(list)
    for row in rows:
        if row.outcome in ("created", "updated"):
            groups[row.record_id].append(row)
    if not groups:
        return
    referenced = set(await db.scalars(union_all(*[
        select(model.board_id).where(model.board_id.in_(groups)) for model in BOARD_REFERENCES
    ])))
    extra_keys = set(await db.scalars(select(TeamExternalKey.record_id).where(
        TeamExternalKey.team_id == team.id, TeamExternalKey.kind == KEY_KIND,
        TeamExternalKey.record_id.in_(groups),
    ).group_by(TeamExternalKey.record_id).having(func.count() > 1)))
    # Submitted reports link to the activities in their frozen figures.
    submitted_boards = set()
    for snapshot in await db.scalars(select(TeamMonthlySubmission.snapshot).where(
            TeamMonthlySubmission.team_id == team.id)):
        submitted_boards.update(board_id for activity in snapshot.get("activities", ())
                                for board_id in activity.get("board_ids", ()))
    events = await _events(db, groups)
    removed_boards, removed_visits = [], []
    for board_id, entries in groups.items():
        first = entries[0]
        board = state.boards.get(board_id)
        changes = [json.loads(row.changes) for row in entries]
        if board_id in submitted_boards:
            reason = "A submitted monthly report includes this activity."
        elif board_id in referenced or board_id in extra_keys:
            reason = "This activity has a linked record, file or export."
        elif (board is None or state.keys.get(first.key_value) != board_id
              or changes[0]["snapshot"] != _activity_signature(board, state.visits[board_id], events[board_id])):
            reason = "This activity or its attendance changed after the import."
        else:
            reason = None
            if first.outcome == "created":
                removed_boards.append(board_id)
            else:
                removed_visits.extend(change["visit"] for change in changes)
        for row in entries:
            row.outcome = "kept" if reason else "reversed"
            if reason:
                row.messages = json.dumps([{"column": "", "text": reason}])
    if removed_visits:
        await db.execute(delete(TeamMemberTagEvent).where(TeamMemberTagEvent.member_tag_id.in_(removed_visits)))
        await db.execute(delete(TeamMemberTag).where(TeamMemberTag.id.in_(removed_visits)))
    if removed_boards:
        # SQLite does not enforce ON DELETE SET NULL. Keep the credit and its description.
        from app.models import TeamTrainingRecord
        await db.execute(update(TeamTrainingRecord).where(
            TeamTrainingRecord.session_board_id.in_(removed_boards)).values(session_board_id=None))
        await db.execute(delete(TeamExternalKey).where(TeamExternalKey.team_id == team.id,
                         TeamExternalKey.kind == KEY_KIND, TeamExternalKey.record_id.in_(removed_boards)))
        await db.execute(delete(TeamMemberTagEvent).where(TeamMemberTagEvent.board_id.in_(removed_boards)))
        await db.execute(delete(TeamMemberTag).where(TeamMemberTag.board_id.in_(removed_boards)))
        await db.execute(delete(TeamSectionMeetingCounty).where(TeamSectionMeetingCounty.board_id.in_(removed_boards)))
        await db.execute(delete(TeamTagBoard).where(TeamTagBoard.team_id == team.id,
                         TeamTagBoard.id.in_(removed_boards)))


# ========== DOWNLOADS ==========

EXAMPLES = (
    dict(key="activity-001", name="Example radio drill", kind="Drill", date="2025-04-06", start="18:00", end="20:00",
         place="Example community center", purposes="Exercise; Training", member_key="example-001"),
    dict(key="activity-001", member_key="example-002", in_at="18:30", travel_minutes=20),
    dict(key="activity-002", name="Example equipment work session", kind="Work session", date="2025-04-20",
         start="09:00", end="11:00", purposes="Equipment maintenance", member_key="example-001"),
)


def template_csv(state, example):
    targets = [t for t in state.targets.values() if t.kind != "ignore"]
    rows = [[f"{TEMPLATE_MARKER} {KIND} {TEMPLATE_VERSION}"], [t.label for t in targets]]
    if example:
        rows.extend([row.get(t.key, "") for t in targets] for row in EXAMPLES)
    return _csv(rows)


def reference_keys_csv(state):
    keys = {ident: key for key, ident in state.keys.items()}
    rows = [["Activity key", "Activity name", "Kind", "Date", "Start"]]
    for board in state.boards.values():
        if board.closed_at is not None:
            start = board.opened_at.astimezone(state.zone)
            kind = label_for(TARGETS["kind"], board.kind) if board.kind else ""
            rows.append([keys.get(board.id, ""), board.name, kind, start.date().isoformat(), start.strftime("%H:%M")])
    return _csv(rows), len(rows) - 1
