"""Who checked in for which county on a section's nets: totals for one net,
several, or a date range (TEAM-MANAGEMENT-NOTES.md 5.22, 5.23).

- A check-in is one station on one net. Three nets a station joined are three
  check-ins, and a recheck on the same net is counted apart. "Different
  stations" counts each callsign once over everything shown.
- A station's last answer on a net is the one counted.
- Counts belong to the county, not to the team covering it today, so earlier
  nets are there when a team joins the section.
- Read from the check-ins every time. Nothing is stored.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.models import CheckIn, Net, NetStatus
from app.services.demo_nets import real_nets
from app.services.queued_check_ins import as_utc
from app.services.section_check_ins import KINDS

HELD = (NetStatus.LOBBY, NetStatus.ACTIVE, NetStatus.CLOSED, NetStatus.ARCHIVED)


@dataclass
class Line:
    """One county, agency, or kind of station with no county."""
    name: str
    county_id: int | None = None
    listed: bool = False  # on the section's list, so shown with no check-ins too
    by_net: dict = field(default_factory=lambda: defaultdict(dict))  # net id -> {callsign: row}
    rechecks: int = 0

    def summary(self):
        rows = [row for net in self.by_net.values() for row in net.values()]
        return dict(
            name=self.name, county_id=self.county_id, listed=self.listed, check_ins=len(rows),
            nets=len(self.by_net), rechecks=self.rechecks,
            remote=sum(bool(row.represents_remote) for row in rows),
            kinds={kind: sum((row.represents_as or "general") == kind for row in rows) for kind in KINDS},
            stations=sorted({sign for net in self.by_net.values() for sign in net}),
            remote_stations=sorted({sign for net in self.by_net.values() for sign, row in net.items() if row.represents_remote}))


async def nets_between(db, team_id, first, last, zone):
    """The team's nets that were held, by the day they started in its time zone."""
    lower = datetime.combine(first, time.min, ZoneInfo(zone)).astimezone(timezone.utc)
    upper = datetime.combine(last + timedelta(days=1), time.min, ZoneInfo(zone)).astimezone(timezone.utc)
    return (await db.scalars(select(Net).where(
        Net.team_id == team_id, Net.status.in_(HELD), real_nets(), Net.started_at >= lower, Net.started_at < upper)
        .order_by(Net.started_at, Net.id))).all()


async def _rows(db, net_ids):
    if not net_ids:
        return []
    return (await db.execute(select(
        CheckIn.id, CheckIn.net_id, CheckIn.callsign, CheckIn.is_recheck, CheckIn.represents, CheckIn.represents_county_id,
        CheckIn.represents_as, CheckIn.represents_remote,
    ).where(CheckIn.net_id.in_(net_ids)).order_by(CheckIn.checked_in_at, CheckIn.id))).all()


def _sign(row):
    return row.callsign.strip().upper()


async def tally(db, pairs, nets):
    """pairs: county_sheets.county_teams. Returns the totals and one line per
    county (with none too), then per agency not on the list, then the rest."""
    lines, by_county, by_name = [], {}, {}
    for county, team in pairs:
        line = Line((county or team).name, county.id if county else None, listed=True)
        lines.append(line)
        if county is not None:
            by_county[county.id] = line
        for name in filter(None, (county and county.name, team and team.name)):
            by_name.setdefault(name.casefold(), line)
    others, iss, general = {}, Line(KINDS["iss"]), Line("General")

    def line_for(row):
        if row.represents_county_id in by_county:
            return by_county[row.represents_county_id]
        if row.represents:
            key = row.represents.casefold()
            return by_name.get(key) or others.setdefault(key, Line(row.represents))
        return iss if row.represents_as == "iss" else general

    rows = await _rows(db, [net.id for net in nets])
    # The last row wins, and says where the station's rechecks are counted.
    last, seen = {}, defaultdict(int)
    for row in rows:
        last[(row.net_id, _sign(row))] = row
        seen[(row.net_id, _sign(row))] += 1
    for (net_id, sign), row in last.items():
        line = line_for(row)
        line.by_net[net_id][sign] = row
        line.rechecks += seen[(net_id, sign)] - 1
    everything = [*lines, *sorted(others.values(), key=lambda line: line.name.casefold()),
                  *(line for line in (iss, general) if line.by_net)]
    per_net = defaultdict(int)
    for net_id, _ in last:
        per_net[net_id] += 1
    return dict(
        check_ins=len(last), stations=len({sign for _, sign in last}), rechecks=len(rows) - len(last),
        counties_heard=sum(bool(line.by_net) for line in lines), counties=len(lines),
        lines=[line.summary() for line in everything],
        nets=[dict(id=net.id, name=net.name, started_at=as_utc(net.started_at), check_ins=per_net[net.id]) for net in nets])


