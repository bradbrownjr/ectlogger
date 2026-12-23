"""Teams M4-1: whose time counts, once (app/teams/hours.py).

Each sample is worked by hand in a comment. Times are written in the team's
zone, America/New_York, unless a test says UTC. Synthetic data only.
"""
import json
import random
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import event, select

from app.models import (
    AuditEvent, CheckIn, Net, NetRole, NetStatus, NetTemplate, StationStatus,
    TeamMembership, TeamMemberTag, TeamPolicySetting, TeamTagBoard, User,
)
from app.teams import hours as H
from app.teams.access import load_team_access
from app.teams.members import change_stage
from app.teams.service import create_team
from tests.test_teams_custom_fields import build, call

pytestmark = pytest.mark.asyncio
ZONE = "America/New_York"
LONG_AGO = datetime(2025, 1, 1, tzinfo=timezone.utc)


def local(text):
    """"03-10 19:00" in 2026, or with a year, as UTC."""
    text = text if text.startswith("20") else "2026-" + text
    return datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(ZONE)).astimezone(timezone.utc)


# ========== THE WORLD ==========

class World:
    def __init__(self, db, team, lead):
        self.db, self.team, self.lead, self.count = db, team, lead, 0

    async def person(self, callsign, *, account=True, stage="active", created=LONG_AGO, joined=None, **extra):
        from app.models import TeamMemberProfile
        self.count += 1
        user = None
        if account:
            user = User(email=f"p{self.count}@example.com", callsign=callsign, name=f"Person {self.count}",
                        is_active=True)
            self.db.add(user)
            await self.db.flush()
        member = TeamMembership(team_id=self.team.id, user_id=user.id if user else None, stage=stage,
                                created_at=created, stage_changed_at=created, joined_on=joined, **extra)
        self.db.add(member)
        await self.db.flush()
        self.db.add(TeamMemberProfile(membership_id=member.id, email_mode="own", first_name=f"Person {self.count}",
                                      callsign=None if account else callsign))
        await self.db.flush()
        return SimpleNamespace(user=user, member=member, callsign=callsign, id=member.id)

    async def net(self, start, end, *, status=NetStatus.CLOSED, team=True, **extra):
        net = Net(name="Net", owner_id=self.lead.id, status=status, team_id=self.team.id if team else None,
                  started_at=local(start) if start else None, closed_at=local(end) if end else None, **extra)
        self.db.add(net)
        await self.db.flush()
        return net

    async def check_in(self, net, person, at, out=None, *, by="control", **extra):
        by_id = {"control": self.lead.id, "self": person.user and person.user.id}.get(by, by)
        fields = dict(net_id=net.id, user_id=person.user.id if person.user else None, callsign=person.callsign,
                      name="x", location="x", checked_in_by_id=by_id, checked_in_at=local(at),
                      checked_out_at=local(out) if out else None,
                      status=StationStatus.CHECKED_OUT if out else StationStatus.CHECKED_IN)
        self.db.add(CheckIn(**{**fields, **extra}))
        await self.db.flush()

    async def board(self, opened, closed=None, *, net=None):
        board = TeamTagBoard(team_id=self.team.id, name="Board", opened_at=local(opened),
                             closed_at=local(closed) if closed else None, net_id=net.id if net else None)
        self.db.add(board)
        await self.db.flush()
        return board

    async def visit(self, board, person, arrived, left=None, **extra):
        self.count += 1
        state = "out" if left else "in" if arrived else "en_route"
        fields = dict(board_id=board.id, membership_id=person.id, ordinal=self.count, state=state,
                      in_at=local(arrived) if arrived else None, out_at=local(left) if left else None)
        self.db.add(TeamMemberTag(**{**fields, **extra}))
        await self.db.flush()

    async def load(self, period="2026"):
        await self.db.commit()
        return await H.load_activities(self.db, self.team.id, ZONE, *H.parse_period(period))


async def use_zone(db, team):
    row = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == "timezone"))
    row.value = json.dumps(ZONE)
    await db.flush()


@pytest.fixture
async def w(db, owner):
    team = await create_team(db, owner, name="County")
    await use_zone(db, team)
    return World(db, team, owner)


def row_of(activity, person):
    row, = [row for row in activity.people if row.person["membership_id"] == person.id]
    return row


def minutes(activity, person):
    row = row_of(activity, person)
    return row.minutes, row.board_minutes, row.net_minutes, row.overlap_here_minutes, row.overlap_elsewhere_minutes


def reasons(listing, person=None):
    return [entry["reason"] for entry in listing if person is None or entry["membership_id"] == person.id]


# ========== ONE ACTIVITY ==========

