"""Text messages through one Twilio account for the whole site
(TEAM-ACTIVATION-CALLOUTS.md 5.15). Set up in Admin > Texting, never in .env.

This module holds the account, the numbers and the sending. Who may be texted
is teams/texting.py.

A text goes out only while all of these hold (sending_ready):
- the site's mode is "on", with every setting filled in and readable. A copy of
  the database on a server with another SECRET_KEY can't read the secrets, so
  it can't text anyone;
- EMAIL_ENABLED is on. It is the switch a test server uses to reach nobody.

Facts from Twilio, read 2026-12-25:
- Sending is POST /Accounts/{sid}/Messages.json with HTTP Basic auth, the API
  key's SID and secret (docs/usage/requests-to-twilio).
- A number sends nothing to the US until it is registered, codes included:
  error 30034 for a local number, 30032 for a toll-free one (docs/api/errors).
  So people agree first and confirm the number once texting is on.
- After STOP, a send to that number is refused with error 21610, until the
  person texts START (help.twilio.com/articles/223134027).
- 21211 is a bad number, 21614 one that can't get texts, 21408 a place the
  account isn't allowed to text (docs/api/errors).
"""
import base64
import hashlib
import hmac
import math
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import and_, func, or_, select, update

from app.config import settings
from app.logger import logger
from app.models import TextingSettings, TextMessage

API = "https://api.twilio.com/2010-04-01/Accounts"
TIMEOUT = httpx.Timeout(15.0, connect=5.0)
MODES = ("off", "signup", "on")
OPTED_OUT = 21610
REFUSED = {
    21211: "That isn't a working phone number. Check it and try again.",
    21614: "That number can't get texts. Use a cell phone number.",
    21408: "ECTLogger can't text that number's area.",
}

# +1 is shared by the US, Canada and about 20 other countries. This is for
# teams in the US and Canada, and codes sent to the others are a known
# way to run up someone's bill, so those area codes are refused before sending.
# Source: nanpa.com/resources/area-code-map/territories, read 2026-12-25: countries outside
# the US, its territories and Canada.
OTHER_COUNTRIES = frozenset(
    "242 246 264 268 284 345 441 473 649 658 664 721 758 767 784 809 829 849 868 869 876".split())
NOT_PHONES = frozenset("800 822 833 844 855 866 877 880 881 882 883 884 885 886 887 888 889 900".split())


def now():
    return datetime.now(timezone.utc)


# ========== NUMBERS ==========

def normalize_number(typed):
    """A US or Canadian number as +1 and ten digits, or None."""
    if re.search(r"[^\d\s().+\-]", typed or ""):
        return None
    digits = re.sub(r"\D", "", typed or "")
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    elif (typed or "").strip().startswith("+"):
        return None  # another country's number that happens to have ten digits
    if not re.fullmatch(r"[2-9]\d{2}[2-9]\d{6}", digits) or digits[:3] in OTHER_COUNTRIES | NOT_PHONES:
        return None
    return "+1" + digits


def number_key(number):
    """The same key for the same number, and useless without SECRET_KEY: a
    plain hash of ten digits can be worked back by trying them all."""
    return hmac.new(settings.secret_key.encode(), b"ectlogger-text-number-v1:" + number.encode(),
                    hashlib.sha256).hexdigest()


def new_code():
    return f"{secrets.randbelow(1_000_000):06d}"


def code_hash(code, key):
    return hmac.new(settings.secret_key.encode(), f"ectlogger-text-code-v1:{key}:{code}".encode(),
                    hashlib.sha256).hexdigest()


# ========== THE SITE'S ACCOUNT ==========

async def load_settings(db, *, lock=False):
    """The one settings row, or None before anyone has saved it. With lock, no
    other text is counted against the month until the transaction ends."""
    if lock:
        await db.execute(update(TextingSettings).where(TextingSettings.id == 1).values(id=1))
    return await db.scalar(select(TextingSettings).where(TextingSettings.id == 1)
                           .execution_options(populate_existing=True))


def missing(row):
    """What still has to be filled in before texts can go out."""
    names = (("account_sid", "Account SID"), ("api_key_sid", "API key SID"), ("api_key_secret", "API key secret"),
             ("auth_token", "Auth token"), ("from_number", "Phone number"), ("operator_name", "Run by"),
             ("support_email", "Help email"))
    return [label for name, label in names if row is None or not getattr(row, name)]


def signup_open(row):
    return row is not None and row.mode in ("signup", "on")


def sending_ready(row):
    return row is not None and row.mode == "on" and not missing(row) and settings.email_enabled


async def texts_this_month(db, *where):
    """Texts since the first of the month (UTC, as Twilio bills), without the
    ones that never went. One still waiting to go is counted."""
    start = now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return await db.scalar(select(func.count(TextMessage.id)).where(
        TextMessage.created_at >= start, TextMessage.status.not_in(("failed", "skipped")), *where)) or 0


