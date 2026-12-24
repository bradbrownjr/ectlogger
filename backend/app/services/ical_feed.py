"""iCalendar for the signed-out reader of a user's subscribed schedules."""
import re
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import NetTemplate, NetTemplateSubscription
from app.schemas import FrequencyResponse
from app.services.schedule_occurrences import get_occurrences
from app.utils import redact_contact_info


def escape_text(value: str) -> str:
    """Escape a TEXT property per RFC 5545 section 3.3.11."""
    # A literal backslash must be escaped before introducing any new ones.
    value = value.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value)
    return value.replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def fold_line(line: str) -> str:
    """RFC 5545 section 3.1 counts octets, including the continuation space."""
    parts = []
    part = ""
    size = 0
    for character in line:
        width = len(character.encode("utf-8"))
        if size + width > 75:
            parts.append(part)
            part = " "
            size = 1
        part += character
        size += width
    parts.append(part)
    return "\r\n".join(parts)


def _tone_label(tone: str) -> str:
    return f"PL {tone}" if re.fullmatch(r"\d+(?:\.\d+)?", tone) else tone


def _frequency_label(frequency: FrequencyResponse) -> str:
    """Match frequencyList.ts and channelPlan.ts for calendar locations."""
    if not frequency.frequency:
        if frequency.network and frequency.talkgroup:
            return f"{frequency.network} TG{frequency.talkgroup}"
        return frequency.network or ""

    parts = [frequency.frequency]
    # channel_plan.normalize_offset stores signed MHz to three decimal places.
    if frequency.offset:
        parts.append(frequency.offset.replace("-", "−"))
    tx = (frequency.tx_tone or "").strip()
    rx = (frequency.rx_tone or "").strip()
    if tx:
        parts.append(_tone_label(tx))
    if rx and rx != tx:
        parts.append(f"RX {_tone_label(rx)}")
    if frequency.bandwidth in ("N", "W"):
        parts.append(frequency.bandwidth)
    return " ".join(parts)


def _utc_stamp(value: datetime) -> str:
    # RFC 5545 section 3.3.5, UTC form. get_occurrences supplies aware starts.
    return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


async def subscribed_schedule_ids(db: AsyncSession, user_id: int) -> list[int]:
    """The schedules a feed covers: the owner's subscriptions that are active.
    Shared by the feed and the owner's Profile section, so the count shown
    there is the feed's own."""
    return list((await db.scalars(
        select(NetTemplate.id).join(NetTemplateSubscription)
        .where(NetTemplateSubscription.user_id == user_id, NetTemplate.is_active.is_(True))
    )).all())


async def build_calendar_feed(db: AsyncSession, user_id: int, now: datetime) -> str:
    """Build one event per visible occurrence, including recently held nets."""
    template_ids = await subscribed_schedule_ids(db, user_id)
    occurrences = await get_occurrences(
        db, now - timedelta(days=7), now + timedelta(days=90), now=now, template_ids=template_ids,
    )
    origin = settings.frontend_url.rstrip("/")
    host = urlsplit(origin).netloc
    stamp = _utc_stamp(now)
    events = []
    for occurrence in occurrences:
        if occurrence.is_cancelled or occurrence.is_skipped:
            continue
        start = _utc_stamp(occurrence.start)
        if occurrence.net_id is None:
            url = f"{origin}/scheduler/{occurrence.template_id}"
        else:
            url = f"{origin}/nets/{occurrence.net_id}"
        # Use the public fields that ScheduleCalendar.tsx gives its date
        # download. A reader only needs the NCS callsign and radio channels.
        title = occurrence.name
        if occurrence.ncs_callsign:
            title += f" (NCS: {occurrence.ncs_callsign})"
        description = redact_contact_info(occurrence.description)
        description = f"{description}\n{url}" if description else url
        location = ", ".join(filter(None, map(_frequency_label, occurrence.frequencies)))
        events.append([
            f"UID:schedule-{occurrence.template_id}-{start}@{host}",
            f"DTSTAMP:{stamp}", f"DTSTART:{start}",
            f"DTEND:{_utc_stamp(occurrence.start + timedelta(hours=1))}",
            f"SUMMARY:{escape_text(redact_contact_info(title))}",
            f"DESCRIPTION:{escape_text(description)}",
            f"LOCATION:{escape_text(redact_contact_info(location))}",
            f"URL:{url}",
        ])
    return write_calendar(events)


def write_calendar(events: Iterable[list[str]], name: str = "ECTLogger") -> str:
    """Write VCALENDAR and VEVENT boundaries, folding and CRLF (RFC 5545 §§3.1, 3.4, 3.6.1).
    name: what a calendar app calls the subscription."""
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ECTLogger//Calendar//EN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{escape_text(name)}",
        # RFC 7986 section 5.7. Older readers use X-PUBLISHED-TTL.
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H",
    ]
    for properties in events:
        lines.extend(["BEGIN:VEVENT", *properties, "END:VEVENT"])
    lines.append("END:VCALENDAR")
    return "\r\n".join(map(fold_line, lines)) + "\r\n"
