"""Team equipment import through the API, with synthetic keys, places and owners."""
import csv
import io
import json
from datetime import date, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models import (
    TeamAsset, TeamAssetCustodyEvent, TeamAssetOwnershipEvent, TeamExternalKey, TeamHistory, TeamMaintenanceTrigger,
)
from app.teams import access as A, custody, ownership
from app.teams.imports import assets
from app.teams.review import today_utc
from tests.sweep_gate_cases import EVIDENCE
from tests.test_teams_custody import build, post
from tests.test_teams_import import call, commit, csv_bytes, items, rows_of, upload
from tests.test_teams_import_gate import NS, client, decide, keyed, reverse
from tests.test_teams_ownership import owner

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def world(db, client):
    w = await build(db)
    w.admin = w.u["admin"]
    w.alex = await keyed(db, w.team, "example-001", first_name="Alex")
    w.owner = await owner(client, w)
    response = await call(client, "POST", f"/{w.T}/locations", w.admin, {"name": "Example Shelter"})
    assert response.status_code == 201, response.text
    w.place = response.json()
    return w


async def preview(client, w, data, *, who="admin", policy="update", namespace=NS):
    user = w.u[who]
    response = await upload(client, w.team, user, data, name="field.csv", kind="assets", namespace=namespace)
    assert response.status_code == 201, response.text
    draft = response.json()
    mapping = {**draft["suggested_mapping"], "version": draft["version"], "update_policy": policy}
    response = await call(client, "PUT", f"/{w.T}/imports/{draft['id']}/mapping", user, mapping)
    assert response.status_code == 200, response.text
    return response.json()


async def apply_file(client, w, *lines):
    draft = await preview(client, w, csv_bytes(*lines))
    return await commit(client, w.team, w.admin, draft)


async def undo(client, w, batch):
    result = await reverse(client, w.team, w.admin, batch["id"], batch["version"])
    return result["counts"]["reversal"]


async def register(db):
    return {a.name: a for a in await db.scalars(select(TeamAsset).execution_options(populate_existing=True))}


def csv_rows(response):
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.content.startswith(b"\xef\xbb\xbf") and response.content.endswith(b"\r\n")
    return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))


# ========== DOWNLOADS AND FIRST CUSTODY ==========

