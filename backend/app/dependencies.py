from fastapi import Depends, HTTPException, status, Request, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional
from datetime import datetime, timezone, timedelta
from app.database import get_db
from app.models import User, UserRole
from app.auth import verify_token, create_access_token, token_issued_to
from app.logger import logger
from app.security import get_client_ip
from app.session_config import get_session_config
from app.admin_mode import (
    ADMIN_MODE_HEADER, ADMIN_MODE_REQUIRED_DETAIL, admin_mode_closes_at, admin_mode_open, load_admin_mode,
)
from app.permissions import is_admin

# auto_error=False on both: get_current_user raises its own 401 for a missing
# or non-Bearer Authorization header. HTTPBearer's built-in error is 403 before
# FastAPI 0.122 and 401 from it, and requirements.txt only sets a floor, so
# beta (0.121) and production (0.123) answered the same request differently
# until 2026-10-01 and two "requires auth" tests failed on beta only.
security = HTTPBearer(auto_error=False)
optional_security = HTTPBearer(auto_error=False)

# ========== BACKGROUND REQUEST MARKER ==========
# Header the frontend sets on requests it makes on a timer rather than because
# the operator did something (see frontend/src/services/api.ts's
# BACKGROUND_REQUEST_CONFIG).
#
# Why: `last_active` is meant to answer "is this person using ECTLogger right
# now" -- it orders the admin user list, and it gates whether production is
# safe to restart. But the navbar's traffic-inbox badge polls every 60s from
# every page, so any logged-in browser tab kept open kept stamping
# `last_active` forever. One user had shown as "active a minute ago",
# continuously, since the day they registered: a tab left open, not a person
# at the keyboard. Requests that arrive on a timer therefore no longer count
# as activity.
#
# Someone quietly watching a live net is still genuinely present even though
# they may click nothing for an hour -- that case is covered by checking for
# nets in active/lobby status, not by this timestamp.
BACKGROUND_REQUEST_HEADER = "X-Background-Request"


def is_background_request(request: Request) -> bool:
    """True when this request was made by a client-side timer, not by the
    operator doing something. Trusted only for activity bookkeeping -- it must
    never be allowed to influence authorization."""
    return request.headers.get(BACKGROUND_REQUEST_HEADER) == "1"


# `last_active` is saved at most this often per account. A write takes SQLite's
# lock and holds up every reader, and a team page opens with about ten
# requests, so stamping each one made four people opening it together fail
# with "database is locked" (ectteams, 2026-12-22). Nothing reads it more
# finely than the pre-deploy check's 15 minutes.
LAST_ACTIVE_EVERY = timedelta(seconds=60)
# When this process last saved each account's stamp, so requests that arrive
# together share one write instead of each finding the stored value old.
_last_active_saved: dict[int, datetime] = {}


def _stamp_last_active(user: User) -> bool:
    """Set `last_active` if it is due. True when there is a change to commit."""
    now = datetime.now(timezone.utc)
    saved = _last_active_saved.get(user.id)
    if user.last_active is not None and saved is not None and now - saved < LAST_ACTIVE_EVERY:
        return False
    _last_active_saved[user.id] = now
    user.last_active = now
    return True


async def user_from_token_payload(db: AsyncSession, payload: Optional[dict]) -> Optional[User]:
    """The account a verified token was issued to, or None. Shared by every
    route and the net WebSocket so they all apply the same rule: the id must
    name an account that existed when the token was issued (token_issued_to)."""
    if not payload:
        return None
    try:
        user_id = int(payload.get("sub"))
    except (ValueError, TypeError):
        return None
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        return None
    lifetime_days, _ = await get_session_config(db)
    return user if token_issued_to(payload, user, lifetime_days) else None


async def get_current_user(
    request: Request,
    response: Response,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = credentials.credentials
    client_ip = get_client_ip(request)
    logger.debug("AUTH", "Authenticating user from token")
    logger.debug("AUTH", f"Token: {token[:20]}...{token[-10:]}")
    
    payload = verify_token(token, client_ip)
    
    if payload is None:
        logger.auth_failure("Token verification failed", client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials"
        )
    
    if payload.get("sub") is None:
        logger.auth_failure("No 'sub' claim in token payload", client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials"
        )

    user = await user_from_token_payload(db, payload)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user"
        )
    
    # Update last_active timestamp for online tracking. Automatic polls are
    # excluded so an idle open tab doesn't read as someone using the app --
    # see BACKGROUND_REQUEST_HEADER above. The same rule keeps admin mode
    # open: a poll from a tab left behind must not.
    deliberate = not is_background_request(request)
    await load_admin_mode(db, user, payload.get("sid"), keep_open=deliberate)
    # Admin mode's idle clock is a security timer, so it is saved every time.
    if deliberate and (_stamp_last_active(user) or admin_mode_open(user)):
        await db.commit()
    # Every request may move admin mode's closing time, so tell an admin's
    # browser each time; its countdown and auto-lock read this.
    if user.role == UserRole.ADMIN:  # admin-mode-ok: who gets the header
        closes = admin_mode_closes_at(user)
        response.headers[ADMIN_MODE_HEADER] = closes.isoformat() if closes else "closed"

    # Rolling refresh: if enabled and fewer than 7 days remain, issue a new
    # token so active users never have to re-authenticate. A token from
    # before iat was added is replaced straight away, so token_issued_to
    # stops having to estimate its age.
    lifetime_days, rolling_renewal = await get_session_config(db)
    exp = payload.get("exp")
    expiring = rolling_renewal and exp and (exp - datetime.now(timezone.utc).timestamp()) < 7 * 24 * 60 * 60
    if expiring or payload.get("iat") is None:
        new_token = create_access_token(
            # Keep the session id, or a renewal would close admin mode.
            data={"sub": str(user.id), "sid": payload.get("sid")},
            expires_delta=timedelta(days=lifetime_days) if expiring
            else timedelta(seconds=max(0, exp - datetime.now(timezone.utc).timestamp())),
        )
        response.headers["X-New-Token"] = new_token

    return user


async def get_current_user_optional(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_security),
    db: AsyncSession = Depends(get_db)
) -> Optional[User]:
    """Get current user if authenticated, otherwise return None (for guest access)"""
    if credentials is None:
        return None
    
    try:
        payload = verify_token(credentials.credentials)
        user = await user_from_token_payload(db, payload)
        if user is None or not user.is_active:
            return None
    except Exception:
        return None
    # Outside the try: a database error here is a real error, not a guest.
    deliberate = not is_background_request(request)
    await load_admin_mode(db, user, payload.get("sid"), keep_open=deliberate)
    if deliberate and admin_mode_open(user):
        await db.commit()
    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user)
) -> User:
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


def require_role(required_role: UserRole):
    async def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role != required_role and not is_admin(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. {required_role.value} role required."
            )
        return current_user
    return role_checker


# Matched verbatim by the frontend (see AuthContext/AdminRoute) to route an
# unenrolled admin to the forced MFA setup screen instead of a generic
# "access denied" -- keep this string and the frontend's check in sync.
MFA_SETUP_REQUIRED_DETAIL = "Set up two-factor authentication to use admin features."


async def get_admin_user(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:  # admin-mode-ok: who holds the role
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    # MFA is mandatory for admins: admin mode can't be opened without it, so
    # an unenrolled admin is sent to set it up rather than asked for a code.
    if not current_user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=MFA_SETUP_REQUIRED_DETAIL
        )
    # The account is an admin's, but the server only acts on it as one while
    # admin mode is open for this browser session (app/admin_mode.py).
    if not is_admin(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ADMIN_MODE_REQUIRED_DETAIL
        )
    return current_user
