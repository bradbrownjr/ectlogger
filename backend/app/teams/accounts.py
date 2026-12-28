"""Keeping team records right when an account is deleted or merged.

Account ids are reused after a delete (no AUTOINCREMENT; see
DEVELOPMENT.md "Merging accounts"), and SQLite here enforces no foreign key.
A membership or application left pointing at a deleted account's id would
be inherited, roster access included, by the next account given that id.
So routers/users.py::delete_user calls unlink_deleted_account first: each
record stays on the roster as a record with no account, with the person's
name and callsigns copied onto the team profile so it still reads right,
and every other team column naming the account (who gave a permission,
confirmed a record, decided a request...) is cleared.

The account merge (services/account_merge.py) moves every users.id column
by its foreign key. When both accounts are on the same team, the unique
rule on team_memberships would delete the second account's membership,
and SQLite would leave its profile, grants and history behind with no
parent. unlink_duplicate_memberships runs first and unlinks it instead,
so the team's staff see two records and can tell which to keep.

Grants follow the account, never the record: both paths detach through
_detach_account, which revokes the record's live grants in the same
transaction. In a merge the person keeps what they could do: _keep_grants
first gives the kept record each of them, or merging a team's only
administrator would leave the team with none. A roster manager can later
link another account to the record (invite, claim, application), and that
account must not inherit them.
"""
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.teams.constants import TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.invites import decide_claim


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


async def _detach_account(db: AsyncSession, membership, user, actor) -> None:
    """Unlink `user` from `membership`, keeping the record, and revoke the
    record's live grants. The caller writes the history row saying why. No
    last-administrator check: a grant on a record with no account
    administers nothing (administrators.require_administrator does not count
    it either)."""
    from app.models import TeamGrant
    await _keep_identity(db, membership, user)
    membership.user_id = None
    # The actor may be the account going away; never leave its id behind.
    revoked_by = actor.id if actor is not None and actor.id != user.id else None
    grants = (await db.execute(select(TeamGrant).where(
        TeamGrant.membership_id == membership.id, TeamGrant.revoked_at.is_(None)).order_by(TeamGrant.id)
    )).scalars().all()
    for grant in grants:
        grant.version += 1
        grant.revoked_at = datetime.now(timezone.utc)
        grant.revoked_by_id = revoked_by
        # Same action and details as a revoke by hand (routers/teams_core.py::revoke_grant), plus why.
        record_team_history(db, membership.team_id, "team.grant_revoked", actor, membership, {
            "grant_id": grant.id, "membership_id": membership.id, "kind": grant.kind, "unit_id": grant.unit_id,
            "how": "account_detached",
        })


async def unlink_deleted_account(db: AsyncSession, user, actor=None) -> None:
    """Before an account is deleted: unlink its memberships (kept as records
    with no account) and its applications, and close its held roster claims."""
    from app.models import TeamApplication, TeamMemberInvite, TeamMembership, User
    # A concurrent claim must finish before we find the records to unlink or decline.
    await db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    held = await db.execute(select(TeamMemberInvite, TeamMembership)
                            .join(TeamMembership, TeamMembership.id == TeamMemberInvite.membership_id)
                            .where(TeamMemberInvite.used_by_id == user.id, TeamMemberInvite.claim_status == "held")
                            .with_for_update())
    for invite, member in held:
        decide_claim(db, member, invite, "declined", actor)

    for membership in (await db.execute(
        select(TeamMembership).where(TeamMembership.user_id == user.id).with_for_update()
    )).scalars().all():
        record_team_history(db, membership.team_id, "membership.account_deleted", actor, membership,
                            {"callsign": user.callsign})
        await _detach_account(db, membership, user, actor)
    await db.execute(update(TeamApplication).where(TeamApplication.user_id == user.id).values(user_id=None))
    # Write the changes above (production never autoflushes) before the sweep,
    # so an actor id they set is cleared too when the actor is this account.
    await db.flush()
    await _clear_team_references(db, user.id)


def _team_user_columns():
    """Every nullable column of a team table that holds a users.id, found
    from the models' foreign keys (as services/account_merge.py::user_columns
    does), so a team table added later is covered with no change here."""
    from app.database import Base
    for table in Base.metadata.sorted_tables:
        # library_references is the site-wide shared library, kept by Teams.
        if table.name not in ("teams", "library_references", "incident_after_actions",
                              "incident_after_action_files") and not table.name.startswith("team_"):
            continue
        for column in table.columns:
            if column.nullable and any(fk.column.table.name == "users" for fk in column.foreign_keys):
                yield table, column


async def _clear_team_references(db: AsyncSession, user_id: int) -> None:
    """Do what each column's ON DELETE SET NULL says, which SQLite here does
    not: otherwise the next account given this id (ids are reused) would
    show as whoever gave a permission, confirmed a record, decided a
    request, and so on. Where the app shows who did something it keeps its
    own text (team_history.actor_label); elsewhere it then shows nobody."""
    for table, column in _team_user_columns():
        await db.execute(update(table).where(column == user_id).values({column.name: None}))


async def _keep_grants(db: AsyncSession, membership, kept, actor) -> None:
    """Give the merged person's kept record the live grants of the one about
    to be unlinked, except any it already has. Only between two records at a
    teammate stage: a grant works at no other (access.py), so none is
    switched on, and none is left waiting on a record where it does nothing."""
    from app.models import TeamGrant
    if membership.stage not in TEAMMATE_STAGES or kept.stage not in TEAMMATE_STAGES:
        return

    async def live(record):
        return (await db.execute(select(TeamGrant).where(
            TeamGrant.membership_id == record.id, TeamGrant.revoked_at.is_(None)).order_by(TeamGrant.id)
        )).scalars().all()

    def covers(grant):
        return grant.kind, grant.unit_id, bool(grant.include_descendants)

    held = {covers(grant) for grant in await live(kept)}
    for old in await live(membership):
        if covers(old) in held:
            continue
        held.add(covers(old))
        grant = TeamGrant(membership_id=kept.id, kind=old.kind, unit_id=old.unit_id,
                          include_descendants=old.include_descendants, granted_at=datetime.now(timezone.utc),
                          granted_by_id=old.granted_by_id)
        db.add(grant)
        await db.flush()
        # Same action and details as one given by hand (routers/teams_core.py::give_grant), plus why.
        record_team_history(db, kept.team_id, "team.grant_given", actor, kept, {
            "grant_id": grant.id, "membership_id": kept.id, "kind": grant.kind, "unit_id": grant.unit_id,
            "include_descendants": grant.include_descendants, "how": "account_merged",
        })


async def unlink_duplicate_memberships(db: AsyncSession, source, target, actor=None) -> None:
    """Before merging source into target: where both are on one team,
    unlink source's membership rather than let the merge delete it, and move
    its grants to the one kept."""
    from app.models import TeamMembership
    kept = {row.team_id: row for row in (await db.execute(
        select(TeamMembership).where(TeamMembership.user_id == target.id)
    )).scalars().all()}
    for membership in (await db.execute(
        select(TeamMembership).where(TeamMembership.user_id == source.id)
    )).scalars().all():
        if membership.team_id in kept:
            await _keep_grants(db, membership, kept[membership.team_id], actor)
            record_team_history(db, membership.team_id, "membership.unlinked_by_merge", actor, membership,
                                {"callsign": source.callsign, "kept_account_id": target.id})
            await _detach_account(db, membership, source, actor)
