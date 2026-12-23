"""Who asked for the team and who authorized it (TEAM-ACTIVATION-CALLOUTS.md
5.14: "Record who requested and authorized the response, when,
incident/reference number if supplied, and any limits on the task ... Verbal
requests can be recorded with attribution and later documentation").

One record on a callout or an activity. Every field is optional. A blank one
reads "Not recorded" and nothing anywhere waits for it. Who may read and write
it is access.py; the callers are routers/teams_callouts.py and
routers/teams_tag_boards.py.

The authorization is what somebody told the team. The app never works it out
from a callout, an answer or a tag, and it opens nothing.
"""
from fastapi import HTTPException
from sqlalchemy import select

from app.models import TeamServedAgency, TeamServiceRequest
from app.teams.agencies import now
from app.teams.people import account_label

METHODS = ("phone", "radio", "in_person", "written")
FIELDS = ("agency_id", "requested_by", "requested_at", "method", "authorized_by", "authorized_at", "incident_number",
          "limits")


async def load_request(db, *, callout_id=None, board_id=None):
    column, value = ((TeamServiceRequest.callout_id, callout_id) if callout_id is not None
                     else (TeamServiceRequest.board_id, board_id))
    return await db.scalar(select(TeamServiceRequest).where(column == value))


async def request_response(db, row) -> dict | None:
    if row is None:
        return None
    agency = await db.get(TeamServedAgency, row.agency_id) if row.agency_id is not None else None
    return dict({name: getattr(row, name) for name in FIELDS}, agency=agency.name if agency is not None else None,
                recorded_at=row.recorded_at, recorded_by=row.recorded_by_label, version=row.version)


async def save_request(db, team_id, data, user, *, callout_id=None, board_id=None) -> bool:
    """Write the whole record at the version the person was reading (409
    otherwise). Returns whether anything changed. The caller holds the team's
    write lock and writes the history row, which names no field's value."""
    row = await load_request(db, callout_id=callout_id, board_id=board_id)
    if (row.version if row is not None else None) != data.version:
        raise HTTPException(409, "Someone else changed this. Reload to see their change.")
    values = data.model_dump(exclude={"version"})
    if values["agency_id"] is not None and (row is None or row.agency_id != values["agency_id"]):
        found = await db.scalar(select(TeamServedAgency.id).where(
            TeamServedAgency.id == values["agency_id"], TeamServedAgency.team_id == team_id,
            TeamServedAgency.archived_at.is_(None)))
        if found is None:
            raise HTTPException(422, "Choose one of the team's agencies.")
    if row is None:
        if not any(value is not None for value in values.values()):
            raise HTTPException(422, "Enter what you know about the request.")
        row = TeamServiceRequest(team_id=team_id, callout_id=callout_id, board_id=board_id, version=0)
        db.add(row)
    elif all(getattr(row, name) == value for name, value in values.items()):
        return False
    for name, value in values.items():
        setattr(row, name, value)
    row.recorded_at, row.recorded_by_id, row.recorded_by_label = now(), user.id, account_label(user)
    row.version += 1
    await db.flush()
    return True
