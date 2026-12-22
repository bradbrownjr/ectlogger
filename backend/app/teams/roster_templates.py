"""Sign-in sheet layouts (TEAM-ACTIVATION-CALLOUTS.md 5.19, "The agency
sign-in sheet"). A layout is a served agency's (or the team's) title, column
headings and footer wording. The wording is stored and printed exactly as
given: this project never composes or updates an agency's text, so a layout
needs a recorded source before anyone can print with it.

All writes run under the team lock in teams_core._team_for.
"""
import json

from fastapi import HTTPException
from sqlalchemy import select

from app.models import TeamPolicySetting, TeamRosterTemplate, TeamServedAgency
from app.teams import access as A
from app.teams.history import record_team_history
from app.teams.members import check_version, now

SETTING_KEY = "tag_board.roster_template"

# The headings of a sheet with no layout: the header fields and the eight
# columns of the Cumberland County EMA Meeting Attendance / Event Participant
# Roster (5.19), in plain words. It is not ICS-211 and is never labelled so.
PLAIN_TITLE = "Attendance roster"
PLAIN_LABELS = {
    "occasion": "Name of meeting / event / incident", "date": "Date", "start": "Start time", "end": "End time",
    "name": "Name", "title": "Title / position", "agency": "Agency", "phone": "Phone", "email": "Email",
    "travel": "Travel time round trip", "time_in": "Time in", "time_out": "Time out",
}


async def published_template(db, team_id, template_id):
    """The team's published layout with this id, or None."""
    return await db.scalar(select(TeamRosterTemplate).where(
        TeamRosterTemplate.id == template_id, TeamRosterTemplate.team_id == team_id,
        TeamRosterTemplate.published_at.is_not(None)))


async def get_template(db, team_id, template_id):
    template = await db.scalar(select(TeamRosterTemplate).where(
        TeamRosterTemplate.id == template_id, TeamRosterTemplate.team_id == team_id))
    if template is None:
        raise HTTPException(404, "Layout not found.")
    return template


async def _setting(db, team_id):
    return await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team_id, TeamPolicySetting.key == SETTING_KEY))


async def default_template_id(db, team_id):
    row = await _setting(db, team_id)
    return json.loads(row.value) if row is not None else None


async def _agency_names(db, team_id):
    return dict((await db.execute(select(TeamServedAgency.id, TeamServedAgency.name).where(
        TeamServedAgency.team_id == team_id))).all())


def _response(template, agencies, default_id):
    return dict(
        id=template.id, version=template.version, title=template.title, agency_id=template.agency_id,
        agency=agencies.get(template.agency_id), labels=template.labels, footer_text=template.footer_text,
        source=template.source, revision_date=template.revision_date,
        published=template.published_at is not None, is_default=template.id == default_id)


async def list_templates(db, access):
    """Every layout for the people who edit them; published ones for the rest."""
    query = select(TeamRosterTemplate).where(TeamRosterTemplate.team_id == access.team_id)
    if not A.may_manage_roster_templates(access):
        query = query.where(TeamRosterTemplate.published_at.is_not(None))
    templates = (await db.scalars(query.order_by(TeamRosterTemplate.title, TeamRosterTemplate.id))).all()
    agencies = await _agency_names(db, access.team_id)
    default_id = await default_template_id(db, access.team_id)
    return dict(templates=[_response(template, agencies, default_id) for template in templates],
                actions={"manage": A.may_manage_roster_templates(access)})


async def _clear_default(db, team_id, template_id, user):
    """A layout that can no longer be printed stops being the team's choice."""
    row = await _setting(db, team_id)
    if row is None or json.loads(row.value) != template_id:
        return
    row.value = json.dumps(None)
    row.version += 1
    row.changed_at = now()
    row.changed_by_id = user.id
    record_team_history(db, team_id, "team.setting_changed", user,
                        details={"changes": {SETTING_KEY: [template_id, None]}})


async def save_template(db, access, user, data, template_id=None):
    """Add a layout, or replace one at the version the editor read."""
    if not A.may_manage_roster_templates(access):
        raise HTTPException(403, "You do not have permission to change sign-in sheet layouts.")
    template = None
    if template_id is not None:
        template = await get_template(db, access.team_id, template_id)
        check_version(template, data.version)
    if data.agency_id is not None and data.agency_id not in await _agency_names(db, access.team_id):
        raise HTTPException(422, "Choose one of the team's agencies.")
    if data.published:
        if not data.source:
            raise HTTPException(422, "Record where this layout came from before publishing it.")
        # 5.19: agency text travels with its source and revision date.
        if data.footer_text and data.revision_date is None:
            raise HTTPException(422, "Enter the revision date of the footer text before publishing it.")

    added = template is None
    if added:
        template = TeamRosterTemplate(team_id=access.team_id)
        db.add(template)
    else:
        template.version += 1
    for field in ("title", "agency_id", "footer_text", "source", "revision_date"):
        setattr(template, field, getattr(data, field))
    template.labels = {key: value for key, value in data.labels.model_dump().items() if value}
    if not data.published:
        template.published_at = template.published_by_id = None
    elif template.published_at is None:
        template.published_at = now()
        template.published_by_id = user.id
    await db.flush()
    if not data.published and not added:
        await _clear_default(db, access.team_id, template.id, user)
    record_team_history(db, access.team_id, "team.roster_template_added" if added else "team.roster_template_changed",
                        user, details={"template_id": template.id, "title": template.title,
                                       "published": data.published})
    return _response(template, await _agency_names(db, access.team_id), await default_template_id(db, access.team_id))


async def delete_template(db, access, user, template_id, version):
    if not A.may_manage_roster_templates(access):
        raise HTTPException(403, "You do not have permission to change sign-in sheet layouts.")
    template = await get_template(db, access.team_id, template_id)
    check_version(template, version)
    await _clear_default(db, access.team_id, template.id, user)
    record_team_history(db, access.team_id, "team.roster_template_removed", user,
                        details={"template_id": template.id, "title": template.title})
    await db.delete(template)


async def sheet_layout(db, team_id, template):
    """What the printed sheet says around its rows."""
    if template is None:
        return dict(title=PLAIN_TITLE, agency=None, labels=PLAIN_LABELS, footer_text=None, source=None,
                    revision_date=None)
    agencies = await _agency_names(db, team_id)
    return dict(title=template.title, agency=agencies.get(template.agency_id),
                labels={**PLAIN_LABELS, **template.labels}, footer_text=template.footer_text,
                source=template.source, revision_date=template.revision_date)
