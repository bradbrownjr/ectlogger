"""Teams equipment register (TEAM-ASSETS-CUSTODY.md 5.13, M3A-2).

Invariants under test: strangers see nothing and teammates never see a serial
number or notes; an item is inside at most one kit of its own team with no
cycle; condition starts unknown; a stale version is refused; retiring hides;
and the equipment manager grant gives no roster access. Synthetic data only.
"""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.auth import create_access_token
from app.models import TeamAsset, TeamGrant, TeamHistory, TeamMemberProfile, TeamMembership, User, UserRole
from app.teams import access as A
from app.teams.service import create_team

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
SECRET_SERIAL = "SN-synthetic-0001"
SECRET_NOTE = "synthetic-note-kept-at-a-home"


def headers(user):
    if user is None:
        return {}
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(user.id)})}"}


async def _user(db, key, role=UserRole.USER):
    user = User(email=f"{key}@example.com", callsign=f"N1{key[:4].upper()}", name=key.title(), role=role,
                is_active=True, mfa_enabled=role == UserRole.ADMIN)
    db.add(user)
    await db.flush()
    return user


async def _member(db, team, user, stage="active", grant=None, unit=None):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, stage_changed_at=NOW,
                            created_at=NOW)
    if stage == "historical":
        member.historical_disposition, member.historical_on = "left", NOW.date()
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, email_mode="account" if user else "own"))
    if grant:
        db.add(TeamGrant(membership_id=member.id, kind=grant, unit_id=unit, granted_at=NOW))
    await db.flush()
    return member


class World:
    pass


async def build(db):
    w = World()
    w.u = {}
    for key in ("admin", "other_admin", "teammate", "roster", "equip", "interested", "historical", "stranger"):
        w.u[key] = await _user(db, key)
    w.u["site_admin"] = await _user(db, "site_admin", UserRole.ADMIN)
    w.team = await create_team(db, w.u["admin"], name="County Team")
    w.other = await create_team(db, w.u["other_admin"], name="Other Team")
    w.team.discoverable = True
    await db.flush()
    w.m = {}
    w.m["teammate"] = await _member(db, w.team, w.u["teammate"])
    w.m["roster"] = await _member(db, w.team, w.u["roster"], grant="roster_manager")
    w.m["equip"] = await _member(db, w.team, w.u["equip"], grant="equipment_manager")
    w.m["interested"] = await _member(db, w.team, w.u["interested"], stage="interested")
    w.m["historical"] = await _member(db, w.team, w.u["historical"], stage="historical", grant="equipment_manager")
    await db.commit()
    w.T, w.O = w.team.id, w.other.id
    return w


async def add(client, w, as_user="admin", team=None, expect=201, **fields):
    body = {"name": "Item", "category": "radio", **fields}
    r = await client.post(f"/api/teams/{team or w.T}/assets", json=body, headers=headers(w.u[as_user]))
    assert r.status_code == expect, r.text
    return r.json()


async def patch(client, w, item, as_user="admin", **fields):
    return await client.patch(f"/api/teams/{w.T}/assets/{item['id']}", json={"version": item["version"], **fields},
                              headers=headers(w.u[as_user]))


def viewer(w, key):
    return None if key == "signed_out" else w.u[key]


# ========== WHO READS WHAT ==========

# None: refused. "register": the list without serial numbers or notes. "full": everything.
MATRIX = {
    "signed_out": None,
    "stranger": None,
    "interested": None,
    "historical": None,
    "other_admin": None,
    "teammate": "register",
    "site_admin": "register",   # support access reads like a teammate, and is logged
    "roster": "full",
    "equip": "full",
    "admin": "full",
}


@pytest.mark.parametrize("who", sorted(MATRIX))
async def test_access_matrix(client, db, who):
    w = await build(db)
    item = await add(client, w, serial_number=SECRET_SERIAL, notes=SECRET_NOTE, held_note=SECRET_NOTE,
                     held_by_membership_id=w.m["teammate"].id)
    for url in (f"/api/teams/{w.T}/assets", f"/api/teams/{w.T}/assets/{item['id']}"):
        r = await client.get(url, headers=headers(viewer(w, who)))
        expected = MATRIX[who]
        if expected is None:
            assert r.status_code in (403, 404), r.text
            assert SECRET_SERIAL not in r.text
            continue
        assert r.status_code == 200, r.text
        assert "Item" in r.text
        if expected == "register":
            assert SECRET_SERIAL not in r.text and SECRET_NOTE not in r.text
        else:
            assert SECRET_SERIAL in r.text and SECRET_NOTE in r.text


