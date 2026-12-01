"""
GET /nets/{id}/stats must not name people watching a net.

The endpoint needs no sign-in, and the public profile popup turns a user id
into a callsign, so until 2026-12-01 anyone could list every signed-in
account connected to a net, including people who never checked in.
`online_user_ids` now names only online accounts the net already shows in
public (a check-in, a net role, a chat message); `online_count` still counts
everyone signed in (services/net_presence.py).
"""
import pytest

from app.main import manager
from app.models import ChatMessage, CheckIn, Net, NetRole, User, UserRole
from tests.conftest import auth_headers


class _FakeSocket:
    """Stands in for a live WebSocket in manager.active_connections."""


@pytest.fixture()
def connected():
    """Put fake connections on a net and remove them afterwards."""
    touched = []

    def _connect(net_id, *user_ids):
        touched.append(net_id)
        conns = manager.active_connections.setdefault(net_id, [])
        for uid in user_ids:
            conns.append((_FakeSocket(), uid))

    yield _connect
    for net_id in touched:
        manager.active_connections.pop(net_id, None)


async def _user(db, callsign):
    user = User(email=f"{callsign.lower()}@test.com", callsign=callsign, role=UserRole.USER, is_active=True)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _net(db, owner):
    net = Net(name="Office Hours", owner_id=owner.id, status="active")
    db.add(net)
    await db.commit()
    await db.refresh(net)
    return net


@pytest.mark.asyncio
@pytest.mark.parametrize("signed_in", [False, True])
async def test_stats_never_name_a_watcher_who_has_not_checked_in(client, db, owner, other, connected, signed_in):
    net = await _net(db, owner)
    checked_in = await _user(db, "W1CHK")
    db.add(CheckIn(net_id=net.id, user_id=checked_in.id, callsign=checked_in.callsign, name="", location=""))
    await db.commit()
    watcher = await _user(db, "W1WAT")
    # Two tabs for the watcher, one guest.
    connected(net.id, checked_in.id, watcher.id, watcher.id, 0)

    headers = auth_headers(other) if signed_in else {}
    resp = await client.get(f"/api/nets/{net.id}/stats", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["online_user_ids"] == [checked_in.id]
    assert watcher.id not in body["online_user_ids"]
    # Everyone signed in still counts, named or not; the guest is separate.
    assert body["online_count"] == 2
    assert body["guest_count"] == 1


@pytest.mark.asyncio
async def test_stats_name_role_holders_and_chat_authors(client, db, owner, connected):
    net = await _net(db, owner)
    logger = await _user(db, "W1LOG")
    chatter = await _user(db, "W1CHT")
    db.add(NetRole(net_id=net.id, user_id=logger.id, role="LOGGER"))
    db.add(ChatMessage(net_id=net.id, user_id=chatter.id, message="hello"))
    await db.commit()
    connected(net.id, logger.id, chatter.id)

    body = (await client.get(f"/api/nets/{net.id}/stats")).json()
    assert body["online_user_ids"] == sorted([logger.id, chatter.id])


@pytest.mark.asyncio
async def test_a_check_in_on_another_net_does_not_count(client, db, owner, connected):
    net = await _net(db, owner)
    elsewhere = await _net(db, owner)
    watcher = await _user(db, "W1WAT")
    db.add(CheckIn(net_id=elsewhere.id, user_id=watcher.id, callsign=watcher.callsign, name="", location=""))
    await db.commit()
    connected(net.id, watcher.id)

    body = (await client.get(f"/api/nets/{net.id}/stats")).json()
    assert body["online_user_ids"] == []
    assert body["online_count"] == 1
