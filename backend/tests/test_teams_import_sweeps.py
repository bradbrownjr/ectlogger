"""Synthetic antenna sweep files through upload, preview, commit and reversal."""
import csv
import io
import json
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models import (
    TeamAntennaSweep, TeamAntennaSystemVersion, TeamExternalKey, TeamHistory, TeamMaintenanceRecord, TeamPolicySetting,
)
from app.teams import access as A, sweeps as W
from tests.sweep_gate_cases import EVIDENCE
from tests.test_teams_custody import add, build
from tests.test_teams_import import call, commit, rows_of, upload
from tests.test_teams_import_assets import csv_rows, undo
from tests.test_teams_import_gate import NS, client, keyed

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def world(db, client):
    w = await build(db)
    w.admin = w.u["admin"]
    w.alex = await keyed(db, w.team, "example-001", first_name="Alex")
    w.antenna = await add(client, w, category="antenna", name="Example wire")
    w.setup = dict(name="Example dipole", component_ids=[w.antenna["id"]])
    w.systems = f"/{w.T}/antenna-systems"
    response = await call(client, "POST", w.systems, w.admin, w.setup)
    assert response.status_code == 201, response.text
    w.system = w.systems + f"/{response.json()['id']}"
    w.imports = f"/{w.T}/imports"
    return w


def file(*rows):
    base = {"Sweep key": "001", "Antenna system": "EXAMPLE DIPOLE", "Date tested": "2025-01-01",
            "Operator name": "Alex Reed", "Purpose": "Baseline", "Instrument": "Example analyzer",
            "Measurement point": "Feed point", "Start (MHz)": "7", "End (MHz)": "7.3",
            "Readings": " 7.04 = 1.30 ; 7.15=1.2 ", "Upper SWR limit": "2", "Result": "Pass"}
    data = [{**base, "Sweep key": f"{i:03}", **row} for i, row in enumerate(rows or [{}], 1)]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(dict.fromkeys(k for row in data for k in row)))
    writer.writeheader()
    writer.writerows(data)
    return output.getvalue().encode()


async def preview(client, w, data, user=None, namespace=NS):
    user = user or w.admin
    response = await upload(client, w.team, user, data, name="tests.csv", kind="sweeps", namespace=namespace)
    assert response.status_code == 201, response.text
    draft = response.json()
    response = await call(client, "PUT", f"{w.imports}/{draft['id']}/mapping", user,
                          {**draft["suggested_mapping"], "version": draft["version"]})
    assert response.status_code == 200, response.text
    return response.json()


async def test_downloads_example_repeat_and_reversal(client, db, world):
    w = world
    for example in (False, True):
        response = await call(client, "GET", w.imports + "/template.csv", w.admin,
                              params={"kind": "sweeps", "example": example})
        rows = csv_rows(response)
        assert rows[0] == ["# ectlogger-teams-template sweeps v1"]
        draft = await preview(client, w, response.content)
        assert draft["mapping"]["key_column"] == "Sweep key"
        assert len(draft["mapping"]["columns"]) == len(rows[1])
        assert draft["counts"] == ({"rows": 2, "create": 2} if example else {"rows": 0})
    assert all(not r["messages"] for r in await rows_of(client, w.team, w.admin, draft["id"]))
    batch = await commit(client, w.team, w.admin, draft)
    assert batch["counts"] == {"rows": 2, "created": 2}
    first, second = list(await db.scalars(select(TeamAntennaSweep).order_by(TeamAntennaSweep.id)))
    assert first.operator_id == w.alex.id and second.operator_id is None
    assert json.loads(second.evidence)["operator_name"] == "Alex Reed"
    evidence = json.loads(first.evidence)
    assert evidence["past_record"] and evidence["limit_from"] == "Field guide"
    assert [r["upper_limit"] for r in evidence["readings"]] == [2, 2]
    assert list(await db.scalars(select(TeamHistory.action))).count("asset.sweep_recorded") == 2
    repeat = await preview(client, w, response.content)
    assert (await commit(client, w.team, w.admin, repeat))["counts"] == {"rows": 2, "unchanged": 2}
    keys = csv_rows(await call(client, "GET", w.imports + "/reference-keys.csv", w.admin,
                               params={"namespace": NS, "kind": "sweeps"}))
    assert {r[0] for r in keys[1:]} == {"sweep-001", "sweep-002"}
    assert await undo(client, w, batch) == {"kept": 0, "reversed": 2}
    assert not await db.scalar(select(TeamAntennaSweep.id))
    assert list(await db.scalars(select(TeamExternalKey.kind))) == ["member"]


