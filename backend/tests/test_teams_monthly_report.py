"""Teams M4-3b: the monthly report, ARRL Form 2 (app/teams/monthly_report.py,
routers/teams_monthly_report.py).

November 2026 is worked by hand below. It has the end of daylight saving time
on its first night and a tag board that runs past midnight on its last.
Synthetic data only, times in America/New_York.
"""
import csv
import io
import json
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import event, select

from app.models import (
    AuditEvent, DrillPlan, TeamAppointment, TeamGrant, TeamHistory, TeamMonthlySubmission, TeamSectionLink, TeamUnit,
    User,
)
from app.teams import hours as H
from app.teams import monthly_report as R
from app.teams.service import create_team
from tests.test_teams_custom_fields import build, call
from tests.test_teams_hours import LONG_AGO, ZONE, World, local, use_zone, w  # noqa: F401 (w is a fixture)

pytestmark = pytest.mark.asyncio
MONTH = "2026-11"
AT = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)


def today():
    return datetime.now(ZoneInfo(ZONE)).date()


async def named(w, name, opened, closed, purposes=None, *, net=None):
    board = await w.board(opened, closed, net=net)
    board.name, board.purposes = name, purposes
    return board


async def net_named(w, name, start, end, **extra):
    net = await w.net(start, end, **extra)
    net.name = name
    return net


