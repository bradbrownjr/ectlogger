"""Security fixes of 2026-12-23 for team equipment, stored files and team only
nets. Each test asks for something the fix refuses or leaves out, and has a
control that succeeds. The rules are app/teams/access.py and, for nets,
app/services/team_nets.py. Synthetic data only.
"""
import json
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.config import settings
from app.models import (
    CheckIn, Form, OffNetLogEntry, StationStatus, Team, TeamAsset, TeamMaintenanceDocument,
    TeamMemberEquipment, TeamMembership, TeamPolicySetting, TeamTrainingRecord, TrafficLogEntry,
)
from app.teams import library as L
from app.teams import training as T
from app.traffic.definitions import upsert_form_definitions
from tests import test_teams_custody as CU
from tests.sweep_gate_cases import EVIDENCE
from tests.test_team_only_nets import check_in, w as nets  # noqa: F401  (a fixture)
from tests.test_teams_custody import _member, _user, headers

pytestmark = pytest.mark.asyncio

PDF = b"%PDF-1.4\n% synthetic\n%%EOF\n"
SWEEP = {key: value for key, value in EVIDENCE.items() if key != "operator_name"}
UNKNOWN_ID = 987654


# ========== HELPERS ==========

@pytest_asyncio.fixture()
async def gear(db):
    """The custody tests' team, plus people the directory never lists."""
    world = await CU.build(db)
    team = await db.get(Team, world.T)
    team.discoverable = True
    for stage in ("interested", "external", "historical"):
        user = await _user(db, stage)
        world.m[stage] = (await _member(db, team, user, stage=stage)).id
        world.u[stage] = user
    await db.commit()
    return world


async def req(client, w, who, method, url, expect=None, **kwargs):
    r = await client.request(method, f"/api/teams/{w.T}{url}", headers=headers(w.u[who]), **kwargs)
    if expect is not None:
        assert r.status_code == expect, r.text
    return r


async def directory(db, w, shown):
    row = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == w.T, TeamPolicySetting.key == "roster_visible_to_members"))
    row.value = json.dumps(shown)
    await db.commit()


async def antenna(client, w, **setup):
    """An antenna the holder has, and its antenna system."""
    item = await CU.add(client, w, name="Yagi", category="antenna", held_by_membership_id=w.m["holder"])
    body = {"name": "Base", "component_ids": [item["id"]], "installation": "roof", **setup}
    system = (await req(client, w, "admin", "POST", "/antenna-systems", 201, json=body)).json()
    return item, f"/antenna-systems/{system['id']}"


async def task(client, w, item, **fields):
    body = {"name": "Swap the battery", **fields}
    return (await req(client, w, "admin", "POST", f"/assets/{item['id']}/maintenance/tasks", 201, json=body)).json()["task_id"]


def file(data=PDF, name="proof.pdf"):
    return {"file": (name, data, "application/pdf")}


# ========== D2: WHO MAY BE NAMED ON WORK AND SWEEPS ==========

async def test_a_member_names_only_people_they_may_see(client, db, gear):
    item, system = await antenna(client, gear)
    task_id = await task(client, gear, item, responsible_id=gear.m["other"])

    async def sweep(who, member):
        return await req(client, gear, who, "POST", f"{system}/sweeps", json={**SWEEP, "operator_id": member})

    async def work(who, member):
        return await req(client, gear, who, "POST", f"/assets/{item['id']}/maintenance/records",
                         json={"task_id": task_id, "done_on": "2026-01-02", "performer_id": member, "work": "x", "result": "fail"})

    for write, who, colleague in ((sweep, "holder", "other"), (work, "other", "holder")):
        await directory(db, gear, True)
        unknown = await write(who, UNKNOWN_ID)
        assert unknown.status_code == 422
        for stage in ("interested", "external", "historical", "foreign"):
            refused = await write(who, gear.m[stage])
            assert (refused.status_code, refused.json()) == (422, unknown.json()), stage
        # Controls: themselves, and a teammate the directory lists.
        assert (await write(who, gear.m[who])).status_code == 201
        assert (await write(who, gear.m[colleague])).status_code == 201
        # The directory is off: a teammate reads the same as an unknown id.
        await directory(db, gear, False)
        hidden = await write(who, gear.m[colleague])
        assert (hidden.status_code, hidden.json()) == (422, unknown.json())
        assert (await write(who, gear.m[who])).status_code == 201
        # Equipment staff may name anyone on the roster, never another team's member.
        assert (await write("equip", gear.m["historical"])).status_code == 201
        assert (await write("equip", gear.m["foreign"])).status_code == 422


