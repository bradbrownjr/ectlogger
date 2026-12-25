"""A team's exercise year (app/teams/exercises.py). Synthetic data only.

Boards and nets are dated in 2026 and every read names its year, so the results
don't depend on the day the tests run. What is still planned is dated from now.
"""
import csv
import io
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import event, func, select

from app.models import (
    DrillPlan, Form, NetStatus, Team, TeamActivityFile, TeamExercise, TeamHistory, TeamMembership, TeamOpenAction,
    TeamPlannedActivity, TeamPolicySetting, TeamSectionCounty, TeamSectionLink, TeamTagBoard, TrafficTestCategory,
)
from app.teams import exercises as X
from tests.test_teams_custom_fields import build, call
from tests.test_teams_hours import World, local, use_zone

pytestmark = pytest.mark.asyncio
WORDS = "What went well, private"
FIX = "Fix the private antenna"
PLACE = "Private staging area"


@pytest.fixture
async def x(db, owner):
    team, member, users, _ = await build(db, owner)
    await use_zone(db, team)
    section = await db.scalar(select(Team).where(Team.name == "Section"))
    return SimpleNamespace(w=World(db, team, owner), db=db, team=team, member=member, users=users, section=section, owner=owner)


async def drill(x, name="Drill", opened="03-10 18:00", closed="03-10 20:00", *, net=None, kind="drill", **extra):
    board = TeamTagBoard(team_id=extra.pop("team", x.team).id, name=name, opened_at=local(opened), kind=kind,
                         closed_at=local(closed) if closed else None, net_id=net.id if net else None, **extra)
    x.db.add(board)
    await x.db.flush()
    return board


async def drill_net(x, start="03-10 18:00", end="03-10 20:00", **extra):
    net = await x.w.net(start, end, **extra)
    x.db.add(DrillPlan(net_id=net.id))
    await x.db.flush()
    return net


async def adds(x, **fields):
    row = TeamExercise(version=1, **fields)
    x.db.add(row)
    await x.db.flush()
    return row


async def page(client, x, user="teammate", year=2026, team=None):
    await x.db.commit()
    response = await call(client, "GET", f"/{(team or x.team).id}/exercises", x.users[user],
                          params={"year": year} if year else {})
    assert response.status_code == 200, response.text
    return response.json()


def names(data):
    return [line["name"] for line in data["exercises"]]


async def put(client, x, kind, target_id, user, status=200, team=None, **body):
    await x.db.commit()
    response = await call(client, "PUT", f"/{(team or x.team).id}/exercises/{kind}/{target_id}", x.users[user],
                          {"version": 0, **body})
    assert response.status_code == status, response.text
    return response.json()


# ========== WHAT IS ON THE LIST ==========

async def test_activities_that_are_exercises(client, x):
    await drill(x, "By kind")
    await drill(x, "By purpose", kind="meeting", purposes=["training", "exercise"])
    field_day = await drill(x, "Marked", kind="activation", purposes=["training"])
    await adds(x, board_id=field_day.id, counts_as_exercise=True)
    plain = await drill(x, "Meeting", kind="meeting", purposes=["training"])
    await adds(x, board_id=plain.id, exercise_type="seminar")
    await drill(x, "Before there were kinds", kind=None)
    data = await page(client, x)
    assert sorted(names(data)) == ["By kind", "By purpose", "Marked"]
    assert data["finished"] == 3


