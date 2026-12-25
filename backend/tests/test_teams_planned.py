"""Activities planned ahead (app/teams/planned.py), and what is kept about one
afterward (app/teams/activity_records.py). Synthetic teams only."""
import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import (
    TeamActivityFile, TeamActivitySeries, TeamHistory, TeamLocation, TeamPlannedActivity, TeamTagBoard,
)
from app.teams import library as L
from app.teams import planned as P
from app.teams.service import create_team
from tests.test_teams_custom_fields import NOW, build, call
from tests.test_teams_meetings import ROOM, log, tag_me
from tests.test_teams_tag_boards import HALL, opened, request, setting

EASTERN = ZoneInfo("America/New_York")
asynchronous = pytest.mark.asyncio


# ========== HELPERS ==========

def at(text):
    return datetime.fromisoformat(text)


def soon(days=3, hour=19, minutes=120):
    """Start and end, that many days ahead at that hour by the team's clock."""
    day = datetime.now(EASTERN).date() + timedelta(days=days)
    start = datetime(day.year, day.month, day.day, hour, tzinfo=EASTERN)
    return dict(starts_at=start.isoformat(), ends_at=(start + timedelta(minutes=minutes)).isoformat())


async def county(client, db, owner):
    team, target, users, _ = await build(db, owner)
    await setting(client, team, owner, "timezone", "America/New_York")
    return team, target, users


async def plan(client, team, user, status=201, **extra):
    body = {"kind": "meeting", "name": "Monthly", "place": ROOM, **soon(), **extra}
    return await request(client, "POST", f"/{team.id}/planned-activities", user, body, status)


def path_of(team, item):
    return f"/{team.id}/planned-activities/{item['id']}"


async def coming(client, team, user):
    return (await request(client, "GET", f"/{team.id}/planned-activities", user))["planned"]


async def begin(client, team, user, item, status=200, seen=()):
    return await request(client, "POST", path_of(team, item) + "/start", user, {"seen_open_ids": list(seen)}, status)


async def let_pass(db, item, days=5):
    """As if that many days had gone by since it was due."""
    row = await db.get(TeamPlannedActivity, item["id"], populate_existing=True)
    row.starts_at -= timedelta(days=days + 3)
    row.ends_at -= timedelta(days=days + 3)
    row.regular_on -= timedelta(days=days + 3)
    if row.series_id:
        (await db.get(TeamActivitySeries, row.series_id, populate_existing=True)).last_on = row.regular_on
    await db.commit()


def fields_of(item, **extra):
    """What the form sends back for a planned activity."""
    place = {"location_id": item["location_id"]} if item["location_id"] else {"place_text": item["place_text"]}
    return {**{key: item[key] for key in ("kind", "name", "starts_at", "ends_at", "purposes", "details", "repeat",
                                          "repeat_last", "version")}, "place": place, **extra}


# ========== THE DATES ==========

@pytest.mark.parametrize("repeat, first, last, expected", [
    ("weekly", date(2026, 12, 24), False, [date(2026, 12, 31), date(2027, 1, 7)]),
    ("two_weeks", date(2026, 12, 24), False, [date(2027, 1, 7), date(2027, 1, 21)]),
    # The 4th Thursday, across a year and into a month with five.
    ("monthly", date(2026, 11, 26), False, [date(2026, 12, 24), date(2027, 1, 28), date(2027, 2, 25)]),
    # The last Thursday is the 5th in December and April.
    ("monthly", date(2026, 11, 26), True, [date(2026, 12, 31), date(2027, 1, 28), date(2027, 2, 25), date(2027, 3, 25), date(2027, 4, 29)]),
    # A 5th one can only mean the last.
    ("monthly", date(2026, 12, 31), False, [date(2027, 1, 28)]),
    ("quarterly", date(2026, 12, 7), False, [date(2027, 3, 1), date(2027, 6, 7)]),
    ("yearly", date(2026, 10, 3), False, [date(2027, 10, 2), date(2028, 10, 7)]),
])
def test_the_dates_that_follow(repeat, first, last, expected):
    nth, day = P.nth_for(repeat, first, last), first
    for want in expected:
        day = P.date_after(repeat, nth, day)
        assert (day, day.weekday()) == (want, first.weekday())