async def test_a_correction_may_keep_who_the_record_already_names(client, db, gear):
    item = await CU.add(client, gear, name="Radio")
    task_id = await task(client, gear, item, responsible_id=gear.m["other"])
    records = f"/assets/{item['id']}/maintenance/records"
    body = {"task_id": task_id, "done_on": "2026-01-02", "work": "x", "result": "pass"}
    first = (await req(client, gear, "admin", "POST", records, 201, json={**body, "performer_id": gear.m["historical"]})).json()
    fix = f"{records}/{first['record_id']}/corrections"
    await req(client, gear, "other", "POST", fix, 422, json={**body, "performer_id": gear.m["interested"]})
    await req(client, gear, "other", "POST", fix, 201, json={**body, "performer_id": gear.m["historical"]})


# ========== D4: GIVING AN ITEM TO THE TEAM ==========

@pytest.mark.parametrize("stage", ["interested", "external", "historical"])
async def test_only_a_teammate_gives_their_own_item(client, db, gear, stage):
    owner = (await req(client, gear, "admin", "POST", "/asset-owners", 201, json={"name": "Club", "kind": "organization"})).json()
    before = await db.scalar(select(func.count()).select_from(TeamAsset))

    async def give(who, by=None):
        # Written directly: whether this stage may add to its own list isn't what is tested.
        item = TeamMemberEquipment(membership_id=gear.m[who], category="radio", make_model="Spare",
                                   status="in_service", version=1, confirmed_on=CU.TODAY, created_at=CU.NOW)
        db.add(item)
        await db.commit()
        return await req(client, gear, by or who, "POST", f"/members/{gear.m[who]}/equipment/{item.id}/give-to-team",
                         json={"version": 1, "owner_id": owner["id"], "confirm": True})

    async def button(who, by=None):
        page = await req(client, gear, by or who, "GET", f"/members/{gear.m[who]}", 200)
        return page.json()["actions"].get("give_equipment", False)

    # The button follows the same rule as the route.
    assert not await button(stage) and await button("holder") and not await button("holder", by="roster")
    assert (await give(stage)).status_code == 403
    assert await db.scalar(select(func.count()).select_from(TeamAsset)) == before
    # Controls: a teammate, and equipment staff who may change that record.
    assert (await give("holder")).status_code == 201
    if stage != "historical":
        assert (await give(stage, by="admin")).status_code == 201


async def test_an_archived_owner_is_named_to_staff_only(client, db, gear):
    owner = (await req(client, gear, "admin", "POST", "/asset-owners", 201,
                       json={"name": "Quiet Benefactor", "kind": "other"})).json()
    await req(client, gear, "admin", "POST", f"/asset-owners/{owner['id']}/archive", 200, json={"version": owner["version"]})

    async def give(who, owner_id):
        item = (await req(client, gear, who, "POST", f"/members/{gear.m[who]}/equipment", 201,
                          json={"category": "radio", "make_model": "Spare"})).json()
        return await req(client, gear, who, "POST", f"/members/{gear.m[who]}/equipment/{item['id']}/give-to-team",
                         json={"version": 1, "owner_id": owner_id, "confirm": True})

    refused, unknown = await give("holder", owner["id"]), await give("holder", UNKNOWN_ID)
    assert (refused.status_code, refused.json()) == (unknown.status_code, unknown.json()) == (400, unknown.json())
    assert "Quiet Benefactor" in (await give("admin", owner["id"])).text


