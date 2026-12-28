"""M1A-10: the sign-in tablet. It stands in a public room with nobody signed
in, so most of this file tries to misuse it. Each refusal sits beside the same
request succeeding. Synthetic teams only."""
import asyncio
import json
import re
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.auth import create_access_token
from app.database import Base, get_db
from app.main import app
from app.models import (
    Team, TeamGrant, TeamHistory, TeamLocation, TeamMemberProfile, TeamMembership, TeamMemberTag, TeamMemberTagEvent,
    TeamPolicySetting, TeamTagBoard, TeamTagDevice, TeamTagDeviceCode, User,
)
from app.routers.tablet import KEY_HEADER
from app.services.account_merge import merge_accounts
from app.teams import access as A
from app.teams import hours, tag_devices
from app.teams.accounts import unlink_deleted_account
from app.teams.members import now
from app.teams.retention import apply_retention
from app.teams.service import create_team
from tests import test_teams_gate as gate
from tests.conftest import auth_headers
from tests.test_teams_custom_fields import _record, build, call
from tests.test_teams_meetings import MEETING
from tests.test_teams_tag_board_live import message, socket, socket_db  # noqa: F401  (a fixture)
from tests.test_teams_tag_boards import change, opened, request, start
from tests.test_teams_tag_exports import exported

pytestmark = pytest.mark.asyncio
DENIED = {"detail": tag_devices.NOT_PAIRED}


# ========== HELPERS ==========

async def code_for(client, team, user, name="Front door"):
    return await request(client, "POST", f"/{team.id}/tag-devices/code", user, {"name": name}, 201)


async def trade(client, code, **kwargs):
    return await client.post("/api/tablet/pair", json={"code": code}, **kwargs)


async def paired(client, team, user, name="Front door"):
    result = await trade(client, (await code_for(client, team, user, name))["code"])
    assert result.status_code == 201, result.text
    return result.json()["key"]


async def tablet(client, key, method="GET", path="", body=None, status=200):
    result = await client.request(method, "/api/tablet" + path, headers={KEY_HEADER: key} if key else {},
                                  **({"json": body} if body is not None else {}))
    assert result.status_code == status, (path, result.status_code, result.text)
    return result.json()


async def find(client, key, text, status=200):
    return await tablet(client, key, "POST", "/search", {"text": text}, status)


async def one(client, key, text):
    person, = (await find(client, key, text))["people"]
    return person


async def tap(client, key, person, status=200):
    return await tablet(client, key, "POST", "/tag", {"person": person["person"]}, status)


async def setting(db, team, key, value):
    row = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == key))
    row.value = json.dumps(value)
    await db.commit()


async def events(db):
    return (await db.scalars(select(TeamMemberTagEvent).order_by(TeamMemberTagEvent.id)
                             .execution_options(populate_existing=True))).all()


@pytest.fixture
async def room(client, db, owner):
    """A meeting is open and a tablet is paired. Avery is on the roster with no account."""
    team, target, users, _ = await build(db, owner)
    avery = await _record(db, team, first_name="Avery", last_name="Stone", callsign="KC1AAA",
                          phone_cell="207-555-0142", staff_note="Private staff note")
    await db.commit()
    path, board = await opened(client, team, owner, **MEETING)
    key = await paired(client, team, owner)
    return dict(team=team, users=users, target=target, avery=avery, path=path, board=board, key=key)


# ========== THE CREDENTIAL: A KEY IS NOT AN ACCOUNT ==========

async def test_key_opens_no_teams_route(client, db):
    """Every route under /api/teams, with the request that succeeds for the
    right person (tests/test_teams_gate.py is that control). With the key in
    its own header, or as a sign-in token, or both, the answer is a stranger's."""
    w = await gate.build(db)
    await gate.seed_tag_board(db, w)
    await gate.seed_roster_template(db, w)
    await gate.seed_tag_device(db, w)
    await gate.guide_gate_cases.seed(db, w, gate.NOW)
    await gate.sweep_gate_cases.seed(client, db, w)
    await gate.radio_plan_gate_cases.seed(db, w, gate.NOW)
    await gate.callout_gate_cases.seed(db, w, gate.NOW)
    await gate.coverage_gate_cases.seed(db, w, gate.NOW)
    await gate.county_gate_cases.seed(db, w, gate.NOW)
    await gate.meeting_attendance_gate_cases.seed(db, w)
    await gate.exercise_gate_cases.seed(db, w, gate.NOW)
    await gate.incident_gate_cases.seed(db, w, gate.NOW)
    await gate.announcement_gate_cases.seed(db, w, gate.NOW)
    await gate.procedure_gate_cases.seed(db, w, gate.NOW)
    await gate.seed_maintenance(db, w)
    admin = await db.get(User, w.uid["b_admin"])
    key = await paired(client, await db.get(Team, w.B), admin)
    await tablet(client, key)  # it works where it should

    async def ask(route, case, body, headers):
        kwargs = {"headers": headers}
        if case.multipart:
            kwargs.update(body)
        elif isinstance(body, gate.Multipart):
            kwargs["files"], kwargs["data"] = body.files, body.data
        elif body is not None:
            kwargs["json"] = body
        return await client.request(route[0], gate._url(route[1], case.params(w), case.query), **kwargs)

    checked = 0
    for route, case in sorted(gate.CASES.items(), key=lambda item: item[0]):
        if route == ("GET", "/api/teams/invites/{token}"):
            continue  # its own limit of 30 a minute; the token alone decides
        body = await case.body(db, w) if case.body else None
        nobody = await ask(route, case, body, {})
        before = await gate.fingerprint(db)
        for headers in ({KEY_HEADER: key}, {"Authorization": f"Bearer {key}"},
                        {KEY_HEADER: key, "Authorization": f"Bearer {key}"}):
            answer = await ask(route, case, body, headers)
            assert answer.status_code == nobody.status_code, (route, answer.text[:200])
            assert not gate._leaks(answer), route
            if not case.public:
                assert not gate._ok(answer), route
        assert await gate.fingerprint(db) == before, route
        checked += 1
    assert checked == len(gate.CASES) - 1 and checked > 200


