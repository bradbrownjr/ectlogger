"""Meetings and work sessions, and activities typed in afterward (M1A-9 and M1A part 5, TEAM-ACTIVATION-CALLOUTS.md
5.19 "Logging a meeting or work session").

A meeting is a board, so attendance is the same visits and events as on any
other. It is run live, or logged afterward as a board that is already closed.
A logged board keeps the meeting's own times and its opener is whoever typed
it in; logged_at says when.

"I was there" is a member's own entry on a closed board. It is pending, and
left out by tag_boards.COUNTED, until the keeper confirms it.

All writes run under the team lock in teams_core._team_for. The caller commits.
"""
from collections import defaultdict, deque
from datetime import timezone
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import func, insert, select

from app import schemas as S
from app.models import TeamMemberTag, TeamMemberTagEvent, TeamTagBoard
from app.teams import access as A
from app.teams import training_sessions
from app.teams import planned
from app.teams import tag_boards as boards
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.teams.members import check_version, now
from app.utils import qr_data_uri


# ========== QR CODE ==========

def board_code(access, board):
    if not A.may_show_tag_board_code(access, board):
        raise HTTPException(403, boards.DENIED)
    return code_for(board)


def code_for(board):
    """The address opens the board and nothing more: a tag always takes a tap.
    The caller has checked who is asking (a teammate, or a sign-in tablet)."""
    url = boards.activity_url(board.team_id, board.id)
    return dict(url=url, image=qr_data_uri(url))


# ========== STARTING POINT FOR A NEW MEETING ==========

async def options(db, access, name, kind="meeting", board=None):
    """board: the logged meeting somebody is adding people to."""
    listing = A.may_log_meeting(access) if board is None else A.may_add_attendees(access, board)
    if not (listing or (board is None and A.may_open_tag_board(access))):
        raise HTTPException(403, boards.DENIED)
    if name is None:
        # Most meetings are the same one again.
        name = await db.scalar(select(TeamTagBoard.name).where(
            TeamTagBoard.team_id == access.team_id, TeamTagBoard.kind == kind
        ).order_by(TeamTagBoard.opened_at.desc(), TeamTagBoard.id.desc()).limit(1)) or ""
    # Someone who only starts a meeting picks nobody, so the roster stays here.
    people = await boards._people(db, access) if listing else {}
    listed = {mid: identity for mid, (_, target, identity) in people.items() if A.may_be_attendee(target)}
    board = await boards.last_board_named(db, access, name) if name.strip() else None
    last = None
    if board is not None:
        came = set(await db.scalars(select(TeamMemberTag.membership_id).where(
            TeamMemberTag.board_id == board.id, TeamMemberTag.in_at.is_not(None), *boards.COUNTED)))
        last = dict(date=local_day(board.opened_at, access.team_timezone), ids=sorted(came & set(listed)),
                    location_id=board.location_id, place_text=board.place_text, purposes=board.purposes or [])
    return dict(name=name, timezone=access.team_timezone, last=last, people=sorted(
        listed.values(), key=lambda p: ((p["name"] or p["callsign"] or "").casefold(), p["membership_id"])))


# ========== VISITS TYPED IN AFTERWARD ==========

def _whole_visit(board, start, end, recorded):
    """Both times in UTC. They must touch the board's own, or the visit would
    move the activity to another day (hours.py)."""
    start, end = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
    if not start < end <= recorded:
        raise HTTPException(422, "The time out must be after the time in, and not in the future.")
    if start >= board.closed_at or end <= board.opened_at:
        raise HTTPException(422, "Enter times that overlap the activity's own.")
    return start, end


def past_visit(board, row, recorded):
    """Resolve blank attendance times and validate against the activity."""
    start, end = _whole_visit(board, row.in_at or board.opened_at, row.out_at or board.closed_at, recorded)
    return row.membership_id, start, end, row.travel_minutes


