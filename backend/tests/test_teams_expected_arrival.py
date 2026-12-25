"""An expected arrival for someone en route: a person who sets off and never
arrives is overdue then, not at the end of their shift. Left blank, En route
behaves as it did before the field existed."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.email.tag_board_digest import clock as email_time
from app.models import TeamMemberTag, TeamTagBoard
from app.teams import access as A
from app.teams import tag_digest
from app.teams import tag_exports
from app.teams.retention import apply_retention
from tests.test_teams_custom_fields import _record, build
from tests.test_teams_tag_board_accountability import at, clock, outbox, rows, world  # noqa: F401  (fixtures)
from tests.test_teams_tag_boards import HALL, MOBILE, change, opened, request, setting, start
from tests.test_teams_tag_devices import one, paired, tap
from tests.test_teams_tag_exports import exported

pytestmark = pytest.mark.asyncio
ZONE = ZoneInfo("America/New_York")


def iso(minutes):
    return at(minutes).isoformat()


def when(value):
    return datetime.fromisoformat(value) if value else None


def late(row):
    return row["overdue"], row["past_arrival"]


async def en_route(w, mid, user=None, channel="radio", **extra):
    return await start(w.client, w.path, user or w.owner, mid, channel=channel, kind="en_route", place=HALL, **extra)


async def correct(w, row, status=200, user=None, **fields):
    return await request(w.client, "PATCH", f"{w.path}/tags/{row['id']}", user or w.owner,
                         {"channel": "radio", "version": row["version"], **fields}, status)


async def current(w, mid):
    return (await rows(w))[0][mid]


async def listed(w, minutes):
    """Who the overdue email would name, as of this minute."""
    access = await A.load_team_access(w.db, w.team, w.owner)
    board = await w.db.get(TeamTagBoard, w.board["id"], populate_existing=True)
    return [(person.callsign or person.name, person.reasons)
            for person in await tag_digest.collect_overdue(w.db, access, board, at(minutes))]


# ========== WHEN SOMEONE IS OVERDUE ==========

async def test_overdue_after_the_expected_arrival_and_not_at_it(client, world, clock):
    w = world
    own = await en_route(w, w.pat.id, w.account, "self", expected_in_at=iso(30), expected_out_at=iso(480))
    other = await en_route(w, w.sam.id, expected_in_at=iso(30))
    for row in (own, other):
        assert when(row["expected_in_at"]) == at(30) and late(row) == (False, False)
        # The team's own offset, as every other time on the row.
        assert when(row["expected_in_at"]).utcoffset() == at(30).astimezone(ZONE).utcoffset()
    clock(30)
    assert (await request(client, "GET", w.path, w.owner))["overdue_count"] == 0
    clock(31)
    found, detail = await rows(w)
    assert late(found[w.pat.id]) == late(found[w.sam.id]) == (True, True)
    assert not found[w.pat.id]["not_heard"] and detail["overdue_count"] == 2
    assert await listed(w, 31) == [(w.account.callsign, ("past_arrival",)), ("W1SAM", ("past_arrival",))]


async def test_the_count_without_a_timer_or_roll_call(client, db, owner, clock):
    """A board with neither counts in the database rather than row by row."""
    team, target, *_ = await build(db, owner)
    waiting = await _record(db, team, first_name="Avery")
    blank = await _record(db, team, first_name="Blake")
    await db.commit()
    path, board = await opened(client, team, owner, check_minutes=0)
    for member, fields in ((target, {"expected_in_at": iso(10)}), (waiting, {"expected_in_at": iso(90)}), (blank, {})):
        await start(client, path, owner, member.id, kind="en_route", **fields)

    async def counts():
        header = await request(client, "GET", path + "/header", owner)
        in_list, = [item for item in (await request(client, "GET", f"/{team.id}/tag-boards", owner))["boards"]
                    if item["id"] == board["id"]]
        return header["overdue_count"], in_list["overdue_count"]

    for minutes, expected in ((10, 0), (11, 1), (91, 2), (60 * 24 * 7, 2)):
        clock(minutes)
        assert await counts() == (expected, expected)


async def test_blank_is_never_overdue_by_itself(client, db, world, clock, outbox):
    w = world
    await en_route(w, w.pat.id)
    sam = await en_route(w, w.sam.id, expected_in_at=None, expected_out_at=iso(480))
    assert sam["expected_in_at"] is None
    clock(479)
    found, detail = await rows(w)
    assert late(found[w.pat.id]) == late(found[w.sam.id]) == (False, False) and detail["overdue_count"] == 0
    assert await tag_digest.send_overdue_digests(db, at(479)) == 0 and outbox == []
    # Expected out still counts while en route, and is worded as before.
    clock(481)
    found, detail = await rows(w)
    assert late(found[w.sam.id]) == (True, False) and late(found[w.pat.id]) == (False, False)
    assert await tag_digest.send_overdue_digests(db, at(481)) == 1
    assert "past expected out" in outbox[0].html and "arrival" not in outbox[0].html


async def test_either_time_counts_while_en_route(client, db, world, clock, outbox):
    w = world
    await en_route(w, w.sam.id, expected_in_at=iso(60), expected_out_at=iso(30))
    clock(31)
    assert late(await current(w, w.sam.id)) == (True, False)
    assert await listed(w, 31) == [("W1SAM", ("past_expected",))]
    clock(61)
    assert late(await current(w, w.sam.id)) == (True, True)
    assert await listed(w, 61) == [("W1SAM", ("past_arrival", "past_expected"))]
    assert await tag_digest.send_overdue_digests(db, at(61)) == 1
    mail, = outbox
    assert (f"still en route; past expected arrival, {email_time(at(60), ZONE)}; "
            f"past expected out, {email_time(at(30), ZONE)}") in mail.html


async def test_arriving_ends_it_and_the_time_is_kept(client, db, world, clock, outbox):
    w = world
    row = await en_route(w, w.pat.id, expected_in_at=iso(10))
    clock(20)
    assert late(await current(w, w.pat.id)) == (True, True)
    row = await change(client, w.path, w.account, row, "in", "self")
    assert late(row) == (False, False) and when(row["expected_in_at"]) == at(10)
    assert (await request(client, "GET", w.path, w.owner))["overdue_count"] == 0
    assert await tag_digest.send_overdue_digests(db, at(21)) == 0 and outbox == []
    # Changing it after they are in says nothing about them.
    row = await correct(w, row, expected_in_at=iso(-600))
    assert late(row) == (False, False) and row["state"] == "in"
    row = await change(client, w.path, w.owner, row, "out")
    assert late(row) == (False, False) and when(row["expected_in_at"]) == at(-600)


async def test_the_email_says_when_they_were_expected(client, db, world, clock, outbox):
    w = world
    row = await en_route(w, w.sam.id, expected_in_at=iso(30), task_label="Private task", note="Private note")
    clock(30)
    assert await tag_digest.send_overdue_digests(db, at(30)) == 0
    clock(31)
    assert await tag_digest.send_overdue_digests(db, at(31)) == 1
    mail, = outbox
    assert mail.to == w.owner.email and "Private" not in mail.html
    assert f"still en route; past expected arrival, {email_time(at(30), ZONE)}." in mail.html
    await change(client, w.path, w.owner, row, "in")
    assert await tag_digest.send_overdue_digests(db, at(500)) == 1
    # Now they are on site, only the check interval applies.
    assert "arrival" not in outbox[1].html and "not heard from" in outbox[1].html


# ========== CORRECTIONS ==========

async def test_a_correction_is_signed_and_moves_nobody(client, world, clock):
    w = world
    row = await en_route(w, w.pat.id)
    heard = row["last_heard_at"]
    clock(15)
    # Far too early by mistake: they show overdue and stay exactly where they were.
    row = await correct(w, row, expected_in_at=iso(-600))
    assert late(row) == (True, True) and (row["state"], row["in_at"], row["out_at"]) == ("en_route", None, None)
    assert row["last_heard_at"] == heard
    row = await correct(w, row, expected_in_at=iso(45))
    assert late(row) == (False, False)
    row = await correct(w, row, expected_in_at=iso(5), task_label="Setup")
    row = await correct(w, row, expected_in_at=iso(50), expected_out_at=iso(400))
    row = await correct(w, row, expected_out_at=iso(500))
    row = await correct(w, row, expected_in_at=None)
    assert row["expected_in_at"] is None and late(row) == (False, False) and row["state"] == "en_route"
    assert [event["kind"] for event in row["events"]] == [
        "en_route", "expected_in_changed", "expected_in_changed", "edited", "edited", "expected_out_changed",
        "expected_in_changed"]
    signed = row["events"][1]
    assert (signed["recorded_by_id"], signed["channel"]) == (w.owner.id, "radio")


# ========== WHO AND WHAT IS REFUSED ==========

async def test_only_en_route_takes_an_expected_arrival(client, db, world, clock):
    w = world
    for value in (iso(10), None):
        await start(client, w.path, w.owner, w.pat.id, expected_in_at=value, status=422)
    # A time needs its offset.
    await start(client, w.path, w.owner, w.pat.id, kind="en_route", expected_in_at="2026-01-01T11:00", status=422)
    row = await start(client, w.path, w.owner, w.pat.id)
    for kind, extra in (("moved", {"place": MOBILE}), ("out", {})):
        for value in (iso(10), None):
            await change(client, w.path, w.owner, row, kind, status=422, expected_in_at=value, **extra)
    # Someone who never reported En route was never expected.
    for value in (iso(10), None):
        await correct(w, row, 422, expected_in_at=value)
    row = await correct(w, row, task_label="Setup")
    assert row["expected_in_at"] is None and [event["kind"] for event in row["events"]] == ["in", "edited"]
    await change(client, w.path, w.owner, row, "out")
    # Arriving can't rewrite or erase what was expected.
    row = await en_route(w, w.sam.id, expected_in_at=iso(10))
    for value in (iso(99), None):
        await change(client, w.path, w.owner, row, "in", status=422, expected_in_at=value)
    assert when((await change(client, w.path, w.owner, row, "in"))["expected_in_at"]) == at(10)


async def test_who_may_set_and_correct_it(client, db, world, clock):
    w = world
    # A teammate without assisted tagging records nobody else.
    await en_route(w, w.sam.id, w.account, "self", status=403, expected_in_at=iso(10))
    row = await en_route(w, w.pat.id, w.account, "self", expected_in_at=iso(10))
    # The same people as expected out: the person can't correct either one.
    for fields in ({"expected_out_at": iso(60)}, {"expected_in_at": iso(60)}):
        await correct(w, row, 403, user=w.account, **fields)
    # Somebody outside the team learns nothing at all.
    await correct(w, row, 404, user=w.stranger, expected_in_at=iso(60))
    changed = await correct(w, row, expected_in_at=iso(60))
    assert when(changed["expected_in_at"]) == at(60)
    await correct(w, row, 409, expected_in_at=iso(70))


# ========== MOVES, STRIKES AND CLOSING ==========

async def test_a_move_from_another_activity_and_striking_it(client, world, clock):
    w = world
    first = w.path
    left = await en_route(w, w.sam.id, expected_in_at=iso(10))
    second, other = await opened(client, w.team, w.owner, name="Annex", check_minutes=20,
                                 seen_open_ids=[w.board["id"]])
    body = dict(kind="en_route", channel="radio", membership_id=w.sam.id, place=HALL, expected_in_at=iso(60))
    question = (await request(client, "POST", second + "/tags", w.owner, body, 409))["detail"]["elsewhere"]
    came = await request(client, "POST", second + "/tags", w.owner, {**body, "moving_from": question["reference"]})
    assert when(came["expected_in_at"]) == at(60)
    clock(30)
    gone, = (await request(client, "GET", first, w.owner))["tags"]
    assert (gone["state"], late(gone), gone["expected_in_at"]) == ("out", (False, False), left["expected_in_at"])
    assert (await request(client, "GET", second, w.owner))["overdue_count"] == 0
    # Struck as a mistake: they are back en route to the first, on its own time.
    await request(client, "POST", f"{second}/tags/{came['id']}/void", w.owner,
                  {"version": came["version"], "channel": "radio", "reason": "Wrong person"})
    back, = (await request(client, "GET", first, w.owner))["tags"]
    assert (back["state"], late(back)) == ("en_route", (True, True))
    struck, = (await request(client, "GET", second, w.owner))["tags"]
    assert late(struck) == (False, False) and (await request(client, "GET", second, w.owner))["overdue_count"] == 0


async def test_left_off_the_csv_and_cleared_with_the_place(client, db, world, clock, outbox):
    w = world
    pat = await start(client, w.path, w.owner, w.pat.id, kind="en_route", place=MOBILE, expected_in_at=iso(33))
    await en_route(w, w.sam.id, expected_in_at=iso(33), expected_out_at=iso(480), task_label="Setup")
    clock(40)
    csv_rows, _ = await exported(client, w.path, w.owner)
    assert list(csv_rows[0]) == [heading for _, heading in tag_exports.COLUMNS]
    assert not any("arrival" in heading.lower() for heading in csv_rows[0])
    expected = at(33).astimezone(ZONE).strftime("%H:%M")
    assert not any(str(value).endswith(expected) for row in csv_rows for value in row.values())
    await request(client, "POST", w.path + "/close", w.owner,
                  {"acknowledged_membership_ids": [w.pat.id, w.sam.id]})
    # Closed: no email, whatever was expected.
    assert await tag_digest.send_overdue_digests(db, at(600)) == 0 and outbox == []

    await setting(client, w.team, w.owner, "retention.tag_whereabouts_days", 90)

    async def kept():
        db.expire_all()
        return [(row.expected_in_at, row.expected_out_at) for row in
                await db.scalars(select(TeamMemberTag).order_by(TeamMemberTag.id))]

    await apply_retention(db, at(60 * 24 * 89))
    assert await kept() == [(at(33), None), (at(33), at(480))]
    # The mobile row has nothing else to clear, and is still cleared.
    assert pat["place"] == "Mobile"
    await apply_retention(db, at(60 * 24 * 91))
    assert await kept() == [(None, None), (None, at(480))]


# ========== THE SIGN-IN TABLET ==========

async def test_a_tap_at_the_door_is_an_arrival(client, db, owner, clock):
    team, *_ = await build(db, owner)
    member = await _record(db, team, first_name="Zora")
    await db.commit()
    path, _ = await opened(client, team, owner, name="Monthly", kind="meeting", place={"place_text": "Hall A"})
    await start(client, path, owner, member.id, kind="en_route", expected_in_at=iso(10))
    key = await paired(client, team, owner)
    clock(20)
    assert (await request(client, "GET", path, owner))["overdue_count"] == 1
    person = await one(client, key, "zora")
    assert person["action"] == "in"
    await tap(client, key, person)
    detail = await request(client, "GET", path, owner)
    row, = detail["tags"]
    assert (row["state"], late(row), when(row["expected_in_at"])) == ("in", (False, False), at(10))
    assert detail["overdue_count"] == 0
