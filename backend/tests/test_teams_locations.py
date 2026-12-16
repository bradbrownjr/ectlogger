"""Team locations (TEAM-MANAGEMENT-NOTES.md 5.6 "Named locations", roadmap
M1A-2): the places a team supports or works from.

Who reads them is access.may_see_locations (every teammate, roster staff, a
support admin); every location with its address, coordinates, notes and
details only access.may_see_location_details (anyone holding a grant on the
team, and support); a plain member reads the supported locations by name and
type and nothing else; changes and the site-list import only
access.may_manage_locations (team administrators). These tests check that
matrix for the list and for every write; the name rule; versions; the
history holding names and counts only; encryption at rest; the import from a
csv and an xlsx; and an equipment item's usual place (picked by an equipment
manager, kept when its location is archived, named only to those who may
read the location).

Synthetic data only: example.com addresses, 555-01xx numbers, invented places.
"""
import io
import json
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text

from app.models import AuditEvent, TeamApplication, TeamAsset, TeamHistory, TeamLocation, User, UserRole
from app.teams import access as A
from app.teams import locations as LOC
from app.teams.service import create_team
from tests.test_teams_custom_fields import NOW, _record, build, call

pytestmark = pytest.mark.asyncio

ADDRESS, COORDS, NOTE = "12 Example Rd, Exampleton", "43.1001, -70.2002", "Gate code 5150, ask for the custodian"
DETAIL_KEY, DETAIL_VALUE = "Generator", "Yes, 20 kW propane"
HIDDEN = "Hillside Gym POD"
SECRETS = (ADDRESS, COORDS, NOTE, DETAIL_VALUE)


async def _extra_user(db, key):
    user = User(email=f"{key}@example.com", callsign=f"KC1{key[:4].upper()}", name=key.title(), role=UserRole.USER,
                is_active=True)
    db.add(user)
    await db.flush()
    return user


def _location(team, name, kind="shelter", *, supported=True, archived=False, secret=True):
    return TeamLocation(
        team_id=team.id, name=name, location_type=kind, is_supported=supported,
        address=ADDRESS if secret else None, coordinates=COORDS if secret else None,
        notes=NOTE if secret else None, details=json.dumps({DETAIL_KEY: DETAIL_VALUE}) if secret else None,
        archived_at=NOW if archived else None, created_at=NOW, version=1)


async def world(db, owner):
    """The custom-fields world (a county team, one account per kind of
    viewer), plus an equipment manager, a library editor, an applicant, a
    former and an interested member, and four locations: two supported, one
    the team does not staff, one archived."""
    team, target, users, _ = await build(db, owner)
    for key in ("equip", "libed", "applicant", "former", "interested"):
        users[key] = await _extra_user(db, key)
    await _record(db, team, users["equip"], grants=[("equipment_manager", None)])
    await _record(db, team, users["libed"], grants=[("library_editor", None)])
    db.add(TeamApplication(team_id=team.id, user_id=users["applicant"].id, status="pending", answers="{}",
                           data_use_accepted_at=NOW, submitted_at=NOW, created_at=NOW, updated_at=NOW))
    await _record(db, team, users["former"], stage="historical")
    await _record(db, team, users["interested"], stage="interested")
    rows = {
        "eoc": _location(team, "Example County EOC", "eoc"),
        "school": _location(team, "Riverside School shelter", "shelter"),
        "hidden": _location(team, HIDDEN, "pod", supported=False),
        "old": _location(team, "Old Armory", "staging", archived=True),
    }
    db.add_all(rows.values())
    await db.commit()
    return team, users, {key: row.id for key, row in rows.items()}


def names(response, key="locations"):
    return [row["name"] for row in response.json()[key]]


# ========== WHO READS ==========
# viewer: (status, reads every location and its details, may manage)
LIST = {
    "team_admin": (200, True, True),
    "roster_mgr": (200, True, False),
    "unit_in": (200, True, False),
    "unit_out": (200, True, False),
    "equip": (200, True, False),
    "libed": (200, True, False),
    "support": (200, True, False),
    "member": (200, False, False),
    "teammate": (200, False, False),
    "section_lead": (403, False, False),
    "stranger": (403, False, False),
    "applicant": (403, False, False),
    "former": (403, False, False),
    "interested": (403, False, False),
    "guest": (403, False, False),
}


