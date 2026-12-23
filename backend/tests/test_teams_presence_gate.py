"""M1A-G: does the tag board tell the truth about who is where, under an attempt
to break it? (TEAM-ACTIVATION-CALLOUTS.md 5.19, "Validation Focus for These
Phases".) The feature tests are test_teams_activities, test_teams_meetings,
test_teams_tag_board* and test_teams_tag_devices; this file attacks what they
build on.

problems() works out where everyone is from the event rows alone and compares
that with the stored visits and with what the app answers. It runs after every
test here. Synthetic teams only."""
import asyncio
import json
import random
import re
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models import (
    CheckIn, Net, NetStatus, Team, TeamGrant, TeamMemberInvite, TeamMemberProfile, TeamMembership, TeamMemberTag,
    TeamMemberTagEvent, TeamTagBoard, User,
)
from app.services.account_merge import merge_accounts
from app.services.net_closure import close_net_and_notify
from app.teams import access as A
from app.teams import tag_boards as boards
from app.teams import tag_devices, tag_digest
from app.teams.accounts import unlink_deleted_account
from app.teams.invites import token_hash
from app.teams.members import now
from app.teams.service import create_team
from tests import test_teams_import as imports
from tests.conftest import auth_headers
from tests.test_report_sections import _closed_net
from tests.test_teams_activities import another, asked, race, two, visits  # noqa: F401  (race and two are fixtures)
from tests.test_teams_custom_fields import NOW, _record, build, call
from tests.test_teams_import_gate import reverse
from tests.test_teams_meetings import MEETING, membership, tag_me
from tests.test_teams_tag_board_accountability import outbox  # noqa: F401  (a fixture)
from tests.test_teams_tag_board_live import net_outputs, socket, socket_db  # noqa: F401  (a fixture)
from tests.test_teams_tag_boards import HALL, MOBILE, change, opened, request, start
from tests.test_teams_tag_devices import find, one, paired, tablet, tap
from tests.test_teams_tag_exports import exported

pytestmark = pytest.mark.asyncio
OPEN = boards.OPEN_STATES


# ========== EVENTS AGAINST STATE ==========

def replay(events):
    """(state, struck, times, whether a time was corrected) after these events,
    or ValueError for a history that can't have happened."""
    state, struck, times, corrected = None, False, {}, False
    may_follow = {"en_route": (None,), "in": (None, "en_route"), "moved": ("in",), "out": OPEN}
    for event in events:
        if struck:
            raise ValueError(f"{event.kind} after it was struck")
        if event.kind in may_follow:
            if state not in may_follow[event.kind]:
                raise ValueError(f"{event.kind} from {state}")
            if event.kind != "moved":
                state, times[event.kind + "_at"] = event.kind, event.at
        elif event.kind == "restored":
            if state != "out":
                raise ValueError(f"restored from {state}")
            state = "in" if "in_at" in times else "en_route"
            del times["out_at"]
        elif event.kind == "voided":
            struck = True
        elif event.kind == "edited":
            corrected = True
        elif event.kind not in ("expected_out_changed", "expected_in_changed", "heard", "roll_call_unanswered",
                                "confirmed"):
            raise ValueError(f"unknown event {event.kind}")
    return state, struck, times, corrected


async def problems(session, *, app=True):
    """Everything wrong with every team's presence, as text. Reads only, and
    named columns, so no place or note is decrypted. app also asks the board
    as each team's administrator would see it."""
    found = []
    board_rows = {row.id: row for row in await session.execute(select(
        TeamTagBoard.id, TeamTagBoard.team_id, TeamTagBoard.closed_at, TeamTagBoard.logged_at,
        TeamTagBoard.closed_with_open_tags))}
    visit = TeamMemberTag
    visit_rows = {row.id: row for row in await session.execute(select(
        visit.id, visit.board_id, visit.membership_id, visit.state, visit.voided_at, visit.pending, visit.open_at_close,
        visit.en_route_at, visit.in_at, visit.out_at, visit.expected_in_at))}
    event = TeamMemberTagEvent
    events = (await session.execute(select(
        event.id, event.board_id, event.member_tag_id, event.kind, event.at, event.recorded_at).order_by(event.id))).all()
    teams = dict((await session.execute(select(TeamMembership.id, TeamMembership.team_id))).all())
    by_visit = defaultdict(list)
    for row in events:
        if row.member_tag_id is not None:
            by_visit[row.member_tag_id].append(row)
    found += [f"events for visit {vid}, which is gone" for vid in by_visit.keys() - visit_rows.keys()]

    # ---------- Each visit is what its events say ----------
    here = defaultdict(dict)  # board id: {membership id: state} of everyone not back
    missing = defaultdict(set)  # board id: who is still en route past their expected arrival
    instant = boards.now()
    for vid, row in visit_rows.items():
        history, board = by_visit[vid], board_rows.get(row.board_id)
        if board is None or teams.get(row.membership_id) != board.team_id:
            found.append(f"visit {vid} has no board or no member on its team")
            continue
        if any(item.board_id != row.board_id for item in history):
            found.append(f"visit {vid} has another board's events")
        try:
            state, struck, times, corrected = replay(history)
        except ValueError as error:
            found.append(f"visit {vid}: {error}")
            continue
        if (state, struck) != (row.state, row.voided_at is not None):
            found.append(f"visit {vid} is {row.state}, struck {row.voided_at is not None}; its events say {state}, {struck}")
        for field in ("en_route_at", "in_at", "out_at"):
            stored = getattr(row, field)
            if (field in times) != (stored is not None) or (not corrected and stored != times.get(field)):
                found.append(f"visit {vid} {field} is {stored}; its events say {times.get(field)}")
        if row.pending and (state in OPEN or any(item.kind == "confirmed" for item in history)):
            found.append(f"visit {vid} is waiting to be confirmed, and open or confirmed")
        if state in OPEN and not struck:
            here[row.board_id][row.membership_id] = state
        if row.expected_in_at is not None and "en_route_at" not in times:
            found.append(f"visit {vid} has an expected arrival and was never en route")
        if state == "en_route" and not struck and row.expected_in_at and row.expected_in_at < instant:
            missing[row.board_id].add(row.membership_id)
        if board.closed_at is not None and board.logged_at is None and not row.pending:
            before = replay([item for item in history if item.recorded_at <= board.closed_at])
            if (before[0] in OPEN and not before[1]) != row.open_at_close:
                found.append(f"visit {vid} open_at_close is {row.open_at_close}; its events disagree")
    for bid, board in board_rows.items():
        if board.closed_with_open_tags != any(row.open_at_close for row in visit_rows.values() if row.board_id == bid):
            found.append(f"board {bid} closed_with_open_tags is {board.closed_with_open_tags}")

    # ---------- One place at a time, at every moment, not only now ----------
    # Every write holds the team's lock, so event ids are the order things happened in.
    at = defaultdict(dict)  # membership id: {visit id: board id}
    for item in events:
        row = visit_rows.get(item.member_tag_id)
        if row is None:
            continue
        places = at[row.membership_id]
        for vid, bid in list(places.items()):
            if board_rows[bid].closed_at is not None and board_rows[bid].closed_at <= item.recorded_at:
                del places[vid]
        if item.kind in ("en_route", "in", "restored") and not (
                board_rows[row.board_id].closed_at and board_rows[row.board_id].closed_at <= item.recorded_at):
            places[row.id] = row.board_id
        elif item.kind in ("out", "voided"):
            places.pop(row.id, None)
        if len(places) > 1:
            found.append(f"member {row.membership_id} was at boards {sorted(places.values())} at once (event {item.id})")
    now_open = Counter(mid for bid, people in here.items() if board_rows[bid].closed_at is None for mid in people)
    found += [f"member {mid} has {count} open visits" for mid, count in now_open.items() if count > 1]

    # ---------- And the app says the same ----------
    if app:
        for team in await session.scalars(select(Team).where(Team.id.in_({row.team_id for row in board_rows.values()}))):
            admin = await session.scalar(select(User).join(TeamMembership, TeamMembership.user_id == User.id).join(
                TeamGrant, TeamGrant.membership_id == TeamMembership.id).where(
                TeamMembership.team_id == team.id, TeamGrant.kind == "team_admin", TeamGrant.revoked_at.is_(None)).limit(1))
            if admin is None:
                continue
            access = await A.load_team_access(session, team, admin)
            for board in await session.scalars(select(TeamTagBoard).where(TeamTagBoard.team_id == team.id)):
                detail = await boards.board_detail(session, access, board)
                shown = {row["membership_id"]: row["state"] for row in detail["tags"]
                         if row["voided_at"] is None and row["state"] in OPEN}
                counted = Counter(here[board.id].values())
                if shown != here[board.id] or (detail["in_count"], detail["en_route_count"]) != (counted["in"], counted["en_route"]):
                    found.append(f"board {board.id} shows {shown}, {detail['in_count']} in; its events say {here[board.id]}")
                flagged = {row["membership_id"] for row in detail["tags"] if row["past_arrival"]}
                if flagged != missing[board.id] or any(row["past_arrival"] and not row["overdue"] for row in detail["tags"]):
                    found.append(f"board {board.id} has {flagged} past their expected arrival; it is {missing[board.id]}")
                if detail["overdue_count"] < len(missing[board.id]):
                    found.append(f"board {board.id} counts {detail['overdue_count']} overdue, under those not arrived")
                if any(not (row["name"] or row["callsign"]) for row in detail["tags"]):
                    found.append(f"board {board.id} has someone with no name")
    return found


