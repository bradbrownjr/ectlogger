"""Teams equipment owners, acquisition and value, ownership events, donations
and disposal (TEAM-ASSETS-CUSTODY.md 5.13, roadmap M3A-6).

Invariants under test: who may read and write each part (the owner's name goes
to everyone who sees the register, everything else to team administrators and
equipment managers only); the cached owner always equals the newest effective
ownership row; a transfer chain and a correction in the middle of it; a
disposal retires the item under the existing containment rules and changes no
custody; the acknowledgment letter never carries a value; the Form 8282 and
grant-inventory reminders; "Give to the team" in one transaction; the history
never holds money, an EIN, an address, a donor or a note; documents are
private; and migration 0024 turns each legal_owner text into an owner.

Runs on the in-memory database of conftest.py. Synthetic data only: example.com
addresses, invented callsigns, EIN 00-0000000.
"""
import csv
import io
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from alembic import command
from sqlalchemy import create_engine, select, text

from app.database import BASELINE_REVISION, alembic_config
from app.models import (
    AuditEvent, TeamAsset, TeamAssetDonation, TeamAssetOwner, TeamAssetOwnershipEvent, TeamHistory, TeamMemberEquipment,
    TeamSectionLink, TeamStationConfig, TeamStationEquipment, TeamAssetCustodyEvent, User, UserRole,
)
from app.teams import access as A
from app.teams import custody as C
from app.teams import library as L
from app.teams import ownership as O
from app.teams.service import create_team
from tests.test_teams_custody import BASELINE, NOW, TODAY, _insert, _user, add, build, get, headers

pytestmark = pytest.mark.asyncio

PDF = b"%PDF-1.4\n% synthetic transfer memo\n%%EOF\n"
OWNER_NOTE = "owner-note-synthetic-secret"
INSURED_NOTE = "policy-note-synthetic-secret"
DONOR_ADDRESS = "9 Synthetic Lane, Example Town, ME 00000"
SALE_NOTE = "sale-note-synthetic-secret"
EIN = "00-0000000"
CLUB = dict(name="Example Radio Club", kind="organization", is_nonprofit=True, exempt_501c3="yes", ein=EIN,
            address="1 Example Road, Example Town, ME 00000", exempt_effective_on="2020-01-01", notes=OWNER_NOTE)


def day(n: int) -> str:
    """The date n days ago, as the API takes it."""
    return (TODAY - timedelta(days=n)).isoformat()


async def world(db):
    """The custody tests' team plus a section leader and a second team's records."""
    w = await build(db)
    leader = await _user(db, "leader")
    section = await create_team(db, leader, name="Example Section", kind="section")
    db.add(TeamSectionLink(team_id=w.T, section_team_id=section.id, status="active", requested_at=NOW))
    await db.commit()
    w.u["leader"] = SimpleNamespace(id=leader.id)
    return w


async def owner(client, w, who="admin", expect=201, **fields):
    body = {"name": "Example County EMA", "kind": "agency", **fields}
    r = await client.post(f"/api/teams/{w.T}/asset-owners", json=body, headers=headers(w.u[who]))
    assert r.status_code == expect, r.text
    return r.json()


async def own(client, w, asset, kind, who="admin", expect=201, **body):
    version = body.pop("version", None) or (await get(client, w, asset))["version"]
    r = await client.post(f"/api/teams/{w.T}/assets/{asset['id']}/ownership",
                          json={"version": version, "kind": kind, **body}, headers=headers(w.u[who]))
    assert r.status_code == expect, r.text
    return r.json()


async def history(client, w, asset, who="admin", expect=200):
    r = await client.get(f"/api/teams/{w.T}/assets/{asset['id']}/ownership", headers=headers(w.u[who]))
    assert r.status_code == expect, r.text
    return r.json()


async def first_row(client, w, asset):
    """The oldest ownership row's id."""
    return (await history(client, w, asset))["events"][-1]["id"]


def base(w, asset, event_id):
    return f"/api/teams/{w.T}/assets/{asset['id']}/ownership/{event_id}"


async def donate(client, w, asset, who="admin", expect=201, **fields):
    body = {"donor_name": "Dora Donor", "received_on": day(30), "description": "Example handheld radio", **fields}
    r = await client.post(base(w, asset, await first_row(client, w, asset)) + "/donation", json=body,
                          headers=headers(w.u[who]))
    assert r.status_code == expect, r.text
    return r.json()


async def donated_item(client, w, owner_id, received=400, **fields):
    """An item registered with an owner, the day it was received, and a Section B donation record."""
    asset = await add(client, w, name="Donated radio", owner_id=owner_id, acquired_on=day(received),
                      acquired_how="donated")
    donation = await donate(client, w, asset, received_on=day(received), section_b_signed=True, **fields)
    return asset, donation


async def attention(client, w, who="admin"):
    r = await client.get(f"/api/teams/{w.T}/attention", headers=headers(w.u[who]))
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def consistent(db):
    db.expire_all()
    assert await O.cache_problems(db) == []
    assert await C.cache_problems(db) == []


# ========== OWNERS ==========

async def test_owner_names_are_unique_and_links_are_checked(client, db):
    w = await world(db)
    await owner(client, w)
    # Case folded, and an archived owner still holds its name.
    await owner(client, w, name="  example COUNTY ema ", expect=409)
    # Nonprofit details go with an organization only.
    await owner(client, w, name="Example Person", kind="member", is_nonprofit=True, expect=400)
    await owner(client, w, name="Example Person", kind="member", ein=EIN, expect=400)
    # An agency link names one of this team's agencies, a roster link one of its records.
    await owner(client, w, name="Other agency", agency_id=999, expect=400)
    await owner(client, w, name="Wrong kind", kind="other", membership_id=w.m["holder"], expect=400)
    await owner(client, w, name="Foreign member", kind="member", membership_id=w.m["foreign"], expect=400)
    # A bad EIN is refused by shape.
    await owner(client, w, name="Bad EIN", kind="organization", ein="123456789", expect=422)
    member = await owner(client, w, name="Example Member", kind="member", membership_id=w.m["holder"])
    assert member["membership_id"] == w.m["holder"]


