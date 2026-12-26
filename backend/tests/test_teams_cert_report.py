"""Teams M4-7: Maine's annual CERT report (app/teams/cert_report.py,
routers/teams_cert_report.py).

The 12 months ending June 30, 2026 are worked by hand below. Synthetic data
only, times in America/New_York.
"""
import io
import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from openpyxl import load_workbook
from sqlalchemy import event, select

from app.models import (
    DrillPlan, TeamActivitySeries, TeamAppointment, TeamExercise, TeamHistory, TeamMemberProfile, TeamPlannedActivity,
    TeamPolicySetting, TeamTrainingCourse, TeamTrainingLevelRecord, TeamTrainingRecord, TeamUnit, TeamUnitAssignment,
)
from app.teams import access as A
from app.teams import cert_report as R
from app.teams.service import create_team
from tests.test_teams_custom_fields import build, call
from tests.test_teams_hours import LONG_AGO, ZONE, World, local, use_zone, w  # noqa: F401 (w is a fixture)

pytestmark = pytest.mark.asyncio
ENDING = date(2026, 6, 30)
AT = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)
SECRETS = ("12 Secret Road", "Hiddenville", "Privacy County")


def maine(team, *, region="ME", country="US", programs=("ares", "cert")):
    team.country, team.region, team.programs = country, region, json.dumps(list(programs))


async def profile_of(db, person):
    return await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == person.id))


async def activity(w, name, opened, closed, purposes, *, kind=None, net=None):
    board = await w.board(opened, closed, net=net)
    board.name, board.purposes, board.kind = name, purposes, kind
    return board


def trained(person, day, *, key=None, course=None, status="checked"):
    return TeamTrainingRecord(membership_id=person.id, course_key=key, course_id=course, completed_on=day,
                              status=status, created_at=LONG_AGO)


def planned(w, name, starts, purposes, **extra):
    at = local(starts)
    return TeamPlannedActivity(team_id=w.team.id, regular_on=at.date(), kind="meeting", name=name, starts_at=at,
                               ends_at=at + timedelta(hours=1), purposes=purposes, created_at=LONG_AGO, **extra)


