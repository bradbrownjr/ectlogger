"""The team's equipment register (TEAM-ASSETS-CUSTODY.md 5.13, M3A-2).

Registration, legal owner versus managing team, kit contents, condition,
and each item's current custody assignment (read from teams/custody.py).
Checkout, transfer, return, repair, missing and found are
routers/teams_custody.py; maintenance is M3A-3. Adding an item records where
it starts (its initial custody row); after that its kit, holder and status
change only through the custody routes.

Every read goes through access.may_see_equipment, and the serial number,
notes and holder note only through access.may_see_equipment_details. Every
write goes through access.may_edit_equipment under the team's write lock,
then the rules in app/teams/assets.py. An asset of another team answers 404.

Owners and acquisition (app/teams/ownership.py, routers/teams_ownership.py):
an item's owner is the owner of its newest ownership event, sent to everyone
who sees the register as a name and type; the acquisition and value fields go
only to those who may see ownership records. The add form may name the owner
(its first ownership row) and set the acquisition fields; the edit form sets
the acquisition fields and refuses owner_id (it changes by Transfer ownership).
"""
from collections import defaultdict
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app import schemas as S
from app.audit import field_changes
from app.models import TeamAsset, TeamAssetDonation, TeamKitGuide, TeamMaintenancePlan, TeamMemberProfile, TeamMembership, User
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A
from app.teams import assets as R
from app.teams import custody as C
from app.teams import maintenance as M
from app.teams import locations as LOC
from app.teams import ownership as O
from app.teams.constants import ASSET_CATEGORIES, ASSET_KIT_CATEGORY, TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.members import check_version
from app.teams.people import display_callsign, display_name
from app.teams.review import today_utc

router = APIRouter()

ASSET_NOT_FOUND = "Equipment item not found."
# The custody cache (teams/custody.py): set when an item is added, then
# changed only by the custody routes. The edit form's PATCH refuses them,
# naming the action to use.
CUSTODY_FIELDS = {
    "parent_id": "Use Transfer to put an item in a kit or take it out.",
    "held_by_membership_id": "Use Check out, Transfer or Return to change who has it.",
    "held_since": "Use Check out, Transfer or Return to change who has it.",
    "held_note": "Use Check out, Transfer or Return to change who has it.",
    "status": "Use Send for repair, Mark missing, Received from repair or Found to change its status.",
    "owner_id": "Use Transfer ownership to change who owns it.",
}


# ========== RESPONSES ==========

async def _people(db, team_id, membership_ids):
    """Names and callsigns from this team's roster only."""
    ids = {i for i in membership_ids if i is not None}
    if not ids:
        return {}
    rows = await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team_id, TeamMembership.id.in_(ids))
    )
    return {m.id: S.TeamLibraryPerson(membership_id=m.id, name=display_name(m, u, p), callsign=display_callsign(m, u, p))
            for m, u, p in rows}


def _ref(asset):
    return S.TeamAssetRef(id=asset.id, name=asset.name) if asset is not None else None


def _place(item, locations, access):
    """(id, name, archived) of an item's usual place, naming it only to a
    viewer who may read that location: team staff any, a member only a
    supported one that is in use. The free text in usual_location is sent
    as it always was."""
    location = locations.get(item.usual_location_id) if item.usual_location_id is not None else None
    if location is None:
        return None, None, False
    named = A.may_see_location_details(access) or LOC.member_can_read(location)
    return location.id, location.name if named else None, location.archived_at is not None and named


def person_label(person):
    """The callsign, else the name, of a TeamLibraryPerson; for history rows."""
    if person is None:
        return None
    return person.callsign or person.name


def _handoff_note(event):
    """The note of the handoff that put an item with a member, as the cache's held_note used to hold it."""
    return event.note if event is not None and event.to_kind == "member" else None


