"""Which online accounts a net's public stats may name.

GET /nets/{id}/stats needs no sign-in. Until 2026-12-01 it returned the user
id of every signed-in account connected to the net's WebSocket, and the
public profile popup (GET /users/{id}/popup) turns an id into a callsign, so
anyone could list who was watching a net, including people who never checked
in. The stats now name only accounts the net already shows in public: a
check-in, a net role (GET /nets/{id}/roles is public), or a chat message
(GET /chat/nets/{id}/messages is public). Those are the only accounts the
app draws an online dot for: check-in rows, the roles dialog, chat authors
and the @mention list.

Everyone else connected still counts in online_count, unnamed.
"""
from typing import Iterable, List, Set

from sqlalchemy import select, union
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ChatMessage, CheckIn, NetRole


async def public_participant_ids(db: AsyncSession, net_id: int) -> Set[int]:
    """Account ids the net already names in public: checked in, holding a
    net role, or the author of a chat message on it."""
    query = union(
        select(CheckIn.user_id).where(CheckIn.net_id == net_id, CheckIn.user_id.is_not(None)),
        select(NetRole.user_id).where(NetRole.net_id == net_id, NetRole.user_id.is_not(None)),
        select(ChatMessage.user_id).where(ChatMessage.net_id == net_id, ChatMessage.user_id.is_not(None)),
    )
    return set((await db.execute(query)).scalars().all())


async def visible_online_user_ids(
    db: AsyncSession, net_id: int, online_user_ids: Iterable[int]
) -> List[int]:
    """The online accounts the public stats may name, sorted."""
    online = set(online_user_ids)
    if not online:
        return []
    return sorted(online & await public_participant_ids(db, net_id))