async def test_key_is_nobody_on_the_rest_of_the_site(client, room):
    """Every GET that looks at an account, signed out and with the key."""
    # "security" is on every route that depends on get_current_user or its optional form.
    paths = [path for path, methods in app.openapi()["paths"].items() if "security" in methods.get("get", {})
             and not path.startswith(("/api/teams", "/api/geocode"))]
    assert len(paths) > 60 and "/api/users/me" in paths
    for path in paths:
        url = re.sub(r"\{[^}]+\}", "1", path)
        nobody = await client.get(url)
        for headers in ({KEY_HEADER: room["key"]}, {"Authorization": f"Bearer {room['key']}"}):
            answer = await client.get(url, headers=headers)
            assert answer.status_code == nobody.status_code, url


async def test_key_opens_no_socket(room, socket_db):
    async with socket(room["board"]["id"], denied=True, token=room["key"]):
        pass


async def test_only_the_tablet_router_reads_the_header():
    app_dir = Path(tag_devices.__file__).resolve().parents[1]
    readers = {p.name for p in app_dir.rglob("*.py") if "KEY_HEADER" in p.read_text() or KEY_HEADER in p.read_text()}
    assert readers == {"tablet.py"}
    source = (app_dir / "routers" / "tablet.py").read_text()
    assert "import get_current_user" not in source and "Viewer" not in source


async def test_account_opens_no_tablet_route(client, room, owner):
    person = await one(client, room["key"], "avery")
    routes = [("GET", "", None), ("POST", "/search", {"text": "avery"}), ("POST", "/tag", {"person": person["person"]})]
    token = auth_headers(owner)["Authorization"].split()[1]
    # Every route there is, apart from pairing, which takes only a code.
    spec = {path: methods for path, methods in app.openapi()["paths"].items() if path.startswith("/api/tablet")}
    assert not any("security" in route for methods in spec.values() for route in methods.values())
    assert {(method.upper(), path) for path, methods in spec.items() for method in methods} == {(m, "/api/tablet" + p) for m, p, _ in routes} | {("POST", "/api/tablet/pair")}
    for method, path, body in routes:
        for headers in ({}, {"Authorization": f"Bearer {token}"}, {KEY_HEADER: token}, {KEY_HEADER: ""},
                        {KEY_HEADER: f"Bearer {token}"}, {"Authorization": f"Bearer {room['key']}"},
                        {KEY_HEADER: room["key"] + "x"}, {KEY_HEADER: "0" * 64}):
            answer = await client.request(method, "/api/tablet" + path, headers=headers, json=body)
            assert (answer.status_code, answer.json()) == (401, DENIED), (path, headers)
    # An administrator's token beside a good key adds nothing.
    both = {KEY_HEADER: room["key"], "Authorization": f"Bearer {token}"}
    assert (await client.get("/api/tablet", headers=both)).json() == await tablet(client, room["key"])
    await tap(client, room["key"], person)


async def test_stored_hashes_open_nothing(client, db, room, owner):
    device = await db.scalar(select(TeamTagDevice))
    code = await code_for(client, room["team"], owner)
    row = await db.scalar(select(TeamTagDeviceCode))
    assert room["key"] not in device.key_hash and code["code"].replace("-", "") not in row.code_hash
    await tablet(client, device.key_hash, status=401)
    assert (await trade(client, row.code_hash[:40])).status_code == 400
    assert len(room["key"]) >= 43  # 256 bits in base64url


# ========== PAIRING ==========

async def test_only_team_administrators_manage_tablets(client, db, owner):
    team, target, users, _ = await build(db, owner)
    await paired(client, team, owner)
    device_id = (await db.scalar(select(TeamTagDevice))).id
    root = f"/{team.id}/tag-devices"
    calls = [("GET", root, None), ("POST", root + "/code", {"name": "Mine"}),
             ("PATCH", f"{root}/{device_id}", {"name": "Mine"}), ("POST", f"{root}/{device_id}/revoke", None)]
    for viewer in (None, *(user for name, user in users.items() if name != "team_admin")):
        for method, path, body in calls:
            await request(client, method, path, viewer, body, 403)
        page = await call(client, "GET", f"/{team.id}", viewer)
        assert not page.json()["actions"]["manage_tag_devices"]
    assert (await request(client, "GET", f"/{team.id}", owner))["actions"]["manage_tag_devices"]
    for method, path, body in calls:
        assert (await call(client, method, path, owner, body)).status_code < 300, path


async def test_code_works_once_and_a_new_one_replaces_it(client, db, owner):
    team, *_ = await build(db, owner)
    first = await code_for(client, team, owner)
    assert first["url"].endswith("/tablet#" + first["code"]) and "?" not in first["url"]
    assert first["image"].startswith("data:image/png;base64,")
    second = await code_for(client, team, owner, "Side door")
    assert await db.scalar(select(func.count()).select_from(TeamTagDeviceCode)) == 1
    assert (await trade(client, first["code"])).status_code == 400
    # Typed as people type it.
    good = await trade(client, f" {second['code'].lower().replace('-', ' ')} ")
    assert good.status_code == 201 and good.headers["cache-control"] == "private, no-store"
    assert (await tablet(client, good.json()["key"]))["device"] == "Side door"
    assert (await trade(client, second["code"])).status_code == 400
    assert await db.scalar(select(func.count()).select_from(TeamTagDevice)) == 1


