"""Activities and their tag boards (TEAM-ACTIVATION-CALLOUTS.md 5.19). A
person reads "activity" for the meeting, drill, activation or work session and
"tag board" for the live view of who is there. In code both are the board.

A team may have several open at once, and a person has an open tag at one of
them at most (new_visit, _leave_elsewhere).

All writes run under the team lock in teams_core._team_for. The caller commits.
A visit and its recorder history change together. Only an explicit departure
sets out_at. A net is a reporting reference and has no part in that decision.
"""
import hashlib
import hmac
from collections import defaultdict
from datetime import timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import load_only

from app import schemas as S
from app.config import settings
from app.models import (
    Net, TeamAsset, TeamLocation, TeamMemberProfile, TeamMembership, TeamMemberTag, TeamMemberTagEvent,
    TeamTagBoard, TeamTagDevice, TeamUnitAssignment, User,
)
from app.teams import access as A
from app.teams import accountability, activity_records, custody, service_requests, training_sessions
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.teams.members import check_version, member_target, new_member_record, now
from app.teams.people import account_label, display_callsign, display_name
from app.teams.units import get_team_unit

DENIED = "You do not have permission to do that."
ALREADY_ON = "This person already has an open tag."
STILL_ELSEWHERE = "This person is still tagged in at another activity."
MOVED_NOTE = "Moved to another activity."
MOVE_NOW = "This move can only be recorded at the current time."
EQUIPMENT_NOTE = "Tagging out does not return equipment."
# What a drill or activation is for, until somebody changes it.
STARTING_PURPOSES = {"drill": ["exercise"], "activation": ["emergency"]}
OPEN_STATES = ("en_route", "in")
# The visits anything may count: not struck, and not somebody's own
# "I was there" (teams/meetings.py) that nobody has confirmed.
COUNTED = (TeamMemberTag.voided_at.is_(None), TeamMemberTag.pending.is_(False))


# ========== TEAM-SCOPED READS ==========

async def get_board(db, team_id, board_id):
    board = await db.scalar(select(TeamTagBoard).where(
        TeamTagBoard.team_id == team_id, TeamTagBoard.id == board_id))
    if board is None:
        raise HTTPException(404, "Activity not found.")
    return board


def activity_url(team_id, board_id):
    """The one spelling for a link sent out of the app."""
    return f"{settings.frontend_url.rstrip('/')}/teams/{team_id}/activities/{board_id}"


async def _people(db, access, membership_ids=None):
    """Only identity and unit scope. The keeper needs neither a roster grant
    nor access to profile contacts, notes or addresses."""
    scope = [TeamMembership.team_id == access.team_id]
    if membership_ids is not None:
        scope.append(TeamMembership.id.in_(membership_ids))
    assignments = defaultdict(list)
    for row in await db.scalars(select(TeamUnitAssignment).where(
            TeamUnitAssignment.membership_id.in_(select(TeamMembership.id).where(*scope)))):
        assignments[row.membership_id].append(row)
    rows = await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .options(load_only(User.name, User.callsign),
                 load_only(TeamMemberProfile.first_name, TeamMemberProfile.last_name, TeamMemberProfile.callsign))
        .where(*scope).order_by(TeamMembership.id))
    today = local_day(now(), access.team_timezone)
    people = {}
    for member, user, profile in rows:
        target = member_target(member, None, assignments[member.id], today)
        identity = dict(membership_id=member.id, name=display_name(member, user, profile),
                        callsign=display_callsign(member, user, profile))
        people[member.id] = (member, target, identity)
    return people


async def _person(db, access, membership_id):
    people = await _people(db, access, [membership_id])
    if membership_id not in people:
        raise HTTPException(404, "Member not found.")
    return people[membership_id]


async def _labels(db, ids):
    return {user.id: account_label(user) for user in await db.scalars(
        select(User).options(load_only(User.callsign, User.name)).where(User.id.in_(ids)))}


async def recorder_names(db, events):
    """A function from an event to who, or which sign-in tablet, recorded it.
    A tablet is named as itself: nobody is signed in there."""
    labels = await _labels(db, {event.recorded_by_id for event in events})
    ids = {event.recorded_by_device_id for event in events} - {None}
    devices = dict((await db.execute(select(TeamTagDevice.id, TeamTagDevice.name).where(
        TeamTagDevice.id.in_(ids)))).all()) if ids else {}

    def name(event):
        if event.recorded_by_device_id is not None:
            return devices.get(event.recorded_by_device_id)
        return labels.get(event.recorded_by_id)
    return name


def past_expected_out(visit, instant):
    return (visit.state in OPEN_STATES and visit.voided_at is None and visit.expected_out_at is not None
            and visit.expected_out_at < instant)


def past_arrival(visit, instant):
    """Still en route past the expected arrival. Arriving ends it: the time
    stays on the row and no longer counts."""
    return (visit.state == "en_route" and visit.voided_at is None and visit.expected_in_at is not None
            and visit.expected_in_at < instant)


def overdue(visit, instant):
    """A prompt only. Departed and struck rows never count. En route does: somebody
    who set off and never arrived is missing too."""
    return past_expected_out(visit, instant) or past_arrival(visit, instant)