async def year(w):
    """The hand-worked year, July 1, 2025 to June 30, 2026.

    Members now: the team's creator, A (active), B (reserve), C (trainee) = 4.
    A former member, a guest and somebody interested are not on the roster.

    Jul  1 2025  activation "Flood"           A 1 h            Deployment (first day)
    Feb  2 2026  business meeting             A 1 h            Meeting
    Mar 10       exercise "Spring exercise"   A 2 h, B 1 h     Exercise, 3 h
    Apr  1       training "Radio class"       A 2 h            Training
    May  5       a net                        A 1 h, B 1 h     counted as a net
    Jun 30       emergency "Search"           B 1 h            Deployment (last day)
    Left out: June 30, 2025 and July 1, 2026 (outside), a demo net, and a board
    nobody signed in on.

    Exercises 1, deployments 2, training events 1, nets 1.
    Person-hours 1 + 1 + 3 + 2 + 2 + 1 = 10.
    """
    maine(w.team)
    a = await w.person("KC1AAAA")
    b = await w.person("KC1BBBB", stage="reserve")
    c = await w.person("KC1CCCC", stage="trainee")
    former = await w.person("KC1DDDD", stage="historical", historical_disposition="left",
                            historical_on=date(2026, 6, 1))
    guest = await w.person("KC1GGGG", stage="external")
    await w.person("KC1IIII", stage="interested")

    flood = await activity(w, "Flood", "2025-07-01 08:00", "2025-07-01 09:00", ["public_service"], kind="activation")
    await w.visit(flood, a, "2025-07-01 08:00", "2025-07-01 09:00")
    meeting = await activity(w, "Business meeting", "02-02 19:00", "02-02 20:00", ["business_meeting"])
    await w.visit(meeting, a, "02-02 19:00", "02-02 20:00")
    exercise = await activity(w, "Spring exercise", "03-10 18:00", "03-10 20:00", ["exercise"], kind="drill")
    await w.visit(exercise, a, "03-10 18:00", "03-10 20:00")
    await w.visit(exercise, b, "03-10 18:00", "03-10 19:00")
    w.db.add(TeamExercise(board_id=exercise.id, exercise_type="full-scale", modes=["deployed"], message_goal=20,
                          messages_passed=12, version=1))
    training = await activity(w, "Radio class", "04-01 18:00", "04-01 20:00", ["training"])
    await w.visit(training, a, "04-01 18:00", "04-01 20:00")
    net = await w.net("05-05 19:00", "05-05 20:00")
    net.name = "Weekly net"
    await w.check_in(net, a, "05-05 19:00")
    await w.check_in(net, b, "05-05 19:00")
    search = await activity(w, "Search", "06-30 18:00", "06-30 19:00", ["emergency"])
    await w.visit(search, b, "06-30 18:00", "06-30 19:00")

    for name, day in (("Too early", "2025-06-30"), ("Too late", "2026-07-01")):
        outside = await activity(w, name, f"{day} 10:00", f"{day} 11:00", ["exercise"])
        await w.visit(outside, a, f"{day} 10:00", f"{day} 11:00")
    await activity(w, "Opened by mistake", "04-04 10:00", "04-04 10:01", ["exercise"])
    demo = await w.net("05-06 19:00", "05-06 20:00", is_demo=True)
    await w.check_in(demo, a, "05-06 19:00")

    # ---------- Training ----------
    own = TeamTrainingCourse(team_id=w.team.id, name="County orientation", renewal_months=12, created_at=LONG_AGO)
    w.db.add(own)
    await w.db.flush()
    w.db.add_all([
        trained(a, date(2025, 7, 1), key="is-100"),          # first day
        trained(a, date(2025, 6, 30), key="is-700"),         # the day before
        trained(a, date(2024, 1, 1), course=own.id),         # expired long ago
        trained(a, None, key="is-200", status="reported"),   # no date: held, but not in this year
        trained(c, date(2026, 6, 30), key="is-100", status="reported"),
        trained(former, date(2026, 3, 1), key="is-100"),
        trained(guest, date(2026, 3, 1), key="is-100"),
    ])
    start = await w.db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == w.team.id, TeamPolicySetting.key == "training.start"))
    start.value = json.dumps("ares_task_book")
    w.db.add(TeamTrainingLevelRecord(membership_id=a.id, level="Basic", signed_on=date(2026, 1, 1),
                                     outcome="recommended", created_at=LONG_AGO))

    # ---------- Scheduled, July 1, 2026 to June 30, 2027 ----------
    series = TeamActivitySeries(team_id=w.team.id, kind="meeting", name="Monthly class", repeat="monthly", nth=1,
                                last_on=date(2026, 7, 1), start_time="00:00", minutes=60, purposes=["training"])
    w.db.add(series)
    await w.db.flush()
    w.db.add_all([
        planned(w, "Monthly class", "2026-07-01 00:00", ["training"], series_id=series.id, place_text="Fire station",
                training_session={"courses": [{"course_key": "is-700"}, {"course_id": own.id}], "trainer_ids": []}),
        planned(w, "Last day class", "2027-06-30 23:00", ["training"]),
        planned(w, "Before the window", "2026-06-30 23:00", ["training"]),
        planned(w, "After the window", "2027-07-01 00:00", ["training"]),
        planned(w, "Cancelled class", "2026-08-01 10:00", ["training"], cancelled_at=LONG_AGO),
        planned(w, "An exercise", "2026-09-01 10:00", ["exercise"]),
    ])

    # ---------- Roster details ----------
    north = TeamUnit(team_id=w.team.id, name="North", created_at=LONG_AGO)
    w.db.add(north)
    await w.db.flush()
    w.db.add(TeamUnitAssignment(membership_id=a.id, unit_id=north.id, is_primary=True, created_at=LONG_AGO))
    w.db.add(TeamAppointment(membership_id=a.id, title="AEC", created_at=LONG_AGO))
    w.db.add(TeamAppointment(membership_id=a.id, title="Old title", ends_on=date(2025, 1, 1), created_at=LONG_AGO))
    profile = await profile_of(w.db, a)
    profile.address, profile.town, profile.county = SECRETS
    profile.license_class = "General"
    await w.db.commit()
    return dict(a=a, b=b, c=c, former=former, guest=guest)


