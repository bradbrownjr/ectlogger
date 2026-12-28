"""What a team keeps about an activity afterward: its notes, an after-action
report and attached files (Brad, 2026-12-23). Every teammate may read them, so
whoever wasn't there can catch up. What was written about a person stays on
their own visit (access.may_see_tag_notes).

The original three questions come from FEMA's After-Action Report/Improvement Plan:
strengths, areas for improvement, and corrective actions. Massachusetts' copy:
https://www.mass.gov/doc/template-after-action-report-and-improvement-plan-aarip/download

All writes run under the team lock in teams_core._team_for. The caller commits.
"""
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select

from app.models import TeamActivityFile, TeamAppointment, TeamMembership, TeamPlannedActivity, User
from app.teams import access as A
from app.teams import library as L
from app.teams.history import record_team_history
from app.teams.members import _is_current, now

DENIED = "You do not have permission to do that."
REPORT_TEXT = ("went_well", "to_improve", "not_met_reason", "other")
REPORT_FIELDS = (*REPORT_TEXT, "follow_up")
REPORT_HEADER = ("written_on", "completed_by", "position", "objectives")
CHANGED = "Somebody else saved a change while you were writing. Copy your text, close this and open it again."
UPLOAD_REFUSED = "Upload a PDF, office document, text file or image."


# ========== READS ==========

async def report_defaults(db, team_id, timezone, user_ids):
    """One lookup for all viewers of a live board. Never use a sign-in address."""
    today = now().astimezone(ZoneInfo(timezone)).date()
    rows = await db.execute(select(User.id, User.name, User.callsign, User.gmrs_callsign, TeamAppointment)
                            .outerjoin(TeamMembership, (TeamMembership.user_id == User.id) & (TeamMembership.team_id == team_id))
                            .outerjoin(TeamAppointment, TeamAppointment.membership_id == TeamMembership.id)
                            .where(User.id.in_(user_ids)).order_by(TeamAppointment.id))
    defaults, titles = {}, {}
    for uid, name, sign, gmrs, appointment in rows:
        label = ", ".join(dict.fromkeys(filter(None, (name, sign or gmrs))))
        current = titles.setdefault(uid, [])
        if appointment and _is_current(appointment, today) and appointment.title not in current:
            current.append(appointment.title)
        defaults[uid] = dict(written_on=today, completed_by=label[:200] or None,
                             position=", ".join(current)[:200] or None)
    return defaults


async def sections_with_files(db, board_ids):
    """{(board id, section)} that hold a file."""
    return set((await db.execute(select(TeamActivityFile.board_id, TeamActivityFile.section).where(
        TeamActivityFile.board_id.in_(board_ids)).distinct())).tuples())


def summary(access, board, with_files):
    """What the list says: whether there is anything to read."""
    if not A.may_read_activity_record(access, board):
        return {}
    return dict(has_notes=bool(board.notes) or (board.id, "notes") in with_files,
                has_report=any(getattr(board, field) for field in REPORT_FIELDS) or (board.id, "after_action") in with_files)


async def full(db, access, board, labels):
    """The text and the files. labels: tag_boards._labels."""
    if not A.may_read_activity_record(access, board):
        return {}
    rows = (await db.scalars(select(TeamActivityFile).where(
        TeamActivityFile.board_id == board.id).order_by(TeamActivityFile.id))).all()
    names = await labels(db, {row.added_by_id for row in rows})
    zone = ZoneInfo(access.team_timezone)
    return dict(
        notes=board.notes, notes_version=board.notes_version, report_version=board.report_version,
        **{field: getattr(board, field) for field in (*REPORT_HEADER, *REPORT_FIELDS)},
        files=[dict(id=row.id, section=row.section, file_name=row.file_name, size=row.size,
                    added_by=names.get(row.added_by_id), added_at=row.added_at.astimezone(zone)) for row in rows],
        agenda=await db.scalar(select(TeamPlannedActivity.details).where(
            TeamPlannedActivity.board_id == board.id).limit(1)))


async def get_file(db, access, board, file_id):
    if not A.may_read_activity_record(access, board):
        raise HTTPException(403, DENIED)
    row = await db.get(TeamActivityFile, file_id)
    if row is None or row.board_id != board.id:
        raise HTTPException(404, "File not found.")
    return row


# ========== WRITES ==========

def _check(access, board):
    if not A.may_write_activity_record(access, board):
        raise HTTPException(403, DENIED)


async def save_notes(db, access, board, user, data):
    _check(access, board)
    if data.version != board.notes_version:
        raise HTTPException(409, CHANGED)
    board.notes = data.notes or None
    board.notes_version += 1
    record_team_history(db, board.team_id, "team.activity_notes_saved", user, details={"board_id": board.id})
    await db.flush()


async def save_report(db, access, board, user, data):
    _check(access, board)
    if data.version != board.report_version:
        raise HTTPException(409, CHANGED)
    # An older tab replaces the original three texts and knows nothing about the rest.
    for field in (*REPORT_HEADER, *REPORT_FIELDS):
        if field in data.model_fields_set or field in ("went_well", "to_improve", "follow_up"):
            setattr(board, field, getattr(data, field) or None)
    board.report_version += 1
    record_team_history(db, board.team_id, "team.after_action_saved", user, details={"board_id": board.id})
    await db.flush()


async def add_file(db, access, board, user, section, upload):
    """Returns the PendingFile. The caller keeps it once the row is committed."""
    _check(access, board)
    name = L.clean_file_name(upload.filename)
    content = await L.read_upload(upload)
    ext, content_type = L.check_upload(name, content, refused=UPLOAD_REFUSED)
    await L.check_file_count(db, TeamActivityFile.board_id, board.id, "single activity")
    pending = await L.store_file(db, board.team_id, ext, content, L.ACTIVITY_FILE_DIR)
    try:
        db.add(TeamActivityFile(
            board_id=board.id, section=section, stored_name=pending.stored_name, file_name=name,
            content_type=content_type, size=pending.size, sha256=pending.sha256, added_by_id=user.id, added_at=now()))
        record_team_history(db, board.team_id, "team.activity_file_added", user, details={
            "board_id": board.id, "section": section})
        await db.flush()
    except BaseException:
        pending.discard()
        raise
    return pending


async def remove_file(db, access, board, user, file_id):
    """Returns the path to unlink once the row is committed as gone."""
    _check(access, board)
    row = await get_file(db, access, board, file_id)
    path = L.file_path(board.team_id, row.stored_name, L.ACTIVITY_FILE_DIR)
    record_team_history(db, board.team_id, "team.activity_file_removed", user, details={
        "board_id": board.id, "section": row.section})
    await db.delete(row)
    await db.flush()
    return path