async def test_board_and_its_net_are_one_occasion(w):
    # Board 18:00 to 21:00 = 180. Net 19:00 to 20:30 = 90, all of it on the board.
    # One activity, 180 minutes, 90 left out.
    # The second person was only on the net, 19:10 to 20:00 = 50 (left early).
    # The third arrived late, 20:00 to 21:00 on the board = 60, and checked in at
    # 19:30 from the road: 19:30 to 20:00 = 30 more, 20:00 to 20:30 = 30 left out.
    a, b, c = [await w.person(cs) for cs in ("KC1AAAA", "KC1BBBB", "KC1CCCC")]
    net = await w.net("03-10 19:00", "03-10 20:30")
    board = await w.board("03-10 18:00", "03-10 21:00", net=net)
    await w.visit(board, a, "03-10 18:00", "03-10 21:00", travel_minutes=40)
    await w.check_in(net, a, "03-10 19:00", by="self")
    await w.check_in(net, b, "03-10 19:10", "03-10 20:00")
    await w.visit(board, c, "03-10 20:00", "03-10 21:00")
    await w.check_in(net, c, "03-10 19:30")
    activity, = await w.load()
    assert (activity.key, activity.board_ids, activity.day) == (f"net-{net.id}", [board.id], date(2026, 3, 10))
    assert activity.started_at == local("03-10 18:00") and not activity.open
    assert minutes(activity, a) == (180, 180, 0, 90, 0)
    assert minutes(activity, b) == (50, 0, 50, 0, 0)
    assert minutes(activity, c) == (90, 60, 30, 30, 0)
    # Travel sits beside the hours: 180 + 50 + 90 = 320, not 360.
    totals = H.report([activity], ZONE)["totals"]
    assert (totals["minutes"], totals["travel_minutes"], totals["people"], totals["activities"]) == (320, 40, 3, 1)
    assert not activity.missing and not activity.unresolved and not activity.not_counted


async def test_transfer_coming_back_and_recheck(w):
    # Visits 09:00 to 10:00, 10:00 to 11:30 (moved to another place with a new
    # tag) and 13:00 to 14:00 (came back): 60 + 90 + 60 = 210.
    a = await w.person("KC1AAAA")
    board = await w.board("03-10 09:00", "03-10 15:00")
    for arrived, left in (("09:00", "10:00"), ("10:00", "11:30"), ("13:00", "14:00")):
        await w.visit(board, a, f"03-10 {arrived}", f"03-10 {left}")
    # A voided visit counts for nothing, and neither does the trip there.
    await w.visit(board, a, "03-10 14:00", "03-10 15:00", voided_at=LONG_AGO, travel_minutes=99)
    b = await w.person("KC1BBBB")
    await w.visit(board, b, None, en_route_at=local("03-10 09:00"), travel_minutes=20)
    # Net 19:00 to 21:00. In 19:00 to 19:20, rechecked 19:40 on one channel and
    # 20:00 on another, never out: 20 + 80 = 100, not 20 + 80 + 60.
    net = await w.net("03-11 19:00", "03-11 21:00")
    await w.check_in(net, a, "03-11 19:00", "03-11 19:20")
    await w.check_in(net, a, "03-11 19:40", is_recheck=True)
    await w.check_in(net, a, "03-11 20:00", is_recheck=True)
    day, evening = await w.load()
    assert minutes(day, a) == (210, 210, 0, 0, 0) and row_of(day, a).travel_minutes == 0
    assert (row_of(day, b).minutes, row_of(day, b).travel_minutes) == (0, 20)
    assert not day.missing
    assert minutes(evening, a) == (100, 0, 100, 0, 0)


# ========== ACROSS ACTIVITIES ==========

async def test_three_sources_at_once(w):
    # Net 1 19:00 to 21:00 (120), net 2 19:30 to 20:30 (60), a board of its
    # own 20:00 to 22:00 (120). The clock says 19:00 to 22:00 = 180.
    # Board 120. Net 1 started first, so it keeps 19:00 to 20:00 = 60 and loses
    # 60 to the board. Net 2 loses 30 to net 1 and 30 to the board.
    a = await w.person("KC1AAAA")
    one, two = await w.net("03-10 19:00", "03-10 21:00"), await w.net("03-10 19:30", "03-10 20:30")
    board = await w.board("03-10 20:00", "03-10 22:00")
    await w.check_in(two, a, "03-10 19:30")
    await w.check_in(one, a, "03-10 19:00")
    await w.visit(board, a, "03-10 20:00", "03-10 22:00")
    activities = {activity.key: activity for activity in await w.load()}
    assert minutes(activities[f"net-{one.id}"], a) == (60, 0, 60, 0, 60)
    assert minutes(activities[f"net-{two.id}"], a) == (0, 0, 0, 0, 60)
    assert minutes(activities[f"board-{board.id}"], a) == (120, 120, 0, 0, 0)


async def test_overlap_across_a_period_boundary_counts_once(w):
    # December's net runs 23:00 to 01:00 (120) and January's board 00:30 to 02:00
    # (90). The board keeps 00:30 to 01:00, so December's net has 90. Each
    # month's report, run alone, must know about the other.
    a = await w.person("KC1AAAA")
    net = await w.net("2025-12-31 23:00", "01-01 01:00")
    board = await w.board("01-01 00:30", "01-01 02:00")
    await w.check_in(net, a, "2025-12-31 23:00")
    await w.visit(board, a, "01-01 00:30", "01-01 02:00")
    december, = await w.load("2025-12")
    january, = await w.load("2026-01")
    assert (december.key, december.day) == (f"net-{net.id}", date(2025, 12, 31))
    assert minutes(december, a) == (90, 0, 90, 0, 30)
    assert minutes(january, a) == (90, 90, 0, 0, 0)
    assert [x.key for x in await w.load("2025-Q4")] == [december.key]
    assert [x.key for x in await w.load("2025-12-31..2026-01-01")] == [december.key, january.key]