def assignment_view(assignment, since, *, people, locations, assets, access, terms):
    """A TeamAssetAssignment with only what this viewer may read: a member's
    name to whoever may see holders (and to that member), a location's name
    to whoever may read it, the free-text place and the since time to staff
    and the holder (terms)."""
    if assignment is None:
        return None
    member_id = assignment.membership_id
    named = member_id is not None and (A.may_see_equipment_holder(access) or member_id == access.membership_id)
    location = locations.get(assignment.location_id) if assignment.location_id is not None else None
    readable = location is not None and (A.may_see_location_details(access) or LOC.member_can_read(location))
    kit = assets.get(assignment.kit_id) if assignment.kit_id is not None else None
    show_place = terms or A.may_see_equipment_details(access)
    return S.TeamAssetAssignment(
        kind=assignment.kind,
        member=people.get(member_id) if named else None,
        location_id=location.id if readable else None,
        location_name=location.name if readable else None,
        location_archived=readable and location.archived_at is not None,
        place=assignment.place if show_place else None,
        # Recorded but not for this viewer, so the screen says "At a team place", not "Place not recorded".
        place_hidden=(assignment.place is not None and not show_place) or (location is not None and not readable),
        kit=_ref(kit),
        since=since if terms or A.may_see_equipment_holder(access) else None,
    )


def _custody_people(items, tops, events, assets):
    """Every membership an item's response may name."""
    ids = set()
    for item in items:
        top = tops[item.id]
        ids.add(top.held_by_membership_id)
        for one in (item, top):
            ids.add(C.assignment_of(one, events).membership_id)
            event = events.get(one.id)
            if event is not None:
                ids.add(event.from_membership_id)
    return ids


def _actions(access, item, assignment, own_event, holder_id, all_tasks, live_tasks):
    """What this viewer may do to this item now: the access rule and the move
    (teams/custody.py MOVES) together."""
    edit = A.may_edit_equipment(access)
    live = item.archived_at is None
    record = A.may_record_custody(access) and live
    kind = assignment.kind
    pending = C.needs_acknowledgment(own_event)
    return S.TeamAssetActions(
        see_maintenance=A.may_read_maintenance_plan(access, (task.version for task in live_tasks), holder_id),
        manage_maintenance=edit and live,
        see_maintenance_history=A.may_read_maintenance_history(access, (task.version for task in all_tasks)),
        edit=edit and live, retire=edit and live, restore=edit and not live,
        see_ownership=A.may_see_ownership_records(access), manage_ownership=A.may_manage_ownership(access),
        checkout=record and kind in C.MOVES["checkout"][0],
        transfer=record and kind in C.MOVES["transfer"][0],
        return_item=record and kind in C.MOVES["return"][0],
        to_repair=record and kind in C.MOVES["to_repair"][0],
        from_repair=record and kind in C.MOVES["from_repair"][0],
        mark_missing=record and kind in C.MOVES["missing"][0],
        found=record and kind in C.MOVES["found"][0],
        correct=record,
        acknowledge=live and pending and A.may_acknowledge_custody(access, own_event.to_membership_id),
        record_acknowledgment=record and pending,
        report_problem=live and A.may_report_equipment_problem(access, holder_id),
        see_custody=A.may_read_custody_timeline(access, holder_id),
    )


def _terms(item, top, events, access, holder_id, view, today):
    """The current handoff's terms (the outermost kit's, for an item in a
    kit), for staff and the holder only."""
    if not A.may_see_custody_terms(access, holder_id):
        return None
    term_event = events.get(top.id)
    own_event = events.get(item.id)
    terms = S.TeamAssetCustodyTerms()
    if term_event is not None and term_event.to_kind == "member":
        terms.purpose, terms.due_on, terms.ongoing = term_event.purpose, term_event.due_on, bool(term_event.ongoing)
        terms.review_on = term_event.review_on
        terms.overdue_since = C.overdue_on(term_event, today)
        terms.acknowledgment, terms.acknowledged_at = term_event.acknowledgment, term_event.acknowledged_at
        terms.acknowledgment_pending = C.needs_acknowledgment(term_event)
    if own_event is not None:
        terms.from_register = bool(own_event.from_register)
        if own_event.to_kind == "out_for_repair":
            terms.expected_return_on = own_event.expected_return_on
        if own_event.to_kind == "missing":
            terms.last_confirmed_at = own_event.from_since
            terms.last_confirmed = view(C.from_side(own_event), own_event.from_since)
            return terms
    times = [t for t in (C.since_of(item, events), C.since_of(top, events) if top is not item else None) if t is not None]
    terms.last_confirmed_at = max(times) if times else None
    return terms