# ========== D5: AN ANTENNA SYSTEM'S LOCATION ==========

async def test_an_antenna_system_hides_an_unstaffed_location(client, db, gear):
    async def place(name, supported):
        return (await req(client, gear, "admin", "POST", "/locations", 201,
                          json={"name": name, "location_type": "shelter", "is_supported": supported})).json()["id"]

    hidden, shown = await place("Unstaffed School", False), await place("County EOC", True)
    for location, name in ((hidden, None), (shown, "County EOC")):
        _, system = await antenna(client, gear, location_id=location)
        for url, pick in ((system, lambda body: body), (f"{system}/versions", lambda body: body[0]),
                          ("/antenna-systems", lambda body: body["items"][-1])):
            seen = pick((await req(client, gear, "holder", "GET", url, 200)).json())
            assert (seen["location_name"], seen["location_id"]) == (name, location if name else None), url
            assert seen["installation"] == "roof"
            staff = pick((await req(client, gear, "equip", "GET", url, 200)).json())
            assert staff["location_id"] == location and staff["location_name"], url


# ========== D6: HANDOFFS TO SOMEONE ELSE, PLAN NAMES, ACCOUNT IDS ==========

async def test_a_former_holder_reads_nothing_about_the_next_one(client, db, gear):
    item = await CU.add(client, gear, name="Radio")
    member = lambda who: {"kind": "member", "membership_id": gear.m[who]}  # noqa: E731
    assert (await CU.post(client, gear, item, "checkout", membership_id=gear.m["holder"], purpose="Mine")).status_code == 201
    assert (await CU.post(client, gear, item, "transfer", to=member("other"), purpose="Private purpose",
                          due_on="2027-01-01")).status_code == 201
    await req(client, gear, "other", "POST", f"/assets/{item['id']}/acknowledge", 200, json={})
    assert (await CU.post(client, gear, item, "transfer", to=member("holder"))).status_code == 201

    url = f"/assets/{item['id']}/custody"
    back, away, mine = (await req(client, gear, "holder", "GET", url, 200)).json()["events"]
    assert away["to_assignment"]["kind"] == "member" and away["to_assignment"]["member"] is None
    assert away["from_assignment"]["member"]["membership_id"] == gear.m["holder"]
    for key in ("purpose", "due_on", "review_on", "acknowledgment", "acknowledged_at", "acknowledged_by", "recorded_by"):
        assert away[key] is None, key
    # Controls: their own handoffs in full, and everything for staff.
    assert mine["purpose"] == "Mine" and mine["recorded_by"]
    assert back["to_assignment"]["member"]["membership_id"] == gear.m["holder"]
    full = (await req(client, gear, "equip", "GET", url, 200)).json()["events"][1]
    assert full["purpose"] == "Private purpose" and full["acknowledged_by"] and full["to_assignment"]["member"]


async def test_plan_names_follow_the_directory(client, db, gear):
    item = await CU.add(client, gear, name="Radio", held_by_membership_id=gear.m["holder"])
    task_id = await task(client, gear, item, responsible_id=gear.m["other"], backup_id=gear.m["holder"])
    plan, editions = f"/assets/{item['id']}/maintenance", f"/assets/{item['id']}/maintenance/tasks/{task_id}/versions"

    async def read(who):
        row = (await req(client, gear, who, "GET", plan, 200)).json()["tasks"][0]
        edition = (await req(client, gear, who, "GET", editions, 200)).json()[0]
        assert edition["responsible_id"] == row["responsible_id"] and edition["backup_id"] == row["backup_id"]
        return row

    assert (await read("holder"))["responsible_name"]
    await directory(db, gear, False)
    hidden = await read("holder")
    assert hidden["responsible_name"] is None and hidden["responsible_id"] is None
    assert hidden["backup_name"] and hidden["backup_id"] == gear.m["holder"]  # their own
    assert (await read("equip"))["responsible_name"]


