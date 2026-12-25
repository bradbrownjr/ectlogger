"""A team's exercises for a calendar year, by the team's own clock (M1C-7).

An exercise is any of these, less anything cancelled or on a demo net:
- a planned date or started activity whose kind is Drill, whose purposes
  include Exercise, or that somebody marked "Counts as an exercise" (Field Day)
- a net linked to the team that has a drill plan

A net and an activity linked to it are one exercise. A date that passed without
being started, and a net archived without ever opening, are not exercises.

What an exercise adds (TeamExercise) is one row on the date, activity or net.
It moves from a planned date to its activity, and the next date of a series
starts with a copy that leaves out the result.

"Took part" is a confirmed arrival on the activity's board, as for training
credit and section meetings, or for its net a member's own check-in, matched by
the same rules as their hours (hours.py::Roster.match).

A section reads its counties' lines through county_line, which drops every
link, name of a person and list of who was there.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, case, func, or_, select, type_coerce

from app import schemas as S
from app.models import (
    CheckIn, DrillPlan, Form, Net, NetStatus, Team, TeamExercise, TeamMemberTag, TeamOpenAction,
    TeamPlannedActivity, TeamPolicySetting, TeamSectionLink, TeamTagBoard, TrafficTestCategory,
)
from app.services.demo_nets import not_on_demo_net, real_nets
from app.teams import access as A
from app.teams import activity_records, county_sheets, hours, tag_boards
from app.teams.activity_records import REPORT_FIELDS
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.teams.policy import EXERCISE_GOAL_KEYS, settings_dict

SHARE = "section_share.exercises"
TEAM_GOAL, MEMBER_GOAL = EXERCISE_GOAL_KEYS
CHANGED = "Somebody changed the exercise details. Open them again to see the changes."

STATUS_LABELS = {"planned": "Planned", "started": "In progress", "finished": "Finished"}
TYPE_LABELS = {"seminar": "Seminar", "workshop": "Workshop", "tabletop": "Tabletop", "game": "Game", "drill": "Drill",
               "functional": "Functional", "full-scale": "Full-scale"}
MODE_LABELS = {"at_table": "At a table", "from_home": "On the air from home", "deployed": "Deployed"}


def says_exercise(activity):
    """Its kind or purposes already say it is one."""
    return activity.kind == "drill" or "exercise" in (activity.purposes or ())


async def _settings(db, team_ids):
    rows = defaultdict(list)
    for setting in await db.scalars(select(TeamPolicySetting).where(
            TeamPolicySetting.team_id.in_(team_ids),
            TeamPolicySetting.key.in_(("timezone", SHARE, *EXERCISE_GOAL_KEYS)))):
        rows[setting.team_id].append(setting)
    return {team_id: settings_dict(rows[team_id]) for team_id in team_ids}


# ========== WHAT AN EXERCISE ADDS ==========

async def _target(db, access, kind, target_id):
    """The date, activity or net a row belongs to, for someone who may edit it."""
    if kind == "net":
        query = select(Net).join(DrillPlan, DrillPlan.net_id == Net.id).where(
            Net.id == target_id, Net.team_id == access.team_id, Net.status != NetStatus.CANCELLED, not_on_demo_net(Net.id))
    elif kind == "board":
        query = select(TeamTagBoard).where(
            TeamTagBoard.id == target_id, TeamTagBoard.team_id == access.team_id, not_on_demo_net(TeamTagBoard.net_id))
    else:
        query = select(TeamPlannedActivity).where(
            TeamPlannedActivity.id == target_id, TeamPlannedActivity.team_id == access.team_id,
            TeamPlannedActivity.board_id.is_(None), TeamPlannedActivity.cancelled_at.is_(None))
    target = await db.scalar(query)
    if target is None:
        raise HTTPException(404, "Exercise not found.")
    if not A.may_edit_exercise(access, kind, target):
        raise HTTPException(403, tag_boards.DENIED)
    return target


async def _row(db, kind, target_id):
    return await db.scalar(select(TeamExercise).where(getattr(TeamExercise, f"{kind}_id") == target_id))


async def details(db, access, kind, target_id):
    """What the dialog opens with."""
    target = await _target(db, access, kind, target_id)
    row = await _row(db, kind, target_id)
    net_id = target.id if kind == "net" else target.net_id if kind == "board" else None
    if net_id is not None and await db.scalar(select(Net.id).where(
            Net.id == net_id, Net.team_id == access.team_id, Net.status != NetStatus.CANCELLED)) is None:
        net_id = None
    # Entered on the net before it was linked to this activity. The page shows
    # them on the activity's line, so saving starts from them.
    shown = row or (await _row(db, "net", net_id) if net_id is not None else None)
    may_mark = kind != "net" and not says_exercise(target)
    # One filed form per message, drill plan or not.
    filed = await db.scalar(select(func.count(Form.id)).where(
        Form.net_id == net_id, Form.test_category == TrafficTestCategory.DRILL)) if net_id is not None else None
    return S.ExerciseEditor(
        exercise_type=shown.exercise_type if shown else None, modes=(shown.modes or []) if shown else [],
        message_goal=shown.message_goal if shown else None, messages_passed=shown.messages_passed if shown else None,
        counts_as_exercise=bool(may_mark and row and row.counts_as_exercise), version=row.version if row else 0,
        may_mark=may_mark, filed_messages=filed)


async def save_details(db, access, user, kind, target_id, data):
    """Runs under the team lock (teams_core._team_for). The caller commits."""
    target = await _target(db, access, kind, target_id)
    if data.counts_as_exercise and (kind == "net" or says_exercise(target)):
        raise HTTPException(422, "This is already an exercise.")
    row = await _row(db, kind, target_id)
    if data.version != (row.version if row else 0):
        raise HTTPException(409, CHANGED)
    if row is None:
        row = TeamExercise(**{f"{kind}_id": target_id}, version=0)
        db.add(row)
    for key, value in data.model_dump(exclude={"version", "modes"}).items():
        setattr(row, key, value)
    row.modes = list(dict.fromkeys(data.modes)) or None
    row.version += 1
    record_team_history(db, access.team_id, "team.exercise_saved", user, details={"kind": kind, "id": target_id, "name": target.name})
    await db.flush()


async def move_to_board(db, plan, board_id):
    """A planned date was started, or recorded afterward."""
    row = await _row(db, "planned", plan.id)
    if row is not None:
        row.planned_id, row.board_id = None, board_id


async def copy_to_next(db, plan):
    """The next date of a series starts from the one before it, without its result."""
    before = await db.scalar(select(TeamPlannedActivity).where(
        TeamPlannedActivity.series_id == plan.series_id, TeamPlannedActivity.id != plan.id)
        .order_by(TeamPlannedActivity.regular_on.desc(), TeamPlannedActivity.id.desc()).limit(1))
    if before is None:
        return
    row = await (_row(db, "planned", before.id) if before.board_id is None else _row(db, "board", before.board_id))
    if row is not None:
        db.add(TeamExercise(planned_id=plan.id, exercise_type=row.exercise_type, modes=row.modes,
                            message_goal=row.message_goal, counts_as_exercise=row.counts_as_exercise, version=1))


# ========== WHAT THE YEAR HOLDS ==========

@dataclass
class Exercise:
    """One exercise, with who was there by membership id. counted: the
    members among them (_as_member). A guest took part, and has no yearly count."""
    row: Any
    kind: str
    status: str
    starts_at: datetime
    details: TeamExercise | None
    people: set = field(default_factory=set)
    counted: set = field(default_factory=set)
    report_written: bool | None = None
    to_fix: int = 0


def _year_bounds(year, zones):
    """The span that covers this year in every team's time zone. Each row is
    then checked against its own team's clock."""
    edges = [[datetime(y, 1, 1, tzinfo=ZoneInfo(zone)).astimezone(timezone.utc) for zone in set(zones.values())]
             for y in (year, year + 1)]
    return min(edges[0]), max(edges[1])