async def test_nets_that_are_exercises(client, x):
    now = datetime.now(timezone.utc)
    listed = await drill_net(x)
    await x.w.net("03-11 18:00", "03-11 20:00")                              # no drill plan
    await drill_net(x, team=False)                                          # not the team's
    await drill_net(x, is_demo=True)
    await drill_net(x, status=NetStatus.CANCELLED)
    await drill_net(x, None, None, status=NetStatus.ARCHIVED, scheduled_start_time=local("03-12 18:00"))  # nobody came
    await drill_net(x, None, None, status=NetStatus.DRAFT)                  # no date
    await drill_net(x, None, None, status=NetStatus.SCHEDULED, scheduled_start_time=now - timedelta(days=2))
    data = await page(client, x)
    assert [(line["kind"], line["id"], line["status"]) for line in data["exercises"]] == [("net", listed.id, "finished")]
    ahead = await drill_net(x, None, None, status=NetStatus.SCHEDULED, scheduled_start_time=now + timedelta(hours=1))
    data = await page(client, x, year=X.local_day(now + timedelta(hours=1), "America/New_York").year)
    assert [line["status"] for line in data["exercises"] if line["id"] == ahead.id] == ["planned"]


async def plan(x, name, days, **extra):
    starts = datetime.now(timezone.utc) + timedelta(days=days)
    row = TeamPlannedActivity(**{**dict(
        team_id=x.team.id, name=name, kind="drill", starts_at=starts, ends_at=starts + timedelta(hours=2),
        regular_on=starts.date(), created_by_id=x.users["teammate"].id, created_at=datetime.now(timezone.utc)), **extra})
    x.db.add(row)
    await x.db.flush()
    return row


async def test_planned_dates_come_first_until_they_pass(client, x):
    later, sooner = await plan(x, "Later", 1 / 24), await plan(x, "Sooner", 1 / 48)
    await plan(x, "Passed", -1)
    await plan(x, "Off", 1 / 24, cancelled_at=datetime.now(timezone.utc))
    await plan(x, "Meeting", 1 / 24, kind="meeting", purposes=["training"])
    year = later.starts_at.year
    if X.local_day(sooner.starts_at, "America/New_York").year != X.local_day(later.starts_at, "America/New_York").year:
        pytest.skip("Within an hour of New Year")
    year = X.local_day(later.starts_at, "America/New_York").year
    data = await page(client, x, year=year)
    assert names(data) == ["Sooner", "Later"]
    line = data["exercises"][0]
    assert (line["status"], line["people"], line["report_written"]) == ("planned", None, None)
    assert line["url"] == f"/teams/{x.team.id}/activities/planned/{sooner.id}"
    assert data["finished"] == 0


async def test_the_year_is_by_the_teams_clock(client, x):
    await drill(x, "New Year's Eve", "2025-12-31 23:30", "2026-01-01 00:30")
    await drill(x, "New Year's Day", "2026-01-01 00:10", "2026-01-01 01:00")
    await drill(x, "Last night", "2026-12-31 23:59", "2027-01-01 01:00")
    assert names(await page(client, x, year=2025)) == ["New Year's Eve"]
    assert names(await page(client, x, year=2026)) == ["Last night", "New Year's Day"]
    assert names(await page(client, x, year=2027)) == []
    for bad in (1999, 2101):
        assert (await call(client, "GET", f"/{x.team.id}/exercises?year={bad}", x.owner)).status_code == 422


# ========== WHO TOOK PART ==========

async def test_a_net_and_its_activity_are_one_exercise_and_a_person_counts_once(client, x):
    net = await drill_net(x)
    board = await drill(x, "Both", net=net)
    second = await drill(x, "Second activity", "03-10 18:30", net=net)
    both, radio_only = await x.w.person("N1BOTH"), await x.w.person("N1RADIO")
    await x.w.visit(board, both, "03-10 18:00", "03-10 19:00")
    await x.w.visit(board, both, "03-10 19:10", "03-10 20:00")
    for person in (both, radio_only):
        await x.w.check_in(net, person, "03-10 18:05")
    data = await page(client, x, "team_admin")
    assert {line["name"]: line["took_part"] for line in data["exercises"]} == {"Both": 2, "Second activity": 0}
    assert {person["callsign"] for person in data["exercises"][1]["people"]} == {"N1BOTH", "N1RADIO"}
    counts = {person["callsign"]: person["count"] for person in data["members"]}
    assert (counts["N1BOTH"], counts["N1RADIO"], data["finished"]) == (1, 1, 2)
    assert second.id


