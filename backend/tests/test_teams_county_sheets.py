"""County information sheets and the section's directory (app/teams/county_sheets.py;
roadmap M1C-1, M1C-2).

Pinned:
- a leader's phone and email reach the section only with that person's consent
- a team only net, an agency's contacts and ordinary members are never on a sheet
- the section's own entry comes back when a team's link ends, and is never mixed
  with the team's
- what isn't known is written "Not stated"
Synthetic data only.
"""
import io
from datetime import datetime, timedelta, timezone

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from app.models import (
    Frequency, NetTemplate, TeamAgencyContact, TeamAppointment, TeamCountySheet, TeamHistory, TeamMemberProfile,
    TeamMembership, TeamSectionLink, TeamServedAgency, User,
)
from app.teams.county_sheets import net_when, workbook
from app.teams.service import create_team
from tests.test_teams_custom_fields import build, call

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)


async def profile_of(db, team, user, **values):
    member = await db.scalar(select(TeamMembership).where(TeamMembership.team_id == team.id, TeamMembership.user_id == user.id))
    row = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id))
    if row is None:
        row = TeamMemberProfile(membership_id=member.id)
        db.add(row)
    for key, value in values.items():
        setattr(row, key, value)
    return member


async def maine(client, db, owner):
    """A county team linked to a section, whose administrator is somebody else."""
    team, _, users, _ = await build(db, owner)
    sec = User(email="sec@example.com", callsign="W1SEC", name="Sec Example", is_active=True)
    db.add(sec)
    await db.flush()
    section = await create_team(db, sec, name="Example Section", kind="section")
    link = TeamSectionLink(team_id=team.id, section_team_id=section.id, status="active", requested_at=NOW)
    ec = await profile_of(db, team, owner, license_class="Amateur Extra", winlink_address="W1PINE@winlink.org",
                          phone_cell="207-555-0101", share_with_section=True)
    alternate = await profile_of(db, team, users["member"], license_class="General", winlink_address="hidden@winlink.org",
                                 phone_cell="207-555-0177", share_with_section=False)
    agency = TeamServedAgency(team_id=team.id, name="Example County EMA", kind="emergency_management", created_at=NOW)
    freq = Frequency(frequency="146.550", mode="FM")
    weekly = dict(schedule_type="weekly", schedule_config='{"day_of_week": 1, "time": "20:00"}', owner_id=owner.id, is_active=True)
    db.add_all([link, agency, freq, TeamAppointment(membership_id=ec.id, title="EC", created_at=NOW),
                TeamAppointment(membership_id=alternate.id, title="AEC", created_at=NOW)])
    await db.flush()
    db.add_all([TeamAgencyContact(agency_id=agency.id, name="Pat Director", phone="207-555-0188", created_at=NOW),
                NetTemplate(name="Weekly net", team_id=team.id, frequencies=[freq], **weekly),
                NetTemplate(name="Hidden net", team_id=team.id, team_only=True, **weekly)])
    await db.commit()
    return team, section, sec, users, link


async def counties(client, section, user):
    response = await call(client, "GET", f"/{section.id}/counties", user)
    assert response.status_code == 200, response.text
    return {row["name"]: row for row in response.json()["counties"]}, response.text


async def test_a_sheet_is_filled_from_the_teams_records(client, db, owner):
    team, section, sec, _, _ = await maine(client, db, owner)
    response = await call(client, "PUT", f"/{team.id}/county-sheet", owner, {
        "version": 0, "confirm": True, "fields": {"repeaters": "146.730 -, 100 Hz", "meeting_link": "https://example.com/meet"}})
    assert response.status_code == 200, response.text
    rows, text = await counties(client, section, sec)
    row = rows[team.name]  # listed without anyone adding the county
    sheet = row["sheet"]
    ec, alternate = sheet["leaders"]
    assert (ec["titles"], ec["license_class"], ec["winlink_address"], ec["contact"]["phone_cell"]) == (
        ["EC"], "Amateur Extra", "W1PINE@winlink.org", "207-555-0101")
    assert (alternate["titles"], alternate["license_class"], alternate["contact"]) == (["AEC"], "General", None)
    assert sheet["agencies"] == ["Example County EMA"]
    assert [(n["name"], n["when"], n["frequencies"]) for n in sheet["nets"]] == [("Weekly net", "Mondays at 8:00 PM", ["146.550 FM"])]
    assert sheet["fields"]["meeting_link"] == "https://example.com/meet" and row["missing"] == []
    for hidden in ("207-555-0177", "hidden@winlink.org", "Hidden net", "Pat Director", "207-555-0188"):
        assert hidden not in text
    logged = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "team.county_sheet_changed"))).one()
    assert "repeaters" in logged.details and "146.730" not in logged.details


