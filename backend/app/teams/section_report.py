"""A section's monthly report, ARRL ARES Form 4 (hub 5.5, 5.22, 5.23; roadmap M1C-9).

ARRL's instructions, https://ares.arrl.org/aresform4instructions.pdf (revision
of 11-13-2024, read 2026-12-24), derive items 4 to 15 "from the EC reports
received this month", and number them as Form 2 does. So this adds up what the
counties reported and nothing else:

- A linked team's month counts once the team marks it as submitted, while the
  team shares it (section_share.monthly_report). A month still being worked on
  is only ever "waiting".
- For a county that reports on ARRL's site or on paper, the section types the
  figures in (TeamSectionCountyReport). A team's own report replaces them.
- A county that hasn't reported is named and is in no total. So is a figure a
  county left out: a sum says which counties it lacks, and with none it is
  empty, never 0.
- A county listed with no EC has nobody to report, so it isn't awaited (ARRL's
  item 3 counts "possible reports (i.e., filled positions)"). It is still named.

What crosses from a team is its Form 2 as submitted: the figures, the two
texts and the EC's name. The activities, people and times behind them stay in
the team. No total can be typed over; a wrong figure is corrected in the
county's report.

Item 5 of ARRL's text sends special training nets to "item 11", which is
community service here and in Form 2. Each county's own Form 2 already placed
them, in item 9 as its instructions say.

build() returns plain JSON values, because a submitted month stores it whole.
"""
import hashlib
import json
import re
from datetime import timezone

from fastapi import HTTPException
from sqlalchemy import select

from app.models import TeamMonthlySubmission, TeamSectionCountyReport, TeamSectionReport
from app.teams import access as A
from app.teams import county_sheets
from app.teams.history import record_team_history
from app.teams.hours import parse_period
from app.teams.maintenance import local_day
from app.teams.members import check_version
from app.teams.monthly_report import CATEGORIES, TEXT_ITEMS, VALUE_ITEMS
from app.teams.policy import settings_dict

COUNTED = ("reported", "entered")
AWAITED = ("waiting", "not_shared", "no_report")
STATUS_LABELS = {"reported": "Reported", "entered": "Entered by the section", "waiting": "Not submitted yet",
                 "not_shared": "Not shared", "no_report": "No report", "vacant": "No EC"}
# A callsign inside "Pat Example, W1PINE": a prefix, a digit, then letters.
_CALLSIGN = re.compile(r"(?<![A-Z0-9])(?=[A-Z0-9]?[A-Z])[A-Z0-9]{1,2}\d[A-Z]{1,4}(?![A-Z0-9])")


def callsigns_in(text):
    return list(dict.fromkeys(_CALLSIGN.findall((text or "").upper())))


def shares_report(access, settings):
    return A.may_see_section_share(access) and settings["section_share.monthly_report"]


# ========== THE COUNTIES ==========

async def _counties(db, section, user, month):
    """Every county with what it reported for the month, by name."""
    from app.routers.teams_core import _policy_rows
    pairs = await county_sheets.county_teams(db, section)
    entries = {row.county_id: row for row in await db.scalars(select(TeamSectionCountyReport).where(
        TeamSectionCountyReport.month == month,
        TeamSectionCountyReport.county_id.in_([county.id for county, _ in pairs if county])))}
    submissions = {row.team_id: row for row in await db.scalars(select(TeamMonthlySubmission).where(
        TeamMonthlySubmission.month == month, TeamMonthlySubmission.reopened_at.is_(None),
        TeamMonthlySubmission.team_id.in_([team.id for _, team in pairs if team])))}
    rows = []
    for county, team in pairs:
        shared = False
        if team is not None:
            access = await A.load_team_access(db, team, user)
            shared = shares_report(access, settings_dict(await _policy_rows(db, team.id)))
        entry = entries.get(county.id) if county else None
        submission = submissions.get(team.id) if shared else None
        row = dict(county_id=county.id if county else None, team_id=team.id if team else None,
                   name=county.name if county else team.name, at=None, values={key: None for key in VALUE_ITEMS},
                   reporter="", activity_details="", comments="", entry_version=entry.version if entry else 0)
        if submission is not None:
            sent = submission.snapshot
            row.update(status="reported", at=_iso(submission.submitted_at), reporter=sent["header"]["ec_name"]["value"],
                       values={key: sent["values"].get(key, {}).get("value") for key in VALUE_ITEMS},
                       **{key: sent["texts"][key]["value"] for key in TEXT_ITEMS})
            A.note_support_read(db, access, user, team, "monthly report", rule=A.may_see_section_share)
        elif entry is not None:
            row.update(status="entered", at=_iso(entry.entered_at), reporter=entry.reporter or "",
                       values={key: entry.values.get(key) for key in VALUE_ITEMS},
                       activity_details=entry.activity_details or "", comments=entry.comments or "")
        elif county is not None and county.vacant:
            row["status"] = "vacant"
        elif team is not None:
            row["status"] = "waiting" if shared else "not_shared"
        else:
            row["status"] = "no_report"
        rows.append(row)
    return rows


