"""M1A Part 3B: last heard, the check interval, roll call and the keeper's
digest. A false "heard from" is the failure these guard against, so each
source that counts sits beside the lookalike that must not."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import event, func, select

from app.config import settings as app_settings
from app.models import (
    ChatMessage, CheckIn, EmailBlock, Net, NetRole, NetStatus, TeamHistory, TeamMemberTag, TeamMemberTagEvent,
    TeamTagBoard, User,
)
from app.teams import tag_boards as boards
from app.teams import tag_digest
from app.teams.retention import apply_retention
from app.teams.service import create_team
from tests.conftest import auth_headers
from tests.test_teams_custom_fields import NOW, _record, build
from tests.test_teams_tag_board_live import message, net_outputs, socket, socket_db  # noqa: F401
from tests.test_teams_tag_boards import MOBILE, change, opened, request, setting, start
from tests.test_report_sections import _closed_net

pytestmark = pytest.mark.asyncio
T0 = NOW.replace(microsecond=0)


def at(minutes):
    return T0 + timedelta(minutes=minutes)


@pytest.fixture
def clock(monkeypatch):
    """The board's own clock. Net rows are written with explicit times."""
    state = SimpleNamespace(now=T0)
    monkeypatch.setattr(boards, "now", lambda: state.now)

    def go(minutes):
        state.now = at(minutes)
    return go


async def user(db, callsign, **extra):
    row = User(email=f"{callsign.lower()}@mail.test-club.org", callsign=callsign, name=callsign.title(),
               is_active=True, **extra)
    db.add(row)
    await db.flush()
    return row


@pytest.fixture
async def world(client, db, owner, other, clock):
    """owner keeps a board linked to a net. pat (other) is a member with an
    account, sam is on the roster with a callsign and no account."""
    team = await create_team(db, owner, name="County", timezone="America/New_York")
    pat = await _record(db, team, other)
    sam = await _record(db, team, first_name="Sam", callsign="W1SAM")
    net = Net(team_id=team.id, name="Radio", owner_id=owner.id, status=NetStatus.ACTIVE, started_at=at(-60))
    ncs, stranger = await user(db, "W1NCS"), await user(db, "W1STR")
    db.add(net)
    await db.flush()
    db.add(NetRole(net_id=net.id, user_id=ncs.id, role="NCS", assigned_at=at(-60)))
    await db.commit()
    path, board = await opened(client, team, owner, net_id=net.id, check_minutes=20)
    return SimpleNamespace(team=team, net=net, path=path, board=board, pat=pat, sam=sam, account=other, ncs=ncs,
                           stranger=stranger, owner=owner, client=client, db=db)


async def rows(w, viewer=None):
    detail = await request(w.client, "GET", w.path, viewer or w.owner)
    return {row["membership_id"]: row for row in detail["tags"]}, detail


async def add(w, *items):
    w.db.add_all(items)
    await w.db.commit()


def check_in(w, minutes, by, account=None, callsign=None, **extra):
    fields = dict(net_id=w.net.id, user_id=account.id if account else None, name="Name", location="Town",
                  callsign=callsign or account.callsign, checked_in_by_id=by.id if by else None,
                  checked_in_at=at(minutes))
    return CheckIn(**{**fields, **extra})


# ========== LAST HEARD: THE TAG'S OWN EVENTS ==========

async def test_tag_events_that_are_contact(client, db, world, clock):
    w = world
    row = await start(client, w.path, w.owner, w.pat.id, kind="en_route", at=at(-10).isoformat())
    assert row["last_heard_at"] and row["last_heard_source"] == "radio" and not row["not_heard"]
    assert boards.now() - timedelta(minutes=10) == at(-10)

    async def heard():
        found = (await rows(w))[0][w.pat.id]
        return found["last_heard_at"], found["last_heard_source"], found["not_heard"]

    def local(minutes):
        from zoneinfo import ZoneInfo
        return at(minutes).astimezone(ZoneInfo("America/New_York")).isoformat()

    # A relayed time is when it happened, not when it was written down.
    assert await heard() == (local(-10), "radio", False)
    clock(30)
    # The timer is for people on site. Someone en route never trips it.
    assert await heard() == (local(-10), "radio", False)
    row = await change(client, w.path, w.owner, row, "in", "phone", at=at(5).isoformat())
    assert await heard() == (local(5), "phone", True)
    row = await change(client, w.path, w.account, row, "moved", "self", place=MOBILE)
    assert await heard() == (local(30), "self", False)
    # Correcting the record is not contact, whatever channel the form holds.
    clock(45)
    url = f"{w.path}/tags/{row['id']}"
    row = await request(client, "PATCH", url, w.owner, {"channel": "radio", "version": row["version"], "task_label": "Desk"})
    row = await request(client, "PATCH", url, w.owner, {"channel": "radio", "version": row["version"],
                                                        "expected_out_at": at(500).isoformat()})
    assert await heard() == (local(30), "self", False)
    clock(51)
    assert await heard() == (local(30), "self", True)
    marked = await request(client, "POST", url + "/heard", w.owner, {"channel": "in_person", "at": at(48).isoformat()})
    assert marked["last_heard_source"] == "in_person" and not marked["not_heard"]
    assert marked["version"] == row["version"]
    assert await heard() == (local(48), "in_person", False)
    # Left, then voided on a second visit: neither has a last heard.
    await change(client, w.path, w.owner, row, "out")
    left = (await rows(w))[0][w.pat.id]
    assert left["last_heard_at"] is None and not left["not_heard"] and not left["actions"]["heard"]


