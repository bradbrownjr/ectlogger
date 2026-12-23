"""What a member holds on a team, and handing it to a teammate
(TEAM-ACTIVATION-CALLOUTS.md 5.18: responsibility belongs to the team, not to
one person's account).

Library items and open actions move together in one save, with one history
row that names each. Permissions, activities and equipment are listed and
never moved: a permission is given on the Permissions page, an activity is
handed over on its own page, and equipment changes hands with a custody
record.

The person may have left already. What they hold stays theirs until someone
moves it, so the list reads the same before and after.
"""
from typing import List

from fastapi import HTTPException
from sqlalchemy import or_, select

from app import schemas as S
from app.models import TeamAsset, TeamGrant, TeamLibraryItem, TeamMembership, TeamOpenAction, TeamTagBoard, TeamUnit
from app.teams import open_actions
from app.teams.library_versions import now

CHANGED = "What this person holds has changed. Reload to see the list as it is now."


async def _library(db, member) -> List[TeamLibraryItem]:
    return (await db.scalars(select(TeamLibraryItem).where(
        TeamLibraryItem.team_id == member.team_id,
        or_(TeamLibraryItem.owner_membership_id == member.id, TeamLibraryItem.deputy_membership_id == member.id))
        .order_by(TeamLibraryItem.title, TeamLibraryItem.id))).all()


async def _actions(db, member) -> List[TeamOpenAction]:
    return (await db.scalars(select(TeamOpenAction).where(
        TeamOpenAction.team_id == member.team_id, TeamOpenAction.holder_membership_id == member.id,
        TeamOpenAction.closed_at.is_(None)).order_by(TeamOpenAction.due_on.is_(None), TeamOpenAction.due_on,
                                                     TeamOpenAction.id))).all()


def _roles(item, membership_id) -> List[str]:
    return [role for role in ("owner", "deputy") if getattr(item, f"{role}_membership_id") == membership_id]


async def holdings(db, member) -> S.TeamMemberHoldings:
    """Everything the member holds. Equipment names a kit once, not its contents."""
    everyone = await open_actions.people_of(db, member.team_id, [member.id])
    me = everyone[member.id]
    activities = [] if member.user_id is None else (await db.execute(
        select(TeamTagBoard.id, TeamTagBoard.name).where(
            TeamTagBoard.team_id == member.team_id, TeamTagBoard.keeper_id == member.user_id,
            TeamTagBoard.closed_at.is_(None)).order_by(TeamTagBoard.id))).all()
    equipment = (await db.execute(select(TeamAsset.id, TeamAsset.name).where(
        TeamAsset.team_id == member.team_id, TeamAsset.held_by_membership_id == member.id,
        TeamAsset.archived_at.is_(None)).order_by(TeamAsset.name, TeamAsset.id))).all()
    grants = (await db.execute(select(TeamGrant.kind, TeamUnit.name).outerjoin(TeamUnit, TeamUnit.id == TeamGrant.unit_id)
                               .where(TeamGrant.membership_id == member.id, TeamGrant.revoked_at.is_(None))
                               .order_by(TeamGrant.id))).all()
    return S.TeamMemberHoldings(
        member=S.TeamLibraryPerson(membership_id=me.membership_id, name=me.name, callsign=me.callsign),
        library=[S.HeldLibraryItem(item_id=item.id, title=item.title, kind=item.kind, status=item.status, role=role)
                 for item in await _library(db, member) for role in _roles(item, member.id)],
        actions=[S.HeldAction(id=row.id, what=row.what, due_on=row.due_on) for row in await _actions(db, member)],
        activities=[S.TeamIdentity(id=key, name=name) for key, name in activities],
        equipment=[S.TeamAssetRef(id=key, name=name) for key, name in equipment],
        permissions=[S.HeldPermission(kind=kind, unit=unit) for kind, unit in grants],
        people=[p for p in await open_actions.teammates(db, member.team_id) if p.membership_id != member.id])


async def hand_over(db, member, to_membership_id, library, actions, user) -> dict:
    """Move the listed library items and open actions, and nothing else.
    Returns the history details. The caller holds the team's write lock.

    Someone who already has the other role on an item keeps one: as its owner
    when either was, since an owner who is their own deputy covers nothing."""
    to = await db.get(TeamMembership, to_membership_id)
    if to is None or to.team_id != member.team_id or to.id == member.id or to.stage not in open_actions.TEAMMATE_STAGES:
        raise HTTPException(400, open_actions.PEOPLE)
    items, rows = await _library(db, member), await _actions(db, member)
    held = {(item.id, role) for item in items for role in _roles(item, member.id)}
    if held != {(line.item_id, line.role) for line in library} or {row.id for row in rows} != set(actions):
        raise HTTPException(409, CHANGED)
    if not items and not rows:
        raise HTTPException(400, "This person has no library items or open actions to hand over.")
    moved = [{"title": item.title, "role": role} for item in items for role in _roles(item, member.id)]
    for item in items:
        for role in _roles(item, member.id):
            setattr(item, f"{role}_membership_id", to.id)
        if item.owner_membership_id == to.id and item.deputy_membership_id == to.id:
            item.deputy_membership_id = None
        item.version += 1
        item.updated_at, item.updated_by_id = now(), user.id
    for row in rows:
        row.holder_membership_id = to.id
        row.version += 1
    receiver = (await open_actions.people_of(db, member.team_id, [to.id]))[to.id]
    return {"to_membership_id": to.id, "to": receiver.callsign or receiver.name, "count": len(items) + len(rows),
            "library": moved, "actions": [row.what for row in rows]}
