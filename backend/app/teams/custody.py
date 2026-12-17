"""Equipment custody: checkout, transfer, return, repair, missing and found
(TEAM-ASSETS-CUSTODY.md 5.13 "Every Asset Has an Accountable Assignment" and
"Checkout, Transfer, Return, and Service"; roadmap M3A-1).

Every item has exactly one current assignment, ASSET_ASSIGNMENTS:
- location: a place on the team's list, or "Other place" text;
- member: a team membership (an account is not needed);
- in_kit: inside a kit, held with the kit (its outermost kit's assignment);
- out_for_repair: destination, team liaison, sent on, expected back;
- missing: last confirmed assignment and time, investigator, follow-up note.

The history is TeamAssetCustodyEvent, append-only. The item's newest row
other than a "problem" note is its current assignment. Five columns of
TeamAsset are a cache of it, so a list reads without the history:

    assignment      parent_id   held_by_membership_id   status
    in_kit          the kit     None                    in_service
    member          None        the member              in_service
    location        None        None                    in_service
    out_for_repair  None        None                    out_for_repair
    missing         None        None                    missing

held_since is the handoff's UTC day, for "member" only. The handoff's note
lives on the event only (encrypted); team_assets.held_note is no longer
written (STALE.md). apply() below is the only writer of those columns and of new events,
and it writes both in the caller's transaction, under the team's write lock
(teams/locks.py) taken before anything was read. cache_problems() checks the
table above against the newest event for every item; the tests run it after
each scenario, and it is the real-data smoke test for this invariant.

Concurrency: every handoff raises the version of the item, of everything
inside it (it moved too), and of every kit it leaves or enters (their
contents changed). A request carries the version it read, so of two
checkouts of the same kit, or of a kit and a component in it, the second
gets 409. A request also carries the client's request_id: a retry finds the
first event (unique per team) and returns it instead of a second handoff.

Nothing here acts on a due date, a departure or a pending acknowledgment:
they are shown (routers/teams_attention.py), never enforced.
"""
import json
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from typing import Iterable, Optional

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import TeamAsset, TeamAssetCustodyEvent, TeamMembership
from app.teams import assets as R
from app.teams import locations as LOC
from app.teams import maintenance as M
from app.teams.constants import ASSET_KIT_CATEGORY, TEAMMATE_STAGES

PROBLEM = "problem"
# Handoffs the receiving member is asked to acknowledge. An initial row (the
# register, or an item registered as held) and a correction (fixing the
# record) hand nothing over, so they ask nothing.
ACKNOWLEDGED_KINDS = frozenset({"checkout", "transfer", "from_repair", "found"})
# Where each kind may go from and to. A correction may go anywhere.
PLACES = frozenset({"location", "member", "in_kit"})
MOVES = {
    "checkout": (frozenset({"location", "in_kit"}), frozenset({"member"})),
    "transfer": (PLACES, PLACES),
    "return": (frozenset({"member"}), frozenset({"location", "in_kit"})),
    "to_repair": (PLACES, frozenset({"out_for_repair"})),
    "from_repair": (frozenset({"out_for_repair"}), PLACES),
    "missing": (PLACES, frozenset({"missing"})),
    "found": (frozenset({"missing"}), PLACES),
}
# Plain words for a refused move.
NOT_FROM = {
    "checkout": "This item is with someone. Use Transfer or Return instead.",
    "transfer": "This item is out for repair or missing. Record it back first.",
    "return": "Only an item checked out to a member can be returned.",
    "to_repair": "This item is already out for repair or missing.",
    "from_repair": "This item is not out for repair.",
    "missing": "This item is already missing or out for repair.",
    "found": "This item is not missing.",
}
# How far ahead of the server's clock a handoff time may be (clock skew).
FUTURE_SLACK = timedelta(minutes=5)


@dataclass(frozen=True)
class Assignment:
    """One assignment: who or where, as stored on an event's to_ or from_ side."""
    kind: str
    membership_id: Optional[int] = None
    location_id: Optional[int] = None
    place: Optional[str] = None
    kit_id: Optional[int] = None


