"""County representation at a section's meetings, read from its sign-in sheets."""
import json
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import false, or_, select
from sqlalchemy.orm import load_only

from app.models import (
    Team, TeamAppointment, TeamMembership, TeamMemberProfile, TeamMemberTag, TeamPolicySetting,
    TeamSectionCounty, TeamSectionLink, TeamSectionMeetingCounty, TeamTagBoard, User,
)
from app.teams import access as A, county_sheets, tag_boards
from app.teams.constants import TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.hours import parse_period
from app.teams.maintenance import local_day, team_zone
from app.teams.members import _is_current, check_version
from app.teams.people import display_callsign, display_name
from app.teams.policy import settings_dict
from app.teams.section_report import callsigns_in

SHARE = "section_share.meeting_attendance"
LABELS = {"present": "Present", "not_recorded": "Not recorded", "not_shared": "Not shared",
          "no_ec": "No EC", "not_linked": "Not linked yet"}


def _meeting_scope(team_id):
    return TeamTagBoard.team_id == team_id, TeamTagBoard.kind == "meeting"


async def _meetings(db, team_id, zone, month):
    end_month, last = parse_period(month)
    # Eleven earlier months plus the selected one. Use the section's calendar
    # boundaries before converting to UTC, including across clock changes.
    start_month = end_month.month % 12 + 1
    first = end_month.replace(year=end_month.year - (start_month != 1), month=start_month)
    lower = datetime.combine(first, time.min, ZoneInfo(zone)).astimezone(timezone.utc)
    upper = datetime.combine(last + timedelta(days=1), time.min, ZoneInfo(zone)).astimezone(timezone.utc)
    return (await db.scalars(select(TeamTagBoard).options(load_only(
        TeamTagBoard.name, TeamTagBoard.opened_at, TeamTagBoard.closed_at)).where(
        *_meeting_scope(team_id), TeamTagBoard.opened_at >= lower, TeamTagBoard.opened_at < upper)
        .order_by(TeamTagBoard.opened_at.desc(), TeamTagBoard.id.desc()))).all()


def _identities(statement):
    # The section learns only a representative's identity and qualifying titles.
    return statement.outerjoin(User, User.id == TeamMembership.user_id).outerjoin(
        TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id).options(
        load_only(TeamMembership.user_id), load_only(User.name, User.callsign),
        load_only(TeamMemberProfile.first_name, TeamMemberProfile.last_name, TeamMemberProfile.callsign))


def _sign(callsign):
    return (callsign or "").strip().casefold()


async def _arrivals(db, meetings):
    """Index arrivals by both kinds of identity. A callsign can stand in for
    an account only if one side of the match has no account."""
    rows = await db.execute(_identities(
        select(TeamMemberTag.board_id, TeamMembership, User, TeamMemberProfile)
        .join(TeamMembership, TeamMembership.id == TeamMemberTag.membership_id)).where(
        TeamMemberTag.board_id.in_([board.id for board in meetings]),
        TeamMemberTag.in_at.is_not(None), *tag_boards.COUNTED).order_by(TeamMemberTag.id))
    accounts, callsigns, unlinked = defaultdict(set), defaultdict(dict), defaultdict(set)
    for board_id, member, user, profile in rows:
        callsign = display_callsign(member, user, profile)
        sign = _sign(callsign)
        if member.user_id is not None:
            accounts[board_id].add(member.user_id)
        if sign:
            callsigns[board_id].setdefault(sign, dict(name=display_name(member, user, profile),
                                                     callsign=callsign, titles=[]))
            if member.user_id is None:
                unlinked[board_id].add(sign)
    return accounts, callsigns, unlinked


async def _appointments(db, team_ids, meetings, zone):
    dates = [false()]
    if meetings:
        first, last = (local_day(board.opened_at, zone) for board in (meetings[-1], meetings[0]))
        dates = [or_(TeamAppointment.starts_on.is_(None), TeamAppointment.starts_on <= last),
                 or_(TeamAppointment.ends_on.is_(None), TeamAppointment.ends_on >= first)]
    people = defaultdict(dict)
    rows = await db.execute(_identities(
        select(TeamMembership.team_id, TeamAppointment, TeamMembership, User, TeamMemberProfile)
        .join(TeamMembership, TeamMembership.id == TeamAppointment.membership_id)).where(
        TeamMembership.team_id.in_(team_ids), TeamMembership.stage.in_(TEAMMATE_STAGES),
        TeamAppointment.pending_since.is_(None), *dates,
    ).order_by(TeamMembership.id, TeamAppointment.id))
    for team_id, title, member, user, profile in rows:
        if member.id not in people[team_id]:
            people[team_id][member.id] = (
                member.user_id, display_name(member, user, profile), display_callsign(member, user, profile), [])
        people[team_id][member.id][3].append(title)
    return {team_id: members.values() for team_id, members in people.items()}


