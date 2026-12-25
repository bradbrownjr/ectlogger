"""Synthetic attendance files exercised through the import and activity APIs."""
import csv
import io
import json
from datetime import date, datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import event, select

from app.database import Base
from app.models import (
    Net, TeamActivityFile, TeamExternalKey, TeamHistory, TeamMemberInvite, TeamMembership, TeamMemberTag,
    TeamMemberTagEvent, TeamMonthlySubmission, TeamPolicySetting, TeamSectionCounty, TeamSectionMeetingCounty, TeamTagBoard,
)
from app.main import manager, tag_board_manager, tag_list_manager
from app.teams.imports import past_activities as P
from app.teams.retention import apply_retention
from tests.test_teams_import import call, commit, make_team, make_user, rows_of, upload
from tests.test_teams_import_assets import csv_rows
from tests.test_teams_import_gate import NS, client, count, decide, keyed, no_mail, reverse  # noqa: F401
from tests.test_teams_hours import use_zone
from tests.test_teams_meetings import log
from tests.test_teams_tag_boards import setting as set_policy
from tests.test_teams_tag_exports import exported

pytestmark = pytest.mark.asyncio
KIND = "past_activities"
MONTH = "2025-04"
BASE = {"Activity key": "001", "Activity name": "Night drill", "Kind": "Drill", "Date": "2025-04-30",
        "Start": "23:00", "End": "01:00", "Place": "Example hall", "Purposes": "Exercise; Training",
        "Member key": "example-001", "Note": "Example log"}
COUNTS = (TeamTagBoard, TeamMemberTag, TeamMemberTagEvent, TeamExternalKey, TeamMembership, TeamMemberInvite, Net)


@pytest_asyncio.fixture
async def world(db):
    owner = await make_user(db, "past-owner")
    team = await make_team(db, owner)
    first = await keyed(db, team, "example-001", first_name="Alex", callsign="N0AAAA")
    second = await keyed(db, team, "example-002", first_name="Sam", callsign="N0BBBB")
    for member in (first, second):
        member.joined_on = date(2024, 1, 1)
        member.created_at = member.stage_changed_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    await use_zone(db, team)
    await db.commit()
    return team, owner, first, second


def file(*rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=[t.label for t in P.TARGETS.values() if t.kind != "ignore"])
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode()


async def preview(client, team, user, data, namespace=NS):
    response = await upload(client, team, user, data, kind=KIND, namespace=namespace)
    assert response.status_code == 201, response.text
    draft = response.json()
    response = await call(client, "PUT", f"/{team.id}/imports/{draft['id']}/mapping", user,
                          {**draft["suggested_mapping"], "version": draft["version"]})
    assert response.status_code == 200, response.text
    return response.json()


async def get_counts(db):
    return [await count(db, model) for model in COUNTS]


async def test_templates_example_and_formula_guards(client, db, world):
    team, owner, *_ = world
    root = f"/{team.id}/imports"
    for example in (False, True):
        response = await call(client, "GET", root + "/template.csv", owner, params={"kind": KIND, "example": example})
        template = csv_rows(response)
        assert template[0] == ["# ectlogger-teams-template past_activities v1"]
        assert template[1] == list(BASE)[:8] + ["Member key", "Callsign", "Time in", "Time out", "Travel minutes", "Note"]
        draft = await preview(client, team, owner, response.content)
        assert draft["counts"] == ({"rows": 3, "create": 3} if example else {"rows": 0})
        assert draft["timezone"] == "America/New_York"
    assert (await commit(client, team, owner, draft))["counts"] == {"rows": 3, "created": 3}
    formula = await preview(client, team, owner, file({**BASE, "Activity name": "=1+1", "Activity key": "+001"}))
    await commit(client, team, owner, formula)
    keys = csv_rows(await call(client, "GET", root + "/reference-keys.csv", owner, params={"kind": KIND, "namespace": NS}))
    assert ["'+001", "'=1+1", "Drill", "2025-04-30", "23:00"] in keys
    invalid = await preview(client, team, owner, file({**BASE, "Activity name": "=1+1", "Member key": "@missing"}))
    problems = csv_rows(await call(client, "GET", root + f"/{invalid['id']}/corrections.csv", owner))
    assert "'=1+1" in problems[1] and "'@missing" in problems[1]


