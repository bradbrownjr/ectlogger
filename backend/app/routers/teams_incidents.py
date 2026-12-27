"""Incidents and their status boards, read and changed as one team (app/teams/incidents.py)."""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.services.queued_check_ins import as_utc
from app.teams import access as A, incident_reminders, incident_status, incidents as I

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
    A.note_support_read(db, access, user, team, "incident", rule=A.may_see_incidents)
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
