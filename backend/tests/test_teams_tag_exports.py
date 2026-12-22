"""M1A Part 4: a board's rows for the served agency, the printed sign-in
sheet and its layouts (TEAM-ACTIVATION-CALLOUTS.md 5.19, TM-47). Synthetic
teams only."""
import csv
import io
import json
from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from app.models import (
    TeamAppointment, TeamGrant, TeamHistory, TeamMemberProfile, TeamMembership, TeamMemberTag,
    TeamPolicySetting, TeamServedAgency, TeamTagBoard, TeamTagBoardExport,
)
from app.teams.service import create_team
from tests.test_teams_custom_fields import NOW, _record, build, call
from tests.test_teams_tag_boards import HALL, change, opened, request, start

pytestmark = pytest.mark.asyncio
FOOTER = "  Per diem claims need this sheet.\\n\\n\\tSigned copies go to the County.  "
SOURCE = "County EMA office"


async def exported(client, path, user, status=200):
    result = await call(client, "POST", path + "/export", user)
    assert result.status_code == status, result.text
    if status != 200:
        return None
    assert result.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(result.content.decode("utf-8-sig"), newline="")))
    return rows, result.headers["content-disposition"].split('filename="')[1].rstrip('"')


async def sheet(client, team, user, body, status=200):
    return await request(client, "POST", f"/{team.id}/tag-boards/sheet", user, body, status)


async def profile_of(db, member):
    return await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id))


async def layout(client, team, user, status=201, **fields):
    return await request(client, "POST", f"/{team.id}/roster-templates", user,
                         {"title": "County roster", **fields}, status)


# ========== ROWS ==========

async def test_rows_blank_departure_travel_void_and_row_ids(client, db, owner):
    team, target, users, _ = await build(db, owner)
    second = await _record(db, team, first_name="Sam")
    target.stage = "active"
    db.add(TeamAppointment(membership_id=target.id, title="AEC", created_at=NOW))
    await db.commit()
    path, board = await opened(client, team, owner)

    # Two hours on site with 90 minutes of round trip travel.
    first = await start(client, path, owner, target.id, at="2026-01-10T14:00:00Z", travel_minutes=90)
    await change(client, path, owner, first, "out", at="2026-01-10T16:00:00Z")
    # A struck visit keeps its number and is left out; the next one is 3.
    wrong = await start(client, path, owner, target.id, at="2026-01-10T17:00:00Z")
    await request(client, "POST", f"{path}/tags/{wrong['id']}/void", owner,
                  {"channel": "radio", "version": wrong["version"], "reason": "Wrong person"})
    await start(client, path, owner, target.id, at="2026-01-10T18:00:00Z", channel="paper")
    # Someone who only reported En route has no time in.
    await start(client, path, owner, second.id, kind="en_route", travel_minutes=30)

    # The day of the board follows the team's zone, not UTC.
    (await db.get(TeamTagBoard, board["id"])).opened_at = datetime(2026, 1, 11, 2, 0, tzinfo=timezone.utc)
    setting = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == "timezone"))
    setting.value = json.dumps("America/New_York")
    await db.commit()

    rows, filename = await exported(client, path, owner)
    assert list(rows[0]) == [
        "Row ID", "Export number", "Occasion", "Date", "Name", "Callsign", "Title", "Agency", "Phone", "Email",
        "Time in", "Time out", "Presence minutes", "Travel minutes round trip", "Recorded by", "Channel"]
    by_id = {row["Row ID"]: row for row in rows}
    prefix = f"B{board['id']}-M{target.id}-"
    assert set(by_id) == {prefix + "1", prefix + "3", f"B{board['id']}-M{second.id}-1"}
    done, still, travelling = by_id[prefix + "1"], by_id[prefix + "3"], by_id[f"B{board['id']}-M{second.id}-1"]
    assert (done["Time in"], done["Time out"]) == ("2026-01-10 09:00", "2026-01-10 11:00")
    assert (done["Presence minutes"], done["Travel minutes round trip"]) == ("120", "90")
    assert (done["Date"], done["Occasion"], done["Export number"]) == ("2026-01-10", "Practice", "1")
    assert (done["Title"], done["Agency"], done["Channel"]) == ("AEC", team.name, "Radio")
    assert done["Recorded by"] and "@" not in done["Recorded by"]
    # Nothing fills in a missing departure.
    assert (still["Time out"], still["Presence minutes"], still["Channel"]) == ("", "", "Paper")
    assert (travelling["Time in"], travelling["Time out"], travelling["Travel minutes round trip"]) == ("", "", "30")
    assert filename == "practice-2026-01-10.csv"
    visits = await db.scalar(select(func.count()).select_from(TeamMemberTag).where(
        TeamMemberTag.board_id == board["id"], TeamMemberTag.state != "out"))
    assert visits == 3  # exporting changed no tag (two open visits and the struck one)


