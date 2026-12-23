"""Equipment custody routes: checkout, transfer, return, repair, missing,
found, correction, acknowledgment and problem notes, and an item's custody
timeline (TEAM-ASSETS-CUSTODY.md 5.13, roadmap M3A-1).

Every handoff is one transaction: the team's write lock is taken before
anything is read (routers/teams_core.py::_team_for with write=True), the
request_id is looked up (a retry returns the first result), the item's
version is checked (409 when someone changed it or anything it moved with),
then teams/custody.py::apply records the event and the item's cached
columns together, and every version that moved is raised once before the
commit. Who may do what is app/teams/access.py; which moves are allowed from
which assignment is teams/custody.py MOVES.

History rows (asset.custody_*) name the item and the member it went to or
came from by callsign or name, never a note or a place.
"""
import json
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select

from app import schemas as S
from app.models import TeamAssetCustodyEvent, User
from app.routers.teams_assets import (
    _about, _detail, _holder_label, _people, _ref, _team_asset, assignment_view,
)
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A
from app.teams import assets as R
from app.teams import custody as C
from app.teams import locations as LOC
from app.teams.history import record_team_history
from app.teams.members import check_version
from app.teams.people import account_label

router = APIRouter()


# ========== RESPONSES ==========

async def event_responses(db, team_id, access, user, assets, item, rows, *, full: bool):
    """Timeline rows for this viewer. full: custodians and roster staff.
    Otherwise the holder, who gets no note but their own, and on a handoff to
    someone else no name, terms or acknowledgment (access.may_read_custody_row)."""
    locations = await LOC.team_locations(db, team_id)
    member_ids = set()
    user_ids = set()
    for row in rows:
        member_ids.update((row.from_membership_id, row.to_membership_id))
        user_ids.update((row.recorded_by_id, row.acknowledged_by_id))
    people = await _people(db, team_id, member_ids)
    user_ids.discard(None)
    users = {u.id: u for u in (await db.scalars(select(User).where(User.id.in_(user_ids)))).all()} if user_ids else {}
    ids = [row.id for row in rows]
    corrected = {}
    if ids:
        for fix in (await db.scalars(select(TeamAssetCustodyEvent).where(
                TeamAssetCustodyEvent.team_id == team_id, TeamAssetCustodyEvent.corrects_event_id.in_(ids))
                .order_by(TeamAssetCustodyEvent.id))).all():
            corrected.setdefault(fix.corrects_event_id, fix.id)

    def view(assignment, since, whole=True):
        return assignment_view(assignment, since, people=people if whole else {}, locations=locations, assets=assets,
                               access=access, terms=whole)

    def label(user_id):
        found = users.get(user_id)
        return account_label(found) if found is not None else None

    out = []
    for row in rows:
        manifest = None
        if row.manifest:
            try:
                manifest = S.TeamCustodyManifest(**json.loads(row.manifest))
            except (ValueError, TypeError):
                manifest = None
        asset = assets.get(row.asset_id)
        whole = A.may_read_custody_row(access, row.to_membership_id)
        terms = dict(
            purpose=row.purpose, due_on=row.due_on, ongoing=bool(row.ongoing), review_on=row.review_on,
            expected_return_on=row.expected_return_on, acknowledgment=row.acknowledgment,
            acknowledged_at=row.acknowledged_at, acknowledged_by=label(row.acknowledged_by_id),
        ) if whole else {}
        wrote = user is not None and row.recorded_by_id == user.id
        out.append(S.TeamCustodyEventResponse(
            id=row.id, kind=row.kind, asset=S.TeamAssetRef(id=row.asset_id, name=asset.name if asset else ""),
            via_kit=_ref(asset) if row.asset_id != item.id else None,
            from_assignment=view(C.from_side(row), row.from_since),
            to_assignment=view(C.to_side(row), row.happened_at, whole) if row.to_kind else None,
            happened_at=row.happened_at, recorded_at=row.recorded_at,
            recorded_by=label(row.recorded_by_id) if whole or wrote else None,
            **terms, condition=row.condition, note=row.note if full or wrote else None,
            manifest=manifest, corrects_event_id=row.corrects_event_id, corrected_by_event_id=corrected.get(row.id),
            from_register=bool(row.from_register),
        ))
    return out


