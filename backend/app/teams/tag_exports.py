"""A Tag Board's rows for the served agency (TEAM-ACTIVATION-CALLOUTS.md 5.19,
TM-47): a CSV to paste into the agency's master attendance sheet, and the data
for its printed sign-in sheet.

These are raw rows only. No column mapping and no report category is claimed
(M4). Travel time has its own column and is never part of a duration, a
missing departure stays blank, and nothing here changes a tag.

Each row is named by board, membership and that person's visit number, so the
same visit keeps its ID in every export. A receipt records each export, and a
later one says it is a re-run.

Writes run under the team lock in teams_core._team_for.
"""
import csv
import io
import re
from collections import defaultdict
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select

from app.models import (
    TeamAppointment, TeamMemberProfile, TeamMemberTag, TeamMemberTagEvent, TeamTagBoard, TeamTagBoardExport,
)
from app.teams import access as A
from app.teams import roster_templates as templates
from app.teams import tag_boards as boards
from app.teams.constants import TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.teams.members import _is_current, load_roster, now
from app.utils_csv import spreadsheet_cell

# Stages of someone on the team's own books. A former member belonged when an
# old board was open; anyone else is a visitor or an applicant.
OWN_STAGES = TEAMMATE_STAGES | {"historical"}
# Who can be expected on a sheet: the stages that can be tagged in
# (access.may_start_member_tag). Applicants and former members are not listed.
EXPECTED_STAGES = TEAMMATE_STAGES | {"external"}
CHANNELS = {"self": "Self", "radio": "Radio", "phone": "Phone", "in_person": "In person", "paper": "Paper"}
COLUMNS = (
    ("row_id", "Row ID"), ("export", "Export number"), ("occasion", "Occasion"), ("date", "Date"),
    ("name", "Name"), ("callsign", "Callsign"), ("title", "Title"), ("agency", "Agency"), ("phone", "Phone"),
    ("email", "Email"), ("time_in", "Time in"), ("time_out", "Time out"), ("presence_minutes", "Presence minutes"),
    ("travel_minutes", "Travel minutes round trip"), ("recorded_by", "Recorded by"), ("channel", "Channel"),
)


# ========== PEOPLE ==========

async def _contacts(db, team, access):
    """{membership id: (phone, email)} by the roster export's own rule
    (routers/teams_export.py): staff over the records they cover, everyone
    else only a teammate who shares contact details, and only when this viewer
    may download the directory."""
    staff, directory = A.may_export_staff_roster(access), A.may_export_directory(access)
    result = {}
    for record, target in await load_roster(db, team.id, access):
        if (staff and A.in_roster_scope(access, target)) or (directory and A.CONTACT in A.directory_groups(target)):
            result[record["id"]] = (record.get("phone_cell") or record.get("phone_home"), record.get("email"))
    return result


async def _people(db, team, access, membership_ids, day):
    """{membership id: the person's columns}. Titles are those in effect on
    `day`. A visitor's agency and title are the ones typed at the door."""
    if not membership_ids:
        return {}
    identities = await boards._people(db, access, membership_ids)
    guests = {row.membership_id: (row.guest_title, row.guest_agency) for row in await db.execute(
        select(TeamMemberProfile.membership_id, TeamMemberProfile.guest_title, TeamMemberProfile.guest_agency)
        .where(TeamMemberProfile.membership_id.in_(identities)))}
    titles = defaultdict(list)
    for row in await db.scalars(select(TeamAppointment).where(
            TeamAppointment.membership_id.in_(identities)).order_by(TeamAppointment.id)):
        if _is_current(row, day):
            titles[row.membership_id].append(row.title)
    contacts = await _contacts(db, team, access)
    result = {}
    for membership_id, (member, _, identity) in identities.items():
        title, agency = guests.get(membership_id, (None, None))
        if member.stage in OWN_STAGES:
            title, agency = ", ".join(titles[membership_id]), team.name
        phone, email = contacts.get(membership_id, (None, None))
        result[membership_id] = dict(membership_id=membership_id, name=identity["name"],
                                     callsign=identity["callsign"], title=title, agency=agency,
                                     phone=phone, email=email)
    return result


