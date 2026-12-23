"""M1A-11: several activities open at once, what kind each is, one place per
person, and which meeting the tablets show. Synthetic teams only."""
import asyncio
import json

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app
from app.models import (
    TeamAsset, TeamAssetCustodyEvent, TeamHistory, TeamMemberTag, TeamMemberTagEvent, TeamTagBoard, User,
)
from app.teams import tag_boards as boards
from app.teams import tag_devices
from app.teams.members import now
from app.teams.service import create_team
from tests.test_teams_custom_fields import NOW, _record, build, call
from tests.test_teams_meetings import MEETING, membership, tag_me
from tests.test_teams_tag_board_live import message, socket, socket_db  # noqa: F401  (a fixture)
from tests.test_teams_tag_boards import MOBILE, change, opened, request, setting, start
from tests.test_teams_tag_devices import find, one, paired, tablet, tap

pytestmark = pytest.mark.asyncio


# ========== HELPERS ==========

async def another(client, team, user, *seen, **extra):
    """Start one more, having been shown these."""
    return await opened(client, team, user, seen_open_ids=[board["id"] for board in seen], **extra)


async def asked(client, path, user, mid, **extra):
    """Tag somebody who is elsewhere, and return the question."""
    detail = (await start(client, path, user, mid, status=409, **extra))["detail"]
    return detail["elsewhere"]


async def visits(db, **where):
    return (await db.scalars(select(TeamMemberTag).filter_by(**where).order_by(TeamMemberTag.id)
                             .execution_options(populate_existing=True))).all()


async def shown(client, path, user):
    return await request(client, "GET", path + "/header", user)


# ========== STARTING ==========

async def test_starting_shows_what_is_open_first(client, db, owner):
    team, target, users, _ = await build(db, owner)
    root = f"/{team.id}/tag-boards"
    _, drill = await opened(client, team, owner, name="Shelter drill", kind="drill")
    refused = (await request(client, "POST", root, users["member"], {"name": "Second"}, 409))["detail"]
    assert refused["open_activities"] == [{"id": drill["id"], "name": "Shelter drill", "kind": "drill"}]
    # An answer to an older question is not an answer to this one.
    await request(client, "POST", root, users["member"], {"name": "Second", "seen_open_ids": [9999]}, 409)
    _, second = await another(client, team, users["member"], drill, name="Second")
    # Only the one they had not seen.
    refused = (await request(client, "POST", root, owner, {"name": "Third", "seen_open_ids": [drill["id"]]}, 409))["detail"]
    assert [item["id"] for item in refused["open_activities"]] == [second["id"]]
    listing = await request(client, "GET", root, users["member"])
    assert {item["id"] for item in listing["boards"] if not item["closed_at"]} == {drill["id"], second["id"]}
    # A closed one is never asked about.
    for board in (drill, second):
        await request(client, "POST", f"{root}/{board['id']}/close", owner, {})
    await opened(client, team, owner)
    # Another team's is not either, nor told of.
    other = await create_team(db, owner, name="Other")
    await db.commit()
    await opened(client, other, owner)


@pytest.mark.parametrize("kind, purposes, minutes", [
    ("meeting", ["training"], 0), ("work_session", ["training"], 0), ("drill", ["exercise"], 60), ("activation", ["emergency"], 60)])
async def test_each_kind_starts_as_its_form_does(client, db, owner, kind, purposes, minutes):
    team, target, users, _ = await build(db, owner)
    meeting = kind in ("meeting", "work_session")
    extra = {"place": {"place_text": "Annex"}, "purposes": ["training"]} if meeting else {}
    path, board = await opened(client, team, owner, kind=kind, **extra)
    assert (board["kind"], board["is_meeting"], board["check_minutes"], board["purposes"]) == (kind, meeting, minutes, purposes)
    await start(client, path, owner, target.id)
    actions = (await shown(client, path, owner))["actions"]
    assert actions["everyone_out"] == actions["code"] == meeting and actions["edit_meeting"]
    if not meeting:
        await request(client, "POST", path + "/everyone-out", owner, {}, 403)
    # Closing is guarded whichever it is.
    await request(client, "POST", path + "/close", owner, {}, 409)
    opening = await db.scalar(select(TeamHistory).where(TeamHistory.action == "team.tag_board_opened"))
    assert json.loads(opening.details)["kind"] == kind


