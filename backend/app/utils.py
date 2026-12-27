"""Shared utility helpers used across the backend."""

import base64
import hashlib
import json
import re
from io import BytesIO
from datetime import datetime, timezone as dt_timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import qrcode
from PIL import Image, ImageOps

# Single source of truth for where uploaded avatar files live on disk.
# routers/users.py imports this rather than redefining it.
AVATAR_DIR = Path(__file__).resolve().parents[1] / "data" / "avatars"
AVATAR_DIR.mkdir(parents=True, exist_ok=True)

# Single source of truth for the uploaded instance logo (Admin -> Branding).
# One file for the whole instance, not per-user, unlike AVATAR_DIR.
LOGO_DIR = Path(__file__).resolve().parents[1] / "data" / "logo"
LOGO_DIR.mkdir(parents=True, exist_ok=True)

# Uploaded per-net and per-template (schedule) logos. Distinct from LOGO_DIR
# above (the single instance-wide branding logo) -- routers/nets_core.py and
# templates_core.py import this rather than redefining it.
NET_LOGO_DIR = Path(__file__).resolve().parents[1] / "data" / "net_logos"
NET_LOGO_DIR.mkdir(parents=True, exist_ok=True)

# Maps an opened image's detected PIL format to the (extension, save format)
# used by save_resized_logo below. Anything not in this map (an unusual or
# missing format) falls back to PNG, the safest lossless default.
_LOGO_FORMATS = {
    "JPEG": ("jpg", "JPEG"),
    "PNG": ("png", "PNG"),
    "WEBP": ("webp", "WEBP"),
}


def save_resized_logo(pil_image: Image.Image, dest_dir: Path, max_dim: int) -> Path:
    """Resize an uploaded net/schedule logo and save it back in the format
    it was uploaded in, rather than normalizing every upload to JPEG.

    PNG, JPEG, and WebP are all natively viewable in a standard browser, so
    there's no reason to convert between them -- forcing everything to JPEG
    (the previous behavior) flattened any alpha channel onto black, so a
    transparent PNG logo came back with a solid black background instead
    of staying transparent. JPEG has no alpha channel at all, so a JPEG
    source is still flattened to RGB; PNG/WebP sources keep whatever
    transparency they arrived with.

    The file is named after its own contents (``logo-<sha256 prefix>.<ext>``),
    never after the net or schedule it was uploaded to. Several nets and
    schedules share one logo file (every net made from a schedule points at
    the schedule's), so a file named ``template-11.jpg`` was overwritten or
    deleted under every past net from that schedule whenever its manager
    changed the logo. A content-named file never changes once written, and
    services/net_logos.py::release_logo deletes it only when nothing points
    at it any more. Uploading the same image twice yields the same file.
    """
    # Capture format before exif_transpose: when it actually rotates pixels
    # (portrait phone photos with an EXIF orientation tag), it returns a new
    # Image object that doesn't carry over .format, which would otherwise
    # silently fall back to PNG for a real JPEG/WebP upload.
    original_format = pil_image.format
    pil_image = ImageOps.exif_transpose(pil_image)
    ext, save_format = _LOGO_FORMATS.get(original_format or "", ("png", "PNG"))

    if save_format == "JPEG":
        if pil_image.mode in {"RGBA", "LA", "P"}:
            pil_image = pil_image.convert("RGB")
    elif pil_image.mode == "P":
        # A palette image (e.g. an 8-bit PNG) can carry transparency via a
        # tRNS chunk that only survives if promoted to RGBA before saving.
        pil_image = pil_image.convert("RGBA")

    pil_image.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

    buffer = BytesIO()
    save_kwargs = {"quality": 90} if save_format == "JPEG" else {}
    pil_image.save(buffer, format=save_format, **save_kwargs)
    data = buffer.getvalue()

    dest = dest_dir / f"logo-{hashlib.sha256(data).hexdigest()[:20]}.{ext}"
    if not dest.exists():
        dest.write_bytes(data)
    return dest


def mask_email(email: Optional[str]) -> Optional[str]:
    """b••••••@gmail.com: enough to recognise your own inbox (the expired-link
    page), or for a schedule manager to recognise an operator's before
    linking them, without handing the address out."""
    if not email or "@" not in email:
        return None
    local, _, domain = email.partition('@')
    return f"{local[:1]}{'•' * max(len(local) - 1, 3)}@{domain}"


