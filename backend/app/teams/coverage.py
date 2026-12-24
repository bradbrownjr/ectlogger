"""Which of the team's locations reach each other by radio (M4-5,
TEAM-MANAGEMENT-NOTES.md 5.6; Brad, 2026-12-23).

Worked out on each read from the nets linked to the team, never stored: a
correction to a net corrects this. A net's site counts for a location once a
team administrator has matched the two. The other source is a result typed in
from an older report (TeamCoverageResult), which is shown as entered by hand.

What the results say, and don't:
- Direction is never guessed. Two-way means both ends heard each other on the
  channel, or one logged the other's check-in (site_coverage.check_in_contacts).
- A pair with no result was not tested. It is never called "no path".
- The newest result for a pair and channel decides the status. Older ones stay
  listed under it, so a path that was lost shows when it last worked.
- One relay in between is looked for, as on a net's own coverage page.

Who sees it: a location's coverage follows the location (access.py, "TEAM
LOCATIONS"). A member reads the supported locations, and no path to one that
isn't, so an EMA's full list is never told by its paths.
"""
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select

from app.models import (
    CanHearReport, CheckIn, CoverageAccess, CoverageContact, CoverageSite, Frequency, Net, NetStatus,
    TeamCoverageResult,
)
from app.services.check_in_columns import format_frequency
from app.services.demo_nets import real_nets
from app.services.location_coordinates import parse_coordinates
from app.services.site_coverage import CheckInIn, ReportIn, check_in_contacts, parse_excluded_frequency_ids
from app.services.station_place import station_place_key
from app.teams import access as A
from app.teams import locations as R
from app.teams.maintenance import local_day

# From this end: both ways, this end heard the other, the other heard this
# end, and for a repeater or a result typed in, tried without success.
TWO_WAY, HEARD, HEARD_BY, NOT_REACHED = "two_way", "heard", "heard_by", "not_reached"
OPPOSITE = {TWO_WAY: TWO_WAY, HEARD: HEARD_BY, HEARD_BY: HEARD, NOT_REACHED: NOT_REACHED}
# On one day, the better result is the one to show.
BEST = {TWO_WAY: 3, HEARD: 2, HEARD_BY: 2, NOT_REACHED: 1}

LOCATION, SITE, STATION, OUTSIDE, REPEATER = "location", "site", "station", "outside", "repeater"
HUB_TYPES = ("eoc",)
RAN = (NetStatus.ACTIVE, NetStatus.CLOSED, NetStatus.ARCHIVED)
# A net's site type, as a location's.
GRID_SQUARE = re.compile(r"^[A-R]{2}\d{2}([A-X]{2}(\d{2})?)?$", re.IGNORECASE)
SITE_TO_LOCATION_TYPE = {"office": "ema_office", "infrastructure": "repeater_site"}


@dataclass(frozen=True)
class End:
    """One end of a path. key: a location's id, or the name in capitals."""
    kind: str
    key: object
    name: str = field(compare=False)


@dataclass
class Path:
    near: End
    far: End
    channel: str | None
    result: str
    on: date
    net: tuple | None = None  # (id, name)
    entry: TeamCoverageResult | None = None
    radios: list = field(default_factory=list)  # at the near end
    note: str | None = None


# ========== FROM THE TEAM'S NETS ==========

async def _by_net(db, columns, model, net_ids):
    found = defaultdict(list)
    for row in (await db.execute(select(*columns).where(model.net_id.in_(net_ids)).order_by(model.id))).all():
        found[row.net_id].append(row)
    return found


async def linked_nets(db, team_id):
    """The team's nets that ran and have sites, newest first."""
    return (await db.execute(select(
        Net.id, Net.name, Net.status, Net.started_at, Net.scheduled_start_time, Net.created_at,
        Net.coverage_excluded_frequency_ids).where(
            Net.team_id == team_id, real_nets(), Net.status.in_(RAN),
            Net.id.in_(select(CoverageSite.net_id)))
        .order_by(Net.id.desc()))).all()


def net_day(net, zone):
    return local_day(net.started_at or net.scheduled_start_time or net.created_at, zone)


def _radio(row):
    if not (row.radio_placement or row.radio_model or row.power):
        return None
    return dict(callsign=row.callsign.upper(), radio_placement=row.radio_placement, radio_model=row.radio_model,
                power=row.power)