async def test_kinds_that_do_not_add_up(client, db, owner):
    team, *_ = await build(db, owner)
    root, place = f"/{team.id}/tag-boards", {"place_text": "Annex"}
    for bad in ({"kind": "event"}, {"kind": "meeting"}, {"kind": "drill", "place": place}, {"kind": "drill", "notes": "x"},
                {"kind": "drill", "is_meeting": True, "place": place}, {"purposes": ["training"]}, {"kind": "drill", "seen_open_ids": ["1"]}):
        await request(client, "POST", root, owner, {"name": "Bad", **bad}, 422)
    # What the app sent before there were kinds.
    _, older = await opened(client, team, owner, is_meeting=True, place=place)
    assert older["kind"] == "meeting"
    _, plain = await another(client, team, owner, older)
    assert plain["kind"] is None and not plain["purposes"] and not plain["actions"]["edit_meeting"]
    _, chosen = await another(client, team, owner, older, plain, kind="drill", purposes=["skywarn"])
    assert chosen["purposes"] == ["skywarn"]


# ========== CORRECTING THE KIND ==========

async def test_who_may_correct_the_kind(client, db, owner):
    team, target, users, _ = await build(db, owner)
    path, _ = await opened(client, team, users["member"], kind="drill")
    for user in (None, *(users[key] for key in ("teammate", "unit_in", "unit_out", "section_lead", "stranger", "support"))):
        await request(client, "PUT", path + "/kind", user, {"kind": "activation"}, 403)
    assert not (await shown(client, path, users["teammate"]))["actions"]["change_kind"]
    kinds = ("activation", "drill", "activation")
    for user, kind in zip((users["member"], users["roster_mgr"], owner), kinds):
        assert (await shown(client, path, user))["actions"]["change_kind"]
        assert (await request(client, "PUT", path + "/kind", user, {"kind": kind}))["kind"] == kind
    # After it closes too. Nothing is written for a kind it already is.
    await request(client, "POST", path + "/close", owner, {})
    assert (await request(client, "PUT", path + "/kind", owner, {"kind": "drill"}))["purposes"] == ["exercise"]
    await request(client, "PUT", path + "/kind", owner, {"kind": "drill"})
    history = await db.scalars(select(TeamHistory.details).where(TeamHistory.action == "team.activity_kind_changed"))
    assert [json.loads(row)["to"] for row in history] == [*kinds, "drill"]


async def test_the_line_between_a_meeting_and_a_drill(client, db, owner):
    team, target, users, _ = await build(db, owner)
    await setting(client, team, owner, "tag_board.check_minutes", 45)
    path, _ = await opened(client, team, owner, kind="drill")
    kind = path + "/kind"
    assert (await shown(client, path, owner))["actions"]["change_line"]
    await request(client, "PUT", kind, owner, {"kind": "meeting"}, 422)
    # A place belongs only to that change.
    await request(client, "PUT", kind, owner, {"kind": "activation", "place": {"place_text": "Annex"}}, 422)
    met = await request(client, "PUT", kind, owner, {"kind": "meeting", "place": {"place_text": "Annex"}})
    assert (met["is_meeting"], met["place"], met["check_minutes"], met["purposes"]) == (True, "Annex", 0, [])
    drill = await request(client, "PUT", kind, owner, {"kind": "drill"})
    assert (drill["is_meeting"], drill["place"], drill["check_minutes"], drill["purposes"]) == (False, None, 45, ["exercise"])
    # Purposes somebody chose survive a change on the same side.
    await request(client, "PUT", path + "/meeting", owner, {"purposes": ["skywarn"], "notes": None})
    assert (await request(client, "PUT", kind, owner, {"kind": "activation"}))["purposes"] == ["skywarn"]
    # Not once anyone is listed, even after they left. The same side still changes.
    row = await start(client, path, owner, target.id)
    row = await change(client, path, owner, row, "out")
    body = {"kind": "work_session", "place": {"place_text": "Annex"}}
    assert not (await shown(client, path, owner))["actions"]["change_line"]
    await request(client, "PUT", kind, owner, body, 409)
    await request(client, "PUT", kind, owner, {"kind": "drill"})
    # A visit struck out never happened.
    await request(client, "POST", f"{path}/tags/{row['id']}/void", owner,
                  {"version": row["version"], "channel": "phone", "reason": "Wrong person"})
    assert (await shown(client, path, owner))["actions"]["change_line"]
    await request(client, "PUT", kind, owner, body)
    await request(client, "POST", path + "/close", owner, {})
    await request(client, "PUT", kind, owner, {"kind": "drill"}, 409)
    await request(client, "PUT", kind, owner, {"kind": "meeting"})


