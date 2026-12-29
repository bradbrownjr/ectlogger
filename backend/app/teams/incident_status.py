"""The status board: what each county said when the section asked (roadmap
M1C-6; TEAM-MANAGEMENT-NOTES.md 5.23).

The questions are the section's own, with a set to start from. A report keeps
the questions it was asked, and is never changed: a correction is a new report.
A county with no report reads "Not heard", which is never taken to mean all is
well.
"""
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select

from app.models import IncidentStatusReport, SectionStatusQuestions, TeamSectionCounty
from app.teams.history import record_team_history
from app.teams.people import account_label

DEFAULT_QUESTIONS = [
    {"question": "EOC", "choices": ["Open", "Partly open", "Closed"]},
    {"question": "Radio team", "choices": ["Activated", "Standby", "Not activated"]},
    {"question": "Operators available", "choices": []},
    {"question": "Power", "choices": ["Commercial", "Backup", "None"]},
    {"question": "Communications", "choices": ["Normal", "Some out", "Most out"]},
    {"question": "Repeaters monitored", "choices": []},
    {"question": "How to reach us", "choices": []},
    {"question": "What we need", "choices": []},
]
CLOCK_SLACK = timedelta(minutes=5)


async def questions(db, section_id):
    """(the questions, their version). Version 0: the defaults."""
    row = await db.scalar(select(SectionStatusQuestions).where(SectionStatusQuestions.team_id == section_id))
    return (row.questions, row.version) if row else (DEFAULT_QUESTIONS, 0)


async def save_questions(db, section, user, data):
    row = await db.scalar(select(SectionStatusQuestions).where(SectionStatusQuestions.team_id == section.id))
    if (row.version if row else 0) != data.version:
        raise HTTPException(409, "Someone else changed this. Reload to see their change.")
    names = [item.question.casefold() for item in data.questions]
    if len(set(names)) != len(names):
        raise HTTPException(422, "Two questions are the same.")
    if not data.questions:
        if row is None:
            return
        await db.delete(row)
    else:
        if row is None:
            row = SectionStatusQuestions(team_id=section.id, version=0)
            db.add(row)
        row.questions = [item.model_dump() for item in data.questions]
        row.updated_at, row.updated_by_id = datetime.now(timezone.utc), user.id
        row.version += 1
    record_team_history(db, section.id, "incident.questions_changed", user)
    await db.flush()


async def boards(db, incident, periods, county_ids=None):
    """One board per period, and one for reports given outside any. county_ids:
    only these, for a county team."""
    scope = [TeamSectionCounty.section_team_id == incident.team_id]
    if county_ids is not None:
        scope.append(TeamSectionCounty.id.in_(county_ids))
    counties = sorted((await db.scalars(select(TeamSectionCounty).where(*scope))).all(),
                      key=lambda county: county.name.casefold())
    if not counties:
        return []
    found = defaultdict(list)
    for row in await db.scalars(select(IncidentStatusReport).where(
            IncidentStatusReport.incident_id == incident.id,
            IncidentStatusReport.county_id.in_([county.id for county in counties]))
            .order_by(IncidentStatusReport.reported_at.desc(), IncidentStatusReport.id.desc())):
        found[(row.period_id, row.county_id)].append(dict(
            id=row.id, answers=json.loads(row.answers), reported_by=row.reported_by, reported_at=row.reported_at,
            entered_by=row.entered_by_label))
    keys = [period.id for period in periods]
    if not keys or any(period_id is None for period_id, _ in found):
        keys.append(None)
    return [dict(period_id=key, counties=[dict(county_id=county.id, name=county.name, reports=found[(key, county.id)])
                                          for county in counties]) for key in keys]


async def add_report(db, incident, periods, team, user, data):
    """team: whose history it goes in."""
    county = await db.scalar(select(TeamSectionCounty).where(
        TeamSectionCounty.id == data.county_id, TeamSectionCounty.section_team_id == incident.team_id))
    if county is None:
        raise HTTPException(404, "County not found.")
    if data.period_id is not None and data.period_id not in {period.id for period in periods}:
        raise HTTPException(422, "Choose one of the incident's operational periods.")
    now = datetime.now(timezone.utc)
    if data.reported_at is not None and data.reported_at > now + CLOCK_SLACK:
        raise HTTPException(422, "Enter a time that has already passed.")
    answers = [item.model_dump() for item in data.answers if item.answer]
    if not answers:
        raise HTTPException(422, "Answer at least one question.")
    db.add(IncidentStatusReport(
        incident_id=incident.id, period_id=data.period_id, county_id=county.id, county_name=county.name,
        answers=json.dumps(answers), reported_by=data.reported_by or None, reported_at=data.reported_at or now,
        entered_by_id=user.id, entered_by_label=account_label(user), entered_at=now))
    record_team_history(db, team.id, "incident.status_reported", user,
                        details={"incident_id": incident.id, "name": incident.name, "county": county.name})
    await db.flush()
