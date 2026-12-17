"""M3A-G review gate: the custody handoff transaction.

TEAM-ASSETS-CUSTODY.md "Phase M3A" exit: "every item resolves to one current
accountable assignment, concurrent kit/component checkout attempts cannot
both succeed, and a manifest change preserves prior handoff contents".

Each test is an attack on that invariant. tests/test_teams_custody.py already
proves the plain cases (two checkouts of one kit, a kit and a component, a
retried request id, a two-level cycle through a handoff, a partial return
with one item missing); these go further: the lock with version checks
switched off, two kits claiming one component, three-level and concurrent
cycles, a partial return with a component already at repair, every route
that moves an item, stale versions and superseded corrections, and the
maintenance triggers a move opens.

After every test, recompute_problems() rebuilds each item's cache from its
events, checks the event chain is continuous (each handoff starts where the
previous one ended) and the containment tree is sound, and must find
nothing. It is also the real-data check run against a copy of the Teams test
instance's database (see the gate report).

Runs on a file database so two requests are really in flight at once.
Synthetic data only.
"""
import asyncio
import json
from collections import defaultdict
from datetime import timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.database import Base
from app.models import (TeamAsset, TeamAssetCustodyEvent, TeamHistory, TeamMaintenanceTrigger, TeamMembership)
from app.teams import custody as C
from app.teams.constants import ASSET_KIT_CATEGORY
from tests.test_teams_custody import NOW, TODAY, add, build, events, get, go_kit, headers, post, rid

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture()
async def engine(tmp_path):
    """Separate connections, so two requests race for the team's lock."""
    eng = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'custody-gate.db'}", connect_args={"timeout": 30})
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


# ========== THE CHECKER: REBUILD THE CACHE FROM THE EVENTS ==========

def _same_place(before: C.Assignment, after: C.Assignment) -> bool:
    """A handoff's from side equals the previous event's to side. For an item
    in a kit the from side names the kit's holder at the time (who last had
    it), which the to side never stores, so the member is compared only where
    it is part of the assignment."""
    if before.kind != after.kind:
        return False
    keep_member = before.kind in ("member", "out_for_repair", "missing")
    return (before.location_id, before.place, before.kit_id) == (after.location_id, after.place, after.kit_id) and (
        not keep_member or before.membership_id == after.membership_id)


async def recompute_problems(db) -> list:
    """Every way the stored state disagrees with the event history, as
    readable strings. Empty when the invariant holds. Read-only."""
    problems = []
    assets = {a.id: a for a in (await db.scalars(select(TeamAsset))).all()}
    rows = (await db.scalars(select(TeamAssetCustodyEvent).order_by(TeamAssetCustodyEvent.id))).all()
    by_id = {row.id: row for row in rows}
    chains = defaultdict(list)
    for row in rows:
        asset = assets.get(row.asset_id)
        if asset is None or asset.team_id != row.team_id:
            problems.append(f"event {row.id}: asset {row.asset_id} is not on team {row.team_id}")
            continue
        if row.kind != C.PROBLEM:
            chains[row.asset_id].append(row)
        if row.to_kit_id is not None:
            kit = assets.get(row.to_kit_id)
            if kit is None or kit.team_id != row.team_id or kit.id == row.asset_id:
                problems.append(f"event {row.id}: to_kit_id {row.to_kit_id} is not another item of the team")
        if row.corrects_event_id is not None:
            fixed = by_id.get(row.corrects_event_id)
            if fixed is None or fixed.asset_id != row.asset_id or fixed.id >= row.id:
                problems.append(f"event {row.id}: corrects {row.corrects_event_id}, not an earlier row of the item")
    for asset_id, chain in chains.items():
        asset = assets[asset_id]
        newest = chain[-1]
        to = C.to_side(newest)
        expected = C.expected_cache(to)
        expected["held_since"] = C.utc_day(newest.happened_at) if to.kind == "member" else None
        for column, value in expected.items():
            if getattr(asset, column) != value:
                problems.append(f"asset {asset_id}: {column} is {getattr(asset, column)!r}, newest event "
                                f"{newest.id} says {value!r}")
        if chain[0].kind != "initial":
            problems.append(f"asset {asset_id}: first event {chain[0].id} is {chain[0].kind}, not initial")
        for before, after in zip(chain, chain[1:]):
            if after.kind == "initial":
                problems.append(f"asset {asset_id}: a second initial row {after.id}")
            elif C.from_side(after) is None or not _same_place(C.to_side(before), C.from_side(after)):
                problems.append(f"asset {asset_id}: event {after.id} starts from {C.from_side(after)}, "
                                f"event {before.id} ended at {C.to_side(before)}")
    # The containment tree: one parent, a kit of the same team, no loop, no
    # holder of its own, and nothing in use inside a retired kit.
    for asset in assets.values():
        if asset.parent_id is None:
            continue
        parent = assets.get(asset.parent_id)
        if parent is None or parent.team_id != asset.team_id or parent.category != ASSET_KIT_CATEGORY:
            problems.append(f"asset {asset.id}: parent {asset.parent_id} is not a kit of its team")
        if asset.held_by_membership_id is not None:
            problems.append(f"asset {asset.id}: inside a kit and held by {asset.held_by_membership_id}")
        if asset.status != "in_service":
            problems.append(f"asset {asset.id}: inside a kit with status {asset.status}")
        if parent is not None and parent.archived_at is not None and asset.archived_at is None:
            problems.append(f"asset {asset.id}: in use inside retired kit {parent.id}")
        seen, current = {asset.id}, asset
        while current.parent_id is not None and current.parent_id in assets:
            if current.parent_id in seen:
                problems.append(f"asset {asset.id}: containment loop through {current.parent_id}")
                break
            seen.add(current.parent_id)
            current = assets[current.parent_id]
    return problems


@pytest_asyncio.fixture(autouse=True)
async def _invariant_after_each_test(engine):
    """Every test in this file ends with the cache rebuilt from the events."""
    yield
    async with AsyncSession(engine) as session:
        assert await recompute_problems(session) == []
        assert await C.cache_problems(session) == []


