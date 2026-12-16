"""The team's equipment register (TEAM-ASSETS-CUSTODY.md 5.13, M3A-2).

Registration, legal owner versus managing team, kit contents, condition,
status and the last known holder. Not checkout, transfer or return (M3A-1),
and not maintenance (M3A-3): the holder here is an observed snapshot that an
editor records, and no route moves custody as a transaction.

Every read goes through access.may_see_equipment, and the serial number,
notes and holder note only through access.may_see_equipment_details. Every
write goes through access.may_edit_equipment under the team's write lock,
then the rules in app/teams/assets.py. An asset of another team answers 404.
"""
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app import schemas as S
from app.audit import field_changes
from app.models import TeamAsset, TeamMemberProfile, TeamMembership, User
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A
from app.teams import assets as R
from app.teams import locations as LOC
from app.teams.constants import ASSET_CATEGORIES, ASSET_KIT_CATEGORY, TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.members import check_version
from app.teams.people import display_callsign, display_name

router = APIRouter()

ASSET_NOT_FOUND = "Equipment item not found."
HOLDER_FIELDS = ("held_by_membership_id",)
# Changed together with the holder; reported under holder_changed, not changed.
HOLDER_DETAIL_FIELDS = ("held_since", "held_note")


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


async def _responses(db, team_id, access, assets, items, model=S.TeamAssetResponse, locations=None):
    """One response per item, in the order given, with only the fields this
    viewer may read."""
    if locations is None:
        locations = await LOC.team_locations(db, team_id)
    details = A.may_see_equipment_details(access)
    show_holder = A.may_see_equipment_holder(access)
    edit = A.may_edit_equipment(access)
    tops = {item.id: R.outermost(assets, item) for item in items}
    people = await _people(db, team_id, [top.held_by_membership_id for top in tops.values()]) if show_holder else {}
    out = []
    for item in items:
        top = tops[item.id]
        inherited = top.id != item.id
        parent = assets.get(item.parent_id) if item.parent_id is not None else None
        place_id, place_name, place_archived = _place(item, locations, access)
        out.append(model(
            id=item.id, name=item.name, category=item.category, make=item.make, model=item.model,
            asset_tag=item.asset_tag, legal_owner=item.legal_owner, parent=_ref(parent),
            content_count=len(R.live_contents(assets, item.id)),
            condition=item.condition, status=item.status, retired=item.archived_at is not None,
            holder=people.get(top.held_by_membership_id),
            held_with=_ref(top) if inherited and show_holder and top.held_by_membership_id else None,
            held_by_membership_id=item.held_by_membership_id if show_holder else None,
            held_since=top.held_since if show_holder else None,
            usual_location=item.usual_location,
            usual_location_id=place_id if place_name is not None else None,
            usual_location_name=place_name, usual_location_archived=place_archived,
            serial_number=item.serial_number if details else None,
            held_note=item.held_note if details else None,
            notes=item.notes if details else None,
            created_at=item.created_at, updated_at=item.updated_at, version=item.version,
            actions=S.TeamAssetActions(edit=edit and item.archived_at is None,
                                       retire=edit and item.archived_at is None,
                                       restore=edit and item.archived_at is not None),
        ))
    return out


async def _detail(db, team_id, access, assets, item) -> S.TeamAssetDetail:
    locations = await LOC.team_locations(db, team_id)
    detail = (await _responses(db, team_id, access, assets, [item], S.TeamAssetDetail, locations))[0]
    contents = sorted(R.live_contents(assets, item.id), key=_sort_key)
    detail.contents = await _responses(db, team_id, access, assets, contents, locations=locations)
    return detail


def _sort_key(item):
    order = {key: i for i, key in enumerate(ASSET_CATEGORIES)}
    return (order.get(item.category, len(order)), item.name.casefold(), item.id)


def _matches(item, words, details, place_name=None):
    fields = [item.name, item.make, item.model, item.asset_tag, item.legal_owner, item.usual_location, place_name]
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
    q: Annotated[str | None, Query(max_length=200)] = None,
):
    """Every item that matches, kits and their contents alike (each names
    its parent; the app nests them). Retired items only with
    status=retired. needs_repair keeps condition needs_repair or
    out_of_service. q matches words in the name, make, model, asset tag,
    owner and usual place (and the serial number for those who see it).
    Teammates and staff; strangers and signed-out visitors get 403."""
    team, access = await _team_for(db, team_id, user, A.may_see_equipment)
    assets = await R.team_assets(db, team.id)
    details = A.may_see_equipment_details(access)
    locations = await LOC.team_locations(db, team.id)
    words = (q or "").casefold().split()
    kept = []
    for item in assets.values():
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
        if words and not _matches(item, words, details, _place(item, locations, access)[1]):
            continue
        kept.append(item)
    kept.sort(key=_sort_key)
    edit = A.may_edit_equipment(access)
    response = S.TeamAssetList(
        items=await _responses(db, team.id, access, assets, kept, locations=locations), may_edit=edit, may_see_details=details,
        holder_choices=await _holder_choices(db, team.id) if edit else None,
        kits=[_ref(a) for a in sorted(assets.values(), key=_sort_key)
              if a.category == ASSET_KIT_CATEGORY and a.archived_at is None] if edit else None,
        location_choices=LOC.choice_list(locations) if edit else None,
    )
    if A.note_support_read(db, access, user, team, "equipment", rule=A.may_see_equipment):
        await db.commit()
    return response


