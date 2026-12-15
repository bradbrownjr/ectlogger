"""Training (TEAM-MANAGEMENT-NOTES.md 5.9 and 5.16; roadmap M3-2): the
built-in catalog and starting points, the team's adopted list and its own
courses, and each member's records.

Who reads and changes what is access.py: the list is every teammate's and
roster staff's, changed by team administrators and whole-team roster
managers; a member's records follow issued items (roster staff over the
record and support read them with the note, the member reads their own
without it, nobody else reads them), staff add records as checked, and the
member adds their own as reported and changes them only until checked.

Synthetic data only: example.com addresses, invented callsigns.
"""
import importlib.util
import itertools
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import (
    AuditEvent, TeamApplication, TeamHistory, TeamMembership, TeamTrainingCourse, TeamTrainingRecord,
    TeamTrainingRequirement,
)
from app.teams import access as A
from app.teams import training as T
from app.teams.policy import REGISTER
from app.teams.review import today_utc
from app.teams.training_catalog import (
    COURSES, COURSES_BY_KEY, ITEMS, ITEMS_BY_KEY, STARTING_POINTS, STARTING_POINTS_BY_KEY, TASKS,
)
from tests.test_teams_custom_fields import NOW, _record, build, call

pytestmark = pytest.mark.asyncio
CERT, NOTE = "CERT-IS100-4471", "Checked against the FEMA transcript"


async def world(db, owner):
    """The custom-fields world (a county team, a target record in North, one
    account per kind of viewer) plus an applicant and a former member, and
    one reported record on the target with a certificate number and a note."""
    team, target, users, _ = await build(db, owner)
    users["applicant"] = await _account(db, "applicant", "KC1APLC")
    users["former"] = await _account(db, "former", "KC1FRMR")
    db.add(TeamApplication(team_id=team.id, user_id=users["applicant"].id, status="pending", answers="{}",
                           data_use_accepted_at=NOW, submitted_at=NOW, created_at=NOW, updated_at=NOW))
    former = await _record(db, team, users["former"], stage="historical")
    record = TeamTrainingRecord(membership_id=target.id, course_key="is-100", completed_on=date(2026, 3, 4),
                                certificate_number=CERT, note=NOTE, status="reported", created_at=NOW, version=1)
    db.add(record)
    await db.commit()
    return team, target, users, record.id, former


async def _account(db, key, callsign):
    from app.models import User
    user = User(email=f"{key}@example.com", callsign=callsign, name=key.title(), is_active=True)
    db.add(user)
    await db.flush()
    return user


async def version_of(db, membership_id):
    return await db.scalar(select(TeamMembership.version).where(TeamMembership.id == membership_id)
                           .execution_options(populate_existing=True))


async def start(client, team, user, key):
    listing = (await call(client, "GET", f"/{team.id}/training", user)).json()
    return await call(client, "PUT", f"/{team.id}/training/start", user,
                      {"version": listing["start_version"], "start": key})


# ========== THE CATALOG ==========