async def test_grouped_writes_no_outreach_history_and_reversal(client, db, world, monkeypatch):
    team, owner, first, second = world
    before = await get_counts(db)
    sent = no_mail(monkeypatch)
    notified = []

    async def broadcast(*args, **kwargs):
        notified.append(args)

    for connection in (manager, tag_list_manager, tag_board_manager):
        monkeypatch.setattr(connection, "broadcast", broadcast)
    data = file(BASE, {"Activity key": "001", "Callsign": "n0bbbb", "Time in": "00:15", "Travel minutes": "25"},
                {"Activity key": "001", "Member key": "missing"})
    draft = await preview(client, team, owner, data)
    assert draft["counts"] == {"rows": 3, "create": 2, "error": 1}
    rows = await rows_of(client, team, owner, draft["id"])
    assert "Matched by callsign" in str(rows[1]["messages"])
    assert "2 people from this file" in str(rows[2]["messages"])
    assert rows[1]["membership_id"] == second.id
    shown = {item["field"]: item["new"] for item in rows[1]["items"]}
    assert [shown[f] for f in ("start", "end", "in_at", "out_at")] == ["23:00", "01:00", "2025-05-01 00:15", "2025-05-01 01:00"]
    batch = await commit(client, team, owner, draft)
    assert batch["counts"] == {"rows": 3, "created": 2, "error": 1} and batch["reconciled"]
    board = await db.scalar(select(TeamTagBoard))
    assert (board.opened_at.isoformat(), board.closed_at.isoformat()) == (
        "2025-05-01T03:00:00+00:00", "2025-05-01T05:00:00+00:00")
    assert (board.kind, board.notes, board.check_minutes, board.net_id) == ("drill", "Example log", 0, None)
    listing = await call(client, "GET", f"/{team.id}/tag-boards", owner)
    assert listing.status_code == 200 and "Night drill" in listing.text
    entries = list(await db.scalars(select(TeamMemberTag).order_by(TeamMemberTag.membership_id)))
    assert [(v.membership_id, v.state, v.travel_minutes) for v in entries] == [(first.id, "out", None), (second.id, "out", 25)]
    assert entries[1].in_at.isoformat() == "2025-05-01T04:15:00+00:00"
    assert await get_counts(db) == [1, 2, 4, before[3] + 1, *before[4:]]
    assert sent == notified == []
    history = list(await db.scalars(select(TeamHistory).where(TeamHistory.action.in_(("import.committed", "team.meeting_logged")))))
    entry, = history
    assert entry.action == "import.committed" and entry.membership_id is None
    assert json.loads(entry.details) == {"batch_id": batch["id"], "kind": KIND, "counts": batch["counts"]}
    assert "Alex" not in entry.details and "Night drill" not in entry.details
    undone = await reverse(client, team, owner, batch["id"], batch["version"])
    assert undone["counts"]["reversal"] == {"reversed": 2, "kept": 0}
    assert await get_counts(db) == before


