"""Sign-in tablets at a meeting's door (M1A-10, TEAM-ACTIVATION-CALLOUTS.md 5.19).

The tablet sits in a public room with nobody signed in, so everything here
assumes whoever holds it is hostile. What it may do is decided by the
may_device_* rules in teams/access.py, over a DeviceAccess.

- Pairing: a team administrator makes a code (one per team, kept as a hash,
  used once, ten minutes). Trading it returns the device's key, also kept
  only as a hash.
- The key is not a session. It has its own header and is read only by
  routers/tablet.py. No other route looks at that header, and nothing here
  looks at a sign-in token.
- A person found by search is named by a reference that is good for one tap:
  see _reference.
- A change is recorded as made at the device, never as a person.

Writes run under the team lock. The caller commits.
"""
import hashlib
import hmac
import secrets
import unicodedata
from dataclasses import dataclass
from datetime import timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, or_, select, update

from app.config import settings
from app.models import Team, TeamMemberTag, TeamTagDevice, TeamTagDeviceCode, User
from app.teams import access as A
from app.teams import meetings
from app.teams import tag_boards as boards
from app.teams.history import record_team_history
from app.teams.locks import lock_team
from app.teams.members import now
from app.utils import qr_data_uri

# Letters and digits that aren't mistaken for each other off a screen. Left
# out: 0 O, 1 I L, 2 Z, 5 S, 8 B, U (looks like V) and 6 (looks like G).
CODE_ALPHABET = "ACDEFGHJKMNPQRTVWXY3479"
CODE_LENGTH = 10  # 23 ** 10 is 45 bits
CODE_LASTS = timedelta(minutes=10)
UNUSED_AFTER = timedelta(days=90)
LAST_USED_EVERY = timedelta(minutes=5)
SEARCH_MIN = 2
SEARCH_MAX = 8
CHANNEL = "tablet"

# One answer for every code that does not work, and one for every key.
BAD_CODE = "That code doesn't work. Ask a team administrator for a new one."
NOT_PAIRED = "This tablet is not paired."
NO_MEETING = "No meeting is open."
SEVERAL_MEETINGS = "More than one meeting is open. Ask whoever is running yours to choose it for this tablet."
NO_SEARCH = "Names can't be searched here."
# Shown only for someone already at another activity. It doesn't say so, but
# whoever sees it can work that out (docs/team-leads/activities.md).
CANT_TAG = "This tablet can't tag you in. Use your phone, or ask whoever is running the meeting."
CHANGED = "That was already recorded, or something changed. Search again."


def _hash(value):
    """Both secrets are random and long, so a plain digest is enough: there
    is no dictionary to try against it."""
    return hashlib.sha256(value.encode()).hexdigest()


# ========== PAIRING ==========

def _clean_code(text):
    return "".join(ch for ch in text.upper() if ch.isascii() and ch.isalnum())


async def make_code(db, access, user, name):
    """The team's one code, replacing any other. Returned here and nowhere else."""
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
    row = await db.scalar(select(TeamTagDeviceCode).where(TeamTagDeviceCode.team_id == access.team_id))
    if row is None:
        row = TeamTagDeviceCode(team_id=access.team_id)
        db.add(row)
    row.device_name, row.code_hash = name, _hash(code)
    row.created_by_id, row.expires_at = user.id, now() + CODE_LASTS
    await db.flush()
    shown = f"{code[:5]}-{code[5:]}"
    # A browser never sends what follows # to a server, so no log has the code
    # (RFC 9110 section 7.1).
    url = f"{settings.frontend_url.rstrip('/')}/tablet#{shown}"
    return dict(code=shown, url=url, image=qr_data_uri(url), expires_at=row.expires_at)