def separate(engine):
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


@pytest.fixture(autouse=True)
async def truth(engine):
    """Every test in this file ends with the events and the board agreeing."""
    yield
    async with separate(engine)() as session:
        assert await problems(session) == []


@pytest.fixture
async def raced(race):  # noqa: F811
    yield race
    async with race["sessions"]() as session:
        assert await problems(session) == []


async def test_the_checker_finds_what_it_looks_for(client, db, owner, two, engine):  # noqa: F811
    """A checker that never complains proves nothing. Each corruption is put back."""
    drill, meeting = (board["id"] for board in two["boards"])
    visit, = await visits(db)
    arrival = await db.scalar(select(TeamMemberTagEvent))

    async def spoiled(model, ident, **values):
        before = {key: getattr(await db.get(model, ident, populate_existing=True), key) for key in values}
        await db.execute(update(model).where(model.id == ident).values(**values))
        result = await problems(db)
        await db.execute(update(model).where(model.id == ident).values(**before))
        return " ".join(result)

    assert await problems(db) == []
    assert "its events say in" in await spoiled(TeamMemberTag, visit.id, state="out")
    assert "in_at" in await spoiled(TeamMemberTag, visit.id, in_at=NOW - timedelta(days=1))
    assert "struck True" in await spoiled(TeamMemberTag, visit.id, voided_at=NOW)
    assert "never en route" in await spoiled(TeamMemberTag, visit.id, expected_in_at=NOW)
    assert "open_at_close" in await spoiled(TeamTagBoard, drill, closed_at=now())
    assert "out from None" in await spoiled(TeamMemberTagEvent, arrival.id, kind="out")
    assert "which is gone" in await spoiled(TeamMemberTagEvent, arrival.id, member_tag_id=999)
    # A second open visit made behind new_visit's back.
    moment = now()
    extra = TeamMemberTag(board_id=meeting, membership_id=visit.membership_id, ordinal=1, state="in", in_at=moment, mobile=True)
    db.add(extra)
    await db.flush()
    db.add(TeamMemberTagEvent(board_id=meeting, member_tag_id=extra.id, kind="in", at=moment, recorded_at=moment, channel="radio"))
    await db.flush()
    text = " ".join(await problems(db))
    assert "at once" in text and "has 2 open visits" in text
    await db.rollback()


# ========== ATTACK 1: ONE OPEN VISIT, EVERY WAY IN, ALL AT ONCE ==========

@pytest.mark.parametrize("seed", range(4))
async def test_storm(raced, seed):
    """Six people, three activities, a tablet, and every write there is, eight
    requests at a time over separate connections. The truth is checked after
    each burst, so a wrong moment can't be tidied up by a later one."""
    client, admin, team, sessions = raced["client"], raced["user"], raced["team"], raced["sessions"]
    dice, people, root = random.Random(seed), raced["people"], f"/{team.id}/tag-boards"
    accounts = {}
    async with sessions() as session:
        for number, mid in enumerate(people[:3]):
            user = User(email=f"p{number}@example.com", callsign=f"KC1PER{number}", name=f"Person{number}", is_active=True)
            session.add(user)
            await session.flush()
            (await session.get(TeamMembership, mid)).user_id = user.id
            accounts[mid] = user
        await session.commit()
    key = await paired(client, team, admin)
    statuses, moves = Counter(), 0

    async def send(method, path, user, body):
        result = await call(client, method, path, user, body)
        # 403: it closed, or nothing there to leave. Anything else is not an answer.
        assert result.status_code in (200, 201, 403, 409, 422), (path, body, result.text)
        statuses[result.status_code] += 1
        return result

    async def open_now():
        return [item for item in (await request(client, "GET", root, admin))["boards"] if not item["closed_at"]]

    async def refill():
        kinds = [dict(kind="drill"), {**MEETING, "name": "Meeting"}, dict(kind="activation")]
        while len(running := await open_now()) < 3:
            await opened(client, team, admin, seen_open_ids=[item["id"] for item in running],
                         **{"name": "Practice", **dice.choice(kinds)})

    async def arrive(path, mid):
        nonlocal moves
        user, channel = (accounts[mid], "self") if mid in accounts and dice.random() < .5 else (admin, "radio")
        body = {"kind": dice.choice(("in", "in", "en_route")), "channel": channel, "membership_id": mid, "place": MOBILE}
        # No dice for the expected arrival, so each seed still storms as it did.
        if body["kind"] == "en_route":
            body["expected_in_at"] = (now() - timedelta(hours=1)).isoformat()
        result = await send("POST", path + "/tags", user, body)
        detail = result.json().get("detail")
        if result.status_code == 409 and isinstance(detail, dict) and detail["elsewhere"]:
            result = await send("POST", path + "/tags", user, {**body, "moving_from": detail["elsewhere"]["reference"]})
            moves += result.status_code == 200
        if result.status_code == 200 and body["kind"] == "en_route" and mid % 2:
            row = result.json()
            corrected = await send("PATCH", f"{path}/tags/{row['id']}", admin, {
                "channel": "phone", "version": row["version"], "expected_in_at": (now() + timedelta(hours=1)).isoformat()})
            statuses["arrival corrected"] += corrected.status_code == 200

    async def later(path, mid, kind=None):
        """Leave, change places, arrive or strike, with whatever version was on screen."""
        rows = [row for row in (await request(client, "GET", path, admin))["tags"]
                if row["membership_id"] == mid and row["state"] != "out" and not row["voided_at"]]
        await asyncio.sleep(dice.random() / 100)
        if rows:
            row, kind = rows[0], kind or dice.choice(("out", "out", "moved", "in", "void"))
            body = {"channel": "phone", "version": row["version"]}
            if kind == "void":
                await send("POST", f"{path}/tags/{row['id']}/void", admin, {**body, "reason": "Wrong person"})
            else:
                await send("POST", path + "/tags", admin, {
                    **body, "kind": kind, "membership_id": mid, "member_tag_id": row["id"], **({"place": HALL} if kind == "moved" else {})})

    async def wrong_person(path, mid):
        await arrive(path, mid)
        await later(path, mid, "void")

    async def at_the_door(path, mid):
        headers = {"X-Tag-Device-Key": key}
        found = await client.post("/api/tablet/search", headers=headers, json={"text": "person"})
        assert found.status_code in (200, 409, 429)
        for person in found.json().get("people", [])[:2]:
            tapped = await client.post("/api/tablet/tag", headers=headers, json={"person": person["person"]})
            assert tapped.status_code in (200, 409, 429)
            statuses[f"tablet {tapped.status_code}"] += 1

    async def everyone_out(path, mid):
        await send("POST", path + "/everyone-out", admin, {})

    async def close(path, mid):
        refused = await send("POST", path + "/close", admin, {})
        if refused.status_code == 409:
            await send("POST", path + "/close", admin, {"acknowledged_membership_ids": [
                person["membership_id"] for person in refused.json()["detail"]["open_tags"]]})

    async def change_kind(path, mid):
        await send("PUT", path + "/kind", admin, dice.choice((
            {"kind": "drill"}, {"kind": "meeting", "place": {"place_text": "Annex"}})))

    acts = [arrive] * 8 + [later] * 4 + [wrong_person] * 3 + [at_the_door, everyone_out, close, change_kind]
    for _ in range(12):
        await refill()
        paths = [f"{root}/{item['id']}" for item in await open_now()]
        await asyncio.gather(*(dice.choice(acts)(dice.choice(paths), dice.choice(people)) for _ in range(8)))
        async with sessions() as session:
            assert await problems(session, app=False) == []
    async with sessions() as session:
        restored = await session.scalar(select(func.count()).select_from(TeamMemberTagEvent).where(
            TeamMemberTagEvent.kind == "restored"))
    # The storm did happen: people moved, some of them back, and plenty was refused.
    assert restored and moves >= 3 and statuses[409] >= 5 and statuses[200] >= 20, (restored, moves, statuses)
    assert statuses["arrival corrected"], statuses


