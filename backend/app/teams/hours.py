"""Whose time counts toward a team, once (TEAM-MANAGEMENT-NOTES.md 5.5,
TEAM-ACTIVATION-CALLOUTS.md 5.19 "Hours, and the double-count trap").

A county may use these hours to document a grant match, so a figure that is
quietly wrong is worse than a missing one. Time that can't be tied to a
person, or has no recorded end, gives no hours and is listed with the reason.

Read-only. load_activities() is the seam for later reports: the activities
that started in a range of days, each with its people's time. It knows
nothing of purposes, Form 2 rows or export rounding.

- An activity is one net linked to the team, one tag board, or a net with
  every board that points at it. It belongs whole to the day it started, in
  the team's time zone. ARRL's Form 2 instructions
  (https://ares.arrl.org/aresform2instructions.pdf, update of 11-13-2024, read
  2026-12-22) ask for the number of events "this month" and their
  person-hours, and give no rule for an event that crosses into the next
  month. Keeping it whole counts it in one month only.
- A person's time in it is the union of their intervals, never the sum.
- Across activities a minute counts once: a board beats a net, and between
  two of the same kind the one that started earlier keeps it.
- Travel is carried beside the hours and is never part of them.
- A member's own "I was there" counts once the board's keeper confirms it.
- Time a member reports themselves (TeamTimeEntry) counts at once and is shown
  as reported. Entries with the same words, purpose and day are one activity.
  With a start and end it ranks below a net, so it adds only minutes no board
  or net has. With a total alone nobody can tell what it overlaps.

Everything is worked out in whole seconds and UTC. Each person's figure for an
activity is then cut to whole minutes, and every total is a sum of those, so
the totals add up by hand and never exceed the time on the clock.
"""
import calendar
import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import load_only

from app.audit import AUDIT_RETENTION_DAYS
from app.models import (
    AuditEvent, CheckIn, Net, NetRole, NetStatus, NetTemplate, StationStatus, TeamHistory, TeamMemberProfile,
    TeamMembership, TeamMemberTag, TeamTagBoard, TeamTimeEntry, User,
)
from app.services.account_duplicates import base_callsign
from app.services.demo_nets import real_nets
from app.services.long_stays import ASSUMED, CONFIRMED, LONG_STAY, row_states
from app.teams.constants import TEAMMATE_STAGES
from app.teams.maintenance import local_day
from app.teams.people import display_callsign, display_name
from app.utils import user_callsigns

BOARD, NET, REPORTED = "board", "net", "reported"
RANK = {BOARD: 0, NET: 1, REPORTED: 2}
OPEN_NET = (NetStatus.LOBBY, NetStatus.ACTIVE)
ENDED_NET = (NetStatus.CLOSED, NetStatus.ARCHIVED)

# ---------- Why somebody's time is not in the hours ----------
# missing: we know who, but not how long.
MISSING = {
    "still_tagged_in": "Tagged in with no departure time.",
    "net_open": "The net has not closed.",
    "no_close_time": "The net has no recorded close time.",
    "no_check_out_time": "Checked out with no time recorded.",
    "long_net": "On the net over 12 hours with no check-out recorded. Not counted until the time is confirmed.",
    "time_not_recorded": "Checked in with no time recorded.",
    "end_before_start": "The end time is before the start time.",
}
# unconfirmed: counted as logged. Net control was asked and hasn't confirmed it.
UNCONFIRMED = {
    "unconfirmed_stay": "On the net over 12 hours with no check-out recorded. Counted to the time logged until it's confirmed.",
}
# unresolved: we can't say whose time it is, or whether they were on the team.
UNRESOLVED = {
    "membership_unknown": "The record does not say whether they were on the team that day.",
    "dates_conflict": "Their joined or left date disagrees with the member status recorded for that day.",
    "entered_by_other": "Checked in by an account that was not net control.",
    "other_callsign": "Logged under a callsign other than their primary one.",
    "shared_callsign": "More than one record on the team has this callsign.",
    "account_not_linked": "The check-in belongs to an account that is not linked to their record.",
}
# not_counted: they were there and were not a teammate or a guest.
NOT_COUNTED = {
    "interested": "Interested, not yet on the team.",
    "historical": "No longer on the team that day.",
    "before_joining": "Before the date they joined.",
}
GONE = ("historical", "before_joining")


# ========== WHAT A REPORT GETS ==========

