"""Team-local schedules, service history, custody integration and route access."""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, text

from app.models import (AuditEvent, TeamAsset, TeamHistory, TeamMaintenanceRecord, TeamMaintenanceTrigger, TeamMaintenanceVersion,
                        TeamSectionLink)
from app.teams import maintenance as M
from tests import test_teams_custody as custody
from tests import test_teams_gate as gate


@pytest.mark.parametrize("mode,done,expected", [
    ("fixed", 5, 17), ("fixed", 13, 17), ("after_completion", 5, 12), ("after_completion", 13, 20)])
def test_early_and_late(mode, done, expected):
    assert M.next_due(date(2024, 6, 10), date(2024, 6, done), 1, "weeks", mode) == date(2024, 6, expected)


def test_month_ends_and_leap_day():
    feb = M.next_due(date(2024, 1, 31), None, 1, "months", "fixed")
    assert feb == date(2024, 2, 29)
    assert M.next_due(feb, None, 1, "months", "fixed") == date(2024, 3, 29)
    assert M.next_due(feb, None, 1, "years", "fixed") == date(2025, 2, 28)


def test_team_midnight():
    day = date(2026, 3, 9)
    midnight = datetime(2026, 3, 9, 4, tzinfo=timezone.utc)
    assert M.local_day(midnight, "America/New_York") == day
    assert M.local_day(midnight - timedelta(seconds=1), "America/New_York") < day
    assert M.local_day(midnight.replace(tzinfo=None), "America/Los_Angeles") < day
    assert M.due_status(day, day - timedelta(days=1), 0) == "overdue"
    assert M.due_status(day, day + timedelta(days=14), 14) == "due_soon"


@pytest.mark.asyncio
async def test_maintenance_history_and_service(client, db):
    w = await custody.build(db)
    kit = await custody.add(client, w, name="Repair kit", category="kit")
    radio = await custody.add(client, w, name="Field radio", parent_id=kit["id"], condition="out_of_service")
    prefix = f"/api/teams/{w.T}/assets"
    base = f"{prefix}/{radio['id']}/maintenance"
    kit_base = f"{prefix}/{kit['id']}/maintenance"
    today = custody.TODAY
    due = (today - timedelta(days=2)).isoformat()
    async def call(method, url, data=None, who="admin", expected=200):
        r = await client.request(method, url, headers=custody.headers(w.u[who]), json=data)
        assert r.status_code == expected, r.text
        return r.json()
    task = dict(name="Connector inspection", first_due_on=due, interval_count=1, interval_unit="months",
                impact="blocking", responsible_id=w.m["other"], backup_id=w.m["holder"])
    task_id = (await call("POST", base + "/tasks", task, expected=201))["task_id"]
    await call("POST", kit_base + "/tasks", {"name": "Kit inspection"}, expected=201)
    kit_task = (await call("GET", kit_base))["tasks"][0]["task_id"]
    work = dict(task_id=task_id, due_on=due, done_on=today.isoformat(), performer_name="Alex",
                findings="Measured 12 V", parts="Private parts", work="Private procedure", result="fail")
    before = await custody.get(client, w, radio)
    attempt = await call("POST", base + "/records", work, who="other", expected=201)
    await call("POST", kit_base + "/records", {**work, "task_id": kit_task, "due_on": None, "result": "pass"}, expected=201)
    assert (await custody.get(client, w, radio)) == before
    assert (await call("GET", kit_base + "/readiness"))["components"][0]["tasks"] == [task["name"]]
    attention = f"/api/teams/{w.T}/attention"
    assert {r["kind"] for r in (await call("GET", attention))["items"]} >= {"maintenance_failed_blocking", "maintenance_overdue"}
    for role in ("other", "holder"):
        rows = (await call("GET", attention, who=role))["items"]
        assert any(r["kind"] == "own_maintenance" and r["task_id"] == task_id for r in rows)
    await call("POST", base + f"/tasks/{task_id}/deferrals", dict(due_on=due, target_on=today.isoformat(), reason="Parts on order"))
    summary = (await call("GET", base))["tasks"][0]
    assert (summary["status"], summary["due_on"], summary["last_result"]) == ("deferred", due, "fail")
    url = f"{prefix}/{radio['id']}"
    refused = await call("PATCH", url, dict(version=before["version"], condition="good"), expected=409)
    assert task["name"] in refused["detail"]
    r = await custody.post(client, w, radio, "to-repair", destination="Shop", liaison_membership_id=w.m["equip"])
    assert r.status_code == 201, r.text
    dest = dict(to=dict(kind="location", place="Workshop"))
    assert (await custody.post(client, w, radio, "from-repair", condition="good", **dest)).status_code == 409
    # Back from repair but still out of service is a move, not a return to service.
    assert (await custody.post(client, w, radio, "from-repair", **dest)).status_code == 201
    await call("PUT", base + f"/tasks/{task_id}?version=1", {**task, "name": "Revised inspection", "impact": "review"})
    # The same failure warns when the team changes the task to review impact.
    back = await custody.get(client, w, radio)
    await call("PATCH", url, dict(version=back["version"], condition="good"))
    edition = attempt["version_id"]
    correction = await call("POST", base + f"/records/{attempt['record_id']}/corrections",
                            {**work, "result": "pass"}, who="holder", expected=201)
    assert correction["version_id"] == edition
    rows = await call("GET", base + "/records")
    assert rows[0]["corrects_id"] == attempt["record_id"] and rows[1]["result"] == "fail"
    assert all(row["performer_label"] == "Alex" for row in rows)
    assert [row["task_name"] for row in rows] == [task["name"], task["name"]]
    assert [row["may_correct"] for row in rows] == [True, False]
    new = (await call("GET", base))["tasks"][0]
    assert new["last_passed"] == today.isoformat() and new["status"] != "deferred" and new["due_on"] > due
    await call("POST", base + "/records", {**work, "due_on": new["due_on"], "result": "inconclusive"}, expected=201)
    new2 = (await call("GET", base))["tasks"][0]
    assert new2["last_tried"] == today.isoformat() and new2["due_on"] == new["due_on"]
    raw = (await db.execute(text("SELECT findings, work, parts FROM team_maintenance_records"))).all()
    assert all(word not in str(raw) for word in ("Private", "Measured"))
    history = (await db.scalars(select(TeamHistory.details).where(TeamHistory.action.like("asset.maintenance_%")))).all()
    assert history and all(word not in str(history) for word in ("Private", "Measured", "Parts on order"))
    await custody.consistent(db)


