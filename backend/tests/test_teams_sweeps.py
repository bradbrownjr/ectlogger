"""Antenna evidence, custody, corrections and server actions, using synthetic equipment."""
import json
from datetime import date
from types import SimpleNamespace as Row

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select, text

from app import schemas as S
from app.models import (AuditEvent, TeamAntennaSweep, TeamAssetCustodyEvent, TeamHistory,
                        TeamMaintenanceRecord)
from app.teams import library as L, sweeps as W
from tests import sweep_gate_cases as G, test_teams_custody as C, test_teams_gate as gate


def test_snapshot_and_setup_identity():
    antenna = Row(id=1, name="Old antenna", category="antenna", make="Example", model="J")
    data = S.AntennaSetup(name="Field", component_ids=[1], location_id=3)
    snapshot = W.setup_snapshot(data, {1: antenna}, {3: Row(name="Hill")})
    antenna.name = "New label"
    new = W.setup_snapshot(data, {1: antenna}, {3: Row(name="Hilltop")})
    assert snapshot["components"][0]["name"] == "Old antenna" and snapshot["location_name"] == "Hill"
    assert not W.setup_changed(snapshot, new)
    for change in (dict(installation="Pole"), dict(components=[]), dict(location_id=None, place="Field")):
        assert W.setup_changed(snapshot, {**new, **change})


def test_partner_order_alignment_and_differences():
    def row(i, edition, purpose="periodic", corrects=None):
        return Row(id=i, tested_on=date(2024, 2, i), version_id=edition, purpose=purpose, corrects_id=corrects)
    first, baseline, newer, last = row(1, 1), row(2, 1, "baseline"), row(3, 1), row(4, 2)
    effective = W.effective_sweeps([baseline, last, newer, first])
    assert W.comparison_partner(newer, effective) == baseline
    assert W.comparison_partner(last, effective) == newer
    assert W.comparison_partner(baseline, effective) == first
    correction = row(5, 1, "baseline", 2)
    correction.tested_on = baseline.tested_on
    corrected = W.effective_sweeps(effective + [correction])
    assert baseline not in corrected and W.comparison_partner(newer, corrected) == correction
    assert W.sweep_needed(2, newer, []) == ["Setup changed since the last sweep"]
    assert W.sweep_needed(2, None, []) == ["Not swept"]
    assert W.sweep_needed(2, last, [("Cable", "Kit", "2024-02-12")]) == ["Cable left Kit on 2024-02-12"]
    left = S.AntennaSweepInput(**G.EVIDENCE).model_dump()
    right = {**left, "instrument": "Other", "measurement_point": "Feed point", "weather_surroundings": "Rain",
             "readings": [dict(frequency_mhz=145, swr=1.2), dict(frequency_mhz=146, swr=1.7)]}
    left["readings"].append(dict(frequency_mhz=147, swr=1.8))
    compared = W.compare({**left, "version": 1}, {**right, "version": 2})
    assert compared["differences"] == ["Different setup (version 1 and version 2)", "Different measurement point",
                                       "Different instrument", "Different conditions"]
    assert [(r["frequency_mhz"], r["left"] is not None, r["right"] is not None) for r in compared["readings"]] == [
        (145, False, True), (146, True, True), (147, True, False)]


@pytest.mark.parametrize("ext,content", [
    ("png", b"\x89PNG\r\n\x1a\n"), ("jpg", b"\xff\xd8\xff"), ("pdf", b"%PDF-1.4"),
    ("txt", b"Notes"), ("csv", b"MHz,SWR"), ("s1p", b"# GHz S RI R 50\n1 0 0"),
    ("s2p", b"# MHz S RI R 50\n146 0 0 1 0 1 0 0 0")])
def test_upload_types(ext, content):
    assert L.check_upload("Evidence." + ext.upper(), content, L.SWEEP_TYPES)[0] == ext
    if ext in ("s1p", "s2p"):
        with pytest.raises(HTTPException) as refused:
            L.check_upload("Evidence." + ext, content)
        assert refused.value.status_code == 415