# ========== ONE PLACE AT A TIME ==========

@pytest.fixture
async def two(client, db, owner):
    """A drill kept by the owner with the member in, and a meeting."""
    team, target, users, _ = await build(db, owner)
    drill, drill_board = await opened(client, team, owner, name="Shelter drill", kind="drill")
    meeting, meeting_board = await another(client, team, owner, drill_board, **MEETING)
    row = await start(client, drill, owner, target.id)
    return dict(team=team, target=target, users=users, drill=drill, meeting=meeting, row=row,
                boards=(drill_board, meeting_board))


async def test_moving_writes_both_or_neither(client, db, owner, two):
    member, mid = two["users"]["member"], two["target"].id
    before = await db.scalar(select(func.count()).select_from(TeamMemberTagEvent))
    detail = (await tag_me(client, two["meeting"], member, mid, 409))["detail"]
    # They are at the drill themselves, so they are told its name.
    question = detail["elsewhere"]
    assert (question["activity"], question["state"], question["held_equipment"]) == ("Shelter drill", "in", [])
    assert await db.scalar(select(func.count()).select_from(TeamMemberTagEvent)) == before
    row = await tag_me(client, two["meeting"], member, mid, moving_from=question["reference"])
    left, came = await visits(db, membership_id=mid)
    assert (left.state, came.state, row["id"]) == ("out", "in", came.id) and left.out_at == came.in_at
    out, = await db.scalars(select(TeamMemberTagEvent).where(
        TeamMemberTagEvent.member_tag_id == left.id, TeamMemberTagEvent.kind == "out"))
    came_in = await db.scalar(select(TeamMemberTagEvent).where(TeamMemberTagEvent.member_tag_id == came.id))
    assert out.note == boards.MOVED_NOTE and out.channel == came_in.channel == "self"
    assert out.recorded_by_id == came_in.recorded_by_id == member.id and out.at == came_in.at
    # Coming back is another visit there, with the same question.
    assert (await asked(client, two["drill"], owner, mid))["activity"] == "Monthly"


async def test_en_route_counts_as_being_there(client, db, owner, two):
    teammate = await membership(db, two["team"], two["users"]["teammate"])
    coming = await start(client, two["drill"], owner, teammate.id, kind="en_route")
    question = await asked(client, two["meeting"], owner, teammate.id, kind="en_route")
    assert question["state"] == "en_route"
    await start(client, two["meeting"], owner, teammate.id, kind="en_route", moving_from=question["reference"])
    left, came = await visits(db, membership_id=teammate.id)
    assert (left.id, left.state, left.in_at, came.state) == (coming["id"], "out", None, "en_route")
    # Arriving where they said they were going asks nothing.
    row, = [row for row in (await request(client, "GET", two["meeting"], owner))["tags"] if row["id"] == came.id]
    await change(client, two["meeting"], owner, row, "in")


