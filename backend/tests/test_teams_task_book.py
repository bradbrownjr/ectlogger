"""Training, Task Book slice (TEAM-MANAGEMENT-NOTES.md 5.9 and 5.16; roadmap
M3-2): Task Book tasks as list items, signed off through the same records;
the team's own tasks; accepted equivalents ("counts as"); Task Book level
completion records (Task Book pp. 8, 12, 14) and the member's Task Book
level; the roster, export and import around them.

Who does what is access.py: level records are read as training records
(staff over the record, support, the member on their own, comments
included) and written by staff over the record only.

Synthetic data only: example.com addresses, invented callsigns.
"""
import csv
import io
import json
from datetime import date, timedelta

import pytest
from sqlalchemy import delete, select

from app.models import TeamHistory, TeamTrainingLevelRecord, TeamTrainingRecord, TeamTrainingRequirement
from app.teams import training as T
from app.teams.review import today_utc
from app.teams.training_catalog import (
    COURSES_BY_KEY, ITEMS_BY_KEY, STARTING_POINTS_BY_KEY, TASK_BOOK_TASK_ROWS, TASK_CATEGORIES, TASKS,
)
from tests.test_teams_custom_fields import CALLSIGNS, call
from tests.test_teams_training import start, version_of, world

pytestmark = pytest.mark.asyncio
COMMENTS = "Strong net control; mentor on HF digital"


async def listing(client, team, user):
    return (await call(client, "GET", f"/{team.id}/training", user)).json()


# ========== THE TASKS ==========

def test_task_rows_follow_the_task_book():
    ares = STARTING_POINTS_BY_KEY["ares_task_book"]
    tasks = [r for r in ares.rows if ITEMS_BY_KEY[r[0]].kind == "task"]
    per_level = {level: len([r for r in tasks if r[1] == level]) for level in ("Basic", "Intermediate", "Advanced")}
    assert per_level == {"Basic": 3, "Intermediate": 13, "Advanced": 15}
    assert tuple(tasks) == TASK_BOOK_TASK_ROWS
    # Basic's R tasks are ticked Required, as Basic's R courses are; nothing else is.
    assert [(k, r) for k, l, d, r in tasks if r] == [
        ("task-obtain-task-book", True), ("task-join-ares-group", True), ("task-technician-license", True)]
    assert all(d == "R" for k, l, d, r in tasks if l == "Basic")
    # Text as the book prints it, and the book's own R/O/E.
    assert ITEMS_BY_KEY["task-net-control"].title == "Serve as Net Control"
    assert ("task-net-control", "Intermediate", "O", False) in tasks and ("task-net-control", "Advanced", "R", False) in tasks
    assert ("task-set-bi-annually", "Advanced", "R", False) in tasks
    assert ITEMS_BY_KEY["task-set-bi-annually"].title == "Simulated Emergency Test or Exercise Participation (Bi-Annually)"
    # Within each level the courses come first, then the tasks.
    for level in ("Basic", "Intermediate", "Advanced"):
        kinds = [ITEMS_BY_KEY[k].kind for k, l, _, _ in ares.rows if l == level]
        assert kinds == sorted(kinds), level
    for task in TASKS:
        assert task.kind == "task" and task.category in TASK_CATEGORIES
        assert task.renewal_months is None and task.code is None and task.url is None and not task.aliases
        assert task.key not in COURSES_BY_KEY and len(task.key) <= 40


async def test_starting_point_puts_tasks_after_each_levels_courses(client, db, owner):
    team, *_ = await world(db, owner)
    await start(client, team, owner, "ares_task_book")
    rows = (await listing(client, team, owner))["requirements"]
    for level in ("Basic", "Intermediate", "Advanced"):
        kinds = [r["course"]["kind"] for r in rows if r["level"] == level]
        assert kinds == sorted(kinds) and "task" in kinds
    task = next(r for r in rows if r["course_key"] == "task-join-ares-group")
    assert task["required"] and task["source_designation"] == "R"
    assert task["course"]["category"] == "participation" and task["course"]["renewal_months"] is None
    assert task["accepts"] == []