# ========== THE BOARD'S ROWS ==========

async def _board_rows(db, team, access, board):
    """One row per visit that was not voided, in order of arrival. A visit
    still open has no time out: nothing fills one in."""
    visits = (await db.scalars(select(TeamMemberTag).where(
        TeamMemberTag.board_id == board.id, TeamMemberTag.voided_at.is_(None)))).all()
    # Named columns only, so no note is decrypted.
    event = TeamMemberTagEvent
    arrivals = {}
    for row in await db.execute(
            select(event.member_tag_id, event.kind, event.recorded_by_id, event.channel)
            .where(event.board_id == board.id, event.kind.in_(("in", "en_route"))).order_by(event.id)):
        # The arrival itself, or En route for someone who never arrived.
        if row.kind == "in" or row.member_tag_id not in arrivals:
            arrivals[row.member_tag_id] = row
    people = await _people(db, team, access, {visit.membership_id for visit in visits},
                           local_day(board.opened_at, access.team_timezone))
    labels = await boards._labels(db, {row.recorded_by_id for row in arrivals.values()})
    zone = ZoneInfo(access.team_timezone)
    rows = []
    for visit in sorted(visits, key=lambda v: (v.in_at or v.en_route_at or v.out_at, v.id)):
        arrival = arrivals.get(visit.id)
        rows.append(dict(
            **people[visit.membership_id], row_id=f"B{board.id}-M{visit.membership_id}-{visit.ordinal}",
            time_in=visit.in_at.astimezone(zone) if visit.in_at else None,
            time_out=visit.out_at.astimezone(zone) if visit.out_at else None,
            presence_minutes=boards.presence_minutes(visit), travel_minutes=visit.travel_minutes,
            recorded_by=labels.get(arrival.recorded_by_id) if arrival else None,
            channel=CHANNELS.get(arrival.channel) if arrival else None))
    return rows


# ========== CSV ==========

def _cell(value):
    if value is None:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d %H:%M") if hasattr(value, "hour") else value.isoformat()
    return spreadsheet_cell(value)


def _slug(name):
    return re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()[:60] or "tag-board"


async def export_board(db, team, access, board, user):
    """(filename, CSV text) for this board, and the receipt for it."""
    if not A.may_export_tag_board(access, board):
        raise HTTPException(403, boards.DENIED)
    rows = await _board_rows(db, team, access, board)
    if not rows:
        raise HTTPException(409, "No one has tagged in yet.")
    earlier = (await db.scalars(select(TeamTagBoardExport).where(
        TeamTagBoardExport.board_id == board.id).order_by(TeamTagBoardExport.export_number))).all()
    number = earlier[-1].export_number + 1 if earlier else 1
    date = local_day(board.opened_at, access.team_timezone)
    filename = f"{_slug(board.name)}-{date}"
    label = str(number)
    if earlier:
        first = local_day(earlier[0].exported_at, access.team_timezone)
        label = f"Re-run {number - 1} of export 1 ({first})"
        filename += f"-re-run-{number - 1}-of-export-1-{first}"

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([heading for _, heading in COLUMNS])
    for row in rows:
        values = dict(row, export=label, occasion=board.name, date=date)
        writer.writerow([_cell(values[key]) for key, _ in COLUMNS])

    db.add(TeamTagBoardExport(board_id=board.id, export_number=number, exported_at=now(), exported_by_id=user.id,
                              row_count=len(rows), row_ids=[row["row_id"] for row in rows]))
    # Team history is team-visible and permanent: counts only.
    record_team_history(db, team.id, "team.tag_board_exported", user, details={
        "board_id": board.id, "export_number": number, "rows": len(rows)})
    await db.flush()
    return filename + ".csv", buffer.getvalue()


# ========== SIGN-IN SHEET ==========