async def test_example_round_trip_observations_history_and_undo(client, db, world):
    w = world
    for example in (False, True):
        response = await call(client, "GET", f"/{w.T}/imports/template.csv", w.admin,
                              params={"kind": "assets", "example": example})
        rows = csv_rows(response)
        assert rows[0] == ["# ectlogger-teams-template assets v1"]
        assert rows[1] == [t.label for t in assets.TARGETS.values() if t.kind != "ignore"]
        draft = await preview(client, w, response.content)
        assert draft["template_version"] == "assets v1"
        assert len(draft["mapping"]["columns"]) == len(rows[1])
        assert draft["mapping"]["key_column"] == "Item key"
        assert draft["counts"] == ({"rows": 6, "create": 6} if example else {"rows": 0})
    assert all(not row["messages"] for row in await rows_of(client, w.team, w.admin, draft["id"]))
    first = await commit(client, w.team, w.admin, draft)
    assert first["counts"] == {"rows": 6, "created": 6}
    gear = await register(db)
    kit = gear["Field kit"]
    assert (kit.owner_id, kit.cost_cents, kit.replacement_value_cents) == (w.owner["id"], 32550, 40000)
    assert (kit.federal_share_percent, kit.last_inventory_on) == (75, date(2025, 6, 1))
    assert gear["Mobile radio"].parent_id == kit.id
    assert gear["Portable dipole"].usual_location_id == w.place["id"]
    assert gear["Spare coax"].status == "missing"
    events = list(await db.scalars(select(TeamAssetCustodyEvent)))
    assert len(events) == 6
    assert all(e.kind == "initial" and e.note == "Imported from field.csv" and e.recorded_by_id == w.admin.id
               and not e.acknowledgment and not e.due_on and not e.ongoing for e in events)
    held = next(e for e in events if e.to_kind == "member")
    assert held.to_membership_id == w.alex.id and held.happened_at == custody.day_start(date(2025, 5, 1))
    assert next(e for e in events if e.to_kind == "out_for_repair").to_kit_id == kit.id
    assert not await db.scalar(select(TeamMaintenanceTrigger.id))
    assert not await custody.cache_problems(db) and not await ownership.cache_problems(db)
    actions = list(await db.scalars(select(TeamHistory.action)))
    assert actions.count("asset.added") == 6 and actions.count("asset.ownership_acquired") == 1
    assert "import.committed" in actions

    repeat = await preview(client, w, response.content)
    assert repeat["counts"] == {"rows": 6, "unchanged": 6}
    assert all("note" not in entry for row in await rows_of(client, w.team, w.admin, repeat["id"])
               for entry in row["items"])
    assert (await commit(client, w.team, w.admin, repeat))["counts"] == {"rows": 6, "unchanged": 6}
    keys = csv_rows(await call(client, "GET", f"/{w.T}/imports/reference-keys.csv", w.admin,
                               params={"kind": "assets", "namespace": NS}))
    assert keys[0][0] == "Item key" and {row[0] for row in keys[1:]} == {row[0] for row in rows[2:]}
    assert await undo(client, w, first) == {"reversed": 6, "kept": 0}
    history = await db.scalar(select(TeamHistory.details).where(TeamHistory.action == "import.reversed"))
    assert set(json.loads(history)["removed_asset_ids"]) == {a.id for a in gear.values()}
    for model in (TeamAsset, TeamAssetCustodyEvent, TeamAssetOwnershipEvent):
        assert not await db.scalar(select(model.id))
    assert list(await db.scalars(select(TeamExternalKey.kind))) == ["member"]


async def test_locations_downloads_and_read_file(client, world):
    w = world
    path = f"/{w.T}/locations"
    for who in ("equip", "roster", "admin"):
        may_manage = (await call(client, "GET", path, w.u[who])).json()["may_manage"]
        for example in (False, True):
            response = await call(client, "GET", path + "/template.csv", w.u[who], params={"example": example})
            if not may_manage:
                assert response.status_code == 403
                continue
            rows = csv_rows(response)
            assert rows[0] == ["Name", "Address", "Town", "State", "Latitude", "Longitude", "Notes", "Supported"]
            assert bool(rows[1:]) == example
            read = await call(client, "POST", path + "/read-file", w.admin,
                              files={"file": ("locations.csv", response.content, "text/csv")})
            assert read.status_code == 200 and read.json()["rows"] == rows


async def test_custody_errors_unlisted_place_and_default_day(client, db, world):
    w = world
    await keyed(db, w.team, "left", stage="historical")
    draft = await preview(client, w, csv_bytes(
        "Item key,Name,Category,In kit,Held by,Seen with them on,Location,Status,Owner",
        "blank,Box,Kit,,,,,,",
        "both,Box,Kit,,example-001,,Shelf,,",
        "bad,Box,Kit,kit,example-001,,,,",
        "away,Box,Kit,,,,Shelf,Missing,",
        "when,Box,Kit,,,2025-05-01,Shelf,,",
        f"future,Box,Kit,,example-001,{today_utc() + timedelta(days=1)},,,",
        "unknown,Box,Kit,,not-here,,,,",
        "former,Box,Kit,,left,,,,",
        "owner,Box,Kit,,,,Shelf,,Missing owner",
        "other,Box,Kit,,,,Shelf,Lost,",
        "kit,Case,Kit,,,,Shelf,,",
        "held,Portable,Radio,,example-001,,,,",
        "spare,Cord,Cable,kit,,,,Missing,",
        "listed,Antenna,Antenna,,,,EXAMPLE SHELTER,,example county ema"))
    rows = {r["key_value"]: r for r in await rows_of(client, w.team, w.admin, draft["id"])}
    assert rows["blank"]["messages"][0]["text"] == "Say where it is: a kit, a member, a location, or Missing"
    assert rows["unknown"]["dependency_errors"][0]["kind"] == "member"
    assert rows["owner"]["dependency_errors"][0]["kind"] == "owner"
    assert "kept as written" in items(rows["kit"])["location"]["note"]
    assert (await commit(client, w.team, w.admin, draft))["counts"] == {"rows": 14, "created": 4, "error": 10}
    gear = await register(db)
    assert gear["Case"].usual_location == "Shelf" and gear["Case"].usual_location_id is None
    assert gear["Portable"].held_since == today_utc()
    assert gear["Antenna"].owner_id == w.owner["id"] and gear["Antenna"].usual_location_id == w.place["id"]
    assert (await custody.current_events(db, w.T))[gear["Cord"].id].to_kit_id == gear["Case"].id