@pytest.mark.asyncio
# before_checkout has no due date: test_before_checkout_is_due_before_the_next_checkout.
@pytest.mark.parametrize("trigger", ["after_return", "after_repair"])
async def test_custody_trigger_until_pass(client, db, trigger):
    w = await custody.build(db)
    radio = await custody.add(client, w)
    base = f"/api/teams/{w.T}/assets/{radio['id']}/maintenance"
    auth = custody.headers(w.u["admin"])
    task_id = (await client.post(base + "/tasks", json=dict(name="Inspect", triggers=[trigger]), headers=auth)).json()["task_id"]
    dest = dict(to=dict(kind="location", place="Workshop"))
    for i in range(3):
        if trigger == "after_repair":
            r = await custody.post(client, w, radio, "to-repair", destination="Shop", liaison_membership_id=w.m["equip"])
            back = "from-repair"
        else:
            r = await custody.post(client, w, radio, "checkout", membership_id=w.m["holder"])
            back = "return"
        assert r.status_code == 201, r.text
        assert (await custody.post(client, w, radio, back, **dest)).status_code == 201
        count = await db.scalar(select(func.count()).select_from(TeamMaintenanceTrigger))
        assert count == (2 if i == 2 else 1)
        if i == 1:
            due = (await client.get(base, headers=auth)).json()["tasks"][0]["due_on"]
            r = await client.post(base + "/records", json=dict(task_id=task_id, due_on=due, done_on=due,
                                  performer_id=w.m["admin"], result="pass", work="Inspected"), headers=auth)
            assert r.status_code == 201, r.text
            assert (await client.get(base, headers=auth)).json()["tasks"][0]["status"] == "not_scheduled"