def _acquisition(item, histories, today) -> S.TeamAssetAcquisition:
    """The item's acquisition and value fields, and how it ended if it did."""
    disposal = O.disposal_of(histories.get(item.id, []))
    return S.TeamAssetAcquisition(
        **{field: getattr(item, field) for field in O.ACQUISITION_FIELDS},
        disposed_on=disposal.happened_on if disposal is not None else None,
        disposal_reason=disposal.disposal_reason if disposal is not None else None,
        inventory_overdue=O.inventory_overdue(item, today))


async def _responses(db, team_id, access, assets, items, model=S.TeamAssetResponse, locations=None, events=None,
                     owners=None, histories=None):
    """One response per item, in the order given, with only the fields this
    viewer may read."""
    if locations is None:
        locations = await LOC.team_locations(db, team_id)
    if events is None:
        events = await C.current_events(db, team_id)
    if owners is None:
        owners = await O.team_owners(db, team_id)
    ownership = A.may_see_ownership_records(access)
    if ownership and histories is None:
        histories = await O.team_histories(db, team_id)
    details = A.may_see_equipment_details(access)
    show_holder = A.may_see_equipment_holder(access)
    today = today_utc()
    tops = {item.id: R.outermost(assets, item) for item in items}
    people = await _people(db, team_id, _custody_people(items, tops, events, assets))
    # Custody staff see which items are still with someone who left the team (to recover).
    left = set()
    if A.may_see_custody(access):
        held = {top.held_by_membership_id for top in tops.values()} - {None}
        if held:
            stages = dict((await db.execute(select(TeamMembership.id, TeamMembership.stage).where(
                TeamMembership.team_id == team_id, TeamMembership.id.in_(held)))).all())
            left = {mid for mid in held if stages.get(mid) not in TEAMMATE_STAGES}
    # Batch all editions needed for permissions, including assignments on archived tasks.
    tasks_by_item = defaultdict(list)
    item_ids = [item.id for item in items]
    if item_ids:
        for state in (await M.states(db, team_id, item_ids, archived=True)).values():
            tasks_by_item[state.task.asset_id].append(state)
    maintenance_staff = A.may_read_maintenance_staff(access)
    exemptions = set(await db.scalars(select(TeamMaintenancePlan.asset_id).where(
        TeamMaintenancePlan.asset_id.in_(item_ids)))) if maintenance_staff and item_ids else set()
    out = []
    for item in items:
        all_tasks = tasks_by_item[item.id]
        live_tasks = [task for task in all_tasks if item.archived_at is None and not task.task.archived]
        maintenance = None
        if maintenance_staff:
            maintenance = S.TeamAssetMaintenance(
                state="tasks" if live_tasks else "no_scheduled_maintenance" if item.id in exemptions else "not_reviewed",
                due=any(task.status in ("due_soon", "overdue", "before_checkout") for task in live_tasks),
            )
        top = tops[item.id]
        inherited = top.id != item.id
        holder_id = top.held_by_membership_id
        terms_ok = A.may_see_custody_terms(access, holder_id)
        parent = assets.get(item.parent_id) if item.parent_id is not None else None
        place_id, place_name, place_archived = _place(item, locations, access)

        def view(assignment, since):
            return assignment_view(assignment, since, people=people, locations=locations, assets=assets,
                                   access=access, terms=terms_ok)

        assignment = C.assignment_of(item, events)
        out.append(model(
            id=item.id, name=item.name, category=item.category, make=item.make, model=item.model,
            asset_tag=item.asset_tag, parent=_ref(parent),
            owner=O.owner_ref(owners.get(item.owner_id)),
            acquisition=_acquisition(item, histories, today) if ownership else None,
            content_count=len(R.live_contents(assets, item.id)),
            condition=item.condition, status=item.status, retired=item.archived_at is not None,
            holder=people.get(holder_id) if show_holder else None,
            held_with=_ref(top) if inherited and show_holder and holder_id else None,
            held_by_membership_id=item.held_by_membership_id if show_holder else None,
            held_since=top.held_since if show_holder else None,
            assignment=view(assignment, C.since_of(item, events)),
            outer_kit=_ref(top) if inherited else None,
            kit_assignment=view(C.assignment_of(top, events), C.since_of(top, events)) if inherited else None,
            custody=_terms(item, top, events, access, holder_id, view, today),
            held_by_me=A.is_equipment_holder(access, holder_id),
            holder_left=holder_id in left,
            usual_location=item.usual_location,
            usual_location_id=place_id if place_name is not None else None,
            usual_location_name=place_name, usual_location_archived=place_archived,
            serial_number=item.serial_number if details else None,
            # The newest handoff's note, read from its (encrypted) event; team_assets.held_note is no longer written.
            held_note=_handoff_note(events.get(item.id)) if details else None,
            notes=item.notes if details else None,
            created_at=item.created_at, updated_at=item.updated_at, version=item.version,
            maintenance=maintenance,
            actions=_actions(access, item, assignment, events.get(item.id), holder_id, all_tasks, live_tasks),
        ))
    return out


