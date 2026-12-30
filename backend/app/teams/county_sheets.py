"""County information sheets and a section's directory (hub 5.23, roadmap
M1C-1 and M1C-2). Maine's Section Emergency Coordinator asked each county's EC
for one form and keeps a spreadsheet of the answers. Here the team keeps its
records, and both are read from them.

- A team's sheet is worked out on every read: leaders from the roster (with
  the same consent rules as the rest of the section's share), agencies by
  name, nets from the team's schedules. Only what no other record holds is
  stored (TeamCountySheet.fields).
- What an EOC can work by radio comes from the team's locations, for an EOC it
  supports, while the team shares it (site_radio.py).
- Never on a sheet: an agency's contacts or agreement, a team only net, a
  member who isn't a leader, any other location, or equipment.
- A section lists its own counties, and writes the sheet itself for one with no
  team here. While a linked team covers the county, the team's sheet is shown
  and the section's is kept unread. Neither is ever copied into the other.
- What isn't known is said ("Not stated", "Not shared"), never left blank and
  never "no".

Rules: access.may_see_section_share, may_manage_county_sheet, may_see_counties,
may_manage_counties.
"""
import io
import json
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update

from app import schemas as S
from app.models import (
    IncidentAfterAction, NetTemplate, Team, TeamCountySheet, TeamSectionCounty, TeamSectionCountyReport, TeamSectionLink,
    TeamSectionMeetingCounty, TeamServedAgency, User,
)
from app.teams import post_offices, site_radio
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.teams.members import check_version, now
from app.teams.titles import is_ec_title
from app.utils_csv import spreadsheet_cell

STALE_AFTER = timedelta(days=365)
WEEKDAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
ORDINALS = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th", 5: "Last"}
MISSING = {"ec": "EC", "alternate": "Alternate", "nets": "Nets", "repeaters": "Repeaters", "eoc_radio": "EOC radio",
           "confirmed": "Confirmed in the last year"}
NOT_STATED, NOT_SHARED = "Not stated", "Not shared"


# ========== ONE TEAM'S SHEET ==========

def net_when(template):
    """"Mondays at 8:00 PM", as utils in the app word a schedule (ScheduleCard.tsx::formatSchedule)."""
    try:
        config = json.loads(template.schedule_config or "{}") or {}
        hour, minute = (int(part) for part in config["time"].split(":")[:2])
        at = f"{hour % 12 or 12}:{minute:02d} {'PM' if hour >= 12 else 'AM'}"
        if template.schedule_type == "daily":
            return f"Daily at {at}"
        day = WEEKDAYS[config["day_of_week"]]
        if template.schedule_type == "weekly":
            return f"{day}s at {at}"
        if template.schedule_type == "monthly":
            weeks = ", ".join(ORDINALS[week] for week in config["week_of_month"])
            return f"{weeks} {day} of the month at {at}"
    except (KeyError, IndexError, TypeError, ValueError):
        pass
    return "As needed"


async def _nets(db, team_id):
    from sqlalchemy.orm import selectinload

    from app.services.check_in_columns import format_frequency
    rows = (await db.scalars(
        select(NetTemplate).options(selectinload(NetTemplate.frequencies))
        .where(NetTemplate.team_id == team_id, NetTemplate.is_active.is_not(False), NetTemplate.team_only.is_not(True),
               func.coalesce(NetTemplate.schedule_type, "ad_hoc").not_in(("demo", "one_time")))
        .order_by(func.lower(NetTemplate.name), NetTemplate.id))).all()
    return [dict(id=row.id, name=row.name, when=net_when(row),
                 frequencies=[text for text in map(format_frequency, row.frequencies) if text]) for row in rows]


def is_ec(person):
    return any(map(is_ec_title, person.titles))


def _missing(sheet, leaders):
    known = dict(
        ec=any(map(is_ec, leaders)) if leaders is not None else True,
        alternate=any(not is_ec(person) for person in leaders) if leaders is not None else True,
        nets=bool(sheet["nets"] or sheet["fields"]["other_nets"]), repeaters=bool(sheet["fields"]["repeaters"]),
        eoc_radio=sheet["eocs"] is None or any(map(site_radio.states_radio, sheet["eocs"])),
        confirmed=sheet["confirmed_at"] is not None and now() - sheet["confirmed_at"] < STALE_AFTER)
    return [key for key in MISSING if not known[key]]


