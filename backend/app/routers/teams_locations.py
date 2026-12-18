"""The team's named locations (app/teams/locations.py; TEAM-MANAGEMENT-NOTES.md
5.6 "Named locations").

Every read goes through access.may_see_locations, shaped by
access.may_see_location_details: staff read every location and its address,
coordinates, notes and extra columns; a member reads only the supported
locations, by name and type. Every write goes through
access.may_manage_locations under the team's write lock, and takes the
version of the location it changes (409 when someone else changed it first).
A location of another team answers 404.

  POST /teams/{id}/locations/read-file       reads an agency's .xlsx or .csv
                                             site list into rows, saves nothing
  POST /teams/{id}/locations/import/preview  what an import would add or skip
  POST /teams/{id}/locations/import          adds the new ones

History rows name the location and the fields changed, never a value; an
import writes one row with counts.
"""
import json
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import select

from app import schemas as S
from app.models import TeamLocation
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_export import download_headers
from app.services.site_file import read_site_upload
from app.teams import access as A
from app.teams import locations as R
from app.teams.history import record_team_history
from app.teams.imports.equipment import _csv
from app.teams.members import check_version

router = APIRouter()

LOCATION_NOT_FOUND = "Location not found."
ARCHIVED = "This location is archived. Restore it before changing it."


# ========== LOADING ==========

async def _location(db, team_id, location_id) -> TeamLocation:
    location = await db.scalar(select(TeamLocation).where(
        TeamLocation.id == location_id, TeamLocation.team_id == team_id))
    if location is None:
        raise HTTPException(404, LOCATION_NOT_FOUND)
    return location


async def _managed(db, team_id, location_id, user, *, open_only=True):
    team, access = await _team_for(db, team_id, user, A.may_manage_locations, write=True)
    location = await _location(db, team.id, location_id)
    if open_only and location.archived_at is not None:
        raise HTTPException(400, ARCHIVED)
    return team, access, location


def _response(location, access) -> S.TeamLocationResponse:
    return S.TeamLocationResponse(**R.location_response(location, details=A.may_see_location_details(access)))


def _stored_values(data) -> dict:
    values = data.model_dump(exclude={"version"}, exclude_unset=True)
    if "name" in values:
        values["name"] = values["name"].strip()
    return values


# ========== READS ==========

@router.get("/{team_id}/locations", response_model=S.TeamLocationList)
async def list_locations(team_id: int, db: Db, user: Viewer,
                         include_archived: Annotated[bool, Query()] = False):
    """The team's locations by name. Team staff (anyone with a grant) read
    every location with its address, coordinates, notes and extra columns,
    archived ones only with include_archived (listed after the others). A
    member reads only the supported locations, by name and type, whatever
    include_archived says. Strangers, applicants, former members, section
    leadership and signed-out visitors get 403 (404 for a hidden team)."""
    team, access = await _team_for(db, team_id, user, A.may_see_locations)
    everything = A.may_see_location_details(access)
    locations = await R.team_locations(db, team.id)
    if everything:
        shown = [loc for loc in locations.values() if include_archived or loc.archived_at is None]
    else:
        shown = [loc for loc in locations.values() if R.member_can_read(loc)]
    response = S.TeamLocationList(
        locations=[_response(loc, access) for loc in sorted(shown, key=R.sort_key)],
        may_manage=A.may_manage_locations(access), may_see_details=everything,
        archived_count=sum(1 for loc in locations.values() if loc.archived_at is not None) if everything else 0,
    )
    if A.note_support_read(db, access, user, team, "locations", rule=A.may_see_location_details):
        await db.commit()
    return response


# ========== LOCATIONS ==========

@router.post("/{team_id}/locations", response_model=S.TeamLocationResponse, status_code=201)
async def add_location(team_id: int, data: S.TeamLocationCreate, db: Db, user: Viewer):
    """Add a location. Request: name, and optionally location_type, address,
    coordinates (a latitude and longitude or a grid square), notes, details
    and is_supported (false unless sent). The name must be new to the team."""
    team, access = await _team_for(db, team_id, user, A.may_manage_locations, write=True)
    locations = await R.team_locations(db, team.id)
    values = data.model_dump()
    values["name"] = values["name"].strip()
    R.check_name(locations, values["name"])
    R.check_room(locations)
    if values.get("details") is not None:
        values["details"] = json.dumps(values["details"])
    location = TeamLocation(team_id=team.id, **values, created_at=R.now(), created_by_id=user.id, version=1)
    db.add(location)
    await db.flush()
    record_team_history(db, team.id, "team.location_added", user, details=R.location_details(location))
    await db.commit()
    return _response(location, access)


@router.patch("/{team_id}/locations/{location_id}", response_model=S.TeamLocationResponse)
async def update_location(team_id: int, location_id: int, data: S.TeamLocationUpdate, db: Db, user: Viewer):
    """Change the supplied fields at the location's version (409 otherwise).
    A field sent as null is cleared; one left out stays. A renamed location
    must keep a name that is new to the team."""
    team, access, location = await _managed(db, team_id, location_id, user)
    check_version(location, data.version)
    values = _stored_values(data)
    if "name" in values and values["name"].casefold() != location.name.casefold():
        R.check_name(await R.team_locations(db, team.id), values["name"], except_id=location.id)
    changed = R.apply_changes(location, values)
    if changed:
        R.touch(location, user)
        record_team_history(db, team.id, "team.location_changed", user, details=R.location_details(location, fields=changed))
        await db.commit()
    return _response(location, access)