@router.get("/{team_id}/assets/{asset_id}", response_model=S.TeamAssetDetail)
async def get_asset(team_id: int, asset_id: int, db: Db, user: Viewer):
    """One item with the items inside it (not retired)."""
    team, access = await _team_for(db, team_id, user, A.may_see_equipment)
    assets = await R.team_assets(db, team.id)
    item = await _team_asset(assets, asset_id)
    detail = await _detail(db, team.id, access, assets, item)
    if A.note_support_read(db, access, user, team, "equipment item", rule=A.may_see_equipment):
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
    R.check_parent(assets, None, values["parent_id"])
    R.check_holder_fits(values["parent_id"], values["held_by_membership_id"])
    await R.check_new_holder(db, team.id, values["held_by_membership_id"])
    if values["held_by_membership_id"] is None:
        values["held_since"] = values["held_note"] = None
    LOC.check_asset_location(await LOC.team_locations(db, team.id), values["usual_location_id"])
    LOC.settle_usual_place(values)
    item = TeamAsset(team_id=team.id, **values, created_by_id=user.id, created_at=datetime.now(timezone.utc))
    db.add(item)
    await db.flush()
    assets[item.id] = item
    record_team_history(db, team.id, "asset.added", user, details=_about(item))
    await db.commit()
    return await _detail(db, team.id, access, assets, item)


@router.patch("/{team_id}/assets/{asset_id}", response_model=S.TeamAssetDetail)
async def update_asset(team_id: int, asset_id: int, data: S.TeamAssetUpdate, db: Db, user: Viewer):
    """Change the supplied fields if `version` is current (409 otherwise).
    A retired item is restored before it is changed. Clearing the holder
    also clears held_since and held_note."""
    team, access = await _team_for(db, team_id, user, A.may_edit_equipment, write=True)
    assets = await R.team_assets(db, team.id)
    item = await _team_asset(assets, asset_id)
    check_version(item, data.version)
    if item.archived_at is not None:
        raise HTTPException(400, "This item is retired. Restore it before changing it.")
    values = data.model_dump(exclude_unset=True, exclude={"version"})

    parent_id = values.get("parent_id", item.parent_id)
    holder = values.get("held_by_membership_id", item.held_by_membership_id)
    if "parent_id" in values and values["parent_id"] != item.parent_id:
        R.check_parent(assets, item.id, values["parent_id"])
    if "category" in values:
        R.check_still_a_kit(assets, item, values["category"])
    R.check_holder_fits(parent_id, holder)
    if "held_by_membership_id" in values and values["held_by_membership_id"] != item.held_by_membership_id:
        await R.check_new_holder(db, team.id, values["held_by_membership_id"])
    if holder is None:
        values["held_since"] = values["held_note"] = None
    if "usual_location_id" in values:
        LOC.check_asset_location(await LOC.team_locations(db, team.id), values["usual_location_id"], item.usual_location_id)
    LOC.settle_usual_place(values, item)

    changes = field_changes(item, values, values)
    for field, value in values.items():
        setattr(item, field, value)
    if changes:
        item.version += 1
        item.updated_at = datetime.now(timezone.utc)
        item.updated_by_id = user.id
        holder_changed = "held_by_membership_id" in changes
        if holder_changed:
            # Field names only: the history never names the holder.
            record_team_history(db, team.id, "asset.holder_changed", user, details=_about(item))
        skip = set(HOLDER_FIELDS) | (set(HOLDER_DETAIL_FIELDS) if holder_changed else set())
        others = sorted(set(changes) - skip)
        if others:
            record_team_history(db, team.id, "asset.changed", user, details=_about(item, fields=others))
    await db.commit()
    return await _detail(db, team.id, access, assets, item)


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
        now = datetime.now(timezone.utc)
        item.archived_at = now
        item.archived_by_id = user.id
        item.updated_at = now
        item.updated_by_id = user.id
        item.version += 1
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
        R.check_restore(assets, item)
        item.archived_at = None
        item.archived_by_id = None
        item.updated_at = datetime.now(timezone.utc)
        item.updated_by_id = user.id
        item.version += 1
        record_team_history(db, team.id, "asset.restored", user, details=_about(item))
        await db.commit()
    return await _detail(db, team.id, access, assets, item)
