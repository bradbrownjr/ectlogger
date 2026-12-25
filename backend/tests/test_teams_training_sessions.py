"""Courses on a dated activity, and training credit from its visit ledger."""
import asyncio
from datetime import date

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError

from app.models import (
    TeamMemberTag, TeamPlannedActivity, TeamTagBoard, TeamTrainingCourse, TeamTrainingLevelRecord, TeamTrainingRecord, User,
)
from app.routers.teams_tag_boards import give_training_credit
from app.schemas import ActivityCreditInput
from app.teams import training as T
from app.teams.service import create_team
from tests.test_net_overlap import factory  # noqa: F401 (file database with separate sessions)
from tests.test_teams_custom_fields import NOW, _record, _user, build
from tests.test_teams_meetings import ENDS, STARTS, at, log, membership
from tests.test_teams_planned import begin, coming, fields_of, path_of, plan
from tests.test_teams_tag_boards import opened, request, setting

pytestmark = pytest.mark.asyncio

BUILTIN = {"course_key": "is-100"}
SESSION = {"courses": [BUILTIN], "trainer_organization": "County EMA"}


def award(*ids, courses=None):
    return {"courses": courses or [BUILTIN], "membership_ids": list(ids)}


async def credits(db, board_id):
    return (await db.scalars(select(TeamTrainingRecord).where(
        TeamTrainingRecord.session_board_id == board_id).order_by(TeamTrainingRecord.id))).all()


async def test_planning_courses_and_trainers(client, db, owner):
    team, member, users, _ = await build(db, owner)
    root = f"/{team.id}/tag-boards"
    own = await request(client, "POST", f"/{team.id}/training/courses", owner,
                        {"name": "Winlink practice"}, 201)
    task = await request(client, "POST", f"/{team.id}/training/courses", owner,
                         {"name": "Set up a station", "kind": "task"}, 201)
    await request(client, "POST", f"/{team.id}/training/requirements", owner, {"course_id": own["id"]}, 201)
    choices = await request(client, "GET", root + "/training-options", users["member"])
    assert choices["courses"][0]["course_id"] == own["id"]
    assert task["id"] not in [course["course_id"] for course in choices["courses"]]
    await request(client, "GET", root + "/training-options", users["stranger"], status=403)
    other = await create_team(db, users["stranger"], name="Elsewhere")
    await db.commit()
    other_member = await membership(db, other, users["stranger"])
    other_course = await request(client, "POST", f"/{other.id}/training/courses", users["stranger"],
                                 {"name": "Their course"}, 201)
    for bad in ({"courses": [{"course_id": task["id"]}]}, {"courses": [{"course_id": other_course["id"]}]},
                {"trainer_ids": [other_member.id]}):
        await plan(client, team, users["member"], status=422, purposes=["training"], training_session=bad)

    session = dict(SESSION, courses=[BUILTIN, {"course_id": own["id"]}], trainer_ids=[member.id])
    item = await plan(client, team, users["member"], purposes=["training"], repeat="weekly",
                      training_session=session)
    listed, = await coming(client, team, users["teammate"])
    assert listed["training_session"]["trainer_ids"] == [member.id]
    assert listed["training_session"]["trainer_organization"] == "County EMA"
    await request(client, "PUT", path_of(team, item), users["teammate"], fields_of(item, purposes=[]), 403)
    board = await begin(client, team, users["member"], item)
    assert board["training_session"] == item["training_session"]
    following, = await coming(client, team, users["member"])
    assert following["training_session"] == item["training_session"]
    cleared = await request(client, "PUT", path_of(team, following), users["member"], fields_of(following, purposes=[]))
    assert cleared["training_session"] is None
    assert (await db.get(TeamPlannedActivity, following["id"], populate_existing=True)).training_session is None
    edited = await request(client, "PUT", f"{root}/{board['id']}/meeting", users["member"], {"purposes": []})
    assert edited.get("training_session") is None
    await request(client, "GET", f"{root}/{board['id']}/training-credit", owner, status=403)


