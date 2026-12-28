"""Incidents and their status boards, read and changed as one team (app/teams/incidents.py)."""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.services.queued_check_ins import as_utc
from app.teams import access as A, incident_reminders, incident_status, incidents as I, library as L
from app.teams import incident_after_actions as reports

router = APIRouter()
ALL = "/{team_id}/incidents"
ONE = ALL + "/{incident_id}"
QUESTIONS = "/{team_id}/status-questions"


async def _reading(db, team_id, user, incident_id):
    team, access = await _team_for(db, team_id, user, A.may_see_incidents)
    return team, access, await I.get_incident(db, team, incident_id)


async def _writing(db, team_id, user, incident_id, *, own=False, closed_too=False, rule=A.may_manage_incidents):
    """own: only the team that opened it."""
    team, access = await _team_for(db, team_id, user, rule, write=True)
    incident = await I.get_incident(db, team, incident_id)
    if own and incident.team_id != team.id:
        raise HTTPException(403, "Only the team that opened the incident can do that.")
    if incident.closed_at is not None and not closed_too:
        raise HTTPException(400, I.CLOSED)
    return team, access, incident


async def _shown(db, team, access, user, incident):
    await db.flush()  # the page is read back with queries, and sessions here don't flush by themselves
    data = await I.detail(db, team, access, user, incident)
    A.note_support_read(db, access, user, team, "incident", rule=_read_rule(access, incident))
    await db.commit()
    return data


@router.get("/nets-due", response_model=list[S.NetDue])
async def nets_due(db: Db, user: Viewer):
    """The nets this person is to be reminded of now, for the notice in the app."""
    if user is None:
        return []
    found = await incident_reminders.due(db, datetime.now(timezone.utc), user_id=user.id)
    return [dict(net_id=net.id, name=net.name, incident=incident.name, starts_at=as_utc(net.scheduled_start_time))
            for net, incident, _ in found]


@router.get(ALL, response_model=S.IncidentList)
async def list_incidents(team_id: int, db: Db, user: Viewer):
    """The team's incidents and its section's, open ones first."""
    team, access = await _team_for(db, team_id, user, A.may_see_incidents)
    data = await I.list_incidents(db, team, access)
    A.note_support_read(db, access, user, team, "incidents", rule=A.may_see_incidents)
    await db.commit()
    return data


@router.post(ALL, response_model=S.IncidentDetail, status_code=201)
async def open_incident(team_id: int, data: S.IncidentFields, db: Db, user: Viewer):
    """Open an incident. It needs a name and what kind it is, and nothing else."""
    team, access = await _team_for(db, team_id, user, A.may_manage_incidents, write=True)
    return await _shown(db, team, access, user, await I.open_incident(db, team, user, data))


@router.get(ONE, response_model=S.IncidentDetail)
async def get_incident(team_id: int, incident_id: int, db: Db, user: Viewer):
    """One incident, as this team sees it."""
    team, access, row = await _reading(db, team_id, user, incident_id)
    return await _shown(db, team, access, user, row)


@router.put(ONE, response_model=S.IncidentDetail)
async def update_incident(team_id: int, incident_id: int, data: S.IncidentUpdate, db: Db, user: Viewer):
    """Change what it says, close it, or reopen it. Closing closes none of its records."""
    team, access, row = await _writing(db, team_id, user, incident_id, own=True, closed_too=True)
    await I.update_incident(db, team, user, row, data)
    return await _shown(db, team, access, user, row)


@router.put(ONE + "/periods", response_model=S.IncidentDetail)
async def set_periods(team_id: int, incident_id: int, data: S.IncidentPeriods, db: Db, user: Viewer):
    """Replace the operational periods. Send the id of each one that stays."""
    team, access, row = await _writing(db, team_id, user, incident_id, own=True)
    await I.set_periods(db, team, user, row, data)
    await db.flush()
    return await _shown(db, team, access, user, row)


@router.get(ONE + "/options", response_model=S.IncidentOptions)
async def incident_options(team_id: int, incident_id: int, db: Db, user: Viewer):
    """What the team may attach, and the schedules this person may make nets from."""
    team, access = await _team_for(db, team_id, user, A.may_manage_incidents)
    await I.get_incident(db, team, incident_id)
    return await I.options(db, team, user, access)


