"""Teams equipment custody (TEAM-ASSETS-CUSTODY.md 5.13, roadmap M3A-1).

The M3A-G scenarios ahead of the gate: concurrent checkout of a kit and of a
component in it, a partial return, a containment cycle tried through a
handoff, a retried request id. Also: the containment invariants still hold,
the initial rows migration 0023 makes from a register, who may do and read
what, the overdue and "equipment to recover" rows, acknowledgment, and the
register's edit form recording a correction. After each scenario the cached
columns must agree with the newest event (custody.cache_problems).

Runs on a file database so two requests can be in flight at once.
Synthetic data only.
"""
import asyncio
import json
import uuid
from types import SimpleNamespace
from datetime import date, datetime, timedelta, timezone

import pytest
import pytest_asyncio
from alembic import command
from sqlalchemy import create_engine, select, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.auth import create_access_token
from app.database import BASELINE_REVISION, Base, alembic_config
from app.encrypted_types import EncryptedText
from app.models import (
    TEAM_PROFILE_PURPOSE, TeamAsset, TeamAssetCustodyEvent, TeamGrant, TeamHistory, TeamMemberProfile, TeamMembership,
    User, UserRole,
)
from app.teams import access as A
from app.teams import custody as C
from app.teams.service import create_team

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
TODAY = NOW.date()
SECRET_NOTE = "custody-note-synthetic-secret"
BASELINE = __import__("pathlib").Path(__file__).resolve().parent.parent / "alembic" / "baseline_schema.sql"


@pytest_asyncio.fixture()
async def engine(tmp_path):
    """Separate connections, so two requests can race for the team's lock."""
    eng = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'custody.db'}", connect_args={"timeout": 30})
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


def headers(user):
    if user is None:
        return {}
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(user.id)})}"}


def rid():
    return uuid.uuid4().hex


async def _user(db, key, role=UserRole.USER):
    user = User(email=f"{key}@example.com", callsign=f"N1{key[:4].upper()}", name=key.title(), role=role,
                is_active=True, mfa_enabled=role == UserRole.ADMIN)
    db.add(user)
    await db.flush()
    return user


async def _member(db, team, user, stage="active", grant=None):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, stage_changed_at=NOW,
                            created_at=NOW)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, email_mode="account" if user else "own",
                             first_name=None if user else "Nora", last_name=None if user else "Noaccount",
                             callsign=None if user else "N1NOA"))
    if grant:
        db.add(TeamGrant(membership_id=member.id, kind=grant, granted_at=NOW))
    await db.flush()
    return member


class World:
    pass


async def build(db):
    w = World()
    w.u = {}
    for key in ("admin", "foreign_admin", "holder", "other", "roster", "equip", "stranger"):
        w.u[key] = await _user(db, key)
    w.u["site_admin"] = await _user(db, "site_admin", UserRole.ADMIN)
    w.team = await create_team(db, w.u["admin"], name="County Team")
    w.other_team = await create_team(db, w.u["foreign_admin"], name="Other Team")
    w.m = {}
    w.m["admin"] = await db.scalar(select(TeamMembership).where(TeamMembership.team_id == w.team.id,
                                                                 TeamMembership.user_id == w.u["admin"].id))
    w.m["holder"] = await _member(db, w.team, w.u["holder"])
    w.m["other"] = await _member(db, w.team, w.u["other"])
    w.m["roster"] = await _member(db, w.team, w.u["roster"], grant="roster_manager")
    w.m["equip"] = await _member(db, w.team, w.u["equip"], grant="equipment_manager")
    w.m["noaccount"] = await _member(db, w.team, None)
    w.m["foreign"] = await _member(db, w.other_team, w.u["stranger"])
    await db.commit()
    w.T = w.team.id
    # Plain ids, safe after the session expires its objects.
    w.u = {key: SimpleNamespace(id=user.id) for key, user in w.u.items()}
    w.m = {key: member.id for key, member in w.m.items()}
    return w


async def add(client, w, expect=201, **fields):
    body = {"name": "Item", "category": "radio", **fields}
    r = await client.post(f"/api/teams/{w.T}/assets", json=body, headers=headers(w.u["admin"]))
    assert r.status_code == expect, r.text
    return r.json()


async def go_kit(client, w):
    """A go-kit with four items, one of them a pouch holding a fifth."""
    kit = await add(client, w, name="Go-kit 2", category="kit", usual_location="EMA office")
    items = {}
    for name in ("FT-891 #1", "Power supply", "Coax"):
        items[name] = await add(client, w, name=name, parent_id=kit["id"])
    pouch = await add(client, w, name="Pouch", category="kit", parent_id=kit["id"])
    items["Pouch"] = pouch
    items["Handheld"] = await add(client, w, name="Handheld", parent_id=pouch["id"])
    return kit, items


async def get(client, w, item, who="admin"):
    return (await client.get(f"/api/teams/{w.T}/assets/{item['id']}", headers=headers(w.u[who]))).json()


async def post(client, w, item, verb, who="admin", version=None, **body):
    if version is None:
        version = (await get(client, w, item))["version"]
    body = {"version": version, "request_id": body.pop("request_id", rid()), **body}
    return await client.post(f"/api/teams/{w.T}/assets/{item['id']}/{verb}", json=body, headers=headers(w.u[who]))