@pytest.mark.parametrize("who,allowed", [
    ("admin", True), ("equip", True), ("roster", False), ("teammate", False), ("historical", False),
    ("site_admin", False), ("other_admin", False), ("stranger", False),
])
async def test_who_may_add(client, db, who, allowed):
    w = await build(db)
    r = await client.post(f"/api/teams/{w.T}/assets", json={"name": "Radio", "category": "radio"},
                          headers=headers(w.u[who]))
    assert (r.status_code == 201) == allowed, r.text
    count = len((await db.scalars(select(TeamAsset))).all())
    assert count == (1 if allowed else 0)


async def test_list_says_whether_to_offer_add(client, db):
    w = await build(db)
    r = await client.get(f"/api/teams/{w.T}/assets", headers=headers(w.u["teammate"]))
    assert r.json()["may_edit"] is False and r.json()["holder_choices"] is None
    r = await client.get(f"/api/teams/{w.T}/assets", headers=headers(w.u["equip"]))
    body = r.json()
    assert body["may_edit"] is True
    # Teammates only: not the interested or historical records.
    ids = {p["membership_id"] for p in body["holder_choices"]}
    assert w.m["teammate"].id in ids and w.m["interested"].id not in ids and w.m["historical"].id not in ids


# ========== THE GRANT ==========

async def test_equipment_manager_gets_no_roster_access(client, db):
    w = await build(db)
    a = await A.load_team_access(db, w.team, w.u["equip"])
    assert a.is_equipment_manager and not a.is_roster_staff
    assert not A.may_see_full_roster(a) and not A.may_manage_grants(a) and not A.may_edit_library(a)
    r = await client.get(f"/api/teams/{w.T}/grants", headers=headers(w.u["equip"]))
    assert r.status_code == 403
    r = await client.get(f"/api/teams/{w.T}/history", headers=headers(w.u["equip"]))
    assert r.status_code == 403
    # A teammate's roster view, not the full one.
    r = await client.get(f"/api/teams/{w.T}/roster", headers=headers(w.u["equip"]))
    assert r.status_code == 200
    assert not any(m.get("stage") == "interested" for m in r.json()["members"])


async def test_equipment_manager_grant_covers_the_whole_team_only(client, db):
    w = await build(db)
    unit = (await client.post(f"/api/teams/{w.T}/units", json={"name": "North"}, headers=headers(w.u["admin"]))).json()
    r = await client.post(f"/api/teams/{w.T}/grants", headers=headers(w.u["admin"]),
                          json={"membership_id": w.m["teammate"].id, "kind": "equipment_manager", "unit_id": unit["id"]})
    assert r.status_code == 400
    r = await client.post(f"/api/teams/{w.T}/grants", headers=headers(w.u["admin"]),
                          json={"membership_id": w.m["teammate"].id, "kind": "equipment_manager"})
    assert r.status_code == 201, r.text


async def test_grant_at_historical_stage_writes_nothing(client, db):
    w = await build(db)
    a = await A.load_team_access(db, w.team, w.u["historical"])
    assert not a.is_equipment_manager and not A.may_edit_equipment(a)


# ========== CONDITION, VERSION, RETIRE ==========

async def test_condition_is_unknown_unless_recorded(client, db):
    w = await build(db)
    item = await add(client, w)
    assert item["condition"] == "unknown" and item["status"] == "in_service"
    assert item["owner"] is None and "legal_owner" not in item  # not recorded, never inferred


async def test_stale_version_is_refused(client, db):
    w = await build(db)
    item = await add(client, w)
    r = await patch(client, w, item, condition="good")
    assert r.status_code == 200 and r.json()["version"] == item["version"] + 1
    r = await patch(client, w, item, condition="fair")  # the old version
    assert r.status_code == 409


async def test_required_fields_cannot_be_cleared(client, db):
    w = await build(db)
    item = await add(client, w)
    r = await patch(client, w, item, name=None)
    assert r.status_code == 422
    r = await patch(client, w, item, condition=None)
    assert r.status_code == 422