async def test_owner_changes_archive_and_restore(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    r = await client.patch(f"/api/teams/{w.T}/asset-owners/{club['id']}", headers=headers(w.u["equip"]),
                           json={"version": 1, "exempt_501c3": "pending", "ein": None})
    assert r.status_code == 200, r.text
    assert r.json()["ein"] is None and r.json()["exempt_501c3"] == "pending" and r.json()["version"] == 2
    stale = await client.patch(f"/api/teams/{w.T}/asset-owners/{club['id']}", headers=headers(w.u["admin"]),
                               json={"version": 1, "name": "Changed"})
    assert stale.status_code == 409
    # Moving off organization while nonprofit details remain is refused, not silently cleared.
    r = await client.patch(f"/api/teams/{w.T}/asset-owners/{club['id']}", headers=headers(w.u["admin"]),
                           json={"version": 2, "kind": "other"})
    assert r.status_code == 400
    r = await client.post(f"/api/teams/{w.T}/asset-owners/{club['id']}/archive", json={"version": 2},
                          headers=headers(w.u["admin"]))
    assert r.status_code == 200 and r.json()["archived"]
    # An archived owner cannot be changed or chosen until restored.
    r = await client.patch(f"/api/teams/{w.T}/asset-owners/{club['id']}", headers=headers(w.u["admin"]),
                           json={"version": 3, "name": "Nope"})
    assert r.status_code == 400
    await add(client, w, name="Radio", owner_id=club["id"], expect=400)
    listed = (await client.get(f"/api/teams/{w.T}/asset-owners", headers=headers(w.u["admin"]))).json()
    assert [o["name"] for o in listed["owners"]] == []
    listed = (await client.get(f"/api/teams/{w.T}/asset-owners?include_archived=true",
                               headers=headers(w.u["admin"]))).json()
    assert [o["name"] for o in listed["owners"]] == ["Example Radio Club"] and listed["archived_count"] == 1
    r = await client.post(f"/api/teams/{w.T}/asset-owners/{club['id']}/restore", json={"version": 3},
                          headers=headers(w.u["admin"]))
    assert r.status_code == 200 and not r.json()["archived"]
    await add(client, w, name="Radio", owner_id=club["id"])
    # Another team's administrator reaches nothing here.
    r = await client.patch(f"/api/teams/{w.T}/asset-owners/{club['id']}", headers=headers(w.u["foreign_admin"]),
                           json={"version": 4, "name": "Hijack"})
    assert r.status_code in (403, 404)


# ========== WHO MAY READ AND WRITE ==========

# (sees the owner's nonprofit details and the owners page, reads an item's acquisition fields,
#  reads the ownership history, records an ownership row, adds an owner, downloads the reports)
MATRIX = {
    "admin": (True, True, True, True, True, True),
    "equip": (True, True, True, True, True, True),
    "roster": (False, False, False, False, False, False),
    "holder": (False, False, False, False, False, False),
    "other": (False, False, False, False, False, False),
    "site_admin": (False, False, False, False, False, False),
}


@pytest.mark.parametrize("who", sorted(MATRIX))
async def test_ownership_access_matrix(client, db, who):
    details, acquisition, read, record, add_owner, reports = MATRIX[who]
    w = await world(db)
    club = await owner(client, w, **CLUB)
    radio = await add(client, w, name="Radio", owner_id=club["id"], cost_cents=123456, acquired_how="purchased",
                      acquired_on=day(100), insured="yes", insured_note=INSURED_NOTE, serial_number="SN-SYNTH-1")
    user = w.u[who]
    t = w.T
    # Everyone on the team reads the owner's name and type with the register.
    r = await client.get(f"/api/teams/{t}/asset-owners", headers=headers(user))
    assert r.status_code == 200, r.text
    row = r.json()["owners"][0]
    assert (row["name"], row["kind"]) == ("Example Radio Club", "organization")
    assert ("ein" in row) == details and (EIN in r.text) == details and (OWNER_NOTE in r.text) == details
    assert r.json()["may_see_details"] == details and r.json()["may_manage"] == add_owner
    # The item: owner name for all, the acquisition fields and their text for staff only.
    r = await client.get(f"/api/teams/{t}/assets/{radio['id']}", headers=headers(user))
    assert r.status_code == 200, r.text
    asset = r.json()
    assert asset["owner"]["name"] == "Example Radio Club" and "legal_owner" not in asset
    assert (asset["acquisition"] is not None) == acquisition
    assert (INSURED_NOTE in r.text) == acquisition and ("123456" in r.text) == acquisition
    assert asset["actions"]["see_ownership"] == read and asset["actions"]["manage_ownership"] == record
    listed = (await client.get(f"/api/teams/{t}/assets", headers=headers(user))).json()["items"][0]
    assert (listed["acquisition"] is not None) == acquisition and listed["owner"]["name"] == "Example Radio Club"
    # The ownership history and its writes.
    r = await client.get(f"/api/teams/{t}/assets/{radio['id']}/ownership", headers=headers(user))
    assert (r.status_code == 200) == read, r.text
    other = await owner(client, w, name="Example County EMA")
    version = asset["version"]
    r = await client.post(f"/api/teams/{t}/assets/{radio['id']}/ownership", headers=headers(user),
                          json={"version": version, "kind": "transferred", "to_owner_id": other["id"],
                                "happened_on": day(1)})
    assert (r.status_code == 201) == record, r.text
    r = await client.post(f"/api/teams/{t}/asset-owners", headers=headers(user), json={"name": f"New by {who}", "kind": "other"})
    assert (r.status_code == 201) == add_owner, r.text
    for report in ("by-owner", "donations"):
        r = await client.get(f"/api/teams/{t}/asset-reports/{report}", headers=headers(user))
        assert (r.status_code == 200) == reports, (report, r.status_code)
    await consistent(db)


async def test_section_leader_and_stranger_read_none_of_it(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    radio = await add(client, w, name="Radio", owner_id=club["id"], cost_cents=123456)
    for who in ("leader", "stranger", "foreign_admin"):
        for path in ("asset-owners", f"assets/{radio['id']}", f"assets/{radio['id']}/ownership",
                     "asset-reports/by-owner", "asset-reports/donations"):
            r = await client.get(f"/api/teams/{w.T}/{path}", headers=headers(w.u[who]))
            assert r.status_code in (403, 404), (who, path, r.status_code)
            assert EIN not in r.text and "123456" not in r.text
    r = await client.get(f"/api/teams/{w.T}/asset-owners")
    assert r.status_code in (403, 404)


async def test_support_admin_reads_the_owner_names_logged_and_nothing_more(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    r = await client.get(f"/api/teams/{w.T}/asset-owners", headers=headers(w.u["site_admin"]))
    assert r.status_code == 200 and EIN not in r.text and OWNER_NOTE not in r.text
    db.expire_all()
    reads = (await db.scalars(select(AuditEvent).where(AuditEvent.action == "team.support_read"))).all()
    assert any("equipment owners" in (e.details or "") for e in reads)
    r = await client.post(f"/api/teams/{w.T}/asset-owners", headers=headers(w.u["site_admin"]),
                          json={"name": "Support write", "kind": "other"})
    assert r.status_code == 403


def test_access_rules_in_isolation():
    def access(**kw):
        return A.TeamAccess(team_id=1, discoverable=True, archived=kw.pop("archived", False), is_section_team=False,
                            signed_in=True, user_id=9, membership_id=5, stage="active", **kw)
    assert A.may_see_ownership_records(access(is_team_admin=True))
    assert A.may_see_ownership_records(access(is_equipment_manager=True))
    assert not A.may_see_ownership_records(access(roster_whole_team=True))
    assert not A.may_see_ownership_records(access(is_support_admin=True))
    # Archived teams read but do not write.
    assert A.may_see_ownership_records(access(is_team_admin=True, archived=True))
    assert not A.may_manage_ownership(access(is_team_admin=True, archived=True))
    assert not A.attention_ownership(access(is_team_admin=True, archived=True))


# ========== ACQUISITION AND VALUE ==========

async def test_acquisition_fields_round_trip_and_rules(client, db):
    w = await world(db)
    radio = await add(client, w, name="Radio")
    r = await client.patch(f"/api/teams/{w.T}/assets/{radio['id']}", headers=headers(w.u["equip"]), json={
        "version": radio["version"], "acquired_how": "grant_funded", "funding_source": "Example Preparedness Grant",
        "award_number": "EX-0000-00", "federal_share_percent": 62.5, "cost_cents": 150000,
        "replacement_value_cents": 180000, "insured": "unknown", "last_inventory_on": day(10)})
    assert r.status_code == 200, r.text
    acquisition = r.json()["acquisition"]
    assert acquisition["federal_share_percent"] == 62.5 and acquisition["cost_cents"] == 150000
    assert acquisition["funding_source"] == "Example Preparedness Grant" and not acquisition["inventory_overdue"]
    version = r.json()["version"]
    # Grant fields go with grant-funded items.
    bad = await client.patch(f"/api/teams/{w.T}/assets/{radio['id']}", headers=headers(w.u["admin"]),
                             json={"version": version, "acquired_how": "purchased"})
    assert bad.status_code == 400
    ok = await client.patch(f"/api/teams/{w.T}/assets/{radio['id']}", headers=headers(w.u["admin"]),
                            json={"version": version, "acquired_how": "purchased", "funding_source": None,
                                  "award_number": None, "federal_share_percent": None})
    assert ok.status_code == 200, ok.text
    version = ok.json()["version"]
    # Money is whole cents; a percentage is 0 to 100; dates are not in the future.
    for body in ({"cost_cents": 12.5}, {"cost_cents": -1}, {"federal_share_percent": 101}, {"insured": "maybe"},
                 {"acquired_on": (TODAY + timedelta(days=30)).isoformat()}):
        r = await client.patch(f"/api/teams/{w.T}/assets/{radio['id']}", headers=headers(w.u["admin"]),
                               json={"version": version, **body})
        assert r.status_code in (400, 422), (body, r.text)
    # The owner changes only through an ownership row.
    r = await client.patch(f"/api/teams/{w.T}/assets/{radio['id']}", headers=headers(w.u["admin"]),
                           json={"version": version, "owner_id": 1})
    assert r.status_code == 400 and "Transfer ownership" in r.text
    # The history names the fields, never a value.
    db.expire_all()
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "asset.changed"))).all()
    assert "cost_cents" in " ".join(r.details for r in rows) and "150000" not in " ".join(r.details for r in rows)


