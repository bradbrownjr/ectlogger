"""
Name and town for a callsign ECTLogger doesn't know yet, from HamDB.org.

API (https://hamdb.org/api, read 2027-01-01): GET /v1/{callsign}/json/{appname},
no key. An unknown callsign answers 200 with messages.status NOT_FOUND. A call
with a slash in it is a 404, so the base callsign is looked up.

Terms (https://hamdb.org/terms, read 2027-01-01): real-time lookups by logging
software are allowed, and so is caching a callsign somebody looked up, with 24
hours as the example. Looking up callsigns nobody asked for, or running through
a list to fill a cache, is not. Call this only for a callsign somebody entered.

HamDB also returns the licensee's street address and coordinates. They are
dropped here: only what StationDetails holds may leave this module.

lookup_station() looks in HamDB's weekly file first (services/hamdb_file.py) and
asks the live site only about a callsign the file doesn't have: a licence newer
than the file, a typo, or a country HamDB barely covers.
"""
import asyncio
import re
import time
from collections import deque
from dataclasses import dataclass
from typing import Optional

import httpx

from app.logger import logger
from app.services import hamdb_file

API_URL = "https://api.hamdb.org/v1"
APP_NAME = "ectlogger"  # HamDB asks each client to name itself

# The whole lookup, connection included. Net control is waiting to read a name.
TIMEOUT_SECONDS = 2.0
CACHE_SECONDS = 24 * 60 * 60
CACHE_MAX = 5000
# After this many failures in a row, leave HamDB alone for a while: otherwise an
# outage adds the full timeout to every station whose account has no location.
FAILURES_BEFORE_PAUSE = 2
COOLDOWN_SECONDS = 60
# Ceiling on requests from this server, all users together. A busy net logs
# far fewer new stations; this stops anyone reading through callsigns here and
# getting the server blocked.
MAX_PER_MINUTE = 30

# An amateur callsign: prefix, digit, suffix ending in a letter. GMRS calls
# (WRXX123) and tactical calls don't match and are never sent.
_CALLSIGN = re.compile(r"^[A-Z0-9]{1,3}[0-9][A-Z0-9]{0,3}[A-Z]$")


@dataclass(frozen=True)
class StationDetails:
    name: Optional[str] = None      # first name, or the club's name
    location: Optional[str] = None  # "Town, ST", or "Town, Country" outside the US and Canada


NOTHING = StationDetails()

_cache: dict[str, tuple[float, StationDetails]] = {}
_sent: deque[float] = deque()
_failures = 0
_paused_until = 0.0
_client: Optional[httpx.AsyncClient] = None


def reset() -> None:
    """Forget cached answers and limits (tests)."""
    global _failures, _paused_until
    _cache.clear()
    _sent.clear()
    _failures = 0
    _paused_until = 0.0


def base_callsign(callsign: str) -> Optional[str]:
    """The licensed callsign in "W1AW/1" or "VE3/W1AW", or None if there isn't one."""
    parts = [p for p in callsign.strip().upper().split("/") if _CALLSIGN.match(p)]
    return max(parts, key=len) if parts else None


def _readable(text: str) -> str:
    """Registries store many entries in capitals: "WINSTON-SALEM" -> "Winston-Salem".
    Text that already has lower case is left alone."""
    text = " ".join(text.split())
    if text != text.upper():
        return text
    return re.sub(r"(^|[\s\-])(\w)", lambda m: m.group(1) + m.group(2).upper(), text.lower())


def parse(record: dict) -> StationDetails:
    """The fields ECTLogger uses, from HamDB's "callsign" block."""
    def field(key: str) -> str:
        return (record.get(key) or "").strip()

    # US records carry a licence status. Anything but active is not trusted to
    # describe who is on the air; other countries leave it blank.
    if field("status") not in ("", "A"):
        return NOTHING

    country = field("country")
    first = field("fname")
    if first:
        # Canadian records hold every given name ("David Killam")
        name = _readable(first.split()[0] if country == "Canada" else first)
    else:
        name = field("name")  # a club; capitals kept, since they hold initials (ARRL)

    town = _readable(field("addr2"))
    region = field("state") if country in ("United States", "Canada") else country
    location = f"{town}, {region}" if town and region else town
    return StationDetails(name=name or None, location=location or None)


def _make_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=TIMEOUT_SECONDS, headers={"User-Agent": "ECTLogger"})
    return _client


async def warm_up() -> None:
    """Create the one client every lookup reuses. It loads the certificate
    store, which took 0.85 s or more on beta's hardware and blocks, so the app
    does it at startup, in a thread, and not inside the first lookup's timeout."""
    await asyncio.to_thread(_make_client)


async def _fetch(callsign: str) -> StationDetails:
    client = _client or await asyncio.to_thread(_make_client)
    response = await client.get(f"{API_URL}/{callsign}/json/{APP_NAME}")
    response.raise_for_status()
    body = response.json()["hamdb"]
    if body["messages"]["status"] != "OK":
        return NOTHING
    return parse(body["callsign"])


async def lookup_station(callsign: str) -> StationDetails:
    """Name and town for a callsign, or NOTHING. Never raises, and never takes
    longer than TIMEOUT_SECONDS: a failed lookup must not hold up a check-in.

    A station signing with a suffix (/1, /M) is away from its licence address,
    so it gets the name only.
    """
    global _failures, _paused_until
    base = base_callsign(callsign)
    if base is None:
        return NOTHING

    now = time.monotonic()
    cached = _cache.get(base)
    record = await asyncio.to_thread(hamdb_file.find, base)
    if record:
        details = parse(record)
    elif cached and now - cached[0] < CACHE_SECONDS:
        details = cached[1]
    else:
        while _sent and now - _sent[0] >= 60:
            _sent.popleft()
        if now < _paused_until or len(_sent) >= MAX_PER_MINUTE:
            return NOTHING
        _sent.append(now)
        try:
            # wait_for as well as httpx's timeout, which is per step, not in total
            details = await asyncio.wait_for(_fetch(base), TIMEOUT_SECONDS)
        except Exception as e:
            _failures += 1
            if _failures >= FAILURES_BEFORE_PAUSE:
                _paused_until = time.monotonic() + COOLDOWN_SECONDS
            logger.warning("HAMDB", f"Lookup of {base} failed: {type(e).__name__}: {e}")
            return NOTHING
        _failures = 0
        if len(_cache) >= CACHE_MAX:
            _cache.pop(next(iter(_cache)))
        _cache[base] = (now, details)

    if "/" in callsign:
        return StationDetails(name=details.name)
    return details