async def test_every_bad_code_gets_one_answer(client, db, owner, other):
    team, target, users, _ = await build(db, owner)
    answers = set()

    async def refused(code):
        answer = await trade(client, code)
        answers.add((answer.status_code, answer.text))

    await refused("ACDEF-GHJKM")  # never made
    await refused("not a code")
    used = await code_for(client, team, owner)
    assert (await trade(client, used["code"])).status_code == 201
    await refused(used["code"])
    late = await code_for(client, team, owner)
    await db.execute(update(TeamTagDeviceCode).values(expires_at=now()))
    await db.commit()
    await refused(late["code"])
    # The code's maker stopped being an administrator, then their account was deleted.
    helper = await _record(db, team, other, grants=[("team_admin", None)])
    await db.commit()
    demoted = await code_for(client, team, other)
    grant = await db.scalar(select(TeamGrant).where(TeamGrant.membership_id == helper.id))
    grant.revoked_at = now()
    await db.commit()
    await refused(demoted["code"])
    grant.revoked_at = None
    await db.commit()
    deleted = await code_for(client, team, other)
    await unlink_deleted_account(db, other)
    await db.commit()
    await refused(deleted["code"])
    archived = await code_for(client, team, owner)
    team.archived_at = now()
    await db.commit()
    await refused(archived["code"])
    assert answers == {(400, json.dumps({"detail": tag_devices.BAD_CODE}, separators=(",", ":"), ensure_ascii=False))}
    team.archived_at = None
    await db.commit()
    assert (await trade(client, archived["code"])).status_code == 201


async def test_guessing_codes_is_limited_by_address(client, db, owner):
    team, *_ = await build(db, owner)
    code = (await code_for(client, team, owner))["code"]
    assert len(set(tag_devices.CODE_ALPHABET)) ** tag_devices.CODE_LENGTH >= 2 ** 40
    assert not set("0O1IL2Z5S8B6U") & set(tag_devices.CODE_ALPHABET)
    tries = [(await trade(client, f"ACDEF-GHJ{a}{b}")).status_code for a in "ACD" for b in "ACDE"]
    assert tries == [400] * 10 + [429] * 2
    # The limit holds even for the right code.
    assert (await trade(client, code)).status_code == 429


async def test_malformed_pairing_requests(client, db, owner):
    for body in ({}, {"code": ""}, {"code": "A" * 41}, {"code": 5}, {"code": "A", "team_id": 1}):
        assert (await client.post("/api/tablet/pair", json=body)).status_code == 422


# ========== REVOKED, UNUSED AND ARCHIVED ==========

async def test_revoking_stops_the_next_request_mid_meeting(client, db, room, owner):
    key, team = room["key"], room["team"]
    other_key = await paired(client, team, owner, "Back door")
    person = await one(client, key, "avery")
    device = await db.scalar(select(TeamTagDevice).where(TeamTagDevice.name == "Front door"))
    revoked = await call(client, "POST", f"/{team.id}/tag-devices/{device.id}/revoke", owner)
    assert revoked.status_code == 204
    assert await tap(client, key, person, 401) == DENIED
    assert await find(client, key, "avery", 401) == DENIED
    assert await tablet(client, key, status=401) == DENIED
    assert await db.scalar(select(func.count()).select_from(TeamMemberTag)) == 0
    listing = await request(client, "GET", f"/{team.id}/tag-devices", owner)
    assert [item["name"] for item in listing["devices"]] == ["Back door"]
    # It can't be revoked twice, renamed or brought back.
    await request(client, "POST", f"/{team.id}/tag-devices/{device.id}/revoke", owner, status=404)
    await request(client, "PATCH", f"/{team.id}/tag-devices/{device.id}", owner, {"name": "Again"}, 404)
    await tap(client, other_key, await one(client, other_key, "avery"))


async def test_revoked_between_the_check_and_the_write(client, db, room, owner, monkeypatch):
    """The key was good when the request arrived and not when it took the lock."""
    person = await one(client, room["key"], "avery")
    real = tag_devices.lock_team

    async def revoke_first(session, team_id):
        team = await real(session, team_id)
        await session.execute(update(TeamTagDevice).values(revoked_at=now()))
        return team

    monkeypatch.setattr(tag_devices, "lock_team", revoke_first)
    assert await tap(client, room["key"], person, 401) == DENIED
    monkeypatch.undo()
    db.expire_all()
    await db.execute(update(TeamTagDevice).values(revoked_at=None))
    await db.commit()
    await tap(client, room["key"], person)


async def test_unused_and_archived_tablets_stop(client, db, room, owner):
    key, team = room["key"], room["team"]
    limit = tag_devices.UNUSED_AFTER

    async def last_used(when, paired_at=None):
        await db.execute(update(TeamTagDevice).values(last_used_at=when, paired_at=paired_at or now()))
        await db.commit()

    await last_used(now() - limit + timedelta(hours=1))
    await tablet(client, key)
    await last_used(now() - limit)
    assert await tablet(client, key, status=401) == DENIED
    assert (await request(client, "GET", f"/{team.id}/tag-devices", owner))["devices"][0]["unused"]
    await last_used(None, now() - limit)  # never used since pairing
    await tablet(client, key, status=401)
    await last_used(None)
    await tablet(client, key)
    team.archived_at = now()
    await db.commit()
    assert await tablet(client, key, status=401) == DENIED
    await request(client, "GET", f"/{team.id}/tag-devices", owner, status=403)
    team.archived_at = None
    await db.commit()
    await tablet(client, key)