def _iso(at):
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).isoformat()


# ========== THE TOTALS ==========

def _total(key, counted):
    given = [row["values"][key] for row in counted if row["values"][key] is not None]
    value = sum(given) if given else None
    if value is not None and key.startswith("hours_"):
        value = round(value, 1)  # each county's hours, to the one decimal it sent
    return dict(value=value, not_stated=[row["name"] for row in counted if row["values"][key] is None])


def _reporters(counted, dec_callsigns):
    """(how many reported, their callsigns, reports with no callsign). One EC
    over two counties is one person. DECs report too, and are typed in."""
    found, unnamed = {}, []
    for row in counted:
        signs = callsigns_in(row["reporter"])
        found.update(dict.fromkeys(signs))
        if not signs:
            unnamed.append(row["name"])
    found.update(dict.fromkeys(callsigns_in(dec_callsigns)))
    return len(found) + len(unnamed), list(found), unnamed


async def get_month(db, section_id, month):
    return await db.scalar(select(TeamSectionReport).where(
        TeamSectionReport.section_team_id == section_id, TeamSectionReport.month == month))


async def _positions(db, section_id, month, saved):
    """(item 3, carried over). The number of positions seldom changes, so the
    last one typed for an earlier month stands until another is typed."""
    if saved is not None and saved.positions is not None:
        return saved.positions, False
    earlier = await db.scalar(
        select(TeamSectionReport.positions).where(
            TeamSectionReport.section_team_id == section_id, TeamSectionReport.month < month,
            TeamSectionReport.positions.is_not(None)).order_by(TeamSectionReport.month.desc()).limit(1))
    return earlier, earlier is not None


async def build(db, section, user, zone, month, instant, saved):
    counties = await _counties(db, section, user, month)
    counted = [row for row in counties if row["status"] in COUNTED]
    dec_callsigns = (saved.dec_callsigns if saved else None) or ""
    reporters, signs, unnamed = _reporters(counted, dec_callsigns)
    positions, carried = await _positions(db, section.id, month, saved)
    drafted = {
        "activity_details": "\n\n".join(f"{row['name']}\n{row['activity_details']}" for row in counted if row["activity_details"]),
        "comments": "\n".join(f"{row['name']}: {row['comments']}" for row in counted if row["comments"]),
    }
    texts = {}
    for key, text in drafted.items():
        typed = getattr(saved, key, None)
        texts[key] = dict(drafted=text, typed=typed, value=text if typed is None else typed)
    _, last = parse_period(month)
    return dict(
        month=month, categories=dict(CATEGORIES), timezone=zone, section_name=section.name,
        over=last < local_day(instant, zone), counties=counties,
        totals={key: _total(key, counted) for key in VALUE_ITEMS},
        missing=[row["name"] for row in counties if row["status"] in AWAITED],
        vacant=[row["name"] for row in counties if row["status"] == "vacant"],
        positions=positions, positions_carried=carried, dec_callsigns=dec_callsigns,
        reporters=reporters, reporter_callsigns=signs, no_callsign=unnamed, texts=texts)


def fingerprint(content):
    """Changes when anything on the page does, so nothing unseen is submitted."""
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def changed(sent, live):
    """Counties whose part in the figures is different now from what was submitted."""
    def parts(content):
        return [row for row in content["counties"] if row["status"] in COUNTED]

    def same_county(a, b):
        # A linked team can be put on the section's list afterward, or a listed county get a team.
        return any(a[key] is not None and a[key] == b[key] for key in ("county_id", "team_id"))

    figures = lambda row: [row[key] for key in ("values", "reporter", "activity_details", "comments")]  # noqa: E731
    out, now_rows = [], parts(live)
    for was in parts(sent):
        now = next((row for row in now_rows if same_county(was, row)), None)
        if now is None:
            out.append(dict(name=was["name"], what="removed"))
        else:
            now_rows.remove(now)
            if figures(was) != figures(now):
                out.append(dict(name=now["name"], what="changed"))
    return out + [dict(name=row["name"], what="added") for row in now_rows]