def now():
    return datetime.now(timezone.utc)


def utc_day(instant: Optional[datetime]) -> Optional[date]:
    if instant is None:
        return None
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(timezone.utc).date()


def day_start(day: Optional[date]) -> Optional[datetime]:
    return datetime.combine(day, time(), tzinfo=timezone.utc) if day is not None else None


# ========== READING THE CURRENT STATE ==========

def register_reading(asset: TeamAsset) -> Assignment:
    """The assignment the register's own fields say, for an item with no
    custody history (registered before M3A-1 and not yet migrated, or built
    directly by a test). Migration 0023 freezes a copy of this reading for
    its initial rows; tests/test_teams_custody.py fails if the two differ."""
    if asset.status in ("missing", "out_for_repair"):
        return Assignment(asset.status, kit_id=asset.parent_id)
    if asset.parent_id is not None:
        return Assignment("in_kit", kit_id=asset.parent_id)
    if asset.held_by_membership_id is not None:
        return Assignment("member", membership_id=asset.held_by_membership_id)
    return Assignment("location", location_id=asset.usual_location_id, place=asset.usual_location)


def to_side(event: TeamAssetCustodyEvent) -> Assignment:
    return Assignment(event.to_kind, event.to_membership_id, event.to_location_id, event.to_place, event.to_kit_id)


def from_side(event: TeamAssetCustodyEvent) -> Optional[Assignment]:
    if event.from_kind is None:
        return None
    return Assignment(event.from_kind, event.from_membership_id, event.from_location_id, event.from_place,
                      event.from_kit_id)


async def current_events(db, team_id, asset_ids: Optional[Iterable[int]] = None) -> dict:
    """Each item's newest event other than a problem note, by asset id. An
    item with no history is missing from the result."""
    newest = (select(func.max(TeamAssetCustodyEvent.id))
              .where(TeamAssetCustodyEvent.team_id == team_id, TeamAssetCustodyEvent.kind != PROBLEM))
    if asset_ids is not None:
        newest = newest.where(TeamAssetCustodyEvent.asset_id.in_(list(asset_ids)))
    newest = newest.group_by(TeamAssetCustodyEvent.asset_id)
    rows = (await db.scalars(select(TeamAssetCustodyEvent).where(TeamAssetCustodyEvent.id.in_(newest)))).all()
    return {row.asset_id: row for row in rows}


def assignment_of(asset, events: dict) -> Assignment:
    event = events.get(asset.id)
    return to_side(event) if event is not None else register_reading(asset)


def since_of(asset, events: dict) -> Optional[datetime]:
    """When the current assignment began: its event's handoff time, or the
    register's "seen with them on" day."""
    event = events.get(asset.id)
    if event is not None:
        return event.happened_at
    return day_start(asset.held_since) if asset.held_by_membership_id is not None else None


def holder_of(assets: dict, asset) -> Optional[int]:
    """The member accountable for an item now: its own holder, or for an item
    inside a kit, the holder of the outermost kit."""
    return R.outermost(assets, asset).held_by_membership_id


def needs_acknowledgment(event: Optional[TeamAssetCustodyEvent]) -> bool:
    return (event is not None and event.kind in ACKNOWLEDGED_KINDS and event.to_kind == "member"
            and event.acknowledgment is None)


def overdue_on(event: Optional[TeamAssetCustodyEvent], today: date) -> Optional[date]:
    """The due or review date an item with a member is past, or None. Shown,
    never acted on: nothing changes custody when it passes."""
    if event is None or event.to_kind != "member":
        return None
    for day in (event.due_on, event.review_on if event.ongoing else None):
        if day is not None and day < today:
            return day
    return None


def subtree(assets: dict, asset) -> list:
    """Everything inside an item at any depth, not retired, outermost first."""
    found, stack, seen = [], [asset.id], {asset.id}
    while stack:
        for child in sorted(R.live_contents(assets, stack.pop(0)), key=lambda a: (a.name.casefold(), a.id)):
            if child.id not in seen:
                seen.add(child.id)
                found.append(child)
                stack.append(child.id)
    return found