async def test_a_corrected_arrival_replaces_the_first_time(client, world, clock):
    w = world
    clock(40)
    row = await start(client, w.path, w.owner, w.pat.id, at=at(35).isoformat())
    assert not row["not_heard"]
    row = await request(client, "PATCH", f"{w.path}/tags/{row['id']}", w.owner,
                        {"channel": "radio", "version": 1, "in_at": at(10).isoformat()})
    assert row["not_heard"] and row["last_heard_at"] == row["in_at"]


async def test_exact_interval_off_and_per_board(client, db, world, clock):
    w = world
    await start(client, w.path, w.owner, w.pat.id)
    clock(20)
    assert not (await rows(w))[0][w.pat.id]["not_heard"]
    clock(21)
    found, detail = await rows(w)
    assert found[w.pat.id]["not_heard"] and not found[w.pat.id]["overdue"]
    assert detail["overdue_count"] == 1 and detail["check_minutes"] == 20
    assert await db.scalar(select(TeamMemberTag.state)) == "in"
    # Both kinds on one person count once.
    await request(client, "PATCH", f"{w.path}/tags/{found[w.pat.id]['id']}", w.owner,
                  {"channel": "radio", "version": 1, "expected_out_at": at(5).isoformat()})
    found, detail = await rows(w)
    assert found[w.pat.id]["overdue"] and found[w.pat.id]["not_heard"] and detail["overdue_count"] == 1
    # Closing ends the timer. The person stays on the board.
    await request(client, "POST", w.path + "/close", w.owner, {"acknowledged_membership_ids": [w.pat.id]})
    closed = (await rows(w))[0][w.pat.id]
    assert closed["state"] == "in" and not closed["not_heard"] and closed["last_heard_at"] is None
    # The team's setting is the default; 0 on one board turns the timer off.
    listing = await request(client, "GET", f"/{w.team.id}/tag-boards", w.owner)
    assert listing["check_minutes"] == 60
    for bad in (-1, 1441, 2.5, True):
        await request(client, "POST", f"/{w.team.id}/tag-boards", w.owner, {"name": "Bad", "check_minutes": bad}, 422)
    await setting(client, w.team, w.owner, "tag_board.check_minutes", 90)
    w.path, board = await opened(client, w.team, w.owner)
    assert board["check_minutes"] == 90
    await request(client, "POST", w.path + "/close", w.owner, {})
    w.path, board = await opened(client, w.team, w.owner, check_minutes=0)
    assert board["check_minutes"] == 0
    await start(client, w.path, w.owner, w.pat.id)
    clock(5000)
    found, detail = await rows(w)
    assert not found[w.pat.id]["not_heard"] and detail["overdue_count"] == 0
    assert found[w.pat.id]["last_heard_source"] == "radio"


# ========== LAST HEARD: THE LINKED NET ==========

async def test_net_contact_that_counts(client, db, world, clock):
    w = world
    await start(client, w.path, w.owner, w.pat.id)
    await start(client, w.path, w.owner, w.sam.id)
    clock(60)
    steps = (
        (check_in(w, 5, w.account, w.account), w.pat, "net_check_in"),
        (check_in(w, 10, w.account, w.account, is_recheck=True), w.pat, "net_recheck"),
        (check_in(w, 15, w.ncs, w.account), w.pat, "net_check_in"),
        (ChatMessage(net_id=w.net.id, user_id=w.account.id, message="On site", created_at=at(50)), w.pat, "net_chat"),
        # No account: only net control's row can speak for the callsign.
        (check_in(w, 50, w.ncs, callsign="w1sam "), w.sam, "net_check_in"),
    )
    previous = {}
    for item, person, source in steps:
        await add(w, item)
        row = (await rows(w))[0][person.id]
        assert row["last_heard_source"] == source, source
        assert previous.get(person.id, "") < row["last_heard_at"]
        previous[person.id] = row["last_heard_at"]
        assert row["not_heard"] is (source != "net_chat" and person is w.pat)
    # An older contact never replaces a newer one.
    await add(w, check_in(w, 20, w.ncs, w.account))
    assert (await rows(w))[0][w.pat.id]["last_heard_source"] == "net_chat"


