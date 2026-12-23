"""Review gate for the roster import's commit path (TEAM-MANAGEMENT-NOTES.md
section 10, Opus review gate 3): attempts to make an import, a re-import or
a reversal corrupt a roster. Each test is one attack; a passing test guards
the behavior it found. test_teams_import.py covers the ordinary paths and
is not repeated here.

Every request runs on a session with production's settings (autoflush off,
app/database.py), so a missing flush shows here as it would in production.

Synthetic data only: example.com addresses, 555-01xx numbers, callsigns
with a four-letter suffix.
"""
import json
import sys
from datetime import date, timedelta
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.database import get_db
from app.main import app
from app.models import (
    Team, TeamAppointment, TeamExternalKey, TeamGrant, TeamHistory, TeamImportBatch, TeamImportRow,
    TeamMemberInvite, TeamMemberProfile, TeamMembership, TeamPolicySetting, TeamUnit, TeamUnitAssignment,
)
from app.teams import access as A
from app.teams.imports.service import DRAFT_DAYS
from app.teams.retention import apply_retention
from tests.test_teams_import import (
    NOW, call, commit, csv_bytes, items, make_team, make_user, mapped, record, rows_of, upload,
)

pytestmark = pytest.mark.asyncio
NS = "Roster spreadsheet"


@pytest_asyncio.fixture()
async def client(engine):
    """The conftest client, but each request's session has production's
    settings (app/database.py::AsyncSessionLocal: autoflush off)."""
    from app.database import AsyncSessionLocal
    settings = {k: v for k, v in AsyncSessionLocal.kw.items() if k != "bind"}
    factory = sessionmaker(engine, class_=AsyncSessionLocal.class_, **settings)

    async def _override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


# ========== HELPERS ==========

async def keyed(db, team, key, **profile):
    """A record with no account, holding `key` in the default namespace."""
    stage = profile.pop("stage", "active")
    member = await record(db, team, stage=stage, **profile)
    db.add(TeamExternalKey(team_id=team.id, namespace=NS, kind="member", key=key, record_id=member.id,
                           created_at=NOW))
    await db.commit()
    return member


async def unit(db, team, name):
    row = TeamUnit(team_id=team.id, name=name, level=0, created_at=NOW)
    db.add(row)
    await db.commit()
    return row


async def profile_of(db, membership_id):
    return await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == membership_id))


async def reverse(client, team, user, batch_id, version):
    response = await call(client, "POST", f"/{team.id}/imports/{batch_id}/reverse", user, {"version": version})
    assert response.status_code == 200, response.text
    return response.json()


async def decide(client, team, user, batch_id, row_id, version, decision, match=None):
    body = {"version": version, "decision": decision}
    if match is not None:
        body["match_membership_id"] = match
    response = await call(client, "PUT", f"/{team.id}/imports/{batch_id}/rows/{row_id}", user, body)
    assert response.status_code == 200, response.text
    return response.json()["version"]


async def count(db, model, *where):
    return await db.scalar(select(func.count()).select_from(model).where(*where))


def no_mail(monkeypatch):
    """Replace every send_email the app imported; returns the list of calls."""
    sent = []

    async def fake_send(*args, **kwargs):
        sent.append(args)

    for module in list(sys.modules.values()):
        if getattr(module, "__name__", "").startswith("app.") and hasattr(module, "send_email"):
            monkeypatch.setattr(module, "send_email", fake_send)
    return sent


# ========== 1. REVERSAL AFTER LATER EDITS ==========

async def test_reversal_keeps_each_later_edit_on_updated_records(client, db):
    """One import updates seven records; after it, each gets a different
    later edit. Reversal restores what the import set and nobody touched,
    keeps each later edit, and reports `kept` only where an imported field
    itself changed since."""
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    north, south = await unit(db, team, "North"), await unit(db, team, "South")
    names = ("edit", "stage", "unit", "ended", "linked", "invited", "other")
    members = {n: await keyed(db, team, n, first_name=n.title(), stage="trainee") for n in names}
    data = csv_bytes("Key,Town,STATUS,Unit,Title",
                     *(f"{n},Gorham,Active,North,AEC" for n in names))
    batch = await mapped(client, team, owner, data, {"Key": "key", "Town": "town", "STATUS": "stage",
                                                     "Unit": "unit", "Title": "title"},
                         update_policy="update", value_maps={"stage": {"Active": {"stage": "active"}}})
    committed = await commit(client, team, owner, batch)
    assert committed["counts"] == {"rows": 7, "updated": 7}
    db.expunge_all()

    async def member(name):
        return await db.get(TeamMembership, members[name].id)

    # edit: the imported town is changed by hand.
    p = await profile_of(db, members["edit"].id)
    r = await call(client, "PATCH", f"/{team.id}/members/{p.membership_id}/profile", owner,
                   {"version": p.version, "town": "Saco"})
    assert r.status_code == 200, r.text
    # stage: the imported stage is changed by hand.
    m = await member("stage")
    r = await call(client, "PATCH", f"/{team.id}/members/{m.id}/membership", owner,
                   {"version": m.version, "stage": "reserve"})
    assert r.status_code == 200, r.text
    # unit: a second unit is added by hand beside the imported one.
    m = await member("unit")
    r = await call(client, "POST", f"/{team.id}/members/{m.id}/units", owner, {"version": m.version, "unit_id": south.id})
    assert r.status_code == 201, r.text
    # ended: the imported title is approved, then ended by hand.
    m = await member("ended")
    appointment = await db.scalar(select(TeamAppointment).where(TeamAppointment.membership_id == m.id))
    r = await call(client, "POST", f"/{team.id}/members/{m.id}/appointments/{appointment.id}/approve", owner,
                   {"version": m.version})
    assert r.status_code == 200, r.text
    r = await call(client, "POST", f"/{team.id}/members/{m.id}/appointments/{appointment.id}/end", owner,
                   {"version": r.json()["version"], "ends_on": NOW.date().isoformat()})
    assert r.status_code == 200, r.text
    # linked: an account is linked (as an approved claim does).
    linked_user = await make_user(db, "linkd")
    m = await member("linked")
    m.user_id = linked_user.id
    # invited: an invite is sent (send_invite takes no record version).
    db.add(TeamMemberInvite(membership_id=members["invited"].id, email="inv@example.com", token_hash="a" * 64,
                            sent_at=NOW, expires_at=NOW + timedelta(days=14), sent_by_id=owner.id))
    await db.commit()
    # other: a field the import never touched is edited by hand.
    p = await profile_of(db, members["other"].id)
    r = await call(client, "PATCH", f"/{team.id}/members/{p.membership_id}/profile", owner,
                   {"version": p.version, "county": "York"})
    assert r.status_code == 200, r.text

    batch_row = await db.get(TeamImportBatch, batch["id"])
    result = await reverse(client, team, owner, batch["id"], batch_row.version)
    assert result["counts"]["reversal"] == {"reversed": 4, "kept": 3}
    db.expunge_all()
    rows = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"])}

    def state(name):
        return rows[name]["outcome"], sorted(m["column"] for m in rows[name]["messages"])

    assert state("edit") == ("kept", ["Town"])
    assert state("stage") == ("kept", ["Member status"])
    assert state("ended") == ("kept", ["Title"])
    for name in ("unit", "linked", "invited", "other"):
        assert state(name) == ("reversed", []), name

    async def snapshot(name):
        m = await member(name)
        p = await profile_of(db, m.id)
        units = sorted((await db.scalars(select(TeamUnitAssignment.unit_id).where(
            TeamUnitAssignment.membership_id == m.id))).all())
        titles = [(a.title, a.ends_on is not None) for a in (await db.scalars(select(TeamAppointment).where(
            TeamAppointment.membership_id == m.id))).all()]
        return p.town, m.stage, units, titles

    # Each later edit stays; everything else the import set is back.
    assert await snapshot("edit") == ("Saco", "trainee", [], [])
    assert await snapshot("stage") == (None, "reserve", [], [])
    assert await snapshot("unit") == (None, "trainee", [south.id], [])
    assert await snapshot("ended") == (None, "trainee", [], [("AEC", True)])
    assert await snapshot("linked") == (None, "trainee", [], [])
    assert (await member("linked")).user_id == linked_user.id
    assert await snapshot("invited") == (None, "trainee", [], [])
    assert await count(db, TeamMemberInvite, TeamMemberInvite.membership_id == members["invited"].id) == 1
    assert await snapshot("other") == (None, "trainee", [], [])
    assert (await profile_of(db, members["other"].id)).county == "York"
    assert north.id  # the imported unit is gone from every record above that was reversed


