"""Member stations (home, vehicle, portable, deployable) and the roster's
Can do search (TEAM-MANAGEMENT-NOTES.md 5.9, 5.10; app/teams/stations.py).

Read like skills and changed like skills: the member on their own record and
roster staff over it (access.SKILLS in member_write_groups). The member page
lists a record's stations (members.py::member_response); these routes add,
change and remove one, and search the roster.

History rows name the fields changed, never their values.
"""
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app import schemas as S
from app.models import TeamStationConfig
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.routers.teams_members import _member
from app.teams import access as A
from app.teams.history import record_team_history
from app.teams.members import check_version, load_team_targets, now
from app.teams.stations import (
    BANDS, MODES, STATION_FIELDS, STATION_KINDS, changed_fields, match_member, ordered, station_response,
    stored_value,
)

router = APIRouter()


async def _writable(db, team_id, membership_id, user):
    """The record, if this viewer may change its stations; 403 otherwise."""
    team, access, member, _, _, target = await _member(db, team_id, membership_id, user, write=True)
    if A.SKILLS not in A.member_write_groups(access, target):
        raise HTTPException(403, "You do not have permission for this member action.")
    return team, member


async def _station(db, member, station_id):
    station = await db.scalar(select(TeamStationConfig).where(
        TeamStationConfig.id == station_id, TeamStationConfig.membership_id == member.id))
    if station is None:
        raise HTTPException(404, "Station not found.")
    return station


@router.post("/{team_id}/members/{membership_id}/stations", status_code=201, response_model=S.TeamStationResponse)
async def add_station(team_id: int, membership_id: int, data: S.TeamStationCreate, db: Db, user: Viewer):
    """Add a station to a record. Every field but kind and name is optional;
    a list left empty means not stated."""
    team, member = await _writable(db, team_id, membership_id, user)
    values = data.model_dump(exclude_unset=True)
    station = TeamStationConfig(membership_id=member.id, status="reported", created_at=now(), created_by_id=user.id,
                                bands="[]", modes="[]", power_sources="[]", version=1)
    for field in STATION_FIELDS:
        if field in values:
            setattr(station, field, stored_value(field, values[field]))
    db.add(station)
    await db.flush()
    record_team_history(db, team.id, "membership.station_added", user, member,
                        {"station_id": station.id, "fields": [f for f in STATION_FIELDS if f in values]})
    await db.commit()
    return station_response(station)


@router.patch("/{team_id}/members/{membership_id}/stations/{station_id}", response_model=S.TeamStationResponse)
async def update_station(team_id: int, membership_id: int, station_id: int, data: S.TeamStationUpdate,
                         db: Db, user: Viewer):
    """Change a station at the version the editor saw (409 if it changed since)."""
    team, member = await _writable(db, team_id, membership_id, user)
    station = await _station(db, member, station_id)
    check_version(station, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    for field in ("kind", "name", "bands", "modes", "power_sources"):
        if field in values and values[field] is None:
            raise HTTPException(422, f"{field} cannot be null.")
    changed = changed_fields(station, values)
    if not changed:
        return station_response(station)
    for field in changed:
        setattr(station, field, stored_value(field, values[field]))
    station.version += 1
    station.updated_at, station.updated_by_id = now(), user.id
    record_team_history(db, team.id, "membership.station_updated", user, member,
                        {"station_id": station.id, "fields": changed})
    await db.commit()
    return station_response(station)


@router.delete("/{team_id}/members/{membership_id}/stations/{station_id}")
async def remove_station(team_id: int, membership_id: int, station_id: int, data: S.TeamVersion,
                         db: Db, user: Viewer):
    """Remove a station at the version the editor saw."""
    team, member = await _writable(db, team_id, membership_id, user)
    station = await _station(db, member, station_id)
    check_version(station, data.version)
    await db.delete(station)
    record_team_history(db, team.id, "membership.station_removed", user, member, {"station_id": station_id})
    await db.commit()
    return {"id": station_id}


@router.get("/{team_id}/roster/can-do", response_model=S.TeamCanDoResponse)
async def can_do(team_id: int, db: Db, user: Viewer,
                 bands: list[str] = Query(default=[]), modes: list[str] = Query(default=[]),
                 kinds: list[str] = Query(default=[]), together: Literal["one", "across"] = "one"):
    """Roster staff: who can do the asked bands and modes, from their stations.

    together=one: a single station has all of them. together=across: the
    member's stations between them. kinds narrows the stations considered.
    Returns the matching records with the stations that matched, the records
    with nothing stated (never dropped as non-matching), and how many records
    on the roster this viewer may not search (outside a unit manager's units).
    """
    team, access = await _team_for(db, team_id, user, A.may_see_full_roster)
    try:
        bands, modes, kinds = ordered(bands, BANDS), ordered(modes, MODES), ordered(kinds, STATION_KINDS)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    searched, not_searched = [], 0
    for membership, _u, _p, target, *_rest in (await load_team_targets(db, team.id)).values():
        groups = A.member_read_groups(access, target)
        if not groups:
            continue
        if A.SKILLS in groups:
            searched.append((membership.id, target))
        else:
            not_searched += 1
    by_member = {}
    if searched:
        rows = (await db.scalars(select(TeamStationConfig).where(
            TeamStationConfig.membership_id.in_([mid for mid, _ in searched])).order_by(TeamStationConfig.id))).all()
        for row in rows:
            by_member.setdefault(row.membership_id, []).append(station_response(row))

    matches, not_stated = [], []
    for membership_id, _ in searched:
        result, stations = match_member(by_member.get(membership_id, []), bands=bands, modes=modes, kinds=kinds,
                                        together=together == "one")
        if result == "match":
            matches.append({"membership_id": membership_id,
                            "stations": [{"id": s["id"], "name": s["name"], "kind": s["kind"]} for s in stations]})
        elif result == "not_stated":
            not_stated.append(membership_id)

    def same_without_support(other):
        return A.may_see_full_roster(other) and all(
            A.SKILLS in A.member_read_groups(other, target) for _, target in searched)
    await _support_read(db, access, user, team, "station search", same_without_support)
    return {"matches": matches, "not_stated": not_stated, "not_searched": not_searched}