def test_last_of_the_month_must_be_true():
    with pytest.raises(HTTPException):
        P.nth_for("monthly", date(2026, 12, 3), True)


# ========== PLANNING ==========

@asynchronous
async def test_a_plan_is_not_an_open_activity(client, db, owner):
    team, _, users = await county(client, db, owner)
    item = await plan(client, team, users["member"], details="Bring go-kits", purposes=["training", "training"])
    assert (item["place"], item["purposes"], item["planned_by"], item["repeat"]) == (
        "Fire station", ["training"], users["member"].callsign, None)
    assert item["timezone"] == "America/New_York" and at(item["starts_at"]).hour == 19
    assert await db.scalar(select(func.count()).select_from(TeamTagBoard)) == 0
    # Another activity starts without being asked about it, and the team can still be archived.
    listing = await request(client, "GET", f"/{team.id}/tag-boards", owner)
    assert listing["boards"] == []
    await opened(client, team, owner)


@asynchronous
async def test_who_sees_plans_and_changes_them(client, db, owner):
    team, _, users = await county(client, db, owner)
    item = await plan(client, team, users["member"])
    path = path_of(team, item)
    # A plan says where the team will be, so nobody outside it reads one.
    for user in (None, users["stranger"], users["section_lead"], users["support"]):
        for suffix in ("", f"/{item['id']}", f"/{item['id']}/code"):
            await request(client, "GET", f"/{team.id}/planned-activities{suffix}", user, status=403)
        await plan(client, team, user, 403)
    seen = (await coming(client, team, users["teammate"]))[0]["actions"]
    assert seen["start"] and seen["code"] and not any(seen[key] for key in ("change", "cancel", "restore", "remove", "record"))
    for key in ("teammate", "unit_in", "unit_out"):
        await request(client, "PUT", path, users[key], fields_of(item, name="Mine now"), 403)
        await request(client, "POST", path + "/cancel", users[key], {"version": 1}, 403)
    # Its planner, a roster manager and an administrator may.
    for user, name in ((users["member"], "One"), (users["roster_mgr"], "Two"), (owner, "Three")):
        item = await request(client, "PUT", path, user, fields_of(item, name=name))
        assert item["name"] == name
    await request(client, "PUT", path, owner, fields_of(item, version=1), 409)
    # Planning follows the setting for who may start one.
    await setting(client, team, owner, "tag_board.who_may_open", "staff")
    await plan(client, team, users["member"], 403)
    await begin(client, team, users["teammate"], item, 403)
    other = await create_team(db, owner, name="Other")
    await db.commit()
    await request(client, "GET", f"/{other.id}/planned-activities/{item['id']}", owner, status=404)


@asynchronous
async def test_plans_that_do_not_add_up(client, db, owner):
    team, *_ = await county(client, db, owner)
    past, ahead = soon(-3), soon()
    for bad in ({"place": None}, past, {"ends_at": ahead["starts_at"]}, {"kind": "party"}, {"repeat": "daily"},
                {"repeat": "weekly", "repeat_last": True}, {"place": {"location_id": 999}}, soon(2000),
                {"ends_at": soon(30)["ends_at"]}):
        await plan(client, team, owner, 422, **bad)
    # A drill may have no one place.
    assert (await plan(client, team, owner, kind="drill", place=None))["place"] is None


# ========== STARTING ==========

@asynchronous
async def test_starting_a_plan(client, db, owner):
    team, target, users = await county(client, db, owner)
    # Chosen by staff. A member can't pick it, and can still start what was planned there.
    shelter = TeamLocation(team_id=team.id, name="Lincoln School", location_type="shelter", is_supported=False, created_at=NOW)
    db.add(shelter)
    await db.commit()
    member = users["member"]
    await plan(client, team, member, 422, place={"location_id": shelter.id})
    item = await plan(client, team, owner, place={"location_id": shelter.id}, details="Bring go-kits", purposes=["training"])
    _, drill = await opened(client, team, owner)
    refused = (await begin(client, team, member, item, 409))["detail"]
    assert [row["id"] for row in refused["open_activities"]] == [drill["id"]]
    board = await begin(client, team, member, item, seen=[drill["id"]])
    assert (board["name"], board["kind"], board["place"], board["purposes"], board["agenda"], board["check_minutes"]) == (
        "Monthly", "meeting", "Lincoln School", ["training"], "Bring go-kits", 0)
    # Whoever pressed Start runs it. A second press leads to the same one.
    assert board["keeper_id"] == member.id
    assert (await begin(client, team, owner, item))["id"] == board["id"]
    assert await coming(client, team, owner) == []
    shown = await request(client, "GET", path_of(team, item), users["teammate"])
    assert shown["open_board_id"] == shown["board_id"] == board["id"] and not shown["actions"]["start"]
    await request(client, "POST", path_of(team, item) + "/cancel", owner, {"version": shown["version"]}, 409)
    row = await tag_me(client, f"/{team.id}/tag-boards/{board['id']}", member, target.id)
    assert row["place"] == "Lincoln School"