async def test_an_earlier_net_in_another_period_is_read_whole(w):
    # Net 1 is December's: 18:00 to 19:30, then again 19:30 to 00:30, one stay
    # from 18:00. Net 2 is January's by its own start, though the check-in in its
    # lobby was at 23:50 in December; its time begins at 00:00. Net 1 started first
    # and keeps the overlap, 00:00 to 00:30, so net 2 has 00:30 to 01:00 = 30.
    a = await w.person("KC1AAAA")
    one, two = await w.net("2025-12-31 18:00", "01-01 00:30"), await w.net("01-01 00:00", "01-01 01:00")
    await w.check_in(one, a, "2025-12-31 18:00", "2025-12-31 19:30")
    await w.check_in(one, a, "2025-12-31 19:30")
    await w.check_in(two, a, "2025-12-31 23:50")
    december, = await w.load("2025-12")
    january, = await w.load("2026-01")
    assert minutes(december, a)[0] == 390 and minutes(january, a) == (30, 0, 30, 0, 30)


async def test_a_sheet_typed_in_later_belongs_to_the_day_it_happened(w):
    # Opened in the app on February 2 for a session on January 28, 10:00 to 12:00.
    a = await w.person("KC1AAAA")
    board = await w.board("02-02 09:00", "02-02 09:30")
    await w.visit(board, a, "01-28 10:00", "01-28 12:00")
    activity, = await w.load("2026-01")
    assert activity.day == date(2026, 1, 28) and minutes(activity, a)[0] == 120
    assert await w.load("2026-02") == []


# ========== THE CLOCK ==========

async def test_daylight_saving_changes(w):
    # 2026-03-08: 02:00 becomes 03:00, so 01:00 to 04:00 is 2 hours.
    # 2026-11-01: 02:00 becomes 01:00, so 00:00 to 04:00 is 5 hours.
    a = await w.person("KC1AAAA")
    for day, start in (("03-08", "01:00"), ("11-01", "00:00")):
        board = await w.board(f"{day} {start}", f"{day} 04:00")
        await w.visit(board, a, f"{day} {start}", f"{day} 04:00")
    assert [minutes(activity, a)[0] for activity in await w.load()] == [120, 300]
    # The last evening of a month, on both sides of a change, by the team's
    # clock: 23:30 on October 31 is already November in UTC.
    await w.net("10-31 23:30", "11-01 00:15")
    assert [x.day for x in await w.load("2026-10")] == [date(2026, 10, 31)]


async def test_whole_minutes_never_exceed_the_clock(w):
    # Board 10:00:50 to 10:02:20 = 90 s, net to 10:03:00 = 40 s more: 130 s = 2 minutes.
    a = await w.person("KC1AAAA")
    net = await w.net("03-10 10:00", "03-10 10:03")
    board = await w.board("03-10 10:00", "03-10 10:03", net=net)
    await w.visit(board, a, "03-10 10:00:50", "03-10 10:02:20")
    await w.check_in(net, a, "03-10 10:01")
    activity, = await w.load()
    assert minutes(activity, a) == (2, 1, 1, 1, 0)


# ========== TIME NOBODY RECORDED ==========

async def test_missing_times_give_no_hours_and_are_listed(w):
    people = [await w.person(f"KC1AAA{letter}") for letter in "ABCDEFG"]
    tagged, open_net, unwritten, no_out, backwards, corrected, closeless = people
    board = await w.board("03-10 18:00", "03-10 21:00")
    await w.visit(board, tagged, "03-10 18:00", travel_minutes=30, open_at_close=True)
    running = await w.net("03-11 19:00", None, status=NetStatus.ACTIVE)
    await w.check_in(running, open_net, "03-11 19:00", "03-11 19:30")
    net = await w.net("03-12 19:00", "03-12 20:00")
    await w.check_in(net, unwritten, "03-12 20:00", time_not_recorded=True)
    # What a checked-out station looked like before 2026-10-31. Never run to the close.
    await w.check_in(net, no_out, "03-12 19:00", status=StationStatus.CHECKED_OUT)
    await w.check_in(net, backwards, "03-12 19:30", "03-12 19:10")
    # Checked out two days later while the log was corrected: to the close, 60.
    await w.check_in(net, corrected, "03-12 19:00", "03-14 08:00")
    legacy = await w.net("03-13 19:00", None)
    await w.check_in(legacy, closeless, "03-13 19:00")
    first, second, third, fourth = await w.load()
    assert reasons(first.missing) == ["still_tagged_in"]
    assert (row_of(first, tagged).minutes, row_of(first, tagged).travel_minutes) == (0, 30)
    assert second.open and reasons(second.missing) == ["net_open"] and not second.people
    assert {e["membership_id"]: e["reason"] for e in third.missing} == {
        unwritten.id: "time_not_recorded", no_out.id: "no_check_out_time", backwards.id: "end_before_start"}
    assert [row.person["membership_id"] for row in third.people] == [corrected.id]
    assert minutes(third, corrected)[0] == 60
    assert reasons(fourth.missing) == ["no_close_time"] and not fourth.people