async def test_second_export_is_a_rerun_with_receipts_and_history(client, db, owner):
    team, target, users, _ = await build(db, owner)
    path, board = await opened(client, team, owner)
    await start(client, path, owner, target.id)
    first, first_name = await exported(client, path, owner)
    second, second_name = await exported(client, path, owner)
    third, third_name = await exported(client, path, owner)
    day = first_name[len("practice-"):-len(".csv")]
    assert second_name == f"practice-{day}-re-run-1-of-export-1-{day}.csv"
    assert third_name == f"practice-{day}-re-run-2-of-export-1-{day}.csv"
    assert [rows[0]["Export number"] for rows in (first, second, third)] == [
        "1", f"Re-run 1 of export 1 ({day})", f"Re-run 2 of export 1 ({day})"]
    assert first[0]["Row ID"] == second[0]["Row ID"] == third[0]["Row ID"]

    receipts = (await db.scalars(select(TeamTagBoardExport).order_by(TeamTagBoardExport.export_number))).all()
    assert [(r.export_number, r.row_count, r.row_ids, r.exported_by_id) for r in receipts] == [
        (n, 1, [first[0]["Row ID"]], owner.id) for n in (1, 2, 3)]
    logged = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "team.tag_board_exported")
                               .order_by(TeamHistory.id))).all()
    assert [json.loads(row.details) for row in logged] == [
        {"board_id": board["id"], "export_number": n, "rows": 1} for n in (1, 2, 3)]


async def test_formula_cells_are_neutralized(client, db, owner):
    team, *_ = await build(db, owner)
    path, _ = await opened(client, team, owner, name="=HYPERLINK(1)")
    for value in ("=1+1", "+1", "-1", "@SUM", "\tx", "\rx"):
        guest = await request(client, "POST", path + "/guests", owner,
                              {"name": "Visitor", "agency": "Agency"}, 201)
        # Written straight to the record: the API trims tabs and returns.
        record = await db.scalar(select(TeamMemberProfile).where(
            TeamMemberProfile.membership_id == guest["membership_id"]))
        record.first_name = record.guest_agency = record.guest_title = record.phone_cell = value
        await db.commit()
        await start(client, path, owner, guest["membership_id"])
    rows, _ = await exported(client, path, owner)
    assert {row["Occasion"] for row in rows} == {"'=HYPERLINK(1)"}
    for column in ("Name", "Title", "Agency", "Phone"):
        assert sorted(row[column] for row in rows) == sorted("'" + v for v in ("=1+1", "+1", "-1", "@SUM", "\tx", "\rx"))


async def test_guests_are_on_the_rows_and_in_no_team_count(client, db, owner):
    team, target, users, _ = await build(db, owner)
    before = (await request(client, "GET", f"/{team.id}", owner))["stats"]["member_count"]
    path, board = await opened(client, team, owner)
    guest = await request(client, "POST", path + "/guests", owner, {
        "name": "Gail Guest", "agency": "Red Cross", "title": "Volunteer", "phone": "207-555-0100",
        "email": "gail@example.org"}, 201)
    await start(client, path, owner, guest["membership_id"])
    rows, _ = await exported(client, path, owner)
    assert {k: rows[0][k] for k in ("Name", "Agency", "Title", "Phone", "Email")} == {
        "Name": "Gail Guest", "Agency": "Red Cross", "Title": "Volunteer", "Phone": "207-555-0100",
        "Email": "gail@example.org"}
    printed = await sheet(client, team, owner, {"board_id": board["id"]})
    assert [row["name"] for row in printed["rows"]] == ["Gail Guest"]
    assert (await request(client, "GET", f"/{team.id}", owner))["stats"]["member_count"] == before


async def test_only_this_teams_rows(client, db, owner):
    team, target, users, _ = await build(db, owner)
    other = await create_team(db, users["stranger"], name="Other team")
    stranger = await _record(db, other)
    board = TeamTagBoard(team_id=other.id, name="Practice", opened_at=NOW)
    db.add(board)
    await db.flush()
    db.add(TeamMemberTag(board_id=board.id, membership_id=stranger.id, ordinal=1, state="in", in_at=NOW))
    await db.commit()
    path, mine = await opened(client, team, owner)
    await start(client, path, owner, target.id)
    rows, _ = await exported(client, path, owner)
    assert [row["Row ID"] for row in rows] == [f"B{mine['id']}-M{target.id}-1"]
    # Another team's board, people and layouts are not reachable from this one.
    await exported(client, f"/{team.id}/tag-boards/{board.id}", owner, 404)
    await sheet(client, team, owner, {"blank": True, "name": "Practice", "membership_ids": [stranger.id]}, 422)
    options = await request(client, "GET", f"/{team.id}/tag-boards/sheet-options?name=Practice&board_id={mine['id']}",
                            owner)
    assert options["last_ids"] == [] and stranger.id not in {p["membership_id"] for p in options["people"]}


