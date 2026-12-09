"""How team writes serialize: every write takes its team's row lock first,
then reads permissions and state. Shared by the Teams routers
(routers/teams_core.py::_team_for) and the daily retention job
(teams/retention.py), so a job and a manager never act on the same team at
once from two different snapshots."""
from sqlalchemy import select, update

from app.models import Team


async def begin_team_write(db):
    """MySQL's first plain read fixes the transaction snapshot. End the
    earlier snapshot (authentication, or the previous team's work) before
    the team lock and the reads that follow it."""
    if db.get_bind().dialect.name == "mysql":
        await db.commit()


async def load_team(db, team_id, *, lock=False, kind=None):
    """The Team row, or None. With lock, the team's write lock is held until
    the transaction ends."""
    scope = [Team.id == team_id]
    if kind is not None:
        scope.append(Team.kind == kind)
    statement = select(Team).where(*scope)
    if lock:
        # SQLite has no SELECT FOR UPDATE, so take its write lock without
        # changing the row.
        if db.get_bind().dialect.name == "sqlite":
            await db.execute(update(Team).where(*scope).values(id=Team.id))
        else:
            statement = statement.with_for_update()
        statement = statement.execution_options(populate_existing=True)
    return await db.scalar(statement)


async def lock_team(db, team_id):
    """Start a team write: a fresh snapshot, then the team's lock. Returns
    the Team, or None when it no longer exists."""
    await begin_team_write(db)
    return await load_team(db, team_id, lock=True)