async def test_account_ids_go_to_staff_only(client, db, gear):
    item, system = await antenna(client, gear)
    task_id = await task(client, gear, item, responsible_id=gear.m["holder"])
    await req(client, gear, "admin", "POST", f"/assets/{item['id']}/maintenance/records", 201, json={
        "task_id": task_id, "done_on": "2026-01-02", "performer_name": "Shop", "work": "x", "result": "pass"})
    await req(client, gear, "admin", "POST", f"{system}/sweeps", 201, json=EVIDENCE)
    reads = ((f"/assets/{item['id']}/maintenance/records", lambda b: b[0], ("recorded_by_id",)),
             (f"{system}/versions", lambda b: b[0], ("changed_by_id",)),
             (f"{system}/sweeps", lambda b: b["items"][0], ("recorded_by_id", "reviewed_by_id")))
    for url, pick, keys in reads:
        member = pick((await req(client, gear, "holder", "GET", url, 200)).json())
        staff = pick((await req(client, gear, "equip", "GET", url, 200)).json())
        for key in keys:
            assert member[key] is None and staff[key] == gear.u["admin"].id, (url, key)


# ========== D7: A CORRECTION KEEPS NO STRAY MEMBER ==========

async def test_a_correction_to_a_place_or_kit_stores_no_member(client, db, gear):
    item, kit = await CU.add(client, gear, name="Radio"), await CU.add(client, gear, name="Kit", category="kit")
    for to in ({"kind": "location", "place": "Shelf"}, {"kind": "in_kit", "kit_id": kit["id"]}):
        newest = (await CU.events(db, item["id"]))[-1].id
        r = await CU.post(client, gear, item, "correction", corrects_event_id=newest, note="fix",
                          to={**to, "membership_id": gear.m["foreign"]})
        assert r.status_code == 201, r.text
        assert (await CU.events(db, item["id"]))[-1].to_membership_id is None
    # Control: a correction to a member keeps the member, and checks it.
    for who, status in (("foreign", 400), ("other", 201)):
        newest = (await CU.events(db, item["id"]))[-1].id
        r = await CU.post(client, gear, item, "correction", corrects_event_id=newest, note="fix",
                          to={"kind": "member", "membership_id": gear.m[who]})
        assert r.status_code == status, r.text
    assert (await CU.events(db, item["id"]))[-1].to_membership_id == gear.m["other"]
    await CU.consistent(db)


# ========== D10 AND C4: LIMITS ON STORED FILES AND RECORDS ==========

async def upload_routes(client, db, w):
    """{kind: a call that stores one file}, one for every place a team keeps files."""
    item, system = await antenna(client, w)
    records = f"/assets/{item['id']}/maintenance/records"
    record = (await req(client, w, "admin", "POST", records, 201, json={
        "done_on": "2026-01-02", "performer_name": "Shop", "work": "x", "result": "pass"})).json()["record_id"]
    sweep = (await req(client, w, "admin", "POST", f"{system}/sweeps", 201, json=EVIDENCE)).json()["id"]
    owner = (await req(client, w, "admin", "POST", "/asset-owners", 201, json={"name": "Club", "kind": "organization"})).json()

    async def ownership(data):
        thing = await CU.add(client, w, name="Bought", owner_id=owner["id"])
        event = (await req(client, w, "admin", "GET", f"/assets/{thing['id']}/ownership", 200)).json()["events"][0]["id"]
        return await req(client, w, "admin", "POST", f"/assets/{thing['id']}/ownership/{event}/document", files=file(data))

    async def certificate(data):
        version = await db.scalar(select(TeamMembership.version).where(TeamMembership.id == w.m["other"])
                                  .execution_options(populate_existing=True))
        return await req(client, w, "other", "POST", f"/members/{w.m['other']}/training/with-certificate", files=file(data),
                         data={"data": json.dumps({"version": version, "course_key": "is-700"})})

    async def library(data):
        return await req(client, w, "admin", "POST", "/library/files", files=file(data),
                         data={"data": json.dumps({"title": "Plan", "category": "other"})})

    return {
        "library": library, "certificate": certificate, "ownership": ownership,
        "maintenance": lambda data: req(client, w, "admin", "POST", f"{records}/{record}/documents", files=file(data)),
        "sweep": lambda data: req(client, w, "admin", "POST", f"{system}/sweeps/{sweep}/attachments", files=file(data)),
    }


