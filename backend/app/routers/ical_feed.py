"""Owner management and token-only fetching for the personal calendar feed."""
import hashlib
import secrets
from datetime import datetime, timezone
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_event
from app.auth import decrypt_mfa_secret, encrypt_mfa_secret
from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models import CalendarFeed, User
from app.schemas import CalendarFeedResponse
from app.security import limiter
from app.services.ical_feed import build_calendar_feed, subscribed_schedule_ids

router = APIRouter(prefix="/calendar-feed", tags=["calendar feed"])


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def _owner_response(db: AsyncSession, user_id: int, feed: CalendarFeed | None,
                          response: Response) -> CalendarFeedResponse:
    response.headers["Cache-Control"] = "private, no-store"
    count = len(await subscribed_schedule_ids(db, user_id))
    if feed is None:
        return CalendarFeedResponse(enabled=False, subscribed_schedules=count)
    # A key change can make the stored copy unreadable while the public hash
    # still works. The owner can regenerate or revoke that link.
    token = decrypt_mfa_secret(feed.token_encrypted)
    url = f"{settings.frontend_url.rstrip('/')}/api/calendar-feed/{token}.ics" if token else None
    return CalendarFeedResponse(
        enabled=True, subscribed_schedules=count, url=url, webcal_url=urlsplit(url)._replace(scheme="webcal").geturl() if url else None,
        created_at=feed.created_at, last_fetched_at=feed.last_fetched_at,
    )


@router.get("", response_model=CalendarFeedResponse)
async def get_calendar_feed(
    response: Response, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    """Return the signed-in owner's calendar links and fetch history."""
    feed = await db.scalar(select(CalendarFeed).where(CalendarFeed.user_id == current_user.id))
    return await _owner_response(db, current_user.id, feed, response)


@router.post("", response_model=CalendarFeedResponse)
async def create_calendar_feed(
    response: Response, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    """Issue a fresh link and return it to its owner. Replaces any previous link."""
    # Serialize concurrent issuances on the owner even before a feed exists.
    # SQLite serializes writers at the DELETE. Row-locking databases use FOR UPDATE.
    await db.execute(select(User.id).where(User.id == current_user.id).with_for_update())
    removed = await db.execute(delete(CalendarFeed).where(CalendarFeed.user_id == current_user.id))
    token = secrets.token_urlsafe(32)
    feed = CalendarFeed(
        user_id=current_user.id, token_hash=_token_hash(token), token_encrypted=encrypt_mfa_secret(token),
        created_at=datetime.now(timezone.utc),
    )
    db.add(feed)
    record_event(db, "calendar_feed.regenerated" if removed.rowcount else "calendar_feed.created", current_user)
    await db.commit()
    return await _owner_response(db, current_user.id, feed, response)


@router.delete("", status_code=204)
async def revoke_calendar_feed(
    current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    """Revoke the signed-in owner's link. An already disabled feed also returns 204."""
    removed = await db.execute(delete(CalendarFeed).where(CalendarFeed.user_id == current_user.id))
    if removed.rowcount:
        record_event(db, "calendar_feed.revoked", current_user)
    await db.commit()
    return Response(status_code=204)


def _naive_utc(value: datetime | None) -> datetime | None:
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value and value.tzinfo else value


# RFC 5545 section 8.1 registers .ics as the text/calendar file extension.
# The limit is per IP, and Google fetches every subscriber's feed from a
# shared pool of addresses, so it is set for that rather than for guessing:
# a 256-bit token cannot be guessed at any rate.
@router.get("/{token}.ics", response_class=Response, responses={200: {"content": {"text/calendar": {}}}})
@limiter.shared_limit("120/minute", scope="calendar_feed")
async def fetch_calendar_feed(request: Request, token: str, db: AsyncSession = Depends(get_db)):
    """Return iCalendar for a valid link. The path token is the only credential."""
    digest = _token_hash(token)
    row = (await db.execute(
        select(CalendarFeed.user_id, CalendarFeed.created_at, User.created_at).join(User)
        .where(CalendarFeed.token_hash == digest, User.is_active.is_(True))
    )).first()
    # Account ids are reused (no AUTOINCREMENT), so a link left behind by a
    # deleted account must never read a newer account's schedules: refuse a
    # link created before its account existed (same rule as auth.py's
    # token_issued_to for sign-in tokens).
    if row is None or (row[2] and row[1] and _naive_utc(row[1]) < _naive_utc(row[2])):
        raise HTTPException(status_code=404)
    user_id = row[0]
    now = datetime.now(timezone.utc)
    calendar = await build_calendar_feed(db, user_id, now)
    # A refresh racing regeneration must never mark the new link as fetched.
    fetched = await db.execute(
        update(CalendarFeed).where(CalendarFeed.token_hash == digest).values(last_fetched_at=now)
    )
    if not fetched.rowcount:
        raise HTTPException(status_code=404)
    await db.commit()
    return Response(calendar, media_type="text/calendar; charset=utf-8", headers={"Cache-Control": "private, no-store"})
