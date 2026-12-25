"""Holding a net still while one request changes its state.

A request reads a net, decides, then writes, and another can close, reopen or
delete the net in between. claim_net is the first write of every such change
(close, reopen, delete, send its log, move its end): a conditional UPDATE that
fails when the net is no longer as it was read, and makes everybody else wait
until the caller commits. Read what the change depends on after it, with
reload_net, since the copy in the session is from before.
"""
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import CheckIn, Net


NET_CHANGED = "This net changed a moment ago. Refresh the page and try again."


async def claim_net(db: AsyncSession, net: Net, *conditions, **values) -> bool:
    """Whether *net* is still in the run and the closing it was read in (it may
    have closed and been reopened since), and in the same
    status (or, when given, meeting *conditions* instead). Sets *values* on
    it. After False the caller must end the transaction before going on."""
    claimed = await db.execute(update(Net).where(
        Net.id == net.id, Net.close_recorded_at == net.close_recorded_at,
        Net.reopened_at == net.reopened_at,
        *(conditions or (Net.status == net.status,)),
    ).values(values or {"status": Net.status}).execution_options(synchronize_session=False))
    return claimed.rowcount == 1


async def claim_or_409(db: AsyncSession, net: Net) -> None:
    """claim_net for a request that changes *net*'s status: 409 when somebody
    else changed it first."""
    if not await claim_net(db, net):
        raise HTTPException(status_code=409, detail=NET_CHANGED)


async def reload_net(db: AsyncSession, net_id: int) -> Optional[Net]:
    """The net as the database has it now, over the session's older copy, with
    the frequencies and check-ins its log is built from."""
    return (await db.execute(
        select(Net).options(
            selectinload(Net.frequencies),
            selectinload(Net.check_ins).selectinload(CheckIn.frequency),
        ).where(Net.id == net_id).execution_options(populate_existing=True)
    )).scalar_one_or_none()
