"""
Filling in a new station from HamDB.org (services/hamdb.py).

The records are HamDB's own answers from 2027-01-01, shortened to the fields
read. No test contacts HamDB.
"""
import asyncio
import gzip
import hashlib
import io
import json
import os
import sqlite3

import pytest
from sqlalchemy import select

from app.models import AppSettings, Contact
from app.audit import refresh_callbook_file
from app.services import hamdb, hamdb_file
from tests.conftest import auth_headers

CLUB_US = {"status": "A", "fname": "", "name": "ARRL HQ OPERATORS CLUB", "addr1": "225 MAIN ST",
           "addr2": "NEWINGTON", "state": "CT", "country": "United States", "lat": "41.714892991532"}
PERSON_US = {"status": "A", "fname": "Pat", "name": "Example", "addr1": "1 Sample Rd",
             "addr2": "North Waterboro", "state": "ME", "country": "United States"}
PERSON_CA = {"status": "", "fname": "David Killam", "name": "Cosman", "addr2": "HALIFAX",
             "state": "NS", "country": "Canada"}


@pytest.fixture(autouse=True)
def fresh(monkeypatch, tmp_path):
    hamdb.reset()
    monkeypatch.setattr(hamdb_file, "CACHE_DIR", tmp_path / "hamdb")
    yield
    hamdb.reset()


@pytest.fixture()
def fake_hamdb(monkeypatch):
    """Stand in for the API; records the callsigns it was asked for."""
    records, calls = {}, []

    async def _fetch(callsign):
        calls.append(callsign)
        answer = records.get(callsign, hamdb.NOTHING)
        if isinstance(answer, Exception):
            raise answer
        return hamdb.parse(answer) if isinstance(answer, dict) else answer

    monkeypatch.setattr(hamdb, "_fetch", _fetch)
    return records, calls


async def turn_on(db):
    row = (await db.execute(select(AppSettings))).scalar_one_or_none()
    if row is None:
        row = AppSettings(id=1)
        db.add(row)
    row.hamdb_lookup_enabled = True
    await db.commit()


# ========== Reading a record ==========

def test_person_gets_first_name_and_town_only():
    assert hamdb.parse(PERSON_US) == hamdb.StationDetails("Pat", "North Waterboro, ME")


def test_club_keeps_its_capitals_and_the_town_does_not():
    assert hamdb.parse(CLUB_US) == hamdb.StationDetails("ARRL HQ OPERATORS CLUB", "Newington, CT")


def test_canadian_given_names_shorten_to_the_first():
    assert hamdb.parse(PERSON_CA) == hamdb.StationDetails("David", "Halifax, NS")


def test_other_countries_use_the_country_name():
    assert hamdb.parse({"fname": "Hans", "addr2": "Bonn", "state": "NW", "country": "Germany"}).location == "Bonn, Germany"


def test_town_capitals():
    def town(t):
        return hamdb.parse({**PERSON_US, "addr2": t}).location
    assert town("WINSTON-SALEM") == "Winston-Salem, ME"
    assert town("ST JOHN'S") == "St John's, ME"
    assert town("McLean") == "McLean, ME"


def test_inactive_licence_is_not_used():
    assert hamdb.parse({**PERSON_US, "status": "E"}) == hamdb.NOTHING


@pytest.mark.parametrize("typed,base", [
    ("W1AW", "W1AW"), ("w1aw/1", "W1AW"), ("VE3/W1AW", "W1AW"), ("2E0ABC", "2E0ABC"), ("3DA0RU", "3DA0RU"),
    ("WRXX123", None), ("NETCONTROL", None), ("SHELTER 1", None), ("", None),
])
def test_base_callsign(typed, base):
    assert hamdb.base_callsign(typed) == base


# ========== Limits ==========

@pytest.mark.asyncio
async def test_answers_are_cached_including_not_found(fake_hamdb):
    records, calls = fake_hamdb
    records["W1AW"] = CLUB_US
    for call in ("W1AW", "W1AW", "N1ZZZ", "N1ZZZ"):
        await hamdb.lookup_station(call)
    assert calls == ["W1AW", "N1ZZZ"]


@pytest.mark.asyncio
async def test_portable_station_gets_the_name_without_the_town(fake_hamdb):
    records, _ = fake_hamdb
    records["N1ZZZ"] = PERSON_US
    assert await hamdb.lookup_station("N1ZZZ/M") == hamdb.StationDetails("Pat", None)