@asynchronous
async def test_a_planned_drill_keeps_its_place_and_timer(client, db, owner):
    team, target, users = await county(client, db, owner)
    item = await plan(client, team, owner, kind="drill", name="Shelter drill")
    board = await begin(client, team, owner, item)
    assert (board["place"], board["purposes"], board["check_minutes"], board["is_meeting"]) == (
        "Fire station", ["exercise"], 60, False)
    path = f"/{team.id}/tag-boards/{board['id']}"
    # Each person still says where they are.
    await tag_me(client, path, users["member"], target.id, 422)
    assert (await tag_me(client, path, users["member"], target.id, place=HALL))["place"] == "Hall A"


@asynchronous
async def test_the_code_leads_to_the_plan(client, db, owner):
    team, _, users = await county(client, db, owner)
    item = await plan(client, team, owner)
    code = await request(client, "GET", path_of(team, item) + "/code", users["teammate"])
    assert code["url"].endswith(f"/teams/{team.id}/activities/planned/{item['id']}")
    assert code["image"].startswith("data:image/png;base64,")
    await request(client, "POST", path_of(team, item) + "/cancel", owner, {"version": 1})
    await request(client, "GET", path_of(team, item) + "/code", owner, status=403)


# ========== REPEATING ==========

@asynchronous
@pytest.mark.parametrize("kind", ["meeting", "work_session", "drill", "activation"])
async def test_the_next_date_follows_a_start(client, db, owner, kind):
    team, *_ = await county(client, db, owner)
    item = await plan(client, team, owner, kind=kind, repeat="weekly", details="Agenda")
    assert item["repeat"] == "weekly"
    assert [row["id"] for row in await coming(client, team, owner)] == [item["id"]]
    board = await begin(client, team, owner, item)
    following, = await coming(client, team, owner)
    assert (at(following["starts_at"]).date() - at(item["starts_at"]).date()).days == 7
    assert (following["kind"], following["name"], following["details"], following["place"]) == (kind, "Monthly", "Agenda", "Fire station")
    # Last week's printed code works tonight: it leads to whichever date is open.
    await request(client, "POST", f"/{team.id}/tag-boards/{board['id']}/close", owner, {})
    old = await request(client, "GET", path_of(team, item), owner)
    assert (old["open_board_id"], old["board_id"], old["next"]["id"]) == (None, board["id"], following["id"])
    assert old["last"]["id"] == board["id"]
    tonight = await begin(client, team, owner, following)
    assert (await request(client, "GET", path_of(team, item), owner))["open_board_id"] == tonight["id"]


@asynchronous
async def test_seven_stays_seven_when_the_clocks_change(client, db, owner):
    team, *_ = await county(client, db, owner)
    item = await plan(client, team, owner, repeat="monthly")
    offsets = set()
    for _ in range(12):
        await request(client, "POST", path_of(team, item) + "/cancel", owner, {"version": item["version"]})
        item = next(row for row in await coming(client, team, owner) if not row["cancelled"])
        starts, ends = at(item["starts_at"]), at(item["ends_at"])
        assert (starts.hour, ends - starts) == (19, timedelta(hours=2))
        offsets.add(starts.utcoffset())
    assert len(offsets) == 2