async def test_who_reads_and_writes(client, db, owner):
    team, section, sec, users, link = await maine(client, db, owner)
    sheet, directory = f"/{team.id}/county-sheet", f"/{section.id}/counties"
    assert [(await call(client, "GET", sheet, u)).status_code for u in (owner, sec, users["member"], None)] == [200, 200, 403, 403]
    assert (await call(client, "PUT", sheet, sec, {"version": 0, "confirm": True})).status_code == 403
    assert (await call(client, "GET", directory, owner)).status_code == 404  # an unlisted section
    # Turned off: the section still sees the team is linked, and nothing else.
    settings = (await call(client, "GET", f"/{team.id}/settings", owner)).json()
    version = next(s["version"] for s in settings if s["key"] == "section_share.county_sheet")
    await call(client, "PUT", f"/{team.id}/settings/section_share.county_sheet", owner, {"value": False, "version": version})
    assert (await call(client, "GET", sheet, sec)).status_code == 403
    rows, text = await counties(client, section, sec)
    assert rows[team.name]["source"] == "not_shared" and "Weekly net" not in text
    (await db.get(TeamSectionLink, link.id, populate_existing=True)).status = "ended"
    await db.commit()
    assert (await call(client, "GET", sheet, sec)).status_code == 403
    assert (await counties(client, section, sec))[0] == {}


async def test_leadership_not_shared_is_not_a_gap(client, db, owner):
    team, section, sec, _, _ = await maine(client, db, owner)
    settings = (await call(client, "GET", f"/{team.id}/settings", owner)).json()
    version = next(s["version"] for s in settings if s["key"] == "section_share.leadership")
    await call(client, "PUT", f"/{team.id}/settings/section_share.leadership", owner, {"value": False, "version": version})
    row = (await counties(client, section, sec))[0][team.name]
    assert row["sheet"]["leaders"] is None and not {"ec", "alternate"} & set(row["missing"])


async def test_the_sections_own_entry_gives_way_and_comes_back(client, db, owner):
    team, section, sec, _, link = await maine(client, db, owner)
    path = f"/{section.id}/counties"
    body = {"name": "Example County", "fields": {"ec": "Old EC, W1OLD"}}
    added = (await call(client, "POST", path, sec, body)).json()["counties"]
    mine = next(row for row in added if row["name"] == "Example County")
    assert mine["source"] == "section" and set(mine["missing"]) == {"alternate", "nets", "repeaters"}
    assert (await call(client, "POST", path, sec, {"name": "EXAMPLE county"})).status_code == 409
    changed = await call(client, "PUT", f"{path}/{mine['id']}", sec, {"name": "Example County", "version": 1, "team_id": team.id})
    rows = changed.json()["counties"]
    assert [(r["name"], r["source"]) for r in rows] == [("Example County", "team")] and "W1OLD" not in changed.text
    assert (await call(client, "POST", path, sec, {"name": "Second", "team_id": team.id})).status_code == 409
    assert (await call(client, "POST", path, sec, {"name": "Third", "team_id": section.id})).status_code == 400
    assert await db.scalar(select(TeamCountySheet)) is None  # nothing written to the team
    (await db.get(TeamSectionLink, link.id, populate_existing=True)).status = "ended"
    await db.commit()
    row = (await counties(client, section, sec))[0]["Example County"]
    assert (row["source"], row["section_fields"]["ec"], row["team_id"]) == ("section", "Old EC, W1OLD", None)
    assert (await call(client, "DELETE", f"{path}/{mine['id']}?version=1", sec)).status_code == 409
    assert (await call(client, "DELETE", f"{path}/{mine['id']}?version=2", sec)).status_code == 204