async def test_activity_disagreements_invalid_times_and_no_empty_board(client, db, world):
    team, owner, *_ = world
    cases = [
        {**BASE, "Activity key": "conflict"}, {"Activity key": "conflict", "Activity name": "Other", "Member key": "example-002"},
        {**BASE, "Activity key": "date", "Date": ""}, {**BASE, "Activity key": "start", "Start": "noon"},
        {**BASE, "Activity key": "end", "End": ""}, {**BASE, "Activity key": "future", "Date": "2099-01-01"},
        {**BASE, "Activity key": "spring", "Date": "2025-03-09", "Start": "02:15", "End": "03:00"},
        {**BASE, "Activity key": "duration", "End": "23:00"}, {**BASE, "Activity key": "kind", "Kind": "Concert"},
        {**BASE, "Activity key": "purpose", "Purposes": "Exercise; Unknown"}, {**BASE, "Activity key": ""},
        {**BASE, "Activity key": "travel", "Travel minutes": "-1"}, {**BASE, "Activity key": "toofar", "Time out": "22:00"},
        {**BASE, "Activity key": "out", "Time in": "04:30", "Time out": "05:00"},
        {**BASE, "Activity key": "control", "Place": "", "Kind": "Work session"},
    ]
    draft = await preview(client, team, owner, file(*cases))
    rows = await rows_of(client, team, owner, draft["id"])
    assert draft["counts"] == {"rows": len(cases), "create": 1, "error": len(cases) - 1}
    assert all("Rows 2 and 3" in str(row["messages"]) for row in rows[:2])
    assert (await commit(client, team, owner, draft))["counts"]["created"] == 1
    board = await db.scalar(select(TeamTagBoard))
    assert board.place_text is None and board.kind == "work_session"


async def test_ambiguity_key_priority_forbidden_stage_and_repeat_visits(client, db, world):
    team, owner, first, _ = world
    await keyed(db, team, "inactive", callsign="N0BBBB", stage="interested")
    data = file({**BASE, "Time out": "23:45"},
                {"Activity key": "001", "Member key": "example-001", "Time in": "23:45"},
                {"Activity key": "001", "Callsign": "N0BBBB"},
                {"Activity key": "001", "Member key": "inactive"},
                {"Activity key": "001", "Member key": "absent", "Callsign": "N0AAAA"},
                {"Activity key": "001", "Callsign": "Alex"})
    draft = await preview(client, team, owner, data)
    assert draft["counts"] == {"rows": 6, "create": 2, "error": 4}
    batch = await commit(client, team, owner, draft)
    assert list(await db.scalars(select(TeamMemberTag.ordinal).where(TeamMemberTag.membership_id == first.id)
                                 .order_by(TeamMemberTag.ordinal))) == [1, 2]
    repeat = await preview(client, team, owner, data)
    assert repeat["counts"] == {"rows": 6, "unchanged": 2, "error": 4}
    assert (await commit(client, team, owner, repeat))["counts"]["unchanged"] == 2
    await reverse(client, team, owner, batch["id"], batch["version"])
    overlap = await preview(client, team, owner, file(BASE, {"Activity key": "001", "Member key": "example-001",
                                                            "Time in": "23:45"}))
    assert overlap["counts"] == {"rows": 2, "error": 2}


async def test_repeat_addition_changes_and_reversal_order(client, db, world):
    team, owner, _, second = world
    start = await preview(client, team, owner, file(BASE))
    first_batch = await commit(client, team, owner, start)
    changed = await preview(client, team, owner, file({**BASE, "Place": "Other room"},
                                                      {**BASE, "Activity key": "002", "Member key": "example-002"}))
    assert changed["counts"] == {"rows": 2, "error": 1, "create": 1}
    change, *_ = await rows_of(client, team, owner, changed["id"])
    assert P.CORRECT in str(change["messages"])
    changed = await preview(client, team, owner, file({**BASE, "Travel minutes": "31"}))
    assert changed["counts"]["error"] == 1
    extra = await preview(client, team, owner, file({**BASE, "Member key": "example-002"}))
    assert extra["counts"]["update"] == 1
    extra_batch = await commit(client, team, owner, extra)
    assert extra_batch["counts"]["updated"] == 1
    assert await count(db, TeamTagBoard) == 1 and await count(db, TeamMemberTag) == 2
    assert (await reverse(client, team, owner, extra_batch["id"], extra_batch["version"]))["counts"]["reversal"] == {
        "reversed": 1, "kept": 0}
    assert await count(db, TeamMemberTag, TeamMemberTag.membership_id == second.id) == 0
    assert (await reverse(client, team, owner, first_batch["id"], first_batch["version"]))["counts"]["reversal"] == {
        "reversed": 1, "kept": 0}