# ========== WHO MAY ==========

async def test_who_may_export_and_contacts_follow_the_roster_rule(client, db, owner):
    team, target, users, _ = await build(db, owner)
    hidden, shared = await _record(db, team), await _record(db, team)
    for member, share, phone in ((hidden, False, "207-555-0111"), (shared, True, "207-555-0122")):
        record = await profile_of(db, member)
        record.share_with_team, record.phone_cell = share, phone
    await db.commit()
    # A plain member opens a board and so keeps it.
    path, board = await opened(client, team, users["member"])
    assert board["actions"]["export"] is True
    for member in (hidden, shared):
        await start(client, path, users["member"], member.id)
    rows, _ = await exported(client, path, users["member"])
    assert {row["Row ID"].split("-")[1]: row["Phone"] for row in rows} == {
        f"M{hidden.id}": "", f"M{shared.id}": "207-555-0122"}
    for key in ("team_admin", "roster_mgr"):
        rows, _ = await exported(client, path, users[key])
        assert sorted(row["Phone"] for row in rows) == ["207-555-0111", "207-555-0122"]
        assert (await request(client, "GET", path + "/header", users[key]))["actions"]["export"] is True
    # A unit manager, even with the whole board in view, may not.
    for key in ("unit_in", "unit_out"):
        assert (await request(client, "GET", path + "/header", users[key]))["actions"]["export"] is False
        await exported(client, path, users[key], 403)
        await sheet(client, team, users[key], {"board_id": board["id"]}, 403)
        await sheet(client, team, users[key], {"blank": True, "name": "Practice"}, 403)
    listing = await request(client, "GET", f"/{team.id}/tag-boards", users["member"])
    assert not listing["actions"]["sheet"] and not listing["actions"]["manage_templates"]
    await sheet(client, team, users["member"], {"blank": True, "name": "Practice"}, 403)
    listing = await request(client, "GET", f"/{team.id}/tag-boards", users["roster_mgr"])
    assert listing["actions"]["sheet"] and not listing["actions"]["manage_templates"]

    # With the member directory off, a plain member's keeper gets no contact details.
    row = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == "roster_visible_to_members"))
    row.value = json.dumps(False)
    await db.commit()
    rows, _ = await exported(client, path, users["member"])
    assert {row["Phone"] for row in rows} == {""}


async def test_an_empty_board_is_not_exported(client, db, owner):
    team, *_ = await build(db, owner)
    path, _ = await opened(client, team, owner)
    await exported(client, path, owner, 409)
    assert await db.scalar(select(func.count()).select_from(TeamTagBoardExport)) == 0


# ========== SIGN-IN SHEET ==========

async def test_filled_and_blank_sheets(client, db, owner):
    team, target, users, _ = await build(db, owner)
    second = await _record(db, team, first_name="Sam")
    await db.commit()
    path, last = await opened(client, team, owner, name="Business meeting")
    for member in (target, second):
        row = await start(client, path, owner, member.id, travel_minutes=20)
        await change(client, path, owner, row, "out")
    await request(client, "POST", path + "/close", owner, {"acknowledged_membership_ids": []})
    path, board = await opened(client, team, owner, name="business meeting ")

    options = await request(
        client, "GET", f"/{team.id}/tag-boards/sheet-options?board_id={board['id']}", owner)
    assert options["last_ids"] == sorted([target.id, second.id])
    assert options["last_date"] and options["default_template_id"] is None and options["templates"] == []

    blank = await sheet(client, team, owner, {
        "board_id": board["id"], "blank": True, "membership_ids": options["last_ids"]})
    assert blank["blank"] and blank["start"] is None and blank["end"] is None and blank["date"] == board["date"]
    assert len(blank["rows"]) == 2
    assert all(row["time_in"] is row["time_out"] is row["travel_minutes"] is None for row in blank["rows"])
    # Ahead of any board: a name and a date are enough.
    ahead = await sheet(client, team, owner, {"blank": True, "name": "Drill", "on": "2027-01-05"})
    assert (ahead["occasion"], ahead["date"], ahead["rows"]) == ("Drill", "2027-01-05", [])

    # An applicant or a former member can't be listed as expected.
    for stage in ("interested", "historical"):
        other = await _record(db, team, stage=stage, first_name="Nat")
        await db.commit()
        await sheet(client, team, owner, {"blank": True, "name": "Drill", "membership_ids": [other.id]}, 422)

    await start(client, path, owner, target.id)
    filled = await sheet(client, team, owner, {"board_id": board["id"]})
    assert filled["start"] and filled["end"] is None
    assert filled["rows"][0]["time_in"] and filled["rows"][0]["time_out"] is None
    assert filled["layout"]["title"] == "Attendance roster" and filled["layout"]["footer_text"] is None
    assert "ICS" not in json.dumps(filled["layout"])
    # Neither a signature nor an attestation is part of a row.
    assert set(filled["rows"][0]) == {
        "membership_id", "name", "callsign", "title", "agency", "phone", "email", "travel_minutes", "time_in",
        "time_out"}
    logged = (await db.scalars(select(TeamHistory).where(
        TeamHistory.action == "team.tag_sign_in_sheet_printed"))).all()
    assert len(logged) == 3
    await sheet(client, team, owner, {"board_id": board["id"], "name": "Other"}, 422)
    await sheet(client, team, owner, {"blank": True}, 422)