async def _result(db, team, access, user, assets, item, event, response: Response, *, replay: bool):
    if replay:
        response.status_code = 200
    full = A.may_see_custody(access)
    shown = (await event_responses(db, team.id, access, user, assets, item, [event], full=full))[0]
    return S.TeamCustodyResult(asset=await _detail(db, team.id, access, assets, item), event=shown)


# ========== READ ==========

@router.get("/{team_id}/assets/{asset_id}/custody", response_model=S.TeamCustodyEventList)
async def custody_timeline(team_id: int, asset_id: int, db: Db, user: Viewer):
    """The item's custody history, newest first: its own rows, and the
    handoffs of kits it moved with (via_kit). Custodians and roster staff see
    every row; the holder sees the rows that name them, without notes others
    wrote; anyone else on the team gets 403."""
    team, access = await _team_for(db, team_id, user, A.may_see_equipment)
    assets = await R.team_assets(db, team.id)
    item = await _team_asset(assets, asset_id)
    if not A.may_read_custody_timeline(access, C.holder_of(assets, item)):
        raise HTTPException(403, "Only the holder and the team's equipment staff can see this item's custody history.")
    full = A.may_see_custody(access)
    own = (await db.scalars(select(TeamAssetCustodyEvent).where(
        TeamAssetCustodyEvent.team_id == team.id, TeamAssetCustodyEvent.asset_id == item.id))).all()
    kits = (await db.scalars(select(TeamAssetCustodyEvent).where(
        TeamAssetCustodyEvent.team_id == team.id, TeamAssetCustodyEvent.asset_id != item.id,
        TeamAssetCustodyEvent.manifest.is_not(None)))).all()
    rows = list(own) + [row for row in kits if item.id in C.manifest_ids(row)]
    if not full:
        mine = access.membership_id
        rows = [row for row in rows if mine in (row.from_membership_id, row.to_membership_id)
                or (row.kind == C.PROBLEM and row.recorded_by_id == user.id)]
    rows.sort(key=lambda row: row.id, reverse=True)
    return S.TeamCustodyEventList(events=await event_responses(db, team.id, access, user, assets, item, rows, full=full),
                                  own_rows_only=not full)


# ========== HANDOFFS ==========

def _place(target) -> C.Assignment:
    return C.Assignment(target.kind, membership_id=target.membership_id if target.kind == "member" else None,
                        location_id=target.location_id if target.kind == "location" else None,
                        place=target.place if target.kind == "location" else None,
                        kit_id=target.kit_id if target.kind == "in_kit" else None)


def _terms(data) -> dict:
    return dict(purpose=getattr(data, "purpose", None), due_on=getattr(data, "due_on", None),
                ongoing=getattr(data, "ongoing", False), review_on=getattr(data, "review_on", None))


async def _begin(db, team_id, asset_id, user, data, kind):
    """Lock, find the item, and answer a retry. Returns (team, access,
    assets, item, first event or None)."""
    team, access = await _team_for(db, team_id, user, A.may_record_custody, write=True)
    assets = await R.team_assets(db, team.id)
    item = await _team_asset(assets, asset_id)
    first = await C.replayed(db, team.id, data.request_id, item.id, kind)
    if first is None:
        check_version(item, data.version)
    return team, access, assets, item, first