async def test_a_net_and_activity_on_each_side_of_new_year_are_listed_once(client, x):
    net = await drill_net(x, "2025-12-31 23:50", "2026-01-01 02:00")
    await drill(x, "Midnight", "2026-01-01 00:05", "2026-01-01 02:00", net=net)
    assert names(await page(client, x, year=2025)) == []
    assert names(await page(client, x, year=2026)) == ["Midnight"]


async def test_only_confirmed_arrivals_and_members_own_check_ins_count(client, x):
    board, net = await drill(x, "Board"), await drill_net(x, "04-10 18:00", "04-10 20:00")
    here, waiting, struck, travelling, guest, typed, stranger = [
        await x.w.person(call_sign, stage="external" if call_sign == "N1GUEST" else "active") for call_sign in (
            "N1HERE", "N1WAIT", "N1VOID", "N1ROAD", "N1GUEST", "N1TYPED", "N1STR")]
    at = ("03-10 18:00", "03-10 19:00")
    await x.w.visit(board, here, *at)
    await x.w.visit(board, waiting, *at, pending=True)
    await x.w.visit(board, struck, *at, voided_at=local("03-10 19:00"))
    await x.w.visit(board, travelling, None, en_route_at=local("03-10 18:00"))
    await x.w.visit(board, guest, *at)
    await x.w.check_in(net, here, "04-10 18:00", by="self")
    # Somebody else's account entered this one, and isn't net control: the same rule as for hours.
    await x.w.check_in(net, typed, "04-10 18:00", by=stranger.user.id)
    data = await page(client, x, "team_admin")
    assert {line["name"]: line["took_part"] for line in data["exercises"]} == {"Net": 1, "Board": 2}
    counts = {person["callsign"]: person["count"] for person in data["members"]}
    assert counts["N1HERE"] == 2 and "N1GUEST" not in counts
    assert not any(counts[sign] for sign in ("N1WAIT", "N1VOID", "N1ROAD", "N1TYPED"))


async def test_a_record_made_later_still_counts_its_member_but_not_a_guest_or_prospect(client, x):
    """A team new to ECTLogger adds this year's exercises after its roster."""
    board, net = await drill(x, "Board"), await drill_net(x, "04-10 18:00", "04-10 20:00")
    later = local("06-01 12:00")
    people = {sign: await x.w.person(sign, created=later, **more) for sign, more in {
        "N1NEW": {}, "N1JOIN": {"joined": later.date()}, "N1GUEST": {"stage": "external"}, "N1PROS": {"stage": "interested"}}.items()}
    for person in people.values():
        await x.w.visit(board, person, "03-10 18:00", "03-10 19:00")
        await x.w.check_in(net, person, "04-10 18:00", by="self")
    data = await page(client, x, "team_admin")
    assert {line["name"]: line["took_part"] for line in data["exercises"]} == {"Net": 2, "Board": 4}
    counts = {person["callsign"]: person["count"] for person in data["members"]}
    assert (counts["N1NEW"], counts["N1JOIN"]) == (2, 2)
    assert not {"N1GUEST", "N1PROS"} & set(counts)


async def test_who_reads_the_names(client, x):
    board = await drill(x, "Finished")
    await drill(x, "Under way", closed=None, opened="03-11 18:00")
    person = await x.w.person("N1HERE")
    await x.w.visit(board, person, "03-10 18:00", "03-10 19:00")
    x.users["here"] = person.user

    async def named(user):
        lines = {line["name"]: line["people"] for line in (await page(client, x, user))["exercises"]}
        return lines["Finished"] is not None, lines["Under way"] is not None

    # The activity's own page has the same answers: may_see_tag_people.
    assert await named("teammate") == (False, True)
    assert await named("here") == (True, True)
    assert await named("roster_mgr") == (True, True)
    assert (await page(client, x))["exercises"][1]["took_part"] == 1
    for user in ("stranger", "support", "section_lead"):
        assert (await call(client, "GET", f"/{x.team.id}/exercises", x.users[user])).status_code in (403, 404)
    assert (await call(client, "GET", f"/{x.team.id}/exercises", None)).status_code in (401, 403)