async def _sources(db, zones, year):
    """(nets by id, boards, planned dates), including both halves of a net and
    board whose dates fall on either side of New Year."""
    start, end = _year_bounds(year, zones)
    board, plan = TeamTagBoard, TeamPlannedActivity
    # One the scheduler archived unattended has neither a start nor a close.
    ran = func.coalesce(Net.started_at, Net.closed_at)
    net_at = case((Net.status.in_(hours.ENDED_NET), ran), else_=func.coalesce(
        Net.started_at, Net.scheduled_start_time, case((Net.status.in_(hours.OPEN_NET), Net.created_at))))
    board_in_range = and_(board.opened_at >= start, board.opened_at < end)
    board_nets = select(board.net_id).where(board.team_id.in_(zones), board_in_range, board.net_id.is_not(None))
    nets = {row.id: row for row in await db.execute(
        select(Net.id, Net.team_id, Net.name, Net.status, type_coerce(net_at, Net.started_at.type).label("starts_at"),
               DrillPlan.id.is_not(None).label("has_plan"), TeamExercise)
        .outerjoin(DrillPlan, DrillPlan.net_id == Net.id).outerjoin(TeamExercise, TeamExercise.net_id == Net.id)
        .where(Net.team_id.in_(zones), Net.status != NetStatus.CANCELLED, real_nets(),
               or_(and_(net_at >= start, net_at < end, DrillPlan.id.is_not(None)), Net.id.in_(board_nets))))}
    boards = (await db.execute(
        select(board.id, board.team_id, board.name, board.kind, board.purposes, board.net_id, board.opened_at,
               board.closed_at, board.keeper_id, *(getattr(board, key) for key in REPORT_FIELDS), TeamExercise)
        .outerjoin(TeamExercise, TeamExercise.board_id == board.id)
        .where(board.team_id.in_(zones), or_(board_in_range, board.net_id.in_(nets)), not_on_demo_net(board.net_id))
        .order_by(board.opened_at, board.id))).all()
    plans = (await db.execute(
        select(plan.id, plan.team_id, plan.name, plan.kind, plan.purposes, plan.starts_at, plan.ends_at,
               plan.created_by_id, TeamExercise)
        .outerjoin(TeamExercise, TeamExercise.planned_id == plan.id)
        .where(plan.team_id.in_(zones), plan.starts_at >= start, plan.starts_at < end,
               plan.board_id.is_(None), plan.cancelled_at.is_(None)))).all()
    return nets, boards, plans