async def test_a_new_item_has_no_owner_and_starts_at_version_one(client, db):
    w = await world(db)
    plain = await add(client, w, name="Plain")
    assert plain["owner"] is None and "legal_owner" not in plain and plain["version"] == 1
    assert plain["acquisition"]["cost_cents"] is None
    club = await owner(client, w, **CLUB)
    owned = await add(client, w, name="Owned", owner_id=club["id"], acquired_on=day(5))
    assert owned["version"] == 1 and owned["owner"]["id"] == club["id"]
    ledger = await history(client, w, owned)
    assert [(e["kind"], e["happened_on"], e["from_register"]) for e in ledger["events"]] == [("acquired", day(5), False)]
    await consistent(db)


# ========== OWNERSHIP EVENTS ==========

async def test_transfer_chain_and_current_owner(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    ema = await owner(client, w)
    radio = await add(client, w, name="Radio")
    assert (await history(client, w, radio))["events"] == []
    # A transfer needs an owner first; an acquisition needs none yet.
    await own(client, w, radio, "transferred", to_owner_id=ema["id"], happened_on=day(5), expect=400)
    await own(client, w, radio, "acquired", to_owner_id=club["id"], happened_on=day(50))
    await own(client, w, radio, "acquired", to_owner_id=ema["id"], expect=400)
    # Transfers are dated, to another owner, and not backwards in time.
    await own(client, w, radio, "transferred", to_owner_id=ema["id"], expect=400)
    await own(client, w, radio, "transferred", to_owner_id=club["id"], happened_on=day(5), expect=400)
    await own(client, w, radio, "transferred", to_owner_id=ema["id"], happened_on=day(60), expect=400)
    result = await own(client, w, radio, "transferred", to_owner_id=ema["id"], happened_on=day(20), note="Memo signed")
    assert result["asset"]["owner"]["id"] == ema["id"]
    rows = result["ownership"]["events"]
    assert [e["kind"] for e in rows] == ["transferred", "acquired"]
    assert rows[0]["from_owner"]["id"] == club["id"] and rows[0]["to_owner"]["id"] == ema["id"]
    await own(client, w, radio, "transferred", to_owner_id=club["id"], happened_on=day(2))
    assert (await get(client, w, radio))["owner"]["id"] == club["id"]
    await consistent(db)
    # A stale item version is refused.
    await own(client, w, radio, "transferred", to_owner_id=ema["id"], happened_on=day(1), version=1, expect=409)
    # Ownership never moved custody.
    assert [e.kind for e in (await db.scalars(select(TeamAssetCustodyEvent).where(
        TeamAssetCustodyEvent.asset_id == radio["id"]))).all()] == ["initial"]


async def test_a_correction_in_the_middle_changes_later_from_owners_not_the_current_one(client, db):
    w = await world(db)
    a, b, c, d = [await owner(client, w, name=f"Example Owner {n}", kind="other") for n in "ABCD"]
    radio = await add(client, w, name="Radio")
    await own(client, w, radio, "acquired", to_owner_id=a["id"], happened_on=day(90))
    await own(client, w, radio, "transferred", to_owner_id=b["id"], happened_on=day(60))
    await own(client, w, radio, "transferred", to_owner_id=c["id"], happened_on=day(30))
    middle = (await history(client, w, radio))["events"][1]["id"]
    r = await client.post(base(w, radio, middle) + "/correction", headers=headers(w.u["equip"]), json={
        "version": (await get(client, w, radio))["version"], "kind": "transferred", "to_owner_id": d["id"],
        "happened_on": day(60), "note": "It went to D, not B"})
    assert r.status_code == 201, r.text
    ledger = r.json()["ownership"]
    assert r.json()["asset"]["owner"]["id"] == c["id"]  # still the newest row's owner
    by_id = {e["id"]: e for e in ledger["events"]}
    newest = ledger["events"][0]
    # The correction names the original; the original says it was corrected; the last row's "from" is now D.
    assert newest["corrects_event_id"] == middle and by_id[middle]["corrected_by_event_id"] == newest["id"]
    last_original = max(e["id"] for e in ledger["events"] if e["corrects_event_id"] is None)
    assert by_id[last_original]["from_owner"]["id"] == d["id"]
    # Nothing was edited: the original still says B.
    assert by_id[middle]["to_owner"]["id"] == b["id"]
    # A correction needs a note, and cannot make a chain that is impossible.
    base_body = {"version": (await get(client, w, radio))["version"], "kind": "transferred", "to_owner_id": d["id"],
                 "happened_on": day(60)}
    assert (await client.post(base(w, radio, middle) + "/correction", headers=headers(w.u["admin"]),
                              json={**base_body, "note": "  "})).status_code == 422
    r = await client.post(base(w, radio, middle) + "/correction", headers=headers(w.u["admin"]),
                          json={**base_body, "kind": "disposed", "to_owner_id": None, "disposal_reason": "scrapped",
                                "note": "wrong"})
    assert r.status_code == 400  # a disposal is the last row
    r = await client.post(base(w, radio, middle) + "/correction", headers=headers(w.u["admin"]),
                          json={**base_body, "to_owner_id": c["id"], "note": "same as next"})
    assert r.status_code == 400  # the next row would then be a transfer from C to C
    await consistent(db)


async def test_correcting_the_newest_row_changes_the_current_owner(client, db):
    w = await world(db)
    a, b = [await owner(client, w, name=f"Example Owner {n}", kind="other") for n in "AB"]
    radio = await add(client, w, name="Radio")
    await own(client, w, radio, "acquired", to_owner_id=a["id"], happened_on=day(40))
    row = (await history(client, w, radio))["events"][0]["id"]
    r = await client.post(base(w, radio, row) + "/correction", headers=headers(w.u["admin"]), json={
        "version": (await get(client, w, radio))["version"], "kind": "acquired", "to_owner_id": b["id"],
        "happened_on": day(41), "note": "Wrong owner"})
    assert r.status_code == 201, r.text
    assert (await get(client, w, radio))["owner"]["id"] == b["id"]
    # A correction's id names its original.
    fix = r.json()["ownership"]["events"][0]["id"]
    again = await client.post(base(w, radio, fix) + "/correction", headers=headers(w.u["admin"]), json={
        "version": (await get(client, w, radio))["version"], "kind": "acquired", "to_owner_id": a["id"],
        "happened_on": day(41), "note": "Back"})
    assert again.status_code == 201 and again.json()["asset"]["owner"]["id"] == a["id"]
    assert again.json()["ownership"]["events"][0]["corrects_event_id"] == row
    await consistent(db)


async def test_an_owner_archived_after_a_row_may_stay_on_a_correction_but_not_be_chosen_new(client, db):
    w = await world(db)
    a, b = [await owner(client, w, name=f"Example Owner {n}", kind="other") for n in "AB"]
    radio = await add(client, w, name="Radio")
    await own(client, w, radio, "acquired", to_owner_id=a["id"], happened_on=day(40))
    await client.post(f"/api/teams/{w.T}/asset-owners/{a['id']}/archive", json={"version": 1}, headers=headers(w.u["admin"]))
    row = (await history(client, w, radio))["events"][0]["id"]
    body = {"version": (await get(client, w, radio))["version"], "kind": "acquired", "to_owner_id": a["id"],
            "happened_on": day(39), "note": "Date was a day later"}
    assert (await client.post(base(w, radio, row) + "/correction", json=body, headers=headers(w.u["admin"]))).status_code == 201
    await own(client, w, radio, "transferred", to_owner_id=b["id"], happened_on=day(5))
    await own(client, w, radio, "transferred", to_owner_id=a["id"], happened_on=day(2), expect=400)


# ========== DISPOSAL ==========

async def test_disposal_retires_the_item_and_changes_no_custody(client, db):
    w = await world(db)
    ema = await owner(client, w)
    radio = await add(client, w, name="Radio", owner_id=ema["id"], acquired_on=day(300))
    # Custody: out with a member.
    r = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/checkout", headers=headers(w.u["admin"]), json={
        "version": radio["version"], "request_id": "synthetic-req-1", "membership_id": w.m["holder"]})
    assert r.status_code == 201, r.text
    before = (await get(client, w, radio))
    # Reason and price rules.
    await own(client, w, radio, "disposed", happened_on=day(1), expect=400)
    await own(client, w, radio, "disposed", happened_on=day(1), disposal_reason="scrapped", sale_price_cents=100, expect=400)
    await own(client, w, radio, "disposed", disposal_reason="sold", expect=400)
    result = await own(client, w, radio, "disposed", happened_on=day(1), disposal_reason="sold", sale_price_cents=12500,
                       note=SALE_NOTE)
    asset = result["asset"]
    assert asset["retired"] and asset["owner"] is None and result["ownership"]["disposed"]
    assert asset["acquisition"]["disposed_on"] == day(1) and asset["acquisition"]["disposal_reason"] == "sold"
    # Custody did not change: the same holder, status and assignment.
    assert asset["held_by_membership_id"] == before["held_by_membership_id"] == w.m["holder"]
    assert asset["status"] == before["status"] and asset["assignment"]["kind"] == "member"
    # Nothing is recorded after it, and it is not simply restored.
    await own(client, w, radio, "transferred", to_owner_id=ema["id"], happened_on=day(0), expect=400)
    r = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/restore", headers=headers(w.u["admin"]),
                          json={"version": asset["version"]})
    assert r.status_code == 400 and "disposed of" in r.json()["detail"]
    assert result["ownership"]["restore_blocked"]
    await consistent(db)