@dataclass
class PersonTime:
    """One person's share of one activity. minutes = board + net + reported."""
    person: dict  # membership_id, name, callsign
    external: bool
    minutes: int = 0
    board_minutes: int = 0
    net_minutes: int = 0
    reported_minutes: int = 0
    # Left out as already counted: by this activity's board, and by another activity.
    overlap_here_minutes: int = 0
    overlap_elsewhere_minutes: int = 0
    travel_minutes: int = 0


@dataclass
class Activity:
    key: str
    name: str
    started_at: datetime
    day: date
    open: bool
    net_id: int | None = None
    board_ids: list = field(default_factory=list)
    entries: list = field(default_factory=list)  # TeamTimeEntry; then it has no net or board
    people: list = field(default_factory=list)  # PersonTime, externals included
    # Each entry: the person, the source ("board", "net" or "reported"), a reason and its message.
    missing: list = field(default_factory=list)
    unconfirmed: list = field(default_factory=list)  # in the hours, unlike the others
    unresolved: list = field(default_factory=list)
    not_counted: list = field(default_factory=list)

    @property
    def team(self):
        return [row for row in self.people if not row.external]

    @property
    def externals(self):
        return [row for row in self.people if row.external]


# ========== PERIODS ==========

def parse_period(text):
    """(first day, last day) of 2026-12, 2026-Q4, 2026 or 2026-01-15..2026-02-03,
    both days included. ValueError for anything else."""
    if match := re.fullmatch(r"(\d{4})", text):
        year = int(match[1])
        return date(year, 1, 1), date(year, 12, 31)
    if match := re.fullmatch(r"(\d{4})-Q([1-4])", text):
        year, month = int(match[1]), int(match[2]) * 3
        return date(year, month - 2, 1), date(year, month, calendar.monthrange(year, month)[1])
    if match := re.fullmatch(r"(\d{4})-(\d{2})", text):
        first = date(int(match[1]), int(match[2]), 1)
        return first, first.replace(day=calendar.monthrange(first.year, first.month)[1])
    if match := re.fullmatch(r"(\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2})", text):
        first, last = date.fromisoformat(match[1]), date.fromisoformat(match[2])
        if first <= last:
            return first, last
    raise ValueError("Use a month (2026-12), quarter (2026-Q4), year (2026) or two dates (2026-01-15..2026-02-03).")


# ========== INTERVAL ARITHMETIC ==========

def merge(spans):
    """The union of (start, end) spans as disjoint spans in order."""
    merged = []
    for start, end in sorted(spans):
        if start >= end:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def share_out(spans):
    """Give each moment of one person to one source.

    spans: {(activity key, kind, external): [(start, end), ...]}. Returns
    {the same keys: [counted, overlap here, overlap elsewhere] in seconds}. The
    three add up to the source's own union."""
    shares = {source: [0, 0, 0] for source in spans}
    edges = []
    for source, own in spans.items():
        for start, end in merge(own):
            # A board beats a net, then the earlier start. The rest only makes a tie repeatable.
            rank = (RANK[source[1]], start, source[0], not source[2])
            edges += [(start, True, rank, source), (end, False, rank, source)]
    edges.sort(key=lambda edge: edge[0])
    present, previous = {}, None
    for at, begins, rank, source in edges:
        if present and at > previous:
            seconds = int((at - previous).total_seconds())
            seen = set()
            for position, (_, held) in enumerate(sorted((r, s) for s, r in present.items())):
                # Best source of its own activity: counted, or lost to another activity.
                # Any other source of an activity already seen overlaps within it.
                slot = 1 if held[0] in seen else 0 if position == 0 else 2
                shares[held][slot] += seconds
                seen.add(held[0])
        if begins:
            present[source] = rank
        else:
            del present[source]
        previous = at
    return shares


def _utc(value):
    # Net tables return naive UTC from SQLite. Whole seconds throughout.
    if value is None:
        return None
    value = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    return value.replace(microsecond=0)


# ========== WHO WAS ON THE TEAM, AND WHEN ==========
# A stage change is recorded with its old and new stage only in the activity
# log (teams/members.py::change_stage), which is pruned after
# AUDIT_RETENTION_DAYS. An approved application sets the stage and records no
# old one. Wherever the record has a gap the answer is "not known".

# A change and its log entry are written in one request.
SAME_CHANGE = timedelta(seconds=60)