async def test_an_activity_with_no_purpose_is_other(w):
    await use_zone(w.db, w.team)
    person = await w.person("KC1AAAA")
    board = await activity(w, "Tower visit", "06-01 10:00", "06-01 11:00", None)
    await w.visit(board, person, "06-01 10:00", "06-01 11:00")
    await w.db.commit()
    content = await R.build(w.db, w.team, ZONE, ENDING, AT)
    assert [(a["name"], a["type"]) for a in content["activities"]] == [("Tower visit", "Other")]


async def test_the_hand_worked_year(w):
    people = await year(w)
    content = await R.build(w.db, w.team, ZONE, ENDING, AT, addresses=True)
    assert (content["first_day"], content["last_day"]) == ("2025-07-01", "2026-06-30")
    assert (content["next_first_day"], content["next_last_day"]) == ("2026-07-01", "2027-06-30")
    assert content["summary"] == dict(members=4, exercises=1, deployments=2, training_events=1, nets=1,
                                      person_hours=10.0, courses=2)
    assert content["unrecorded"] == 0
    assert [(a["date"], a["name"], a["type"], a["people"], a["person_hours"]) for a in content["activities"]] == [
        ("2025-07-01", "Flood", "Deployment", 1, 1.0),
        ("2026-02-02", "Business meeting", "Meeting", 1, 1.0),
        ("2026-03-10", "Spring exercise", "Exercise", 2, 3.0),
        ("2026-04-01", "Radio class", "Training", 1, 2.0),
        ("2026-06-30", "Search", "Deployment", 1, 1.0)]
    assert content["activities"][2]["details"] == "Full-scale; Deployed; 12 of 20 messages passed"

    assert [(r["callsign"], r["completed_on"], r["checked"]) for r in content["completed"]] == [
        ("KC1AAAA", "2025-07-01", True), ("KC1CCCC", "2026-06-30", False)]
    assert [(r["name"], r["date"], r["place"], r["repeats"]) for r in content["scheduled"]] == [
        ("Monthly class", "2026-07-01", "Fire station", "Every month"), ("Last day class", "2027-06-30", "", "")]
    assert content["scheduled"][0]["courses"].endswith(", County orientation")

    roster = {row["membership_id"]: row for row in content["roster"]}
    assert set(roster) >= {people[key].id for key in "abc"} and len(roster) == 4
    a, b, c = (roster[people[key].id] for key in "abc")
    assert (a["status"], b["status"], c["status"]) == ("Active", "Reserve", "Trainee")
    assert (a["address"], a["town"], a["county"], a["date_of_birth"]) == (*SECRETS, "")
    assert (a["unit"], a["duties"]) == ("North", "AEC")
    assert (b["unit"], b["duties"]) == ("ARES, CERT", "")
    held = a["certifications"].split("; ")
    assert held[-2:] == ["Task Book: Basic", "License: General"]
    assert [text.split()[0] for text in held[:-2]] == ["IS-100", "IS-200", "IS-700"]
    assert "County orientation" not in a["certifications"]
    assert b["certifications"] == ""
    assert not any(field in row for row in (await R.build(w.db, w.team, ZONE, ENDING, AT))["roster"]
                   for field in R.ADDRESS_FIELDS)


@pytest.mark.parametrize("ending, reported, following", [
    ("2026-06-30", ("2025-07-01", "2026-06-30"), ("2026-07-01", "2027-06-30")),
    ("2028-02-29", ("2027-03-01", "2028-02-29"), ("2028-03-01", "2029-02-28")),
    ("2027-02-28", ("2026-03-01", "2027-02-28"), ("2027-03-01", "2028-02-28")),
    ("2025-02-28", ("2024-02-29", "2025-02-28"), ("2025-03-01", "2026-02-28")),
])
async def test_the_twelve_months(ending, reported, following):
    got = R.periods(date.fromisoformat(ending))
    assert got == (tuple(map(date.fromisoformat, reported)), tuple(map(date.fromisoformat, following)))