async def test_last_used_is_saved_every_few_minutes_at_most(client, db, room):
    async def stored():
        return await db.scalar(select(TeamTagDevice.last_used_at))

    await tablet(client, room["key"])
    first = await stored()
    assert first is not None
    for _ in range(3):
        await tablet(client, room["key"])
        await find(client, room["key"], "avery")
    assert await stored() == first
    await db.execute(update(TeamTagDevice).values(last_used_at=first - tag_devices.LAST_USED_EVERY))
    await db.commit()
    await tablet(client, room["key"])
    assert await stored() >= first


# ========== WHAT IT READS ==========

async def test_state_holds_these_things_and_no_others(client, db, room, owner):
    state = await tablet(client, room["key"])
    image = state["meeting"].pop("code_image")
    assert state == {"team": "County", "device": "Front door", "choose": False,
                     "meeting": {"name": "Monthly", "place": "Fire station", "search": True}}
    # The same code the keeper shows.
    assert image == (await request(client, "GET", room["path"] + "/code", owner))["image"]
    # Being tagged in, or the notes, changes nothing on it.
    await start(client, room["path"], owner, room["avery"].id, note="Private note")
    again = await tablet(client, room["key"])
    again["meeting"].pop("code_image")
    assert again == state


async def test_place_can_be_a_team_location(client, db, room, owner):
    location = TeamLocation(team_id=room["team"].id, name="EOC", location_type="eoc", address="22 Private Road", created_at=now())
    db.add(location)
    await db.commit()
    await request(client, "POST", room["path"] + "/close", owner, {})
    await opened(client, room["team"], owner, **{**MEETING, "place": {"location_id": location.id}})
    state = await tablet(client, room["key"])
    assert state["meeting"]["place"] == "EOC" and "Private Road" not in json.dumps(state)


async def test_other_boards_do_not_exist(client, db, room, owner):
    """A shelter's board looks the same as no board at all, and nobody on it
    can be found or tagged."""
    key, path = room["key"], room["path"]
    person = await one(client, key, "avery")
    await request(client, "POST", path + "/close", owner, {})
    nothing = await tablet(client, key)
    assert nothing == {"team": "County", "device": "Front door", "meeting": None, "choose": False}
    refused = await find(client, key, "avery", 409), await tap(client, key, person, 409)
    shelter, _ = await opened(client, room["team"], owner, name="Shelter secret")
    await start(client, shelter, owner, room["avery"].id)
    assert await tablet(client, key) == nothing
    assert (await find(client, key, "avery", 409), await tap(client, key, person, 409)) == refused
    assert len(await events(db)) == 1  # the keeper's own
    await request(client, "POST", shelter + "/close", owner, {"acknowledged_membership_ids": [room["avery"].id]})
    await opened(client, room["team"], owner, **MEETING)
    # The reference from the first meeting is no good at the second.
    await tap(client, key, person, 409)
    await tap(client, key, await one(client, key, "avery"))


async def test_several_open_boards(client, db, room, owner):
    """A shelter's board must not hide the meeting or be reached instead of
    it, and a tablet never picks between two meetings by itself."""
    key, avery = room["key"], room["avery"]
    alone = await tablet(client, key)
    person = await one(client, key, "avery")
    shelter = TeamTagBoard(team_id=room["team"].id, name="Shelter secret", opened_at=now(), place_text="Shelter secret")
    db.add(shelter)
    await db.flush()
    at_shelter = TeamMemberTag(board_id=shelter.id, membership_id=avery.id, ordinal=1, state="in", in_at=now(), mobile=True)
    db.add(at_shelter)
    await db.commit()
    assert await tablet(client, key) == alone
    # Being in at the shelter is not on show. The tap is refused without saying why.
    assert (await one(client, key, "avery")) == person
    assert (await tap(client, key, person, 409)) == {"detail": tag_devices.CANT_TAG}
    assert "helter" not in tag_devices.CANT_TAG and await events(db) == []
    at_shelter.state, at_shelter.out_at = "out", now()
    await db.commit()
    await tap(client, key, person)
    leaving = await one(client, key, "avery")
    second = TeamTagBoard(team_id=room["team"].id, name="Second", opened_at=now(), is_meeting=True, place_text="Annex")
    db.add(second)
    await db.commit()
    waiting = await tablet(client, key)
    assert waiting["meeting"] is None and waiting["choose"]
    assert (await find(client, key, "avery", 409)) == {"detail": tag_devices.SEVERAL_MEETINGS}
    await tap(client, key, leaving, 409)
    second.closed_at = now()
    await db.commit()
    await tap(client, key, leaving)


async def test_one_function_chooses_the_meeting():
    source = Path(tag_devices.__file__).read_text()
    assert "TeamTagBoard" not in source and source.count("boards.open_meetings(db, tablet.team.id") == 1
    assert source.count("await served_meeting(db, tablet)") == 3


# ========== SEARCH ==========

async def test_search_returns_a_name_a_callsign_and_an_action(client, db, room, owner):
    key, avery = room["key"], room["avery"]
    found = await find(client, key, "avery")
    person, = found["people"]
    assert set(found) == {"people", "more", "keeper_callsign"} and not found["more"]
    assert set(person) == {"person", "name", "callsign", "action"}
    assert (person["name"], person["callsign"], person["action"]) == ("Avery Stone", "KC1AAA", "in")
    text = json.dumps(found)
    for private in ("207-555", "Private staff note", "active", str(room["team"].id) + "}"):
        assert private not in text
    assert person["person"] != str(avery.id) and len(person["person"]) == 40
    for typed in ("ST", "kc1aaa", "AAA", "stone av", "Avery Stone", "  avery  "):
        assert (await one(client, key, typed))["name"] == "Avery Stone", typed
    # Part of the middle of a name, and the database's wildcards, find nobody.
    for typed in ("very", "%%", "__", "avery stoneman"):
        if len("".join(c for c in typed if c.isalnum())) < 2:
            await find(client, key, typed, 422)
        else:
            assert (await find(client, key, typed))["people"] == [], typed


