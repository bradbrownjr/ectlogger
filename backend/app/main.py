from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from app.config import settings
from app.database import init_db, AsyncSessionLocal
from app.routers import auth, users, nets, check_ins, frequencies, templates, chat, ncs_rotation, security, statistics, geocode, contacts, feedback, can_hear, coverage_sites, drill_plans, traffic, feeds, backups, off_net_log, audit, net_blocks, channel_marks, ics214
from app.routers import settings as app_settings_router
from app.teams.library_seed import seed_library_references
from app.routers import schedule_favorites, training, net_logos, closing_email, sign_in_providers, ical_feed, teams, tablet, email_blocks, texting, support
from app.routers.teams_section_calendar import public_router as section_calendar_feed_router
from app.services import hamdb
from app.security import sanitize_html, get_client_ip, limiter
from app.ncs_reminder_service import ncs_reminder_service
from app.whats_new_service import whats_new_service
from app.traffic_reminder_service import traffic_reminder_service
from app.backup.monitor import backup_monitor_service
from app.audit import audit_prune_service, set_request_origin
from app.teams.retention import team_retention_service
from app.teams.planned_emails import planned_email_service
from app.services.net_log_due import log_due_service
from app.teams.review import team_review_reminder_service
from app.teams.tag_digest import tag_digest_service
from app.traffic.definitions import upsert_form_definitions
from typing import Dict, List, Optional
import asyncio
import json
import logging
import re
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


def _is_primary_process() -> bool:
    """Return True only for the primary (public-facing) uvicorn process.

    We run two processes: port 8001 (public, via Caddy) and port 9999
    (localhost, internal).  Background services — email digests, NCS
    reminders — must only run from one of them or every timed job fires
    twice and every user gets duplicate emails.  We designate port 8001 as
    the primary; if we can't detect the port we default to True (safe: runs
    services rather than silently skipping them).
    """
    try:
        idx = sys.argv.index('--port')
        return sys.argv[idx + 1] != '9999'
    except (ValueError, IndexError):
        return True