async def pair(db, text):
    """Trade a code for a new device's key. The code is gone afterward."""
    digest = _hash(_clean_code(text))
    team_id = await db.scalar(select(TeamTagDeviceCode.team_id).where(TeamTagDeviceCode.code_hash == digest))
    team = await lock_team(db, team_id) if team_id is not None else None
    # Read again under the lock: two devices may send the same code at once.
    code = None if team is None else await db.scalar(select(TeamTagDeviceCode).where(
        TeamTagDeviceCode.team_id == team.id, TeamTagDeviceCode.code_hash == digest,
        TeamTagDeviceCode.expires_at > now()).execution_options(populate_existing=True))
    maker = await db.get(User, code.created_by_id) if code is not None and code.created_by_id is not None else None
    # Whoever made it must still be allowed to, ten minutes later.
    if maker is None or not maker.is_active or not A.may_manage_tag_devices(await A.load_team_access(db, team, maker)):
        await db.rollback()
        raise HTTPException(400, BAD_CODE)
    key = secrets.token_urlsafe(32)
    device = TeamTagDevice(team_id=team.id, name=code.device_name, key_hash=_hash(key), paired_by_id=maker.id,
                           paired_at=now())
    db.add(device)
    await db.delete(code)
    await db.flush()
    record_team_history(db, team.id, "team.tag_device_paired", maker, details={
        "device_id": device.id, "name": device.name})
    return key


# ========== THE TEAM'S LIST ==========

def _unused(device, instant):
    return instant - (device.last_used_at or device.paired_at) >= UNUSED_AFTER


def _summary(device, paired_by):
    return dict(id=device.id, name=device.name, paired_by=paired_by, paired_at=device.paired_at,
                last_used_at=device.last_used_at, unused=_unused(device, now()))


async def list_devices(db, access):
    devices = (await db.scalars(select(TeamTagDevice).where(
        TeamTagDevice.team_id == access.team_id, TeamTagDevice.revoked_at.is_(None)
    ).order_by(func.lower(TeamTagDevice.name), TeamTagDevice.id))).all()
    meetings = await boards.open_meetings(db, access.team_id)
    shown = boards.meeting_on_tablets(meetings)
    labels = await boards._labels(db, {device.paired_by_id for device in devices}
                                  | {board.keeper_id for board in meetings})
    run = await boards.keepers_present(db, meetings)
    zone = ZoneInfo(access.team_timezone)
    return dict(devices=[_summary(device, labels.get(device.paired_by_id)) for device in devices],
                meetings=[dict(id=board.id, name=board.name,
                               keeper=labels.get(board.keeper_id) if board.id in run else None,
                               opened_at=board.opened_at.astimezone(zone), shown=board is shown) for board in meetings],
                search=access.roster_visible_to_members)


async def _device(db, team_id, device_id):
    device = await db.scalar(select(TeamTagDevice).where(
        TeamTagDevice.team_id == team_id, TeamTagDevice.id == device_id, TeamTagDevice.revoked_at.is_(None)))
    if device is None:
        raise HTTPException(404, "Tablet not found.")
    return device


async def rename(db, access, user, device_id, name):
    device = await _device(db, access.team_id, device_id)
    if name != device.name:
        record_team_history(db, access.team_id, "team.tag_device_renamed", user, details={
            "device_id": device.id, "name": name, "was": device.name})
        device.name = name
        await db.flush()
    labels = await boards._labels(db, {device.paired_by_id})
    return _summary(device, labels.get(device.paired_by_id))


async def revoke(db, access, user, device_id):
    device = await _device(db, access.team_id, device_id)
    device.revoked_at, device.revoked_by_id = now(), user.id
    record_team_history(db, access.team_id, "team.tag_device_revoked", user, details={
        "device_id": device.id, "name": device.name})
    await db.flush()


# ========== THE TABLET'S OWN CREDENTIAL ==========

@dataclass(frozen=True)
class Tablet:
    """The device a request came from, and what it may do."""
    device: TeamTagDevice
    team: Team
    access: A.DeviceAccess


async def _load(db, digest, team=None):
    """The working tablet with this key, or None. Given the locked team, the
    device is read again as it is now."""
    device = await db.scalar(select(TeamTagDevice).where(TeamTagDevice.key_hash == digest)
                             .execution_options(populate_existing=True))
    if device is None:
        return None
    team = team or await db.get(Team, device.team_id, populate_existing=True)
    if team is None:
        return None
    access = await A.load_device_access(db, team, device, unused=_unused(device, now()))
    return Tablet(device, team, access) if A.may_use_tag_device(access) else None