async def test_accents_apostrophes_and_hyphens(client, db, room):
    await _record(db, room["team"], first_name="Zoë", last_name="O'Brien-Smith")
    await db.commit()
    for typed in ("zoe", "ZOË", "obrien", "o'brien", "smith"):
        assert (await one(client, room["key"], typed))["name"] == "Zoë O'Brien-Smith", typed


async def test_search_needs_two_characters(client, room):
    for typed in ("", " ", "a", " a ", "a.", "--", "é"):
        await find(client, room["key"], typed, 422)
    for body in ({}, {"text": "avery", "limit": 100}, {"text": "a" * 101}, {"text": None}):
        await tablet(client, room["key"], "POST", "/search", body, 422)
    await find(client, room["key"], "av")


async def test_search_stops_at_eight_and_gives_no_total(client, db, room):
    for index in range(12):
        await _record(db, room["team"], first_name="Quinn", last_name=f"Person{index:02}")
    await db.commit()
    found = await find(client, room["key"], "quinn")
    assert len(found["people"]) == 8 and found["more"] is True
    assert not any(isinstance(value, int) and not isinstance(value, bool) for value in found.values())
    fewer = await find(client, room["key"], "quinn person01")
    assert len(fewer["people"]) == 1 and not fewer["more"]


async def test_who_can_be_found(client, db, room, owner):
    key, team = room["key"], room["team"]
    for stage in ("trainee", "reserve", "active", "interested", "historical", "external"):
        await _record(db, team, stage=stage, first_name="Robin", last_name=stage.title())
    elsewhere = await create_team(db, owner, name="Elsewhere")
    await _record(db, elsewhere, first_name="Robin", last_name="Elsewhere")
    await db.commit()
    names = {person["name"] for person in (await find(client, key, "robin"))["people"]}
    assert names == {"Robin Trainee", "Robin Reserve", "Robin Active"}
    # A guest is found once they are on this board, and after they leave it.
    guest = await db.scalar(select(TeamMemberProfile.membership_id).where(TeamMemberProfile.last_name == "External"))
    row = await start(client, room["path"], owner, guest)
    assert (await one(client, key, "robin ext"))["action"] == "out"
    row = await change(client, room["path"], owner, row, "out")
    assert (await one(client, key, "robin ext"))["action"] == "in"
    # A struck visit does not count.
    await request(client, "POST", f"{room['path']}/tags/{row['id']}/void", owner,
                  {"version": row["version"], "reason": "Wrong person", "channel": "in_person"})
    assert (await find(client, key, "robin ext"))["people"] == []


async def test_a_team_can_turn_off_name_search(client, db, room, owner):
    """A public room finds nobody by name. The QR code still works, and
    teammates still see the directory."""
    key, team = room["key"], room["team"]
    person = await one(client, key, "avery")
    await setting(db, team, "tag_board.tablet_search", False)
    assert (await call(client, "GET", f"/{team.id}/roster", room["users"]["teammate"])).status_code == 200
    state = await tablet(client, key)
    assert state["meeting"]["search"] is False and state["meeting"]["code_image"]
    refused = await find(client, key, "avery", 403)
    assert refused == {"detail": tag_devices.NO_SEARCH}
    await tap(client, key, person, 409)
    assert (await request(client, "GET", f"/{team.id}/tag-devices", owner))["search"] is False
    await setting(db, team, "tag_board.tablet_search", True)
    await tap(client, key, person)


async def test_nobody_found_names_the_keeper_by_callsign(client, db, room, owner):
    owner.name = "Private Name"
    db.add(owner)
    await db.commit()
    missing = await find(client, room["key"], "nobody")
    assert missing == {"people": [], "more": False, "keeper_callsign": "KC1OWN"}
    assert (await find(client, room["key"], "avery"))["keeper_callsign"] is None
    owner.callsign = None
    await db.commit()
    assert (await find(client, room["key"], "nobody"))["keeper_callsign"] is None


async def test_copying_the_roster_is_slow(client, db, room, owner):
    second = await paired(client, room["team"], owner, "Back door")
    codes = [(await client.post("/api/tablet/search", headers={KEY_HEADER: room["key"]},
                                json={"text": f"zz{n}"})).status_code for n in range(22)]
    assert codes == [200] * 20 + [429] * 2
    # A sign-in token in the request, or a changed address, starts no new count.
    for extra in (auth_headers(owner), {"X-Forwarded-For": "203.0.113.5"}):
        answer = await client.post("/api/tablet/search", headers={KEY_HEADER: room["key"], **extra}, json={"text": "avery"})
        assert answer.status_code == 429
    # The other tablet, and this one's meeting, still work.
    await find(client, second, "avery")
    await tablet(client, room["key"])


# ========== TAGGING ==========

