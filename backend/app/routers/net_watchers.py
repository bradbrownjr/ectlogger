"""Who is watching a net without checking in (GitHub #20).

GET /nets/{net_id}/watchers, for an active NCS on the net or an admin
(permissions.py::may_see_watchers). The list itself is built in
services/net_watchers.py. Mounted under /nets by routers/nets.py.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Net, User
from app.permissions import may_see_watchers, net_access
from app.schemas import NetWatchersResponse
from app.services.net_watchers import list_watchers

router = APIRouter()


@router.get("/{net_id}/watchers", response_model=NetWatchersResponse)
async def get_net_watchers(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Signed-in viewers with the net open who have not checked in on it.

    Response: `watchers` ([{user_id, callsign, name}], sorted by callsign;
    excludes the requester and anyone who turned on hide_while_watching),
    `hidden_count` (those who did, not checked in) and `guest_count`
    (signed-out viewers). 403 unless may_see_watchers."""
    from app.main import manager

    net = (await db.execute(select(Net).where(Net.id == net_id))).scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    if not may_see_watchers(await net_access(db, net, current_user)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only this net's NCS or an admin can see who is watching",
        )

    return await list_watchers(
        db,
        net_id,
        manager.get_online_users(net_id),
        manager.get_guest_count(net_id),
        current_user.id,
    )