async def test_add_the_task_books_tasks_once(client, db, owner):
    team, target, users, *_ = await world(db, owner)
    path = f"/{team.id}/training/requirements/task-book-tasks"
    # Another start: not offered, and refused.
    await start(client, team, owner, "nims")
    assert (await listing(client, team, owner))["task_book_tasks_offered"] is False
    assert (await call(client, "POST", path, owner)).status_code == 400
    # A team that applied the Task Book before tasks existed: no task rows.
    await start(client, team, owner, "ares_task_book")
    await db.execute(delete(TeamTrainingRequirement).where(
        TeamTrainingRequirement.team_id == team.id, TeamTrainingRequirement.course_key.like("task-%")))
    await db.commit()
    before = await listing(client, team, owner)
    assert before["task_book_tasks_offered"] is True
    # Only for those who manage the list.
    assert (await listing(client, team, users["member"]))["task_book_tasks_offered"] is False
    assert (await call(client, "POST", path, users["unit_in"])).status_code == 403
    added = await call(client, "POST", path, owner)
    assert added.status_code == 200, added.text
    after = added.json()
    assert len(after["requirements"]) == len(before["requirements"]) + len(TASK_BOOK_TASK_ROWS)
    assert after["task_book_tasks_offered"] is False
    for level in ("Basic", "Intermediate", "Advanced"):
        kinds = [r["course"]["kind"] for r in after["requirements"] if r["level"] == level]
        assert kinds == sorted(kinds)
    assert [r["course_key"] for r in after["requirements"] if r["required"] and r["course"]["kind"] == "task"] == [
        "task-obtain-task-book", "task-join-ares-group", "task-technician-license"]
    # Again: nothing added, no second history row.
    again = await call(client, "POST", path, owner)
    assert again.status_code == 200 and len(again.json()["requirements"]) == len(after["requirements"])
    history = (await db.scalars(select(TeamHistory.details).where(
        TeamHistory.action == "training.task_book_tasks_added"))).all()
    assert history == [json.dumps({"count": len(TASK_BOOK_TASK_ROWS)})]


# ========== THE TEAM'S OWN TASKS ==========

