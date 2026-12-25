"""
Net pause tracking.

A net with an assigned NCS is considered "paused" whenever none of its
assigned-active NCS operators are currently present (checked in and not
away/checked out) — i.e. the NCS had to step away with no co-NCS covering.
A net with no NCS assigned at all is not "paused" — that's a different,
by-design scenario (an open net running without a claimed NCS).

Transitions are detected and persisted here, server-side, rather than
derived independently by each connected client, so total_paused_seconds is
written exactly once per transition regardless of which mutation
(check-in status change, role change, check-in delete) triggered it.
Call sync_net_pause_state() after any mutation that could change NCS
presence: check-in status update/delete, NCS role toggle/assign/remove.
"""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Net, NetRole, CheckIn, NetStatus, StationStatus
from app.services.net_claim import claim_net

PRESENT_STATUSES = {
    StationStatus.CHECKED_IN, StationStatus.HAS_TRAFFIC, StationStatus.LISTENING,
    StationStatus.RELAY, StationStatus.ANNOUNCEMENTS, StationStatus.MOBILE,
    StationStatus.IN_PERSON,
}


async def sync_net_pause_state(db: AsyncSession, net_id: int) -> None:
    """Recompute whether `net_id` should be paused and persist/broadcast any
    transition. Commits; reopening a net, which must do this in its own
    transaction, uses the parts below instead."""
    result = await db.execute(select(Net).where(Net.id == net_id))
    net = result.scalar_one_or_none()
    if not net or net.status not in (NetStatus.ACTIVE, NetStatus.LOBBY):
        return
    away = await ncs_is_away(db, net_id)
    if away == (net.paused_at is not None):
        return
    # Closed since it was read: a net that has ended isn't paused
    if await claim_net(db, net):
        # Its NCS may have come back, and another request seen to it
        await db.refresh(net, ["paused_at", "total_paused_seconds"])
        changed = set_paused(net, await ncs_is_away(db, net_id))
    else:
        changed = False
    await db.commit()
    if changed:
        await db.refresh(net)
        await broadcast_pause(net)


async def ncs_is_away(db: AsyncSession, net_id: int) -> bool:
    """Whether the net has an NCS and none of them is there. Reads columns, not
    objects, so it never answers from the session's older copies."""
    ncs_result = await db.execute(
        select(NetRole.user_id).where(
            NetRole.net_id == net_id,
            NetRole.role == "NCS",
            NetRole.is_active != False,  # noqa: E712
        )
    )
    ncs_user_ids = set(ncs_result.scalars().all())

    if not ncs_user_ids:
        return False
    checkins_result = await db.execute(
        select(CheckIn.status).where(CheckIn.net_id == net_id, CheckIn.user_id.in_(ncs_user_ids))
    )
    return not any(status in PRESENT_STATUSES for status in checkins_result.scalars().all())


def set_paused(net: Net, away: bool) -> bool:
    """Start or end the net's pause. True when that changed anything."""
    now = datetime.now(timezone.utc)
    if away and net.paused_at is None:
        net.paused_at = now
        return True
    if not away and net.paused_at is not None:
        # SQLite drops tzinfo on round-trip even for DateTime(timezone=True)
        # columns — normalize before subtracting from the aware `now`.
        paused_at = net.paused_at if net.paused_at.tzinfo else net.paused_at.replace(tzinfo=timezone.utc)
        elapsed = (now - paused_at).total_seconds()
        net.total_paused_seconds = (net.total_paused_seconds or 0) + int(elapsed)
        net.paused_at = None
        return True
    return False


async def broadcast_pause(net: Net) -> None:
    from app.main import manager
    await manager.broadcast({
        "type": "net_pause_change",
        "data": {
            "net_id": net.id,
            "paused": net.paused_at is not None,
            "paused_at": net.paused_at.isoformat() if net.paused_at else None,
            "total_paused_seconds": net.total_paused_seconds,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }, net.id)