def _representatives(board_id, day, people, arrivals):
    accounts, callsigns, unlinked = arrivals
    out = []
    for account, name, callsign, titles in people:
        sign = _sign(callsign)
        if account is None:
            matched = sign in callsigns.get(board_id, {})
        else:
            matched = account in accounts.get(board_id, ()) or sign in unlinked.get(board_id, ())
        if matched:
            current = list(dict.fromkeys(title.title for title in titles if _is_current(title, day)))
            if current:
                out.append(dict(name=name, callsign=callsign, titles=current))
    return out


def _before_link(board, link, listed):
    return not listed and link.accepted_at is not None and board.opened_at < link.accepted_at


async def build(db, section, access, user, month):
    zone = access.team_timezone
    meetings = await _meetings(db, section.id, zone, month)
    days = {board.id: local_day(board.opened_at, zone) for board in meetings}
    pairs = await county_sheets.county_teams(db, section)
    teams = {team.id: team for _, team in pairs if team is not None}
    links = {link.team_id: link for link in await db.scalars(select(TeamSectionLink).where(
        TeamSectionLink.section_team_id == section.id, TeamSectionLink.team_id.in_(teams),
        TeamSectionLink.status == "active"))}
    grants = await A.section_share_access(db, teams, user, support=access.is_support_admin)
    policy = {row.team_id: row for row in await db.scalars(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id.in_(links), TeamPolicySetting.key == SHARE))}
    shared = {team_id for team_id in links if A.may_see_section_share(grants[team_id])
              and settings_dict([policy[team_id]] if team_id in policy else [])[SHARE]}
    people = await _appointments(db, shared, meetings, zone)
    arrivals = await _arrivals(db, meetings)
    entries = {(row.board_id, row.county_id): row for row in await db.scalars(select(TeamSectionMeetingCounty).where(
        TeamSectionMeetingCounty.board_id.in_(days),
        TeamSectionMeetingCounty.county_id.in_([county.id for county, _ in pairs if county is not None])))}
    may_edit = A.may_manage_section_meeting_attendance(access)
    counties, read = [], set()
    for county, team in pairs:
        county_id = county.id if county else None
        team_id = team.id if team else None
        fields = json.loads(county.fields) if county is not None and team is None else {}
        signs = dict.fromkeys(sign.casefold() for field in ("ec", "alternate", "contact")
                              for sign in callsigns_in(fields.get(field)))
        cells = []
        for board in meetings:
            entry = entries.get((board.id, county_id))
            who = []
            if team is None:
                checkins = arrivals[1].get(board.id, {})
                who = [checkins[sign] for sign in signs if sign in checkins]
                status = "no_ec" if county.vacant else "not_recorded"
            elif team_id not in links:
                status = "not_shared"
            elif _before_link(board, links[team_id], county is not None):
                status = "not_linked"
            elif team_id not in shared:
                status = "not_shared"
            else:
                who = _representatives(board.id, days[board.id], people.get(team_id, ()), arrivals)
                read.add(team_id)
                status = "no_ec" if county is not None and county.vacant else "not_recorded"
            if who or entry is not None:
                status = "present"
            cells.append(dict(status=status, who=who, count=len(who) or int(entry is not None),
                              represented_by=entry.represented_by if entry and (not who or may_edit) else None,
                              version=entry.version if entry else 0))
        counties.append(dict(county_id=county_id, team_id=team_id, name=(county or team).name, cells=cells,
                             attended=sum(cell["status"] == "present" for cell in cells),
                             counted=sum(cell["status"] in ("present", "not_recorded") for cell in cells)))

    # Like the monthly report, log only reads of a team's shared material and
    # only when admin mode supplied the access. One note covers all its meetings.
    for team_id in sorted(read):
        A.note_support_read(db, grants[team_id], user, teams[team_id], "section meeting attendance",
                            rule=A.may_see_section_share)
    return dict(section_name=section.name, month=month, timezone=zone, actions={"edit": may_edit},
                meetings=[dict(id=board.id, name=board.name, date=days[board.id], open=board.closed_at is None,
                               may_open=A.may_see_tag_boards(access)) for board in meetings], counties=counties)