async def test_own_tasks_kind_and_category(client, db, owner):
    team, *_ = await world(db, owner)
    path = f"/{team.id}/training/courses"
    assert (await call(client, "POST", path, owner, {"name": "Radio room", "kind": "task",
                                                     "renewal_months": 12})).status_code == 422
    assert (await call(client, "POST", path, owner, {"name": "Orientation",
                                                     "category": "leadership"})).status_code == 422
    task = await call(client, "POST", path, owner, {"name": "Set up the EOC radio room", "kind": "task",
                                                    "category": "proficiency"})
    assert task.status_code == 201, task.text
    assert task.json()["kind"] == "task" and task.json()["category"] == "proficiency"
    course = (await call(client, "POST", path, owner, {"name": "County orientation", "renewal_months": 24})).json()
    assert course["kind"] == "course" and course["category"] is None
    # A course with a renewal cannot become a task until the renewal is cleared.
    assert (await call(client, "PATCH", f"{path}/{course['id']}", owner,
                       {"version": course["version"], "kind": "task"})).status_code == 422
    changed = await call(client, "PATCH", f"{path}/{course['id']}", owner,
                         {"version": course["version"], "kind": "task", "renewal_months": None,
                          "category": "participation"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["kind"] == "task" and changed.json()["renewal_months"] is None
    assert (await call(client, "PATCH", f"{path}/{course['id']}", owner,
                       {"version": changed.json()["version"], "kind": None})).status_code == 422
    # Back to a course with its category still set: refused.
    assert (await call(client, "PATCH", f"{path}/{course['id']}", owner,
                       {"version": changed.json()["version"], "kind": "course"})).status_code == 422
    rows = (await listing(client, team, owner))["own_courses"]
    assert {r["name"]: r["kind"] for r in rows} == {"Set up the EOC radio room": "task", "County orientation": "task"}


async def test_task_sign_off_shows_who_signed(client, db, owner):
    team, target, users, *_ = await world(db, owner)
    await start(client, team, owner, "ares_task_book")
    path = f"/{team.id}/members/{target.id}/training"
    reported = await call(client, "POST", path, users["member"],
                          {"version": await version_of(db, target.id), "course_key": "task-net-control",
                           "completed_on": "2026-03-04"})
    assert reported.status_code == 201, reported.text
    assert reported.json()["record"]["status"] == "reported" and reported.json()["record"]["checked_by"] is None
    record_id = reported.json()["record"]["id"]
    signed = await call(client, "POST", f"{path}/{record_id}/check", users["unit_in"],
                        {"version": await version_of(db, target.id)})
    assert signed.status_code == 200 and signed.json()["record"]["checked_by"] == CALLSIGNS["unit_in"]
    # Staff and the member alike see who signed it off; a task never expires.
    for viewer in (owner, users["member"]):
        body = (await call(client, "GET", path, viewer)).json()
        task = next(r for r in body["records"] if r["id"] == record_id)
        assert task["checked_by"] == CALLSIGNS["unit_in"] and task["expires_on"] is None
    # A record staff add is checked by them.
    added = await call(client, "POST", path, owner, {"version": await version_of(db, target.id),
                                                     "course_key": "task-ics-213"})
    assert added.json()["record"]["checked_by"] == owner.callsign


# ========== EQUIVALENTS ==========

class Row:
    def __init__(self, id, key, required, level=None, level_order=0, accepts=None):
        self.id, self.course_key, self.course_id, self.required = id, key, None, required
        self.level, self.level_order, self.sort_order = level, level_order, id
        self.accepts = json.dumps(accepts) if accepts else None


class Rec:
    def __init__(self, id, key, done=None, course_id=None):
        self.id, self.course_key, self.course_id, self.completed_on = id, key, course_id, done


def test_equivalents_in_missing_progress_and_expiry():
    class Own:
        id, kind, category, name, description, url, renewal_months, archived_at = 7, "course", None, "Spotter", None, None, 12, None

    infos = T.course_infos([Own()])
    today = date(2026, 12, 15)
    reqs = [Row(1, "arrl-basic-emcomm", True, "Basic", 0, accepts=[{"course_key": "arrl-ec-001"}]),
            Row(2, "skywarn-basic", True, "Basic", 0, accepts=[{"course_id": 7}]),
            Row(3, "is-100", True, "Basic", 0)]
    # Nothing recorded: all three missing.
    assert len(T.member_summary(reqs, [], infos, today, 30)["missing"]) == 3
    # EC-001 stands for Basic EmComm. SKYWARN from 2023 expired (24 months), but
    # the team's own spotter course from 2026-01-10 (12 months) is newer and current,
    # due within 30 days.
    records = [Rec(1, "arrl-ec-001", date(2015, 5, 1)), Rec(2, "skywarn-basic", date(2023, 1, 1)),
               Rec(3, None, date(2026, 1, 10), course_id=7)]
    summary = T.member_summary(reqs, records, infos, today, 30)
    assert summary["missing"] == [("key", "is-100")]
    assert summary["due_soon"] == [("key", "skywarn-basic")]
    assert summary["levels"][0]["required_done"] == 2 and summary["levels"][0]["listed_done"] == 2
    # With only the expired SKYWARN record, the row is missing again.
    summary = T.member_summary(reqs, records[:2], infos, today, 30)
    assert ("key", "skywarn-basic") in summary["missing"] and summary["due_soon"] == []
    # The newest date across the row's items counts: a newer SKYWARN outranks the own course.
    newer = records + [Rec(4, "skywarn-basic", date(2026, 6, 1))]
    assert T.member_summary(reqs, newer, infos, today, 30)["due_soon"] == []


async def test_equivalents_on_the_list(client, db, owner):
    team, target, users, *_ = await world(db, owner)
    await start(client, team, owner, "ares_task_book")
    rows = (await listing(client, team, owner))["requirements"]
    emcomm = next(r for r in rows if r["course_key"] == "arrl-basic-emcomm")
    path = f"/{team.id}/training/requirements/{emcomm['id']}"
    # Not the row's own item, not an unknown key, not another team's item.
    for bad, code in (({"course_key": "arrl-basic-emcomm"}, 422), ({"course_key": "no-such"}, 422),
                      ({"course_id": 99999}, 404)):
        response = await call(client, "PATCH", path, owner, {"version": emcomm["version"], "accepts": [bad]})
        assert response.status_code == code, (bad, response.text)
    # Only managers of the list.
    assert (await call(client, "PATCH", path, users["unit_in"],
                       {"version": emcomm["version"], "accepts": [{"course_key": "arrl-ec-001"}]})).status_code == 403
    own = (await call(client, "POST", f"/{team.id}/training/courses", owner, {"name": "County EmComm"})).json()
    changed = await call(client, "PATCH", path, owner, {"version": emcomm["version"], "accepts": [
        {"course_key": "arrl-ec-001"}, {"course_id": own["id"]}, {"course_key": "arrl-ec-001"}]})
    assert changed.status_code == 200, changed.text
    accepts = changed.json()["accepts"]
    assert [(a["course_key"], a["course_id"]) for a in accepts] == [("arrl-ec-001", None), (None, own["id"])]
    assert accepts[0]["course"]["code"] == "EC-001" and accepts[1]["course"]["title"] == "County EmComm"
    history = (await db.scalars(select(TeamHistory.details).where(
        TeamHistory.action == "training.requirement_changed"))).all()
    assert "EC-001" in history[-1] and "County EmComm" in history[-1]
    # An accepted own item is not archived while it stands for a row.
    archived = await call(client, "POST", f"/{team.id}/training/courses/{own['id']}/archive", owner,
                          {"version": own["version"]})
    assert archived.status_code == 409 and "accepted" in archived.json()["detail"]
    # The member with EC-001 no longer misses Basic EmComm.
    db.add(TeamTrainingRecord(membership_id=target.id, course_key="arrl-ec-001", completed_on=date(2016, 2, 1),
                              status="checked", created_at=target.created_at, version=1))
    await db.commit()
    body = (await call(client, "GET", f"/{team.id}/members/{target.id}/training", owner)).json()
    assert "arrl-basic-emcomm" not in [m["course_key"] for m in body["missing"]]
    assert any(c["key"] == "arrl-ec-001" for c in body["courses"])
    # Cleared with an empty list.
    version = changed.json()["version"]
    cleared = await call(client, "PATCH", path, owner, {"version": version, "accepts": []})
    assert cleared.status_code == 200 and cleared.json()["accepts"] == []
    assert await db.scalar(select(TeamTrainingRequirement.accepts).where(
        TeamTrainingRequirement.id == emcomm["id"]).execution_options(populate_existing=True)) is None


# ========== LEVEL COMPLETION RECORDS ==========
# viewer: (reads the records and comments, writes them), or the status code refused.
LEVELS = {
    "team_admin": (True, True),
    "roster_mgr": (True, True),
    "unit_in": (True, True),
    "support": (True, False),
    "member": (True, False),
    "unit_out": 403,
    "teammate": 403,
    "section_lead": 404,
    "applicant": 404,
    "former": 404,
    "stranger": 404,
    "guest": 404,
}


async def sign(client, db, team, target, user, level="Basic", outcome="recommended", **extra):
    return await call(client, "POST", f"/{team.id}/members/{target.id}/training/levels", user,
                      {"version": await version_of(db, target.id), "level": level, "signed_on": "2026-03-04",
                       "outcome": outcome, **extra})


@pytest.mark.parametrize("viewer", sorted(LEVELS))
async def test_level_record_access_matrix(client, db, owner, viewer):
    team, target, users, *_ = await world(db, owner)
    await start(client, team, owner, "ares_task_book")
    signed = await sign(client, db, team, target, owner, comments=COMMENTS)
    assert signed.status_code == 201, signed.text
    level_id = signed.json()["level_record"]["id"]
    user = users.get(viewer)
    expected = LEVELS[viewer]
    read = await call(client, "GET", f"/{team.id}/members/{target.id}/training", user)
    if isinstance(expected, int):
        assert read.status_code == expected and COMMENTS not in read.text
    else:
        reads, writes = expected
        body = read.json()
        assert body["task_book_level"] == "Basic" and body["level_records"][0]["comments"] == COMMENTS
        assert body["level_records"][0]["signed_by"] == owner.callsign
        assert body["may_sign_levels"] is writes and body["level_records"][0]["may_change"] is writes
    path = f"/{team.id}/members/{target.id}/training/levels"
    writes = not isinstance(expected, int) and expected[1]
    created = await sign(client, db, team, target, user, level="Intermediate")
    changed = await call(client, "PATCH", f"{path}/{level_id}", user,
                         {"version": await version_of(db, target.id), "outcome": "needs_training"})
    assert (created.status_code == 201) is writes, created.text
    assert (changed.status_code == 200) is writes, changed.text
    if not writes:
        assert created.status_code in (401, 403, 404) and changed.status_code in (401, 403, 404)
        assert COMMENTS not in created.text + changed.text
    removed = await call(client, "DELETE", f"{path}/{level_id}", user, {"version": await version_of(db, target.id)})
    assert (removed.status_code == 200) is writes
    left = (await db.scalars(select(TeamTrainingLevelRecord.level).where(
        TeamTrainingLevelRecord.membership_id == target.id).execution_options(populate_existing=True))).all()
    assert sorted(left) == (["Intermediate"] if writes else ["Basic"])


async def test_level_is_the_highest_recommended(client, db, owner):
    team, target, users, *_ = await world(db, owner)
    # Only on a list from the Task Book.
    await start(client, team, owner, "nims")
    assert (await sign(client, db, team, target, owner)).status_code == 400
    body = (await call(client, "GET", f"/{team.id}/members/{target.id}/training", owner)).json()
    assert body["may_sign_levels"] is False and body["task_book_level"] is None
    await start(client, team, owner, "ares_task_book")
    # Signed whatever the member's items say: nothing at Intermediate is recorded.
    assert (await sign(client, db, team, target, owner, level="Basic")).status_code == 201
    assert (await sign(client, db, team, target, owner, level="Basic")).status_code == 409
    needs = await sign(client, db, team, target, owner, level="Intermediate", outcome="needs_training")
    assert needs.json()["task_book_level"] == "Basic"
    assert (await sign(client, db, team, target, owner, level="Expert")).status_code == 422
    future = (today_utc() + timedelta(days=5)).isoformat()
    response = await call(client, "POST", f"/{team.id}/members/{target.id}/training/levels", owner,
                          {"version": await version_of(db, target.id), "level": "Advanced", "signed_on": future,
                           "outcome": "recommended"})
    assert response.status_code == 422
    advanced = await sign(client, db, team, target, owner, level="Advanced")
    assert advanced.json()["task_book_level"] == "Advanced"
    # Changing the outcome makes the person changing it the signer.
    level_id = needs.json()["level_record"]["id"]
    changed = await call(client, "PATCH", f"/{team.id}/members/{target.id}/training/levels/{level_id}",
                         users["unit_in"], {"version": await version_of(db, target.id), "outcome": "recommended"})
    assert changed.json()["level_record"]["signed_by"] == CALLSIGNS["unit_in"]
    removed = await call(client, "DELETE", f"/{team.id}/members/{target.id}/training/levels/{advanced.json()['level_record']['id']}",
                         owner, {"version": await version_of(db, target.id)})
    assert removed.json()["task_book_level"] == "Intermediate"
    # A stale member version is refused.
    assert (await call(client, "PATCH", f"/{team.id}/members/{target.id}/training/levels/{level_id}", owner,
                       {"version": 1, "comments": "x"})).status_code == 409


async def test_level_history_holds_no_comments_and_comments_are_encrypted(client, db, owner):
    from sqlalchemy import text
    team, target, users, *_ = await world(db, owner)
    await start(client, team, owner, "ares_task_book")
    signed = await sign(client, db, team, target, owner, comments=COMMENTS)
    level_id = signed.json()["level_record"]["id"]
    await call(client, "PATCH", f"/{team.id}/members/{target.id}/training/levels/{level_id}", owner,
               {"version": await version_of(db, target.id), "comments": COMMENTS + " again"})
    await call(client, "DELETE", f"/{team.id}/members/{target.id}/training/levels/{level_id}", owner,
               {"version": await version_of(db, target.id)})
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("membership.training_level_%")))).all()
    assert [r.action for r in rows] == ["membership.training_level_signed", "membership.training_level_changed",
                                        "membership.training_level_removed"]
    for r in rows:
        assert json.loads(r.details) == {"level": "Basic", "outcome": "recommended"}
    history = await call(client, "GET", f"/{team.id}/history", owner)
    assert history.status_code == 200 and COMMENTS not in history.text
    signed = await sign(client, db, team, target, owner, comments=COMMENTS)
    raw = await db.scalar(text("SELECT comments FROM team_training_level_records WHERE id = :id"),
                          {"id": signed.json()["level_record"]["id"]})
    assert COMMENTS not in raw