async def _add_visits(db, board, user, entries, channel, recorded, *, pending=False, note=None):
    """One arrival and one departure event for each entry of
    (membership id, time in, time out, travel minutes)."""
    last = dict((await db.execute(select(TeamMemberTag.membership_id, func.max(TeamMemberTag.ordinal)).where(
        TeamMemberTag.board_id == board.id).group_by(TeamMemberTag.membership_id))).all())
    return (await write_past_visits(db, user, [(board, entries, last)], channel, recorded,
                                    pending=pending, note=note))[0]


async def write_past_visits(db, user, groups, channel, recorded, *, pending=False, note=None):
    """Write closed visits and their events. Each group supplies the board,
    entries and previous ordinals, which an import can load together."""
    grouped_values = []
    for board, entries, last in groups:
        group = []
        for membership_id, start, end, travel in entries:
            start, end = _whole_visit(board, start, end, recorded)
            last[membership_id] = last.get(membership_id, 0) + 1
            group.append(dict(
                board_id=board.id, membership_id=membership_id, ordinal=last[membership_id], state="out",
                in_at=start, out_at=end, travel_minutes=travel, location_id=board.location_id,
                place_text=board.place_text, pending=pending))
        grouped_values.append(group)
    values = [entry for group in grouped_values for entry in group]
    if not values:
        return grouped_values
    board_ids = {value["board_id"] for value in values}
    scoped = TeamMemberTag.board_id.in_(board_ids)
    visits = await _insert_past_records(db, TeamMemberTag, values, scoped)
    fields = ("board_id", "membership_id", "ordinal")
    by_visit = {tuple(getattr(visit, field) for field in fields): visit for visit in visits}
    grouped_visits = [
        [by_visit[tuple(value[field] for field in fields)] for value in group] for group in grouped_values
    ]
    events = []
    for visit in (visit for group in grouped_visits for visit in group):
        for kind, at in (("in", visit.in_at), ("out", visit.out_at)):
            arrived = kind == "in"
            events.append(dict(
                board_id=visit.board_id, member_tag_id=visit.id, kind=kind, at=at, recorded_at=recorded,
                recorded_by_id=user.id, channel=channel, note=note if arrived else None,
                travel_minutes=visit.travel_minutes if arrived else None))
    await db.execute(insert(TeamMemberTagEvent).execution_options(render_nulls=True), events)
    return grouped_visits


async def _add_people(db, access, board, user, data, recorded):
    """The attendees and guests of a logged meeting. Times left out are the meeting's."""
    ids = [row.membership_id for row in data.attendees]
    people = await boards._people(db, access, ids)
    if set(ids) - people.keys() or not all(A.may_be_attendee(target) for _, target, _ in people.values()):
        raise HTTPException(422, "Choose teammates or guests on this team.")
    already = set(await db.scalars(select(TeamMemberTag.membership_id).where(
        TeamMemberTag.board_id == board.id, TeamMemberTag.membership_id.in_(ids),
        TeamMemberTag.voided_at.is_(None))))
    if already:
        names = ", ".join(_label(people[mid][2]) for mid in sorted(already))
        raise HTTPException(409, f"Already listed: {names}.")

    def entry(membership_id, row):
        return membership_id, row.in_at or board.opened_at, row.out_at or board.closed_at, row.travel_minutes

    entries = [entry(row.membership_id, row) for row in data.attendees]
    for row in data.guests:
        entries.append(entry((await boards.new_guest(db, board, user, row)).id, row))
    await _add_visits(db, board, user, entries, data.channel, recorded)
    return len(entries)


def _label(identity):
    return identity["name"] or identity["callsign"] or f"Member #{identity['membership_id']}"


# ========== LOG A MEETING ==========

def past_window(data, recorded):
    start, end = data.starts_at.astimezone(timezone.utc), data.ends_at.astimezone(timezone.utc)
    if start >= end:
        raise HTTPException(422, "The end must be later than the start.")
    if end > recorded:
        raise HTTPException(422, "This isn't over yet. To take attendance now, use Start an activity.")
    return start, end


