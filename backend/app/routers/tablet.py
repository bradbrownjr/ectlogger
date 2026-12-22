"""What a paired sign-in tablet may call, and nothing else (M1A-10).

These routes take the tablet's key in its own header and never look at an
account: do not add get_current_user, or any route that takes one, to this
file, and do not read KEY_HEADER anywhere else. There is no WebSocket; the
tablet asks again on a timer.

Search is a POST so that a name somebody typed is never in an access log.
"""
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from slowapi import Limiter
from sqlalchemy.ext.asyncio import AsyncSession

from app import schemas as S
from app.database import get_db
from app.routers.teams_tag_boards import _commit_and_broadcast
from app.security import get_client_ip
from app.teams import tag_devices as devices

router = APIRouter(prefix="/tablet", tags=["sign-in tablet"])
Db = Annotated[AsyncSession, Depends(get_db)]
KEY_HEADER = "X-Tag-Device-Key"

# ========== LIMITS ==========
# Codes, per address. At 50 an hour a 45-bit code that lasts ten minutes is out of
# reach, and an administrator who mistypes one still gets plenty of tries.
PAIR_LIMIT = "10/minute;50/hour"
# Searches, per tablet. The screen waits for a pause in typing, so one person
# takes two or three: 20 a minute is seven or more people a minute, and 200 an
# hour is about eighty. Trying all 676 pairs of letters takes over three hours.
# This slows copying a roster, it doesn't prevent it: a hundred names is 13
# searches at the very least, and somebody guessing well may need about 150.
SEARCH_LIMIT = "20/minute;200/hour"
TAG_LIMIT = "30/minute"
# The screen asks every 20 seconds, or every 5 while it can't connect.
STATE_LIMIT = "60/minute"


def _device_key(request: Request) -> str:
    """Counted by the device the dependency found, so a made-up key never
    gets a count of its own."""
    return f"tag-device:{request.state.tag_device_id}"


_limiter = Limiter(key_func=get_client_ip, key_style="endpoint")


# ========== CREDENTIAL ==========

async def paired_tablet(request: Request, response: Response, db: Db) -> devices.Tablet:
    """The only way in. Read on every request, so a revoked tablet stops at once."""
    tablet = await devices.authenticate(db, request.headers.get(KEY_HEADER))
    request.state.tag_device_id = tablet.access.device_id
    response.headers["Cache-Control"] = "private, no-store"
    return tablet


PairedTablet = Annotated[devices.Tablet, Depends(paired_tablet)]


@router.post("/pair", response_model=S.TabletKey, status_code=201)
@_limiter.limit(PAIR_LIMIT)
async def pair(request: Request, response: Response, data: S.TabletPair, db: Db):
    """Trade a pairing code for this device's key. The key is sent this once."""
    key = await devices.pair(db, data.code)
    await db.commit()
    response.headers["Cache-Control"] = "private, no-store"
    return dict(key=key)


# ========== READS ==========

@router.get("", response_model=S.TabletState)
@_limiter.limit(STATE_LIMIT, key_func=_device_key)
async def state(request: Request, tablet: PairedTablet, db: Db):
    """The team's name, this tablet's name, and the open meeting if there is one."""
    return await devices.state(db, tablet)


@router.post("/search", response_model=S.TabletPeople)
@_limiter.limit(SEARCH_LIMIT, key_func=_device_key)
async def search(request: Request, data: S.TabletSearch, tablet: PairedTablet, db: Db):
    """Up to eight people whose name or callsign matches, and what a tap would do."""
    return await devices.search(db, tablet, data.text)


# ========== THE ONE WRITE ==========

@router.post("/tag", response_model=S.TabletTagged)
@_limiter.limit(TAG_LIMIT, key_func=_device_key)
async def tag(request: Request, data: S.TabletTag, tablet: PairedTablet, db: Db):
    """Tag one person in or out, now, recorded as made at this tablet."""
    board, row, result = await devices.tag(db, tablet, data.person)
    await _commit_and_broadcast(db, board, row=row)
    return result