async def authenticate(db, key):
    """The tablet for this key. Unknown, revoked, unused and an archived
    team's all get one answer, and none is logged as a failed sign-in: the
    server's address ban reads those, and a revoked tablet that keeps asking
    would cut off everyone else in the building."""
    tablet = await _load(db, _hash(key)) if key else None
    if tablet is None:
        raise HTTPException(401, NOT_PAIRED)
    # Every save takes the database's write lock, so not on each request.
    instant = now()
    last = tablet.device.last_used_at
    if last is None or instant - last >= LAST_USED_EVERY:
        await db.execute(update(TeamTagDevice).where(
            TeamTagDevice.id == tablet.device.id,
            or_(TeamTagDevice.last_used_at.is_(None), TeamTagDevice.last_used_at <= instant - LAST_USED_EVERY),
        ).values(last_used_at=instant).execution_options(synchronize_session=False))
        await db.commit()
    return tablet


# ========== WHAT IT READS ==========

async def served_meeting(db, tablet):
    """The one place that says which meeting a tablet serves: (the board or
    None, whether that is because somebody has to choose). The state, a search
    and a tag all ask here and nowhere else.

    A drill or activation never hides the meeting. With two meetings open the
    tablet serves the one chosen for it, and until then neither: recording
    somebody at the wrong one is worse than sending them to the keeper."""
    allowed = [board for board in await boards.open_meetings(db, tablet.team.id, fresh=True)
               if A.may_device_see_board(tablet.access, board)]
    board = boards.meeting_on_tablets(allowed)
    return board, board is None and bool(allowed)


def _no_meeting(choose):
    return HTTPException(409, SEVERAL_MEETINGS if choose else NO_MEETING)


async def state(db, tablet):
    board, choose = await served_meeting(db, tablet)
    meeting = None
    if board is not None:
        places = await boards._places(db, board.team_id) if board.location_id is not None else {}
        meeting = dict(name=board.name, place=board.place_text or places.get(board.location_id),
                       code_image=meetings.code_for(board)["image"],
                       search=A.may_device_search(tablet.access, board))
    return dict(team=tablet.team.name, device=tablet.device.name, meeting=meeting, choose=choose)


@dataclass(frozen=True)
class Found:
    membership_id: int
    person: tuple  # tag_boards._people's entry
    visit_id: int | None  # the open one
    action: str
    reference: str


def _reference(device_id, board_id, membership_id, action, visit_id, ordinal):
    """What a search result is called. It stands for this action on this
    person, as they are at this moment, at this device and board. It is keyed
    with the server's secret, so it can't be made up from a membership id, and
    it stops matching once the person's visit changes: of two taps, one counts."""
    text = f"tag-device-person:{device_id}:{board_id}:{membership_id}:{action}:{visit_id or 0}:{ordinal}"
    return hmac.new(settings.secret_key.encode(), text.encode(), hashlib.sha256).hexdigest()[:40]


async def _findable(db, tablet, board):
    """Everyone this tablet may tag, each with the one thing a tap would do."""
    people = await boards._people(db, tablet.access)
    visit = TeamMemberTag
    # Named columns only, so no place or task is decrypted.
    ordinals, listed, current = {}, set(), {}
    for row in await db.execute(select(
            visit.id, visit.board_id, visit.membership_id, visit.ordinal, visit.state, visit.voided_at
            ).where(visit.board_id == board.id).order_by(visit.ordinal)):
        ordinals[row.membership_id] = row.ordinal
        if row.voided_at is None:
            listed.add(row.membership_id)
            if row.state in boards.OPEN_STATES:
                current[row.membership_id] = row
    result = []
    for membership_id, person in people.items():
        row = current.get(membership_id)
        action = "out" if row is not None and row.state == "in" else "in"
        if not A.may_device_tag(tablet.access, board, person[1], membership_id in listed, row, action):
            continue
        visit_id = row.id if row is not None else None
        result.append(Found(membership_id, person, visit_id, action, _reference(
            tablet.access.device_id, board.id, membership_id, action, visit_id, ordinals.get(membership_id, 0))))
    return result


