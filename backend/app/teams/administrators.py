"""Keep at least one live team administrator."""
from fastapi import HTTPException
from sqlalchemy import select

from app.models import TeamGrant, TeamMemberProfile, TeamMembership, User
from app.teams.constants import GRANT_TEAM_ADMIN, TEAMMATE_STAGES


async def require_administrator(db, team_id, *, excluding_grant=None, excluding_member=None):
    """Check after the caller has locked the team row.

    Only a grant someone can use counts: on a teammate record linked to an
    active account (a ban also clears is_active). A grant left on a record
    with no account, or a disabled account's, administers nothing.
    """
    query = (
        select(TeamGrant.id)
        .join(TeamMembership, TeamMembership.id == TeamGrant.membership_id)
        .join(User, User.id == TeamMembership.user_id)
        .where(TeamMembership.team_id == team_id, TeamMembership.stage.in_(TEAMMATE_STAGES),
               TeamGrant.kind == GRANT_TEAM_ADMIN, TeamGrant.unit_id.is_(None), TeamGrant.revoked_at.is_(None),
               User.is_active.is_(True))
    )
    if excluding_grant is not None:
        query = query.where(TeamGrant.id != excluding_grant)
    if excluding_member is not None:
        query = query.where(TeamMembership.id != excluding_member)
    if await db.scalar(query.limit(1)) is None:
        raise HTTPException(409, "A team needs at least one administrator.")


async def administrator_addresses(db, team_id):
    """Yield the team contact address and unsubscribe token of each active administrator."""
    administrators = (await db.execute(
        select(User, TeamMemberProfile).distinct().join(TeamMembership, TeamMembership.user_id == User.id)
        .join(TeamGrant, TeamGrant.membership_id == TeamMembership.id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team_id, TeamMembership.stage.in_(TEAMMATE_STAGES),
               TeamGrant.kind == GRANT_TEAM_ADMIN, TeamGrant.unit_id.is_(None),
               TeamGrant.revoked_at.is_(None), User.is_active.is_(True))
    )).all()
    for admin, profile in administrators:
        address = profile.email if profile and profile.email_mode == "own" else admin.email
        if address:
            yield address, admin.unsubscribe_token