# ========== THE REPORT AND WHAT IS STILL TO FIX ==========

async def test_report_and_open_actions(client, x):
    now = datetime.now(timezone.utc)
    written = await drill(x, "Written", went_well=WORDS)
    uploaded = await drill(x, "Uploaded")
    x.db.add(TeamActivityFile(board_id=uploaded.id, section="after_action", stored_name="a", file_name="a.pdf",
                              content_type="application/pdf", size=1, sha256="0" * 64, added_at=now))
    notes = await drill(x, "Notes only", notes="Notes")
    x.db.add(TeamActivityFile(board_id=notes.id, section="notes", stored_name="b", file_name="b.pdf",
                              content_type="application/pdf", size=1, sha256="0" * 64, added_at=now))
    await drill(x, "Under way", closed=None)
    await drill_net(x)
    x.db.add_all([TeamOpenAction(team_id=x.team.id, board_id=written.id, what=FIX, created_at=now),
                  TeamOpenAction(team_id=x.team.id, board_id=written.id, what="Done", created_at=now, closed_at=now)])
    lines = {line["name"]: line for line in (await page(client, x))["exercises"]}
    assert {name: line["report_written"] for name, line in lines.items()} == {
        "Written": True, "Uploaded": True, "Notes only": False, "Under way": None, "Net": None}
    assert {name: line["to_fix"] for name, line in lines.items() if line["to_fix"]} == {"Written": 1}


# ========== THE DETAILS ==========

async def test_saving_details(client, x):
    board = await drill(x)
    saved = await put(client, x, "board", board.id, "team_admin", exercise_type="functional",
                      modes=["deployed", "from_home", "deployed"], message_goal=20, messages_passed=0)
    assert saved == dict(exercise_type="functional", modes=["deployed", "from_home"], message_goal=20, messages_passed=0,
                         counts_as_exercise=False, version=1, may_mark=False, filed_messages=None)
    line = (await page(client, x))["exercises"][0]
    assert (line["message_goal"], line["messages_passed"], line["may_edit"]) == (20, 0, False)
    assert (await page(client, x, "roster_mgr"))["exercises"][0]["may_edit"] is True
    assert await x.db.scalar(select(func.count()).select_from(TeamHistory).where(
        TeamHistory.action == "team.exercise_saved", TeamHistory.team_id == x.team.id)) == 1
    # Somebody else's copy is old now, and saving it changes nothing.
    await put(client, x, "board", board.id, "roster_mgr", 409, exercise_type="drill")
    # Blank again, and blank is not zero.
    cleared = await put(client, x, "board", board.id, "roster_mgr", version=1)
    assert cleared["messages_passed"] is None and cleared["exercise_type"] is None and cleared["modes"] == []


@pytest.mark.parametrize("body", [
    dict(exercise_type="parade"), dict(modes=["by_mail"]), dict(message_goal=-1), dict(messages_passed=1.5),
    dict(messages_passed="4"), dict(message_goal=True), dict(counts_as_exercise=True), dict(message_goal=10**7)])
async def test_values_that_are_refused(client, x, body):
    board = await drill(x)
    await put(client, x, "board", board.id, "team_admin", 422, **body)
    await put(client, x, "board", board.id, "team_admin", exercise_type="drill")