@pytest.mark.asyncio
async def test_sweep_lifecycle(client, db):
    w = await C.build(db)
    kit = await C.add(client, w, name="Backpack kit", category="kit")
    item = await C.add(client, w, name="Feed line", category="cable", parent_id=kit["id"], condition="out_of_service")
    other = await C.add(client, w, name="Antenna", category="antenna", parent_id=kit["id"])
    root = f"/api/teams/{w.T}"
    asset = root + f"/assets/{item['id']}"
    systems = root + "/antenna-systems"
    setup = dict(name="Field installation", component_ids=[item["id"]], kit_id=kit["id"])
    async def call(method, url, payload=None, who="admin", status=200):
        r = await client.request(method, url, headers=C.headers(w.u[who]), json=payload)
        assert r.status_code == status, r.text
        return r.json()

    async def count(model):
        return await db.scalar(select(func.count()).select_from(model))

    async def moves():
        return [(x.id, x.version, x.held_by_membership_id, x.parent_id, x.status) for x in
                (await db.execute(text("SELECT id,version,held_by_membership_id,parent_id,status FROM team_assets ORDER BY id"))).all()]

    before = await moves()
    created = await call("POST", systems, setup, status=201)
    url = systems + f"/{created['id']}"
    assert (await call("GET", url))["reasons"] == ["Not swept"]
    assert not any(r["kind"].startswith("antenna") for r in (await call("GET", root + "/attention"))["items"])
    base = await call("POST", url + "/sweeps", {**G.EVIDENCE, "purpose": "baseline"}, status=201)
    assert base["record_id"] is None and await count(TeamMaintenanceRecord) == 0
    assert await moves() == before
    # Renaming a component and editing only the system notes/name leave the frozen edition alone.
    await call("PATCH", asset, {"version": item["version"], "name": "Replacement label"})
    setup.update(name="Renamed setup", notes="private notes")
    assert (await call("PUT", url + "?version=1", setup))["setup_version"] == 1
    assert (await call("GET", url + "/versions"))[0]["components"][0]["name"] == "Feed line"
    for number, change in enumerate((dict(component_ids=[item["id"], other["id"]]), dict(place="Hill"),
                                     dict(installation="Mast")), 2):
        setup.update(change)
        assert (await call("PUT", url + f"?version={number}", setup))["setup_version"] == number
    assert (await call("GET", url))["reasons"] == ["Setup changed since the last sweep"]
    assert (await call("GET", url + f"/sweeps/{base['id']}"))["version"] == 1
    assert {r["kind"] for r in (await call("GET", root + "/attention"))["items"]} >= {"antenna_sweep_needed"}
    task = dict(name="Sweep after repair", impact="blocking", responsible_id=w.m["other"],
                first_due_on="2024-01-10", interval_count=1, interval_unit="months")
    task_id = (await call("POST", asset + "/maintenance/tasks", task, status=201))["task_id"]
    data = {**G.EVIDENCE, "result": "fail", "task_id": task_id, "past_record": True, "source": "Field notebook"}
    before = await moves()
    event_count = await count(TeamAssetCustodyEvent)
    attempt = await call("POST", url + "/sweeps", data, who="other", status=201)
    path = url + f"/sweeps/{attempt['id']}"
    assert await count(TeamMaintenanceRecord) == 1
    failed = await call("GET", path)
    assert failed["review"] == "reported" and failed["readings"][0]["above_limit"]
    assert (await call("GET", asset + "/maintenance"))["tasks"][0]["due_on"] == task["first_due_on"]
    await call("PATCH", asset, {"version": (await C.get(client, w, item))["version"], "condition": "good"}, status=409)
    work = (await call("GET", asset + "/maintenance/records"))[0]
    assert work["findings"] == "Antenna sweep 2024-01-10, 1 readings\nsweep-summary-b-secret"
    assert work["past_record"] and work["source"] == data["source"] and work["performer_name"] == data["operator_name"]
    assert not work["may_correct"]
    paired = await call("GET", path + "/compare")
    assert paired["right"]["id"] == base["id"] and paired["differences"] == ["Different setup (version 4 and version 1)"]
    correction = await call("POST", path + "/corrections", {**data, "result": "pass"}, who="other", status=201)
    assert await count(TeamMaintenanceRecord) == 2
    corrected = await db.get(TeamMaintenanceRecord, correction["record_id"])
    assert corrected.corrects_id == work["id"] and corrected.result == "pass"
    assert (await call("GET", asset + "/maintenance"))["tasks"][0]["last_passed"] == data["tested_on"]
    path2 = url + f"/sweeps/{correction['id']}"
    result = await call("GET", path2)
    assert result["result"] == "pass" and result["readings"][0]["above_limit"]
    assert (await call("GET", path))["superseded"]
    await call("GET", path + "/compare", status=409)
    assert next(r for r in (await call("GET", root + "/attention"))["items"] if r["kind"] == "antenna_sweep_review")["count"] == 1
    await call("POST", path2 + "/review", {"outcome_note": "Private review outcome"})
    await call("POST", path2 + "/corrections", data, who="other", status=403)
    assert await moves() == before and await count(TeamAssetCustodyEvent) == event_count
    # Custody removes the component. The configuration keeps its version and reports the departure.
    moved = await C.post(client, w, item, "transfer", to={"kind": "location", "place": "Bench"})
    assert moved.status_code == 201, moved.text
    current = await call("GET", url)
    assert len(current["reasons"]) == 1 and current["reasons"][0].startswith("Replacement label left Backpack kit on ")
    assert current["setup_version"] == 4
    await C.consistent(db)
    private_history = (await db.scalars(select(TeamHistory.details).where(TeamHistory.action.like("asset.sweep_%")))).all()
    assert private_history and all(set(json.loads(h)) == {"system_id", "name", "result", "sweep_id"} for h in private_history)
    raw = (await db.execute(text("SELECT evidence, outcome_note FROM team_antenna_sweeps"))).all()
    assert all(secret not in str(raw) for secret in ("Field notebook", "Synthetic analyzer", "Private review", "146.0"))


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["admin", "equipment", "component", "kit_holder", "responsible", "backup",
                                  "recorder", "teammate", "roster", "section", "support", "stranger", "archived"])
