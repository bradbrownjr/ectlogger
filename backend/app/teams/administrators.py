"""Keep at least one live team administrator."""
from fastapi import HTTPException
from sqlalchemy import select

from app.models import TeamGrant, TeamMemberProfile, TeamMembership, User
from app.teams.constants import GRANT_TEAM_ADMIN, TEAMMATE_STAGES


def _live(column, team_id):
    return (
        select(column)
        .join(TeamMembership, TeamMembership.id == TeamGrant.membership_id)
        .join(User, User.id == TeamMembership.user_id)
        .where(TeamMembership.team_id == team_id, TeamMembership.stage.in_(TEAMMATE_STAGES),
               TeamGrant.kind == GRANT_TEAM_ADMIN, TeamGrant.unit_id.is_(None), TeamGrant.revoked_at.is_(None),
               User.is_active.is_(True))
    )


async def live_administrators(db, team_id):
    """The membership ids of everyone who can administer the team now."""
    return set(await db.scalars(_live(TeamGrant.membership_id, team_id)))


async def require_administrator(db, team_id, *, excluding_grant=None, excluding_member=None):
    """Check after the caller has locked the team row.

    Only a grant someone can use counts: on a teammate record linked to an
    active account (a ban also clears is_active). A grant left on a record
    with no account, or a disabled account's, administers nothing.
    """
    query = _live(TeamGrant.id, team_id)
    if excluding_grant is not None:
        query = query.where(TeamGrant.id != excluding_grant)
    if excluding_member is not None:
        query = query.where(TeamMembership.id != excluding_member)
    if await db.scalar(query.limit(1)) is None:
        raise HTTPException(409, "A team needs at least one administrator.")


async def administrator_addresses(db, team_id):
    """Yield where each active administrator's notices go, with their
    unsubscribe token: their team address when the account signs in with it
    too, else their sign-in address. Staff can edit a team address, and the
    account never confirmed one it doesn't sign in with, so a notice sent
    there could be read by somebody else."""
    from app.services.account_email import account_addresses
    from app.utils import normalize_email
    administrators = (await db.execute(
        select(User, TeamMemberProfile).distinct().join(TeamMembership, TeamMembership.user_id == User.id)
        .join(TeamGrant, TeamGrant.membership_id == TeamMembership.id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team_id, TeamMembership.stage.in_(TEAMMATE_STAGES),
               TeamGrant.kind == GRANT_TEAM_ADMIN, TeamGrant.unit_id.is_(None),
               TeamGrant.revoked_at.is_(None), User.is_active.is_(True))
    )).all()
    for admin, profile in administrators:
        own = {normalize_email(a) for a in await account_addresses(db, admin)}
        team_address = profile.email if profile and profile.email_mode == "own" else None
        address = team_address if team_address and normalize_email(team_address) in own else admin.email
        if address:
            yield address, admin.unsubscribe_token
