"""M1A Part 2. Exercise the ASGI socket and HTTP routes against the same
synthetic database. No network, live accounts or mail delivery."""
import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app import main
from app.models import (
    Net, NetStatus, TeamAsset, TeamAssetCustodyEvent, TeamHistory, TeamLocation, TeamMemberTag,
    TeamMemberTagEvent,
)
from app.services.net_closure import close_net_and_notify
from app.teams.retention import apply_retention
from app.teams.service import create_team
from tests.conftest import auth_headers
from tests.test_report_sections import _closed_net
from tests.test_teams_custom_fields import NOW, _record, build
from tests.test_teams_tag_boards import MOBILE, change, opened, request, setting, start

pytestmark = pytest.mark.asyncio
WARNING = "Tagging out does not return equipment."


# ========== WEBSOCKET ==========

@pytest.fixture
def socket_db(engine, monkeypatch):
    monkeypatch.setattr(main, "AsyncSessionLocal", async_sessionmaker(engine, expire_on_commit=False, autoflush=False))


@asynccontextmanager
async def socket(board_id, user=None, *, denied=False, token=None):
    """Send actual ASGI frames through FastAPI's websocket route on this loop."""
    if user is not None:
        token = auth_headers(user)["Authorization"].split()[1]
    path = f"/api/ws/teams/tag-boards/{board_id}"
    scope = dict(type="websocket", path=path, headers=[], scheme="ws", root_path="", subprotocols=[],
                 query_string=f"token={token}".encode() if token else b"", client=("127.0.0.1", 9999))
    incoming = asyncio.Queue()
    frames = []
    ready = asyncio.Event()

    async def send(frame):
        frames.append(frame)
        ready.set()

    await incoming.put({"type": "websocket.connect"})
    task = asyncio.create_task(main.app(scope, incoming.get, send))
    try:
        await asyncio.wait_for(ready.wait(), timeout=5)
        first = frames.pop(0)
        if denied:
            assert first["type"] == "websocket.close" and first["code"] == 1008
        else:
            assert first["type"] == "websocket.accept"
        yield incoming, frames
    finally:
        await incoming.put({"type": "websocket.disconnect", "code": 1000})
        await asyncio.wait_for(task, timeout=5)


def message(frames, kind):
    frame = frames.pop(0)
    assert frame["type"] == "websocket.send"
    payload = json.loads(frame["text"])
    assert payload["type"] == kind
    assert datetime.fromisoformat(payload["timestamp"]).tzinfo is not None
    return payload


async def test_socket_authentication_and_reconnect(client, db, owner, socket_db):
    team, target, users, _ = await build(db, owner)
    path, board = await opened(client, team, users["teammate"])
    bid = board["id"]
    for viewer in (None, users["stranger"], users["member"], users["section_lead"], users["support"]):
        async with socket(bid, viewer, denied=True):
            pass
    async with socket(bid, denied=True, token="invalid"), socket(bid + 1, owner, denied=True):
        pass
    for key in ("team_admin", "unit_in", "unit_out", "roster_mgr", "teammate"):
        async with socket(bid, users[key]):
            assert main.tag_board_manager.get_online_users(bid) == {users[key].id}
    # A socket never supplies an action. A void removes the last valid
    # participation, so no further private data goes to this connection.
    visit = await start(client, path, owner, target.id)
    async with socket(bid, users["member"]) as (incoming, frames), socket(bid, owner) as (_, staff):
        await incoming.put({"type": "websocket.receive", "text": '{"type":"member_tag_changed"}'})
        await incoming.put({"type": "websocket.receive", "bytes": b"tag_board_changed"})
        await request(client, "POST", f"{path}/tags/{visit['id']}/void", owner,
                      {"reason": "Wrong visitor", "channel": "radio", "version": 1})
        assert message(staff, "member_tag_changed")["data"]["voided_at"]
        assert not frames and not staff
        async with socket(bid, users["member"], denied=True):
            pass
    assert bid not in main.tag_board_manager.active_connections
    owner.is_active = False
    await db.commit()
    async with socket(bid, owner, denied=True):
        pass