async def test_in_and_out_are_recorded_at_the_device(client, db, room, owner):
    key, avery = room["key"], room["avery"]
    said = await tap(client, key, await one(client, key, "avery"))
    assert said == {"name": "Avery Stone", "callsign": "KC1AAA", "action": "in"}
    detail = await request(client, "GET", room["path"], owner)
    row, = detail["tags"]
    assert (row["membership_id"], row["state"], row["place"]) == (avery.id, "in", "Fire station")
    assert row["actions"]["edit"] and row["actions"]["void"] and row["actions"]["assisted_out"]
    entry, = row["events"]
    assert (entry["recorded_by"], entry["recorded_at_device"], entry["recorded_by_id"], entry["channel"]) == (
        "Front door", True, None, "tablet")
    person = await one(client, key, "avery")
    assert person["action"] == "out"
    assert (await tap(client, key, person))["action"] == "out"
    # Coming back is a new visit.
    await tap(client, key, await one(client, key, "avery"))
    first, second = (await request(client, "GET", room["path"], owner))["tags"]
    assert (first["state"], first["ordinal"], second["state"], second["ordinal"]) == ("out", 1, "in", 2)
    stored = await events(db)
    device = await db.scalar(select(TeamTagDevice))
    assert {(e.recorded_by_id, e.recorded_by_device_id, e.channel, e.note) for e in stored} == {
        (None, device.id, "tablet", None)}


async def test_nothing_but_who_can_be_sent(client, db, room):
    person = await one(client, room["key"], "avery")
    for extra in ({"at": "2020-01-01T00:00:00Z"}, {"kind": "out"}, {"action": "out"}, {"note": "x"},
                  {"place": {"mobile": True}}, {"travel_minutes": 5}, {"member_tag_id": 1}, {"channel": "self"}):
        await tablet(client, room["key"], "POST", "/tag", {"person": person["person"], **extra}, 422)
    assert await events(db) == []
    await tap(client, room["key"], person)


async def test_people_cannot_claim_the_tablet_channel(client, room, owner):
    await start(client, room["path"], owner, room["avery"].id, channel="tablet", status=422)
    await start(client, room["path"], owner, room["avery"].id)


async def test_en_route_becomes_in(client, db, room, owner):
    await start(client, room["path"], owner, room["avery"].id, kind="en_route", place={"place_text": "On Route 4"})
    person = await one(client, room["key"], "avery")
    assert person["action"] == "in"
    await tap(client, room["key"], person)
    row, = (await request(client, "GET", room["path"], owner))["tags"]
    assert (row["state"], row["ordinal"], [e["kind"] for e in row["events"]]) == ("in", 1, ["en_route", "in"])


async def test_a_reference_is_good_for_one_tap(client, db, room, owner):
    key = room["key"]
    person = await one(client, key, "avery")
    await tap(client, key, person)
    assert (await tap(client, key, person, 409))["detail"] == tag_devices.CHANGED
    leaving = await one(client, key, "avery")
    await tap(client, key, leaving)
    # Neither old one works later, even when the same action is on offer again.
    await tap(client, key, person, 409)
    await tap(client, key, await one(client, key, "avery"))
    await tap(client, key, leaving, 409)
    assert [e.kind for e in await events(db)] == ["in", "out", "in"]
    # The keeper got there first.
    row = (await request(client, "GET", room["path"], owner))["tags"][-1]
    leaving = await one(client, key, "avery")
    await change(client, room["path"], owner, row, "out")
    await tap(client, key, leaving, 409)


async def test_made_up_and_stolen_references(client, db, room, owner, other):
    key, team = room["key"], room["team"]
    mine = await one(client, key, "avery")
    # Another tablet on this team, and a tablet and an open meeting on another team.
    second = await paired(client, team, owner, "Back door")
    await tap(client, second, mine, 409)
    elsewhere = await create_team(db, other, name="Elsewhere")
    await _record(db, elsewhere, first_name="Avery", last_name="Stone", callsign="KC1AAA")
    await db.commit()
    await opened(client, elsewhere, other, **MEETING)
    foreign = await paired(client, elsewhere, other)
    await tap(client, foreign, mine, 409)
    theirs = await one(client, foreign, "avery")
    await tap(client, key, theirs, 409)
    for guess in (str(room["avery"].id), "0", "0" * 40, "é", mine["person"][:-1], mine["person"].upper() + "0"):
        await tablet(client, key, "POST", "/tag", {"person": guess}, 409)
    # Nor is it an id anywhere else, for an administrator with the board open.
    await request(client, "POST", room["path"] + "/tags", owner,
                  {"kind": "in", "channel": "radio", "membership_id": mine["person"], "place": {"mobile": True}}, 422)
    assert await events(db) == []
    await tap(client, foreign, theirs)
    await tap(client, key, mine)


async def test_closed_between_the_search_and_the_tap(client, db, room, owner):
    person = await one(client, room["key"], "avery")
    await request(client, "POST", room["path"] + "/close", owner, {})
    assert (await tap(client, room["key"], person, 409))["detail"] == tag_devices.NO_MEETING
    assert await db.scalar(select(func.count()).select_from(TeamMemberTag)) == 0


async def test_left_the_team_between_the_search_and_the_tap(client, db, room):
    person = await one(client, room["key"], "avery")
    member = await db.get(TeamMembership, room["avery"].id)
    for stage in ("historical", "interested", "external"):
        member.stage = stage
        await db.commit()
        await tap(client, room["key"], person, 409)
        assert (await find(client, room["key"], "avery"))["people"] == []
    member.stage = "active"
    await db.commit()
    await tap(client, room["key"], person)