async def _handoff(db, team, user, assets, item, kind, to, data, *, events=None, touched=None, **extra):
    """Check and record one handoff of `item` (not yet committed)."""
    if events is None:
        events = await C.current_events(db, team.id)
    current = C.assignment_of(item, events)
    C.check_move(kind, item, current, to)
    await C.check_target(db, team.id, assets, await LOC.team_locations(db, team.id), item, to, current, loose=False)
    happened = data.happened_at or C.now()
    previous = events.get(item.id)
    # An initial row is when the item was registered, not a handoff: a
    # handoff from before registration may still be entered.
    C.check_time(kind, happened, previous.happened_at if previous is not None and previous.kind != "initial" else None)
    own = touched if touched is not None else set()
    event = await C.apply(db, team.id, user, assets, events, item, kind, to, happened_at=happened,
                          request_id=data.request_id, acknowledgment=data.acknowledgment, condition=data.condition,
                          note=data.note, touched=own, **extra)
    if touched is None:
        C.finish(assets, own, user)
    return event


def _history(db, team, user, action, item, holder):
    record_team_history(db, team.id, action, user, details=_about(item, holder=holder))


@router.post("/{team_id}/assets/{asset_id}/checkout", response_model=S.TeamCustodyResult, status_code=201)
async def checkout(team_id: int, asset_id: int, data: S.TeamCustodyCheckout, db: Db, user: Viewer, response: Response):
    """Hand an item (a kit with what is in it) from a place or a kit to a
    member. An item inside a kit is taken out of it. Due date, or ongoing
    with a review date, both optional."""
    team, access, assets, item, first = await _begin(db, team_id, asset_id, user, data, "checkout")
    if first is not None:
        return await _result(db, team, access, user, assets, item, first, response, replay=True)
    to = C.Assignment("member", membership_id=data.membership_id)
    first = await _handoff(db, team, user, assets, item, "checkout", to, data, **_terms(data))
    action = "asset.custody_checkout"
    _history(db, team, user, action, item, await _holder_label(db, team.id, to))
    await db.commit()
    return await _result(db, team, access, user, assets, item, first, response, replay=False)


@router.post("/{team_id}/assets/{asset_id}/transfer", response_model=S.TeamCustodyResult, status_code=201)
async def transfer(team_id: int, asset_id: int, data: S.TeamCustodyTransfer, db: Db, user: Viewer, response: Response):
    """Move an item between members, places and kits. Into a kit follows the
    containment rules (a kit of this team, not retired, no loops)."""
    action = "asset.custody_transfer"
    return await _move(db, team_id, asset_id, user, data, response, "transfer", action)


@router.post("/{team_id}/assets/{asset_id}/from-repair", response_model=S.TeamCustodyResult, status_code=201)
async def from_repair(team_id: int, asset_id: int, data: S.TeamCustodyFromRepair, db: Db, user: Viewer,
                      response: Response):
    """Received back from repair, to a place, a member or a kit. Its
    condition is recorded when given; it is not assumed good."""
    action = "asset.custody_from_repair"
    return await _move(db, team_id, asset_id, user, data, response, "from_repair", action)


@router.post("/{team_id}/assets/{asset_id}/found", response_model=S.TeamCustodyResult, status_code=201)
async def found(team_id: int, asset_id: int, data: S.TeamCustodyFound, db: Db, user: Viewer, response: Response):
    """A missing item found, to a place, a member or a kit."""
    action = "asset.custody_found"
    return await _move(db, team_id, asset_id, user, data, response, "found", action)


async def _move(db, team_id, asset_id, user, data, response, kind, action):
    team, access, assets, item, first = await _begin(db, team_id, asset_id, user, data, kind)
    if first is None:
        to = _place(data.to)
        first = await _handoff(db, team, user, assets, item, kind, to, data, **_terms(data))
        _history(db, team, user, action, item, await _holder_label(db, team.id, to))
        await db.commit()
        return await _result(db, team, access, user, assets, item, first, response, replay=False)
    return await _result(db, team, access, user, assets, item, first, response, replay=True)