async def test_award_scope_confirmation_date_and_record(client, db, owner):
    team, member, users, _ = await build(db, owner)
    trainer = await membership(db, team, users["teammate"])
    later = await membership(db, team, users["unit_out"])
    await setting(client, team, owner, "timezone", "America/New_York")
    path, board = await log(client, team, owner, purposes=["training"],
                            training_session=dict(SESSION, trainer_ids=[trainer.id]),
                            attendees=[{"membership_id": member.id}])
    db.add_all([
        TeamMemberTag(board_id=board["id"], membership_id=member.id, ordinal=2, state="out", in_at=at(STARTS)),
        TeamMemberTag(board_id=board["id"], membership_id=later.id, ordinal=1, state="out",
                      in_at=at(STARTS), out_at=at(ENDS), pending=True),
        TeamMemberTag(board_id=board["id"], membership_id=later.id, ordinal=2, state="out",
                      in_at=at(STARTS), voided_at=NOW),
        TeamMemberTag(board_id=board["id"], membership_id=later.id, ordinal=3, state="en_route", en_route_at=at(STARTS)),
    ])
    T.add_record(db, member, ("key", "is-100"), {"completed_on": date(2026, 1, 8)}, status="checked", actor=owner)
    await db.commit()
    route = path + "/training-credit"
    assert not (await request(client, "GET", path + "/header", users["member"]))["actions"]["give_training_credit"]
    await request(client, "GET", route, users["member"], status=403)
    scoped = await request(client, "GET", route, users["unit_in"])
    assert [person["membership_id"] for person in scoped["people"]] == [member.id]
    options = await request(client, "GET", route, owner)
    assert {p["membership_id"]: (p["confirmed"], p["taught"]) for p in options["people"]} == {
        member.id: (True, False), trainer.id: (True, True), later.id: (False, False),
    }
    forbidden = await request(client, "POST", route, users["unit_in"], award(member.id, trainer.id), 403)
    assert "may_manage_training_records" in forbidden["detail"]
    await request(client, "POST", route, owner, award(member.id, later.id), 422)
    await request(client, "POST", route, owner, award(member.id, courses=[{"course_key": "is-200"}]), 422)
    assert not await credits(db, board["id"])
    granted = await request(client, "POST", route, users["unit_in"], award(member.id))
    assert granted["count"] == 1
    final = await request(client, "POST", route, owner, award(member.id, trainer.id))
    assert final["count"] == 2
    assert await request(client, "POST", route, owner, award(member.id, trainer.id)) == final
    rows = await credits(db, board["id"])
    assert {(r.membership_id, r.session_taught) for r in rows} == {(member.id, False), (trainer.id, True)}
    assert all(r.status == "checked" and r.completed_on == date(2026, 1, 8) and r.note is None for r in rows)
    assert await db.scalar(select(func.count()).select_from(TeamTrainingRecord)) == 3
    assert await db.scalar(select(func.count()).select_from(TeamTrainingLevelRecord)) == 0

    record_path = f"/{team.id}/members/{member.id}/training"
    records = (await request(client, "GET", record_path, users["member"]))["records"]
    assert records[0]["session"] == {"name": "Monthly", "date": "2026-01-08", "taught": False, "board_id": board["id"]}
    assert "session" not in records[1]
    support = (await request(client, "GET", record_path, users["support"]))["records"][0]["session"]
    assert support["name"] == "Monthly" and support["board_id"] is None
    summary = (await request(client, "GET", path + "/header", users["unit_out"]))["training_credit"]
    assert summary == {"count": 2, "people": []}
    own = await request(client, "GET", f"/{team.id}/me/export.json", users["member"])
    assert own["training_records"][-1]["session"]["name"] == "Monthly"
    assert T.imported_session(T.export_text(rows[0], None, date.today()))["session_date"] == date(2026, 1, 8)


