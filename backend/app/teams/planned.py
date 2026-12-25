"""Activities planned ahead (Brad, 2026-12-23): a meeting, work session, drill
or activation with a date, that may repeat.

A plan is a row of its own and never a TeamTagBoard, so it can't be taken for
an open activity in hours, reports, overdue checks or on a tablet. A person
presses Start; nothing starts by itself. Starting opens a board through
tag_boards.open_board, and the plan's address and QR code lead there.

A series lists one date at a time. roll() makes the next once the last has
been started, cancelled or has passed. It runs after each write, when the list
is read, and before the emails (planned_emails.py), so a team nobody looks at
still gets its reminder.

All writes run under the team lock in teams_core._team_for. The caller commits.
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import exists, or_, select

from app import schemas as S
from app.config import settings
from app.models import TeamActivitySeries, TeamPlannedActivity, TeamTagBoard
from app.teams import access as A
from app.teams import exercises
from app.teams import planned_answers as answers
from app.teams import training_sessions
from app.teams import tag_boards as boards
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.teams.members import check_version, now
from app.utils import qr_data_uri

DENIED = boards.DENIED
OVER = "That time has passed. For an activity that already happened, use Add a past activity."
# How long a date nobody started stays listed for those who can record it.
KEEP_PAST = timedelta(days=30)
FURTHEST = timedelta(days=3 * 366)
# People may have read a plan by now, so a change to it is emailed.
KNOWN_AFTER = timedelta(hours=1)
WEEKS = {"weekly": 1, "two_weeks": 2}
MONTHS = {"monthly": 1, "quarterly": 3, "yearly": 12}


# ========== REPEATING DATES ==========

def is_last_of_month(day):
    """The last Thursday, for a Thursday."""
    return (day + timedelta(days=7)).month != day.month


def nth_for(repeat, day, last=False):
    """The series' nth for a first date. A 5th one is the last: most months have only four."""
    if repeat in WEEKS:
        return None
    if last and not is_last_of_month(day):
        raise HTTPException(422, "That date is not the last one of its month.")
    nth = (day.day - 1) // 7 + 1
    return -1 if last or nth == 5 else nth