async def three_open(raced):
    client, team, user = raced["client"], raced["team"], raced["user"]
    first, a = await opened(client, team, user, name="First", kind="drill")
    second, b = await another(client, team, user, a, **{**MEETING, "name": "Second"})
    third, _ = await another(client, team, user, a, b, name="Third")
    return first, second, third


def body_for(mid, **extra):
    return {"kind": "in", "channel": "radio", "membership_id": mid, "place": MOBILE, **extra}


async def test_two_yeses_for_one_visit(raced):
    """Two recorders are both asked about the same visit and both say yes."""
    first, second, third = await three_open(raced)
    client, user = raced["client"], raced["user"]
    for mid in raced["people"]:
        await start(client, first, user, mid)
        yes = [(path, (await asked(client, path, user, mid))["reference"]) for path in (second, third)]
        results = await asyncio.gather(*(call(client, "POST", path + "/tags", user, body_for(mid, moving_from=reference))
                                         for path, reference in yes))
        assert sorted(result.status_code for result in results) == [200, 409]
        # The one who lost is asked about where they are now, not told it worked.
        loser = next(result for result in results if result.status_code == 409).json()["detail"]["elsewhere"]
        assert loser["activity"] in ("Second", "Third")


async def test_a_move_racing_a_strike_and_everyone_out(raced):
    first, second, third = await three_open(raced)
    client, user = raced["client"], raced["user"]
    for mid in raced["people"]:
        row = await start(client, second, user, mid)
        reference = (await asked(client, third, user, mid))["reference"]
        ending = (call(client, "POST", f"{second}/tags/{row['id']}/void", user,
                       {"version": row["version"], "channel": "phone", "reason": "Wrong"}) if mid % 2
                  else call(client, "POST", second + "/everyone-out", user, {}))
        move, end = await asyncio.gather(
            call(client, "POST", third + "/tags", user, body_for(mid, moving_from=reference)), ending)
        assert sorted((move.status_code, end.status_code)) == [200, 409], (move.text, end.text)
        # Exactly one ending was written, whichever won.
        async with raced["sessions"]() as session:
            ended = await session.scalar(select(func.count()).select_from(TeamMemberTagEvent).where(
                TeamMemberTagEvent.member_tag_id == row["id"], TeamMemberTagEvent.kind.in_(("out", "voided"))))
        assert ended == 1


async def test_a_tablet_racing_a_phone(raced):
    """The same person tapped at the door of one meeting and tagged in at a
    drill at the same moment: one of them, and the tablet never moves anybody."""
    first, second, _ = await three_open(raced)
    client, user = raced["client"], raced["user"]
    key = await paired(client, raced["team"], user)
    for number, mid in enumerate(raced["people"]):
        person = await one(client, key, f"person{number}")
        results = await asyncio.gather(
            client.post("/api/tablet/tag", headers={"X-Tag-Device-Key": key}, json={"person": person["person"]}),
            call(client, "POST", first + "/tags", user, body_for(mid)))
        assert sorted(result.status_code for result in results) == [200, 409], [result.text for result in results]


async def test_an_arrival_racing_the_change_to_a_meeting(raced):
    """Everyone-out must not reach somebody who arrived at a drill."""
    client, team, user = raced["client"], raced["team"], raced["user"]
    seen = []
    for mid in raced["people"]:
        path, board = await opened(client, team, user, kind="drill", seen_open_ids=seen)
        seen.append(board["id"])
        arrived, changed = await asyncio.gather(
            call(client, "POST", path + "/tags", user, body_for(mid)),
            call(client, "PUT", path + "/kind", user, {"kind": "meeting", "place": {"place_text": "Annex"}}))
        assert arrived.status_code == 200 and changed.status_code in (200, 409)
        out = await call(client, "POST", path + "/everyone-out", user, {})
        # First the change: they arrived at a meeting. First the arrival: it stayed a drill.
        assert out.status_code == (200 if changed.status_code == 200 else 403)
        if changed.status_code == 409:
            await request(client, "POST", path + "/close", user, {"acknowledged_membership_ids": [mid]})


async def test_one_person_on_two_teams(client, db, owner):
    """Teams are separate organizations. 5.19's rule is applied within one, and
    neither is told about the other (see the gate report: not settled by 5.19)."""
    county, town = await create_team(db, owner, name="County"), await create_team(db, owner, name="Town")
    await db.commit()
    first, a = await opened(client, county, owner, name="County shelter")
    second, b = await opened(client, town, owner, name="Town hall")
    await tag_me(client, first, owner, a["my_membership_id"], place=HALL)
    row = await tag_me(client, second, owner, b["my_membership_id"], place=HALL)
    assert "County shelter" not in json.dumps(row)
    assert [visit.state for visit in await visits(db)] == ["in", "in"]


# ========== ATTACK 2: TWO RECORDS FOR ONE PERSON ==========

async def person_with_account(db, team, number, name, **profile):
    user = User(email=f"{number}@example.com", callsign=f"KC1DU{number}", name=name, is_active=True)
    db.add(user)
    await db.flush()
    return user, await _record(db, team, user, **profile)


async def test_merging_two_accounts_that_are_both_tagged_in(client, db, owner):
    """The merge keeps two roster records, so both open visits stay, each
    under a name. Neither is closed by the app: it can't know which is true."""
    team = await create_team(db, owner, name="County")
    source, left = await person_with_account(db, team, "ONE", "Morgan Two")
    target, kept = await person_with_account(db, team, "TWO", "Morgan Two")
    await db.commit()
    first, a = await opened(client, team, owner, name="First")
    second, b = await another(client, team, owner, a, name="Second")
    await start(client, first, owner, left.id)
    await start(client, second, owner, kept.id)
    await merge_accounts(db, source, target)
    await db.commit()
    assert [(visit.membership_id, visit.state) for visit in await visits(db)] == [(left.id, "in"), (kept.id, "in")]
    rows = (await request(client, "GET", first, owner))["tags"]
    assert (rows[0]["name"], rows[0]["callsign"], rows[0]["state"]) == ("Morgan Two", "KC1DUONE", "in")
    # Closing still names the one left behind, and the keeper can tag them out.
    refused = await request(client, "POST", first + "/close", owner, {}, 409)
    assert refused["detail"]["open_tags"][0]["callsign"] == "KC1DUONE"
    await change(client, first, owner, rows[0], "out")


async def test_a_claim_mid_visit_joins_nothing_and_loses_nothing(client, db, owner):
    """An account-less record that is tagged in gets its account. A person who
    already has a record is refused, so no claim ever joins two."""
    team = await create_team(db, owner, name="County")
    record = await _record(db, team, first_name="Avery", callsign="KC1AVE")
    other_record = await _record(db, team, first_name="Second", callsign="KC1AVE")
    user = User(email="avery@example.com", callsign="KC1AVE", name="Avery", is_active=True)
    db.add(user)
    for number, member in enumerate((record, other_record)):
        db.add(TeamMemberInvite(membership_id=member.id, email="avery@example.com", token_hash=token_hash(f"token{number}"),
                                sent_at=now(), expires_at=now() + timedelta(days=1), sent_by_id=owner.id))
    await db.commit()
    first, a = await opened(client, team, owner, name="First")
    second, _ = await another(client, team, owner, a, name="Second")
    row = await start(client, first, owner, record.id)
    await start(client, second, owner, other_record.id)
    await request(client, "POST", "/invites/token0/claim", user)
    await request(client, "POST", "/invites/token1/claim", user, status=409)
    # Their own phone now finds the visit somebody else began, and asks about it.
    question = (await tag_me(client, second, user, record.id, 409, place=HALL))["detail"]["elsewhere"]
    assert question["activity"] == "First"
    await change(client, first, user, row, "out", "self")
    assert [visit.state for visit in await visits(db)] == ["out", "in"]