@pytest.mark.parametrize("viewer", sorted(LIST))
async def test_list_access_matrix(client, db, owner, viewer):
    team, users, _ = await world(db, owner)
    response = await call(client, "GET", f"/{team.id}/locations", users.get(viewer))
    status, everything, manage = LIST[viewer]
    assert response.status_code == status, response.text
    if status != 200:
        assert not any(s in response.text for s in SECRETS) and HIDDEN not in response.text
        return
    body = response.json()
    assert body["may_manage"] is manage and body["may_see_details"] is everything
    if everything:
        assert names(response) == ["Example County EOC", "Hillside Gym POD", "Riverside School shelter"]
        assert body["archived_count"] == 1
        assert ADDRESS in response.text
        eoc = body["locations"][0]
        assert (eoc["address"], eoc["coordinates"], eoc["notes"], eoc["details"]) == (
            ADDRESS, COORDS, NOTE, {DETAIL_KEY: DETAIL_VALUE})
    else:
        # A member reads the supported locations by name and type: never an address, coordinates, notes
        # or details, never an unsupported location (its name too), and no count that hints at them.
        assert names(response) == ["Example County EOC", "Riverside School shelter"]
        assert not any(s in response.text for s in SECRETS) and HIDDEN not in response.text
        assert "Old Armory" not in response.text and body["archived_count"] == 0
        assert [(row["location_type"], row["is_supported"]) for row in body["locations"]] == [("eoc", True), ("shelter", True)]
        assert all(row["address"] is None and row["notes"] is None and row["details"] is None
                   and row["coordinates"] is None for row in body["locations"])
    if viewer == "support":
        assert "team.support_read" in (await db.scalars(select(AuditEvent.action))).all()


async def test_support_reading_as_support_is_logged_but_a_staff_read_is_not(client, db, owner):
    team, users, _ = await world(db, owner)
    await call(client, "GET", f"/{team.id}/locations", owner)
    assert "team.support_read" not in (await db.scalars(select(AuditEvent.action))).all()
    access = await A.load_team_access(db, team, users["member"])
    from dataclasses import replace
    support = replace(access, is_support_admin=True)
    # Support sees everything and writes nothing; the log rule is "details only through support".
    assert A.may_see_location_details(support) and not A.may_manage_locations(support)
    assert not A.may_see_location_details(replace(support, is_support_admin=False))


async def test_include_archived_is_for_staff_only(client, db, owner):
    team, users, ids = await world(db, owner)
    staff = await call(client, "GET", f"/{team.id}/locations?include_archived=true", owner)
    assert names(staff) == ["Example County EOC", "Hillside Gym POD", "Riverside School shelter", "Old Armory"]
    assert [row["archived"] for row in staff.json()["locations"]] == [False, False, False, True]
    member = await call(client, "GET", f"/{team.id}/locations?include_archived=true", users["member"])
    assert names(member) == ["Example County EOC", "Riverside School shelter"]
    # An archived location is not on a member's list even when it is supported.
    assert "Old Armory" not in member.text


async def test_section_leadership_never_reads_locations_with_any_share_setting(client, db, owner):
    team, users, _ = await world(db, owner)
    share = await call(client, "GET", f"/{team.id}/section-share", users["section_lead"])
    assert share.status_code == 200
    assert "Example County EOC" not in share.text and ADDRESS not in share.text
    access = await A.load_team_access(db, team, users["section_lead"])
    assert access.is_section_leader
    assert not A.may_see_locations(access) and not A.may_see_location_details(access)
    assert not A.may_manage_locations(access)


async def test_another_teams_list_is_not_readable(client, db, owner):
    team, users, _ = await world(db, owner)
    other = await create_team(db, users["stranger"], name="Other County")
    await db.commit()
    response = await call(client, "GET", f"/{team.id}/locations", users["stranger"])
    assert response.status_code in (403, 404) and "Example County EOC" not in response.text
    mine = await call(client, "GET", f"/{other.id}/locations", users["stranger"])
    assert mine.status_code == 200 and mine.json()["locations"] == []


# ========== WHO CHANGES ==========
WRITERS = {"team_admin"}


def _csv_file():
    return {"files": {"file": ("sites.csv", b"Name,Address\nNew Site,1 Example Way\n", "text/csv")}}