def stage_timeline(member, changes, instant):
    """[(since, stage or None)] oldest first, from the record's creation.
    changes: [(at, old, new)], with None for both on an approved application."""
    created = _utc(member.created_at)
    # Ids are reused, so an older entry may be about a deleted record.
    changes = sorted((c for c in changes if c[0] >= created - timedelta(seconds=2)), key=lambda c: c[0])
    # The approval that made the record is its creation, not a change.
    changes = [c for c in changes if c[2] is not None or c[0] - created > SAME_CHANGE]
    changed = _utc(member.stage_changed_at)
    if changed is None:
        return [(created, None)]
    if abs(changed - (changes[-1][0] if changes else created)) > SAME_CHANGE:
        # The latest change has no entry, so nothing before it is known.
        return [(created, None), (changed, member.stage)]
    timeline, stage = [], member.stage
    for at, old, new in reversed(changes):
        # A different stage than the next entry expects: a change in between was not recorded.
        gap = new is not None and stage is not None and new != stage
        timeline.append((at, None if gap else stage or new))
        stage = old
    cutoff = _utc(instant) - timedelta(days=AUDIT_RETENTION_DAYS)
    if changes and created < cutoff:
        # Entries this old are gone, so an earlier change would not show.
        timeline += [(cutoff, stage), (created, None)]
    else:
        timeline.append((created, stage))
    return sorted(timeline, key=lambda step: step[0])


def stage_at(member, timeline, at):
    """The recorded stage at `at`, or None where the record has a gap. Before
    the record was made, its earliest known stage."""
    created = _utc(member.created_at)
    if at < created:
        return timeline[0][1]
    return [stage for since, stage in timeline if since <= at or since == created][-1]


def standing(member, timeline, at, zone):
    """"teammate", "external", a NOT_COUNTED key or an UNRESOLVED key.

    The dates staff enter (joined, left) are whole days. Where they and the
    recorded stages disagree, neither is preferred."""
    day, created = local_day(at, zone), _utc(member.created_at)
    joined, left = member.joined_on, member.historical_on if member.stage == "historical" else None
    if joined is not None and joined == created.date():
        # create_team stamps the UTC day, which is tomorrow on a US evening.
        joined = min(joined, local_day(created, zone))
    before_joining = joined is not None and day < joined
    if at >= created:
        stage = stage_at(member, timeline, at)
    else:
        # A record typed in after the fact, from a sign-in sheet or for a long-time member.
        # A guest's record is only ever made because they attended. Anyone else counts from
        # the day the record was made, or from the joined date staff entered.
        stage = first = timeline[0][1]
        if first != "external" and not (joined is None and day == local_day(created, zone)):
            if before_joining:
                return "before_joining"
            was_member = first in TEAMMATE_STAGES or (first == "historical" and left is not None and day <= left)
            stage = "active" if joined is not None and was_member else None
    if stage is None:
        return "before_joining" if before_joining else "membership_unknown"
    if stage in TEAMMATE_STAGES:
        return "dates_conflict" if before_joining or (left is not None and day > left) else "teammate"
    if stage == "historical" and left is not None and day <= left:
        return "dates_conflict"
    if stage != "historical" and joined is not None and not before_joining:
        # A guest or prospect that day, though staff say they had joined by then.
        return "dates_conflict"
    return stage