# ========== REFERENCES, UPDATES AND REVERSAL ==========

async def test_nested_kits_cycles_and_dependencies(client, db, world):
    w = world
    header = "Item key,Name,Category,In kit,Location"
    draft = await preview(client, w, csv_bytes(
        header, "1,Cord,Cable,2,", "2,Inner,Kit,3,", "3,Outer,Kit,,Shelf",
        "4,First,Kit,5,", "5,Second,Kit,4,", "6,Third,Radio,4,", "7,Empty,Kit,,", "8,Fourth,Kit,7,",
        "9,Bad,Kit,1,", "10,Unknown,Radio,99,", "11,Self,Kit,11,", "12,Child,Radio,8,"))
    rows = await rows_of(client, w.team, w.admin, draft["id"])
    assert all("cycle" in str(rows[i]["messages"]) for i in (3, 4, 10))
    for i in (5, 7, 8, 9, 11):
        assert rows[i]["dependency_errors"][0]["kind"] == "asset"
    batch = await commit(client, w.team, w.admin, draft)
    assert batch["counts"] == {"rows": 12, "created": 3, "error": 9}
    gear = await register(db)
    assert gear["Cord"].parent_id == gear["Inner"].id and gear["Inner"].parent_id == gear["Outer"].id
    # The existing Inner -> Outer link closes the proposed cycle even though it isn't in the file.
    cycle = await preview(client, w, csv_bytes(header, "3,,,new,", "new,New,Kit,2,"))
    assert all(r["outcome"] == "error" and "cycle" in str(r["messages"])
               for r in await rows_of(client, w.team, w.admin, cycle["id"]))
    assert (await preview(client, w, csv_bytes("Item key,Category", "3,Radio")))["counts"]["error"] == 1
    assert await undo(client, w, batch) == {"kept": 0, "reversed": 3}


async def test_skips_duplicates_and_changed_kit_block_contents(client, db, world):
    w = world
    header = "Item key,Name,Category,In kit,Location"
    draft = await preview(client, w, csv_bytes(header, "a,Case,Kit,,Desk", "a,Case,Kit,,Shelf", "b,Wire,Cable,a,"))
    assert draft["counts"] == {"rows": 3, "error": 3}
    first, second, _ = await rows_of(client, w.team, w.admin, draft["id"])
    for row in (first, second):
        draft["version"] = await decide(client, w.team, w.admin, draft["id"], row["id"], draft["version"], "skip")
    assert (await commit(client, w.team, w.admin, draft))["counts"] == {"rows": 3, "skipped": 2, "error": 1}
    await apply_file(client, w, header, "a,Case,Kit,,Shelf")
    stale = await preview(client, w, csv_bytes(header, "b,Wire,Cable,a,", "a,Pack,Kit,,Shelf"))
    kit = (await register(db))["Case"]
    response = await call(client, "PATCH", f"/{w.T}/assets/{kit.id}", w.admin, {"version": kit.version, "name": "Bag"})
    assert response.status_code == 200
    assert (await commit(client, w.team, w.admin, stale))["counts"] == {"rows": 2, "conflict": 2}
    assert list(await register(db)) == ["Bag"]


