"""Reopening a net that closed by mistake, or closed itself while it was
still running (POST /nets/{id}/reopen).

The net carries on: same start time, check-ins, chat and roles, and no second
"net is starting" email. Never do this through start_net, which works out a
new start time (tests/test_net_start_terminal_status.py).

If its log had gone out, the next one replaces it. Net.log_replaces_sent_at
keeps when that was, and the email, the ICS-309 and the report say so. If
nothing in the log changed before the net closed again, no second log is sent
and the net gets its earlier close time back (settle_reclose).
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditEvent, CheckInRevision, Net, NetStatus
from app.services.log_corrections import DOCUMENT_CHECK_IN_FIELDS, snapshot_check_in

# After this it is a finished net from another day, not one closed by mistake.
REOPEN_WINDOW = timedelta(hours=24)
# Each close with a changed log emails the net's list again, so reopening has a limit.
REOPENS_PER_DAY = 5


def _aware(value: Optional[datetime]) -> Optional[datetime]:
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value


def can_reopen(net: Net, now: Optional[datetime] = None) -> bool:
    """Whether the net itself can be reopened; who may is permissions.may_close_net."""
    return (net.status == NetStatus.CLOSED and net.closed_at is not None
            and (now or datetime.now(timezone.utc)) - _aware(net.closed_at) <= REOPEN_WINDOW)


async def reopened_too_often(db: AsyncSession, net: Net) -> bool:
    since = datetime.now(timezone.utc) - timedelta(days=1)
    return (await db.scalar(select(func.count(AuditEvent.id)).where(
        AuditEvent.action == "net.reopened", AuditEvent.net_id == net.id, AuditEvent.created_at >= since))) >= REOPENS_PER_DAY


async def _log_digest(db: AsyncSession, net: Net) -> str:
    """A fingerprint of everything the net's log shows apart from the app's
    own chat lines ("Net has been closed by ..."). Read while closed_at holds
    the first close, so times are written the same way in both."""
    from app.services.net_closure import load_net_log
    log = await load_net_log(db, net)
    shown = dict(log.payload(None))
    shown["chat_messages"] = [m for m in shown["chat_messages"] if m["callsign"] != "System"]
    system = {m.message for m in log.chat_messages if m.is_system}
    shown["ics309_rows"] = [r for r in shown["ics309_rows"] if r.get("message") not in system]
    shown["rows"] = [{k: v for k, v in snapshot_check_in(c).items() if k in DOCUMENT_CHECK_IN_FIELDS or k == "id"}
                     for c in log.sorted_check_ins]
    shown["net"] = [net.name, net.description, net.announcements, log.ncs_name, log.ncs_callsign]
    return hashlib.sha256(json.dumps(shown, sort_keys=True, default=str).encode()).hexdigest()


async def reopen(db: AsyncSession, net: Net, now: Optional[datetime] = None) -> None:
    """Put *net* (can_reopen, with frequencies and check-ins loaded) back on
    the air. Leaves the commit to the caller."""
    now = now or datetime.now(timezone.utc)
    sent_at = net.log_sent_at
    if sent_at is not None:
        # A log corrected after it went out isn't the one people have, so the
        # next one always goes.
        digest = None if net.log_revision else await _log_digest(db, net)
        net.reopen_state = json.dumps({
            "digest": digest, "closed_at": _aware(net.closed_at).isoformat(), "log_sent_at": _aware(sent_at).isoformat(),
            "replaces": _aware(net.log_replaces_sent_at).isoformat() if net.log_replaces_sent_at else None,
        })
        net.log_replaces_sent_at = sent_at
        # Corrections to the log being replaced stay on record, out of the
        # way of the next log's own numbering, which starts at 1 again.
        await db.execute(update(CheckInRevision).where(
            CheckInRevision.net_id == net.id, CheckInRevision.revision > 0).values(revision=-CheckInRevision.id))
    started, closed = _aware(net.started_at), _aware(net.closed_at)
    if started is None or started >= closed:
        # Closed from the lobby before its start time, which the close copied
        # in as the start (net_closure.py).
        net.status, net.started_at = NetStatus.LOBBY, None
    else:
        net.status = NetStatus.ACTIVE
    net.closed_at = None
    net.delete_after = None  # a demo net's clock starts again when it closes
    net.log_sent_at = net.log_revision = None
    net.log_held_since = net.log_held_by_user_id = net.log_hold_reminded_at = net.log_hold_send_at = None
    net.reopened_at = now


async def settle_reclose(db: AsyncSession, net: Net, *, keep_as_sent: bool) -> bool:
    """Called as a net closes, after its status and closed_at are set. True
    when the log already sent still stands: the net gets back its earlier
    close and nothing is emailed. keep_as_sent is False when the closer chose
    to finish the log later or gave an earlier end, which always makes a new one."""
    if not net.reopen_state:
        return False
    state, net.reopen_state = json.loads(net.reopen_state), None
    if not keep_as_sent or state["digest"] is None:
        return False
    closed_at, started_at = net.closed_at, net.started_at
    net.closed_at = datetime.fromisoformat(state["closed_at"]).replace(tzinfo=None)
    if net.started_at is None or await _log_digest(db, net) != state["digest"]:
        net.closed_at, net.started_at = closed_at, started_at
        return False
    net.log_sent_at = datetime.fromisoformat(state["log_sent_at"])
    net.log_revision = 0
    net.log_replaces_sent_at = datetime.fromisoformat(state["replaces"]) if state["replaces"] else None
    return True