async def test_nets_that_do_not_count(w):
    a = await w.person("KC1AAAA")
    away = User(email="x@example.com", callsign="KC1XXXX", is_active=True)
    w.db.add(away)
    ids = []
    for extra in (dict(is_demo=True), dict(status=NetStatus.CANCELLED), dict(status=NetStatus.DRAFT),
                  dict(status=NetStatus.SCHEDULED), dict(team=False)):
        net = await w.net("03-10 19:00", "03-10 20:00", **extra)
        await w.check_in(net, a, "03-10 19:00")
        ids.append(net.id)
    # Archived by the scheduler because nobody opened it, and an empty lobby.
    await w.net(None, None, status=NetStatus.ARCHIVED, scheduled_start_time=local("03-10 19:00"))
    await w.net(None, None, status=NetStatus.LOBBY, scheduled_start_time=local("03-10 19:00"))
    assert await w.load() == []
    # A control, and a board whose net does not count: the board is still real.
    good = await w.net("03-10 21:00", "03-10 22:00", status=NetStatus.ARCHIVED)
    await w.check_in(good, a, "03-10 21:00")
    board = await w.board("03-10 19:00", "03-10 20:00", net=await w.db.get(Net, ids[0]))
    await w.visit(board, a, "03-10 19:00", "03-10 19:45")
    assert [(x.key, minutes(x, a)[0]) for x in await w.load()] == [(f"board-{board.id}", 45), (f"net-{good.id}", 60)]


# ========== WHO WAS ON THE TEAM ==========

async def test_joining_and_leaving_during_the_year(w):
    # Monthly nets of 60 minutes on the 10th, January to June.
    joined = await w.person("KC1AAAA", created=local("03-05 12:00"), joined=date(2026, 3, 1))
    unsaid = await w.person("KC1BBBB", created=local("03-05 12:00"))
    left = await w.person("KC1CCCC", stage="historical", historical_disposition="left",
                          historical_on=date(2026, 4, 1))
    left.member.stage_changed_at = local("04-02 09:00")
    former = await w.person("KC1DDDD", account=False, stage="historical", historical_disposition="left",
                            historical_on=date(2026, 2, 28), created=local("05-01 09:00"), joined=date(2015, 5, 2))
    w.db.add(AuditEvent(action="team.membership_stage_changed", target_type="team", target_id=w.team.id,
                        created_at=local("04-02 09:00"),
                        details=json.dumps({"membership_id": left.id, "stage": ["active", "historical"]})))
    for month in range(1, 7):
        net = await w.net(f"0{month}-10 19:00", f"0{month}-10 20:00")
        for person in (joined, unsaid, left, former):
            await w.check_in(net, person, f"0{month}-10 19:00")
    activities = await w.load()

    def months(person):
        return [activity.day.month for activity in activities for row in activity.team
                if row.person["membership_id"] == person.id and row.minutes == 60]

    assert months(joined) == [3, 4, 5, 6]
    assert months(unsaid) == [3, 4, 5, 6]
    assert months(left) == [1, 2, 3]
    assert months(former) == [1, 2]
    january, *_, june = activities
    assert reasons(january.not_counted) == ["before_joining"]
    assert reasons(january.unresolved) == ["membership_unknown"] and january.unresolved[0]["membership_id"] == unsaid.id
    assert reasons(june.not_counted) == ["historical", "historical"]
    # April 10: recorded as gone on both dates. May 10, the record of the
    # former member exists and says so. March 10 fell after they left.
    assert reasons(activities[2].unresolved, former) == ["membership_unknown"]


async def test_stage_history_from_the_real_change(w):
    # change_stage writes the history this reads. A guest who becomes a trainee today.
    guest = await w.person("KC1AAAA", stage="external")
    await change_stage(w.db, guest.member, {"stage": "trainee"}, w.lead, await load_team_access(w.db, w.team, w.lead))
    now = datetime.now(timezone.utc)
    timeline = H.stage_timeline(guest.member, [
        (event_.created_at.replace(tzinfo=timezone.utc) if event_.created_at.tzinfo is None else event_.created_at,
         *json.loads(event_.details)["stage"])
        for event_ in await w.db.scalars(select(AuditEvent))], now)
    assert [stage for _, stage in timeline] == ["external", "trainee"]
    assert H.standing(guest.member, timeline, now - timedelta(days=30), ZONE) == "external"
    assert H.standing(guest.member, timeline, now + timedelta(minutes=2), ZONE) == "teammate"


@pytest.mark.parametrize("changes, changed, expected", [
    # Nothing recorded since the record was made.
    ([], "2025-01-01 00:00", ["active"]),
    # The last change left no entry.
    ([], "2026-02-01 00:00", [None, "active"]),
    # Approved applications record no earlier stage.
    ([("2026-02-01 00:00", None, None)], "2026-02-01 00:00", [None, "active"]),
    ([("2026-02-01 00:00", None, None), ("2026-03-01 00:00", "trainee", "active")], "2026-03-01 00:00",
     [None, "trainee", "active"]),
    # An entry that doesn't lead to the next one leaves the time between unknown.
    ([("2026-02-01 00:00", "interested", "trainee"), ("2026-03-01 00:00", "reserve", "active")], "2026-03-01 00:00",
     ["interested", None, "active"]),
    # An entry from before the record was made is about a deleted record with the same id.
    ([("2024-02-01 00:00", "active", "historical")], "2025-01-01 00:00", ["active"]),
])
async def test_stage_timeline(changes, changed, expected):
    def utc(text):
        return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)

    member = SimpleNamespace(created_at=LONG_AGO, stage_changed_at=utc(changed), stage="active")
    timeline = H.stage_timeline(member, [(utc(at), old, new) for at, old, new in changes], utc("2026-06-01 00:00"))
    assert [stage for _, stage in timeline] == expected