@pytest.mark.parametrize("remove", [True, False])
async def test_last_arrival_void_is_one_transaction(client, db, owner, remove):
    team, member, users, _ = await build(db, owner)
    path, board = await log(client, team, owner, purposes=["training"], training_session=SESSION,
                            attendees=[{"membership_id": member.id}])
    another = TeamMemberTag(board_id=board["id"], membership_id=member.id, ordinal=2, state="out", in_at=at(STARTS))
    db.add(another)
    await db.commit()
    await request(client, "POST", path + "/training-credit", owner, award(member.id))
    visits = (await request(client, "GET", path, owner))["tags"]
    first, last = [f"{path}/tags/{row['id']}" for row in visits]
    payload = {"version": 1, "reason": "Wrong entry", "channel": "in_person"}
    assert (await request(client, "GET", first + "/after-void", owner)).get("training_credit") is None
    await request(client, "POST", first + "/void", owner, payload)
    preview = await request(client, "GET", last + "/after-void", owner)
    assert preview["training_credit"]["may_remove"] and len(preview["training_credit"]["courses"]) == 1
    await request(client, "POST", last + "/void", owner, payload, 409)
    assert (await db.get(TeamMemberTag, another.id, populate_existing=True)).voided_at is None
    assert len(await credits(db, board["id"])) == 1
    await request(client, "POST", last + "/void", owner, dict(payload, remove_training_credit=remove))
    assert len(await credits(db, board["id"])) == (0 if remove else 1)


async def test_void_by_keeper_without_training_permission(client, db, owner):
    team, member, users, _ = await build(db, owner)
    path, board = await opened(client, team, users["teammate"], kind="meeting", place={"place_text": "Hall"},
                               purposes=["training"], training_session=SESSION)
    visit = await request(client, "POST", path + "/tags", users["teammate"],
                          {"membership_id": member.id, "kind": "in", "channel": "in_person"})
    await request(client, "POST", path + "/training-credit", owner, award(member.id))
    visit_path = f"{path}/tags/{visit['id']}"
    preview = await request(client, "GET", visit_path + "/after-void", users["teammate"])
    assert preview["training_credit"] == {"count": 1, "courses": [], "may_remove": False}
    payload = {"version": 1, "reason": "Duplicate sign-in", "channel": "in_person"}
    await request(client, "POST", visit_path + "/void", users["teammate"], dict(payload, remove_training_credit=True), 403)
    await request(client, "POST", visit_path + "/void", users["teammate"], payload)
    assert len(await credits(db, board["id"])) == 1


async def test_query_count_stays_flat(client, db, engine, owner):
    team, member, users, _ = await build(db, owner)
    await plan(client, team, owner, purposes=["training"], training_session=dict(SESSION, trainer_ids=[member.id]))
    path, board = await log(client, team, owner, purposes=["training"], training_session=SESSION,
                            attendees=[{"membership_id": member.id}])
    team_id, board_id = team.id, board["id"]

    async def queries(method, route):
        statements = []

        def count(_conn, _cursor, statement, *_rest):
            statements.append(statement)

        event.listen(engine.sync_engine, "before_cursor_execute", count)
        try:
            await request(client, method, route, owner)
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", count)
        return len(statements)

    plans = f"/{team_id}/planned-activities"
    dialog = path + "/training-credit"
    before = await queries("GET", plans), await queries("GET", dialog)
    for i in range(10):
        await plan(client, team, owner, name=f"Training {i}", purposes=["training"],
                   training_session=dict(SESSION, trainer_ids=[member.id]))
        trainee = await membership(db, team, users["teammate"]) if i == 0 else await membership(
            db, team, users["unit_in"])
        db.add(TeamMemberTag(board_id=board_id, membership_id=trainee.id, ordinal=i+2, state="out", in_at=at(STARTS)))
    await db.commit()
    assert (await queries("GET", plans), await queries("GET", dialog)) == before


@pytest.mark.parametrize("own", [False, True])
async def test_double_press_in_independent_sessions(factory, own):
    async with factory() as db:
        leader = await _user(db, "roster_mgr")
        other = await _user(db, "teammate")
        team = await create_team(db, leader, name="Training")
        await _record(db, team, other, grants=[("roster_manager", None)])
        member = await membership(db, team, leader)
        if own:
            course = TeamTrainingCourse(team_id=team.id, name="Winlink practice", created_at=NOW, created_by_id=leader.id)
            db.add(course)
            await db.flush()
        ref = {"course_id": course.id} if own else BUILTIN
        board = TeamTagBoard(team_id=team.id, name="Session", opened_at=NOW, keeper_id=leader.id, purposes=["training"],
                             training_session={"courses": [ref], "trainer_ids": []})
        db.add(board)
        await db.flush()
        db.add(TeamMemberTag(board_id=board.id, membership_id=member.id, ordinal=1, state="in", in_at=NOW))
        await db.commit()
        team_id, board_id, member_id, leader_id = team.id, board.id, member.id, leader.id

    async def press(user_id):
        async with factory() as session:
            user = await session.get(User, user_id)
            return await give_training_credit(team_id, board_id, ActivityCreditInput(**award(member_id, courses=[ref])),
                                              session, user)

    left, right = await asyncio.gather(press(leader_id), press(other.id))
    assert left == right and right["count"] == 1
    async with factory() as db:
        assert len(await credits(db, board_id)) == 1
        db.add(TeamTrainingRecord(membership_id=member_id, session_board_id=board_id, created_at=NOW, **ref))
        with pytest.raises(IntegrityError):
            await db.flush()
        await db.rollback()