async def test_reversal_keeps_created_records_that_were_used_since(client, db):
    """A record the import created is removed only when nothing happened to
    it: an account, an invite, an ended title, a hand-added unit or a stage
    change each keep it, whole, with its key."""
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    south = await unit(db, team, "South")
    await unit(db, team, "North")
    names = ("clean", "linked", "invited", "ended", "unit", "stage")
    data = csv_bytes("Key,First,Title,Unit", *(f"{n},{n.title()},AEC,North" for n in names))
    batch = await mapped(client, team, owner, data, {"Key": "key", "First": "first_name", "Title": "title",
                                                     "Unit": "unit"})
    committed = await commit(client, team, owner, batch)
    assert committed["counts"] == {"rows": 6, "created": 6}
    ids = dict((await db.execute(select(TeamExternalKey.key, TeamExternalKey.record_id))).all())
    db.expunge_all()

    linked_user = await make_user(db, "linkd")
    (await db.get(TeamMembership, ids["linked"])).user_id = linked_user.id
    db.add(TeamMemberInvite(membership_id=ids["invited"], email="inv@example.com", token_hash="b" * 64,
                            sent_at=NOW, expires_at=NOW + timedelta(days=14), sent_by_id=owner.id))
    await db.commit()
    m = await db.get(TeamMembership, ids["ended"])
    appointment = await db.scalar(select(TeamAppointment).where(TeamAppointment.membership_id == m.id))
    r = await call(client, "POST", f"/{team.id}/members/{m.id}/appointments/{appointment.id}/approve", owner,
                   {"version": m.version})
    assert r.status_code == 200, r.text
    r = await call(client, "POST", f"/{team.id}/members/{m.id}/appointments/{appointment.id}/end", owner,
                   {"version": r.json()["version"], "ends_on": NOW.date().isoformat()})
    assert r.status_code == 200, r.text
    m = await db.get(TeamMembership, ids["unit"])
    r = await call(client, "POST", f"/{team.id}/members/{m.id}/units", owner, {"version": m.version, "unit_id": south.id})
    assert r.status_code == 201, r.text
    m = await db.get(TeamMembership, ids["stage"])
    r = await call(client, "PATCH", f"/{team.id}/members/{m.id}/membership", owner,
                   {"version": m.version, "stage": "trainee"})
    assert r.status_code == 200, r.text

    db.expunge_all()
    result = await reverse(client, team, owner, batch["id"], (await db.get(TeamImportBatch, batch["id"])).version)
    assert result["counts"]["reversal"] == {"reversed": 1, "kept": 5}
    db.expunge_all()
    assert await db.get(TeamMembership, ids["clean"]) is None
    for name in names[1:]:
        assert await db.get(TeamMembership, ids[name]) is not None, name
        assert await db.scalar(select(TeamExternalKey.key).where(TeamExternalKey.record_id == ids[name])) == name
    assert (await db.get(TeamMembership, ids["linked"])).user_id == linked_user.id
    assert await count(db, TeamMemberInvite, TeamMemberInvite.membership_id == ids["invited"]) == 1
    kept = {r["key_value"]: r["outcome"] for r in await rows_of(client, team, owner, batch["id"])}
    assert kept == {"clean": "reversed", **{n: "kept" for n in names[1:]}}


async def two_imports(client, db):
    """Import A sets town and cell on one record; import B then changes the
    town. Returns (team, owner, member id, batch A, batch B)."""
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    member = await keyed(db, team, "r", first_name="Rae")
    columns = {"Key": "key", "Town": "town", "Cell": "phone_cell"}
    a = await mapped(client, team, owner, csv_bytes("Key,Town,Cell", "r,Gorham,555-0101"), columns,
                     update_policy="update")
    a = await commit(client, team, owner, a)
    b = await mapped(client, team, owner, csv_bytes("Key,Town,Cell", "r,Saco,"), columns, update_policy="update")
    b = await commit(client, team, owner, b)
    assert (a["counts"], b["counts"]) == ({"rows": 1, "updated": 1}, {"rows": 1, "updated": 1})
    return team, owner, member.id, a, b


async def test_reversing_the_newer_import_first_then_the_older(client, db):
    team, owner, member_id, a, b = await two_imports(client, db)
    await reverse(client, team, owner, b["id"], b["version"])
    db.expunge_all()
    assert ((await profile_of(db, member_id)).town, (await profile_of(db, member_id)).phone_cell) == ("Gorham", "555-0101")
    result = await reverse(client, team, owner, a["id"], a["version"])
    assert result["counts"]["reversal"] == {"reversed": 1, "kept": 0}
    db.expunge_all()
    p = await profile_of(db, member_id)
    assert (p.town, p.phone_cell) == (None, None)


async def test_reversing_the_older_import_is_refused_while_a_newer_one_stands(client, db):
    """Decided 2026-12-09: reversing an older import while a newer committed
    one changed any of the same records is refused, naming the newer import
    by file name and day only. Reversing the newer first, then the older,
    leaves the record as it was before both."""
    team, owner, member_id, a, b = await two_imports(client, db)
    response = await call(client, "POST", f"/{team.id}/imports/{a['id']}/reverse", owner, {"version": a["version"]})
    assert response.status_code == 409
    day = (await db.get(TeamImportBatch, b["id"])).committed_at.date().isoformat()
    assert response.json()["detail"] == (
        f"A newer import changed some of these records. Reverse it first: roster.csv, imported {day} (UTC).")
    db.expunge_all()
    p = await profile_of(db, member_id)
    assert (p.town, p.phone_cell) == ("Saco", "555-0101")
    assert (await db.get(TeamImportBatch, a["id"])).status == "committed"
    # Newer first, then older: both go through.
    await reverse(client, team, owner, b["id"], b["version"])
    result = await reverse(client, team, owner, a["id"], a["version"])
    assert result["counts"]["reversal"] == {"reversed": 1, "kept": 0}
    db.expunge_all()
    p = await profile_of(db, member_id)
    assert (p.town, p.phone_cell) == (None, None)