def _is_exercise(row):
    return says_exercise(row) or (row.TeamExercise is not None and row.TeamExercise.counts_as_exercise)


# hours.standing() answers where the record doesn't settle whether they were a
# member that day. Hours leaves these out, because it is reported. Here somebody
# on the list who is or was a member counts, or a team new to ECTLogger would
# read "5 took part" beside a zero for each of the five.
MEMBER_STANDINGS = ("teammate", "membership_unknown", "dates_conflict", "before_joining")


def _as_member(roster, member_id, at):
    return (roster.members[member_id].stage not in ("interested", "external")
            and roster.standing(member_id, at) in MEMBER_STANDINGS)


async def _attendance(db, rosters, boards, nets):
    """({board or net key: people}, {key: those of them who are not guests}).
    boards, nets: {id: team id}."""
    people, counted = defaultdict(set), defaultdict(set)
    for board_id, member_id, arrived in await db.execute(
            select(TeamMemberTag.board_id, TeamMemberTag.membership_id, TeamMemberTag.in_at).where(
                TeamMemberTag.board_id.in_(boards), TeamMemberTag.in_at.is_not(None), *tag_boards.COUNTED)):
        roster = rosters[boards[board_id]]
        if member_id in roster.members:
            people["board", board_id].add(member_id)
            if _as_member(roster, member_id, arrived):
                counted["board", board_id].add(member_id)
    control = await hours.net_control(db, nets)
    for row in await db.execute(
            select(CheckIn.net_id, CheckIn.callsign, CheckIn.user_id, CheckIn.checked_in_by_id, CheckIn.checked_in_at)
            .where(CheckIn.net_id.in_(nets), CheckIn.checked_in_at.is_not(None))):
        roster = rosters[nets[row.net_id]]
        for member_id, problem in roster.match(row, control[row.net_id]):
            if problem is None and _as_member(roster, member_id, hours._utc(row.checked_in_at)):
                people["net", row.net_id].add(member_id)
                counted["net", row.net_id].add(member_id)
    return people, counted


