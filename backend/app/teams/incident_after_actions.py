"""One report per team, plus reports the section received outside the app.

The questions follow the Maine Section ARES/RACES/AUXCOM After Action Report
(221225). A sent report stays with its team. The section reads that same row.
"""
from fastapi import HTTPException
from sqlalchemy import and_, or_, select

from app.models import IncidentAfterAction as Report, IncidentAfterActionFile as File, IncidentTeam, Net, Team, TeamSectionCounty, TeamTagBoard
from app.services import section_participation as P
from app.teams import access as A, activity_records as records, incidents as I, library as L
from app.teams.county_sheets import county_teams
from app.teams.history import record_team_history
from app.teams.members import check_version, now
from app.teams.people import account_label

FIELDS = (*records.REPORT_HEADER, *records.REPORT_TEXT)
MISSING, NO_FILE = "Report not found.", "File not found."


# ========== READS ==========

def _own(team_id):
    return and_(Report.team_id == team_id, Report.on_behalf.is_(False))


def _received(section_id):
    return or_(and_(Report.team_id == section_id, Report.on_behalf.is_(True)),
               and_(Report.team_id != section_id, Report.sent_at.is_not(None), Report.on_behalf.is_(False)))


def _visible(access, incident):
    # Every caller has may_see_incidents. Filter before fetching even the file name.
    scope = _own(access.team_id)
    if A.may_read_received(access, incident):
        scope = or_(scope, _received(access.team_id))
    return and_(Report.incident_id == incident.id, scope)


def _lists(pairs, team_ids, participation, received):
    covered = {row.county_id for row in received}
    # The section may have added the county to its list after the team sent its report.
    unlisted = {row.team_id for row in received if not row.on_behalf and row.county_id is None}
    heard = {line["county_id"] for line in participation["lines"] if line["check_ins"]}
    waiting, counties = [], []
    for county, _ in pairs:
        if county is None or county.id in covered or county.team_id in unlisted:
            continue
        counties.append(dict(id=county.id, name=county.name))
        if county.team_id in team_ids or county.id in heard:
            waiting.append(dict(county_id=county.id, name=county.name))
    return waiting, counties


def _split(rows, team_id):
    own, received = None, []
    for row in rows:
        if row.team_id == team_id and not row.on_behalf:
            own = row
        else:
            received.append(row)
    return own, received


async def summary(db, incident, access, pairs, team_ids, participation):
    """The incident page already has the teams and check-ins. Skip all encrypted columns."""
    rows = (await db.execute(select(Report.team_id, Report.on_behalf, Report.sent_at, Report.county_id)
                             .where(_visible(access, incident)))).all()
    own, received = _split(rows, access.team_id)
    state = "none"
    if own:
        state = "written" if incident.team_id == access.team_id else "draft"
        if own.sent_at:
            state = "sent"
    if not A.may_read_received(access, incident):
        return dict(own=state, received=None, waiting=None)
    waiting, _ = _lists(pairs, team_ids, participation, received)
    return dict(own=state, received=len(received), waiting=len(waiting))


async def _blank(db, team, incident, access):
    defaults = await records.report_defaults(db, team.id, access.team_timezone, [access.user_id])
    blank = dict(group_name=team.name, **defaults[access.user_id])
    board = TeamTagBoard
    written = or_(*(getattr(board, field).is_not(None) for field in records.REPORT_FIELDS))
    activities = (await db.scalars(select(board).where(
        board.team_id == team.id, board.incident_id == incident.id, written).limit(2))).all()
    if len(activities) == 1 and A.may_read_activity_record(access, activities[0]):
        source = activities[0]
        blank.update(starts_from=dict(id=source.id, name=source.name))
        blank.update({field: getattr(source, field) for field in (*records.REPORT_TEXT, "objectives")})
        if source.follow_up:
            blank["other"] = "\n\n".join(filter(None, (source.other, "What happens next:\n" + source.follow_up)))
    return blank