@asynchronous
async def test_cancelling_one_date_or_all(client, db, owner):
    team, _, users = await county(client, db, owner)
    item = await plan(client, team, owner, repeat="weekly")
    path = path_of(team, item)
    cancelled = await request(client, "POST", path + "/cancel", owner, {"version": 1})
    assert cancelled["cancelled"] and cancelled["actions"]["restore"] and not cancelled["actions"]["start"]
    # People still see it, with the next date after it.
    first, second = await coming(client, team, users["teammate"])
    assert (first["id"], first["cancelled"], second["cancelled"]) == (item["id"], True, False)
    await begin(client, team, owner, first, 409)
    back = await request(client, "POST", path + "/restore", owner, {"version": cancelled["version"]})
    assert not back["cancelled"] and len(await coming(client, team, owner)) == 2
    # From here on, all of them.
    await request(client, "POST", path + "/cancel", owner, {"version": back["version"], "scope": "all"})
    assert [row["cancelled"] for row in await coming(client, team, owner)] == [True, True]
    assert (await db.scalars(select(TeamActivitySeries.ended_at))).one() is not None


@asynchronous
async def test_changing_one_date_or_all(client, db, owner):
    team, *_ = await county(client, db, owner)
    item = await plan(client, team, owner, repeat="weekly")
    path = path_of(team, item)
    # One date moves by a day and an hour. The pattern doesn't.
    moved = await request(client, "PUT", path, owner, fields_of(item, name="Holiday party", **soon(4, 18)))
    assert (moved["name"], moved["repeat"], at(moved["starts_at"]).hour) == ("Holiday party", "weekly", 18)
    await request(client, "POST", path + "/cancel", owner, {"version": moved["version"]})
    following = next(row for row in await coming(client, team, owner) if not row["cancelled"])
    assert following["name"] == "Monthly" and at(following["starts_at"]) == at(item["starts_at"]) + timedelta(days=7)
    # All later ones do.
    path = path_of(team, following)
    changed = await request(client, "PUT", path, owner, fields_of(
        following, scope="all", name="Training night", repeat="two_weeks", **soon(12, 18)))
    assert (changed["name"], changed["repeat"]) == ("Training night", "two_weeks")
    await begin(client, team, owner, changed)
    after = next(row for row in await coming(client, team, owner) if not row["cancelled"])
    assert after["name"] == "Training night" and at(after["starts_at"]).date() == at(changed["starts_at"]).date() + timedelta(days=14)
    # And it can stop repeating.
    once = await request(client, "PUT", path_of(team, after), owner, fields_of(after, scope="all", repeat=None))
    assert once["repeat"] is None
    await request(client, "POST", path_of(team, after) + "/cancel", owner, {"version": once["version"]})
    assert all(row["cancelled"] for row in await coming(client, team, owner))


@asynchronous
async def test_a_single_plan_can_start_repeating(client, db, owner):
    team, *_ = await county(client, db, owner)
    item = await plan(client, team, owner)
    item = await request(client, "PUT", path_of(team, item), owner, fields_of(item, repeat="weekly"))
    assert item["repeat"] == "weekly"
    await begin(client, team, owner, item)
    assert len(await coming(client, team, owner)) == 1


# ========== A DATE THAT WENT BY ==========

@asynchronous
async def test_a_date_nobody_started(client, db, owner):
    team, target, users = await county(client, db, owner)
    item = await plan(client, team, users["member"], repeat="weekly")
    await let_pass(db, item, days=20)
    # Reading the list makes the one next date, and none of those between.
    past, following = await coming(client, team, owner)
    assert past["past"] and past["actions"]["record"] and past["actions"]["remove"] and not past["actions"]["start"]
    assert not following["past"] and at(following["starts_at"]) > datetime.now(timezone.utc)
    assert await db.scalar(select(func.count()).select_from(TeamPlannedActivity)) == 2
    # Its planner may take it off. Another teammate isn't shown it.
    assert [row["past"] for row in await coming(client, team, users["member"])] == [True, False]
    assert [row["past"] for row in await coming(client, team, users["teammate"])] == [False]
    await begin(client, team, owner, past, 409)
    await request(client, "POST", path_of(team, past) + "/cancel", owner, {"version": 1}, 409)
    gone = await call(client, "DELETE", path_of(team, following) + "?version=1", owner)
    assert gone.status_code == 409
    # Typed in afterward, it is off the list.
    path, board = await log(client, team, owner, planned_id=past["id"], starts_at=past["starts_at"], ends_at=past["ends_at"],
                            attendees=[{"membership_id": target.id}])
    assert board["logged"] and [row["id"] for row in await coming(client, team, owner)] == [following["id"]]
    await log(client, team, owner, 409, planned_id=past["id"])
    await log(client, team, owner, 404, planned_id=9999)