def stored():
    roots = (L.LIBRARY_DIR, L.CERTIFICATE_DIR, L.MAINTENANCE_DOCUMENT_DIR, L.OWNERSHIP_DOCUMENT_DIR)
    return sum(1 for root in roots for path in root.rglob("*") if path.is_file())


async def test_every_stored_file_counts_toward_the_team_total(client, db, gear, monkeypatch):
    routes = await upload_routes(client, db, gear)
    for kind, send in routes.items():
        before = await L.stored_bytes(db, gear.T)
        assert (await send(PDF)).status_code in (200, 201), kind
        assert await L.stored_bytes(db, gear.T) == before + len(PDF), kind
    kept = stored()
    monkeypatch.setattr(settings, "team_storage_mb", 1)
    for kind, send in routes.items():
        refused = await send(PDF + b"0" * 1024 * 1024)
        assert refused.status_code == 413 and "1 MB" in refused.json()["detail"], kind
    assert stored() == kept
    # Controls: a file that fits, and another team's files are its own.
    assert (await routes["library"](PDF)).status_code == 201
    assert await L.stored_bytes(db, gear.T + 1) == 0


async def test_a_replaced_certificate_makes_room_for_itself(client, db, gear, monkeypatch):
    routes = await upload_routes(client, db, gear)
    big = PDF + b"0" * 700 * 1024
    record = (await routes["certificate"](big)).json()["record"]["id"]
    monkeypatch.setattr(settings, "team_storage_mb", 1)
    assert (await routes["library"](big)).status_code == 413
    version = await db.scalar(select(TeamMembership.version).where(TeamMembership.id == gear.m["other"])
                              .execution_options(populate_existing=True))
    await req(client, gear, "other", "POST", f"/members/{gear.m['other']}/training/{record}/certificate", 200,
              files=file(big), data={"version": str(version)})


async def test_a_record_and_a_sweep_hold_ten_files(client, db, gear):
    routes = await upload_routes(client, db, gear)
    for kind in ("maintenance", "sweep"):
        for _ in range(L.MAX_RECORD_FILES):
            assert (await routes[kind](PDF)).status_code == 201
        refused = await routes[kind](PDF)
        assert refused.status_code == 409 and "10 files" in refused.json()["detail"]
    assert await db.scalar(select(func.count()).select_from(TeamMaintenanceDocument)) == 10
    # The sweep's Attach file button goes with the limit.
    system = (await req(client, gear, "admin", "GET", "/antenna-systems", 200)).json()["items"][0]["id"]
    sweeps = (await req(client, gear, "admin", "GET", f"/antenna-systems/{system}/sweeps", 200)).json()["items"]
    assert sweeps[0]["actions"]["upload"] is False and sweeps[0]["actions"]["download"] is True


async def test_a_sweep_holds_two_thousand_readings(client, db, gear):
    _, system = await antenna(client, gear)

    def readings(count):
        return {**EVIDENCE, "readings": [{"frequency_mhz": round(144 + n * 0.001, 3), "swr": 1.5} for n in range(count)]}

    await req(client, gear, "holder", "POST", f"{system}/sweeps", 422, json=readings(2001))
    await req(client, gear, "holder", "POST", f"{system}/sweeps", 201, json=readings(2000))