def _report(row, files):
    return dict(id=row.id, team_id=row.team_id, group_name=row.group_name, on_behalf=row.on_behalf,
                county_id=row.county_id, version=row.version, created_at=row.created_at, updated_at=row.updated_at,
                updated_by=row.updated_by_label, sent_at=row.sent_at,
                files=[dict(id=f.id, file_name=f.file_name, content_type=f.content_type, size=f.size,
                            added_by=f.added_by_label, added_at=f.added_at) for f in files.get(row.id, [])],
                **{field: getattr(row, field) for field in FIELDS})


async def page(db, team, access, incident):
    owner = await db.get(Team, incident.team_id)
    rows = (await db.scalars(select(Report).where(_visible(access, incident)).order_by(Report.id))).all()
    files = {}
    for row in await db.scalars(select(File).where(File.after_action_id.in_([r.id for r in rows])).order_by(File.id)):
        files.setdefault(row.after_action_id, []).append(row)
    own, received = _split(rows, team.id)
    waiting, counties = [], []
    if A.may_read_received(access, incident):
        pairs = await county_teams(db, team)
        teams = set(await db.scalars(select(IncidentTeam.team_id).where(IncidentTeam.incident_id == incident.id)))
        nets = (await db.scalars(select(Net).where(
            Net.team_id == team.id, Net.incident_id == incident.id, Net.status.in_(P.HELD),
            Net.started_at.is_not(None), Net.is_demo.is_(False)))).all()
        waiting, counties = _lists(pairs, teams, await P.tally(db, pairs, nets), received)
    write = A.may_manage_incidents(access)
    enter = A.may_enter_received(access, incident)
    send = A.may_send_after_action(access, owner) and (own is None or own.sent_at is None)
    return dict(
        incident=dict(id=incident.id, name=incident.name, kind=incident.kind, closed_at=incident.closed_at,
                      team=dict(id=owner.id, name=owner.name), timezone=access.team_timezone),
        own=_report(own, files) if own else None,
        blank=await _blank(db, team, incident, access) if write and not own else None,
        received=[_report(row, files) for row in sorted(received, key=lambda r: r.group_name.casefold())],
        waiting=waiting, counties=counties if enter else [],
        actions=dict(write=write, send=send, enter=enter))


async def visible_report(db, access, incident, report_id):
    row = await db.scalar(select(Report).where(_visible(access, incident), Report.id == report_id))
    if row is None:
        raise HTTPException(404, MISSING)
    return row


# ========== WRITES UNDER THE TEAM LOCK ==========

def _changed(row, user, *, text=True):
    # A file added or removed doesn't get in the way of somebody else typing.
    row.version += 1 if text else 0
    row.updated_at = now()
    row.updated_by_id = user.id
    row.updated_by_label = account_label(user)


async def _own_report(db, team, incident):
    return await db.scalar(select(Report).where(Report.incident_id == incident.id, _own(team.id)))


async def editable(db, access, incident, report_id, version=None, *, entry=False):
    row = await visible_report(db, access, incident, report_id)
    if row.team_id != access.team_id or (entry and not row.on_behalf):
        raise HTTPException(404, MISSING)
    if not (A.may_enter_received(access, incident) if row.on_behalf else A.may_manage_incidents(access)):
        raise HTTPException(403, records.DENIED)
    if version is not None:
        check_version(row, version)
    return row


async def _check_county(db, team, incident, county_id):
    county = await db.scalar(select(TeamSectionCounty).where(
        TeamSectionCounty.section_team_id == team.id, TeamSectionCounty.id == county_id))
    if county is None:
        raise HTTPException(404, "County not found.")
    match = Report.county_id == county.id
    if county.team_id:
        match = or_(match, and_(Report.county_id.is_(None), Report.team_id == county.team_id))
    if await db.scalar(select(Report.id).where(
            Report.incident_id == incident.id, _received(team.id), match).limit(1)):
        raise HTTPException(409, "There is already a report for this county.")