async def test_pruned_activity_log_leaves_early_years_unknown():
    # The log keeps three years. In 2029 a 2025 record's stage before mid-2026 is not known.
    member = SimpleNamespace(created_at=LONG_AGO, stage="reserve", joined_on=None, historical_on=None,
                             stage_changed_at=datetime(2028, 1, 1, tzinfo=timezone.utc))
    timeline = H.stage_timeline(member, [(member.stage_changed_at, "active", "reserve")],
                                datetime(2029, 6, 1, tzinfo=timezone.utc))
    assert [stage for _, stage in timeline] == [None, "active", "reserve"]
    assert H.standing(member, timeline, local("2025-06-01 12:00"), ZONE) == "membership_unknown"
    assert H.standing(member, timeline, local("2027-06-01 12:00"), ZONE) == "teammate"


async def test_dates_that_disagree_are_listed(w):
    # On the roster as active since 2025, with a joined date of March 1. And a
    # guest whose joined date says they were on the team.
    a = await w.person("KC1AAAA", joined=date(2026, 3, 1))
    b = await w.person("KC1BBBB", stage="external", joined=date(2026, 1, 1))
    net = await w.net("02-10 19:00", "02-10 20:00")
    await w.check_in(net, a, "02-10 19:00")
    await w.check_in(net, b, "02-10 19:00")
    activity, = await w.load()
    assert reasons(activity.unresolved) == ["dates_conflict"] * 2 and not activity.people


async def test_founder_on_the_evening_the_team_was_made(w):
    # create_team stamps the UTC day. 21:00 in Maine is the next day in UTC.
    a = await w.person("KC1AAAA", created=local("03-10 21:00"), joined=date(2026, 3, 11))
    net = await w.net("03-10 21:30", "03-10 22:00")
    await w.check_in(net, a, "03-10 21:30")
    activity, = await w.load()
    assert minutes(activity, a)[0] == 30


async def test_guests_and_prospects_are_not_in_the_team_total(w):
    # Teammate 60, guest 120 from a sheet typed in a week later, prospect 60.
    a = await w.person("KC1AAAA")
    guest = await w.person(None, account=False, stage="external", created=local("03-17 09:00"))
    prospect = await w.person("KC1BBBB", stage="interested")
    board = await w.board("03-10 18:00", "03-10 21:00")
    await w.visit(board, a, "03-10 18:00", "03-10 19:00")
    await w.visit(board, guest, "03-10 18:00", "03-10 20:00", travel_minutes=15)
    await w.visit(board, prospect, "03-10 18:00", "03-10 19:00")
    activity, = await w.load()
    result = H.report([activity], ZONE)
    assert (result["totals"]["minutes"], result["totals"]["people"], result["totals"]["travel_minutes"]) == (60, 1, 0)
    assert (result["external_totals"]["minutes"], result["external_totals"]["travel_minutes"]) == (120, 15)
    assert [row["membership_id"] for row in result["externals"]] == [guest.id]
    assert reasons(activity.not_counted) == ["interested"]


# ========== WHOSE CHECK-IN IT IS ==========

async def test_who_entered_the_check_in(w):
    names = ("own", "logger", "stepped", "template", "typed", "relay", "extra", "unlinked")
    people = {name: await w.person(f"KC1AA{chr(65 + i)}Z") for i, name in enumerate(names)}
    stranger = await w.person("KC1SSSS", stage="external")
    schedule = NetTemplate(name="S", owner_id=people["own"].user.id)
    w.db.add(schedule)
    await w.db.flush()
    net = await w.net("03-10 19:00", "03-10 20:00", template_id=schedule.id)
    for name, role, active in (("logger", "LOGGER", True), ("stepped", "NCS", False), ("relay", "RELAY", True)):
        w.db.add(NetRole(net_id=net.id, user_id=people[name].user.id, role=role, is_active=active))
    at = "03-10 19:00"
    await w.check_in(net, people["own"], at, by="self")
    await w.check_in(net, people["logger"], at, by=people["stepped"].user.id)
    await w.check_in(net, people["stepped"], at, by=people["logger"].user.id)
    await w.check_in(net, people["template"], at, by=people["own"].user.id)
    await w.check_in(net, people["typed"], at, by=people["relay"].user.id)
    await w.check_in(net, people["relay"], at, by=stranger.user.id)
    await w.check_in(net, people["extra"], at, callsign="WS1CLUB")
    await w.check_in(net, people["unlinked"], at, user_id=None)
    activity, = await w.load()
    assert {row.person["membership_id"] for row in activity.people} == {
        people[name].id for name in ("own", "logger", "stepped", "template", "unlinked")}
    assert {name: reasons(activity.unresolved, person) for name, person in people.items()
            if reasons(activity.unresolved, person)} == {
        "typed": ["entered_by_other"], "relay": ["entered_by_other"], "extra": ["other_callsign"]}