async def _detail(db, team_id, access, assets, item) -> S.TeamAssetDetail:
    locations = await LOC.team_locations(db, team_id)
    events = await C.current_events(db, team_id)
    owners = await O.team_owners(db, team_id)
    histories = await O.team_histories(db, team_id) if A.may_see_ownership_records(access) else None
    detail = (await _responses(db, team_id, access, assets, [item], S.TeamAssetDetail, locations, events, owners,
                               histories))[0]
    contents = sorted(R.live_contents(assets, item.id), key=_sort_key)
    detail.contents = await _responses(db, team_id, access, assets, contents, locations=locations, events=events,
                                       owners=owners, histories=histories)
    return detail


def _sort_key(item):
    order = {key: i for i, key in enumerate(ASSET_CATEGORIES)}
    return (order.get(item.category, len(order)), item.name.casefold(), item.id)


def _matches(item, words, details, place_name=None, owner_name=None):
    fields = [item.name, item.make, item.model, item.asset_tag, owner_name, item.usual_location, place_name]
    if details:
        fields.append(item.serial_number)
    text = " ".join(filter(None, fields)).casefold()
    return all(word in text for word in words)


async def _holder_choices(db, team_id):
    rows = await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team_id, TeamMembership.stage.in_(TEAMMATE_STAGES))
    )
    people = [S.TeamLibraryPerson(membership_id=m.id, name=display_name(m, u, p), callsign=display_callsign(m, u, p))
              for m, u, p in rows]
    return sorted(people, key=lambda p: ((p.name or p.callsign or "").casefold(), p.membership_id))


async def _team_asset(assets, asset_id) -> TeamAsset:
    asset = assets.get(asset_id)
    if asset is None:
        raise HTTPException(404, ASSET_NOT_FOUND)
    return asset


def _about(asset, **extra):
    """Team history details: the item and its name. Never a value changed."""
    return {"asset_id": asset.id, "name": asset.name, **extra}


# ========== READS ==========