async def test_fifty_courses_may_wait_to_be_checked(client, db, gear):
    member = gear.m["other"]
    db.add_all([TeamTrainingRecord(membership_id=member, course_key="is-100", status="reported", created_at=CU.NOW)
                for _ in range(T.MAX_REPORTED)])
    await db.commit()

    async def add(who):
        version = await db.scalar(select(TeamMembership.version).where(TeamMembership.id == member)
                                  .execution_options(populate_existing=True))
        return await req(client, gear, who, "POST", f"/members/{member}/training",
                         json={"version": version, "course_key": "is-700"})

    refused = await add("other")
    assert refused.status_code == 409 and "50 courses" in refused.json()["detail"]
    assert (await add("roster")).status_code == 201  # staff add checked records
    one = await db.scalar(select(TeamTrainingRecord).where(TeamTrainingRecord.status == "reported").limit(1))
    one.status = "checked"
    await db.commit()
    assert (await add("other")).status_code == 201


# ========== D11: READINESS ==========

async def test_readiness_names_tasks_only_to_those_who_may_read_them(client, db, gear):
    kit = await CU.add(client, gear, name="Kit", category="kit", held_by_membership_id=gear.m["holder"])
    radio = await CU.add(client, gear, name="Radio", parent_id=kit["id"])
    for item in (kit, radio):
        task_id = await task(client, gear, item, impact="blocking", triggers=["before_checkout"])
        await req(client, gear, "admin", "POST", f"/assets/{item['id']}/maintenance/records", 201, json={
            "task_id": task_id, "done_on": CU.TODAY.isoformat(), "performer_name": "Shop", "work": "x", "result": "fail",
            "due_on": (await req(client, gear, "admin", "GET", f"/assets/{item['id']}/maintenance", 200)).json()["tasks"][0]["due_on"]})
    url = f"/assets/{kit['id']}/maintenance/readiness"
    for who in ("other", "roster"):
        body = (await req(client, gear, who, "GET", url, 200)).json()
        assert "Swap the battery" not in json.dumps(body), who
        assert body["needs_attention"] is True and body["tasks"] == []
        assert body["components"] == [{"asset_id": radio["id"], "name": "Radio", "needs_attention": True, "tasks": [],
                                       "due_before_checkout": body["components"][0]["due_before_checkout"],
                                       "before_checkout": []}]
    for who in ("holder", "equip", "admin"):
        body = (await req(client, gear, who, "GET", url, 200)).json()
        assert body["tasks"] == ["Swap the battery"] and body["components"][0]["tasks"] == ["Swap the battery"], who


# ========== D12: AN ITEM STILL WITH SOMEONE WHO LEFT ==========

async def test_a_former_holder_is_named_to_staff_only(client, db, gear):
    kit = await CU.add(client, gear, name="Kit", category="kit", held_by_membership_id=gear.m["other"])
    await CU.add(client, gear, name="Radio", parent_id=kit["id"])

    async def holder(who):
        rows = (await req(client, gear, who, "GET", "/assets", 200)).json()["items"]
        detail = (await req(client, gear, who, "GET", f"/assets/{kit['id']}", 200)).json()
        for row in rows:
            assert row["holder"] == detail["holder"]
        assert detail["assignment"]["kind"] == "member"
        assert (detail["assignment"]["member"] is None) == (detail["holder"] is None) == (detail["held_by_membership_id"] is None)
        return detail["holder"] and detail["holder"]["membership_id"]

    assert await holder("holder") == gear.m["other"]  # a teammate, while the directory is on
    member = await db.get(TeamMembership, gear.m["other"])
    member.stage = "historical"
    await db.commit()
    assert await holder("holder") is None
    for who in ("admin", "roster", "equip", "site_admin"):
        assert await holder(who) == gear.m["other"], who


# ========== D8: TRAFFIC ON A TEAM ONLY NET ==========