async def test_a_yes_is_for_the_visit_it_was_shown(client, db, owner, two):
    mid, meeting, drill = two["target"].id, two["meeting"], two["drill"]
    first = await asked(client, meeting, owner, mid)
    # It changed: asked again, and the old yes stays no good.
    row = await change(client, drill, owner, two["row"], "moved", place={"place_text": "Hall B"})
    second = await asked(client, meeting, owner, mid, moving_from=first["reference"])
    assert second["reference"] != first["reference"]
    # A made-up one, one that is not even text the server could have made, and a yes for another activity.
    third, _ = await another(client, two["team"], owner, *two["boards"], name="Third")
    for reference in ("x", "\u00e9", (await asked(client, third, owner, mid))["reference"]):
        assert await asked(client, meeting, owner, mid, moving_from=reference) == second
    # They tagged out by themselves meanwhile: said, and nothing written until the next request.
    await change(client, drill, owner, row, "out")
    assert await asked(client, meeting, owner, mid, moving_from=second["reference"]) is None
    assert [visit.board_id for visit in await visits(db, membership_id=mid)] == [two["boards"][0]["id"]]
    await start(client, meeting, owner, mid)
    # Only a new tag moves anybody.
    row = (await request(client, "GET", meeting, owner))["tags"][0]
    await change(client, meeting, owner, row, "out", status=422, moving_from=second["reference"])


async def test_times_and_places_that_do_not_fit_write_nothing(client, db, owner, two):
    mid = two["target"].id
    question = await asked(client, two["meeting"], owner, mid)
    early = "2026-01-01T00:00:00Z"
    refused = await start(client, two["meeting"], owner, mid, moving_from=question["reference"], at=early, status=422)
    assert "tagged in at the other activity" in refused["detail"]
    visit, = await visits(db, membership_id=mid)
    assert visit.state == "in" and visit.version == 1


async def test_a_closed_activity_holds_nobody(client, db, owner, two):
    mid = two["target"].id
    question = await asked(client, two["meeting"], owner, mid)
    await request(client, "POST", two["drill"] + "/close", owner, {"acknowledged_membership_ids": [mid]})
    assert await asked(client, two["meeting"], owner, mid, moving_from=question["reference"]) is None
    await start(client, two["meeting"], owner, mid)
    # The tag left open there is untouched.
    left, came = await visits(db, membership_id=mid)
    assert left.open_at_close and left.state == "in" and came.state == "in"


async def test_the_recorder_learns_where_only_if_they_may_know(client, db, owner):
    """Any member may start an activity, which makes them its keeper. That
    must not turn it into a way to find out where people are."""
    team, target, users, _ = await build(db, owner)
    avery = await _record(db, team, first_name="Avery")
    db.add(TeamAsset(team_id=team.id, name="Radio 7", category="radio", held_by_membership_id=avery.id, created_at=NOW))
    await db.commit()
    secret, first = await opened(client, team, owner, name="Shelter secret")
    await start(client, secret, owner, avery.id)
    mine, second = await another(client, team, users["member"], first, name="Mine")
    refused = await start(client, mine, users["member"], avery.id, status=409)
    assert refused["detail"]["message"] == boards.STILL_ELSEWHERE and "secret" not in json.dumps(refused)
    question = refused["detail"]["elsewhere"]
    assert question["activity"] is None and question["state"] is None
    # The keeper of the other one, and staff, are told.
    ours, _ = await another(client, team, owner, first, second, name="Ours")
    known = await asked(client, ours, owner, avery.id)
    assert (known["activity"], known["state"]) == ("Shelter secret", "in")
    # Someone in at the shelter sees who is there, so they are told as well.
    await start(client, secret, owner, target.id)
    assert (await asked(client, mine, users["member"], avery.id))["activity"] == "Shelter secret"
    # They may still move the person, who is standing in front of them.
    await start(client, mine, users["member"], avery.id, moving_from=question["reference"])
    left, came = await visits(db, membership_id=avery.id)
    assert (left.state, came.state) == ("out", "in")


