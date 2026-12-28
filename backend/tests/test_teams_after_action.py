"""Incident reports and the fields they share with an activity's report."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select, text

from app.models import (
    IncidentAfterAction, IncidentAfterActionFile, IncidentTeam, Team, TeamAppointment, TeamHistory, TeamMembership,
    TeamSectionLink, TeamTagBoard,
)
from app.teams import library as L
from app.teams.deletion import purge_due_teams
from app.teams.service import create_team
from tests import incident_gate_cases as gate
from tests.test_section_check_ins import NOW, add, w  # noqa: F401
from tests.test_teams_custom_fields import _record, call
from tests.test_teams_incidents import STORM, attach, i, ok  # noqa: F401

pytestmark = pytest.mark.asyncio
REPORT = "/after-action"
ENTRY = REPORT + "/received"
SEND = REPORT + "/send"
BODY = {"version": 0, "group_name": "Pine", "objectives": "not_met", "not_met_reason": "No power"}
PDF = b"%PDF-1.4 Maine"


async def upload(client, path, user, content=PDF, name="private.pdf"):
    return await call(client, "POST", path, user, files={"file": (name, content, "text/html")})


def board(i, name, **values):
    return TeamTagBoard(team_id=i.team.id, incident_id=i.id, opened_at=NOW, name=name, kind="drill", **values)


async def test_blank_and_activity_defaults(client, db, i):
    i.admin.name, i.admin.callsign = "Dana Pine", "KC1AAA"
    mid = await db.scalar(select(TeamMembership.id).where(
        TeamMembership.team_id == i.team.id, TeamMembership.user_id == i.admin.id))
    activity = board(i, "Practice")
    db.add_all([activity, TeamAppointment(membership_id=mid, title="EC", created_at=NOW),
                TeamAppointment(membership_id=mid, title="Pending", created_at=NOW, pending_since=NOW),
                TeamAppointment(membership_id=mid, title="Former", created_at=NOW, ends_on=NOW.date() - timedelta(days=2))])
    await db.commit()
    page = await ok(client, "GET", i.county + REPORT, i.admin)
    blank = page["blank"]
    assert page["own"] is None and blank["group_name"] == i.team.name
    assert blank["objectives"] is None and blank["starts_from"] is None
    defaults = dict(completed_by="Dana Pine, KC1AAA", position="EC",
                    written_on=datetime.now(ZoneInfo(page["incident"]["timezone"])).date().isoformat())
    path = f"/{i.team.id}/tag-boards/{activity.id}"
    header = await ok(client, "GET", path + "/header", i.admin)
    for key, value in defaults.items():
        assert blank[key] == header[key] == value
    assert not header["has_report"]
    assert (await ok(client, "GET", i.county + REPORT, i.users["member"]))["blank"] is None
    assert not await db.scalar(select(IncidentAfterAction.id))
    assert not await db.scalar(select(IncidentTeam.id).where(IncidentTeam.team_id == i.team.id))
    await db.refresh(activity)
    assert activity.position is activity.written_on is activity.completed_by is None


async def test_activity_old_tab_and_written_text(client, db, i):
    activity = board(i, "Practice")
    previous = board(i, "Earlier", went_well="All", report_version=1)
    db.add_all([activity, previous])
    await db.commit()
    root = f"/{i.team.id}/tag-boards/"
    old = await ok(client, "GET", root + str(previous.id) + "/header", i.admin)
    assert old["has_report"] and old["went_well"] == "All" and old["written_on"] is None
    path = root + str(activity.id) + REPORT
    fields = dict(written_on="2026-01-02", completed_by="Jane, KC1BBB", position="EC", objectives="not_met")
    header = await ok(client, "PUT", path, i.admin, {**fields, "version": 0})
    assert not header["has_report"]
    fields.update(not_met_reason="Power", other="Rain")
    assert (await ok(client, "PUT", path, i.admin, {**fields, "version": 1}))["has_report"]
    first = dict(went_well="Check-ins", to_improve="Power", follow_up="Test again")
    saved = await ok(client, "PUT", path, i.admin, {**first, "version": 2})
    assert {key: saved[key] for key in fields | first} == fields | first
    cleared = await ok(client, "PUT", path, i.admin, {"version": 3, "not_met_reason": None, "other": None})
    assert not cleared["has_report"] and cleared["position"] == "EC"


async def test_starts_from_one_written_activity_only(client, db, i):
    source = board(i, "Shelter", position="Log keeper", objectives="none_set")
    other = board(i, "Net")
    db.add_all([source, other, TeamTagBoard(team_id=i.section, incident_id=i.id, name="Private", opened_at=NOW,
                                           went_well="Section secret")])
    await db.commit()

    async def blank():
        return (await ok(client, "GET", i.county + REPORT, i.admin))["blank"]

    assert (await blank())["starts_from"] is None
    source.follow_up, source.other, source.went_well = "Practice", "Wind", "Coverage"
    await db.commit()
    start = await blank()
    assert start["starts_from"] == {"id": source.id, "name": "Shelter"}
    assert start["other"] == "Wind\n\nWhat happens next:\nPractice"
    assert start["went_well"] == "Coverage" and start["objectives"] == "none_set" and start["position"] is None
    other.not_met_reason = "Late"
    await db.commit()
    assert (await blank())["starts_from"] is None


async def test_closed_incident_send_edit_unlink_and_versions(client, db, i):
    await ok(client, "PUT", i.here, i.lead, {**STORM, "version": 1, "closed": True})
    draft = await ok(client, "PUT", i.county + REPORT, i.admin, BODY)
    assert draft["incident"]["closed_at"] and draft["blank"] is None and draft["own"]["version"] == 1
    assert (await ok(client, "GET", i.county, i.admin))["after_action"] == dict(own="draft", received=None, waiting=None)
    conflict = await call(client, "PUT", i.county + REPORT, i.admin, BODY)
    assert conflict.status_code == 409 and conflict.json()["detail"] == "Someone else changed this. Reload to see their change."
    section = await ok(client, "GET", i.here + REPORT, i.lead)
    assert section["received"] == [] and section["waiting"] == [{"county_id": i.pine.id, "name": i.pine.name}]
    assert (await ok(client, "GET", i.county + REPORT, i.users["teammate"]))["own"] == draft["own"]
    sent = await ok(client, "POST", i.county + SEND, i.admin, {"version": 1})
    assert sent["own"]["sent_at"] and not sent["actions"]["send"]
    assert (await ok(client, "POST", i.county + SEND, i.admin, {"version": 2}))["own"] == sent["own"]
    link = await db.scalar(select(TeamSectionLink).where(TeamSectionLink.team_id == i.team.id))
    link.status, link.ended_at = "ended", NOW
    await db.commit()
    edited = await ok(client, "PUT", i.county + REPORT, i.admin, {**BODY, "version": 2, "other": "Generator"})
    section = await ok(client, "GET", i.here + REPORT, i.lead)
    assert section["received"] == [edited["own"]] and not section["waiting"]
    assert edited["own"]["id"] == draft["own"]["id"]
    assert (await ok(client, "GET", i.here, i.lead))["after_action"] == dict(own="none", received=1, waiting=0)
    assert (await ok(client, "GET", i.county, i.admin))["after_action"]["own"] == "sent"
    history = await db.scalars(select(TeamHistory.details).where(TeamHistory.action.like("incident.after_action%")))
    assert all("Generator" not in value and "No power" not in value for value in history)
    raw = (await db.execute(text("SELECT other, not_met_reason FROM incident_after_actions"))).one()
    assert "Generator" not in raw[0] and "No power" not in raw[1]


async def test_send_requires_content_and_destination(client, i):
    for change in ({"objectives": "yes"}, {"group_name": "  "}, {"other": "x" * 10001}):
        assert (await call(client, "PUT", i.county + REPORT, i.admin, BODY | change)).status_code == 422
    await ok(client, "PUT", i.county + REPORT, i.admin, BODY | {"not_met_reason": "  "})
    assert (await call(client, "POST", i.county + SEND, i.admin, {"version": 1})).status_code == 422
    own = await ok(client, "PUT", i.here + REPORT, i.lead, BODY)
    assert not own["actions"]["send"]
    assert (await ok(client, "GET", i.here, i.lead))["after_action"]["own"] == "written"
    assert (await call(client, "POST", i.here + SEND, i.lead, {"version": 1})).status_code == 400
    assert (await call(client, "POST", i.county + ENTRY, i.admin, BODY)).status_code == 403
    assert (await call(client, "PUT", i.county + REPORT, i.users["member"], BODY)).status_code == 403


async def test_waiting_by_last_station_answer_and_section_entries(client, db, i):
    await attach(client, i, i.net)
    await add(db, i.net, "K1AAA", represents_county_id=i.waldo.id)
    await add(db, i.net, "K1AAA", minutes=1, represents="York County", is_recheck=True)
    await db.commit()
    page = await ok(client, "GET", i.here + REPORT, i.lead)
    assert page["waiting"] == [{"county_id": i.york.id, "name": "York County"}]
    assert len(page["counties"]) == 3
    assert (await ok(client, "GET", i.here, i.lead))["after_action"]["waiting"] == 1
    await ok(client, "PUT", i.here, i.lead, {**STORM, "version": 1, "closed": True})
    fields = {"group_name": "York", "county_id": i.york.id}
    page = await ok(client, "POST", i.here + ENTRY, i.lead, fields)
    row = page["received"][0]
    assert row["on_behalf"] and not page["waiting"] and len(page["counties"]) == 2
    assert (await call(client, "POST", i.here + ENTRY, i.lead, fields)).status_code == 409
    assert (await call(client, "POST", i.here + ENTRY, i.lead, fields | {"county_id": 999})).status_code == 404
    page = await ok(client, "POST", i.here + ENTRY, i.lead, {"group_name": "agency"})
    assert [r["group_name"] for r in page["received"]] == ["agency", "York"]
    path = i.here + ENTRY + f"/{row['id']}"
    await ok(client, "PUT", path, i.lead, fields | {"version": 1, "other": "Wind"})
    assert (await call(client, "DELETE", path + "?version=1", i.lead)).status_code == 409
    for _ in range(2):
        assert (await upload(client, i.here + REPORT + f"/{row['id']}/files", i.lead)).status_code == 201
    folder = L.AFTER_ACTION_DIR / str(i.section)
    assert len(list(folder.iterdir())) == 2
    assert (await ok(client, "DELETE", path + "?version=2", i.lead))["waiting"]
    assert not list(folder.iterdir())


async def test_files_can_be_the_whole_report(client, db, i):
    own = (await ok(client, "PUT", i.county + REPORT, i.admin, {"group_name": "County", "version": 0}))["own"]
    assert (await call(client, "POST", i.county + SEND, i.admin, {"version": 1})).status_code == 422
    suffix = REPORT + f"/{own['id']}/files"
    path = i.county + suffix
    assert (await upload(client, path, i.admin, b"bad")).status_code == 415
    saved = (await upload(client, path, i.admin)).json()["own"]
    first = saved["files"][0]
    assert (first["file_name"], first["size"], first["content_type"]) == ("private.pdf", len(PDF), "application/pdf")
    assert first["added_by"] and saved["version"] == 1  # nobody typing is interrupted
    assert await L.stored_bytes(db, i.team.id) == len(PDF)
    folder = L.AFTER_ACTION_DIR / str(i.team.id)
    old, = folder.iterdir()
    await ok(client, "POST", i.county + SEND, i.admin, {"version": 1})
    # A photo of the second page, added after sending.
    page = (await upload(client, path, i.admin, b"\xff\xd8\xff\xe0 page two", "page 2.jpg")).json()["own"]
    second = page["files"][1]
    assert [f["file_name"] for f in page["files"]] == ["private.pdf", "page 2.jpg"]
    received = (await ok(client, "GET", i.here + REPORT, i.lead))["received"][0]
    assert received["files"] == page["files"] and await L.stored_bytes(db, i.section) == 0
    got = await call(client, "GET", i.here + suffix + f"/{second['id']}", i.lead)
    assert got.content.endswith(b"page two") and got.headers["X-Content-Type-Options"] == "nosniff"
    assert (await call(client, "DELETE", i.here + suffix + f"/{first['id']}", i.lead)).status_code == 404
    left = await ok(client, "DELETE", path + f"/{first['id']}", i.admin)
    assert [f["id"] for f in left["own"]["files"]] == [second["id"]] and not old.exists()
    assert (await call(client, "GET", path + f"/{first['id']}", i.admin)).status_code == 404


async def test_ten_files_each(client, db, i):
    row = await gate.report(db, i.team.id, i.id, gate.DRAFT, NOW)
    await db.commit()
    path = i.county + REPORT + f"/{row.id}/files"
    for _ in range(L.MAX_RECORD_FILES - 1):
        assert (await upload(client, path, i.admin)).status_code == 201
    assert (await upload(client, path, i.admin)).status_code == 409
    assert len(list((L.AFTER_ACTION_DIR / str(i.team.id)).iterdir())) == L.MAX_RECORD_FILES


async def test_gate_text_and_files(client, db, i):
    other_admin, member = i.users["stranger"], i.users["member"]
    other = await create_team(db, other_admin, name="Other County")
    db.add(TeamSectionLink(team_id=other.id, section_team_id=i.section, status="active", requested_at=NOW, accepted_at=NOW))
    await _record(db, await db.get(Team, i.section), member)
    other_path = f"/{other.id}/incidents/{i.id}"
    draft = await gate.report(db, i.team.id, i.id, gate.DRAFT, NOW)
    sent = await gate.report(db, other.id, i.id, gate.SENT, NOW, sent_at=NOW)
    entry = await gate.report(db, i.section, i.id, gate.ENTERED, NOW, on_behalf=True, county_id=i.pine.id)
    local = await gate.report(db, i.section, i.id, "section-own-secret", NOW)
    await db.commit()

    async def hidden(path, user, row):
        for suffix in ("", REPORT):
            got = await call(client, "GET", path + suffix, user)
            assert got.status_code == 200 and row.group_name not in got.text
        for method, route, body in (("GET", REPORT + "/{}/files/%d" % row.file.id, None),
                                    ("DELETE", REPORT + "/{}/files/%d" % row.file.id, None),
                                    ("PUT", ENTRY + "/{}", BODY), ("DELETE", ENTRY + "/{}?version=99", None)):
            got = await call(client, method, path + route.format(row.id), user, body)
            missing = await call(client, method, path + route.format(9999), user, body)
            assert got.status_code == missing.status_code == 404 and got.content == missing.content
        assert (await upload(client, path + REPORT + f"/{row.id}/files", user)).status_code == 404

    await hidden(i.here, i.lead, draft)
    await hidden(i.county, i.admin, sent)
    await hidden(i.here, member, sent)
    await hidden(i.county, i.admin, entry)
    await hidden(other_path, other_admin, local)
    section = await ok(client, "GET", i.here + REPORT, i.lead)
    assert {r["id"] for r in section["received"]} == {sent.id, entry.id}
    ordinary = await ok(client, "GET", i.here + REPORT, member)
    assert ordinary["own"]["id"] == local.id and ordinary["received"] == ordinary["waiting"] == ordinary["counties"] == []
    assert (await ok(client, "GET", i.here, member))["after_action"] == dict(own="written", received=None, waiting=None)
    for path, user, row in ((i.here, i.lead, sent), (i.here, i.lead, entry), (i.county, i.admin, draft)):
        assert row.group_name in (await call(client, "GET", path + REPORT + f"/{row.id}/files/{row.file.id}", user)).text
    # A file is reached through its own report only.
    assert (await call(client, "GET", i.here + REPORT + f"/{entry.id}/files/{draft.file.id}", i.lead)).status_code == 404


async def test_archived_and_support_reads(client, db, i):
    await ok(client, "PUT", i.county + REPORT, i.admin, BODY)
    sent = (await ok(client, "POST", i.county + SEND, i.admin, {"version": 1}))["own"]
    section = await db.get(Team, i.section)
    section.archived_at = i.team.archived_at = NOW
    await db.commit()
    for path, user in ((i.county, i.admin), (i.here, i.lead), (i.here, i.users["support"])):
        page = await ok(client, "GET", path + REPORT, user)
        assert not any(page["actions"].values())
        assert (page["own"] or page["received"][0]) == sent
        assert (await call(client, "PUT", path + REPORT, user, BODY)).status_code == 403
    assert (await ok(client, "GET", i.here, i.lead))["after_action"]["received"] == 1
    assert (await upload(client, i.county + REPORT + f"/{sent['id']}/files", i.admin)).status_code == 403


@pytest.mark.parametrize("deleted", ["section", "county"])
async def test_purge_removes_attachments_across_teams(client, db, i, deleted):
    row = await gate.report(db, i.team.id, i.id, gate.SENT, NOW, sent_at=NOW)
    team = await db.get(Team, i.section) if deleted == "section" else i.team
    team.archived_at, team.delete_after = NOW, NOW - timedelta(days=1)
    await db.commit()
    path = L.file_path(i.team.id, row.file.stored_name, L.AFTER_ACTION_DIR)
    assert path.is_file()
    assert await purge_due_teams(db, NOW) == [team.id]
    assert not path.exists() and not await db.scalar(select(func.count(IncidentAfterAction.id)))
    assert not await db.scalar(select(func.count(IncidentAfterActionFile.id)))


async def test_removing_county_and_account_keeps_report_and_label(client, db, i):
    from app.teams.accounts import unlink_deleted_account

    await ok(client, "PUT", i.county + REPORT, i.admin, BODY)
    sent = (await ok(client, "POST", i.county + SEND, i.admin, {"version": 1}))["own"]
    removed = await call(client, "DELETE", f"/{i.section}/counties/{i.pine.id}?version=1", i.lead)
    assert removed.status_code == 204
    await unlink_deleted_account(db, i.admin)
    await db.commit()
    row = await db.get(IncidentAfterAction, sent["id"])
    assert row.county_id is row.updated_by_id is row.sent_by_id is None
    assert row.updated_by_label == sent["updated_by"]
    received = (await ok(client, "GET", i.here + REPORT, i.lead))["received"]
    assert received == [sent | {"county_id": None}]


async def test_failed_commit_leaves_the_files_as_they_were(client, db, i, monkeypatch):
    from sqlalchemy.ext.asyncio import AsyncSession

    row = await gate.report(db, i.team.id, i.id, gate.DRAFT, NOW)
    await db.commit()
    path = i.county + REPORT + f"/{row.id}/files"
    original = L.file_path(i.team.id, row.file.stored_name, L.AFTER_ACTION_DIR)

    async def fail(self):
        raise RuntimeError("commit failed")

    monkeypatch.setattr(AsyncSession, "commit", fail)
    with pytest.raises(RuntimeError, match="commit failed"):
        await upload(client, path, i.admin)
    assert list(original.parent.iterdir()) == [original]
    with pytest.raises(RuntimeError, match="commit failed"):
        await call(client, "DELETE", path + f"/{row.file.id}", i.admin)
    assert original.is_file()
    assert await db.scalar(select(IncidentAfterActionFile.stored_name)) == original.name


async def test_summary_query_and_support_log(client, db, engine, i):
    from sqlalchemy import event
    from app.models import AuditEvent

    for number in range(5):
        db.add(IncidentAfterAction(incident_id=i.id, team_id=i.section, group_name=str(number),
                                   on_behalf=True, created_at=NOW, updated_at=NOW, other="Secret"))
    await db.commit()
    queries = []

    def count(connection, cursor, statement, params, context, many):
        if "incident_after_actions" in statement:
            queries.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", count)
    try:
        page = await ok(client, "GET", i.here, i.lead)
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", count)
    assert page["after_action"]["received"] == 5 and len(queries) == 1 and "other" not in queries[0]
    await ok(client, "GET", i.here + REPORT, i.users["support"])
    assert await db.scalar(select(AuditEvent.id).where(
        AuditEvent.action == "team.support_read", AuditEvent.target_id == i.section))


async def test_waiting_excludes_demo_and_matches_team_added_later(client, db, i):
    i.net.is_demo = True
    i.net.incident_id = i.id
    await add(db, i.net, "K1DEMO", represents_county_id=i.york.id)
    i.pine.team_id = None
    await db.commit()
    await ok(client, "PUT", i.county + REPORT, i.admin, BODY)
    sent = await ok(client, "POST", i.county + SEND, i.admin, {"version": 1})
    assert sent["own"]["county_id"] is None
    i.pine.team_id = i.team.id
    await db.commit()
    assert (await ok(client, "GET", i.here, i.lead))["after_action"]["waiting"] == 0
    section = await ok(client, "GET", i.here + REPORT, i.lead)
    assert not section["waiting"] and i.pine.id not in {c["id"] for c in section["counties"]}
    duplicate = await call(client, "POST", i.here + ENTRY, i.lead, BODY | {"county_id": i.pine.id})
    assert duplicate.status_code == 409


async def test_defaults_are_per_viewer_on_live_board(db, i):
    from app.teams.tag_boards import live_updates

    activity = board(i, "Practice")
    i.admin.name, i.admin.callsign = "Dana", "K1AAA"
    manager, reader = i.users["roster_mgr"], i.users["member"]
    manager.name, manager.callsign = "Alex", "K1BBB"
    db.add(activity)
    await db.commit()
    messages = await live_updates(db, activity, [i.admin.id, manager.id, reader.id])
    assert messages[i.admin.id]["data"]["completed_by"] == "Dana, K1AAA"
    assert messages[manager.id]["data"]["completed_by"] == "Alex, K1BBB"
    assert messages[reader.id]["data"]["completed_by"] is None