async def test_the_newer_import_check_counts_only_what_still_stands_on_the_same_records(client, db):
    owner = await make_user(db, "owner")
    owner.timezone = "America/Denver"  # the message's day is in the reverser's own zone
    await db.commit()
    team = await make_team(db, owner)
    first = await keyed(db, team, "a", first_name="Ada")
    await keyed(db, team, "b", first_name="Bea")
    columns = {"Key": "key", "Town": "town"}
    older = await commit(client, team, owner, await mapped(client, team, owner, csv_bytes("Key,Town", "a,Gorham"), columns))
    # A newer import of another record, and a newer one whose only row for
    # the same record changed nothing, do not hold the older one back.
    await commit(client, team, owner, await mapped(client, team, owner, csv_bytes("Key,Town", "b,Saco"), columns))
    same = await commit(client, team, owner, await mapped(client, team, owner, csv_bytes("Key,Town", "a,Gorham"), columns))
    assert same["counts"] == {"rows": 1, "unchanged": 1}
    # A newer import that changed the record and was then reversed does not either.
    newer = await commit(client, team, owner, await mapped(client, team, owner, csv_bytes("Key,Cell", "a,555-0101"),
                                                           {"Key": "key", "Cell": "phone_cell"}))
    response = await call(client, "POST", f"/{team.id}/imports/{older['id']}/reverse", owner, {"version": older["version"]})
    committed = (await db.get(TeamImportBatch, newer["id"])).committed_at
    day = committed.astimezone(ZoneInfo("America/Denver")).date().isoformat()
    assert response.status_code == 409
    assert response.json()["detail"] == (
        f"A newer import changed some of these records. Reverse it first: roster.csv, imported {day}.")
    await reverse(client, team, owner, newer["id"], newer["version"])
    result = await reverse(client, team, owner, older["id"], older["version"])
    assert result["counts"]["reversal"] == {"reversed": 1, "kept": 0}
    db.expunge_all()
    assert (await profile_of(db, first.id)).town is None


async def test_reversing_the_newer_import_then_the_older_keeps_a_record_both_touched(client, db):
    """A created a record and B updated it. A is refused until B is reversed;
    then A keeps the record, since B's reversal moved its version (accepted
    2026-12-09: the conservative result)."""
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    columns = {"Key": "key", "First": "first_name", "Town": "town"}
    a = await commit(client, team, owner, await mapped(client, team, owner, csv_bytes("Key,First,Town", "n,Ned,"),
                                                       columns))
    b = await commit(client, team, owner, await mapped(client, team, owner, csv_bytes("Key,First,Town", "n,Ned,Saco"),
                                                       columns))
    assert (a["counts"], b["counts"]) == ({"rows": 1, "created": 1}, {"rows": 1, "updated": 1})
    response = await call(client, "POST", f"/{team.id}/imports/{a['id']}/reverse", owner, {"version": a["version"]})
    assert response.status_code == 409
    await reverse(client, team, owner, b["id"], b["version"])
    result = await reverse(client, team, owner, a["id"], a["version"])
    assert result["counts"]["reversal"] == {"reversed": 0, "kept": 1}
    db.expunge_all()
    member_id = await db.scalar(select(TeamExternalKey.record_id).where(TeamExternalKey.key == "n"))
    assert (await profile_of(db, member_id)).town is None


# ========== 2. RE-IMPORT IDEMPOTENCY ==========

ORIGINAL = ('Key,First,Last,Call,Cell,Street,Skills',
            '007,Ada,Doe,KC1ADAA,555-0101,"1 Elm Street, Apt 2","Line one\nline two"',
            '7,Bea,Roe,KC1BEAA,555-0102,,"Says ""hi"""')
GATE_COLUMNS = {"Key": "key", "First": "first_name", "Last": "last_name", "Call": "callsign", "Cell": "phone_cell",
                "Street": "address", "Skills": "skills"}


async def test_reimport_variants_are_all_unchanged(client, db):
    """"007" and "7" are two keys. The same file again, as LF, with a BOM,
    with columns reordered, and with spaces around cells: every row is
    unchanged and nothing is written."""
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    first = await commit(client, team, owner, await mapped(client, team, owner, csv_bytes(*ORIGINAL), GATE_COLUMNS))
    assert first["counts"] == {"rows": 2, "created": 2}
    keys = dict((await db.execute(select(TeamExternalKey.key, TeamExternalKey.record_id))).all())
    assert set(keys) == {"007", "7"} and keys["007"] != keys["7"]
    ada = await profile_of(db, keys["007"])
    assert (ada.address, ada.skills) == ("1 Elm Street, Apt 2", "Line one\nline two")

    reordered = ('Skills,Street,Cell,Call,Last,First,Key',
                 '"Line one\nline two","1 Elm Street, Apt 2",555-0101,KC1ADAA,Doe,Ada,007',
                 '"Says ""hi""",,555-0102,KC1BEAA,Roe,Bea,7')
    spaced = ('  Key  , First,Last,Call,Cell,Street,Skills',
              ' 007 ,Ada  , Doe,KC1ADAA ,555-0101,"1 Elm Street, Apt 2" ,"Line one\nline two"',
              '7, Bea,Roe,KC1BEAA,555-0102,,"Says ""hi"""')
    variants = (
        (csv_bytes(*ORIGINAL, newline="\n"), GATE_COLUMNS),
        (csv_bytes(*ORIGINAL, bom=True), GATE_COLUMNS),
        (csv_bytes(*reordered), GATE_COLUMNS),
    )
    for data, columns in variants:
        for policy in ("fill_blanks", "update"):
            history = await count(db, TeamHistory)
            batch = await mapped(client, team, owner, data, columns, update_policy=policy)
            assert batch["counts"] == {"rows": 2, "unchanged": 2}, batch["counts"]
            result = await commit(client, team, owner, batch)
            assert result["counts"] == {"rows": 2, "unchanged": 2}
            # One history row: the import itself. No record was touched.
            assert await count(db, TeamHistory) == history + 1
    # Headings are stripped too, so "  Key  " is the heading "Key".
    response = await upload(client, team, owner, csv_bytes(*spaced))
    assert response.json()["headers"][:2] == ["Key", "First"]
    batch = await mapped(client, team, owner, csv_bytes(*spaced), GATE_COLUMNS, update_policy="update")
    assert batch["counts"] == {"rows": 2, "unchanged": 2}, batch["counts"]
    db.expunge_all()
    assert await count(db, TeamMembership, TeamMembership.team_id == team.id) == 3  # the owner and two
    ada = await profile_of(db, keys["007"])
    assert ada.version == 1 and ada.first_name == "Ada"
    assert await count(db, TeamExternalKey) == 2