async def hand_log(client, team, owner, attendee, **fields):
    return await log(client, team, owner, name="Night drill", kind="drill", place={"place_text": "Example hall"},
                     purposes=["exercise", "training"], notes="Example log",
                     starts_at="2025-05-01T03:00:00Z", ends_at="2025-05-01T05:00:00Z",
                     attendees=[{"membership_id": attendee.id}], **fields)


async def test_unkeyed_duplicate_review_and_commit_revalidation(client, db, world):
    team, owner, first, _ = world
    stale = await preview(client, team, owner, file(BASE))
    await hand_log(client, team, owner, first)
    assert (await commit(client, team, owner, stale))["counts"]["conflict"] == 1
    data = file({**BASE, "Activity name": "NIGHT DRILL"},
                {"Activity key": "001", "Member key": "example-002"},
                {**BASE, "Activity key": "002", "Activity name": "Second event"})
    draft = await preview(client, team, owner, data)
    assert draft["counts"] == {"rows": 3, "review": 2, "create": 1}
    batch = await commit(client, team, owner, draft)
    assert batch["counts"]["skipped"] == 2 and batch["counts"]["created"] == 1
    draft = await preview(client, team, owner, data)
    row = (await rows_of(client, team, owner, draft["id"]))[0]
    assert row["duplicate_activity"]
    draft["version"] = await decide(client, team, owner, draft["id"], row["id"], draft["version"], "accept")
    assert (await commit(client, team, owner, draft))["counts"] == {"rows": 3, "created": 2, "unchanged": 1}
    assert await count(db, TeamTagBoard) == 3 and await count(db, TeamMemberTag) == 4


async def test_same_activity_under_another_source_name_is_held(client, db, world):
    team, owner, *_ = world
    await commit(client, team, owner, await preview(client, team, owner, file(BASE)))
    row = {**BASE, "Member key": "", "Callsign": "N0AAAA"}
    held = await preview(client, team, owner, file(row), namespace="Another spreadsheet")
    assert held["counts"] == {"rows": 1, "review": 1}
    assert (await commit(client, team, owner, held))["counts"]["skipped"] == 1
    assert await count(db, TeamTagBoard) == 1
    later = await preview(client, team, owner, file({**row, "Date": "2025-04-29"}), namespace="Another spreadsheet")
    assert later["counts"] == {"rows": 1, "create": 1}


async def test_retention_clearing_places_is_not_a_change(client, db, world):
    team, owner, *_ = world
    await set_policy(client, team, owner, "retention.tag_whereabouts_days", 90)
    batch = await commit(client, team, owner, await preview(client, team, owner, file(BASE)))
    draft = await preview(client, team, owner, file({**BASE, "Member key": "example-002"}))
    assert await db.scalar(select(TeamTagBoard.place_text)) == "Example hall"
    await apply_retention(db)
    await db.commit()
    assert await db.scalar(select(TeamTagBoard.place_text)) is None
    assert (await preview(client, team, owner, file(BASE)))["counts"] == {"rows": 1, "unchanged": 1}
    extra = await commit(client, team, owner, draft)
    assert extra["counts"] == {"rows": 1, "updated": 1}
    for done in (extra, batch):
        undone = await reverse(client, team, owner, done["id"], done["version"])
        assert undone["counts"]["reversal"] == {"reversed": 1, "kept": 0}
    assert await count(db, TeamTagBoard) == 0


async def test_timezone_change_requires_another_preview(client, db, world):
    team, owner, *_ = world
    draft = await preview(client, team, owner, file(BASE))
    setting = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == "timezone"))
    setting.value = '"UTC"'
    await db.commit()
    assert (await commit(client, team, owner, draft))["counts"] == {"rows": 1, "conflict": 1}
    control = await preview(client, team, owner, file(BASE))
    assert control["timezone"] == "UTC"
    assert (await commit(client, team, owner, control))["counts"] == {"rows": 1, "created": 1}