# ========== LAYOUTS ==========

async def test_layouts_need_a_source_and_keep_the_footer_verbatim(client, db, owner):
    team, target, users, _ = await build(db, owner)
    agency = TeamServedAgency(team_id=team.id, name="County EMA", kind="emergency_management", created_at=NOW)
    db.add(agency)
    await db.commit()
    root = f"/{team.id}/roster-templates"
    for key in ("member", "roster_mgr", "unit_in"):
        await layout(client, team, users[key], 403)

    # A draft needs no source. Publishing does, and footer text needs its date.
    await layout(client, team, owner, 422, published=True)
    await layout(client, team, owner, 422, published=True, source="   ")
    await layout(client, team, owner, 422, published=True, source=SOURCE, footer_text=FOOTER)
    draft = await layout(client, team, owner, agency_id=agency.id, footer_text=FOOTER)
    assert not draft["published"] and draft["agency"] == "County EMA"
    assert (await request(client, "GET", root, users["member"]))["templates"] == []
    await sheet(client, team, owner, {"blank": True, "name": "Drill", "template_id": draft["id"]}, 422)
    setting = f"/{team.id}/settings/tag_board.roster_template"
    await request(client, "PUT", setting, owner, {"version": 1, "value": draft["id"]}, 422)

    published = await request(client, "PUT", f"{root}/{draft['id']}", owner, {
        "title": "County roster", "agency_id": agency.id, "footer_text": FOOTER, "source": SOURCE,
        "revision_date": "2025-07-01", "labels": {"agency": "Organization", "name": ""}, "published": True,
        "version": draft["version"]})
    assert published["footer_text"] == FOOTER and published["labels"] == {"agency": "Organization"}
    # A published layout can't lose its source.
    await request(client, "PUT", f"{root}/{draft['id']}", owner, {
        "title": "County roster", "published": True, "version": published["version"]}, 422)
    await request(client, "PUT", f"{root}/{draft['id']}", owner, {"title": "X", "version": 1}, 409)

    await request(client, "PUT", setting, owner, {"version": 1, "value": draft["id"]})
    assert (await request(client, "GET", root, users["member"]))["templates"][0]["is_default"]
    chosen = await sheet(client, team, owner, {"blank": True, "name": "Drill"})
    assert chosen["layout"]["footer_text"] == FOOTER
    assert (chosen["layout"]["source"], chosen["layout"]["revision_date"]) == (SOURCE, "2025-07-01")
    assert chosen["layout"]["labels"]["agency"] == "Organization" and chosen["layout"]["labels"]["name"] == "Name"
    plain = await sheet(client, team, owner, {"blank": True, "name": "Drill", "template_id": None})
    assert plain["layout"]["footer_text"] is None

    # Removing the team's choice puts the sheet back to plain.
    result = await call(client, "DELETE", f"{root}/{draft['id']}?version={published['version']}", owner)
    assert result.status_code == 204, result.text
    settings = await request(client, "GET", f"/{team.id}/settings", owner)
    assert next(s for s in settings if s["key"] == "tag_board.roster_template")["value"] is None
    assert (await sheet(client, team, owner, {"blank": True, "name": "Drill"}))["layout"]["source"] is None


async def test_another_teams_layout_and_agency_are_refused(client, db, owner):
    team, target, users, _ = await build(db, owner)
    boss = users["stranger"]
    other = await create_team(db, boss, name="Other team")
    agency = TeamServedAgency(team_id=other.id, name="Theirs", kind="emergency_management", created_at=NOW)
    db.add(agency)
    await db.commit()
    theirs = await layout(client, other, boss, published=True, source=SOURCE)
    await layout(client, team, owner, 422, agency_id=agency.id)
    await request(client, "PUT", f"/{team.id}/settings/tag_board.roster_template", owner,
                  {"version": 1, "value": theirs["id"]}, 422)
    await sheet(client, team, owner, {"blank": True, "name": "Drill", "template_id": theirs["id"]}, 422)
    await request(client, "PUT", f"/{team.id}/roster-templates/{theirs['id']}", owner,
                  {"title": "Mine", "version": 1}, 404)