# ========== HELPERS ==========

async def snapshot(db):
    """Everything a refused request must leave alone."""
    db.expire_all()
    assets = {a.id: (a.version, a.parent_id, a.held_by_membership_id, a.status, a.condition, a.archived_at)
              for a in (await db.scalars(select(TeamAsset))).all()}
    return (assets, await db.scalar(select(func.count()).select_from(TeamAssetCustodyEvent)),
            await db.scalar(select(func.count()).select_from(TeamHistory)),
            await db.scalar(select(func.count()).select_from(TeamMaintenanceTrigger)))


class SlowApply:
    """Once armed, holds each request inside the transaction, after its reads
    and before its write, so a second request arrives while the lock is held.
    Records the item each one was writing, so a test can see whether two
    requests both got that far."""
    def __init__(self):
        self.armed = False
        self.entered = []


@pytest.fixture()
def slow_apply(monkeypatch):
    real = C.apply
    state = SlowApply()

    async def held(*args, **kwargs):
        if state.armed:
            state.entered.append(args[5].id)
            await asyncio.sleep(0.3)
        return await real(*args, **kwargs)

    monkeypatch.setattr(C, "apply", held)
    return state


@pytest.fixture()
def no_version_check(monkeypatch):
    """Switch off the version check, so only the team lock and the re-read
    under it stand between two requests."""
    import app.routers.teams_custody as routes
    monkeypatch.setattr(routes, "check_version", lambda record, version: None)


async def task(client, w, item, expected=201, **body):
    r = await client.post(f"/api/teams/{w.T}/assets/{item['id']}/maintenance/tasks", json={"name": "Inspect", **body},
                          headers=headers(w.u["admin"]))
    assert r.status_code == expected, r.text
    return r.json().get("task_id")


async def work(client, w, item, task_id, result, due_on=None):
    r = await client.post(f"/api/teams/{w.T}/assets/{item['id']}/maintenance/records",
                          json=dict(task_id=task_id, due_on=due_on, done_on=TODAY.isoformat(),
                                    performer_id=w.m["admin"], result=result, work="Checked"),
                          headers=headers(w.u["admin"]))
    assert r.status_code == 201, r.text


async def triggers(db, task_id=None):
    db.expire_all()
    query = select(TeamMaintenanceTrigger).order_by(TeamMaintenanceTrigger.id)
    if task_id is not None:
        query = query.where(TeamMaintenanceTrigger.task_id == task_id)
    return (await db.scalars(query)).all()


async def patch(client, w, item, **body):
    version = body.pop("version", None)
    if version is None:
        version = (await get(client, w, item))["version"]
    return await client.patch(f"/api/teams/{w.T}/assets/{item['id']}", json={"version": version, **body},
                              headers=headers(w.u["admin"]))


async def lifecycle(client, w, item, verb, version=None):
    if version is None:
        version = (await get(client, w, item))["version"]
    return await client.post(f"/api/teams/{w.T}/assets/{item['id']}/{verb}", json={"version": version},
                             headers=headers(w.u["admin"]))


async def newest_event(db, asset_id):
    return [e for e in await events(db, asset_id) if e.kind != C.PROBLEM][-1]


SHELF = {"kind": "location", "place": "EMA office"}


# ========== 1. CONCURRENT CHECKOUT ==========

async def test_lock_alone_stops_a_double_checkout(client, db, slow_apply, no_version_check):
    """With the version check off, the team lock and the re-read under it
    still let only one of two simultaneous checkouts of a kit through."""
    w = await build(db)
    kit, items = await go_kit(client, w)
    before = await snapshot(db)
    slow_apply.armed = True
    results = await asyncio.gather(
        post(client, w, kit, "checkout", version=1, membership_id=w.m["holder"]),
        post(client, w, kit, "checkout", version=1, membership_id=w.m["other"]))
    codes = sorted(r.status_code for r in results)
    assert codes == [201, 400], [r.text for r in results]
    loser = next(r for r in results if r.status_code == 400)
    assert "with someone" in loser.json()["detail"]
    # Only the winner got as far as writing.
    assert slow_apply.entered == [kit["id"]]
    rows = [e for e in await events(db) if e.kind == "checkout"]
    assert len(rows) == 1
    after = await snapshot(db)
    assert after[1] == before[1] + 1 and after[2] == before[2] + 1


async def test_lock_alone_with_version_checks_on(client, db, slow_apply):
    """The same race through the real route: the loser waited on the lock and
    then found the kit's version moved."""
    w = await build(db)
    kit, items = await go_kit(client, w)
    version = (await get(client, w, kit))["version"]
    slow_apply.armed = True
    results = await asyncio.gather(*(post(client, w, kit, "checkout", version=version, membership_id=w.m[m])
                                     for m in ("holder", "other", "equip")))
    assert sorted(r.status_code for r in results) == [201, 409, 409], [r.text for r in results]
    assert len(slow_apply.entered) == 1
    assert [e.kind for e in await events(db, kit["id"])] == ["initial", "checkout"]


async def test_two_kits_racing_for_one_component(client, db, slow_apply):
    """A component in kit 1: kit 1 is checked out while someone moves the
    component into kit 2. One wins; the loser writes nothing; the winner's
    manifest says where the component really went."""
    w = await build(db)
    kit1 = await add(client, w, name="Kit 1", category="kit")
    kit2 = await add(client, w, name="Kit 2", category="kit")
    battery = await add(client, w, name="Battery", category="power", parent_id=kit1["id"])
    v1, vb = (await get(client, w, kit1))["version"], (await get(client, w, battery))["version"]
    before = await snapshot(db)
    slow_apply.armed = True
    results = await asyncio.gather(
        post(client, w, kit1, "checkout", version=v1, membership_id=w.m["holder"]),
        post(client, w, battery, "transfer", version=vb, to={"kind": "in_kit", "kit_id": kit2["id"]}))
    assert sorted(r.status_code for r in results) == [201, 409], [r.text for r in results]
    assert len(slow_apply.entered) == 1
    after = await snapshot(db)
    assert after[1] == before[1] + 1
    db.expire_all()
    where = (await db.get(TeamAsset, battery["id"])).parent_id
    if results[0].status_code == 201:
        assert where == kit1["id"]
        assert [p["id"] for p in results[0].json()["event"]["manifest"]["present"]] == [battery["id"]]
    else:
        assert where == kit2["id"]
        assert [e.kind for e in await events(db, kit1["id"])] == ["initial"]