# ========== WHAT THE SECTION TYPES ==========

async def open_month(db, section_id, month):
    """The month's row, or None. Refused once the month is marked as submitted."""
    saved = await get_month(db, section_id, month)
    if saved is not None and saved.submitted_at is not None:
        raise HTTPException(409, "This month is marked as submitted. Reopen it to change it.")
    return saved


async def month_row(db, section_id, month, saved):
    if saved is None:
        saved = TeamSectionReport(section_team_id=section_id, month=month, version=0)
        db.add(saved)
    return saved


async def save_entry(db, section, user, month, data, instant):
    """What a county reported some other way. The first one for a linked team that
    isn't on the list puts its county there."""
    await open_month(db, section.id, month)
    if (data.county_id is None) == (data.team_id is None):
        raise HTTPException(422, "Choose one county.")
    pairs = await county_sheets.county_teams(db, section)
    if data.county_id is not None:
        county = await county_sheets.get_county(db, section.id, data.county_id)
    else:
        found = next(((county, team) for county, team in pairs if team is not None and team.id == data.team_id), None)
        if found is None:
            raise HTTPException(404, "County not found.")
        county = found[0] or await county_sheets.list_team(db, section, user, found[1])
    values = {}
    for key, value in data.values.items():
        if value is None:
            continue
        if key.startswith("hours_"):
            values[key] = round(value, 1)
        elif value != int(value):
            raise HTTPException(422, "Counts are whole numbers.")
        else:
            values[key] = int(value)
    if not values:
        raise HTTPException(422, "Type at least one figure.")
    entry = await get_entry(db, county.id, month)
    if (entry.version if entry else 0) != data.version:
        raise HTTPException(409, "Someone else changed this. Reload to see their change.")
    if entry is None:
        entry = TeamSectionCountyReport(county_id=county.id, month=month, version=0)
        db.add(entry)
    entry.values, entry.reporter = values, data.reporter
    entry.activity_details, entry.comments = data.activity_details, data.comments
    entry.entered_at, entry.entered_by_id = instant, user.id
    entry.version += 1
    await db.flush()
    record_team_history(db, section.id, "section_report.county_entered", user, details={"month": month, "name": county.name})


async def get_entry(db, county_id, month):
    return await db.scalar(select(TeamSectionCountyReport).where(
        TeamSectionCountyReport.county_id == county_id, TeamSectionCountyReport.month == month))


async def remove_entry(db, section, user, month, county_id, version):
    await open_month(db, section.id, month)
    county = await county_sheets.get_county(db, section.id, county_id)
    entry = await get_entry(db, county.id, month)
    if entry is None:
        raise HTTPException(404, "Nothing is entered for that county.")
    check_version(entry, version)
    await db.delete(entry)
    await db.flush()
    record_team_history(db, section.id, "section_report.county_removed", user, details={"month": month, "name": county.name})


# ========== CSV ==========

def csv_rows(content, submitted):
    """A line per item with a column per county, then the total."""
    counties = content["counties"]
    blank = lambda value: "" if value is None else value  # noqa: E731
    yield ["Item", "", *[row["name"] for row in counties], "Total"]
    yield ["", "Status", *[STATUS_LABELS[row["status"]] for row in counties],
           ("Submitted" if submitted else "Not submitted") + ("" if not content["missing"] else ", incomplete")]
    yield ["", "Reported by", *[row["reporter"] for row in counties], ", ".join(content["reporter_callsigns"])]
    yield ["3", "DECs and ECs appointed", *["" for _ in counties], blank(content["positions"])]
    for key, (item, label) in VALUE_ITEMS.items():
        total = content["totals"][key]
        yield [item, label, *[blank(row["values"][key]) for row in counties], blank(total["value"])]
    yield ["", "DECs and ECs reporting", *["" for _ in counties], content["reporters"]]
    for key, label in TEXT_ITEMS.items():
        yield ["", label, *[row[key] for row in counties], content["texts"][key]["value"]]