@router.get("/{team_id}/assets", response_model=S.TeamAssetList)
async def list_assets(
    team_id: int, db: Db, user: Viewer,
    category: Annotated[str | None, Query(max_length=20)] = None,
    status: Annotated[str | None, Query(max_length=20, description="in_service, out_for_repair, missing, or retired")] = None,
    condition: Annotated[str | None, Query(max_length=20)] = None,
    needs_repair: bool = False,
    overdue: bool = False,
    held_by_me: bool = False,
    q: Annotated[str | None, Query(max_length=200)] = None,
):
    """Every item that matches, kits and their contents alike (each names
    its parent; the app nests them). Retired items only with
    status=retired. needs_repair keeps condition needs_repair or
    out_of_service. overdue keeps items past their due or review date that
    the viewer may see the terms of (custodians and roster staff: all; a
    holder: their own). held_by_me keeps what the viewer holds, directly or
    in a kit. q matches words in the name, make, model, asset tag, owner's name and
    usual place (and the serial number for those who see it). Teammates and
    staff; strangers and signed-out visitors get 403."""
    team, access = await _team_for(db, team_id, user, A.may_see_equipment)
    assets = await R.team_assets(db, team.id)
    details = A.may_see_equipment_details(access)
    locations = await LOC.team_locations(db, team.id)
    events = await C.current_events(db, team.id)
    owners = await O.team_owners(db, team.id)
    today = today_utc()
    words = (q or "").casefold().split()
    kept = []
    for item in assets.values():
        top = R.outermost(assets, item)
        if held_by_me and not A.is_equipment_holder(access, top.held_by_membership_id):
            continue
        if overdue and not (A.may_see_custody_terms(access, top.held_by_membership_id)
                            and C.overdue_on(events.get(top.id), today)):
            continue
        if status == "retired":
            if item.archived_at is None:
                continue
        elif item.archived_at is not None or (status and item.status != status):
            continue
        if category and item.category != category:
            continue
        if condition and item.condition != condition:
            continue
        if needs_repair and item.condition not in ("needs_repair", "out_of_service"):
            continue
        owner = owners.get(item.owner_id)
        if words and not _matches(item, words, details, _place(item, locations, access)[1],
                                  owner.name if owner else None):
            continue
        kept.append(item)
    kept.sort(key=_sort_key)
    edit = A.may_edit_equipment(access)
    response = S.TeamAssetList(
        items=await _responses(db, team.id, access, assets, kept, locations=locations, events=events, owners=owners),
        may_see_maintenance=A.may_read_maintenance_staff(access),
        may_edit=edit,
        may_see_details=details,
        holder_choices=await _holder_choices(db, team.id) if edit else None,
        kits=[_ref(a) for a in sorted(assets.values(), key=_sort_key)
              if a.category == ASSET_KIT_CATEGORY and a.archived_at is None] if edit else None,
        location_choices=LOC.choice_list(locations) if edit else None,
    )
    # The maintenance summary is a staff read even when the account is also a teammate.
    read_rule = A.may_read_maintenance_staff if response.may_see_maintenance else A.may_see_equipment
    if A.note_support_read(db, access, user, team, "equipment", rule=read_rule):
        await db.commit()
    return response


@router.get("/{team_id}/assets/{asset_id}", response_model=S.TeamAssetDetail)
async def get_asset(team_id: int, asset_id: int, db: Db, user: Viewer):
    """One item with the items inside it (not retired)."""
    team, access = await _team_for(db, team_id, user, A.may_see_equipment)
    assets = await R.team_assets(db, team.id)
    item = await _team_asset(assets, asset_id)
    detail = await _detail(db, team.id, access, assets, item)
    read_rule = A.may_read_maintenance_staff if detail.maintenance is not None else A.may_see_equipment
    if A.note_support_read(db, access, user, team, "equipment item", rule=read_rule):
        await db.commit()
    return detail


# ========== WRITES ==========