async def test_one_loose_component_claimed_by_two_kits(client, db, slow_apply):
    w = await build(db)
    kit1 = await add(client, w, name="Kit 1", category="kit")
    kit2 = await add(client, w, name="Kit 2", category="kit")
    coax = await add(client, w, name="Coax", category="cable")
    slow_apply.armed = True
    results = await asyncio.gather(*(post(client, w, coax, "transfer", version=1, to={"kind": "in_kit", "kit_id": k["id"]})
                                     for k in (kit1, kit2)))
    assert sorted(r.status_code for r in results) == [201, 409], [r.text for r in results]
    db.expire_all()
    kits = {k["id"] for k in (kit1, kit2)}
    assert (await db.get(TeamAsset, coax["id"])).parent_id in kits
    # Only the kit it went into moved its version; the other is untouched.
    versions = sorted([(await get(client, w, k))["version"] for k in (kit1, kit2)])
    assert versions == [1, 2]


async def test_nested_kit_and_its_inner_component_race(client, db, slow_apply):
    """Two levels down: checking out the outer kit and the handheld inside its
    pouch at the same moment."""
    w = await build(db)
    kit, items = await go_kit(client, w)
    handheld = items["Handheld"]
    vk, vh = (await get(client, w, kit))["version"], (await get(client, w, handheld))["version"]
    slow_apply.armed = True
    results = await asyncio.gather(
        post(client, w, handheld, "checkout", version=vh, membership_id=w.m["other"]),
        post(client, w, kit, "checkout", version=vk, membership_id=w.m["holder"]))
    assert sorted(r.status_code for r in results) == [201, 409], [r.text for r in results]
    assert len([e for e in await events(db) if e.kind == "checkout"]) == 1


# ========== 2. PARTIAL RETURN ==========

async def test_partial_return_with_one_at_repair_and_one_missing(client, db):
    """Checked out whole; one component sent for repair while out; the kit
    comes back without another. Every item has one assignment, the kit's
    contents and the components' records agree, and the checkout's manifest
    still lists what was handed over."""
    w = await build(db)
    kit = await add(client, w, name="Go-kit", category="kit", usual_location="EMA office")
    radio = await add(client, w, name="Radio", parent_id=kit["id"])
    psu = await add(client, w, name="Power supply", category="power", parent_id=kit["id"])
    coax = await add(client, w, name="Coax", category="cable", parent_id=kit["id"])
    out = await post(client, w, kit, "checkout", membership_id=w.m["holder"])
    assert out.status_code == 201, out.text
    checkout_id = out.json()["event"]["id"]
    handed = sorted(p["name"] for p in out.json()["event"]["manifest"]["present"])
    assert handed == ["Coax", "Power supply", "Radio"]
    stored = (await db.get(TeamAssetCustodyEvent, checkout_id)).manifest
    # The radio fails in the field and goes straight to the shop.
    r = await post(client, w, radio, "to-repair", destination="Radio shop", liaison_membership_id=w.m["equip"])
    assert r.status_code == 201, r.text
    assert r.json()["event"]["from_assignment"]["kind"] == "in_kit"
    # Someone who read the kit before the radio left now has a stale kit.
    r = await post(client, w, kit, "return", version=out.json()["asset"]["version"], to=SHELF)
    assert r.status_code == 409
    # The radio is not in the kit any more, so it cannot be "came back".
    r = await post(client, w, kit, "return", to=SHELF, came_back=[radio["id"], coax["id"]])
    assert r.status_code == 400
    r = await post(client, w, kit, "return", to=SHELF, came_back=[coax["id"]], investigator_membership_id=w.m["equip"])
    assert r.status_code == 201, r.text
    manifest = r.json()["event"]["manifest"]
    assert [p["name"] for p in manifest["present"]] == ["Coax"]
    assert sorted((a["name"], a["kind"]) for a in manifest["away"]) == [
        ("Power supply", "missing"), ("Radio", "out_for_repair")]
    assert manifest["not_back"] == [psu["id"]] and manifest["came_back"] == [coax["id"]]
    db.expire_all()
    state = {a: await db.get(TeamAsset, a) for a in (kit["id"], radio["id"], psu["id"], coax["id"])}
    assert (state[kit["id"]].held_by_membership_id, state[kit["id"]].status) == (None, "in_service")
    assert (state[radio["id"]].parent_id, state[radio["id"]].status) == (None, "out_for_repair")
    assert (state[psu["id"]].parent_id, state[psu["id"]].status) == (None, "missing")
    assert (state[coax["id"]].parent_id, state[coax["id"]].status) == (kit["id"], "in_service")
    # Both away items still name the kit they are expected back in.
    assert (await newest_event(db, radio["id"])).to_kit_id == kit["id"]
    missing = await newest_event(db, psu["id"])
    assert (missing.to_kit_id, missing.to_membership_id) == (kit["id"], w.m["equip"])
    assert missing.from_membership_id == w.m["holder"]
    detail = await get(client, w, kit)
    assert [c["name"] for c in detail["contents"]] == ["Coax"]
    # The original checkout row is unchanged.
    assert (await db.get(TeamAssetCustodyEvent, checkout_id)).manifest == stored
    # The radio's own timeline still shows the kit checkout it went out with.
    timeline = (await client.get(f"/api/teams/{w.T}/assets/{radio['id']}/custody",
                                 headers=headers(w.u["admin"]))).json()["events"]
    assert any(e["id"] == checkout_id and e["via_kit"]["id"] == kit["id"] for e in timeline)
    # Back from repair into the kit; the power supply turns up and goes back in.
    r = await post(client, w, radio, "from-repair", to={"kind": "in_kit", "kit_id": kit["id"]})
    assert r.status_code == 201, r.text
    r = await post(client, w, psu, "found", to={"kind": "in_kit", "kit_id": kit["id"]})
    assert r.status_code == 201, r.text
    again = await post(client, w, kit, "checkout", membership_id=w.m["other"])
    assert sorted(p["name"] for p in again.json()["event"]["manifest"]["present"]) == handed
    assert again.json()["event"]["manifest"]["away"] == []