async def test_lookalikes_never_count(client, db, world, clock):
    w = world
    elsewhere = Net(team_id=w.team.id, name="Other net", owner_id=w.owner.id, status=NetStatus.ACTIVE)
    relay, stood_down, late_logger = [await user(db, c) for c in ("W1REL", "W1OFF", "W1LAT")]
    db.add(elsewhere)
    await db.flush()
    db.add_all([
        NetRole(net_id=w.net.id, user_id=relay.id, role="RELAY", assigned_at=at(-60)),
        NetRole(net_id=w.net.id, user_id=stood_down.id, role="NCS", assigned_at=at(-60), is_active=False),
        NetRole(net_id=w.net.id, user_id=late_logger.id, role="LOGGER", assigned_at=at(40)),
        # Net control on another net is nobody on this one.
        NetRole(net_id=elsewhere.id, user_id=w.stranger.id, role="NCS", assigned_at=at(-60)),
    ])
    await db.commit()
    await start(client, w.path, w.owner, w.pat.id)
    await start(client, w.path, w.owner, w.sam.id)
    clock(60)
    lookalikes = {
        # check_ins.py fills user_id from the callsign, so this row carries
        # pat's account although pat never touched it.
        "another account typed the callsign": check_in(w, 30, w.stranger, w.account),
        "another account, person with no account": check_in(w, 30, w.stranger, callsign="W1SAM"),
        "the net's owner holds no net role": check_in(w, 30, w.owner, w.account),
        "a relay operator": check_in(w, 30, relay, w.account),
        "net control who stepped down": check_in(w, 30, stood_down, w.account),
        "typed before being made logger": check_in(w, 30, late_logger, w.account),
        "nobody recorded who entered it": check_in(w, 30, None, w.account),
        # A station may edit the callsign on its own row; the account stays.
        "own row edited to pat's callsign": check_in(w, 30, w.ncs, w.stranger, callsign=w.account.callsign),
        "own row edited to sam's callsign": check_in(w, 30, w.ncs, w.stranger, callsign="W1SAM"),
        "not the primary callsign": check_in(w, 30, w.ncs, w.account, callsign="W9XTR"),
        "time not recorded": check_in(w, 30, w.ncs, w.account, time_not_recorded=True),
        "a time that has not come yet": check_in(w, 65, w.ncs, w.account),
        "before the tag was opened": check_in(w, -1, w.account, w.account),
        "chat before the tag": ChatMessage(net_id=w.net.id, user_id=w.account.id, message="x", created_at=at(-1)),
        "another net": check_in(w, 30, w.account, w.account, net_id=elsewhere.id),
        "chat on another net": ChatMessage(net_id=elsewhere.id, user_id=w.account.id, message="x", created_at=at(30)),
        "someone else's chat naming pat": ChatMessage(
            net_id=w.net.id, user_id=w.stranger.id, message=w.account.callsign, created_at=at(30)),
        "system chat": ChatMessage(net_id=w.net.id, message="Checked in", is_system=True, created_at=at(30)),
    }
    for name, item in lookalikes.items():
        await add(w, item)
        for person in (w.pat, w.sam):
            row = (await rows(w))[0][person.id]
            assert row["last_heard_source"] == "radio" and row["not_heard"], name
    # Control: the same rows count once the enterer is this net's net control.
    await add(w, check_in(w, 45, late_logger, w.account), check_in(w, 45, late_logger, callsign="W1SAM"))
    found = (await rows(w))[0]
    assert {found[p.id]["last_heard_source"] for p in (w.pat, w.sam)} == {"net_check_in"}


async def test_the_real_check_in_route(client, db, world):
    """The lookalike as the app itself records it, then the person's own."""
    w = world
    await start(client, w.path, w.owner, w.pat.id, at=at(-30).isoformat())
    url = f"/api/check-ins/nets/{w.net.id}/check-ins"
    body = {"callsign": w.account.callsign, "name": "Pat", "location": "Town"}
    response = await client.post(url, json=body, headers=auth_headers(w.stranger))
    assert response.is_success and response.json()["user_id"] == w.account.id
    # The board's clock runs ahead of the row, so only the source decides.
    boards_now = boards.now() + timedelta(hours=1)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(boards, "now", lambda: boards_now)
        assert (await rows(w))[0][w.pat.id]["last_heard_source"] == "radio"
        row = await db.scalar(select(CheckIn))
        await db.delete(row)
        await db.commit()
        response = await client.post(url, json=body, headers=auth_headers(w.account))
        assert response.is_success, response.text
        assert (await rows(w))[0][w.pat.id]["last_heard_source"] == "net_check_in"