async def test_a_member_typed_in_as_a_guest_is_asked_about(client, db, owner, two):  # noqa: F811
    """By name or callsign, and only for a member the recorder could pick."""
    team, users, target = two["team"], two["users"], two["target"]
    mate = await membership(db, team, users["teammate"])
    name, path = users["teammate"].name, two["meeting"] + "/guests"
    before = await db.scalar(select(func.count()).select_from(TeamMembership))
    for typed in (name, f"  {name.upper()} ", users["teammate"].callsign.lower(), f"Someone ({users['teammate'].callsign})"):
        found, = (await request(client, "POST", path, owner, {"name": typed}, 409))["detail"]["on_roster"]
        assert found["membership_id"] == mate.id
    assert await db.scalar(select(func.count()).select_from(TeamMembership)) == before
    # North's manager can't pick somebody in South, so nothing is said about them.
    south = await db.scalar(select(TeamMemberProfile.membership_id).join(
        TeamMembership, TeamMembership.id == TeamMemberProfile.membership_id).where(TeamMembership.user_id == users["unit_out"].id))
    north = (await request(client, "GET", two["meeting"], users["unit_in"]))
    assert south not in {person["membership_id"] for person in north["tag_choices"]} and north["guest_unit_ids"]
    await request(client, "POST", path, users["unit_in"], {
        "name": users["unit_out"].name, "unit_id": north["guest_unit_ids"][0]}, 201)
    # Someone else of the same name is a guest once the recorder says so.
    guest = await request(client, "POST", path, owner, {"name": name, "not_on_roster": True}, 201)
    assert guest["membership_id"] != mate.id
    # A bracket on its own doesn't match the members who have no callsign.
    mate_account = await db.get(type(users["teammate"]), users["teammate"].id)
    callsign, mate_account.callsign = mate_account.callsign, None
    await db.commit()
    await request(client, "POST", path, owner, {"name": "Pat ( visitor )"}, 201)
    mate_account.callsign = callsign
    await db.commit()
    # A member already on this board isn't offered, and a guest or former member never is.
    await start(client, two["meeting"], owner, mate.id)
    await request(client, "POST", path, owner, {"name": name}, 201)
    await request(client, "POST", path, owner, {"name": name}, 201)
    assert target.id not in {visit.membership_id for visit in await visits(db, board_id=two["boards"][1]["id"])}


# ========== ATTACK 3: OPENING AN ACTIVITY TO PULL PEOPLE OFF ANOTHER ==========

@pytest.fixture
async def raid(client, db, owner):
    """A shelter with four people in. A plain member has started their own
    activity and so keeps it; they have no part in the shelter."""
    team, target, users, _ = await build(db, owner)
    there = [await _record(db, team, first_name=name) for name in ("Avery", "Blake", "Casey", "Drew")]
    added = await _record(db, team, first_name="Emery")
    await db.commit()
    shelter, a = await opened(client, team, owner, name="Shelter activation", kind="activation")
    rows = [await start(client, shelter, owner, member.id, place={"place_text": "Lincoln School"},
                        task_label="Generator watch", note="Knee is bad") for member in there]
    raider = users["member"]
    mine, b = await another(client, team, raider, a, name="Mine")
    return dict(team=team, users=users, raider=raider, shelter=shelter, mine=mine, there=there, added=added, rows=rows, ids=(a["id"], b["id"]))


async def test_a_raid_is_asked_about_each_time_and_signed(client, db, owner, raid, socket_db):  # noqa: F811
    raider, mine, shelter = raid["raider"], raid["mine"], raid["shelter"]
    # The other board can't be written to directly, whatever it is called there.
    for row in raid["rows"][:1]:
        await change(client, shelter, raider, row, "out", status=403)
        await request(client, "POST", f"{shelter}/tags/{row['id']}/void", raider,
                      {"version": 1, "channel": "radio", "reason": "x"}, 403)
        await request(client, "POST", f"{shelter}/tags/{row['id']}/attendee-out", raider, {"version": 1}, 403)
        await change(client, mine, raider, row, "out", status=404)
    await request(client, "POST", shelter + "/everyone-out", raider, {}, 403)
    await request(client, "POST", shelter + "/close", raider, {}, 403)
    # No bulk move: one yes is for one person, one activity and one moment.
    yes = {member.id: (await asked(client, mine, raider, member.id))["reference"] for member in raid["there"]}
    assert len(set(yes.values())) == 4
    for mid, reference in yes.items():
        for wrong in set(yes.values()) - {reference}:
            await start(client, mine, raider, mid, moving_from=wrong, status=409)
    assert {visit.state for visit in await visits(db, board_id=raid["ids"][0])} == {"in"}
    # Moved one at a time, each is on the shelter's board at once, signed.
    async with socket(raid["ids"][0], owner) as (_, frames):
        for mid, reference in yes.items():
            await start(client, mine, raider, mid, moving_from=reference)
        told = [json.loads(frame["text"])["data"] for frame in frames]
    assert [(row["membership_id"], row["state"]) for row in told] == [(mid, "out") for mid in yes]
    detail = await request(client, "GET", shelter, owner)
    for row in detail["tags"]:
        last = row["events"][-1]
        assert (last["kind"], last["recorded_by"], last["note"]) == ("out", raider.callsign, boards.MOVED_NOTE)
    assert detail["in_count"] == 0


async def test_a_teammate_looking_on_never_reads_the_notes(client, db, owner, raid, socket_db):  # noqa: F811
    """Everything the raider can read about the person, before and after. Who is
    where is theirs to know while it is open. What was written about them isn't."""
    raider, mine, shelter, team = raid["raider"], raid["mine"], raid["shelter"], raid["team"]
    member, row = raid["there"][0], raid["rows"][0]
    async with socket(raid["ids"][1], raider) as (_, frames), socket(f"team/{team.id}", raider) as (_, listing):
        refused = await start(client, mine, raider, member.id, status=409)
        reference = refused["detail"]["elsewhere"]["reference"]
        early = await start(client, mine, raider, member.id, moving_from=reference, at="2020-01-01T00:00:00Z", status=422)
        async with socket(raid["ids"][0], raider) as (_, looking), socket(raid["ids"][0], owner) as (_, keeping):
            noted = await start(client, shelter, owner, raid["added"].id, place={"place_text": "Lincoln School"}, note="Knee is worse")
            watched, kept = ("".join(frame["text"] for frame in each) for each in (looking, keeping))
        there = await request(client, "GET", shelter, raider)
        moved = await start(client, mine, raider, member.id, moving_from=reference)
        live = [frame["text"] for frame in (*frames, *listing)]
    assert {row["place"] for row in there["tags"]} == {"Lincoln School"} and noted["events"][0]["note"] == "Knee is worse"
    assert "Lincoln School" in watched and "Knee is worse" in kept
    told = [refused, early, moved, live, watched, there, await request(client, "GET", mine, raider), await exported(client, mine, raider),
            (await call(client, "GET", f"/{team.id}/hours", raider)).json()]
    text = json.dumps(told)
    for secret in ("Knee", boards.MOVED_NOTE, f"activity={raid['ids'][0]}"):
        assert secret not in text, secret
    # Somebody who is there reads them, as the keeper does.
    me = (await request(client, "GET", mine, raider))["my_membership_id"]
    await tag_me(client, shelter, raider, me, place=MOBILE)
    assert "Knee is bad" in json.dumps(await request(client, "GET", shelter, raider))
    assert str(raid["ids"][0]) not in {str(event.get("board_id")) for event in moved["events"]}
    # Staff-only reads of the same facts stay shut.
    await request(client, "GET", f"/{team.id}/history", raider, status=403)
    assert (await call(client, "POST", shelter + "/export", raider)).status_code == 403


async def test_what_the_raider_can_still_work_out(client, db, owner, raid):
    """Every teammate sees who is where while it is open (Brad, 2026-12-23), so
    a move shows where it came from, before and after."""
    raider, mine, shelter = raid["raider"], raid["mine"], raid["shelter"]
    member, blake = raid["there"][:2]

    async def count():
        return (await request(client, "GET", shelter + "/header", raider))["in_count"]

    # 1. Every teammate reads how many are in at each activity, so a move shows where it came from.
    before, question = await count(), await asked(client, mine, raider, member.id)
    await start(client, mine, raider, member.id, moving_from=question["reference"])
    assert (before, await count()) == (4, 3)
    # 2. Anyone may tag themselves in anywhere, and whoever is listed reads the whole board, even after leaving.
    me = (await request(client, "GET", mine, raider))["my_membership_id"]
    row = await tag_me(client, shelter, raider, me, place=MOBILE)
    await change(client, shelter, raider, row, "out", "self")
    seen = {row["membership_id"]: row["place"] for row in (await request(client, "GET", shelter, raider))["tags"]}
    assert seen[blake.id] == "Lincoln School"


async def test_a_move_may_have_a_typed_time(client, db, owner, raid):
    """Not before they arrived there. The person themselves can type one too."""
    raider, mine, shelter = raid["raider"], raid["mine"], raid["shelter"]
    member, blake = raid["there"][:2]
    arrived = (await visits(db, membership_id=member.id))[0].in_at
    question = await asked(client, mine, raider, member.id)
    times = [arrived + timedelta(seconds=seconds) for seconds in (-86400, -1)]
    for at in times:
        early = await start(client, mine, raider, member.id, moving_from=question["reference"], at=at.isoformat(), status=422)
        assert early["detail"] == "Enter a time after they tagged in at the other activity."
    # The question itself doesn't depend on the time either.
    assert await start(client, mine, raider, member.id, at=times[0].isoformat(), status=409) == await start(
        client, mine, raider, member.id, status=409)
    await start(client, mine, raider, member.id, moving_from=question["reference"])
    question = await asked(client, mine, owner, blake.id)
    early = await start(client, mine, owner, blake.id, moving_from=question["reference"], at=times[0].isoformat(), status=422)
    assert early["detail"] == "Enter a time after they tagged in at the other activity."
    await start(client, mine, owner, blake.id, moving_from=question["reference"], at=now().isoformat())
    # The raider's own visit there is theirs to time.
    me = (await request(client, "GET", mine, raider))["my_membership_id"]
    await tag_me(client, shelter, raider, me, place=MOBILE)
    question = await tag_me(client, mine, raider, me, 409, place=MOBILE)
    await tag_me(client, mine, raider, me, place=MOBILE, moving_from=question["detail"]["elsewhere"]["reference"], at=now().isoformat())