async def test_targeted_equipment_and_actions(client, db, owner, socket_db):
    team, target, users, _ = await build(db, owner)
    watcher = users["teammate"]
    await setting(client, team, owner, "roster_visible_to_members", False)
    kit = TeamAsset(team_id=team.id, name="Red kit", category="kit", held_by_membership_id=target.id, created_at=NOW)
    db.add(kit)
    await db.flush()
    db.add(TeamAsset(team_id=team.id, name="Field radio", category="radio", parent_id=kit.id, created_at=NOW))
    await db.commit()
    path, board = await opened(client, team, owner)
    bid = board["id"]
    watcher_id = (await request(client, "GET", path + "/header", watcher))["my_membership_id"]
    await start(client, path, owner, watcher_id)
    visit = await start(client, path, owner, target.id)
    assert visit["equipment_note"] is None
    other_team = await create_team(db, owner, name="Elsewhere")
    await db.commit()
    _, other_board = await opened(client, other_team, owner)
    async with (socket(bid, watcher) as (_, limited), socket(bid, owner) as (_, staff),
                socket(bid, users["member"]) as (_, holder), socket(other_board["id"], owner) as (_, unrelated)):
        with patch.object(main.manager, "broadcast", new_callable=AsyncMock) as net_broadcast:
            await request(client, "POST", path + "/close", owner, {}, 409)
            assert not limited and not staff and not holder
            moved = await change(client, path, users["member"], visit, "moved", "self", place=MOBILE)
            for frames, can_edit, can_leave in ((limited, False, False), (staff, True, False), (holder, False, True)):
                data = message(frames, "member_tag_changed")["data"]
                assert data["actions"]["edit"] is can_edit and data["actions"]["tag_out"] is can_leave
                assert data["mobile"] and data["equipment_note"] is None
            out = await change(client, path, owner, moved, "out")
            assert out["equipment_note"] == WARNING and set(out["held_equipment"]) == {"Red kit", "Field radio"}
            for user, frames, visible in ((watcher, limited, False), (owner, staff, True), (users["member"], holder, True)):
                payload = message(frames, "member_tag_changed")
                assert payload["header"]["in_count"] == 1
                view = await request(client, "GET", path, user)
                row = next(item for item in view["tags"] if item["id"] == out["id"])
                assert payload["data"] == row
                assert payload["header"] == await request(client, "GET", path + "/header", user)
                assert row["equipment_note"] == (WARNING if visible else None)
                assert row["held_equipment"] == (out["held_equipment"] if visible else [])
                if not visible:
                    assert all(secret not in json.dumps(payload) for secret in ("Red kit", "Field radio", WARNING))
            assert not unrelated
            net_broadcast.assert_not_awaited()
    await db.refresh(kit)
    assert kit.held_by_membership_id == target.id
    assert await db.scalar(select(TeamAssetCustodyEvent.id)) is None


async def test_board_changes_committed_before_delivery(client, db, owner, other, socket_db, monkeypatch):
    team = await create_team(db, owner, name="Practice")
    member = await _record(db, team, other)
    await db.commit()
    path, board = await opened(client, team, owner)
    bid = board["id"]
    original = main.tag_board_manager.broadcast
    committed = []
    # The SQLAlchemy commit hook marks completion before each manager call.

    def after_commit(session):
        committed.append("commit")

    async def checked(*args, **kwargs):
        committed.append("send")
        await original(*args, **kwargs)

    monkeypatch.setattr(main.tag_board_manager, "broadcast", checked)
    async with socket(bid, owner) as (_, frames):
        event.listen(Session, "after_commit", after_commit)
        try:
            await request(client, "POST", path + "/guests", owner, {"name": "Guest", "phone": "207-555-0101"}, 201)
        finally:
            event.remove(Session, "after_commit", after_commit)
        assert committed[-2:] == ["commit", "send"]
        assert "207-555-0101" not in json.dumps(message(frames, "tag_board_changed"))
        await request(client, "POST", path + "/handover", owner,
                      {"membership_id": member.id, "briefing": "Desk shift"})
        transfer = message(frames, "tag_board_changed")
        assert transfer["data"]["keeper_id"] == other.id
        assert transfer["handover"]["note"] == "Desk shift" and transfer["handover"]["at"]
        assert transfer["handover"] == (await request(client, "GET", path, owner))["handovers"][0]
        visit = await start(client, path, other, member.id, channel="self")
        assert message(frames, "member_tag_changed")["data"]["id"] == visit["id"]
        url = f"{path}/tags/{visit['id']}"
        await request(client, "PATCH", url, owner, {"channel": "radio", "task_label": "Relay", "version": 1})
        assert message(frames, "member_tag_changed")["data"]["task_label"] == "Relay"
        await request(client, "POST", path + "/close", other, {"acknowledged_membership_ids": [member.id]})
        closed = message(frames, "tag_board_changed")["data"]
        assert closed["closed_at"] and closed["closed_with_open_tags"]
        await request(client, "PATCH", url, owner, {"version": 3, "channel": "radio", "task_label": "Desk"}, 403)
        await request(client, "POST", url + "/void", owner, {"version": 3, "channel": "radio", "reason": "Error"}, 403)
        assert not frames
        await change(client, path, owner, {**visit, "version": 3}, "out")
        late = message(frames, "member_tag_changed")["data"]
        assert late["open_at_close"] and late["state"] == "out" and late["equipment_note"] is None