class Roster:
    """The team's records, and which of them a check-in row could be about."""

    def __init__(self, rows, changes, zone, instant):
        self.zone = zone
        self.members, self.people, self.timelines = {}, {}, {}
        self.by_account, self.primary = {}, {}
        self.by_callsign = defaultdict(list)
        for member, user, profile in rows:
            self.members[member.id] = member
            self.people[member.id] = dict(membership_id=member.id, name=display_name(member, user, profile),
                                          callsign=display_callsign(member, user, profile))
            self.timelines[member.id] = stage_timeline(member, changes[member.id], instant)
            self.primary[member.id] = _callsign(display_callsign(member, user, profile))
            if member.user_id is not None:
                self.by_account[member.user_id] = member.id
                known = user_callsigns(user) if user is not None else []
            else:
                known = [profile.callsign, profile.gmrs_callsign] if profile is not None else []
            for callsign in {base_callsign(value) for value in known if value} - {""}:
                self.by_callsign[callsign].append(member.id)

    def standing(self, member_id, at):
        return standing(self.members[member_id], self.timelines[member_id], at, self.zone)

    def match(self, row, control):
        """[(membership id, None or an UNRESOLVED key)] for a check-in row.

        The same care as teams/accountability.py (M1A part 4): a row's user_id
        is looked up from the callsign typed, and any account may type any
        callsign. checked_in_by_id is the account that entered it. So a row
        counts when the person's own account entered it, or net control did
        under the person's primary callsign. Extra and GMRS callsigns are not
        proof: a club or a family can share one. Unlike accountability, a role
        since given up still counts, because hours are read long after."""
        callsign, at = _callsign(row.callsign), _utc(row.checked_in_at)
        by_control = row.checked_in_by_id in control
        sharing = self.by_callsign.get(base_callsign(callsign or ""), [])
        if len(sharing) > 1:
            # Someone who had left, or had not joined, is not a candidate.
            sharing = [mid for mid in sharing if self.standing(mid, at) not in GONE]
        if row.user_id is not None:
            owner = self.by_account.get(row.user_id)
            if owner is None:
                return [(mid, "account_not_linked") for mid in sharing if self.members[mid].user_id is None]
            if row.checked_in_by_id == row.user_id:
                return [(owner, None)]
            if any(mid != owner for mid in sharing):
                return [(mid, "shared_callsign") for mid in sorted({owner, *sharing})]
            if not by_control:
                return [(owner, "entered_by_other")]
            return [(owner, None if callsign == self.primary[owner] else "other_callsign")]
        if len(sharing) != 1:
            return [(mid, "shared_callsign") for mid in sharing]
        only, = sharing
        # Often a member net control logged before they had an account.
        if not by_control:
            return [(only, "entered_by_other")]
        return [(only, None if callsign == self.primary[only] else "other_callsign")]


def _callsign(value):
    return (value or "").strip().upper() or None


async def load_stage_rosters(db, zones, instant):
    """Load the same identities and stage histories for all requested teams."""
    by_team = defaultdict(list)
    rows = await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .options(load_only(User.name, User.callsign, User.gmrs_callsign, User.callsigns, User.previous_callsigns),
                 load_only(TeamMemberProfile.first_name, TeamMemberProfile.last_name, TeamMemberProfile.callsign,
                           TeamMemberProfile.gmrs_callsign))
        .where(TeamMembership.team_id.in_(zones)).order_by(TeamMembership.id))
    for row in rows:
        by_team[row[0].team_id].append(row)
    changes = defaultdict(list)
    for at, details in await db.execute(
            select(AuditEvent.created_at, AuditEvent.details).where(
                AuditEvent.action == "team.membership_stage_changed", AuditEvent.target_type == "team",
                AuditEvent.target_id.in_(zones))):
        change = json.loads(details)
        changes[change["membership_id"]].append((_utc(at), *change["stage"]))
    for at, member_id in await db.execute(
            select(TeamHistory.created_at, TeamHistory.membership_id).where(
                TeamHistory.team_id.in_(zones), TeamHistory.action == "application.approved",
                TeamHistory.membership_id.is_not(None))):
        changes[member_id].append((_utc(at), None, None))
    return {team_id: Roster(by_team[team_id], changes, zone, instant) for team_id, zone in zones.items()}


async def load_stage_roster(db, team_id, zone, instant):
    return (await load_stage_rosters(db, {team_id: zone}, instant))[team_id]


# ========== THE TEAM'S ACTIVITIES ==========