async def test_shared_callsign_voided_and_departed(client, db, world, clock):
    w = world
    twin = await _record(db, w.team, first_name="Alex", callsign="W1SAM")
    await db.commit()
    sam = await start(client, w.path, w.owner, w.sam.id)
    pat = await start(client, w.path, w.owner, w.pat.id)
    await start(client, w.path, w.owner, twin.id)
    clock(30)
    await add(w, check_in(w, 10, w.ncs, callsign="W1SAM"), check_in(w, 25, w.account, w.account))
    found = (await rows(w))[0]
    # Two people share the callsign, so net control's row names neither.
    assert found[w.sam.id]["last_heard_source"] == found[twin.id]["last_heard_source"] == "radio"
    await request(client, "POST", f"{w.path}/tags/{sam['id']}/void", w.owner,
                  {"channel": "radio", "version": 1, "reason": "Wrong person"})
    await change(client, w.path, w.owner, pat, "out")
    found = (await rows(w))[0]
    assert found[w.sam.id]["last_heard_at"] is None and found[w.pat.id]["last_heard_at"] is None
    for person, row in ((w.sam, sam), (w.pat, pat)):
        await request(client, "POST", f"{w.path}/tags/{row['id']}/heard", w.owner, {"channel": "radio"}, 403)
    # A new visit doesn't inherit contact from before it.
    await start(client, w.path, w.owner, w.pat.id)
    detail = await request(client, "GET", w.path, w.owner)
    assert detail["tags"][-1]["last_heard_source"] == "radio" and detail["overdue_count"] == 1


async def test_queries_do_not_grow_with_people(client, db, engine, world):
    w = world
    await start(client, w.path, w.owner, w.pat.id)

    async def count():
        seen = []

        def record(*args):
            seen.append(args[2])
        event.listen(engine.sync_engine, "before_cursor_execute", record)
        try:
            await request(client, "GET", w.path, w.owner)
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", record)
        return len(seen)

    before = await count()
    for index in range(6):
        extra = await _record(db, w.team, first_name=f"Extra {index}", callsign=f"W1EX{index}")
        await db.commit()
        await start(client, w.path, w.owner, extra.id)
    assert await count() == before


# ========== ROLL CALL ==========

async def test_roll_call_answers_and_who_never_did(client, db, world, clock):
    w = world
    people = [w.pat, w.sam] + [await _record(db, w.team, first_name=name) for name in ("Quiet", "Riding")]
    await db.commit()
    tags = {}
    for person in people:
        tags[person.id] = await start(client, w.path, w.owner, person.id,
                                      kind="en_route" if person is people[3] else "in")
        assert not tags[person.id]["actions"]["im_ok"] and tags[person.id]["actions"]["heard"]
    pat_url = f"{w.path}/tags/{tags[w.pat.id]['id']}/heard"
    await request(client, "POST", pat_url, w.account, {"channel": "self"}, 409)
    await request(client, "POST", w.path + "/roll-call/end", w.owner, status=409)
    await request(client, "POST", w.path + "/roll-call", w.account, status=403)
    # Contact just before the call does not answer it.
    clock(9)
    await request(client, "POST", f"{w.path}/tags/{tags[w.sam.id]['id']}/heard", w.owner, {"channel": "radio"})
    clock(10)
    header = await request(client, "POST", w.path + "/roll-call", w.owner)
    assert header["unanswered_count"] == 4 and header["roll_call_started_at"]
    assert header["actions"]["end_roll_call"] and not header["actions"]["start_roll_call"]
    await request(client, "POST", w.path + "/roll-call", w.owner, status=409)
    # Someone who arrives after it starts was not called.
    late = await _record(db, w.team, first_name="Late")
    await db.commit()
    clock(11)
    assert not (await start(client, w.path, w.owner, late.id))["unanswered"]
    found = (await rows(w, w.account))[0]
    assert found[w.pat.id]["actions"]["im_ok"] and not found[w.pat.id]["actions"]["heard"]
    assert not found[w.sam.id]["actions"]["im_ok"]
    # Only your own tag, only through the matching channel.
    await request(client, "POST", f"{w.path}/tags/{tags[w.sam.id]['id']}/heard", w.account, {"channel": "self"}, 403)
    await request(client, "POST", f"{w.path}/tags/{tags[w.pat.id]['id']}/heard", w.owner, {"channel": "self"}, 403)
    await request(client, "POST", pat_url, w.account, {"channel": "radio"}, 403)
    await request(client, "POST", pat_url, w.account, {"channel": "self", "at": at(10).isoformat()}, 422)
    for bad in ({"channel": "paper"}, {"channel": "gps"}, {}):
        await request(client, "POST", pat_url, w.owner, bad, 422)
    for when in (at(-1), at(12)):
        await request(client, "POST", pat_url, w.owner, {"channel": "radio", "at": when.isoformat()}, 422)
    # A relayed report from before the call is a contact, not an answer.
    stale = await request(client, "POST", pat_url, w.owner, {"channel": "radio", "at": at(8).isoformat()})
    assert stale["unanswered"]
    ok = await request(client, "POST", pat_url, w.account, {"channel": "self"})
    assert not ok["unanswered"] and not ok["actions"]["im_ok"] and ok["last_heard_source"] == "self"
    # Net control hearing sam on the linked net answers too.
    clock(13)
    await add(w, check_in(w, 12, w.stranger, callsign="W1SAM"))
    assert (await rows(w))[0][w.sam.id]["unanswered"]
    await add(w, check_in(w, 12, w.ncs, callsign="W1SAM"))
    found, detail = await rows(w)
    assert not found[w.sam.id]["unanswered"] and detail["unanswered_count"] == 2
    header = await request(client, "POST", w.path + "/roll-call/end", w.owner)
    assert header["roll_call_started_at"] is None and header["unanswered_count"] == 0
    found, detail = await rows(w)
    assert detail["handovers"] == []
    for person in people:
        kinds = [entry["kind"] for entry in found[person.id]["events"]]
        assert ("roll_call_unanswered" in kinds) is (person in people[2:])
        # Not answering is no contact.
        assert found[person.id]["state"] == tags[person.id]["state"]
    assert found[people[2].id]["last_heard_at"] == tags[people[2].id]["last_heard_at"]
    history = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("team.tag_roll_call%")))).all()
    assert [json.loads(row.details) for row in history] == [
        {"board_id": w.board["id"], "called": 4}, {"board_id": w.board["id"], "unanswered": 2}]
    assert all(row.membership_id is None for row in history)