def small_share(limit):
    """How far codes and other small texts may take the month. The rest is
    kept for deployments, so sign-ups can't use up an emergency's texts."""
    return limit - limit // 5


async def left_for(db, site, team):
    """Deployment texts this team can still send this month."""
    used = await texts_this_month(db, TextMessage.team_id == team.id, TextMessage.purpose == "deployment")
    return max(0, min(site.monthly_limit - await texts_this_month(db), team.texting_limit - used))


# ========== LENGTH AND COST ==========
# A text is sent and charged in segments: 160 plain characters, or 153 each when
# there are several; 70 and 67 as soon as one character isn't in the GSM-7 set
# (twilio.com/docs/glossary/what-sms-character-limit, read 2026-12-25). The set
# is 3GPP TS 23.038's default alphabet; the second line counts as two each.

GSM7 = frozenset("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
                 "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")
GSM7_DOUBLE = frozenset("^{}\\[~]|€")
# Dollars a segment from a US local number: 0.0083 and up to 0.005 for the phone
# company (twilio.com/en-us/sms/pricing/us, read 2026-12-25). An estimate only.
SEGMENT_COST = 0.0133
TYPOGRAPHY = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
                            "\u2026": "...", "\u00a0": " "})


def plain(words):
    """One line, with the curly quotes and dashes a phone types made plain:
    each one would make the whole text cost about twice as much."""
    return " ".join((words or "").translate(TYPOGRAPHY).split())


def segments(body):
    if all(c in GSM7 or c in GSM7_DOUBLE for c in body):
        length, single, part = len(body) + sum(c in GSM7_DOUBLE for c in body), 160, 153
    else:
        length, single, part = len(body.encode("utf-16-le")) // 2, 70, 67
    return 1 if length <= single else math.ceil(length / part)


# ========== WHAT TWILIO TELLS US ==========

REPLY_PATH, STATUS_PATH = "/api/texting/webhook/reply", "/api/texting/webhook/status"


# Twilio tries a reply again when this server is restarting or busy. By default it
# does so only when it can't connect. It leaves the part after # out of the request
# and of the signature, and the same reply twice counts once
# (docs/usage/webhooks/webhooks-connection-overrides, read 2026-12-26).
RETRY = "#rc=3&rp=5xx,ct,rt"


def public_url(path):
    """Built from FRONTEND_URL, never from the request: behind the proxy the
    request's own address isn't the one Twilio signed."""
    return settings.frontend_url.rstrip("/") + path


def signed_by_twilio(auth_token, url, fields, signature):
    """Whether Twilio made this request: base64 HMAC-SHA1, keyed by the Auth
    Token, of the address and then every form field's name and value, sorted by
    name (docs/usage/webhooks/webhooks-security; the details, the port Twilio
    may or may not include among them, are twilio-python's request_validator.py,
    read 2026-12-25). fields: [(name, value)]."""
    if not auth_token or not signature:
        return False
    tail = "".join(name + value for name, value in sorted(set(fields)))
    scheme, _, rest = url.partition("://")
    host, slash, path = rest.partition("/")
    bare = host.rsplit(":", 1)[0] if re.search(r":\d+$", host) else host
    with_port = host if bare != host else f"{host}:{443 if scheme == 'https' else 80}"
    good = False
    for name in (bare, with_port):
        made = hmac.new(auth_token.encode(), f"{scheme}://{name}{slash}{path}{tail}".encode(), hashlib.sha1).digest()
        good |= hmac.compare_digest(base64.b64encode(made), signature.encode())
    return good


# How far along a text is. Twilio's reports can come late or out of order
# (docs/messaging/guides/track-outbound-message-status), so a text only moves forward.
WAITING, HANDED_OVER, SENT = ("waiting",), ("sending", "queued", "accepted", "scheduled", "unknown"), ("sent",)
FINISHED = ("delivered", "undelivered", "failed", "canceled", "read")


def _earlier(status):
    """The statuses this one may replace."""
    if status in FINISHED:
        return WAITING + HANDED_OVER + SENT
    return WAITING + HANDED_OVER if status in SENT + HANDED_OVER else ()


async def settle(db, message_id, status, *, sid=None, error_code=None, segments=None):
    """Move one text forward. Nothing changes when it has gone further already,
    or when the report names another message than the one this row became."""
    mine = and_(TextMessage.id == message_id, or_(TextMessage.provider_sid.is_(None), TextMessage.provider_sid == sid))
    if sid is not None:
        await db.execute(update(TextMessage).where(mine).values(
            provider_sid=sid, segments=func.coalesce(TextMessage.segments, segments)))
    moved = await db.execute(update(TextMessage).where(mine, TextMessage.status.in_(_earlier(status))).values(
        status=status, error_code=error_code))
    return bool(moved.rowcount)