def presence_minutes(visit):
    # Cumberland County EMA Meeting Attendance / Event Participant Roster:
    # the two instants delimit presence. Neither transit nor travel is added.
    if visit.voided_at or not visit.in_at or not visit.out_at:
        return None
    return int((visit.out_at - visit.in_at).total_seconds() // 60)


def _board_actions(access, board, people, own, anyone_listed):
    me = A.MemberTarget(access.membership_id, access.stage)
    active = own.open
    return dict(
        see_people=people, close=A.may_close_tag_board(access, board),
        handover=A.may_hand_over_tag_board(access, board),
        add_guest=A.may_add_tag_guest(access, board),
        tag_others=A.may_offer_assisted_tag(access, board, "in"),
        assisted_en_route=A.may_offer_assisted_tag(access, board, "en_route"),
        add_guest_without_unit=A.may_add_tag_guest(access, board, A.MemberTarget(0, "external")),
        tag_in=not active and A.may_start_member_tag(access, board, me, "self", "in"),
        en_route=not active and A.may_start_member_tag(access, board, me, "self", "en_route"),
        start_roll_call=A.may_start_roll_call(access, board), end_roll_call=A.may_end_roll_call(access, board),
        export=A.may_export_tag_board(access, board),
        code=A.may_show_tag_board_code(access, board),
        tag_out_attendees=A.may_tag_out_attendees(access, board, own),
        change_kind=A.may_change_activity_kind(access, board),
        change_line=A.may_change_activity_line(access, board, anyone_listed),
        everyone_out=A.may_tag_everyone_out(access, board), edit_meeting=A.may_edit_meeting(access, board),
        add_attendees=A.may_add_attendees(access, board),
        write_record=A.may_write_activity_record(access, board),
        record_request=A.may_record_activity_request(access, board), claim=A.may_claim_attendance(access, board, own),
    )


async def keepers_present(db, boards):
    """The ids of the open boards whose keeper is still a teammate with a
    working account. The others have nobody running them."""
    wanted = {board.keeper_id for board in boards if board.closed_at is None and board.keeper_id is not None}
    if not wanted:
        return set()
    here = set((await db.execute(select(TeamMembership.team_id, TeamMembership.user_id).join(
        User, User.id == TeamMembership.user_id).where(
        TeamMembership.team_id.in_({board.team_id for board in boards}), TeamMembership.user_id.in_(wanted),
        TeamMembership.stage.in_(A.TEAMMATE_STAGES), User.is_active.is_(True)))).tuples())
    return {board.id for board in boards if board.closed_at is None and (board.team_id, board.keeper_id) in here}


async def open_visits(db, board, instant):
    """(open visits, their accountability). One read for the whole board."""
    visits = (await db.scalars(select(TeamMemberTag).where(
        TeamMemberTag.board_id == board.id, TeamMemberTag.state.in_(OPEN_STATES),
        TeamMemberTag.voided_at.is_(None)).order_by(TeamMemberTag.id))).all()
    return visits, await accountability.load_status(db, board, visits, instant)


async def own_tag(db, access, board):
    """The viewer's own visits on this board."""
    visits = (await db.execute(select(TeamMemberTag.state, TeamMemberTag.pending).where(
        TeamMemberTag.board_id == board.id, TeamMemberTag.membership_id == access.membership_id,
        TeamMemberTag.voided_at.is_(None)))).all()
    states = {visit.state for visit in visits}
    return A.OwnTag(bool(states & set(OPEN_STATES)), "in" in states, bool(states), any(not visit.pending for visit in visits))


async def _claims(db, boards, membership_ids, zone):
    """{(board id, membership id): the newest "I was there" not confirmed}."""
    closed = [board.id for board in boards if board.closed_at is not None]
    if not closed:
        return {}
    # Named columns only, so no place is decrypted.
    visit = TeamMemberTag
    rows = await db.execute(
        select(visit.board_id, visit.membership_id, visit.in_at, visit.out_at, visit.travel_minutes, visit.voided_at)
        .where(visit.board_id.in_(closed), visit.membership_id.in_(membership_ids), visit.pending.is_(True))
        .order_by(visit.id))
    return {(row.board_id, row.membership_id): dict(
        status="declined" if row.voided_at else "waiting", in_at=row.in_at.astimezone(zone),
        out_at=row.out_at.astimezone(zone), travel_minutes=row.travel_minutes) for row in rows}


def _own_claim(claims, board, access, own):
    claim = claims.get((board.id, access.membership_id))
    # The keeper may have entered the person after declining their own entry.
    return None if claim and claim["status"] == "declined" and own.listed else claim


# ========== WHICH MEETING THE TABLETS SHOW ==========

async def open_meetings(db, team_id, *, fresh=False):
    """fresh replaces what this session already read, unsaved changes too."""
    return (await db.scalars(select(TeamTagBoard).where(
        TeamTagBoard.team_id == team_id, TeamTagBoard.closed_at.is_(None), TeamTagBoard.is_meeting.is_(True))
        .order_by(TeamTagBoard.id).execution_options(populate_existing=fresh))).all()


def meeting_on_tablets(meetings):
    """Of a team's open meetings: the only one, or the one somebody chose."""
    if len(meetings) == 1:
        return meetings[0]
    return next((board for board in meetings if board.on_tablets), None)


async def _tablet_meetings(db, boards):
    """The open meetings, when these include one and the team has a tablet."""
    board = next((board for board in boards if board.is_meeting and board.closed_at is None), None)
    if board is None or await db.scalar(select(TeamTagDevice.id).where(
            TeamTagDevice.team_id == board.team_id, TeamTagDevice.revoked_at.is_(None)).limit(1)) is None:
        return []
    return await open_meetings(db, board.team_id)


def _tablets(access, board, meetings):
    """Nothing to say with one meeting open, or to someone who can't choose."""
    if len(meetings) < 2 or not A.may_choose_tablet_meeting(access, board):
        return None
    shown = meeting_on_tablets(meetings)
    return "choose" if shown is None else "here" if shown.id == board.id else "elsewhere"


async def headers(db, access, boards, *, full=False, credit=True):
    """List and poll share one projection. Even a long list never loads
    places, event notes or the team's roster. full adds the text and files of
    the notes and the after-action report, for one activity's own page."""
    instant = now()
    ids = [board.id for board in boards]
    with_files = await activity_records.sections_with_files(db, ids)
    labels = await _labels(db, {uid for board in boards for uid in (board.opened_by_id, board.keeper_id)})
    run = await keepers_present(db, boards)
    visit = TeamMemberTag
    mine = visit.membership_id == access.membership_id
    present = visit.state == "in"
    confirmed = visit.pending.is_(False)
    # overdue() as SQL.
    late_out = visit.state.in_(OPEN_STATES) & (visit.expected_out_at < instant)
    late_in = (visit.state == "en_route") & (visit.expected_in_at < instant)
    counts = await db.execute(select(
        visit.board_id, func.count(case((present, 1))), func.count(case((visit.state == "en_route", 1))),
        func.count(case((late_out | late_in, 1))),
        func.count(case((mine & confirmed, 1))), func.count(case((mine & visit.state.in_(OPEN_STATES), 1))),
        func.count(case((mine & present, 1))), func.count(case((mine, 1))), func.count(case((~confirmed, 1))),
        func.count(distinct(case((confirmed & visit.in_at.is_not(None), visit.membership_id)))), func.count(),
    ).where(visit.board_id.in_(ids), visit.voided_at.is_(None)).group_by(visit.board_id))
    by_board = {row[0]: row[1:] for row in counts}
    zone = ZoneInfo(access.team_timezone)
    claims = await _claims(db, boards, [access.membership_id], zone)
    places = await _places(db, access.team_id) if any(board.location_id for board in boards) else {}
    meetings = await _tablet_meetings(db, boards)
    sessions = await training_sessions.sessions(db, access, boards) if full else {}
    results = []
    for board in boards:
        inside, travelling, late, participated, active, here, listed, pending, attended, visits = by_board.get(
            board.id, (0,) * 10)
        people = A.may_see_tag_people(access, board, bool(participated))
        own = A.OwnTag(bool(active), bool(here), bool(listed), bool(participated))
        actions = _board_actions(access, board, people, own, bool(visits))
        result = dict(
            id=board.id, team_id=board.team_id, name=board.name, opened_by_id=board.opened_by_id,
            opened_by=labels.get(board.opened_by_id), keeper_id=board.keeper_id,
            # Null when nobody is running it now. A past one still names who did.
            keeper=labels.get(board.keeper_id) if board.closed_at is not None or board.id in run else None,
            opened_at=board.opened_at.astimezone(zone), date=local_day(board.opened_at, access.team_timezone),
            timezone=access.team_timezone, closed_at=board.closed_at.astimezone(zone) if board.closed_at else None,
            in_count=inside, my_membership_id=access.membership_id, actions=actions,
            kind=board.kind, is_meeting=board.is_meeting, tablets=_tablets(access, board, meetings), logged=board.logged_at is not None,
            my_claim=_own_claim(claims, board, access, own),
            **activity_records.summary(access, board, with_files),
        )
        if full:
            result.update(await activity_records.full(db, access, board, _labels))
            result["training_session"] = sessions.get(board.id)
            actions["give_training_credit"] = A.may_give_activity_training_credit(access, board)
            if credit:
                summary = await training_sessions.summary(db, access, board)
                result["training_credit"] = summary if summary["count"] else None
        # A teammate without a tag receives no operational details, even in the past list.
        if people:
            unanswered = 0
            # Only an open board with a timer or a roll call needs last contact.
            if board.closed_at is None and (board.check_minutes or board.roll_call_started_at):
                still_on, status = await open_visits(db, board, instant)
                late = sum(overdue(visit, instant) or status[visit.id].not_heard for visit in still_on)
                unanswered = sum(item.unanswered for item in status.values())
            started = board.roll_call_started_at
            result.update(en_route_count=travelling, overdue_count=late, closed_by_id=board.closed_by_id,
                          check_minutes=board.check_minutes, unanswered_count=unanswered,
                          roll_call_started_at=started.astimezone(zone) if started else None,
                          closed_with_open_tags=board.closed_with_open_tags, net_id=board.net_id,
                          incident_label=board.incident_label, authorized_by_name=board.authorized_by_name,
                          authorized_by_role=board.authorized_by_role, authorized_by_agency=board.authorized_by_agency,
                          attended_count=attended, pending_count=_pending_count(access, board, pending),
                          purposes=board.purposes or [], place=board.place_text or places.get(board.location_id))
        results.append(result)
    return results


def _pending_count(access, board, pending):
    # A unit's manager confirms only their own people, whose rows say so.
    return pending if board.closed_at is not None and A.may_export_tag_board(access, board) else None


async def list_boards(db, access):
    boards = (await db.scalars(select(TeamTagBoard).where(
        TeamTagBoard.team_id == access.team_id).order_by(TeamTagBoard.id.desc()))).all()
    return dict(boards=await headers(db, access, boards), check_minutes=access.tag_board_check_minutes,
                actions={"open": A.may_open_tag_board(access), "log_meeting": A.may_log_meeting(access),
                         "sheet": A.may_print_blank_tag_sheet(access),
                         "manage_templates": A.may_manage_roster_templates(access)})


async def _report_defaults(db, board, header, viewers):
    if board.report_version or header.get("has_report"):
        return {}
    writers = [a for a in viewers if A.may_write_activity_record(a, board)]
    if not writers:
        return {}
    return await activity_records.report_defaults(db, board.team_id, writers[0].team_timezone, [a.user_id for a in writers])


async def header(db, access, board):
    result = (await headers(db, access, [board], full=True))[0]
    defaults = await _report_defaults(db, board, result, [access])
    result.update(defaults.get(access.user_id, {}))
    return result


async def held_equipment(db, team_id):
    """The outermost kit's holder also holds its contents (custody.py).
    A tag out never writes to the equipment register."""
    # The board needs names and containment, never custody terms or serials.
    items = await db.scalars(select(TeamAsset).where(TeamAsset.team_id == team_id).options(
        load_only(TeamAsset.name, TeamAsset.parent_id, TeamAsset.archived_at, TeamAsset.held_by_membership_id)))
    register = {item.id: item for item in items}
    held = defaultdict(list)
    for item in register.values():
        if item.archived_at is None:
            holder = custody.holder_of(register, item)
            if holder is not None:
                held[holder].append(item.name)
    return held


async def _places(db, team_id):
    return dict((await db.execute(select(TeamLocation.id, TeamLocation.name).where(
        TeamLocation.team_id == team_id))).all())


def _place(visit, places):
    return "Mobile" if visit.mobile else visit.place_text or places.get(visit.location_id)


def _tag_actions(access, board, target, visit, unanswered, own):
    def allowed(channel, kind):
        return A.may_transition_tag(access, board, target, visit, channel, kind)

    return dict(tag_in=allowed("self", "in"), move=allowed("self", "moved"), tag_out=allowed("self", "out"),
                assisted_in=allowed("radio", "in"), assisted_move=allowed("radio", "moved"),
                assisted_out=allowed("radio", "out"), edit=allowed("radio", "edited"), void=allowed("radio", "voided"),
                im_ok=unanswered and A.may_mark_heard(access, board, target, visit, "self"),
                heard=A.may_mark_heard(access, board, target, visit, "radio"),
                attendee_out=A.may_tag_out_attendee(access, board, target, visit, own),
                confirm=A.may_confirm_attendance(access, board, target, visit))


def _equipment_fields(access, board, visit, held):
    # Section 5.19: a departure never returns a kit. Even the warning would
    # disclose custody to someone who cannot see this person's equipment.
    # What someone holds today has no bearing on a visit typed in afterward.
    if visit.pending or board.logged_at is not None:
        return dict(held_equipment=[], equipment_note=None)
    visible = held if A.may_see_tag_equipment(access, board, visit.membership_id) else []
    warn = visible and visit.state == "out" and visit.voided_at is None
    return dict(held_equipment=visible, equipment_note=EQUIPMENT_NOTE if warn else None)


def _event_response(event, recorder, zone):
    """Use the same event ID and team-local times in a live handover and a later read."""
    return dict(
        id=event.id, kind=event.kind, at=event.at.astimezone(zone), recorded_at=event.recorded_at.astimezone(zone),
        recorded_by_id=event.recorded_by_id, recorded_by=recorder,
        recorded_at_device=event.recorded_by_device_id is not None, channel=event.channel,
        note=event.note, travel_minutes=event.travel_minutes, from_keeper_id=event.from_keeper_id,
        to_keeper_id=event.to_keeper_id)


async def _rows(db, access, board, visits, people, *, single=False):
    """Fetch histories, place names and equipment in batches for all visits."""
    query = select(TeamMemberTagEvent).where(TeamMemberTagEvent.board_id == board.id)
    # A write returns one visit. Avoid decrypting anyone else's history.
    if single:
        query = query.where(TeamMemberTagEvent.member_tag_id == visits[0].id)
    events = (await db.scalars(query.order_by(TeamMemberTagEvent.id))).all()
    recorder = await recorder_names(db, events)
    zone = ZoneInfo(access.team_timezone)
    by_visit = defaultdict(list)
    for event in events:
        by_visit[event.member_tag_id].append(_event_response(event, recorder(event), zone))
    places = await _places(db, access.team_id)
    held = await held_equipment(db, access.team_id)
    rows = []
    instant = now()
    status = await accountability.load_status(db, board, visits, instant)
    # Only a running meeting asks whether the viewer is tagged in.
    own = await own_tag(db, access, board) if board.is_meeting and board.closed_at is None else A.OwnTag()
    for visit in visits:
        contact = status.get(visit.id, accountability.NO_STATUS)
        _, target, identity = people[visit.membership_id]
        times = {field: value.astimezone(zone) if (value := getattr(visit, field)) else None
                 for field in ("en_route_at", "in_at", "out_at", "expected_out_at", "expected_in_at",
                               "voided_at")}
        rows.append(dict(
            **identity, **times, id=visit.id, board_id=board.id, ordinal=visit.ordinal, version=visit.version,
            state=visit.state, place=_place(visit, places), location_id=visit.location_id, place_text=visit.place_text,
            mobile=visit.mobile, task_label=visit.task_label, travel_minutes=visit.travel_minutes,
            presence_minutes=presence_minutes(visit), overdue=overdue(visit, instant),
            past_arrival=past_arrival(visit, instant), open_at_close=visit.open_at_close,
            pending=visit.pending,
            last_heard_at=contact.heard.at.astimezone(zone) if contact.heard else None,
            last_heard_source=contact.heard.source if contact.heard else None,
            not_heard=contact.not_heard, unanswered=contact.unanswered,
            events=by_visit[visit.id],
            **_equipment_fields(access, board, visit, held[visit.membership_id]),
            actions=_tag_actions(access, board, target, visit, contact.unanswered, own)))
    return rows, [event for event in by_visit[None] if event["kind"] == "handover"]


def _without_notes(events):
    return [dict(event, note=None) for event in events]


async def board_detail(db, access, board):
    result = await header(db, access, board)
    if not result["actions"]["see_people"]:
        raise HTTPException(403, DENIED)
    visits = (await db.scalars(select(TeamMemberTag).where(
        TeamMemberTag.board_id == board.id).order_by(TeamMemberTag.id))).all()
    picker = result["actions"]["tag_others"]
    people = await _people(db, access, None if picker else {visit.membership_id for visit in visits})
    visits = [visit for visit in visits if A.may_see_tag_visit(access, board, people[visit.membership_id][1], visit)]
    rows, handovers = await _rows(db, access, board, visits, people)
    if not A.may_see_tag_notes(access, board, (await own_tag(db, access, board)).confirmed):
        rows = [dict(row, events=_without_notes(row["events"])) for row in rows]
        handovers = _without_notes(handovers)
    active = {visit.membership_id for visit in visits if not visit.voided_at and visit.state in OPEN_STATES}
    choices, keepers = [], []
    for member, target, identity in people.values():
        if member.id not in active and A.may_start_member_tag(access, board, target, "radio", "in"):
            choices.append(identity)
        if result["actions"]["handover"] and A.may_receive_tag_board(board, member):
            keepers.append(identity)
    # A scoped manager needs a unit for a new guest. Send the permitted IDs
    # with the action, so the client never has to reconstruct their grant.
    guest_units = [unit_id for unit_id in sorted(access.roster_units)
                   if A.may_add_tag_guest(access, board, A.MemberTarget(0, "external", frozenset({unit_id})))]
    request = await service_requests.request_response(
        db, await service_requests.load_request(db, board_id=board.id))
    return dict(**result, request=request, tags=rows, handovers=handovers, tag_choices=choices, keeper_choices=keepers,
                guest_unit_ids=guest_units)


# ========== LIVE UPDATES ==========

async def live_updates(db, board, user_ids, *, row=None, handover=None, reload=False):
    """Prepare each viewer's data from the same snapshot as the write.
    The route sends it only after commit. No query per viewer or socket.
    reload tells the app that many rows changed at once."""
    viewers = await A.tag_board_viewers(db, board, user_ids)
    if not viewers:
        return {}
    first, _ = next(iter(viewers.values()))
    common = (await headers(db, first, [board], full=True, credit=False))[0]
    defaults = await _report_defaults(db, board, common, [viewer for viewer, _ in viewers.values()])
    credit_people = await training_sessions.credit_people(db, first, board)
    claims = await _claims(db, [board], [viewer.membership_id for viewer, _ in viewers.values()],
                           ZoneInfo(first.team_timezone))
    pending, visits = (await db.execute(select(
        func.count(case((TeamMemberTag.pending.is_(True), 1))), func.count()).where(
        TeamMemberTag.board_id == board.id, TeamMemberTag.voided_at.is_(None)))).one()
    meetings = await _tablet_meetings(db, [board])
    if row is not None:
        visit = await _existing(db, board, row["id"])
        _, target, _ = await _person(db, first, visit.membership_id)
        # The writer's row is already filtered to what the writer may see.
        # Start from the register so each viewer gets their own REST answer.
        held = (await held_equipment(db, board.team_id))[visit.membership_id]
    # Match the REST schemas, including date and time formatting.
    if handover is not None:
        handover = S.TeamTagEventResponse(**handover).model_dump(mode="json")
    messages = {}
    for user_id, (viewer, own) in viewers.items():
        # The writer's membership, actions and equipment visibility never
        # determine the receiving viewer's buttons or warning.
        notes = A.may_see_tag_notes(viewer, board, own.confirmed)
        current = dict(common, my_membership_id=viewer.membership_id,
                       actions=_board_actions(viewer, board, True, own, bool(visits)),
                       tablets=_tablets(viewer, board, meetings), my_claim=_own_claim(claims, board, viewer, own),
                       pending_count=_pending_count(viewer, board, pending))
        current.update(defaults.get(user_id, {}))
        current["actions"]["give_training_credit"] = A.may_give_activity_training_credit(viewer, board)
        current["training_credit"] = training_sessions.visible_credit(viewer, credit_people) if credit_people else None
        current = S.TeamTagBoardHeader(**current).model_dump(mode="json")
        if row is not None and A.may_see_tag_visit(viewer, board, target, visit):
            data = dict(row, actions=_tag_actions(viewer, board, target, visit, row["unanswered"], own),
                        **_equipment_fields(viewer, board, visit, held))
            if not notes:
                data["events"] = _without_notes(row["events"])
            messages[user_id] = dict(type="member_tag_changed", header=current,
                                     data=S.TeamMemberTagResponse(**data).model_dump(mode="json"))
        else:
            messages[user_id] = dict(type="tag_board_changed", data=current)
            if handover:
                messages[user_id]["handover"] = handover if notes else dict(handover, note=None)
            if reload:
                messages[user_id]["reload"] = True
    return messages


# ========== BOARD WRITES ==========

async def open_board(db, access, user, data, *, plan=None):
    """plan: the planned activity being started, whose place was checked when it was planned."""
    if not A.may_open_tag_board(access):
        raise HTTPException(403, DENIED)
    # A second tap, or two people starting the same thing at once: under the
    # team lock, whoever comes second is shown what they had not seen. Every
    # teammate may read these names (list_boards).
    current = (await db.scalars(select(TeamTagBoard).where(
        TeamTagBoard.team_id == access.team_id, TeamTagBoard.closed_at.is_(None)).order_by(TeamTagBoard.id))).all()
    unseen = [board for board in current if board.id not in data.seen_open_ids]
    if unseen:
        raise HTTPException(409, {
            "message": "Another activity is already open.",
            "open_activities": [dict(id=board.id, name=board.name, kind=board.kind) for board in unseen]})
    # The link is optional and must not expose another team's net.
    if data.net_id is not None:
        linked = await db.scalar(select(Net.id).where(Net.id == data.net_id, Net.team_id == access.team_id))
        if linked is None:
            raise HTTPException(422, "Choose a net linked to this team.")
    fields = data.model_dump(exclude={"place", "purposes", "notes", "seen_open_ids", "training_session"})
    fields["is_meeting"] = data.is_meeting
    if data.check_minutes is None:
        # People sitting in a room are never overdue.
        fields["check_minutes"] = 0 if data.is_meeting else access.tag_board_check_minutes
    if plan is not None:
        # A drill's or activation's place is where to go first. Each person still says where they are.
        fields.update(location_id=plan.location_id, place_text=plan.place_text,
                      purposes=plan.purposes or STARTING_PURPOSES.get(plan.kind, []))
    elif data.is_meeting:
        fields.update(await meeting_fields(db, access, data))
    elif data.kind is not None:
        fields["purposes"] = data.purposes or STARTING_PURPOSES[data.kind]
    fields["training_session"] = (plan.training_session if plan is not None else
                                  await training_sessions.fields(db, access, fields.get("purposes") or [], data))
    board = TeamTagBoard(team_id=access.team_id, opened_at=now(), opened_by_id=user.id, keeper_id=user.id,
                         **fields)
    db.add(board)
    await db.flush()
    record_team_history(db, access.team_id, "team.tag_board_opened", user, details={
        "board_id": board.id, "kind": board.kind})
    return board


async def change_kind(db, access, board, user, data):
    """Correct what an activity was started as."""
    if not A.may_change_activity_kind(access, board):
        raise HTTPException(403, DENIED)
    meeting = data.kind in S.MEETING_KINDS
    crossing = meeting != board.is_meeting
    if data.place is not None and not (crossing and meeting):
        raise HTTPException(422, "The place can't be changed here.")
    if crossing:
        listed = await db.scalar(select(TeamMemberTag.id).where(
            TeamMemberTag.board_id == board.id, TeamMemberTag.voided_at.is_(None)).limit(1))
        if not A.may_change_activity_line(access, board, listed is not None):
            raise HTTPException(409, "Once someone is tagged in, or it has closed, a meeting or work session can't "
                                     "become a drill or activation, or the other way around.")
        if meeting and data.place is None:
            raise HTTPException(422, "Choose the meeting's place.")
        # From here it runs as the other sort does, so it starts as that sort starts.
        board.is_meeting = meeting
        board.check_minutes = 0 if meeting else access.tag_board_check_minutes
        board.on_tablets = False
        if meeting:
            await _check_location(db, access, data.place.location_id)
        board.location_id = data.place.location_id if meeting else None
        board.place_text = data.place.place_text if meeting else None
    # Purposes somebody chose stay. The ones it merely started with do not.
    if crossing or (board.purposes or []) == STARTING_PURPOSES.get(board.kind, []):
        board.purposes = STARTING_PURPOSES.get(data.kind, [])
    if "training" not in (board.purposes or []):
        board.training_session = None
    was, board.kind = board.kind, data.kind
    if was != data.kind:
        record_team_history(db, board.team_id, "team.activity_kind_changed", user, details={
            "board_id": board.id, "from": was, "to": data.kind})
    await db.flush()


async def choose_tablet_meeting(db, access, board, user):
    """The team's sign-in tablets show this meeting until it closes or
    somebody chooses another."""
    if not A.may_choose_tablet_meeting(access, board):
        raise HTTPException(403, DENIED)
    for other in await open_meetings(db, board.team_id):
        other.on_tablets = other.id == board.id
    record_team_history(db, board.team_id, "team.tag_device_meeting_chosen", user, details={"board_id": board.id})
    await db.flush()


async def meeting_fields(db, access, data):
    """A meeting's place, purposes and notes as columns."""
    await _check_location(db, access, data.place.location_id)
    return dict(location_id=data.place.location_id, place_text=data.place.place_text,
                purposes=data.purposes, notes=data.notes or None)


async def handover(db, access, board, user, data):
    """ICS transfer of command (5.19): record the briefing and announced
    effective time. A new arrival never replaces the keeper by itself."""
    if not A.may_hand_over_tag_board(access, board):
        raise HTTPException(403, DENIED)
    member, _, _ = await _person(db, access, data.membership_id)
    if not A.may_receive_tag_board(board, member):
        raise HTTPException(422, "Choose another teammate with a linked account.")
    recorded = now()
    effective = data.effective_at or recorded
    previous = await db.scalar(select(func.max(TeamMemberTagEvent.at)).where(
        TeamMemberTagEvent.board_id == board.id, TeamMemberTagEvent.kind == "handover"))
    if not (previous or board.opened_at) <= effective <= recorded:
        raise HTTPException(422, "Choose a time between when this person took over and now.")
    old = board.keeper_id
    board.keeper_id = member.user_id
    transfer = TeamMemberTagEvent(
        board_id=board.id, kind="handover", at=effective, recorded_at=recorded,
        recorded_by_id=user.id, channel="in_person", note=data.briefing,
        from_keeper_id=old, to_keeper_id=board.keeper_id)
    db.add(transfer)
    record_team_history(db, board.team_id, "team.tag_board_handover", user, details={
        "board_id": board.id, "from_keeper_id": old, "to_keeper_id": board.keeper_id, "effective_at": effective})
    await db.flush()
    return _event_response(transfer, account_label(user), ZoneInfo(access.team_timezone))


async def _on_the_roster(db, access, board, name):
    """The teammates this recorder could tag in here whose name or callsign
    was typed as a guest's. Anyone else on the roster is never mentioned."""
    typed = " ".join(name.split()).casefold()
    words = {word.strip("(),").upper() for word in name.split()}
    listed = set(await db.scalars(select(TeamMemberTag.membership_id).where(
        TeamMemberTag.board_id == board.id, TeamMemberTag.state.in_(OPEN_STATES), TeamMemberTag.voided_at.is_(None))))
    return [identity for member, target, identity in (await _people(db, access)).values()
            if (" ".join((identity["name"] or "").split()).casefold() == typed
                or (identity["callsign"] and identity["callsign"].upper() in words))
            and member.id not in listed and member.stage in A.TEAMMATE_STAGES
            and A.may_start_member_tag(access, board, target, "radio", "in")]


async def add_guest(db, access, board, user, data):
    # A unit manager must place the new record in a unit they cover. A
    # keeper can add a guest without gaining general unit assignment rights.
    units = [data.unit_id] if data.unit_id is not None else []
    target = A.MemberTarget(0, "external", frozenset(units))
    if not A.may_add_tag_guest(access, board, target):
        raise HTTPException(403, DENIED)
    if units:
        unit = await get_team_unit(db, board.team_id, data.unit_id)
        if unit.archived_at:
            raise HTTPException(422, "Choose a unit that is in use.")
    # A member typed in as a guest would be on the board as a second person.
    if not data.not_on_roster and (found := await _on_the_roster(db, access, board, data.name)):
        raise HTTPException(409, {"message": "This person is on the roster.", "on_roster": found})
    member = await new_guest(db, board, user, data, units)
    return dict(membership_id=member.id, name=data.name, callsign=None)


async def new_guest(db, board, user, data, units=()):
    member, _ = await new_member_record(db, board.team_id, user, stage="external", unit_ids=units,
                                        profile_fields=dict(first_name=data.name, guest_agency=data.agency,
                                                            guest_title=data.title, phone_cell=data.phone,
                                                            email=data.email))
    record_team_history(db, board.team_id, "team.tag_guest_added", user, member, {"board_id": board.id})
    return member


async def close_board(db, access, board, user, data):
    if not A.may_close_tag_board(access, board):
        raise HTTPException(403, DENIED)
    visits = (await db.scalars(select(TeamMemberTag).where(
        TeamMemberTag.board_id == board.id, TeamMemberTag.state.in_(OPEN_STATES),
        TeamMemberTag.voided_at.is_(None)).order_by(TeamMemberTag.id))).all()
    ids = [visit.membership_id for visit in visits]
    # Compare both ways, even when the last person has since left.
    if set(data.acknowledged_membership_ids) != set(ids):
        people = await _people(db, access, ids)
        places = await _places(db, board.team_id)
        raise HTTPException(409, {"open_tags": [
            dict(**people[visit.membership_id][2], place=_place(visit, places), state=visit.state)
            for visit in visits]})
    # A roll call still open ends here, so whoever never answered is recorded.
    if board.roll_call_started_at is not None:
        await _finish_roll_call(db, board, user)
    board.closed_at = now()
    board.closed_by_id = user.id
    board.closed_with_open_tags = bool(ids)
    board.on_tablets = False
    for visit in visits:
        visit.open_at_close = True
        visit.version += 1
    record_team_history(db, board.team_id, "team.tag_board_closed", user, details={
        "board_id": board.id, "acknowledged_membership_ids": ids})
    await db.flush()


# ========== ROLL CALL ==========

def _board_event(board, user, kind, at, visit=None):
    return TeamMemberTagEvent(board_id=board.id, member_tag_id=visit.id if visit else None, kind=kind,
                              at=at, recorded_at=at, recorded_by_id=user.id, channel="board")


async def start_roll_call(db, access, board, user):
    """Everyone with an open tag starts unanswered (accountability.py)."""
    if not A.may_close_tag_board(access, board):
        raise HTTPException(403, DENIED)
    if not A.may_start_roll_call(access, board):
        raise HTTPException(409, "A roll call is already open.")
    board.roll_call_started_at = now()
    visits, _ = await open_visits(db, board, board.roll_call_started_at)
    db.add(_board_event(board, user, "roll_call_started", board.roll_call_started_at))
    record_team_history(db, board.team_id, "team.tag_roll_call_started", user, details={
        "board_id": board.id, "called": len(visits)})
    await db.flush()


async def _finish_roll_call(db, board, user):
    """Record who never answered on their own tags. Team history gets counts only."""
    recorded = now()
    visits, status = await open_visits(db, board, recorded)
    missing = [visit for visit in visits if status[visit.id].unanswered]
    for visit in missing:
        db.add(_board_event(board, user, "roll_call_unanswered", recorded, visit))
    db.add(_board_event(board, user, "roll_call_ended", recorded))
    board.roll_call_started_at = None
    record_team_history(db, board.team_id, "team.tag_roll_call_ended", user, details={
        "board_id": board.id, "unanswered": len(missing)})
    await db.flush()


async def end_roll_call(db, access, board, user):
    if not A.may_close_tag_board(access, board):
        raise HTTPException(403, DENIED)
    if not A.may_end_roll_call(access, board):
        raise HTTPException(409, "This roll call has ended.")
    await _finish_roll_call(db, board, user)


async def cancel_roll_call(db, access, board, user):
    """Stop a roll call without recording anyone as unanswered, for one started
    by mistake. An answer already given stays: that person was heard from."""
    if not A.may_close_tag_board(access, board):
        raise HTTPException(403, DENIED)
    if not A.may_end_roll_call(access, board):
        raise HTTPException(409, "This roll call has ended.")
    db.add(_board_event(board, user, "roll_call_cancelled", now()))
    board.roll_call_started_at = None
    record_team_history(db, board.team_id, "team.tag_roll_call_cancelled", user, details={"board_id": board.id})
    await db.flush()


# ========== VISITS AND EVENTS ==========

async def _check_location(db, access, location_id, current=None):
    """A place somebody picks. A member is never told the name of a location
    the team doesn't staff (locations.member_can_read), and a visit shows its
    place's name, so to them it doesn't exist. current is where the visit
    already is: whoever is changing something else there may leave it."""
    if location_id is None:
        return
    # Only query identity. No address or access notes enter the board.
    query = select(TeamLocation.id).where(
        TeamLocation.team_id == access.team_id, TeamLocation.id == location_id, TeamLocation.archived_at.is_(None))
    if location_id != current and not A.may_see_location_details(access):
        query = query.where(TeamLocation.is_supported.is_(True))
    if await db.scalar(query) is None:
        raise HTTPException(422, "Choose a current location on this team.")


async def _set_place(db, access, visit, place):
    if place is None:
        raise HTTPException(422, "Choose a place.")
    await _check_location(db, access, place.location_id, visit.location_id)
    visit.location_id = place.location_id
    visit.place_text = place.place_text
    visit.mobile = place.mobile


def _check_times(visit, recorded):
    times = [time for time in (visit.en_route_at, visit.in_at, visit.out_at) if time is not None]
    if times != sorted(times) or times[-1] > recorded:
        raise HTTPException(422, "Enter times in order, up to now.")


async def _record(db, access, board, person, visit, user, data, kind, at, recorded, note, *, device_id=None):
    """Flush both rows before reading back, including with autoflush disabled.
    A change made at a sign-in tablet has a device_id and no user."""
    _check_times(visit, recorded)
    await db.flush()
    db.add(TeamMemberTagEvent(board_id=board.id, member_tag_id=visit.id, kind=kind,
                              at=at, recorded_at=recorded, recorded_by_id=user.id if user is not None else None,
                              recorded_by_device_id=device_id, channel=data.channel,
                              note=note, travel_minutes=getattr(data, "travel_minutes", None)))
    await db.flush()
    rows, _ = await _rows(db, access, board, [visit], {visit.membership_id: person}, single=True)
    return rows[0]


async def _existing(db, board, member_tag_id):
    visit = await db.scalar(select(TeamMemberTag).where(
        TeamMemberTag.id == member_tag_id, TeamMemberTag.board_id == board.id))
    if visit is None:
        raise HTTPException(404, "Member tag not found.")
    return visit


async def _apply_fields(db, access, visit, data, *, skip_place=False):
    if "place" in data.model_fields_set and not skip_place:
        await _set_place(db, access, visit, data.place)
    for field in ("task_label", "travel_minutes", "expected_out_at", "expected_in_at"):
        if field in data.model_fields_set:
            setattr(visit, field, getattr(data, field))


# ---------- One activity at a time ----------

async def last_board_named(db, access, name, exclude_id=None):
    """The newest board of this name whose people the viewer may see, or None."""
    wanted = name.strip().casefold()
    mine = set(await db.scalars(select(TeamMemberTag.board_id).where(
        TeamMemberTag.membership_id == access.membership_id, *COUNTED)))
    for board in await db.scalars(select(TeamTagBoard).where(
            TeamTagBoard.team_id == access.team_id).order_by(TeamTagBoard.opened_at.desc(), TeamTagBoard.id.desc())):
        if (board.id != exclude_id and board.name.strip().casefold() == wanted
                and A.may_see_tag_people(access, board, board.id in mine)):
            return board
    return None


async def _check_not_here(db, board, membership_id):
    if await db.scalar(select(TeamMemberTag.id).where(
            TeamMemberTag.board_id == board.id, TeamMemberTag.membership_id == membership_id,
            TeamMemberTag.state.in_(OPEN_STATES), TeamMemberTag.voided_at.is_(None))) is not None:
        raise HTTPException(409, ALREADY_ON)


async def open_elsewhere(db, board, membership_id):
    """(visit, its board) when the person has an open tag at another of the
    team's open activities, or None. A tag left open on one that has closed
    holds nobody back."""
    row = (await db.execute(select(TeamMemberTag, TeamTagBoard).join(
        TeamTagBoard, TeamTagBoard.id == TeamMemberTag.board_id).where(
        TeamTagBoard.team_id == board.team_id, TeamTagBoard.id != board.id, TeamTagBoard.closed_at.is_(None),
        TeamMemberTag.membership_id == membership_id, TeamMemberTag.state.in_(OPEN_STATES),
        TeamMemberTag.voided_at.is_(None)).order_by(TeamMemberTag.id).limit(1))).first()
    return None if row is None else (row[0], row[1])


def _move_reference(board, visit):
    """Names the visit a move would end, as it is now. Keyed with the server's
    secret: a recorder who may not know where the person is learns nothing
    from it."""
    text = f"tag-move:{board.id}:{visit.id}:{visit.version}"
    return hmac.new(settings.secret_key.encode(), text.encode(), hashlib.sha256).hexdigest()[:40]


async def _sees_people(db, access, other):
    """Any member may start an activity, so its keeper is not told where people
    are unless they may see them there."""
    participating = await db.scalar(select(TeamMemberTag.id).where(
        TeamMemberTag.board_id == other.id, TeamMemberTag.membership_id == access.membership_id, *COUNTED).limit(1))
    return A.may_see_tag_people(access, other, participating is not None)


async def _where_they_are(db, access, board, visit, other):
    """What the question may say."""
    sees = await _sees_people(db, access, other)
    held = []
    if A.may_see_tag_equipment(access, board, visit.membership_id):
        held = (await held_equipment(db, board.team_id))[visit.membership_id]
    return dict(activity=other.name if sees else None, state=visit.state if sees else None,
                reference=_move_reference(board, visit), held_equipment=held,
                equipment_note=EQUIPMENT_NOTE if held else None)


async def _leave_elsewhere(db, access, board, person, user, data, at, recorded):
    """Tag the person out of the other activity they are at, once whoever is
    recording has said yes to that visit. Returns (that board, its row), or
    None when they are nowhere else.

    The recorder needs no rights over the other board: the person is standing
    in front of them, so they are not there."""
    found = await open_elsewhere(db, board, data.membership_id)
    if found is None:
        if data.moving_from is None:
            return None
        # They left, or it closed, after the question was asked.
        raise HTTPException(409, {"message": "This person is no longer tagged in at the other activity.",
                                  "elsewhere": None})
    visit, other = found
    if data.moving_from is None or not hmac.compare_digest(
            data.moving_from.encode(), _move_reference(board, visit).encode()):
        raise HTTPException(409, {"message": STILL_ELSEWHERE,
                                  "elsewhere": await _where_they_are(db, access, board, visit, other)})
    # Whether a typed time is too early would say when they arrived there.
    if data.at is not None and not await _sees_people(db, access, other):
        raise HTTPException(422, MOVE_NOW)
    if at < (visit.in_at or visit.en_route_at):
        raise HTTPException(422, "Enter a time after they tagged in at the other activity.")
    leaving = SimpleNamespace(kind="out", channel=data.channel, note=MOVED_NOTE, place=None,
                              model_fields_set=frozenset())
    return other, await transition(db, access, other, person, visit, user, leaving, at, recorded)


async def new_visit(db, board, membership_id):
    """The person's next visit, not saved yet. Every open tag starts here, so
    this is where a second one is refused, on this board or any other."""
    await _check_not_here(db, board, membership_id)
    if await open_elsewhere(db, board, membership_id) is not None:
        raise HTTPException(409, STILL_ELSEWHERE)
    scope = (TeamMemberTag.board_id == board.id, TeamMemberTag.membership_id == membership_id)
    # Voided visits keep their number forever, even when the person returns.
    last = await db.scalar(select(func.max(TeamMemberTag.ordinal)).where(*scope))
    return TeamMemberTag(board_id=board.id, membership_id=membership_id, ordinal=(last or 0) + 1)


async def transition(db, access, board, person, visit, user, data, at, recorded, *, device_id=None):
    """Make one change the caller has already allowed: a signed-in person's
    (change_tag) or a sign-in tablet's (tag_devices.tag). visit is an existing
    one, or new_visit's."""
    starting = visit.id is None
    if not starting:
        visit.version += 1
    elif data.place is None:
        # Everyone at a meeting is at its place unless they say otherwise.
        if not board.is_meeting:
            raise HTTPException(422, "Choose a place.")
        visit.location_id, visit.place_text = board.location_id, board.place_text
    await _apply_fields(db, access, visit, data, skip_place=starting and data.place is None)
    # A move leaves arrival and duration intact.
    if data.kind == "moved":
        if not visit.in_at <= at <= recorded:
            raise HTTPException(422, "Choose a move time between arrival and now.")
        # An older report entered late would become where they are now.
        last = await db.scalar(select(func.max(TeamMemberTagEvent.at)).where(
            TeamMemberTagEvent.member_tag_id == visit.id, TeamMemberTagEvent.kind == "moved"))
        if last is not None and at < last:
            raise HTTPException(422, "Enter a time after their last move.")
    else:
        visit.state = data.kind
        setattr(visit, data.kind + "_at", at)
    if starting:
        db.add(visit)
    return await _record(db, access, board, person, visit, user, data, data.kind, at, recorded, data.note,
                         device_id=device_id)


async def change_tag(db, access, board, user, data):
    """Self and assisted tagging share the entire state machine. Returns
    (the visit's row, what they left to come here): see _leave_elsewhere."""
    # A teammate without assisted access cannot probe the roster by ID.
    if not A.may_assist_tags(access, board):
        requested = A.MemberTarget(data.membership_id, access.stage)
        if not A.may_change_tag(access, board, requested, data.channel, data.kind):
            raise HTTPException(403, DENIED)
    person = await _person(db, access, data.membership_id)
    target = person[1]
    if not A.may_change_tag(access, board, target, data.channel, data.kind):
        raise HTTPException(403, DENIED)
    recorded = now()
    at = (data.at or recorded).astimezone(timezone.utc)
    left = None
    # A second arrival needs a separate visit only after the first one ended.
    if data.member_tag_id is None:
        if not A.may_start_member_tag(access, board, target, data.channel, data.kind):
            raise HTTPException(403, DENIED)
        await _check_not_here(db, board, data.membership_id)
        left = await _leave_elsewhere(db, access, board, person, user, data, at, recorded)
        visit = await new_visit(db, board, data.membership_id)
    else:
        visit = await _existing(db, board, data.member_tag_id)
        if visit.membership_id != data.membership_id:
            raise HTTPException(404, "Member tag not found.")
        check_version(visit, data.version)
        if not A.may_transition_tag(access, board, target, visit, data.channel, data.kind):
            raise HTTPException(409, "This tag cannot make that change.")
    return await transition(db, access, board, person, visit, user, data, at, recorded), left


async def correct_tag(db, access, board, user, member_tag_id, data, *, void=False):
    """An edit corrects facts already recorded. It cannot add or remove a
    transition. Voiding strikes a visit without erasing the original."""
    # Refuse before looking up any people's records for a header-only viewer.
    if not A.may_assist_tags(access, board):
        raise HTTPException(403, DENIED)
    visit = await _existing(db, board, member_tag_id)
    person = await _person(db, access, visit.membership_id)
    kind = "voided" if void else "edited"
    if not A.may_transition_tag(access, board, person[1], visit, data.channel, kind):
        raise HTTPException(403, DENIED)
    check_version(visit, data.version)
    recorded = now()
    # The reason lives only in the encrypted event note.
    if void:
        visit.voided_at = recorded
        note = data.reason
        record_team_history(db, board.team_id, "team.member_tag_voided", user, person[0],
                            {"board_id": board.id, "member_tag_id": visit.id})
    else:
        fields = data.model_fields_set - {"channel", "version", "note"}
        if not fields:
            raise HTTPException(422, "Choose a field to change.")
        for field in fields & {"en_route_at", "in_at", "out_at"}:
            value = getattr(data, field)
            if value is None or getattr(visit, field) is None:
                raise HTTPException(422, "Only recorded times can be corrected.")
            setattr(visit, field, value.astimezone(timezone.utc))
        if "expected_in_at" in fields and visit.en_route_at is None:
            raise HTTPException(422, "Only someone who reported En route has an expected arrival.")
        await _apply_fields(db, access, visit, data)
        if fields == {"expected_out_at"}:
            kind = "expected_out_changed"
        elif fields == {"expected_in_at"}:
            kind = "expected_in_changed"
        note = data.note
    visit.version += 1
    return await _record(db, access, board, person, visit, user, data, kind, recorded, recorded, note)


# ---------- Striking a visit that began as a move ----------

async def _left_to_come_here(db, board, visit):
    """(the visit it left, its board) when this visit began by moving the
    person from another activity, or None. _leave_elsewhere and
    the arrival are written together, so the two events share the moment they
    were recorded, the recorder and the channel. The note says so too, but
    retention clears notes."""
    event = TeamMemberTagEvent
    began = (await db.execute(select(
        event.id, event.kind, event.recorded_at, event.recorded_by_id, event.recorded_by_device_id, event.channel)
        .where(event.member_tag_id == visit.id).order_by(event.id).limit(1))).first()
    # A tablet never moves anyone.
    if began is None or began.kind not in OPEN_STATES or began.recorded_by_device_id is not None:
        return None
    row = (await db.execute(select(TeamMemberTag, TeamTagBoard).select_from(event)
        .join(TeamMemberTag, TeamMemberTag.id == event.member_tag_id)
        .join(TeamTagBoard, TeamTagBoard.id == TeamMemberTag.board_id).where(
            TeamTagBoard.team_id == board.team_id, TeamTagBoard.id != board.id,
            TeamMemberTag.membership_id == visit.membership_id, event.kind == "out", event.id < began.id,
            event.recorded_at == began.recorded_at, event.recorded_by_id == began.recorded_by_id,
            event.recorded_by_device_id.is_(None), event.channel == began.channel)
        .order_by(event.id.desc()).limit(1))).first()
    return None if row is None else tuple(row)


async def _back_after_void(db, board, visit):
    """(whether this visit began as a move, the (visit, its board) that
    striking it puts them back on or None)."""
    found = await _left_to_come_here(db, board, visit)
    if found is None:
        return False, None
    left, other = found
    if other.closed_at is not None or left.voided_at is not None or left.state != "out":
        return True, None
    # Nowhere else since. A meeting typed in afterward says nothing about now.
    if await db.scalar(select(TeamMemberTag.id).join(TeamTagBoard, TeamTagBoard.id == TeamMemberTag.board_id).where(
            TeamTagBoard.team_id == board.team_id, TeamTagBoard.logged_at.is_(None),
            TeamMemberTag.membership_id == visit.membership_id, TeamMemberTag.id > visit.id, *COUNTED).limit(1)) is not None:
        return True, None
    return True, (left, other)


def _state_before_leaving(visit):
    return "in" if visit.in_at else "en_route"


async def _after_void(db, access, visit, moved, back):
    """What striking the visit does to where the person is, for whoever may
    strike it. The other activity, and what the person was doing there, only to
    someone who may see it, as in _where_they_are."""
    if back is not None:
        left, other = back
        if not await _sees_people(db, access, other):
            return dict(state="elsewhere", activity=None, nowhere=False)
        return dict(state=_state_before_leaving(left), nowhere=False, activity=other.name)
    return dict(state=None, activity=None, nowhere=moved and visit.state in OPEN_STATES)


async def after_void(db, access, board, member_tag_id):
    """The same answer before it is struck."""
    if not A.may_assist_tags(access, board):
        raise HTTPException(403, DENIED)
    visit = await _existing(db, board, member_tag_id)
    person = await _person(db, access, visit.membership_id)
    if not A.may_transition_tag(access, board, person[1], visit, "radio", "voided"):
        raise HTTPException(403, DENIED)
    result = await _after_void(db, access, visit, *await _back_after_void(db, board, visit))
    result["training_credit"] = await training_sessions.after_void(db, access, board, visit, person[1])
    return result


async def void_tag(db, access, board, user, member_tag_id, data):
    """(the struck row and what became of the person, (board, row) they went
    back to or None). Striking a mistaken move undoes both halves: a person who
    never left would otherwise be shown nowhere. The departure stays in the
    history, and as with the move itself the recorder needs no rights there."""
    row = await correct_tag(db, access, board, user, member_tag_id, data, void=True)
    visit = await _existing(db, board, member_tag_id)
    moved, back = await _back_after_void(db, board, visit)
    row["after_void"] = await _after_void(db, access, visit, moved, back)
    person = await _person(db, access, visit.membership_id)
    effect, files = await training_sessions.correct_credit(db, access, board, user, visit, person,
                                                           data.remove_training_credit)
    row["after_void"]["training_credit"] = effect
    if back is None:
        return row, None, files
    left, other = back
    # From the visit itself: the answer above may be hiding it from the viewer.
    left.state, left.out_at = _state_before_leaving(left), None
    left.version += 1
    recorded = now()
    person = await _person(db, access, left.membership_id)
    return row, (other, await _record(db, access, other, person, left, user, SimpleNamespace(channel=data.channel),
                                      "restored", recorded, recorded, None)), files


async def mark_heard(db, access, board, user, member_tag_id, data):
    """Record contact with someone still on the board. The visit itself does
    not change, so its version stays and nobody's open form goes stale."""
    mine = data.channel == "self"
    # Refuse before looking up any people's records for a header-only viewer.
    if not mine and not A.may_assist_tags(access, board):
        raise HTTPException(403, DENIED)
    visit = await db.scalar(select(TeamMemberTag).where(
        TeamMemberTag.id == member_tag_id, TeamMemberTag.board_id == board.id))
    if mine and (visit is None or visit.membership_id != access.membership_id):
        raise HTTPException(403, DENIED)
    if visit is None:
        raise HTTPException(404, "Member tag not found.")
    if mine and board.closed_at is None and board.roll_call_started_at is None:
        raise HTTPException(409, "This roll call has ended.")
    person = await _person(db, access, visit.membership_id)
    if not A.may_mark_heard(access, board, person[1], visit, data.channel):
        raise HTTPException(403, DENIED)
    recorded = now()
    at = (data.at or recorded).astimezone(timezone.utc)
    if not (visit.en_route_at or visit.in_at) <= at <= recorded:
        raise HTTPException(422, "Choose a time between when the tag began and now.")
    return await _record(db, access, board, person, visit, user, data, "heard", at, recorded, data.note)