async def _load_headers(db, team_id, zone):
    """Every activity of the team, with no people yet, and its nets by id."""
    # Never a demo, cancelled or unopened net. One the scheduler archived
    # unattended has neither a start nor a close.
    nets = {net.id: net for net in (await db.execute(
        select(Net.id, Net.name, Net.status, Net.started_at, Net.closed_at, Net.scheduled_start_time, Net.created_at,
               Net.long_stays_asked_at)
        .where(Net.team_id == team_id, real_nets(), or_(
            Net.status.in_(OPEN_NET),
            Net.status.in_(ENDED_NET) & or_(Net.started_at.is_not(None), Net.closed_at.is_not(None)))))).all()}
    # A sheet typed in later has arrivals from before its board was opened.
    arrivals = (select(TeamMemberTag.board_id, func.min(TeamMemberTag.in_at).label("first"))
                .where(TeamMemberTag.voided_at.is_(None), TeamMemberTag.pending.is_(False)).group_by(TeamMemberTag.board_id).subquery())
    boards = (await db.execute(
        select(TeamTagBoard.id, TeamTagBoard.name, TeamTagBoard.net_id, TeamTagBoard.opened_at,
               TeamTagBoard.closed_at, arrivals.c.first)
        .outerjoin(arrivals, arrivals.c.board_id == TeamTagBoard.id)
        .where(TeamTagBoard.team_id == team_id).order_by(TeamTagBoard.id))).all()

    found = {}

    def add(key, name, started_at, is_open, **ids):
        activity = found.get(key)
        if activity is None:
            activity = found[key] = Activity(key, name, started_at, None, is_open, **ids)
        activity.started_at = min(activity.started_at, started_at)
        activity.open = activity.open or is_open
        activity.day = local_day(activity.started_at, zone)
        return activity

    for net in nets.values():
        if net.status in ENDED_NET:
            # Closed from its lobby, a net takes its scheduled time as its start, which may be later.
            started_at = min(_utc(at) for at in (net.started_at, net.closed_at) if at is not None)
        else:
            started_at = _utc(net.started_at or net.scheduled_start_time or net.created_at)
        add(f"net-{net.id}", net.name, started_at, net.status in OPEN_NET, net_id=net.id)
    for board in boards:
        # A link to a net that is not counted, or not this team's, leaves the board on its own.
        key = f"net-{board.net_id}" if board.net_id in nets else f"board-{board.id}"
        started_at = min(_utc(at) for at in (board.opened_at, board.first) if at is not None)
        add(key, board.name, started_at, board.closed_at is None).board_ids.append(board.id)
    return found, nets


async def _load_entries(db, team_id, zone):
    """{key: Activity} of the time members reported themselves. The key is made
    from what the activity is, so it stays the same when an entry comes or goes
    and a monthly report keeps where it was counted."""
    found = {}
    for entry in (await db.scalars(select(TeamTimeEntry).where(TeamTimeEntry.team_id == team_id)
                                   .order_by(TeamTimeEntry.id))).all():
        same = f"{entry.day}|{entry.purpose}|{' '.join(entry.what.split()).casefold()}"
        key = f"time-{hashlib.sha256(same.encode()).hexdigest()[:16]}"
        if key not in found:
            found[key] = Activity(key, entry.what, entry_at(entry, zone), entry.day, False)
        found[key].entries.append(entry)
        found[key].started_at = min(found[key].started_at, entry_at(entry, zone))
    return found


def entry_at(entry, zone):
    """When it began, or noon of its day for a total."""
    return _utc(entry.started_at or datetime.combine(entry.day, time(12), ZoneInfo(zone)))


async def _load_rows(db, activities):
    """(check-ins, visits, {net id: accounts that were net control})."""
    net_ids = [a.net_id for a in activities if a.net_id is not None]
    board_ids = [board_id for a in activities for board_id in a.board_ids]
    check_ins = (await db.execute(
        select(CheckIn.id, CheckIn.net_id, CheckIn.user_id, CheckIn.callsign, CheckIn.checked_in_by_id, CheckIn.status,
               CheckIn.checked_in_at, CheckIn.checked_out_at, CheckIn.time_not_recorded,
               CheckIn.stay_confirmed_at)
        .where(CheckIn.net_id.in_(net_ids)).order_by(CheckIn.id))).all()
    # Named columns only, so no place or task is decrypted.
    visits = (await db.execute(
        select(TeamMemberTag.board_id, TeamMemberTag.membership_id, TeamMemberTag.en_route_at, TeamMemberTag.in_at,
               TeamMemberTag.out_at, TeamMemberTag.travel_minutes)
        .where(TeamMemberTag.board_id.in_(board_ids), TeamMemberTag.voided_at.is_(None), TeamMemberTag.pending.is_(False))
        .order_by(TeamMemberTag.id))).all()
    return check_ins, visits, await net_control(db, net_ids)


async def net_control(db, net_ids):
    # Net control: an NCS or Logger, and the managers who may keep any net's
    # log (permissions.py::_manager), other than a site administrator.
    control = defaultdict(set)
    for net_id, user_id in (await db.execute(
            select(NetRole.net_id, NetRole.user_id)
            .where(NetRole.net_id.in_(net_ids), NetRole.role.in_(("NCS", "LOGGER"))))).all():
        control[net_id].add(user_id)
    for net_id, *managers in (await db.execute(
            select(Net.id, Net.owner_id, NetTemplate.owner_id)
            .outerjoin(NetTemplate, NetTemplate.id == Net.template_id).where(Net.id.in_(net_ids)))).all():
        control[net_id].update(managers)
    for accounts in control.values():
        accounts.discard(None)
    return control


