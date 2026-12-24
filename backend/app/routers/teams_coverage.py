"""Which of the team's locations reach each other (app/teams/coverage.py).

  GET  /teams/{id}/coverage                    every location the viewer may read, and what it reaches
  GET  /teams/{id}/coverage/nets               the team's nets with sites, to match them to locations
  PUT  /teams/{id}/coverage/nets/{net_id}      match them
  GET, POST, PUT, DELETE .../coverage/results  results typed in from older reports

Matching and typing in are for team administrators, who keep the location list.
"""
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app import schemas as S
from app.models import CoverageSite, Net, TeamCoverageResult, TeamLocation
from app.routers.coverage_sites import checked_in_site_ids, may_see_every_site
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.services.site_coverage import coverage_site_in_use
from app.teams import access as A
from app.teams import coverage as C
from app.teams import locations as R
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.teams.members import check_version

router = APIRouter()


async def _open_locations(db, team_id):
    return {key: loc for key, loc in (await R.team_locations(db, team_id)).items() if loc.archived_at is None}


@router.get("/{team_id}/coverage", response_model=S.TeamCoverage)
async def read_coverage(team_id: int, db: Db, user: Viewer):
    """Each location, how it reaches an EOC, and its newest result with every
    other end. A member reads the supported locations only."""
    team, access = await _team_for(db, team_id, user, A.may_see_locations)
    result = await C.team_coverage(db, access)
    await _support_read(db, access, user, team, "coverage", A.may_see_location_details)
    return result


# ========== MATCHING A NET'S SITES ==========

async def _visible_sites(db, net_id, user):
    """(the sites this person may read on the net, whether they read its notes)"""
    net = await db.get(Net, net_id)
    everything = await may_see_every_site(db, net, user)
    used = await checked_in_site_ids(db, net_id)
    sites = (await db.scalars(select(CoverageSite).where(CoverageSite.net_id == net_id)
                              .order_by(CoverageSite.sort_order, CoverageSite.id))).all()
    return [site for site in sites if everything or coverage_site_in_use(site, used)], everything


async def _net_response(db, net, zone, locations, user):
    sites, _ = await _visible_sites(db, net.id, user)
    return S.CoverageNet(id=net.id, name=net.name, date=C.net_day(net, zone), sites=[S.CoverageNetSite(
        id=site.id, name=site.name, location=site.location, site_type=site.site_type,
        team_location_id=site.team_location_id if site.team_location_id in locations else None,
        suggested_location_id=None if site.team_location_id in locations else C.suggestion(site, locations)) for site in sites])


@router.get("/{team_id}/coverage/nets", response_model=list[S.CoverageNet])
async def coverage_nets(team_id: int, db: Db, user: Viewer):
    """The team's nets that have sites, newest first, and each site's match."""
    team, access = await _team_for(db, team_id, user, A.may_manage_locations)
    locations = await _open_locations(db, team.id)
    return [await _net_response(db, net, access.team_timezone, locations, user) for net in await C.linked_nets(db, team.id)]


@router.put("/{team_id}/coverage/nets/{net_id}", response_model=S.CoverageNet)
async def match_sites(team_id: int, net_id: int, data: S.CoverageMatches, db: Db, user: Viewer):
    """Say which location each site is, add it to the list as a new one, or
    clear the match. Sites left out keep theirs. Nothing on the net changes."""
    team, access = await _team_for(db, team_id, user, A.may_manage_locations, write=True)
    net = next((net for net in await C.linked_nets(db, team.id) if net.id == net_id), None)
    if net is None:
        raise HTTPException(404, "Net not found.")
    visible, private = await _visible_sites(db, net_id, user)
    sites = {site.id: site for site in visible}
    locations = await R.team_locations(db, team.id)
    added = 0
    for match in data.matches:
        site = sites.get(match.site_id)
        if site is None:
            raise HTTPException(400, "One or more sites aren't on this net.")
        if match.add:
            fields = C.location_from_site(site, private=private)
            taken = R.find_by_name(locations, fields["name"])
            if taken is not None:
                raise HTTPException(409, f"{taken.name} is already on the team's list{' and archived' if taken.archived_at else ''}. "
                                         "Choose it, or rename one of them.")
            R.check_room(locations)
            location = R.new_location(team.id, S.TeamLocationCreate(**fields), user)
            db.add(location)
            await db.flush()
            locations[location.id] = location
            record_team_history(db, team.id, "team.location_added", user, details=R.location_details(location))
            site.team_location_id = location.id
            added += 1
        else:
            if match.location_id is not None and (match.location_id not in locations or locations[match.location_id].archived_at):
                raise HTTPException(400, "Choose a location from this team's list.")
            site.team_location_id = match.location_id
    chosen = [site.team_location_id for site in visible if site.team_location_id in locations]
    if len(chosen) != len(set(chosen)):
        raise HTTPException(400, "Two sites on the net are matched to the same location.")
    record_team_history(db, team.id, "team.coverage_sites_matched", user, details={
        "net_id": net_id, "name": net.name, "sites": len(data.matches), "added": added})
    await db.commit()
    return await _net_response(db, net, access.team_timezone, await _open_locations(db, team.id), user)


