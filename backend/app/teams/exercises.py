"""A team's calendar year of exercises and the limited view shared with a section."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select


from app import schemas as S
from app.models import (
    CheckIn, DrillPlan, Form, Net, NetStatus, Team, TeamExercise, TeamMemberTag, TeamOpenAction,
    TeamPlannedActivity, TeamPolicySetting, TeamSectionLink, TeamTagBoard, TrafficTestCategory,
)
from app.services.demo_nets import not_on_demo_net
from app.teams import access as A, county_sheets, hours, tag_boards
from app.teams.activity_records import REPORT_FIELDS
from app.teams.maintenance import local_day
from app.teams.policy import EXERCISE_GOAL_KEYS, settings_dict

SHARE = "section_share.exercises"
ENDED = (NetStatus.CLOSED, NetStatus.ARCHIVED)
PLANNED = (NetStatus.DRAFT, NetStatus.SCHEDULED, NetStatus.LOBBY)

TYPE_LABELS = {"full-scale": "Full-scale"}
MODE_LABELS = {"at_table": "At a table", "from_home": "On the air from home", "deployed": "Deployed"}


def intrinsic(activity):
    return activity.kind == "drill" or "exercise" in (activity.purposes or ())


def year_bounds(year, zone):
    clock = ZoneInfo(zone)
    return tuple(datetime(y, 1, 1, tzinfo=clock).astimezone(timezone.utc) for y in (year, year + 1))


async def policy(db, team_ids):
    grouped = defaultdict(list)
    for setting in await db.scalars(select(TeamPolicySetting).where(
            TeamPolicySetting.team_id.in_(team_ids),
            TeamPolicySetting.key.in_(("timezone", SHARE, *EXERCISE_GOAL_KEYS)))):
        grouped[setting.team_id].append(setting)
    return {team_id: settings_dict(grouped[team_id]) for team_id in team_ids}


# ========== EXERCISE DETAILS ==========

async def filed_messages(db, net_ids):
    """One filed form per message, including drill traffic outside the drill planner."""
    return dict((await db.execute(select(Form.net_id, func.count(Form.id)).where(
        Form.net_id.in_(net_ids), Form.test_category == TrafficTestCategory.DRILL,
        not_on_demo_net(Form.net_id)).group_by(Form.net_id))).all())


async def editor_target(db, access, kind, id):
    if kind == "net":
        target = await db.scalar(select(Net).join(DrillPlan).where(
            Net.id == id, Net.team_id == access.team_id, Net.status != NetStatus.CANCELLED,
            not_on_demo_net(Net.id)).with_for_update())
        can_edit = A.may_link_activity
    elif kind == "board":
        target = await db.scalar(select(TeamTagBoard).where(
            TeamTagBoard.id == id, TeamTagBoard.team_id == access.team_id, not_on_demo_net(TeamTagBoard.net_id)))
        can_edit = A.may_write_activity_record
    else:
        target = await db.scalar(select(TeamPlannedActivity).where(
            TeamPlannedActivity.id == id, TeamPlannedActivity.team_id == access.team_id,
            TeamPlannedActivity.board_id.is_(None), TeamPlannedActivity.cancelled_at.is_(None)))
        can_edit = A.may_change_planned_activity
    if target is None:
        raise HTTPException(404, "Exercise date, activity or net not found.")
    allowed = can_edit(access) if kind == "net" else can_edit(access, target)
    if not allowed:
        raise HTTPException(403, "You do not have permission to change this exercise.")
    return target


async def edit(db, access, kind, id, data=None):
    target = await editor_target(db, access, kind, id)
    may_mark = kind != "net" and not intrinsic(target)
    parent = f"{kind}_id"
    row = await db.scalar(select(TeamExercise).where(getattr(TeamExercise, parent) == id))
    if data is not None:
        if data.counts_as_exercise and not may_mark:
            raise HTTPException(422, "This already counts as an exercise.")
        if data.version != (row.version if row else 0):
            raise HTTPException(409, "Somebody changed the exercise details. Open them again to see the changes.")
        if row is None:
            row = TeamExercise(**{parent: id}, version=0)
            db.add(row)
        for key, value in data.model_dump(exclude={"version"}).items():
            setattr(row, key, value)
        row.modes = list(dict.fromkeys(row.modes)) or None
        row.version += 1
        await db.flush()
    net_id = target.id if kind == "net" else getattr(target, "net_id", None)
    messages = None
    if net_id is not None and await db.scalar(select(Net.id).where(
            Net.id == net_id, Net.team_id == access.team_id, Net.status != NetStatus.CANCELLED)):
        messages = (await filed_messages(db, [net_id])).get(net_id)
    fields = {key: getattr(row, key) for key in S.ExerciseSettings.model_fields} if row else {}
    fields["modes"] = fields.get("modes") or []
    fields["counts_as_exercise"] = may_mark and fields.get("counts_as_exercise", False)
    return S.ExerciseEditor(**fields, may_mark=may_mark, filed_messages=messages, version=row.version if row else 0)


# ========== YEAR SOURCES ==========

async def _sources(db, zones, year):
    bounds = {team_id: year_bounds(year, zone) for team_id, zone in zones.items()}
    start = min(first for first, _ in bounds.values())
    end = max(last for _, last in bounds.values())
    board, plan = TeamTagBoard, TeamPlannedActivity
    net_date = func.coalesce(
        Net.started_at, Net.closed_at, Net.scheduled_start_time, Net.created_at)
    net_range = and_(net_date >= start, net_date < end)
    board_range = and_(board.opened_at >= start, board.opened_at < end)
    board_nets = select(board.net_id).where(board.team_id.in_(zones), board_range, board.net_id.is_not(None))
    nets = {row.id: row for row in await db.execute(
        select(Net.id, Net.team_id, Net.name, Net.status, net_date.label("starts_at"),
               DrillPlan.id.is_not(None).label("has_plan"), TeamExercise)
        .outerjoin(DrillPlan, DrillPlan.net_id == Net.id)
        .outerjoin(TeamExercise, TeamExercise.net_id == Net.id)
        .where(Net.team_id.in_(zones), Net.status != NetStatus.CANCELLED, not_on_demo_net(Net.id),
               or_(and_(net_range, DrillPlan.id.is_not(None)), Net.id.in_(board_nets))))}
    # A board can take the place of its net even when their clocks fall on
    # opposite sides of New Year. Load linked boards before the local date filter.
    board_fields = (board.id, board.team_id, board.name, board.kind, board.purposes, board.net_id,
                    board.opened_at, board.closed_at, board.keeper_id, *(getattr(board, key) for key in REPORT_FIELDS))
    boards = await db.execute(select(*board_fields, TeamExercise).outerjoin(
        TeamExercise, TeamExercise.board_id == board.id).where(
        board.team_id.in_(zones), or_(board_range, board.net_id.in_(nets)), not_on_demo_net(board.net_id))
        .order_by(board.opened_at, board.id))
    plans = await db.execute(select(plan.id, plan.team_id, plan.name, plan.kind, plan.purposes, plan.starts_at,
                                    plan.created_by_id, TeamExercise)
                             .outerjoin(TeamExercise, TeamExercise.planned_id == plan.id).where(
        plan.team_id.in_(zones), plan.starts_at >= start, plan.starts_at < end,
        plan.board_id.is_(None), plan.cancelled_at.is_(None)))
    return nets, list(boards), list(plans)


def _qualified(rows):
    return [row for row in rows if intrinsic(row) or (row.TeamExercise and row.TeamExercise.counts_as_exercise)]


def _in_year(row, starts_at, zones, year):
    return local_day(starts_at, zones[row.team_id]).year == year


async def _attendance(db, zones, boards, nets, instant):
    rosters = await hours.load_stage_rosters(db, zones, instant)
    arrived, confirmed, checked_in, team_arrivals = (defaultdict(set) for _ in range(4))
    team_for = {board.id: board.team_id for board in boards}
    for board_id, member_id, arrival in await db.execute(
            select(TeamMemberTag.board_id, TeamMemberTag.membership_id, TeamMemberTag.in_at).where(
                TeamMemberTag.board_id.in_(team_for), *tag_boards.COUNTED)):
        roster = rosters[team_for[board_id]]
        if member_id not in roster.members:
            continue
        confirmed[board_id].add(member_id)
        if arrival is not None:
            arrived[board_id].add(member_id)
            if roster.standing(member_id, arrival) == "teammate":
                team_arrivals[board_id].add(member_id)
    control = await hours.net_control(db, nets)
    for check_in in await db.execute(select(
            CheckIn.net_id, CheckIn.callsign, CheckIn.user_id, CheckIn.checked_in_by_id, CheckIn.checked_in_at
            ).where(CheckIn.net_id.in_(nets), not_on_demo_net(CheckIn.net_id))):
        roster = rosters[nets[check_in.net_id].team_id]
        for member_id, problem in roster.match(check_in, control[check_in.net_id]):
            if problem is None and roster.standing(member_id, hours._utc(check_in.checked_in_at)) == "teammate":
                checked_in[check_in.net_id].add(member_id)
    return rosters, arrived, confirmed, checked_in, team_arrivals


def _line(row, details, starts_at, zone, status, people, report, actions):
    return S.ExerciseLine(
        name=row.name, date=local_day(starts_at, zone), status=status,
        exercise_type=details.exercise_type if details else None, modes=(details.modes or []) if details else [],
        took_part=len(people), message_goal=details.message_goal if details else None,
        messages_passed=details.messages_passed if details else None, report_written=report, to_fix=actions)


async def load_year(db, zones, year, instant, *, access=None):
    """All county and team rows use one pass. Only the team's own view gets links and identities."""
    nets, boards, plans = await _sources(db, zones, year)
    grouped, member_counts, unique = defaultdict(list), defaultdict(Counter), defaultdict(set)
    # A net is counted once. If more than one qualifying activity links to it,
    # the first carries the net's check-ins. Other boards keep their own arrivals.
    combined, claimed = {}, set()
    for board in _qualified(boards):
        net = nets.get(board.net_id)
        if net is not None and net.team_id == board.team_id and net.id not in claimed:
            combined[board.id] = net
            claimed.add(net.id)
    boards = [row for row in _qualified(boards) if _in_year(row, row.opened_at, zones, year)]
    plans = [row for row in _qualified(plans) if _in_year(row, row.starts_at, zones, year)]
    standalone = [net for net in nets.values() if net.has_plan and net.id not in claimed
                  and net.starts_at is not None and _in_year(net, hours._utc(net.starts_at), zones, year)]
    attendance_nets = {net.id: net for net in standalone}
    attendance_nets.update({net.id: net for board in boards if (net := combined.get(board.id)) is not None})
    rosters, arrived, confirmed, checked_in, team_arrivals = await _attendance(
        db, zones, boards, attendance_nets, instant)
    open_actions = dict((await db.execute(select(TeamOpenAction.board_id, func.count(TeamOpenAction.id))
                         .join(TeamTagBoard, and_(TeamTagBoard.id == TeamOpenAction.board_id,
                                                TeamTagBoard.team_id == TeamOpenAction.team_id))
                         .where(TeamOpenAction.board_id.in_([board.id for board in boards]),
                                TeamOpenAction.closed_at.is_(None))
                         .group_by(TeamOpenAction.board_id))).all())

    def add(row, kind, start, status, *, people=(), members=(), details=None, report=None, actions=0):
        line = _line(row, details or row.TeamExercise, start, zones[row.team_id], status, people, report, actions)
        if status == "finished":
            member_counts[row.team_id].update(members)
        unique[row.team_id].update(members)
        if access is None or row.team_id != access.team_id:
            grouped[row.team_id].append(line)
            return
        team_view = A.may_see_tag_boards(access)
        base = f"/teams/{row.team_id}"
        if kind == "board":
            show_people = A.may_see_tag_people(access, row, access.membership_id in confirmed[row.id])
            may_edit = A.may_write_activity_record(access, row)
            url = f"{base}/activities/{row.id}"
        elif kind == "planned":
            show_people = False
            may_edit = A.may_change_planned_activity(access, row)
            url = f"{base}/planned/{row.id}"
        else:
            show_people = team_view
            may_edit = A.may_link_activity(access)
            url = f"/nets/{row.id}"
        identities = rosters[row.team_id].people
        names = sorted((identities[mid] for mid in people), key=lambda person: person["name"].casefold()) if show_people else None
        grouped[row.team_id].append(S.TeamExerciseLine(
            **line.model_dump(), kind=kind, id=row.id, url=url if team_view else None, people=names, may_edit=may_edit))

    for plan in plans:
        add(plan, "planned", plan.starts_at, "planned")
    for board in boards:
        net = combined.get(board.id)
        radio = checked_in[net.id] if net else set()
        finished = board.closed_at is not None
        add(board, "board", board.opened_at, "finished" if finished else "started",
            people=arrived[board.id] | radio, members=team_arrivals[board.id] | radio,
            details=board.TeamExercise or (net.TeamExercise if net else None),
            report=any(getattr(board, key) for key in REPORT_FIELDS) if finished else None,
            actions=open_actions.get(board.id, 0))
    for net in standalone:
        finished = net.status in ENDED
        status = "finished" if finished else "planned" if net.status in PLANNED else "started"
        add(net, "net", hours._utc(net.starts_at), status, people=checked_in[net.id],
            members=checked_in[net.id], report=False if finished else None)
    for rows in grouped.values():
        rows.sort(key=lambda line: (line.status != "planned", line.date if line.status == "planned" else -line.date.toordinal(),
                                    line.name.casefold()))
    return grouped, member_counts, unique, rosters