async def after(client, path, user, row, status=200):
    return await request(client, "GET", f"{path}/tags/{row['id']}/after-void", user, status=status)


async def strike(client, path, user, row, status=200):
    return await request(client, "POST", f"{path}/tags/{row['id']}/void", user,
                         {"version": row["version"], "channel": "radio", "reason": "Wrong Avery"}, status)


async def brought(client, path, user, mid, **extra):
    question = await asked(client, path, user, mid)
    return await start(client, path, user, mid, moving_from=question["reference"], **extra)


async def test_striking_a_mistaken_move_puts_them_back(client, db, owner, raid, socket_db):  # noqa: F811
    """The wrong Avery is moved, and the raider strikes their own mistake. Both
    boards say so at once, signed."""
    raider, mine, shelter = raid["raider"], raid["mine"], raid["shelter"]
    member, before = raid["there"][0], raid["rows"][0]
    row = await brought(client, mine, raider, member.id)
    # Retention clears notes, so the note can't be what tells the move apart.
    await db.execute(update(TeamMemberTagEvent).values(note=None))
    await db.commit()
    back = await after(client, mine, raider, row)
    assert back == await after(client, mine, owner, row)
    assert (back["state"], back["activity"]) == ("in", "Shelter activation")
    await after(client, mine, raid["users"]["teammate"], row, 403)
    async with socket(raid["ids"][0], owner) as (_, there), socket(raid["ids"][1], raider) as (_, here):
        struck = await strike(client, mine, raider, row)
        told, = [json.loads(frame["text"]) for frame in there]
        assert here
    assert struck["after_void"] == back and struck["voided_at"]
    assert (told["header"]["in_count"], told["data"]["state"], told["data"]["out_at"]) == (4, "in", None)
    now_there = next(item for item in (await request(client, "GET", shelter, owner))["tags"] if item["id"] == before["id"])
    # The same visit with its own arrival, place and task. The departure stays in its history.
    for field in ("in_at", "place", "task_label", "ordinal"):
        assert now_there[field] == before[field]
    assert [event["kind"] for event in now_there["events"]] == ["in", "out", "restored"]
    assert now_there["events"][-1]["recorded_by"] == raider.callsign
    # Putting them back is not hearing from them.
    assert now_there["last_heard_at"] == before["last_heard_at"]
    # It can be done again, and undone again.
    row = await brought(client, mine, raider, member.id)
    assert (await strike(client, mine, raider, row))["after_void"] == back
    left = next(item for item in (await request(client, "GET", shelter, owner))["tags"] if item["id"] == before["id"])
    left = await change(client, shelter, owner, left, "out")
    assert left["presence_minutes"] is not None
    assert [visit.state for visit in await visits(db, membership_id=member.id) if visit.voided_at is None] == ["out"]


async def test_back_to_en_route_and_through_a_chain(client, db, owner, two):  # noqa: F811
    """First, Second, Third. Striking the last goes back one at a time, and to
    en route when that is what they were."""
    first, second = two["drill"], two["meeting"]
    person = await _record(db, two["team"], first_name="Avery")
    await db.commit()
    third, _ = await another(client, two["team"], owner, *two["boards"], name="Third")
    await start(client, first, owner, person.id, kind="en_route")
    b = await brought(client, second, owner, person.id)
    c = await brought(client, third, owner, person.id)
    # Still at Third, so striking Second changes nothing about where they are.
    assert await after(client, second, owner, b, 200) == {"state": None, "activity": None, "nowhere": False}
    assert (await strike(client, third, owner, c))["after_void"]["state"] == "in"
    b = next(item for item in (await request(client, "GET", second, owner))["tags"] if item["id"] == b["id"])
    assert b["state"] == "in" and (await strike(client, second, owner, b))["after_void"]["state"] == "en_route"
    assert [visit.state for visit in await visits(db, membership_id=person.id) if visit.voided_at is None] == ["en_route"]


async def test_when_they_cannot_be_put_back_the_striker_is_told(client, db, owner, two):  # noqa: F811
    team, drill, meeting = two["team"], two["drill"], two["meeting"]
    people = [await _record(db, team, first_name=name) for name in ("Avery", "Blake", "Casey", "Drew")]
    await db.commit()
    avery, blake, casey, drew = (person.id for person in people)
    nothing = {"state": None, "activity": None, "nowhere": False}
    # Tagged in here with nothing before: an ordinary strike.
    row = await start(client, meeting, owner, drew)
    assert await after(client, meeting, owner, row) == (await strike(client, meeting, owner, row))["after_void"] == nothing
    # Tagged out there and in here by hand, a moment apart, is not a move.
    row = await start(client, drill, owner, casey)
    await change(client, drill, owner, row, "out")
    row = await start(client, meeting, owner, casey)
    assert (await strike(client, meeting, owner, row))["after_void"] == nothing
    # Moved, left, and then came to something else and left that too.
    await start(client, drill, owner, blake)
    row = await change(client, meeting, owner, await brought(client, meeting, owner, blake), "out")
    third, _ = await another(client, team, owner, *two["boards"], name="Third")
    await change(client, third, owner, await start(client, third, owner, blake), "out")
    assert (await strike(client, meeting, owner, row))["after_void"] == nothing
    # Moved, and the first activity has closed since.
    await start(client, drill, owner, avery)
    row = await brought(client, meeting, owner, avery)
    await request(client, "POST", drill + "/close", owner, {"acknowledged_membership_ids": [two["target"].id]})
    lost = {"state": None, "activity": None, "nowhere": True}
    assert await after(client, meeting, owner, row) == (await strike(client, meeting, owner, row))["after_void"] == lost
    assert {visit.state for visit in await visits(db) if visit.membership_id != two["target"].id} == {"out", "in"}
    assert all(visit.voided_at for visit in await visits(db, state="in") if visit.membership_id != two["target"].id)


async def test_a_visit_put_back_is_one_stay_in_the_hours_and_the_export(client, db, owner, two):  # noqa: F811
    """Three hours at the drill with a mistaken move in the middle."""
    drill, meeting, row = two["drill"], two["meeting"], two["row"]
    began = now().replace(microsecond=0) - timedelta(hours=3)
    # The drill had opened by then.
    await db.execute(update(TeamTagBoard).values(opened_at=began))
    await db.execute(update(TeamMembership).values(created_at=began - timedelta(days=9), stage_changed_at=began - timedelta(days=9)))
    await db.execute(update(TeamMemberTag).values(in_at=began))
    await db.execute(update(TeamMemberTagEvent).values(at=began))
    await db.commit()
    moved = await brought(client, meeting, owner, two["target"].id)
    await strike(client, meeting, owner, moved)
    row = next(item for item in (await request(client, "GET", drill, owner))["tags"] if item["id"] == row["id"])
    await change(client, drill, owner, row, "out", at=(began + timedelta(minutes=179)).isoformat())
    hours = (await call(client, "GET", f"/{two['team'].id}/hours?period={began.date()}..{now().date() + timedelta(days=1)}", owner)).json()
    assert (hours["totals"]["minutes"], hours["totals"]["overlap_elsewhere_minutes"]) == (179, 0)
    rows, _ = await exported(client, drill, owner)
    assert [(item["Presence minutes"], item["Recorded by"]) for item in rows] == [("179", row["events"][0]["recorded_by"])]
    await exported(client, meeting, owner, 409)