async def _past_board_fields(db, access, user, data, recorded):
    if not A.may_log_meeting(access):
        raise HTTPException(403, boards.DENIED)
    start, end = past_window(data, recorded)
    if data.place is not None:
        fields = await boards.meeting_fields(db, access, data)
    else:
        fields = dict(location_id=None, place_text=None, purposes=data.purposes, notes=data.notes or None)
    fields["purposes"] = fields["purposes"] or boards.STARTING_PURPOSES.get(data.kind, [])
    return dict(
        team_id=access.team_id, name=data.name, opened_at=start, closed_at=end, logged_at=recorded,
        opened_by_id=user.id, keeper_id=user.id, closed_by_id=user.id,
        is_meeting=data.kind in S.MEETING_KINDS, kind=data.kind, check_minutes=0, **fields)


async def _insert_past_records(db, model, values, scope):
    """Insert as a batch and get the generated IDs. The team write lock also
    covers the range read on databases without bulk INSERT RETURNING."""
    statement = insert(model).execution_options(render_nulls=True)
    if db.get_bind().dialect.insert_executemany_returning:
        return list(await db.scalars(statement.returning(model), values))
    previous = await db.scalar(select(func.max(model.id)).where(scope))
    await db.execute(statement, values)
    return list(await db.scalars(select(model).where(scope, model.id > (previous or 0))))


async def write_past_boards(db, access, user, activities, recorded):
    """The CSV writer supplies the activity fields together, without guests,
    planned-activity links or history per board."""
    values = [await _past_board_fields(db, access, user, data, recorded) for data in activities]
    if not values:
        return []
    saved = await _insert_past_records(db, TeamTagBoard, values, TeamTagBoard.team_id == access.team_id)
    # The database can return rows in any order. Identical boards are paired
    # in ID order, so each file key still gets its own board.
    fields = ("name", "kind", "opened_at", "closed_at", "location_id", "place_text", "notes")
    by_fields = defaultdict(deque)
    for board in sorted(saved, key=lambda item: item.id):
        key = (*[getattr(board, field) for field in fields], tuple(board.purposes))
        by_fields[key].append(board)
    return [by_fields[(*[value[field] for field in fields], tuple(value["purposes"]))].popleft() for value in values]


async def log_meeting(db, access, user, data):
    """Log a closed board and its visits, including any hand-entered guests."""
    recorded = now()
    fields = await _past_board_fields(db, access, user, data, recorded)
    plan = await planned.get_plan(db, access.team_id, data.planned_id) if data.planned_id is not None else None
    fields["training_session"] = await training_sessions.fields(
        db, access, fields["purposes"], data, plan.training_session if plan else None)
    board = TeamTagBoard(**fields)
    db.add(board)
    await db.flush()
    if data.planned_id is not None:
        await planned.recorded_as(db, access, data.planned_id, board)
    count = await _add_people(db, access, board, user, data, recorded)
    record_team_history(db, board.team_id, "team.meeting_logged", user, details={
        "board_id": board.id, "people": count, "kind": board.kind})
    return board


async def add_attendees(db, access, board, user, data):
    if not A.may_add_attendees(access, board):
        raise HTTPException(403, boards.DENIED)
    if not data.attendees and not data.guests:
        raise HTTPException(422, "Choose at least one person.")
    count = await _add_people(db, access, board, user, data, now())
    record_team_history(db, board.team_id, "team.meeting_attendees_added", user, details={
        "board_id": board.id, "people": count})
    await db.flush()


async def edit_meeting(db, access, board, user, data):
    if not A.may_edit_meeting(access, board):
        raise HTTPException(403, boards.DENIED)
    board.training_session = await training_sessions.fields(db, access, data.purposes, data, board.training_session)
    board.purposes = data.purposes
    if "notes" in data.model_fields_set and (data.notes or None) != board.notes:
        board.notes = data.notes or None
        board.notes_version += 1
    record_team_history(db, board.team_id, "team.meeting_details_changed", user, details={"board_id": board.id})
    await db.flush()


# ========== LEAVING A MEETING ==========

def _leave(visit, at):
    visit.state = "out"
    visit.out_at = at
    visit.version += 1