@asynchronous
async def test_removing_a_date_that_went_by(client, db, owner):
    team, _, users = await county(client, db, owner)
    item = await plan(client, team, users["member"])
    await let_pass(db, item)
    for user, status in ((users["teammate"], 403), (users["member"], 204)):
        assert (await call(client, "DELETE", path_of(team, item) + "?version=1", user)).status_code == status
    assert await coming(client, team, owner) == []


@asynchronous
async def test_history_says_what_happened_to_a_plan(client, db, owner):
    team, *_ = await county(client, db, owner)
    item = await plan(client, team, owner, repeat="weekly", details="Private agenda")
    await request(client, "POST", path_of(team, item) + "/cancel", owner, {"version": 1, "scope": "all"})
    rows = {row.action: json.loads(row.details) for row in await db.scalars(
        select(TeamHistory).where(TeamHistory.action.like("%planned%")))}
    assert rows["team.activity_planned"] == {"planned_id": item["id"], "kind": "meeting", "name": "Monthly", "repeat": "weekly"}
    assert rows["team.planned_activity_cancelled"]["all"] is True and "Private agenda" not in json.dumps(rows)


@asynchronous
async def test_places_are_cleared_with_the_activity(client, db, owner):
    """The plan's page must not keep the place the activity's own page has lost."""
    from app.teams.retention import apply_retention
    team, *_ = await county(client, db, owner)
    await setting(client, team, owner, "retention.tag_whereabouts_days", 90)
    started = await plan(client, team, owner, repeat="weekly", details="Agenda")
    missed = await plan(client, team, owner, name="Work night")
    board = await begin(client, team, owner, started)
    await request(client, "POST", f"/{team.id}/tag-boards/{board['id']}/close", owner, {})
    later = datetime.now(timezone.utc) + timedelta(days=89)
    await apply_retention(db, later)
    assert (await request(client, "GET", path_of(team, started), owner))["place"] == "Fire station"
    await apply_retention(db, later + timedelta(days=30))
    for item in (started, missed):
        shown = await request(client, "GET", path_of(team, item), owner)
        assert shown["place"] is None and shown["location_id"] is None
    assert (await request(client, "GET", path_of(team, started), owner))["details"] == "Agenda"
    # The dates still to come keep theirs.
    assert (await db.scalars(select(TeamActivitySeries.place_text))).one() == "Fire station"


# ========== PAST ACTIVITIES OF ANY KIND ==========

@asynchronous
async def test_a_past_drill_can_be_added(client, db, owner):
    team, target, users = await county(client, db, owner)
    path, board = await log(client, team, owner, kind="drill", name="2019 SET", place=None, purposes=[],
                            starts_at="2019-10-05T13:00:00Z", ends_at="2019-10-05T19:00:00Z")
    assert (board["kind"], board["is_meeting"], board["purposes"], board["place"], board["attended_count"]) == (
        "drill", False, ["exercise"], None, 0)
    assert not board["actions"]["everyone_out"] and board["actions"]["add_attendees"] and board["actions"]["write_record"]
    _, storm = await log(client, team, owner, kind="activation", name="Ice storm", purposes=[], attendees=[{"membership_id": target.id}])
    assert (storm["purposes"], storm["place"], storm["attended_count"]) == (["emergency"], "Fire station", 1)
    await log(client, team, owner, 422, place=None)
    await log(client, team, users["member"], 403, kind="drill")


# ========== NOTES AND AFTER-ACTION REPORT ==========