async def test_who_may_change_the_details(client, x):
    board = await drill(x, keeper_id=x.users["teammate"].id)
    net = await drill_net(x)
    ahead = await plan(x, "Ahead", 3)
    allowed = {
        ("board", board.id): {"team_admin", "roster_mgr", "teammate"},   # the teammate runs it
        ("planned", ahead.id): {"team_admin", "roster_mgr", "teammate"},  # and planned this
        ("net", net.id): {"team_admin"},
    }
    versions = dict.fromkeys(allowed, 0)
    for (kind, target_id), able in allowed.items():
        for user in ("team_admin", "roster_mgr", "teammate", "unit_in", "member", "stranger", "support", "section_lead"):
            await x.db.commit()
            path = f"/{x.team.id}/exercises/{kind}/{target_id}"
            read = await call(client, "GET", path, x.users[user])
            wrote = await call(client, "PUT", path, x.users[user], {"version": versions[kind, target_id]})
            if user in able:
                assert (read.status_code, wrote.status_code) == (200, 200), (kind, user)
                versions[kind, target_id] += 1
            else:
                assert {read.status_code, wrote.status_code} <= {403, 404}, (kind, user)
        assert versions[kind, target_id] == len(able)
    (await x.db.get(Team, x.team.id)).archived_at = datetime.now(timezone.utc)
    await x.db.commit()
    archived = await call(client, "PUT", f"/{x.team.id}/exercises/net/{net.id}", x.owner, {"version": 1})
    assert archived.status_code in (403, 404, 409)


async def test_details_are_only_for_this_teams_records(client, x):
    theirs = await drill(x, team=x.section)
    plain = await x.w.net("03-10 18:00", "03-10 20:00")
    demo = await drill_net(x, is_demo=True)
    off = await plan(x, "Off", 3, cancelled_at=datetime.now(timezone.utc))
    for kind, target_id in (("board", theirs.id), ("net", plain.id), ("net", demo.id), ("planned", off.id), ("board", 9999)):
        await put(client, x, kind, target_id, "team_admin", 404)
    await put(client, x, "visit", 1, "team_admin", 422)
    assert await x.db.scalar(select(func.count(TeamExercise.id))) == 0


async def test_marking_field_day(client, x):
    board = await drill(x, "Field Day", kind="activation", purposes=["public_service"])
    assert names(await page(client, x)) == []
    editor = (await call(client, "GET", f"/{x.team.id}/exercises/board/{board.id}", x.owner)).json()
    assert editor["may_mark"] is True and editor["counts_as_exercise"] is False
    await put(client, x, "board", board.id, "team_admin", counts_as_exercise=True)
    assert names(await page(client, x)) == ["Field Day"]
    await put(client, x, "board", board.id, "team_admin", version=1)
    assert names(await page(client, x)) == []


async def test_a_nets_details_show_on_its_activity_until_that_has_its_own(client, x):
    net = await drill_net(x)
    await put(client, x, "net", net.id, "team_admin", exercise_type="drill", message_goal=9)
    x.db.add_all([Form(net_id=net.id, test_category=category, form_type="radiogram", definition_id=1, definition_version="1")
                  for category in (TrafficTestCategory.DRILL, TrafficTestCategory.DRILL, None)])
    board = await drill(x, "Linked", net=net)
    line, = (await page(client, x))["exercises"]
    assert (line["name"], line["exercise_type"], line["message_goal"]) == ("Linked", "drill", 9)
    editor = (await call(client, "GET", f"/{x.team.id}/exercises/board/{board.id}", x.owner)).json()
    # A suggestion only: nothing is filled in.
    assert (editor["message_goal"], editor["version"], editor["filed_messages"], editor["messages_passed"]) == (9, 0, 2, None)
    await put(client, x, "board", board.id, "team_admin", exercise_type="functional")
    line, = (await page(client, x))["exercises"]
    assert (line["exercise_type"], line["message_goal"]) == ("functional", None)


# ========== FROM A PLANNED DATE TO ITS ACTIVITY, AND THE NEXT DATE ==========