async def november(w):
    """The hand-worked month.

    The team at the end of November: A (active) and B (reserve) are members.
    C is a trainee. D was active and left on the 15th. G is an external guest
    and I is only interested. U's record was made on December 5 with no joined
    date, so nothing says whether U was a member on November 30. Item 4 = 2,
    with U listed. (The team's creator joined after November.)

    Nov  1  board "Night exercise" (Exercise), 00:00 to 04:00 across the end of
            daylight saving time: 5 hours. B = 300.               item 8
    Nov  3  net "Weekly net": A, B, C, G and a visitor K1VIS; B rechecks.
            5 stations.                                          items 5, 7
    Nov 10  net "Weekly net": A, B. 2 stations.                  items 5, 7
    Nov 12  board "Monthly meeting" (Business meeting and Training; training
            comes first). A 19:00 to 21:00 = 120, D 19:00 to 20:00 = 60 (still
            a member that day), B the same = 60, G the same (guest, in no
            total). 240 minutes.                                  item 9
    Nov 14  net "SET net" with a drill plan and no board. A 09:00 to 11:00 =
            120, B 09:30 to 11:00 = 90. 210 minutes.              item 9
    Nov 18  board "Work night", no purpose. A 18:00 to 18:50 = 50. item 15
    Nov 21  net "Parade" 10:00 to 11:00 with its board 09:00 to 12:00
            (Community service): one activity. A on the board 180 (45 minutes
            of travel is not in it), B on the net 60. 240.        item 11
    Nov 25  board "EOC" (Emergency). A 08:00 to 10:00 = 120. B never tagged
            out: no time, and listed.                             item 12
    Nov 30  board "Storm watch" (SKYWARN) 22:00 to December 1 01:00. A = 180,
            all of it in November.                                item 13
    Dec  1  a net: not in November.
    Also a demo net on November 20, which counts nowhere.

    Item 9 = 2 events, 450 minutes = 7.5 h. Item 7 = 5 + 2 = 7.
    Item 15 = 50 minutes = 0.8 h. Needs attention: B's missing departure and
    U's membership = 2.

    Then the coordinator's overrides: Work night is moved to item 10, item 6
    is typed as 2, and item 9's hours as 8 over the counted 7.5. So item 10 =
    1 event, 0.8 h; item 15 = 0; items 6 and 9 show the typed figures, and the
    counted 7.5 stays beside the 8.
    """
    a = await w.person("KC1AAAA")
    b = await w.person("KC1BBBB", stage="reserve")
    c = await w.person("KC1CCCC", stage="trainee")
    d = await w.person("KC1DDDD", stage="historical", historical_disposition="left", historical_on=date(2026, 11, 15))
    d.member.stage_changed_at = local("11-15 12:00")
    w.db.add(AuditEvent(action="team.membership_stage_changed", target_type="team", target_id=w.team.id,
                        created_at=local("11-15 12:00"),
                        details=json.dumps({"membership_id": d.id, "stage": ["active", "historical"]})))
    g = await w.person("KC1GGGG", stage="external")
    i = await w.person("KC1IIII", stage="interested")
    u = await w.person("KC1UUUU", created=local("12-05 12:00"))

    exercise = await named(w, "Night exercise", "11-01 00:00", "11-01 04:00", ["exercise"])
    await w.visit(exercise, b, "11-01 00:00", "11-01 04:00")

    weekly = await net_named(w, "Weekly net", "11-03 19:00", "11-03 20:00")
    for person, at in ((a, "19:00"), (b, "19:05"), (g, "19:10"), (c, "19:00")):
        await w.check_in(weekly, person, f"11-03 {at}")
    visitor = SimpleNamespace(user=None, callsign="K1VIS")
    await w.check_in(weekly, visitor, "11-03 19:15")
    await w.check_in(weekly, b, "11-03 19:30", is_recheck=True)
    second = await net_named(w, "Weekly net", "11-10 19:00", "11-10 20:00")
    await w.check_in(second, a, "11-10 19:00")
    await w.check_in(second, b, "11-10 19:00")

    meeting = await named(w, "Monthly meeting", "11-12 19:00", "11-12 21:00", ["business_meeting", "training"])
    await w.visit(meeting, a, "11-12 19:00", "11-12 21:00")
    for person in (d, b, g):
        await w.visit(meeting, person, "11-12 19:00", "11-12 20:00")

    drill = await net_named(w, "SET net", "11-14 09:00", "11-14 11:00")
    w.db.add(DrillPlan(net_id=drill.id))
    await w.check_in(drill, a, "11-14 09:00")
    await w.check_in(drill, b, "11-14 09:30")

    work = await named(w, "Work night", "11-18 18:00", "11-18 19:00")
    await w.visit(work, a, "11-18 18:00", "11-18 18:50")

    parade = await net_named(w, "Parade", "11-21 10:00", "11-21 11:00")
    staging = await named(w, "Parade staging", "11-21 09:00", "11-21 12:00", ["community_service"], net=parade)
    await w.visit(staging, a, "11-21 09:00", "11-21 12:00", travel_minutes=45)
    await w.check_in(parade, b, "11-21 10:00")

    eoc = await named(w, "EOC", "11-25 08:00", "11-25 12:00", ["emergency"])
    await w.visit(eoc, a, "11-25 08:00", "11-25 10:00")
    await w.visit(eoc, b, "11-25 08:00")

    storm = await named(w, "Storm watch", "11-30 22:00", "12-01 01:00", ["skywarn"])
    await w.visit(storm, a, "11-30 22:00", "12-01 01:00")

    late = await net_named(w, "Weekly net", "12-01 19:00", "12-01 20:00")
    await w.check_in(late, a, "12-01 19:00")
    demo = await net_named(w, "Demo", "11-20 19:00", "11-20 20:00", is_demo=True)
    await w.check_in(demo, a, "11-20 19:00")
    await w.db.commit()
    people = dict(a=a, b=b, c=c, d=d, g=g, i=i, u=u)
    nets = dict(weekly=weekly, second=second, drill=drill, parade=parade)
    boards = dict(exercise=exercise, meeting=meeting, work=work, eoc=eoc, storm=storm)
    return people, nets, boards


# Items 4 to 15 as worked above: (value, minutes).
EXPECTED = {
    "members": (2, None), "net_sessions": (2, None), "nts_sessions": (None, None), "net_participants": (7, None),
    "count_8": (1, None), "hours_8": (5.0, 300),
    "count_9": (2, None), "hours_9": (7.5, 450),
    "count_10": (0, None), "hours_10": (0.0, 0),
    "count_11": (1, None), "hours_11": (4.0, 240),
    "count_12": (1, None), "hours_12": (2.0, 120),
    "count_13": (1, None), "hours_13": (3.0, 180),
    "count_14": (0, None), "hours_14": (0.0, 0),
    "count_15": (1, None), "hours_15": (0.8, 50),
}


def figures(content):
    return {key: (entry["value"], entry["minutes"]) for key, entry in content["values"].items()}