async def events(db, asset_id=None):
    db.expire_all()
    query = select(TeamAssetCustodyEvent).order_by(TeamAssetCustodyEvent.id)
    if asset_id is not None:
        query = query.where(TeamAssetCustodyEvent.asset_id == asset_id)
    return (await db.scalars(query)).all()


async def consistent(db):
    db.expire_all()
    assert await C.cache_problems(db) == []


# ========== CHECKOUT, TRANSFER, RETURN ==========

async def test_registration_records_an_initial_row(client, db):
    w = await build(db)
    item = await add(client, w, name="Radio", held_by_membership_id=w.m["holder"], held_since="2026-01-02",
                     held_note=SECRET_NOTE)
    rows = await events(db, item["id"])
    assert [(r.kind, r.to_kind, r.to_membership_id, r.from_register) for r in rows] == [
        ("initial", "member", w.m["holder"], False)]
    # Nothing was handed over, so nothing waits for an acknowledgment.
    assert not C.needs_acknowledgment(rows[0])
    body = await get(client, w, item)
    assert body["assignment"]["kind"] == "member" and body["assignment"]["member"]["membership_id"] == w.m["holder"]
    assert body["custody"]["acknowledgment_pending"] is False
    await consistent(db)


async def test_checkout_moves_a_kit_with_its_contents(client, db):
    w = await build(db)
    kit, items = await go_kit(client, w)
    r = await post(client, w, kit, "checkout", membership_id=w.m["holder"], purpose="SET exercise",
                   due_on=(TODAY + timedelta(days=7)).isoformat())
    assert r.status_code == 201, r.text
    event = r.json()["event"]
    assert event["kind"] == "checkout" and event["to_assignment"]["member"]["membership_id"] == w.m["holder"]
    assert event["from_assignment"]["kind"] == "location" and event["from_assignment"]["place"] == "EMA office"
    # The manifest as transferred: every present item, at every depth.
    assert sorted(i["name"] for i in event["manifest"]["present"]) == sorted(items)
    radio = await get(client, w, items["Handheld"])
    assert radio["assignment"]["kind"] == "in_kit" and radio["outer_kit"]["id"] == kit["id"]
    assert radio["kit_assignment"]["member"]["membership_id"] == w.m["holder"]
    # Its own holder stays empty: it is held with the kit.
    db.expire_all()
    assert (await db.get(TeamAsset, items["Handheld"]["id"])).held_by_membership_id is None
    assert (await db.get(TeamAsset, kit["id"])).held_by_membership_id == w.m["holder"]
    await consistent(db)