async def test_disposing_a_kit_with_contents_is_refused_until_they_are_moved(client, db):
    w = await world(db)
    ema = await owner(client, w)
    kit = await add(client, w, name="Go-kit", category="kit", owner_id=ema["id"], acquired_on=day(300))
    inside = await add(client, w, name="Handheld", parent_id=kit["id"])
    r = await own(client, w, kit, "disposed", happened_on=day(1), disposal_reason="scrapped", expect=400)
    assert "still has 1 item" in r["detail"]
    assert not (await get(client, w, kit))["retired"]
    assert await history(client, w, kit) and len((await history(client, w, kit))["events"]) == 1  # nothing was written
    # Retire the handheld first; then the kit may go. Retiring a kit never retires its contents.
    r = await client.post(f"/api/teams/{w.T}/assets/{inside['id']}/retire", headers=headers(w.u["admin"]),
                          json={"version": (await get(client, w, inside))["version"]})
    assert r.status_code == 200
    result = await own(client, w, kit, "disposed", happened_on=day(1), disposal_reason="given_away")
    assert result["asset"]["retired"]
    await consistent(db)


async def test_an_already_retired_item_can_still_be_recorded_as_disposed(client, db):
    w = await world(db)
    ema = await owner(client, w)
    radio = await add(client, w, name="Radio", owner_id=ema["id"])
    r = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/retire", headers=headers(w.u["admin"]),
                          json={"version": radio["version"]})
    assert r.status_code == 200
    result = await own(client, w, radio, "disposed", happened_on=day(1), disposal_reason="scrapped")
    assert result["asset"]["retired"] and result["ownership"]["disposed"]


async def test_correcting_a_disposal_away_leaves_the_item_retired_until_restored(client, db):
    w = await world(db)
    ema, club = await owner(client, w), await owner(client, w, **CLUB)
    radio = await add(client, w, name="Radio", owner_id=ema["id"], acquired_on=day(300))
    await own(client, w, radio, "disposed", happened_on=day(1), disposal_reason="scrapped")
    row = (await history(client, w, radio))["events"][0]["id"]
    # A disposal row corrected into a transfer: the chain now ends with an owner.
    r = await client.post(base(w, radio, row) + "/correction", headers=headers(w.u["admin"]), json={
        "version": (await get(client, w, radio))["version"], "kind": "transferred", "to_owner_id": club["id"],
        "happened_on": day(1), "note": "It was not scrapped, it went to the club"})
    assert r.status_code == 201, r.text
    asset = r.json()["asset"]
    assert asset["owner"]["id"] == club["id"] and asset["retired"] and not r.json()["ownership"]["restore_blocked"]
    r = await client.post(f"/api/teams/{w.T}/assets/{radio['id']}/restore", headers=headers(w.u["admin"]),
                          json={"version": asset["version"]})
    assert r.status_code == 200 and not r.json()["retired"]
    await consistent(db)


async def test_a_disposal_with_no_owner_recorded_is_allowed(client, db):
    w = await world(db)
    radio = await add(client, w, name="Radio")
    result = await own(client, w, radio, "disposed", happened_on=day(1), disposal_reason="scrapped")
    assert result["asset"]["retired"] and result["asset"]["owner"] is None


# ========== DONATIONS, THE LETTER AND FORM 8282 ==========