async def test_imported_board_reversal_and_member_training_purge(client, db, owner):
    from app.teams.retention import delete_training
    from tests.test_teams_import import commit
    from tests.test_teams_import_gate import keyed, reverse
    from tests.test_teams_import_past_activities import BASE, file, preview

    team = await create_team(db, owner, name="County")
    attendee = await keyed(db, team, "example-001", first_name="Alex", callsign="N0AAA")
    attendee.joined_on = date(2024, 1, 1)
    await db.commit()
    draft = await preview(client, team, owner, file(BASE))
    batch = await commit(client, team, owner, draft)
    board = await db.scalar(select(TeamTagBoard).where(TeamTagBoard.team_id == team.id))
    board_id = board.id
    path = f"/{team.id}/tag-boards/{board_id}"
    await request(client, "PUT", path + "/meeting", owner, {"purposes": board.purposes, "training_session": SESSION})
    await request(client, "POST", path + "/training-credit", owner, award(attendee.id))
    undone = await reverse(client, team, owner, batch["id"], batch["version"])
    assert undone["counts"]["reversal"]["reversed"] == 1
    assert await db.scalar(select(TeamTagBoard.id).where(TeamTagBoard.id == board_id)) is None
    held = (await db.scalars(select(TeamTrainingRecord).where(TeamTrainingRecord.membership_id == attendee.id))).one()
    assert held.session_board_id is None and held.session_name == BASE["Activity name"]
    counts, _ = await delete_training(db, attendee, owner)
    await db.commit()
    assert counts["records"] == 1


async def test_roster_import_keeps_the_session_description(client, db, owner):
    from tests.test_teams_import import commit, csv_bytes, mapped, rows_of
    from tests.test_teams_training_io import choose

    team = await create_team(db, owner, name="County")
    await db.commit()
    await choose(client, team, owner)
    value = "2024-02-10 (Taught at Training night, 2024-02-10)"
    data = csv_bytes("First,IS-100", f'Alex,"{value}"')
    draft = await mapped(client, team, owner, data, {"First": "first_name", "IS-100": "training:is-100"})
    preview, = await rows_of(client, team, owner, draft["id"])
    assert any(item["new"] == value for item in preview["items"])
    await commit(client, team, owner, draft)
    record = (await db.scalars(select(TeamTrainingRecord))).one()
    assert (record.completed_on, record.status, record.session_board_id) == (date(2024, 2, 10), "reported", None)
    assert T.export_text(record, None, date.today()) == value


async def test_section_page_and_feed_keep_their_existing_fields(client, db, owner):
    from datetime import timedelta

    from app.models import Team
    from app.services.section_calendar import section_entries, section_ical
    from tests.test_teams_planned import soon

    team, _, users, _ = await build(db, owner)
    times = soon()
    await plan(client, team, owner, purposes=["training"], training_session=SESSION,
               on_section_calendar=True, **times)
    section = await db.scalar(select(Team).where(Team.kind == "section"))
    start = at(times["starts_at"])
    entries = await section_entries(db, section, start, start + timedelta(days=1), NOW, viewer=users["section_lead"])
    assert len(entries) == 1
    fields = entries[0].page_fields()
    assert set(fields) == {"team", "name", "kind", "start", "end", "cancelled"}
    feed = section_ical(section, entries, NOW)
    assert "SUMMARY:Monthly" in feed and "IS-100" not in feed and "County EMA" not in feed
