"""Guided setup (TEAM-MANAGEMENT-NOTES.md 5.20): which steps a team has done
or skipped, and who its backup leader is.

Setup holds no team data. Every value is saved by the route that already
saves it (settings, titles, permissions, team details, training), with that
route's checks. What is stored here is progress only, one row per team, so two
administrators see the same steps. A team with no row has never opened Setup,
and nothing else reads the row.
"""
import json
from datetime import datetime, timezone

from sqlalchemy import or_, select

from app.models import TeamAppointment, TeamMemberProfile, TeamMembership, TeamSetup, User
from app.teams.constants import TEAMMATE_STAGES
from app.teams.people import display_callsign, display_name

# In the order Setup asks. The wording and each step's settings are in
# frontend/src/utils/teamSetup.ts.
SETUP_STEPS = ("backup_leader", "appointment", "programs", "names", "access", "training")
STEP_STATUSES = ("done", "skipped")

# The title that marks who takes over while the leader is away. It is a
# TeamAppointment like any other (dated, ended rather than deleted, and it
# confers nothing), so no table of its own. The leadership handover (5.18) and
# section meeting attendance (M1C-8) read it through backup_leader().
BACKUP_LEADER_TITLE = "Backup leader"


def is_backup_title(title: str) -> bool:
    return title.strip().casefold() == BACKUP_LEADER_TITLE.casefold()


async def backup_leader(db, team_id: int):
    """The team's current backup leader as {membership_id, appointment_id,
    name, callsign}, or None. The newest title wins, and one ended today no
    longer counts, so replacing someone takes effect at once."""
    today = datetime.now(timezone.utc).date()
    rows = (await db.execute(
        select(TeamAppointment, TeamMembership, User, TeamMemberProfile)
        .join(TeamMembership, TeamMembership.id == TeamAppointment.membership_id)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team_id, TeamMembership.stage.in_(TEAMMATE_STAGES),
               TeamAppointment.pending_since.is_(None),
               or_(TeamAppointment.starts_on.is_(None), TeamAppointment.starts_on <= today),
               or_(TeamAppointment.ends_on.is_(None), TeamAppointment.ends_on > today))
        .order_by(TeamAppointment.id.desc())
    )).all()
    for appointment, member, account, profile in rows:
        if is_backup_title(appointment.title):
            return dict(membership_id=member.id, appointment_id=appointment.id,
                        name=display_name(member, account, profile),
                        callsign=display_callsign(member, account, profile))
    return None


async def _row(db, team_id: int):
    return await db.scalar(select(TeamSetup).where(TeamSetup.team_id == team_id))


async def setup_state(db, team_id: int) -> dict:
    """{steps: [{key, status}], finished, dismissed}; status is null until the
    step is done or skipped."""
    row = await _row(db, team_id)
    steps = json.loads(row.steps) if row is not None else {}
    return dict(
        steps=[{"key": key, "status": steps.get(key)} for key in SETUP_STEPS],
        finished=row is not None and row.finished_at is not None,
        dismissed=row is not None and row.dismissed_at is not None,
    )


async def setup_unfinished(db, team_id: int) -> bool:
    """Whether the team page still offers Setup."""
    row = await _row(db, team_id)
    return row is None or (row.finished_at is None and row.dismissed_at is None)


async def _row_for_write(db, team_id: int, user) -> TeamSetup:
    """Under the team's write lock, so two first writes can't both add a row."""
    row = await _row(db, team_id)
    if row is None:
        row = TeamSetup(team_id=team_id, steps="{}")
        db.add(row)
    row.updated_at = datetime.now(timezone.utc)
    row.updated_by_id = user.id
    return row


async def mark_step(db, team_id: int, step: str, status: str, user) -> None:
    """Record a step as done or skipped. Skipping a step someone finished
    leaves it done. Setup is finished once every step has either."""
    row = await _row_for_write(db, team_id, user)
    steps = json.loads(row.steps)
    if not (status == "skipped" and steps.get(step) == "done"):
        steps[step] = status
    row.steps = json.dumps(steps)
    if row.finished_at is None and all(key in steps for key in SETUP_STEPS):
        row.finished_at = row.updated_at


async def dismiss(db, team_id: int, user) -> None:
    row = await _row_for_write(db, team_id, user)
    if row.dismissed_at is None:
        row.dismissed_at = row.updated_at