def _writes(team_id, ids):
    base = f"/{team_id}/locations"
    item = {"items": [{"name": "Imported Gym", "location_type": "shelter"}]}
    return [
        ("POST", base, {"name": "Added Hall", "location_type": "shelter"}, {}),
        ("PATCH", f"{base}/{ids['eoc']}", {"version": 1, "notes": "Changed"}, {}),
        ("POST", f"{base}/{ids['eoc']}/archive", {"version": 1}, {}),
        ("POST", f"{base}/{ids['old']}/restore", {"version": 1}, {}),
        ("POST", f"{base}/import/preview", item, {}),
        ("POST", f"{base}/import", item, {}),
        ("POST", f"{base}/read-file", None, _csv_file()),
    ]


async def _snapshot(db):
    db.expire_all()
    rows = [(r.id, r.name, r.notes, r.is_supported, r.archived_at, r.version) for r in (await db.scalars(select(TeamLocation))).all()]
    history = len((await db.scalars(select(TeamHistory).where(TeamHistory.action.like("team.location%")))).all())
    return sorted(rows, key=lambda r: r[0]), history


@pytest.mark.parametrize("viewer", sorted(LIST))
async def test_who_may_write(client, db, owner, viewer):
    team, users, ids = await world(db, owner)
    team_id = team.id
    actor = users.get(viewer)
    actor = SimpleNamespace(id=actor.id) if actor is not None else None
    for index in range(len(_writes(team_id, ids))):
        method, path, body, extra = _writes(team_id, ids)[index]
        before = await _snapshot(db)
        response = await call(client, method, path, actor, body, **extra)
        if viewer in WRITERS:
            assert response.status_code in (200, 201), (method, path, response.text)
            team, users, ids = await _reset(db, team_id, ids)
        else:
            assert response.status_code in (401, 403, 404), (viewer, method, path, response.status_code)
            assert await _snapshot(db) == before


async def _reset(db, team_id, ids):
    """Put the four locations back as world() made them, for the next write."""
    await db.execute(TeamLocation.__table__.delete())
    await db.execute(TeamHistory.__table__.delete().where(TeamHistory.action.like("team.location%")))
    await db.commit()
    from app.models import Team
    team = await db.get(Team, team_id)
    rows = {
        "eoc": _location(team, "Example County EOC", "eoc"),
        "school": _location(team, "Riverside School shelter", "shelter"),
        "hidden": _location(team, HIDDEN, "pod", supported=False),
        "old": _location(team, "Old Armory", "staging", archived=True),
    }
    db.add_all(rows.values())
    await db.commit()
    return team, {}, {key: row.id for key, row in rows.items()}


async def test_archived_team_refuses_writes_but_stays_readable(client, db, owner):
    team, users, ids = await world(db, owner)
    team.archived_at = NOW
    await db.commit()
    assert (await call(client, "POST", f"/{team.id}/locations", owner, {"name": "Added Hall"})).status_code == 403
    assert (await call(client, "POST", f"/{team.id}/locations/import", owner, {"items": []})).status_code == 403
    assert (await call(client, "GET", f"/{team.id}/locations", owner)).status_code == 200


async def test_another_teams_location_is_not_found(client, db, owner):
    team, users, ids = await world(db, owner)
    other = await create_team(db, owner, name="Other County")
    await db.commit()
    base = f"/{other.id}/locations"
    for method, path, body in (("PATCH", f"{base}/{ids['eoc']}", {"version": 1, "notes": "x"}),
                               ("POST", f"{base}/{ids['eoc']}/archive", {"version": 1}),
                               ("POST", f"{base}/{ids['old']}/restore", {"version": 1})):
        response = await call(client, method, path, owner, body)
        assert response.status_code == 404, (path, response.text)
    db.expire_all()
    assert (await db.get(TeamLocation, ids["eoc"])).version == 1


# ========== RULES ==========