def ancestors(assets: dict, asset) -> list:
    """The kits an item sits in, innermost first. Stops on a cycle."""
    chain, seen = [], {asset.id}
    current = asset
    while current.parent_id is not None and current.parent_id in assets and current.parent_id not in seen:
        current = assets[current.parent_id]
        seen.add(current.id)
        chain.append(current)
    return chain


def away_from(assets: dict, events: dict, kit) -> list:
    """Items expected in this kit that are missing or out for repair: they
    left it that way and have not come back."""
    away = []
    for item in assets.values():
        event = events.get(item.id)
        if (item.archived_at is None and event is not None and event.to_kind in ("missing", "out_for_repair")
                and event.to_kit_id == kit.id):
            away.append(item)
    return sorted(away, key=lambda a: (a.name.casefold(), a.id))


def manifest_of(assets: dict, events: dict, kit) -> Optional[dict]:
    """What moves with a kit: its present contents at every depth (id, name,
    the kit each is in) and the expected items that are away, as they are at
    the moment of the handoff. None for an item that is not a kit."""
    if kit.category != ASSET_KIT_CATEGORY:
        return None
    kits = [kit] + [a for a in subtree(assets, kit) if a.category == ASSET_KIT_CATEGORY]
    return {
        "present": [{"id": a.id, "name": a.name, "parent_id": a.parent_id} for a in subtree(assets, kit)],
        "away": [{"id": a.id, "name": a.name, "kind": events[a.id].to_kind, "kit_id": k.id}
                 for k in kits for a in away_from(assets, events, k)],
    }


def manifest_ids(event) -> set:
    """The ids that moved with a kit in this event."""
    if not event.manifest:
        return set()
    try:
        return {row["id"] for row in json.loads(event.manifest).get("present", [])}
    except (ValueError, TypeError, KeyError, AttributeError):
        return set()


# ========== CHECKS ==========

async def _teammate(db, team_id, membership_id, what):
    """A member named on a handoff is a trainee, active member or reserve of
    this team. Another team's membership looks the same as a missing one."""
    stage = await db.scalar(select(TeamMembership.stage).where(
        TeamMembership.id == membership_id, TeamMembership.team_id == team_id))
    if stage is None:
        raise HTTPException(400, f"Choose a member of this team as the {what}.")
    if stage not in TEAMMATE_STAGES:
        raise HTTPException(400, f"Choose a trainee, active member or reserve as the {what}.")


def kit_away(assets: dict, asset) -> Optional[tuple]:
    """The outermost kit an item sits in, and how it is away when it is not
    at a place: "missing" or "out_for_repair". None when the item is in no
    kit, or its kit is on hand or with a member."""
    if asset.parent_id is None:
        return None
    top = R.outermost(assets, asset)
    return (top, top.status) if top.status in ("missing", "out_for_repair") else None


AWAY_WORDS = {"missing": "missing", "out_for_repair": "out for repair"}


def _check_kit_on_hand(assets, asset, to: Assignment, current: Assignment, loose: bool):
    """M3A-G (c): a handoff cannot move an item into a kit that is missing
    or out for repair, nor take one out of such a kit: nobody has the kit to
    put it in or take it from. A correction (loose) may say either, since it
    fixes the record of what happened."""
    if loose:
        return
    if to.kind == "in_kit" and to.kit_id in assets:
        kit = assets[to.kit_id]
        top = R.outermost(assets, kit)
        if top.status in AWAY_WORDS:
            raise HTTPException(400, f"{top.name} is {AWAY_WORDS[top.status]}. Record it back before putting items in it.")
    if current.kind == "in_kit" and to.kind in PLACES:
        away = kit_away(assets, asset)
        if away is not None:
            top, status = away
            raise HTTPException(400, f"This item is recorded inside {top.name}, which is {AWAY_WORDS[status]}. "
                                     f"Record {top.name} back first, or correct the record.")