async def test_only_whoever_may_tag_them_in_here_may_move_them(client, db, owner, two):
    mid, meeting = two["target"].id, two["meeting"]
    question = await asked(client, meeting, owner, mid)
    for key in ("teammate", "stranger", "support", "section_lead"):
        await start(client, meeting, two["users"][key], mid, status=403)
        await start(client, meeting, two["users"][key], mid, moving_from=question["reference"], status=403)
    assert (await visits(db, membership_id=mid))[0].state == "in"
    await start(client, meeting, two["users"]["roster_mgr"], mid, moving_from=question["reference"])


async def test_moving_warns_about_equipment_and_returns_none_of_it(client, db, owner, two):
    mid = two["target"].id
    radio = TeamAsset(team_id=two["team"].id, name="Radio 7", category="radio", held_by_membership_id=mid, created_at=NOW)
    db.add(radio)
    await db.commit()
    question = await asked(client, two["meeting"], owner, mid)
    assert question["held_equipment"] == ["Radio 7"] and question["equipment_note"] == boards.EQUIPMENT_NOTE
    await start(client, two["meeting"], owner, mid, moving_from=question["reference"])
    await db.refresh(radio)
    assert radio.held_by_membership_id == mid
    assert await db.scalar(select(func.count()).select_from(TeamAssetCustodyEvent)) == 0


async def test_every_way_in_goes_through_the_one_check(client, db, owner, two):
    """new_visit is the only place an open tag is made, and it refuses by itself."""
    from fastapi import HTTPException
    meeting = await db.get(TeamTagBoard, two["boards"][1]["id"])
    with pytest.raises(HTTPException) as refused:
        await boards.new_visit(db, meeting, two["target"].id)
    assert refused.value.status_code == 409
    teammate = await membership(db, two["team"], two["users"]["teammate"])
    assert (await boards.new_visit(db, meeting, teammate.id)).ordinal == 1
    # A meeting typed in afterward is over, so it neither moves nor minds them.
    await request(client, "POST", f"/{two['team'].id}/tag-boards/meetings", owner, {
        "name": "Last month", "place": {"place_text": "Annex"}, "channel": "paper", "attendees": [{"membership_id": two["target"].id}],
        "starts_at": "2026-01-09T00:00:00Z", "ends_at": "2026-01-09T02:00:00Z"}, 201)
    assert [visit.state for visit in await visits(db, membership_id=two["target"].id)] == ["in", "out"]


# ========== THE TABLET ==========

async def test_a_tablet_never_moves_anyone(client, db, owner, two):
    avery = await _record(db, two["team"], first_name="Avery", last_name="Stone")
    await db.commit()
    key = await paired(client, two["team"], owner)
    await start(client, two["drill"], owner, avery.id)
    person = await one(client, key, "avery")
    # The search shows nothing of it, and the refusal does not say why.
    assert person["action"] == "in"
    assert await tap(client, key, person, 409) == {"detail": tag_devices.CANT_TAG}
    assert [visit.state for visit in await visits(db, membership_id=avery.id)] == ["in"]
    row = next(row for row in (await request(client, "GET", two["drill"], owner))["tags"] if row["membership_id"] == avery.id)
    await change(client, two["drill"], owner, row, "out")
    await tap(client, key, await one(client, key, "avery"))