async def test_leading_zeros_are_a_different_key_and_go_to_review(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    await commit(client, team, owner, await mapped(client, team, owner, csv_bytes(*ORIGINAL[:2]), GATE_COLUMNS))
    batch = await mapped(client, team, owner, csv_bytes(ORIGINAL[0], ORIGINAL[1].replace("007,", "07,", 1)),
                         GATE_COLUMNS)
    (row,) = await rows_of(client, team, owner, batch["id"])
    # "07" names no record; the same callsign makes it a suggestion only.
    assert row["outcome"] == "review" and row["key_value"] == "07"
    # Accepting it for the "007" record is refused: that record has its key.
    version = await decide(client, team, owner, batch["id"], row["id"], batch["version"], "accept",
                           row["match_membership_id"])
    (row,) = await rows_of(client, team, owner, batch["id"])
    assert row["outcome"] == "error"
    assert row["messages"] == [{"column": "Key", "text": "This record already has a different key in this namespace."}]
    result = await commit(client, team, owner, {"id": batch["id"], "version": version})
    assert result["counts"] == {"rows": 1, "error": 1}


async def test_reimport_without_a_key_column_never_duplicates_silently(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    data = csv_bytes("First,Last,Call,Email,Cell",
                     "Ada,Doe,KC1ADAA,,555-0101",   # a callsign
                     "Bea,Roe,,bea@example.com,",    # an email
                     "Cal,Poe,,,555-0103",           # a full name only
                     "Dee,,,,555-0104",              # one name only
                     ",Eve,,,555-0105")              # one name only
    columns = {"First": "first_name", "Last": "last_name", "Call": "callsign", "Email": "email", "Cell": "phone_cell"}
    first = await commit(client, team, owner, await mapped(client, team, owner, data, columns))
    assert first["counts"] == {"rows": 5, "created": 5}
    batch = await mapped(client, team, owner, data, columns)
    rows = {r["row_number"]: r for r in await rows_of(client, team, owner, batch["id"])}
    # Every row is offered its record to match, and none is applied undecided.
    assert {n: r["outcome"] for n, r in rows.items()} == {2: "review", 3: "review", 4: "review", 5: "review",
                                                         6: "review"}
    assert all(len(r["suggestions"]) == 1 for r in rows.values())
    result = await commit(client, team, owner, batch)
    assert result["counts"] == {"rows": 5, "review": 5} and result["reconciled"]
    assert await count(db, TeamMembership, TeamMembership.team_id == team.id) == 6


# ========== 3. PARTIAL BATCHES ==========

async def test_partial_batch_with_a_refusal_part_way_through_one_row(client, db):
    """created, updated, unchanged, skipped, error, undecided review, and the
    last administrator's row (town then stage) refused: only that row is
    untouched, and the totals add up."""
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    mine = await db.scalar(select(TeamMembership).where(TeamMembership.user_id == owner.id))
    db.add(TeamExternalKey(team_id=team.id, namespace=NS, kind="member", key="me", record_id=mine.id, created_at=NOW))
    await db.commit()
    upd = await keyed(db, team, "u", first_name="Uma")
    same = await keyed(db, team, "s", first_name="Sid", town="Saco")
    twin = await record(db, team, first_name="Rex", last_name="Ray", callsign="KC1REXX")
    data = csv_bytes("Key,First,Last,Call,Town,STATUS,Left",
                     "me,,,,Gorham,Gone,2026-01-02",   # refused: the team's last administrator
                     "n,Nia,,,Gorham,,",               # created
                     "u,,,,Gorham,,",                  # updated
                     "s,,,,Saco,,",                    # unchanged
                     "k,Kip,,,Gorham,,",               # skipped
                     "e,,,,Gorham,,",                  # error: a new record with no name
                     "r,Rex,Ray,KC1REXX,Gorham,,")      # review, left undecided
    columns = {"Key": "key", "First": "first_name", "Last": "last_name", "Call": "callsign", "Town": "town",
               "STATUS": "stage", "Left": "historical_on"}
    batch = await mapped(client, team, owner, data, columns, update_policy="update",
                         value_maps={"stage": {"Gone": {"stage": "historical", "historical_disposition": "left"}}})
    rows = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert {k: r["outcome"] for k, r in rows.items()} == {
        "me": "update", "n": "create", "u": "update", "s": "unchanged", "k": "create", "e": "error", "r": "review"}
    assert rows["r"]["match_membership_id"] == twin.id
    version = await decide(client, team, owner, batch["id"], rows["k"]["id"], batch["version"], "skip")
    result = await commit(client, team, owner, {"id": batch["id"], "version": version})
    assert result["counts"] == {"rows": 7, "conflict": 1, "created": 1, "updated": 1, "unchanged": 1, "skipped": 1,
                                "error": 1, "review": 1}
    assert result["reconciled"]
    db.expunge_all()
    mine = await db.get(TeamMembership, mine.id)
    assert mine.stage == "active" and (await profile_of(db, mine.id)).town is None
    assert (await profile_of(db, upd.id)).town == "Gorham"
    assert (await profile_of(db, twin.id)).town is None
    assert await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.first_name == "Kip")) is None
    assert await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.first_name == "Nia")) is not None
    keys = set((await db.scalars(select(TeamExternalKey.key))).all())
    assert keys == {"me", "u", "s", "n"}  # no key for a row that did not apply
    conflict = await rows_of(client, team, owner, batch["id"], outcome="conflict")
    assert conflict[0]["key_value"] == "me" and "administrator" in conflict[0]["messages"][0]["text"]


# ========== 4. CONCURRENT EDITS ==========

