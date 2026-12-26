"""Reopening a net that closed by mistake, or closed itself while it was
still running (POST /nets/{id}/reopen).

The net carries on: same start time, check-ins, chat and roles, and no second
"net is starting" email. Never do this through start_net, which works out a
new start time (tests/test_net_start_terminal_status.py).

Within a few minutes of the close its log hasn't gone out yet
(net_log_due.py), so nobody was told: the app calls that Undo, and it isn't
one of the day's reopenings.

If its log had gone out, the next one replaces it. Net.log_replaces_sent_at
keeps when that was, and the email, the ICS-309 and the report say so. If
nothing in the log changed before the net closed again, no second log is sent
and the net gets its earlier close time back (settle_reclose).
"""
import hashlib
import json
import logging
from dataclasses import asdict, is_dataclass
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Optional

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditEvent, CheckInRevision, Net, NetStatus
from app.services.log_corrections import DOCUMENT_CHECK_IN_FIELDS, snapshot_check_in
from app.services.net_claim import claim_net, reload_net

if TYPE_CHECKING:
    from app.services.net_closure import NetLog

logger = logging.getLogger(__name__)

# After this it is a finished net from another day, not one closed by mistake.
REOPEN_WINDOW = timedelta(hours=24)
# Each close with a changed log emails the net's list again, so reopening has a limit.
REOPENS_PER_DAY = 5


def _aware(value: Optional[datetime]) -> Optional[datetime]:
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value


def reopen_until(net: Net) -> Optional[datetime]:
    """When a closed net stops being reopenable; None when it never was."""
    if net.status != NetStatus.CLOSED or net.close_recorded_at is None or net.closed_at is None:
        return None
    return _aware(net.close_recorded_at) + REOPEN_WINDOW


def can_reopen(net: Net, now: Optional[datetime] = None) -> bool:
    """Whether the net itself can be reopened; who may is permissions.may_close_net."""
    until, now = reopen_until(net), now or datetime.now(timezone.utc)
    return until is not None and until - REOPEN_WINDOW <= now <= until


async def reopened_too_often(db: AsyncSession, net: Net) -> bool:
    since = datetime.now(timezone.utc) - timedelta(days=1)
    return (await db.scalar(select(func.count(AuditEvent.id)).where(
        AuditEvent.action == "net.reopened", AuditEvent.net_id == net.id, AuditEvent.created_at >= since))) >= REOPENS_PER_DAY


