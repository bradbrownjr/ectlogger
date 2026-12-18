"""Team equipment writes shared by hand entry and CSV import.

The caller holds the team write lock, checks access and commits. Registration
adds the item to the caller's register so later rows can go inside it.
"""
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select

from app import schemas as S
from app.audit import field_changes
from app.models import TeamAsset, TeamAssetDonation, TeamKitGuide
from app.teams import assets as R, custody as C, locations as LOC, maintenance as M, ownership as O
from app.teams.constants import ASSET_KIT_CATEGORY
from app.teams.history import record_team_history
from app.teams.members import check_version
from app.teams.review import today_utc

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


def _about(asset, **extra):
    """Team history details: the item and its name. Never a value changed."""
    return {"asset_id": asset.id, "name": asset.name, **extra}


def check_acquisition(values, today):
    O.check_acquisition(values)
    O.check_not_future(values["acquired_on"], today, "The acquired date")
    O.check_not_future(values["last_inventory_on"], today, "The inventory date")


async def add_asset(db, team, assets, data: S.TeamAssetCreate, user, *, owners=None, locations=None, source_note=None):
    """Register an item. An import records its source on every initial event."""
    values = data.model_dump()
    # The owner is not a column to set: it is the first ownership row, written below (teams/ownership.py).
    owner_id = values.pop("owner_id")
    if owners is None:
        owners = await O.team_owners(db, team.id)
    if owner_id is not None:
        O.check_owner_choice(owners, owner_id)
    today = today_utc()
    check_acquisition(values, today)
    R.check_parent(assets, None, values["parent_id"])
    R.check_holder_fits(values["parent_id"], values["held_by_membership_id"])
    await R.check_new_holder(db, team.id, values["held_by_membership_id"])
    # The note goes on the initial event only, never into team_assets.held_note (STALE.md).
    held_note = values.pop("held_note")
    if values["held_by_membership_id"] is None:
        values["held_since"] = held_note = None
    if locations is None:
        locations = await LOC.team_locations(db, team.id)
    LOC.check_asset_location(locations, values["usual_location_id"])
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
    # Only an import's provenance belongs on a non-member assignment.
    note = source_note or (held_note if to.kind == "member" else None)
    await C.apply(db, team.id, user, assets, {}, item, "initial", to, happened_at=happened, note=note)
    R.touch_kits(assets, item, user.id, stamp)
    record_team_history(db, team.id, "asset.added", user, details=_about(item))
    if owner_id is not None:
        # Its first ownership row. A new item stays at version 1, as it always did.
        await O.record(db, team.id, user, assets, owners, item,
                       {"kind": "acquired", "to_owner_id": owner_id, "happened_on": values["acquired_on"]},
                       today=today, touch=False)
        record_team_history(db, team.id, "asset.ownership_acquired", user,
                            details=_about(item, owner=owners[owner_id].name))
    return item


async def change_asset(db, team, assets, item, data: S.TeamAssetUpdate, user):
    """Apply a field edit, leaving custody and ownership changes to their own routes."""
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    for field in CUSTODY_FIELDS:
        if field in values:
            raise HTTPException(400, CUSTODY_FIELDS[field])
    check_version(item, data.version)
    if item.archived_at is not None:
        raise HTTPException(400, "This item is retired. Restore it before changing it.")
    after = {field: values.get(field, getattr(item, field)) for field in O.ACQUISITION_FIELDS}
    if any(field in values for field in O.ACQUISITION_FIELDS):
        check_acquisition(after, today_utc())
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