async def load_year(db, zones, year, instant):
    """({team id: [Exercise]}, {team id: hours.Roster}) for every team in
    zones ({team id: time zone}), in a fixed number of queries. Planned first,
    soonest first, then newest first."""
    nets, boards, plans = await _sources(db, zones, year)

    def day(row, at):
        return local_day(at, zones[row.team_id])

    # A net counts once. The first exercise linked to it carries its check-ins.
    carries, claimed = {}, set()
    exercises = [board for board in boards if _is_exercise(board)]
    for board in exercises:
        net = nets.get(board.net_id)
        if net is not None and net.team_id == board.team_id and net.id not in claimed:
            carries[board.id] = net
            claimed.add(net.id)
    exercises = [board for board in exercises if day(board, board.opened_at).year == year]
    alone = [net for net in nets.values() if net.has_plan and net.id not in claimed and net.starts_at is not None
             and day(net, hours._utc(net.starts_at)).year == year]

    rosters = await hours.load_stage_rosters(db, zones, instant)
    board_ids = [board.id for board in exercises]
    linked = [carries[board_id] for board_id in board_ids if board_id in carries]
    people, counted = await _attendance(db, rosters, {board.id: board.team_id for board in exercises},
                                        {net.id: net.team_id for net in (*alone, *linked)})
    to_fix = dict((await db.execute(
        select(TeamOpenAction.board_id, func.count(TeamOpenAction.id))
        .where(TeamOpenAction.board_id.in_(board_ids), TeamOpenAction.team_id.in_(zones), TeamOpenAction.closed_at.is_(None))
        .group_by(TeamOpenAction.board_id))).tuples().all())
    files = await activity_records.sections_with_files(db, board_ids)

    found = {team_id: [] for team_id in zones}
    for plan in plans:
        # One nobody started is on the Activities page, for whoever can record it.
        if _is_exercise(plan) and plan.ends_at > instant and day(plan, plan.starts_at).year == year:
            found[plan.team_id].append(Exercise(plan, "planned", "planned", plan.starts_at, plan.TeamExercise))
    for board in exercises:
        net = carries.get(board.id)
        sources = [("board", board.id)] + ([("net", net.id)] if net is not None else [])
        written = any(getattr(board, key) for key in REPORT_FIELDS) or (board.id, "after_action") in files
        done = board.closed_at is not None
        found[board.team_id].append(Exercise(
            board, "board", "finished" if done else "started", board.opened_at,
            board.TeamExercise or (net.TeamExercise if net is not None else None),
            set().union(*(people[key] for key in sources)), set().union(*(counted[key] for key in sources)),
            written if done else None, to_fix.get(board.id, 0)))
    for net in alone:
        status = ("finished" if net.status in hours.ENDED_NET else "started" if net.status == NetStatus.ACTIVE else "planned")
        # A net scheduled for a day that has gone by, and never opened.
        if net.status not in (*hours.ENDED_NET, *hours.OPEN_NET) and day(net, hours._utc(net.starts_at)) < day(net, instant):
            continue
        found[net.team_id].append(Exercise(net, "net", status, hours._utc(net.starts_at), net.TeamExercise,
                                           people["net", net.id], counted["net", net.id]))
    for rows in found.values():
        rows.sort(key=lambda one: (one.status != "planned", one.starts_at.timestamp() * (1 if one.status == "planned" else -1),
                                   one.row.id))
    return found, rosters


def _finished(exercises):
    return [one for one in exercises if one.status == "finished"]


def _member_counts(exercises):
    return Counter(member_id for one in _finished(exercises) for member_id in one.counted)


# ========== WHAT EACH READER GETS ==========

def county_line(one, zone):
    """The whole of what a section reads about one exercise."""
    details = one.details
    return dict(
        name=one.row.name, date=local_day(one.starts_at, zone), status=one.status, took_part=len(one.people),
        exercise_type=details.exercise_type if details else None, modes=(details.modes or []) if details else [],
        message_goal=details.message_goal if details else None,
        messages_passed=details.messages_passed if details else None,
        report_written=one.report_written, to_fix=one.to_fix)


def county_summary(name, exercises, zone):
    done = _finished(exercises)
    passed = [one.details.messages_passed for one in done if one.details and one.details.messages_passed is not None]
    return dict(name=name, status="shared", finished=len(done),
                planned=sum(one.status == "planned" for one in exercises),
                took_part=len(set().union(*(one.counted for one in done))),
                messages_passed=sum(passed) if passed else None, exercises=[county_line(one, zone) for one in exercises])


def _by_name(person):
    # An account may have no name, only a callsign.
    return (person["name"] or person["callsign"] or "").casefold(), person["membership_id"]


def _team_line(access, one, roster, attended):
    """The line on the team's own page, for one viewer. attended: the boards the
    viewer has a confirmed visit on, which lets them read who else was there."""
    row, teammate = one.row, A.may_see_tag_boards(access)
    if one.kind == "board":
        shows_people = A.may_see_tag_people(access, row, row.id in attended)
        path = f"/teams/{row.team_id}/activities/{row.id}"
    elif one.kind == "planned":
        shows_people, path = False, f"/teams/{row.team_id}/activities/planned/{row.id}"
    else:
        # Its check-in list names them already.
        shows_people, path = teammate, f"/nets/{row.id}"
    people = sorted((roster.people[member_id] for member_id in one.people),
                    key=_by_name) if shows_people else None
    return dict(county_line(one, access.team_timezone), kind=one.kind, id=row.id, url=path if teammate else None,
                people=people, may_edit=A.may_edit_exercise(access, one.kind, row))