async def test_membership_only_edit_after_preview_is_a_conflict(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    north = await unit(db, team, "North")
    stage_edit = await keyed(db, team, "a", first_name="Ada")
    unit_edit = await keyed(db, team, "b", first_name="Bea")
    batch = await mapped(client, team, owner, csv_bytes("Key,Town", "a,Gorham", "b,Gorham"),
                         {"Key": "key", "Town": "town"})
    m = await db.get(TeamMembership, stage_edit.id)
    r = await call(client, "PATCH", f"/{team.id}/members/{m.id}/membership", owner, {"version": m.version, "stage": "reserve"})
    assert r.status_code == 200, r.text
    m = await db.get(TeamMembership, unit_edit.id)
    r = await call(client, "POST", f"/{team.id}/members/{m.id}/units", owner, {"version": m.version, "unit_id": north.id})
    assert r.status_code == 201, r.text
    result = await commit(client, team, owner, batch)
    assert result["counts"] == {"rows": 2, "conflict": 2}
    db.expunge_all()
    assert (await profile_of(db, stage_edit.id)).town is None and (await profile_of(db, unit_edit.id)).town is None


async def test_a_batch_commits_once(client, db):
    from app.teams.imports import rows as R
    from app.teams.imports import service as I

    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    batch = await mapped(client, team, owner, csv_bytes("Key,First", "n,Nia"), {"Key": "key", "First": "first_name"})
    # Two requests with the same version: the second is refused.
    await commit(client, team, owner, batch)
    again = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/commit", owner, {"version": batch["version"]})
    assert again.status_code == 409
    # The service itself refuses a committed batch, whatever version it is given.
    db.expunge_all()
    team_row = await db.get(Team, team.id)
    stored = await db.get(TeamImportBatch, batch["id"])
    access = await A.load_team_access(db, team_row, owner)
    state = await R.load_state(db, team.id, NS, access)
    with pytest.raises(Exception) as refused:
        await I.commit_batch(db, team_row, stored, stored.version, state, owner)
    assert getattr(refused.value, "status_code", None) == 409
    await db.rollback()
    assert await count(db, TeamMemberProfile, TeamMemberProfile.first_name == "Nia") == 1
    # A reverse sent with the draft's version, racing the commit, is refused.
    late = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/reverse", owner, {"version": batch["version"]})
    assert late.status_code == 409
    # A reverse of a draft is refused, and so is a commit after a reverse.
    draft = await mapped(client, team, owner, csv_bytes("Key,First", "m,Mo"), {"Key": "key", "First": "first_name"})
    early = await call(client, "POST", f"/{team.id}/imports/{draft['id']}/reverse", owner, {"version": draft["version"]})
    assert early.status_code == 409
    done = await commit(client, team, owner, draft)
    await reverse(client, team, owner, draft["id"], done["version"])
    db.expunge_all()
    reversed_version = (await db.get(TeamImportBatch, draft["id"])).version
    after = await call(client, "POST", f"/{team.id}/imports/{draft['id']}/commit", owner, {"version": reversed_version})
    assert after.status_code == 409
    assert await count(db, TeamMemberProfile, TeamMemberProfile.first_name == "Mo") == 0


# ========== 5. BLANK MEANS UNKNOWN ==========

EVERY_COLUMN = {
    "Key": "key", "First": "first_name", "Last": "last_name", "Call": "callsign", "GMRS": "gmrs_callsign",
    "Num": "unit_number", "Email": "email", "Cell": "phone_cell", "Home": "phone_home", "Text": "ok_to_text",
    "Phone": "ok_to_call", "Street": "address", "Town": "town", "County": "county", "STATUS": "stage",
    "Disp": "historical_disposition", "Left": "historical_on", "Joined": "joined_on", "Deploy": "deployment",
    "Part": "participation", "Skills": "skills", "Other": "other_memberships", "BG": "background_check",
    "BG on": "background_check_on", "Unit": "unit", "Title": "title", "Note": "staff_note",
}


async def full_record(db, team, key):
    member = await keyed(db, team, key, first_name="Ada", last_name="Doe", callsign="KC1ADAA",
                         gmrs_callsign="WRAB123", email="ada@example.com", phone_cell="555-0101",
                         phone_home="555-0102", ok_to_text=True, ok_to_call=False, address="1 Elm Street",
                         town="Gorham", county="Cumberland", deployment="willing", participation='["home"]',
                         skills="First aid", other_memberships="CERT", background_check="approved",
                         background_check_on=date(2024, 1, 2), staff_note="Note")
    member.joined_on = date(2020, 1, 2)
    member.unit_number = 401
    await db.commit()
    return member


async def test_blank_cells_change_nothing_under_either_policy(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    north = await unit(db, team, "North")
    member = await full_record(db, team, "a")
    db.add(TeamUnitAssignment(membership_id=member.id, unit_id=north.id, created_at=NOW))
    db.add(TeamAppointment(membership_id=member.id, title="AEC", created_at=NOW))
    await db.commit()
    before = await profile_of(db, member.id)
    before = {c.name: getattr(before, c.name) for c in TeamMemberProfile.__table__.columns}
    header = ",".join(EVERY_COLUMN)
    blank = "a" + "," * (len(EVERY_COLUMN) - 1)
    spaces = "a" + ",  " * (len(EVERY_COLUMN) - 1)
    for policy in ("fill_blanks", "update"):
        for data in (csv_bytes(header, blank), csv_bytes(header, spaces)):
            batch = await mapped(client, team, owner, data, EVERY_COLUMN, update_policy=policy)
            (row,) = await rows_of(client, team, owner, batch["id"])
            assert row["outcome"] == "unchanged" and row["items"] == [], row
            assert (await commit(client, team, owner, batch))["counts"] == {"rows": 1, "unchanged": 1}
    # A value mapped to "blank" is unknown too.
    data = csv_bytes("Key,STATUS,Text,Deploy,Unit,Part", "a,??,maybe,dunno,Nowhere,huh")
    batch = await mapped(client, team, owner, data,
                         {"Key": "key", "STATUS": "stage", "Text": "ok_to_text", "Deploy": "deployment",
                          "Unit": "unit", "Part": "participation"}, update_policy="update",
                         value_maps={"stage": {"??": None}, "ok_to_text": {"maybe": None},
                                     "deployment": {"dunno": None}, "unit": {"Nowhere": None},
                                     "participation": {"huh": None}})
    (row,) = await rows_of(client, team, owner, batch["id"])
    assert row["outcome"] == "unchanged" and row["items"] == [], row
    await commit(client, team, owner, batch)
    db.expunge_all()
    after = await profile_of(db, member.id)
    assert {c.name: getattr(after, c.name) for c in TeamMemberProfile.__table__.columns} == before
    m = await db.get(TeamMembership, member.id)
    assert (m.stage, m.joined_on, m.unit_number, m.version) == ("active", date(2020, 1, 2), 401, 1)
    assert await count(db, TeamUnitAssignment, TeamUnitAssignment.membership_id == member.id) == 1
    assert await count(db, TeamAppointment, TeamAppointment.membership_id == member.id) == 1


async def test_a_cell_that_says_unknown_never_erases_a_known_value(client, db):
    """"Unknown" in a deployment or background check column reads as the
    choice "unknown", which a record holds when nothing is known. Under the
    update policy it must not replace a known answer."""
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    known = await keyed(db, team, "k", first_name="Kim", deployment="willing", background_check="not_started")
    blank = await keyed(db, team, "b", first_name="Bo")
    data = csv_bytes("Key,Deploy,BG", "k,Unknown,unknown", "b,Unknown,Unknown")
    columns = {"Key": "key", "Deploy": "deployment", "BG": "background_check"}
    for policy in ("fill_blanks", "update"):
        batch = await mapped(client, team, owner, data, columns, update_policy=policy)
        rows = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"])}
        assert rows["k"]["outcome"] == "unchanged", rows["k"]
        assert rows["b"]["outcome"] == "unchanged", rows["b"]
        await commit(client, team, owner, batch)
    db.expunge_all()
    p = await profile_of(db, known.id)
    assert (p.deployment, p.background_check, p.version) == ("willing", "not_started", 1)
    p = await profile_of(db, blank.id)
    assert (p.deployment, p.background_check, p.version) == ("unknown", "unknown", 1)


async def test_yes_no_blank_is_not_no(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    yes = await keyed(db, team, "y", first_name="Yan", ok_to_text=True)
    unanswered = await keyed(db, team, "u", first_name="Uli")
    data = csv_bytes("Key,First,Text", "y,,No", "u,,", "n,Nan,")
    columns = {"Key": "key", "First": "first_name", "Text": "ok_to_text"}
    batch = await mapped(client, team, owner, data, columns)
    rows = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert items(rows["y"])["ok_to_text"] == {"field": "ok_to_text", "label": "OK to text", "current": True,
                                              "new": False, "action": "change", "applied": False}
    assert rows["u"]["outcome"] == "unchanged" and "ok_to_text" not in items(rows["n"])
    await commit(client, team, owner, batch)
    db.expunge_all()
    assert (await profile_of(db, yes.id)).ok_to_text is True
    assert (await profile_of(db, unanswered.id)).ok_to_text is None
    created = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.first_name == "Nan"))
    assert (created.ok_to_text, created.ok_to_call) == (None, None)
    batch = await mapped(client, team, owner, csv_bytes("Key,Text", "y,No", "u,"), {"Key": "key", "Text": "ok_to_text"},
                         update_policy="update")
    await commit(client, team, owner, batch)
    db.expunge_all()
    assert (await profile_of(db, yes.id)).ok_to_text is False
    assert (await profile_of(db, unanswered.id)).ok_to_text is None


# ========== 6. AUTHORITY ==========

async def test_imported_titles_and_emails_confer_nothing(client, db, monkeypatch):
    sent = no_mail(monkeypatch)
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    holder = await make_user(db, "holdr")
    existing = await record(db, team, user=holder)
    db.add(TeamExternalKey(team_id=team.id, namespace=NS, kind="member", key="h", record_id=existing.id, created_at=NOW))
    await db.commit()
    # An account already exists for this address; the import must not link it.
    stranger = await make_user(db, "strgr")
    team_row = await db.get(Team, team.id)
    before = (await A.load_team_access(db, team_row, holder), await A.load_team_access(db, team_row, stranger))
    data = csv_bytes("Key,First,Email,Title,STATUS",
                     "h,,,Team administrator,",
                     f"s,Sam,{stranger.email},Emergency Coordinator,Active")
    batch = await mapped(client, team, owner, data, {"Key": "key", "First": "first_name", "Email": "email",
                                                     "Title": "title", "STATUS": "stage"},
                         value_maps={"stage": {"Active": {"stage": "active"}}})
    assert (await commit(client, team, owner, batch))["counts"] == {"rows": 2, "updated": 1, "created": 1}
    db.expunge_all()
    assert sent == []
    team_row = await db.get(Team, team.id)
    after = (await A.load_team_access(db, team_row, holder), await A.load_team_access(db, team_row, stranger))
    assert after == before and not after[0].is_team_admin and not A.may_import(after[0])
    sam = await db.scalar(select(TeamMembership).join(TeamMemberProfile).where(TeamMemberProfile.first_name == "Sam"))
    assert sam.user_id is None and (await profile_of(db, sam.id)).email_mode == "own"
    assert await count(db, TeamMemberInvite) == 0
    assert await count(db, TeamGrant, TeamGrant.membership_id.in_([existing.id, sam.id])) == 0
    # The title holder still cannot import.
    assert (await upload(client, team, holder, csv_bytes("First", "X"))).status_code == 403


async def test_commit_rechecks_who_may_import(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    north = await unit(db, team, "North")
    manager_user, scoped_user = await make_user(db, "mgr"), await make_user(db, "scope")
    manager = await record(db, team, user=manager_user)
    scoped = await record(db, team, user=scoped_user)
    grant = TeamGrant(membership_id=manager.id, kind="roster_manager", granted_at=NOW)
    db.add_all([grant, TeamGrant(membership_id=scoped.id, kind="roster_manager", unit_id=north.id, granted_at=NOW)])
    await db.commit()
    columns = {"Key": "key", "First": "first_name"}
    batch = await mapped(client, team, manager_user, csv_bytes("Key,First", "n,Nia"), columns)
    # A unit-scoped manager cannot commit someone else's batch.
    r = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/commit", scoped_user, {"version": batch["version"]})
    assert r.status_code == 403
    # The whole-team grant is revoked between preview and commit.
    grant.revoked_at = NOW
    await db.commit()
    r = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/commit", manager_user, {"version": batch["version"]})
    assert r.status_code == 403
    # The team is archived between preview and commit: even its administrator is refused.
    batch = await mapped(client, team, owner, csv_bytes("Key,First", "m,Mo"), columns)
    team_row = await db.get(Team, team.id)
    team_row.archived_at = NOW
    await db.commit()
    r = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/commit", owner, {"version": batch["version"]})
    assert r.status_code == 403
    db.expunge_all()
    assert await count(db, TeamImportBatch, TeamImportBatch.status != "draft") == 0
    assert await count(db, TeamMemberProfile, TeamMemberProfile.first_name.in_(["Nia", "Mo"])) == 0


# ========== 7. UNSAFE CONTENT ==========

async def test_corrections_file_round_trips_values_that_look_like_formulas(client, db):
    """A rejected row goes out in the corrections file, spreadsheet-safe
    ("'+1 ..."), is fixed and comes back in: its values are what the
    original file held, not the protected spelling."""
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    data = csv_bytes("Key,First,Cell,Town,Email",
                     "-5,Ada,+1 207 555 0101,=Gorham,not-an-email",
                     "6,<b>Bea</b>,555-0102,<script>x</script>,")
    columns = {"Key": "key", "First": "first_name", "Cell": "phone_cell", "Town": "town", "Email": "email"}
    batch = await mapped(client, team, owner, data, columns)
    result = await commit(client, team, owner, batch)
    assert result["counts"] == {"rows": 2, "error": 1, "created": 1}
    # HTML is text: stored as written, never interpreted here.
    bea = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.phone_cell == "555-0102"))
    assert (bea.first_name, bea.town) == ("<b>Bea</b>", "<script>x</script>")

    response = await call(client, "GET", f"/{team.id}/imports/{batch['id']}/corrections.csv", owner)
    lines = response.content.decode("utf-8-sig").splitlines()
    assert lines[1] == ("Email: Enter an email address of up to 255 characters.,'-5,Ada,'+1 207 555 0101,"
                        "'=Gorham,not-an-email")
    fixed = response.content.decode("utf-8-sig").replace("not-an-email", "ada@example.com").encode("utf-8-sig")
    again = await mapped(client, team, owner, fixed, {**columns, "Problem": "ignore"})
    (row,) = await rows_of(client, team, owner, again["id"])
    assert row["outcome"] == "create" and row["key_value"] == "-5", row
    await commit(client, team, owner, again)
    db.expunge_all()
    ada = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.first_name == "Ada"))
    assert (ada.phone_cell, ada.town, ada.email) == ("+1 207 555 0101", "=Gorham", "ada@example.com")


