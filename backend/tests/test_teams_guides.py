"""Kit guide review, document visibility, printed fields and dual-write permissions."""
import json
from datetime import date, datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import event, func, select, text

from app.models import (AuditEvent, TeamHistory, TeamKitGuide, TeamKitGuideReport, TeamLibraryItem,
                        TeamLibraryPageVersion)
from app.teams import guides as G
from tests import guide_gate_cases as paths, sweep_gate_cases, test_teams_custody as custody, test_teams_gate as gate


def test_review_reasons_and_secret_words():
    assert G.possible_secrets("PASSWORD: hello, Passcode, door code, lock combination, pin: 1234, PIN 56") == [
        "password", "passcode", "door code", "combination", "PIN"]
    assert G.possible_secrets("pin connector, spinning, combinationswitch, passwordless, door handle, duplexer and antenna combination") == []
    assert G.possible_secrets("Pin1234") == ["PIN"]
    assert G.possible_secrets("Combination: 12-34-56") == ["combination"]
    assert G.printable("Use the duplexer and antenna combination.") == "Use the duplexer and antenna combination."
    safe = G.printable("Setup\nAddress: 10 Main Street\nOwner: Morgan\nPIN:\n1234\nConnect feed line.")
    assert safe.startswith("Setup") and safe.endswith("Connect feed line.")
    assert not any(value in safe for value in ("Main Street", "Morgan", "1234"))
    item = SimpleNamespace(review_on=date(2026, 1, 2), status="adopted")
    before = [dict(id=1, name="Radio"), dict(id=2, name="Lead")]
    after = [dict(id=2, name="Cable"), dict(id=3, name="Handheld")]
    assert G.review_reasons(before, before[::-1], item, None, item.review_on, 0) == []
    assert G.review_reasons(None, [], item, None, item.review_on, 0) == ["Not reviewed for this kit"]
    assert G.review_reasons([], [], item, None, item.review_on, 0) == []
    item.status = "superseded"
    assert G.review_reasons(before, after, item, "New procedure", date(2026, 1, 3), 1) == [
        "Removed Radio", "Changed Cable", "Added Handheld", "Library review overdue",
        "Replaced by New procedure", "Open problem report"]