async def test_role_matrix(client, db, role):
    w = await gate.build(db)
    users = await G.seed(client, db, w)
    users.update(admin=w.uid["b_admin"], archived=w.uid["b_admin"], teammate=w.uid["b_member"],
                 roster=w.uid["b_unit_mgr"], support=w.uid["site_admin"], section=w.uid["s_admin"], stranger=w.uid["stranger"])
    if role == "archived":
        w.b.archived_at = gate.NOW
        await db.commit()
    staff = role in ("admin", "equipment")
    full = role in ("admin", "equipment", "component", "kit_holder", "support", "archived")
    see = full or role in ("responsible", "backup", "recorder")
    member = role not in ("section", "stranger")
    # The gate's sweep names a task, so recording it needs the maintenance
    # rule too: holders who are not assignees record only without a task.
    can_record = staff or role in ("responsible", "backup")
    # The recorder is no longer the task's assignee, so may attach but not correct.
    can_correct = staff
    can_attach = staff or role == "recorder"
    flags = {}
    summary_actions = {}
    sweep_actions = {}
    review_id = await db.scalar(select(func.min(TeamAntennaSweep.id)))
    # Probe review on the baseline. Correct the second entry after attaching, and archive last.
    routes = sorted(gate.SWEEP_CASES, key=lambda pair: (pair[0] != "GET", pair[1].endswith("/archive"),
                    pair[1].endswith("/corrections"), pair[1].endswith("/review"), pair[0] == "PUT", pair[1]))
    for method, path in routes:
        case = gate.SWEEP_CASES[method, path]
        params = case.params(w)
        body = await case.body(db, w) if case.body else None
        if path.endswith("/review"):
            params["sweep_id"] = review_id
        if path.endswith("/archive"):
            body = {"version": 2}
        url = gate._url(path, params, case.query)
        response = await gate._call(client, method, url, users[role], body)
        key = (method, path)
        if method == "GET":
            expected = member if path in (G.SYSTEMS, G.KIT, G.SYSTEM) else full if path.endswith("/versions") else see
        elif path == G.SWEEPS:
            expected = can_record
        elif path.endswith("/corrections"):
            expected = can_correct
        elif path.endswith("/attachments"):
            expected = can_attach
        else:
            expected = staff
        assert response.is_success == expected, (role, key, response.status_code, response.text[:300])
        if key in flags:
            assert flags[key] == response.is_success, (role, key)
        if not response.is_success:
            assert response.status_code in (403, 404)
            continue
        if method == "GET" and path in (G.SYSTEMS, G.KIT):
            listing = response.json()
            flags["POST", G.SYSTEMS] = listing["actions"]["create"]
            assert listing["actions"]["create"] == staff
            item = listing["items"][0]
            assert ("components" in item) == full
            if not full:
                assert not {"kit_id", "reasons", "installation", "notes"}.intersection(item)
        if key == ("GET", G.SYSTEM):
            summary_actions = response.json()["actions"]
            assert summary_actions["read_setup"] == full
            assert summary_actions["record_without_task"] == (staff or role in ("component", "kit_holder"))
            flags.update({("PUT", G.SYSTEM): summary_actions["edit"], ("POST", G.SYSTEM + "/archive"): summary_actions["archive"],
                          ("POST", G.SWEEPS): w.ids["task_id"] in [t["task_id"] for t in response.json().get("tasks", [])],
                          ("GET", G.SWEEPS): summary_actions["list_sweeps"],
                          ("GET", G.SYSTEM + "/versions"): summary_actions["versions"]})
            # Assignees have the task choice without gaining setup or unrelated evidence.
            if role in ("responsible", "backup"):
                assert [t["task_id"] for t in response.json()["tasks"]] == [w.ids["task_id"]]
        if key == ("GET", G.SWEEPS):
            listing = response.json()
            sweep_actions = listing["items"][0]["actions"]
            flags.update({("GET", G.SWEEP): sweep_actions["read"], ("GET", G.SWEEP + "/compare"): sweep_actions["compare"],
                          ("GET", G.SWEEP + "/attachments/{document_id}"): sweep_actions["download"],
                          ("POST", G.SWEEP + "/corrections"): sweep_actions["correct"],
                          ("POST", G.SWEEP + "/review"): sweep_actions["review"],
                          ("POST", G.SWEEP + "/attachments"): sweep_actions["upload"]})
        if key == ("GET", G.SWEEP + "/attachments/{document_id}"):
            assert response.content.startswith(b"# MHz")
            assert response.headers["content-disposition"].startswith('attachment; filename="Test.s1p"')
            assert response.headers["cache-control"] == "private, no-store"
            assert response.headers["x-content-type-options"] == "nosniff"
    if role == "support":
        audits = (await db.scalars(select(AuditEvent).where(AuditEvent.action == "team.support_read"))).all()
        assert len(audits) == sum(m == "GET" for m, _ in gate.SWEEP_CASES)