async def test_acknowledgment_letter_has_no_value(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    radio = await add(client, w, name="Radio", owner_id=club["id"], acquired_on=day(30))
    donation = await donate(client, w, radio, stated_value_cents=75000, donor_address=DONOR_ADDRESS,
                            condition="Works, minor scratches")
    assert donation["letter_available"] and donation["stated_value_cents"] == 75000
    event = donation["event_id"]
    r = await client.get(base(w, radio, event) + "/donation/letter", headers=headers(w.u["equip"]))
    assert r.status_code == 200, r.text
    letter = r.json()
    assert letter["organization_name"] == "Example Radio Club" and letter["ein"] == EIN
    assert letter["donor_name"] == "Dora Donor" and letter["description"] == "Example handheld radio"
    assert letter["received_on"] == day(30)
    assert letter["statement"] == "No goods or services were provided in return for this contribution."
    # No value in any form: not the stated one, not a field that could hold one, not the condition.
    assert "75000" not in r.text and "750" not in r.text and "value" not in r.text.lower() and "cents" not in r.text
    assert "scratches" not in r.text and letter["missing"] == []
    # An owner that is not a nonprofit has no letter.
    ema = await owner(client, w)
    gift = await add(client, w, name="Gift", owner_id=ema["id"], acquired_on=day(30))
    plain = await donate(client, w, gift)
    assert not plain["letter_available"]
    r = await client.get(base(w, gift, plain["event_id"]) + "/donation/letter", headers=headers(w.u["admin"]))
    assert r.status_code == 400
    # A nonprofit missing its EIN says what to fill in; the letter still renders.
    gap = await owner(client, w, name="Example Gap Club", kind="organization", is_nonprofit=True)
    thing = await add(client, w, name="Thing", owner_id=gap["id"], acquired_on=day(3))
    made = await donate(client, w, thing)
    r = await client.get(base(w, thing, made["event_id"]) + "/donation/letter", headers=headers(w.u["admin"]))
    assert r.json()["missing"] == ["EIN", "mailing address"]


async def test_marking_the_letter_sent_sets_the_date(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    radio = await add(client, w, name="Radio", owner_id=club["id"], acquired_on=day(30))
    donation = await donate(client, w, radio)
    assert donation["acknowledgment_sent_on"] is None
    url = base(w, radio, donation["event_id"]) + "/donation/acknowledgment-sent"
    r = await client.post(url, json={"version": donation["version"]}, headers=headers(w.u["equip"]))
    assert r.status_code == 200 and r.json()["acknowledgment_sent_on"] == TODAY.isoformat()
    r2 = await client.post(url, json={"version": r.json()["version"], "on": day(2)}, headers=headers(w.u["admin"]))
    assert r2.json()["acknowledgment_sent_on"] == day(2)
    future = await client.post(url, json={"version": r2.json()["version"], "on": (TODAY + timedelta(days=9)).isoformat()},
                               headers=headers(w.u["admin"]))
    assert future.status_code == 400
    cleared = await client.post(url, json={"version": r2.json()["version"], "on": None}, headers=headers(w.u["admin"]))
    assert cleared.json()["acknowledgment_sent_on"] is None
    stale = await client.post(url, json={"version": 1}, headers=headers(w.u["admin"]))
    assert stale.status_code == 409


async def test_donation_rules(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    radio = await add(client, w, name="Radio", owner_id=club["id"], acquired_on=day(30), acquired_how="purchased")
    # A purchased item is not a donation until its acquisition is changed.
    await donate(client, w, radio, expect=400)
    unknown = await add(client, w, name="Unsure", owner_id=club["id"], acquired_on=day(30))
    made = await donate(client, w, unknown, donor_membership_id=w.m["holder"], donor_name=None)
    # A roster donor with no name typed takes the record's name; the item becomes Donated.
    assert made["donor"]["name"] == "Holder" and made["donor"]["membership_id"] == w.m["holder"]
    assert (await get(client, w, unknown))["acquisition"]["acquired_how"] == "donated"
    await donate(client, w, unknown, expect=409)  # one per row
    # A donor must be named, a roster donor must be on this team, a date may not be in the future.
    third = await add(client, w, name="Third", owner_id=club["id"], acquired_on=day(30))
    await donate(client, w, third, donor_name=None, expect=400)
    await donate(client, w, third, donor_membership_id=w.m["foreign"], expect=400)
    await donate(client, w, third, received_on=(TODAY + timedelta(days=20)).isoformat(), expect=400)
    # A donation goes on an acquired row only.
    moved = await add(client, w, name="Moved", owner_id=club["id"], acquired_on=day(30))
    ema = await owner(client, w)
    await own(client, w, moved, "transferred", to_owner_id=ema["id"], happened_on=day(2))
    transfer = (await history(client, w, moved))["events"][0]["id"]
    r = await client.post(base(w, moved, transfer) + "/donation", headers=headers(w.u["admin"]),
                          json={"donor_name": "X", "received_on": day(3), "description": "d"})
    assert r.status_code == 400
    # A donated item's acquisition cannot be changed away from Donated while its record exists.
    r = await client.patch(f"/api/teams/{w.T}/assets/{unknown['id']}", headers=headers(w.u["admin"]),
                           json={"version": (await get(client, w, unknown))["version"], "acquired_how": "purchased"})
    assert r.status_code == 400
    # Editing: a changed roster donor takes the new name.
    r = await client.patch(base(w, unknown, made["event_id"]) + "/donation", headers=headers(w.u["admin"]),
                           json={"version": made["version"], "donor_membership_id": w.m["other"]})
    assert r.status_code == 200 and r.json()["donor"]["name"] == "Other"
    # A kind change on a row that has a donation is refused.
    row = made["event_id"]
    r = await client.post(base(w, unknown, row) + "/correction", headers=headers(w.u["admin"]), json={
        "version": (await get(client, w, unknown))["version"], "kind": "transferred", "to_owner_id": ema["id"],
        "happened_on": day(3), "note": "x"})
    assert r.status_code == 400


async def _due(client, w, who="admin"):
    return [i for i in await attention(client, w, who) if i["kind"] == "form_8282"]


async def test_form_8282_is_due_125_days_after_a_disposal_within_three_years(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    radio, donation = await donated_item(client, w, club["id"], received=400)
    assert await _due(client, w) == []  # still owned
    await own(client, w, radio, "disposed", happened_on=day(10), disposal_reason="sold", sale_price_cents=5000)
    rows = await _due(client, w)
    due = TODAY - timedelta(days=10) + timedelta(days=125)
    assert rows == [{"kind": "form_8282", "item_id": radio["id"], "title": "Donated radio", "on": due.isoformat(),
                     "status": "due"}]
    # The donation response carries the same date.
    shown = (await history(client, w, radio))["events"][-1]["donation"]
    assert shown["form_8282_due_on"] == due.isoformat() and shown["form_8282_filed_on"] is None
    # Equipment staff see the row; nobody else does.
    assert len(await _due(client, w, "equip")) == 1
    for who in ("roster", "holder", "other"):
        assert await _due(client, w, who) == []
    # Marking it filed clears the row, and it can be cleared again.
    url = base(w, radio, donation["event_id"]) + "/donation/form-8282-filed"
    r = await client.post(url, json={"version": shown["version"]}, headers=headers(w.u["equip"]))
    assert r.status_code == 200 and r.json()["form_8282_filed_on"] == TODAY.isoformat()
    assert await _due(client, w) == []
    r = await client.post(url, json={"version": r.json()["version"], "on": None}, headers=headers(w.u["admin"]))
    assert r.json()["form_8282_filed_on"] is None and len(await _due(client, w)) == 1


async def test_form_8282_overdue_status(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    radio, _ = await donated_item(client, w, club["id"], received=400)
    await own(client, w, radio, "disposed", happened_on=day(200), disposal_reason="scrapped")
    assert (await _due(client, w))[0]["status"] == "overdue"


async def test_form_8282_is_not_due_after_three_years(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    received = O.add_years(TODAY, -3) - timedelta(days=5)  # the third anniversary was five days ago
    radio = await add(client, w, name="Old gift", owner_id=club["id"], acquired_on=received.isoformat())
    await donate(client, w, radio, received_on=received.isoformat(), section_b_signed=True)
    # Disposed on the third anniversary: within 3 years (UNVERIFIED boundary, see ownership.py), so due.
    await own(client, w, radio, "disposed", happened_on=(received.replace(year=received.year + 3)).isoformat(),
              disposal_reason="sold")
    assert len(await _due(client, w)) == 1
    # One day later is not.
    late = await add(client, w, name="Late gift", owner_id=club["id"], acquired_on=received.isoformat())
    await donate(client, w, late, received_on=received.isoformat(), section_b_signed=True)
    await own(client, w, late, "disposed", happened_on=(received.replace(year=received.year + 3) + timedelta(days=1)).isoformat(),
              disposal_reason="sold")
    assert [row["item_id"] for row in await _due(client, w)] == [radio["id"]]


@pytest.mark.parametrize("fields,reason", [
    ({"stated_500_or_less": True}, "sold"),
    ({}, "consumed_distributed"),
    ({"section_b_signed": False}, "sold"),
])
async def test_form_8282_exemptions(client, db, fields, reason):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    radio = await add(client, w, name="Gift", owner_id=club["id"], acquired_on=day(400))
    body = {"section_b_signed": True, **fields}
    await donate(client, w, radio, received_on=day(400), **body)
    await own(client, w, radio, "disposed", happened_on=day(10), disposal_reason=reason)
    assert await _due(client, w) == []
    # Marking it filed is refused: there is nothing to file.
    event = (await history(client, w, radio))["events"][-1]
    r = await client.post(base(w, radio, event["id"]) + "/donation/form-8282-filed",
                          json={"version": event["donation"]["version"]}, headers=headers(w.u["admin"]))
    assert r.status_code == 400 and "No Form 8282" in r.json()["detail"]


async def test_a_correction_that_moves_the_disposal_date_moves_the_reminder(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    radio, _ = await donated_item(client, w, club["id"], received=400)
    await own(client, w, radio, "disposed", happened_on=day(10), disposal_reason="sold")
    row = (await history(client, w, radio))["events"][0]["id"]
    r = await client.post(base(w, radio, row) + "/correction", headers=headers(w.u["admin"]), json={
        "version": (await get(client, w, radio))["version"], "kind": "disposed", "happened_on": day(20),
        "disposal_reason": "consumed_distributed", "note": "It was handed out at an exercise"})
    assert r.status_code == 201, r.text
    assert await _due(client, w) == []


# ========== GRANT INVENTORY ==========

async def test_grant_inventory_row(client, db):
    w = await world(db)

    async def grant(name, inventory, how="grant_funded"):
        body = dict(name=name, acquired_how=how)
        if how == "grant_funded":
            body.update(funding_source="Example Preparedness Grant", award_number="EX-0000-00", federal_share_percent=50)
        if inventory is not None:
            body["last_inventory_on"] = inventory
        return await add(client, w, **body)

    async def rows(who="admin"):
        return [i for i in await attention(client, w, who) if i["kind"] == "grant_inventory"]

    assert await rows() == []
    fresh = await grant("Fresh", day(100))
    assert await rows() == []
    exactly = await grant("Exactly two years", O.add_years(TODAY, -2).isoformat())
    assert await rows() == []  # more than two years is late, two years to the day is not
    old = await grant("Old", day(800))
    missing = await grant("Never counted", None)
    await grant("Purchased", None, how="purchased")
    got = await rows()
    assert len(got) == 1 and got[0]["count"] == 2
    assert got[0]["on"] == (O.add_years(TODAY - timedelta(days=800), 2)).isoformat()
    assert (await get(client, w, old))["acquisition"]["inventory_overdue"]
    assert (await get(client, w, missing))["acquisition"]["inventory_overdue"]
    assert not (await get(client, w, fresh))["acquisition"]["inventory_overdue"]
    # Equipment staff only.
    assert len(await rows("equip")) == 1
    for who in ("roster", "holder", "other"):
        assert await rows(who) == []
    # Updating the inventory date clears it; a retired item no longer counts.
    r = await client.patch(f"/api/teams/{w.T}/assets/{old['id']}", headers=headers(w.u["admin"]),
                           json={"version": old["version"], "last_inventory_on": day(1)})
    assert r.status_code == 200
    r = await client.post(f"/api/teams/{w.T}/assets/{missing['id']}/retire", headers=headers(w.u["admin"]),
                          json={"version": missing["version"]})
    assert r.status_code == 200
    assert await rows() == []


async def test_only_missing_dates_give_a_row_without_a_day(client, db):
    w = await world(db)
    await add(client, w, name="Never counted", acquired_how="grant_funded", funding_source="Example Grant")
    row = [i for i in await attention(client, w) if i["kind"] == "grant_inventory"][0]
    assert row["count"] == 1 and "on" not in row


# ========== DOCUMENTS ==========

async def test_documents_are_private_set_once_and_downloaded_as_attachments(client, db):
    w = await world(db)
    ema = await owner(client, w)
    radio = await add(client, w, name="Radio", owner_id=ema["id"], acquired_on=day(30))
    event = await first_row(client, w, radio)
    url = base(w, radio, event) + "/document"
    # Type and content are checked, as for a certificate.
    for name, data in (("memo.txt", b"text"), ("memo.pdf", b"not a pdf"), ("memo.pdf", b"")):
        r = await client.post(url, files={"file": (name, data, "application/pdf")}, headers=headers(w.u["admin"]))
        assert r.status_code in (400, 415), (name, r.status_code)
    assert not [p for p in L.OWNERSHIP_DOCUMENT_DIR.rglob("*") if p.is_file()]
    r = await client.post(url, files={"file": ("transfer-memo-synthetic.pdf", PDF, "application/pdf")},
                          headers=headers(w.u["equip"]))
    assert r.status_code == 200, r.text
    # The response names the file as uploaded and never the stored name.
    document = r.json()["ownership"]["events"][-1]["document"]
    assert document["file_name"] == "transfer-memo-synthetic.pdf" and document["content_type"] == "application/pdf"
    stored = [p for p in L.OWNERSHIP_DOCUMENT_DIR.rglob("*") if p.is_file()]
    assert len(stored) == 1 and stored[0].name not in r.text and stored[0].parent.name == str(w.T)
    # Set once: no replacement, no removal route.
    again = await client.post(url, files={"file": ("other.pdf", PDF, "application/pdf")}, headers=headers(w.u["admin"]))
    assert again.status_code == 409
    # The download is an attachment, never inline, never cached.
    r = await client.get(url, headers=headers(w.u["admin"]))
    assert r.status_code == 200 and r.content == PDF
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("attachment;")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "private, no-store"
    # Only team administrators and equipment managers download it.
    for who, ok in (("equip", True), ("roster", False), ("holder", False), ("site_admin", False), ("stranger", False),
                    ("foreign_admin", False)):
        r = await client.get(url, headers=headers(w.u[who]))
        assert (r.status_code == 200) == ok, who
    assert (await client.get(url)).status_code in (403, 404)
    # A correction leaves the corrected row's document where it is, and may carry its own.
    club = await owner(client, w, **CLUB)
    r = await client.post(base(w, radio, event) + "/correction", headers=headers(w.u["admin"]), json={
        "version": (await get(client, w, radio))["version"], "kind": "acquired", "to_owner_id": club["id"],
        "happened_on": day(30), "note": "It was the club's"})
    assert r.status_code == 201
    assert len([p for p in L.OWNERSHIP_DOCUMENT_DIR.rglob("*") if p.is_file()]) == 1
    fix = r.json()["ownership"]["events"][0]["id"]
    r = await client.post(base(w, radio, fix) + "/document", files={"file": ("bill.png", b"\x89PNG\r\n\x1a\n" + b"0" * 9, "image/png")},
                          headers=headers(w.u["admin"]))
    assert r.status_code == 200
    assert len([p for p in L.OWNERSHIP_DOCUMENT_DIR.rglob("*") if p.is_file()]) == 2
    # A row of another item answers 404, and nothing is shown for a row without a document.
    other = await add(client, w, name="Other")
    assert (await client.get(base(w, other, event) + "/document", headers=headers(w.u["admin"]))).status_code == 404


async def test_a_refused_upload_leaves_no_file(client, db, monkeypatch):
    w = await world(db)
    ema = await owner(client, w)
    radio = await add(client, w, name="Radio", owner_id=ema["id"])
    event = await first_row(client, w, radio)

    def boom(*a, **k):
        raise RuntimeError("synthetic failure after the file was written")
    monkeypatch.setattr("app.routers.teams_ownership.record_team_history", boom)
    with pytest.raises(RuntimeError):
        await client.post(base(w, radio, event) + "/document", files={"file": ("memo.pdf", PDF, "application/pdf")},
                          headers=headers(w.u["admin"]))
    assert not [p for p in L.OWNERSHIP_DOCUMENT_DIR.rglob("*") if p.is_file()]
    assert not [p for p in L.OWNERSHIP_DOCUMENT_DIR.rglob(".*part") if p.is_file()]


# ========== GIVE TO THE TEAM ==========

async def member_item(db, w, **fields):
    """The holder's own mast, used by a station."""
    item = TeamMemberEquipment(membership_id=w.m["holder"], category="mast", make_model="Example Mast 12",
                               serial="SERIAL-OF-MEMBER-ITEM", note="member-private-note", status="in_service",
                               confirmed_on=TODAY, created_at=NOW, version=1, **fields)
    db.add(item)
    await db.flush()
    station = TeamStationConfig(membership_id=w.m["holder"], kind="home", name="Home station", bands='["2m"]',
                                modes='["FM voice"]', power_sources="[]", created_at=NOW)
    db.add(station)
    await db.flush()
    db.add(TeamStationEquipment(station_id=station.id, equipment_id=item.id))
    await db.commit()
    return SimpleNamespace(id=item.id, station=station.id)


def give_url(w, item, who_member="holder"):
    return f"/api/teams/{w.T}/members/{w.m[who_member]}/equipment/{item.id}/give-to-team"


async def test_give_to_the_team_is_one_transaction_with_the_station_unlinked(client, db):
    w = await world(db)
    ema = await owner(client, w)
    item = await member_item(db, w)
    body = {"version": 1, "owner_id": ema["id"], "confirm": True}
    # A station uses it: refused, naming the station, and nothing is created.
    r = await client.post(give_url(w, item), json=body, headers=headers(w.u["holder"]))
    assert r.status_code == 409 and "Home station" in r.json()["detail"]
    db.expire_all()
    assert (await db.scalars(select(TeamAsset))).all() == []
    assert await db.get(TeamMemberEquipment, item.id) is not None
    # Not confirmed, or not the right version, or an owner not on the list.
    for bad, code in (({**body, "confirm": False, "unlink_stations": True}, 422),
                      ({**body, "version": 5, "unlink_stations": True}, 409),
                      ({**body, "owner_id": 999, "unlink_stations": True}, 400)):
        r = await client.post(give_url(w, item), json=bad, headers=headers(w.u["holder"]))
        assert r.status_code == code, (bad, r.text)
    db.expire_all()
    assert (await db.scalars(select(TeamAsset))).all() == []
    # Confirmed with the unlink: the item is a team item, donated by the member, held by them, off their list.
    r = await client.post(give_url(w, item), json={**body, "unlink_stations": True}, headers=headers(w.u["holder"]))
    assert r.status_code == 201, r.text
    db.expire_all()
    assert await db.get(TeamMemberEquipment, item.id) is None
    assert (await db.scalars(select(TeamStationEquipment))).all() == []
    asset = await db.get(TeamAsset, r.json()["asset"]["id"])
    assert (asset.name, asset.category, asset.model, asset.serial_number) == (
        "Example Mast 12", "antenna", "Example Mast 12", "SERIAL-OF-MEMBER-ITEM")
    assert asset.owner_id == ema["id"] and asset.acquired_how == "donated" and asset.acquired_on == TODAY
    assert asset.held_by_membership_id == w.m["holder"] and asset.notes is None and asset.version == 1
    donation = await db.scalar(select(TeamAssetDonation))
    assert donation.donor_membership_id == w.m["holder"] and donation.donor_name == "Holder"
    assert donation.received_on == TODAY and donation.description == "Example Mast 12" and donation.id == r.json()["donation_id"]
    row = await db.scalar(select(TeamAssetOwnershipEvent))
    assert (row.kind, row.to_owner_id, row.happened_on, row.from_register) == ("acquired", ema["id"], TODAY, False)
    assert donation.event_id == row.id
    # The station says so: its version moved and its history row names the change.
    actions = [h.action for h in (await db.scalars(select(TeamHistory).order_by(TeamHistory.id))).all()]
    assert {"asset.added", "asset.ownership_acquired", "asset.donation_recorded", "membership.equipment_removed",
            "membership.station_updated"} <= set(actions)
    await consistent(db)
    # The holder is the member who gave it: custody did not move.
    assert (await db.scalar(select(TeamAssetCustodyEvent).where(TeamAssetCustodyEvent.asset_id == asset.id))).to_membership_id == w.m["holder"]


async def test_give_to_the_team_rolls_back_whole_when_a_step_fails(client, db, monkeypatch):
    w = await world(db)
    ema = await owner(client, w)
    item = await member_item(db, w)

    async def boom(*a, **k):
        raise RuntimeError("synthetic failure while removing the personal item")
    monkeypatch.setattr("app.routers.teams_ownership.remove_item", boom)
    with pytest.raises(RuntimeError):
        await client.post(give_url(w, item), json={"version": 1, "owner_id": ema["id"], "confirm": True,
                                                    "unlink_stations": True}, headers=headers(w.u["holder"]))
    db.expire_all()
    for model in (TeamAsset, TeamAssetDonation, TeamAssetOwnershipEvent, TeamAssetCustodyEvent):
        assert (await db.scalars(select(model))).all() == [], model
    assert await db.get(TeamMemberEquipment, item.id) is not None
    assert (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("asset.%")))).all() == []


@pytest.mark.parametrize("who,ok", [("holder", True), ("admin", True), ("other", False), ("roster", False),
                                    ("equip", False), ("stranger", False), ("site_admin", False), ("leader", False)])
async def test_who_may_give_an_item(client, db, who, ok):
    w = await world(db)
    ema = await owner(client, w)
    item = await member_item(db, w)
    r = await client.post(give_url(w, item), headers=headers(w.u[who]),
                          json={"version": 1, "owner_id": ema["id"], "confirm": True, "unlink_stations": True})
    assert (r.status_code == 201) == ok, (r.status_code, r.text)
    if not ok:
        db.expire_all()
        assert (await db.scalars(select(TeamAsset))).all() == []


async def test_an_out_of_service_item_keeps_that_condition(client, db):
    w = await world(db)
    ema = await owner(client, w)
    db.add(TeamMemberEquipment(membership_id=w.m["holder"], category="interface", make_model="Example Modem",
                               status="out_of_service", out_of_service_reason="no power", confirmed_on=TODAY,
                               created_at=NOW, version=1))
    await db.commit()
    item = SimpleNamespace(id=(await db.scalar(select(TeamMemberEquipment.id))))
    r = await client.post(give_url(w, item), headers=headers(w.u["holder"]),
                          json={"version": 1, "owner_id": ema["id"], "confirm": True})
    assert r.status_code == 201, r.text
    asset = await get(client, w, {"id": r.json()["asset"]["id"]})
    assert asset["condition"] == "out_of_service" and asset["category"] == "computer"


# ========== HISTORY ==========

async def test_history_holds_no_money_ein_address_donor_or_note(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    ema = await owner(client, w)
    r = await client.patch(f"/api/teams/{w.T}/asset-owners/{ema['id']}", headers=headers(w.u["admin"]),
                           json={"version": 1, "notes": OWNER_NOTE + "-two", "address": "2 Example Road"})
    assert r.status_code == 400  # an agency has no mailing address field
    r = await client.patch(f"/api/teams/{w.T}/asset-owners/{club['id']}", headers=headers(w.u["admin"]),
                           json={"version": 1, "address": "3 New Road, Example Town", "ein": "00-0000001"})
    assert r.status_code == 200
    radio = await add(client, w, name="Radio", owner_id=club["id"], acquired_on=day(400), cost_cents=654321,
                      replacement_value_cents=765432, insured_note=INSURED_NOTE, acquired_how="donated")
    donation = await donate(client, w, radio, received_on=day(400), donor_address=DONOR_ADDRESS,
                            stated_value_cents=888777, section_b_signed=True)
    event = donation["event_id"]
    await client.post(base(w, radio, event) + "/donation/acknowledgment-sent", json={"version": 1}, headers=headers(w.u["admin"]))
    await client.post(base(w, radio, event) + "/document", files={"file": ("memo.pdf", PDF, "application/pdf")},
                      headers=headers(w.u["admin"]))
    await own(client, w, radio, "transferred", to_owner_id=ema["id"], happened_on=day(100), note=SALE_NOTE)
    await own(client, w, radio, "disposed", happened_on=day(10), disposal_reason="sold", sale_price_cents=445566, note=SALE_NOTE)
    r = await client.post(base(w, radio, event) + "/donation/form-8282-filed",
                          json={"version": 2}, headers=headers(w.u["admin"]))
    assert r.status_code == 200, r.text
    await client.get(f"/api/teams/{w.T}/asset-reports/by-owner", headers=headers(w.u["admin"]))
    db.expire_all()
    rows = (await db.scalars(select(TeamHistory))).all()
    blob = "\n".join(f"{h.action} {h.details}" for h in rows)
    actions = {h.action for h in rows}
    assert {"team.asset_owner_added", "team.asset_owner_changed", "asset.added", "asset.ownership_acquired",
            "asset.ownership_transferred", "asset.ownership_disposed", "asset.donation_recorded",
            "asset.donation_acknowledged", "asset.donation_form_filed", "asset.ownership_document_added",
            "team.asset_report_exported"} <= actions
    for secret in (EIN, "00-0000001", "654321", "765432", "888777", "445566", "75000", INSURED_NOTE, OWNER_NOTE, SALE_NOTE,
                   DONOR_ADDRESS, "Dora Donor", "New Road", "1 Example Road", "memo.pdf", "Example Preparedness"):
        assert secret not in blob, secret
    # It does name the item and the owner.
    assert "Radio" in blob and "Example Radio Club" in blob


# ========== REPORTS ==========

def parse(response):
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"].startswith("attachment;")
    return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))


async def test_assets_by_owner_report(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    ema = await owner(client, w)
    await add(client, w, name="=HYPERLINK(\"http://example.com\")", owner_id=club["id"], make="Example", model="M1",
              serial_number="SN1", asset_tag="T1", acquired_how="purchased", acquired_on=day(50), cost_cents=100050,
              replacement_value_cents=150000, insured="yes")
    grant = await add(client, w, name="Grant radio", owner_id=ema["id"], acquired_how="grant_funded",
                      funding_source="Example Preparedness Grant", award_number="EX-0000-00", federal_share_percent=62.5,
                      last_inventory_on=day(20))
    sold = await add(client, w, name="Sold radio", owner_id=club["id"], acquired_on=day(300))
    await own(client, w, sold, "disposed", happened_on=day(5), disposal_reason="sold", sale_price_cents=2575)
    await add(client, w, name="No owner")
    r = await client.get(f"/api/teams/{w.T}/asset-reports/by-owner", headers=headers(w.u["equip"]))
    rows = parse(r)
    assert tuple(rows[0]) == O.BY_OWNER_COLUMNS
    table = {row[2]: dict(zip(rows[0], row)) for row in rows[1:]}
    assert len(rows) == 5 and r.headers["cache-control"] == "no-store"
    # A name that would run as a formula in a spreadsheet is written with a leading apostrophe.
    formula = table[next(k for k in table if k.startswith("'="))]
    assert formula["Cost"] == "1000.50"
    assert formula["Owner"] == "Example Radio Club" and formula["Owner type"] == "Organization"
    assert (formula["Make"], formula["Model"], formula["Serial number"], formula["Asset tag"]) == ("Example", "M1", "SN1", "T1")
    assert formula["How acquired"] == "Purchased" and formula["Insured"] == "Yes" and formula["Replacement value"] == "1500.00"
    g = table["Grant radio"]
    assert (g["Funding source"], g["Award number"], g["Federal share (%)"], g["Last inventory"]) == (
        "Example Preparedness Grant", "EX-0000-00", "62.5", day(20))
    s = table["Sold radio"]
    assert (s["Owner"], s["Status"], s["Disposal date"], s["Disposal price"]) == ("Example Radio Club", "Disposed", day(5), "25.75")
    assert table["No owner"]["Owner"] == "No owner recorded"
    # Sorted by owner then item, the unowned last.
    assert [row[0] for row in rows[1:]] == ["Example County EMA", "Example Radio Club", "Example Radio Club", "No owner recorded"]


async def test_donations_report_by_year(client, db):
    w = await world(db)
    club = await owner(client, w, **CLUB)
    this = await add(client, w, name="Radio", owner_id=club["id"], acquired_on=day(1))
    await donate(client, w, this, received_on=day(1), stated_value_cents=50000, donor_name="Dora Donor")
    older = await add(client, w, name="Old", owner_id=club["id"], acquired_on="2019-05-01")
    await donate(client, w, older, received_on="2019-05-01", donor_name="Earl Early")
    r = await client.get(f"/api/teams/{w.T}/asset-reports/donations", headers=headers(w.u["admin"]))
    r = await client.get(f"/api/teams/{w.T}/asset-reports/donations?year={(TODAY - timedelta(days=1)).year}",
                         headers=headers(w.u["admin"]))
    rows = parse(r)
    assert tuple(rows[0]) == O.DONATION_COLUMNS
    assert rows[1:] == [["Dora Donor", day(1), "Example handheld radio", "500.00", "Example Radio Club", ""]]
    r = await client.get(f"/api/teams/{w.T}/asset-reports/donations?year=2019", headers=headers(w.u["admin"]))
    assert parse(r)[1:] == [["Earl Early", "2019-05-01", "Example handheld radio", "", "Example Radio Club", ""]]
    r = await client.get(f"/api/teams/{w.T}/asset-reports/donations?year=1800", headers=headers(w.u["admin"]))
    assert r.status_code == 422


# ========== PURE RULES ==========

def test_add_years_and_the_effective_history():
    assert O.add_years(date(2024, 2, 29), 1) == date(2025, 3, 1) and O.add_years(date(2024, 2, 29), 4) == date(2028, 2, 29)

    def row(i, kind, to, corrects=None, day_=None):
        return SimpleNamespace(id=i, kind=kind, to_owner_id=to, corrects_event_id=corrects, happened_on=day_,
                               note=None, disposal_reason=None, sale_price_cents=None)
    rows = [row(1, "acquired", 10), row(2, "transferred", 20), row(3, "transferred", 30),
            row(4, "transferred", 25, corrects=2), row(5, "transferred", 26, corrects=2)]
    history = O.effective(rows)
    assert [(s.id, s.to_owner_id, s.from_owner_id) for s in history] == [(1, 10, None), (2, 26, 10), (3, 30, 26)]
    assert O.current_owner_id(history) == 30 and O.current_owner_id([]) is None


def test_chain_checks_in_words():
    def step(i, kind, to, d=None):
        row = SimpleNamespace(id=i, kind=kind, to_owner_id=to, corrects_event_id=None, happened_on=d, note=None,
                              disposal_reason=None, sale_price_cents=None)
        return row
    for rows in ([step(1, "transferred", 2)], [step(1, "acquired", 1), step(2, "acquired", 2)],
                 [step(1, "acquired", 1), step(2, "disposed", None), step(3, "transferred", 2)],
                 [step(1, "acquired", 1), step(2, "transferred", 1)],
                 [step(1, "acquired", 1, date(2026, 5, 1)), step(2, "transferred", 2, date(2026, 4, 1))]):
        with pytest.raises(Exception):
            O.check_chain(O.effective(rows))
    O.check_chain(O.effective([step(1, "disposed", None, date(2026, 5, 1))]))


# ========== MIGRATION ==========

async def test_migration_turns_each_legal_owner_text_into_an_owner(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'owners.db'}")
    with engine.begin() as conn:
        conn.connection.executescript(BASELINE.read_text())
        command.stamp(alembic_config(conn), BASELINE_REVISION)
        command.upgrade(alembic_config(conn), "0023")
    created = "2026-01-05 10:00:00.000000"
    with engine.begin() as conn:
        for team_id, name in ((1, "Team One"), (2, "Team Two")):
            _insert(conn, "teams", id=team_id, name=name, kind="team", programs="[]", discoverable=0, version=1,
                    created_at=created, country="US")
        rows = [
            # id, team, legal_owner
            (1, 1, "County EMA"), (2, 1, "county ema "), (3, 1, "County EMA"), (4, 1, "The club"), (5, 1, None),
            (6, 1, "   "), (7, 1, ""), (8, 2, "County EMA"), (9, 2, "Jordan"), (10, 1, "Zed"),
        ]
        for i, team_id, owner_text in rows:
            _insert(conn, "team_assets", id=i, team_id=team_id, name=f"Item {i}", category="radio", legal_owner=owner_text,
                    status="in_service", condition="unknown", created_at=created, version=1)
        # A retired item keeps its owner too.
        conn.execute(text("UPDATE team_assets SET archived_at = :t WHERE id = 10"), {"t": created})
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0067")  # 0068 drops legal_owner
    with engine.connect() as conn:
        owners = conn.execute(text("SELECT id, team_id, name, kind, is_nonprofit, version, archived_at "
                                   "FROM team_asset_owners ORDER BY team_id, name")).mappings().all()
        assets = {r["id"]: r["owner_id"] for r in conn.execute(text("SELECT id, owner_id FROM team_assets")).mappings()}
        events = conn.execute(text("SELECT team_id, asset_id, kind, to_owner_id, happened_on, from_register, note, "
                                   "recorded_by_id FROM team_asset_ownership_events ORDER BY asset_id")).mappings().all()
        legal = {r[0]: r[1] for r in conn.execute(text("SELECT id, legal_owner FROM team_assets"))}
    # One owner per distinct text per team, spelled as most of its items spelled it, all of type "other".
    assert [(o["team_id"], o["name"], o["kind"], o["is_nonprofit"]) for o in owners] == [
        (1, "County EMA", "other", 0), (1, "The club", "other", 0), (1, "Zed", "other", 0),
        (2, "County EMA", "other", 0), (2, "Jordan", "other", 0)]
    by_name = {(o["team_id"], o["name"]): o["id"] for o in owners}
    assert assets[1] == assets[2] == assets[3] == by_name[(1, "County EMA")]
    assert assets[8] == by_name[(2, "County EMA")] != assets[1]
    assert assets[4] == by_name[(1, "The club")] and assets[10] == by_name[(1, "Zed")]
    assert assets[5] is None and assets[6] is None and assets[7] is None
    # One acquired row per item that has an owner: from the register, no date, no note, nobody.
    assert [e["asset_id"] for e in events] == [1, 2, 3, 4, 8, 9, 10]
    assert all((e["kind"], e["happened_on"], e["from_register"], e["note"], e["recorded_by_id"]) ==
               ("acquired", None, 1, None, None) for e in events)
    assert all(e["to_owner_id"] == assets[e["asset_id"]] for e in events)
    # The old text is left alone.
    assert legal[2] == "county ema " and legal[1] == "County EMA"


# ========== THE CACHE AND THE LIST ==========

async def test_cache_check_finds_a_cached_owner_that_disagrees(client, db):
    w = await world(db)
    ema, club = await owner(client, w), await owner(client, w, **CLUB)
    radio = await add(client, w, name="Radio", owner_id=ema["id"])
    await consistent(db)
    row = await db.get(TeamAsset, radio["id"])
    row.owner_id = club["id"]  # what a writer that skipped ownership.record would leave
    await db.commit()
    assert await O.cache_problems(db) == [(radio["id"], club["id"], ema["id"])]
    # An item with an owner cached and no rows at all is a problem too.
    row.owner_id = None
    await db.commit()
    assert await O.cache_problems(db) == [(radio["id"], None, ema["id"])]


async def test_the_register_searches_by_owner_name(client, db):
    w = await world(db)
    ema = await owner(client, w)
    await add(client, w, name="Radio", owner_id=ema["id"])
    await add(client, w, name="Cable")
    found = (await client.get(f"/api/teams/{w.T}/assets?q=county", headers=headers(w.u["other"]))).json()["items"]
    assert [i["name"] for i in found] == ["Radio"]