async def tag_out_attendee(db, access, board, user, member_tag_id, data):
    """Now, in person, recorded as the viewer's. There is nothing else to send."""
    own = await boards.own_tag(db, access, board)
    if not A.may_tag_out_attendees(access, board, own):
        raise HTTPException(403, boards.DENIED)
    visit = await boards._existing(db, board, member_tag_id)
    person = await boards._person(db, access, visit.membership_id)
    if visit.voided_at is not None or visit.state != "in":
        raise HTTPException(409, "This tag cannot make that change.")
    if not A.may_tag_out_attendee(access, board, person[1], visit, own):
        raise HTTPException(403, boards.DENIED)
    check_version(visit, data.version)
    recorded = now()
    _leave(visit, recorded)
    return await boards._record(db, access, board, person, visit, user, SimpleNamespace(channel="in_person"),
                                "out", recorded, recorded, None)


async def everyone_out(db, access, board, user, data):
    """One ordinary departure for each person who is in. Someone en route never
    arrived, so they stay for the close to list."""
    if not A.may_tag_everyone_out(access, board):
        raise HTTPException(403, boards.DENIED)
    recorded = now()
    at = (data.at or recorded).astimezone(timezone.utc)
    if at > recorded:
        raise HTTPException(422, "Enter times in order, up to now.")
    visits = (await db.scalars(select(TeamMemberTag).where(
        TeamMemberTag.board_id == board.id, TeamMemberTag.state == "in",
        TeamMemberTag.voided_at.is_(None)).order_by(TeamMemberTag.id))).all()
    if not visits:
        raise HTTPException(409, "No one is tagged in.")
    late = [visit.membership_id for visit in visits if visit.in_at > at]
    if late:
        people = await boards._people(db, access, late)
        names = ", ".join(_label(people[mid][2]) for mid in late)
        raise HTTPException(422, f"Tagged in after that time: {names}.")
    for visit in visits:
        _leave(visit, at)
        db.add(TeamMemberTagEvent(board_id=board.id, member_tag_id=visit.id, kind="out", at=at, recorded_at=recorded,
                                  recorded_by_id=user.id, channel="in_person"))
    record_team_history(db, board.team_id, "team.meeting_everyone_out", user, details={
        "board_id": board.id, "people": len(visits)})
    await db.flush()


# ========== "I WAS THERE" ==========

async def claim(db, access, board, user, data):
    own = await boards.own_tag(db, access, board)
    if not A.may_claim_attendance(access, board, own):
        if own.listed:
            raise HTTPException(409, "You're already listed here.")
        raise HTTPException(403, boards.DENIED)
    visit, = await _add_visits(db, board, user, [(access.membership_id, data.in_at, data.out_at, data.travel_minutes)],
                               "self", now(), pending=True, note=data.note)
    person = await boards._person(db, access, access.membership_id)
    rows, _ = await boards._rows(db, access, board, [visit], {access.membership_id: person}, single=True)
    return rows[0]


async def confirm(db, access, board, user, member_tag_id, data):
    # Refuse before looking up any people's records for a header-only viewer.
    if not A.may_assist_tags(access, board):
        raise HTTPException(403, boards.DENIED)
    visit = await boards._existing(db, board, member_tag_id)
    person = await boards._person(db, access, visit.membership_id)
    if not A.may_assist_tags(access, board, person[1]):
        raise HTTPException(403, boards.DENIED)
    if not A.may_confirm_attendance(access, board, person[1], visit):
        raise HTTPException(409, "This entry is not waiting to be confirmed.")
    check_version(visit, data.version)
    visit.pending = False
    visit.version += 1
    recorded = now()
    record_team_history(db, board.team_id, "team.attendance_confirmed", user, person[0], {
        "board_id": board.id, "member_tag_id": visit.id})
    # Written by the board: confirming a record is not contact with the person.
    return await boards._record(db, access, board, person, visit, user, SimpleNamespace(channel="board"),
                                "confirmed", recorded, recorded, None)