# ========== RETENTION ==========

async def test_retention_cutoff_and_late_departure(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    helper = await _record(db, team, other)
    site = TeamLocation(team_id=team.id, name="Gym", location_type="shelter", created_at=NOW)
    db.add(site)
    await db.commit()
    path, board = await opened(client, team, owner)
    visit = await start(client, path, owner, helper.id, place={"location_id": site.id},
                        task_label="Desk", note="Blue door", travel_minutes=32)
    wrong = await start(client, path, owner, board["my_membership_id"], note="Hall")
    await request(client, "POST", f"{path}/tags/{wrong['id']}/void", owner,
                  {"version": 1, "channel": "phone", "reason": "Different room"})
    await request(client, "POST", path + "/handover", owner, {"membership_id": helper.id, "briefing": "North door"})
    closed = await request(client, "POST", path + "/close", owner, {"acknowledged_membership_ids": [helper.id]})
    cutoff = datetime.fromisoformat(closed["closed_at"]) + timedelta(days=90)
    # The same membership's visit on a later open board must survive.
    live, _ = await opened(client, team, owner)
    await start(client, live, owner, helper.id, note="Keep me", task_label="New shift")
    assert await apply_retention(db, cutoff - timedelta(microseconds=1)) == {}
    before = await request(client, "GET", path, owner)
    assert before["tags"][0]["location_id"] == site.id and before["tags"][1]["place_text"]
    counts = (await apply_retention(db, cutoff))[team.id]
    assert counts["tag_whereabouts_cleared"] == 2 and counts["tag_notes_cleared"] == 4
    history = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "retention.applied"))).one()
    assert history.actor_label == "ECTLogger" and json.loads(history.details) == counts
    assert await apply_retention(db, cutoff) == {}
    after = await request(client, "GET", path, owner)
    for row in before["tags"]:
        row.update(place=None, place_text=None, location_id=None, task_label=None)
        for entry in row["events"]:
            entry["note"] = None
    before["handovers"][0]["note"] = None
    assert after == before
    fresh, = (await request(client, "GET", live, owner))["tags"]
    assert fresh["task_label"] == "New shift" and fresh["events"][0]["note"] == "Keep me"
    # A late departure adds a fresh note to a board already past the cutoff.
    late = await change(client, path, owner, after["tags"][0], "out", note="Left from the gym")
    assert late["id"] == visit["id"] and late["travel_minutes"] == 32
    counts = (await apply_retention(db, cutoff))[team.id]
    assert counts["tag_notes_cleared"] == 1 and "tag_whereabouts_cleared" not in counts
    assert await db.scalar(select(TeamMemberTagEvent.id).where(
        TeamMemberTagEvent.board_id == board["id"], TeamMemberTagEvent.note.is_not(None))) is None
    assert await apply_retention(db, cutoff) == {}