async def test_a_strike_racing_everything(raced):
    """Striking a move against another move, a close, and the same strike."""
    first, second, third = await three_open(raced)
    client, user = raced["client"], raced["user"]

    def void(row):
        return call(client, "POST", f"{second}/tags/{row['id']}/void", user, {
            "version": row["version"], "channel": "radio", "reason": "Wrong"})

    async def where(mid):
        async with raced["sessions"]() as session:
            assert await problems(session) == []
            return (await session.execute(select(TeamTagBoard.name).join(
                TeamMemberTag, TeamMemberTag.board_id == TeamTagBoard.id).where(
                TeamMemberTag.membership_id == mid, TeamMemberTag.state.in_(OPEN), TeamMemberTag.voided_at.is_(None),
                TeamTagBoard.closed_at.is_(None)))).scalars().all()

    for mid in raced["people"][:3]:
        await start(client, first, user, mid)
        row = await brought(client, second, user, mid)
        reference = (await asked(client, third, user, mid))["reference"]
        struck, moved = await asyncio.gather(void(row), call(
            client, "POST", third + "/tags", user, body_for(mid, moving_from=reference)))
        assert sorted((struck.status_code, moved.status_code)) == [200, 409]
        assert await where(mid) == (["First"] if struck.status_code == 200 else ["Third"])
    mid = raced["people"][3]
    await start(client, first, user, mid)
    row = await brought(client, second, user, mid)
    assert sorted(result.status_code for result in await asyncio.gather(void(row), void(row), void(row))) == [200, 403, 403]
    assert await where(mid) == ["First"]
    # Closing First: either it lists them, or it closed first and the strike says they are nowhere.
    mid = raced["people"][4]
    await start(client, first, user, mid)
    row = await brought(client, second, user, mid)
    inside = [item["membership_id"] for item in (await request(client, "GET", first, user))["tags"]
              if item["state"] != "out" and not item["voided_at"]]
    struck, closed = await asyncio.gather(void(row), call(
        client, "POST", first + "/close", user, {"acknowledged_membership_ids": inside}))
    assert struck.status_code == 200
    if closed.status_code == 200:
        assert struck.json()["after_void"]["nowhere"] and await where(mid) == []
    else:
        assert mid in {person["membership_id"] for person in closed.json()["detail"]["open_tags"]} and await where(mid) == ["First"]


# ========== ATTACK 4: A TAG IS NOT A CHECK-IN ==========

async def stored(db, *models):
    return [(await db.execute(select(model.__table__).order_by(model.id))).all() for model in models]


async def test_moving_between_boards_on_one_net_reaches_no_net_output(client, db, owner):
    """The feature tests cover one linked board. Here two boards share the net,
    one is a meeting, people move, a tablet taps, everyone leaves, both close."""
    team = await create_team(db, owner, name="Public team")
    team.discoverable = True
    people = [await _record(db, team, first_name=f"Private{number}", last_name="Helper", callsign=f"W1HL{letter}")
              for number, letter in enumerate("ABC")]
    net = await _closed_net(db, owner, team_id=team.id, ics309_enabled=True, propagation_logging_enabled=True)
    baseline, rows = await net_outputs(client, net, owner), await stored(db, CheckIn, Net)
    drill, a = await opened(client, team, owner, name="Private drill", kind="drill", net_id=net.id)
    meeting, _ = await another(client, team, owner, a, **MEETING, net_id=net.id)
    for person in people[:2]:
        await start(client, drill, owner, person.id)
        question = await asked(client, meeting, owner, person.id)
        await start(client, meeting, owner, person.id, moving_from=question["reference"])
    await tap(client, key := await paired(client, team, owner), await one(client, key, "private2"))
    await request(client, "POST", meeting + "/everyone-out", owner, {})
    await start(client, drill, owner, people[0].id)
    assert await net_outputs(client, net, owner) == baseline
    await request(client, "POST", drill + "/close", owner, {"acknowledged_membership_ids": [people[0].id]})
    await request(client, "POST", meeting + "/close", owner, {})
    assert await net_outputs(client, net, owner) == baseline and await stored(db, CheckIn, Net) == rows


async def test_a_day_on_the_net_writes_nothing_to_the_board(client, db, owner):
    """Check in, recheck, check out, chat, delete and close, by someone who is
    tagged in and someone who is not."""
    team, target, users, _ = await build(db, owner)
    net = Net(team_id=team.id, name="Radio", owner_id=owner.id, status=NetStatus.ACTIVE, started_at=NOW - timedelta(minutes=20))
    db.add(net)
    await db.commit()
    first, a = await opened(client, team, owner, name="First", net_id=net.id)
    await another(client, team, owner, a, name="Second", net_id=net.id)
    await start(client, first, owner, target.id)
    tags = await stored(db, TeamMemberTag, TeamMemberTagEvent, TeamTagBoard)
    root = f"/api/check-ins/nets/{net.id}/check-ins"

    async def on_the_net(method, path, user, body=None):
        result = await client.request(method, path, headers=auth_headers(user), json=body)
        assert result.is_success, result.text
        return result.json() if result.content else None

    async def check_in(user):
        return (await on_the_net("POST", root, user, {"callsign": user.callsign}))["id"]

    mine, theirs = await check_in(users["member"]), await check_in(users["teammate"])
    await on_the_net("POST", f"/api/chat/nets/{net.id}/messages", users["member"], {"message": "Leaving the shelter"})
    await on_the_net("PUT", f"/api/check-ins/check-ins/{mine}", owner, {"status": "checked_out"})
    assert await check_in(users["member"]) != mine
    await on_the_net("DELETE", f"/api/check-ins/check-ins/{theirs}", owner)
    await close_net_and_notify(db, net, owner, send_log=False, post_chat_message=False)
    assert await stored(db, TeamMemberTag, TeamMemberTagEvent, TeamTagBoard) == tags


async def test_the_two_records_never_name_each_other_in_code():
    """A tag written by net code starts with the model being imported there,
    and a check-in written by Teams code with one being made or changed."""
    app = Path(boards.__file__).parent.parent
    for file in app.rglob("*.py"):
        name, text = str(file.relative_to(app)), file.read_text()
        if name.startswith(("teams/", "routers/teams", "routers/tablet")):
            assert not re.search(r"\bCheckIn\(|\b(insert|update|delete)\(\s*CheckIn\b", text), name
        elif name not in ("models.py", "schemas.py"):
            assert not re.search(r"\bTeamMemberTag(Event)?\b", text), name


# ========== ATTACK 5: NOBODY DISAPPEARS ==========

async def make_former(client, team, user, member, db):
    await db.refresh(member)
    await request(client, "PATCH", f"/{team.id}/members/{member.id}/membership", user, {
        "version": member.version, "stage": "historical", "historical_disposition": "left", "historical_on": NOW.date().isoformat()})


async def test_leaving_the_team_mid_visit(client, db, owner, two):  # noqa: F811
    """Made Former, then the account deleted: still in, still named, still in
    the close, and only somebody else can tag them out."""
    team, target, drill, account = two["team"], two["target"], two["drill"], two["users"]["member"]

    async def still_here(name):
        row, = (await request(client, "GET", drill, owner))["tags"]
        assert (row["state"], row["name"], row["callsign"]) == ("in", name, "KC1MEMB")
        assert row["actions"]["assisted_out"]
        person, = (await request(client, "POST", drill + "/close", owner, {}, 409))["detail"]["open_tags"]
        assert person["name"] == name and person["place"] == "Hall A"
        return row

    await make_former(client, team, owner, target, db)
    row = await still_here("Member")
    await tag_me(client, two["meeting"], account, target.id, 403)
    # Former or not, they can't be started anywhere else, so nobody is moved either.
    await start(client, two["meeting"], owner, target.id, status=403)
    await db.refresh(account)
    await unlink_deleted_account(db, account, owner)
    await db.delete(account)
    await db.commit()
    row = await still_here("Member")
    await request(client, "POST", drill + "/close", owner, {"acknowledged_membership_ids": [target.id]})
    row, = (await request(client, "GET", drill, owner))["tags"]
    assert (row["state"], row["open_at_close"], row["out_at"]) == ("in", True, None)
    await change(client, drill, owner, row, "out")


async def test_undoing_the_import_that_made_them(client, db, owner):
    """The one thing that deletes a roster record. Somebody on it is tagged in."""
    team = await create_team(db, owner, name="County")
    await db.commit()
    batch = await imports.mapped(client, team, owner, imports.csv_bytes("Key,First,Status", "a,Avery,On", "b,Blake,On"),
                                 {"Key": "key", "First": "first_name", "Status": "stage"},
                                 value_maps={"stage": {"On": {"stage": "active"}}})
    batch = await imports.commit(client, team, owner, batch)
    db.expunge_all()
    people = dict((await db.execute(select(TeamMemberProfile.first_name, TeamMemberProfile.membership_id))).all())
    path, _ = await opened(client, team, owner)
    await start(client, path, owner, people["Avery"])
    result = await reverse(client, team, owner, batch["id"], (await imports.latest(client, team, owner, batch["id"]))["version"])
    assert result["counts"]["reversal"] == {"reversed": 1, "kept": 1}
    assert await db.scalar(select(TeamMembership.id).where(TeamMembership.id == people["Blake"])) is None
    row, = (await request(client, "GET", path, owner))["tags"]
    assert (row["name"], row["state"]) == ("Avery", "in")