async def test_retire_hides_and_restore_brings_back(client, db):
    w = await build(db)
    item = await add(client, w, name="Old radio")
    r = await client.post(f"/api/teams/{w.T}/assets/{item['id']}/retire", json={"version": item["version"]},
                          headers=headers(w.u["admin"]))
    assert r.status_code == 200 and r.json()["retired"] is True
    listed = (await client.get(f"/api/teams/{w.T}/assets", headers=headers(w.u["admin"]))).json()["items"]
    assert listed == []
    retired = (await client.get(f"/api/teams/{w.T}/assets?status=retired", headers=headers(w.u["admin"]))).json()["items"]
    assert [i["name"] for i in retired] == ["Old radio"]
    # A retired item is restored before it is changed.
    r2 = await patch(client, w, r.json(), name="Renamed")
    assert r2.status_code == 400
    r = await client.post(f"/api/teams/{w.T}/assets/{item['id']}/restore", json={"version": r.json()["version"]},
                          headers=headers(w.u["admin"]))
    assert r.status_code == 200 and r.json()["retired"] is False
    listed = (await client.get(f"/api/teams/{w.T}/assets", headers=headers(w.u["admin"]))).json()["items"]
    assert [i["name"] for i in listed] == ["Old radio"]


# ========== CONTAINMENT ==========

async def test_edit_form_refuses_custody_fields(client, db):
    """Where it is and who has it change only through the custody routes."""
    w = await build(db)
    item = await add(client, w, name="Radio")
    for field, value, word in (("held_by_membership_id", w.m["teammate"].id, "Check out"), ("held_since", "2026-01-02", "Check out"),
                               ("held_note", "x", "Check out"), ("status", "missing", "Mark missing"), ("parent_id", None, "Transfer")):
        r = await patch(client, w, item, **{field: value})
        assert r.status_code == 400 and word in r.json()["detail"], (field, r.text)
    db.expire_all()
    assert (await db.get(TeamAsset, item["id"])).version == item["version"]


async def test_kit_contents_and_count(client, db):
    w = await build(db)
    kit = await add(client, w, name="Go-kit 2", category="kit", held_by_membership_id=w.m["teammate"].id)
    radio = await add(client, w, name="FT-891 #1", parent_id=kit["id"])
    detail = (await client.get(f"/api/teams/{w.T}/assets/{kit['id']}", headers=headers(w.u["teammate"]))).json()
    assert detail["content_count"] == 1
    assert [c["name"] for c in detail["contents"]] == ["FT-891 #1"]
    # The radio is held with the kit.
    one = (await client.get(f"/api/teams/{w.T}/assets/{radio['id']}", headers=headers(w.u["teammate"]))).json()
    assert one["parent"]["id"] == kit["id"]
    assert one["holder"]["membership_id"] == w.m["teammate"].id and one["held_with"]["id"] == kit["id"]


async def test_only_a_kit_holds_items(client, db):
    w = await build(db)
    radio = await add(client, w, name="Radio")
    await add(client, w, name="Cable", parent_id=radio["id"], expect=400)


async def into_kit(client, w, item, kit_id):
    """Moving an item into a kit is a custody transfer (routers/teams_custody.py)."""
    current = (await client.get(f"/api/teams/{w.T}/assets/{item['id']}", headers=headers(w.u["admin"]))).json()
    return await client.post(f"/api/teams/{w.T}/assets/{item['id']}/transfer", headers=headers(w.u["admin"]),
                             json={"version": current["version"], "request_id": f"into-kit-{item['id']}-{kit_id}",
                                   "to": {"kind": "in_kit", "kit_id": kit_id}})


async def test_containment_cycle_is_refused(client, db):
    w = await build(db)
    outer = await add(client, w, name="Trailer", category="kit")
    inner = await add(client, w, name="Backpack", category="kit", parent_id=outer["id"])
    # Nested kits are fine; the outer one inside the inner one is a loop.
    r = await into_kit(client, w, outer, inner["id"])
    assert r.status_code == 400
    r = await into_kit(client, w, outer, outer["id"])
    assert r.status_code == 400
    db.expire_all()
    assert (await db.get(TeamAsset, outer["id"])).parent_id is None


async def test_cross_team_parent_is_refused(client, db):
    w = await build(db)
    theirs = await add(client, w, as_user="other_admin", team=w.O, name="Their kit", category="kit")
    await add(client, w, name="Radio", parent_id=theirs["id"], expect=400)
    # And another team's item is not found through this team's URL.
    r = await client.get(f"/api/teams/{w.T}/assets/{theirs['id']}", headers=headers(w.u["admin"]))
    assert r.status_code == 404