def _check_expected_kit(assets, asset, to: Assignment, current: Assignment):
    """The kit an item out for repair or missing is expected back in. The
    handoff routes name the kit the item was in, which stays allowed. Any
    other kit (a correction can name one) follows the rules for putting the
    item in it. M3A-G attack: a correction to missing named another team's
    kit, or the item itself, and was recorded."""
    if to.kit_id is not None and to.kit_id != current.kit_id:
        R.check_parent(assets, asset.id, to.kit_id)


async def check_target(db, team_id, assets, locations, asset, to: Assignment, current: Assignment, *, loose: bool):
    """The destination is real and on this team. loose (a correction, or the
    register's own reading) allows a place or a repair or missing record
    with details still to find out; a handoff names them."""
    _check_kit_on_hand(assets, asset, to, current, loose)
    if to.kind == "member":
        if to.membership_id is None:
            raise HTTPException(400, "Choose the member.")
        # A correction may keep the member it already names, even one who left.
        if not (loose and current.kind == "member" and current.membership_id == to.membership_id):
            await _teammate(db, team_id, to.membership_id, "holder")
    elif to.kind == "location":
        if to.location_id is not None and to.place:
            raise HTTPException(400, "Choose a location from the list or type another place, not both.")
        if to.location_id is None and not to.place and not loose:
            raise HTTPException(400, "Choose a location or type another place.")
        # The register's own reading may name a location since archived.
        keep = to.location_id if loose and to.location_id in locations else (
            current.location_id if current.kind == "location" else None)
        LOC.check_asset_location(locations, to.location_id, keep)
    elif to.kind == "in_kit":
        if to.kit_id is None:
            raise HTTPException(400, "Choose the kit.")
        R.check_parent(assets, asset.id, to.kit_id)
    elif to.kind == "out_for_repair":
        _check_expected_kit(assets, asset, to, current)
        if not loose and not to.place:
            raise HTTPException(400, "Enter where it was sent for repair.")
        if to.membership_id is not None:
            await _teammate(db, team_id, to.membership_id, "team liaison")
        elif not loose:
            raise HTTPException(400, "Choose the team liaison for the repair.")
    elif to.kind == "missing":
        _check_expected_kit(assets, asset, to, current)
        if to.membership_id is not None:
            await _teammate(db, team_id, to.membership_id, "person following it up")
        elif not loose:
            raise HTTPException(400, "Choose who is following it up.")


def check_move(kind, asset, current: Assignment, to: Assignment):
    if asset.archived_at is not None:
        raise HTTPException(400, "This item is retired. Restore it before recording a handoff.")
    if kind == "correction":
        return
    sources, targets = MOVES[kind]
    if current.kind not in sources:
        raise HTTPException(400, NOT_FROM[kind])
    if to.kind not in targets:
        raise HTTPException(400, "That destination does not fit this action.")
    if to == current:
        raise HTTPException(400, "The item is already there.")
    if to.kind == "member" and asset.condition == "out_of_service":
        # 5.13 "Damage, Out of Service, and Swaps": while out of service it is not
        # checked out, except to send it for repair.
        raise HTTPException(400, "This item is out of service. Send it for repair or record its condition first.")


def check_retire_custody(assets: dict, asset):
    """M3A-G (a), design 5.13 step 5 "outstanding custody/contents must be
    resolved explicitly": an item with a member (itself or in a kit they
    hold) or out for repair is not retired; record it back first. A missing
    item may be retired (writing it off is the explicit resolution; it stays
    recorded as missing). A disposal (teams/ownership.py) is its own explicit
    resolution and is not refused here: a repair shop may scrap an item."""
    top = R.outermost(assets, asset)
    if top.held_by_membership_id is not None:
        where = "This item is" if top.id == asset.id else f"This item is inside {top.name}, which is"
        raise HTTPException(400, f"{where} checked out. Record its return before retiring it.")
    if top.status == "out_for_repair":
        where = "This item is" if top.id == asset.id else f"This item is inside {top.name}, which is"
        raise HTTPException(400, f"{where} out for repair. Record it back first, or record its disposal.")