async def test_time_passing_moves_nobody(client, db, owner, monkeypatch):
    """Past the expected departure and the check interval by a week."""
    team, target, *_ = await build(db, owner)
    path, _ = await opened(client, team, owner, check_minutes=5)
    waiting = await _record(db, team, first_name="Avery")
    await db.commit()
    soon = (NOW + timedelta(minutes=30)).isoformat()
    await start(client, path, owner, target.id, expected_out_at=soon)
    await start(client, path, owner, waiting.id, kind="en_route", expected_out_at=soon)
    before = await stored(db, TeamMemberTag, TeamMemberTagEvent)
    monkeypatch.setattr(boards, "now", lambda: NOW + timedelta(days=7))
    rows = {row["membership_id"]: row for row in (await request(client, "GET", path, owner))["tags"]}
    assert (rows[target.id]["state"], rows[target.id]["overdue"], rows[target.id]["not_heard"]) == ("in", True, True)
    # Somebody who set off a week ago and never arrived is overdue, and never "not heard from".
    assert (rows[waiting.id]["state"], rows[waiting.id]["overdue"], rows[waiting.id]["not_heard"]) == ("en_route", True, False)
    assert (await request(client, "GET", path, owner))["overdue_count"] == 2
    listed = await tag_digest.collect_overdue(db, await A.load_team_access(db, team, owner), await db.get(
        TeamTagBoard, rows[waiting.id]["events"] and (await visits(db))[0].board_id), boards.now())
    assert [(person.en_route, person.reasons) for person in listed] == [
        (False, ("not_heard", "past_expected")), (True, ("past_expected",))]
    refused = await request(client, "POST", path + "/close", owner, {"acknowledged_membership_ids": [target.id]}, 409)
    assert [person["membership_id"] for person in refused["detail"]["open_tags"]] == [target.id, waiting.id]
    assert await stored(db, TeamMemberTag, TeamMemberTagEvent) == before


async def test_no_way_round_the_guarded_close(client, db, owner, two):  # noqa: F811
    """With somebody in at a drill: not everyone-out, not as a meeting, not
    with a partial or padded list, and not by going through the tablet."""
    drill, target = two["drill"], two["target"]
    place = {"place": {"place_text": "Annex"}}
    for kind in ("meeting", "work_session"):
        await request(client, "PUT", drill + "/kind", owner, {"kind": kind, **place}, 409)
    # The same side of the line is allowed and changes nothing about leaving.
    await request(client, "PUT", drill + "/kind", owner, {"kind": "activation"})
    await request(client, "POST", drill + "/everyone-out", owner, {}, 403)
    await request(client, "POST", f"{drill}/tags/{two['row']['id']}/attendee-out", owner, {"version": 1}, 403)
    await request(client, "POST", drill + "/tablets", owner, status=403)
    for ids in ([], [999], [target.id, 999]):
        await request(client, "POST", drill + "/close", owner, {"acknowledged_membership_ids": ids}, 409)
    # Once they have left it is still a drill, however many times it is asked.
    await change(client, drill, owner, two["row"], "out")
    await request(client, "PUT", drill + "/kind", owner, {"kind": "meeting", **place}, 409)
    assert [visit.state for visit in await visits(db)] == ["out"]


async def test_a_team_is_not_archived_over_an_open_activity(client, db, owner, two):  # noqa: F811
    """Nobody could be tagged out until it was restored. An empty one counts too."""
    team = await request(client, "GET", f"/{two['team'].id}", owner)

    async def archive(status=409):
        return await request(client, "POST", f"/{team['id']}/archive", owner, {"version": team["version"]}, status)

    assert (await archive())["detail"] == (
        "Close these activities first: Shelter drill (1 still in or en route), Monthly (no one is in).")
    await request(client, "POST", two["drill"] + "/close", owner, {"acknowledged_membership_ids": [two["target"].id]})
    assert (await archive())["detail"] == "Close this activity first: Monthly (no one is in)."
    await request(client, "POST", two["meeting"] + "/close", owner, {})
    assert (await archive(200))["archived"]


async def test_when_the_keeper_is_gone_the_administrators_are_emailed(client, db, owner, two, outbox):  # noqa: F811
    team, account, drill = two["team"], two["users"]["teammate"], two["drill"]
    await request(client, "POST", drill + "/handover", owner, {
        "membership_id": (await membership(db, team, account)).id, "briefing": "Yours"})
    late = now() + timedelta(hours=3)
    assert await tag_digest.send_overdue_digests(db, late) == 1 and [mail.to for mail in outbox] == [account.email]
    await unlink_deleted_account(db, account, owner)
    await db.delete(account)
    await db.commit()
    # Everyone with the team administrator's title, and nobody else on staff.
    second, _ = await person_with_account(db, team, "TWO", "Second", grants=[("team_admin", None)])
    await db.commit()
    assert await tag_digest.send_overdue_digests(db, late + timedelta(hours=6)) == 1
    assert {mail.to for mail in outbox[1:]} == {owner.email, second.email} and len(outbox) == 3
    assert all("No one is running Shelter drill." in mail.html for mail in outbox[1:])
    for path in (drill, drill + "/header"):
        assert (await request(client, "GET", path, owner))["keeper"] is None
    assert next(item for item in (await request(client, "GET", f"/{team.id}/tag-boards", owner))["boards"]
                if item["name"] == "Shelter drill")["keeper"] is None
    outbox.clear()
    # One address failing keeps the list from nobody else, and it isn't sent twice.
    send = tag_digest.deliver

    async def one_fails(address, *rest):
        if address == second.email:
            raise OSError("refused")
        await send(address, *rest)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tag_digest, "deliver", one_fails)
        assert await tag_digest.send_overdue_digests(db, late + timedelta(hours=9)) == 1
    assert await tag_digest.send_overdue_digests(db, late + timedelta(hours=9, minutes=1)) == 0
    assert [mail.to for mail in outbox] == [owner.email]
    outbox.clear()
    # An administrator takes the board, and it is theirs alone again.
    me = (await request(client, "GET", drill, owner))["my_membership_id"]
    await request(client, "POST", drill + "/handover", owner, {"membership_id": me, "briefing": "Mine"})
    assert await tag_digest.send_overdue_digests(db, late + timedelta(hours=12)) == 1
    assert [mail.to for mail in outbox] == [owner.email] and "You're the keeper of Shelter drill" in outbox[0].html
    assert [visit.state for visit in await visits(db)] == ["in"]


async def test_striking_everyone_is_the_way_round_and_it_is_signed(client, db, owner, two):  # noqa: F811
    """A keeper who strikes the only open visit can close a drill with no
    list, or call it a meeting. Each strike needs a reason and stays on the
    board with the name of who did it, so it is a record and not a gap."""
    row = two["row"]
    await request(client, "POST", f"{two['drill']}/tags/{row['id']}/void", owner,
                  {"version": row["version"], "channel": "radio", "reason": "Never came"})
    await request(client, "PUT", two["drill"] + "/kind", owner, {"kind": "meeting", "place": {"place_text": "Annex"}})
    await request(client, "POST", two["drill"] + "/close", owner, {})
    row, = (await request(client, "GET", two["drill"], owner))["tags"]
    struck = row["events"][-1]
    assert row["voided_at"] and (struck["kind"], struck["note"], struck["recorded_by"]) == ("voided", "Never came", owner.callsign)


# ========== ATTACK 6: ASSISTED PATHS ==========

async def test_recorder_and_channel_survive_a_move_into_both_exports(client, db, owner, other):
    """No account, no callsign, and a visitor, each heard from another way.
    The recorder is the keeper, not an administrator."""
    team = await create_team(db, owner, name="County")
    await _record(db, team, other)
    silent = await _record(db, team, first_name="Avery")
    helper = await _record(db, team, first_name="Blake", callsign="KC1BLK")
    await db.commit()
    first, a = await opened(client, team, other, name="First")
    second, _ = await another(client, team, other, a, name="Second")
    guest = await request(client, "POST", first + "/guests", other, {"name": "Casey Visitor", "agency": "Red Cross"}, 201)
    ways = {silent.id: ("radio", "phone"), helper.id: ("phone", "in_person"), guest["membership_id"]: ("in_person", "paper")}
    for mid, (came, went) in ways.items():
        await start(client, first, other, mid, channel=came)
        question = await asked(client, second, other, mid, channel=went)
        await start(client, second, other, mid, channel=went, moving_from=question["reference"])
    label = {"radio": "Radio", "phone": "Phone", "in_person": "In person", "paper": "Paper"}
    for path, which in ((first, 0), (second, 1)):
        rows, _ = await exported(client, path, other)
        assert [(row["Recorded by"], row["Channel"]) for row in rows] == [(other.callsign, label[way[which]]) for way in ways.values()]
        assert [row["Name"] for row in rows] == ["Avery", "Blake", "Casey Visitor"]
        for row in (await request(client, "GET", path, owner))["tags"]:
            assert all(event["recorded_by"] == other.callsign for event in row["events"])
    # The way they left is on the board. The file has one recorder for each row, the arrival's.
    row = (await request(client, "GET", first, owner))["tags"][0]
    assert [event["channel"] for event in row["events"]] == ["radio", "phone"]