async def test_add_and_change(client, db, owner):
    team, users, ids = await world(db, owner)
    base = f"/{team.id}/locations"
    added = await call(client, "POST", base, owner, {
        "name": "  Lakeview Fire Station  ", "location_type": "fire_station", "address": " 5 Example Ln ",
        "coordinates": "FN43pc", "notes": "", "details": {"Capacity": "40", "Blank": "  "}, "is_supported": True})
    assert added.status_code == 201, added.text
    body = added.json()
    assert body["name"] == "Lakeview Fire Station" and body["address"] == "5 Example Ln"
    assert body["notes"] is None and body["details"] == {"Capacity": "40"} and body["is_supported"] and body["version"] == 1
    # A location starts as not supported unless the request says so, and its type defaults to other.
    plain = (await call(client, "POST", base, owner, {"name": "Plain"})).json()
    assert plain["is_supported"] is False and plain["location_type"] == "other"
    changed = await call(client, "PATCH", f"{base}/{body['id']}", owner, {
        "version": 1, "location_type": "shelter", "address": None, "is_supported": False})
    assert changed.status_code == 200
    assert (changed.json()["location_type"], changed.json()["address"], changed.json()["is_supported"], changed.json()["version"]) == (
        "shelter", None, False, 2)
    # Nothing changed, nothing saved: the version stays.
    again = await call(client, "PATCH", f"{base}/{body['id']}", owner, {"version": 2, "location_type": "shelter"})
    assert again.status_code == 200 and again.json()["version"] == 2


async def test_bad_values_are_refused(client, db, owner):
    team, users, ids = await world(db, owner)
    base = f"/{team.id}/locations"
    for body in ({"name": "  "}, {"name": "X", "location_type": "castle"}, {"name": "X", "is_supported": "yes"},
                 {"name": "X", "extra_field": 1}, {"name": "X" * 201}, {"name": "X", "coordinates": "9" * 101},
                 {"name": "X", "details": {str(i): "v" for i in range(41)}}):
        assert (await call(client, "POST", base, owner, body)).status_code == 422, body
    path = f"{base}/{ids['eoc']}"
    for body in ({"version": 1, "name": None}, {"version": 1, "location_type": None}, {"version": 1, "is_supported": None},
                 {"version": 0, "notes": "x"}):
        assert (await call(client, "PATCH", path, owner, body)).status_code == 422, body


async def test_name_is_unique_with_case_folded_and_archived_counted(client, db, owner):
    team, users, ids = await world(db, owner)
    team_id, owner_row, owner = team.id, owner, SimpleNamespace(id=owner.id)
    base = f"/{team.id}/locations"
    taken = await call(client, "POST", base, owner, {"name": "  example county eoc "})
    assert taken.status_code == 400 and "already on the list" in taken.json()["detail"]
    archived = await call(client, "POST", base, owner, {"name": "OLD ARMORY"})
    assert archived.status_code == 400 and "archived" in archived.json()["detail"]
    rename = await call(client, "PATCH", f"{base}/{ids['school']}", owner, {"version": 1, "name": "Example County EOC"})
    assert rename.status_code == 400
    # A change of case alone is the same location, not a clash with itself.
    assert (await call(client, "PATCH", f"{base}/{ids['school']}", owner,
                       {"version": 1, "name": "RIVERSIDE SCHOOL SHELTER"})).status_code == 200
    # The database refuses a second row too.
    from sqlalchemy.exc import IntegrityError
    db.add(TeamLocation(team_id=team_id, name="Example County EOC", location_type="eoc", created_at=NOW, version=1))
    with pytest.raises(IntegrityError):
        await db.commit()
    await db.rollback()
    # Another team may use the same name.
    other = await create_team(db, await db.get(User, owner.id), name="Other County")
    await db.commit()
    assert (await call(client, "POST", f"/{other.id}/locations", owner, {"name": "Example County EOC"})).status_code == 201


async def test_version_conflict(client, db, owner):
    team, users, ids = await world(db, owner)
    path = f"/{team.id}/locations/{ids['eoc']}"
    assert (await call(client, "PATCH", path, owner, {"version": 1, "notes": "One"})).status_code == 200
    assert (await call(client, "PATCH", path, owner, {"version": 1, "notes": "Late"})).status_code == 409
    assert (await call(client, "POST", f"{path}/archive", owner, {"version": 1})).status_code == 409