async def test_details_follow_the_date_and_the_next_one_starts_without_the_result(client, x):
    from tests.test_teams_planned import begin, path_of, plan as plan_activity, request
    item = await plan_activity(client, x.team, x.owner, kind="activation", name="Weekly", purposes=["training"], repeat="weekly")
    await put(client, x, "planned", item["id"], "team_admin", exercise_type="drill", modes=["from_home"], message_goal=10,
              messages_passed=8, counts_as_exercise=True)
    board = await begin(client, x.team, x.owner, item)
    rows = (await x.db.scalars(select(TeamExercise).order_by(TeamExercise.id).execution_options(populate_existing=True))).all()
    assert [(row.planned_id, row.board_id, row.messages_passed) for row in rows] == [
        (None, board["id"], 8), (rows[1].planned_id, None, None)]
    following = await x.db.get(TeamPlannedActivity, rows[1].planned_id)
    assert following.series_id is not None and following.board_id is None
    assert (rows[1].exercise_type, rows[1].modes, rows[1].message_goal, rows[1].counts_as_exercise) == (
        "drill", ["from_home"], 10, True)
    # Cancelling keeps the row for the date after; removing a date removes its row.
    following_id = following.id
    await request(client, "POST", path_of(x.team, {"id": following_id}) + "/cancel", x.owner, {"version": following.version})
    assert await x.db.scalar(select(func.count(TeamExercise.id))) == 3
    from app.teams.planned_answers import drop_plan
    await drop_plan(x.db, await x.db.get(TeamPlannedActivity, following_id, populate_existing=True))
    await x.db.commit()
    assert await x.db.scalar(select(func.count(TeamExercise.id))) == 2


async def test_an_activity_with_no_details_gets_no_row(client, x):
    from tests.test_teams_planned import begin, plan as plan_activity
    item = await plan_activity(client, x.team, x.owner, repeat="weekly")
    await begin(client, x.team, x.owner, item)
    assert await x.db.scalar(select(func.count(TeamExercise.id))) == 0


# ========== GOALS ==========

async def goal(client, x, key, value, user="team_admin"):
    await x.db.commit()
    row = await x.db.scalar(select(TeamPolicySetting.version).where(
        TeamPolicySetting.team_id == x.team.id, TeamPolicySetting.key == key))
    return (await call(client, "PUT", f"/{x.team.id}/settings/{key}", x.users[user], {"value": value, "version": row})).status_code


async def test_goals_are_blank_until_an_administrator_sets_them(client, x):
    data = await page(client, x)
    assert (data["goal"], data["own"]["goal"], data["own"]["count"]) == (None, None, 0)
    for bad in (0, -1, 366, "4", 2.5, True):
        assert await goal(client, x, "exercises.team_goal", bad) == 422
    assert await goal(client, x, "exercises.team_goal", 4, "roster_mgr") == 403
    assert await goal(client, x, "exercises.team_goal", 4) == 200
    assert await goal(client, x, "exercises.member_goal", 2) == 200
    board = await drill(x)
    teammate = await x.db.scalar(select(TeamMembership.id).where(
        TeamMembership.team_id == x.team.id, TeamMembership.user_id == x.users["teammate"].id))
    await x.w.visit(board, SimpleNamespace(id=teammate), "03-10 18:00", "03-10 19:00")
    (await x.db.get(TeamMembership, teammate)).created_at = datetime(2025, 1, 1, tzinfo=timezone.utc)
    (await x.db.get(TeamMembership, teammate)).stage_changed_at = datetime(2025, 1, 1, tzinfo=timezone.utc)
    data = await page(client, x)
    assert (data["goal"], data["finished"]) == (4, 1)
    assert data["own"] == {"year": 2026, "count": 1, "goal": 2}
    # Everyone's counts are for whoever reads everyone's hours.
    assert data["members"] is None and data["member_goal"] is None
    assert (await page(client, x, "unit_in"))["member_goal"] == 2
    assert await goal(client, x, "exercises.team_goal", None) == 200