async def test_a_cancelled_roll_call_records_nothing_about_anyone(client, db, world, clock):
    w = world
    pat = await start(client, w.path, w.owner, w.pat.id)
    sam = await start(client, w.path, w.owner, w.sam.id)
    await request(client, "POST", w.path + "/roll-call/cancel", w.owner, status=409)
    clock(5)
    await request(client, "POST", w.path + "/roll-call", w.owner)
    clock(6)
    await request(client, "POST", f"{w.path}/tags/{pat['id']}/heard", w.account, {"channel": "self"})
    await request(client, "POST", w.path + "/roll-call/cancel", w.account, status=403)
    header = await request(client, "POST", w.path + "/roll-call/cancel", w.owner)
    assert header["roll_call_started_at"] is None and header["unanswered_count"] == 0
    assert header["actions"]["start_roll_call"] and not header["actions"]["end_roll_call"]
    found = (await rows(w))[0]
    # The answer already given is real contact and stays. Sam's history is as it was.
    assert found[w.pat.id]["last_heard_source"] == "self"
    assert found[w.sam.id]["events"] == sam["events"] and not found[w.sam.id]["unanswered"]
    # Closing afterward adds nothing either.
    await request(client, "POST", w.path + "/close", w.owner, {"acknowledged_membership_ids": [w.pat.id, w.sam.id]})
    assert "roll_call_unanswered" not in [entry["kind"] for row in (await rows(w))[0].values() for entry in row["events"]]
    history = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "team.tag_roll_call_cancelled"))).one()
    assert json.loads(history.details) == {"board_id": w.board["id"]} and history.membership_id is None


async def test_closing_ends_an_open_roll_call(client, db, world, clock):
    w = world
    await start(client, w.path, w.owner, w.pat.id)
    await request(client, "POST", w.path + "/roll-call", w.owner)
    clock(5)
    closed = await request(client, "POST", w.path + "/close", w.owner, {"acknowledged_membership_ids": [w.pat.id]})
    assert closed["roll_call_started_at"] is None and not closed["actions"]["start_roll_call"]
    row = (await rows(w))[0][w.pat.id]
    assert row["events"][-1]["kind"] == "roll_call_unanswered" and row["state"] == "in"
    await request(client, "POST", w.path + "/roll-call", w.owner, status=403)
    await request(client, "POST", f"{w.path}/tags/{row['id']}/heard", w.owner, {"channel": "radio"}, 403)


async def test_who_may_run_a_roll_call_and_mark_heard(client, db, owner, clock):
    team, target, users, _ = await build(db, owner)
    path, _ = await opened(client, team, users["teammate"])
    row = await start(client, path, owner, target.id)
    url = f"{path}/tags/{row['id']}/heard"
    for key, roll, heard in (("unit_out", 403, 403), ("section_lead", 403, 403), ("stranger", 403, 403),
                             ("support", 403, 403), ("member", 403, 403), ("unit_in", 403, 200),
                             ("roster_mgr", 200, 200), ("team_admin", 200, 200), ("teammate", 200, 200)):
        await request(client, "POST", url, users[key], {"channel": "phone"}, heard)
        await request(client, "POST", path + "/roll-call", users[key], status=roll)
        await request(client, "POST", path + "/roll-call/end", users[key], status=roll)
        if key in ("unit_out", "unit_in", "roster_mgr", "team_admin", "teammate", "member"):
            detail = await request(client, "GET", path, users[key])
            assert detail["actions"]["start_roll_call"] is (roll == 200), key
            assert detail["tags"][0]["actions"]["heard"] is (heard == 200), key