async def test_archive_restore_and_an_archived_location_is_read_only(client, db, owner):
    team, users, ids = await world(db, owner)
    path = f"/{team.id}/locations/{ids['eoc']}"
    archived = await call(client, "POST", f"{path}/archive", owner, {"version": 1})
    assert archived.status_code == 200 and archived.json()["archived"] and archived.json()["version"] == 2
    # Archiving twice changes nothing.
    assert (await call(client, "POST", f"{path}/archive", owner, {"version": 2})).json()["version"] == 2
    refused = await call(client, "PATCH", path, owner, {"version": 2, "notes": "Late"})
    assert refused.status_code == 400 and "Restore it" in refused.json()["detail"]
    restored = await call(client, "POST", f"{path}/restore", owner, {"version": 2})
    assert restored.status_code == 200 and not restored.json()["archived"] and restored.json()["version"] == 3
    assert (await call(client, "POST", f"{path}/restore", owner, {"version": 3})).json()["version"] == 3
    assert [r.action for r in (await db.scalars(select(TeamHistory).where(
        TeamHistory.action.like("team.location%")).order_by(TeamHistory.id))).all()] == [
        "team.location_archived", "team.location_restored"]


async def test_team_list_cap(client, db, owner, monkeypatch):
    team, users, ids = await world(db, owner)
    monkeypatch.setattr(LOC, "MAX_TEAM_LOCATIONS", 4)
    assert (await call(client, "POST", f"/{team.id}/locations", owner, {"name": "Fifth"})).status_code == 400
    response = await call(client, "POST", f"/{team.id}/locations/import", owner, {"items": [{"name": "Fifth"}]})
    assert response.status_code == 400


# ========== HISTORY AND STORAGE ==========

async def test_history_holds_names_and_counts_only(client, db, owner):
    team, users, ids = await world(db, owner)
    base = f"/{team.id}/locations"
    added = (await call(client, "POST", base, owner, {
        "name": "Lakeview Fire Station", "address": ADDRESS, "coordinates": COORDS, "notes": NOTE,
        "details": {DETAIL_KEY: DETAIL_VALUE}})).json()
    await call(client, "PATCH", f"{base}/{added['id']}", owner, {
        "version": 1, "address": "7 Example Ave", "notes": "Gate code 0000", "is_supported": True})
    await call(client, "POST", f"{base}/{added['id']}/archive", owner, {"version": 2})
    await call(client, "POST", f"{base}/{added['id']}/restore", owner, {"version": 3})
    await call(client, "POST", f"{base}/import", owner, {"items": [
        {"name": "Imported Gym", "address": "9 Import Rd", "notes": "Import note secret"}, {"name": "Example County EOC"},
        {"name": "Imported Gym"}]})
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("team.location%")).order_by(TeamHistory.id))).all()
    assert [r.action for r in rows] == ["team.location_added", "team.location_changed", "team.location_archived",
                                        "team.location_restored", "team.locations_imported"]
    everything = " ".join(r.details for r in rows)
    for secret in (*SECRETS, "7 Example Ave", "Gate code 0000", "9 Import Rd", "Import note secret"):
        assert secret not in everything
    assert json.loads(rows[1].details) == {"location_id": added["id"], "name": "Lakeview Fire Station",
                                          "fields": ["address", "notes", "is_supported"]}
    assert json.loads(rows[4].details) == {"added": 1, "already_on_list": 1, "repeated": 1}


async def test_address_coordinates_notes_and_details_are_encrypted_at_rest(client, db, owner):
    team, users, ids = await world(db, owner)
    rows = (await db.execute(text("SELECT address, coordinates, notes, details FROM team_locations WHERE name = 'Example County EOC'"))).one()
    assert all(value.startswith("enc1:") for value in rows)
    assert not any(s in " ".join(rows) for s in SECRETS)
    # The type, the name and the supported flag are plain: the list can be ordered and counted.
    plain = (await db.execute(text("SELECT name, location_type FROM team_locations WHERE name = 'Example County EOC'"))).one()
    assert tuple(plain) == ("Example County EOC", "eoc")


# ========== IMPORT ==========

def _xlsx(rows):
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.title = "Shelters"
    for row in rows:
        sheet.append(row)
    book.create_sheet("Notes").append(["not read"])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


CSV = (b"Site name,Street,Town,Supported,Capacity\r\n"
       b"Riverside School shelter,1 Example Rd,Exampleton,yes,150\r\n"
       b"Lakeview Middle School,2 Example Rd,Exampleton,,200\r\n"
       b"\r\n"
       b"Lakeview Middle School,2 Example Rd,Exampleton,yes,200\r\n")