async def test_the_hand_worked_month(w):
    people, nets, _ = await november(w)
    content = await R.build(w.db, w.team, ZONE, MONTH, AT, None, {})
    assert figures(content) == EXPECTED
    assert list(figures(content)) == list(R.VALUE_ITEMS)
    assert (content["over"], content["first_day"], content["last_day"]) == (True, "2026-11-01", "2026-11-30")
    assert [m["membership_id"] for m in content["members"]] == [people["a"].id, people["b"].id]
    assert [(m["membership_id"], m["reason"]) for m in content["unknown_members"]] == [
        (people["u"].id, "membership_unknown")]
    assert content["attention_count"] == 2
    assert [(a["name"], a["date"], a["row"]) for a in content["activities"]] == [
        ("Night exercise", "2026-11-01", "8"), ("Weekly net", "2026-11-03", "net"),
        ("Weekly net", "2026-11-10", "net"), ("Monthly meeting", "2026-11-12", "9"),
        ("SET net", "2026-11-14", "9"), ("Work night", "2026-11-18", "15"), ("Parade", "2026-11-21", "11"),
        ("EOC", "2026-11-25", "12"), ("Storm watch", "2026-11-30", "13")]
    by_date = {a["date"]: a for a in content["activities"]}
    assert by_date["2026-11-03"]["stations"] == ["K1VIS", "KC1AAAA", "KC1BBBB", "KC1CCCC", "KC1GGGG"]
    assert by_date["2026-11-14"]["why"].startswith("A net with a drill plan")
    assert by_date["2026-11-12"]["why"] == "Purpose: Training."
    assert [p["minutes"] for p in by_date["2026-11-12"]["guests"]] == [60]
    assert [(e["membership_id"], e["reason"]) for e in by_date["2026-11-25"]["missing"]] == [
        (people["b"].id, "still_tagged_in")]
    assert content["texts"]["activity_details"]["value"].splitlines() == [
        "Nov 1: Night exercise (Exercises)", "Nov 12: Monthly meeting (Training events)",
        "Nov 14: SET net (Training events)", "Nov 18: Work night (Unclassified events)",
        "Nov 21: Parade (Community service events)", "Nov 25: EOC (Emergency events)",
        "Nov 30: Storm watch (SKYWARN events)"]
    assert content["texts"]["comments"]["value"] == (
        "Night exercise; Monthly meeting; SET net; Work night; Parade; EOC; Storm watch")
    assert json.loads(json.dumps(content)) == content  # a submission stores it whole

    work = next(a["key"] for a in content["activities"] if a["name"] == "Work night")
    content = await R.build(w.db, w.team, ZONE, MONTH, AT, None, {
        "placements": {work: {"row": "10"}}, "values": {"nts_sessions": 2, "hours_9": 8}})
    assert figures(content) == EXPECTED | {
        "nts_sessions": (2, None), "hours_9": (8, 450),
        "count_10": (1, None), "hours_10": (0.8, 50), "count_15": (0, None), "hours_15": (0.0, 0)}
    assert content["values"]["hours_9"]["computed"] == 7.5


async def test_the_report_agrees_with_the_hours_page(w):
    await november(w)
    content = await R.build(w.db, w.team, ZONE, MONTH, AT, None, {})
    activities = await H.load_activities(w.db, w.team.id, ZONE, *H.parse_period(MONTH), AT)
    assert sum(a["minutes"] for a in content["activities"]) == H.report(activities, ZONE)["totals"]["minutes"]


@pytest.mark.parametrize("purposes, drill, has_net, expected", [
    ({"other", "emergency", "exercise"}, False, False, "12"),
    ({"training", "exercise"}, False, False, "8"),
    ({"skywarn", "training"}, False, False, "9"),
    ({"public_service", "skywarn"}, False, False, "13"),
    ({"community_service", "public_service"}, False, False, "10"),
    ({"business_meeting", "community_service"}, False, False, "11"),
    ({"equipment_maintenance", "business_meeting"}, False, False, "14"),
    ({"other", "equipment_maintenance"}, False, False, "10"),
    ({"other"}, False, False, "15"),
    ([], False, True, "net"),
    ([], True, True, "9"),
    # What the team said it was comes before what the drill plan suggests.
    (["exercise"], True, True, "8"),
    (["skywarn"], False, True, "13"),
    (["business_meeting"], False, True, "14"),
])
async def test_default_row(purposes, drill, has_net, expected):
    activity = SimpleNamespace(net_id=1 if has_net else None, people=[1], missing=[], unresolved=[], not_counted=[])
    assert R.default_row(activity, purposes, drill)[0] == expected