def normalize_email(email: str) -> str:
    """Single source of truth for email normalization: strip + lowercase.

    users.email is a plain case-sensitive unique index, so two logins that
    differ only in case are treated as different addresses unless every
    write and lookup normalizes first. Every schema/route that accepts an
    email must call this rather than comparing/storing it raw.
    """
    return email.strip().lower()


def qr_data_uri(text: str) -> str:
    """A QR code as a PNG data URI, drawn here so the text goes to no other service."""
    buf = BytesIO()
    qrcode.make(text).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def safe_redirect_path(path: Optional[str]) -> Optional[str]:
    """Validate a post-sign-in destination: a path inside this app, or nothing.

    The value is put on an emailed sign-in link, so it must never be able to
    send someone to another site. Only a path starting with a single "/" is
    accepted: "//host" and "/\\host" are read by browsers as another origin,
    and a scheme ("https:...") never starts with "/" at all. Raises ValueError
    for anything else, so a schema validator can use it directly.
    """
    if path is None or path == "":
        return None
    if (
        len(path) > 300
        or not path.startswith("/")
        or path.startswith("//")
        or "\\" in path
        or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in path)
    ):
        raise ValueError("redirect must be a path within this site")
    return path


_EMAIL_LIKE_PATTERN = re.compile(r"\S+@\S+\.\S+")
_URL_LIKE_PATTERN = re.compile(
    r"(https?://\S+|www\.\S+|\b[a-z0-9-]+\.(?:com|net|org|us|io|tv|me|co|gov|edu|info|biz)(?:/\S*)?\b)",
    re.IGNORECASE,
)


def looks_like_email(value: Optional[str]) -> bool:
    """Mirrors frontend/src/utils/nameFieldGuard.ts's looksLikeEmail -- keep
    both in sync if either pattern changes."""
    return bool(value) and bool(_EMAIL_LIKE_PATTERN.search(value.strip()))


def looks_like_url(value: Optional[str]) -> bool:
    """Mirrors frontend/src/utils/nameFieldGuard.ts's looksLikeUrl."""
    return bool(value) and bool(_URL_LIKE_PATTERN.search(value.strip()))


def looks_like_email_or_url(value: Optional[str]) -> bool:
    """Server-side spam guard for check-in fields (routers/check_ins.py) --
    the frontend nudge alone never stops a deliberate spammer, since nothing
    prevents an API call that skips the UI entirely."""
    return looks_like_email(value) or looks_like_url(value)


# ========== SKYWARN SPOTTER NUMBER ==========
# There is no national spotter-number format: each NWS forecast office
# assigns its own. NWS Gray (GYX) uses county letters plus a number, written
# many ways in real data (YO248, CU-330, WST150, FR86, 21-028), and other
# offices use plain numbers or their own prefixes. So this checks the
# character set and length, never a per-state pattern, which would reject
# spotters from offices nobody here has seen yet. What it does rule out is
# anything that isn't an ID: NB9D put "YOUTUBE.COM/@NB9D" in his profile's
# spotter field, the NCS's check-in form auto-filled it into a field the net
# didn't show, the spam guard rejected it, and the NCS couldn't check in
# anyone until they turned the field on to clear it (2026-09-29).
# Mirrored by frontend/src/utils/spotterNumber.ts -- keep both in sync.
SPOTTER_NUMBER_MAX_LENGTH = 20
SPOTTER_NUMBER_RULE = (
    f"Spotter # can only contain letters, numbers, hyphens and spaces "
    f"(up to {SPOTTER_NUMBER_MAX_LENGTH} characters)"
)
_SPOTTER_NUMBER_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9 -]*$")


def normalize_spotter_number(value: Optional[str]) -> Optional[str]:
    """Upper-case and collapse whitespace; blank becomes None. Raises
    ValueError (with SPOTTER_NUMBER_RULE) for anything that isn't a plain ID,
    so it can be used directly as a pydantic field validator.

    Only apply this to values being written (Create/Update schemas), never
    to a Response schema: stored rows predating this rule can still hold a
    bad value, and a validator there would 500 every read of them."""
    if value is None:
        return None
    normalized = " ".join(value.split()).upper()
    if not normalized:
        return None
    if len(normalized) > SPOTTER_NUMBER_MAX_LENGTH or not _SPOTTER_NUMBER_PATTERN.match(normalized):
        raise ValueError(SPOTTER_NUMBER_RULE)
    return normalized