def county_summary(name, lines, people):
    def total(key):
        values = [value for line in lines if (value := getattr(line, key)) is not None]
        return sum(values) if values else None

    return S.ExerciseCounty(
        name=name, finished=sum(line.status == "finished" for line in lines),
        planned=sum(line.status == "planned" for line in lines), took_part=len(people),
        message_goal=total("message_goal"), messages_passed=total("messages_passed"), exercises=lines)


async def build(db, team, access, user, year, instant):
    shows_counties = A.may_see_section_exercises(access)
    pairs = await county_sheets.county_teams(db, team) if shows_counties and not access.archived else []
    candidates = {county_team.id: county_team for _, county_team in pairs if county_team is not None}
    settings = await policy(db, {team.id, *candidates})
    shared = {}
    if candidates:
        grants = await A.section_share_access(db, candidates, user, support=access.is_support_admin)
        shared = {tid: grants[tid] for tid in candidates if settings[tid][SHARE] and A.may_see_section_share(grants[tid])}
    zones = {team.id: access.team_timezone, **{tid: settings[tid]["timezone"] for tid in shared}}
    rows, counts, unique, rosters = await load_year(db, zones, year, instant, access=access)
    own_visible = A.may_see_own_exercise_count(access)
    team_goal, member_goal = (settings[team.id][key] for key in EXERCISE_GOAL_KEYS)
    members = None
    if A.may_see_exercise_member_counts(access):
        roster = rosters[team.id]
        members = [dict(person, count=counts[team.id][mid]) for mid, person in roster.people.items()
                   if roster.members[mid].stage in A.TEAMMATE_STAGES or counts[team.id][mid]]
        members.sort(key=lambda person: person["name"].casefold())
    counties = [county_summary((county or linked).name, rows[linked.id], unique[linked.id])
                for county, linked in pairs if linked is not None and linked.id in shared]
    for tid, grant in shared.items():
        A.note_support_read(db, grant, user, candidates[tid], "section exercises", rule=A.may_see_section_share)
    if shows_counties:
        A.note_support_read(db, access, user, team, "exercise year", rule=A.may_see_section_exercises)
    return S.ExerciseYear(
        year=year, current_year=local_day(instant, access.team_timezone).year, team_name=team.name,
        goal=team_goal if own_visible else None, finished=sum(row.status == "finished" for row in rows[team.id]),
        own=S.ExerciseProgress(year=year, count=counts[team.id][access.membership_id], goal=member_goal)
        if own_visible else None, member_goal=member_goal if members is not None else None,
        members=members, exercises=rows[team.id], counties=counties if shows_counties else None)