async def test_a_net_at_a_meeting_is_a_net_session_and_a_meeting(w):
    a, b = await w.person("KC1AAAA"), await w.person("KC1BBBB")
    net = await net_named(w, "Thursday net", "11-12 19:00", "11-12 20:00")
    meeting = await named(w, "Business night", "11-12 18:00", "11-12 20:00", ["business_meeting"], net=net)
    await w.visit(meeting, a, "11-12 18:00", "11-12 20:00")
    await w.check_in(net, b, "11-12 19:00")
    special = await net_named(w, "Storm net", "11-13 19:00", "11-13 20:00")
    storm = await named(w, "Storm watch", "11-13 18:00", "11-13 20:00", ["skywarn"], net=special)
    await w.visit(storm, a, "11-13 18:00", "11-13 20:00")
    await w.check_in(special, b, "11-13 19:00")
    await w.db.commit()
    content = await R.build(w.db, w.team, ZONE, MONTH, AT, None, {})
    values = {key: entry["value"] for key, entry in content["values"].items()}
    # The meeting: one event, 2 h + 1 h, and its net with B as one station. The storm net is special: item 13 alone.
    assert (values["count_14"], values["hours_14"], values["net_sessions"], values["net_participants"]) == (1, 3.0, 1, 1)
    assert values["count_13"] == 1
    first = content["activities"][0]
    assert first["net_session"] and first["why"] == "Purpose: Business meeting. Its net also counts in items 5 and 7."
    rows = [row[1:4] for row in R.csv_rows(content, False) if row[1] == "Record"]
    assert ["Record", "5", "Net session"] in rows and ["Record", "14", "Meetings"] in rows
    # Moved to another item, it is that item's alone. Left off, it is nowhere.
    for row, reason in (("11", None), ("off", "Test")):
        moved = await R.build(w.db, w.team, ZONE, MONTH, AT, None,
                              {"placements": {first["key"]: {"row": row, "reason": reason}}})
        assert moved["values"]["net_sessions"]["value"] == 0, row


async def test_an_activity_nobody_signed_in_on_is_left_off(w):
    await named(w, "Opened by mistake", "11-05 10:00", "11-05 10:01")
    await named(w, "Planned meeting", "11-06 10:00", "11-06 11:00", ["business_meeting"])
    await w.db.commit()
    content = await R.build(w.db, w.team, ZONE, MONTH, AT, None, {})
    assert [(a["row"], a["reason"]) for a in content["activities"]] == [("off", "No sign-ins were recorded.")] * 2
    assert content["values"]["count_15"]["value"] == content["values"]["count_14"]["value"] == 0
    # The meeting did take place: moving it back counts it.
    key = content["activities"][1]["key"]
    content = await R.build(w.db, w.team, ZONE, MONTH, AT, None, {"placements": {key: {"row": "14"}}})
    assert content["values"]["count_14"]["value"] == 1


async def test_the_current_month_counts_members_as_of_now(w):
    await w.person("KC1AAAA")
    await w.db.commit()
    # The real current month: the lead's record is made as the test runs
    now = datetime.now(timezone.utc)
    content = await R.build(w.db, w.team, ZONE, f"{now.astimezone(ZoneInfo(ZONE)):%Y-%m}", now, None, {})
    assert content["over"] is False
    assert len(content["members"]) == 2  # A, and the lead who has joined by now


# ========== THE HEADER ==========