async def test_two_taps_at_once_give_one_event(client, tmp_path):
    """Separate connections to a file, with production's autoflush setting."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'race.db'}")
    sessions = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)

    async def independent_db():
        async with sessions() as session:
            yield session

    original = app.dependency_overrides[get_db]
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with sessions() as session:
            user = User(email="door@example.com", callsign="KC1TEST", is_active=True)
            session.add(user)
            await session.flush()
            team = await create_team(session, user, name="Race")
            await _record(session, team, first_name="Avery", last_name="Stone")
            await session.commit()
        app.dependency_overrides[get_db] = independent_db
        await opened(client, team, user, **MEETING)
        code = (await code_for(client, team, user))["code"]
        both = await asyncio.gather(*(trade(client, code) for _ in range(2)))
        assert sorted(r.status_code for r in both) == [201, 400]
        key = next(r.json()["key"] for r in both if r.status_code == 201)
        await tablet(client, key)
        for expected in ("in", "out"):
            person = await one(client, key, "avery")
            assert person["action"] == expected
            taps = await asyncio.gather(*(client.post(
                "/api/tablet/tag", headers={KEY_HEADER: key}, json={"person": person["person"]}) for _ in range(3)))
            assert sorted(r.status_code for r in taps) == [200, 409, 409], [r.text for r in taps]
        async with sessions() as session:
            assert await session.scalar(select(func.count()).select_from(TeamMemberTag)) == 1
            assert await session.scalar(select(func.count()).select_from(TeamMemberTagEvent)) == 2
            assert await session.scalar(select(func.count()).select_from(TeamTagDevice)) == 1
    finally:
        app.dependency_overrides[get_db] = original
        await engine.dispose()


async def test_tagging_rate(client, room):
    codes = [(await client.post("/api/tablet/tag", headers={KEY_HEADER: room["key"]},
                                json={"person": "0" * 40})).status_code for _ in range(31)]
    assert codes == [409] * 30 + [429]


# ========== WHO RECORDED IT, EVERYWHERE THAT IS READ ==========

async def test_watchers_see_it_live(client, room, owner, socket_db):
    member, target = room["users"]["member"], room["target"]
    await start(client, room["path"], member, target.id, channel="self", place=None)
    async with socket(room["board"]["id"], owner) as (_, admin), socket(room["board"]["id"], member) as (_, attendee):
        await tap(client, room["key"], await one(client, room["key"], "avery"))
        staff, plain = message(admin, "member_tag_changed"), message(attendee, "member_tag_changed")
    for payload in (staff, plain):
        entry, = payload["data"]["events"]
        assert (entry["recorded_by"], entry["recorded_at_device"]) == ("Front door", True)
    # Each viewer's own buttons, not the tablet's (which has none).
    assert staff["data"]["actions"]["edit"] and not plain["data"]["actions"]["edit"]
    assert plain["data"]["actions"]["attendee_out"]
    assert staff["header"]["in_count"] == 2


async def test_keeper_can_fix_and_strike_it(client, db, room, owner):
    await tap(client, room["key"], await one(client, room["key"], "avery"))
    row, = (await request(client, "GET", room["path"], owner))["tags"]
    fixed = await request(client, "PATCH", f"{room['path']}/tags/{row['id']}", owner,
                          {"channel": "in_person", "version": row["version"], "travel_minutes": 30})
    struck = await request(client, "POST", f"{room['path']}/tags/{row['id']}/void", owner,
                           {"channel": "in_person", "version": fixed["version"], "reason": "Wrong Avery"})
    assert [(e["kind"], e["recorded_by"], e["recorded_at_device"]) for e in struck["events"]] == [
        ("in", "Front door", True), ("edited", "KC1OWN", False), ("voided", "KC1OWN", False)]
    assert (await one(client, room["key"], "avery"))["action"] == "in"


async def test_export_names_the_tablet(client, room, owner):
    await start(client, room["path"], owner, room["board"]["my_membership_id"], channel="in_person")
    await tap(client, room["key"], await one(client, room["key"], "avery"))
    rows = {row["Name"] or row["Callsign"]: row for row in (await exported(client, room["path"], owner))[0]}
    assert (rows["Avery Stone"]["Recorded by"], rows["Avery Stone"]["Channel"]) == ("Front door", "Tablet")
    assert (rows["KC1OWN"]["Recorded by"], rows["KC1OWN"]["Channel"]) == ("KC1OWN", "In person")


async def test_it_counts_in_hours_like_any_visit(client, db, room, owner):
    await tap(client, room["key"], await one(client, room["key"], "avery"))
    await tap(client, room["key"], await one(client, room["key"], "avery"))
    visit = await db.scalar(select(TeamMemberTag))
    visit.in_at = visit.out_at - timedelta(minutes=45)
    today = now().date()
    # Just after midnight the visit starts yesterday, before the record was made.
    (await db.get(TeamMembership, room["avery"].id)).joined_on = today - timedelta(days=2)
    await db.commit()
    activities = await hours.load_activities(db, room["team"].id, "UTC", today - timedelta(days=2), today + timedelta(days=2))
    assert [(person.person["callsign"], person.minutes) for item in activities for person in item.people] == [("KC1AAA", 45)]


async def test_a_tap_starts_a_visit_and_is_not_hearing_from_someone(client, db, room, owner):
    """Anyone in the room can tap anyone's name (teams/accountability.py)."""
    await request(client, "POST", room["path"] + "/close", owner, {})
    path, _ = await opened(client, room["team"], owner, **{**MEETING, "check_minutes": 30})
    row = await start(client, path, owner, room["avery"].id, kind="en_route")
    early = now() - timedelta(hours=1)
    for model in (TeamMemberTag, TeamMemberTagEvent):
        await db.execute(update(model).values({"en_route_at" if model is TeamMemberTag else "at": early}))
    await db.commit()
    await tap(client, room["key"], await one(client, room["key"], "avery"))
    row, = (await request(client, "GET", path, owner))["tags"]
    assert row["state"] == "in" and row["last_heard_source"] == "radio" and row["not_heard"]
    # The keeper saying so is.
    await request(client, "POST", f"{path}/tags/{row['id']}/heard", owner, {"channel": "in_person"})
    row, = (await request(client, "GET", path, owner))["tags"]
    assert not row["not_heard"]