async def test_choosing_the_meeting_on_the_tablets(client, db, owner):
    team, target, users, _ = await build(db, owner)
    await _record(db, team, first_name="Avery", last_name="Stone")
    await db.commit()
    key = await paired(client, team, owner)
    first, one_board = await opened(client, team, users["member"], **{**MEETING, "name": "First"})
    assert (await tablet(client, key))["meeting"]["name"] == "First"
    assert (await shown(client, first, users["member"]))["tablets"] is None
    second, two_board = await another(client, team, users["teammate"], one_board, **{**MEETING, "name": "Second"})
    drill, _ = await another(client, team, owner, one_board, two_board, name="Drill", kind="drill")
    # Nobody has said, so it serves neither.
    waiting = await tablet(client, key)
    assert waiting["choose"] and waiting["meeting"] is None
    assert (await find(client, key, "avery", 409)) == {"detail": tag_devices.SEVERAL_MEETINGS}
    # Each keeper, for their own meeting only, and whoever manages the tablets.
    assert (await shown(client, first, users["member"]))["tablets"] == "choose"
    assert (await shown(client, second, users["member"]))["tablets"] is None
    for user in (None, *(users[name] for name in ("teammate", "roster_mgr", "unit_in", "stranger", "support"))):
        await request(client, "POST", first + "/tablets", user, status=403)
    await request(client, "POST", first + "/tablets", users["member"])
    assert (await tablet(client, key))["meeting"]["name"] == "First"
    chosen = await one(client, key, "avery")
    await request(client, "POST", second + "/tablets", owner)
    assert (await tablet(client, key))["meeting"]["name"] == "Second"
    assert ((await shown(client, first, owner))["tablets"], (await shown(client, second, owner))["tablets"]) == ("elsewhere", "here")
    # A name found for the first is no good at the second.
    await tap(client, key, chosen, 409)
    await tap(client, key, await one(client, key, "avery"))
    listed = (await request(client, "GET", f"/{team.id}/tag-devices", owner))["meetings"]
    assert [(item["name"], item["shown"]) for item in listed] == [("First", False), ("Second", True)]
    # A drill is never on a tablet.
    await request(client, "POST", drill + "/tablets", owner, status=403)
    # Closing the chosen one clears the choice: with one left there is nothing to choose.
    await request(client, "POST", second + "/close", owner, {"acknowledged_membership_ids": [
        visit.membership_id for visit in await visits(db, board_id=two_board["id"])]})
    assert (await tablet(client, key))["meeting"]["name"] == "First"
    await another(client, team, owner, one_board, {"id": int(drill.split("/")[-1])}, **{**MEETING, "name": "Third"})
    assert (await tablet(client, key))["choose"]
    await request(client, "POST", second + "/tablets", owner, status=403)
    history = await db.scalars(select(TeamHistory.details).where(TeamHistory.action == "team.tag_device_meeting_chosen"))
    assert [json.loads(row)["board_id"] for row in history] == [one_board["id"], two_board["id"]]


async def test_no_tablet_means_nothing_to_choose(client, db, owner):
    team, *_ = await build(db, owner)
    _, first = await opened(client, team, owner, **MEETING)
    path, _ = await another(client, team, owner, first, **MEETING)
    assert (await shown(client, path, owner))["tablets"] is None
    await paired(client, team, owner)
    assert (await shown(client, path, owner))["tablets"] == "choose"


# ========== LIVE UPDATES ==========

async def test_both_boards_hear_of_a_move(client, db, owner, two, socket_db):  # noqa: F811
    drill, meeting = (board["id"] for board in two["boards"])
    mid = two["target"].id
    question = await asked(client, two["meeting"], owner, mid)
    async with socket(drill, owner) as (_, at_drill), socket(meeting, owner) as (_, at_meeting):
        await start(client, two["meeting"], owner, mid, moving_from=question["reference"])
        left, came = message(at_drill, "member_tag_changed"), message(at_meeting, "member_tag_changed")
        assert (left["data"]["state"], left["header"]["id"], left["header"]["in_count"]) == ("out", drill, 0)
        assert (came["data"]["state"], came["header"]["id"], came["header"]["in_count"]) == ("in", meeting, 1)
        assert not at_drill and not at_meeting