async def test_checkout_to_a_member_without_an_account(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio", usual_location="Shelf")
    r = await post(client, w, radio, "checkout", membership_id=w.m["noaccount"], acknowledgment="in_person")
    assert r.status_code == 201, r.text
    assert r.json()["event"]["acknowledgment"] == "in_person"
    assert r.json()["asset"]["custody"]["acknowledgment_pending"] is False
    await consistent(db)


async def test_checkout_refuses_wrong_states_and_people(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    for membership in (w.m["foreign"], 999999):
        r = await post(client, w, radio, "checkout", membership_id=membership)
        assert r.status_code == 400, r.text
    assert (await post(client, w, radio, "checkout", membership_id=w.m["holder"])).status_code == 201
    # Already with someone: transfer or return, not a second checkout.
    assert (await post(client, w, radio, "checkout", membership_id=w.m["other"])).status_code == 400
    # A return goes to a place or a kit.
    r = await post(client, w, radio, "return", to={"kind": "member", "membership_id": w.m["other"]})
    assert r.status_code == 400
    # Out of service: not handed to a member.
    broken = await add(client, w, name="Broken", condition="out_of_service")
    assert (await post(client, w, broken, "checkout", membership_id=w.m["holder"])).status_code == 400
    # A time in the future, or before the last handoff, is refused.
    later = (NOW + timedelta(days=1)).isoformat()
    r = await post(client, w, radio, "transfer", to={"kind": "member", "membership_id": w.m["other"]}, happened_at=later)
    assert r.status_code == 400
    earlier = (NOW - timedelta(days=30)).isoformat()
    r = await post(client, w, radio, "transfer", to={"kind": "member", "membership_id": w.m["other"]},
                   happened_at=earlier)
    assert r.status_code == 400
    assert len(await events(db, radio["id"])) == 2
    await consistent(db)


async def test_transfer_chain_keeps_the_trail(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    await post(client, w, radio, "checkout", membership_id=w.m["holder"])
    r = await post(client, w, radio, "transfer", to={"kind": "member", "membership_id": w.m["other"]})
    assert r.status_code == 201, r.text
    r = await post(client, w, radio, "return", to={"kind": "location", "place": "Trailer storage"}, condition="fair")
    assert r.status_code == 201, r.text
    assert r.json()["asset"]["condition"] == "fair"
    rows = await events(db, radio["id"])
    assert [(r.kind, r.from_membership_id, r.to_membership_id) for r in rows] == [
        ("initial", None, None), ("checkout", None, w.m["holder"]),
        ("transfer", w.m["holder"], w.m["other"]), ("return", w.m["other"], None)]
    timeline = (await client.get(f"/api/teams/{w.T}/assets/{radio['id']}/custody", headers=headers(w.u["admin"]))).json()
    assert [e["kind"] for e in timeline["events"]] == ["return", "transfer", "checkout", "initial"]
    await consistent(db)


# ========== M3A-G: CONCURRENCY, RETRIES, CYCLES, PARTIAL RETURN ==========

async def test_two_checkouts_of_the_same_kit_one_wins(client, db):
    w = await build(db)
    kit, _ = await go_kit(client, w)
    version = (await get(client, w, kit))["version"]
    results = await asyncio.gather(
        post(client, w, kit, "checkout", version=version, membership_id=w.m["holder"]),
        post(client, w, kit, "checkout", version=version, membership_id=w.m["other"]))
    assert sorted(r.status_code for r in results) == [201, 409]
    assert [e.kind for e in await events(db, kit["id"])] == ["initial", "checkout"]
    await consistent(db)


async def test_kit_and_component_checkout_race_one_wins(client, db):
    w = await build(db)
    kit, items = await go_kit(client, w)
    radio = items["Handheld"]
    kit_version, radio_version = (await get(client, w, kit))["version"], (await get(client, w, radio))["version"]
    results = await asyncio.gather(
        post(client, w, kit, "checkout", version=kit_version, membership_id=w.m["holder"]),
        post(client, w, radio, "checkout", version=radio_version, membership_id=w.m["other"]))
    assert sorted(r.status_code for r in results) == [201, 409], [r.text for r in results]
    handoffs = [e for e in await events(db) if e.kind == "checkout"]
    assert len(handoffs) == 1
    await consistent(db)


async def test_kit_handoff_makes_a_component_request_stale_and_the_reverse(client, db):
    """The same race, in order: whichever lands first moves the other's version."""
    w = await build(db)
    kit, items = await go_kit(client, w)
    radio = items["FT-891 #1"]
    stale_radio = (await get(client, w, radio))["version"]
    assert (await post(client, w, kit, "checkout", membership_id=w.m["holder"])).status_code == 201
    r = await post(client, w, radio, "checkout", version=stale_radio, membership_id=w.m["other"])
    assert r.status_code == 409
    # Taking a component out moves the kit's version (its contents changed).
    stale_kit = (await get(client, w, kit))["version"]
    r = await post(client, w, radio, "transfer", to={"kind": "member", "membership_id": w.m["other"]})
    assert r.status_code == 201, r.text
    r = await post(client, w, kit, "return", version=stale_kit, to={"kind": "location", "place": "EMA office"})
    assert r.status_code == 409
    await consistent(db)


async def test_retry_with_the_same_request_id_returns_the_first_result(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    version = (await get(client, w, radio))["version"]
    key = rid()
    first = await post(client, w, radio, "checkout", version=version, request_id=key, membership_id=w.m["holder"])
    again = await post(client, w, radio, "checkout", version=version, request_id=key, membership_id=w.m["holder"])
    assert first.status_code == 201 and again.status_code == 200, again.text
    assert again.json()["event"]["id"] == first.json()["event"]["id"]
    assert [e.kind for e in await events(db, radio["id"])] == ["initial", "checkout"]
    # Two retries at once still make one handoff.
    other = await add(client, w, name="Other radio")
    version = (await get(client, w, other))["version"]
    key = rid()
    results = await asyncio.gather(*(post(client, w, other, "checkout", version=version, request_id=key,
                                          membership_id=w.m["other"]) for _ in range(2)))
    assert sorted(r.status_code for r in results) == [200, 201]
    assert [e.kind for e in await events(db, other["id"])] == ["initial", "checkout"]
    # The same id on another item or action is refused, not answered with the wrong result.
    r = await post(client, w, other, "return", request_id=key, to={"kind": "location", "place": "Shelf"})
    assert r.status_code == 409
    await consistent(db)


async def test_containment_cycle_through_a_handoff_is_refused(client, db):
    w = await build(db)
    trailer = await add(client, w, name="Trailer", category="kit")
    backpack = await add(client, w, name="Backpack", category="kit", parent_id=trailer["id"])
    radio = await add(client, w, name="Radio")
    before = len(await events(db))
    for target in (backpack["id"], trailer["id"]):
        r = await post(client, w, trailer, "transfer", to={"kind": "in_kit", "kit_id": target})
        assert r.status_code == 400, r.text
    # Not into something that is not a kit.
    r = await post(client, w, trailer, "transfer", to={"kind": "in_kit", "kit_id": radio["id"]})
    assert r.status_code == 400
    assert len(await events(db)) == before
    db.expire_all()
    assert (await db.get(TeamAsset, trailer["id"])).parent_id is None
    # The nested kit can come out and go back in.
    r = await post(client, w, backpack, "transfer", to={"kind": "location", "place": "Shelf"})
    assert r.status_code == 201, r.text
    r = await post(client, w, backpack, "transfer", to={"kind": "in_kit", "kit_id": trailer["id"]})
    assert r.status_code == 201, r.text
    await consistent(db)


async def test_partial_return_records_the_rest_missing(client, db):
    w = await build(db)
    kit, items = await go_kit(client, w)
    assert (await post(client, w, kit, "checkout", membership_id=w.m["holder"])).status_code == 201
    back = [items[n]["id"] for n in ("FT-891 #1", "Power supply", "Pouch", "Handheld")]
    # A partial return cannot record the kit as good.
    r = await post(client, w, kit, "return", to={"kind": "location", "place": "EMA office"}, came_back=back,
                   condition="good")
    assert r.status_code == 400
    # Something cannot come back without the kit it is inside.
    r = await post(client, w, kit, "return", to={"kind": "location", "place": "EMA office"},
                   came_back=[items["Handheld"]["id"]])
    assert r.status_code == 400
    r = await post(client, w, kit, "return", to={"kind": "location", "place": "EMA office"}, came_back=back,
                   damaged=[items["Power supply"]["id"]], investigator_membership_id=w.m["equip"])
    assert r.status_code == 201, r.text
    manifest = r.json()["event"]["manifest"]
    assert manifest["not_back"] == [items["Coax"]["id"]]
    assert [a["name"] for a in manifest["away"]] == ["Coax"]
    assert "Coax" not in [p["name"] for p in manifest["present"]]
    coax = await get(client, w, items["Coax"])
    assert coax["assignment"]["kind"] == "missing" and coax["assignment"]["kit"]["id"] == kit["id"]
    assert coax["assignment"]["member"]["membership_id"] == w.m["equip"]
    # Last confirmed with the returning holder.
    assert coax["custody"]["last_confirmed"]["kind"] == "in_kit"
    assert coax["custody"]["last_confirmed"]["member"]["membership_id"] == w.m["holder"]
    assert (await get(client, w, items["Power supply"]))["condition"] == "needs_repair"
    # Not reset to ready: its condition is what it was.
    assert (await get(client, w, kit))["condition"] == "unknown"
    # The next checkout lists Coax as away, not as moved.
    r = await post(client, w, kit, "checkout", membership_id=w.m["other"])
    assert [a["name"] for a in r.json()["event"]["manifest"]["away"]] == ["Coax"]
    # Found and put back in the kit, it is present again.
    r = await post(client, w, coax, "found", to={"kind": "in_kit", "kit_id": kit["id"]})
    assert r.status_code == 201, r.text
    assert (await get(client, w, coax))["assignment"]["kind"] == "in_kit"
    await consistent(db)


async def test_repair_round_trip_and_missing(client, db):
    w = await build(db)
    kit, items = await go_kit(client, w)
    radio = items["FT-891 #1"]
    r = await post(client, w, radio, "to-repair", destination="Radio shop", liaison_membership_id=w.m["equip"],
                   expected_return_on=(TODAY + timedelta(days=14)).isoformat(), note=SECRET_NOTE)
    assert r.status_code == 201, r.text
    body = r.json()["asset"]
    assert body["status"] == "out_for_repair" and body["parent"] is None
    assert body["assignment"]["place"] == "Radio shop" and body["assignment"]["kit"]["id"] == kit["id"]
    assert body["custody"]["expected_return_on"] is not None
    # Still out for repair: no checkout, no second send.
    assert (await post(client, w, radio, "checkout", membership_id=w.m["holder"])).status_code == 400
    r = await post(client, w, radio, "from-repair", to={"kind": "in_kit", "kit_id": kit["id"]}, condition="good")
    assert r.status_code == 201, r.text
    r = await post(client, w, kit, "missing", investigator_membership_id=w.m["admin"])
    assert r.status_code == 201, r.text
    assert (await get(client, w, kit))["status"] == "missing"
    # The contents are missing with it, still inside it.
    assert (await get(client, w, radio))["kit_assignment"]["kind"] == "missing"
    await consistent(db)


async def test_correction_names_the_row_it_corrects(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    first = (await post(client, w, radio, "checkout", membership_id=w.m["holder"])).json()["event"]
    r = await post(client, w, radio, "correction", corrects_event_id=first["id"],
                   to={"kind": "member", "membership_id": w.m["other"]}, note="Wrong member picked")
    assert r.status_code == 201, r.text
    rows = await events(db, radio["id"])
    assert [r.kind for r in rows] == ["initial", "checkout", "correction"]
    assert rows[1].to_membership_id == w.m["holder"]  # never edited
    assert rows[2].corrects_event_id == rows[1].id
    timeline = (await client.get(f"/api/teams/{w.T}/assets/{radio['id']}/custody", headers=headers(w.u["admin"]))).json()
    checkout = next(e for e in timeline["events"] if e["kind"] == "checkout")
    assert checkout["corrected_by_event_id"] == rows[2].id
    # A correction says what was wrong, and names a row of this item.
    other = await add(client, w, name="Other")
    r = await post(client, w, other, "correction", corrects_event_id=first["id"],
                   to={"kind": "location", "place": "Shelf"}, note="x")
    assert r.status_code == 400
    await consistent(db)


# ========== CONTAINMENT STILL HOLDS ==========

async def test_containment_invariants_hold_through_handoffs(client, db):
    w = await build(db)
    kit, items = await go_kit(client, w)
    await post(client, w, kit, "checkout", membership_id=w.m["holder"])
    # An item in a kit has no holder of its own, even through the edit form.
    r = await client.patch(f"/api/teams/{w.T}/assets/{items['Coax']['id']}", headers=headers(w.u["admin"]),
                           json={"version": (await get(client, w, items["Coax"]))["version"],
                                 "held_by_membership_id": w.m["other"]})
    assert r.status_code == 400
    # A kit with contents is not retired.
    r = await client.post(f"/api/teams/{w.T}/assets/{kit['id']}/retire", headers=headers(w.u["admin"]),
                          json={"version": (await get(client, w, kit))["version"]})
    assert r.status_code == 400
    # A retired item records no handoff.
    loose = await add(client, w, name="Spare")
    retired = (await client.post(f"/api/teams/{w.T}/assets/{loose['id']}/retire", headers=headers(w.u["admin"]),
                                 json={"version": loose["version"]})).json()
    assert (await post(client, w, retired, "checkout", membership_id=w.m["holder"])).status_code == 400
    # Taking a component out to a member detaches it; the kit keeps the rest.
    r = await post(client, w, items["Coax"], "checkout", membership_id=w.m["other"])
    assert r.status_code == 201, r.text
    assert r.json()["asset"]["parent"] is None
    assert (await get(client, w, kit))["content_count"] == 3
    await consistent(db)


async def test_edit_form_changes_no_custody(client, db):
    """The register's edit form refuses the holder, kit and status and records no custody event."""
    w = await build(db)
    radio = await add(client, w, name="Radio")
    r = await client.patch(f"/api/teams/{w.T}/assets/{radio['id']}", headers=headers(w.u["equip"]),
                           json={"version": radio["version"], "held_by_membership_id": w.m["holder"], "condition": "good"})
    assert r.status_code == 400 and "Check out" in r.json()["detail"]
    r = await client.patch(f"/api/teams/{w.T}/assets/{radio['id']}", headers=headers(w.u["equip"]),
                           json={"version": radio["version"], "condition": "good"})
    assert r.status_code == 200, r.text
    assert [e.kind for e in await events(db, radio["id"])] == ["initial"]
    await consistent(db)


async def test_history_names_holder_never_notes(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    await post(client, w, radio, "checkout", membership_id=w.m["holder"], note=SECRET_NOTE, purpose=SECRET_NOTE)
    await post(client, w, radio, "return", to={"kind": "location", "place": SECRET_NOTE}, note=SECRET_NOTE)
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("asset.custody_%"))
                             .order_by(TeamHistory.id))).all()
    assert [r.action for r in rows] == ["asset.custody_checkout", "asset.custody_return"]
    assert all(json.loads(r.details)["holder"] == "N1HOLD" and json.loads(r.details)["name"] == "Radio" for r in rows)
    assert all(SECRET_NOTE not in r.details for r in rows)


# ========== INITIAL ROWS FROM THE REGISTER (MIGRATION 0023) ==========

def _plain(stored):
    return EncryptedText(TEAM_PROFILE_PURPOSE).process_result_value(stored, None)


def _insert(conn, table, **values):
    conn.execute(text(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join(':' + k for k in values)})"),
                 values)


async def test_migration_makes_one_initial_row_per_item_from_the_register(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'register.db'}")
    with engine.begin() as conn:
        conn.connection.executescript(BASELINE.read_text())
        command.stamp(alembic_config(conn), BASELINE_REVISION)
        command.upgrade(alembic_config(conn), "0021")
    created = "2026-01-05 10:00:00.000000"
    with engine.begin() as conn:
        _insert(conn, "teams", id=1, name="Register Team", kind="team", programs="[]", discoverable=0, version=1,
                created_at=created, country="US")
        _insert(conn, "team_memberships", id=11, team_id=1, stage="active", stage_changed_at=created, created_at=created,
                version=1)
        _insert(conn, "team_locations", id=21, team_id=1, name="EMA Office A", location_type="eoc", is_supported=1,
                created_at=created, version=1)
        rows = [
            # id, name, category, parent, holder, held_since, status, usual_location_id, usual_location
            (1, "Go-kit", "kit", None, 11, "2026-02-01", "in_service", None, None),
            (2, "Radio in kit", "radio", 1, None, None, "in_service", None, None),
            (3, "Shelf radio", "radio", None, None, None, "in_service", 21, None),
            (4, "Typed place", "power", None, None, None, "in_service", None, "Trailer"),
            (5, "Nowhere", "cable", None, None, None, "in_service", None, None),
            (6, "Lost from kit", "radio", 1, None, None, "missing", None, None),
            (7, "Lost with member", "radio", None, 11, "2026-03-01", "missing", None, None),
            (8, "At the shop", "radio", None, None, None, "out_for_repair", None, None),
        ]
        for i, name, category, parent, holder, since, status, loc, place in rows:
            _insert(conn, "team_assets", id=i, team_id=1, name=name, category=category, parent_id=parent,
                    held_by_membership_id=holder, held_since=since, held_note="note" if holder else None,
                    status=status, usual_location_id=loc, usual_location=place, condition="unknown",
                    created_at=created, version=1)
    before = {}
    with engine.connect() as conn:
        for row in conn.execute(text("SELECT id, status, parent_id, held_by_membership_id, usual_location_id, "
                                     "usual_location FROM team_assets")).mappings():
            before[row["id"]] = dict(row)
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "head")
    with engine.connect() as conn:
        made = conn.execute(text("SELECT asset_id, kind, to_kind, to_membership_id, to_location_id, to_place, "
                                 "to_kit_id, from_kind, from_membership_id, from_register, note, happened_at "
                                 "FROM team_asset_custody_events ORDER BY asset_id")).mappings().all()
        after = {row["id"]: dict(row) for row in conn.execute(text(
            "SELECT id, status, parent_id, held_by_membership_id, held_note FROM team_assets")).mappings()}
    assert [r["asset_id"] for r in made] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert all(r["kind"] == "initial" and r["from_register"] for r in made)
    # The place and the note are stored encrypted; read them back through the type.
    assert made[3]["to_place"].startswith("enc1:") and "Trailer" not in made[3]["to_place"]
    assert made[0]["note"].startswith("enc1:")
    by_id = {r["asset_id"]: {**r, "to_place": _plain(r["to_place"]), "note": _plain(r["note"])} for r in made}
    # The migration's frozen reading agrees with the app's.
    for asset_id, row in before.items():
        stub = TeamAsset(status=row["status"], parent_id=row["parent_id"],
                         held_by_membership_id=row["held_by_membership_id"],
                         usual_location_id=row["usual_location_id"], usual_location=row["usual_location"])
        expected = C.register_reading(stub)
        got = by_id[asset_id]
        assert (got["to_kind"], got["to_membership_id"], got["to_location_id"], got["to_place"], got["to_kit_id"]) == (
            expected.kind, expected.membership_id, expected.location_id, expected.place, expected.kit_id), asset_id
    assert by_id[1]["happened_at"].startswith("2026-02-01") and by_id[1]["note"] == "note"
    assert by_id[5]["to_kind"] == "location" and by_id[5]["to_place"] is None  # nothing made up
    # Missing from a kit: expected back in it, and no longer inside it.
    assert by_id[6]["to_kit_id"] == 1 and after[6]["parent_id"] is None
    # Missing with a member: last confirmed with them, and the holder cleared.
    assert (by_id[7]["from_kind"], by_id[7]["from_membership_id"]) == ("member", 11)
    assert after[7]["held_by_membership_id"] is None
    # The plain-text note is cleared on every row; it survives only on the event, encrypted.
    assert all(row["held_note"] is None for row in after.values())
    # Every other row kept its columns.
    for asset_id in (1, 2, 3, 4, 5, 8):
        assert after[asset_id]["parent_id"] == before[asset_id]["parent_id"]
        assert after[asset_id]["held_by_membership_id"] == before[asset_id]["held_by_membership_id"]


async def test_items_with_no_history_read_from_the_register(client, db):
    """A team that records no events reads as before, with the assignment added."""
    w = await build(db)
    kit = TeamAsset(team_id=w.T, name="Kit", category="kit", held_by_membership_id=w.m["holder"], created_at=NOW)
    db.add(kit)
    await db.flush()
    db.add(TeamAsset(team_id=w.T, name="Radio", category="radio", parent_id=kit.id, created_at=NOW))
    await db.commit()
    listed = (await client.get(f"/api/teams/{w.T}/assets", headers=headers(w.u["other"]))).json()["items"]
    by_name = {i["name"]: i for i in listed}
    assert by_name["Kit"]["assignment"]["kind"] == "member"
    assert by_name["Radio"]["assignment"]["kind"] == "in_kit"
    assert by_name["Radio"]["holder"]["membership_id"] == w.m["holder"]  # as before
    assert by_name["Kit"]["custody"] is None  # terms are the holder's and staff's
    # And the first handoff works from that reading.
    r = await post(client, w, {"id": kit.id}, "return", to={"kind": "location", "place": "Shelf"})
    assert r.status_code == 201, r.text
    await consistent(db)


# ========== WHO MAY DO AND READ WHAT ==========

# (read the timeline, see terms of a held item, record a checkout, acknowledge, report a problem)
MATRIX = {
    "admin": (True, True, True, False, True),
    "equip": (True, True, True, False, True),
    "holder": (True, True, False, True, True),
    "other": (False, False, False, False, False),
    "roster": (True, True, False, False, False),
    "site_admin": (False, False, False, False, False),
    "stranger": (False, False, False, False, False),
}


@pytest.mark.parametrize("who", sorted(MATRIX))
async def test_custody_access_matrix(client, db, who):
    timeline_ok, terms_ok, record_ok, ack_ok, problem_ok = MATRIX[who]
    w = await build(db)
    radio = await add(client, w, name="Radio")
    await post(client, w, radio, "checkout", membership_id=w.m["holder"], note=SECRET_NOTE,
               due_on=(TODAY + timedelta(days=3)).isoformat())
    user = w.u[who]
    r = await client.get(f"/api/teams/{w.T}/assets/{radio['id']}/custody", headers=headers(user))
    assert (r.status_code == 200) == timeline_ok, r.text
    if r.status_code == 200:
        # The holder never reads a note someone else wrote.
        assert (SECRET_NOTE in r.text) == (who != "holder")
    r = await client.get(f"/api/teams/{w.T}/assets/{radio['id']}", headers=headers(user))
    if who == "stranger":
        assert r.status_code in (403, 404)
    else:
        assert r.status_code == 200
        assert (r.json()["custody"] is not None) == terms_ok
        assert r.json()["held_by_me"] == (who == "holder")
    spare = await add(client, w, name="Spare")
    r = await post(client, w, spare, "checkout", who=who, membership_id=w.m["other"])
    assert (r.status_code == 201) == record_ok, r.text
    r = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/acknowledge", json={}, headers=headers(user))
    assert (r.status_code == 200) == ack_ok, r.text
    r = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/problem", headers=headers(user),
                          json={"request_id": rid(), "note": "Antenna loose"})
    assert (r.status_code == 201) == problem_ok, r.text
    await consistent(db)