async def save(db, team, access, user, incident, data, *, entry=False, report_id=None):
    if entry and not A.may_enter_received(access, incident):
        raise HTTPException(404, MISSING)
    if report_id is not None:
        row = await editable(db, access, incident, report_id, data.version, entry=True)
    else:
        row = None if entry else await _own_report(db, team, incident)
        if row is None:
            row = Report(team_id=team.id, incident_id=incident.id, created_at=now(), on_behalf=entry, version=0)
        check_version(row, data.version)
    if entry and data.county_id != row.county_id:
        if data.county_id is not None:
            await _check_county(db, team, incident, data.county_id)
        row.county_id = data.county_id
    row.group_name = data.group_name
    for field in FIELDS:
        setattr(row, field, getattr(data, field) or None)
    _changed(row, user)
    db.add(row)
    if not entry:
        await I.take_part(db, incident, team, user)
    record_team_history(db, team.id, "incident.after_action_entered" if entry else "incident.after_action_saved",
                        user, details=I._about(incident))


async def send(db, team, access, user, incident, version):
    if not A.may_send_after_action(access, await db.get(Team, incident.team_id)):
        raise HTTPException(400, "Only a report for a section's incident can be sent to the section.")
    row = await _own_report(db, team, incident)
    if row is None:
        raise HTTPException(404, MISSING)
    check_version(row, version)
    if row.sent_at:
        return
    if not any(getattr(row, field) for field in records.REPORT_TEXT) and not await _files(db, row):
        raise HTTPException(422, "Write part of the report or attach a file first.")
    county = await I.county_of(db, incident, team)
    row.county_id = county.id if county else None
    row.sent_at, row.sent_by_id = now(), user.id
    _changed(row, user)
    record_team_history(db, team.id, "incident.after_action_sent", user, details=I._about(incident))


async def _files(db, row):
    return (await db.scalars(select(File).where(File.after_action_id == row.id).order_by(File.id))).all()


def path_of(row, file):
    return L.file_path(row.team_id, file.stored_name, L.AFTER_ACTION_DIR)


async def get_file(db, row, file_id):
    file = await db.scalar(select(File).where(File.id == file_id, File.after_action_id == row.id))
    if file is None:
        raise HTTPException(404, NO_FILE)
    return file


async def remove_entry(db, incident, row, user):
    """Returns the paths to unlink once this is committed."""
    files = await _files(db, row)
    for item in (*files, row):  # SQLite's foreign keys are off here
        await db.delete(item)
    record_team_history(db, row.team_id, "incident.after_action_removed", user, details=I._about(incident))
    return [path_of(row, file) for file in files]


async def add_file(db, incident, row, user, upload):
    """Returns the PendingFile. The caller keeps it once the row is committed."""
    name = L.clean_file_name(upload.filename)
    content = await L.read_upload(upload)
    ext, content_type = L.check_upload(name, content, refused=records.UPLOAD_REFUSED)
    await L.check_file_count(db, File.after_action_id, row.id, "report")
    pending = await L.store_file(db, row.team_id, ext, content, L.AFTER_ACTION_DIR)
    db.add(File(after_action_id=row.id, stored_name=pending.stored_name, file_name=name, content_type=content_type,
                size=pending.size, sha256=pending.sha256, added_by_id=user.id, added_by_label=account_label(user),
                added_at=now()))
    _changed(row, user, text=False)
    record_team_history(db, row.team_id, "incident.after_action_file_saved", user, details=I._about(incident))
    return pending


async def remove_file(db, incident, row, user, file_id):
    """Returns the path to unlink once this is committed."""
    file = await get_file(db, row, file_id)
    await db.delete(file)
    _changed(row, user, text=False)
    record_team_history(db, row.team_id, "incident.after_action_file_removed", user, details=I._about(incident))
    return path_of(row, file)