@router.post("/{team_id}/locations/{location_id}/archive", response_model=S.TeamLocationResponse)
async def archive_location(team_id: int, location_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Take a location off the list. It is kept, and equipment that points at it keeps pointing; it can be restored."""
    team, access, location = await _managed(db, team_id, location_id, user, open_only=False)
    check_version(location, data.version)
    if location.archived_at is None:
        location.archived_at, location.archived_by_id = R.now(), user.id
        R.touch(location, user)
        record_team_history(db, team.id, "team.location_archived", user, details=R.location_details(location))
        await db.commit()
    return _response(location, access)


@router.post("/{team_id}/locations/{location_id}/restore", response_model=S.TeamLocationResponse)
async def restore_location(team_id: int, location_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Bring an archived location back to the list, as it was."""
    team, access, location = await _managed(db, team_id, location_id, user, open_only=False)
    check_version(location, data.version)
    if location.archived_at is not None:
        location.archived_at = location.archived_by_id = None
        R.touch(location, user)
        record_team_history(db, team.id, "team.location_restored", user, details=R.location_details(location))
        await db.commit()
    return _response(location, access)


# ========== IMPORT ==========

@router.get("/{team_id}/locations/template.csv")
async def location_template(team_id: int, db: Db, user: Viewer, example: bool = False):
    """Blank or example CSV with the headings siteImport and teamLocationImport recognize."""
    team, _ = await _team_for(db, team_id, user, A.may_manage_locations)
    rows = [["Name", "Address", "Town", "State", "Latitude", "Longitude", "Notes", "Supported"]]
    if example:
        rows.extend([
            ["Example Shelter", "10 Example Road", "Example Town", "ME", 44.123, -69.456, "East door", "Yes"],
            ["Sample Hall", "22 Sample Street", "Example Town", "ME", "", "", "", "No"],
        ])
    suffix = "locations-example.csv" if example else "locations-template.csv"
    return Response(_csv(rows), media_type="text/csv", headers=download_headers(team, suffix))


@router.post("/{team_id}/locations/read-file", response_model=S.SiteFileResponse)
async def read_location_file(team_id: int, db: Db, user: Viewer, file: UploadFile = File(...),
                             sheet: str | None = Form(None)):
    """Read an .xlsx or .csv list of sites for the import dialog: its cells
    as text, with blank rows dropped. Nothing is matched or saved, and the
    file is never stored. Same rule as changing the list."""
    await _team_for(db, team_id, user, A.may_manage_locations)
    return await read_site_upload(file, sheet)


async def _plan(db, team_id, data: S.TeamLocationImport):
    locations = await R.team_locations(db, team_id)
    plan = R.plan_import(locations, data.items)
    return locations, plan


def _counts(plan) -> dict:
    return {key: sum(1 for _, status in plan if status == key) for key in ("new", "already_on_list", "repeated")}


@router.post("/{team_id}/locations/import/preview", response_model=S.TeamLocationImportPreview)
async def preview_location_import(team_id: int, data: S.TeamLocationImport, db: Db, user: Viewer):
    """What importing these rows would do, one status per row: new,
    already_on_list (the name is on the list, archived or not; nothing about
    it is changed) or repeated (named earlier in the same file). Saves nothing."""
    team, _ = await _team_for(db, team_id, user, A.may_manage_locations)
    _, plan = await _plan(db, team.id, data)
    return S.TeamLocationImportPreview(
        rows=[S.TeamLocationImportRow(name=item.name, status=status) for item, status in plan], **_counts(plan))


@router.post("/{team_id}/locations/import", response_model=S.TeamLocationImportResult, status_code=201)
async def import_locations(team_id: int, data: S.TeamLocationImport, db: Db, user: Viewer):
    """Add the new rows to the list; every other row is skipped untouched.
    One history row records the counts, never a name or a value."""
    team, _ = await _team_for(db, team_id, user, A.may_manage_locations, write=True)
    locations, plan = await _plan(db, team.id, data)
    counts = _counts(plan)
    R.check_room(locations, counts["new"])
    for item, status in plan:
        if status != "new":
            continue
        values = item.model_dump()
        values["name"] = values["name"].strip()
        values["details"] = json.dumps(values["details"]) if values["details"] is not None else None
        db.add(TeamLocation(team_id=team.id, **values, created_at=R.now(), created_by_id=user.id, version=1))
    record_team_history(db, team.id, "team.locations_imported", user, details={
        "added": counts["new"], "already_on_list": counts["already_on_list"], "repeated": counts["repeated"]})
    await db.commit()
    return S.TeamLocationImportResult(added=counts["new"], already_on_list=counts["already_on_list"],
                                      repeated=counts["repeated"])