async def test_one_save_never_replaces_another(client, db, owner):
    team, *_ = await maine(client, db, owner)
    path = f"/{team.id}/county-sheet"
    assert (await call(client, "PUT", path, owner, {"version": 0, "fields": {"events": "Field Day"}})).json()["version"] == 1
    assert (await call(client, "PUT", path, owner, {"version": 0, "fields": {}})).status_code == 409
    kept = (await call(client, "PUT", path, owner, {"version": 1, "confirm": True})).json()
    assert kept["fields"]["events"] == "Field Day" and kept["confirmed_at"]
    for link in ("javascript:alert(1)", "example.com"):
        assert (await call(client, "PUT", path, owner, {"version": 2, "fields": {"website": link}})).status_code == 422


async def test_a_sheet_goes_stale(client, db, owner):
    team, section, sec, *_ = await maine(client, db, owner)
    await call(client, "PUT", f"/{team.id}/county-sheet", owner, {"version": 0, "confirm": True})
    (await db.scalar(select(TeamCountySheet))).confirmed_at = NOW - timedelta(days=400)
    await db.commit()
    assert "confirmed" in (await counties(client, section, sec))[0][team.name]["missing"]


async def test_the_workbook_has_a_tab_per_county(client, db, owner):
    team, section, sec, *_ = await maine(client, db, owner)
    path = f"/{section.id}/counties"
    for name in ("A/B: a county with a very long name indeed", "A/B: a county with a very long name inland", "Vacant County"):
        await call(client, "POST", path, sec, {"name": name, "vacant": name.startswith("Vacant"), "fields": {"events": "=1+1"}})
    response = await call(client, "GET", f"{path}/workbook", sec)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    book = load_workbook(io.BytesIO(response.content))
    assert len(book.sheetnames) == 5 and len({name.casefold() for name in book.sheetnames}) == 5
    assert all(len(name) <= 31 for name in book.sheetnames)
    cells = {row[0].value: row[1].value for row in book["Vacant County"].iter_rows()}
    assert (cells["EC"], cells["Alternate"], cells["Supported events"]) == ("Vacant", "Not stated", "'=1+1")
    lines = [(row[0].value, row[1].value) for row in book[team.name].iter_rows()]
    assert ("Net", "Weekly net, Mondays at 8:00 PM, 146.550 FM") in lines
    assert [value for label, value in lines if label == "  Winlink"] == ["W1PINE@winlink.org", "Not shared"]
    assert "207-555-0177" not in str([[c.value for c in row] for sheet in book for row in sheet.iter_rows()])


@pytest.mark.parametrize("kind, config, expected", [
    ("daily", '{"time": "07:30"}', "Daily at 7:30 AM"),
    ("monthly", '{"day_of_week": 4, "week_of_month": [2, 5], "time": "19:00"}', "2nd, Last Thursday of the month at 7:00 PM"),
    ("ad_hoc", '{"day_of_week": 1, "time": "18:00"}', "As needed"), ("weekly", "{}", "As needed"), (None, None, "As needed"),
])
async def test_when_a_net_meets(kind, config, expected):
    assert net_when(NetTemplate(schedule_type=kind, schedule_config=config)) == expected


async def test_the_workbook_uses_the_sections_day_and_a_vacancy_is_not_a_gap():
    evening = datetime(2026, 12, 24, 3, 0, tzinfo=timezone.utc)  # 10 PM on the 23rd in Maine
    row = dict(name="Example", team_name=None, source="section", vacant=True, confirmed_at=evening, missing=["ec", "nets", "confirmed"],
               section_fields=dict.fromkeys(("ec", "alternate", "contact", "agencies", "other_nets", "repeaters", "meetings", "meeting_link", "website", "events"), ""))
    book = load_workbook(io.BytesIO(workbook("Example", [row], evening.date(), "America/New_York")))
    assert [c.value for c in book["Counties"][3]][2:] == ["Vacant", "Not stated", "Nets", "2026-12-23"]
    assert [c.value for c in list(book["Example"].iter_rows())[-1]] == ["Last confirmed", "2026-12-23"]


async def test_an_empty_section_still_gives_a_workbook():
    assert load_workbook(io.BytesIO(workbook("Example", [], NOW))).sheetnames == ["Counties"]