async def team_sheet(db, team, access, settings):
    """The sheet of one team, as its section reads it."""
    from app.routers.teams_core import _share_people
    leaders = None
    if settings["section_share.leadership"]:
        fields = {"leadership": []}
        await _share_people(db, team, access, settings, fields)
        leaders = sorted(fields["leadership"], key=lambda person: (not is_ec(person), (person.name or "").casefold()))
    row = await db.scalar(select(TeamCountySheet).where(TeamCountySheet.team_id == team.id))
    agencies = (await db.scalars(select(TeamServedAgency.name).where(
        TeamServedAgency.team_id == team.id, TeamServedAgency.archived_at.is_(None))
        .order_by(func.lower(TeamServedAgency.name)))).all()
    eocs = (await site_radio.eoc_radio(db, [team.id]))[team.id] if settings[site_radio.SHARE_SETTING] else None
    sheet = dict(
        team_id=team.id, team_name=team.name, leaders=leaders, agencies=agencies, nets=await _nets(db, team.id), eocs=eocs,
        team_callsign=team.callsign, **await post_offices.lists(db, team.id),
        fields=S.CountySheetFields(**json.loads(row.fields)).model_dump() if row else S.CountySheetFields().model_dump(),
        confirmed_at=row.confirmed_at if row else None, version=row.version if row else 0)
    sheet["missing"] = _missing(sheet, leaders)
    return sheet


async def save_sheet(db, team, user, data):
    """Save the typed part, or confirm the sheet as it stands. The first save makes the row."""
    row = await db.scalar(select(TeamCountySheet).where(TeamCountySheet.team_id == team.id))
    if (row.version if row else 0) != data.version:
        raise HTTPException(409, "Someone else changed this sheet. Load it again.")
    if row is None:
        row = TeamCountySheet(team_id=team.id, fields="{}", version=0)
        db.add(row)
    if data.fields is not None:
        before = S.CountySheetFields(**json.loads(row.fields)).model_dump()
        after = data.fields.model_dump()
        changed = sorted(key for key in after if after[key] != before[key])
        row.fields = json.dumps(after)
        if changed:
            record_team_history(db, team.id, "team.county_sheet_changed", user, details={"fields": changed})
    if data.confirm:
        row.confirmed_at, row.confirmed_by_id = now(), user.id
        record_team_history(db, team.id, "team.county_sheet_confirmed", user, details={})
    row.version += 1
    await db.flush()


# ========== THE SECTION'S DIRECTORY ==========

async def _linked_teams(db, section_id):
    return {team.id: team for team in await db.scalars(
        select(Team).join(TeamSectionLink, TeamSectionLink.team_id == Team.id)
        .where(TeamSectionLink.section_team_id == section_id, TeamSectionLink.status == "active",
               Team.archived_at.is_(None)))}


def _section_missing(county, fields):
    known = dict(ec=bool(fields["ec"]), alternate=bool(fields["alternate"]), nets=bool(fields["other_nets"]),
                 repeaters=bool(fields["repeaters"]), eoc_radio=site_radio.states_radio(fields["eoc_radio"]),
                 confirmed=county.confirmed_at is not None and now() - county.confirmed_at < STALE_AFTER)
    return [key for key in MISSING if not known[key]]


async def county_teams(db, section):
    """[(county, team)] by name: the section's own list with the linked team
    covering each, or None, then linked teams not on it, with no county."""
    linked = await _linked_teams(db, section.id)
    counties = (await db.scalars(select(TeamSectionCounty).where(
        TeamSectionCounty.section_team_id == section.id))).all()
    pairs = [(county, linked.pop(county.team_id, None)) for county in counties]
    pairs += [(None, team) for team in linked.values()]
    return sorted(pairs, key=lambda pair: ((pair[0] or pair[1]).name.casefold(), pair[0].id if pair[0] else 0))


async def directory(db, section, user):
    """Every county's sheet, by name."""
    from app.routers.teams_core import _policy_rows
    from app.teams import access as A
    from app.teams.policy import settings_dict
    pairs = await county_teams(db, section)
    typed_months = dict((await db.execute(
        select(TeamSectionCountyReport.county_id, func.count(TeamSectionCountyReport.id))
        .where(TeamSectionCountyReport.county_id.in_([county.id for county, _ in pairs if county]))
        .group_by(TeamSectionCountyReport.county_id))).all())
    rows = []

    async def add(team, county=None):
        base = dict(id=county.id if county else None, version=county.version if county else None,
                    name=county.name if county else team.name, vacant=bool(county and county.vacant),
                    team_id=team.id if team else None, team_name=team.name if team else None,
                    section_fields=None, sheet=None, confirmed_at=None, missing=[],
                    typed_months=typed_months.get(county.id, 0) if county else 0)
        if team is None:
            fields = S.SectionCountyFields(**json.loads(county.fields)).model_dump()
            return rows.append({**base, "source": "section", "section_fields": fields,
                                "confirmed_at": county.confirmed_at, "missing": _section_missing(county, fields)})
        access = await A.load_team_access(db, team, user)
        settings = settings_dict(await _policy_rows(db, team.id))
        if not (A.may_see_section_share(access) and settings["section_share.county_sheet"]):
            return rows.append({**base, "source": "not_shared"})
        sheet = await team_sheet(db, team, access, settings)
        A.note_support_read(db, access, user, team, "county sheet", rule=A.may_see_section_share)
        rows.append({**base, "source": "team", "sheet": sheet, "confirmed_at": sheet["confirmed_at"],
                     "missing": sheet["missing"]})

    for county, team in pairs:
        await add(team, county)
    return rows


