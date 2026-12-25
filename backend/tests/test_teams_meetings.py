"""M1A-9 and M1A Part 5: meeting boards, meetings logged afterward and "I was
there" (TEAM-ACTIVATION-CALLOUTS.md 5.19). Synthetic teams only."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.models import (
    TeamHistory, TeamLocation, TeamMemberProfile, TeamMembership, TeamMemberTag, TeamMemberTagEvent, TeamTagBoard,
)
from app.teams import hours
from app.teams.members import now
from app.teams.retention import apply_retention
from app.teams.service import create_team
from tests.test_teams_custom_fields import NOW, _record, build, call
from tests.test_teams_tag_board_live import message, socket, socket_db  # noqa: F401  (a fixture)
from tests.test_teams_tag_boards import HALL, MOBILE, change, opened, request, setting, start
from tests.test_teams_tag_exports import exported

pytestmark = pytest.mark.asyncio
ROOM = {"place_text": "Fire station"}
MEETING = {"is_meeting": True, "place": ROOM, "purposes": ["business_meeting", "training"], "name": "Monthly"}
# 7 to 9 PM Eastern on 8 January 2026, after every synthetic record was made.
STARTS, ENDS = "2026-01-09T00:00:00Z", "2026-01-09T02:00:00Z"


def at(text):
    return datetime.fromisoformat(text)


async def membership(db, team, user):
    return await db.scalar(select(TeamMembership).where(
        TeamMembership.team_id == team.id, TeamMembership.user_id == user.id))


async def log(client, team, user, status=201, **extra):
    body = {"name": "Monthly", "place": ROOM, "purposes": ["business_meeting"], "starts_at": STARTS, "ends_at": ENDS,
            "channel": "paper", **extra}
    result = await request(client, "POST", f"/{team.id}/tag-boards/meetings", user, body, status)
    return f"/{team.id}/tag-boards/{result.get('id')}", result


async def tag_me(client, path, user, mid, status=200, **extra):
    return await request(client, "POST", path + "/tags", user,
                         {"kind": "in", "channel": "self", "membership_id": mid, **extra}, status)


async def attendee_out(client, path, user, row, status=200, **extra):
    return await request(client, "POST", f"{path}/tags/{row['id']}/attendee-out", user,
                         {"version": row["version"], **extra}, status)


async def rows_by_member(client, path, user):
    return {row["membership_id"]: row for row in (await request(client, "GET", path, user))["tags"]}


# ========== OPENING A MEETING ==========

async def test_meeting_starts_with_the_timer_off_and_lends_its_place(client, db, owner):
    team, target, users, _ = await build(db, owner)
    member = users["member"]
    path, board = await opened(client, team, owner, **MEETING)
    assert board["is_meeting"] and board["check_minutes"] == 0 and not board["logged"]
    assert (board["place"], board["purposes"]) == ("Fire station", ["business_meeting", "training"])
    # A teammate who has not tagged in sees where it is.
    seen = await request(client, "GET", path + "/header", member)
    assert seen["is_meeting"] and seen["actions"]["tag_in"] and seen["place"] == "Fire station"
    row = await tag_me(client, path, member, target.id)
    assert (row["place"], row["events"][0]["channel"]) == ("Fire station", "self")
    # Somebody may still be elsewhere.
    assert (await start(client, path, owner, board["my_membership_id"], place=MOBILE))["mobile"]
    await request(client, "POST", path + "/close", owner, {"acknowledged_membership_ids": [
        target.id, board["my_membership_id"]]})
    _, timed = await opened(client, team, owner, **{**MEETING, "check_minutes": 20})
    assert timed["check_minutes"] == 20


async def test_ordinary_board_keeps_its_timer_and_needs_a_place(client, db, owner):
    team, target, users, _ = await build(db, owner)
    root = f"/{team.id}/tag-boards"
    for extra in ({"place": ROOM}, {"purposes": ["training"]}, {"notes": "Agenda"}):
        await request(client, "POST", root, owner, {"name": "Storm", **extra}, 422)
    await request(client, "POST", root, owner, {"name": "Monthly", "is_meeting": True}, 422)
    await request(client, "POST", root, owner, {**MEETING, "purposes": ["party"]}, 422)
    await request(client, "POST", root, owner, {**MEETING, "place": {"location_id": 999}}, 422)
    path, board = await opened(client, team, owner)
    assert board["check_minutes"] == 60 and not board["is_meeting"]
    for action in ("tag_out_attendees", "everyone_out", "edit_meeting", "add_attendees", "claim"):
        assert not board["actions"][action], action
    await tag_me(client, path, users["member"], target.id, 422)
    await tag_me(client, path, users["member"], target.id, place=HALL)


async def test_code_holds_the_address_and_tags_nobody(client, db, owner):
    team, target, users, _ = await build(db, owner)
    path, board = await opened(client, team, owner, **MEETING)
    code = await request(client, "GET", path + "/code", users["member"])
    assert code["url"].endswith(f"/teams/{team.id}/activities/{board['id']}")
    assert code["image"].startswith("data:image/png;base64,")
    for suffix in ("", "/header", "/code"):
        await request(client, "GET", path + suffix, owner)
    assert await db.scalar(select(func.count()).select_from(TeamMemberTag)) == 0
    for user in (None, users["stranger"], users["section_lead"], users["support"]):
        await request(client, "GET", path + "/code", user, status=403)
    await request(client, "POST", path + "/close", owner, {})
    await request(client, "GET", path + "/code", owner, status=403)
    # A drill has one too.
    ordinary, drill = await opened(client, team, owner)
    assert (await request(client, "GET", ordinary + "/code", owner))["url"].endswith(f"/activities/{drill['id']}")


# ========== ONE ATTENDEE TAGS ANOTHER OUT ==========

async def test_attendee_may_only_tag_another_attendee_out(client, db, owner):
    team, target, users, _ = await build(db, owner)
    member, other = users["member"], users["teammate"]
    other_id = (await membership(db, team, other)).id
    path, board = await opened(client, team, owner, **MEETING)
    keeper = await start(client, path, owner, board["my_membership_id"])

    # Not before they are tagged in themselves, nor from en route.
    await attendee_out(client, path, member, keeper, 403)
    travelling = await start(client, path, member, target.id, channel="self", kind="en_route")
    await attendee_out(client, path, member, keeper, 403)
    shown = await rows_by_member(client, path, member)
    assert not shown[board["my_membership_id"]]["actions"]["attendee_out"]
    mine = await change(client, path, member, travelling, "in", "self")

    guest = await tag_me(client, path, other, other_id)
    detail = await request(client, "GET", path, member)
    offered = {row["membership_id"]: row["actions"] for row in detail["tags"]}
    assert detail["actions"]["tag_out_attendees"]
    assert {mid for mid, actions in offered.items() if actions["attendee_out"]} == {board["my_membership_id"], other_id}
    # Nothing else about anyone else, by any other route.
    for actions in (offered[other_id], offered[board["my_membership_id"]]):
        assert [key for key, allowed in actions.items() if allowed] == ["attendee_out"]
    for kind in ("out", "moved"):
        extra = {"place": HALL} if kind == "moved" else {}
        await change(client, path, member, guest, kind, "in_person", 403, **extra)
    await start(client, path, member, board["my_membership_id"], status=403)
    await request(client, "PATCH", f"{path}/tags/{guest['id']}", member,
                  {"channel": "in_person", "version": 1, "travel_minutes": 5}, 403)
    await request(client, "POST", f"{path}/tags/{guest['id']}/void", member,
                  {"channel": "in_person", "version": 1, "reason": "x"}, 403)
    await request(client, "POST", path + "/everyone-out", member, {}, 403)
    await attendee_out(client, path, member, mine, 403)
    for extra in ({"at": STARTS}, {"note": "Went home"}, {"travel_minutes": 9}, {"channel": "radio"}):
        await attendee_out(client, path, member, guest, 422, **extra)
    await attendee_out(client, path, member, {**guest, "version": 9}, 409)

    out = await attendee_out(client, path, member, guest)
    entry = out["events"][-1]
    assert (out["state"], entry["kind"], entry["channel"], entry["recorded_by_id"]) == (
        "out", "out", "in_person", member.id)
    assert entry["at"] == entry["recorded_at"] == out["out_at"]
    await attendee_out(client, path, member, out, 409)
    # Having left, they no longer may.
    await change(client, path, member, mine, "out", "self")
    await attendee_out(client, path, member, keeper, 403)


async def test_attendee_tag_out_is_refused_on_an_ordinary_board(client, db, owner):
    team, target, users, _ = await build(db, owner)
    path, board = await opened(client, team, owner)
    keeper = await start(client, path, owner, board["my_membership_id"])
    await tag_me(client, path, users["member"], target.id, place=HALL)
    await attendee_out(client, path, users["member"], keeper, 403)
    await attendee_out(client, path, owner, {"id": keeper["id"], "version": 1}, 403)
    await request(client, "POST", path + "/everyone-out", owner, {}, 403)
    assert not any(row["actions"]["attendee_out"] for row in (await rows_by_member(client, path, users["member"])).values())
    # The same two people on a meeting board: allowed.
    (await db.get(TeamTagBoard, board["id"])).is_meeting = True
    await db.commit()
    assert (await attendee_out(client, path, users["member"], keeper))["state"] == "out"


# ========== TAG EVERYONE OUT ==========

async def test_everyone_out_writes_one_event_each_and_leaves_the_close_guarded(client, db, owner):
    team, target, users, _ = await build(db, owner)
    guest = await _record(db, team, stage="external", first_name="Gail")
    away = await _record(db, team, first_name="Drew")
    await db.commit()
    path, board = await opened(client, team, owner, **MEETING)
    await request(client, "POST", path + "/everyone-out", owner, {}, 409)
    early = await start(client, path, owner, target.id, at=(now() - timedelta(minutes=30)).isoformat())
    await start(client, path, owner, guest.id)
    await start(client, path, owner, away.id, kind="en_route")
    # A time before somebody arrived is refused, and names them.
    refused = await call(client, "POST", path + "/everyone-out", owner,
                         {"at": (now() - timedelta(minutes=10)).isoformat()})
    assert refused.status_code == 422 and "Gail" in refused.text and "Drew" not in refused.text
    await request(client, "POST", path + "/everyone-out", owner, {"at": (now() + timedelta(hours=1)).isoformat()}, 422)
    for user in ("member", "teammate", "unit_in"):
        await request(client, "POST", path + "/everyone-out", users[user], {}, 403)

    result = await request(client, "POST", path + "/everyone-out", owner, {})
    assert (result["in_count"], result["closed_at"]) == (0, None)
    rows = await rows_by_member(client, path, owner)
    for mid in (target.id, guest.id):
        assert [entry["kind"] for entry in rows[mid]["events"]] == ["in", "out"]
        entry = rows[mid]["events"][-1]
        assert entry["channel"] == "in_person" and entry["recorded_by_id"] == owner.id
        assert rows[mid]["out_at"] == entry["at"]
    assert rows[target.id]["version"] == early["version"] + 1
    # Someone who never arrived is not given a departure; the close still asks.
    assert rows[away.id]["state"] == "en_route"
    await request(client, "POST", path + "/close", owner, {}, 409)
    await request(client, "POST", path + "/close", owner, {"acknowledged_membership_ids": [away.id]})
    await request(client, "POST", path + "/everyone-out", owner, {}, 403)


# ========== LOG A MEETING AFTERWARD ==========

async def test_logged_meeting_keeps_its_times_and_leaves_an_open_board_alone(client, db, owner):
    team, target, users, _ = await build(db, owner)
    live, running = await opened(client, team, owner)
    before = await request(client, "GET", live, owner)
    path, board = await log(client, team, owner, notes="Voted on dues", attendees=[
        {"membership_id": target.id, "travel_minutes": 40},
        {"membership_id": running["my_membership_id"], "in_at": "2026-01-09T00:20:00Z", "out_at": "2026-01-09T01:30:00Z"},
    ], guests=[{"name": "Gail Guest", "agency": "Red Cross"}])
    after = await request(client, "GET", live, owner)
    # The guest typed in is a new record, so the open board can now pick them too.
    added = [person for person in after.pop("tag_choices") if person not in before["tag_choices"]]
    assert [person["name"] for person in added] == ["Gail Guest"]
    before.pop("tag_choices")
    assert after == before
    assert board["logged"] and board["check_minutes"] == 0 and board["attended_count"] == 3
    assert (at(board["opened_at"]), at(board["closed_at"])) == (at(STARTS), at(ENDS))
    assert board["opened_by_id"] == board["keeper_id"] == board["closed_by_id"] == owner.id
    detail = await request(client, "GET", path, owner)
    assert detail["notes"] == "Voted on dues"
    rows = {row["name"] or row["callsign"]: row for row in detail["tags"]}
    guest = rows["Gail Guest"]
    mine = next(row for row in detail["tags"] if row["membership_id"] == target.id)
    late = next(row for row in detail["tags"] if row["membership_id"] == running["my_membership_id"])
    assert (at(mine["in_at"]), at(mine["out_at"]), mine["travel_minutes"]) == (at(STARTS), at(ENDS), 40)
    assert (mine["presence_minutes"], late["presence_minutes"], guest["place"]) == (120, 70, "Fire station")
    for row in detail["tags"]:
        assert [entry["kind"] for entry in row["events"]] == ["in", "out"] and row["state"] == "out"
        for entry in row["events"]:
            assert (entry["channel"], entry["recorded_by_id"]) == ("paper", owner.id)
            assert at(entry["recorded_at"]) > at(ENDS)
    stored = await db.get(TeamMembership, guest["membership_id"])
    assert stored.stage == "external"

    # A typing mistake can be fixed, unlike on a board that was run and closed.
    fixed = await request(client, "PATCH", f"{path}/tags/{late['id']}", owner,
                          {"channel": "paper", "version": 1, "out_at": ENDS})
    assert fixed["presence_minutes"] == 100
    await request(client, "POST", f"{path}/tags/{guest['id']}/void", owner,
                  {"channel": "paper", "version": 1, "reason": "Not there"})
    exported_rows, _ = await exported(client, path, owner)
    assert len(exported_rows) == 2 and {row["Channel"] for row in exported_rows} == {"Paper"}
    # Only the typed-in kind: a board that was run takes no edits after close.
    row = await start(client, live, owner, target.id)
    out = await change(client, live, owner, row, "out")
    await request(client, "POST", live + "/close", owner, {})
    await request(client, "PATCH", f"{live}/tags/{row['id']}", owner,
                  {"channel": "radio", "version": out["version"], "travel_minutes": 5}, 403)


async def test_log_refuses_bad_times_people_and_viewers(client, db, owner):
    team, target, users, _ = await build(db, owner)
    elsewhere = await create_team(db, owner, name="Elsewhere")
    stranger = await _record(db, elsewhere, first_name="Sam")
    former = await _record(db, team, stage="historical", first_name="Former")
    prospect = await _record(db, team, stage="interested", first_name="Prospect")
    await db.commit()
    soon = (now() + timedelta(hours=1)).isoformat()
    bad = [
        {"ends_at": STARTS}, {"starts_at": ENDS, "ends_at": STARTS}, {"ends_at": soon}, {"channel": "radio"},
        {"place": MOBILE}, {"place": None}, {"attendees": [{"membership_id": target.id}] * 2},
        {"attendees": [{"membership_id": target.id, "in_at": ENDS, "out_at": STARTS}]},
        # Another evening altogether.
        {"attendees": [{"membership_id": target.id, "in_at": "2026-01-10T00:00:00Z", "out_at": "2026-01-10T01:00:00Z"}]},
        *({"attendees": [{"membership_id": mid}]} for mid in (stranger.id, former.id, prospect.id, 9999)),
    ]
    for extra in bad:
        await log(client, team, owner, 422, **extra)
    for user in (None, users["stranger"], users["section_lead"], users["support"]):
        await log(client, team, user, 403)
    assert await db.scalar(select(func.count()).select_from(TeamTagBoard)) == 0
    # Members and unit managers may start a meeting and never type a past one in.
    for key in ("member", "teammate", "unit_in", "unit_out"):
        listing = await request(client, "GET", f"/{team.id}/tag-boards", users[key])
        assert listing["actions"]["open"] and not listing["actions"]["log_meeting"], key
        await log(client, team, users[key], 403)
        await request(client, "GET", f"/{team.id}/tag-boards/meeting-options", users[key])
    await log(client, team, users["roster_mgr"])
    await setting(client, team, owner, "tag_board.who_may_open", "staff")
    assert (await request(client, "GET", f"/{team.id}/tag-boards", users["roster_mgr"]))["actions"]["log_meeting"]
    await log(client, team, users["roster_mgr"])
    await request(client, "GET", f"/{team.id}/tag-boards/meeting-options", users["member"], status=403)
    await log(client, team, owner)


async def test_add_people_and_details_to_a_logged_meeting(client, db, owner):
    team, target, users, _ = await build(db, owner)
    path, board = await log(client, team, owner)
    people = {"channel": "in_person", "attendees": [{"membership_id": target.id}]}
    for user in ("member", "unit_in"):
        await request(client, "POST", path + "/attendees", users[user], people, 403)
        await request(client, "PUT", path + "/meeting", users[user], {"notes": "x"}, 403)
    await request(client, "POST", path + "/attendees", owner, {"channel": "paper"}, 422)
    added = await request(client, "POST", path + "/attendees", owner, people)
    assert added["attended_count"] == 1 and added["actions"]["add_attendees"]
    await request(client, "POST", path + "/attendees", owner, people, 409)
    changed = await request(client, "PUT", path + "/meeting", owner, {"purposes": ["training", "training"], "notes": "New"})
    assert (changed["purposes"], changed["notes"]) == (["training"], "New")
    # A meeting that was run closes for good, though its notes can still be written up.
    live, _ = await opened(client, team, owner, **MEETING)
    await request(client, "POST", live + "/close", owner, {})
    await request(client, "POST", live + "/attendees", owner, people, 403)
    await request(client, "PUT", live + "/meeting", owner, {"notes": "Written up later"})
    ordinary, _ = await opened(client, team, owner)
    await request(client, "PUT", ordinary + "/meeting", owner, {"notes": "x"}, 403)


async def test_last_time_is_offered_only_to_someone_who_may_see_it(client, db, owner):
    team, target, users, _ = await build(db, owner)
    left = await _record(db, team, first_name="Left")
    site = TeamLocation(team_id=team.id, name="EMA", location_type="other", created_at=NOW)
    db.add(site)
    await db.commit()
    await log(client, team, owner, place={"location_id": site.id}, attendees=[
        {"membership_id": target.id}, {"membership_id": left.id}])
    left.stage, left.historical_on, left.historical_disposition = "historical", date(2026, 2, 1), "left"
    await db.commit()
    path = f"/{team.id}/tag-boards/meeting-options"
    staff = await request(client, "GET", path, owner)
    assert staff["name"] == "Monthly" and staff["timezone"]
    assert (staff["last"]["ids"], staff["last"]["location_id"]) == ([target.id], site.id)
    assert staff["last"]["purposes"] == ["business_meeting"]
    assert left.id not in {person["membership_id"] for person in staff["people"]}
    assert (await request(client, "GET", path + "?name=%20MONTHLY", owner))["last"]["ids"] == [target.id]
    assert (await request(client, "GET", path + "?name=Other", owner))["last"] is None
    # Who came, and where, stays with staff and those who were there. Someone
    # who only starts a meeting types nobody in, so no roster comes with it.
    lent = await request(client, "GET", path, users["teammate"])
    assert lent["last"] is None and lent["people"] == [] and lent["name"] == "Monthly"
    lent = await request(client, "GET", path, users["member"])
    assert lent["last"]["location_id"] == site.id and lent["last"]["ids"] == [] and lent["people"] == []
    # Nor for an open or unlogged one they name. Its keeper gets the list.
    logged, _ = await log(client, team, owner)
    adding = f"{path}?board_id={logged.split('/')[-1]}"
    await request(client, "GET", adding, users["member"], status=403)
    assert target.id in {person["membership_id"] for person in (await request(client, "GET", adding, owner))["people"]}


# ========== "I WAS THERE" ==========

async def claim(client, path, user, status=201, **extra):
    return await request(client, "POST", path + "/claims", user, {"in_at": STARTS, "out_at": ENDS, **extra}, status)


async def month(db, team):
    activity, = await hours.load_activities(db, team.id, "America/New_York", date(2026, 1, 1), date(2026, 1, 31))
    return activity


async def test_claim_counts_for_nothing_until_the_keeper_confirms(client, db, owner):
    team, target, users, _ = await build(db, owner)
    member = users["member"]
    keeper_id = (await membership(db, team, owner)).id
    target.joined_on = date(2025, 1, 1)
    (await membership(db, team, owner)).joined_on = date(2025, 1, 1)
    await db.commit()
    path, board = await log(client, team, owner, attendees=[{"membership_id": keeper_id}])
    header = await request(client, "GET", path + "/header", member)
    assert header["actions"]["claim"] and header["my_claim"] is None
    # An hour of setting up beforehand, which would move the activity's start.
    mine = await claim(client, path, member, in_at="2026-01-08T23:00:00Z", travel_minutes=30, note="Set up chairs")
    assert mine["my_claim"]["status"] == "waiting" and mine["my_claim"]["travel_minutes"] == 30
    assert not mine["actions"]["claim"]
    # It opens nothing: the author still can't see the board's people.
    assert not mine["actions"]["see_people"]
    await request(client, "GET", path, member, status=403)
    await claim(client, path, member, 409)

    seen = await request(client, "GET", path, owner)
    assert (seen["attended_count"], seen["pending_count"], seen["in_count"]) == (1, 1, 0)
    row = next(row for row in seen["tags"] if row["membership_id"] == target.id)
    assert row["pending"] and row["actions"]["confirm"] and row["actions"]["edit"] and row["actions"]["void"]
    assert not row["actions"]["assisted_out"]
    assert {(e["kind"], e["channel"], e["recorded_by_id"]) for e in row["events"]} == {
        ("in", "self", member.id), ("out", "self", member.id)}
    activity = await month(db, team)
    assert [(p.person["membership_id"], p.minutes) for p in activity.people] == [(keeper_id, 120)]
    assert not activity.missing + activity.unresolved + activity.not_counted
    assert activity.started_at == at(STARTS)
    rows, _ = await exported(client, path, owner)
    assert len(rows) == 1
    sheet = await request(client, "POST", f"/{team.id}/tag-boards/sheet", owner, {"board_id": board["id"], "blank": False})
    assert len(sheet["rows"]) == 1
    options = await request(client, "GET", f"/{team.id}/tag-boards/sheet-options?name=Monthly", owner)
    assert options["last_ids"] == [keeper_id]
    assert (await request(client, "GET", f"/{team.id}/tag-boards/meeting-options", owner))["last"]["ids"] == [keeper_id]

    confirm = f"{path}/tags/{row['id']}/confirm"
    for user in (member, users["teammate"], users["unit_out"]):
        await request(client, "POST", confirm, user, {"version": 1}, 403)
    await request(client, "POST", confirm, owner, {"version": 7}, 409)
    done = await request(client, "POST", confirm, owner, {"version": 1})
    assert not done["pending"] and done["events"][-1]["kind"] == "confirmed"
    assert done["events"][-1]["recorded_by_id"] == owner.id
    await request(client, "POST", confirm, owner, {"version": 2}, 409)
    activity = await month(db, team)
    assert {(p.person["membership_id"], p.minutes, p.travel_minutes) for p in activity.people} == {
        (keeper_id, 120, 0), (target.id, 180, 30)}
    rows, _ = await exported(client, path, owner)
    assert [(r["Channel"], r["Presence minutes"], r["Travel minutes round trip"]) for r in rows] == [
        ("Self", "180", "30"), ("Paper", "120", "")]
    assert (await request(client, "GET", path, member))["my_claim"] is None


async def test_who_sees_and_answers_a_claim(client, db, owner):
    team, target, users, _ = await build(db, owner)
    watcher = await membership(db, team, users["teammate"])
    path, board = await log(client, team, owner, attendees=[{"membership_id": watcher.id}])
    await claim(client, path, users["member"], note="Private reason")
    # Someone who attended sees the board and not the unconfirmed entry.
    shown = await request(client, "GET", path, users["teammate"])
    assert [row["membership_id"] for row in shown["tags"]] == [watcher.id] and "pending_count" not in {
        key for key, value in shown.items() if value is not None}
    assert "Private reason" not in json.dumps(shown)
    # Its unit's manager can confirm it; another unit's can't see it.
    assert target.id not in await rows_by_member(client, path, users["unit_out"])
    row = (await rows_by_member(client, path, users["unit_in"]))[target.id]
    assert row["actions"]["confirm"]
    declined = await request(client, "POST", f"{path}/tags/{row['id']}/void", users["unit_in"],
                             {"channel": "in_person", "version": 1, "reason": "Was not there"})
    assert declined["voided_at"]
    await request(client, "POST", f"{path}/tags/{row['id']}/confirm", owner, {"version": 2}, 409)
    header = await request(client, "GET", path + "/header", users["member"])
    assert header["my_claim"]["status"] == "declined" and header["actions"]["claim"]
    assert not header["actions"]["see_people"]
    # They may send it again. Neither number is reused.
    await claim(client, path, users["member"])
    assert list(await db.scalars(select(TeamMemberTag.ordinal).where(
        TeamMemberTag.membership_id == target.id).order_by(TeamMemberTag.id))) == [1, 2]


async def test_claim_rules(client, db, owner):
    team, target, users, _ = await build(db, owner)
    member = users["member"]
    path, board = await opened(client, team, owner)
    await claim(client, path, member, 403)  # still open: tag in instead
    await request(client, "POST", path + "/close", owner, {})
    row = await db.get(TeamTagBoard, board["id"])
    row.opened_at, row.closed_at = at(STARTS), at(ENDS)
    await db.commit()
    for user in (None, users["stranger"], users["section_lead"], users["support"]):
        await claim(client, path, user, 403)
    for extra in ({"in_at": ENDS, "out_at": STARTS}, {"in_at": ENDS, "out_at": "2026-01-09T03:00:00Z"},
                  {"out_at": (now() + timedelta(days=1)).isoformat()}, {"in_at": None}):
        await claim(client, path, member, 422, **extra)
    # Any closed board takes one, not only a meeting.
    assert (await claim(client, path, member))["my_claim"]["status"] == "waiting"


async def test_unconfirmed_entry_goes_live_only_to_those_who_may_answer_it(client, db, owner, socket_db):  # noqa: F811
    team, target, users, _ = await build(db, owner)
    watcher = await membership(db, team, users["teammate"])
    path, board = await log(client, team, owner, attendees=[{"membership_id": watcher.id}])
    async with (socket(board["id"], owner) as (_, staff), socket(board["id"], users["teammate"]) as (_, attendee)):
        await claim(client, path, users["member"], note="Private reason")
        payload = message(staff, "member_tag_changed")
        assert payload["data"]["actions"]["confirm"] and payload["header"]["pending_count"] == 1
        payload = message(attendee, "tag_board_changed")
        assert "Private reason" not in json.dumps(payload) and payload["data"]["pending_count"] is None
        assert payload["data"]["my_claim"] is None and payload["data"]["attended_count"] == 1
    # A waiting entry opens no socket either.
    async with socket(board["id"], users["member"], denied=True):
        pass


async def test_everyone_out_tells_watchers_to_read_again(client, db, owner, socket_db):  # noqa: F811
    team, target, users, _ = await build(db, owner)
    path, board = await opened(client, team, owner, **MEETING)
    await tag_me(client, path, users["member"], target.id)
    async with socket(board["id"], users["member"]) as (_, frames):
        await request(client, "POST", path + "/everyone-out", owner, {})
        payload = message(frames, "tag_board_changed")
        assert payload["reload"] and not payload["data"]["actions"]["tag_out_attendees"] and not frames


async def test_retention_clears_a_meetings_place_and_keeps_its_notes(client, db, owner):
    team, target, users, _ = await build(db, owner)
    path, board = await log(client, team, owner, notes="Voted on dues", attendees=[{"membership_id": target.id}])
    before = await request(client, "GET", path, owner)
    # Kept for good unless the team sets a number of days
    await apply_retention(db, datetime(2047, 1, 1, tzinfo=timezone.utc))
    assert await request(client, "GET", path, owner) == before and before["place"]
    await setting(client, team, owner, "retention.tag_whereabouts_days", 90)
    await apply_retention(db, datetime(2027, 1, 1, tzinfo=timezone.utc))
    after = await request(client, "GET", path, owner)
    assert (after["place"], after["notes"], after["tags"][0]["place"]) == (None, "Voted on dues", None)
    assert await db.scalar(select(func.count()).select_from(TeamMemberTagEvent)) == 2


async def test_history_holds_counts_and_no_names(client, db, owner):
    team, target, users, _ = await build(db, owner)
    _, board = await log(client, team, owner, notes="Voted on dues", attendees=[{"membership_id": target.id}])
    entry = await db.scalar(select(TeamHistory).where(TeamHistory.action == "team.meeting_logged"))
    assert json.loads(entry.details) == {"board_id": board["id"], "people": 1, "kind": "meeting"}
    assert await db.scalar(select(TeamMemberProfile.id).where(TeamMemberProfile.membership_id == target.id))
