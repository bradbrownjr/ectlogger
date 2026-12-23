"""What the net's socket passes on to other viewers, and what its log line keeps."""
import asyncio
import json
import logging
from contextlib import asynccontextmanager

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app import database, main
from app.models import Net, NetRole, NetStatus
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio


@pytest.fixture
def socket_db(engine, monkeypatch):
    sessions = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    monkeypatch.setattr(main, "AsyncSessionLocal", sessions)
    # get_db opens its own session for the token.
    monkeypatch.setattr(database, "AsyncSessionLocal", sessions)


@asynccontextmanager
async def socket(net_id, user=None):
    """(send a message, the frames this client has received)."""
    token = auth_headers(user)["Authorization"].split()[1] if user else ""
    scope = dict(type="websocket", path=f"/api/ws/nets/{net_id}", headers=[], scheme="ws", root_path="",
                 subprotocols=[], query_string=f"token={token}".encode() if token else b"", client=("127.0.0.1", 9))
    incoming, frames, ready = asyncio.Queue(), [], asyncio.Event()

    async def receive_frame(frame):
        frames.append(frame)
        ready.set()

    async def say(message):
        await incoming.put({"type": "websocket.receive", "text": json.dumps(message)})

    await incoming.put({"type": "websocket.connect"})
    task = asyncio.create_task(main.app(scope, incoming.get, receive_frame))
    try:
        await asyncio.wait_for(ready.wait(), timeout=5)
        assert frames.pop(0)["type"] == "websocket.accept"
        yield say, frames
    finally:
        await incoming.put({"type": "websocket.disconnect", "code": 1000})
        await asyncio.wait_for(task, timeout=5)


async def relayed(frames, count):
    """The first `count` messages, once they arrive."""
    async with asyncio.timeout(5):
        while len(frames) < count:
            await asyncio.sleep(0.01)
    return [json.loads(frame["text"]) for frame in frames]


async def _net(db, owner):
    net = Net(name="Relay net", owner_id=owner.id, status=NetStatus.ACTIVE)
    db.add(net)
    await db.commit()
    return net


async def test_only_net_control_is_relayed_and_only_its_own_messages(client, db, owner, other, socket_db):
    net = await _net(db, owner)
    forged = {"type": "chat_message", "data": {"id": 1, "callsign": "W1FAKE", "message": "forged"}}
    speaker = {"type": "active_speaker", "data": {"checkInId": 7}}
    async with (socket(net.id) as (_, seen), socket(net.id) as (guest, _), socket(net.id, other) as (station, _),
                socket(net.id, owner) as (control, _)):
        for say in (guest, station):
            for message in (forged, speaker, {"type": "net_deleted", "data": {}}, {"data": {}}):
                await say(message)
        # Net control's browser has no reason to send these either.
        await control(forged)
        await control(speaker)
        await relayed(seen, 1)
        # Time for anything else that was let through to arrive too.
        await asyncio.sleep(0.3)
        (message,) = await relayed(seen, 1)
        assert (message["type"], message["data"], message["user_id"]) == ("active_speaker", {"checkInId": 7}, owner.id)


async def test_a_logger_is_relayed_until_they_step_down(client, db, owner, other, socket_db):
    net = await _net(db, owner)
    role = NetRole(net_id=net.id, user_id=other.id, role="LOGGER", is_active=True)
    db.add(role)
    await db.commit()
    async with socket(net.id) as (_, seen), socket(net.id, other) as (logger, _):
        await logger({"type": "bulk_check_in_status", "data": {"active": True}})
        assert (await relayed(seen, 1))[0]["data"] == {"active": True}
        role.is_active = False
        await db.commit()
        await logger({"type": "bulk_check_in_status", "data": {"active": False}})
        await asyncio.sleep(0.3)
        assert len(seen) == 1


async def test_socket_log_line_keeps_no_token(caplog):
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        logging.getLogger("uvicorn.error").info(
            '%s - "WebSocket %s" [accepted]', "peer", "/api/ws/nets/7?token=made-up-token&x=1")
    assert "made-up-token" not in caplog.text
    assert 'peer - "WebSocket /api/ws/nets/7?token=hidden&x=1" [accepted]' in caplog.text