@pytest.mark.asyncio
async def test_repeated_failures_pause_lookups_but_one_does_not(fake_hamdb):
    records, calls = fake_hamdb
    records["N1ZZZ"] = RuntimeError("down")
    for call in ("N1ZZZ", "W1AW", "N1ZZZ", "N1ZZZ", "N1YYY"):
        assert await hamdb.lookup_station(call) == hamdb.NOTHING
    # W1AW answered, so the count started again; N1YYY falls in the pause
    assert calls == ["N1ZZZ", "W1AW", "N1ZZZ", "N1ZZZ"]


@pytest.mark.asyncio
async def test_slow_answer_is_abandoned(monkeypatch):
    async def _slow(callsign):
        await asyncio.sleep(5)
    monkeypatch.setattr(hamdb, "_fetch", _slow)
    monkeypatch.setattr(hamdb, "TIMEOUT_SECONDS", 0.05)
    assert await asyncio.wait_for(hamdb.lookup_station("W1AW"), 1) == hamdb.NOTHING


@pytest.mark.asyncio
async def test_requests_per_minute_are_capped(fake_hamdb, monkeypatch):
    _, calls = fake_hamdb
    monkeypatch.setattr(hamdb, "MAX_PER_MINUTE", 3)
    for letter in "ABCDE":
        await hamdb.lookup_station(f"N1ZZ{letter}")
    assert len(calls) == 3


# ========== GET /users/lookup/{callsign} ==========

@pytest.mark.asyncio
async def test_off_by_default_and_nothing_is_sent(client, db, owner, fake_hamdb):
    _, calls = fake_hamdb
    resp = await client.get("/api/users/lookup/W1AW", headers=auth_headers(owner))
    assert resp.json()["name"] is None and resp.json()["source"] is None
    assert calls == []


@pytest.mark.asyncio
async def test_new_station_is_filled_in_without_its_address(client, db, owner, fake_hamdb):
    records, _ = fake_hamdb
    records["W1AW"] = CLUB_US
    await turn_on(db)
    resp = await client.get("/api/users/lookup/W1AW", headers=auth_headers(owner))
    assert resp.json() == {
        "name": "ARRL HQ OPERATORS CLUB", "location": "Newington, CT", "skywarn_number": None,
        "source": "hamdb", "hamdb_fields": ["name", "location"],
    }


@pytest.mark.asyncio
async def test_saved_details_win_and_only_the_gap_is_filled(client, db, owner, fake_hamdb):
    records, calls = fake_hamdb
    records["N1ZZZ"] = PERSON_US
    await turn_on(db)
    db.add(Contact(callsign="N1ZZZ", name="Patty"))
    db.add(Contact(callsign="N1YYY", name="Lee", location="Gray, ME"))
    await db.commit()

    data = (await client.get("/api/users/lookup/N1ZZZ", headers=auth_headers(owner))).json()
    assert (data["name"], data["location"]) == ("Patty", "North Waterboro, ME")
    assert (data["source"], data["hamdb_fields"]) == ("contact", ["location"])

    # Nothing missing: HamDB isn't asked
    await client.get("/api/users/lookup/N1YYY", headers=auth_headers(owner))
    assert calls == ["N1ZZZ"]


@pytest.mark.asyncio
async def test_callsign_with_a_slash_reaches_the_lookup(client, db, owner, fake_hamdb):
    """Returned 404 until 2027-01-01, so saved details never filled in either."""
    records, _ = fake_hamdb
    records["N1ZZZ"] = PERSON_US
    await turn_on(db)
    db.add(Contact(callsign="N1YYY/M", name="Lee", location="Gray, ME"))
    await db.commit()
    saved = await client.get("/api/users/lookup/N1YYY%2FM", headers=auth_headers(owner))
    assert saved.status_code == 200 and saved.json()["name"] == "Lee"
    new = (await client.get("/api/users/lookup/N1ZZZ%2FM", headers=auth_headers(owner))).json()
    assert (new["name"], new["location"]) == ("Pat", None)


@pytest.mark.asyncio
async def test_admin_can_turn_it_on(client, admin):
    resp = await client.put("/api/settings", json={"hamdb_lookup_enabled": True}, headers=auth_headers(admin))
    assert resp.status_code == 200 and resp.json()["hamdb_lookup_enabled"] is True


# ========== The weekly file (services/hamdb_file.py) ==========

def packed_file(tmp_path, *rows, table="callsigns"):
    """A gzipped file with HamDB's own table layout."""
    path = tmp_path / "source.sqlite"
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.execute(f"CREATE TABLE {table} (call TEXT PRIMARY KEY NOT NULL, fname TEXT, name TEXT, class TEXT, "
               "status TEXT, city TEXT, state TEXT, country TEXT, grid TEXT, lat TEXT, lon TEXT) WITHOUT ROWID")
    db.executemany(f"INSERT INTO {table} (call, fname, name, status, city, state, country) VALUES (?,?,?,?,?,?,?)", rows)
    db.commit()
    db.close()
    return gzip.compress(path.read_bytes())