async def test_the_page_and_its_date(client, w):
    await year(w)
    url = f"/{w.team.id}/cert-report"
    response = await call(client, "GET", url + "?ending=2026-06-30", w.lead)
    assert response.status_code == 200, response.text
    assert response.json()["summary"]["person_hours"] == 10.0
    for secret in (*SECRETS, '"address"', '"town"', '"county"', "date_of_birth"):
        assert secret not in response.text, secret
    today = datetime.now(ZoneInfo(ZONE)).date()
    assert (await call(client, "GET", url, w.lead)).json()["ending"] == today.isoformat()
    for bad in (today + timedelta(days=2), "1999-12-31", "0001-01-01", "2026-13-01", "20260630", "June"):
        for suffix in ("", ".xlsx"):
            response = await call(client, "GET", f"{url}{suffix}?ending={bad}", w.lead)
            assert response.status_code == 422, (bad, suffix)


async def test_the_spreadsheet(client, db, w):
    people = await year(w)
    profile = await profile_of(db, people["a"])
    profile.address, profile.town = '=HYPERLINK("http://example.com")', "+Town\x0b"
    board = await activity(w, "\x07=1+1", "06-01 10:00", "06-01 11:00", ["exercise"])
    await w.visit(board, people["a"], "06-01 10:00", "06-01 11:00")
    await db.commit()

    response = await call(client, "GET", f"/{w.team.id}/cert-report.xlsx?ending=2026-06-30", w.lead)
    assert response.status_code == 200, response.text
    assert "cert-report-2026-06-30.xlsx" in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "no-store"
    book = load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == ["Summary", "Activities", "Training", "Roster"]
    summary = {row[0]: row[1] for row in book["Summary"].iter_rows(values_only=True)}
    assert (summary["Current members"], summary["Exercises"], summary["Person-hours"]) == (4, 2, 11)
    rows = list(book["Roster"].iter_rows(values_only=True))
    assert list(rows[0]) == [label for _, label in R.ROSTER_COLUMNS]
    a = dict(zip(rows[0], next(row for row in rows if row[1] == "KC1AAAA")))
    assert not a["Date of birth"]
    assert a["Street address"] == '\'=HYPERLINK("http://example.com")' and a["Town"] == "'+Town"
    assert "'=1+1" in [row[1] for row in book["Activities"].iter_rows(values_only=True)]
    assert not [cell for sheet in book for row in sheet.iter_rows() for cell in row if cell.data_type == "f"]
    training = [row[0] for row in book["Training"].iter_rows(values_only=True)]
    assert "Completed, 2025-07-01 to 2026-06-30" in training and "Scheduled, 2026-07-01 to 2027-06-30" in training

    entry, = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "report.cert_exported"))).all()
    assert json.loads(entry.details) == {
        "ending": "2026-06-30", "fields": [key for key, _ in R.ROSTER_COLUMNS], "rows": 4}


# ========== WHO, AND WHICH TEAMS ==========

SEES = ("team_admin", "roster_mgr")
REFUSED = ("unit_in", "unit_out", "member", "teammate", "support", "section_lead", "stranger", None)