@router.post(ONE + "/links", response_model=S.IncidentDetail)
async def link_record(team_id: int, incident_id: int, data: S.IncidentLink, db: Db, user: Viewer):
    """Attach one of the team's nets, activities or deployments, or take it off.
    The record itself doesn't change."""
    team, access, row = await _writing(db, team_id, user, incident_id)
    await I.link(db, team, user, row, data)
    return await _shown(db, team, access, user, row)


@router.post(ONE + "/nets", response_model=S.IncidentDetail)
async def create_nets(team_id: int, incident_id: int, data: S.IncidentNetsCreate, db: Db, user: Viewer):
    """Make a net from a schedule at each time, attached to the incident."""
    team, access, row = await _writing(db, team_id, user, incident_id)
    await I.create_nets(db, team, user, row, data)
    return await _shown(db, team, access, user, row)


@router.put(ONE + "/reminders", response_model=S.IncidentDetail)
async def set_reminders(team_id: int, incident_id: int, data: S.IncidentReminderFields, db: Db, user: Viewer):
    """Choose which of the team's members are reminded before each net, and how long ahead."""
    team, access, row = await _writing(db, team_id, user, incident_id)
    await I.set_reminders(db, team, access, user, row, data)
    return await _shown(db, team, access, user, row)


@router.put(ONE + "/my-reminder", response_model=S.IncidentDetail)
async def set_own_reminder(team_id: int, incident_id: int, data: S.IncidentOwnReminder, db: Db, user: Viewer):
    """The viewer's own choice, in place of the team's."""
    team, access, row = await _reading(db, team_id, user, incident_id)
    if not access.is_teammate:
        raise HTTPException(403, "Only the team's members get reminders.")
    await I.set_own_reminder(db, user, row, data.minutes)
    return await _shown(db, team, access, user, row)


@router.post(ONE + "/status", response_model=S.IncidentDetail)
async def report_status(team_id: int, incident_id: int, data: S.StatusReportCreate, db: Db, user: Viewer):
    """Record what a county said. A correction is another report."""
    team, access, row = await _writing(db, team_id, user, incident_id, rule=A.may_see_incidents)
    allowed, only = await I.may_report(db, row, team, access, user)
    if not allowed or (only is not None and only != data.county_id):
        raise HTTPException(403, "Only the section, its net control, or the county's own leads can enter that.")
    await incident_status.add_report(db, row, await I.periods_of(db, row.id), team, user, data)
    if team.id != row.team_id:
        await I.take_part(db, row, team, user)
    return await _shown(db, team, access, user, row)


async def _questions(db, team, access):
    found, version = await incident_status.questions(db, team.id)
    return dict(questions=found, version=version, timezone=access.team_timezone)


@router.get(QUESTIONS, response_model=S.StatusQuestions)
async def get_questions(team_id: int, db: Db, user: Viewer):
    """What the section asks each county."""
    team, access = await _team_for(db, team_id, user, A.may_see_counties)
    return await _questions(db, team, access)


@router.put(QUESTIONS, response_model=S.StatusQuestions)
async def save_questions(team_id: int, data: S.StatusQuestionsUpdate, db: Db, user: Viewer):
    """Change the questions. Reports already entered keep the ones they were asked."""
    team, access = await _team_for(db, team_id, user, A.may_manage_counties, write=True)
    await incident_status.save_questions(db, team, user, data)
    await db.commit()
    return await _questions(db, team, access)


# ========== AFTER-ACTION REPORTS ==========

AFTER_ACTION = ONE + "/after-action"
RECEIVED = AFTER_ACTION + "/received"
FILES = AFTER_ACTION + "/{report_id}/files"


def _read_rule(access, incident):
    # A support admin can also be a section member with no county access.
    return A.may_see_counties if A.may_read_received(access, incident) else A.may_see_incidents


async def _report_access(db, team_id, user, incident_id, *, write=True):
    """An inaccessible report id gets the same answer as an unknown one."""
    team, access = await _team_for(db, team_id, user, write=write)
    if not A.may_see_incidents(access):
        raise HTTPException(404, reports.MISSING)
    return team, access, await I.get_incident(db, team, incident_id)


async def _reports(db, team, access, user, incident, *, pending=None, remove=()):
    try:
        await db.flush()
        page = await reports.page(db, team, access, incident)
        A.note_support_read(db, access, user, team, "incident after-action", rule=_read_rule(access, incident))
        await db.commit()
    except BaseException:
        if pending:
            pending.discard()
        raise
    if pending:
        pending.keep()
    L.remove_files(remove)
    return page