async def _overlapping(db, team_id, first, last):
    """(net ids, board ids) of the team with someone present in this window.
    Exact overlap is decided later; this only has to miss nothing."""
    first, last = first - timedelta(minutes=1), last + timedelta(minutes=1)
    net_ids = await db.scalars(
        select(CheckIn.net_id).join(Net, Net.id == CheckIn.net_id).where(
            Net.team_id == team_id, CheckIn.checked_in_at < last,
            func.coalesce(CheckIn.checked_out_at, Net.closed_at) > first).distinct())
    board_ids = await db.scalars(
        select(TeamMemberTag.board_id).join(TeamTagBoard, TeamTagBoard.id == TeamMemberTag.board_id).where(
            TeamTagBoard.team_id == team_id, TeamMemberTag.voided_at.is_(None), TeamMemberTag.pending.is_(False),
            TeamMemberTag.in_at < last, TeamMemberTag.out_at > first).distinct())
    return set(net_ids), set(board_ids)


# ========== ONE ROW TO AN INTERVAL ==========

# With no check-out of its own, a stay is taken to run to the close. That is
# fair for an evening net and wrong for one left open: on real data, that gave
# each station up to 170 hours. Past LONG_STAY (services/long_stays.py) net
# control is asked. Asked and not confirmed, the time stands as logged and is
# listed as unconfirmed; never asked, it is not counted (Brad, 2026-12-22).

def check_in_span(row, net, state):
    """((start, end), None or an UNCONFIRMED key), or (None, a MISSING key).
    state: the row's, from services/long_stays.py::row_states."""
    start, out, closed = _utc(row.checked_in_at), _utc(row.checked_out_at), _utc(net.closed_at)
    if row.time_not_recorded or start is None:
        return None, "time_not_recorded"
    if net.status in OPEN_NET:
        return None, "net_open"
    if out is None and row.status == StationStatus.CHECKED_OUT and state != CONFIRMED:
        # Until 2026-10-31 the row net control clicked got no time, and an
        # imported log has none. They left before the close, nobody knows when.
        return None, "no_check_out_time"
    if out is None and closed is None:
        return None, "no_close_time"
    # A station checked out while its log was corrected later left at the close.
    end = min(at for at in (out, closed) if at is not None)
    if start > end:
        return None, "end_before_start"
    # Waiting in the lobby isn't time on the net, and a lobby can be open for
    # days. A net closed from its lobby may carry a start after its close.
    began = _utc(net.started_at)
    if began is not None and (closed is None or began <= closed):
        start = max(start, began)
    span = (start, max(start, end))
    if state == ASSUMED and end - start > LONG_STAY:
        return (span, "unconfirmed_stay") if net.long_stays_asked_at is not None else (None, "long_net")
    return span, None


def visit_span(visit):
    """As check_in_span. (None, None) for somebody who never arrived."""
    if visit.in_at is None:
        return None, None
    if visit.out_at is None:
        return None, "still_tagged_in"
    start, end = _utc(visit.in_at), _utc(visit.out_at)
    return ((start, end), None) if start <= end else (None, "end_before_start")


# ========== ATTRIBUTION ==========