@pytest.mark.asyncio
async def test_private_attachments_and_task_boundaries(client, db):
    w = await gate.build(db)
    users = await G.seed(client, db, w)
    path = f"/api/teams/{w.B}/antenna-systems/{w.ids['system_id']}/sweeps"
    upload = path + f"/{w.ids['sweep_id']}/attachments"
    for name, content in (("lie.s1p", b"  <!DOCTYPE html><html>"), ("binary.s2p", b"1\0"),
                          ("guide.md", b"Text"), ("record.ts", b"# MHz S RI R 50")):
        r = await gate._call(client, "POST", upload, users["recorder"], gate.Multipart({"file": (name, content)}, {}))
        assert r.status_code == 415
    raw = (await db.execute(text("SELECT file_name, stored_name FROM team_antenna_sweep_documents"))).one()
    assert "Test" not in str(raw) and raw.stored_name.endswith(".s1p")
    other = await gate._call(client, "POST", path, users["responsible"], G.EVIDENCE)
    assert other.status_code == 403
    # The library item, member, task and setup must each belong to the named team.
    for bad in (dict(task_id=-1), dict(operator_id=-1, operator_name=None), dict(limit_library_item_id=-1)):
        r = await gate._call(client, "POST", path, w.uid["b_admin"], {**G.EVIDENCE, **bad})
        assert r.status_code == 422


@pytest.mark.asyncio
async def test_kit_task_and_atomic_write(client, db, monkeypatch):
    w = await gate.build(db)
    users = await G.seed(client, db, w)
    base = f"/api/teams/{w.B}"
    url = base + f"/antenna-systems/{w.ids['system_id']}/sweeps"
    staff = w.uid["b_admin"]
    task = await gate._call(client, "POST", base + f"/assets/{w.ids['kit_id']}/maintenance/tasks",
                            staff, {"name": "Kit sweep"})
    assert task.status_code == 201
    data = {**G.EVIDENCE, "task_id": task.json()["task_id"], "limit_library_item_id": w.ids["page"],
            "operator_name": None, "operator_id": w.ids["member"]}
    with_review = {**data, "outcome_note": "Checked against the field procedure"}
    denied = await gate._call(client, "POST", url, users["component"], with_review)
    assert denied.status_code == 403
    result = await gate._call(client, "POST", url, staff, with_review)
    assert result.status_code == 201, result.text
    record = await db.get(TeamMaintenanceRecord, result.json()["record_id"])
    assert record.asset_id == w.ids["kit_id"] and record.performer_id == w.ids["member"]
    path = url + f"/{result.json()['id']}"
    private = (await gate._call(client, "GET", path, staff, None)).json()
    holder = (await gate._call(client, "GET", path, users["component"], None)).json()
    assert private["limit_library_title"] == "library-staff-title page" and private["review"] == "reviewed"
    assert private["outcome_note"] == with_review["outcome_note"]
    assert holder["limit_library_title"] is None and holder["limit_library_item_id"] is None
    assert holder["operator_label"] and holder["operator_label"] == private["operator_label"]

    from app.teams import maintenance
    append = maintenance.append_work
    async def fail_after_work(*args, **kwargs):
        await append(*args, **kwargs)
        raise HTTPException(409, "Interrupted after recording work.")
    monkeypatch.setattr(maintenance, "append_work", fail_after_work)
    async def totals():
        return [await db.scalar(select(func.count()).select_from(model))
                for model in (TeamMaintenanceRecord, TeamAntennaSweep, TeamHistory)]
    before = await totals()
    failed = await gate._call(client, "POST", url, staff, data)
    assert failed.status_code == 409 and await totals() == before