@pytest.mark.asyncio
async def test_swap_review_print_and_history(client, db):
    w = await custody.build(db)
    kit = await custody.add(client, w, name="Backpack", category="kit", usual_location="Private address",
                            notes="Kit notes", serial_number="Secret serial")
    old = await custody.add(client, w, name="Old radio", parent_id=kit["id"])
    cable = await custody.add(client, w, name="Coax", category="cable", parent_id=kit["id"], asset_tag="TAG",
                              serial_number="Hidden number", make="Brand", model="Type", notes="Hidden note")
    new = await custody.add(client, w, name="New radio")
    team = f"/api/teams/{w.T}"
    url = team + f"/assets/{kit['id']}/guides"

    async def call(method, path, data=None, role="admin", status=200):
        r = await gate._call(client, method, path, w.u[role].id, data)
        assert r.status_code == status, r.text
        return r.json() if r.content else None

    async def card(role="admin"):
        return (await call("GET", url, role=role))["items"][0]

    async def attention(role):
        items = (await call("GET", team + "/attention", role=role))["items"]
        return {row["kind"]: row["count"] for row in items if row["kind"].startswith("kit_guide")}

    result = await call("POST", url + "/write", {"title": "Field procedure"}, status=201)
    guide = url + f"/{result['id']}"
    library = team + f"/library/{result['item_id']}"
    draft = await call("GET", library)
    assert (draft["category"], draft["status"], draft["visibility"]) == ("procedure", "draft", "members")
    assert draft["body"] == G.OUTLINE and len(draft["page_versions"]) == 1
    assert draft["guide_kits"] == [{"id": kit["id"], "name": "Backpack"}]
    assert not draft["actions"]["delete"]
    await call("DELETE", library, {"version": 1}, status=409)
    assert (await card())["runtime"]["label"] == "Runtime not measured"
    for role in ("equip", "other", "site_admin"):
        assert (await call("GET", url, role=role))["items"] == []
        await call("GET", guide + "/print", role=role, status=404)
        await call("POST", guide + "/reports", {"problem": "Hidden"}, role=role, status=404)
        assert await attention(role) == {}

    body = "## Setup\nConnect the antenna.\nDoor code: 9876\n## Quick test"
    page = await call("PATCH", library, {"version": 1, "body": body, "status": "adopted",
                                        "owner_membership_id": w.m["other"], "deputy_membership_id": w.m["holder"]})
    assert (await card("equip"))["possible_secrets"] == ["door code"]
    assert "possible_secrets" not in await card("other")
    assert (await card("other"))["item"]["owner"]["membership_id"] == w.m["other"]
    assert (await card())["needs_review"]
    review = await call("POST", guide + "/review", {"version": 1}, role="equip")
    assert not (await card())["needs_review"]
    assert await attention("equip") == {}
    # Both sides of the swap use custody; neither call edits the guide or the library.
    for asset, destination in ((old, dict(kind="location", place="Bench")), (new, dict(kind="in_kit", kit_id=kit["id"]))):
        moved = await custody.post(client, w, asset, "transfer", to=destination)
        assert moved.status_code == 201, moved.text
    assert (await card())["reasons"] == ["Removed Old radio", "Added New radio"]
    assert await attention("equip") == {"kit_guide_review": 1}
    await call("POST", guide + "/review", {"version": review["version"]})
    assert (await card())["reasons"] == []
    runtime = dict(hours=4.5, measured_on="2024-02-03", battery="12 Ah", transmit_share="20%",
                   power_level="5 W", temperature="15 C")
    await call("PUT", guide + "/runtime", {**runtime, "version": 3})
    await call("PUT", guide + "/runtime", {"version": 3, "hours": 10}, status=409)
    report = await call("POST", guide + "/reports", {"problem": "Missing adapter"}, role="other", status=201)
    assert (await card())["open_report_count"] == 1
    assert (await card())["reasons"] == ["Open problem report"]
    assert await attention("equip") == {"kit_guide_review": 1, "kit_guide_problems": 1}
    assert await attention("other") == {"kit_guide_problems": 1}
    assert await attention("holder") == {}
    printed = await call("GET", guide + "/print", role="other")
    assert printed["runtime"] == {**runtime, "label": "4.5 hours"}
    assert printed["page_version"] == 2
    assert datetime.fromisoformat(printed["saved_at"]) == datetime.fromisoformat(page["page_versions"][0]["saved_at"])
    assert printed["reviewed_on"] and printed["reviewer_callsign"] == "N1ADMI"
    assert printed["needs_review"] and "Connect the antenna." in printed["body"]
    assert printed["contents"][0] == dict(name="Coax", category="cable", make="Brand", model="Type", asset_tag="TAG")
    assert set(printed) == {"kit_name", "title", "kind", "reviewed_on", "reviewer_callsign", "needs_review",
                            "reasons", "contents", "runtime", "page_version", "saved_at", "body"}
    for secret in ("9876", "Hidden", "Private address", "Kit notes", "Secret serial", "Missing adapter", "N1OTHE",
                   "N1HOLD", "serial_number", "holder", "location", "notes", "membership_id"):
        assert secret not in json.dumps(printed)
    resolve = guide + f"/reports/{report['id']}/resolve"
    await call("POST", resolve, {"resolution": "Replaced adapter"}, role="equip")
    await call("POST", resolve, {"resolution": "Altered"}, status=403)
    assert (await call("GET", guide + "/reports"))[0]["resolution"] == "Replaced adapter"
    assert not (await card())["needs_review"] and await attention("other") == {}
    raw = (await db.execute(text("SELECT problem, resolution FROM team_kit_guide_reports"))).one()
    assert all(field.startswith("enc1:") for field in raw)
    replacement = await call("POST", team + "/library", dict(title="New procedure", kind="page", category="procedure",
                                                               body="Setup", status="draft"), status=201)
    await call("PATCH", library, dict(version=2, status="superseded", superseded_by_id=replacement["id"], review_on="2020-01-01"))
    assert (await card())["reasons"] == ["Library review overdue", "Replaced by New procedure"]
    assert (await card("other"))["reasons"] == ["Library review overdue", "Superseded"]
    await call("DELETE", guide, {"version": 4})
    assert (await call("GET", url))["items"] == []
    page = await call("GET", library)
    assert page["actions"]["delete"] and len(page["page_versions"]) == 2 and page["body"] == body
    first = await call("GET", library + f"/versions/{page['page_versions'][-1]['id']}")
    assert first["body"] == G.OUTLINE
    events = (await db.execute(select(TeamHistory.action, TeamHistory.details).where(
        TeamHistory.action.like("asset.guide_%")))).all()
    assert {action for action, _ in events} == {"asset.guide_linked", "asset.guide_reviewed", "asset.guide_unlinked",
                                                "asset.guide_report_added", "asset.guide_report_resolved"}
    assert all(json.loads(details) == dict(name="Backpack", kit_id=kit["id"], item_id=result["item_id"])
               for _, details in events)
    await custody.consistent(db)


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["admin", "equipment", "library", "both", "kit_holder", "component_holder",
                                  "assignee", "recorder", "member", "roster", "section", "support", "stranger", "archived"])