@router.post("/{team_id}/assets", response_model=S.TeamAssetDetail, status_code=201)
async def add_asset(team_id: int, data: S.TeamAssetCreate, db: Db, user: Viewer):
    """Register an item. Team administrators and equipment managers.
    Condition is unknown unless given."""
    team, access = await _team_for(db, team_id, user, A.may_edit_equipment, write=True)
    assets = await R.team_assets(db, team.id)
    values = data.model_dump()
    # The owner is not a column to set: it is the first ownership row, written below (teams/ownership.py).
    owner_id = values.pop("owner_id")
    owners = await O.team_owners(db, team.id)
    if owner_id is not None:
        O.check_owner_choice(owners, owner_id)
    O.check_acquisition(values)
    today = today_utc()
    O.check_not_future(values["acquired_on"], today, "The acquired date")
    O.check_not_future(values["last_inventory_on"], today, "The inventory date")
    R.check_parent(assets, None, values["parent_id"])
    R.check_holder_fits(values["parent_id"], values["held_by_membership_id"])
    await R.check_new_holder(db, team.id, values["held_by_membership_id"])
    # The note goes on the initial event only, never into team_assets.held_note (STALE.md).
    held_note = values.pop("held_note")
    if values["held_by_membership_id"] is None:
        values["held_since"] = held_note = None
    LOC.check_asset_location(await LOC.team_locations(db, team.id), values["usual_location_id"])
    LOC.settle_usual_place(values)
    stamp = datetime.now(timezone.utc)
    if values["held_since"] is not None and C.day_start(values["held_since"]) > stamp:
        raise HTTPException(400, "The day it was seen with them is in the future.")
    item = TeamAsset(team_id=team.id, **values, created_by_id=user.id, created_at=stamp)
    db.add(item)
    await db.flush()
    assets[item.id] = item
    # Its first custody row: where the register says it is (teams/custody.py).
    # Registered as held, it is held since the day given, else now; nothing
    # was handed over, so nothing waits for an acknowledgment.
    to = C.register_reading(item)
    happened = C.day_start(values["held_since"]) if to.kind == "member" and values["held_since"] else stamp
    await C.apply(db, team.id, user, assets, {}, item, "initial", to, happened_at=happened,
                  note=held_note if to.kind == "member" else None)
    R.touch_kits(assets, item, user.id, stamp)
    record_team_history(db, team.id, "asset.added", user, details=_about(item))
    if owner_id is not None:
        # Its first ownership row. A new item stays at version 1, as it always did.
        await O.record(db, team.id, user, assets, owners, item,
                       {"kind": "acquired", "to_owner_id": owner_id, "happened_on": values["acquired_on"]},
                       today=today, touch=False)
        record_team_history(db, team.id, "asset.ownership_acquired", user,
                            details=_about(item, owner=owners[owner_id].name))
    await db.commit()
    return await _detail(db, team.id, access, assets, item)