async def test_the_list_is_told_that_something_changed_and_nothing_else(client, db, owner, socket_db):  # noqa: F811
    team, target, users, _ = await build(db, owner)
    other = await create_team(db, owner, name="Other")
    await db.commit()
    for key in ("section_lead", "stranger", "support"):
        async with socket(f"team/{team.id}", users[key], denied=True):
            pass
    async with socket(f"team/{team.id}", denied=True), socket("team/9999", owner, denied=True):
        pass
    async with socket(f"team/{team.id}", users["teammate"]) as (_, frames), socket(f"team/{other.id}", owner) as (_, others):
        path, first = await opened(client, team, owner)
        assert message(frames, "tag_boards_changed").keys() == {"type", "timestamp"}
        _, second = await another(client, team, owner, first)
        await start(client, path, owner, target.id)
        await request(client, "POST", path + "/close", owner, {"acknowledged_membership_ids": [target.id]})
        await request(client, "POST", f"/{team.id}/tag-boards/meetings", owner, {
            "name": "Past", "place": {"place_text": "Annex"}, "channel": "paper", "attendees": [],
            "starts_at": "2026-01-09T00:00:00Z", "ends_at": "2026-01-09T02:00:00Z"}, 201)
        for _ in range(4):
            message(frames, "tag_boards_changed")
        assert not frames and not others
        # A refused change tells nobody.
        await request(client, "POST", path + "/close", owner, {}, 403)
        assert not frames


async def test_tablet_choice_reaches_the_other_meeting(client, db, owner, socket_db):  # noqa: F811
    team, *_ = await build(db, owner)
    await paired(client, team, owner)
    _, first = await opened(client, team, owner, **MEETING)
    async with socket(first["id"], owner) as (_, frames):
        path, _ = await another(client, team, owner, first, **MEETING)
        assert message(frames, "tag_board_changed")["data"]["tablets"] == "choose"
        await request(client, "POST", path + "/tablets", owner)
        assert message(frames, "tag_board_changed")["data"]["tablets"] == "elsewhere"
        await request(client, "POST", path + "/close", owner, {})
        assert message(frames, "tag_board_changed")["data"]["tablets"] is None


# ========== TWO REQUESTS AT ONCE ==========