async def radiogram(client, db, user, net_id, **extra):
    definition = (await client.get("/api/traffic/definitions/ICS213", headers=headers(user))).json()
    values = {f["name"]: "2026-12-23" if "date" in f["name"] else "12:00" if "time" in f["name"] else "x"
              for f in definition["fields"]}
    return await client.post("/api/traffic/forms", headers=headers(user),
                             json={"form_type": "ICS213", "net_id": net_id, "field_values": values, **extra})


async def test_traffic_on_a_team_only_net_is_the_teams(client, db, nets):  # noqa: F811
    await upsert_form_definitions(db)
    await db.commit()
    u, outside = nets.users, ("stranger", "interested", "historical", "other_team")
    for who in outside:
        assert (await radiogram(client, db, u[who], nets.net.id)).status_code == 403, who
        # Nor by naming the net on the first log entry only.
        named = await radiogram(client, db, u[who], None, initial_log_entry={"action": "originated", "net_id": nets.net.id})
        assert named.status_code == 403, who
    assert await db.scalar(select(func.count()).select_from(Form)) == 0
    # Controls: the team, the people running the net, and any other net or none.
    for who in ("active", "ncs", "owner"):
        assert (await radiogram(client, db, u[who], nets.net.id)).status_code == 201, who
    for net_id in (nets.plain.id, None):
        assert (await radiogram(client, db, u["stranger"], net_id)).status_code == 201


async def test_a_log_entry_on_a_team_only_net_is_the_teams(client, db, nets):  # noqa: F811
    await upsert_form_definitions(db)
    await db.commit()
    u = nets.users
    own = (await radiogram(client, db, u["stranger"], None)).json()["id"]
    handed = (await radiogram(client, db, u["active"], nets.net.id)).json()["id"]

    async def log(who, form_id, **body):
        return await client.post(f"/api/traffic/forms/{form_id}/log", headers=headers(u[who]),
                                 json={"action": "relayed", "handed_to": "W1AW", **body})

    assert (await log("active", handed, handed_to_user_id=u["stranger"].id)).status_code == 201
    before = await db.scalar(select(func.count()).select_from(TrafficLogEntry))
    assert (await log("stranger", handed)).status_code == 403
    assert (await log("stranger", own, net_id=nets.net.id)).status_code == 403
    assert await db.scalar(select(func.count()).select_from(TrafficLogEntry)) == before
    assert (await log("stranger", own, net_id=nets.plain.id)).status_code == 201
    assert (await log("active", handed)).status_code == 201


# ========== D9: A STATION FROM OUTSIDE THAT NET CONTROL LOGGED ==========

async def logged(client, nets, net, user):
    """Net control logs the station by voice; the row is on its account."""
    r = await check_in(client, net, nets.users["ncs"], callsign=user.callsign)
    assert r.status_code == 201 and r.json()["user_id"] == user.id, r.text
    return r.json()["id"]


async def edit(client, user, row, **body):
    return await client.put(f"/api/check-ins/check-ins/{row}", json=body, headers=headers(user))


TYPED = ({"topic_response": "Free text"}, {"poll_response": "Free text"}, {"callsign": "W1XYZ"}, {"hand_raised": True})


async def test_an_outsiders_own_row_checks_out_and_stays_out(client, db, nets):  # noqa: F811
    s, ncs = nets.users["stranger"], nets.users["ncs"]
    for net in (nets.net, nets.plain):
        net.topic_of_week_enabled = net.poll_enabled = True
    await db.commit()
    row = await logged(client, nets, nets.net, s)
    for body in TYPED:
        assert (await edit(client, s, row, **body)).status_code == 403, body
    chat = (await client.get(f"/api/chat/nets/{nets.net.id}/messages")).json()
    assert not any("Free text" in m["message"] for m in chat)
    # What it may still do: the same values again, its details, and checking out.
    assert (await edit(client, s, row, callsign=s.callsign, topic_response="", notes="Mobile")).status_code == 200
    assert (await edit(client, s, row, status="checked_out")).status_code == 200
    assert (await edit(client, s, row, status="checked_in")).status_code == 403
    assert (await edit(client, s, row, status="away")).status_code == 403
    saved = await db.scalar(select(CheckIn).where(CheckIn.id == row).execution_options(populate_existing=True))
    assert saved.status == StationStatus.CHECKED_OUT and saved.callsign == s.callsign and not saved.topic_response
    # Net control does all of it for the station.
    for body in ({"status": "checked_in"}, *TYPED):
        assert (await edit(client, ncs, row, **body)).status_code == 200, body