async def _load_gravatar_setting(db):
    """Read app_settings.gravatar_enabled into the in-process cache at boot.

    Tolerates a database that predates migration 058 -- an instance that hasn't
    run it yet simply keeps the enabled default rather than failing to start.
    """
    from sqlalchemy import select as _select
    from app.models import AppSettings as _AppSettings
    from app.utils import set_gravatar_enabled as _set

    try:
        row = (await db.execute(_select(_AppSettings).limit(1))).scalar_one_or_none()
        if row is not None and row.gravatar_enabled is not None:
            _set(row.gravatar_enabled)
    except Exception as exc:  # pragma: no cover - startup resilience
        print(f"Could not load gravatar_enabled setting, defaulting to enabled: {exc}")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Startup and shutdown lifecycle for the FastAPI application."""
    await init_db()
    async with AsyncSessionLocal() as db:
        await upsert_form_definitions(db)
        # Prime the Gravatar master switch. get_avatar_url() runs inside a
        # synchronous serializer with no DB session, so it reads an in-process
        # cache; this loads it once at boot and routers/settings.py refreshes
        # it whenever an admin saves.
        await _load_gravatar_setting(db)
        # The shared library references ECTLogger ships. Adds only missing
        # ones and never changes an existing row (app/teams/library_seed.py).
        try:
            await seed_library_references(db)
        except Exception as exc:  # pragma: no cover - a database not yet upgraded has no table
            await db.rollback()
            print(f"Could not add the shared library references: {exc}")
    await hamdb.warm_up()
    asyncio.create_task(_ws_heartbeat_loop())
    if _is_primary_process():
        # Only the primary process (port 8001) runs background services to
        # prevent duplicate emails from the secondary localhost process.
        await ncs_reminder_service.start()
        await whats_new_service.start()
        await traffic_reminder_service.start()
        await backup_monitor_service.start()
        await audit_prune_service.start()
        await team_retention_service.start()
        await team_review_reminder_service.start()
        await tag_digest_service.start()
        await planned_email_service.start()
        await log_due_service.start()
    else:
        print("Secondary process (port 9999): background services skipped.")
    yield
    await ncs_reminder_service.stop()
    await whats_new_service.stop()
    await traffic_reminder_service.stop()
    await backup_monitor_service.stop()
    await audit_prune_service.stop()
    await team_retention_service.stop()
    await team_review_reminder_service.stop()
    await tag_digest_service.stop()
    await planned_email_service.stop()
    await log_due_service.stop()


# Uvicorn includes the request path in both access and ASGI trace records.
# Calendar links, roster invites and board socket URLs contain credentials even on failed requests.
def _omit_bearer_link(record: logging.LogRecord) -> bool:
    message = record.getMessage()
    return ("/api/calendar-feed/" not in message and "/api/section-calendar-feed/" not in message
            and "/api/teams/invites/" not in message
            and "/api/ws/teams/tag-boards/" not in message)


for _logger_name in ("uvicorn.access", "uvicorn.asgi"):
    logging.getLogger(_logger_name).addFilter(_omit_bearer_link)


# Uvicorn logs each WebSocket connection to uvicorn.error, not uvicorn.access,
# with its whole query string (uvicorn/protocols/websockets/*_impl.py). Every
# socket here takes the sign-in token there, so keep the line without the token.
def _hide_socket_token(record: logging.LogRecord) -> bool:
    message = record.getMessage()
    if "token=" in message:
        record.msg, record.args = re.sub(r"token=[^&\s\"]+", "token=hidden", message), ()
    return True


logging.getLogger("uvicorn.error").addFilter(_hide_socket_token)

# Disable redirect_slashes to prevent 307 redirects that break HTTPS behind reverse proxy
app = FastAPI(title=settings.app_name, version="1.0.0", redirect_slashes=False, lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS configuration - Allow frontend URL from config
# This supports LAN IPs, localhost, and production domains
# Also allow requests from any origin on the same host (for LAN deployments)
allowed_origins = [
    settings.frontend_url,
    "http://localhost:3000",  # Fallback for local development
    "http://127.0.0.1:3000",  # Explicit localhost
]

# If frontend_url has an IP address, also allow that IP on the backend's own
# port (BACKEND_PORT; this was hardcoded to 8000 until 2026-09-25).
if match := re.match(r'http://([0-9.]+):3000', settings.frontend_url):
    allowed_origins.append(f"http://{match.group(1)}:{settings.backend_port}")

print(f"\n{'='*60}")
print("ECTLogger Backend Starting")
print(f"{'='*60}")
print(f"Log Level: {settings.log_level.upper()}")
print(f"CORS Origins: {', '.join(allowed_origins)}")
# A real key, not .env.example's "your-..." placeholder, which most installs
# still carry and which never did anything.
_old_oauth = [name.upper() for name in ("google_client_id", "microsoft_client_id", "github_client_id")
              if getattr(settings, name) and not getattr(settings, name).startswith("your-")]
if _old_oauth:
    print(f"WARNING: {', '.join(_old_oauth)} in .env no longer do anything. Set up Google or Microsoft "
          "sign-in in Admin > Security, and remove the *_CLIENT_ID/*_CLIENT_SECRET lines from .env.")
print(f"{'='*60}\n")

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-New-Token", "X-Admin-Mode-Closes-At"],
)

# ========== SIGN-IN PROVIDER COOKIE ==========
# Authlib keeps a sign-in's state, nonce and PKCE verifier in request.session
# between /api/auth/providers/<slug>/start and its callback
# (routers/sign_in_providers.py). The cookie lives ten minutes and is sent
# only to /api/auth. SameSite=Lax because the return from the provider is a
# cross-site page load. Signed with a key derived from SECRET_KEY, never the
# key itself.
import hashlib
from starlette.middleware.sessions import SessionMiddleware
app.add_middleware(
    SessionMiddleware,
    secret_key=hashlib.sha256(b"ectlogger-sign-in-session:" + settings.secret_key.encode()).hexdigest(),
    session_cookie="ectlogger_signin",
    max_age=600,
    path="/api/auth",
    same_site="lax",
    https_only=settings.frontend_url.startswith("https://"),
)

# Security middleware for request sanitization
@app.middleware("http")
async def security_middleware(request: Request, call_next):
    """Add security headers and validate requests"""
    # Where this request came from, for the activity log (app/audit.py).
    set_request_origin(get_client_ip(request), request.headers.get("user-agent"))
    # Add security headers to response
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'"
    return response

# Include routers with /api prefix for reverse proxy compatibility
# Caddy forwards /api/* to the backend, so all routes need this prefix
app.include_router(auth.router, prefix="/api")
app.include_router(sign_in_providers.router, prefix="/api")
app.include_router(sign_in_providers.admin_router, prefix="/api")
app.include_router(ical_feed.router, prefix="/api")
app.include_router(section_calendar_feed_router, prefix="/api")
# Before users.router, so /users/me/... is never read as a user id.
app.include_router(schedule_favorites.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(nets.router, prefix="/api")
app.include_router(check_ins.router, prefix="/api")
app.include_router(frequencies.router, prefix="/api")
app.include_router(templates.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(app_settings_router.router, prefix="/api")
app.include_router(ncs_rotation.router, prefix="/api")
app.include_router(security.router, prefix="/api")
app.include_router(statistics.router, prefix="/api")
app.include_router(geocode.router, prefix="/api")
app.include_router(contacts.router, prefix="/api")
app.include_router(feedback.router, prefix="/api")
app.include_router(can_hear.router, prefix="/api")
app.include_router(coverage_sites.router, prefix="/api")
app.include_router(off_net_log.router, prefix="/api")
app.include_router(channel_marks.router, prefix="/api")
app.include_router(ics214.router, prefix="/api")
app.include_router(net_blocks.router, prefix="/api")
app.include_router(drill_plans.router, prefix="/api")
app.include_router(traffic.router, prefix="/api")
app.include_router(backups.router, prefix="/api")
app.include_router(audit.router, prefix="/api")
app.include_router(training.router, prefix="/api")
app.include_router(teams.router, prefix="/api")
app.include_router(texting.router, prefix="/api")
app.include_router(texting.admin_router, prefix="/api")
app.include_router(support.router, prefix="/api")
app.include_router(support.admin_router, prefix="/api")
# Takes a sign-in tablet's own key, never an account.
app.include_router(tablet.router, prefix="/api")
app.include_router(net_logos.router, prefix="/api")
app.include_router(closing_email.router, prefix="/api")
app.include_router(email_blocks.router, prefix="/api")

# Feeds are mounted bare (no /api prefix) so URLs read as /feed/schedule.xml --
# Caddy needs its own route pointing /feed/* at this backend, same as /api/* and /ws/*.
app.include_router(feeds.router)

# Serve uploaded chat images from backend/data/chat_images
chat_images_dir = Path(__file__).resolve().parents[1] / "data" / "chat_images"
chat_images_dir.mkdir(parents=True, exist_ok=True)
app.mount("/api/chat-images", StaticFiles(directory=str(chat_images_dir)), name="chat-images")

# Serve uploaded user avatars from backend/data/avatars
avatars_dir = Path(__file__).resolve().parents[1] / "data" / "avatars"
avatars_dir.mkdir(parents=True, exist_ok=True)
app.mount("/api/avatars", StaticFiles(directory=str(avatars_dir)), name="avatars")

# Serve the uploaded instance logo from backend/data/logo (Admin -> Branding)
logo_dir = Path(__file__).resolve().parents[1] / "data" / "logo"
logo_dir.mkdir(parents=True, exist_ok=True)
app.mount("/api/logo", StaticFiles(directory=str(logo_dir)), name="logo")

# Serve uploaded net/schedule logos from backend/data/net_logos
net_logos_dir = Path(__file__).resolve().parents[1] / "data" / "net_logos"
net_logos_dir.mkdir(parents=True, exist_ok=True)
app.mount("/api/net-logos", StaticFiles(directory=str(net_logos_dir)), name="net-logos")


# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[int, List[tuple[WebSocket, int]]] = {}  # (websocket, user_id)
    
    async def connect(self, websocket: WebSocket, net_id: int, user_id: int):
        await websocket.accept()
        if net_id not in self.active_connections:
            self.active_connections[net_id] = []
        self.active_connections[net_id].append((websocket, user_id))
    
    def disconnect(self, websocket: WebSocket, net_id: int):
        if net_id in self.active_connections:
            self.active_connections[net_id] = [
                (ws, uid) for ws, uid in self.active_connections[net_id] if ws != websocket
            ]
            if not self.active_connections[net_id]:
                del self.active_connections[net_id]
    
    def get_online_users(self, net_id: int) -> set[int]:
        """Get set of authenticated user IDs currently connected to this net (excludes guests)"""
        if net_id not in self.active_connections:
            return set()
        return set(user_id for _, user_id in self.active_connections[net_id] if user_id != 0)
    
    def get_guest_count(self, net_id: int) -> int:
        """Get count of unauthenticated (guest) WebSocket connections for a net"""
        if net_id not in self.active_connections:
            return 0
        return sum(1 for _, user_id in self.active_connections[net_id] if user_id == 0)
    
    async def broadcast(
        self,
        message: dict,
        net_id: int,
        guest_message: Optional[dict] = None,
        only_for_user_ids: Optional[set] = None,
    ):
        """Broadcast message to all connections for a net, cleaning up dead connections.

        If guest_message is given, unauthenticated connections (user_id == 0,
        the guest-viewer sentinel) receive it instead of message -- used to
        send a PII-redacted copy of a chat message to anonymous viewers.

        If only_for_user_ids is given, connections whose user_id is not in
        that set are skipped entirely -- nothing is sent to them for this
        call, not even a guest_message. Used to echo a net-wide-muted
        station's own chat message back to their own connection only, so the
        mute stays silent to them, while genuinely never putting the content
        on the wire to any other viewer (server-enforced, not just hidden
        client-side after delivery)."""
        if net_id not in self.active_connections:
            return

        dead_connections = []
        for connection, user_id in self.active_connections[net_id]:
            if only_for_user_ids is not None and user_id not in only_for_user_ids:
                continue
            payload = guest_message if (guest_message is not None and user_id == 0) else message
            try:
                await connection.send_json(payload)
            except Exception as e:
                logger.warning("WebSocket send failed for user %s on net %s: %s", user_id, net_id, e)
                dead_connections.append(connection)
        
        # Clean up dead connections after iteration completes
        if dead_connections:
            self.active_connections[net_id] = [
                (ws, uid) for ws, uid in self.active_connections[net_id]
                if ws not in dead_connections
            ]
            if not self.active_connections[net_id]:
                del self.active_connections[net_id]


manager = ConnectionManager()
# A board and a net can have the same numeric ID. Never share their sockets.
tag_board_manager = ConnectionManager()
# Keyed by team: whoever has its list of activities on screen.
tag_list_manager = ConnectionManager()


@app.websocket("/api/ws/teams/tag-boards/{board_id}")
async def tag_board_socket(websocket: WebSocket, board_id: int, token: Optional[str] = None):
    from app.models import TeamTagBoard
    from app.teams.access import tag_board_viewers

    async def may_watch(db, user):
        board = await db.get(TeamTagBoard, board_id)
        return board is not None and user.id in await tag_board_viewers(db, board, {user.id})

    await _team_socket(websocket, token, tag_board_manager, board_id, may_watch)


# Under the same path, so the access log leaves its token out too (_omit_bearer_link).
@app.websocket("/api/ws/teams/tag-boards/team/{team_id}")
async def tag_list_socket(websocket: WebSocket, team_id: int, token: Optional[str] = None):
    """Says that the team's list of activities changed and nothing else. The
    page reads the list again, as the person it is signed in as."""
    from app.models import Team
    from app.teams.access import load_team_access, may_see_tag_boards

    async def may_watch(db, user):
        team = await db.get(Team, team_id)
        return team is not None and may_see_tag_boards(await load_team_access(db, team, user))

    await _team_socket(websocket, token, tag_list_manager, team_id, may_watch)


async def _team_socket(websocket, token, connections, key, may_watch):
    """Authorize before accepting and release the database before waiting for disconnect."""
    from app.auth import verify_token
    from app.dependencies import user_from_token_payload

    viewer_id = None
    if token:
        async with AsyncSessionLocal() as db:
            user = await user_from_token_payload(db, verify_token(token))
            if user and user.is_active and await may_watch(db, user):
                viewer_id = user.id
    # Missing boards and denied viewers get the same refusal, never a guest socket.
    if viewer_id is None:
        await websocket.close(code=1008)
        return

    await connections.connect(websocket, key, viewer_id)
    try:
        # Only committed REST writes publish. Discard both text and binary input.
        while (await websocket.receive())["type"] != "websocket.disconnect":
            pass
    except WebSocketDisconnect:
        pass
    finally:
        connections.disconnect(websocket, key)


async def _ws_heartbeat_loop():
    """Ping all active WebSocket connections every 30 s.

    Serves two purposes: keeps the TCP session alive through proxies/firewalls
    that drop idle connections, and triggers cleanup of dead sockets via the
    existing error-handling path in ConnectionManager.broadcast().
    """
    while True:
        await asyncio.sleep(30)
        for net_id in list(manager.active_connections.keys()):
            await manager.broadcast({"type": "ping"}, net_id)


async def post_system_message(net_id: int, message: str, db_session=None):
    """Post a system message to chat and broadcast via WebSocket.

    Many callers (check_ins.py in particular) build message from free text a
    user typed -- location, a topic-of-the-week answer, a poll response --
    e.g. "{callsign} has checked in from {location}". The REST GET .../messages
    redacts that for a guest viewer, but this is the one function behind
    every system message, so it's also the one place that has to send a
    redacted copy to live guest WebSocket connections -- otherwise a guest
    watching an active net sees the raw text the instant it happens, before
    a refetch would ever mask it."""
    from app.database import AsyncSessionLocal
    from app.models import ChatMessage
    from app.utils import redact_contact_info
    import datetime

    should_close = False
    if db_session is None:
        db_session = AsyncSessionLocal()
        should_close = True

    try:
        # Create system message
        chat_message = ChatMessage(
            net_id=net_id,
            user_id=None,  # System messages have no user
            message=message,
            is_system=True
        )
        db_session.add(chat_message)
        await db_session.commit()
        await db_session.refresh(chat_message)

        # Broadcast via WebSocket
        base_data = {
            "id": chat_message.id,
            "net_id": chat_message.net_id,
            "user_id": None,
            "callsign": None,
            "is_system": True,
            "created_at": chat_message.created_at.isoformat() if hasattr(chat_message.created_at, 'isoformat') else str(chat_message.created_at)
        }
        timestamp = datetime.datetime.utcnow().isoformat()
        await manager.broadcast(
            {
                "type": "chat_message",
                "data": {**base_data, "message": chat_message.message},
                "timestamp": timestamp,
            },
            net_id,
            guest_message={
                "type": "chat_message",
                "data": {**base_data, "message": redact_contact_info(chat_message.message)},
                "timestamp": timestamp,
            },
        )

        return chat_message
    finally:
        if should_close:
            await db_session.close()


# The only messages a browser sends (docs/DEVELOPMENT.md "WebSocket"). Every
# other type is the server's to send, after it has saved a change. Until
# 2026-12-23 any type from anyone was relayed, guests included, so a
# signed-out visitor could show made-up chat to everyone watching a net.
RELAYED_MESSAGE_TYPES = {"active_speaker", "active_frequency", "bulk_check_in_status"}


async def _may_relay(net_id: int, user_id: int, session_id: Optional[str]) -> bool:
    """Net control only, asked for each message: a role can end while the
    socket stays open."""
    from app.admin_mode import load_admin_mode
    from app.models import Net, User
    from app.permissions import check_net_permission

    async with AsyncSessionLocal() as db:
        net, user = await db.get(Net, net_id), await db.get(User, user_id)
        if net is None or user is None or not user.is_active:
            return False
        await load_admin_mode(db, user, session_id, keep_open=False)
        return await check_net_permission(db, net, user, ["NCS", "LOGGER"])


@app.websocket("/api/ws/nets/{net_id}")
async def websocket_endpoint(websocket: WebSocket, net_id: int, token: str = None):
    """WebSocket endpoint for real-time net updates - allows guests for viewing"""
    from app.auth import verify_token
    from app.database import get_db
    from app.dependencies import user_from_token_payload

    user_id = 0  # Default for guests
    session_id = None

    # Verify JWT token if provided
    if token:
        try:
            async for db in get_db():
                payload = verify_token(token)
                user = await user_from_token_payload(db, payload)
                if user and user.is_active:
                    user_id, session_id = user.id, payload.get("sid")
                break
        except Exception:
            user_id = 0  # Fall back to guest on auth errors

    await manager.connect(websocket, net_id, user_id)
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            if (not user_id or message.get("type") not in RELAYED_MESSAGE_TYPES
                    or not await _may_relay(net_id, user_id, session_id)):
                continue
            
            # Sanitize message content
            if "data" in message and isinstance(message["data"], dict):
                for key in message["data"]:
                    if isinstance(message["data"][key], str):
                        message["data"][key] = sanitize_html(message["data"][key])
            
            # Broadcast message to all connected clients for this net
            await manager.broadcast({
                "type": message["type"],
                "data": message.get("data"),
                "timestamp": message.get("timestamp"),
                "user_id": user_id
            }, net_id)
    except WebSocketDisconnect:
        manager.disconnect(websocket, net_id)
    except Exception:
        manager.disconnect(websocket, net_id)



@app.get("/api")
async def root():
    return {
        "message": f"Welcome to {settings.app_name} API",
        "version": "1.0.0",
        "docs": "/docs"
    }


@app.get("/api/health")
async def health_check():
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=settings.backend_port, reload=True)