async def test_preview_lists_submitted_months_when_an_early_arrival_moves_an_activity(client, db, world):
    team, owner, *_ = world
    activity = {**BASE, "Date": "2025-05-01", "Start": "00:15", "End": "01:15"}
    first = await preview(client, team, owner, file(activity))
    await commit(client, team, owner, first)
    for month in ("2025-04", "2025-05"):
        path = f"/{team.id}/monthly-report"
        report = (await call(client, "GET", path, owner, params={"month": month})).json()
        submitted = await call(client, "POST", path + "/submit", owner,
                               {"fingerprint": report["fingerprint"], "confirmed_attention": report["attention_count"]},
                               params={"month": month})
        assert submitted.status_code == 200, submitted.text
    earlier = await preview(client, team, owner, file({**activity, "Member key": "example-002", "Time in": "23:45"}))
    assert earlier["submitted_months"] == ["2025-04", "2025-05"]
    assert (await commit(client, team, owner, earlier))["counts"]["updated"] == 1
    for month in earlier["submitted_months"]:
        report = (await call(client, "GET", path, owner, params={"month": month})).json()
        assert report["changed"]


async def test_hours_form2_and_attendance_equal_hand_entry_and_submitted_month_is_frozen(client, db, world):
    team, owner, first, second = world
    hand = await make_team(db, owner, "Hand entry control")
    hand_person = await keyed(db, hand, "example-001", first_name="Alex", callsign="N0AAAA")
    hand_second = await keyed(db, hand, "example-002", first_name="Sam", callsign="N0BBBB")
    for control, original in ((hand_person, first), (hand_second, second)):
        control.joined_on, control.created_at, control.stage_changed_at = (
            original.joined_on, original.created_at, original.stage_changed_at)
    await use_zone(db, hand)
    await db.commit()
    path, _ = await hand_log(client, hand, owner, hand_person)
    draft = await preview(client, team, owner, file(BASE))
    batch = await commit(client, team, owner, draft)
    board = await db.scalar(select(TeamTagBoard).where(TeamTagBoard.team_id == team.id))
    own = f"/{team.id}/tag-boards/{board.id}"

    async def read(team, suffix):
        response = await call(client, "GET", f"/{team.id}/{suffix}", owner)
        assert response.status_code == 200, response.text
        return response.json()

    hours = "hours?period=" + MONTH
    ours, theirs = await read(team, hours), await read(hand, hours)
    assert ours["totals"] == theirs["totals"] and ours["totals"]["minutes"] == 120
    report = "monthly-report?month=" + MONTH
    ours, theirs = await read(team, report), await read(hand, report)
    assert ours["values"] == theirs["values"]
    own_export, _ = await exported(client, own, owner)
    hand_export, _ = await exported(client, path, owner)
    assert len(own_export) == len(hand_export) == 1
    assert {k: v for k, v in own_export[0].items() if k not in ("Row ID", "Agency")} == {
        k: v for k, v in hand_export[0].items() if k not in ("Row ID", "Agency")}
    response = await call(client, "POST", f"/{team.id}/monthly-report/submit?month={MONTH}", owner,
                          {"fingerprint": ours["fingerprint"], "confirmed_attention": ours["attention_count"]})
    assert response.status_code == 200, response.text
    original = (await db.scalar(select(TeamMonthlySubmission))).snapshot
    extra = await preview(client, team, owner, file({**BASE, "Member key": "example-002"}))
    assert extra["submitted_months"] == [MONTH]
    await commit(client, team, owner, extra)
    after = await read(team, report)
    assert ours["values"] == after["values"] and after["changed"]
    assert (await db.scalar(select(TeamMonthlySubmission))).snapshot == original
    assert (await reverse(client, team, owner, batch["id"], batch["version"]))["counts"]["reversal"]["kept"] == 1