async def get_county(db, section_id, county_id):
    county = await db.scalar(select(TeamSectionCounty).where(
        TeamSectionCounty.id == county_id, TeamSectionCounty.section_team_id == section_id))
    if county is None:
        raise HTTPException(404, "County not found.")
    return county


async def list_team(db, section, user, team):
    """Put a linked team's county on the section's list, under the team's name.
    A county typed in earlier can already have that name."""
    names = {name.casefold() for name in await db.scalars(select(TeamSectionCounty.name).where(
        TeamSectionCounty.section_team_id == section.id))}
    if team.name.casefold() in names:
        raise HTTPException(409, f"{team.name} is on the county list without its team. Choose the team there first.")
    county = TeamSectionCounty(section_team_id=section.id, name=team.name, team_id=team.id, vacant=False, fields="{}", version=1)
    db.add(county)
    await db.flush()
    record_team_history(db, section.id, "team.county_added", user, details={"name": county.name})
    return county


async def save_county(db, section, user, data, county=None):
    others = (await db.scalars(select(TeamSectionCounty).where(
        TeamSectionCounty.section_team_id == section.id,
        TeamSectionCounty.id != (county.id if county else 0)))).all()
    if any(other.name.casefold() == data.name.casefold() for other in others):
        raise HTTPException(409, "That county is already on the list.")
    if data.team_id is not None and (county is None or data.team_id != county.team_id):
        if data.team_id not in await _linked_teams(db, section.id):
            raise HTTPException(400, "Choose a team linked to this section.")
        if any(other.team_id == data.team_id for other in others):
            raise HTTPException(409, "That team already covers another county on the list.")
    adding = county is None
    if adding:
        county = TeamSectionCounty(section_team_id=section.id, fields="{}", version=0)
        db.add(county)
    else:
        check_version(county, data.version)
    county.name, county.team_id, county.vacant = data.name, data.team_id, data.vacant
    if data.fields is not None:
        county.fields = json.dumps(data.fields.model_dump(mode="json"))
        # The section wrote it down today, so that is how current it is.
        county.confirmed_at = now()
    county.version += 1
    await db.flush()
    record_team_history(db, section.id, "team.county_added" if adding else "team.county_changed", user,
                        details={"name": county.name})


async def remove_county(db, section, user, county, version):
    check_version(county, version)
    record_team_history(db, section.id, "team.county_removed", user, details={"name": county.name})
    # SQLite's foreign keys are off here, so its typed months are removed by hand.
    await db.execute(delete(TeamSectionMeetingCounty).where(TeamSectionMeetingCounty.county_id == county.id))
    await db.execute(delete(TeamSectionCountyReport).where(TeamSectionCountyReport.county_id == county.id))
    await db.execute(update(IncidentAfterAction).where(IncidentAfterAction.county_id == county.id).values(county_id=None))
    await db.delete(county)
    await db.flush()


# ========== THE WORKBOOK ==========

def _person_lines(person):
    contact = person.contact
    phones = [p for p in (contact.phone_cell, contact.phone_home) if p] if contact else []
    who = "EC" if is_ec(person) else "Alternate"
    return [(who, ", ".join(part for part in (person.name, person.callsign, "/".join(person.titles)) if part)),
            ("  Email", (contact.email or NOT_STATED) if contact else NOT_SHARED),
            ("  Phone", (", ".join(phones) or NOT_STATED) if contact else NOT_SHARED),
            ("  License class", person.license_class or NOT_STATED), ("  Winlink", (person.winlink_address or NOT_STATED) if contact else NOT_SHARED),
            *([("  Packet", person.packet_address)] if person.packet_address else ()),
            *([("  Own post offices", post_offices.text(person.post_offices))] if person.post_offices else ())]


FIELD_LABELS = (("other_nets", "Other nets"), ("repeaters", "Repeaters"), ("meetings", "Team and club meetings"),
                ("meeting_link", "Online meeting link"), ("website", "Website"), ("events", "Supported events"))