async def test_a_teammate_who_is_not_there_and_socket(client, db, world, clock, socket_db):  # noqa: F811
    w = world
    await start(client, w.path, w.owner, w.sam.id)
    await request(client, "POST", w.path + "/roll-call", w.owner)
    # Looking on is enough to follow the roll call while the activity is open.
    looking = await request(client, "GET", w.path + "/header", w.account)
    assert looking["roll_call_started_at"] and looking["unanswered_count"] == 1
    await request(client, "POST", w.path + "/roll-call/end", w.owner)
    pat = await start(client, w.path, w.owner, w.pat.id)
    async with socket(w.board["id"], w.owner) as (_, keeper), socket(w.board["id"], w.account) as (_, member):
        await request(client, "POST", w.path + "/roll-call", w.owner)
        for frames, viewer in ((keeper, w.owner), (member, w.account)):
            data = message(frames, "tag_board_changed")["data"]
            assert data["unanswered_count"] == 2
            assert data == await request(client, "GET", w.path + "/header", viewer)
        await request(client, "POST", f"{w.path}/tags/{pat['id']}/heard", w.owner, {"channel": "radio"})
        for frames, viewer in ((keeper, w.owner), (member, w.account)):
            update = message(frames, "member_tag_changed")
            assert update["header"]["unanswered_count"] == 1
            assert update["data"] == (await rows(w, viewer))[0][w.pat.id]
        assert not keeper and not member


# ========== THE KEEPER'S DIGEST ==========

@pytest.fixture
def outbox(monkeypatch):
    sent = []

    async def fake_send(to_email, subject, html_content, unsubscribe_token=None, **_):
        sent.append(SimpleNamespace(to=to_email, subject=subject, html=html_content, token=unsubscribe_token))

    monkeypatch.setattr(app_settings, "email_enabled", True)
    monkeypatch.setattr("app.email.tag_board_digest.send_email", fake_send)
    return sent


async def test_digest_once_per_interval_then_a_new_spell(client, db, world, clock, outbox):
    w = world
    first = await start(client, w.path, w.owner, w.pat.id, note="Private note", task_label="Private task",
                        expected_out_at=at(15).isoformat())
    sam = await start(client, w.path, w.owner, w.sam.id, place=MOBILE)
    before = await db.scalar(select(func.count()).select_from(TeamMemberTagEvent))

    async def run(minutes):
        clock(minutes)
        return await tag_digest.send_overdue_digests(db, at(minutes))

    assert await run(15) == 0
    # Pat is past expected out. One message, to the keeper only.
    assert await run(16) == 1
    mail, = outbox
    assert mail.to == w.owner.email and "Hall A" in mail.html and "past expected out" in mail.html
    assert "Private" not in mail.html and "Sam" not in mail.html
    assert "Times are in Eastern time." in mail.html and "America/New_York" not in mail.html
    assert "Open the activity</a>" in mail.html and f"/activities/{w.board['id']}" in mail.html
    assert w.account.callsign not in mail.subject and mail.subject.startswith("1 to check on: Practice (")
    # Sam joins the list; still one message per interval.
    assert await run(21) == 0 and await run(35) == 0
    assert await run(36) == 1
    assert "Sam" in outbox[1].html and "Mobile" in outbox[1].html and "not heard from" in outbox[1].html
    assert await run(37) == 0
    # Nothing goes once everyone is heard from, and the next one goes at once.
    clock(38)
    for row in (first, sam):
        await request(client, "POST", f"{w.path}/tags/{row['id']}/heard", w.owner, {"channel": "radio"})
    row = (await rows(w))[0][w.pat.id]
    await request(client, "PATCH", f"{w.path}/tags/{row['id']}", w.owner,
                  {"channel": "radio", "version": row["version"], "expected_out_at": at(40).isoformat()})
    assert await run(39) == 0
    assert await run(41) == 1
    # Reading only: no tag moved and no event was written by the job.
    db.expire_all()
    assert set(await db.scalars(select(TeamMemberTag.state))) == {"in"}
    assert await db.scalar(select(func.count()).select_from(TeamMemberTagEvent)) == before + 3
    history = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "team.tag_overdue_digest"))).all()
    assert [json.loads(row.details) for row in history] == [
        {"board_id": w.board["id"], "overdue": count} for count in (1, 2, 1)]
    assert all(row.actor_label == "ECTLogger" and row.membership_id is None for row in history)