async def test_retention_per_team_and_keep(client, db, owner):
    teams = []
    for days in (30, 3650, None):
        team = await create_team(db, owner, name=f"Team {days}")
        await db.commit()
        await setting(client, team, owner, "retention.tag_whereabouts_days", days)
        path, board = await opened(client, team, owner)
        row = await start(client, path, owner, board["my_membership_id"], note="Location details")
        await change(client, path, owner, row, "out")
        await request(client, "POST", path + "/close", owner, {})
        teams.append(team.id)
    assert set(await apply_retention(db, NOW + timedelta(days=40))) == {teams[0]}
    assert set(await apply_retention(db, NOW + timedelta(days=3700))) == {teams[1]}
    assert list(await db.scalars(select(TeamMemberTag.place_text).order_by(TeamMemberTag.id))) == [None, None, "Hall A"]


# ========== NET INDEPENDENCE ==========

async def net_outputs(client, net, owner):
    """All inputs to NetReport.tsx, including ICS309PrintView's JSON, plus
    exports, public presence and both real closing email renderers."""
    root = f"/nets/{net.id}"
    paths = [
        "/nets/", root, root + "/stats", f"/statistics{root}", f"/check-ins{root}/check-ins",
        f"/chat{root}/messages", root + "/roles", root + "/topic-responses", root + "/poll-results",
        root + "/can-hear-reports", root + "/export/ics309?format=json", root + "/export/ics309?format=csv",
        root + "/export/csv", "/settings/fields", f"/check-ins{root}/channel-marks", root + "/coverage-sites",
        root + "/site-coverage", f"/templates/{net.template_id}", f"/teams/{net.team_id}",
    ]
    outputs = {}
    for path in paths:
        response = await client.get("/api" + path)
        assert response.status_code == 200, (path, response.text)
        outputs[path] = response.content
    for fmt in ("json", "csv"):
        url = f"/api{root}/export/ics309?format={fmt}"
        response = await client.get(url, headers=auth_headers(owner))
        assert response.status_code == 200 and "W1PINE" in response.text
        outputs[url] = response.content
    for fmt in ("plain", "ics309"):
        sections = ["figures", "chat_log", "announcements", "coverage", "topic"]
        if fmt == "ics309":
            sections.append("ics309_log")
        preview = await client.post(f"/api{root}/closing-email-preview", headers=auth_headers(owner),
                                    json={"report_sections": sections})
        assert preview.status_code == 200, preview.text
        assert preview.json()["source"] == "net" and preview.json()["format"] == fmt
        assert "W1PINE" in preview.json()["html"]
        outputs[fmt] = preview.content
    return outputs


async def test_linked_board_never_changes_net_outputs(client, db, owner, socket_db):
    team = await create_team(db, owner, name="Public team")
    team.discoverable = True
    helpers = [await _record(db, team, first_name=f"Private helper {i}") for i in range(4)]
    net = await _closed_net(db, owner, team_id=team.id, ics309_enabled=True, propagation_logging_enabled=True)
    baseline = await net_outputs(client, net, owner)
    path, board = await opened(client, team, owner, net_id=net.id, incident_label="Private correlation")
    for i, helper in enumerate(helpers):
        row = await start(client, path, owner, helper.id, kind="en_route" if i == 1 else "in",
                          note="Private note", task_label="Private duty", travel_minutes=i)
        if i == 2:
            await change(client, path, owner, row, "out")
        if i == 3:
            await request(client, "POST", f"{path}/tags/{row['id']}/void", owner,
                          {"channel": "paper", "version": 1, "reason": "Private correction"})
    guest = await request(client, "POST", path + "/guests", owner,
                          {"name": "Private visitor", "email": "visitor@example.com"}, 201)
    await start(client, path, owner, guest["membership_id"], place=MOBILE)
    # Coincident IDs must not put this connection in the public net's stats.
    assert net.id == board["id"]
    async with socket(board["id"], owner):
        assert await net_outputs(client, net, owner) == baseline


async def test_closing_a_linked_net_never_changes_board(client, db, owner):
    team = await create_team(db, owner, name="County")
    net = Net(team_id=team.id, name="Radio", owner_id=owner.id, status=NetStatus.ACTIVE,
              started_at=NOW - timedelta(minutes=20))
    db.add(net)
    await db.commit()
    path, board = await opened(client, team, owner, net_id=net.id)
    await start(client, path, owner, board["my_membership_id"])
    before = await request(client, "GET", path, owner)
    await close_net_and_notify(db, net, owner, send_log=False, post_chat_message=False)
    assert net.status == NetStatus.CLOSED
    assert await request(client, "GET", path, owner) == before