def _custom_avatar_file_ok(custom_url: str) -> bool:
    """Check that an uploaded avatar's file still exists on disk and isn't empty.

    Uploads are validated and re-encoded via Pillow at write time (see
    routers/users.py), so a missing or zero-byte file at read time means the
    file was deleted, never copied (e.g. a database restored without its
    matching upload directory), or otherwise corrupted.
    """
    filename = custom_url.rsplit('/', 1)[-1]
    path = AVATAR_DIR / filename
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


# Master switch mirroring app_settings.gravatar_enabled. Cached in-process
# because get_avatar_url is called from UserResponse.from_orm, which is
# synchronous and has no database session to consult. Loaded at startup and
# refreshed whenever settings are saved -- see set_gravatar_enabled.
_gravatar_enabled = True


def set_gravatar_enabled(enabled: bool) -> None:
    """Update the cached Gravatar master switch (startup + on settings save)."""
    global _gravatar_enabled
    _gravatar_enabled = bool(enabled)


def gravatar_is_enabled() -> bool:
    return _gravatar_enabled


def get_avatar_url(email: Optional[str], custom_url: Optional[str] = None) -> Optional[str]:
    """Return a profile avatar URL for a user.

    If the user has uploaded a custom profile image (custom_url set) and the file
    still exists on disk and is non-empty, return that. Otherwise return a
    Gravatar URL computed from the email hash. The email is never sent to the
    frontend — only the resolved URL is exposed.

    Deliberately does NOT check whether the Gravatar actually exists. That check
    used to issue a blocking HTTP HEAD to gravatar.com per user: ~150-200 ms
    each, on all twelve endpoints returning UserResponse — including /users/me,
    which every authenticated page load hits. Worse, it used synchronous urllib
    inside async request handlers, so it stalled the event loop for every other
    request while it waited (66 users measured at 6.3 s of blocked loop).

    It was also unnecessary. Gravatar is built for direct client-side embedding,
    with the `d=` parameter deciding the fallback; `d=404` makes Gravatar answer
    404 when a user has no image, and MUI's <Avatar> renders its children (the
    user's initial) on any load failure — 404, blocked by an extension, offline,
    or DNS failure alike. The browser already does this job, in parallel, cached,
    and always current, with no server-side TTL to go stale.

    Returns None when Gravatar is disabled instance-wide, so no browser is ever
    asked to contact gravatar.com. Uploaded photos are served locally and remain
    available either way.
    """
    if custom_url and _custom_avatar_file_ok(custom_url):
        return custom_url
    if not email or not _gravatar_enabled:
        return None
    h = hashlib.md5(email.strip().lower().encode()).hexdigest()
    return f"https://www.gravatar.com/avatar/{h}?s=128&d=404&r=g"


def resolve_display_tz(user) -> Optional[ZoneInfo]:
    """Return the IANA zone a user's times should be displayed in for server-generated
    output (net log emails, CSV/ICS-309 exports), or None to mean "leave as UTC".

    None covers both real cases: the user has ``prefer_utc`` set, or they haven't
    got a ``timezone`` on file yet (the common case today, since nothing populates
    it automatically). Falling back to UTC rather than guessing a region keeps
    output correct for everyone until the frontend starts reporting a real zone.
    """
    if user is None or getattr(user, 'prefer_utc', False):
        return None
    tz_name = getattr(user, 'timezone', None)
    if not tz_name:
        return None
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return None


def to_display_tz(dt: Optional[datetime], tz: Optional[ZoneInfo]) -> Optional[datetime]:
    """Convert a UTC datetime for display in ``tz``. No-op when ``dt`` or ``tz`` is None."""
    if dt is None or tz is None:
        return dt
    aware = dt if dt.tzinfo else dt.replace(tzinfo=dt_timezone.utc)
    return aware.astimezone(tz).replace(tzinfo=None)


# The two ways an email names the day a net is on. The long form is the one
# the reminder and cancellation bodies have always shown; the short form goes
# in subjects, so each week's email threads on its own in a mail app
# (GitHub #19: weekly nets with identical subjects collapsed into one thread).
def format_net_date(local_dt, *, long: bool = False) -> str:
    """*local_dt* (a date, or a datetime already in the net's zone) as
    "Thu, Dec 3", or with long=True "Thursday, December 03, 2026"."""
    if long:
        return local_dt.strftime("%A, %B %d, %Y")
    return f"{local_dt.strftime('%a, %b')} {local_dt.day}"


