"""Training in imports, the members template, roster exports, the member's
own download and Needs attention (TEAM-MANAGEMENT-NOTES.md 5.9; roadmap
M3-2 part B).

A team that never chooses its training imports, exports and downloads its
template exactly as before (the roster snapshot test holds the rest). Once
it chooses, a column per built-in course reads a date (completed then) or
yes (date unknown); blank and no add nothing; imported records are
reported; importing the same file again adds nothing; reversing removes
what the import added unless someone changed or checked it since.

Synthetic data only: example.com addresses, invented callsigns.
"""
import csv
import io
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models import TeamHistory, TeamMembership, TeamTrainingRecord
from app.teams.review import today_utc
from app.teams.training import add_months
from tests.test_teams_import import call, commit, csv_bytes, make_team, make_user, mapped, record, rows_of, upload

pytestmark = pytest.mark.asyncio


async def choose(client, team, owner, start="nims"):
    listing = (await call(client, "GET", f"/{team.id}/training", owner)).json()
    response = await call(client, "PUT", f"/{team.id}/training/start", owner,
                          {"version": listing["start_version"], "start": start})
    assert response.status_code == 200, response.text
    return response.json()


async def records(db, membership_id):
    return (await db.scalars(select(TeamTrainingRecord).where(TeamTrainingRecord.membership_id == membership_id)
                             .order_by(TeamTrainingRecord.id).execution_options(populate_existing=True))).all()


# ========== IMPORT ==========

async def test_no_training_columns_before_the_team_chooses(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    data = csv_bytes("First,Last,IS-100", "Ada,Doe,2024-02-10")
    batch = (await upload(client, team, owner, data)).json()
    assert "IS-100" not in batch["suggested_mapping"]["columns"]
    keys = {t["key"] for t in batch["targets"]}
    assert keys and not any(k.startswith("training:") for k in keys)


async def test_import_adds_reported_records_never_twice_and_reverses(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    await choose(client, team, owner)
    bea = await record(db, team, first_name="Bea", last_name="Roe")
    db.add(TeamTrainingRecord(membership_id=bea.id, course_key="is-700", completed_on=date(2023, 5, 1),
                              status="checked", created_at=bea.created_at, version=1))
    await db.commit()
    # Headings as a spreadsheet writes them: the catalog's aliases.
    data = csv_bytes("Key,First,Last,IS 100,ICS-700,SKYWARN",
                     "a,Ada,Doe,2024-02-10,Yes,",
                     "b,Bea,Roe,y,2023-05-01,no")
    upload_response = await upload(client, team, owner, data)
    suggested = upload_response.json()["suggested_mapping"]["columns"]
    assert suggested["IS 100"] == "training:is-100" and suggested["SKYWARN"] == "training:skywarn-basic"
    columns = {"Key": "key", "First": "first_name", "Last": "last_name", "IS 100": "training:is-100",
               "ICS-700": "training:is-700", "SKYWARN": "training:skywarn-basic"}
    batch = await mapped(client, team, owner, data, columns)
    rows = await rows_of(client, team, owner, batch["id"])
    # Bea is matched by name for review; accept the match.
    bea_row = next(r for r in rows if r["row_number"] == 3)
    assert bea_row["outcome"] == "review"
    detail = (await call(client, "GET", f"/{team.id}/imports/{batch['id']}", owner)).json()
    decided = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/rows/{bea_row['id']}", owner,
                         {"version": detail["version"], "decision": "accept", "match_membership_id": bea.id})
    assert decided.status_code == 200, decided.text
    rows = {r["row_number"]: r for r in await rows_of(client, team, owner, batch["id"])}
    ada_items = {i["field"]: i for i in rows[2]["items"]}
    assert ada_items["training:is-100"]["action"] == "set" and ada_items["training:is-700"]["new"] is True
    bea_items = {i["field"]: i for i in rows[3]["items"]}
    # Bea already has IS-700 on that date: nothing added. "no" adds nothing at all.
    assert bea_items["training:is-700"]["action"] == "same" and bea_items["training:is-100"]["action"] == "set"
    assert "training:skywarn-basic" not in bea_items
    batch = (await call(client, "GET", f"/{team.id}/imports/{batch['id']}", owner)).json()
    committed = await commit(client, team, owner, batch)
    assert committed["counts"]["created"] == 1 and committed["counts"]["updated"] == 1

    ada = await db.scalar(select(TeamMembership).where(TeamMembership.team_id == team.id,
                                                       TeamMembership.id.not_in([bea.id]),
                                                       TeamMembership.user_id.is_(None)))
    ada_records = await records(db, ada.id)
    assert {(r.course_key, r.completed_on, r.status) for r in ada_records} == {
        ("is-100", date(2024, 2, 10), "reported"), ("is-700", None, "reported")}
    bea_records = await records(db, bea.id)
    assert {(r.course_key, r.completed_on, r.status) for r in bea_records} == {
        ("is-700", date(2023, 5, 1), "checked"), ("is-100", None, "reported")}
    history = (await db.scalars(select(TeamHistory.details).where(TeamHistory.action == "membership.training_added"))).all()
    assert len(history) == 3 and all('"how": "import"' in h for h in history)

    # The same file again adds nothing.
    again = await mapped(client, team, owner, data, columns)
    again_rows = {r["row_number"]: r for r in await rows_of(client, team, owner, again["id"])}
    assert again_rows[2]["outcome"] == "unchanged" and again_rows[3]["outcome"] == "unchanged"
    assert all(i["action"] == "same" for r in again_rows.values() for i in r["items"] if i["field"].startswith("training:"))

    # Reverse the first import: Bea's IS-100 record goes; once checked, it stays.
    bea_is100 = next(r for r in bea_records if r.course_key == "is-100")
    reversed_ = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/reverse", owner,
                           {"version": (await call(client, "GET", f"/{team.id}/imports/{batch['id']}", owner)).json()["version"]})
    assert reversed_.status_code == 200, reversed_.text
    assert await db.scalar(select(TeamTrainingRecord.id).where(TeamTrainingRecord.id == bea_is100.id)) is None
    assert {r.course_key for r in await records(db, bea.id)} == {"is-700"}
    # Ada's record was created by the import and is removed with its records.
    assert await db.scalar(select(TeamTrainingRecord.id).where(TeamTrainingRecord.membership_id == ada.id)) is None