@router.post("/{team_id}/assets/{asset_id}/return", response_model=S.TeamCustodyResult, status_code=201)
async def return_item(team_id: int, asset_id: int, data: S.TeamCustodyReturn, db: Db, user: Viewer,
                      response: Response):
    """Record a return to its actual destination (a place or a kit). For a
    kit, came_back reconciles the contents: the rest are recorded missing,
    last confirmed with the returning holder, followed up by
    investigator_membership_id or the person recording. A partial return
    never records the kit as good. damaged: contents that came back needing
    repair (their condition becomes needs_repair)."""
    team, access, assets, item, first = await _begin(db, team_id, asset_id, user, data, "return")
    if first is not None:
        return await _result(db, team, access, user, assets, item, first, response, replay=True)
    to = _place(data.to)
    if to.kind == "member":
        raise HTTPException(400, "A return goes to a place or a kit. Use Transfer to hand it to another member.")
    events = await C.current_events(db, team.id)
    returning = C.assignment_of(item, events)
    present = {a.id: a for a in C.subtree(assets, item)}
    came_back = set(present) if data.came_back is None else set(data.came_back)
    if came_back - set(present):
        raise HTTPException(400, "Only items that are in this kit can be marked as came back.")
    damaged = set(data.damaged)
    if damaged - came_back:
        raise HTTPException(400, "Only items that came back can be marked damaged. Use Condition for the kit itself.")
    # Top down: an item that did not come back is recorded missing with
    # everything still inside it; something inside it cannot have come back.
    not_back = []
    for one in present.values():
        if one.id in came_back:
            continue
        if not any(a.id in [n.id for n in not_back] for a in C.ancestors(assets, one)):
            not_back.append(one)
    for one in not_back:
        inside = [a.id for a in C.subtree(assets, one) if a.id in came_back]
        if inside:
            raise HTTPException(400, f"{assets[inside[0]].name} is inside {one.name}, which did not come back.")
    if not_back and data.condition == "good":
        raise HTTPException(400, f"Items are missing from {item.name}, so it cannot be recorded as good.")
    # The current check before anything is written, so a refusal writes nothing.
    C.check_move("return", item, returning, to)
    locations = await LOC.team_locations(db, team.id)
    # The destination too, while the contents are still inside the kit.
    # M3A-G attack: a return into the kit's own pouch, with the pouch left out
    # of came_back. Recording the pouch missing took it out of the kit first,
    # so the later check saw no loop and the kit went inside its missing pouch.
    await C.check_target(db, team.id, assets, locations, item, to, returning, loose=False)
    investigator = data.investigator_membership_id or access.membership_id
    touched = set()
    holder = await _holder_label(db, team.id, returning)
    for one in not_back:
        lost = C.Assignment("missing", membership_id=investigator, kit_id=one.parent_id)
        current = C.assignment_of(one, events)
        await C.check_target(db, team.id, assets, locations, one, lost, current, loose=True)
        await C.apply(db, team.id, user, assets, events, one, "missing", lost, happened_at=data.happened_at or C.now(),
                      note=None, touched=touched)
        missing_action = "asset.custody_missing"
        _history(db, team, user, missing_action, one, holder)
    for one_id in damaged:
        # M3A-G attack: an item already out of service, its blocking test
        # failed, came back marked damaged and became needs_repair, which may
        # be checked out, without the passing test M.check_service asks for.
        # Damaged never improves a condition.
        if assets[one_id].condition != "out_of_service":
            assets[one_id].condition = "needs_repair"
        touched.add(one_id)
    extra = {"came_back": sorted(came_back), "not_back": [one.id for one in not_back], "damaged": sorted(damaged)}
    first = await _handoff(db, team, user, assets, item, "return", to, data, events=events, touched=touched,
                           manifest_extra=extra if item.category == "kit" else None)
    C.finish(assets, touched, user)
    action = "asset.custody_return"
    _history(db, team, user, action, item, holder)
    await db.commit()
    return await _result(db, team, access, user, assets, item, first, response, replay=False)


