"""The rules an equipment change must keep (TEAM-ASSETS-CUSTODY.md 5.13,
"Kit Contents and Readiness"; hub section 6.1 on containment).

Every check runs under the team's write lock (teams/locks.py), so two
editors cannot each pass the cycle check and together make a loop.

- An item is inside at most one kit, of the same team, that is a kit
  (category "kit") and is not retired. No item is inside itself, directly
  or through nested kits.
- An item inside a kit has no holder of its own: it is held with the kit.
  The server refuses a holder on it rather than clearing one quietly.
- A kit that still has items inside is not retired and does not stop being
  a kit; its contents are moved first. Retiring a kit never retires them.
"""
from fastapi import HTTPException
from sqlalchemy import select

from app.models import TeamAsset, TeamMembership
from app.teams.constants import ASSET_KIT_CATEGORY, TEAMMATE_STAGES


async def team_assets(db, team_id) -> dict[int, TeamAsset]:
    """Every asset of the team, retired included, by id. Teams register tens
    or hundreds of items, so the whole register is read at once."""
    rows = (await db.scalars(select(TeamAsset).where(TeamAsset.team_id == team_id))).all()
    return {row.id: row for row in rows}


def live_contents(assets: dict[int, TeamAsset], asset_id: int) -> list[TeamAsset]:
    """The items directly inside this one that are not retired."""
    return [a for a in assets.values() if a.parent_id == asset_id and a.archived_at is None]


def outermost(assets: dict[int, TeamAsset], asset: TeamAsset) -> TeamAsset:
    """The kit at the top of the chain this item sits in (itself when loose).
    Stops on a cycle or a missing parent rather than looping."""
    seen = {asset.id}
    current = asset
    while current.parent_id is not None and current.parent_id in assets and current.parent_id not in seen:
        current = assets[current.parent_id]
        seen.add(current.id)
    return current


def touch_kits(assets: dict[int, TeamAsset], asset: TeamAsset, user_id, at):
    """Raise the version of every kit an item sits in, when the item is
    registered into it, retired or restored: the kit's contents changed, as
    when a handoff moves an item in or out (custody.apply). M3A-G attack: a
    component restored inside a checked-out kit left the kit's version alone,
    so a return form read before the restore went through and recorded the
    component missing, last confirmed with a holder who never had it."""
    seen = {asset.id}
    current = asset
    while current.parent_id is not None and current.parent_id in assets and current.parent_id not in seen:
        current = assets[current.parent_id]
        seen.add(current.id)
        current.version += 1
        current.updated_at = at
        current.updated_by_id = user_id


def check_parent(assets: dict[int, TeamAsset], asset_id: int | None, parent_id: int | None):
    """Refuse a parent that is another team's (or missing), not a kit,
    retired, the item itself, or inside the item."""
    if parent_id is None:
        return
    parent = assets.get(parent_id)
    if parent is None:
        # Another team's id looks the same as a missing one.
        raise HTTPException(400, "Choose a kit from this team's equipment.")
    if parent_id == asset_id:
        raise HTTPException(400, "An item cannot be inside itself.")
    if parent.category != ASSET_KIT_CATEGORY:
        raise HTTPException(400, "Only a kit or case can hold other items.")
    if parent.archived_at is not None:
        raise HTTPException(400, f"{parent.name} is retired. Choose a kit that is in use.")
    if asset_id is None:
        return
    seen = set()
    current = parent
    while current is not None and current.id not in seen:
        if current.id == asset_id:
            raise HTTPException(400, f"{parent.name} is inside this item, so this item cannot go inside it.")
        seen.add(current.id)
        current = assets.get(current.parent_id) if current.parent_id is not None else None


def check_holder_fits(parent_id, held_by_membership_id):
    if parent_id is not None and held_by_membership_id is not None:
        raise HTTPException(400, "An item inside a kit is held with the kit. Clear its holder or take it out of the kit.")


async def check_new_holder(db, team_id, membership_id):
    """A newly recorded holder is a teammate of this team. A holder already
    on the item may stay after they leave the team (the record keeps who has
    it until someone records otherwise), so only a change is checked."""
    if membership_id is None:
        return
    stage = await db.scalar(select(TeamMembership.stage).where(
        TeamMembership.id == membership_id, TeamMembership.team_id == team_id))
    check_holder_stage(stage)


def check_holder_stage(stage):
    """Also used by previews, which load the team's stages together."""
    if stage is None:
        raise HTTPException(400, "Choose a member of this team as the holder.")
    if stage not in TEAMMATE_STAGES:
        raise HTTPException(400, "Choose a trainee, active member or reserve as the holder.")


def check_still_a_kit(assets, asset, new_category):
    if asset.category == ASSET_KIT_CATEGORY and new_category != ASSET_KIT_CATEGORY and live_contents(assets, asset.id):
        raise HTTPException(400, "This kit still has items inside. Move them out before changing its category.")


def check_retire(assets, asset):
    count = len(live_contents(assets, asset.id))
    if count:
        noun = "item" if count == 1 else "items"
        raise HTTPException(400, f"{asset.name} still has {count} {noun} inside. Move or retire them first.")


def check_restore(assets, asset):
    parent = assets.get(asset.parent_id) if asset.parent_id is not None else None
    if parent is not None and parent.archived_at is not None:
        raise HTTPException(400, f"This item is inside {parent.name}, which is retired. Restore {parent.name} first.")