async def test_manifest_change_keeps_earlier_handoff_contents(client, db):
    """A swap (radio out for repair, spare in) changes the kit's contents; the
    earlier handoffs keep the contents they had."""
    w = await build(db)
    kit, items = await go_kit(client, w)
    first = await post(client, w, kit, "checkout", membership_id=w.m["holder"])
    returned = await post(client, w, kit, "return", to=SHELF)
    assert returned.status_code == 201, returned.text
    rows_before = {e.id: e.manifest for e in await events(db, kit["id"])}
    spare = await add(client, w, name="Spare FT-891")
    r = await post(client, w, items["FT-891 #1"], "to-repair", destination="Shop", liaison_membership_id=w.m["equip"])
    assert r.status_code == 201, r.text
    r = await post(client, w, spare, "transfer", to={"kind": "in_kit", "kit_id": kit["id"]})
    assert r.status_code == 201, r.text
    second = await post(client, w, kit, "checkout", membership_id=w.m["other"])
    names = sorted(p["name"] for p in second.json()["event"]["manifest"]["present"])
    assert "Spare FT-891" in names and "FT-891 #1" not in names
    assert [a["name"] for a in second.json()["event"]["manifest"]["away"]] == ["FT-891 #1"]
    rows_after = {e.id: e.manifest for e in await events(db, kit["id"])}
    assert all(rows_after[i] == manifest for i, manifest in rows_before.items())
    first_names = sorted(p["name"] for p in first.json()["event"]["manifest"]["present"])
    assert "FT-891 #1" in first_names and "Spare FT-891" not in first_names


# ========== 3. CONTAINMENT CYCLES ==========

async def test_cycles_are_refused_and_write_nothing(client, db):
    w = await build(db)
    c = await add(client, w, name="Trailer", category="kit")
    b = await add(client, w, name="Tote", category="kit", parent_id=c["id"])
    a = await add(client, w, name="Pouch", category="kit", parent_id=b["id"])
    loose = await add(client, w, name="Loose kit", category="kit")
    foreign = await client.post(f"/api/teams/{w.other_team.id}/assets", json={"name": "Their kit", "category": "kit"},
                                headers=headers(w.u["foreign_admin"]))
    assert foreign.status_code == 201, foreign.text
    retired = await add(client, w, name="Old kit", category="kit")
    assert (await lifecycle(client, w, retired, "retire")).status_code == 200
    before = await snapshot(db)
    attempts = [
        (c, a["id"]),               # three levels: C into A, A is in B in C
        (c, b["id"]),               # into its own child
        (b, a["id"]),               # a nested kit into its own child
        (c, c["id"]),               # into itself
        (loose, foreign.json()["id"]),  # another team's kit
        (loose, retired["id"]),     # a retired kit
        (loose, 999999),            # no such item
    ]
    for item, target in attempts:
        r = await post(client, w, item, "transfer", to={"kind": "in_kit", "kit_id": target})
        assert r.status_code == 400, (item["name"], target, r.text)
        # A correction is checked the same way.
        newest = await newest_event(db, item["id"])
        r = await post(client, w, item, "correction", corrects_event_id=newest.id,
                       to={"kind": "in_kit", "kit_id": target}, note="Attack")
        assert r.status_code == 400, (item["name"], target, r.text)
    # Out for repair or missing names the kit it is expected back in: that
    # kit is held to the same rules (this team's, not the item itself).
    for target in (foreign.json()["id"], a["id"], 999999):
        newest = await newest_event(db, a["id"])
        r = await post(client, w, a, "correction", corrects_event_id=newest.id,
                       to={"kind": "missing", "membership_id": w.m["equip"], "kit_id": target}, note="Attack")
        assert r.status_code == 400, (target, r.text)
    assert await snapshot(db) == before


async def test_concurrent_moves_cannot_make_a_loop(client, db, slow_apply):
    w = await build(db)
    k1 = await add(client, w, name="Kit 1", category="kit")
    k2 = await add(client, w, name="Kit 2", category="kit")
    slow_apply.armed = True
    results = await asyncio.gather(
        post(client, w, k1, "transfer", version=1, to={"kind": "in_kit", "kit_id": k2["id"]}),
        post(client, w, k2, "transfer", version=1, to={"kind": "in_kit", "kit_id": k1["id"]}))
    assert sorted(r.status_code for r in results) == [201, 409], [r.text for r in results]


async def test_concurrent_moves_cannot_make_a_loop_on_the_lock_alone(client, db, slow_apply, no_version_check):
    """Version checks off: the cycle check under the lock refuses the second."""
    w = await build(db)
    k1 = await add(client, w, name="Kit 1", category="kit")
    k2 = await add(client, w, name="Kit 2", category="kit")
    k3 = await add(client, w, name="Kit 3", category="kit")
    slow_apply.armed = True
    results = await asyncio.gather(
        post(client, w, k1, "transfer", version=1, to={"kind": "in_kit", "kit_id": k2["id"]}),
        post(client, w, k2, "transfer", version=1, to={"kind": "in_kit", "kit_id": k3["id"]}),
        post(client, w, k3, "transfer", version=1, to={"kind": "in_kit", "kit_id": k1["id"]}))
    # Two of the three moves fit together; the third would close the loop.
    assert sorted(r.status_code for r in results) == [201, 201, 400], [r.text for r in results]
    assert "inside this item" in next(r for r in results if r.status_code == 400).json()["detail"]