async def test_readings_validation_and_known_key(client, db, world):
    w = world
    draft = await preview(client, w, file({}, {"Readings": "7,04=1,3"}, {"Readings": "7.4=1.3"},
                                          {"Readings": "7.04=0.9"}, {"Readings": "7.04=1; 7.04=2"},
                                          {"Upper SWR limit": "0.5"}, {"Readings": "7.1:2"},
                                          {"Date tested": "2099-02-01"}, {"Readings": ""}))
    rows = await rows_of(client, w.team, w.admin, draft["id"])
    assert "decimal comma" in str(rows[1]["messages"])
    assert "within the sweep range" in str(rows[2]["messages"])
    assert (await commit(client, w.team, w.admin, draft))["counts"] == {"rows": 9, "created": 1, "error": 8}
    same = await preview(client, w, file({"Readings": "7.040=1.3;7.150=1.20"}))
    assert same["counts"]["unchanged"] == 1
    changed = await preview(client, w, file({"Readings": "7.040=1.4"}))
    row, = await rows_of(client, w.team, w.admin, changed["id"])
    assert row["outcome"] == "error" and "Correct this sweep on its page" in str(row["messages"])
    assert (await commit(client, w.team, w.admin, changed))["counts"]["error"] == 1
    assert len(list(await db.scalars(select(TeamAntennaSweep.id)))) == 1
    assert (await preview(client, w, file(), namespace="Other"))["counts"]["create"] == 1


async def test_missing_ambiguous_archived_and_operator_dependencies(client, world):
    w = world
    draft = await preview(client, w, file({"Antenna system": "Unknown"}, {"Operator": "example-001"},
                                          {"Operator name": ""}, {"Operator name": "", "Operator": "missing"}))
    rows = await rows_of(client, w.team, w.admin, draft["id"])
    assert draft["counts"]["error"] == 4
    assert rows[0]["dependency_errors"][0]["kind"] == "system"
    assert rows[-1]["dependency_errors"][0]["kind"] == "member"
    duplicate = await call(client, "POST", w.systems, w.admin, {**w.setup, "name": "example dipole"})
    draft = await preview(client, w, file())
    assert "Rename one" in str((await rows_of(client, w.team, w.admin, draft["id"]))[0]["messages"])
    path = w.systems + f"/{duplicate.json()['id']}/archive"
    assert (await call(client, "POST", path, w.admin, {"version": 1})).status_code == 200
    draft = await preview(client, w, file())
    assert draft["counts"]["create"] == 1
    await call(client, "POST", w.system + "/archive", w.admin, {"version": 1})
    assert (await commit(client, w.team, w.admin, draft))["counts"]["conflict"] == 1


async def test_no_task_or_maintenance_even_with_a_real_task_id(client, db, world, monkeypatch):
    w = world
    path = f"/{w.T}/assets/{w.antenna['id']}/maintenance/tasks"
    task = (await call(client, "POST", path, w.admin, {"name": "Inspect"})).json()["task_id"]
    data = file({"task_id": task, "Maintenance task": task, "Attachment": "test.csv"})
    draft = await preview(client, w, data)
    assert not {"task_id", "record_id", "limit_library_item_id", "outcome_note"}.intersection(
        t["key"] for t in draft["targets"])
    forged = await call(client, "PUT", f"{w.imports}/{draft['id']}/mapping", w.admin,
                        {"version": draft["version"], "columns": {"Maintenance task": "task_id"}})
    assert forged.status_code == 422
    original = W.append_sweep
    calls = []

    async def capture(db, state, user, access, data, **kwargs):
        calls.append(data.task_id)
        return await original(db, state, user, access, data, **kwargs)

    monkeypatch.setattr(W, "append_sweep", capture)
    monkeypatch.setattr(A, "may_record_maintenance", lambda *args: pytest.fail("Unexpected task"))
    assert (await commit(client, w.team, w.admin, draft))["counts"]["created"] == 1
    row = await db.scalar(select(TeamAntennaSweep))
    assert calls == [None] and row.task_id is None and row.record_id is None
    assert not await db.scalar(select(TeamMaintenanceRecord.id))