async def test_actions_and_all_routes(client, db, role):
    w = await gate.build(db)
    await paths.seed(db, w, gate.NOW, members=True)
    # Reuse the real task assignment, recorder and two distinct holders from the sweep gate.
    assigned = await sweep_gate_cases.seed(client, db, w)
    users = dict(admin=w.uid["b_admin"], archived=w.uid["b_admin"], kit_holder=assigned["kit_holder"],
                 component_holder=assigned["component"], assignee=assigned["responsible"], recorder=assigned["recorder"],
                 equipment=assigned["equipment"], member=w.uid["b_member"],
                 roster=w.uid["b_unit_mgr"], section=w.uid["s_admin"], support=w.uid["site_admin"], stranger=w.uid["stranger"])
    for key in ("library", "both"):
        user = await gate._user(db, key)
        member = await gate._membership(db, w.b, user)
        users[key] = user.id
        if key == "both":
            gate._grant(db, member, "equipment_manager")
        gate._grant(db, member, "library_editor")
    if role == "archived":
        w.b.archived_at = gate.NOW
    await db.commit()
    read = role not in ("stranger", "section")
    staff = role in ("admin", "equipment", "both")
    write = role in ("admin", "both")
    report = read and role not in ("support", "archived")
    flags = {}
    version = 1
    for (method, path), case in sorted(gate.GUIDE_CASES.items(), key=lambda kv: (
            kv[0][0] != "GET", kv[0][0] == "DELETE", kv[0][1])):
        body = await case.body(db, w) if case.body else None
        if body and "version" in body:
            body = {**body, "version": version}
        url = gate._url(path, case.params(w))
        r = await gate._call(client, method, url, users[role], body)
        if method == "GET":
            expected = read
        elif path.endswith("/write"):
            expected = write
        elif path == paths.REPORTS:
            expected = report
        else:
            expected = staff
        assert r.is_success == expected, (role, method, path, r.status_code, r.text)
        if read and (method, path) != ("GET", paths.GUIDES):
            assert flags[method, path] == r.is_success, (role, method, path)
        if not expected:
            assert r.status_code in (403, 404)
            continue
        if method == "GET" and path == paths.GUIDES:
            top = r.json()["actions"]
            actions = r.json()["items"][0]["actions"]
            flags = {("POST", paths.GUIDES): top["link"], ("POST", paths.GUIDES + "/write"): top["write"],
                     ("GET", paths.GUIDE + "/print"): actions["print"], ("DELETE", paths.GUIDE): actions["unlink"],
                     ("POST", paths.GUIDE + "/review"): actions["review"], ("PUT", paths.GUIDE + "/runtime"): actions["runtime"],
                     ("GET", paths.REPORTS): actions["list_reports"], ("POST", paths.REPORTS): actions["report"],
                     ("POST", paths.REPORTS + "/{report_id}/resolve"): actions["resolve"]}
        if method == "GET" and path == paths.REPORTS:
            assert r.json()[0]["actions"]["resolve"] == staff
        if method != "GET" and path.endswith(("/review", "/runtime")):
            version = r.json()["version"]
    assert await db.scalar(select(func.count(TeamLibraryPageVersion.id))) == 1 + int(write)
    if role == "support":
        assert await db.scalar(select(func.count(AuditEvent.id)).where(AuditEvent.action == "team.support_read")) == 3