class _Tally:
    def __init__(self, roster):
        self.roster = roster
        self.spans = defaultdict(lambda: defaultdict(list))  # membership id -> source -> spans
        self.travel = defaultdict(int)  # (activity key, membership id, external) -> minutes
        self.untimed = defaultdict(int)  # the same: reported as a total, so not on the clock

    def note(self, activity, member_id, source, reason):
        listing, messages = next(pair for pair in (
            (activity.missing, MISSING), (activity.unconfirmed, UNCONFIRMED), (activity.unresolved, UNRESOLVED), (activity.not_counted, NOT_COUNTED))
            if reason in pair[1])
        entry = dict(self.roster.people[member_id], source=source, reason=reason, message=messages[reason])
        if entry not in listing:  # rechecks repeat it
            listing.append(entry)

    def add(self, activity, member_id, source, at, span, problem, travel=0, untimed=0):
        """Judged on the day each stay began. Someone who joins partway
        through an activity counts from their next stay."""
        status = self.roster.standing(member_id, at)
        if status not in ("teammate", "external"):
            self.note(activity, member_id, source, status)
            return
        external = status == "external"
        if travel:
            self.travel[activity.key, member_id, external] += travel
        if untimed:
            self.untimed[activity.key, member_id, external] += untimed
        if problem:
            self.note(activity, member_id, source, problem)
        if span:
            self.spans[member_id][activity.key, source, external].append(span)

    def add_rows(self, activities, nets, check_ins, visits, control):
        by_net = {a.net_id: a for a in activities if a.net_id is not None}
        by_board = {board_id: a for a in activities for board_id in a.board_ids}
        rows_of = defaultdict(list)
        for row in check_ins:
            rows_of[row.net_id].append(row)
        states = {row_id: stay.state for net_id, rows in rows_of.items() if nets[net_id].status in ENDED_NET
                  for row_id, stay in row_states(nets[net_id], rows).items()}
        for row in check_ins:
            net = nets[row.net_id]
            for member_id, problem in self.roster.match(row, control[row.net_id]):
                if problem:
                    # Not worth a second look for someone who was not on the team then.
                    status = self.roster.standing(member_id, _utc(row.checked_in_at))
                    self.note(by_net[row.net_id], member_id, NET, status if status in NOT_COUNTED else problem)
                else:
                    self.add(by_net[row.net_id], member_id, NET, _utc(row.checked_in_at),
                             *check_in_span(row, net, states.get(row.id)))
        for visit in visits:
            at = _utc(visit.in_at or visit.en_route_at)
            self.add(by_board[visit.board_id], visit.membership_id, BOARD, at, *visit_span(visit),
                     travel=visit.travel_minutes or 0)
        for activity in activities:
            for entry in activity.entries:
                timed = entry.started_at is not None
                self.add(activity, entry.membership_id, REPORTED, entry_at(entry, self.roster.zone),
                         (_utc(entry.started_at), _utc(entry.ended_at)) if timed else None, None,
                         travel=entry.travel_minutes, untimed=0 if timed else entry.minutes)

    def window(self):
        every = [span for sources in self.spans.values() for spans in sources.values() for span in spans]
        return (min(start for start, _ in every), max(end for _, end in every)) if every else None

    def fill(self, activities):
        by_key = {a.key: a for a in activities}
        seconds = defaultdict(lambda: {BOARD: 0, NET: 0, REPORTED: 0, "here": 0, "elsewhere": 0})
        for member_id, spans in self.spans.items():
            for (key, source, external), (counted, here, elsewhere) in share_out(spans).items():
                share = seconds[key, member_id, external]
                share[source] += counted
                share["here"] += here
                share["elsewhere"] += elsewhere
        for source, minutes in self.untimed.items():
            seconds[source][REPORTED] += minutes * 60
        for key, member_id, external in sorted({*seconds, *self.travel}):
            if key not in by_key:
                continue
            share = seconds[key, member_id, external]
            present = (share[BOARD] + share[NET]) // 60
            minutes = (share[BOARD] + share[NET] + share[REPORTED]) // 60
            by_key[key].people.append(PersonTime(
                self.roster.people[member_id], external, minutes=minutes, board_minutes=share[BOARD] // 60,
                net_minutes=present - share[BOARD] // 60, reported_minutes=minutes - present, overlap_here_minutes=share["here"] // 60,
                overlap_elsewhere_minutes=share["elsewhere"] // 60,
                travel_minutes=self.travel.get((key, member_id, external), 0)))