# ========== 4. ONE ASSIGNMENT THROUGH EVERY ROUTE ==========

async def test_every_route_that_moves_an_item_keeps_the_cache(client, db):
    """One kit and one radio taken through every action that moves something,
    with the full rebuild after each step, not only at the end."""
    w = await build(db)
    kit, items = await go_kit(client, w)
    radio = await add(client, w, name="Loose radio")

    async def step(item, verb, expect=201, **body):
        r = await post(client, w, item, verb, **body)
        assert r.status_code == expect, (verb, r.text)
        db.expire_all()
        assert await recompute_problems(db) == [], verb
        return r

    await step(kit, "checkout", membership_id=w.m["holder"], due_on=(TODAY + timedelta(days=3)).isoformat())
    await step(kit, "transfer", to={"kind": "member", "membership_id": w.m["other"]})
    await step(items["Coax"], "checkout", membership_id=w.m["holder"])  # taken out of a kit someone holds
    await step(kit, "return", to=SHELF, came_back=[i["id"] for n, i in items.items() if n != "Coax"])
    await step(items["Coax"], "transfer", to={"kind": "in_kit", "kit_id": kit["id"]})
    await step(items["Pouch"], "transfer", to={"kind": "member", "membership_id": w.m["holder"]})  # a nested kit out
    await step(items["Pouch"], "return", to={"kind": "in_kit", "kit_id": kit["id"]})
    await step(kit, "to-repair", destination="Shop", liaison_membership_id=w.m["equip"])
    await step(kit, "from-repair", to=SHELF)
    await step(kit, "missing", investigator_membership_id=w.m["equip"])
    await step(kit, "found", to={"kind": "member", "membership_id": w.m["holder"]})
    newest = await newest_event(db, kit["id"])
    await step(kit, "correction", corrects_event_id=newest.id, to={"kind": "location", "place": "Trailer"},
               note="It was in the trailer")
    await step(radio, "checkout", membership_id=w.m["noaccount"], acknowledgment="paper")
    r = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/problem", json={"request_id": rid(), "note": "Hum"},
                          headers=headers(w.u["admin"]))
    assert r.status_code == 201, r.text
    # A problem note is not the current assignment.
    db.expire_all()
    assert await recompute_problems(db) == []
    # The member leaves with the radio: the record keeps them as holder.
    member = await db.get(TeamMembership, w.m["noaccount"])
    member.stage, member.historical_disposition, member.historical_on = "historical", "left", TODAY
    await db.commit()
    await step(radio, "checkout", expect=400, membership_id=w.m["noaccount"])
    await step(radio, "transfer", expect=400, to={"kind": "member", "membership_id": w.m["noaccount"]})
    newest = await newest_event(db, radio["id"])
    # A correction may keep the former member it already names.
    await step(radio, "correction", corrects_event_id=newest.id,
               to={"kind": "member", "membership_id": w.m["noaccount"]}, note="Due date was wrong")
    await step(radio, "return", to=SHELF)
    # Retire and restore change no custody.
    for verb in ("retire", "restore"):
        assert (await lifecycle(client, w, radio, verb)).status_code == 200
        db.expire_all()
        assert await recompute_problems(db) == []
    rows = await events(db, kit["id"])
    assert [e.kind for e in rows] == ["initial", "checkout", "transfer", "return", "to_repair", "from_repair",
                                      "missing", "found", "correction"]


async def test_retired_item_records_no_handoff_on_any_route(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    # Retired on the shelf: an item with a member is not retired (decision (a) below).
    assert (await lifecycle(client, w, radio, "retire")).status_code == 200
    before = await snapshot(db)
    newest = await newest_event(db, radio["id"])
    for verb, body in (("transfer", {"to": SHELF}), ("return", {"to": SHELF}),
                       ("to-repair", {"destination": "Shop", "liaison_membership_id": w.m["equip"]}),
                       ("missing", {"investigator_membership_id": w.m["equip"]}),
                       ("correction", {"corrects_event_id": newest.id, "to": SHELF, "note": "x"})):
        r = await post(client, w, radio, verb, **body)
        assert r.status_code == 400, (verb, r.text)
    assert await snapshot(db) == before


# ========== 5. VERSION RACES ==========

async def test_stale_edit_after_a_custody_move(client, db):
    """An edit form opened on a component before its kit moved is stale."""
    w = await build(db)
    kit, items = await go_kit(client, w)
    handheld = items["Handheld"]
    stale = (await get(client, w, handheld))["version"]
    stale_kit = (await get(client, w, kit))["version"]
    assert (await post(client, w, kit, "checkout", membership_id=w.m["holder"])).status_code == 201
    before = await snapshot(db)
    assert (await patch(client, w, handheld, version=stale, name="Renamed")).status_code == 409
    assert (await patch(client, w, kit, version=stale_kit, notes="x")).status_code == 409
    assert (await lifecycle(client, w, handheld, "retire", version=stale)).status_code == 409
    assert await snapshot(db) == before


async def test_correction_of_a_superseded_handoff_is_refused(client, db):
    """Checked out to one member, then transferred to another. A correction
    naming the first checkout would otherwise become the current assignment
    and silently undo the transfer that followed it."""
    w = await build(db)
    radio = await add(client, w, name="Radio")
    first = (await post(client, w, radio, "checkout", membership_id=w.m["holder"])).json()["event"]
    stale = (await get(client, w, radio))["version"]
    second = (await post(client, w, radio, "transfer", to={"kind": "member", "membership_id": w.m["other"]})).json()
    # A stale form is refused by the version.
    r = await post(client, w, radio, "correction", version=stale, corrects_event_id=first["id"],
                   to={"kind": "member", "membership_id": w.m["equip"]}, note="Wrong member")
    assert r.status_code == 409
    # A current version naming the superseded row is refused too.
    before = await snapshot(db)
    r = await post(client, w, radio, "correction", corrects_event_id=first["id"],
                   to={"kind": "member", "membership_id": w.m["equip"]}, note="Wrong member")
    assert r.status_code == 409, r.text
    assert await snapshot(db) == before
    db.expire_all()
    assert (await db.get(TeamAsset, radio["id"])).held_by_membership_id == w.m["other"]
    # The newest handoff can be corrected, and then the correction itself.
    r = await post(client, w, radio, "correction", corrects_event_id=second["event"]["id"],
                   to={"kind": "member", "membership_id": w.m["equip"]}, note="Wrong member")
    assert r.status_code == 201, r.text
    fix = r.json()["event"]["id"]
    r = await post(client, w, radio, "correction", corrects_event_id=fix, to=SHELF, note="Never left")
    assert r.status_code == 201, r.text
    # A problem note after it does not change which row is the newest.
    await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/problem", json={"request_id": rid(), "note": "Hum"},
                      headers=headers(w.u["admin"]))
    newest = await newest_event(db, radio["id"])
    r = await post(client, w, radio, "correction", corrects_event_id=newest.id, to={"kind": "location", "place": "Shelf 2"},
                   note="Other shelf")
    assert r.status_code == 201, r.text