def net_date_label(net, tz: Optional[ZoneInfo], *, long: bool = False) -> str:
    """The day *net* is on, in *tz* (None means UTC), for an email subject.

    Uses the scheduled start, else when it started (an ad hoc net has no
    scheduled time), else when it was created. Empty when it has none.
    *tz* is normally net_time_zone(db, net)."""
    instant = (getattr(net, "scheduled_start_time", None) or getattr(net, "started_at", None)
               or getattr(net, "created_at", None))
    if instant is None:
        return ""
    aware = instant if instant.tzinfo else instant.replace(tzinfo=dt_timezone.utc)
    return format_net_date(aware.astimezone(tz or dt_timezone.utc), long=long)


async def net_time_zone(db, net) -> Optional[ZoneInfo]:
    """The zone a net's own times are shown in when no single reader's
    preference applies (a group address, a subject line): its schedule's
    zone, or for a net with no schedule its manager's display zone, or None
    (UTC)."""
    from app.models import NetTemplate, User
    if net.template_id:
        from app.routers.ncs_schedule import _template_local_tz
        template = await db.get(NetTemplate, net.template_id)
        if template is not None:
            return _template_local_tz(template)
    owner = await db.get(User, net.owner_id) if net.owner_id else None
    return resolve_display_tz(owner)


def format_time_for_net(
    timestamp: datetime,
    net_started_at: datetime,
    net_closed_at: datetime = None,
) -> str:
    """Format a timestamp; include the date only when the net spans multiple days."""
    if not timestamp:
        return ""
    is_multi_day = False
    if net_started_at:
        end_date = net_closed_at or datetime.utcnow()
        if net_started_at.date() != end_date.date():
            is_multi_day = True
    return timestamp.strftime("%m/%d %H:%M:%S") if is_multi_day else timestamp.strftime("%H:%M:%S")


def check_in_time_for_net(check_in, tz: Optional[ZoneInfo], net_started_at: datetime, net_closed_at: datetime = None) -> str:
    """A check-in's time for a log, or blank for one added to a held log
    with no time recorded (CheckIn.time_not_recorded)."""
    if getattr(check_in, 'time_not_recorded', False):
        return ""
    return format_time_for_net(to_display_tz(check_in.checked_in_at, tz), net_started_at, net_closed_at)


def display_callsign(user) -> str:
    """Return the best available display callsign for a user.

    Falls back through: amateur callsign → GMRS callsign → display name → email.
    Supports GMRS-only users who have no amateur radio license.
    """
    if user is None:
        return ''
    return (
        getattr(user, 'callsign', None)
        or getattr(user, 'gmrs_callsign', None)
        or getattr(user, 'name', None)
        or getattr(user, 'email', '')
        or ''
    )


def user_callsigns(user) -> list[str]:
    """Every callsign a user's check-ins can be logged under.

    Current, GMRS, additional, and previous callsigns. Check-ins are matched to
    a person by these, not by ``CheckIn.user_id``: a station logged by voice
    before registering has ``user_id`` NULL, yet is still that operator's
    history. Profile stats, the profile popup, and the schedule-creation
    participation requirement all use this list so they never disagree (the
    requirement counted ``user_id`` alone until 2026-10-01 and refused AE1RE,
    GitHub #6, whose profile showed two nets).
    """
    callsigns = [user.callsign] if user.callsign else []
    if getattr(user, 'gmrs_callsign', None):
        callsigns.append(user.gmrs_callsign)
    for column in (user.callsigns, user.previous_callsigns):
        try:
            callsigns.extend(json.loads(column) if column else [])
        except (TypeError, ValueError):
            pass
    return callsigns


def format_ncs_attribution(rows) -> tuple:
    """Turn ordered (callsign, name) rows for a net's active NCS roles into the
    (ncs_callsign, ncs_name) pair the API exposes.

    A net can legitimately have several NCS at once (multi-desk exercises, or a
    manager who assigns the whole staff roster), so the callsign field is every
    active NCS comma-joined, oldest assignment first.

    The name is only returned when there is exactly ONE NCS. Most accounts have
    no `name` on file, so comma-joining names independently produced lists of
    different lengths that no longer lined up: net 15 rendered as eight
    callsigns followed by a single unrelated name, and the ICS-309's
    "radio_operator" field became "Peter / WO1J, NB1T, N1HPR, ...". Callsigns
    are the unambiguous operator identifier, so for multi-NCS nets the name is
    dropped rather than shown misaligned. Callers that need a non-empty name
    (the ICS-309) fall back to the callsigns themselves.
    """
    callsigns = [r[0] for r in rows if r[0]]
    ncs_callsign = ", ".join(callsigns) or None
    ncs_name = rows[0][1] if len(rows) == 1 and rows[0][1] else None
    return ncs_callsign, ncs_name