async def test_time_before_the_net_started_is_not_counted(w):
    # Net 19:00-20:00. Days early in the lobby: 60. 18:50-19:30: 30. In and out before it began: 0.
    days, early, gone = [await w.person(f"KC1EE{letter}Z") for letter in "ABC"]
    net = await w.net("03-10 19:00", "03-10 20:00")
    await w.check_in(net, days, "03-08 09:00")
    await w.check_in(net, early, "03-10 18:50", "03-10 19:30")
    await w.check_in(net, gone, "03-10 18:40", "03-10 18:50")
    # Closed from its lobby, with its later scheduled time as the start: 18:30-18:45 is 15.
    lobby = await w.net("03-11 19:00", "03-11 18:45")
    await w.check_in(lobby, days, "03-11 18:30")
    first, second = await w.load()
    minutes = {row.person["membership_id"]: row.minutes for row in first.people}
    assert (minutes[days.id], minutes[early.id], minutes.get(gone.id, 0)) == (60, 30, 0)
    assert [row.minutes for row in second.people] == [15]
    assert not (first.missing or first.unresolved or second.missing or second.unresolved)


async def test_a_net_left_open_never_asked_about(w):
    # Open 03-10 08:00 to 03-12 08:00. 12 hours to the close counts and a minute more is listed;
    # a recorded check-out counts at any length: 08:00 to 22:00 is 840.
    left_open, limit, recorded, after = [await w.person(f"KC1LL{letter}Z") for letter in "ABCD"]
    net = await w.net("03-10 08:00", "03-12 08:00")
    await w.check_in(net, left_open, "03-11 19:59")
    await w.check_in(net, limit, "03-11 20:00")
    await w.check_in(net, recorded, "03-10 08:00", "03-10 22:00")
    await w.check_in(net, after, "03-10 08:00", "03-12 09:00")  # while correcting the log
    activity, = await w.load()
    assert {row.person["membership_id"]: row.minutes for row in activity.people} == {limit.id: 720, recorded.id: 840}
    assert reasons(activity.missing, left_open) == reasons(activity.missing, after) == ["long_net"]
    # Asked about and not confirmed: counted as logged, and listed. 03-11 19:59 to the close is 721;
    # 03-10 08:00 to the close is 2880.
    net.long_stays_asked_at = local("03-12 08:00")
    activity, = await w.load()
    assert {row.person["membership_id"]: row.minutes for row in activity.people} == {
        left_open.id: 721, limit.id: 720, recorded.id: 840, after.id: 2880}
    assert not activity.missing
    assert reasons(activity.unconfirmed, left_open) == reasons(activity.unconfirmed, after) == ["unconfirmed_stay"]
    assert len(activity.unconfirmed) == 2


async def test_a_confirmed_long_stay_counts(w):
    # Confirmed to the close, 08:00 to 08:00 the next day: 1440, and nothing left to fix.
    member = await w.person("KC1MMMM")
    net = await w.net("03-10 08:00", "03-11 08:00")
    await w.check_in(net, member, "03-10 08:00", stay_confirmed_at=local("03-11 09:00"))
    activity, = await w.load()
    assert row_of(activity, member).minutes == 1440
    assert not (activity.missing or activity.unconfirmed)


async def test_older_team_nets_are_asked_about_once(w, monkeypatch):
    from app.services import long_stays
    from app.teams.long_stays import ask_about_older_team_nets
    sent = []

    async def record(bind, nets_by_user):
        sent.append(nets_by_user)
    monkeypatch.setattr(long_stays, "_send_questions", record)
    member = await w.person("KC1QQQQ")
    first, second = [await w.net(f"03-{day} 08:00", f"03-{day + 1} 08:00") for day in (10, 14)]
    evening = await w.net("03-20 19:00", "03-20 20:00")
    other = await w.net("03-22 08:00", "03-23 08:00", team=False)
    for net, at in ((first, "03-10 08:00"), (second, "03-14 08:00"), (evening, "03-20 19:00"), (other, "03-22 08:00")):
        await w.check_in(net, member, at)
    await w.db.commit()
    # Inside the hour after its close, a net is left to that close.
    assert await ask_about_older_team_nets(w.db, local("03-11 08:30")) == []
    assert await ask_about_older_team_nets(w.db, local("04-01 08:00")) == [first.id, second.id]
    assert sent == [{w.lead.id: [first.id, second.id]}]
    assert await ask_about_older_team_nets(w.db, local("04-01 08:00")) == []
    # Linked later, it is asked about then.
    other.team_id = w.team.id
    await w.db.commit()
    assert await ask_about_older_team_nets(w.db, local("04-01 08:00")) == [other.id]


async def test_logged_by_callsign_before_they_had_an_account(w):
    # 60 minutes entered by net control; the same row from anyone else is listed.
    member = await w.person("KC1NNNN")
    stranger = await w.person("KC1SSSS")
    first = await w.net("03-10 19:00", "03-10 20:00")
    await w.check_in(first, member, "03-10 19:00", user_id=None)
    second = await w.net("03-11 19:00", "03-11 20:00")
    await w.check_in(second, member, "03-11 19:00", user_id=None, by=stranger.user.id)
    counted, refused = await w.load()
    assert [(row.person["membership_id"], row.minutes) for row in counted.people] == [(member.id, 60)]
    assert not refused.people and reasons(refused.unresolved, member) == ["entered_by_other"]