async def _counties(db, section, access, user):
    """([(name, team or None, whether the section's list names a team)], {team id: access} of those sharing)."""
    pairs = await county_sheets.county_teams(db, section)
    teams = {team.id: team for _, team in pairs if team is not None and not access.archived}
    grants = await A.section_share_access(db, teams, user, support=access.is_support_admin)
    settings = await _settings(db, teams)
    shared = {team_id: settings[team_id]["timezone"] for team_id in teams
              if settings[team_id][SHARE] and A.may_see_section_share(grants[team_id])}
    for team_id in shared:
        A.note_support_read(db, grants[team_id], user, teams[team_id], "section exercises", rule=A.may_see_section_share)
    return pairs, shared


async def year_page(db, team, access, user, year, instant):
    pairs, shared = await _counties(db, team, access, user) if A.may_see_section_exercises(access) else (None, {})
    zone = access.team_timezone
    found, rosters = await load_year(db, {team.id: zone, **shared}, year, instant)
    mine, roster = found[team.id], rosters[team.id]
    settings = (await _settings(db, [team.id]))[team.id]
    counts = _member_counts(mine)
    attended = set(await db.scalars(select(TeamMemberTag.board_id).where(
        TeamMemberTag.membership_id == access.membership_id, *tag_boards.COUNTED))) if access.membership_id else set()
    goals, members = A.may_see_exercise_goals(access), None
    if A.may_see_exercise_counts(access):
        members = sorted((dict(person, count=counts[member_id]) for member_id, person in roster.people.items()
                          if counts[member_id] or roster.members[member_id].stage in A.TEAMMATE_STAGES),
                         key=_by_name)
    counties = None
    if pairs is not None:
        counties = []
        for county, linked in pairs:
            name = (county or linked).name
            if linked is not None and linked.id in shared:
                counties.append(county_summary(name, found[linked.id], shared[linked.id]))
            else:
                # Linked and not sharing, or its link has ended.
                has_team = linked is not None or county.team_id is not None
                counties.append(dict(name=name, status="not_shared" if has_team else "no_team"))
    return S.ExerciseYear(
        year=year, current_year=local_day(instant, zone).year, team_name=team.name, finished=len(_finished(mine)),
        goal=settings[TEAM_GOAL] if goals else None,
        own=dict(year=year, count=counts[access.membership_id], goal=settings[MEMBER_GOAL]) if goals else None,
        member_goal=settings[MEMBER_GOAL] if members is not None else None, members=members,
        exercises=[_team_line(access, one, roster, attended) for one in mine], counties=counties)


async def own_progress(db, access, instant):
    """This year's count for the viewer's own record."""
    team_id, zone = access.team_id, access.team_timezone
    year = local_day(instant, zone).year
    found, _ = await load_year(db, {team_id: zone}, year, instant)
    goal = (await _settings(db, [team_id]))[team_id][MEMBER_GOAL]
    return dict(year=year, count=_member_counts(found[team_id])[access.membership_id], goal=goal)


async def share_preview(db, team, zone, instant):
    """What the section reads now, for Manage > Section. None with no active link."""
    if team.archived_at is not None or await db.scalar(
            select(TeamSectionLink.id).join(Team, Team.id == TeamSectionLink.section_team_id).where(
                TeamSectionLink.team_id == team.id, TeamSectionLink.status == "active",
                Team.kind == "section", Team.archived_at.is_(None)).limit(1)) is None:
        return None
    found, _ = await load_year(db, {team.id: zone}, local_day(instant, zone).year, instant)
    return county_summary(team.name, found[team.id], zone)


def csv_rows(data):
    """The section's own exercises, then each county's. A county with none, or
    that doesn't share, has a row saying so."""
    yield ["County", "Exercise", "Date", "Status", "Type", "How people took part", "Took part",
           "Messages passed", "Message goal", "Report", "To fix"]
    for name, status, lines in [(data.team_name, "shared", data.exercises),
                                *((county.name, county.status, county.exercises) for county in data.counties)]:
        if not lines:
            yield [name, {"shared": "None this year", "not_shared": "Not shared", "no_team": "No team"}[status], *[""] * 9]
        for line in lines:
            planned = line.status == "planned"
            yield [name, line.name, line.date.isoformat(), STATUS_LABELS[line.status], TYPE_LABELS.get(line.exercise_type, ""),
                   ", ".join(MODE_LABELS[mode] for mode in line.modes), "" if planned else line.took_part,
                   "" if line.messages_passed is None else line.messages_passed,
                   "" if line.message_goal is None else line.message_goal,
                   {None: "", True: "Written", False: "Not yet"}[line.report_written], "" if planned else line.to_fix]