@router.post("/{team_id}/assets/{asset_id}/to-repair", response_model=S.TeamCustodyResult, status_code=201)
async def to_repair(team_id: int, asset_id: int, data: S.TeamCustodyToRepair, db: Db, user: Viewer,
                    response: Response):
    """Send an item for repair: where, the team liaison, sent on (happened_at)
    and when it is expected back if known. Taken out of its kit if it was in
    one; the kit still expects it back."""
    team, access, assets, item, first = await _begin(db, team_id, asset_id, user, data, "to_repair")
    if first is None:
        to = C.Assignment("out_for_repair", membership_id=data.liaison_membership_id, place=data.destination,
                          kit_id=item.parent_id)
        before = C.assignment_of(item, await C.current_events(db, team.id))
        first = await _handoff(db, team, user, assets, item, "to_repair", to, data,
                               expected_return_on=data.expected_return_on)
        action = "asset.custody_to_repair"
        _history(db, team, user, action, item, await _holder_label(db, team.id, before))
        await db.commit()
        return await _result(db, team, access, user, assets, item, first, response, replay=False)
    return await _result(db, team, access, user, assets, item, first, response, replay=True)


@router.post("/{team_id}/assets/{asset_id}/missing", response_model=S.TeamCustodyResult, status_code=201)
async def mark_missing(team_id: int, asset_id: int, data: S.TeamCustodyMissing, db: Db, user: Viewer,
                       response: Response):
    """Mark an item missing. Its last confirmed assignment and time are kept
    on the record; investigator_membership_id follows it up; the note is the
    follow-up note. Nothing about it is treated as available stock."""
    team, access, assets, item, first = await _begin(db, team_id, asset_id, user, data, "missing")
    if first is None:
        events = await C.current_events(db, team.id)
        before = C.assignment_of(item, events)
        if before.kind == "in_kit":
            before = C.Assignment("member", membership_id=C.holder_of(assets, item))
        to = C.Assignment("missing", membership_id=data.investigator_membership_id, kit_id=item.parent_id)
        first = await _handoff(db, team, user, assets, item, "missing", to, data, events=events)
        action = "asset.custody_missing"
        _history(db, team, user, action, item, await _holder_label(db, team.id, before))
        await db.commit()
        return await _result(db, team, access, user, assets, item, first, response, replay=False)
    return await _result(db, team, access, user, assets, item, first, response, replay=True)


@router.post("/{team_id}/assets/{asset_id}/correction", response_model=S.TeamCustodyResult, status_code=201)
async def correct(team_id: int, asset_id: int, data: S.TeamCustodyCorrection, db: Db, user: Viewer,
                  response: Response):
    """Fix the record: a new row naming the one it corrects (the item's
    newest; an earlier one is 409) and saying what the assignment should be. Nothing is edited or deleted. A correction
    hands nothing over, so it asks no acknowledgment."""
    team, access, assets, item, first = await _begin(db, team_id, asset_id, user, data, "correction")
    if first is not None:
        return await _result(db, team, access, user, assets, item, first, response, replay=True)
    if not data.note:
        raise HTTPException(400, "Say what was wrong.")
    corrects = await db.scalar(select(TeamAssetCustodyEvent).where(
        TeamAssetCustodyEvent.id == data.corrects_event_id, TeamAssetCustodyEvent.team_id == team.id,
        TeamAssetCustodyEvent.asset_id == item.id))
    if corrects is None or corrects.kind == C.PROBLEM:
        raise HTTPException(400, "Choose a handoff of this item to correct.")
    target = data.to
    to = C.Assignment(target.kind,
                      membership_id=target.membership_id if target.kind in ("member", "out_for_repair", "missing") else None,
                      location_id=target.location_id if target.kind == "location" else None,
                      place=target.place if target.kind in ("location", "out_for_repair") else None,
                      kit_id=target.kit_id if target.kind in ("in_kit", "missing", "out_for_repair") else None)
    events = await C.current_events(db, team.id)
    C.check_correctable(corrects, events)
    current = C.assignment_of(item, events)
    C.check_move("correction", item, current, to)
    await C.check_target(db, team.id, assets, await LOC.team_locations(db, team.id), item, to, current, loose=True)
    happened = data.happened_at or corrects.happened_at
    C.check_time("correction", happened, None)
    touched = set()
    first = await C.apply(db, team.id, user, assets, events, item, "correction", to, happened_at=happened,
                          request_id=data.request_id, condition=data.condition, note=data.note, corrects=corrects,
                          expected_return_on=target.expected_return_on, touched=touched, **_terms(data))
    C.finish(assets, touched, user)
    action = "asset.custody_correction"
    _history(db, team, user, action, item, await _holder_label(db, team.id, to))
    await db.commit()
    return await _result(db, team, access, user, assets, item, first, response, replay=False)