def check_restore_custody(assets: dict, asset):
    """M3A-G (b): a retired item keeps its place in its kit. Restoring it
    while that kit is with a member, missing or out for repair would put it
    with whoever has the kit, who never received it. It is restored once the
    kit is back, when the receiver can check it in."""
    if asset.parent_id is None:
        return
    top = R.outermost(assets, asset)
    if top.held_by_membership_id is not None or top.status in AWAY_WORDS:
        state = "checked out" if top.held_by_membership_id is not None else AWAY_WORDS[top.status]
        raise HTTPException(400, f"This item is inside {top.name}, which is {state}. Restore it once {top.name} is back.")


def check_correctable(corrects: TeamAssetCustodyEvent, events: dict):
    """A correction names the item's current row (its newest other than a
    problem note), the one the app offers. M3A-G attack: a correction naming
    an earlier row, after a transfer, became the current assignment and
    silently undid the transfer that followed it."""
    current = events.get(corrects.asset_id)
    if current is None or current.id != corrects.id:
        raise HTTPException(409, "A later handoff of this item has been recorded. Reload and correct the newest one.")


def check_time(kind, happened_at: datetime, previous: Optional[datetime]):
    """A handoff happened no later than now, and not before the one it
    follows. A correction may restate an earlier time."""
    if happened_at > now() + FUTURE_SLACK:
        raise HTTPException(400, "The handoff time is in the future.")
    if kind != "correction" and previous is not None and happened_at < previous:
        raise HTTPException(400, "The handoff time is before the item's last recorded handoff.")


# ========== THE ONE WRITER ==========

def _from_assignment(assets, events, asset, current: Assignment) -> tuple:
    """The from side as stored: for an item inside a kit, the member who held
    the kit then (who last had it), and when that began."""
    since = since_of(asset, events)
    if current.kind != "in_kit":
        return current, since
    top = R.outermost(assets, asset)
    top_since = since_of(top, events)
    if top_since is not None and (since is None or top_since > since):
        since = top_since
    return replace(current, membership_id=top.held_by_membership_id), since


def _set_cache(asset, to: Assignment, happened_at):
    asset.parent_id = to.kit_id if to.kind == "in_kit" else None
    asset.held_by_membership_id = to.membership_id if to.kind == "member" else None
    asset.held_since = utc_day(happened_at) if to.kind == "member" else None
    asset.status = to.kind if to.kind in ("out_for_repair", "missing") else "in_service"


def _touch(assets, touched: set, user, at):
    for asset_id in touched:
        item = assets[asset_id]
        item.version += 1
        item.updated_at = at
        item.updated_by_id = user.id if user is not None else None