@pytest.mark.parametrize("change", ["notes", "attachment", "attendee", "confirmation", "event", "link", "submission"])
async def test_reversal_keeps_touched_activities(client, db, world, change):
    team, owner, _, second = world
    draft = await preview(client, team, owner, file(BASE, {**BASE, "Activity key": "002", "Activity name": "Untouched"}))
    batch = await commit(client, team, owner, draft)
    board = await db.scalar(select(TeamTagBoard).where(TeamTagBoard.name == BASE["Activity name"]))
    path = f"/{team.id}/tag-boards/{board.id}"
    if change == "notes":
        result = await call(client, "PUT", path + "/notes", owner, {"version": 0, "notes": "Edited note"})
        assert result.status_code == 200, result.text
    elif change == "attachment":
        db.add(TeamActivityFile(board_id=board.id, section="notes", stored_name="example", file_name="brief.pdf",
                                content_type="application/pdf", size=10, sha256="0" * 64, added_at=board.logged_at))
    elif change == "attendee":
        added = await call(client, "POST", path + "/attendees", owner,
                           {"channel": "paper", "attendees": [{"membership_id": second.id}]})
        assert added.status_code == 200, added.text
    elif change == "confirmation":
        member = await make_user(db, "claimant")
        second.user_id = member.id
        await db.commit()
        claim = await call(client, "POST", path + "/claims", member,
                           {"in_at": board.opened_at.isoformat(), "out_at": board.closed_at.isoformat()})
        assert claim.status_code == 201, claim.text
        tag = await db.scalar(select(TeamMemberTag).where(
            TeamMemberTag.board_id == board.id, TeamMemberTag.membership_id == second.id))
        confirmed = await call(client, "POST", path + f"/tags/{tag.id}/confirm", owner, {"version": tag.version})
        assert confirmed.status_code == 200, confirmed.text
    elif change == "event":
        tag = await db.scalar(select(TeamMemberTag).where(TeamMemberTag.board_id == board.id))
        # A reference via the visit FK must protect this board even if the event points at another board.
        other = await db.scalar(select(TeamTagBoard.id).where(TeamTagBoard.id != board.id))
        db.add(TeamMemberTagEvent(board_id=other, member_tag_id=tag.id, kind="confirmed", at=tag.in_at,
                                  recorded_at=board.logged_at, channel="in_person"))
    elif change == "submission":
        db.add(TeamMonthlySubmission(team_id=team.id, month=MONTH, submitted_at=board.logged_at,
                                     mapping_version="example", snapshot={"activities": [{"board_ids": [board.id]}]}))
    else:
        from app.models import TeamOpenAction
        db.add(TeamOpenAction(board_id=board.id, team_id=team.id, what="Follow up", created_at=board.logged_at))
    await db.commit()
    undone = await reverse(client, team, owner, batch["id"], batch["version"])
    expected = {"kept": 2, "reversed": 0} if change == "event" else {"kept": 1, "reversed": 1}
    assert undone["counts"]["reversal"] == expected
    assert await count(db, TeamTagBoard) == expected["kept"]


async def test_reversal_covers_all_board_and_visit_foreign_keys():
    def incoming(target):
        return {(table.name, fk.parent.key) for table in Base.metadata.tables.values()
                for fk in table.foreign_keys if fk.column.table.name == target}

    assert incoming("team_tag_boards") == {
        (model.__tablename__, "board_id") for model in (*P.BOARD_REFERENCES, TeamMemberTag, TeamMemberTagEvent, TeamSectionMeetingCounty)
    } | {("team_training_records", "session_board_id")}
    assert incoming("team_member_tags") == {("team_member_tag_events", "member_tag_id")}