# ========== SENDING ==========

@dataclass(frozen=True)
class Sent:
    status: str  # Twilio's own word, "failed" or "unknown"
    sid: str | None = None
    error_code: int | None = None
    segments: int | None = None


async def _post(url, data, auth):
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        return await client.post(url, data=data, auth=auth)


async def _get(url, auth, params=None):
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        return await client.get(url, params=params, auth=auth)


async def send(account, to, body, message_id, useful_for=None):
    """Hand one text to Twilio, once. A timeout is "unknown": it may have gone,
    so the caller never repeats it. Holds no database lock, since it waits on
    the network. The report address carries our own id, so a text that got no
    answer is still recognized. useful_for: Twilio drops it after that long in
    its queue (ValidityPeriod, docs/messaging/api/message-resource)."""
    form = {"To": to, "From": account.from_number, "Body": body}
    if settings.frontend_url.startswith("https://"):  # Twilio needs an address it can reach
        form["StatusCallback"] = public_url(f"{STATUS_PATH}?m={message_id}")
    if useful_for is not None:
        form["ValidityPeriod"] = str(int(useful_for.total_seconds()))
    try:
        answer = await _post(f"{API}/{account.account_sid}/Messages.json", form,
                             (account.api_key_sid, account.api_key_secret))
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return Sent("failed")  # never reached Twilio
    except httpx.HTTPError as exc:
        logger.error("TEXTING", f"No answer from Twilio: {type(exc).__name__}")
        return Sent("unknown")
    try:
        said = answer.json()
    except ValueError:
        said = {}
    if answer.status_code == 201:
        segments = str(said.get("num_segments") or "")
        return Sent(str(said.get("status") or "queued")[:20], said.get("sid"), said.get("error_code"),
                    int(segments) if segments.isdigit() else None)
    if answer.status_code >= 500:
        return Sent("unknown")
    code = said.get("code") if isinstance(said.get("code"), int) else None
    # Never the number or the words: Twilio's message can repeat the number.
    logger.error("TEXTING", f"Twilio refused a text: HTTP {answer.status_code}, error {code}")
    return Sent("failed", error_code=code)


async def finish(db, message_id, result):
    """Write down what became of a text, in its own transaction."""
    await settle(db, message_id, result.status, sid=result.sid, error_code=result.error_code, segments=result.segments)
    await db.commit()


@dataclass(frozen=True)
class Account:
    """The settings copied off the row, for use after the transaction ends."""
    account_sid: str
    api_key_sid: str
    api_key_secret: str
    from_number: str


def account_of(row):
    return Account(row.account_sid, row.api_key_sid, row.api_key_secret, row.from_number)


# ========== CHECKING THE SETTINGS ==========

async def check(row):
    """What is wrong with the saved settings, without texting anyone: the API
    key and number by looking the number up, the auth token by reading the
    account (an API key can't: docs/iam/api-keys). Empty when all is well."""
    if left := missing(row):
        return [f"Still to fill in: {', '.join(left)}."]
    problems = []
    try:
        found = await _get(f"{API}/{row.account_sid}/IncomingPhoneNumbers.json",
                           (row.api_key_sid, row.api_key_secret), {"PhoneNumber": row.from_number})
        if found.status_code in (401, 403, 404):
            problems.append("Twilio didn't accept the Account SID, API key SID and API key secret together.")
        elif found.status_code != 200:
            problems.append(f"Twilio answered with an error (HTTP {found.status_code}). Try again later.")
        else:
            numbers = found.json().get("incoming_phone_numbers") or []
            if not numbers:
                problems.append("This Twilio account doesn't have that phone number.")
            elif not (numbers[0].get("capabilities") or {}).get("sms"):
                problems.append("That phone number can't send texts.")
            elif ((numbers[0].get("sms_url") or "").partition("#")[0], numbers[0].get("sms_method", "POST")) != (
                    public_url(REPLY_PATH), "POST"):
                problems.append("Replies won't reach ECTLogger. On the number's page in Twilio, set A message comes in "
                                f"to Webhook, {public_url(REPLY_PATH)}{RETRY}, HTTP POST.")
        account = await _get(f"{API}/{row.account_sid}.json", (row.account_sid, row.auth_token))
        if account.status_code in (401, 403, 404):
            problems.append("Twilio didn't accept the auth token.")
        elif account.status_code == 200 and account.json().get("status") != "active":
            problems.append("The Twilio account isn't active.")
    except (httpx.HTTPError, ValueError):
        problems.append("Twilio couldn't be reached. Try again later.")
    return problems


CODE_LASTS = timedelta(minutes=10)