async def test_team_day_edition_and_changed_preview(client, db, world):
    w = world
    response = await call(client, "PUT", w.system + "?version=1", w.admin, {**w.setup, "place": "Field"})
    assert response.status_code == 200
    first, second = list(await db.scalars(select(TeamAntennaSystemVersion).order_by(TeamAntennaSystemVersion.number)))
    zone = await db.scalar(select(TeamPolicySetting).where(TeamPolicySetting.team_id == w.T,
                                                          TeamPolicySetting.key == "timezone"))
    zone.value = json.dumps("America/New_York")
    first.changed_at = datetime(2025, 1, 2, tzinfo=timezone.utc)
    second.changed_at = datetime(2025, 3, 2, 3, tzinfo=timezone.utc)
    await db.commit()
    data = file({}, {"Date tested": "2025-02-28"}, {"Date tested": "2025-03-01"})
    draft = await preview(client, w, data)
    assert (await commit(client, w.team, w.admin, draft))["counts"]["created"] == 3
    assert list(await db.scalars(select(TeamAntennaSweep.version_id).order_by(TeamAntennaSweep.id))) == [
        first.id, first.id, second.id]
    stale = await preview(client, w, file({"Sweep key": "004", "Date tested": "2025-03-01"}))
    second.changed_at = datetime(2025, 3, 3, tzinfo=timezone.utc)
    await db.commit()
    assert (await commit(client, w.team, w.admin, stale))["counts"]["conflict"] == 1


@pytest.mark.parametrize("correct", [True, False])
async def test_reversal_protects_correction_and_comparison_partner(client, db, world, correct):
    w = world
    draft = await preview(client, w, file())
    batch = await commit(client, w.team, w.admin, draft)
    ident = await db.scalar(select(TeamAntennaSweep.id))
    path = w.system + "/sweeps"
    if correct:
        path += f"/{ident}/corrections"
    response = await call(client, "POST", path, w.admin, {**EVIDENCE, "tested_on": "2025-03-01"})
    assert response.status_code == 201, response.text
    assert await undo(client, w, batch) == {"kept": 1, "reversed": 0}
    assert await db.scalar(select(TeamExternalKey.record_id).where(TeamExternalKey.kind == "sweep")) == ident
    row, = await rows_of(client, w.team, w.admin, batch["id"])
    assert ("correction" if correct else "comparison") in str(row["messages"])


async def test_stored_kind_gates_and_hand_entry_rule(client, db, world, monkeypatch):
    w = world
    equip, roster = w.u["equip"], w.u["roster"]
    assert (await upload(client, w.team, roster, file(), kind="sweeps")).status_code == 403
    draft = await preview(client, w, file(), equip)
    path = f"{w.imports}/{draft['id']}"
    for user, allowed in ((equip, True), (roster, False)):
        kinds = (await call(client, "GET", f"/{w.T}", user)).json()["may_import_kinds"]
        assert ("sweeps" in kinds) == allowed
        batches = (await call(client, "GET", w.imports, user)).json()
        assert any(b["id"] == draft["id"] for b in batches) == allowed
        for url in (path, path + "/rows", path + "/corrections.csv", w.imports + "/template.csv",
                    w.imports + "/reference-keys.csv?namespace=example"):
            kind = "sweeps" if ".csv" in url and "corrections" not in url else "members"
            response = await call(client, "GET", url + ("&" if "?" in url else "?") + f"kind={kind}", user)
            assert response.status_code == (200 if allowed else 403)
    for method, suffix in (("DELETE", ""), ("PUT", "/mapping"), ("POST", "/commit"), ("POST", "/reverse")):
        assert (await call(client, method, path + suffix + "?kind=members", roster,
                           {"version": draft["version"]})).status_code == 403
    batch = await commit(client, w.team, equip, draft)
    assert (await call(client, "POST", path + "/reverse", equip, {"version": batch["version"]})).status_code == 200
    draft = await preview(client, w, file(), equip)
    monkeypatch.setattr(A, "may_record_sweep", lambda *args: False)
    assert (await commit(client, w.team, equip, draft))["counts"]["conflict"] == 1
    assert not await db.scalar(select(TeamAntennaSweep.id))