async def test_header_is_drafted_from_the_team_and_remembered(client, db, w):
    base = f"/{w.team.id}/monthly-report"
    a = await w.person("KC1AAAA")
    section = await create_team(db, w.lead, name="Example Section", kind="section")
    db.add(TeamSectionLink(team_id=w.team.id, section_team_id=section.id, status="active", requested_at=LONG_AGO,
                           accepted_at=LONG_AGO))
    db.add(TeamAppointment(membership_id=a.id, title="EC", created_at=LONG_AGO))
    unit = TeamUnit(team_id=w.team.id, name="North", created_at=LONG_AGO)
    db.add(unit)
    await db.flush()
    other = await w.person("KC1DDDD")
    db.add(TeamAppointment(membership_id=other.id, title="EC", unit_id=unit.id, created_at=LONG_AGO))
    await db.commit()
    header = (await call(client, "GET", base + "?month=2026-10", w.lead)).json()["header"]
    assert {key: entry["value"] for key, entry in header.items()} == {
        "section": "Example Section", "jurisdiction": "", "ec_name": "Person 1, KC1AAAA"}

    # Typed once for October, there for November. Blank goes back to the team's.
    typed = {"header": {"section": " Maine ", "jurisdiction": "Sample County"}}
    assert (await call(client, "PATCH", base + "?month=2026-10", w.lead, typed)).status_code == 200
    header = (await call(client, "GET", base + "?month=2026-11", w.lead)).json()["header"]
    assert header["section"] == {"drafted": "Example Section", "typed": "Maine", "value": "Maine"}
    assert header["jurisdiction"]["value"] == "Sample County"
    again = await call(client, "PATCH", base + "?month=2026-11", w.lead, {"header": {"section": ""}})
    assert again.json()["header"]["section"]["value"] == "Example Section"

    # Two people titled EC: nobody is guessed. A unit's EC is not the team's.
    b = await w.person("KC1BBBB")
    db.add(TeamAppointment(membership_id=b.id, title="EC", created_at=LONG_AGO))
    await db.commit()
    assert (await call(client, "GET", base + "?month=2026-11", w.lead)).json()["header"]["ec_name"]["value"] == ""


# ========== CHANGING AND SUBMITTING ==========

async def test_typed_figures_and_moving_activities(client, db, w):
    _, nets, boards = await november(w)
    url = f"/{w.team.id}/monthly-report?month={MONTH}"
    work, weekly, second = f"board-{boards['work'].id}", f"net-{nets['weekly'].id}", f"net-{nets['second'].id}"
    refused = [
        {"placements": {work: {"row": "net"}}},                # not a net
        {"placements": {second: {"row": "off", "reason": " "}}},  # no reason
        {"placements": {"net-999999": {"row": "9"}}},          # not in the month
        {"placements": {work: {"row": "16"}}},
        {"values": {"count_8": 1.5}},
        {"values": {"hours_8": -1}},
        {"values": {"count_99": 1}},
        {"texts": {"comments": "x" * 8001}},
    ]
    for body in refused:
        assert (await call(client, "PATCH", url, w.lead, body)).status_code == 422, body
    assert (await db.scalars(select(TeamHistory).where(TeamHistory.action == "report.monthly_changed"))).all() == []

    body = (await call(client, "PATCH", url, w.lead, {
        "values": {"nts_sessions": 2, "hours_8": 5.5},
        "texts": {"comments": "Hoot Owl Patrol"},
        "placements": {work: {"row": "10"}, second: {"row": "off", "reason": "Test net"},
                       weekly: {"row": "11"}},
    })).json()
    values = body["values"]
    # A typed figure sits over the counted one.
    assert (values["hours_8"]["computed"], values["hours_8"]["typed"], values["hours_8"]["value"]) == (5.0, 5.5, 5.5)
    assert (values["nts_sessions"]["computed"], values["nts_sessions"]["value"]) == (None, 2)
    # Work night moved from 15 to 10 with its 50 minutes (0.8 h). Both weekly
    # nets are out of items 5 and 7: one into 11 (two members, C, no time: a
    # net's minutes follow it, A 60 + B 55 + C 60 = 175), one left off.
    assert [values[key]["value"] for key in ("net_sessions", "net_participants", "count_10", "count_15")] == [
        0, 0, 1, 0]
    assert (values["hours_10"]["value"], values["hours_10"]["minutes"]) == (0.8, 50)
    assert (values["count_11"]["value"], values["hours_11"]["minutes"]) == (2, 240 + 175)
    assert body["texts"]["comments"]["value"] == "Hoot Owl Patrol"
    assert body["texts"]["comments"]["drafted"].startswith("Night exercise; ")
    moved = {a["key"]: (a["row"], a["default_row"], a["moved"], a["reason"]) for a in body["activities"]}
    assert moved[second] == ("off", "net", True, "Test net") and moved[work] == ("10", "15", True, None)

    entry, = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "report.monthly_changed"))).all()
    assert json.loads(entry.details)["month"] == MONTH and "Item 6, Net sessions with an NTS liaison" in entry.details
    assert await db.scalar(select(AuditEvent.id).where(AuditEvent.action == "team.report_changed"))

    # null goes back to the counted figure; choosing the default row is no move.
    body = (await call(client, "PATCH", url, w.lead, {
        "values": {"hours_8": None}, "texts": {"comments": None},
        "placements": {work: None, second: {"row": "net"}, weekly: None}})).json()
    assert body["values"]["hours_8"]["value"] == 5.0 and not any(a["moved"] for a in body["activities"])
    assert body["values"]["net_participants"]["value"] == 7
    count = len((await db.scalars(select(TeamHistory).where(TeamHistory.action == "report.monthly_changed"))).all())
    assert (await call(client, "PATCH", url, w.lead, {"placements": {work: None}})).status_code == 200
    assert len((await db.scalars(select(TeamHistory).where(
        TeamHistory.action == "report.monthly_changed"))).all()) == count  # nothing changed, nothing logged