async def net_paths(db, team_id, locations, zone):
    """Every path the team's nets logged from a matched site, both ends' view."""
    nets = await linked_nets(db, team_id)
    ids = [net.id for net in nets]
    if not ids:
        return []
    sites = await _by_net(db, (CoverageSite.id, CoverageSite.net_id, CoverageSite.name, CoverageSite.site_type,
                               CoverageSite.team_location_id), CoverageSite, ids)
    # Only a net with a matched site can say anything about a location.
    nets = [net for net in nets if any(site.team_location_id in locations for site in sites[net.id])]
    ids = [net.id for net in nets]
    check_ins = await _by_net(db, (
        CheckIn.id, CheckIn.net_id, CheckIn.callsign, CheckIn.coverage_site_id, CheckIn.user_id, CheckIn.checked_in_by_id,
        CheckIn.frequency_id, CheckIn.checked_in_at, CheckIn.checked_out_at, CheckIn.time_not_recorded,
        CheckIn.operating_position, CheckIn.status, CheckIn.location, CheckIn.radio_placement, CheckIn.radio_model,
        CheckIn.power), CheckIn, ids)
    reports = await _by_net(db, (CanHearReport.net_id, CanHearReport.reporter_check_in_id,
                                 CanHearReport.heard_check_in_id, CanHearReport.frequency_id), CanHearReport, ids)
    contacts = await _by_net(db, (
        CoverageContact.net_id, CoverageContact.reporter_check_in_id, CoverageContact.frequency_id, CoverageContact.callsign,
        CoverageContact.station, CoverageContact.two_way), CoverageContact, ids)
    tries = await _by_net(db, (CoverageAccess.net_id, CoverageAccess.reporter_check_in_id, CoverageAccess.target_site_id,
                               CoverageAccess.reached, CoverageAccess.note), CoverageAccess, ids)
    channels = {row.id: format_frequency(row) or None for row in (await db.execute(select(
        Frequency.id, Frequency.frequency, Frequency.mode, Frequency.network, Frequency.talkgroup))).all()}
    paths = []
    for net in nets:
        paths += _one_net(net, net_day(net, zone), locations, {site.id: site for site in sites[net.id]},
                          check_ins[net.id], reports[net.id], contacts[net.id], tries[net.id], channels)
    return paths


def _one_net(net, on, locations, sites, check_ins, reports, contacts, tries, channels):
    rows = {row.id: row for row in check_ins}
    excluded = parse_excluded_frequency_ids(net.coverage_excluded_frequency_ids)

    def site_end(site):
        if site.team_location_id in locations:
            return End(LOCATION, site.team_location_id, locations[site.team_location_id].name)
        return End(REPEATER if site.site_type == "infrastructure" else SITE, site.name.upper(), site.name)

    def end_of(row):
        site = sites.get(row.coverage_site_id)
        return site_end(site) if site is not None else End(STATION, row.callsign.upper(), row.callsign.upper())

    # A station rechecked on another channel at the same spot has a row per
    # channel, and the radio may have been typed on only one of them.
    radio_at = {}
    for row in check_ins:
        radio = _radio(row)
        if radio is not None:
            radio_at[station_place_key(row.callsign, row.coverage_site_id, row.operating_position, row.status, row.location)] = radio

    def radio_of(row):
        return _radio(row) or radio_at.get(station_place_key(
            row.callsign, row.coverage_site_id, row.operating_position, row.status, row.location))

    # ---------- Who heard whom ----------
    logged = check_in_contacts(CheckInIn(
        row.id, row.callsign, row.coverage_site_id, row.user_id, row.checked_in_by_id, row.frequency_id,
        row.checked_in_at, row.checked_out_at, bool(row.time_not_recorded)) for row in check_ins)
    edges = [ReportIn(r.reporter_check_in_id, r.heard_check_in_id, r.frequency_id) for r in reports] + logged
    edges += [ReportIn(r.heard_check_in_id, r.reporter_check_in_id, r.frequency_id) for r in logged]
    heard = defaultdict(list)  # (near, far, channel) -> radios at the near end, whoever heard whom
    said = set()  # (listener, heard, channel)
    for edge in edges:
        a, b = rows.get(edge.reporter_check_in_id), rows.get(edge.heard_check_in_id)
        if a is None or b is None or edge.frequency_id in excluded:
            continue
        near, far = end_of(a), end_of(b)
        if near == far:
            continue
        said.add((near, far, edge.frequency_id))
        for this, other, row in ((near, far, a), (far, near, b)):
            radio = radio_of(row)
            radios = heard[this, other, edge.frequency_id]
            if radio is not None and radio not in radios:
                radios.append(radio)
    paths = []
    for (near, far, frequency_id), radios in heard.items():
        if near.kind != LOCATION:
            continue
        there, back = (near, far, frequency_id) in said, (far, near, frequency_id) in said
        paths.append(Path(near, far, channels.get(frequency_id), TWO_WAY if there and back else HEARD if there else HEARD_BY,
                          on, (net.id, net.name), radios=radios))

    # ---------- Stations outside the net, and repeaters ----------
    for contact in contacts:
        row = rows.get(contact.reporter_check_in_id)
        name = contact.station or contact.callsign
        if row is None or not name or contact.frequency_id in excluded or end_of(row).kind != LOCATION:
            continue
        paths.append(Path(end_of(row), End(OUTSIDE, name.upper(), name), channels.get(contact.frequency_id),
                          TWO_WAY if contact.two_way else HEARD, on, (net.id, net.name), radios=[r for r in [radio_of(row)] if r]))
    for attempt in tries:
        row, target = rows.get(attempt.reporter_check_in_id), sites.get(attempt.target_site_id)
        if row is None or target is None or end_of(row).kind != LOCATION:
            continue
        near, far, result = end_of(row), site_end(target), TWO_WAY if attempt.reached else NOT_REACHED
        paths.append(Path(near, far, None, result, on, (net.id, net.name), radios=[r for r in [radio_of(row)] if r], note=attempt.note))
        if far.kind == LOCATION:
            paths.append(Path(far, near, None, result, on, (net.id, net.name), note=attempt.note))
    return paths


