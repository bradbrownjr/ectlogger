"""Changing a station's radio from the coverage dialog (routers/can_hear.py).

The radio is part of the check-in, so it takes the people and the field
checks of Edit check-in. A Relay still records who hears whom.
"""
import pytest
from sqlalchemy import select

from app.models import CheckIn, FieldDefinition, Net, NetRole
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def net_id(client, db, owner, other):
    created = await client.post("/api/nets/", json={"name": "SET"}, headers=auth_headers(owner))
    net_id = created.json()["id"]
    await client.post(f"/api/nets/{net_id}/start", headers=auth_headers(owner))
    (await db.get(Net, net_id)).propagation_logging_enabled = True
    db.add(NetRole(net_id=net_id, user_id=other.id, role="RELAY"))
    await db.commit()
    for callsign in ("W1AW", "K1ABC"):
        r = await client.post(f"/api/check-ins/nets/{net_id}/check-ins", json={"callsign": callsign, "power": "5W"},
                              headers=auth_headers(owner))
        assert r.status_code in (200, 201), r.text
    return net_id


async def stations(db, net_id):
    rows = (await db.scalars(select(CheckIn).where(CheckIn.net_id == net_id).execution_options(populate_existing=True))).all()
    return {r.callsign: r for r in rows}


async def report(client, db, net_id, user, status=200, **radio):
    rows = await stations(db, net_id)
    r = await client.put(f"/api/nets/{net_id}/can-hear-reports", headers=auth_headers(user), json={
        "reporter_check_in_id": rows["W1AW"].id, "heard_check_in_ids": [rows["K1ABC"].id], **radio})
    assert r.status_code == status, r.text
    return r.json(), (await stations(db, net_id))["W1AW"]


async def test_a_relay_records_who_hears_whom_but_not_the_radio(client, db, owner, other, net_id):
    reports, _ = await report(client, db, net_id, other)
    assert len(reports) == 1
    for radio in (dict(power="50W"), dict(radio_model="FT-991A"), dict(radio_placement="mobile")):
        _, station = await report(client, db, net_id, other, 403, **radio)
        assert (station.power, station.radio_model, station.radio_placement) == ("5W", None, None)
    # Sent as it already is, by a page from before this rule: nothing to refuse
    await report(client, db, net_id, other, power="5W", radio_model=None, radio_placement=None)
    _, station = await report(client, db, net_id, owner, power="50W", radio_model=" FT-991A ")
    assert (station.power, station.radio_model) == ("50W", "FT-991A")


async def test_the_fields_own_checks_apply(client, db, owner, net_id):
    db.add(FieldDefinition(name="power", label="Power", field_type="text", is_builtin=True, spam_guard_enabled=True))
    await db.commit()
    _, station = await report(client, db, net_id, owner, 400, power="me@example.com")
    assert station.power == "5W"


async def test_everyone_refetches_a_changed_radio(client, db, owner, net_id, monkeypatch):
    from app.main import manager
    sent = []

    async def heard(message, *a, **k):
        sent.append(message["type"])
    monkeypatch.setattr(manager, "broadcast", heard)
    await report(client, db, net_id, owner)
    assert sent == ["can_hear_changed"]
    await report(client, db, net_id, owner, power="50W")
    assert sent == ["can_hear_changed", "can_hear_changed", "status_change"]