async def test_digest_after_a_restart_and_a_failed_send(client, db, engine, world, clock, outbox, monkeypatch):
    from sqlalchemy.ext.asyncio import async_sessionmaker
    w = world
    await start(client, w.path, w.owner, w.pat.id)
    clock(21)

    async def broken(*args, **kwargs):
        raise OSError("mail server down")

    async def fresh(minutes):
        # A new session and no memory of the last pass, as after a restart.
        async with async_sessionmaker(engine, expire_on_commit=False, autoflush=False)() as session:
            return await tag_digest.send_overdue_digests(session, at(minutes))

    with monkeypatch.context() as patch:
        patch.setattr("app.email.tag_board_digest.send_email", broken)
        assert await fresh(21) == 0
    # A failure neither uses up the interval nor claims to have been sent.
    assert await db.scalar(select(TeamHistory.id).where(TeamHistory.action == "team.tag_overdue_digest")) is None
    assert await fresh(22) == 1
    assert await fresh(23) == 0 and await fresh(41) == 0
    assert await fresh(42) == 1 and len(outbox) == 2


async def test_digest_follows_the_keeper_and_their_email_choices(client, db, world, clock, outbox):
    w = world
    await start(client, w.path, w.owner, w.sam.id)
    w.account.email = "pat@club-mail.org"
    await db.commit()
    assert await tag_digest.send_overdue_digests(db, at(21)) == 1
    clock(22)
    await request(client, "POST", w.path + "/handover", w.owner, {"membership_id": w.pat.id, "briefing": "Yours"})
    assert await tag_digest.send_overdue_digests(db, at(41)) == 1
    assert [mail.to for mail in outbox] == [w.owner.email, "pat@club-mail.org"]
    # Notifications off, or an address the mail server refused: the team's
    # administrators get it instead, and are told why.
    unreached = f"{w.account.callsign} is running Practice, but this email can't reach them. You're getting it as a team administrator."
    w.account.email_notifications = False
    await db.commit()
    assert await tag_digest.send_overdue_digests(db, at(61)) == 1
    assert outbox[-1].to == w.owner.email and unreached in outbox[-1].html
    w.account.email_notifications = True
    block = EmailBlock(email="pat@club-mail.org", smtp_code=550, smtp_reply="No", blocked_at=NOW, skipped_count=0)
    await add(w, block)
    assert await tag_digest.send_overdue_digests(db, at(81)) == 1
    assert outbox[-1].to == w.owner.email and unreached in outbox[-1].html
    # An administrator who can't be emailed either: nothing goes and no turn is used.
    w.owner.email_notifications = False
    await db.commit()
    assert await tag_digest.send_overdue_digests(db, at(101)) == 0
    w.owner.email_notifications = True
    # A keeper no longer on the team isn't running it, and the page says so.
    w.pat.stage = "historical"
    await db.delete(block)
    await db.commit()
    assert await tag_digest.send_overdue_digests(db, at(102)) == 1
    assert outbox[-1].to == w.owner.email and "No one is running Practice. You're getting this as a team administrator." in outbox[-1].html
    assert (await request(client, "GET", w.path + "/header", w.owner))["keeper"] is None
    w.pat.stage = "active"
    await db.commit()
    assert (await request(client, "GET", w.path + "/header", w.owner))["keeper"] == w.account.callsign
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(app_settings, "email_enabled", False)
        assert await tag_digest.send_overdue_digests(db, at(130)) == 0
    assert await tag_digest.send_overdue_digests(db, at(131)) == 1
    assert outbox[-1].to == "pat@club-mail.org" and "You're running Practice. Check on:" in outbox[-1].html and len(outbox) == 6


async def test_digest_timer_off_roll_call_and_closed_board(client, db, world, clock, outbox):
    w = world
    await request(client, "POST", w.path + "/close", w.owner, {})
    w.path, _ = await opened(client, w.team, w.owner, check_minutes=0)
    await start(client, w.path, w.owner, w.sam.id)
    assert await tag_digest.send_overdue_digests(db, at(600)) == 0
    clock(600)
    await request(client, "POST", w.path + "/roll-call", w.owner)
    # Everyone is unanswered at first. That alone waits five minutes.
    assert await tag_digest.send_overdue_digests(db, at(604)) == 0
    assert await tag_digest.send_overdue_digests(db, at(605)) == 1
    assert "no answer to the roll call" in outbox[0].html
    # With no interval of its own, the board repeats at the default hour.
    assert await tag_digest.send_overdue_digests(db, at(664)) == 0
    assert await tag_digest.send_overdue_digests(db, at(665)) == 1
    clock(700)
    await request(client, "POST", w.path + "/close", w.owner, {"acknowledged_membership_ids": [w.sam.id]})
    assert await tag_digest.send_overdue_digests(db, at(2000)) == 0