async def share_preview(db, team, instant):
    if team.archived_at is not None:
        return []
    section = await db.execute(select(TeamSectionLink, Team.id).join(
        Team, Team.id == TeamSectionLink.section_team_id).where(
        TeamSectionLink.team_id == team.id, TeamSectionLink.status == "active",
        Team.kind == "section", Team.archived_at.is_(None)))
    found = section.first()
    if found is None:
        return []
    link, section_id = found
    listed = await db.scalar(select(TeamSectionCounty.id).where(
        TeamSectionCounty.section_team_id == section_id, TeamSectionCounty.team_id == team.id).limit(1))
    zone = await team_zone(db, section_id)
    meetings = [board for board in await _meetings(db, section_id, zone, local_day(instant, zone).strftime("%Y-%m"))
                if not _before_link(board, link, listed is not None)]
    if not meetings:
        return []
    people = await _appointments(db, [team.id], meetings, zone)
    arrivals = await _arrivals(db, meetings)
    lines = []
    for board in meetings:
        day = local_day(board.opened_at, zone)
        who = _representatives(board.id, day, people.get(team.id, ()), arrivals)
        if who:
            lines.append(dict(date=day, name=board.name, who=who, count=len(who)))
    return lines


async def _board(db, section_id, board_id):
    if await db.scalar(select(TeamTagBoard.id).where(*_meeting_scope(section_id), TeamTagBoard.id == board_id)) is None:
        raise HTTPException(404, "Meeting not found.")


async def _entry(db, board_id, county_id):
    return await db.scalar(select(TeamSectionMeetingCounty).where(
        TeamSectionMeetingCounty.board_id == board_id, TeamSectionMeetingCounty.county_id == county_id))


async def save_entry(db, section, user, board_id, data):
    await _board(db, section.id, board_id)
    if (data.county_id is None) == (data.team_id is None):
        raise HTTPException(422, "Choose one county.")
    if data.county_id is not None:
        county = await county_sheets.get_county(db, section.id, data.county_id)
    else:
        pairs = await county_sheets.county_teams(db, section)
        found = next(((county, team) for county, team in pairs if team is not None and team.id == data.team_id), None)
        if found is None:
            raise HTTPException(404, "County not found.")
        county = found[0] or await county_sheets.list_team(db, section, user, found[1])
    entry = await _entry(db, board_id, county.id)
    if (entry.version if entry else 0) != data.version:
        raise HTTPException(409, "Someone else changed this. Reload to see their change.")
    if entry is None:
        entry = TeamSectionMeetingCounty(board_id=board_id, county_id=county.id, version=0)
        db.add(entry)
    entry.represented_by = data.represented_by
    entry.entered_at, entry.entered_by_id = datetime.now(timezone.utc), user.id
    entry.version += 1
    record_team_history(db, section.id, "section_meeting.county_entered", user,
                        details={"board_id": board_id, "name": county.name})
    await db.flush()


async def remove_entry(db, section, user, board_id, county_id, version):
    await _board(db, section.id, board_id)
    county = await county_sheets.get_county(db, section.id, county_id)
    entry = await _entry(db, board_id, county.id)
    if entry is None:
        raise HTTPException(404, "Nothing is entered for that county.")
    check_version(entry, version)
    await db.delete(entry)
    record_team_history(db, section.id, "section_meeting.county_removed", user,
                        details={"board_id": board_id, "name": county.name})
    await db.flush()


def csv_rows(data):
    yield ["County", *[f'{row["date"]} {row["name"]}' + (" (In progress)" if row["open"] else "")
                       for row in data["meetings"]], "Attended"]
    for county in data["counties"]:
        cells = []
        for cell in county["cells"]:
            label = LABELS[cell["status"]]
            if cell["who"]:
                people = [", ".join(filter(None, [person["name"], person["callsign"], *person["titles"]]))
                          for person in cell["who"]]
                label += ": " + "; ".join(people)
            elif cell["represented_by"]:
                label += " (Entered by the section): " + cell["represented_by"]
            cells.append(label)
        yield [county["name"], *cells, f'{county["attended"]} of {county["counted"]}']