async def test_the_count_on_a_record_is_its_own_members_only(client, x):
    await x.db.commit()
    path = f"/{x.team.id}/members/{x.member.id}"
    own = (await call(client, "GET", path, x.users["member"])).json()
    assert own["exercise_progress"]["count"] == 0 and own["exercise_progress"]["goal"] is None
    for user in ("team_admin", "roster_mgr", "teammate", "support"):
        assert "exercise_progress" not in (await call(client, "GET", path, x.users[user])).json()


# ========== THE SECTION ==========

LINE = {"name", "date", "status", "exercise_type", "modes", "took_part", "message_goal", "messages_passed",
        "report_written", "to_fix"}


async def busy_county(x):
    """One finished exercise with everything a section must not read, and one under way."""
    board = await drill(x, "County drill", went_well=WORDS, place_text=PLACE)
    await adds(x, board_id=board.id, exercise_type="functional", modes=["deployed"], message_goal=20, messages_passed=18)
    x.db.add(TeamOpenAction(team_id=x.team.id, board_id=board.id, what=FIX, created_at=datetime.now(timezone.utc)))
    running = await drill(x, "Under way", "03-11 18:00", None)
    await adds(x, board_id=running.id, message_goal=50, messages_passed=7)
    await drill(x, "County meeting", kind="meeting", purposes=["training"])
    person, other = await x.w.person("N1NAMED"), await x.w.person("N1OTHER")
    await x.w.visit(board, person, "03-10 18:00", "03-10 19:00")
    await x.w.visit(running, other, "03-11 18:00")
    x.db.add(TeamSectionCounty(section_team_id=x.section.id, name="Empty County", fields="{}"))
    return person


async def section_reads(client, x, user="section_lead"):
    data = await page(client, x, user, team=x.section)
    sheet = await call(client, "GET", f"/{x.section.id}/exercises.csv?year=2026", x.users[user])
    assert sheet.status_code == 200, sheet.text
    return data, sheet.content.decode("utf-8-sig")


async def test_a_section_reads_figures_and_no_names(client, x):
    person = await busy_county(x)
    data, sheet = await section_reads(client, x)
    county, empty = data["counties"]
    assert county["name"] == "County" and set(county["exercises"][0]) == LINE and len(county["exercises"]) == 2
    # What is under way is listed, and in none of the totals.
    assert {key: county[key] for key in ("status", "finished", "planned", "took_part", "messages_passed")} == dict(
        status="shared", finished=1, planned=0, took_part=1, messages_passed=18)
    assert county["exercises"][1] == dict(
        name="County drill", date="2026-03-10", status="finished", exercise_type="functional", modes=["deployed"],
        took_part=1, message_goal=20, messages_passed=18, report_written=True, to_fix=1)
    assert empty == dict(name="Empty County", status="no_team", finished=None, planned=None, took_part=None,
                         messages_passed=None, exercises=[])
    name = await x.db.scalar(select(X.hours.User.name).where(X.hours.User.id == person.user.id))
    for private in (WORDS, FIX, PLACE, "N1NAMED", name, "County meeting", '"membership_id"', "/activities/"):
        assert private not in json.dumps(data["counties"]) and private not in sheet
    rows = list(csv.reader(io.StringIO(sheet)))
    assert rows[1][:2] == ["Section", "None this year"] and rows[-1][:2] == ["Empty County", "No team"]
    assert rows[3] == ["County", "County drill", "2026-03-10", "Finished", "Functional", "Deployed", "1", "18", "20", "Written", "1"]


async def test_the_sections_own_exercises_come_with_links(client, x):
    await drill(x, "Section drill", team=x.section)
    data = await page(client, x, "section_lead", team=x.section)
    assert names(data) == ["Section drill"] and data["exercises"][0]["url"]
    assert "Section drill" not in json.dumps(data["counties"])