# ========== ACKNOWLEDGMENT AND PROBLEMS ==========

@router.post("/{team_id}/assets/{asset_id}/acknowledge", response_model=S.TeamAssetDetail)
async def acknowledge(team_id: int, asset_id: int, data: S.TeamCustodyAcknowledge, db: Db, user: Viewer):
    """Acknowledge the current handoff of an item to a member. The holder
    presses Acknowledge (in the app); a custodian records how the holder
    acknowledged (phone, in person, paper). Recorded once; asking again
    answers with the item as it is. Never required: nothing waits on it."""
    team, access = await _team_for(db, team_id, user, A.may_see_equipment, write=True)
    assets = await R.team_assets(db, team.id)
    item = await _team_asset(assets, asset_id)
    events = await C.current_events(db, team.id, [item.id])
    event = events.get(item.id)
    holder = event.to_membership_id if event is not None and event.to_kind == "member" else None
    if A.may_acknowledge_custody(access, holder) and data.method in (None, "in_app"):
        method = "in_app"
    elif A.may_record_custody(access):
        if data.method not in ("phone", "in_person", "paper"):
            raise HTTPException(400, "Say how the holder acknowledged: by phone, in person or on paper.")
        method = data.method
    else:
        raise HTTPException(403, "Only the holder or the team's equipment staff can record an acknowledgment.")
    if item.archived_at is not None:
        raise HTTPException(400, "This item is retired.")
    if event is not None and event.acknowledgment is not None and holder is not None:
        return await _detail(db, team.id, access, assets, item)
    if not C.needs_acknowledgment(event):
        raise HTTPException(400, "There is no handoff of this item waiting for an acknowledgment.")
    event.acknowledgment = method
    event.acknowledged_at = C.now()
    event.acknowledged_by_id = user.id
    action = "asset.custody_acknowledged"
    _history(db, team, user, action, item, await _holder_label(db, team.id, C.to_side(event)))
    await db.commit()
    return await _detail(db, team.id, access, assets, item)


@router.post("/{team_id}/assets/{asset_id}/problem", response_model=S.TeamCustodyResult, status_code=201)
async def report_problem(team_id: int, asset_id: int, data: S.TeamCustodyProblem, db: Db, user: Viewer,
                         response: Response):
    """A note on the item's timeline about something wrong with it, from the
    holder or a custodian. Moves nothing and changes nothing else."""
    team, access = await _team_for(db, team_id, user, A.may_see_equipment, write=True)
    assets = await R.team_assets(db, team.id)
    item = await _team_asset(assets, asset_id)
    if not A.may_report_equipment_problem(access, C.holder_of(assets, item)):
        raise HTTPException(403, "Only the holder or the team's equipment staff can report a problem here.")
    first = await C.replayed(db, team.id, data.request_id, item.id, C.PROBLEM)
    if first is not None:
        return await _result(db, team, access, user, assets, item, first, response, replay=True)
    if item.archived_at is not None:
        raise HTTPException(400, "This item is retired.")
    event = await C.record_problem(db, team.id, user, item, data.note, data.request_id)
    action = "asset.custody_problem"
    _history(db, team, user, action, item, None)
    await db.commit()
    return await _result(db, team, access, user, assets, item, event, response, replay=False)
