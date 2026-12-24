"""A new administrator for a team whose own can't act: hospitalized, a silent
key, or not answering (Brad, 2026-12-23).

A teammate names somebody on the team and says why. The team's administrators
have WAIT to answer; any of them can approve or decline. After that, or sooner
with a reason, a site administrator in admin mode can approve it. Approving
only gives the team_admin permission: nobody loses anything, so an
administrator who recovers finds the team as they left it.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import schemas as S
from app.models import TeamAdminRequest, TeamGrant, TeamMembership, User
from app.teams import access as A
from app.teams.administrators import live_administrators
from app.teams.constants import GRANT_TEAM_ADMIN, TEAMMATE_STAGES
from app.teams.open_actions import people_of

WAIT = timedelta(days=7)
# After a no, the same person waits this long to ask again. Anyone else may ask.
ASK_AGAIN = timedelta(days=7)
# Each request emails every administrator, and withdrawing one lets another be sent.
REQUESTS_PER_DAY = 3


async def pending(db, team_id):
    return await db.scalar(select(TeamAdminRequest).where(
        TeamAdminRequest.team_id == team_id, TeamAdminRequest.status == "pending").limit(1))


async def candidates(db, team_id):
    """Teammates with a working account who aren't administrators, by name."""
    admins = await live_administrators(db, team_id)
    ids = set(await db.scalars(
        select(TeamMembership.id).join(User, User.id == TeamMembership.user_id)
        .where(TeamMembership.team_id == team_id, TeamMembership.stage.in_(TEAMMATE_STAGES), User.is_active)))
    people = (await people_of(db, team_id, ids - admins)).values()
    return [S.TeamLibraryPerson(membership_id=p.membership_id, name=p.name, callsign=p.callsign)
            for p in sorted(people, key=lambda p: ((p.name or p.callsign or "").casefold(), p.membership_id))]


async def waits_until(db, row):
    """None when no administrator is left to wait for."""
    return row.requested_at + WAIT if await live_administrators(db, row.team_id) else None


async def response(db, access, team, row):
    until, now = await waits_until(db, row), datetime.now(timezone.utc)
    person = (await people_of(db, team.id, {row.membership_id}))[row.membership_id]
    decide = A.may_decide_admin_request(access)
    return S.AdminRequestResponse(
        id=row.id, team_id=team.id, team_name=team.name, reason=row.reason, version=row.version,
        person=S.TeamLibraryPerson(membership_id=person.membership_id, name=person.name, callsign=person.callsign),
        requested_at=row.requested_at, requested_by=row.requested_by_label, waits_until=until,
        may_approve=decide, may_decline=decide, needs_early_reason=not access.is_team_admin and until is not None and now < until,
        may_withdraw=row.requested_by_id is not None and row.requested_by_id == access.user_id)


def decide(row, status, user, label):
    row.status, row.version = status, row.version + 1
    row.decided_at, row.decided_by_id, row.decided_by_label = datetime.now(timezone.utc), user.id, label


async def close_when_given(db, team_id, membership_id, user, label):
    """The permission was given the ordinary way, so a request for it is answered."""
    row = await pending(db, team_id)
    if row is not None and row.membership_id == membership_id:
        decide(row, "approved", user, label)


def new_grant(membership_id, user):
    return TeamGrant(membership_id=membership_id, kind=GRANT_TEAM_ADMIN, granted_at=datetime.now(timezone.utc),
                     granted_by_id=user.id)