def test_section_leader_and_archived_team_rules():
    """A section leader reads no team's register; an archived team records nothing."""
    leader = A.TeamAccess(team_id=1, discoverable=True, archived=False, is_section_team=False, signed_in=True,
                          user_id=9, is_section_leader=True)
    assert not A.may_see_equipment(leader) and not A.may_read_custody_timeline(leader, None)
    assert not A.may_record_custody(leader) and not A.may_report_equipment_problem(leader, None)
    holder = A.TeamAccess(team_id=1, discoverable=True, archived=True, is_section_team=False, signed_in=True,
                          user_id=9, membership_id=5, stage="active", is_equipment_manager=True)
    assert not A.may_record_custody(holder) and not A.may_acknowledge_custody(holder, 5)
    # A holder who is no longer a teammate is not treated as one.
    former = A.TeamAccess(team_id=1, discoverable=True, archived=False, is_section_team=False, signed_in=True,
                          user_id=9, membership_id=5, stage="historical")
    assert not A.is_equipment_holder(former, 5)


async def test_acknowledgment_by_holder_and_by_staff(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    await post(client, w, radio, "checkout", membership_id=w.m["holder"])
    rows = (await client.get(f"/api/teams/{w.T}/attention", headers=headers(w.u["holder"]))).json()["items"]
    assert [(i["kind"], i["item_id"]) for i in rows if i["kind"].startswith("equipment")] == [
        ("equipment_acknowledge", radio["id"])]
    # The holder acknowledges in the app only; staff say how.
    r = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/acknowledge", json={"method": "paper"},
                          headers=headers(w.u["holder"]))
    assert r.status_code == 403
    r = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/acknowledge", json={}, headers=headers(w.u["holder"]))
    assert r.status_code == 200 and r.json()["custody"]["acknowledgment"] == "in_app"
    again = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/acknowledge", json={},
                              headers=headers(w.u["holder"]))
    assert again.status_code == 200
    rows = (await client.get(f"/api/teams/{w.T}/attention", headers=headers(w.u["holder"]))).json()["items"]
    assert not [i for i in rows if i["kind"] == "equipment_acknowledge"]
    # Staff record a phone acknowledgment for someone else.
    other = await add(client, w, name="Other")
    await post(client, w, other, "checkout", membership_id=w.m["noaccount"])
    r = await client.post(f"/api/teams/{w.T}/assets/{other['id']}/acknowledge", json={}, headers=headers(w.u["equip"]))
    assert r.status_code == 400
    r = await client.post(f"/api/teams/{w.T}/assets/{other['id']}/acknowledge", json={"method": "phone"},
                          headers=headers(w.u["equip"]))
    assert r.status_code == 200 and r.json()["custody"]["acknowledgment"] == "phone"
    # Nothing was blocked while it was pending: a transfer before acknowledging is fine.
    third = await add(client, w, name="Third")
    await post(client, w, third, "checkout", membership_id=w.m["holder"])
    assert (await post(client, w, third, "transfer", to={"kind": "member", "membership_id": w.m["other"]})).status_code == 201
    await consistent(db)


