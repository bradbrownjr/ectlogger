"""Deleting an account leaves nothing naming its id (app/services/account_delete.py).

SQLite gives the id to the next new account, which until 2026-12-26 could
inherit the deleted one's NCS role on a net. The first test makes a row in
every table that names an account, from the models, so a table added later is
covered."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import (
    AuditEvent, ChatImage, ChatMessage, CheckIn, Net, NetCallsignRole, NetRole, NetStatus, NetTemplate,
    NCSRotationMember, NCSScheduleOverride, StationStatus, TemplateStaff, User,
)
from app.permissions import check_net_permission
from app.routers import users as users_router
from app.services.account_delete import account_columns
from tests.conftest import auth_headers
from tests.test_demo_nets import _dangling_references, _ensure_row

NOW = datetime(2026, 12, 26, 18, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def avatars(tmp_path, monkeypatch):
    monkeypatch.setattr(users_router, "AVATAR_DIR", tmp_path)
    return tmp_path


async def _account(db, callsign):
    user = User(email=f"{callsign.lower()}@example.com", callsign=callsign, name=callsign, oauth_provider="magic_link",
                oauth_id=f"{callsign.lower()}@example.com", is_active=True)
    db.add(user)
    await db.commit()
    return user


async def _net(db, owner, status=NetStatus.ACTIVE, **fields):
    net = Net(name="Net", owner_id=owner.id, status=status, **fields)
    db.add(net)
    await db.flush()
    return net


async def _delete(client, admin, user_id):
    response = await client.delete(f"/api/users/{user_id}", headers=auth_headers(admin))
    assert response.status_code == 204, response.text


@pytest.mark.asyncio
async def test_nothing_names_a_deleted_account(client, db, admin, owner, avatars):
    gone = await _account(db, "W1OLD")
    gone_id, owner_id = gone.id, owner.id
    net = await _net(db, owner)
    net_id = net.id
    template = NetTemplate(name="Weekly", owner_id=owner.id)
    db.add(template)
    await db.commit()
    template_id = template.id
    made, fixed = {}, {"users": gone_id, "nets": net_id, "net_templates": template_id}
    tables = {table.name: table for table, _, _ in account_columns()}
    assert len(tables) > 80
    for table in tables.values():
        await _ensure_row(db, table, made, fixed, {})
    # The rows already there name it too, in every column that can.
    for table, column, _ in account_columns():
        if table.name in ("nets", "net_templates"):
            await db.execute(table.update().values({column.name: gone_id}))
    await db.commit()
    assert await _dangling_references(db) == []
    (avatars / f"{gone_id}.jpg").write_bytes(b"jpg")

    await _delete(client, admin, gone_id)

    db.expire_all()
    for table, column, _ in account_columns():
        assert (await db.execute(select(column).where(column == gone_id))).first() is None, f"{table.name}.{column.name}"
    assert await _dangling_references(db) == []
    assert await db.get(Net, net_id) is not None and await db.get(NetTemplate, template_id) is not None
    assert await db.get(User, owner_id) is not None
    assert not (avatars / f"{gone_id}.jpg").exists()


@pytest.mark.asyncio
async def test_the_next_account_inherits_nothing(client, db, admin, owner):
    gone = await _account(db, "W1OLD")
    gone_id = gone.id
    live = await _net(db, owner)
    ended = await _net(db, owner, NetStatus.CLOSED)
    stepped_down = await _net(db, owner, NetStatus.CLOSED)
    template = NetTemplate(name="Weekly", owner_id=owner.id)
    db.add(template)
    await db.flush()
    db.add_all([
        NetRole(net_id=live.id, user_id=gone_id, role="NCS"),
        NetRole(net_id=ended.id, user_id=gone_id, role="NCS", assigned_at=NOW),
        NetRole(net_id=stepped_down.id, user_id=gone_id, role="NCS", is_active=False),
        CheckIn(net_id=ended.id, user_id=gone_id, name="Pat", location="Gorham, ME", callsign="W1OLD",
                status=StationStatus.CHECKED_IN),
        TemplateStaff(template_id=template.id, user_id=gone_id, is_co_manager=True),
        ChatMessage(net_id=ended.id, user_id=owner.id, message="@W1OLD hi",
                    mentioned_user_ids=json.dumps([gone_id, owner.id])),
        ChatImage(net_id=ended.id, user_id=gone_id, image_path="a", thumb_path="b", mime_type="image/png",
                  width=1, height=1, size_bytes=1),
    ])
    await db.commit()
    live_id, ended_id, owner_id = live.id, ended.id, owner.id
    before = (await client.get(f"/api/nets/{ended_id}", headers=auth_headers(owner))).json()["ncs_callsign"]
    assert before == "W1OLD"

    await _delete(client, admin, gone_id)
    new = await _account(db, "W1NEW")
    assert new.id == gone_id  # the reused id this is about

    db.expire_all()
    await db.refresh(new)
    await db.refresh(owner)
    net = await db.get(Net, live_id)
    assert not await check_net_permission(db, net, new, required_roles=["NCS", "LOGGER", "RELAY"])
    assert (await db.scalars(select(NetRole))).all() == []
    assert (await db.scalars(select(TemplateStaff))).all() == []
    # Who ran the ended net is still on its record, and only there.
    credit = (await db.scalars(select(NetCallsignRole))).all()
    assert [(c.net_id, c.callsign, c.role) for c in credit] == [(ended_id, "W1OLD", "NCS")]
    after = (await client.get(f"/api/nets/{ended_id}", headers=auth_headers(owner))).json()
    assert after["ncs_callsign"] == "W1OLD"
    assert json.loads((await db.scalar(select(ChatMessage))).mentioned_user_ids) == [owner_id]
    assert (await db.scalar(select(ChatImage))).user_id is None
    assert (await db.scalar(select(CheckIn))).callsign == "W1OLD"
    event = await db.scalar(select(AuditEvent).where(AuditEvent.action == "user.deleted"))
    assert event.target_id is None and "W1OLD" in event.target_label


@pytest.mark.asyncio
async def test_a_rotation_goes_on_without_it(client, db, admin, owner):
    """Its place goes, a night it was covering goes back to the rotation
    instead of reading as cancelled, and the next net gets a new NCS."""
    gone, other = await _account(db, "W1OLD"), await _account(db, "W1NXT")
    start = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=23, minute=0, second=0, microsecond=0)
    template = NetTemplate(name="Daily", owner_id=owner.id, schedule_type="daily", fifth_week_user_id=gone.id,
                           schedule_config=json.dumps({"time": "23:00", "timezone": "UTC"}))
    db.add(template)
    await db.flush()
    net = await _net(db, owner, NetStatus.SCHEDULED, template_id=template.id, scheduled_start_time=start)
    db.add_all([
        NCSRotationMember(template_id=template.id, user_id=gone.id, position=1),
        NCSRotationMember(template_id=template.id, user_id=other.id, position=2),
        NCSScheduleOverride(template_id=template.id, scheduled_date=start, original_user_id=other.id,
                            replacement_user_id=gone.id),
        NCSScheduleOverride(template_id=template.id, scheduled_date=start + timedelta(days=9), original_user_id=gone.id),
        NetRole(net_id=net.id, user_id=gone.id, role="NCS", auto_assigned=True),
    ])
    await db.commit()
    other_id, template_id, net_id = other.id, template.id, net.id

    await _delete(client, admin, gone.id)

    db.expire_all()
    assert [m.user_id for m in (await db.scalars(select(NCSRotationMember))).all()] == [other_id]
    left = (await db.scalars(select(NCSScheduleOverride))).all()
    # The night somebody cancelled stays cancelled.
    assert [(o.original_user_id, o.replacement_user_id) for o in left] == [(None, None)]
    fresh = await db.get(NetTemplate, template_id)
    assert fresh.fifth_week_user_id is None and fresh.rotation_anchor_date is not None
    assert [r.user_id for r in (await db.scalars(select(NetRole).where(NetRole.net_id == net_id))).all()] == [other_id]
