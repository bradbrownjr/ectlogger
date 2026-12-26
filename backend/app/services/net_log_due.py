"""The few minutes between a net closing and its log being emailed, when the
close can be undone with nobody told (Brad, 2026-12-25).

close_net_and_notify (services/net_closure.py) sets Net.log_due_at instead of
sending. The log then goes out once, by whichever comes first:

- LogDueService below, when the time comes
- Send now (POST /nets/{id}/send-log)
- archiving the net

Reopening the net before that clears it (services/net_reopen.py): that is
Undo. Each takes the net with a conditional update, so only one of them wins.

Until it goes Net.log_sent_at is empty, so a correction made in the wait is
simply in the log and isn't numbered (services/log_corrections.py). Nothing
else about a held log (Net.log_held_since) applies: this one needs nobody's
attention.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.logger import logger
from app.models import Net, NetStatus, User
from app.services.net_claim import claim_net

# How long a close can be undone before anyone is emailed. Zero sends at once.
CLOSE_LOG_WAIT = timedelta(minutes=5)


def wait_for_undo(net: Net, actor: Optional[User]) -> bool:
    """Have *net*'s log, as it closes, go out after CLOSE_LOG_WAIT. False when
    there is no wait and the caller sends it."""
    if not CLOSE_LOG_WAIT:
        return False
    net.log_due_at = datetime.now(timezone.utc) + CLOSE_LOG_WAIT
    net.log_due_user_id = actor.id if actor else None
    return True


async def release_due_log(db: AsyncSession, net: Net, **values) -> bool:
    """End *net*'s wait as its log is sent, setting *values* on it too. Leaves
    the commit to the caller. False when that wait is over: the log went, or
    the net was reopened or archived, since *net* was read. Read
    net.log_due_user_id first: this clears it."""
    if net.log_due_at is None or not await claim_net(
        db, net, Net.status == net.status, Net.log_due_at == net.log_due_at,
        log_due_at=None, log_due_user_id=None, log_sent_at=datetime.now(timezone.utc), log_revision=0, **values,
    ):
        return False
    await db.refresh(net, ["log_due_at", "log_due_user_id", "log_sent_at", "log_revision", *values])
    return True


async def email_released_log(bind, net_id: int, closer_id: Optional[int], closing: Optional[datetime]) -> None:
    """Email a log release_due_log let go, then ask about check-out times that
    weren't recorded, which waits with it: a net is asked about those once, so
    a close that was undone mustn't use it up. Never raises. Opens its own
    sessions, for a request's background tasks and for the loop alike."""
    from app.services.long_stays import ask_about_long_stays
    from app.services.net_closure import email_net_log
    await email_net_log(bind, net_id, user_id=closer_id, closing=closing)
    try:
        async with AsyncSession(bind, expire_on_commit=False) as db:
            net = await db.get(Net, net_id)
            # Reopened meanwhile? The next close asks.
            if net is not None and net.log_sent_at is not None:
                closer = await db.get(User, closer_id) if closer_id is not None else None
                await ask_about_long_stays(db, [net], closer=closer)
    except Exception as exc:
        logger.error("LOG_DUE", f"Asking about long stays on net {net_id} failed: {exc}")


async def tell_viewers_it_went(net: Net) -> None:
    """Take the notice, and its Undo, off the pages open on *net*."""
    from app.main import manager
    await manager.broadcast({
        "type": "net_status_change",
        "data": {"net_id": net.id, "status": net.status.value, "log_held": False},
    }, net.id)


async def send_due_logs(db: AsyncSession, now: Optional[datetime] = None) -> int:
    """Send each log whose wait is over. Returns how many went. A net the
    schedule's next one archived meanwhile still sends its own."""
    now = now or datetime.now(timezone.utc)
    ids = (await db.scalars(select(Net.id).where(Net.log_due_at.is_not(None), Net.log_due_at <= now)
                            .order_by(Net.log_due_at))).all()
    await db.commit()
    sent = 0
    for net_id in ids:
        try:
            # Read on its turn: sending the ones before it takes a while.
            net = await db.get(Net, net_id, populate_existing=True)
            if net is None or net.status in (NetStatus.ACTIVE, NetStatus.LOBBY):
                await db.commit()
                continue
            closer_id = net.log_due_user_id
            released = await release_due_log(db, net)
            await db.commit()
            if not released:
                continue
            await tell_viewers_it_went(net)
            await email_released_log(db.bind, net_id, closer_id, net.close_recorded_at)
            sent += 1
        except Exception as exc:
            await db.rollback()
            logger.error("LOG_DUE", f"Sending the log of net {net_id} failed: {exc}")
    return sent


class LogDueService:
    """A loop of its own, not one more check in ncs_reminder_service.py: that
    one runs its checks in a row, and one that fails or takes long would hold
    up every closing email. A wait that ran out while the server was down is
    sent when it starts."""

    INTERVAL_SECONDS = 15

    def __init__(self):
        self._task: Optional[asyncio.Task] = None

    async def start(self):
        if self._task is None:
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self):
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self):
        from app.database import AsyncSessionLocal
        while True:
            await asyncio.sleep(self.INTERVAL_SECONDS)
            try:
                async with AsyncSessionLocal() as db:
                    await send_due_logs(db)
            except Exception as exc:
                logger.error("LOG_DUE", f"Looking for logs to send failed: {exc}")


log_due_service = LogDueService()