@pytest.fixture
async def race(client, tmp_path):
    """Separate connections to a file, with production's autoflush setting."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'race.db'}")
    sessions = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)

    async def independent_db():
        async with sessions() as session:
            yield session

    original = app.dependency_overrides[get_db]
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with sessions() as session:
        user = User(email="race@example.com", callsign="KC1TEST", is_active=True)
        session.add(user)
        await session.flush()
        team = await create_team(session, user, name="Race")
        people = [await _record(session, team, first_name=f"Person{number}") for number in range(6)]
        await session.commit()
    app.dependency_overrides[get_db] = independent_db
    try:
        yield dict(client=client, sessions=sessions, user=user, team=team, people=[person.id for person in people])
    finally:
        app.dependency_overrides[get_db] = original
        await engine.dispose()


async def at_once(*requests, swap=False):
    """Results in the order given, whichever was sent first."""
    order = list(range(len(requests)))[::-1 if swap else 1]
    results = await asyncio.gather(*(requests[index] for index in order))
    return [results[order.index(index)] for index in range(len(requests))]


async def settled(race):
    """At most one open tag each across open activities, and no half of a move:
    every departure that says somebody moved has their arrival elsewhere at
    that moment."""
    async with race["sessions"]() as session:
        most = (await session.execute(select(func.count()).select_from(TeamMemberTag).join(TeamTagBoard).where(
            TeamTagBoard.closed_at.is_(None), TeamMemberTag.voided_at.is_(None), TeamMemberTag.state.in_(boards.OPEN_STATES))
            .group_by(TeamMemberTag.membership_id))).scalars().all()
        assert all(number == 1 for number in most)
        moved = (await session.execute(select(TeamMemberTag.membership_id, TeamMemberTag.board_id, TeamMemberTagEvent.at).join(
            TeamMemberTagEvent, TeamMemberTagEvent.member_tag_id == TeamMemberTag.id).where(
            TeamMemberTagEvent.note == boards.MOVED_NOTE))).all()
        for mid, board_id, moment in moved:
            assert await session.scalar(select(func.count()).select_from(TeamMemberTag).where(
                TeamMemberTag.membership_id == mid, TeamMemberTag.board_id != board_id, TeamMemberTag.in_at == moment)) == 1
        return len(moved)


def tag(race, path, mid, **extra):
    return call(race["client"], "POST", path + "/tags", race["user"], {
        "kind": "in", "channel": "radio", "membership_id": mid, "place": MOBILE, **extra})


async def test_race_two_starts(race):
    root = f"/{race['team'].id}/tag-boards"
    results = await asyncio.gather(*(call(race["client"], "POST", root, race["user"], {"name": "Drill night"}) for _ in range(4)))
    assert sorted(result.status_code for result in results) == [201, 409, 409, 409]
    made = next(result.json()["id"] for result in results if result.status_code == 201)
    for result in results:
        if result.status_code == 409:
            assert [item["id"] for item in result.json()["detail"]["open_activities"]] == [made]
    # Two people who were both shown it and both want another: the second is shown the first's.
    results = await asyncio.gather(*(call(race["client"], "POST", root, race["user"], {
        "name": name, "seen_open_ids": [made]}) for name in ("A", "B")))
    assert sorted(result.status_code for result in results) == [201, 409]


async def both_open(race):
    client, team, user = race["client"], race["team"], race["user"]
    first, board = await opened(client, team, user, name="First")
    second, _ = await another(client, team, user, board, name="Second")
    return first, second


async def test_race_one_person_at_two_activities(race):
    first, second = await both_open(race)
    for number, mid in enumerate(race["people"]):
        results = await at_once(tag(race, first, mid), tag(race, second, mid), swap=number % 2)
        assert sorted(result.status_code for result in results) == [200, 409]
        assert next(result for result in results if result.status_code == 409).json()["detail"]["elsewhere"]["activity"]
    assert await settled(race) == 0


async def test_race_a_move_and_a_tag_out(race):
    first, second = await both_open(race)
    client, user = race["client"], race["user"]
    for number, mid in enumerate(race["people"]):
        row = (await tag(race, first, mid)).json()
        question = (await tag(race, second, mid)).json()["detail"]["elsewhere"]
        move, out = await at_once(
            tag(race, second, mid, moving_from=question["reference"]),
            call(client, "POST", first + "/tags", user, {"kind": "out", "channel": "radio", "membership_id": mid,
                                                        "member_tag_id": row["id"], "version": row["version"]}), swap=number % 2)
        # Whichever came second finds the visit already ended.
        assert sorted((move.status_code, out.status_code)) == [200, 409], (move.text, out.text)
        if move.status_code == 409:
            assert move.json()["detail"]["elsewhere"] is None
    async with race["sessions"]() as session:
        assert await session.scalar(select(func.count()).select_from(TeamMemberTagEvent).where(
            TeamMemberTagEvent.kind == "out")) == len(race["people"])
    await settled(race)


async def test_race_a_move_and_the_first_one_closing(race):
    client, user, team = race["client"], race["user"], race["team"]
    keep, keep_board = await opened(client, team, user, name="Keep")
    for number, mid in enumerate(race["people"]):
        path, board = await another(client, team, user, keep_board, name=f"Closing {number}")
        await tag(race, path, mid)
        question = (await tag(race, keep, mid)).json()["detail"]["elsewhere"]
        move, close = await at_once(
            tag(race, keep, mid, moving_from=question["reference"]),
            call(client, "POST", path + "/close", user, {"acknowledged_membership_ids": [mid]}), swap=number % 2)
        # First the move: the close names somebody who has gone. First the close: they are no longer there.
        assert sorted((move.status_code, close.status_code)) == [200, 409], (move.text, close.text)
        async with race["sessions"]() as session:
            there = await session.scalar(select(TeamMemberTag).where(
                TeamMemberTag.board_id == board["id"], TeamMemberTag.membership_id == mid))
            assert (there.state, there.open_at_close) == (("out", False) if move.status_code == 200 else ("in", True))
        if close.status_code == 409:
            assert (await call(client, "POST", path + "/close", user, {})).status_code == 200
        else:
            assert move.json()["detail"]["elsewhere"] is None
    await settled(race)