async def test_racing_corrections_of_the_same_row(client, db, slow_apply):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    first = (await post(client, w, radio, "checkout", membership_id=w.m["holder"])).json()
    version = first["asset"]["version"]
    slow_apply.armed = True
    results = await asyncio.gather(*(post(client, w, radio, "correction", version=version,
                                          corrects_event_id=first["event"]["id"],
                                          to={"kind": "member", "membership_id": w.m[m]}, note="Wrong member")
                                     for m in ("other", "equip")))
    assert sorted(r.status_code for r in results) == [201, 409], [r.text for r in results]


# Restoring or retiring a component while its kit is checked out is refused
# outright since decisions (a) and (b) (section 8), so those two are tested there.
@pytest.mark.parametrize("change", ["register", "dispose"])
async def test_changing_a_held_kits_contents_makes_its_forms_stale(client, db, change):
    """A kit checked out, then its contents changed without a handoff: a
    component restored (it was retired when the kit went out), a new item
    registered straight into it, a component retired, or a component
    recorded disposed of (which retires it). A return form read before the
    change lists the contents as they were; sent as is, a restored or new
    item would be recorded missing, "last confirmed" with a holder who never
    had it. The kit's contents changed, so the stale form is refused."""
    w = await build(db)
    kit = await add(client, w, name="Go-kit", category="kit")
    radio = await add(client, w, name="Radio", parent_id=kit["id"])
    spare = await add(client, w, name="Spare battery", category="power", parent_id=kit["id"])
    if change == "restore":
        assert (await lifecycle(client, w, spare, "retire")).status_code == 200
    out = await post(client, w, kit, "checkout", membership_id=w.m["holder"])
    assert out.status_code == 201, out.text
    stale = (await get(client, w, kit))["version"]
    before = {p["name"] for p in out.json()["event"]["manifest"]["present"]}
    if change == "restore":
        assert before == {"Radio"}
        assert (await lifecycle(client, w, spare, "restore")).status_code == 200
    elif change == "register":
        spare = await add(client, w, name="Late addition", parent_id=kit["id"])
    elif change == "retire":
        assert (await lifecycle(client, w, spare, "retire")).status_code == 200
    else:
        owner = await client.post(f"/api/teams/{w.T}/asset-owners", json={"name": "County EMA", "kind": "organization"},
                                  headers=headers(w.u["admin"]))
        assert owner.status_code == 201, owner.text
        base = f"/api/teams/{w.T}/assets/{spare['id']}/ownership"
        for body in ({"kind": "acquired", "to_owner_id": owner.json()["id"]},
                     {"kind": "disposed", "disposal_reason": "scrapped", "happened_on": TODAY.isoformat()}):
            r = await client.post(base, json={"version": (await get(client, w, spare))["version"], **body},
                                  headers=headers(w.u["admin"]))
            assert r.status_code == 201, r.text
        assert (await get(client, w, spare))["retired"] is True
    r = await post(client, w, kit, "return", version=stale, to=SHELF, came_back=[radio["id"]])
    assert r.status_code == 409, r.text
    assert (await newest_event(db, spare["id"])).kind == "initial"


# ========== 6. MAINTENANCE COUPLING ==========

async def test_concurrent_returns_open_one_trigger_per_task(client, db, slow_apply):
    w = await build(db)
    kit, items = await go_kit(client, w)
    radio = await add(client, w, name="Radio")
    kit_task = await task(client, w, kit, triggers=["after_return", "before_checkout"])
    inner_task = await task(client, w, items["Handheld"], triggers=["after_return"])
    radio_task = await task(client, w, radio, triggers=["after_return"])
    for item in (kit, radio):
        assert (await post(client, w, item, "checkout", membership_id=w.m["holder"])).status_code == 201
    # The pre-checkout check opened when the task was added; the rest are new.
    opened = {t.id for t in await triggers(db)}
    vk, vr = (await get(client, w, kit))["version"], (await get(client, w, radio))["version"]
    key = rid()
    slow_apply.armed = True
    results = await asyncio.gather(
        post(client, w, kit, "return", version=vk, request_id=key, to=SHELF),
        post(client, w, kit, "return", version=vk, request_id=key, to=SHELF),   # a retry, in flight at once
        post(client, w, kit, "return", version=vk, to=SHELF),                   # a second person
        post(client, w, radio, "return", version=vr, to=SHELF))
    kit_codes = sorted(r.status_code for r in results[:3])
    # Whoever takes the lock first wins; the retry answers with the first
    # result only when its own first attempt was the winner.
    assert kit_codes in ([200, 201, 409], [201, 409, 409]), [r.text for r in results]
    assert results[3].status_code == 201, results[3].text
    won = {r.json()["event"]["id"] for r in results[:3] if r.status_code in (200, 201)}
    assert len(won) == 1
    new = [t for t in await triggers(db) if t.id not in opened]
    by_task = defaultdict(list)
    for t in new:
        by_task[t.task_id].append(t.kind)
    assert {k: sorted(v) for k, v in by_task.items()} == {
        kit_task: ["after_return"], inner_task: ["after_return"], radio_task: ["after_return"]}
    # Each trigger names the one return event that opened it.
    opened_by = {t.event_id for t in new}
    returns = {e.id for e in await events(db) if e.kind == "return"}
    assert len(returns) == 2 and opened_by <= returns