@pytest.mark.parametrize("who, on", [("active", "net"), ("stranger", "plain")])
async def test_own_rows_are_unchanged_for_the_team_and_on_other_nets(client, db, nets, who, on):  # noqa: F811
    user, net = nets.users[who], getattr(nets, on)
    row = await logged(client, nets, net, user)
    for body in ({"status": "checked_out"}, {"status": "checked_in"}, *TYPED):
        assert (await edit(client, user, row, **body)).status_code == 200, body


async def test_raising_a_hand_on_a_team_only_net(client, db, nets):  # noqa: F811
    async def toggle(who, row):
        return await client.post(f"/api/check-ins/check-ins/{row}/toggle-hand", headers=headers(nets.users[who]))

    row = await logged(client, nets, nets.net, nets.users["stranger"])
    assert (await toggle("stranger", row)).status_code == 403
    # Someone who stepped down from net control and isn't on the team, either.
    assert (await toggle("stepped_down", row)).status_code == 403
    raised = await toggle("ncs", row)
    assert raised.status_code == 200 and raised.json()["hand_raised"] is True
    lowered = await toggle("stranger", row)
    assert lowered.status_code == 200 and lowered.json()["hand_raised"] is False
    for net, who in ((nets.net, "active"), (nets.plain, "stranger")):
        assert (await toggle(who, await logged(client, nets, net, nets.users[who]))).status_code == 200


async def test_off_net_entries_on_a_team_only_net(client, db, nets):  # noqa: F811
    s = nets.users["stranger"]
    for net in (nets.net, nets.plain):
        net.ics309_enabled = True
    await db.commit()
    entry = {"occurred_at": "2026-12-23T01:00:00Z", "to_station": "N0CALL", "channel": "3.940", "message": "Checked in"}

    async def add(net, user):
        return await client.post(f"/api/nets/{net.id}/off-net-log", json=entry, headers=headers(user))

    await logged(client, nets, nets.net, s)
    await logged(client, nets, nets.net, nets.users["active"])
    await logged(client, nets, nets.plain, s)
    assert (await add(nets.net, s)).status_code == 403
    # An entry from before they left the team can't be rewritten or withdrawn.
    old = OffNetLogEntry(net_id=nets.net.id, entered_by_user_id=s.id, status="pending", from_station=s.callsign,
                         to_station="N0CALL", message="Earlier", occurred_at=datetime.now(timezone.utc))
    db.add(old)
    await db.commit()
    url = f"/api/nets/{nets.net.id}/off-net-log"
    assert (await client.put(f"{url}/{old.id}", json=entry, headers=headers(s))).status_code == 403
    listed = (await client.get(url, headers=headers(s))).json()
    assert listed["can_add"] is False and listed["entries"][0]["can_edit"] is False
    # Controls: the team, the same station on another net, and net control for it.
    for net, user in ((nets.net, nets.users["active"]), (nets.plain, s)):
        r = await add(net, user)
        assert r.status_code == 201 and r.json()["status"] == "pending", r.text
    by_staff = await client.post(url, json={**entry, "from_station": s.callsign}, headers=headers(nets.users["ncs"]))
    assert by_staff.status_code == 201 and by_staff.json()["status"] == "accepted"
