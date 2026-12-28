"""Deleting a team (roadmap M1-7): a team someone tried out, or wants to start over.

Asking archives the team and sets Team.delete_after, GRACE from then. Until
that date an administrator can restore it, and it is an archived team in every
other way: read by its members, changed by nobody, hidden from everyone else.
The daily job (teams/retention.py) then removes it.

What goes is read from the models' foreign keys, by services/net_purge.py, so
a table added to Teams later goes too. What stays:
- Its nets and schedules, unlinked. One that is Team only stays closed to
  outsiders with no team (services/team_nets.py), so a purge opens nothing.
- A net's own coverage sites, without the team location they were matched to.
- Accounts, and the site's activity log.
Uploaded files are removed after the commit. Backups keep what they hold.

Restoring a backup taken inside the grace period also restores delete_after,
so the job removes the team again once that date is past.
"""
import shutil
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select

from app.audit import record_event
from app.models import Incident, IncidentAfterAction, IncidentAfterActionFile, Team
from app.services.net_purge import delete_table_rows
from app.teams import library
from app.teams.locks import lock_team

GRACE = timedelta(days=30)
NOTICES_PER_DAY = 3
NAME_MISMATCH = "The name doesn't match. Type the team's name as it's shown."


def check_typed_name(team, typed):
    """Runs of spaces don't count, since a browser shows them as one."""
    if " ".join(typed.split()) != " ".join(team.name.split()):
        raise HTTPException(422, NAME_MISMATCH)


def file_folders(team_id):
    """Every folder of a team's uploads. Read when called, so a test's folders apply."""
    return [root / str(int(team_id)) for root in (
        library.LIBRARY_DIR, library.CERTIFICATE_DIR, library.MAINTENANCE_DOCUMENT_DIR,
        library.OWNERSHIP_DOCUMENT_DIR, library.ACTIVITY_FILE_DIR, library.AFTER_ACTION_DIR)]


async def purge_due_teams(db, now=None):
    """Remove every team whose date has passed. Returns their ids. Each team is
    its own transaction, so one that fails doesn't hold back the others."""
    from app.logger import logger

    now = now or datetime.now(timezone.utc)
    due = (Team.delete_after.is_not(None), Team.delete_after <= now, Team.archived_at.is_not(None))
    gone = []
    for team_id in (await db.scalars(select(Team.id).where(*due).order_by(Team.id))).all():
        try:
            # Asked again under the lock: an administrator may have just restored it.
            if await lock_team(db, team_id) is None or (
                    name := await db.scalar(select(Team.name).where(Team.id == team_id, *due))) is None:
                await db.rollback()
                continue
            record_event(db, "team.deleted", None, target_type="team", target_id=team_id, target_label=name)
            # A section's incidents also own rows with files in county teams' folders.
            attachments = [library.file_path(owner, stored, library.AFTER_ACTION_DIR)
                           for owner, stored in await db.execute(select(
                               IncidentAfterAction.team_id, IncidentAfterActionFile.stored_name)
                               .join(IncidentAfterActionFile).join(Incident).where(
                               Incident.team_id == team_id, IncidentAfterAction.team_id != team_id))]
            await delete_table_rows(db, Team.__table__, {team_id})
            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.error("TEAMS", f"Could not delete team {team_id}: {type(exc).__name__}")
            continue
        for path in attachments:
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                logger.error("TEAMS", f"Could not remove {path}: {exc}")
        for folder in file_folders(team_id):
            try:
                if folder.is_dir():
                    shutil.rmtree(folder)
            except OSError as exc:
                logger.error("TEAMS", f"Could not remove {folder}: {exc}")
        gone.append(team_id)
    return gone