@asynchronous
async def test_whoever_missed_it_can_read_up(client, db, owner):
    team, target, users = await county(client, db, owner)
    path, board = await log(client, team, owner, attendees=[{"membership_id": target.id}])
    assert not board["has_notes"] and not board["has_report"]
    saved = await request(client, "PUT", path + "/notes", owner, {"notes": "Voted on dues", "version": 0})
    assert (saved["notes"], saved["notes_version"], saved["has_notes"]) == ("Voted on dues", 1, True)
    report = {"went_well": "Net opened early", "to_improve": "Two dead batteries", "follow_up": "Buy spares"}
    await request(client, "PUT", path + "/after-action", owner, {**report, "version": 0})
    away = users["teammate"]
    header = await request(client, "GET", path + "/header", away)
    assert header["notes"] == "Voted on dues" and {key: header[key] for key in report} == report
    # Who was there is still for those who were, once it has closed.
    assert not header["actions"]["see_people"] and not header["actions"]["write_record"]
    listed = (await request(client, "GET", f"/{team.id}/tag-boards", away))["boards"][0]
    assert listed["has_notes"] and listed["has_report"] and "notes" not in listed and "files" not in listed
    for user in (None, users["stranger"], users["section_lead"], users["support"]):
        await request(client, "GET", path + "/header", user, status=403)
    for user in (away, users["member"], users["unit_in"]):
        await request(client, "PUT", path + "/notes", user, {"notes": "x", "version": 1}, 403)
        await request(client, "PUT", path + "/after-action", user, {"version": 1}, 403)
    details = [row.details for row in await db.scalars(select(TeamHistory).where(TeamHistory.action.in_(
        ("team.activity_notes_saved", "team.after_action_saved"))))]
    assert len(details) == 2 and "dues" not in "".join(details)


@asynchronous
async def test_one_save_never_replaces_another(client, db, owner):
    team, _, users = await county(client, db, owner)
    path, _ = await log(client, team, owner)
    await request(client, "PUT", path + "/notes", owner, {"notes": "First", "version": 0})
    await request(client, "PUT", path + "/notes", users["roster_mgr"], {"notes": "Second", "version": 0}, 409)
    # The report is counted apart, so two people can write one each.
    await request(client, "PUT", path + "/after-action", users["roster_mgr"], {"went_well": "All", "version": 0})
    # Changing the purposes leaves the notes alone.
    kept = await request(client, "PUT", path + "/meeting", owner, {"purposes": ["training"]})
    assert (kept["purposes"], kept["notes"], kept["notes_version"], kept["went_well"]) == (["training"], "First", 1, "All")


@asynchronous
async def test_files_on_an_activity(client, db, owner):
    team, _, users = await county(client, db, owner)
    path, board = await log(client, team, owner)
    pdf = ("minutes.pdf", b"%PDF-1.4 minutes", "application/pdf")

    async def add(user, file=pdf, section="notes"):
        return await call(client, "POST", path + "/files", user, files={"file": file}, data={"section": section})

    added = await add(owner)
    assert added.status_code == 201, added.text
    item, = added.json()["files"]
    assert (item["file_name"], item["section"], item["added_by"]) == ("minutes.pdf", "notes", owner.callsign)
    assert added.json()["has_notes"] and not added.json()["has_report"]
    assert (await add(owner, section="after_action")).json()["has_report"]
    for user in (None, users["stranger"], users["teammate"], users["support"]):
        assert (await add(user)).status_code in (401, 403)
    assert (await add(owner, ("page.txt", b"<html>", "text/plain"))).status_code == 415
    assert (await add(owner, section="secret")).status_code == 422
    # Any teammate reads it. Nobody else does, and no other activity's address leads to it.
    got = await call(client, "GET", f"{path}/files/{item['id']}", users["teammate"])
    assert got.content == pdf[1] and got.headers["content-disposition"].startswith("attachment")
    for user in (None, users["stranger"], users["section_lead"]):
        assert (await call(client, "GET", f"{path}/files/{item['id']}", user)).status_code == 403
    other, _ = await log(client, team, owner)
    assert (await call(client, "GET", f"{other}/files/{item['id']}", owner)).status_code == 404
    assert await L.stored_bytes(db, team.id) == 2 * len(pdf[1])
    # Removing one takes the file off the disk.
    assert (await call(client, "DELETE", f"{path}/files/{item['id']}", users["teammate"])).status_code == 403
    assert (await call(client, "DELETE", f"{path}/files/{item['id']}", owner)).status_code == 200
    assert len([file for file in L.ACTIVITY_FILE_DIR.rglob("*") if file.is_file()]) == 1
    for _ in range(L.MAX_RECORD_FILES - 1):
        assert (await add(owner)).status_code == 201
    assert (await add(owner)).status_code == 409
    assert await db.scalar(select(func.count()).select_from(TeamActivityFile)) == L.MAX_RECORD_FILES