async def test_two_open_activities_get_an_email_each(client, db, world, clock, outbox):
    """Same team, same keeper. Neither one's turn uses up the other's."""
    w = world
    await start(client, w.path, w.owner, w.sam.id)
    path, second = await opened(client, w.team, w.owner, name="Annex", check_minutes=20, seen_open_ids=[w.board["id"]])
    await start(client, path, w.owner, w.pat.id)
    assert await tag_digest.send_overdue_digests(db, at(21)) == 2
    assert await tag_digest.send_overdue_digests(db, at(22)) == 0
    first, other = outbox
    assert "Practice" in first.subject and "Sam" in first.html and f"activities/{w.board['id']}\"" in first.html
    assert "Annex" in other.subject and "KC1OTH" in other.html and f"activities/{second['id']}\"" in other.html
    assert "Sam" not in other.html and "KC1OTH" not in first.html
    # One closing leaves the other's reminders alone.
    clock(23)
    await request(client, "POST", path + "/close", w.owner, {"acknowledged_membership_ids": [w.pat.id]})
    assert await tag_digest.send_overdue_digests(db, at(45)) == 1 and "Practice" in outbox[-1].subject


async def test_one_board_failing_does_not_stop_the_rest(client, db, world, clock, outbox, monkeypatch):
    w = world
    await start(client, w.path, w.owner, w.sam.id)
    second = await create_team(db, w.owner, name="Second")
    await db.commit()
    path, board = await opened(client, second, w.owner, check_minutes=20)
    await start(client, path, w.owner, board["my_membership_id"])
    original, first_id = tag_digest.collect_overdue, w.board["id"]

    async def flaky(session, access, item, now):
        if item.id == first_id:
            raise RuntimeError("bad row")
        return await original(session, access, item, now)

    monkeypatch.setattr(tag_digest, "collect_overdue", flaky)
    assert await tag_digest.send_overdue_digests(db, at(21)) == 1 and len(outbox) == 1


# ========== PRIVACY, RETENTION AND THE NET ==========

async def test_heard_note_clears_and_no_names_in_history(client, db, world, clock):
    w = world
    row = await start(client, w.path, w.owner, w.sam.id)
    await request(client, "POST", w.path + "/roll-call", w.owner)
    await request(client, "POST", f"{w.path}/tags/{row['id']}/heard", w.owner,
                  {"channel": "phone", "note": "Behind the red barn"})
    await request(client, "POST", w.path + "/roll-call/end", w.owner)
    await request(client, "POST", w.path + "/close", w.owner, {"acknowledged_membership_ids": [w.sam.id]})
    history = " ".join(str(details) for details in await db.scalars(
        select(TeamHistory.details).where(TeamHistory.action.like("team.tag%"))))
    assert "Sam" not in history and "W1SAM" not in history and "barn" not in history and "Hall" not in history
    await setting(client, w.team, w.owner, "retention.tag_whereabouts_days", 90)
    await apply_retention(db, at(60 * 24 * 91))
    db.expire_all()
    notes = (await db.scalars(select(TeamMemberTagEvent))).all()
    assert {"heard", "roll_call_started", "roll_call_ended"} <= {item.kind for item in notes}
    assert all(item.note is None for item in notes)


async def test_net_outputs_and_rows_are_untouched(client, db, owner, outbox):
    team = await create_team(db, owner, name="Public team")
    team.discoverable = True
    helper = await _record(db, team, first_name="Private helper", callsign="W1HLP")
    net = await _closed_net(db, owner, team_id=team.id, ics309_enabled=True, propagation_logging_enabled=True)
    baseline = await net_outputs(client, net, owner)

    async def net_rows():
        return [(await db.execute(select(model.__table__).order_by(model.id))).all()
                for model in (CheckIn, NetRole, ChatMessage)]

    stored = await net_rows()
    path, board = await opened(client, team, owner, net_id=net.id, check_minutes=5)
    row = await start(client, path, owner, helper.id)
    await request(client, "POST", path + "/roll-call", owner)
    await request(client, "POST", f"{path}/tags/{row['id']}/heard", owner, {"channel": "radio"})
    await request(client, "GET", path, owner)
    from datetime import datetime, timezone
    assert await tag_digest.send_overdue_digests(db, datetime.now(timezone.utc) + timedelta(minutes=10)) == 1
    await request(client, "POST", path + "/roll-call/end", owner)
    assert await net_rows() == stored
    assert await net_outputs(client, net, owner) == baseline
    assert (await db.get(TeamTagBoard, board["id"])).net_id == net.id


async def test_an_arrival_saved_between_the_two_reads():
    """The visit is read before its events. Someone marked in between the two
    has an arrival event and no arrival time on the visit yet, which made the
    activity's page fail."""
    from app.teams.accountability import _tag_contacts

    left = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
    arrived = left + timedelta(minutes=20)
    events = [SimpleNamespace(kind="en_route", at=left, channel="phone"), SimpleNamespace(kind="in", at=arrived, channel="radio")]
    read_early = SimpleNamespace(en_route_at=left, in_at=None)
    assert [contact.at for contact in _tag_contacts(read_early, events)] == [left, arrived]
    # A corrected time on the visit still wins over the one first recorded.
    corrected = SimpleNamespace(en_route_at=left, in_at=arrived - timedelta(minutes=5))
    assert _tag_contacts(corrected, events)[1].at == arrived - timedelta(minutes=5)