@pytest.mark.asyncio
async def test_before_checkout_is_due_before_the_next_checkout(client, db):
    w = await custody.build(db)
    radio = await custody.add(client, w)
    base = f"/api/teams/{w.T}/assets/{radio['id']}/maintenance"
    auth = custody.headers(w.u["admin"])
    task_id = (await client.post(base + "/tasks", json=dict(name="Inspect", triggers=["before_checkout"]),
                                 headers=auth)).json()["task_id"]
    async def state():
        return (await client.get(base, headers=auth)).json()["tasks"][0]
    async def passed():
        r = await client.post(base + "/records", json=dict(task_id=task_id, due_on=None, done_on=custody.TODAY.isoformat(),
                              performer_id=w.m["admin"], result="pass", work="Inspected"), headers=auth)
        assert r.status_code == 201, r.text
    # Adding the task opens it: undated, shown before checkout, never overdue.
    first = await state()
    assert (first["status"], first["due_on"]) == ("before_checkout", None)
    assert (await client.get(base + "/readiness", headers=auth)).json()["before_checkout"] == ["Inspect"]
    await passed()
    assert (await state())["status"] == "not_scheduled"
    # Going out opens nothing; coming back opens the next one.
    r = await custody.post(client, w, radio, "checkout", membership_id=w.m["holder"])
    assert r.status_code == 201, r.text
    assert (await state())["status"] == "not_scheduled"
    dest = dict(to=dict(kind="location", place="Workshop"))
    assert (await custody.post(client, w, radio, "return", **dest)).status_code == 201
    assert (await state())["status"] == "before_checkout"
    await passed()
    # With a dated trigger too, one return opens both, the dated one leads,
    # and one pass closes both.
    both = (await client.post(base + "/tasks", json=dict(name="Sweep", triggers=["after_return", "before_checkout"]),
                              headers=auth)).json()["task_id"]
    r = await custody.post(client, w, radio, "checkout", membership_id=w.m["holder"])
    assert r.status_code == 201, r.text
    assert (await custody.post(client, w, radio, "return", **dest)).status_code == 201
    sweep = next(t for t in (await client.get(base, headers=auth)).json()["tasks"] if t["task_id"] == both)
    assert (sweep["status"], sweep["due_on"]) == ("due_soon", custody.TODAY.isoformat())
    r = await client.post(base + "/records", json=dict(task_id=both, due_on=sweep["due_on"], done_on=custody.TODAY.isoformat(),
                          performer_id=w.m["admin"], result="pass", work="Swept"), headers=auth)
    assert r.status_code == 201, r.text
    sweep = next(t for t in (await client.get(base, headers=auth)).json()["tasks"] if t["task_id"] == both)
    assert sweep["status"] == "not_scheduled"


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["admin", "equipment", "responsible", "backup", "holder", "member",
                                  "roster", "section", "support", "stranger"])
async def test_every_route_access(client, db, role):
    w = await gate.build(db)
    await gate.seed_maintenance(db, w)
    ids = dict(admin=w.uid["b_admin"], roster=w.uid["b_unit_mgr"], member=w.uid["b_member"],
               section=w.uid["s_admin"], support=w.uid["site_admin"], stranger=w.uid["stranger"])
    members = {}
    for name in ("equipment", "responsible", "backup", "holder"):
        user = await gate._user(db, name)
        member = await gate._membership(db, w.b, user)
        ids[name], members[name] = user.id, member.id
        if name == "equipment":
            gate._grant(db, member, "equipment_manager")
    original = await db.get(TeamMaintenanceRecord, w.ids["record_id"])
    original.performer_id = members["backup"]
    original.performer_name = None
    link = await db.get(TeamSectionLink, w.ids["link"])
    link.status = "active"
    edition = await db.scalar(select(TeamMaintenanceVersion).where(TeamMaintenanceVersion.task_id == w.ids["task_id"]))
    edition.responsible_id, edition.backup_id = members["responsible"], members["backup"]
    (await db.get(TeamAsset, w.ids["owned"])).held_by_membership_id = members["holder"]
    await db.commit()

    # Compare the actual buttons in the register, plan and work history with their routes.
    flags = {}
    register = await gate._call(client, "GET", f"/api/teams/{w.B}/assets", ids[role], None)
    if register.is_success:
        listing = register.json()
        item = next(row for row in listing["items"] if row["id"] == w.ids["owned"])
        staff = listing["may_see_maintenance"]
        assert item["maintenance"] == ({"state": "tasks", "due": True} if staff else None)
        for resource in ("queue", "templates", "work-list"):
            flags["GET", gate.MT + "/" + resource] = staff
        flags["GET", gate.MI] = item["actions"]["see_maintenance"]
        flags["GET", gate.MI + "/records"] = item["actions"]["see_maintenance_history"]
        flags["POST", gate.MI + "/tasks"] = item["actions"]["manage_maintenance"]

    # Read before writes. Change editions and archive last, so each route is
    # probed while the original fixture is still eligible for that operation.
    def order(pair):
        method, path = pair
        return (method != "GET", path.endswith("/archive"), method == "PUT", path)
    for method, path in sorted(gate.MAINTENANCE_CASES, key=order):
        case = gate.MAINTENANCE_CASES[method, path]
        data = await case.body(db, w) if case.body else None
        if path.endswith("/archive") and role in ("admin", "equipment"):
            data = {**data, "version": 2}
        url = gate._url(path, case.params(w), case.query)
        r = await gate._call(client, method, url, ids[role], data)
        if path == gate.MI and method == "GET" and r.is_success:
            assert r.json()["tasks"][0]["responsible_name"] == "N1RES11"
            assert r.json()["tasks"][0]["backup_name"] == "N1BAC6"
            flags["POST", gate.MI + "/records"] = r.json()["tasks"][0]["may_record"]
        if path == gate.MI + "/records" and method == "GET" and r.is_success:
            assert r.json()[0]["performer_label"] == "N1BAC6"
            flags["POST", gate.MI + "/records/{record_id}/corrections"] = r.json()[0]["may_correct"]
        if (method, path) in flags:
            assert r.is_success if flags[method, path] else r.status_code == 403, (role, path, r.text)
        expected = role in ("admin", "equipment") or (role == "support" and method == "GET")
        if path.endswith("/readiness"):
            expected = role not in ("stranger", "section")
        if role in ("backup", "responsible", "holder") and method == "GET":
            expected |= path == gate.MI or path.endswith("/versions")
        if role in ("backup", "responsible") and "/records" in path:
            expected = True
        assert (200 <= r.status_code < 300) == expected, (role, method, path, r.status_code, r.text)
        if not expected:
            assert r.status_code in (403, 404), r.text
    if role == "support":
        assert await db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "team.support_read")) >= 8