@pytest.mark.asyncio
async def test_team_links_and_list_query_count(client, db, engine):
    """Changing the number of systems or sweeps does not add a query per row."""
    from sqlalchemy import event
    w = await gate.build(db)
    await G.seed(client, db, w)
    staff = w.uid["b_admin"]
    base = f"/api/teams/{w.B}/antenna-systems"
    foreign_base = f"/api/teams/{w.A}/antenna-systems"
    foreign_staff = w.uid["a_admin"]
    setup = dict(name="Field", component_ids=[w.ids["owned"]])
    for data in (setup, {**setup, "location_id": w.ids["location"]}, {**setup, "kit_id": w.ids["kit_id"]}):
        response = await gate._call(client, "POST", foreign_base, foreign_staff, data)
        assert response.status_code in (400, 422)
    foreign_asset = await gate._call(client, "POST", f"/api/teams/{w.A}/assets", foreign_staff,
                                     {"name": "Other team antenna", "category": "antenna"})
    assert foreign_asset.status_code == 201
    foreign_system = await gate._call(client, "POST", foreign_base, foreign_staff,
                                      {**setup, "component_ids": [foreign_asset.json()["id"]]})
    assert foreign_system.status_code == 201
    foreign_sweeps = foreign_base + f"/{foreign_system.json()['id']}/sweeps"
    for bad in (dict(task_id=w.ids["task_id"]), dict(operator_id=w.ids["member"], operator_name=None),
                dict(limit_library_item_id=w.ids["page"])):
        response = await gate._call(client, "POST", foreign_sweeps, foreign_staff, {**G.EVIDENCE, **bad})
        assert response.status_code == 422

    async def query_count(url):
        queries = []
        def capture(conn, cursor, statement, params, context, many):
            queries.append(statement)
        event.listen(engine.sync_engine, "before_cursor_execute", capture)
        try:
            r = await gate._call(client, "GET", url, staff, None)
            assert r.status_code == 200
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", capture)
        return len(queries), len(r.json()["items"])

    sweeps = base + f"/{w.ids['system_id']}/sweeps"
    before_systems = await query_count(base)
    before_sweeps = await query_count(sweeps)
    for _ in range(2):
        assert (await gate._call(client, "POST", base, staff, setup)).status_code == 201
        assert (await gate._call(client, "POST", sweeps, staff, G.EVIDENCE)).status_code == 201
    assert await query_count(base) == (before_systems[0], before_systems[1] + 2)
    assert await query_count(sweeps) == (before_sweeps[0], before_sweeps[1] + 2)


@pytest.mark.asyncio
async def test_holder_counts_a_sweep_as_maintenance_only_as_an_assignee(client, db):
    """A sweep naming a task writes that task's work record, so a component
    holder who is not the task's responsible member or backup records the
    sweep without the task, and is not offered it (M3A-4 review)."""
    w = await gate.build(db)
    users = await G.seed(client, db, w)
    system = f"/api/teams/{w.B}/antenna-systems/{w.ids['system_id']}"
    summary = (await gate._call(client, "GET", system, users["component"], None)).json()
    assert summary["actions"]["record_without_task"] and summary.get("tasks", []) == []
    records = await db.scalar(select(func.count(TeamMaintenanceRecord.id)))
    refused = await gate._call(client, "POST", system + "/sweeps", users["component"],
                               {**G.EVIDENCE, "task_id": w.ids["task_id"]})
    assert refused.status_code == 403
    plain = await gate._call(client, "POST", system + "/sweeps", users["component"], G.EVIDENCE)
    assert plain.status_code == 201 and plain.json()["record_id"] is None
    assert await db.scalar(select(func.count(TeamMaintenanceRecord.id))) == records
    # The task's assignee may count it.
    counted = await gate._call(client, "POST", system + "/sweeps", users["responsible"],
                               {**G.EVIDENCE, "task_id": w.ids["task_id"]})
    assert counted.status_code == 201 and counted.json()["record_id"] is not None
