"""Keeping team records right when an account is deleted or merged.

Account ids are reused after a delete (no AUTOINCREMENT; see
DEVELOPMENT.md "Merging accounts"), and SQLite here enforces no foreign key.
A membership or application left pointing at a deleted account's id would
be inherited, roster access included, by the next account given that id.
So routers/users.py::delete_user calls unlink_deleted_account first: each
record stays on the roster as a record with no account, with the person's
name and callsigns copied onto the team profile so it still reads right.

The account merge (services/account_merge.py) moves every users.id column
by its foreign key. When both accounts are on the same team, the unique
rule on team_memberships would delete the second account's membership,
and SQLite would leave its profile, grants and history behind with no
parent. unlink_duplicate_memberships runs first and unlinks it instead,
so the team's staff see two records and can tell which to keep.
"""
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession


async def _keep_identity(db: AsyncSession, membership, user) -> None:
    """Copy the account's name and callsigns onto the team profile, where a
    record with no account keeps them, without overwriting a team value."""
    from app.models import TeamMemberProfile
    profile = (await db.execute(
        select(TeamMemberProfile).where(TeamMemberProfile.membership_id == membership.id)
    )).scalar_one_or_none()
    if profile is None:
        profile = TeamMemberProfile(membership_id=membership.id)
        db.add(profile)
    name = (user.name or "").strip()
    if name and not (profile.first_name or profile.last_name):
        first, _, last = name.rpartition(" ")
        profile.first_name, profile.last_name = (first or last), (last if first else None)
    profile.callsign = profile.callsign or user.callsign
    profile.gmrs_callsign = profile.gmrs_callsign or user.gmrs_callsign
    if profile.email_mode == "account":
        profile.email_mode = "own"
        profile.email = profile.email or user.email


def _history(db: AsyncSession, membership, action: str, actor, details: dict) -> None:
    import json
    from app.audit import user_label
    from app.models import TeamHistory
    db.add(TeamHistory(
        team_id=membership.team_id, membership_id=membership.id, action=action,
        actor_user_id=actor.id if actor else None, actor_label=user_label(actor) if actor else None,
        details=json.dumps(details), created_at=datetime.now(timezone.utc),
    ))


async def unlink_deleted_account(db: AsyncSession, user, actor=None) -> None:
    """Before an account is deleted: unlink its memberships (kept as records
    with no account) and its applications."""
    from app.models import TeamApplication, TeamMembership
    for membership in (await db.execute(
        select(TeamMembership).where(TeamMembership.user_id == user.id)
    )).scalars().all():
        await _keep_identity(db, membership, user)
        membership.user_id = None
        _history(db, membership, "membership.account_deleted", actor, {"callsign": user.callsign})
    await db.execute(update(TeamApplication).where(TeamApplication.user_id == user.id).values(user_id=None))


async def unlink_duplicate_memberships(db: AsyncSession, source, target, actor=None) -> None:
    """Before merging source into target: where both are on one team,
    unlink source's membership rather than let the merge delete it."""
    from app.models import TeamMembership
    target_teams = set((await db.execute(
        select(TeamMembership.team_id).where(TeamMembership.user_id == target.id)
    )).scalars().all())
    for membership in (await db.execute(
        select(TeamMembership).where(TeamMembership.user_id == source.id)
    )).scalars().all():
        if membership.team_id in target_teams:
            await _keep_identity(db, membership, source)
            membership.user_id = None
            _history(db, membership, "membership.unlinked_by_merge", actor,
                     {"callsign": source.callsign, "kept_account_id": target.id})