async def test_the_grant_stops_at_the_unit_and_the_team(client, db, owner, two):  # noqa: F811
    """A unit's roster manager over their own people only, and nobody's yes
    reaches past what they may do here."""
    team, users, target = two["team"], two["users"], two["target"]
    question = await asked(client, two["meeting"], owner, target.id)
    # South's manager, a teammate and another team's administrator, with a good yes in hand.
    elsewhere = await create_team(db, users["stranger"], name="Elsewhere")
    await db.commit()
    for user in (users["unit_out"], users["teammate"], users["stranger"], users["support"]):
        for path in (two["meeting"], two["drill"]):
            await start(client, path, user, target.id, moving_from=question["reference"], status=403)
    # The board under another team's address, and this team's person on another team's board.
    wrong = two["meeting"].replace(f"/{team.id}/", f"/{elsewhere.id}/")
    await start(client, wrong, users["stranger"], target.id, status=404)
    theirs, _ = await opened(client, elsewhere, users["stranger"])
    await start(client, theirs, users["stranger"], target.id, moving_from=question["reference"], status=404)
    # North's manager may, and it is signed.
    row = await start(client, two["meeting"], users["unit_in"], target.id, moving_from=question["reference"])
    assert row["events"][0]["recorded_by"] == users["unit_in"].callsign


# ========== ATTACK 7: THE TABLET ==========

async def test_a_tap_in_hand_when_the_meeting_changes(client, db, owner):
    """Found at one meeting, tapped after it closed, became a drill or stopped
    being the chosen one. The tap never lands at another meeting."""
    team, *_ = await build(db, owner)
    await _record(db, team, first_name="Avery", last_name="Stone")
    await db.commit()
    key = await paired(client, team, owner)
    place = {"place": {"place_text": "Annex"}}
    first, a = await opened(client, team, owner, **{**MEETING, "name": "First"})
    # Closed, with another open and served.
    held = await one(client, key, "avery")
    second, b = await another(client, team, owner, a, **{**MEETING, "name": "Second"})
    await request(client, "POST", first + "/close", owner, {})
    assert (await tablet(client, key))["meeting"]["name"] == "Second"
    assert await tap(client, key, held, 409) == {"detail": tag_devices.CHANGED}
    # Three open, one chosen. It closes: neither of the others is served until somebody says.
    third, c = await another(client, team, owner, b, **{**MEETING, "name": "Third"})
    fourth, d = await another(client, team, owner, b, c, **{**MEETING, "name": "Fourth"})
    await request(client, "POST", third + "/tablets", owner)
    held = await one(client, key, "avery")
    await request(client, "POST", third + "/close", owner, {})
    assert (await tablet(client, key))["choose"]
    assert await tap(client, key, held, 409) == {"detail": tag_devices.SEVERAL_MEETINGS}
    # The chosen one turns into a drill.
    await request(client, "POST", fourth + "/tablets", owner)
    held = await one(client, key, "avery")
    await request(client, "PUT", fourth + "/kind", owner, {"kind": "drill"})
    assert (await tablet(client, key))["meeting"]["name"] == "Second"
    assert await tap(client, key, held, 409) == {"detail": tag_devices.CHANGED}
    # Back to a meeting, it isn't chosen by having been chosen before.
    await request(client, "PUT", fourth + "/kind", owner, {"kind": "meeting", **place})
    assert (await tablet(client, key))["choose"]
    assert await visits(db) == []


async def test_a_tablet_of_another_team_or_revoked_mid_search(client, db, owner, two):  # noqa: F811
    team, other_team = two["team"], await create_team(db, owner, name="Next door")
    await _record(db, team, first_name="Avery", last_name="Stone")
    await _record(db, other_team, first_name="Avery", last_name="Stone")
    await db.commit()
    await opened(client, other_team, owner, **{**MEETING, "name": "Next door's"})
    ours, theirs = await paired(client, team, owner), await paired(client, other_team, owner)
    person = await one(client, ours, "avery")
    assert await tap(client, theirs, person, 409) == {"detail": tag_devices.CHANGED}
    device, = (await request(client, "GET", f"/{team.id}/tag-devices", owner))["devices"]
    await call(client, "POST", f"/{team.id}/tag-devices/{device['id']}/revoke", owner)
    for key in (ours, "made-up", None):
        assert await tap(client, key, person, 401) == {"detail": tag_devices.NOT_PAIRED}
    assert len(await visits(db)) == 1


async def test_what_a_tablet_gives_away_about_someone_elsewhere(client, db, owner, two):  # noqa: F811
    """The search looks the same whether or not they are at another activity.
    The refusal has no reason in it, but it is used for nothing else, so
    whoever reads this file knows what it means (see the gate report)."""
    here = await _record(db, two["team"], first_name="Avery", last_name="Stone")
    await _record(db, two["team"], first_name="Avery", last_name="Reed")
    await db.commit()
    key = await paired(client, two["team"], owner)
    await start(client, two["drill"], owner, here.id)
    found = (await find(client, key, "avery"))["people"]
    assert [{key: person[key] for key in ("name", "callsign", "action")} for person in found] == [
        {"name": name, "callsign": None, "action": "in"} for name in ("Avery Reed", "Avery Stone")]
    refused = await tap(client, key, next(person for person in found if person["name"] == "Avery Stone"), 409)
    assert refused == {"detail": tag_devices.CANT_TAG} and "drill" not in tag_devices.CANT_TAG.lower()
    assert "activity" not in tag_devices.CANT_TAG and "elsewhere" not in tag_devices.CANT_TAG
    assert [visit.board_id for visit in await visits(db, membership_id=here.id)] == [two["boards"][0]["id"]]


# ========== ATTACK 9: TIMES TYPED IN LATER ==========

async def test_reports_typed_in_late(client, db, owner, two):  # noqa: F811
    """An older place never replaces a newer one. An arrival that overlaps an
    earlier visit is taken as reported, and the hours count each minute once."""
    drill, meeting, target = two["drill"], two["meeting"], two["target"]
    began = now().replace(microsecond=0) - timedelta(hours=3)
    person = await _record(db, two["team"], first_name="Avery")
    await db.execute(update(TeamTagBoard).values(opened_at=began))
    await db.execute(update(TeamMembership).values(created_at=began - timedelta(days=9), stage_changed_at=began - timedelta(days=9)))
    await db.commit()

    def at(minutes):
        return (began + timedelta(minutes=minutes)).isoformat()

    row = await start(client, drill, owner, person.id, at=at(0))
    row = await change(client, drill, owner, row, "moved", at=at(120), place={"place_text": "Shelter"})
    for early in (60, 119):
        refused = await change(client, drill, owner, row, "moved", at=at(early), place={"place_text": "Trailer"}, status=422)
        assert refused["detail"] == "Enter a time after their last move."
    assert (await request(client, "GET", drill, owner))["tags"][-1]["place"] == "Shelter"
    row = await change(client, drill, owner, row, "moved", at=at(120), place={"place_text": "Kitchen"})
    # Out at 150, then in elsewhere from 90 to 180: 180 minutes on the clock, not 240.
    await change(client, drill, owner, row, "out", at=at(150))
    row = await start(client, meeting, owner, person.id, at=at(90))
    await change(client, meeting, owner, row, "out")
    out = (await visits(db, membership_id=person.id))[1].out_at
    total = int((out - began).total_seconds() // 60)
    hours = (await call(client, "GET", f"/{two['team'].id}/hours?period={began.date()}..{now().date() + timedelta(days=1)}", owner)).json()
    mine, = [item for item in hours["people"] if item["membership_id"] == person.id]
    assert mine["minutes"] in (total, total - 1) and mine["overlap_elsewhere_minutes"] == 60
    # Each activity's own file has the whole visit, so the two together have the shared hour twice.
    minutes = [int(item["Presence minutes"]) for path in (drill, meeting) for item in (await exported(client, path, owner))[0]
               if item["Name"] == "Avery"]
    assert minutes == [150, total - 90]
    # The move itself can't overlap: it leaves and arrives at one moment.
    question = await asked(client, meeting, owner, target.id)
    await start(client, meeting, owner, target.id, at=at(0), moving_from=question["reference"], status=422)