async def test_shared_attendance_limit_per_activity(client, db, world):
    team, owner, *_ = world

    def clock(minute):
        return f"{minute // 60:02}:{minute % 60:02}"

    rows = [{"Activity key": "001", "Member key": "example-001", "Time in": clock(i), "Time out": clock(i + 1)}
            for i in range(501)]
    rows[0] = {**BASE, "Start": "00:00", "End": "12:00", **rows[0]}
    excess = await preview(client, team, owner, file(*rows))
    assert excess["counts"] == {"rows": 501, "error": 501}
    assert await count(db, TeamTagBoard) == 0
    control = await preview(client, team, owner, file(*rows[:-1]))
    assert (await commit(client, team, owner, control))["counts"] == {"rows": 500, "created": 500}
    assert await count(db, TeamMemberTag) == 500


async def test_bulk_writer_keeps_each_key_with_its_visits_without_insert_returning(client, db, engine, world, monkeypatch):
    team, owner, first, second = world
    draft = await preview(client, team, owner, file(BASE, {**BASE, "Activity key": "002", "Member key": "example-002"}))
    monkeypatch.setattr(engine.sync_engine.dialect, "insert_executemany_returning", False)
    assert (await commit(client, team, owner, draft))["counts"] == {"rows": 2, "created": 2}
    saved = await db.execute(select(TeamExternalKey.key, TeamMemberTag.membership_id).join(
        TeamMemberTag, TeamMemberTag.board_id == TeamExternalKey.record_id).where(TeamExternalKey.kind == P.KEY_KIND))
    assert dict(saved.all()) == {"001": first.id, "002": second.id}


@pytest.mark.parametrize("with_errors", [False, True])
async def test_2000_rows_use_bounded_queries_and_shared_limits(client, db, engine, world, with_errors):
    team, owner, *_ = world
    data = [{**BASE, "Activity key": f"k{i}", "Activity name": f"Example {i}"} for i in range(2000)]
    if with_errors:
        for row in data[1::2]:
            row["Member key"] = "missing"
    accepted = 1000 if with_errors else 2000
    errors = {"error": 1000} if with_errors else {}
    response = await upload(client, team, owner, file(*data, BASE), kind=KIND)
    assert response.status_code == 422
    response = await upload(client, team, owner, b"x" * (2 * 1024 * 1024 + 1), kind=KIND)
    assert response.status_code == 413
    statements = []

    def capture(conn, cursor, statement, params, context, many):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", capture)
    try:
        response = await upload(client, team, owner, file(*data), kind=KIND)
        assert response.status_code == 201, response.text
        assert len(statements) < 50
        draft = response.json()
        statements.clear()
        response = await call(client, "PUT", f"/{team.id}/imports/{draft['id']}/mapping", owner,
                              {**draft["suggested_mapping"], "version": draft["version"]})
        assert response.status_code == 200, response.text
        draft = response.json()
        assert draft["counts"] == {"rows": 2000, "create": accepted, **errors}
        assert len(statements) < 50
        statements.clear()
        assert (await commit(client, team, owner, draft))["counts"] == {"rows": 2000, "created": accepted, **errors}
        assert len(statements) < 50
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", capture)
    assert await count(db, TeamTagBoard) == accepted and await count(db, TeamMemberTagEvent) == 2 * accepted


async def test_reversing_section_meeting_cleans_up_county_entry(client, db, world):
    team, owner, *_ = world
    team.kind = "section"
    county = TeamSectionCounty(section_team_id=team.id, name="Pine County", fields="{}")
    db.add(county)
    await db.commit()
    draft = await preview(client, team, owner, file({**BASE, "Kind": "Meeting"}))
    batch = await commit(client, team, owner, draft)
    board = await db.scalar(select(TeamTagBoard))
    assert board and board.kind == "meeting"
    entry = await call(client, "PUT", f"/{team.id}/meeting-attendance/{board.id}/counties?month=2025-04", owner,
                       {"county_id": county.id, "represented_by": "Pat Example", "version": 0})
    assert entry.status_code == 200, entry.text
    undone = await reverse(client, team, owner, batch["id"], batch["version"])
    assert undone["counts"]["reversal"] == {"reversed": 1, "kept": 0}
    assert await count(db, TeamTagBoard) == 0
    assert await count(db, TeamSectionMeetingCounty) == 0