# ========== NEEDS ATTENTION: OVERDUE AND RECOVERY ==========

async def test_overdue_is_shown_and_never_acted_on(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    past = (TODAY - timedelta(days=2)).isoformat()
    await post(client, w, radio, "checkout", membership_id=w.m["holder"], due_on=past,
               happened_at=(NOW - timedelta(days=10)).isoformat())
    ongoing = await add(client, w, name="Loaner")
    await post(client, w, ongoing, "checkout", membership_id=w.m["other"], ongoing=True,
               review_on=(TODAY - timedelta(days=1)).isoformat())

    def kinds(body):
        return [(i["kind"], i.get("item_id"), i.get("count")) for i in body["items"] if "equipment" in i["kind"]]

    holder = (await client.get(f"/api/teams/{w.T}/attention", headers=headers(w.u["holder"]))).json()
    assert ("own_equipment_overdue", radio["id"], None) in kinds(holder)
    assert not any(k[0] == "equipment_overdue" for k in kinds(holder))
    staff = (await client.get(f"/api/teams/{w.T}/attention", headers=headers(w.u["equip"]))).json()
    assert ("equipment_overdue", None, 2) in kinds(staff)
    roster = (await client.get(f"/api/teams/{w.T}/attention", headers=headers(w.u["roster"]))).json()
    assert kinds(roster) == []
    # The list filter: staff see both, the holder their own.
    staff_list = (await client.get(f"/api/teams/{w.T}/assets?overdue=true", headers=headers(w.u["equip"]))).json()
    assert sorted(i["name"] for i in staff_list["items"]) == ["Loaner", "Radio"]
    mine = (await client.get(f"/api/teams/{w.T}/assets?overdue=true", headers=headers(w.u["holder"]))).json()
    assert [i["name"] for i in mine["items"]] == ["Radio"]
    held = (await client.get(f"/api/teams/{w.T}/assets?held_by_me=true", headers=headers(w.u["other"]))).json()
    assert [i["name"] for i in held["items"]] == ["Loaner"]
    # Custody unchanged.
    db.expire_all()
    assert (await db.get(TeamAsset, radio["id"])).held_by_membership_id == w.m["holder"]


async def test_former_member_with_items_creates_a_recovery_row(client, db):
    w = await build(db)
    kit, _ = await go_kit(client, w)
    await post(client, w, kit, "checkout", membership_id=w.m["holder"])
    membership = await db.get(TeamMembership, w.m["holder"])
    membership.stage, membership.historical_disposition, membership.historical_on = "historical", "silent_key", TODAY
    await db.commit()
    staff = (await client.get(f"/api/teams/{w.T}/attention", headers=headers(w.u["admin"]))).json()["items"]
    recover = [i for i in staff if i["kind"] == "equipment_to_recover"]
    # The kit counts once; its contents go with it.
    assert recover and recover[0]["count"] == 1
    # The former member is told nothing and still holds it on the record.
    former = await client.get(f"/api/teams/{w.T}/attention", headers=headers(w.u["holder"]))
    assert former.status_code != 200 or not [i for i in former.json()["items"] if "equipment" in i["kind"]]
    db.expire_all()
    assert (await db.get(TeamAsset, kit["id"])).held_by_membership_id == w.m["holder"]
    # Returned: the row clears.
    r = await post(client, w, kit, "return", to={"kind": "location", "place": "EMA office"})
    assert r.status_code == 201, r.text
    staff = (await client.get(f"/api/teams/{w.T}/attention", headers=headers(w.u["admin"]))).json()["items"]
    assert not [i for i in staff if i["kind"] == "equipment_to_recover"]
    await consistent(db)


async def test_holder_problem_note_is_theirs_alone(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    await post(client, w, radio, "checkout", membership_id=w.m["holder"])
    key = rid()
    r = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/problem", headers=headers(w.u["holder"]),
                          json={"request_id": key, "note": "Antenna loose"})
    assert r.status_code == 201, r.text
    again = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/problem", headers=headers(w.u["holder"]),
                              json={"request_id": key, "note": "Antenna loose"})
    assert again.status_code == 200 and again.json()["event"]["id"] == r.json()["event"]["id"]
    mine = (await client.get(f"/api/teams/{w.T}/assets/{radio['id']}/custody", headers=headers(w.u["holder"]))).json()
    assert mine["own_rows_only"] is True
    assert [(e["kind"], e["note"]) for e in mine["events"]] == [("problem", "Antenna loose"), ("checkout", None)]
    # A problem note moves nothing: the current assignment is still the checkout.
    assert (await get(client, w, radio))["assignment"]["kind"] == "member"
    await consistent(db)