async def test_refused_moves_open_no_trigger(client, db):
    w = await build(db)
    kit, items = await go_kit(client, w)
    await task(client, w, kit, triggers=["after_return"])
    await task(client, w, items["Coax"], triggers=["after_return"])
    blocking = await task(client, w, kit, name="Kit inspection", impact="blocking")
    assert (await post(client, w, kit, "checkout", membership_id=w.m["holder"])).status_code == 201
    # Out in the field the kit is found unserviceable and fails its inspection.
    assert (await patch(client, w, kit, condition="out_of_service")).status_code == 200
    await work(client, w, kit, blocking, "fail")
    before = await snapshot(db)
    # Stale version, wrong state, and a return to service the failed task blocks.
    assert (await post(client, w, kit, "return", version=1, to=SHELF)).status_code == 409
    assert (await post(client, w, kit, "found", to=SHELF)).status_code == 400
    back = [i["id"] for n, i in items.items() if n != "Coax"]
    r = await post(client, w, kit, "return", to=SHELF, came_back=back, condition="fair")
    assert r.status_code == 409 and "Kit inspection" in r.json()["detail"], r.text
    # Nothing at all from the refused partial return: no missing row for the coax, no trigger.
    assert await snapshot(db) == before
    db.expire_all()
    assert (await db.get(TeamAsset, items["Coax"]["id"])).parent_id == kit["id"]
    # Coming back still out of service is a move: it goes through, opens the
    # triggers, and records the coax missing.
    r = await post(client, w, kit, "return", to=SHELF, came_back=back)
    assert r.status_code == 201, r.text
    assert len(await triggers(db)) == before[3] + 1   # the kit's after_return; the coax is missing, not returned


async def test_only_a_failed_blocking_task_refuses_return_to_service(client, db):
    w = await build(db)
    cases = {}
    for name, impact, result in (("advisory fail", "advisory", "fail"), ("review fail", "review", "fail"),
                                 ("blocking pass", "blocking", "pass"), ("blocking overdue", "blocking", None),
                                 ("blocking fail", "blocking", "fail")):
        item = await add(client, w, name=name, condition="out_of_service")
        due = (TODAY - timedelta(days=10)).isoformat()
        task_id = await task(client, w, item, name=name, impact=impact, first_due_on=due, interval_count=1,
                             interval_unit="months")
        if result:
            await work(client, w, item, task_id, result, due_on=due)
        assert (await post(client, w, item, "to-repair", destination="Shop",
                           liaison_membership_id=w.m["equip"])).status_code == 201
        cases[name] = item
    for name, item in cases.items():
        r = await post(client, w, item, "from-repair", to=SHELF, condition="good")
        assert r.status_code == (409 if name == "blocking fail" else 201), (name, r.text)
    blocked = cases["blocking fail"]
    # The same failure blocks a correction that would put it back in service,
    # and the edit form; staying out of service is allowed.
    newest = await newest_event(db, blocked["id"])
    r = await post(client, w, blocked, "correction", corrects_event_id=newest.id, to=SHELF, condition="good", note="x")
    assert r.status_code == 409, r.text
    assert (await patch(client, w, blocked, condition="good")).status_code == 409
    assert (await post(client, w, blocked, "from-repair", to=SHELF)).status_code == 201


async def test_marking_damaged_never_lifts_out_of_service(client, db):
    """A component already out of service with a failed blocking test comes
    back in a kit marked damaged. Damaged means needs repair; it must not
    quietly move the component from out of service to needs repair, which
    lets it be checked out again without the passing test."""
    w = await build(db)
    kit = await add(client, w, name="Go-kit", category="kit")
    radio = await add(client, w, name="Radio", parent_id=kit["id"])
    blocking = await task(client, w, radio, name="Radio check", impact="blocking")
    assert (await patch(client, w, radio, condition="out_of_service")).status_code == 200
    await work(client, w, radio, blocking, "fail")
    assert (await post(client, w, kit, "checkout", membership_id=w.m["holder"])).status_code == 201
    r = await post(client, w, kit, "return", to=SHELF, damaged=[radio["id"]])
    assert r.status_code == 201, r.text
    assert (await get(client, w, radio))["condition"] == "out_of_service"
    # The handheld that was fine before is marked as it came back.
    good = await add(client, w, name="Handheld", parent_id=kit["id"], condition="good")
    assert (await post(client, w, kit, "checkout", membership_id=w.m["holder"])).status_code == 201
    r = await post(client, w, kit, "return", to=SHELF, damaged=[good["id"]])
    assert r.status_code == 201, r.text
    assert (await get(client, w, good))["condition"] == "needs_repair"
    # And the out-of-service radio cannot be handed to anyone.
    assert (await post(client, w, radio, "checkout", membership_id=w.m["other"])).status_code == 400


# ========== 7. OTHER WAYS TO BREAK ONE ACCOUNTABLE ASSIGNMENT ==========

async def test_return_into_a_pouch_that_did_not_come_back(client, db):
    """The kit is returned into its own pouch, and the pouch is left out of
    came_back. Recording the pouch missing first takes it out of the kit, so
    the cycle check on the kit's destination, made after that, saw no loop:
    the kit ended up inside the missing pouch that is expected back in it."""
    w = await build(db)
    kit, items = await go_kit(client, w)
    assert (await post(client, w, kit, "checkout", membership_id=w.m["holder"])).status_code == 201
    before = await snapshot(db)
    back = [i["id"] for n, i in items.items() if n not in ("Pouch", "Handheld")]
    r = await post(client, w, kit, "return", to={"kind": "in_kit", "kit_id": items["Pouch"]["id"]}, came_back=back)
    assert r.status_code == 400, r.text
    assert await snapshot(db) == before