def _settled(value):
    """*value* in a form that json writes the same way every time. Lists are
    sorted too: several come from the database in no set order."""
    if is_dataclass(value):
        value = asdict(value)
    if isinstance(value, dict):
        return {str(k): _settled(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return sorted((_settled(v) for v in value), key=lambda v: json.dumps(v, sort_keys=True))
    return value if value is None or isinstance(value, (str, int, float)) else str(value)


def log_digest(log: "NetLog") -> Optional[str]:
    """A fingerprint of what the net's log emails say, plain and ICS-309, and
    of its check-ins, apart from the app's own chat lines ("Net has been
    closed by ..."). *log* is loaded while the net is closed in the database.
    None when it can't be worked out, which counts as a changed log: it must
    never stop one going out."""
    try:
        return _digest(log)
    except Exception:
        logger.exception("Comparing the log of net %s failed", log.net.id)
        return None


def _digest(log: "NetLog") -> str:
    from app.services.report_sections import sections_for_recipient
    net = log.net
    system = {m.message for m in log.chat_messages if m.is_system}
    emails = []
    for prefers_ics309 in (False, True):
        fmt, sections = sections_for_recipient(net, log.has_sites, prefers_ics309)
        said = log.email_kwargs(None, fmt, sections)
        said.pop("replaces", None)
        said["chat_messages"] = [m for m in said.get("chat_messages") or [] if m["callsign"] != "System"]
        said["log_entries"] = [r for r in said.get("log_entries") or [] if r.get("message") not in system]
        emails.append([fmt, said])
    rows = [{k: v for k, v in snapshot_check_in(c).items() if k in DOCUMENT_CHECK_IN_FIELDS or k == "id"}
            for c in log.sorted_check_ins]
    shown = [emails, rows, net.announcements, log.ncs_callsign]
    return hashlib.sha256(json.dumps(_settled(shown), sort_keys=True).encode()).hexdigest()


async def claim_reopen(db: AsyncSession, net: Net) -> Optional[Net]:
    """Take the net's closing, so only one of two people reopening it at once
    does, and read the net again as it stands now. None when somebody else
    got there first, or the net was archived or closed again meanwhile. The
    database holds other writers off until the caller commits."""
    net_id = net.id
    if not await claim_net(db, net, close_recorded_at=None):
        await db.rollback()
        return None
    return await reload_net(db, net_id)


async def reopen(db: AsyncSession, net: Net, now: Optional[datetime] = None) -> None:
    """Put *net* (from claim_reopen) back on the air. Leaves the commit to the caller."""
    now = now or datetime.now(timezone.utc)
    sent_at = net.log_sent_at
    # log_sent_at is empty while the log waits to go, and is stamped just
    # before the first email. One reopened that quickly reached nobody, so
    # there is nothing to replace.
    if sent_at is not None and net.log_emailed_at is not None:
        # What the email said, not what the log says now: it may have been
        # edited since. A correction to a check-in clears it
        # (record_check_in_changes), so then the next always goes.
        net.reopen_state = json.dumps({
            "digest": net.log_emailed_digest, "closed_at": _aware(net.closed_at).isoformat(), "log_sent_at": _aware(sent_at).isoformat(),
            "log_emailed_at": _aware(net.log_emailed_at).isoformat(), "paused_seconds": net.total_paused_seconds or 0,
            "replaces": _aware(net.log_replaces_sent_at).isoformat() if net.log_replaces_sent_at else None,
        })
        net.log_replaces_sent_at = sent_at
    if sent_at is not None:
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
    net.log_sent_at = net.log_revision = net.log_emailed_at = net.log_emailed_digest = None
    net.log_held_since = net.log_held_by_user_id = net.log_hold_reminded_at = net.log_hold_send_at = None
    net.log_due_at = net.log_due_user_id = None
    net.reopened_at = now


async def settle_reclose(db: AsyncSession, net: Net, *, keep_as_sent: bool) -> bool:
    """Called as a net closes, after its status, closed_at and started_at are
    set. True when the log already sent still stands: the net gets back its
    earlier close and nothing is emailed. keep_as_sent is False when the
    closer chose to finish the log later or gave an earlier end, which always
    makes a new one."""
    if not net.reopen_state:
        return False
    state, net.reopen_state = json.loads(net.reopen_state), None
    if not keep_as_sent or state["digest"] is None:
        return False
    # An earlier close's figures stand with it, so time paused since the
    # reopening isn't in the comparison.
    now_closed = (net.closed_at, net.total_paused_seconds, net.paused_at)
    net.closed_at = datetime.fromisoformat(state["closed_at"]).replace(tzinfo=None)
    net.total_paused_seconds, net.paused_at = state["paused_seconds"], None
    # Who is credited as NCS is worked out from the net's status in the
    # database, and sessions here never flush by themselves.
    await db.flush()
    from app.services.net_closure import load_net_log
    try:
        digest = log_digest(await load_net_log(db, net))
    except Exception:  # as in log_digest: it must never stop a net closing
        logger.exception("Reading the log of net %s to compare it failed", net.id)
        digest = None
    if digest != state["digest"]:
        net.closed_at, net.total_paused_seconds, net.paused_at = now_closed
        return False
    net.log_sent_at = datetime.fromisoformat(state["log_sent_at"])
    net.log_emailed_at = datetime.fromisoformat(state["log_emailed_at"])
    net.log_emailed_digest = state["digest"]
    net.log_revision = 0
    net.log_replaces_sent_at = datetime.fromisoformat(state["replaces"]) if state["replaces"] else None
    return True