@router.patch("/{team_id}/assets/{asset_id}", response_model=S.TeamAssetDetail)
async def update_asset(team_id: int, asset_id: int, data: S.TeamAssetUpdate, db: Db, user: Viewer):
    """Change the supplied fields if `version` is current (409 otherwise).
    A retired item is restored before it is changed.

    Not where it is or who has it: the kit, holder and status are the custody
    cache (teams/custody.py) and change only through the custody routes
    (routers/teams_custody.py). Sending any of them is a 400 naming the
    action to use."""
    team, access = await _team_for(db, team_id, user, A.may_edit_equipment, write=True)
    assets = await R.team_assets(db, team.id)
    item = await _team_asset(assets, asset_id)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    for field in CUSTODY_FIELDS:
        if field in values:
            raise HTTPException(400, CUSTODY_FIELDS[field])
    check_version(item, data.version)
    if item.archived_at is not None:
        raise HTTPException(400, "This item is retired. Restore it before changing it.")
    after = {field: values.get(field, getattr(item, field)) for field in O.ACQUISITION_FIELDS}
    if any(field in values for field in O.ACQUISITION_FIELDS):
        O.check_acquisition(after)
        today = today_utc()
        O.check_not_future(after["acquired_on"], today, "The acquired date")
        O.check_not_future(after["last_inventory_on"], today, "The inventory date")
        if values.get("acquired_how", O.DONATED) != O.DONATED and await db.scalar(
                select(TeamAssetDonation.id).where(TeamAssetDonation.asset_id == item.id)) is not None:
            raise HTTPException(400, "This item has a donation record. Its acquisition stays Donated.")
    if "category" in values:
        R.check_still_a_kit(assets, item, values["category"])
        # Reclassifying an empty kit must not strand an active guide.
        if item.category == ASSET_KIT_CATEGORY and values["category"] != ASSET_KIT_CATEGORY:
            if await db.scalar(select(TeamKitGuide.id).where(
                    TeamKitGuide.kit_id == item.id, TeamKitGuide.item_id.is_not(None))):
                raise HTTPException(409, "Unlink this kit's guides before changing its category.")
    if "usual_location_id" in values:
        LOC.check_asset_location(await LOC.team_locations(db, team.id), values["usual_location_id"], item.usual_location_id)
    LOC.settle_usual_place(values, item)

    if item.condition == "out_of_service" and values.get("condition", item.condition) != item.condition:
        await M.check_service(db, team.id, item.id)
    changes = field_changes(item, values, values)
    for field, value in values.items():
        setattr(item, field, value)
    if changes:
        item.version += 1
        item.updated_at = datetime.now(timezone.utc)
        item.updated_by_id = user.id
        record_team_history(db, team.id, "asset.changed", user, details=_about(item, fields=sorted(changes)))
    await db.commit()
    return await _detail(db, team.id, access, assets, item)


async def _holder_label(db, team_id, assignment):
    """The callsign or name of the member an assignment names, for a history
    row. Never a note, a place or an address."""
    if assignment is None or assignment.membership_id is None:
        return None
    return person_label((await _people(db, team_id, [assignment.membership_id])).get(assignment.membership_id))


@router.post("/{team_id}/assets/{asset_id}/retire", response_model=S.TeamAssetDetail)
async def retire_asset(team_id: int, asset_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Hide an item from the main list; it is kept with its history. A kit
    with items still inside is refused: retiring a kit never retires them."""
    team, access = await _team_for(db, team_id, user, A.may_edit_equipment, write=True)
    assets = await R.team_assets(db, team.id)
    item = await _team_asset(assets, asset_id)
    check_version(item, data.version)
    if item.archived_at is None:
        R.check_retire(assets, item)
        C.check_retire_custody(assets, item)
        now = datetime.now(timezone.utc)
        item.archived_at = now
        item.archived_by_id = user.id
        item.updated_at = now
        item.updated_by_id = user.id
        item.version += 1
        R.touch_kits(assets, item, user.id, now)
        record_team_history(db, team.id, "asset.retired", user, details=_about(item))
        await db.commit()
    return await _detail(db, team.id, access, assets, item)


@router.post("/{team_id}/assets/{asset_id}/restore", response_model=S.TeamAssetDetail)
async def restore_asset(team_id: int, asset_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Bring a retired item back to the list, as it was when retired."""
    team, access = await _team_for(db, team_id, user, A.may_edit_equipment, write=True)
    assets = await R.team_assets(db, team.id)
    item = await _team_asset(assets, asset_id)
    check_version(item, data.version)
    if item.archived_at is not None:
        # An item that was disposed of stays retired until a correction says otherwise (teams/ownership.py).
        blocked = O.restore_blocked(O.effective(await O.load_events(db, team.id, item.id)))
        if blocked:
            raise HTTPException(400, blocked)
        R.check_restore(assets, item)
        C.check_restore_custody(assets, item)
        item.archived_at = None
        item.archived_by_id = None
        item.updated_at = datetime.now(timezone.utc)
        item.updated_by_id = user.id
        item.version += 1
        R.touch_kits(assets, item, user.id, item.updated_at)
        record_team_history(db, team.id, "asset.restored", user, details=_about(item))
        await db.commit()
    return await _detail(db, team.id, access, assets, item)