@router.get(AFTER_ACTION, response_model=S.IncidentAfterActionPage)
async def after_action(team_id: int, incident_id: int, db: Db, user: Viewer):
    """The team's own report and any it may read as the section."""
    team, access, incident = await _reading(db, team_id, user, incident_id)
    return await _reports(db, team, access, user, incident)


@router.put(AFTER_ACTION, response_model=S.IncidentAfterActionPage)
async def save_after_action(team_id: int, incident_id: int, data: S.IncidentReportFields, db: Db, user: Viewer):
    """Save the team's own report. The section sees edits once sent."""
    team, access, incident = await _writing(db, team_id, user, incident_id, closed_too=True)
    await reports.save(db, team, access, user, incident, data)
    return await _reports(db, team, access, user, incident)


@router.post(AFTER_ACTION + "/send", response_model=S.IncidentAfterActionPage)
async def send_after_action(team_id: int, incident_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Share this report with the section that opened the incident."""
    team, access, incident = await _writing(db, team_id, user, incident_id, closed_too=True)
    await reports.send(db, team, access, user, incident, data.version)
    return await _reports(db, team, access, user, incident)


@router.post(RECEIVED, response_model=S.IncidentAfterActionPage, status_code=201)
async def enter_report(team_id: int, incident_id: int, data: S.ReceivedReportFields, db: Db, user: Viewer):
    """Record a report that reached the section another way."""
    team, access, incident = await _writing(db, team_id, user, incident_id, closed_too=True, rule=A.may_manage_counties)
    await reports.save(db, team, access, user, incident, data, entry=True)
    return await _reports(db, team, access, user, incident)


@router.put(RECEIVED + "/{report_id}", response_model=S.IncidentAfterActionPage)
async def change_received(team_id: int, incident_id: int, report_id: int, data: S.ReceivedReportFields, db: Db, user: Viewer):
    """Change a report entered by the section."""
    team, access, incident = await _report_access(db, team_id, user, incident_id)
    await reports.save(db, team, access, user, incident, data, entry=True, report_id=report_id)
    return await _reports(db, team, access, user, incident)


@router.delete(RECEIVED + "/{report_id}", response_model=S.IncidentAfterActionPage)
async def delete_received(team_id: int, incident_id: int, report_id: int, version: int, db: Db, user: Viewer):
    """Remove the section's entry and its files."""
    team, access, incident = await _report_access(db, team_id, user, incident_id)
    row = await reports.editable(db, access, incident, report_id, version, entry=True)
    remove = await reports.remove_entry(db, incident, row, user)
    return await _reports(db, team, access, user, incident, remove=remove)


@router.get(FILES + "/{file_id}")
async def read_after_action_file(team_id: int, incident_id: int, report_id: int, file_id: int, db: Db, user: Viewer):
    """Download a file with the same visibility as its report."""
    team, access, incident = await _report_access(db, team_id, user, incident_id, write=False)
    row = await reports.visible_report(db, access, incident, report_id)
    file = await reports.get_file(db, row, file_id)
    path = reports.path_of(row, file)
    if not path.is_file():
        raise HTTPException(404, reports.NO_FILE)
    rule = A.may_see_incidents if row.team_id == team.id and not row.on_behalf else A.may_see_counties
    A.note_support_read(db, access, user, team, "incident after-action file", rule=rule)
    await db.commit()
    return FileResponse(path, media_type=file.content_type, headers={
        "Content-Disposition": L.content_disposition(file.file_name), "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"})


@router.post(FILES, response_model=S.IncidentAfterActionPage, status_code=201)
async def add_after_action_file(team_id: int, incident_id: int, report_id: int, file: UploadFile, db: Db, user: Viewer):
    """Attach a file. It may be the whole report."""
    team, access, incident = await _report_access(db, team_id, user, incident_id)
    row = await reports.editable(db, access, incident, report_id)
    pending = await reports.add_file(db, incident, row, user, file)
    return await _reports(db, team, access, user, incident, pending=pending)


@router.delete(FILES + "/{file_id}", response_model=S.IncidentAfterActionPage)
async def remove_after_action_file(team_id: int, incident_id: int, report_id: int, file_id: int, db: Db, user: Viewer):
    """Remove one file and keep the report."""
    team, access, incident = await _report_access(db, team_id, user, incident_id)
    row = await reports.editable(db, access, incident, report_id)
    path = await reports.remove_file(db, incident, row, user, file_id)
    return await _reports(db, team, access, user, incident, remove=[path])