async def test_updates_leave_assignment_owner_and_blanks_and_undo(client, db, world):
    w = world
    await owner(client, w, name="Example Club")
    await apply_file(client, w, "Item key,Name,Category,Location,Make,Owner,Cost",
                     "a,Portable,Radio,Example Shelter,Sample,Example County EMA,10.00", "k,Bag,Kit,Shelf,,,")
    data = csv_bytes("Item key,Name,Make,Owner,In kit,Held by,Seen with them on,Status,Location,Cost,Condition,Notes",
                     "a,Handheld,,Example Club,k,example-001,2025-06-01,Missing,Shelf,$12.34,Good,Spare")
    draft = await preview(client, w, data)
    row, = await rows_of(client, w.team, w.admin, draft["id"])
    fields = items(row)
    for key in ("in_kit", "held_by", "held_since", "status", "location", "owner"):
        assert not fields[key]["applied"]
        assert ("ownership change" if key == "owner" else "handoff") in fields[key]["note"]
    batch = await commit(client, w.team, w.admin, draft)
    assert batch["counts"] == {"rows": 1, "updated": 1}
    radio = (await register(db))["Handheld"]
    assert (radio.make, radio.cost_cents, radio.notes, radio.condition) == ("Sample", 1234, "Spare", "good")
    assert radio.owner_id == w.owner["id"] and radio.usual_location_id == w.place["id"]
    assert not radio.parent_id and not radio.held_by_membership_id and radio.status == "in_service"
    assert len(list(await db.scalars(select(TeamAssetCustodyEvent.id)))) == 2
    assert len(list(await db.scalars(select(TeamAssetOwnershipEvent.id)))) == 1
    assert await undo(client, w, batch) == {"kept": 0, "reversed": 1}
    radio = (await register(db))["Portable"]
    assert (radio.make, radio.cost_cents, radio.notes, radio.condition) == ("Sample", 1000, None, "unknown")
    fill = await preview(client, w, csv_bytes("Item key,Name,Cost", "a,Changed,20"), policy="fill_blanks")
    assert fill["counts"] == {"rows": 1, "unchanged": 1}
    invalid = await preview(client, w, csv_bytes("Item key,Cost,Funding source,Last inventory",
                                               "a,12.345,,", "k,,Grant,"))
    assert invalid["counts"] == {"rows": 2, "error": 2}


async def test_reversal_keeps_used_items_and_later_links(client, db, world):
    w = world
    batch = await apply_file(client, w, "Item key,Name,Category,Location",
                             "1,Checked out,Radio,Desk", "2,Tested,Antenna,Desk", "3,Task,Power,Desk",
                             "4,Case,Kit,Desk", "5,Loose,Cable,Desk", "6,Owned,Radio,Desk",
                             "7,Guide,Kit,Desk", "8,Spare,Antenna,Desk")
    gear = await register(db)
    result = await post(client, w, {"id": gear["Checked out"].id}, "checkout", membership_id=w.m["holder"])
    assert result.status_code == 201, result.text
    for path, payload in (
        (f"assets/{gear['Guide'].id}/guides/write", {"title": "Field procedure"}),
        (f"assets/{gear['Task'].id}/maintenance/tasks", {"name": "Inspect"}),
        ("assets", {"name": "Added later", "category": "radio", "parent_id": gear["Case"].id}),
        (f"assets/{gear['Owned'].id}/ownership", {"version": 1, "kind": "acquired", "to_owner_id": w.owner["id"]}),
    ):
        response = await call(client, "POST", f"/{w.T}/{path}", w.admin, payload)
        assert response.status_code == 201, response.text
    # A sweep still uses the previous edition's antenna after a replacement.
    path = f"/{w.T}/antenna-systems"
    setup = {"name": "Field", "component_ids": [gear["Tested"].id]}
    system = (await call(client, "POST", path, w.admin, setup)).json()
    path += f"/{system['id']}"
    assert (await call(client, "POST", path + "/sweeps", w.admin, EVIDENCE)).status_code == 201
    setup["component_ids"] = [gear["Spare"].id]
    assert (await call(client, "PUT", path + "?version=1", w.admin, setup)).status_code == 200
    assert await undo(client, w, batch) == {"reversed": 1, "kept": 7}
    assert set(await register(db)) == (set(gear) - {"Loose"}) | {"Added later"}
    assert not await custody.cache_problems(db) and not await ownership.cache_problems(db)
    assert all(r["messages"] for r in await rows_of(client, w.team, w.admin, batch["id"], "kept"))