async def test_a_submitted_month_is_kept_as_it_was(client, db, w):
    people, nets, boards = await november(w)
    base, query = f"/{w.team.id}/monthly-report", f"?month={MONTH}"
    await call(client, "PATCH", base + query, w.lead, {"values": {"nts_sessions": 2}})
    page = (await call(client, "GET", base + query, w.lead)).json()
    assert page["actions"] == {"edit": True, "submit": True, "reopen": False, "export_csv": True}
    assert page["submitted"] is None and page["changed"] == []

    send = base + "/submit" + query
    stale = {"fingerprint": "0" * 64, "confirmed_attention": 2}
    assert (await call(client, "POST", send, w.lead, stale)).status_code == 409
    unconfirmed = {"fingerprint": page["fingerprint"]}
    response = await call(client, "POST", send, w.lead, unconfirmed)
    assert response.status_code == 409 and "2 entries" in response.json()["detail"]
    good = {"fingerprint": page["fingerprint"], "confirmed_attention": 2}
    body = (await call(client, "POST", send, w.lead, good)).json()
    assert body["submitted"]["by"] == w.lead.callsign
    assert body["actions"] == {"edit": False, "submit": False, "reopen": True, "export_csv": True}
    assert (await call(client, "POST", send, w.lead, good)).status_code == 409
    assert (await call(client, "PATCH", base + query, w.lead, {"values": {"members": 9}})).status_code == 409

    # The records change: a station is added to a net and an activity to the month.
    await w.check_in(nets["second"], SimpleNamespace(user=None, callsign="K1NEW"), "11-10 19:30")
    late = await named(w, "Cleanup day", "11-28 09:00", "11-28 10:00", ["public_service"])
    await w.visit(late, people["a"], "11-28 09:00", "11-28 10:00")
    await db.commit()
    after = (await call(client, "GET", base + query, w.lead)).json()
    kept = ("header", "values", "texts", "activities", "members", "unknown_members", "attention_count", "as_of")
    assert {name: after[name] for name in kept} == {name: body[name] for name in kept}
    assert after["values"]["net_participants"]["value"] == 7 and after["values"]["nts_sessions"]["value"] == 2
    assert {(c["key"], c["was"], c["now"]) for c in after["changed"]} == {
        ("net_participants", 7, 8), ("count_10", 0, 1), ("hours_10", 0.0, 1.0),
        ("activity_details", None, None), ("comments", None, None)}

    # Reopening shows the records as they are now and keeps what was sent.
    reopened = (await call(client, "POST", base + "/reopen" + query, w.lead)).json()
    assert reopened["submitted"] is None and reopened["values"]["net_participants"]["value"] == 8
    assert reopened["values"]["nts_sessions"]["value"] == 2
    assert (await call(client, "POST", base + "/reopen" + query, w.lead)).status_code == 409
    again = {"fingerprint": reopened["fingerprint"], "confirmed_attention": 2}
    assert (await call(client, "POST", send, w.lead, again)).status_code == 200
    first, second = (await db.scalars(select(TeamMonthlySubmission).order_by(TeamMonthlySubmission.id))).all()
    assert first.reopened_at is not None and second.reopened_at is None
    assert first.snapshot["values"]["net_participants"]["value"] == 7
    assert second.snapshot["values"]["net_participants"]["value"] == 8
    assert first.mapping_version == second.mapping_version == R.MAPPING_VERSION

    actions = [entry.action for entry in (await db.scalars(select(TeamHistory).where(
        TeamHistory.action.like("report.%")).order_by(TeamHistory.id))).all()]
    assert actions == ["report.monthly_changed", "report.monthly_submitted", "report.monthly_reopened",
                       "report.monthly_submitted"]
    logged = (await db.scalars(select(AuditEvent.action).where(AuditEvent.action.like("team.report_%"))
                               .order_by(AuditEvent.id))).all()
    assert logged == ["team.report_changed", "team.report_submitted", "team.report_reopened",
                      "team.report_submitted"]


