"""Check-ins by county on a section's nets, and one county's own part in them."""
import csv
import io
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response

from app import schemas as S
from app.models import Team
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_export import download_headers
from app.services import section_participation as P
from app.teams import access as A
from app.teams.county_sheets import county_teams
from app.teams.incidents import section_id_of
from app.teams.maintenance import local_day
from app.utils_csv import spreadsheet_cell

router = APIRouter()
SECTION = "/{section_id}/net-check-ins"
LONGEST = timedelta(days=366)
NetIds = Annotated[list[int] | None, Query(max_length=200)]


def _range(first, last, access):
    """The days asked for, or the last 30."""
    today = local_day(datetime.now(timezone.utc), access.team_timezone)
    last = last or today
    first = first or last - timedelta(days=29)
    if first > last or last - first > LONGEST:
        raise HTTPException(422, "Choose dates in order, a year apart at most.")
    return first, last


async def _read(db, section_id, user, first, last, net_id):
    section, access = await _team_for(db, section_id, user, A.may_see_section_check_ins)
    first, last = _range(first, last, access)
    found = await P.nets_between(db, section.id, first, last, access.team_timezone)
    pairs = await county_teams(db, section)
    everything = await P.tally(db, pairs, found)
    chosen = [net for net in found if net_id is None or net.id in net_id]
    data = everything if len(chosen) == len(found) else await P.tally(db, pairs, chosen)
    A.note_support_read(db, access, user, section, "section net check-ins", rule=A.may_see_section_check_ins)
    await db.commit()
    return section, dict(data, section_name=section.name, timezone=access.team_timezone, first=first, last=last,
                         available=everything["nets"])


@router.get(SECTION, response_model=S.SectionNetCheckIns)
async def section_check_ins(section_id: int, db: Db, user: Viewer, first: date | None = None, last: date | None = None,
                            net_id: NetIds = None):
    """Totals by county for the section's nets in a range of days, or only the nets named."""
    return (await _read(db, section_id, user, first, last, net_id))[1]


@router.get(SECTION + ".csv")
async def section_check_ins_csv(section_id: int, db: Db, user: Viewer, first: date | None = None,
                                last: date | None = None, net_id: NetIds = None):
    """The same totals as a spreadsheet."""
    section, data = await _read(db, section_id, user, first, last, net_id)
    buffer = io.StringIO(newline="")
    csv.writer(buffer).writerows([spreadsheet_cell(value) for value in row] for row in P.csv_rows(data))
    return Response(buffer.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers=download_headers(section, f"net-check-ins-{data['first']}-to-{data['last']}-{{day}}.csv"))


@router.get(SECTION + ".txt")
async def section_check_ins_text(section_id: int, db: Db, user: Viewer, first: date | None = None,
                                 last: date | None = None, net_id: NetIds = None):
    """The same totals as plain text, short enough to send by Winlink."""
    section, data = await _read(db, section_id, user, first, last, net_id)
    title = f"{section.name} net check-ins, {data['first']} to {data['last']}"
    return Response(P.plain_text(title, data, data["timezone"]), media_type="text/plain")


@router.get("/{team_id}/section-net-check-ins", response_model=S.CountyNetCheckIns)
async def county_check_ins(team_id: int, db: Db, user: Viewer, first: date | None = None, last: date | None = None):
    """The check-ins made for this county on its section's nets. No section: no nets."""
    team, access = await _team_for(db, team_id, user, A.may_see_members_view)
    first, last = _range(first, last, access)
    section_id = await section_id_of(db, team)
    section = await db.get(Team, section_id) if section_id is not None else None
    nets = []
    if section is not None:
        county = next((county for county, linked in await county_teams(db, section)
                       if linked is not None and linked.id == team.id), None)
        found = await P.nets_between(db, section.id, first, last, access.team_timezone)
        nets = await P.county_nets(db, county, team, found)
    A.note_support_read(db, access, user, team, "section net check-ins", rule=A.may_see_members_view)
    await db.commit()
    return dict(section_name=section.name if section else None, timezone=access.team_timezone, first=first, last=last,
                nets=nets)