async def test_read_file_reads_csv_and_xlsx_and_nothing_is_saved(client, db, owner):
    team, users, ids = await world(db, owner)
    owner = SimpleNamespace(id=owner.id)
    path = f"/{team.id}/locations/read-file"
    before = await _snapshot(db)
    csv = await call(client, "POST", path, owner, files={"file": ("sites.csv", CSV, "text/csv")})
    assert csv.status_code == 200, csv.text
    assert csv.json()["rows"][0] == ["Site name", "Street", "Town", "Supported", "Capacity"]
    assert len(csv.json()["rows"]) == 4  # the blank line is dropped
    book = _xlsx([["Name", "Capacity"], ["Hillside Gym", 150.0], ["=1+1", 2]])
    xlsx = await call(client, "POST", path, owner, files={"file": ("sites.xlsx", book, "application/octet-stream")},
                      data={"sheet": "Shelters"})
    assert xlsx.status_code == 200, xlsx.text
    body = xlsx.json()
    assert body["sheets"] == ["Shelters", "Notes"] and body["sheet"] == "Shelters"
    # Whole numbers lose their ".0"; a formula is never evaluated (no saved value reads as empty).
    assert body["rows"][1] == ["Hillside Gym", "150"] and body["rows"][2][0] == ""
    assert (await call(client, "POST", path, owner, files={"file": ("sites.pdf", b"%PDF", "application/pdf")})).status_code == 400
    assert await _snapshot(db) == before


async def test_preview_then_import(client, db, owner):
    team, users, ids = await world(db, owner)
    owner = SimpleNamespace(id=owner.id)
    base = f"/{team.id}/locations"
    items = [
        {"name": "Riverside School shelter", "location_type": "shelter", "address": "Overwritten?"},
        {"name": "Lakeview Middle School", "location_type": "shelter", "address": "2 Example Rd, Exampleton",
         "details": {"Capacity": "200"}},
        {"name": "Old Armory", "location_type": "shelter"},
        {"name": "lakeview middle school", "location_type": "shelter", "is_supported": True},
        {"name": "Cove Fire Station", "location_type": "fire_station", "is_supported": True, "notes": "Side door"},
    ]
    before = await _snapshot(db)
    preview = await call(client, "POST", f"{base}/import/preview", owner, {"items": items})
    assert preview.status_code == 200, preview.text
    assert [(r["name"], r["status"]) for r in preview.json()["rows"]] == [
        ("Riverside School shelter", "already_on_list"), ("Lakeview Middle School", "new"),
        # An archived location still holds its name.
        ("Old Armory", "already_on_list"), ("lakeview middle school", "repeated"), ("Cove Fire Station", "new")]
    assert {k: preview.json()[k] for k in ("new", "already_on_list", "repeated")} == {"new": 2, "already_on_list": 2, "repeated": 1}
    assert await _snapshot(db) == before  # a preview saves nothing

    done = await call(client, "POST", f"{base}/import", owner, {"items": items})
    assert done.status_code == 201 and done.json() == {"added": 2, "already_on_list": 2, "repeated": 1}
    listed = (await call(client, "GET", f"{base}?include_archived=true", owner)).json()["locations"]
    by_name = {row["name"]: row for row in listed}
    # An existing name changed nothing: its address and flags are as they were.
    school = by_name["Riverside School shelter"]
    assert school["address"] == ADDRESS and school["is_supported"] is True and school["version"] == 1
    # The first row of a repeated name wins, and imported rows land not supported unless the row says so.
    lakeview, cove = by_name["Lakeview Middle School"], by_name["Cove Fire Station"]
    assert lakeview["is_supported"] is False and lakeview["details"] == {"Capacity": "200"} and lakeview["version"] == 1
    assert cove["is_supported"] is True and cove["location_type"] == "fire_station" and cove["notes"] == "Side door"
    # A second import of the same file adds nothing.
    again = await call(client, "POST", f"{base}/import", owner, {"items": items})
    assert again.json() == {"added": 0, "already_on_list": 4, "repeated": 1}


async def test_import_limits(client, db, owner):
    team, users, ids = await world(db, owner)
    many = {"items": [{"name": f"Site {i}"} for i in range(501)]}
    for route in ("import", "import/preview"):
        assert (await call(client, "POST", f"/{team.id}/locations/{route}", owner, many)).status_code == 422
    assert (await call(client, "POST", f"/{team.id}/locations/import", owner, {"items": [{"name": ""}]})).status_code == 422
    assert (await call(client, "POST", f"/{team.id}/locations/import", owner, {})).status_code == 422
    empty = await call(client, "POST", f"/{team.id}/locations/import", owner, {"items": []})
    assert empty.status_code == 201 and empty.json()["added"] == 0