async def apply(db, team_id, user, assets: dict, events: dict, asset, kind: str, to: Assignment, *,
                happened_at: datetime, request_id: Optional[str] = None, purpose=None, due_on=None,
                ongoing=False, review_on=None, expected_return_on=None, acknowledgment=None,
                condition=None, note=None, corrects=None, manifest_extra: Optional[dict] = None,
                touched: Optional[set] = None, from_register=False) -> TeamAssetCustodyEvent:
    """Record one custody event and bring the item's cached columns, and the
    versions of everything that moved, into line with it. The caller holds the
    team's write lock, has checked the item's version, the move and the
    target, and commits. `events` (current_events) is updated in place, so
    several events in one transaction see each other. touched collects the
    ids whose version is raised once at the end by the caller (finish())."""
    stamp = now()
    current = assignment_of(asset, events)
    previous, since = _from_assignment(assets, events, asset, current)
    moved = {asset.id} | {a.id for a in subtree(assets, asset)}
    old_chain = {a.id for a in ancestors(assets, asset)}
    manifest = manifest_of(assets, events, asset)
    if manifest is not None and manifest_extra:
        manifest.update(manifest_extra)
    # Return to service: refused while a blocking task's newest result is a
    # fail. An item that comes back from repair, or has its condition changed,
    # but stays out of service is only moving, so it is never refused.
    after = condition if condition is not None else asset.condition
    # Back from repair is a state change, not a route: a correction from out
    # for repair to a place asks the same (M3A-G (d)).
    back_from_repair = current.kind == "out_for_repair" and to.kind in PLACES
    if after != "out_of_service" and (back_from_repair or asset.condition == "out_of_service"):
        await M.check_service(db, team_id, asset.id)
    initial = kind == "initial"
    event = TeamAssetCustodyEvent(
        team_id=team_id, asset_id=asset.id, kind=kind, corrects_event_id=corrects.id if corrects is not None else None,
        from_kind=None if initial else previous.kind,
        from_membership_id=None if initial else previous.membership_id,
        from_location_id=None if initial else previous.location_id,
        from_place=None if initial else previous.place,
        from_kit_id=None if initial else previous.kit_id,
        from_since=None if initial else since,
        to_kind=to.kind, to_membership_id=to.membership_id, to_location_id=to.location_id, to_place=to.place,
        to_kit_id=to.kit_id, expected_return_on=expected_return_on if to.kind == "out_for_repair" else None,
        happened_at=happened_at, recorded_at=stamp, recorded_by_id=user.id if user is not None else None,
        purpose=purpose, due_on=due_on if to.kind == "member" else None,
        ongoing=bool(ongoing) and to.kind == "member", review_on=review_on if to.kind == "member" else None,
        acknowledgment=acknowledgment, acknowledged_at=stamp if acknowledgment else None,
        acknowledged_by_id=user.id if acknowledgment and user is not None else None,
        condition=condition, note=note, manifest=json.dumps(manifest) if manifest is not None else None,
        from_register=from_register, request_id=request_id,
    )
    db.add(event)
    await db.flush()
    await M.custody_triggers(db, team_id, moved, event)
    events[asset.id] = event
    _set_cache(asset, to, happened_at)
    if condition is not None:
        asset.condition = condition
    new_chain = {a.id for a in ancestors(assets, asset)}
    if touched is not None:
        touched.update(moved | old_chain | new_chain)
    return event


async def record_problem(db, team_id, user, asset, note, request_id) -> TeamAssetCustodyEvent:
    """A note on the timeline that moves nothing and changes no version."""
    stamp = now()
    event = TeamAssetCustodyEvent(team_id=team_id, asset_id=asset.id, kind=PROBLEM, happened_at=stamp,
                                  recorded_at=stamp, recorded_by_id=user.id, note=note, request_id=request_id)
    db.add(event)
    await db.flush()
    return event


def finish(assets, touched: set, user):
    """Raise each touched item's version once."""
    _touch(assets, touched, user, now())


async def replayed(db, team_id, request_id: Optional[str], asset_id: int, kind: str):
    """The event a request_id already made, or None. The same id used for a
    different item or action is refused rather than answered with the wrong
    result."""
    if not request_id:
        return None
    event = await db.scalar(select(TeamAssetCustodyEvent).where(
        TeamAssetCustodyEvent.team_id == team_id, TeamAssetCustodyEvent.request_id == request_id))
    if event is None:
        return None
    if event.asset_id != asset_id or event.kind != kind:
        raise HTTPException(409, "That request was already used for a different change. Reload and try again.")
    return event


# ========== THE INVARIANT ==========

def expected_cache(to: Assignment) -> dict:
    return {
        "parent_id": to.kit_id if to.kind == "in_kit" else None,
        "held_by_membership_id": to.membership_id if to.kind == "member" else None,
        "status": to.kind if to.kind in ("out_for_repair", "missing") else "in_service",
    }


async def cache_problems(db, team_id=None) -> list:
    """Every item whose cached columns disagree with its newest event, as
    (asset id, column, cached, expected). Empty when the invariant holds.
    Items with no history are not checked: they read from the register."""
    scope = [TeamAsset.team_id == team_id] if team_id is not None else []
    assets = (await db.scalars(select(TeamAsset).where(*scope))).all()
    problems = []
    by_team = {}
    for asset in assets:
        by_team.setdefault(asset.team_id, []).append(asset)
    for tid, items in by_team.items():
        events = await current_events(db, tid)
        for asset in items:
            event = events.get(asset.id)
            if event is None:
                continue
            for column, value in expected_cache(to_side(event)).items():
                if getattr(asset, column) != value:
                    problems.append((asset.id, column, getattr(asset, column), value))
    return problems