async def test_no_account_and_shared_callsigns(w):
    alone = await w.person("KC1AAAA", account=False)
    portable = await w.person("KC1BBBB", account=False)
    typed = await w.person("KC1CCCC", account=False)
    linked_elsewhere = await w.person("KC1DDDD", account=False)
    family = [await w.person("KC1FFFF", account=False) for _ in range(2)]
    parent = await w.person("KC1PPPP")
    child = await w.person("KC1PPPP", account=False)
    gone = await w.person("KC1GGGG", account=False, stage="historical", historical_disposition="other",
                          historical_on=date(2025, 6, 1))
    again = await w.person("KC1GGGG", account=False)
    account = User(email="d@example.com", callsign="KC1DDDD", is_active=True)
    w.db.add(account)
    await w.db.flush()
    net = await w.net("03-10 19:00", "03-10 20:00")
    at = "03-10 19:00"
    await w.check_in(net, alone, at, callsign=" kc1aaaa ")
    await w.check_in(net, portable, at, callsign="KC1BBBB/M")
    await w.check_in(net, typed, at, by=account.id)
    await w.check_in(net, linked_elsewhere, at, user_id=account.id)
    await w.check_in(net, family[0], at)
    await w.check_in(net, parent, at)  # net control typed it: parent or child?
    await w.check_in(net, again, at)
    activity, = await w.load()
    # A former member with the callsign is no longer a candidate.
    assert {row.person["membership_id"] for row in activity.people} == {alone.id, again.id}
    assert {e["membership_id"]: e["reason"] for e in activity.unresolved} == {
        portable.id: "other_callsign", typed.id: "entered_by_other", linked_elsewhere.id: "account_not_linked",
        family[0].id: "shared_callsign", family[1].id: "shared_callsign",
        parent.id: "shared_callsign", child.id: "shared_callsign"}
    assert reasons(activity.not_counted, gone) == []
    # The parent's own sign-in settles it.
    await w.check_in(net, parent, "03-10 19:30", by="self")
    activity, = await w.load()
    assert minutes(activity, parent)[0] == 30


# ========== RANDOM INTERVALS ==========

async def test_random_intervals_equal_a_minute_by_minute_count():
    base = datetime(2026, 3, 8, 5, tzinfo=timezone.utc)
    pick = random.Random(20261222)
    for _ in range(300):
        spans = {}
        for _ in range(pick.randint(1, 9)):
            source = (f"net-{pick.randint(1, 4)}", pick.choice((H.BOARD, H.NET)), False)
            start = pick.randint(0, 60)
            spans.setdefault(source, []).append((start, start + pick.randint(0, 40)))
        shares = H.share_out({source: [(base + timedelta(minutes=a), base + timedelta(minutes=b)) for a, b in own]
                              for source, own in spans.items()})
        # Minute by minute: the rule applied to the unbroken stay each source has there.
        expected = {source: [0, 0, 0] for source in spans}
        on_the_clock = 0
        for minute in range(101):
            here = []
            for source, own in spans.items():
                held = {m for a, b in own for m in range(a, b)}
                if minute in held:
                    began = minute
                    while began - 1 in held:
                        began -= 1
                    here.append((source[1] != H.BOARD, began, source[0], source))
            on_the_clock += bool(here)
            seen = set()
            for rank, (*_, source) in enumerate(sorted(here)):
                expected[source][1 if source[0] in seen else 2 if rank else 0] += 60
                seen.add(source[0])
        assert shares == expected
        assert sum(counted for counted, _, _ in shares.values()) == on_the_clock * 60


async def test_random_rows_never_exceed_the_clock(w):
    # The same through the database, with seconds and every activity shape.
    pick = random.Random(41)
    a = await w.person("KC1AAAA")
    base, stays = local("03-10 08:00"), []

    def stay():
        start = base + timedelta(seconds=pick.randint(0, 20000))
        stays.append((start, start + timedelta(seconds=pick.randint(1, 9000))))
        return stays[-1]

    for index in range(12):
        net = await w.net("03-10 08:00", "03-10 23:00")
        board = await w.board("03-10 08:00", "03-10 23:00", net=net if index % 2 else None)
        for _ in range(3):
            start, end = stay()
            await w.check_in(net, a, "03-10 08:00", "03-10 08:00", checked_in_at=start, checked_out_at=end)
        start, end = stay()
        await w.visit(board, a, "03-10 08:00", "03-10 08:00", in_at=start, out_at=end)
    activities = await w.load()
    clock = sum((end - start).total_seconds() for start, end in H.merge(stays)) / 60
    total = sum(row.minutes for activity in activities for row in activity.team)
    assert len(activities) == 18
    # Each activity drops less than a minute.
    assert clock - 18 < total <= clock


# ========== PERIODS, THE ENDPOINT AND WHO MAY READ IT ==========

async def test_periods():
    assert H.parse_period("2028-02") == (date(2028, 2, 1), date(2028, 2, 29))
    assert H.parse_period("2026-Q4") == (date(2026, 10, 1), date(2026, 12, 31))
    assert H.parse_period("2026") == (date(2026, 1, 1), date(2026, 12, 31))
    assert H.parse_period("2026-01-15..2026-02-03") == (date(2026, 1, 15), date(2026, 2, 3))
    for text in ("", "month", "2026-13", "2026-Q5", "2026-02-03..2026-01-15", "2026-02-30..2026-03-01", "0000"):
        with pytest.raises(ValueError):
            H.parse_period(text)