async def test_reverse_keeps_a_record_checked_since(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    await choose(client, team, owner)
    bea = await record(db, team, first_name="Bea", last_name="Roe")
    data = csv_bytes("Key,First,Last,IS-100.c", "b,Bea,Roe,2024-02-10")
    from app.models import TeamExternalKey
    db.add(TeamExternalKey(team_id=team.id, namespace="Roster spreadsheet", kind="member", key="b",
                           record_id=bea.id, created_at=bea.created_at))
    await db.commit()
    batch = await mapped(client, team, owner, data, {"Key": "key", "First": "first_name", "Last": "last_name",
                                                     "IS-100.c": "training:is-100"})
    await commit(client, team, owner, batch)
    added = (await records(db, bea.id))[0]
    version = await db.scalar(select(TeamMembership.version).where(TeamMembership.id == bea.id)
                              .execution_options(populate_existing=True))
    checked = await call(client, "POST", f"/{team.id}/members/{bea.id}/training/{added.id}/check", owner,
                         {"version": version})
    assert checked.status_code == 200
    detail = (await call(client, "GET", f"/{team.id}/imports/{batch['id']}", owner)).json()
    reversed_ = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/reverse", owner, {"version": detail["version"]})
    assert reversed_.json()["counts"]["reversal"] == {"reversed": 0, "kept": 1}
    assert [r.id for r in await records(db, bea.id)] == [added.id]


async def test_bad_training_cells(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    await choose(client, team, owner)
    future = (today_utc() + timedelta(days=30)).isoformat()
    data = csv_bytes("First,IS-100,IS-700", f"Ada,someday,{future}")
    batch = await mapped(client, team, owner, data, {"First": "first_name", "IS-100": "training:is-100",
                                                     "IS-700": "training:is-700"})
    row = (await rows_of(client, team, owner, batch["id"]))[0]
    assert row["outcome"] == "error"
    assert {m["text"] for m in row["messages"]} == {"Enter a date like 2026-12-08, or yes.", "The date can't be in the future."}


# ========== TEMPLATE ==========

def read_template(response):
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"), newline="")))
    return rows[1], rows[2:]


async def test_template_columns_follow_the_adopted_list(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    path = f"/{team.id}/imports/template.csv"
    before, _ = read_template(await call(client, "GET", path, owner))
    await choose(client, team, owner, "blank")
    blank, _ = read_template(await call(client, "GET", path, owner))
    assert blank == before  # chosen, but nothing on the list: no training columns
    await choose(client, team, owner, "nims")
    headings, rows = read_template(await call(client, "GET", path, owner, params={"example": "true"}))
    added = headings[len(before):]
    assert added == ["IS-100", "IS-700", "IS-200", "IS-800"]
    first = headings.index("IS-100")
    assert [r[first] for r in rows] == ["2024-02-10", "2026-10-05", ""]
    assert [r[first + 1] for r in rows] == ["2024-03-02", "Yes", ""]
    assert all(r[first + 2] == "" and r[first + 3] == "" for r in rows)
    # The example file imports with no manual mapping, training columns included.
    example = (await call(client, "GET", path, owner, params={"example": "true"})).content
    batch = (await upload(client, team, owner, example, name="example.csv")).json()
    assert batch["suggested_mapping"]["columns"]["IS-100"] == "training:is-100"


# ========== EXPORTS AND THE OWN DOWNLOAD ==========

async def test_export_training_columns(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    preview = (await call(client, "GET", f"/{team.id}/roster/export/preview?kind=staff", owner)).json()
    assert not any(c["group"] == "training" for c in preview["available"])
    await choose(client, team, owner, "ares_task_book")
    today = today_utc()
    ada = await record(db, team, first_name="Ada", last_name="Doe")
    for key, done in (("is-100", date(2026, 3, 4)), ("is-700", None),
                      ("skywarn-basic", add_months(today, -30)), ("skywarn-basic", add_months(today, -40))):
        db.add(TeamTrainingRecord(membership_id=ada.id, course_key=key, completed_on=done, status="checked",
                                  note="secret note", created_at=ada.created_at, version=1))
    await db.commit()
    preview = (await call(client, "GET", f"/{team.id}/roster/export/preview?kind=staff", owner)).json()
    training = [c for c in preview["available"] if c["group"] == "training"]
    assert training[0] == {"key": "training:is-100", "label": "IS-100", "group": "training"}
    assert len({c["key"] for c in training}) == len(training)
    # Off by default.
    assert not any(c["key"].startswith("training:") for c in preview["columns"])
    directory = (await call(client, "GET", f"/{team.id}/roster/export/preview?kind=directory", owner)).json()
    assert not any(c["group"] == "training" for c in directory["available"])
    fields = "name,training:is-100,training:is-700,training:skywarn-basic,training:is-200"
    response = await call(client, "GET", f"/{team.id}/roster/export.csv?kind=staff&fields={fields}", owner)
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    row = next(r for r in rows if r["Name"].startswith("Ada"))
    expired = add_months(add_months(today, -30), 24).isoformat()
    assert row["IS-100"] == "2026-03-04" and row["IS-700"] == "date unknown"
    assert row["SKYWARN Basic"] == f"expired {expired}" and row["IS-200"] == ""
    assert "secret note" not in response.text


async def test_own_download_has_records_without_notes(client, db):
    owner = await make_user(db, "owner")
    member_user = await make_user(db, "member")
    team = await make_team(db, owner)
    member = await record(db, team, user=member_user)
    plain = (await call(client, "GET", f"/{team.id}/me/export.json", member_user)).json()
    assert "training_records" not in plain
    db.add(TeamTrainingRecord(membership_id=member.id, course_key="is-100", completed_on=date(2026, 3, 4),
                              certificate_number="CERT-1", note="secret note", status="checked",
                              created_at=member.created_at, version=1))
    await db.commit()
    response = await call(client, "GET", f"/{team.id}/me/export.json", member_user)
    records_ = response.json()["training_records"]
    assert records_[0]["course"].startswith("IS-100") and records_[0]["certificate_number"] == "CERT-1"
    assert "note" not in records_[0] and "secret note" not in response.text


# ========== NEEDS ATTENTION ==========

async def test_attention_counts_members_needing_training(client, db):
    owner = await make_user(db, "owner")
    member_user = await make_user(db, "member")
    team = await make_team(db, owner)

    async def training_row(user):
        rows = (await call(client, "GET", f"/{team.id}/attention", user)).json()["items"]
        return next((r for r in rows if r["kind"] == "training"), None)

    ada = await record(db, team, user=member_user)
    assert await training_row(owner) is None
    await choose(client, team, owner, "ares_task_book")
    row = await training_row(owner)
    # Ada and the founder's own record miss the Basic courses.
    assert row["missing"] == 2 and row["count"] == 2 and row.get("due_soon") == 0
    listing = (await call(client, "GET", f"/{team.id}/training", owner)).json()
    sky = next(r for r in listing["requirements"] if r["course_key"] == "skywarn-basic" and r["level"] == "Basic")
    await call(client, "PATCH", f"/{team.id}/training/requirements/{sky['id']}", owner,
               {"version": sky["version"], "required": True})
    due_on = today_utc() + timedelta(days=5)
    # Basic's Required rows: its R courses and its R tasks.
    for key in ("is-100", "is-700", "arrl-basic-emcomm", "task-obtain-task-book", "task-join-ares-group",
                "task-technician-license"):
        db.add(TeamTrainingRecord(membership_id=ada.id, course_key=key, status="checked",
                                  created_at=ada.created_at, version=1))
    db.add(TeamTrainingRecord(membership_id=ada.id, course_key="skywarn-basic", completed_on=add_months(due_on, -24),
                              status="checked", created_at=ada.created_at, version=1))
    await db.commit()
    row = await training_row(owner)
    assert row["missing"] == 1 and row["due_soon"] == 1 and row["count"] == 2 and row["on"] == due_on.isoformat()
    # A member sees no staff row.
    assert await training_row(member_user) is None