async def test_months(client, db, w):
    base = f"/{w.team.id}/monthly-report"
    await db.commit()
    first = today().replace(day=1)
    last_month = (first - timedelta(days=1)).strftime("%Y-%m")
    assert (await call(client, "GET", base, w.lead)).json()["month"] == last_month
    current = (await call(client, "GET", f"{base}?month={first:%Y-%m}", w.lead)).json()
    assert current["over"] is False and current["actions"]["submit"] is False and current["actions"]["edit"]
    sent = {"fingerprint": current["fingerprint"], "confirmed_attention": current["attention_count"]}
    response = await call(client, "POST", f"{base}/submit?month={first:%Y-%m}", w.lead, sent)
    assert response.status_code == 409 and response.json()["detail"] == "This month isn't over yet."
    upcoming = (first + timedelta(days=32)).strftime("%Y-%m")
    for month in (upcoming, "2026", "2026-13", "1999-01", "next"):
        for suffix in ("", ".csv"):
            assert (await call(client, "GET", f"{base}{suffix}?month={month}", w.lead)).status_code == 422, month


# ========== THE CSV ==========

async def test_csv_has_each_item_then_its_records(client, db, w):
    people, _, _ = await november(w)
    evil = await named(w, "=cmd()", "11-27 09:00", "11-27 10:00", ["public_service"])
    await w.visit(evil, people["a"], "11-27 09:00", "11-27 10:00")
    await db.commit()
    url = f"/{w.team.id}/monthly-report.csv?month={MONTH}"
    response = await call(client, "GET", url, w.lead)
    assert response.headers["content-type"].startswith("text/csv")
    assert "county-form2-2026-11-" in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    items = [(row["Item"], row["Value"]) for row in rows if row["Row"] == "Item"]
    # The form's order: 1, 2, 3, EC, 4 to 7, activity details, 8 to 15, comments.
    assert [item for item, _ in items] == ["1", "2", "3", "", "4", "5", "6", "7", "", "8", "8", "9", "9", "10", "10",
                                           "11", "11", "12", "12", "13", "13", "14", "14", "15", "15", ""]
    assert items[4] == ("4", "2") and items[6] == ("6", "")
    records = [row for row in rows if row["Row"] == "Record"]
    assert sum(int(r["Minutes"]) for r in records if r["Item"] == "9" and r["Minutes"]) == 450
    assert len([r for r in records if r["Item"] == "7"]) == 7
    assert [r["Callsign"] for r in records if r["Item"] == "4"] == ["KC1AAAA", "KC1BBBB", "KC1UUUU"]
    assert "'=cmd()" in [r["Activity"] for r in records] and "=cmd()" not in [r["Activity"] for r in records]
    # A cell that would start a formula is prefixed, here the drafted comments.
    await call(client, "PATCH", url.replace(".csv", ""), w.lead, {"texts": {"comments": "@sum"}})
    text = (await call(client, "GET", url, w.lead)).content.decode("utf-8-sig")
    assert "'@sum" in text
    entries = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "report.monthly_exported"))).all()
    assert [json.loads(e.details)["month"] for e in entries] == [MONTH, MONTH]


# ========== WHO MAY ==========

ROUTES = (("GET", ""), ("GET", ".csv"), ("PATCH", ""), ("POST", "/submit"), ("POST", "/reopen"))
SEES = ("team_admin", "roster_mgr", "unit_in", "unit_out")
CHANGES = ("team_admin", "roster_mgr")
NEVER = ("member", "teammate", "support", "section_lead", "stranger", None)