# ========== 8. DECISIONS AFTER THE GATE (items a-e of the report) ==========

async def test_retire_waits_for_outstanding_custody(client, db):
    """(a) Design 5.13 step 5: outstanding custody is resolved before an item
    is retired. With a member, or inside a kit a member holds, or out for
    repair: refused. Missing: retiring is the explicit write-off."""
    w = await build(db)
    radio = await add(client, w, name="Radio")
    kit = await add(client, w, name="Go-kit", category="kit")
    inner = await add(client, w, name="Handheld", parent_id=kit["id"])
    lost = await add(client, w, name="Charger")
    shop = await add(client, w, name="Amp")
    assert (await post(client, w, radio, "checkout", membership_id=w.m["holder"])).status_code == 201
    assert (await post(client, w, kit, "checkout", membership_id=w.m["holder"])).status_code == 201
    assert (await post(client, w, shop, "to-repair", destination="Shop",
                       liaison_membership_id=w.m["equip"])).status_code == 201
    assert (await post(client, w, lost, "missing", investigator_membership_id=w.m["equip"])).status_code == 201
    before = await snapshot(db)
    for item, words in ((radio, "checked out"), (inner, "inside Go-kit"), (shop, "out for repair")):
        r = await lifecycle(client, w, item, "retire")
        assert r.status_code == 400 and words in r.json()["detail"], r.text
    assert await snapshot(db) == before
    assert (await lifecycle(client, w, lost, "retire")).status_code == 200


async def test_restore_waits_for_the_kit_to_come_back(client, db):
    """(b) A retired item keeps its place in its kit. Restoring it while the
    kit is out would put it with a holder who never received it."""
    w = await build(db)
    kit = await add(client, w, name="Go-kit", category="kit")
    radio = await add(client, w, name="Radio", parent_id=kit["id"])
    assert (await lifecycle(client, w, radio, "retire")).status_code == 200
    assert (await post(client, w, kit, "checkout", membership_id=w.m["holder"])).status_code == 201
    before = await snapshot(db)
    r = await lifecycle(client, w, radio, "restore")
    assert r.status_code == 400 and "Go-kit" in r.json()["detail"], r.text
    assert await snapshot(db) == before
    assert (await post(client, w, kit, "return", to=SHELF)).status_code == 201
    assert (await lifecycle(client, w, radio, "restore")).status_code == 200


async def test_no_handoff_into_or_out_of_a_kit_that_is_away(client, db):
    """(c) Nobody has a missing kit, or one at the repair shop, to put an item
    in or take one out. A correction may still say so."""
    w = await build(db)
    gone = await add(client, w, name="Pouch", category="kit")
    inside = await add(client, w, name="Battery", parent_id=gone["id"])
    shop = await add(client, w, name="Case", category="kit")
    radio = await add(client, w, name="Radio")
    assert (await post(client, w, gone, "missing", investigator_membership_id=w.m["equip"])).status_code == 201
    assert (await post(client, w, shop, "to-repair", destination="Shop",
                       liaison_membership_id=w.m["equip"])).status_code == 201
    before = await snapshot(db)
    for kit in (gone, shop):
        r = await post(client, w, radio, "transfer", to={"kind": "in_kit", "kit_id": kit["id"]})
        assert r.status_code == 400 and kit["name"] in r.json()["detail"], r.text
    r = await post(client, w, inside, "checkout", membership_id=w.m["holder"])
    assert r.status_code == 400 and "Pouch" in r.json()["detail"], r.text
    r = await post(client, w, inside, "transfer", to=SHELF)
    assert r.status_code == 400, r.text
    assert await snapshot(db) == before
    # The record was wrong: the battery was on the shelf all along.
    newest = await newest_event(db, inside["id"])
    r = await post(client, w, inside, "correction", corrects_event_id=newest.id, to=SHELF, note="Never in the pouch")
    assert r.status_code == 201, r.text


async def test_triggers_follow_the_move_not_the_route(client, db):
    """(d) A correction from out for repair to a place asks the return-to-
    service check and opens the after-repair task. (e) A transfer from a
    member to a shelf is a return and opens the after-return task."""
    w = await build(db)
    radio = await add(client, w, name="Radio")
    repair_task = await task(client, w, radio, name="After repair", triggers=["after_repair"])
    return_task = await task(client, w, radio, name="After return", triggers=["after_return"])
    assert (await post(client, w, radio, "to-repair", destination="Shop",
                       liaison_membership_id=w.m["equip"])).status_code == 201
    newest = await newest_event(db, radio["id"])
    r = await post(client, w, radio, "correction", corrects_event_id=newest.id, to=SHELF, note="Never sent")
    assert r.status_code == 201, r.text
    assert [t.kind for t in await triggers(db, repair_task)] == ["after_repair"]
    assert (await post(client, w, radio, "checkout", membership_id=w.m["holder"])).status_code == 201
    assert (await post(client, w, radio, "transfer", to=SHELF)).status_code == 201
    assert [t.kind for t in await triggers(db, return_task)] == ["after_return"]


async def test_correction_out_of_repair_meets_a_failed_blocking_task(client, db):
    """(d) The correction route is no way around a failed blocking test."""
    w = await build(db)
    radio = await add(client, w, name="Radio")
    blocking = await task(client, w, radio, name="Radio check", impact="blocking")
    await work(client, w, radio, blocking, "fail")
    assert (await post(client, w, radio, "to-repair", destination="Shop",
                       liaison_membership_id=w.m["equip"])).status_code == 201
    before = await snapshot(db)
    newest = await newest_event(db, radio["id"])
    r = await post(client, w, radio, "correction", corrects_event_id=newest.id, to=SHELF, note="x")
    assert r.status_code == 409 and "Radio check" in r.json()["detail"], r.text
    assert await snapshot(db) == before