async def test_custody_notes_and_places_are_encrypted_at_rest(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    await post(client, w, radio, "checkout", membership_id=w.m["holder"], note=SECRET_NOTE)
    await post(client, w, radio, "return", to={"kind": "location", "place": "12 Example Lane"}, note=SECRET_NOTE)
    raw = (await db.execute(text("SELECT note, from_place, to_place FROM team_asset_custody_events "
                                 "WHERE asset_id = :id AND kind = 'return'"), {"id": radio["id"]})).one()
    note, from_place, to_place = raw
    assert note.startswith("enc1:") and SECRET_NOTE not in note
    assert to_place.startswith("enc1:") and "Example Lane" not in to_place
    assert from_place is None  # it was with a member, not at a place
    # The next move's from side is the place, encrypted too.
    await post(client, w, radio, "transfer", to={"kind": "location", "place": "Trailer storage"})
    stored = await db.scalar(text("SELECT from_place FROM team_asset_custody_events WHERE asset_id = :id "
                                  "AND kind = 'transfer'"), {"id": radio["id"]})
    assert stored.startswith("enc1:") and "Example" not in stored
    # The app reads them back as written.
    timeline = (await client.get(f"/api/teams/{w.T}/assets/{radio['id']}/custody", headers=headers(w.u["admin"]))).json()
    newest = timeline["events"][0]
    assert newest["from_assignment"]["place"] == "12 Example Lane"
    assert timeline["events"][1]["note"] == SECRET_NOTE


async def test_a_typed_place_is_hidden_from_teammates_but_marked_recorded(client, db):
    """A teammate does not read the typed place; the screen says it is recorded, not "Place not recorded"."""
    w = await build(db)
    radio = await add(client, w, name="Radio", usual_location="EMA office")
    staff = (await client.get(f"/api/teams/{w.T}/assets/{radio['id']}", headers=headers(w.u["equip"]))).json()
    assert staff["assignment"]["place"] == "EMA office" and staff["assignment"]["place_hidden"] is False
    mate = (await client.get(f"/api/teams/{w.T}/assets/{radio['id']}", headers=headers(w.u["other"]))).json()
    assert mate["assignment"]["place"] is None and mate["assignment"]["place_hidden"] is True
    bare = await add(client, w, name="Bare")
    mate = (await client.get(f"/api/teams/{w.T}/assets/{bare['id']}", headers=headers(w.u["other"]))).json()
    assert mate["assignment"]["place_hidden"] is False


async def test_no_handoff_writes_the_plain_held_note(client, db):
    """The note goes on the event (encrypted), never into team_assets.held_note."""
    w = await build(db)
    radio = await add(client, w, name="Radio", held_by_membership_id=w.m["holder"], held_note=SECRET_NOTE)
    kit = await add(client, w, name="Kit", category="kit", usual_location="EMA office")
    r = await post(client, w, kit, "checkout", membership_id=w.m["holder"], note=SECRET_NOTE)
    assert r.status_code == 201, r.text
    r = await post(client, w, radio, "transfer", to={"kind": "member", "membership_id": w.m["other"]}, note=SECRET_NOTE)
    assert r.status_code == 201, r.text
    r = await post(client, w, kit, "transfer", to={"kind": "member", "membership_id": w.m["other"]}, note=SECRET_NOTE)
    assert r.status_code == 201, r.text
    stored = (await db.execute(text("SELECT held_note FROM team_assets"))).scalars().all()
    assert stored and all(value is None for value in stored)
    # Staff still read the newest handoff's note, from the event.
    assert (await get(client, w, radio))["held_note"] == SECRET_NOTE
    assert (await get(client, w, radio, who="other"))["held_note"] is None
    await consistent(db)
