"""
Filling in a new station from HamDB.org (services/hamdb.py).

The records are HamDB's own answers from 2027-01-01, shortened to the fields
read. No test contacts HamDB.
"""
import asyncio

import pytest
from sqlalchemy import select

from app.models import AppSettings, Contact
from app.services import hamdb
from tests.conftest import auth_headers

CLUB_US = {"status": "A", "fname": "", "name": "ARRL HQ OPERATORS CLUB", "addr1": "225 MAIN ST",
           "addr2": "NEWINGTON", "state": "CT", "country": "United States", "lat": "41.714892991532"}
PERSON_US = {"status": "A", "fname": "Pat", "name": "Example", "addr1": "1 Sample Rd",
             "addr2": "North Waterboro", "state": "ME", "country": "United States"}
PERSON_CA = {"status": "", "fname": "David Killam", "name": "Cosman", "addr2": "HALIFAX",
             "state": "NS", "country": "Canada"}


@pytest.fixture(autouse=True)
def fresh():
    hamdb.reset()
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