def _confirmed(row, zone):
    when = row["confirmed_at"]
    return f"{local_day(when, zone):%Y-%m-%d}" if when else "Not confirmed yet"


def county_lines(row, zone="UTC"):
    """[(label, value)] for one county, in the order the sheet is read."""
    said = lambda value: value or NOT_STATED  # noqa: E731
    lines = [("County", row["name"])]
    if row["team_name"]:
        callsign = row["sheet"] and row["sheet"]["team_callsign"]
        lines.append(("Team", f"{row['team_name']} ({callsign})" if callsign else row["team_name"]))
    if row["source"] == "not_shared":
        return lines + [("Sheet", "The team doesn't share its county sheet")]
    if row["source"] == "section":
        fields = row["section_fields"]
        lines += [("EC", "Vacant" if row["vacant"] else said(fields["ec"])), ("Alternate", said(fields["alternate"])),
                  ("Contact", said(fields["contact"])), ("Supported agencies", said(fields["agencies"])),
                  ("EOC radio", site_radio.eoc_text(fields["eoc_radio"], NOT_STATED))]
    else:
        sheet, fields = row["sheet"], row["sheet"]["fields"]
        if sheet["leaders"] is None:
            lines.append(("EC and alternates", NOT_SHARED))
        else:
            if "ec" in sheet["missing"]:
                lines.append(("EC", "Vacant" if row["vacant"] else NOT_STATED))
            for person in sheet["leaders"]:
                lines += _person_lines(person)
            if "alternate" in sheet["missing"]:
                lines.append(("Alternate", NOT_STATED))
        lines.append(("Supported agencies", said(", ".join(sheet["agencies"]))))
        for net in sheet["nets"]:
            lines.append(("Net", ", ".join([net["name"], net["when"], *net["frequencies"]])))
        if not sheet["eocs"]:
            lines.append(("EOC radio", NOT_SHARED if sheet["eocs"] is None else NOT_STATED))
        for eoc in sheet["eocs"] or ():
            lines.append(("EOC radio", f"{eoc['name']}\n{site_radio.eoc_text(eoc, NOT_STATED)}"))
    mail = row["section_fields"] if row["source"] == "section" else row["sheet"]
    if mail["stations"]:
        lines.append(("Stations", post_offices.stations_text(mail["stations"])))
    lines.append(("Post offices", said(post_offices.text(mail["post_offices"]))))
    lines += [(label, said(fields[key])) for key, label in FIELD_LABELS]
    return lines + [("Last confirmed", _confirmed(row, zone))]


def _ec_and_alternate(row):
    lines = county_lines(row)
    found = lambda label: next((value for key, value in lines if key == label), NOT_SHARED)  # noqa: E731
    return found("EC"), found("Alternate")


def workbook(section_name, rows, made_on, zone="UTC"):
    """The directory as .xlsx: a first tab with a line per county, then a tab each."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    book = Workbook()
    front = book.active
    front.title = "Counties"
    wrap, bold = Alignment(wrap_text=True, vertical="top"), Font(bold=True)

    def fill(sheet, table, widths, heading_row=None):
        for cells in table:
            sheet.append([spreadsheet_cell(value) for value in cells])
        for line in sheet.iter_rows():
            for cell in line:
                cell.alignment = wrap
                if cell.row == heading_row or (heading_row is None and cell.column == 1):
                    cell.font = bold
        for letter, width in widths.items():
            sheet.column_dimensions[letter].width = width

    table = [[f"{section_name}, {made_on:%Y-%m-%d}"], ["County", "Team", "EC", "Alternate", "Not stated yet", "Last confirmed"]]
    used = {"counties"}
    for row in rows:
        gaps = [key for key in row["missing"] if key != "confirmed" and not (key == "ec" and row["vacant"])]
        table.append([row["name"], row["team_name"] or "", *_ec_and_alternate(row),
                      ", ".join(MISSING[key] for key in gaps), _confirmed(row, zone)])
        # Excel: 31 characters at most, none of []:*?/\\, and no two alike.
        plain = "".join(" " if c in "[]:*?/\\" else c for c in row["name"]).strip().strip("'") or "County"
        title, number = plain[:31], 2
        while title.casefold() in used:
            title, number = f"{plain[:27]} {number}", number + 1
        used.add(title.casefold())
        fill(book.create_sheet(title), county_lines(row, zone), {"A": 24, "B": 80})
    fill(front, table, {"A": 24, "B": 28, "C": 36, "D": 36, "E": 32, "F": 18}, heading_row=2)
    front.freeze_panes = "A3"
    front.page_setup.orientation = "landscape"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