# ========== TYPED IN BY HAND ==========

async def hand_paths(db, team_id, locations):
    paths = []
    for row in (await db.scalars(select(TeamCoverageResult).where(
            TeamCoverageResult.team_id == team_id).order_by(TeamCoverageResult.id))).all():
        if row.from_location_id not in locations or (row.to_location_id is not None and row.to_location_id not in locations):
            continue
        near = End(LOCATION, row.from_location_id, locations[row.from_location_id].name)
        far = (End(LOCATION, row.to_location_id, locations[row.to_location_id].name) if row.to_location_id is not None
               else End(OUTSIDE, row.to_text.upper(), row.to_text))
        radio = dict(callsign=None, radio_placement=row.radio_placement, radio_model=row.radio_model, power=row.power)
        radios = [radio] if any(radio.values()) else []
        paths.append(Path(near, far, row.channel, row.result, row.tested_on, entry=row, radios=radios, note=row.note))
        if far.kind == LOCATION:
            # The radio typed is the first end's, so the far end's view leaves it out.
            paths.append(Path(far, near, row.channel, OPPOSITE[row.result], row.tested_on, entry=row, note=row.note))
    return paths


# ========== THE TEAM'S VIEW ==========

def newest(paths):
    """{(near, far, channel): [the paths, newest first]}"""
    found = defaultdict(list)
    for path in paths:
        found[path.near, path.far, (path.channel or "").casefold()].append(path)
    for same in found.values():
        same.sort(key=lambda path: (path.on, BEST[path.result]), reverse=True)
    return found


def summarize(locations, paths, *, readable):
    """[(location, status, last tested, relays, every result)], locations in name
    order. readable(location): whether this viewer may be told it exists.

    The status comes from every path, so everyone reads the same one; a path
    or a relay the viewer may not be told about is then left out. A teammate
    can read "relay" with no name beside it, never a wrong "no path".

    status: hub (an EOC, which the others are measured against), repeater (it is
    reached, and isn't measured against anything), two_way,
    relay, one_way, no_path (tested, and nothing reached a hub), untested, or
    tested when the team has no EOC on its list to measure against."""
    grouped = newest(paths)
    hubs = {key for key, loc in locations.items() if loc.location_type in HUB_TYPES}

    def told(end):
        return end.kind != LOCATION or readable(locations[end.key])

    both_ways, any_way = defaultdict(set), defaultdict(set)
    for (near, far, _), same in grouped.items():
        if same[0].result == TWO_WAY:
            both_ways[near.kind, near.key].add(far)
            both_ways[far.kind, far.key].add(near)
        if same[0].result in (TWO_WAY, HEARD, HEARD_BY):
            any_way[near.key].add(far)
    result = []
    for location in sorted((loc for loc in locations.values() if readable(loc)), key=R.sort_key):
        own = [same for (near, _, _), same in grouped.items() if near.key == location.id]
        mine = both_ways[LOCATION, location.id]
        reached = {far.key for far in mine if far.kind == LOCATION}
        relays = []
        if location.id in hubs:
            status = "hub"
        elif location.location_type == "repeater_site":
            status = "repeater"
        elif not own:
            status = "untested"
        elif not hubs:
            status = "tested"
        elif reached & hubs:
            status = "two_way"
        else:
            # A repeater isn't somebody who can pass a message on.
            relays = [end for hub in hubs for end in mine & both_ways[LOCATION, hub]
                      if end.kind != REPEATER and not (end.kind == LOCATION and locations[end.key].location_type == "repeater_site")]
            heard = {far.key for far in any_way[location.id] if far.kind == LOCATION}
            status = "relay" if relays else "one_way" if heard & hubs else "no_path"
        last = max((same[0].on for same in own), default=None)
        own = [path for same in own for path in same if told(path.far)]
        own.sort(key=lambda path: (path.far.kind != LOCATION, path.far.name.casefold(), path.channel or ""))
        own.sort(key=lambda path: path.on, reverse=True)
        result.append((location, status, last, sorted({end.name for end in relays if told(end)}), own))
    return result