async def test_reference_keys_round_trip_every_protected_key(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    keys = {"=A1": "Ada", "+7": "Bea", "@x": "Cal", "-0": "Dee", "'plain": "Eve"}
    for key, first in keys.items():
        await keyed(db, team, key, first_name=first)
    exported = await call(client, "GET", f"/{team.id}/imports/reference-keys.csv", owner, params={"namespace": NS})
    lines = exported.content.decode("utf-8-sig").splitlines()
    for key in ("=A1", "+7", "@x", "-0"):
        assert f"'{key}," + keys[key] in "\n".join(lines)
    body = exported.content.decode("utf-8-sig").replace("Unit number", "Num").encode("utf-8-sig")
    batch = await mapped(client, team, owner, body, {"Key": "key", "First name": "first_name", "Last name": "last_name",
                                                     "Callsign": "callsign", "Num": "unit_number"})
    rows = await rows_of(client, team, owner, batch["id"])
    # The owner's own record has no key, so it is a new row; every keyed record matches itself.
    by_key = {r["key_value"]: r for r in rows if r["key_value"]}
    assert set(by_key) == set(keys)
    assert all(r["outcome"] == "unchanged" for r in by_key.values()), by_key


async def test_file_limits_and_template_markers(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    for marker in ("members v9", "members", "members v1 extra"):
        r = await upload(client, team, owner, csv_bytes(f"# ectlogger-teams-template {marker}", "First", "Ada"))
        assert r.status_code == 422, marker
    r = await upload(client, team, owner, "First\r\nAda\r\n".encode("utf-16"))
    assert r.status_code == 422
    # The 2,000-character limit holds for a heading as for any other cell.
    r = await upload(client, team, owner, csv_bytes("H" * 2001 + ",First", "x,Ada"))
    assert r.status_code == 422 and r.json()["detail"] == "A heading is longer than 2,000 characters."
    r = await upload(client, team, owner, csv_bytes("First,Last", 'Ada,"unclosed'))
    assert r.status_code in (201, 422)
    # A data row wider than the header is an error naming no value.
    batch = await mapped(client, team, owner, csv_bytes("First", "Ada,555-0101"), {"First": "first_name"})
    (row,) = await rows_of(client, team, owner, batch["id"])
    assert row["outcome"] == "error"
    assert row["messages"] == [{"column": "", "text": "This row has more cells than the header row."}]


# ========== 8. AMBIGUOUS DATES ==========

async def test_dates_are_read_only_as_the_importer_said(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    cells = {"a": "03/04/2025", "b": "3/4/25", "c": "2025-02-30", "d": "02/30/2025", "e": "2025-03-04 10:00",
             "f": "2025-03-04T10:00:00", "g": "25-03-04", "h": "2024-02-29", "i": "4 March 2025"}
    data = csv_bytes("Key,First,Joined", *(f"{k},N{k},{v}" for k, v in cells.items()))
    columns = {"Key": "key", "First": "first_name", "Joined": "joined_on"}
    expected = {
        "YYYY-MM-DD": {"h": "2024-02-29"},
        "M/D/YYYY": {"a": "2025-03-04", "h": "2024-02-29"},
        "D/M/YYYY": {"a": "2025-04-03", "h": "2024-02-29"},
    }
    for date_format, good in expected.items():
        batch = await mapped(client, team, owner, data, columns, date_format=date_format)
        rows = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"])}
        for key in cells:
            if key in good:
                assert items(rows[key])["joined_on"]["new"] == good[key], (date_format, key)
            else:
                assert rows[key]["outcome"] == "error", (date_format, key, rows[key])
                assert rows[key]["messages"][0]["column"] == "Joined"


# ========== 9. RETENTION ==========

async def test_draft_purge_never_touches_a_committed_or_reversed_batch(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    columns = {"Key": "key", "First": "first_name"}
    done = await commit(client, team, owner, await mapped(client, team, owner, csv_bytes("Key,First", "a,Ada"), columns))
    undone = await commit(client, team, owner, await mapped(client, team, owner, csv_bytes("Key,First", "b,Bea"), columns))
    undone = await reverse(client, team, owner, undone["id"], undone["version"])
    # Both were uploaded long ago (older than the draft limit) but committed recently.
    for batch_id in (done["id"], undone["id"]):
        row = await db.get(TeamImportBatch, batch_id)
        row.created_at = NOW - timedelta(days=DRAFT_DAYS + 30)
    await db.commit()
    result = await apply_retention(db, NOW)
    assert result.get(team.id, {}).get("imports_purged", 0) == 0
    db.expunge_all()
    for batch_id in (done["id"], undone["id"]):
        row = await db.get(TeamImportBatch, batch_id)
        assert row is not None and row.purged_at is None
        assert await count(db, TeamImportRow, TeamImportRow.batch_id == batch_id, TeamImportRow.raw.is_not(None)) == 1
    # The committed one can still be reversed.
    stored = await db.get(TeamImportBatch, done["id"])
    result = await reverse(client, team, owner, done["id"], stored.version)
    assert result["counts"]["reversal"] == {"reversed": 1, "kept": 0}


async def test_reverse_after_the_source_is_purged_changes_nothing(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    member = await keyed(db, team, "a", first_name="Ada")
    batch = await mapped(client, team, owner, csv_bytes("Key,Town", "a,Gorham"), {"Key": "key", "Town": "town"})
    await commit(client, team, owner, batch)
    setting = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == "retention.import_source_days"))
    days = json.loads(setting.value) if setting is not None and setting.value else 90
    stored = await db.get(TeamImportBatch, batch["id"])
    stored.committed_at = NOW - timedelta(days=(days or 90) + 1)
    await db.commit()
    await apply_retention(db, NOW)
    db.expunge_all()
    stored = await db.get(TeamImportBatch, batch["id"])
    assert stored.purged_at is not None
    r = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/reverse", owner, {"version": stored.version})
    assert r.status_code == 409 and r.json()["detail"] == "This import is too old to reverse."
    db.expunge_all()
    assert (await profile_of(db, member.id)).town == "Gorham"
    assert (await db.get(TeamImportBatch, batch["id"])).status == "committed"
    # Nor can the purged batch hand out its cells in a corrections file.
    r = await call(client, "GET", f"/{team.id}/imports/{batch['id']}/corrections.csv", owner)
    assert r.status_code == 409


async def test_reversal_takes_back_a_key_the_import_gave_an_existing_record(client, db):
    """The importer matched two rows to existing records (callsign
    suggestions), which gave each record the row's key. Reversing the
    import because a match was wrong must take that key back, or the next
    import with the key updates the wrong person with no review."""
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    ada = await record(db, team, first_name="Ada", last_name="Doe", callsign="KC1ADAA")
    bea = await record(db, team, first_name="Bea", last_name="Roe", callsign="KC1BEAA", town="Saco")
    data = csv_bytes("Key,Call,Town", "x,KC1ADAA,Gorham", "y,KC1BEAA,Saco")
    columns = {"Key": "key", "Call": "callsign", "Town": "town"}
    batch = await mapped(client, team, owner, data, columns)
    r = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/rows/accept-suggested", owner,
                   {"version": batch["version"]})
    assert r.json()["accepted"] == 2
    result = await commit(client, team, owner, {"id": batch["id"], "version": r.json()["version"]})
    assert result["counts"] == {"rows": 2, "updated": 1, "unchanged": 1}
    assert await count(db, TeamExternalKey) == 2
    result = await reverse(client, team, owner, batch["id"], result["version"])
    assert result["counts"]["reversal"] == {"reversed": 2, "kept": 0}
    db.expunge_all()
    assert (await profile_of(db, ada.id)).town is None and (await profile_of(db, bea.id)).town == "Saco"
    assert await count(db, TeamExternalKey) == 0
    # The same file again is back to suggestions, not a silent update.
    again = await mapped(client, team, owner, data, columns, update_policy="update")
    assert {r["outcome"] for r in await rows_of(client, team, owner, again["id"])} == {"review"}


async def test_a_record_made_by_hand_after_the_preview_turns_a_create_into_a_conflict(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    batch = await mapped(client, team, owner, csv_bytes("First,Last,Call", "Ada,Doe,KC1ADAA"),
                         {"First": "first_name", "Last": "last_name", "Call": "callsign"})
    assert (await rows_of(client, team, owner, batch["id"]))[0]["outcome"] == "create"
    r = await call(client, "POST", f"/{team.id}/members", owner, {"first_name": "Ada", "last_name": "Doe",
                                                                  "callsign": "KC1ADAA"})
    assert r.status_code == 201, r.text
    result = await commit(client, team, owner, batch)
    assert result["counts"] == {"rows": 1, "conflict": 1}
    assert await count(db, TeamMemberProfile, TeamMemberProfile.callsign == "KC1ADAA") == 1


# ========== DECIDED 2026-12-09: IMPORTED TITLES WAIT FOR REVIEW ==========

async def test_an_imported_title_waits_for_review_and_counts_for_nothing(client, db):
    """TEAM-MANAGEMENT-NOTES.md 5.11: imported staff appointments are
    "pending authorized review". Until a team administrator approves one it
    is no title anywhere: not on the roster, the section share or a
    teammate's view; staff see it on the member page as waiting."""
    from app.models import TeamSectionLink
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    section_owner = await make_user(db, "sect")
    from app.teams.service import create_team
    section = await create_team(db, section_owner, name="Section", kind="section")
    db.add(TeamSectionLink(team_id=team.id, section_team_id=section.id, status="active", requested_at=NOW))
    mate_user = await make_user(db, "mate")
    await record(db, team, user=mate_user)
    existing = await keyed(db, team, "e", first_name="Eve", last_name="Lane", share_with_section=True)
    data = csv_bytes("Key,First,Title", "e,,Emergency Coordinator", "n,Ned,AEC")
    batch = await mapped(client, team, owner, data, {"Key": "key", "First": "first_name", "Title": "title"})
    rows = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"])}
    for key in ("e", "n"):
        assert items(rows[key])["title"]["note"].startswith("Pending review"), rows[key]
    await commit(client, team, owner, batch)
    rows = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert rows["e"]["pending_review"] == ["title"] and rows["n"]["pending_review"] == ["title"]
    db.expunge_all()
    ned = await db.scalar(select(TeamExternalKey.record_id).where(TeamExternalKey.key == "n"))
    assert all(a.pending_since is not None for a in (await db.scalars(select(TeamAppointment))).all())

    # The roster, for staff and for a teammate: no titles.
    for viewer in (owner, mate_user):
        roster = (await call(client, "GET", f"/{team.id}/roster", viewer)).json()["members"]
        assert all(not m.get("titles") for m in roster), roster
    # The member page: staff see it waiting, with the review action; a teammate sees nothing.
    staff_view = (await call(client, "GET", f"/{team.id}/members/{existing.id}", owner)).json()
    (waiting,) = staff_view["appointments"]
    assert waiting["title"] == "Emergency Coordinator" and waiting["pending_since"] is not None
    assert staff_view["titles"] == [] and staff_view["actions"]["review_titles"] is True
    mate_view = (await call(client, "GET", f"/{team.id}/members/{existing.id}", mate_user)).json()
    assert not mate_view.get("appointments") and not mate_view.get("titles")
    assert "review_titles" not in (await call(client, "GET", f"/{team.id}/roster", owner)).json()["members"][0]["actions"]
    # The section share: not a leader, no title.
    share = (await call(client, "GET", f"/{team.id}/section-share", owner)).json()
    assert share["leadership"] == []
    eve = next(p for p in share["member_list"] if p["name"] == "Eve Lane")
    assert eve["titles"] == []
    # Staff cannot end a title that was never approved.
    m = await db.get(TeamMembership, existing.id)
    r = await call(client, "POST", f"/{team.id}/members/{m.id}/appointments/{waiting['id']}/end", owner,
                   {"version": m.version, "ends_on": NOW.date().isoformat()})
    assert r.status_code == 409

    # Approved: current from today, shown everywhere a title is.
    r = await call(client, "POST", f"/{team.id}/members/{m.id}/appointments/{waiting['id']}/approve", owner,
                   {"version": m.version})
    assert r.status_code == 200, r.text
    db.expunge_all()
    approved = await db.get(TeamAppointment, waiting["id"])
    assert approved.pending_since is None and approved.starts_on == NOW.date()
    share = (await call(client, "GET", f"/{team.id}/section-share", owner)).json()
    assert [p["name"] for p in share["leadership"]] == ["Eve Lane"]
    mate_view = (await call(client, "GET", f"/{team.id}/members/{existing.id}", mate_user)).json()
    assert mate_view["titles"] == ["Emergency Coordinator"]
    # Declined: deleted, never held.
    ned_title = await db.scalar(select(TeamAppointment).where(TeamAppointment.membership_id == ned))
    m = await db.get(TeamMembership, ned)
    r = await call(client, "POST", f"/{team.id}/members/{ned}/appointments/{ned_title.id}/decline", owner,
                   {"version": m.version})
    assert r.status_code == 200, r.text
    db.expunge_all()
    assert await db.get(TeamAppointment, ned_title.id) is None
    actions = [h.action for h in (await db.scalars(select(TeamHistory).order_by(TeamHistory.id))).all()]
    assert "membership.appointment_approved" in actions and "membership.appointment_declined" in actions
    # Neither can be reviewed again.
    m = await db.get(TeamMembership, existing.id)
    r = await call(client, "POST", f"/{team.id}/members/{m.id}/appointments/{waiting['id']}/decline", owner,
                   {"version": m.version})
    assert r.status_code == 409


async def test_only_a_team_administrator_reviews_an_imported_title(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    manager_user = await make_user(db, "mgr")
    manager = await record(db, team, user=manager_user)
    db.add(TeamGrant(membership_id=manager.id, kind="roster_manager", granted_at=NOW))
    await db.commit()
    # A whole-team roster manager may import, and sees the title waiting...
    batch = await mapped(client, team, manager_user, csv_bytes("Key,First,Title", "n,Ned,EC"),
                         {"Key": "key", "First": "first_name", "Title": "title"})
    await commit(client, team, manager_user, batch)
    ned = await db.scalar(select(TeamExternalKey.record_id).where(TeamExternalKey.key == "n"))
    view = (await call(client, "GET", f"/{team.id}/members/{ned}", manager_user)).json()
    (waiting,) = view["appointments"]
    assert view["actions"]["review_titles"] is False
    # ...but cannot approve or decline it.
    m = await db.get(TeamMembership, ned)
    for action in ("approve", "decline"):
        r = await call(client, "POST", f"/{team.id}/members/{ned}/appointments/{waiting['id']}/{action}",
                       manager_user, {"version": m.version})
        assert r.status_code == 403
    db.expunge_all()
    assert (await db.get(TeamAppointment, waiting["id"])).pending_since is not None
    # A title a staff member adds by hand is current at once, as before.
    m = await db.get(TeamMembership, ned)
    r = await call(client, "POST", f"/{team.id}/members/{ned}/appointments", manager_user,
                   {"version": m.version, "title": "PIO"})
    assert r.status_code == 201
    view = (await call(client, "GET", f"/{team.id}/members/{ned}", manager_user)).json()
    assert view["titles"] == ["PIO"]


async def test_reimport_does_not_add_a_waiting_title_twice_and_reversal_respects_review(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    member = await keyed(db, team, "a", first_name="Ada")
    other = await keyed(db, team, "b", first_name="Bea")
    data = csv_bytes("Key,Title", "a,AEC", "b,AEC")
    first = await commit(client, team, owner, await mapped(client, team, owner, data, {"Key": "key", "Title": "title"}))
    assert first["counts"] == {"rows": 2, "updated": 2}
    # The same file again: the waiting title is the same title.
    for policy in ("fill_blanks", "update"):
        again = await mapped(client, team, owner, data, {"Key": "key", "Title": "title"}, update_policy=policy)
        assert again["counts"] == {"rows": 2, "unchanged": 2}
    # Ada's title is approved; Bea's still waits. Reversal keeps the approved one.
    db.expunge_all()
    title = await db.scalar(select(TeamAppointment).where(TeamAppointment.membership_id == member.id))
    m = await db.get(TeamMembership, member.id)
    r = await call(client, "POST", f"/{team.id}/members/{m.id}/appointments/{title.id}/approve", owner, {"version": m.version})
    assert r.status_code == 200
    db.expunge_all()
    result = await reverse(client, team, owner, first["id"], (await db.get(TeamImportBatch, first["id"])).version)
    assert result["counts"]["reversal"] == {"reversed": 1, "kept": 1}
    db.expunge_all()
    assert await count(db, TeamAppointment, TeamAppointment.membership_id == member.id) == 1
    assert await count(db, TeamAppointment, TeamAppointment.membership_id == other.id) == 0


async def test_dates_and_unit_numbers_take_ascii_digits_only(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    arabic_indic = "\u0662\u0660\u0662\u0665-\u0660\u0663-\u0660\u0664"  # 2025-03-04 in Arabic-Indic digits
    fullwidth = "\uff14\uff10\uff17"  # 407 in full-width digits
    data = csv_bytes("Key,First,Joined,Num", f"a,Ada,{arabic_indic},", f"b,Bea,,{fullwidth}", "c,Cal,2025-03-04,407")
    batch = await mapped(client, team, owner, data, {"Key": "key", "First": "first_name", "Joined": "joined_on",
                                                     "Num": "unit_number"})
    rows = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert rows["a"]["outcome"] == "error" and rows["a"]["messages"][0]["column"] == "Joined"
    assert rows["b"]["outcome"] == "error" and rows["b"]["messages"][0]["column"] == "Num"
    assert rows["c"]["outcome"] == "create"
