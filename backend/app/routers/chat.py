from datetime import datetime, timedelta, UTC
from io import BytesIO
import json
from pathlib import Path
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from typing import List, Optional
from PIL import Image

from app.database import get_db
from app.audit import private_actor_code, record_net_event, user_label
from app.security_alerts import check_mutes
from app.models import ChatMessage, ChatMute, ChatNetMute, ChatReaction, ChatImage, CheckIn, Net, NetStatus, User
from app.schemas import (
    build_reaction_maps,
    ChatMessageCreate,
    ChatMessageEdit,
    ChatMessageResponse,
    ChatImageUploadResponse,
    ChatMuteCreate,
    ChatMuteResponse,
    ChatNetMuteCreate,
    ChatNetMuteResponse,
    build_reply_preview,
    decode_mentioned_user_ids,
)
from app.dependencies import get_current_user, get_current_user_optional
from app.permissions import check_net_permission, is_admin
from app.services.team_nets import TEAM_ONLY_CHAT_REFUSED, may_take_part
from app.utils import CHAT_IMAGE_PREFIX, chat_image_marker, chat_image_payload, guest_chat_text

router = APIRouter(prefix="/chat", tags=["chat"])


# CHAT_IMAGE_PREFIX lives in app.utils beside chat_message_log_text, which
# every log and export uses to keep the payload out of printed text.
ALLOWED_IMAGE_MIME = {"image/png", "image/jpeg", "image/webp"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_IMAGE_DIM = 1600
MAX_THUMB_DIM = 400
UPLOADS_DIR = Path(__file__).resolve().parents[2] / "data" / "chat_images"


def _get_marker_payload(message_text: str) -> dict | None:
    if not message_text.startswith(CHAT_IMAGE_PREFIX):
        return None
    try:
        payload = json.loads(message_text[len(CHAT_IMAGE_PREFIX):])
        return payload if isinstance(payload, dict) else None
    except json.JSONDecodeError:
        return None


def _mime_to_format_and_ext(mime_type: str) -> tuple[str, str]:
    if mime_type == "image/png":
        return "PNG", "png"
    if mime_type == "image/webp":
        return "WEBP", "webp"
    return "JPEG", "jpg"


# Callsigns carry digits and, for portable/mobile operation, a slash suffix
# (W1ABC/M, KC1JMH/P), so the token has to run past those to match the roster
# entry exactly. A hyphen is allowed for the same reason on tactical calls.
MENTION_TOKEN_PATTERN = re.compile(r'@([A-Za-z0-9/_-]+)')

# Eager loads every chat serialization needs: the author (callsign/avatar),
# reactions, images, and the quoted message plus its own author and images for
# the reply preview (a guest's copy of a photo is rebuilt from its image row,
# see utils.guest_chat_text). Lazy-loading any of these blows up under async
# SQLAlchemy.
CHAT_MESSAGE_LOADS = (
    selectinload(ChatMessage.user),
    selectinload(ChatMessage.reactions).selectinload(ChatReaction.user),
    selectinload(ChatMessage.images),
    selectinload(ChatMessage.reply_to).selectinload(ChatMessage.user),
    selectinload(ChatMessage.reply_to).selectinload(ChatMessage.images),
)


async def _resolve_mentions(
    db: AsyncSession,
    net_id: int,
    text: str,
    author_id: Optional[int],
    reply_parent: Optional[ChatMessage],
) -> list[int]:
    """Resolve @CALLSIGN tokens against this net's checked-in roster, plus the
    author of any message being replied to (replying to someone always tags
    them, so they see the answer even if the reply doesn't name them).

    Only stations actually checked into this net with an account are matched:
    an @ followed by anything else stays plain text rather than erroring, and a
    guest/paper check-in has no user to highlight. The author is never included
    -- nobody needs their own message flashing back at them."""
    tokens = {match.group(1).upper() for match in MENTION_TOKEN_PATTERN.finditer(text or '')}
    mentioned: list[int] = []

    if tokens:
        result = await db.execute(
            select(CheckIn.user_id, CheckIn.callsign).where(
                CheckIn.net_id == net_id,
                CheckIn.user_id.is_not(None),
            )
        )
        for user_id, callsign in result.all():
            if callsign and callsign.upper() in tokens and user_id not in mentioned:
                mentioned.append(user_id)

    if reply_parent is not None and reply_parent.user_id and reply_parent.user_id not in mentioned:
        mentioned.append(reply_parent.user_id)

    return [user_id for user_id in mentioned if user_id != author_id]


async def _load_chat_message(db: AsyncSession, message_id: int) -> ChatMessage:
    """Reload a message with every relationship the response/broadcast needs."""
    result = await db.execute(
        select(ChatMessage).options(*CHAT_MESSAGE_LOADS).where(ChatMessage.id == message_id)
    )
    return result.scalar_one()


async def _broadcast_chat_message(db: AsyncSession, net_id: int, chat_message: ChatMessage, event_type: str) -> None:
    """Broadcast a new (`chat_message`) or edited (`chat_message_edited`)
    message. Guest connections (WS allows anonymous viewers) get a redacted
    copy of the message text and of any quoted preview -- same rule as the REST
    GET below -- so a live guest can't see contact info arrive in real time
    that the REST list would have scrubbed. Edits go through the identical path
    on purpose: an edit that reintroduced an email address would otherwise
    reach guests unredacted.

    If the author is currently net-wide muted on this net, the message is
    echoed back to their own connection only (so the mute stays silent to
    them) and never sent to any other viewer's connection at all -- server-
    enforced, not just hidden client-side after delivery. GET /messages still
    returns it unfiltered (the stored log/export is never touched), and
    every client also filters its own rendering from that fetch -- this only
    changes what goes out over an *active* WebSocket while the mute holds."""
    from app.main import manager
    from app.utils import get_avatar_url

    only_for_user_ids = None
    if chat_message.user_id is not None:
        net_mute_result = await db.execute(
            select(ChatNetMute).where(
                ChatNetMute.net_id == net_id,
                ChatNetMute.muted_user_id == chat_message.user_id,
            )
        )
        if net_mute_result.scalar_one_or_none() is not None:
            only_for_user_ids = {chat_message.user_id}

    avatar_url = None
    if chat_message.user:
        avatar_url = get_avatar_url(
            getattr(chat_message.user, 'email', None),
            getattr(chat_message.user, 'avatar_url', None),
        )
    base_data = {
        "id": chat_message.id,
        "net_id": chat_message.net_id,
        "user_id": chat_message.user_id,
        "callsign": chat_message.user.callsign if chat_message.user else "",
        "avatar_url": avatar_url,
        "created_at": chat_message.created_at.isoformat() if hasattr(chat_message.created_at, 'isoformat') else str(chat_message.created_at),
        "edited_at": chat_message.edited_at.isoformat() if chat_message.edited_at else None,
        "mentioned_user_ids": decode_mentioned_user_ids(chat_message.mentioned_user_ids),
        "reply_to_message_id": chat_message.reply_to_message_id,
    }
    timestamp = datetime.now(UTC).isoformat()
    await manager.broadcast(
        {
            "type": event_type,
            "data": {
                **base_data,
                "message": chat_message.message,
                "reply_to": build_reply_preview(chat_message.reply_to),
            },
            "timestamp": timestamp,
        },
        net_id,
        guest_message={
            "type": event_type,
            "data": {
                **base_data,
                "message": guest_chat_text(chat_message),
                "reply_to": build_reply_preview(chat_message.reply_to, redact=True),
            },
            "timestamp": timestamp,
        },
        only_for_user_ids=only_for_user_ids,
    )


def chat_is_open(net: Net, now: Optional[datetime] = None) -> bool:
    """Whether stations may still write in this net's chat: always until the
    net closes, never once it's archived, and after closing only within the
    net's "Keep chat open after closing" window (chat_grace_period_minutes),
    which doesn't apply while its log is held (Net.log_held_since).

    The same rule Chat.tsx uses to disable the message box. Until 2026-10-23
    only the browser applied it, so the server took messages on a closed net
    at any time."""
    if net.status == NetStatus.ARCHIVED:
        return False
    if net.status != NetStatus.CLOSED:
        return True
    # Closed to finish the log: no grace window, so nobody chats while net
    # control is still working on it.
    if net.log_held_since is not None:
        return False
    if not net.chat_grace_period_minutes or not net.closed_at:
        return False
    closed_at = net.closed_at if net.closed_at.tzinfo else net.closed_at.replace(tzinfo=UTC)
    return (now or datetime.now(UTC)) < closed_at + timedelta(minutes=net.chat_grace_period_minutes)


async def _require_chat_open(db: AsyncSession, net_id: int, user: User) -> Net:
    """The net, or 404; 403 once its chat has closed (see chat_is_open), or
    when the net is team only and this account is outside the team
    (services/team_nets.py).
    Sending, editing, reacting and uploading images all go through this.
    Deleting doesn't, so staff can still remove spam after the net."""
    net = (await db.execute(select(Net).where(Net.id == net_id))).scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    if not chat_is_open(net):
        raise HTTPException(status_code=403, detail="Chat is closed for this net")
    if not await may_take_part(db, net, user):
        raise HTTPException(status_code=403, detail=TEAM_ONLY_CHAT_REFUSED)
    return net


@router.post("/nets/{net_id}/messages", response_model=ChatMessageResponse, status_code=status.HTTP_201_CREATED)
async def create_message(
    net_id: int,
    message: ChatMessageCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Send a chat message to a net.

    Body: `message` (required), `reply_to_message_id` (optional, must be
    another message in this same net). Returns the created ChatMessageResponse
    and broadcasts it as `chat_message`."""
    await _require_chat_open(db, net_id, current_user)

    # A reply may only quote a message from the same net, or one net's chat
    # could quote another's into its log.
    reply_parent = None
    if message.reply_to_message_id is not None:
        parent_result = await db.execute(
            select(ChatMessage).where(
                ChatMessage.id == message.reply_to_message_id,
                ChatMessage.net_id == net_id,
            )
        )
        reply_parent = parent_result.scalar_one_or_none()
        if not reply_parent:
            raise HTTPException(status_code=404, detail="Replied-to message not found")

    mentioned = await _resolve_mentions(db, net_id, message.message, current_user.id, reply_parent)

    # Create message
    chat_message = ChatMessage(
        net_id=net_id,
        user_id=current_user.id,
        message=message.message,
        mentioned_user_ids=json.dumps(mentioned) if mentioned else None,
        reply_to_message_id=reply_parent.id if reply_parent else None,
    )

    db.add(chat_message)
    await db.commit()
    await db.refresh(chat_message)
    
    # If this is an uploaded image marker message, attach the image row.
    marker_payload = _get_marker_payload(message.message)
    if marker_payload and isinstance(marker_payload.get("id"), int):
        image_result = await db.execute(
            select(ChatImage).where(
                ChatImage.id == marker_payload["id"],
                ChatImage.net_id == net_id,
                ChatImage.user_id == current_user.id,
                ChatImage.message_id.is_(None),
            )
        )
        image_row = image_result.scalar_one_or_none()
        if image_row:
            image_row.message_id = chat_message.id
            await db.commit()

    # Load user + reactions + reply relationships for response
    chat_message = await _load_chat_message(db, chat_message.id)

    await _broadcast_chat_message(db, net_id, chat_message, "chat_message")
    return ChatMessageResponse.from_orm(chat_message)


@router.put("/nets/{net_id}/messages/{message_id}", response_model=ChatMessageResponse)
async def edit_message(
    net_id: int,
    message_id: int,
    body: ChatMessageEdit,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Edit a chat message in place (own messages only, no time limit).

    Body: `message` (the replacement text). Overwrites the text, stamps
    `edited_at`, re-resolves @mentions against the new wording, and broadcasts
    the whole updated message as `chat_message_edited` so every client can
    replace it by id.

    Deliberately narrower than delete, which admins may also perform: an admin
    rewriting someone else's words would leave that station credited in the net
    log with wording they never sent. Removing a message doesn't misattribute
    anything; changing one does."""
    await _require_chat_open(db, net_id, current_user)
    result = await db.execute(
        select(ChatMessage).where(
            ChatMessage.id == message_id,
            ChatMessage.net_id == net_id,
        )
    )
    message = result.scalar_one_or_none()

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    if message.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to edit this message")

    # A photo (a message with a linked ChatImage row) has no text to edit. The
    # chat panel offers no Edit on one; this refuses a hand-made request too,
    # so a photo's stored text always matches the row guests are shown
    # (utils.guest_chat_text).
    image_result = await db.execute(
        select(ChatImage.id).where(ChatImage.message_id == message.id).limit(1)
    )
    if image_result.scalar_one_or_none() is not None:
        raise HTTPException(status_code=400, detail="A photo can't be edited. Delete it and send a new one instead.")

    reply_parent = None
    if message.reply_to_message_id is not None:
        parent_result = await db.execute(
            select(ChatMessage).where(ChatMessage.id == message.reply_to_message_id)
        )
        reply_parent = parent_result.scalar_one_or_none()

    message.message = body.message
    message.edited_at = datetime.now(UTC)
    mentioned = await _resolve_mentions(db, net_id, body.message, current_user.id, reply_parent)
    message.mentioned_user_ids = json.dumps(mentioned) if mentioned else None
    await db.commit()

    message = await _load_chat_message(db, message_id)

    await _broadcast_chat_message(db, net_id, message, "chat_message_edited")
    return ChatMessageResponse.from_orm(message)


@router.get("/nets/{net_id}/messages", response_model=List[ChatMessageResponse])
async def get_messages(
    net_id: int,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db)
):
    """Get all chat messages for a net. Guests (no current_user) get
    messages scrubbed of anything that looks like an email or phone number --
    see redact_contact_info."""
    result = await db.execute(
        select(ChatMessage)
        .options(*CHAT_MESSAGE_LOADS)
        .where(ChatMessage.net_id == net_id)
        .order_by(ChatMessage.created_at.asc())
    )
    messages = result.scalars().all()

    redact = current_user is None
    return [ChatMessageResponse.from_orm(msg, redact=redact) for msg in messages]


@router.delete("/nets/{net_id}/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_message(
    net_id: int,
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a chat message (own messages only, or admin)"""
    result = await db.execute(
        select(ChatMessage).where(
            ChatMessage.id == message_id,
            ChatMessage.net_id == net_id
        )
    )
    message = result.scalar_one_or_none()
    
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    
    # Only allow deleting own messages or if admin
    if message.user_id != current_user.id and not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Not authorized to delete this message")

    # Someone else's message: keep what it said, since the evidence is
    # usually the reason it was removed.
    if message.user_id != current_user.id:
        net = await _get_net_or_404(db, net_id)
        record_net_event(db, "chat.message_deleted", current_user, net, subject_user_id=message.user_id,
                         details={"message": (message.message or "")[:500]})
    await db.delete(message)
    await db.commit()
    
    return None


ALLOWED_EMOJIS = {'👍', '🙂', '🤣', '🙁', '❤️', '✅'}


async def _get_message_reactions(db: AsyncSession, message_id: int) -> dict:
    """Return {"reactions": emoji->user_ids, "reactors": emoji->callsigns}
    for a message, the same shape ChatMessageResponse carries."""
    result = await db.execute(
        select(ChatReaction)
        .options(selectinload(ChatReaction.user))
        .where(ChatReaction.message_id == message_id)
        .order_by(ChatReaction.id)
    )
    reactions, reactors = build_reaction_maps(result.scalars().all())
    return {"reactions": reactions, "reactors": reactors}


@router.post("/nets/{net_id}/messages/{message_id}/reactions", status_code=status.HTTP_204_NO_CONTENT)
async def add_reaction(
    net_id: int,
    message_id: int,
    body: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Toggle a reaction emoji on a chat message."""
    emoji = body.get('emoji', '')
    if emoji not in ALLOWED_EMOJIS:
        raise HTTPException(status_code=400, detail="Emoji not allowed")
    await _require_chat_open(db, net_id, current_user)

    # Verify message belongs to net
    result = await db.execute(
        select(ChatMessage).where(ChatMessage.id == message_id, ChatMessage.net_id == net_id)
    )
    msg = result.scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")

    # Users cannot react to their own messages
    if msg.user_id == current_user.id:
        raise HTTPException(status_code=403, detail="Cannot react to your own message")

    # Upsert: if reaction already exists, remove it (toggle off)
    existing = await db.execute(
        select(ChatReaction).where(
            ChatReaction.message_id == message_id,
            ChatReaction.user_id == current_user.id,
            ChatReaction.emoji == emoji
        )
    )
    existing_row = existing.scalar_one_or_none()

    if existing_row:
        await db.delete(existing_row)
    else:
        db.add(ChatReaction(message_id=message_id, user_id=current_user.id, emoji=emoji))

    await db.commit()

    # Broadcast updated reactions for this message
    from app.main import manager
    reaction_maps = await _get_message_reactions(db, message_id)
    await manager.broadcast({
        "type": "chat_reaction",
        "data": {"message_id": message_id, **reaction_maps},
        "timestamp": datetime.now(UTC).isoformat()
    }, net_id)
    return None


@router.post("/nets/{net_id}/images", response_model=ChatImageUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_chat_image(
    net_id: int,
    image: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Upload a pasted chat image, generate thumbnail, and return marker payload."""
    await _require_chat_open(db, net_id, current_user)

    if image.content_type not in ALLOWED_IMAGE_MIME:
        raise HTTPException(status_code=400, detail="Unsupported image type")

    # Basic per-user rate limit: max 5 images per minute
    cutoff = datetime.now(UTC) - timedelta(minutes=1)
    recent_result = await db.execute(
        select(ChatImage).where(
            ChatImage.net_id == net_id,
            ChatImage.user_id == current_user.id,
            ChatImage.created_at >= cutoff,
        )
    )
    if len(recent_result.scalars().all()) >= 5:
        raise HTTPException(status_code=429, detail="Image upload rate limit exceeded (5/min)")

    file_bytes = await image.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image too large (max 5MB)")

    try:
        pil_image = Image.open(BytesIO(file_bytes))
        pil_image.load()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid image") from exc

    save_format, ext = _mime_to_format_and_ext(image.content_type or "image/jpeg")

    # Normalize mode for lossy formats.
    if save_format in {"JPEG", "WEBP"} and pil_image.mode in {"RGBA", "LA", "P"}:
        pil_image = pil_image.convert("RGB")

    full_image = pil_image.copy()
    full_image.thumbnail((MAX_IMAGE_DIM, MAX_IMAGE_DIM), Image.Resampling.LANCZOS)
    width, height = full_image.size

    thumb_image = full_image.copy()
    thumb_image.thumbnail((MAX_THUMB_DIM, MAX_THUMB_DIM), Image.Resampling.LANCZOS)

    net_dir = UPLOADS_DIR / str(net_id)
    net_dir.mkdir(parents=True, exist_ok=True)
    file_token = uuid.uuid4().hex
    image_filename = f"{file_token}.{ext}"
    thumb_filename = f"{file_token}_thumb.webp"
    image_rel_path = f"{net_id}/{image_filename}"
    thumb_rel_path = f"{net_id}/{thumb_filename}"
    image_path = net_dir / image_filename
    thumb_path = net_dir / thumb_filename

    save_kwargs = {}
    if save_format == "JPEG":
        save_kwargs = {"quality": 90, "optimize": True}
    elif save_format == "WEBP":
        save_kwargs = {"quality": 90, "method": 6}

    full_image.save(image_path, format=save_format, **save_kwargs)
    thumb_image.save(thumb_path, format="WEBP", quality=85, method=6)

    row = ChatImage(
        net_id=net_id,
        user_id=current_user.id,
        image_path=image_rel_path,
        thumb_path=thumb_rel_path,
        mime_type=image.content_type or "image/jpeg",
        width=width,
        height=height,
        size_bytes=len(file_bytes),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)

    payload = chat_image_payload(row)

    return ChatImageUploadResponse(
        id=row.id,
        image_url=payload["image_url"],
        thumb_url=payload["thumb_url"],
        width=row.width,
        height=row.height,
        size_bytes=row.size_bytes,
        marker=chat_image_marker(row),
    )


# ========== PERSONAL CHAT MUTES ==========
# A viewer hiding one station's messages from their own view of this net's
# chat only -- nobody else's view, and never the exported net log. See the
# NET-WIDE CHAT MUTES section below for the staff-applied counterpart, and
# ROADMAP.md "Chat Moderation" for the design history. Every chat message has
# a real user_id (posting requires auth -- guests can only view), so there is
# no guest-callsign case to handle
# here.

@router.get("/nets/{net_id}/mutes", response_model=List[ChatMuteResponse])
async def list_my_mutes(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The current viewer's own personal mutes for this net, so the client can
    filter its message list and offer an unmute affordance on load."""
    result = await db.execute(
        select(ChatMute)
        .options(selectinload(ChatMute.muted))
        .where(ChatMute.net_id == net_id, ChatMute.muter_user_id == current_user.id)
    )
    return [
        ChatMuteResponse(
            muted_user_id=mute.muted_user_id,
            callsign=mute.muted.callsign if mute.muted else None,
            created_at=mute.created_at,
        )
        for mute in result.scalars().all()
    ]


@router.post("/nets/{net_id}/mutes", response_model=ChatMuteResponse, status_code=status.HTTP_201_CREATED)
async def mute_station(
    net_id: int,
    body: ChatMuteCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Personally mute a station's chat messages in this net. Idempotent --
    muting an already-muted station just returns the existing mute."""
    if body.muted_user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot mute yourself")

    target_result = await db.execute(select(User).where(User.id == body.muted_user_id))
    target_user = target_result.scalar_one_or_none()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")

    existing = await db.execute(
        select(ChatMute).where(
            ChatMute.net_id == net_id,
            ChatMute.muter_user_id == current_user.id,
            ChatMute.muted_user_id == body.muted_user_id,
        )
    )
    mute = existing.scalar_one_or_none()
    if not mute:
        mute = ChatMute(net_id=net_id, muter_user_id=current_user.id, muted_user_id=body.muted_user_id)
        db.add(mute)
        # A personal mute is the muter's own business: logged without who
        # or from where, only a code that lets the mute alert count
        # different people (security_alerts.check_mutes).
        net = await _get_net_or_404(db, net_id)
        record_net_event(db, "chat.muted_by_peer", None, net, subject=target_user, private=True,
                         details={"station": user_label(target_user), "muter": private_actor_code(current_user.id)})
        await db.commit()
        await db.refresh(mute)
        await check_mutes(db, target_user)

    return ChatMuteResponse(muted_user_id=mute.muted_user_id, callsign=target_user.callsign, created_at=mute.created_at)


@router.delete("/nets/{net_id}/mutes/{muted_user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unmute_station(
    net_id: int,
    muted_user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove a personal mute. No-op (still 204) if it was never set."""
    result = await db.execute(
        select(ChatMute).where(
            ChatMute.net_id == net_id,
            ChatMute.muter_user_id == current_user.id,
            ChatMute.muted_user_id == muted_user_id,
        )
    )
    mute = result.scalar_one_or_none()
    if mute:
        net = await _get_net_or_404(db, net_id)
        record_net_event(db, "chat.unmuted_by_peer", None, net, subject_user_id=muted_user_id, private=True)
        await db.delete(mute)
        await db.commit()
    return None


# ========== NET-WIDE CHAT MUTES ==========
# NCS/Logger hiding a station's messages live for every viewer of this net's
# chat -- not just the staff member who applied it. Same "hide, don't erase"
# rule as personal mutes: chat_messages is never touched, so the net's log
# and export are unaffected. Doesn't persist past this net -- a recurring
# template's next occurrence starts clean. See ROADMAP.md "Chat Moderation".

async def _get_net_or_404(db: AsyncSession, net_id: int) -> Net:
    result = await db.execute(select(Net).where(Net.id == net_id))
    net = result.scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    return net


async def _broadcast_net_mute_changed(net_id: int, data: dict) -> None:
    """Push a net-wide mute change to every connected viewer immediately.

    Without this, an already-open tab only fetches the net-wide mute list
    once on load -- its banner/manage list would silently go stale until a
    reload, even though the broadcast-suppression in _broadcast_chat_message
    is already correctly hiding the muted author's *messages* live. Carries
    no message content, so it's safe to send to every connection including
    guests -- nothing here needs the guest_message redaction path."""
    from app.main import manager
    await manager.broadcast(
        {"type": "chat_net_mute_changed", "data": data, "timestamp": datetime.now(UTC).isoformat()},
        net_id,
    )


@router.get("/nets/{net_id}/net-mutes", response_model=List[ChatNetMuteResponse])
async def list_net_mutes(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Every net-wide mute currently active on this net, with who applied it.
    Any authenticated participant can fetch this -- everyone's client needs
    the muted-id set to filter its own view, not just staff -- but only the
    NCS/Logger management UI actually surfaces the applied-by audit fields."""
    result = await db.execute(
        select(ChatNetMute)
        .options(selectinload(ChatNetMute.muted), selectinload(ChatNetMute.applied_by))
        .where(ChatNetMute.net_id == net_id)
    )
    return [
        ChatNetMuteResponse(
            muted_user_id=mute.muted_user_id,
            callsign=mute.muted.callsign if mute.muted else None,
            applied_by_user_id=mute.applied_by_user_id,
            applied_by_callsign=mute.applied_by.callsign if mute.applied_by else None,
            created_at=mute.created_at,
        )
        for mute in result.scalars().all()
    ]


@router.post("/nets/{net_id}/net-mutes", response_model=ChatNetMuteResponse, status_code=status.HTTP_201_CREATED)
async def net_mute_station(
    net_id: int,
    body: ChatNetMuteCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Net-wide mute a station's chat messages (NCS/Logger only). Idempotent
    -- re-muting an already-muted station just updates who/when it was most
    recently applied by."""
    net = await _get_net_or_404(db, net_id)
    if not await check_net_permission(db, net, current_user, ["NCS", "LOGGER"]):
        raise HTTPException(status_code=403, detail="Not authorized")

    if body.muted_user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot mute yourself")

    target_result = await db.execute(select(User).where(User.id == body.muted_user_id))
    target_user = target_result.scalar_one_or_none()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")

    mute = await apply_net_mute(db, net, target_user, current_user)
    await db.commit()
    return await announce_net_mute(db, mute, target_user, current_user)


async def apply_net_mute(db: AsyncSession, net: Net, target_user: User, actor: User) -> ChatNetMute:
    """Net-wide mute a station, without committing. Shared with blocking a
    station (routers/net_blocks.py), which mutes its chat too. Re-muting an
    already-muted station updates who applied it and when."""
    existing = await db.execute(
        select(ChatNetMute).where(
            ChatNetMute.net_id == net.id,
            ChatNetMute.muted_user_id == target_user.id,
        )
    )
    mute = existing.scalar_one_or_none()
    if mute:
        mute.applied_by_user_id = actor.id
        mute.created_at = datetime.now(UTC)
    else:
        mute = ChatNetMute(net_id=net.id, muted_user_id=target_user.id, applied_by_user_id=actor.id)
        db.add(mute)
    record_net_event(db, "chat.station_muted", actor, net, subject=target_user,
                     details={"station": user_label(target_user)})
    return mute


async def announce_net_mute(db: AsyncSession, mute: ChatNetMute, target_user: User, actor: User) -> ChatNetMuteResponse:
    """After apply_net_mute is committed: count it toward the repeated-mute
    alert and tell every open tab."""
    await check_mutes(db, target_user)
    await db.refresh(mute)
    response = ChatNetMuteResponse(
        muted_user_id=mute.muted_user_id,
        callsign=target_user.callsign,
        applied_by_user_id=actor.id,
        applied_by_callsign=actor.callsign,
        created_at=mute.created_at,
    )
    await _broadcast_net_mute_changed(mute.net_id, {**response.model_dump(mode="json"), "active": True})
    return response


@router.delete("/nets/{net_id}/net-mutes/{muted_user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def net_unmute_station(
    net_id: int,
    muted_user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Lift a net-wide mute (NCS/Logger only). Any active NCS/Logger may lift
    it, not just whoever applied it -- it's a moderation action on the net,
    not a personal setting. No-op (still 204) if it was never set."""
    net = await _get_net_or_404(db, net_id)
    if not await check_net_permission(db, net, current_user, ["NCS", "LOGGER"]):
        raise HTTPException(status_code=403, detail="Not authorized")

    result = await db.execute(
        select(ChatNetMute).where(
            ChatNetMute.net_id == net_id,
            ChatNetMute.muted_user_id == muted_user_id,
        )
    )
    mute = result.scalar_one_or_none()
    if mute:
        record_net_event(db, "chat.station_unmuted", current_user, net, subject_user_id=muted_user_id)
        await db.delete(mute)
        await db.commit()
        await _broadcast_net_mute_changed(net_id, {"muted_user_id": muted_user_id, "active": False})
    return None