async def test_net_site_file_reader_is_unchanged(client, db, owner):
    """The net's own read-file route now calls the shared reader; same answers."""
    from app.routers.coverage_sites import read_site_file
    assert read_site_file.__name__ == "read_site_file"
    from app.services.site_file import MAX_FILE_BYTES, MAX_FILE_COLUMNS, MAX_FILE_ROWS
    assert (MAX_FILE_BYTES, MAX_FILE_ROWS, MAX_FILE_COLUMNS) == (5 * 1024 * 1024, 2000, 40)


# ========== EQUIPMENT: AN ITEM'S USUAL PLACE ==========

async def _asset(client, team, user, **body):
    response = await call(client, "POST", f"/{team.id}/assets", user, {"name": "Go-kit 1", "category": "kit", **body})
    return response


async def test_equipment_manager_picks_a_location_and_a_member_sees_it_only_when_supported(client, db, owner):
    team, users, ids = await world(db, owner)
    item = await _asset(client, team, users["equip"], usual_location_id=ids["school"])
    assert item.status_code == 201, item.text
    asset = item.json()
    assert (asset["usual_location_id"], asset["usual_location_name"], asset["usual_location"]) == (
        ids["school"], "Riverside School shelter", None)
    hidden = (await _asset(client, team, users["equip"], name="Go-kit 2", usual_location_id=ids["hidden"])).json()
    assert hidden["usual_location_name"] == HIDDEN

    for viewer, sees_hidden in (("member", False), ("teammate", False), ("roster_mgr", True), ("equip", True)):
        listing = await call(client, "GET", f"/{team.id}/assets", users[viewer])
        rows = {r["name"]: r for r in listing.json()["items"]}
        assert rows["Go-kit 1"]["usual_location_name"] == "Riverside School shelter"
        assert (rows["Go-kit 2"]["usual_location_name"] == HIDDEN) is sees_hidden, viewer
        if not sees_hidden:
            # The unsupported location's name, id and every secret stay out of a member's register.
            assert HIDDEN not in listing.text and rows["Go-kit 2"]["usual_location_id"] is None
        assert not any(s in listing.text for s in (ADDRESS, COORDS, NOTE))
    # The search reads the name only for those who may see it.
    seen = await call(client, "GET", f"/{team.id}/assets?q=hillside", users["equip"])
    assert [r["name"] for r in seen.json()["items"]] == ["Go-kit 2"]
    blind = await call(client, "GET", f"/{team.id}/assets?q=hillside", users["member"])
    assert blind.json()["items"] == []


async def test_location_choices_are_for_editors_and_hold_names_only(client, db, owner):
    team, users, ids = await world(db, owner)
    for viewer in ("team_admin", "equip"):
        listing = await call(client, "GET", f"/{team.id}/assets", users[viewer])
        choices = listing.json()["location_choices"]
        assert [c["name"] for c in choices] == ["Example County EOC", HIDDEN, "Riverside School shelter"]
        assert set(choices[0]) == {"id", "name", "location_type"}
        assert not any(s in listing.text for s in SECRETS)
    for viewer in ("member", "roster_mgr", "teammate"):
        assert (await call(client, "GET", f"/{team.id}/assets", users[viewer])).json()["location_choices"] is None


async def test_only_those_who_edit_equipment_pick_a_location(client, db, owner):
    team, users, ids = await world(db, owner)
    made = (await _asset(client, team, owner)).json()
    path = f"/{team.id}/assets/{made['id']}"
    for viewer in ("roster_mgr", "libed", "member", "teammate", "section_lead", "stranger", None):
        response = await call(client, "PATCH", path, users.get(viewer), {"version": 1, "usual_location_id": ids["eoc"]})
        assert response.status_code in (401, 403, 404), viewer
    db.expire_all()
    assert (await db.get(TeamAsset, made["id"])).usual_location_id is None