async def test_item_in_a_kit_has_no_holder_of_its_own(client, db):
    w = await build(db)
    kit = await add(client, w, name="Kit", category="kit")
    await add(client, w, name="Radio", parent_id=kit["id"], held_by_membership_id=w.m["teammate"].id, expect=400)
    loose = await add(client, w, name="Radio", held_by_membership_id=w.m["teammate"].id)
    # The edit form no longer moves it; Transfer does, and clears its own holder.
    r = await patch(client, w, loose, parent_id=kit["id"])
    assert r.status_code == 400 and "Transfer" in r.json()["detail"]
    r = await into_kit(client, w, loose, kit["id"])
    assert r.status_code == 201, r.text
    assert r.json()["asset"]["held_since"] is None and r.json()["asset"]["held_by_membership_id"] is None


async def test_holder_must_be_a_teammate_of_this_team(client, db):
    w = await build(db)
    await add(client, w, held_by_membership_id=w.m["interested"].id, expect=400)
    other = await _member(db, w.other, w.u["stranger"])
    await db.commit()
    await add(client, w, held_by_membership_id=other.id, expect=400)


async def test_kit_with_contents_is_not_retired_or_recategorized(client, db):
    w = await build(db)
    kit = await add(client, w, name="Kit", category="kit")
    radio = await add(client, w, name="Radio", parent_id=kit["id"])
    # Registering, retiring or restoring an item inside a kit changes the kit's contents, so its version.
    kit_url = f"/api/teams/{w.T}/assets/{kit['id']}"
    kit = (await client.get(kit_url, headers=headers(w.u["admin"]))).json()
    r = await client.post(f"/api/teams/{w.T}/assets/{kit['id']}/retire", json={"version": kit["version"]},
                          headers=headers(w.u["admin"]))
    assert r.status_code == 400
    r = await patch(client, w, kit, category="radio")
    assert r.status_code == 400
    # Retire the radio, then the kit; the radio can't come back while its kit is retired.
    radio = (await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/retire", json={"version": radio["version"]},
                               headers=headers(w.u["admin"]))).json()
    kit = (await client.get(kit_url, headers=headers(w.u["admin"]))).json()
    r = await client.post(f"/api/teams/{w.T}/assets/{kit['id']}/retire", json={"version": kit["version"]},
                          headers=headers(w.u["admin"]))
    assert r.status_code == 200
    r = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/restore", json={"version": radio["version"]},
                          headers=headers(w.u["admin"]))
    assert r.status_code == 400


# ========== HISTORY AND SEARCH ==========

async def test_history_names_fields_never_values(client, db):
    w = await build(db)
    item = await add(client, w, name="Radio", as_user="equip", held_by_membership_id=w.m["teammate"].id,
                     held_note=SECRET_NOTE)
    r = await patch(client, w, item, as_user="equip", serial_number=SECRET_SERIAL, notes=SECRET_NOTE)
    assert r.status_code == 200
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.team_id == w.T, TeamHistory.action.like("asset.%"))
                             .order_by(TeamHistory.id))).all()
    assert [row.action for row in rows] == ["asset.added", "asset.changed"]
    assert all(SECRET_SERIAL not in (row.details or "") and SECRET_NOTE not in (row.details or "") for row in rows)
    assert '"serial_number"' in rows[1].details and '"notes"' in rows[1].details


async def test_filters_and_search(client, db):
    w = await build(db)
    await add(client, w, name="FT-891 #1", make="Yaesu", condition="needs_repair", serial_number=SECRET_SERIAL)
    await add(client, w, name="Power supply", category="power", status="missing")
    get = lambda q, who="admin": client.get(f"/api/teams/{w.T}/assets{q}", headers=headers(w.u[who]))
    names = lambda r: [i["name"] for i in r.json()["items"]]
    assert names(await get("?category=power")) == ["Power supply"]
    assert names(await get("?status=missing")) == ["Power supply"]
    assert names(await get("?needs_repair=true")) == ["FT-891 #1"]
    assert names(await get("?q=yaesu")) == ["FT-891 #1"]
    # A teammate cannot find an item by a serial number they cannot see.
    assert names(await get(f"?q={SECRET_SERIAL}")) == ["FT-891 #1"]
    assert names(await get(f"?q={SECRET_SERIAL}", "teammate")) == []