async def test_who_may_read_what(client, db, owner):
    team, target, users, _ = await build(db, owner)
    await use_zone(db, team)
    world = World(db, team, owner)
    members = {m.user_id: m for m in await db.scalars(select(TeamMembership).where(TeamMembership.team_id == team.id))}
    for member in members.values():
        member.created_at = member.stage_changed_at = LONG_AGO
        member.joined_on = None
    guest = await world.person(None, account=False, stage="external")
    late = await world.person("KC1LATE")
    board = await world.board("03-10 18:00", "03-10 21:00")
    private = await world.board("03-11 18:00", "03-11 19:00")
    mine = SimpleNamespace(id=target.id)
    mate = SimpleNamespace(id=members[users["teammate"].id].id)
    await world.visit(board, mine, "03-10 18:00", "03-10 19:00", place_text="Shelter 9", task_label="Cook")
    await world.visit(board, mate, "03-10 18:00", "03-10 20:00")
    await world.visit(board, guest, "03-10 18:00", "03-10 20:00")
    await world.visit(board, late, "03-10 18:00", open_at_close=True)
    await world.visit(private, mate, "03-11 18:00", "03-11 19:00")
    await db.commit()
    path = f"/{team.id}/hours?period=2026-03"

    for key in ("team_admin", "roster_mgr", "unit_in", "unit_out"):
        response = await call(client, "GET", path, users[key])
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["whole_team"] and len(body["people"]) == 2 and len(body["activities"]) == 2
        assert body["external_totals"]["minutes"] == 120
        assert reasons(body["activities"][0]["missing"]) == ["still_tagged_in"]
        assert "Shelter" not in response.text and "Cook" not in response.text

    response = await call(client, "GET", path, users["member"])
    assert response.status_code == 200
    body = response.json()
    # 60 + 120 + 60 for the team. Their own 60, and nothing of the board they were not on.
    assert (body["totals"]["minutes"], body["totals"]["people"], body["totals"]["activities"]) == (240, 2, 2)
    assert [(row["membership_id"], row["minutes"]) for row in body["people"]] == [(target.id, 60)]
    activity, = body["activities"]
    assert [row["membership_id"] for row in activity["people"]] == [target.id]
    assert activity["missing"] == [] and "totals" not in activity and "externals" not in activity
    assert not body["whole_team"] and "externals" not in body and "external_totals" not in body
    for name in ("Teammate", "KC1TMAT", "KC1LATE"):
        assert name not in response.text

    # A site admin in admin mode, section leadership, strangers and visitors get nothing.
    for user in (users["support"], users["section_lead"], users["stranger"], None):
        assert (await call(client, "GET", path, user)).status_code == 403
    for stage in ("historical", "external", "interested"):
        target.stage = stage
        await db.commit()
        assert (await call(client, "GET", path, users["member"])).status_code == 403
    team.discoverable = False
    await db.commit()
    assert (await call(client, "GET", path, users["stranger"])).status_code == 404
    assert (await call(client, "GET", f"/{team.id}/hours?period=March", owner)).status_code == 422
    current = (await call(client, "GET", f"/{team.id}/hours", owner)).json()
    assert current["period"] == datetime.now(ZoneInfo(ZONE)).strftime("%Y-%m") and current["timezone"] == ZONE


async def test_team_page_figures(client, db, w):
    # Frozen at March 20: 90 minutes on March 10 and 60 on January 10.
    a = await w.person("KC1AAAA")
    instant = local("03-20 12:00")
    await w.db.commit()
    assert await H.team_page_hours(db, w.team.id, ZONE, instant) == (None, None)
    for start, end in (("01-10 19:00", "01-10 20:00"), ("03-10 19:00", "03-10 20:30")):
        await w.check_in(await w.net(start, end), a, start)
    await db.commit()
    assert await H.team_page_hours(db, w.team.id, ZONE, instant) == (1.5, 2.5)
    assert await H.team_page_hours(db, w.team.id, ZONE, local("02-20 12:00")) == (0.0, 2.5)
    # On the page itself, for those who see the stats now, and never on the list.
    today = datetime.now(timezone.utc)
    net = await w.net("03-10 19:00", "03-10 20:00")
    net.started_at, net.closed_at = today - timedelta(minutes=30), today
    await w.check_in(net, a, "03-10 19:00", checked_in_at=net.started_at)
    w.team.discoverable = True
    await db.commit()
    stats = (await call(client, "GET", f"/{w.team.id}", a.user)).json()["stats"]
    assert stats["hours_this_year"] >= 0.5 and stats["hours_this_month"] is not None
    assert "stats" not in (await call(client, "GET", f"/{w.team.id}", None)).json()
    assert "hours_this" not in (await call(client, "GET", "", a.user)).text


async def test_query_count_does_not_grow(client, db, engine, w):
    async def add(days, count):
        for day in days:
            net = await w.net(f"03-{day} 19:00", f"03-{day} 21:00")
            board = await w.board(f"03-{day} 18:00", f"03-{day} 21:00", net=net if day % 2 else None)
            for index in range(count):
                person = await w.person(f"K{day}ZZ{index}", account=index % 2 == 0)
                await w.check_in(net, person, f"03-{day} 19:00")
                await w.visit(board, person, f"03-{day} 18:00", f"03-{day} 20:00")
        await db.commit()

    async def queries():
        seen = []

        def note(conn, cursor, statement, *args):
            seen.append(statement)
        event.listen(engine.sync_engine, "before_cursor_execute", note)
        try:
            response = await call(client, "GET", f"/{w.team.id}/hours?period=2026-03", w.lead)
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", note)
        assert response.status_code == 200
        return len(seen), len(response.json()["activities"])

    await add([10], 1)
    few, one = await queries()
    await add(range(11, 21), 6)
    many, more = await queries()
    assert few == many and one < more