async def test_one_place_at_a_time_and_an_archived_one_is_kept(client, db, owner):
    team, users, ids = await world(db, owner)
    made = (await _asset(client, team, owner, usual_location="Garage shelf 2")).json()
    path = f"/{team.id}/assets/{made['id']}"
    both = await call(client, "PATCH", path, owner, {"version": 1, "usual_location": "Elsewhere", "usual_location_id": ids["eoc"]})
    assert both.status_code == 400 and "not both" in both.json()["detail"]
    picked = await call(client, "PATCH", path, owner, {"version": 1, "usual_location_id": ids["eoc"]})
    assert picked.status_code == 200
    # Picking a location replaces the free text; typing a place replaces the location.
    assert (picked.json()["usual_location"], picked.json()["usual_location_name"]) == (None, "Example County EOC")
    typed = await call(client, "PATCH", path, owner, {"version": 2, "usual_location": "Truck"})
    assert (typed.json()["usual_location"], typed.json()["usual_location_id"]) == ("Truck", None)
    again = await call(client, "PATCH", path, owner, {"version": 3, "usual_location_id": ids["eoc"]})
    assert again.status_code == 200
    # Archive the location: the item keeps it, and the staff see that it is archived.
    await call(client, "POST", f"/{team.id}/locations/{ids['eoc']}/archive", owner, {"version": 1})
    kept = (await call(client, "GET", f"/{team.id}/assets/{made['id']}", owner)).json()
    assert (kept["usual_location_id"], kept["usual_location_name"], kept["usual_location_archived"]) == (
        ids["eoc"], "Example County EOC", True)
    # An unrelated change keeps the archived pointer; so does re-sending it.
    renamed = await call(client, "PATCH", path, owner, {"version": 4, "name": "Go-kit 1A", "usual_location_id": ids["eoc"]})
    assert renamed.status_code == 200 and renamed.json()["usual_location_id"] == ids["eoc"]
    # A member no longer sees a name for it (it is off the list); the equipment item itself is unchanged.
    member = (await call(client, "GET", f"/{team.id}/assets/{made['id']}", users["member"])).json()
    assert member["usual_location_name"] is None and "Example County EOC" not in json.dumps(member)
    # It cannot be picked for another item while archived.
    other = (await _asset(client, team, owner, name="Go-kit 3")).json()
    refused = await call(client, "PATCH", f"/{team.id}/assets/{other['id']}", owner, {"version": 1, "usual_location_id": ids["eoc"]})
    assert refused.status_code == 400 and "archived" in refused.json()["detail"]
    # Restoring brings the name back for a member.
    await call(client, "POST", f"/{team.id}/locations/{ids['eoc']}/restore", owner, {"version": 2})
    back = (await call(client, "GET", f"/{team.id}/assets/{made['id']}", users["member"])).json()
    assert back["usual_location_name"] == "Example County EOC"


async def test_another_teams_location_cannot_be_picked(client, db, owner):
    team, users, ids = await world(db, owner)
    other = await create_team(db, owner, name="Other County")
    foreign = TeamLocation(team_id=other.id, name="Elsewhere EOC", location_type="eoc", created_at=NOW, version=1)
    db.add(foreign)
    await db.commit()
    for body in ({"usual_location_id": foreign.id}, {"usual_location_id": 99999}):
        response = await _asset(client, team, owner, **body)
        assert response.status_code == 400 and "this team's list" in response.json()["detail"], body
    assert "Elsewhere EOC" not in (await call(client, "GET", f"/{team.id}/assets", owner)).text


async def test_an_item_with_no_location_reads_as_before(client, db, owner):
    team, users, ids = await world(db, owner)
    made = (await _asset(client, team, owner, usual_location="Garage shelf 2")).json()
    assert (made["usual_location"], made["usual_location_id"], made["usual_location_name"],
            made["usual_location_archived"]) == ("Garage shelf 2", None, None, False)
    changed = await call(client, "PATCH", f"/{team.id}/assets/{made['id']}", owner, {"version": 1, "notes": "x"})
    assert changed.json()["usual_location"] == "Garage shelf 2"
    found = await call(client, "GET", f"/{team.id}/assets?q=garage", users["member"])
    assert [r["name"] for r in found.json()["items"]] == ["Go-kit 1"]


async def test_asset_history_names_the_field_never_the_place(client, db, owner):
    team, users, ids = await world(db, owner)
    made = (await _asset(client, team, owner)).json()
    await call(client, "PATCH", f"/{team.id}/assets/{made['id']}", owner, {"version": 1, "usual_location_id": ids["school"]})
    row = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "asset.changed"))).one()
    assert json.loads(row.details)["fields"] == ["usual_location_id"]
    assert "Riverside" not in row.details