async def test_merging_and_deleting_the_administrator(client, db, room, owner, other):
    await tap(client, room["key"], await one(client, room["key"], "avery"))
    device = await db.scalar(select(TeamTagDevice))
    await code_for(client, room["team"], owner)
    await merge_accounts(db, owner, other)
    await db.commit()
    for row in (device, other, room["team"]):
        await db.refresh(row)
    assert device.paired_by_id == other.id
    assert await db.scalar(select(TeamTagDeviceCode.created_by_id)) == other.id
    await tablet(client, room["key"])
    listing = await request(client, "GET", f"/{room['team'].id}/tag-devices", other)
    assert listing["devices"][0]["paired_by"] == other.callsign
    await unlink_deleted_account(db, other)
    await db.commit()
    await db.refresh(device)
    assert device.paired_by_id is None and device.revoked_at is None
    event, = await events(db)
    assert (event.recorded_by_id, event.recorded_by_device_id) == (None, device.id)
    await tablet(client, room["key"])


async def test_merged_member_is_found_once(client, db, room, owner):
    """Two accounts on the team become one: the second's record stays on the
    roster with no account, and a reference to either still means that record."""
    second = User(email="second@example.com", callsign="KC1TWO", name="Morgan Two", is_active=True)
    first = User(email="first@example.com", callsign="KC1ONE", name="Morgan One", is_active=True)
    db.add_all([first, second])
    await db.flush()
    await _record(db, room["team"], first)
    kept = await _record(db, room["team"], second)
    await db.commit()
    before = {p["callsign"]: p for p in (await find(client, room["key"], "morgan"))["people"]}
    await merge_accounts(db, second, first)
    await db.commit()
    await tap(client, room["key"], before["KC1TWO"])
    assert await db.scalar(select(TeamMemberTag.membership_id)) == kept.id
    # Then the duplicate is moved to Former: it is no longer offered.
    await db.refresh(kept)
    kept.stage = "historical"
    await db.commit()
    assert {p["callsign"] for p in (await find(client, room["key"], "morgan"))["people"]} == {"KC1ONE"}


async def test_retention_keeps_the_recorder(client, db, room, owner):
    await setting(db, room["team"], "retention.tag_whereabouts_days", 90)
    await tap(client, room["key"], await one(client, room["key"], "avery"))
    await request(client, "POST", room["path"] + "/close", owner, {"acknowledged_membership_ids": [room["avery"].id]})
    await apply_retention(db, now() + timedelta(days=120))
    db.expire_all()
    event, = await events(db)
    assert event.recorded_by_device_id is not None and event.channel == "tablet"
    assert (await db.scalar(select(TeamMemberTag))).place_text is None


# ========== HISTORY ==========

async def test_history_names_the_tablet_and_never_a_secret(client, db, owner):
    team, *_ = await build(db, owner)
    code = await code_for(client, team, owner)
    key = (await trade(client, code["code"])).json()["key"]
    device = await db.scalar(select(TeamTagDevice))
    root = f"/{team.id}/tag-devices/{device.id}"
    renamed = await request(client, "PATCH", root, owner, {"name": "  Side door "})
    assert renamed["name"] == "Side door" and renamed["paired_by"] == "KC1OWN"
    await request(client, "PATCH", root, owner, {"name": "Side door"})  # no change, no entry
    await request(client, "PATCH", root, owner, {"name": " "}, 422)
    assert (await tablet(client, key))["device"] == "Side door"
    await call(client, "POST", root + "/revoke", owner)
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("team.tag_device%")).order_by(TeamHistory.id))).all()
    assert [(row.action, row.actor_label, json.loads(row.details)) for row in rows] == [
        ("team.tag_device_paired", "KC1OWN", {"device_id": device.id, "name": "Front door"}),
        ("team.tag_device_renamed", "KC1OWN", {"device_id": device.id, "name": "Side door", "was": "Front door"}),
        ("team.tag_device_revoked", "KC1OWN", {"device_id": device.id, "name": "Side door"})]
    everything = " ".join(str(row.details) for row in await db.scalars(select(TeamHistory)))
    for secret in (key, code["code"], code["code"].replace("-", ""), device.key_hash):
        assert secret not in everything


async def test_nothing_secret_is_logged(client, db, owner, capfd, caplog):
    team, *_ = await build(db, owner)
    await _record(db, team, first_name="Avery", last_name="Stone")
    await db.commit()
    await opened(client, team, owner, **MEETING)
    code = await code_for(client, team, owner)
    with caplog.at_level("DEBUG"):
        key = (await trade(client, code["code"])).json()["key"]
        await trade(client, code["code"])
        await tablet(client, key[:-1], status=401)
        await tap(client, key, await one(client, key, "avery"))
    logged = "".join(capfd.readouterr()) + "\n".join(
        record.getMessage() for record in caplog.records if not record.name.startswith("aiosqlite"))
    for secret in (key, key[:-1], code["code"], code["code"].replace("-", "")):
        assert secret not in logged
    # The server bans an address on this line (fail2ban/filter.d/ectlogger.conf),
    # and a revoked tablet that keeps asking would ban the whole building.
    assert "Authentication failed" not in logged


# ========== THE RULES THEMSELVES ==========

async def test_no_member_rule_accepts_a_device():
    """A DeviceAccess has none of the fields a person's rules read."""
    device = A.DeviceAccess(1, 1, False, False, False, True, "UTC")
    for rule in (A.may_see_members_view, A.may_see_directory, A.may_edit_team, A.may_see_tag_boards,
                 A.may_open_tag_board, A.may_manage_tag_devices):
        with pytest.raises(AttributeError):
            rule(device)
    assert A.may_use_tag_device(device)
    assert create_access_token  # the module under test issues none
    assert "create_access_token" not in Path(tag_devices.__file__).read_text()
