"""Creating a team. The one place a team comes into being, because a team
must start with its whole policy register (5.20) and a team administrator,
or it has undisclosed defaults and nobody who can change them."""
import json
from datetime import datetime, timezone
from typing import Iterable, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Team
from app.teams.constants import GRANT_TEAM_ADMIN, PROGRAMS, TEAM_KINDS
from app.teams.policy import seed_policy_settings


async def create_team(
    db: AsyncSession,
    creator,
    *,
    name: str,
    kind: str = "team",
    description: Optional[str] = None,
    country: Optional[str] = None,
    region: Optional[str] = None,
    programs: Iterable[str] = (),
):
    """Add a team, its policy register, and the creator as an active member
    holding the team administrator grant. Does not commit, so the caller's
    activity-log entry lands in the same transaction. Returns the Team."""
    from app.teams.history import record_team_history
    from app.models import Team, TeamGrant, TeamMemberProfile, TeamMembership

    if kind not in TEAM_KINDS:
        raise ValueError(f"Unknown team kind: {kind}")
    programs = list(dict.fromkeys(programs))
    unknown = [p for p in programs if p not in PROGRAMS]
    if unknown:
        raise ValueError(f"Unknown programs: {', '.join(unknown)}")

    now = datetime.now(timezone.utc)
    team = Team(name=name.strip(), kind=kind, description=description, country=country, region=region,
                programs=json.dumps(programs), discoverable=False, created_by_id=creator.id, created_at=now)
    db.add(team)
    await db.flush()
    db.add_all(seed_policy_settings(team.id))

    membership = TeamMembership(team_id=team.id, user_id=creator.id, stage="active", stage_changed_at=now,
                                joined_on=now.date(), created_by_id=creator.id, created_at=now)
    db.add(membership)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=membership.id))
    db.add(TeamGrant(membership_id=membership.id, kind=GRANT_TEAM_ADMIN, granted_at=now, granted_by_id=creator.id))
    record_team_history(db, team.id, "team.created", creator, membership)
    return team


async def load_team(db, team_id, *, lock=False, kind=None):
    scope = [Team.id == team_id]
    if kind is not None:
        scope.append(Team.kind == kind)
    statement = select(Team).where(*scope)
    if lock:
        # Serialize team writes before checking grants or state. SQLite has no
        # SELECT FOR UPDATE, so take its write lock without changing the row.
        if db.get_bind().dialect.name == "sqlite":
            await db.execute(update(Team).where(*scope).values(id=Team.id))
        else:
            statement = statement.with_for_update()
        statement = statement.execution_options(populate_existing=True)
    return await db.scalar(statement)