def _never_words():
    """The docs checker's never-list (scripts/check-docs.py NEVER_WORDS)."""
    path = Path(__file__).resolve().parents[2] / "scripts" / "check-docs.py"
    spec = importlib.util.spec_from_file_location("check_docs", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.NEVER_WORDS


def test_catalog_keys_unique_templates_real_and_plain_wording():
    keys = [c.key for c in ITEMS]
    assert len(keys) == len(set(keys))
    for point in STARTING_POINTS:
        for key, level, designation, required in point.rows:
            assert key in ITEMS_BY_KEY, (point.key, key)
            assert designation in (None, "R", "E", "O")
        # A course appears at most once per level.
        pairs = [(key, level) for key, level, _, _ in point.rows]
        assert len(pairs) == len(set(pairs)), point.key
    never = _never_words()
    for c in COURSES:
        assert not never.search(c.description), (c.key, c.description)
        assert c.description and len(c.description) <= 300
        assert "—" not in c.description  # no em dashes in UI strings
        assert c.url is None or c.url.startswith("https://")
        assert set(c.programs) <= {"ares", "cert", "nims", "skywarn", "comms_unit"} and c.programs
    for point in STARTING_POINTS:
        assert not never.search(point.description) and not never.search(point.note or "")


def test_aliases_name_one_course_each():
    """An import heading must find one course, never two."""
    seen = {}
    for c in COURSES:
        for alias in c.aliases:
            assert alias.casefold() not in seen, (alias, seen.get(alias.casefold()), c.key)
            seen[alias.casefold()] = c.key
    assert seen["is-100.c"] == "is-100" and seen["ics 100"] == "is-100" and seen["is100"] == "is-100"


def test_renewal_only_where_a_source_states_one():
    renewing = {c.key: c.renewal_months for c in COURSES if c.renewal_months}
    # The Task Book marks both SKYWARN classes "(Biennially)"; nothing else states a period.
    assert renewing == {"skywarn-basic": 24, "skywarn-advanced": 24}
    assert {c.key for c in COURSES if c.retired} == {"arrl-ec-001", "arrl-ec-016"}
    # FEMA IS links carry the edition letter.
    assert COURSES_BY_KEY["is-100"].url.endswith("code=IS-100.c")
    assert COURSES_BY_KEY["arrl-advanced-emcomm"].url is None


def test_ares_task_book_rows():
    ares = STARTING_POINTS_BY_KEY["ares_task_book"]
    assert ares.task_book_edition == "ARES Emergency Communicator Individual Task Book, Ver. 3.0, July 2024"
    required = [(key, level) for key, level, _, req in ares.rows if req]
    assert required == [("is-100", "Basic"), ("is-700", "Basic"), ("arrl-basic-emcomm", "Basic"),
                        ("task-obtain-task-book", "Basic"), ("task-join-ares-group", "Basic"),
                        ("task-technician-license", "Basic")]
    basic = {key: d for key, level, d, _ in ares.rows if level == "Basic" and key in COURSES_BY_KEY}
    assert basic == {"is-100": "R", "is-700": "R", "is-200": "E", "is-800": "E", "skywarn-basic": "O",
                     "arrl-basic-emcomm": "R"}
    # IS-802 is Encouraged at Intermediate and Required at Advanced, as the book has it.
    assert ("is-802", "Intermediate", "E", False) in ares.rows and ("is-802", "Advanced", "R", False) in ares.rows
    assert len([r for r in ares.rows if r[1] == "Advanced" and r[0] in COURSES_BY_KEY]) == 18
    assert "IS-200 and IS-800" in ares.note
    cert = STARTING_POINTS_BY_KEY["cert"]
    assert [(k, l, r) for k, l, _, r in cert.rows if r] == [("cert-basic", "Members", True)]
    assert {k for k, l, _, _ in cert.rows if l == "Leaders"} == {"is-315", "cert-ttt", "cert-pm"}
    nims = STARTING_POINTS_BY_KEY["nims"]
    assert [(k, r) for k, _, _, r in nims.rows] == [("is-100", True), ("is-700", True), ("is-200", False), ("is-800", False)]
    assert STARTING_POINTS_BY_KEY["blank"].rows == ()


def test_add_months_keeps_to_the_end_of_a_short_month():
    assert T.add_months(date(2025, 1, 31), 1) == date(2025, 2, 28)
    assert T.add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert T.add_months(date(2025, 3, 4), 24) == date(2027, 3, 4)
    assert T.add_months(date(2025, 11, 15), 3) == date(2026, 2, 15)


# ========== STARTING POINTS ==========

async def test_applying_a_starting_point_replaces_the_list_never_the_records(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    listing = (await call(client, "GET", f"/{team.id}/training", owner)).json()
    assert listing["start"] is None and listing["requirements"] == [] and listing["may_manage"]
    assert len(listing["courses"]) == len(ITEMS) and len(listing["starting_points"]) == 4

    applied = await start(client, team, owner, "ares_task_book")
    assert applied.status_code == 200, applied.text
    body = applied.json()
    assert body["start"] == "ares_task_book" and body["task_book_edition"].startswith("ARES Emergency")
    rows = body["requirements"]
    assert len(rows) == len(STARTING_POINTS_BY_KEY["ares_task_book"].rows)
    assert [r["level"] for r in rows[:6]] == ["Basic"] * 6
    assert {r["level"]: r["level_order"] for r in rows} == {"Basic": 0, "Intermediate": 1, "Advanced": 2}
    assert rows[0]["course"]["code"] == "IS-100" and rows[0]["source_designation"] == "R" and rows[0]["required"]

    # A stale version is refused; the list stays.
    stale = await call(client, "PUT", f"/{team.id}/training/start", owner,
                       {"version": listing["start_version"], "start": "blank"})
    assert stale.status_code == 409

    cert = await start(client, team, owner, "cert")
    assert cert.status_code == 200
    assert {r["course_key"] for r in cert.json()["requirements"]} == {
        "cert-basic", "is-317", "is-100", "is-700", "is-315", "cert-ttt", "cert-pm"}
    assert cert.json()["task_book_edition"] is None

    blank = await start(client, team, owner, "blank")
    assert blank.status_code == 200 and blank.json()["requirements"] == [] and blank.json()["start"] == "blank"
    # The member's record is untouched by every change of list.
    assert await db.scalar(select(TeamTrainingRecord.id).where(TeamTrainingRecord.id == record_id)) == record_id
    history = (await db.scalars(select(TeamHistory.details).where(TeamHistory.action == "training.start_chosen"))).all()
    assert len(history) == 3 and '"start": "blank"' in history[-1]


# ========== WHO READS AND CHANGES THE LIST ==========
# viewer: (reads the list, changes it). None: the team page itself is refused.
LIST = {
    "team_admin": (True, True),
    "roster_mgr": (True, True),
    "unit_in": (True, False),
    "unit_out": (True, False),
    "member": (True, False),
    "teammate": (True, False),
    "support": (True, False),
    "section_lead": (False, False),
    "applicant": (False, False),
    "former": (False, False),
    "stranger": (False, False),
    "guest": (False, False),
}


@pytest.mark.parametrize("viewer", sorted(LIST))
async def test_list_access_matrix(client, db, owner, viewer):
    team, target, users, _, _ = await world(db, owner)
    user = users.get(viewer)
    reads, changes = LIST[viewer]
    listing = await call(client, "GET", f"/{team.id}/training", user)
    assert (listing.status_code == 200) is reads, listing.text
    if reads:
        assert listing.json()["may_manage"] is changes
    if viewer == "support":
        assert "team.support_read" in (await db.scalars(select(AuditEvent.action))).all()
    added = await call(client, "POST", f"/{team.id}/training/requirements", user, {"course_key": "is-100"})
    assert (added.status_code == 201) is changes, added.text
    course = await call(client, "POST", f"/{team.id}/training/courses", user, {"name": "County orientation"})
    assert (course.status_code == 201) is changes
    applied = await call(client, "PUT", f"/{team.id}/training/start", user, {"version": 1, "start": "nims"})
    assert (applied.status_code == 200) is changes


async def test_section_leadership_reads_no_training_with_any_share_setting(client, db, owner):
    team, target, users, _, _ = await world(db, owner)
    access = await A.load_team_access(db, team, users["section_lead"])
    assert not A.may_see_training_list(access)
    keys = [k for k in REGISTER if k.startswith("section_share.")]
    for values in itertools.product((True, False), repeat=len(keys)):
        settings = dict(zip(keys, values))
        for consent in (True, False):
            t = A.MemberTarget(membership_id=target.id, stage="active", is_leader=True,
                               share_with_team=consent, share_with_section=consent)
            assert A.RESTRICTED not in A.member_read_groups(access, t, settings)
            assert not A.may_see_training_records(access, t)
    share = await call(client, "GET", f"/{team.id}/section-share", users["section_lead"])
    assert share.status_code == 200 and CERT not in share.text and NOTE not in share.text


async def test_archived_team_list_is_read_only(client, db, owner):
    team, target, users, _, _ = await world(db, owner)
    team.archived_at = NOW
    await db.commit()
    listing = (await call(client, "GET", f"/{team.id}/training", owner)).json()
    assert listing["may_manage"] is False and listing["start_version"] is None
    assert (await call(client, "POST", f"/{team.id}/training/requirements", owner,
                       {"course_key": "is-100"})).status_code == 403


# ========== THE LIST ITSELF ==========

async def test_requirements_add_change_order_remove(client, db, owner):
    team, target, users, _, _ = await world(db, owner)
    await start(client, team, owner, "nims")
    path = f"/{team.id}/training/requirements"
    # The same course at the same level once only.
    assert (await call(client, "POST", path, owner, {"course_key": "is-100"})).status_code == 409
    assert (await call(client, "POST", path, owner, {"course_key": "no-such"})).status_code == 422
    assert (await call(client, "POST", path, owner, {})).status_code == 422
    added = await call(client, "POST", path, owner, {"course_key": "skywarn-basic", "level": "Weather", "required": True})
    assert added.status_code == 201 and added.json()["level_order"] == 1 and added.json()["source_designation"] is None
    row = added.json()

    stale = await call(client, "PATCH", f"{path}/{row['id']}", owner, {"version": row["version"] + 1, "required": False})
    assert stale.status_code == 409
    changed = await call(client, "PATCH", f"{path}/{row['id']}", owner, {"version": row["version"], "required": False})
    assert changed.status_code == 200 and changed.json()["required"] is False
    # The source designation is read-only: not a field a client may send.
    assert (await call(client, "PATCH", f"{path}/{row['id']}", owner,
                       {"version": changed.json()["version"], "source_designation": "R"})).status_code == 422

    listing = (await call(client, "GET", f"/{team.id}/training", owner)).json()
    ids = [r["id"] for r in listing["requirements"]]
    assert (await call(client, "PUT", f"{path}/order", owner, {"ids": ids[:-1]})).status_code == 409
    ordered = await call(client, "PUT", f"{path}/order", owner, {"ids": list(reversed(ids))})
    assert ordered.status_code == 200
    # Levels keep their order; rows move within them.
    assert [r["level"] for r in ordered.json()["requirements"]] == [None, None, None, None, "Weather"]

    # Moving a row moves its version.
    moved = next(r for r in ordered.json()["requirements"] if r["id"] == row["id"])
    removed = await call(client, "DELETE", f"{path}/{row['id']}", owner, {"version": moved["version"]})
    assert removed.status_code == 200
    assert await db.scalar(select(TeamTrainingRequirement.id).where(TeamTrainingRequirement.id == row["id"])) is None


async def test_own_courses(client, db, owner):
    team, target, users, _, _ = await world(db, owner)
    path = f"/{team.id}/training/courses"
    assert (await call(client, "POST", path, owner, {"name": "Orientation", "url": "javascript:alert(1)"})).status_code == 422
    assert (await call(client, "POST", path, owner, {"name": "  "})).status_code == 422
    created = await call(client, "POST", path, owner, {"name": "County orientation", "description": "EOC tour.",
                                                       "url": "https://example.com/orientation", "renewal_months": 12})
    assert created.status_code == 201, created.text
    course = created.json()
    listed = await call(client, "POST", f"/{team.id}/training/requirements", owner,
                        {"course_id": course["id"], "required": True})
    assert listed.status_code == 201 and listed.json()["course"]["title"] == "County orientation"
    # On the list, it cannot be archived; off it, it can, and the picker refuses it.
    assert (await call(client, "POST", f"{path}/{course['id']}/archive", owner,
                       {"version": course["version"]})).status_code == 409
    await call(client, "DELETE", f"/{team.id}/training/requirements/{listed.json()['id']}", owner,
               {"version": listed.json()["version"]})
    archived = await call(client, "POST", f"{path}/{course['id']}/archive", owner, {"version": course["version"]})
    assert archived.status_code == 200 and archived.json()["archived"]
    assert (await call(client, "POST", f"/{team.id}/training/requirements", owner,
                       {"course_id": course["id"]})).status_code == 400
    # A course that is not this team's is not found.
    assert (await call(client, "PATCH", f"{path}/9999", owner, {"version": 1, "name": "X"})).status_code == 404


# ========== WHO READS A MEMBER'S RECORDS ==========
# viewer: (reads the records, reads the note, staff actions), or the status code refused.
RECORDS = {
    "team_admin": (True, True, True),
    "roster_mgr": (True, True, True),
    "unit_in": (True, True, True),
    "support": (True, True, False),
    "member": (True, False, False),
    "unit_out": 403,  # finds the record, but it is outside their units
    "teammate": 403,
    "section_lead": 404,
    "applicant": 404,
    "former": 404,
    "stranger": 404,
    "guest": 404,
}


@pytest.mark.parametrize("viewer", sorted(RECORDS))
async def test_record_read_matrix(client, db, owner, viewer):
    team, target, users, _, _ = await world(db, owner)
    response = await call(client, "GET", f"/{team.id}/members/{target.id}/training", users.get(viewer))
    expected = RECORDS[viewer]
    if isinstance(expected, int):
        assert response.status_code == expected
        assert CERT not in response.text and NOTE not in response.text
        return
    assert response.status_code == 200, response.text
    reads, notes, staff = expected
    record = response.json()["records"][0]
    assert record["certificate_number"] == CERT and record["status"] == "reported"
    assert (record.get("note") == NOTE) is notes and (NOTE in response.text) is notes
    assert response.json()["may_check"] is staff
    if viewer == "support":
        events = (await db.scalars(select(AuditEvent.details).where(AuditEvent.action == "team.support_read"))).all()
        assert any("training records" in (e or "") for e in events)


async def test_former_member_reads_own_records_and_adds_none(client, db, owner):
    team, target, users, _, former = await world(db, owner)
    db.add(TeamTrainingRecord(membership_id=former.id, course_key="is-700", status="checked", created_at=NOW, version=1))
    await db.commit()
    mine = await call(client, "GET", f"/{team.id}/members/{former.id}/training", users["former"])
    assert mine.status_code == 200 and mine.json()["may_add"] is False
    added = await call(client, "POST", f"/{team.id}/members/{former.id}/training", users["former"],
                       {"version": await version_of(db, former.id), "course_key": "is-100"})
    assert added.status_code == 403


# ========== WHO CHANGES A MEMBER'S RECORDS ==========

@pytest.mark.parametrize("viewer,status", [
    ("team_admin", "checked"), ("roster_mgr", "checked"), ("unit_in", "checked"), ("member", "reported"),
    ("unit_out", None), ("teammate", None), ("support", None), ("section_lead", None), ("applicant", None),
    ("former", None), ("stranger", None), ("guest", None),
])
async def test_who_may_add_a_record(client, db, owner, viewer, status):
    team, target, users, _, _ = await world(db, owner)
    response = await call(client, "POST", f"/{team.id}/members/{target.id}/training", users.get(viewer),
                          {"version": await version_of(db, target.id), "course_key": "is-700"})
    rows = (await db.scalars(select(TeamTrainingRecord).where(TeamTrainingRecord.membership_id == target.id,
                                                              TeamTrainingRecord.course_key == "is-700"))).all()
    if status is None:
        assert response.status_code in (401, 403, 404)
        assert rows == []
        return
    assert response.status_code == 201, response.text
    assert response.json()["record"]["status"] == status and rows[0].status == status
    # A date left out stays unknown.
    assert rows[0].completed_on is None
    assert (rows[0].checked_by_id is not None) is (status == "checked")


async def test_member_changes_own_record_until_it_is_checked(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    path = f"/{team.id}/members/{target.id}/training"
    member = users["member"]
    # The member never writes the staff note.
    refused = await call(client, "POST", path, member, {"version": await version_of(db, target.id),
                                                        "course_key": "is-800", "note": "mine"})
    assert refused.status_code == 403
    future = await call(client, "POST", path, member, {"version": await version_of(db, target.id), "course_key": "is-800",
                                                       "completed_on": (today_utc() + timedelta(days=5)).isoformat()})
    assert future.status_code == 422
    edited = await call(client, "PATCH", f"{path}/{record_id}", member,
                        {"version": await version_of(db, target.id), "completed_on": "2026-03-05"})
    assert edited.status_code == 200 and edited.json()["record"]["completed_on"] == "2026-03-05"
    stale = await call(client, "PATCH", f"{path}/{record_id}", member, {"version": 1, "completed_on": "2026-03-06"})
    assert stale.status_code == 409
    # A teammate cannot check, and the member cannot check their own.
    for viewer in ("member", "teammate"):
        assert (await call(client, "POST", f"{path}/{record_id}/check", users[viewer],
                           {"version": await version_of(db, target.id)})).status_code in (403, 404)
    checked = await call(client, "POST", f"{path}/{record_id}/check", owner, {"version": await version_of(db, target.id)})
    assert checked.status_code == 200 and checked.json()["record"]["status"] == "checked"
    # Checked: only staff change or remove it.
    assert (await call(client, "PATCH", f"{path}/{record_id}", member,
                       {"version": await version_of(db, target.id), "completed_on": "2026-03-07"})).status_code == 403
    assert (await call(client, "DELETE", f"{path}/{record_id}", member,
                       {"version": await version_of(db, target.id)})).status_code == 403
    staff_edit = await call(client, "PATCH", f"{path}/{record_id}", users["unit_in"],
                            {"version": await version_of(db, target.id), "note": "Seen", "certificate_number": None})
    assert staff_edit.status_code == 200 and staff_edit.json()["record"]["status"] == "checked"
    assert staff_edit.json()["record"]["certificate_number"] is None
    removed = await call(client, "DELETE", f"{path}/{record_id}", owner, {"version": await version_of(db, target.id)})
    assert removed.status_code == 200
    assert await db.scalar(select(TeamTrainingRecord.id).where(TeamTrainingRecord.id == record_id)) is None


async def test_member_removes_own_reported_record_and_check_all(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    path = f"/{team.id}/members/{target.id}/training"
    for key in ("is-200", "is-800"):
        added = await call(client, "POST", path, users["member"],
                           {"version": await version_of(db, target.id), "course_key": key})
        assert added.status_code == 201
    removed = await call(client, "DELETE", f"{path}/{added.json()['record']['id']}", users["member"],
                         {"version": await version_of(db, target.id)})
    assert removed.status_code == 200
    assert (await call(client, "POST", f"{path}/check-all", users["member"],
                       {"version": await version_of(db, target.id)})).status_code == 403
    done = await call(client, "POST", f"{path}/check-all", users["roster_mgr"], {"version": await version_of(db, target.id)})
    assert done.status_code == 200
    statuses = (await db.scalars(select(TeamTrainingRecord.status).where(
        TeamTrainingRecord.membership_id == target.id).execution_options(populate_existing=True))).all()
    assert sorted(statuses) == ["checked", "checked"]
    checked = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "membership.training_checked"))).all()
    assert len(checked) == 2


async def test_record_of_another_member_or_archived_course(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    other = await _record(db, team, first_name="Bea", last_name="Example")
    course = TeamTrainingCourse(team_id=team.id, name="Old class", archived_at=NOW, created_at=NOW, version=1)
    db.add(course)
    await db.commit()
    elsewhere = await call(client, "DELETE", f"/{team.id}/members/{other.id}/training/{record_id}", owner,
                           {"version": await version_of(db, other.id)})
    assert elsewhere.status_code == 404
    archived = await call(client, "POST", f"/{team.id}/members/{target.id}/training", owner,
                          {"version": await version_of(db, target.id), "course_id": course.id})
    assert archived.status_code == 400
    both = await call(client, "POST", f"/{team.id}/members/{target.id}/training", owner,
                      {"version": await version_of(db, target.id), "course_id": course.id, "course_key": "is-100"})
    assert both.status_code == 422


# ========== DERIVED: EXPIRY, MISSING, DUE SOON, LEVELS ==========

async def test_expiry_missing_due_soon_and_levels(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    await start(client, team, owner, "ares_task_book")
    # SKYWARN is on the list at Basic (optional): tick it Required.
    listing = (await call(client, "GET", f"/{team.id}/training", owner)).json()
    sky = next(r for r in listing["requirements"] if r["course_key"] == "skywarn-basic" and r["level"] == "Basic")
    await call(client, "PATCH", f"/{team.id}/training/requirements/{sky['id']}", owner,
               {"version": sky["version"], "required": True})
    today = today_utc()
    path = f"/{team.id}/members/{target.id}/training"
    # An expired SKYWARN record and a newer one due in 10 days: the newest counts.
    old = T.add_months(today, -60)
    soon = T.add_months(today + timedelta(days=10), -24)
    for when in (old, soon):
        await call(client, "POST", path, owner, {"version": await version_of(db, target.id), "course_key": "skywarn-basic",
                                                 "completed_on": when.isoformat()})
    # Basic EmComm with an unknown date: it counts, and never expires.
    await call(client, "POST", path, owner, {"version": await version_of(db, target.id), "course_key": "arrl-basic-emcomm"})
    body = (await call(client, "GET", path, owner)).json()
    sky_records = [r for r in body["records"] if r["course_key"] == "skywarn-basic"]
    assert [r["current"] for r in sky_records] == [True, False]
    assert sky_records[1]["expired"] and not sky_records[0]["expired"] and sky_records[0]["due_soon"]
    assert sky_records[0]["expires_on"] == (today + timedelta(days=10)).isoformat()
    undated = next(r for r in body["records"] if r["course_key"] == "arrl-basic-emcomm")
    assert undated["completed_on"] is None and undated["expires_on"] is None
    # IS-100 (from world), IS-700 missing, Basic EmComm undated, SKYWARN current;
    # Basic's three R tasks are Required too, and not yet done.
    basic_tasks = ["task-obtain-task-book", "task-join-ares-group", "task-technician-license"]
    assert [m["course_key"] for m in body["missing"]] == ["is-700", *basic_tasks]
    assert body["missing"][0]["course"]["url"].endswith("IS-700.b")
    assert [d["course_key"] for d in body["due_soon"]] == ["skywarn-basic"]
    levels = {l["level"]: l for l in body["levels"]}
    assert levels["Basic"]["required_total"] == 7 and levels["Basic"]["required_done"] == 3
    assert levels["Intermediate"]["required_total"] == 0
    assert levels["Intermediate"]["listed_total"] == 20 and levels["Intermediate"]["listed_done"] == 2

    # An expired-only required course is missing.
    newest = (await db.scalars(select(TeamTrainingRecord).where(
        TeamTrainingRecord.membership_id == target.id, TeamTrainingRecord.course_key == "skywarn-basic",
        TeamTrainingRecord.completed_on == soon))).one()
    await call(client, "DELETE", f"{path}/{newest.id}", owner, {"version": await version_of(db, target.id)})
    body = (await call(client, "GET", path, owner)).json()
    assert [m["course_key"] for m in body["missing"]] == ["is-700", "skywarn-basic", *basic_tasks]
    assert body["due_soon"] == []


def test_summary_with_no_levels_and_only_undated_records():
    """NIMS has no levels: every required row counts toward missing."""
    class Row:
        def __init__(self, id, key, required, level=None, level_order=0):
            self.id, self.course_key, self.course_id, self.required = id, key, None, required
            self.level, self.level_order, self.sort_order = level, level_order, id

    class Rec:
        def __init__(self, id, key, done=None):
            self.id, self.course_key, self.course_id, self.completed_on = id, key, None, done

    infos = T.course_infos([])
    reqs = [Row(1, "is-100", True), Row(2, "is-700", True), Row(3, "is-200", False)]
    summary = T.member_summary(reqs, [Rec(1, "is-100"), Rec(2, "is-100")], infos, date(2026, 12, 15), 30)
    assert summary["missing"] == [("key", "is-700")]
    assert summary["levels"] == [{"level": None, "level_order": 0, "required_total": 2, "required_done": 1,
                                  "listed_total": 3, "listed_done": 1}]
    # Two undated records: the newest entered counts.
    assert T.newest([Rec(1, "is-100"), Rec(2, "is-100")]).id == 2
    assert T.newest([Rec(1, "is-100", date(2020, 1, 1)), Rec(2, "is-100")]).id == 1


# ========== ROSTER COUNTS ==========

async def test_roster_counts_for_staff_only_once_training_is_chosen(client, db, owner):
    team, target, users, _, _ = await world(db, owner)
    before = (await call(client, "GET", f"/{team.id}/roster", owner)).json()["members"]
    assert all("training_missing" not in m and "training_due_soon" not in m for m in before)
    await start(client, team, owner, "nims")

    def row(response, membership_id):
        return next(m for m in response.json()["members"] if m["id"] == membership_id)

    staff = await call(client, "GET", f"/{team.id}/roster", users["unit_in"])
    # IS-100 recorded on the target, IS-700 not.
    assert row(staff, target.id)["training_missing"] == 1 and row(staff, target.id)["training_due_soon"] == 0
    # Out of the unit manager's units: no counts.
    roster_mgr = await db.scalar(select(TeamMembership.id).where(TeamMembership.user_id == users["roster_mgr"].id))
    assert "training_missing" not in row(staff, roster_mgr)
    admin = await call(client, "GET", f"/{team.id}/roster", owner)
    assert row(admin, roster_mgr)["training_missing"] == 2
    # A teammate's directory never carries them.
    teammate = await call(client, "GET", f"/{team.id}/roster", users["teammate"])
    assert all("training_missing" not in m and "training_due_soon" not in m for m in teammate.json()["members"])


# ========== HISTORY, DELETION, RETENTION ==========

async def test_history_names_the_course_only(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    path = f"/{team.id}/members/{target.id}/training"
    await call(client, "POST", path, owner, {"version": await version_of(db, target.id), "course_key": "is-700",
                                             "certificate_number": "SECRET-700", "note": "secret note 700"})
    await call(client, "PATCH", f"{path}/{record_id}", owner, {"version": await version_of(db, target.id),
                                                               "certificate_number": "SECRET-NEW"})
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("membership.training_%")))).all()
    assert {r.action for r in rows} == {"membership.training_added", "membership.training_changed"}
    for r in rows:
        assert "SECRET" not in (r.details or "") and "secret" not in (r.details or "") and CERT not in (r.details or "")
        assert "IS-" in r.details
    history = await call(client, "GET", f"/{team.id}/history", owner)
    assert history.status_code == 200 and "SECRET" not in history.text


async def test_account_deletion_clears_the_new_user_columns(db, owner):
    from app.teams.accounts import _clear_team_references, _team_user_columns
    columns = {(t.name, c.name) for t, c in _team_user_columns()}
    assert {("team_training_records", "checked_by_id"), ("team_training_records", "created_by_id"),
            ("team_training_records", "updated_by_id"), ("team_training_courses", "archived_by_id"),
            ("team_training_courses", "created_by_id"), ("team_training_requirements", "created_by_id"),
            ("team_training_requirements", "updated_by_id")} <= columns
    team, target, users, record_id, _ = await world(db, owner)
    record = await db.get(TeamTrainingRecord, record_id)
    record.created_by_id = record.checked_by_id = record.updated_by_id = users["unit_in"].id
    await db.commit()
    await _clear_team_references(db, users["unit_in"].id)
    await db.commit()
    db.expire_all()
    record = await db.get(TeamTrainingRecord, record_id)
    assert record.created_by_id is None and record.checked_by_id is None and record.updated_by_id is None
    # The record itself stays.
    assert record.certificate_number == CERT


async def test_removing_contact_details_keeps_training(client, db, owner):
    """Retention clears a former member's contact details only, as for
    issued items: training records, their certificate numbers and notes stay."""
    team, target, users, record_id, _ = await world(db, owner)
    member = await db.get(TeamMembership, target.id)
    member.stage, member.historical_disposition, member.historical_on = "historical", "left", date(2024, 1, 1)
    await db.commit()
    cleared = await call(client, "POST", f"/{team.id}/members/{target.id}/clear-contact", owner,
                         {"version": member.version})
    assert cleared.status_code == 200, cleared.text
    record = await db.get(TeamTrainingRecord, record_id)
    await db.refresh(record)
    assert record.certificate_number == CERT and record.note == NOTE


async def test_certificate_and_note_are_encrypted_at_rest(db, owner):
    from sqlalchemy import text
    team, target, users, record_id, _ = await world(db, owner)
    raw = (await db.execute(text("SELECT certificate_number, note FROM team_training_records WHERE id = :id"),
                            {"id": record_id})).one()
    assert CERT not in raw[0] and NOTE not in raw[1]