# ---------- Matching what somebody typed ----------

def _words(text):
    """Lower-case words with accents and apostrophes gone: "O'Brien" is
    obrien, "Zoë Smith-Jones" is zoe, smith and jones."""
    plain = "".join(ch for ch in unicodedata.normalize("NFKD", text or "") if not unicodedata.combining(ch))
    plain = plain.replace("'", "").replace("\u2019", "").casefold()
    return "".join(ch if ch.isalnum() else " " for ch in plain).split()


def matches(typed, name, callsign):
    """Every typed word starts a word of the name, or is part of the callsign
    (people often give only the suffix)."""
    names, call = _words(name), "".join(_words(callsign))
    return all(any(word.startswith(part) for word in names) or part in call for part in typed)


async def search(db, tablet, text):
    board, choose = await served_meeting(db, tablet)
    if board is None:
        raise _no_meeting(choose)
    if not A.may_device_search(tablet.access, board):
        raise HTTPException(403, NO_SEARCH)
    typed = _words(text)
    if sum(map(len, typed)) < SEARCH_MIN:
        raise HTTPException(422, f"Type at least {SEARCH_MIN} letters or numbers.")
    found = sorted(
        (item for item in await _findable(db, tablet, board)
         if matches(typed, item.person[2]["name"], item.person[2]["callsign"])),
        key=lambda item: ((item.person[2]["name"] or item.person[2]["callsign"]).casefold(), item.membership_id))
    keeper = None
    if not found and await boards.keepers_present(db, [board]):
        # The callsign only, never a name.
        keeper = await db.scalar(select(User.callsign).where(User.id == board.keeper_id))
    return dict(
        people=[dict(person=item.reference, action=item.action, name=item.person[2]["name"],
                     callsign=item.person[2]["callsign"]) for item in found[:SEARCH_MAX]],
        more=len(found) > SEARCH_MAX, keeper_callsign=keeper)


# ========== THE ONE THING IT WRITES ==========

async def tag(db, tablet, reference):
    """(board, the visit as the board shows it, what to say). In or out, now.
    Nothing in the request but who: the time, the place and what happens all
    come from here."""
    # Everything is read again under the lock, the device first: it may have
    # been revoked, or its team archived, since the search.
    team = await lock_team(db, tablet.team.id)
    tablet = await _load(db, tablet.device.key_hash, team) if team is not None else None
    if tablet is None:
        raise HTTPException(401, NOT_PAIRED)
    board, choose = await served_meeting(db, tablet)
    if board is None:
        raise _no_meeting(choose)
    found = next((item for item in await _findable(db, tablet, board)
                  if hmac.compare_digest(item.reference.encode(), reference.encode())), None)
    # One answer for a made-up, stolen or used reference and for a person who
    # is no longer on the team.
    if found is None:
        raise HTTPException(409, CHANGED)
    if found.visit_id is None:
        # Moving somebody takes their own yes, or a person who is answerable for it.
        if await boards.open_elsewhere(db, board, found.membership_id) is not None:
            raise HTTPException(409, CANT_TAG)
        visit = await boards.new_visit(db, board, found.membership_id)
    else:
        visit = await boards._existing(db, board, found.visit_id)
    recorded = now()
    change = SimpleNamespace(kind=found.action, channel=CHANNEL, note=None, place=None, model_fields_set=frozenset())
    # The row is read as a signed-out visitor, who may do nothing with it.
    # live_updates gives each viewer their own buttons.
    nobody = await A.load_team_access(db, team, None)
    row = await boards.transition(db, nobody, board, found.person, visit, None, change, recorded, recorded,
                                  device_id=tablet.access.device_id)
    identity = found.person[2]
    return board, row, dict(name=identity["name"], callsign=identity["callsign"], action=found.action)