# ========== RESULTS TYPED IN ==========

async def _managed_result(db, team_id, result_id, user, version):
    team, access = await _team_for(db, team_id, user, A.may_manage_locations, write=True)
    row = await db.get(TeamCoverageResult, result_id)
    if row is None or row.team_id != team.id:
        raise HTTPException(404, "Result not found.")
    check_version(row, version)
    return team, access, row


async def _values(db, team, access, data):
    locations = await _open_locations(db, team.id)
    if {data.from_location_id, data.to_location_id} - {None} - set(locations):
        raise HTTPException(400, "Choose a location from this team's list.")
    if data.tested_on > local_day(R.now(), access.team_timezone):
        raise HTTPException(422, "That date hasn't happened yet.")
    return data.model_dump(exclude={"version"})


async def _details(db, row):
    location = await db.get(TeamLocation, row.from_location_id)
    return {"result_id": row.id, "location_id": location.id, "name": location.name}


@router.get("/{team_id}/coverage/results", response_model=list[S.CoverageResultResponse])
async def list_results(team_id: int, db: Db, user: Viewer):
    """Every result typed in, newest test first, to correct."""
    team, _ = await _team_for(db, team_id, user, A.may_manage_locations)
    return [S.CoverageResultResponse.model_validate(row, from_attributes=True) for row in (await db.scalars(
        select(TeamCoverageResult).where(TeamCoverageResult.team_id == team.id)
        .order_by(TeamCoverageResult.tested_on.desc(), TeamCoverageResult.id.desc()))).all()]


@router.post("/{team_id}/coverage/results", response_model=S.CoverageResultResponse, status_code=201)
async def add_result(team_id: int, data: S.CoverageResultInput, db: Db, user: Viewer):
    """Type in one result from an older report, or a test made without a net."""
    team, access = await _team_for(db, team_id, user, A.may_manage_locations, write=True)
    row = TeamCoverageResult(team_id=team.id, **await _values(db, team, access, data), entered_by_id=user.id,
                             created_at=R.now(), version=1)
    db.add(row)
    await db.flush()
    record_team_history(db, team.id, "team.coverage_result_added", user, details=await _details(db, row))
    await db.commit()
    return S.CoverageResultResponse.model_validate(row, from_attributes=True)


@router.put("/{team_id}/coverage/results/{result_id}", response_model=S.CoverageResultResponse)
async def change_result(team_id: int, result_id: int, data: S.CoverageResultUpdate, db: Db, user: Viewer):
    """Correct a result that was typed in."""
    team, access, row = await _managed_result(db, team_id, result_id, user, data.version)
    for key, value in (await _values(db, team, access, data)).items():
        setattr(row, key, value)
    row.version += 1
    record_team_history(db, team.id, "team.coverage_result_changed", user, details=await _details(db, row))
    await db.commit()
    return S.CoverageResultResponse.model_validate(row, from_attributes=True)


@router.delete("/{team_id}/coverage/results/{result_id}", status_code=204)
async def remove_result(team_id: int, result_id: int, db: Db, user: Viewer, version: int = Query(ge=1)):
    """Remove a result that was typed in."""
    team, _, row = await _managed_result(db, team_id, result_id, user, version)
    record_team_history(db, team.id, "team.coverage_result_removed", user, details=await _details(db, row))
    await db.delete(row)
    await db.commit()