@pytest.mark.asyncio
async def test_file_links_scope_and_list_queries(client, db, engine):
    w = await gate.build(db)
    await paths.seed(db, w, gate.NOW, members=True)
    base = f"/api/teams/{w.B}"
    url = base + f"/assets/{w.ids['kit']}/guides"
    staff = w.uid["b_admin"]

    async def listing():
        queries = []

        def capture(conn, cursor, statement, parameters, context, many):
            queries.append(statement)

        event.listen(engine.sync_engine, "before_cursor_execute", capture)
        try:
            r = await gate._call(client, "GET", url, staff, None)
            assert r.status_code == 200
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", capture)
        return r.json()["items"], len(queries)

    first, before = await listing()
    file_link = {"item_id": w.ids["file_item"]}
    r = await gate._call(client, "POST", url, staff, file_link)
    assert r.status_code == 201, r.text
    file_url = url + f"/{r.json()['id']}"
    again = await gate._call(client, "POST", url, staff, file_link)
    assert again.status_code == 409
    second, after = await listing()
    assert len(second) == len(first) + 1 and before == after
    printed = (await gate._call(client, "GET", file_url + "/print", staff, None)).json()
    assert printed["file_name"] == "notes.txt"
    assert datetime.fromisoformat(printed["uploaded_at"]) == datetime.fromisoformat(second[1]["item"]["file"]["uploaded_at"])
    assert "body" not in printed and "stored_name" not in printed and "report" not in printed
    wrong = await gate._call(client, "POST", file_url + f"/reports/{w.ids['report_id']}/resolve",
                             staff, {"resolution": "Wrong guide"})
    assert wrong.status_code == 404
    bad_kit = base + f"/assets/{w.ids['loose']}/guides"
    assert (await gate._call(client, "POST", bad_kit, staff, file_link)).status_code == 404
    link = await gate._call(client, "POST", base + "/library", staff,
                            dict(kind="link", title="Site", url="https://example.com", category="manual"))
    assert (await gate._call(client, "POST", url, staff, {"item_id": link.json()["id"]})).status_code == 422
    foreign = await gate._call(client, "POST", f"/api/teams/{w.A}/library", w.uid["a_admin"],
                               dict(kind="page", title="Private", body="Example", category="procedure", visibility="public",
                                    status="adopted"))
    assert (await gate._call(client, "POST", url, staff, {"item_id": foreign.json()["id"]})).status_code == 404
    # Revoking access also removes the existing link, reports and print data from this reader's view.
    await gate._call(client, "PATCH", base + f"/library/{w.ids['file_item']}", staff, {"version": 1, "visibility": "staff"})
    member = w.uid["b_member"]
    assert len((await gate._call(client, "GET", url, member, None)).json()["items"]) == 1
    for suffix in ("/reports", "/print"):
        assert (await gate._call(client, "GET", file_url + suffix, member, None)).status_code == 404


@pytest.mark.asyncio
async def test_draft_rollback_and_linked_kit(client, db, monkeypatch):
    w = await custody.build(db)
    kit = await custody.add(client, w, name="Empty case", category="kit")
    kit_url = f"/api/teams/{w.T}/assets/{kit['id']}"
    staff = w.u["admin"].id
    url = kit_url + "/guides/write"

    async def reject_link(*args):
        raise HTTPException(409, "Simulated link failure")

    with monkeypatch.context() as patch:
        patch.setattr(G, "link", reject_link)
        failed = await gate._call(client, "POST", url, staff, {"title": "New guide"})
        assert failed.status_code == 409
    for model in (TeamKitGuide, TeamKitGuideReport, TeamLibraryItem, TeamLibraryPageVersion):
        assert await db.scalar(select(func.count(model.id))) == 0
    assert not await db.scalar(select(TeamHistory.id).where(TeamHistory.action == "library.item_added"))
    created = await gate._call(client, "POST", url, staff, {"title": "New guide"})
    assert created.status_code == 201
    changed = await gate._call(client, "PATCH", kit_url, staff, {"version": kit["version"], "category": "radio"})
    assert changed.status_code == 409