@pytest.mark.parametrize("suffix", ["", ".xlsx"])
async def test_who_may_see_it(client, db, owner, suffix):
    team, _, users, _ = await build(db, owner)
    maine(team)
    other = await create_team(db, users["stranger"], name="Other county")
    maine(other)
    await db.commit()
    url = f"/{team.id}/cert-report{suffix}"
    for name in REFUSED:  # "stranger" is another team's administrator
        assert (await call(client, "GET", url, users.get(name))).status_code == 403, name
    assert await db.scalar(select(TeamHistory.id).where(TeamHistory.action == "report.cert_exported")) is None
    for name in SEES:
        assert (await call(client, "GET", url, users[name])).status_code == 200, name

    # The Hours page's link follows the same rule.
    for name, user in users.items():
        hours = await call(client, "GET", f"/{team.id}/hours", user)
        if hours.status_code == 200:
            assert hours.json()["actions"].get("cert_report", False) == (name in SEES), name

    # Archived: still read.
    team.archived_at = LONG_AGO
    await db.commit()
    for name in SEES:
        assert (await call(client, "GET", url, users[name])).status_code == 200, name

    team.archived_at, team.discoverable = None, False
    await db.commit()
    for name in ("section_lead", "stranger", None):
        expected = 403 if name == "section_lead" else 404
        assert (await call(client, "GET", url, users.get(name))).status_code == expected, name


async def test_no_support_session_even_on_their_own_team():
    access = A.TeamAccess(1, True, False, False, True, is_team_admin=True, is_support_admin=True)
    assert not A.may_see_cert_report(access)


@pytest.mark.parametrize("region, country, programs, has_it", [
    ("ME", "US", ["ares"], True),
    (" maine ", "US", ["races"], True),
    ("Maine", "US", ["cert", "club"], True),
    ("NH", "US", ["cert"], False),
    ("ME", "CA", ["cert"], False),
    (None, "US", ["cert"], False),
    ("ME", None, ["cert"], False),
    ("ME", "US", ["skywarn", "club"], False),
    ("ME", "US", [], False),
])
async def test_only_a_maine_team_has_it(client, db, w, region, country, programs, has_it):
    maine(w.team, region=region, country=country, programs=programs)
    await db.commit()
    for suffix in ("", ".xlsx"):
        response = await call(client, "GET", f"/{w.team.id}/cert-report{suffix}", w.lead)
        assert response.status_code == (200 if has_it else 404), suffix
    hours = await call(client, "GET", f"/{w.team.id}/hours", w.lead)
    assert ("cert_report" in hours.json()["actions"]) == has_it


async def test_a_section_team_never_has_it(client, db, owner):
    section = await create_team(db, owner, name="Maine Section", kind="section")
    maine(section)
    await db.commit()
    for suffix in ("", ".xlsx"):
        assert (await call(client, "GET", f"/{section.id}/cert-report{suffix}", owner)).status_code == 404


# ========== COST ==========

async def test_query_count_does_not_grow_with_members(client, db, engine, w):
    maine(w.team)
    await use_zone(db, w.team)

    async def add(days, count):
        for day in days:
            net = await w.net(f"03-{day} 19:00", f"03-{day} 21:00")
            board = await activity(w, "Class", f"03-{day} 18:00", f"03-{day} 21:00", ["training"],
                                   net=net if day % 2 else None)
            db.add(DrillPlan(net_id=net.id))
            db.add(TeamExercise(board_id=board.id, exercise_type="drill", version=1))
            db.add(planned(w, "Next class", f"2026-08-{day} 10:00", ["training"],
                           training_session={"courses": [{"course_key": "is-100"}], "trainer_ids": []}))
            for index in range(count):
                person = await w.person(f"K{day}ZZ{index}", account=index % 2 == 0)
                await w.check_in(net, person, f"03-{day} 19:00")
                await w.visit(board, person, f"03-{day} 18:00", f"03-{day} 20:00")
                db.add(trained(person, date(2026, 3, day), key="is-100"))
                db.add(TeamAppointment(membership_id=person.id, title="AEC", created_at=LONG_AGO))
        await db.commit()

    async def queries():
        seen = []

        def note(conn, cursor, statement, *args):
            seen.append(statement)
        event.listen(engine.sync_engine, "before_cursor_execute", note)
        try:
            response = await call(client, "GET", f"/{w.team.id}/cert-report?ending=2026-06-30", w.lead)
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", note)
        assert response.status_code == 200, response.text
        return len(seen), len(response.json()["roster"])

    await add([10], 1)
    few, one = await queries()
    await add(range(11, 21), 6)
    many, more = await queries()
    assert few == many and one < more