@pytest.mark.parametrize("change", ["off", "ended", "pending", "archived"])
async def test_what_a_section_no_longer_reads(client, x, change):
    await busy_county(x)
    assert "County drill" in (await section_reads(client, x))[1]
    # Leading the section and administering the county: its own page still opens, the section's doesn't.
    x.db.add(TeamSectionCounty(section_team_id=x.section.id, team_id=x.team.id, name="County", fields="{}"))
    if change == "off":
        assert await goal(client, x, "section_share.exercises", False) == 200
    elif change == "archived":
        (await x.db.get(Team, x.team.id)).archived_at = datetime.now(timezone.utc)
    else:
        (await x.db.scalar(select(TeamSectionLink))).status = change
    data, sheet = await section_reads(client, x)
    assert data["counties"][0] == dict(name="County", status="not_shared", finished=None, planned=None, took_part=None,
                                       messages_passed=None, exercises=[])
    assert "County drill" not in sheet and "Not shared" in sheet
    share = await call(client, "GET", f"/{x.team.id}/section-share", x.owner)
    assert "County drill" not in share.text


async def test_who_reads_the_counties(client, x):
    await busy_county(x)
    plain = await x.w.person("N1SEC")
    x.db.add(TeamMembership(team_id=x.section.id, user_id=plain.user.id, stage="active",
                            created_at=datetime(2025, 1, 1, tzinfo=timezone.utc)))
    x.users["section_member"] = plain.user
    # A member of the section reads its own year, and nothing of the counties.
    data = await page(client, x, "section_member", team=x.section)
    assert data["counties"] is None and "County" not in json.dumps(data["exercises"])
    assert (await call(client, "GET", f"/{x.section.id}/exercises.csv", plain.user)).status_code == 403
    # A county team has no spreadsheet: the section's lists only what is shared.
    assert (await call(client, "GET", f"/{x.team.id}/exercises.csv", x.owner)).status_code == 403
    for user in ("team_admin", "stranger", None):
        assert (await call(client, "GET", f"/{x.section.id}/exercises", x.users.get(user))).status_code in (401, 403, 404)


async def test_the_preview_is_what_the_section_reads(client, x):
    await busy_county(x)
    data = await page(client, x, "section_lead", team=x.section)
    await x.db.commit()
    path = f"/{x.team.id}/section-share"
    if X.local_day(datetime.now(timezone.utc), "America/New_York").year == 2026:
        assert (await call(client, "GET", path, x.owner)).json()["exercises"] == data["counties"][0]
    assert "exercises" not in (await call(client, "GET", path + "?include_exercises=false", x.owner)).json()


# ========== QUERIES ==========

async def test_a_fixed_number_of_queries(client, x, engine):
    async def count():
        ran = []
        event.listen(engine.sync_engine, "before_cursor_execute", lambda *args: ran.append(args[2]))
        await page(client, x, "section_lead", team=x.section)
        await page(client, x, "team_admin")
        return len(ran)

    await busy_county(x)
    x.db.add(TeamSectionCounty(section_team_id=x.section.id, team_id=x.team.id, name="County", fields="{}"))
    await drill_net(x)
    await plan(x, "Ahead", 1)
    first = await count()
    for number in range(6):
        net = await drill_net(x, f"05-1{number} 18:00", f"05-1{number} 20:00")
        board = await drill(x, f"More {number}", f"06-1{number} 18:00", f"06-1{number} 20:00", net=net)
        person = await x.w.person(f"N1Q{number}")
        await x.w.visit(board, person, f"06-1{number} 18:00", f"06-1{number} 19:00")
        await x.w.check_in(net, person, f"05-1{number} 18:00")
        county = Team(name=f"County {number}", kind="team", programs="[]", created_at=datetime.now(timezone.utc))
        x.db.add(county)
        await x.db.flush()
        x.db.add(TeamSectionLink(team_id=county.id, section_team_id=x.section.id, status="active",
                                 requested_at=datetime.now(timezone.utc)))
        await drill(x, "Theirs", team=county)
    # The first listener is still attached, so a second count sees each statement once in its own list.
    assert await count() == first