@pytest.mark.asyncio
async def test_templates_queue_filters_and_team_calendar(client, db):
    w = await custody.build(db)
    auth = custody.headers(w.u["admin"])
    prefix = f"/api/teams/{w.T}"
    equipment = prefix + "/maintenance"
    settings = prefix + "/settings"
    async def call(method, path, **kwargs):
        r = await client.request(method, path, headers=auth, **kwargs)
        assert r.is_success, r.text
        return r.json()
    assert any(s["key"] == "timezone" for s in await call("GET", settings))
    kit = await custody.add(client, w, name="Field kit", category="kit")
    radio = await custody.add(client, w, name="Field radio", parent_id=kit["id"])
    base = f"{prefix}/assets/{radio['id']}/maintenance"
    assert (await call("GET", base))["state"] == "not_reviewed"
    await call("PUT", base, json=dict(state="no_scheduled_maintenance", reason="Awaiting manual", review_on="2027-12-31"))
    assert (await call("GET", base))["reason"] == "Awaiting manual"
    template = dict(name="Radio check", category="radio", interval_unit="days", interval_count=7)
    t = await call("POST", equipment + "/templates", json=template)
    due = "2026-01-15"
    created = await call("POST", base + "/apply-template", json=dict(template_id=t["id"], first_due_on=due))
    await call("PUT", equipment + f"/templates/{t['id']}?version=1", json={**template, "name": "New name"})
    plan = await call("GET", base)
    assert plan["state"] == "tasks" and plan["reason"] is None and plan["tasks"][0]["name"] == "Radio check"
    await call("PUT", settings + "/timezone", json={"version": 1, "value": "Pacific/Auckland"})
    assert await M.team_day(db, w.T, datetime(2026, 3, 9, 11, tzinfo=timezone.utc)) == date(2026, 3, 10)
    task = {**template, "first_due_on": due, "responsible_id": w.m["other"]}
    del task["category"]
    await call("PUT", base + f"/tasks/{created['task_id']}?version=1", json=task)
    await call("POST", base + "/records", json=dict(task_id=created["task_id"], performer_id=w.m["admin"],
               work="Meter check", result="inconclusive", due_on=due, done_on=due))
    assert (await custody.post(client, w, kit, "checkout", membership_id=w.m["holder"])).is_success
    args = dict(kit_id=kit["id"], asset_id=radio["id"], holder_id=w.m["holder"], responsible_id=w.m["other"],
                due_from=due, due_to=due, name="RADIO", last_result="inconclusive")
    rows = await call("GET", equipment + "/queue", params=args)
    assert [r["task_id"] for r in rows] == [created["task_id"]]
    assert rows == await call("GET", equipment + "/work-list", params=args)
    for key, mismatch in dict(kit_id=-1, asset_id=-1, holder_id=-1, responsible_id=-1, location_id=-1,
                              due_from="2027-01-01", due_to="2025-01-01", name="sweep", last_result="pass").items():
        assert not await call("GET", equipment + "/queue", params={**args, key: mismatch})