_EMAIL_RE = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
# Matches common US phone formats -- (555) 123-4567, 555-123-4567,
# 555.123.4567, +1 555 123 4567, or a bare 5551234567 -- while the
# (?<!\d)/(?!\d) boundaries keep it from grabbing a piece of a longer digit
# run (a talkgroup ID, a ZIP+4, etc).
_PHONE_RE = re.compile(r'(?<!\d)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}(?!\d)')


# The free-text check-in fields that go through redact_contact_info for a
# guest (unauthenticated) viewer, wherever check-ins are shown or exported:
# CheckInResponse.from_orm and the net CSV export both read this list.
GUEST_REDACTED_CHECK_IN_FIELDS = ("location", "weather_observation", "feedback", "notes", "topic_response", "radio_model",
                                  "represents")


def redact_contact_info(text: Optional[str]) -> Optional[str]:
    """Best-effort redaction of email addresses and phone numbers from free
    text shown to unauthenticated (guest) viewers of a net's history.

    Regex-based PII detection is inherently imperfect -- this reduces casual
    exposure of a callback number or email address typed into a check-in
    note or chat message, it does not guarantee none is present. Callers
    apply this only when the requester is not logged in; a callsign and
    licensee name are already public via the FCC ULS, so those are left
    alone, and authenticated net participants always see the original
    text -- sharing a callback number during a net is normal coordination,
    not a leak.
    """
    if not text:
        return text
    text = _EMAIL_RE.sub('[redacted]', text)
    text = _PHONE_RE.sub('[redacted]', text)
    return text


# A pasted chat photo is stored as the message text: this prefix followed by a
# JSON payload (type, id, image_url, thumb_url, width, height; there is no
# caption), written by chat_image_marker below. The chat panel draws the
# picture from it. A log or export has no picture to draw, so it must never
# print the payload.
CHAT_IMAGE_PREFIX = "__CHAT_IMAGE__"
CHAT_IMAGE_LOG_TEXT = "[Photo]"


def chat_message_log_text(message: Optional[str]) -> Optional[str]:
    """A stored chat message as plain text for a log or export (ICS-309 rows,
    the chat log attachment). A photo reads "[Photo]", the same words the
    report page uses (frontend api/chat.ts::formatChatMessageText); anything
    else is returned unchanged. Storage and the chat panel are untouched.

    Apply it before redact_contact_info: the payload's file names are digits
    and hex, which the phone-number pattern can mangle."""
    if message and message.startswith(CHAT_IMAGE_PREFIX):
        return CHAT_IMAGE_LOG_TEXT
    return message


# Where main.py mounts backend/data/chat_images; ChatImage.image_path and
# thumb_path are relative to it.
CHAT_IMAGE_URL_BASE = "/api/chat-images/"


def chat_image_payload(image) -> dict:
    """The photo marker's JSON payload for a ChatImage row. The one place the
    format is written: the upload endpoint hands it to the browser, and
    guest_chat_text rebuilds it for guests."""
    return {
        "type": "chat_image",
        "id": image.id,
        "image_url": CHAT_IMAGE_URL_BASE + image.image_path,
        "thumb_url": CHAT_IMAGE_URL_BASE + image.thumb_path,
        "width": image.width,
        "height": image.height,
    }


def chat_image_marker(image) -> str:
    """The message text for a photo: CHAT_IMAGE_PREFIX plus the row's payload."""
    return CHAT_IMAGE_PREFIX + json.dumps(chat_image_payload(image), separators=(",", ":"))


def guest_chat_text(message) -> Optional[str]:
    """A chat message's text as a guest (signed-out viewer) sees it.

    A photo is rebuilt from its ChatImage row, never from the message text:
    the file names are random hex, and redact_contact_info would mangle any
    that happen to hold a phone-like digit run, breaking the photo. The text
    itself is not trusted, because anyone can send text that starts with
    CHAT_IMAGE_PREFIX and hide a phone number in a made-up URL. Only
    create_message links a row, and only the sender's own unattached upload
    on that net, so a forged or failed marker has no row and is redacted
    like any other text.

    `message.images` must be eager-loaded (see routers/chat.py
    CHAT_MESSAGE_LOADS); a lazy load raises under async SQLAlchemy."""
    images = getattr(message, "images", None) or []
    if images:
        # create_message links at most one row to a message.
        return chat_image_marker(min(images, key=lambda image: image.id))
    return redact_contact_info(message.message)
