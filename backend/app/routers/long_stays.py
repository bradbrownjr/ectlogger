"""Check-out times for long stays nobody ended (services/long_stays.py).

GET reads the list, for the Close window on a running net and from the net's
page afterwards. POST answers on a closed or archived net; on a running one
the answers go with POST /nets/{id}/close. Mounted under /nets by
routers/nets.py.
"""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_net_event
from app.database import get_db
from app.dependencies import get_current_user
from app.models import Net, NetStatus, User
from app.permissions import NetAccess, may_close_net, may_confirm_stays, may_edit_net, net_access
from app.schemas import LongStay, LongStayPerson, LongStaysRequest, LongStaysResponse
from app.services.log_corrections import record_check_in_changes
from app.services.long_stays import (
    ENDED, LONG_STAY, RowChanges, as_utc, apply_answers, check_end, last_check_in, load_chats, load_people_to_ask,
    load_rows, move_check_outs_to_end, net_start,
)

router = APIRouter()

RUNNING = (NetStatus.ACTIVE, NetStatus.LOBBY)


def _may_change_end(access: NetAccess, net: Net) -> bool:
    """Closing the net says when it ended; afterwards it is an edit to the
    net, by the same people as Edit Net's start and end times."""
    return may_close_net(access) if net.status in RUNNING else may_edit_net(access)


async def _load(db: AsyncSession, net_id: int, user: User) -> tuple:
    net = (await db.execute(select(Net).where(Net.id == net_id))).scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    access = await net_access(db, net, user)
    if not may_confirm_stays(access):
        raise HTTPException(status_code=403, detail="Not authorized to fix this net's check-out times")
    return net, access


async def _response(db: AsyncSession, net: Net, rows: list, access: NetAccess,
                    ended_at: Optional[datetime] = None, already: Optional[list] = None) -> LongStaysResponse:
    end = ended_at or (as_utc(net.closed_at) if net.status in ENDED and net.closed_at
                       else datetime.now(timezone.utc))
    people = await load_people_to_ask(db, net, rows, end)
    last = last_check_in(rows)
    return LongStaysResponse(
        people=[LongStayPerson(callsign=p.callsign, name=p.name, stays=[LongStay(
            check_in_ids=[r.id for r in s.rows], started_at=s.started_at, ended_at=s.ended_at,
            seconds=int(s.duration.total_seconds()), last_heard_at=s.last_heard_at, last_heard_in=s.last_heard_in,
            suggested_at=s.suggested_at, earliest_at=s.earliest_at, latest_at=s.latest_at,
        ) for s in p.stays]) for p in people],
        started_at=net_start(net, rows),
        ended_at=end,
        earliest_end=as_utc(last.checked_in_at) if last else None,
        can_change_end=_may_change_end(access, net),
        check_outs_after_end=sum(1 for r in rows if r.checked_out_at and as_utc(r.checked_out_at) > end),
        already_answered=already or [],
        long_stay_hours=int(LONG_STAY.total_seconds() // 3600),
    )


@router.get("/{net_id}/long-stays", response_model=LongStaysResponse)
async def get_long_stays(
    net_id: int,
    ended_at: Optional[datetime] = Query(None, description="Read the list as if the net had ended then"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Stations with a long stay nobody has answered for, on any net that is
    running, closed or archived, whether or not anyone was asked about it.
    Changes nothing. 403 unless may_confirm_stays; 400 for an impossible
    ended_at (services/long_stays.py::check_end)."""
    net, access = await _load(db, net_id, current_user)
    if net.status not in RUNNING + ENDED:
        raise HTTPException(status_code=400, detail="This net hasn't run")
    rows = await load_rows(db, net_id)
    end = check_end(net, rows, ended_at, datetime.now(timezone.utc)) if ended_at else None
    return await _response(db, net, rows, access, end)


@router.post("/{net_id}/long-stays", response_model=LongStaysResponse)
async def answer_long_stays(
    net_id: int,
    body: LongStaysRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save answers, and a corrected end for the net if one is given, on a
    closed or archived net. Returns the list as it is afterwards.

    Everything one request changes counts as one correction to a sent log.
    An answer for a station somebody else already answered for is skipped and
    named in already_answered. The log is never emailed again."""
    net, access = await _load(db, net_id, current_user)

    # Two people can have the list open. This write makes the second wait for
    # the first to commit, and what follows then reads what the first saved
    # (log_corrections.lock_sent_log, which covers sent logs only).
    await db.execute(update(Net).where(Net.id == net_id).values(closed_at=Net.closed_at)
                     .execution_options(synchronize_session=False))
    await db.refresh(net)
    # After the wait, since the net may have been reopened during it
    if net.status not in ENDED or net.closed_at is None:
        raise HTTPException(status_code=400, detail="Check-out times are fixed once the net is closed")
    if body.ended_at is not None and not _may_change_end(access, net):
        raise HTTPException(status_code=403, detail="Not authorized to change when this net ended")
    rows = await load_rows(db, net_id)

    now = datetime.now(timezone.utc)
    changes = RowChanges()
    details = {}
    if body.ended_at is not None:
        end = check_end(net, rows, body.ended_at, now)
        # Move first, so an answer is judged against the corrected end
        details["check_outs_moved"] = move_check_outs_to_end(rows, end, changes)
        details["ended_at"] = end
        net.closed_at = end.replace(tzinfo=None)
    already = apply_answers(net, rows, await load_chats(db, net_id), body.answers, current_user, now, changes)

    changed = changes.as_list()
    if changed or body.ended_at is not None:
        await record_check_in_changes(db, net, current_user, changed)
        record_net_event(db, "net.check_out_times_fixed", current_user, net,
                         details={"rows": len(changed), **details})
    await db.commit()

    if changed or body.ended_at is not None:
        from app.main import manager
        await manager.broadcast({"type": "status_change", "data": {"net_id": net_id}}, net_id)
        if body.ended_at is not None:
            await manager.broadcast({
                "type": "net_status_change",
                "data": {"net_id": net_id, "status": net.status.value},
            }, net_id)
    return await _response(db, net, await load_rows(db, net_id), access, already=already)