async def own_progress(db, access, instant):
    tid = access.team_id
    year = local_day(instant, access.team_timezone).year
    _, counts, _, _ = await load_year(db, {tid: access.team_timezone}, year, instant)
    settings = (await policy(db, [tid]))[tid]
    return S.ExerciseProgress(year=year, count=counts[tid][access.membership_id],
                              goal=settings["exercises.member_goal"])


async def share_preview(db, team, instant):
    if team.archived_at is not None:
        return None
    active = await db.scalar(select(TeamSectionLink.id).join(Team, Team.id == TeamSectionLink.section_team_id).where(
        TeamSectionLink.team_id == team.id, TeamSectionLink.status == "active",
        Team.kind == "section", Team.archived_at.is_(None)).limit(1))
    if active is None:
        return None
    zone = (await policy(db, [team.id]))[team.id]["timezone"]
    rows, _, unique, _ = await load_year(db, {team.id: zone}, local_day(instant, zone).year, instant)
    return county_summary(team.name, rows[team.id], unique[team.id])


def csv_rows(data):
    yield ["Team or county", "Exercise", "Date", "Status", "Type", "How people took part", "Took part",
           "Messages passed", "Message goal", "Report", "To fix"]
    for name, rows in [(data.team_name, data.exercises), *((county.name, county.exercises) for county in data.counties)]:
        for line in rows:
            label = TYPE_LABELS.get(line.exercise_type, (line.exercise_type or "").capitalize())
            report = "" if line.report_written is None else "Written" if line.report_written else "Not yet"
            yield [name, line.name, line.date.isoformat(), line.status.capitalize(), label,
                   ", ".join(MODE_LABELS[mode] for mode in line.modes), line.took_part,
                   line.messages_passed, line.message_goal, report, line.to_fix]