def date_after(repeat, nth, day):
    """The date that follows `day` in a series."""
    if repeat in WEEKS:
        return day + timedelta(weeks=WEEKS[repeat])
    months = day.year * 12 + day.month - 1 + MONTHS[repeat]
    first = date(months // 12, months % 12 + 1, 1)
    found = first + timedelta(days=(day.weekday() - first.weekday()) % 7 + 7 * ((nth if nth > 0 else 4) - 1))
    # From the 4th to the 5th, in a month that has one.
    return found + timedelta(days=7) if nth == -1 and not is_last_of_month(found) else found


def _instant(day, clock, zone):
    return datetime.combine(day, time.fromisoformat(clock), tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)


# ========== THE NEXT DATE OF EACH SERIES ==========

def _without_a_next(team_id, instant):
    """The team's series with no date still to come."""
    plan = TeamPlannedActivity
    return select(TeamActivitySeries).where(
        TeamActivitySeries.team_id == team_id, TeamActivitySeries.ended_at.is_(None),
        ~exists().where(plan.series_id == TeamActivitySeries.id, plan.board_id.is_(None),
                        plan.cancelled_at.is_(None), plan.ends_at > instant)).order_by(TeamActivitySeries.id)


async def needs_roll(db, team_id):
    return await db.scalar(_without_a_next(team_id, now()).limit(1)) is not None


async def roll(db, access):
    """access: anything with the team's team_id and team_timezone."""
    instant = now()
    for series in (await db.scalars(_without_a_next(access.team_id, instant))).all():
        # Dates that went by while nobody looked are passed over, not listed one by one.
        while True:
            series.last_on = date_after(series.repeat, series.nth, series.last_on)
            starts = _instant(series.last_on, series.start_time, access.team_timezone)
            if starts > instant:
                break
        plan = TeamPlannedActivity(
            team_id=series.team_id, series_id=series.id, regular_on=series.last_on, kind=series.kind, name=series.name,
            starts_at=starts, ends_at=starts + timedelta(minutes=series.minutes), location_id=series.location_id,
            place_text=series.place_text, purposes=series.purposes, details=series.details, ask_answers=series.ask_answers,
            on_section_calendar=series.on_section_calendar, training_session=series.training_session,
            created_by_id=series.created_by_id, created_at=instant)
        db.add(plan)
        await db.flush()
        await exercises.copy_to_next(db, plan)
    await db.flush()


# ========== READS ==========

async def get_plan(db, team_id, planned_id):
    plan = await db.scalar(select(TeamPlannedActivity).where(
        TeamPlannedActivity.team_id == team_id, TeamPlannedActivity.id == planned_id))
    if plan is None:
        raise HTTPException(404, "Planned activity not found.")
    return plan


def _actions(access, plan, past):
    waiting = plan.board_id is None and plan.cancelled_at is None
    change = waiting and A.may_change_planned_activity(access, plan)
    return dict(
        start=not past and A.may_start_planned_activity(access, plan), change=change, cancel=change and not past,
        restore=(plan.cancelled_at is not None and not past and A.may_change_planned_activity(access, plan)),
        remove=change and past, record=waiting and past and A.may_log_meeting(access),
        answer=waiting and not past and A.may_answer_planned_activity(access, plan),
        code=A.may_show_planned_code(access, plan))


async def responses(db, access, plans, *, may_share=None):
    if may_share is None:
        may_share = await A.may_share_planned_on_section_calendar(db, access)
    instant = now()
    zone = ZoneInfo(access.team_timezone)
    labels = await boards._labels(db, {plan.created_by_id for plan in plans})
    places = await boards._places(db, access.team_id) if any(plan.location_id for plan in plans) else {}
    ids = {plan.series_id for plan in plans} - {None}
    series = {row.id: row for row in await db.scalars(select(TeamActivitySeries).where(
        TeamActivitySeries.id.in_(ids), TeamActivitySeries.ended_at.is_(None)))} if ids else {}
    said = await answers.summaries(db, access, plans)
    results = []
    sessions = await training_sessions.sessions(db, access, plans)
    for plan in plans:
        past = plan.ends_at <= instant
        repeats = series.get(plan.series_id)
        results.append(dict(
            id=plan.id, version=plan.version, kind=plan.kind, name=plan.name, starts_at=plan.starts_at.astimezone(zone),
            ends_at=plan.ends_at.astimezone(zone), timezone=access.team_timezone,
            place=plan.place_text or places.get(plan.location_id), location_id=plan.location_id,
            place_text=plan.place_text, purposes=plan.purposes or [], details=plan.details,
            repeat=repeats.repeat if repeats else None, repeat_from=plan.regular_on,
            repeat_last=bool(repeats and repeats.nth == -1), cancelled=plan.cancelled_at is not None, past=past,
            planned_by=labels.get(plan.created_by_id), board_id=plan.board_id, ask_answers=plan.ask_answers, **said[plan.id],
            on_section_calendar=plan.on_section_calendar, training_session=sessions.get(plan.id),
            actions=dict(_actions(access, plan, past), share_on_section_calendar=may_share)))
    return results


async def list_plans(db, access):
    """What is coming, soonest first, with a cancelled date until it has passed.
    One that passed without being started is listed for whoever can record or
    remove it."""
    plan = TeamPlannedActivity
    instant = now()
    rows = (await db.scalars(select(plan).where(
        plan.team_id == access.team_id, plan.board_id.is_(None),
        or_(plan.ends_at > instant, plan.cancelled_at.is_(None) & (plan.ends_at > instant - KEEP_PAST)))
        .order_by(plan.starts_at, plan.id))).all()
    may_share = await A.may_share_planned_on_section_calendar(db, access)
    found = [row for row in await responses(db, access, rows, may_share=may_share)
             if not row["past"] or row["actions"]["record"] or row["actions"]["remove"]]
    return dict(planned=found, actions={"plan": A.may_plan_activity(access),
                                         "share_on_section_calendar": may_share})


async def detail(db, access, plan):
    """For the plan's own page, which a printed QR code opens. The code from
    one date of a series works at every later one."""
    result = (await responses(db, access, [plan]))[0]
    same = [TeamPlannedActivity.id == plan.id]
    if plan.series_id is not None:
        same = [TeamPlannedActivity.series_id == plan.series_id]
    open_board = await db.scalar(
        select(TeamTagBoard.id).join(TeamPlannedActivity, TeamPlannedActivity.board_id == TeamTagBoard.id)
        .where(*same, TeamTagBoard.closed_at.is_(None))
        .order_by((TeamPlannedActivity.id == plan.id).desc(), TeamTagBoard.id.desc()).limit(1))
    following = None
    if plan.series_id is not None and (plan.board_id is not None or plan.cancelled_at is not None or result["past"]):
        following = await db.scalar(select(TeamPlannedActivity).where(
            *same, TeamPlannedActivity.id != plan.id, TeamPlannedActivity.board_id.is_(None),
            TeamPlannedActivity.cancelled_at.is_(None), TeamPlannedActivity.ends_at > now())
            .order_by(TeamPlannedActivity.starts_at).limit(1))
    people, unanswered = await answers.who(db, access, plan)
    zone = ZoneInfo(access.team_timezone)
    return dict(result, people=people, unanswered=unanswered, open_board_id=open_board, last=await _last_like(db, access, plan),
                next=following and dict(id=following.id, starts_at=following.starts_at.astimezone(zone)))


async def _last_like(db, access, plan):
    """The newest closed activity of this name, or else of this kind."""
    rows = (await db.execute(select(TeamTagBoard.id, TeamTagBoard.name, TeamTagBoard.kind, TeamTagBoard.opened_at).where(
        TeamTagBoard.team_id == access.team_id, TeamTagBoard.closed_at.is_not(None))
        .order_by(TeamTagBoard.opened_at.desc(), TeamTagBoard.id.desc()))).all()
    wanted = plan.name.strip().casefold()
    found = (next((row for row in rows if row.name.strip().casefold() == wanted), None)
             or next((row for row in rows if row.kind == plan.kind), None))
    return found and dict(id=found.id, name=found.name, kind=found.kind, date=local_day(found.opened_at, access.team_timezone))


def code(access, plan):
    """The address opens the plan, then the activity once it has started."""
    if not A.may_show_planned_code(access, plan):
        raise HTTPException(403, DENIED)
    url = f"{settings.frontend_url.rstrip('/')}/teams/{plan.team_id}/activities/planned/{plan.id}"
    return dict(url=url, image=qr_data_uri(url))


# ========== PLANNING AND CHANGING ==========

async def _fields(db, access, data, current=None):
    share = data.on_section_calendar
    if current is not None and "on_section_calendar" not in data.model_fields_set:
        share = current.on_section_calendar
    elif share and not await A.may_share_planned_on_section_calendar(db, access):
        raise HTTPException(403, DENIED)
    location = data.place.location_id if data.place else None
    await boards._check_location(db, access, location, current.location_id if current else None)
    starts, ends = data.starts_at.astimezone(timezone.utc), data.ends_at.astimezone(timezone.utc)
    if ends <= now():
        raise HTTPException(422, OVER)
    if starts > now() + FURTHEST:
        raise HTTPException(422, "Choose a date within the next 3 years.")
    session = await training_sessions.fields(db, access, data.purposes, data, current.training_session if current else None)
    return dict(training_session=session, kind=data.kind, name=data.name, starts_at=starts, ends_at=ends, location_id=location,
                place_text=data.place.place_text if data.place else None, purposes=data.purposes,
                details=data.details or None, ask_answers=data.ask_answers, on_section_calendar=share)


def _repeat_fields(access, fields, data):
    """A series' own columns. Its clock time and length come from this date."""
    local = fields["starts_at"].astimezone(ZoneInfo(access.team_timezone))
    return dict(
        {key: value for key, value in fields.items() if key not in ("starts_at", "ends_at")},
        repeat=data.repeat, nth=nth_for(data.repeat, local.date(), data.repeat_last), last_on=local.date(),
        start_time=local.strftime("%H:%M"),
        minutes=int((fields["ends_at"] - fields["starts_at"]).total_seconds() // 60))


async def _new_series(db, access, user_id, fields, data):
    series = TeamActivitySeries(team_id=access.team_id, created_by_id=user_id, **_repeat_fields(access, fields, data))
    db.add(series)
    await db.flush()
    return series


async def plan_activity(db, access, user, data):
    if not A.may_plan_activity(access):
        raise HTTPException(403, DENIED)
    fields = await _fields(db, access, data)
    series = await _new_series(db, access, user.id, fields, data) if data.repeat else None
    plan = TeamPlannedActivity(
        team_id=access.team_id, series_id=series.id if series else None, created_by_id=user.id, created_at=now(),
        regular_on=local_day(fields["starts_at"], access.team_timezone), **fields)
    db.add(plan)
    await db.flush()
    record_team_history(db, access.team_id, "team.activity_planned", user, details={
        "planned_id": plan.id, "kind": plan.kind, "name": plan.name, "repeat": data.repeat,
        **({"on_section_calendar": True} if plan.on_section_calendar else {})})
    return plan


def _known(plan):
    return plan.reminded_at is not None or plan.asked_at is not None or now() - plan.created_at >= KNOWN_AFTER


def _note_change(plan, start, place):
    """After its fields changed: what to email the team, from what they last
    knew. Moved back before that goes out, there is nothing to say."""
    if plan.starts_at != start and _known(plan):
        told = plan.moved_from or start
        plan.moved_from = told if told != plan.starts_at else None
        if plan.notice != "restored":
            plan.notice = "moved" if plan.moved_from else None
    if (plan.location_id, plan.place_text) != place and plan.notice is None and (plan.reminded_at or plan.asked_at):
        plan.notice = "place"
    plan.notice_at = now() if plan.notice else None


def _check_waiting(plan):
    if plan.board_id is not None:
        raise HTTPException(409, "This has already been started. Change it on its own page.")
    if plan.cancelled_at is not None:
        raise HTTPException(409, "This date is cancelled. Put it back first.")


async def _series_of(db, plan):
    series = await db.get(TeamActivitySeries, plan.series_id) if plan.series_id is not None else None
    return series if series is not None and series.ended_at is None else None


async def _later_dates(db, plan):
    """Other dates of the series still to come. Usually none: two are listed
    only after a cancelled one was put back."""
    return (await db.scalars(select(TeamPlannedActivity).where(
        TeamPlannedActivity.series_id == plan.series_id, TeamPlannedActivity.id != plan.id,
        TeamPlannedActivity.board_id.is_(None), TeamPlannedActivity.cancelled_at.is_(None),
        TeamPlannedActivity.starts_at > plan.starts_at))).all()


async def change_plan(db, access, plan, user, data):
    if not A.may_change_planned_activity(access, plan):
        raise HTTPException(403, DENIED)
    _check_waiting(plan)
    check_version(plan, data.version)
    fields = await _fields(db, access, data, plan)
    series = await _series_of(db, plan)
    everything = data.scope == "all" or series is None
    series_fields = fields
    if series is not None and "on_section_calendar" not in data.model_fields_set:
        # An older client can edit this date and the pattern without changing
        # either opt-in, even when this date had its own setting.
        series_fields = dict(fields, on_section_calendar=series.on_section_calendar)
    if series is not None and "training_session" not in data.model_fields_set and "training" in data.purposes:
        series_fields = dict(series_fields, training_session=series.training_session)
    share = fields["on_section_calendar"]
    share_changed = share != plan.on_section_calendar or (
        everything and series is not None and data.repeat is not None
        and series_fields["on_section_calendar"] != series.on_section_calendar)
    if everything:
        if series is not None:
            # Made again from the new pattern when this one is done.
            for other in await _later_dates(db, plan):
                await answers.drop_plan(db, other)
        # The pattern is counted from this date now.
        plan.regular_on = local_day(fields["starts_at"], access.team_timezone)
        if not data.repeat:
            if series is not None:
                series.ended_at = now()
            plan.series_id = None
        elif series is None:
            plan.series_id = (await _new_series(db, access, plan.created_by_id, fields, data)).id
        else:
            # A new series row, so an earlier date never clashes with one of the old pattern.
            series.ended_at = now()
            plan.series_id = (await _new_series(db, access, series.created_by_id, series_fields, data)).id
    start, place = plan.starts_at, (plan.location_id, plan.place_text)
    for key, value in fields.items():
        setattr(plan, key, value)
    _note_change(plan, start, place)
    plan.version += 1
    record_team_history(db, plan.team_id, "team.planned_activity_changed", user, details={
        "planned_id": plan.id, "name": plan.name, "all": bool(everything and data.repeat),
        **({"on_section_calendar": share} if share_changed else {})})
    await db.flush()


async def cancel_plan(db, access, plan, user, data):
    if not A.may_change_planned_activity(access, plan):
        raise HTTPException(403, DENIED)
    _check_waiting(plan)
    check_version(plan, data.version)
    if plan.ends_at <= now():
        raise HTTPException(409, "This date has passed.")
    series = await _series_of(db, plan)
    everything = data.scope == "all" and series is not None
    dates = [plan]
    if everything:
        series.ended_at = now()
        dates += await _later_dates(db, plan)
    # Cancelled again before the email that it was back on: nothing new to say.
    plan.notice = None if plan.notice == "restored" or not _known(plan) else "cancelled"
    plan.notice_at = now() if plan.notice else None
    for item in dates:
        item.cancelled_at, item.cancelled_by_id = now(), user.id
        item.version += 1
    record_team_history(db, plan.team_id, "team.planned_activity_cancelled", user, details={
        "planned_id": plan.id, "name": plan.name, "all": everything})
    await db.flush()


async def restore_plan(db, access, plan, user, data):
    """Put back one cancelled date. A series that was ended stays ended."""
    if not A.may_change_planned_activity(access, plan):
        raise HTTPException(403, DENIED)
    check_version(plan, data.version)
    if plan.cancelled_at is None or plan.ends_at <= now():
        raise HTTPException(409, "Only a cancelled date that hasn't passed can be put back.")
    if plan.notice == "cancelled":  # not sent yet
        plan.notice = "moved" if plan.moved_from else None
    elif _known(plan):
        plan.notice = "restored"
    plan.notice_at = now() if plan.notice else None
    plan.cancelled_at = plan.cancelled_by_id = None
    plan.version += 1
    record_team_history(db, plan.team_id, "team.planned_activity_restored", user, details={
        "planned_id": plan.id, "name": plan.name})
    await db.flush()


async def remove_plan(db, access, plan, user, version):
    """Take a date that passed off the list. One still to come is cancelled instead, so people see it."""
    if not A.may_change_planned_activity(access, plan):
        raise HTTPException(403, DENIED)
    _check_waiting(plan)
    check_version(plan, version)
    if plan.ends_at > now():
        raise HTTPException(409, "This date hasn't passed. Cancel it instead.")
    record_team_history(db, plan.team_id, "team.planned_activity_removed", user, details={
        "planned_id": plan.id, "name": plan.name})
    await answers.drop_plan(db, plan)
    await db.flush()


# ========== STARTING ==========

async def start_plan(db, access, plan, user, seen_open_ids):
    """(the board, whether this opened it). Two people pressing Start get the same activity."""
    if not (A.may_see_planned_activity(access, plan) and A.may_open_tag_board(access)):
        raise HTTPException(403, DENIED)
    if plan.board_id is not None:
        return await boards.get_board(db, plan.team_id, plan.board_id), False
    _check_waiting(plan)
    if plan.ends_at <= now():
        raise HTTPException(409, OVER)
    # Its fields were checked when it was planned, by somebody who may have
    # been allowed to choose a place this person can't.
    data = S.TeamTagBoardOpen.model_construct(
        name=plan.name, kind=plan.kind, is_meeting=plan.kind in S.MEETING_KINDS, seen_open_ids=seen_open_ids)
    board = await boards.open_board(db, access, user, data, plan=plan)
    plan.board_id = board.id
    plan.version += 1
    await exercises.move_to_board(db, plan, board.id)
    await db.flush()
    return board, True


async def recorded_as(db, access, planned_id, board):
    """A past activity typed in from a date nobody started here."""
    plan = await get_plan(db, access.team_id, planned_id)
    _check_waiting(plan)
    plan.board_id = board.id
    plan.version += 1
    await exercises.move_to_board(db, plan, board.id)
    await db.flush()