# ========== ROSTER, EXPORT, OWN DOWNLOAD, IMPORT ==========

async def test_roster_level_beside_the_counts(client, db, owner):
    team, target, users, *_ = await world(db, owner)
    before = (await call(client, "GET", f"/{team.id}/roster", owner)).json()["members"]
    assert all("training_level" not in m for m in before)
    await start(client, team, owner, "ares_task_book")
    await sign(client, db, team, target, owner)

    def row(response, membership_id):
        return next(m for m in response.json()["members"] if m["id"] == membership_id)

    admin = await call(client, "GET", f"/{team.id}/roster", owner)
    assert row(admin, target.id)["training_level"] == "Basic"
    assert all("training_level" in m for m in admin.json()["members"])
    assert sum(m["training_level"] is not None for m in admin.json()["members"]) == 1
    teammate = await call(client, "GET", f"/{team.id}/roster", users["teammate"])
    assert all("training_level" not in m for m in teammate.json()["members"])
    # Out of the unit manager's units: no key.
    unit_out = await call(client, "GET", f"/{team.id}/roster", users["unit_out"])
    assert "training_level" not in row(unit_out, target.id)


async def test_export_level_column_and_no_task_columns(client, db, owner):
    team, target, users, *_ = await world(db, owner)
    preview = f"/{team.id}/roster/export/preview?kind=staff"
    await start(client, team, owner, "nims")
    assert not any(c["key"] == "training_level" for c in (await call(client, "GET", preview, owner)).json()["available"])
    await start(client, team, owner, "ares_task_book")
    await sign(client, db, team, target, owner, comments=COMMENTS)
    body = (await call(client, "GET", preview, owner)).json()
    training = [c for c in body["available"] if c["group"] == "training"]
    assert {"key": "training_level", "label": "Task Book level", "group": "training"} in training
    assert not any(c["key"].startswith("training:task-") for c in training)
    assert not any(c["key"] == "training_level" for c in body["columns"])
    response = await call(client, "GET", f"/{team.id}/roster/export.csv?kind=staff&fields=name,training_level", owner)
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert sorted(r["Task Book level"] for r in rows if r["Task Book level"]) == ["Basic"]
    assert COMMENTS not in response.text
    own = await call(client, "GET", f"/{team.id}/me/export.json", users["member"])
    assert own.json()["training_levels"] == [{"level": "Basic", "signed_on": "2026-03-04", "signed_by": owner.callsign,
                                              "outcome": "recommended", "comments": COMMENTS}]


async def test_import_ignores_tasks(client, db):
    from tests.test_teams_import import make_team, make_user, upload
    from tests.test_teams_training_io import choose, read_template
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    await choose(client, team, owner, "ares_task_book")
    batch = (await upload(client, team, owner, b"First,Last,Serve as Net Control,IS-100\nAda,Doe,Yes,Yes\n")).json()
    keys = {t["key"] for t in batch["targets"]}
    assert "training:is-100" in keys and not any(k.startswith("training:task-") for k in keys)
    assert batch["suggested_mapping"]["columns"].get("Serve as Net Control") in (None, "ignore")
    headings, _ = read_template(await call(client, "GET", f"/{team.id}/imports/template.csv", owner))
    assert "IS-100" in headings and "Serve as Net Control" not in headings
    assert not any(h in headings for h in [t.title for t in TASKS])