async def _sheet_board(db, access, board_id):
    """The board a sheet is made for, or None for a sheet made ahead of one."""
    if board_id is None:
        if not A.may_print_blank_tag_sheet(access):
            raise HTTPException(403, boards.DENIED)
        return None
    board = await boards.get_board(db, access.team_id, board_id)
    if not A.may_export_tag_board(access, board):
        raise HTTPException(403, boards.DENIED)
    return board


async def _last_attendees(db, team_id, name, exclude_id):
    """(date opened, membership ids) of the newest other board with this name."""
    wanted = name.strip().casefold()
    for row in await db.execute(select(TeamTagBoard.id, TeamTagBoard.name, TeamTagBoard.opened_at).where(
            TeamTagBoard.team_id == team_id).order_by(TeamTagBoard.opened_at.desc(), TeamTagBoard.id.desc())):
        if row.id != exclude_id and row.name.strip().casefold() == wanted:
            ids = set(await db.scalars(select(TeamMemberTag.membership_id).where(
                TeamMemberTag.board_id == row.id, TeamMemberTag.voided_at.is_(None))))
            return row.opened_at, ids
    return None, set()


def _by_name(person):
    return ((person["name"] or "").casefold(), (person["callsign"] or "").casefold(), person["membership_id"])


async def sheet_options(db, team, access, board_id, name):
    """Who can be listed as expected, who came last time, and the layouts."""
    board = await _sheet_board(db, access, board_id)
    name = name or (board.name if board else "")
    opened_at, last = await _last_attendees(db, team.id, name, board_id) if name else (None, set())
    people = await boards._people(db, access)
    # Teammates, and anyone else who came last time. Former members drop off.
    listed = sorted((identity for member, _, identity in people.values()
                     if member.stage in TEAMMATE_STAGES or (member.id in last and member.stage in EXPECTED_STAGES)),
                    key=_by_name)
    offered = {identity["membership_id"] for identity in listed}
    layouts = (await templates.list_templates(db, access))["templates"]
    return dict(
        people=listed, last_ids=sorted(last & offered),
        last_date=local_day(opened_at, access.team_timezone) if opened_at else None,
        templates=[item for item in layouts if item["published"]],
        default_template_id=await templates.default_template_id(db, team.id))


async def sheet(db, team, access, user, data):
    """The rows and wording of one sign-in sheet. A blank sheet lists who is
    expected and leaves travel and times to be written in."""
    board = await _sheet_board(db, access, data.board_id)
    template_id = (data.template_id if "template_id" in data.model_fields_set
                   else await templates.default_template_id(db, team.id))
    template = None
    if template_id is not None:
        template = await templates.published_template(db, team.id, template_id)
        if template is None:
            raise HTTPException(422, "Choose one of the team's published layouts.")

    today = local_day(now(), access.team_timezone)
    if data.blank:
        date = local_day(board.opened_at, access.team_timezone) if board else data.on
        chosen = set(data.membership_ids)
        expected = {mid for mid, (member, _, _) in (await boards._people(db, access, chosen)).items()
                    if member.stage in EXPECTED_STAGES}
        if chosen - expected:
            raise HTTPException(422, "Choose teammates or guests on this team.")
        people = await _people(db, team, access, chosen, date or today)
        rows = [dict(person, travel_minutes=None, time_in=None, time_out=None)
                for person in sorted(people.values(), key=_by_name)]
        start = end = None
    else:
        date = local_day(board.opened_at, access.team_timezone)
        zone = ZoneInfo(access.team_timezone)
        rows = await _board_rows(db, team, access, board)
        start = board.opened_at.astimezone(zone)
        end = board.closed_at.astimezone(zone) if board.closed_at else None

    record_team_history(db, team.id, "team.tag_sign_in_sheet_printed", user, details={
        "board_id": board.id if board else None, "rows": len(rows), "blank": data.blank})
    await db.flush()
    return dict(
        occasion=data.name or board.name, date=date, start=start, end=end, timezone=access.team_timezone,
        team_name=team.name, blank=data.blank, layout=await templates.sheet_layout(db, team.id, template),
        rows=rows)