def path_response(path, *, details, repeaters=frozenset()):
    # A repeater on the team's own list is still a repeater, which is its own channel.
    listed = path.far.kind == LOCATION and path.far.key in repeaters
    return dict(
        to_kind=REPEATER if listed else path.far.kind, to_location_id=path.far.key if path.far.kind == LOCATION else None, to_name=path.far.name,
        channel=path.channel, channel_key=(path.channel or "").casefold(), result=path.result, tested_on=path.on,
        net_id=path.net[0] if path.net else None, net_name=path.net[1] if path.net else None,
        entry_id=path.entry.id if path.entry else None, source=path.entry.source if path.entry else None,
        radios=path.radios,
        # A note can say where the key is or which door was open.
        note=path.note if details else None)


def coverage_position(location, *, details):
    """Coordinates for the map, after applying the location's visibility."""
    if not details and not R.member_can_read(location):
        return None
    point = parse_coordinates(location.coordinates)
    if point is None:
        return None
    lat, lon = point
    if not details:
        lat, lon = round(lat, 2), round(lon, 2)
    return dict(lat=lat, lon=lon, approximate=not details)


async def team_coverage(db, access):
    """The whole page, as this viewer may read it."""
    details = A.may_see_location_details(access)
    locations = {key: loc for key, loc in (await R.team_locations(db, access.team_id)).items() if loc.archived_at is None}
    paths = await net_paths(db, access.team_id, locations, access.team_timezone) + await hand_paths(db, access.team_id, locations)
    repeaters = {key for key, loc in locations.items() if loc.location_type == "repeater_site"}
    rows = summarize(locations, paths, readable=lambda loc: details or R.member_can_read(loc))
    return dict(
        has_hub=any(status == "hub" for _, status, *_ in rows), may_manage=A.may_manage_locations(access),
        may_see_details=details,
        locations=[dict(
            id=loc.id, name=loc.name, location_type=loc.location_type, is_supported=bool(loc.is_supported), status=status,
            last_tested=last, relays=relays, paths=[path_response(path, details=details, repeaters=repeaters) for path in own],
            coordinates=loc.coordinates if details else None, position=coverage_position(loc, details=details))
            for loc, status, last, relays, own in rows])


# ========== MATCHING A NET'S SITES ==========

def suggestion(site, locations):
    """The location of the same name, for a person to confirm. Never applied by itself."""
    def plain(text):
        return " ".join("".join(c if c.isalnum() else " " for c in text.casefold()).split())
    wanted = plain(site.name)
    return next((loc.id for loc in sorted(locations.values(), key=R.sort_key) if plain(loc.name) == wanted), None)


def location_from_site(site, *, private):
    """A location's fields from a net's site. private: whether the person may
    read the site's address, notes and other columns on the net."""
    point = f"{site.latitude}, {site.longitude}" if site.latitude is not None and site.longitude is not None else None
    # A site keeps its town (or grid square) apart from its street address.
    address, place = site.address if private else None, site.location
    if place and GRID_SQUARE.match(place):
        point = point or place
    elif place and place.casefold() not in (address or "").casefold():
        address = f"{address}, {place}" if address else place
    kind = SITE_TO_LOCATION_TYPE.get(site.site_type, site.site_type)
    return dict(
        name=site.name, location_type=kind if kind in R.LOCATION_TYPES else "other", address=address[:255] if address else None,
        coordinates=point, notes=site.notes if private else None,
        details=json.loads(site.details) if private and site.details else None, is_supported=bool(site.is_supported))