# ========== PERMISSIONS AND KEY SCOPE ==========

async def test_kind_gates_cover_the_whole_batch(client, db, world):
    w = world
    roster, equip = w.u["roster"], w.u["equip"]
    path = f"/{w.T}/imports"
    data = csv_bytes("Item key,Name,Category,Location", "001,Wire,Cable,Desk")
    assert (await upload(client, w.team, roster, data, kind="assets")).status_code == 403
    draft = await preview(client, w, data, who="equip")
    people = await upload(client, w.team, roster, csv_bytes("Member key,First name", "001,Alex"))
    assert people.status_code == 201
    roster_kinds = ["members", "equipment", "stations", "capabilities", "past_activities"]
    for user, allowed, blocked in ((roster, roster_kinds, draft), (equip, ["assets", "sweeps"], people.json())):
        assert (await call(client, "GET", f"/{w.T}", user)).json()["may_import_kinds"] == allowed
        assert all(b["kind"] in allowed for b in (await call(client, "GET", path, user)).json())
        for kind in [*roster_kinds, "assets"]:
            for suffix in ("template.csv", "reference-keys.csv"):
                response = await call(client, "GET", f"{path}/{suffix}", user, params={"kind": kind, "namespace": NS})
                assert response.status_code == (200 if kind in allowed else 403)
        batch_path = f"{path}/{blocked['id']}"
        for suffix in ("", "/rows", "/corrections.csv"):
            assert (await call(client, "GET", batch_path + suffix, user)).status_code == 403
        for method, suffix in (("POST", "/commit"), ("POST", "/reverse"), ("DELETE", "")):
            assert (await call(client, method, batch_path + suffix, user, {"version": blocked["version"]})).status_code == 403
    assert (await commit(client, w.team, equip, draft))["counts"] == {"rows": 1, "created": 1}
    assert (await preview(client, w, data, namespace="Separate"))["counts"]["create"] == 1
    assert (await preview(client, w, csv_bytes("Item key,Name,Category,Held by", "a,Wire,Cable,example-001"),
                          namespace="Separate"))["counts"]["error"] == 1


async def test_ownership_catalog_and_mapping_follow_the_read_rule(client, world, monkeypatch):
    # Both equipment writers can see ownership today. Exercise the narrower rule separately.
    w = world
    monkeypatch.setattr(A, "may_see_ownership_records", lambda a: False)
    response = await call(client, "GET", f"/{w.T}/imports/template.csv", w.admin, params={"kind": "assets", "example": True})
    rows = csv_rows(response)
    assert "Example County EMA" not in response.text
    assert not {assets.TARGETS[k].label for k in assets.OWNERSHIP}.intersection(rows[1])
    draft = (await upload(client, w.team, w.admin, csv_bytes("Item key,Owner,Cost", "a,Example County EMA,20"),
                          kind="assets")).json()
    assert not assets.OWNERSHIP.intersection(t["key"] for t in draft["targets"])
    assert draft["suggested_mapping"]["columns"] == {"Item key": "key"}
    response = await call(client, "PUT", f"/{w.T}/imports/{draft['id']}/mapping", w.admin,
                          {"version": draft["version"], "columns": {"Owner": "owner"}})
    assert response.status_code == 422