async def test_who_may_see_and_change_it(client, db, owner):
    team, _, users, _ = await build(db, owner)
    base, query = f"/{team.id}/monthly-report", f"?month={MONTH}"

    async def send(method, suffix, name, body=None):
        return await call(client, method, base + suffix + query, users.get(name) if name else None, body)

    bodies = {"PATCH": {"values": {"nts_sessions": 1}}, "/submit": None}
    page = (await send("GET", "", "team_admin")).json()
    ready = {"fingerprint": page["fingerprint"], "confirmed_attention": page["attention_count"]}
    for name in NEVER:
        for method, suffix in ROUTES:
            body = bodies.get(method) if suffix == "" else ready if suffix == "/submit" else None
            assert (await send(method, suffix, name, body)).status_code == 403, (name, method, suffix)
    # A roster manager over units reads the whole report and changes nothing.
    for name in ("unit_in", "unit_out"):
        response = await send("GET", "", name)
        assert response.status_code == 200 and response.json()["actions"] == {
            "edit": False, "submit": False, "reopen": False, "export_csv": True}
        assert (await send("GET", ".csv", name)).status_code == 200
        for method, suffix in ROUTES[2:]:
            body = bodies.get(method) if suffix == "" else ready if suffix == "/submit" else None
            assert (await send(method, suffix, name, body)).status_code == 403, (name, method, suffix)
    assert await db.scalar(select(TeamMonthlySubmission.id)) is None

    # The control: the same requests from those who may.
    for name in CHANGES:
        assert (await send("GET", "", name)).status_code == 200
        assert (await send("PATCH", "", name, bodies["PATCH"])).status_code == 200, name
        page = (await send("GET", "", name)).json()
        ready = {"fingerprint": page["fingerprint"], "confirmed_attention": page["attention_count"]}
        assert (await send("POST", "/submit", name, ready)).status_code == 200, name
        assert (await send("POST", "/reopen", name)).status_code == 200, name

    # The Hours page's link follows the same rule as the report.
    for name, user in users.items():
        hours = await call(client, "GET", f"/{team.id}/hours", user)
        if hours.status_code == 200:
            assert hours.json()["actions"]["monthly_report"] == (name in SEES), name

    # Archived: still readable, no longer changed.
    team.archived_at = LONG_AGO
    await db.commit()
    for name in CHANGES:
        response = await send("GET", "", name)
        assert response.status_code == 200 and not response.json()["actions"]["edit"], name
        assert (await send("PATCH", "", name, bodies["PATCH"])).status_code == 403
        assert (await send("POST", "/submit", name, ready)).status_code == 403
        assert (await send("POST", "/reopen", name)).status_code == 403


async def test_a_revoked_grant_stops_at_once(client, db, owner):
    team, _, users, _ = await build(db, owner)
    url = f"/{team.id}/monthly-report?month={MONTH}"
    assert (await call(client, "GET", url, users["roster_mgr"])).status_code == 200
    grant = await db.scalar(select(TeamGrant).where(TeamGrant.kind == "roster_manager", TeamGrant.unit_id.is_(None)))
    grant.revoked_at = LONG_AGO
    await db.commit()
    assert (await call(client, "GET", url, users["roster_mgr"])).status_code == 403


async def test_hidden_team_is_not_found(client, db, w):
    away = User(email="away@example.com", callsign="KC1AWAY", is_active=True)
    db.add(away)
    await db.commit()
    for suffix in ("", ".csv"):
        assert (await call(client, "GET", f"/{w.team.id}/monthly-report{suffix}", away)).status_code == 404


# ========== COST ==========

async def test_query_count_does_not_grow(client, db, engine, w):
    async def add(days, count):
        for day in days:
            net = await w.net(f"11-{day} 19:00", f"11-{day} 21:00")
            board = await w.board(f"11-{day} 18:00", f"11-{day} 21:00", net=net if day % 2 else None)
            board.purposes = ["training"] if day % 3 else None
            db.add(DrillPlan(net_id=net.id))
            for index in range(count):
                person = await w.person(f"K{day}ZZ{index}", account=index % 2 == 0)
                await w.check_in(net, person, f"11-{day} 19:00")
                await w.visit(board, person, f"11-{day} 18:00", f"11-{day} 20:00")
        await db.commit()

    async def queries():
        seen = []

        def note(conn, cursor, statement, *args):
            seen.append(statement)
        event.listen(engine.sync_engine, "before_cursor_execute", note)
        try:
            response = await call(client, "GET", f"/{w.team.id}/monthly-report?month={MONTH}", w.lead)
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", note)
        assert response.status_code == 200, response.text
        return len(seen), len(response.json()["activities"])

    await add([10], 1)
    few, one = await queries()
    await add(range(11, 21), 6)
    many, more = await queries()
    assert few == many and one < more