async def county_nets(db, county, team, nets):
    """One county's own check-ins on each net, for its team's page."""
    names = {name.casefold() for name in (county and county.name, team and team.name) if name}
    own = defaultdict(dict)
    last = {}
    for row in await _rows(db, [net.id for net in nets]):
        last[(row.net_id, _sign(row))] = row
    for (net_id, sign), row in last.items():
        if (county is not None and row.represents_county_id == county.id) or (
                row.represents_county_id is None and (row.represents or "").casefold() in names):
            own[net_id][sign] = row
    return [dict(id=net.id, name=net.name, started_at=as_utc(net.started_at), check_ins=[
        dict(callsign=sign, kind=row.represents_as, remote=row.represents_remote)
        for sign, row in sorted(own[net.id].items())]) for net in nets]


def _count(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"


def plain_text(title, data, zone):
    """The totals as short lines of plain ASCII, to paste into a Winlink message."""
    local = ZoneInfo(zone)
    kinds = {kind: sum(line["kinds"][kind] for line in data["lines"]) for kind in KINDS}
    out = [title, ""]
    for net in data["nets"]:
        out.append(f"{net['started_at'].astimezone(local):%m/%d %H%M} {net['name']}: {_count(net['check_ins'], 'check-in')}")
    out += ["", f"Nets: {len(data['nets'])}", f"Check-ins: {data['check_ins']}",
            *(f"  {label}: {kinds[kind]}" for kind, label in KINDS.items() if kinds[kind]), f"Different stations: {data['stations']}",
            f"Rechecks: {data['rechecks']}", f"Counties heard: {data['counties_heard']} of {data['counties']}", ""]
    # -R is how nets already write it ("KC1SSY-R").
    signs = lambda line: ", ".join(sign + "-R" * (sign in line["remote_stations"]) for sign in line["stations"])  # noqa: E731
    out += [f"{line['name']}: {line['check_ins']}" + (f" ({signs(line)})" if line["stations"] else "")
            for line in data["lines"] if line["check_ins"]]
    missing = [line["name"] for line in data["lines"] if line["listed"] and not line["check_ins"]]
    if missing:
        out += ["", "No check-ins: " + ", ".join(missing)]
    if any(line["remote_stations"] for line in data["lines"]):
        out += ["", "-R: remote on this net." if len(data["nets"]) == 1 else "-R: remote on at least one of these nets."]
    out += ["", f"Times are {zone}."]
    text = "\r\n".join(out) + "\r\n"
    return text.encode("ascii", "replace").decode()


def csv_rows(data):
    yield ["For", "Check-ins", "Nets", "Different stations", "Rechecks", "Remote", *KINDS.values(), "Callsigns"]
    for line in data["lines"]:
        yield [line["name"], line["check_ins"], line["nets"], len(line["stations"]), line["rechecks"], line["remote"],
               *line["kinds"].values(), " ".join(line["stations"])]
    yield ["Total", data["check_ins"], len(data["nets"]), data["stations"], data["rechecks"]]