async def load_activities(db, team_id, zone, first, last, instant=None):
    """The team's activities that started on these days, oldest first, with
    each person's time. zone is the team's time zone name. The same number of queries whatever the size."""
    headers, nets = await _load_headers(db, team_id, zone)
    headers |= await _load_entries(db, team_id, zone)
    chosen = [a for a in headers.values() if first <= a.day <= last]
    if not chosen:
        return []
    tally = _Tally(await load_stage_roster(db, team_id, zone, instant or datetime.now(timezone.utc)))
    tally.add_rows(chosen, nets, *await _load_rows(db, chosen))
    window = tally.window()
    if window:
        # An activity outside the period can hold some of the same minutes. It
        # is read whole, so this report and that one agree on who keeps them.
        net_ids, board_ids = await _overlapping(db, team_id, *window)
        keys = {a.key for a in chosen}
        others = [a for a in headers.values() if a.key not in keys
                  and (a.net_id in net_ids or board_ids.intersection(a.board_ids)
                       or any(e.started_at is not None and _utc(e.started_at) < window[1] and _utc(e.ended_at) > window[0]
                              for e in a.entries))]
        tally.add_rows(others, nets, *await _load_rows(db, others))
    tally.fill(chosen)

    def attended(a):
        return a.people or a.missing or a.unresolved or a.not_counted

    # A lobby nobody on the team is in has not run.
    chosen = [a for a in chosen if a.board_ids or a.entries or nets[a.net_id].status != NetStatus.LOBBY or attended(a)]
    return sorted(chosen, key=lambda a: (a.started_at, a.key))


# ========== THE REPORT ==========

FIGURES = ("minutes", "board_minutes", "net_minutes", "reported_minutes", "overlap_here_minutes",
           "overlap_elsewhere_minutes", "travel_minutes")


def _figures(rows):
    return {name: sum(getattr(row, name) for row in rows) for name in FIGURES}


def _totals(rows):
    """people: those with time, not somebody listed only for travel."""
    present = {row.person["membership_id"] for row in rows
               if row.minutes or row.overlap_here_minutes or row.overlap_elsewhere_minutes}
    return dict(people=len(present), **_figures(rows))


def _by_person(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row.person["membership_id"]].append(row)
    return [dict(own[0].person, activities=len(own), **_figures(own)) for _, own in sorted(grouped.items())]


def _activity_response(activity, zone):
    def rows(people):
        return [dict(row.person, **_figures([row])) for row in people]

    return dict(key=activity.key, name=activity.name, net_id=activity.net_id, board_ids=activity.board_ids,
                started_at=activity.started_at.astimezone(ZoneInfo(zone)), date=activity.day, open=activity.open,
                people=rows(activity.team), missing=activity.missing, unconfirmed=activity.unconfirmed,
                unresolved=activity.unresolved,
                not_counted=activity.not_counted, entries=[dict(
                    id=e.id, membership_id=e.membership_id, what=e.what, purpose=e.purpose, day=e.day,
                    start=_clock(e.started_at, zone), end=_clock(e.ended_at, zone), minutes=e.minutes,
                    travel_minutes=e.travel_minutes, version=e.version) for e in activity.entries])


def _clock(value, zone):
    return value and _utc(value).astimezone(ZoneInfo(zone)).time()


def report(activities, zone, *, membership_id=None):
    """The whole result, or with membership_id the team totals and that one
    member's rows: nobody else's name, no guests, and no activity they were not in."""
    team = [row for a in activities for row in a.team]
    result = dict(whole_team=membership_id is None, totals=dict(activities=len(activities), **_totals(team)))
    if membership_id is None:
        guests = [row for a in activities for row in a.externals]
        return dict(
            **result, people=_by_person(team), external_totals=_totals(guests), externals=_by_person(guests),
            activities=[dict(_activity_response(a, zone), totals=_totals(a.team),
                             externals=[dict(row.person, **_figures([row])) for row in a.externals])
                        for a in activities])

    own = []
    for activity in activities:
        fields = _activity_response(activity, zone)
        for name in ("people", "missing", "unconfirmed", "unresolved", "not_counted"):
            fields[name] = [row for row in fields[name] if row["membership_id"] == membership_id]
        fields["entries"] = [row for row in fields["entries"] if row["membership_id"] == membership_id]
        if any(fields[name] for name in ("people", "missing", "unconfirmed", "unresolved", "not_counted")):
            own.append(fields)
    return dict(**result, people=[row for row in _by_person(team) if row["membership_id"] == membership_id],
                activities=own)


async def team_page_hours(db, team_id, zone, instant=None):
    """(this month, this year) for the team page, or (None, None) while the
    year has none, so a team that records nothing sees no figures."""
    today = local_day(instant or datetime.now(timezone.utc), zone)
    activities = await load_activities(db, team_id, zone, date(today.year, 1, 1), date(today.year, 12, 31), instant)
    year = sum(row.minutes for a in activities for row in a.team)
    month = sum(row.minutes for a in activities if a.day.month == today.month for row in a.team)
    return (round(month / 60, 1), round(year / 60, 1)) if year else (None, None)