W1AW_ROW = ("W1AW", "", "ARRL HQ OPERATORS CLUB", "A", "NEWINGTON", "CT", "United States")
VE1_ROW = ("VE1AAA", "David Killam", "Cosman", "A", "HALIFAX", "NS", "Canada")


@pytest.fixture()
def site(monkeypatch):
    """Stand in for downloads.hamdb.org; records what was fetched."""
    state = {"file": b"", "sha": None, "fetched": []}

    def _open(name, timeout):
        state["fetched"].append(name)
        if name == "manifest.json":
            sha = state["sha"] or hashlib.sha256(state["file"]).hexdigest()
            return io.BytesIO(json.dumps({"files": {"sqlite_gz": {"sha256": sha}}}).encode())
        return io.BytesIO(state["file"])

    monkeypatch.setattr(hamdb_file, "_open_url", _open)
    return state


def make_check_due():
    os.utime(hamdb_file._stamp_path(), (0, 0))


@pytest.mark.asyncio
async def test_file_answers_first_and_the_live_site_only_for_what_it_lacks(site, tmp_path, fake_hamdb):
    records, calls = fake_hamdb
    records["N1ZZZ"] = PERSON_US
    site["file"] = packed_file(tmp_path, W1AW_ROW, VE1_ROW)
    assert await hamdb_file.refresh(True) is True

    assert await hamdb.lookup_station("W1AW") == hamdb.StationDetails("ARRL HQ OPERATORS CLUB", "Newington, CT")
    assert await hamdb.lookup_station("VE1AAA/M") == hamdb.StationDetails("David", None)
    assert calls == []
    assert (await hamdb.lookup_station("N1ZZZ")).name == "Pat"
    assert calls == ["N1ZZZ"]


@pytest.mark.asyncio
async def test_checks_weekly_and_downloads_only_a_new_file(site, tmp_path):
    site["file"] = packed_file(tmp_path, W1AW_ROW)
    await hamdb_file.refresh(True)
    site["fetched"].clear()

    assert await hamdb_file.refresh(True) is False
    assert site["fetched"] == []          # not due
    make_check_due()
    assert await hamdb_file.refresh(True) is False
    assert site["fetched"] == ["manifest.json"]  # due, same file

    site["file"] = packed_file(tmp_path, W1AW_ROW, VE1_ROW)
    make_check_due()
    assert await hamdb_file.refresh(True) is True
    assert hamdb_file.find("VE1AAA")["addr2"] == "HALIFAX"


@pytest.mark.asyncio
@pytest.mark.parametrize("problem", ["checksum", "layout", "too big"])
async def test_a_bad_download_leaves_the_old_file_in_use(site, tmp_path, monkeypatch, problem):
    site["file"] = packed_file(tmp_path, W1AW_ROW)
    await hamdb_file.refresh(True)
    make_check_due()
    site["file"] = packed_file(tmp_path, VE1_ROW, table="renamed" if problem == "layout" else "callsigns")
    if problem == "checksum":
        site["sha"] = "0" * 64
    if problem == "too big":
        monkeypatch.setattr(hamdb_file, "MAX_UNPACKED_BYTES", 10)

    assert await hamdb_file.refresh(True) is False
    assert hamdb_file.find("W1AW") and not hamdb_file.find("VE1AAA")
    assert sorted(p.name for p in hamdb_file.CACHE_DIR.iterdir()) == ["hamdb_lite.sha256", "hamdb_lite.sqlite"]
    # Tried again at the next daily run, not in a week
    site["fetched"].clear()
    await hamdb_file.refresh(True)
    assert "manifest.json" in site["fetched"]


@pytest.mark.asyncio
async def test_nothing_is_downloaded_while_the_lookup_is_off(site):
    assert await hamdb_file.refresh(False) is False
    assert site["fetched"] == [] and hamdb_file.find("W1AW") is None


@pytest.mark.asyncio
async def test_a_damaged_file_falls_back_to_the_live_site(fake_hamdb):
    records, _ = fake_hamdb
    records["W1AW"] = CLUB_US
    hamdb_file.CACHE_DIR.mkdir(parents=True)
    hamdb_file._db_path().write_bytes(b"not a database")
    assert (await hamdb.lookup_station("W1AW")).location == "Newington, CT"


@pytest.mark.asyncio
async def test_the_daily_job_follows_the_admin_switch(db, site, tmp_path):
    site["file"] = packed_file(tmp_path, W1AW_ROW)
    assert await refresh_callbook_file(db) is False
    assert site["fetched"] == []
    await turn_on(db)
    assert await refresh_callbook_file(db) is True
