"""Team callouts by phone and radio (app/teams/callouts.py, routers/teams_callouts.py)
and the request record they share with an activity (teams/service_requests.py).

Checks who reads, changes, records and answers; that the people are fixed when
a revision is made; that a revision keeps the one before it; that reached,
answered, available, assigned, present and authorized never set one another,
in either direction, with a linked activity and net; what a member who leaves
keeps; and where phone numbers and notes go. Emails about one are
tests/test_teams_callout_emails.py.

Synthetic data only: example.com addresses, 555-01xx numbers, invented names.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text, update

from app.models import (
    AuditEvent, CheckIn, Net, NetRole, NetStatus, Team, TeamAgencyAcceptor, TeamCallout, TeamCalloutAnswer,
    TeamCalloutAttempt, TeamGrant, TeamHistory, TeamMembership, TeamMemberProfile, TeamMemberTag, TeamServedAgency,
    TeamServiceRequest, TeamTagBoard, TeamUnit, TeamUnitAssignment,
)
from app.teams import access as A
from app.teams import callouts as C
from app.teams.retention import apply_retention
from tests.conftest import auth_headers
from tests.test_teams_agencies import _extra_user
from tests.test_teams_custom_fields import NOW, _record, build, call
from tests.test_teams_tag_boards import setting
from tests.test_teams_radio_plans import frequency, plan_body, radio

pytestmark = pytest.mark.asyncio

CELL = "207-555-0161"
ASK, CALL_NOTE, STAFF_NOTE, OWN_NOTE = "Bring your go kit", "Spoke to a parent", "Knee surgery", "Home with the baby"
NOTES = (CALL_NOTE, STAFF_NOTE, OWN_NOTE)


def content(**extra):
    return {"title": "Storm standby", "stage": "standby", "instructions": ASK, **extra}


def later(**delta):
    return (datetime.now(timezone.utc) + timedelta(**delta)).isoformat()


class World:
    def __init__(self, client, db, team, users, ids, units):
        self.client, self.db, self.team, self.users, self.ids, self.units = client, db, team, users, ids, units

    async def call(self, method, path="", body=None, user="team_admin", status=200):
        response = await call(self.client, method, f"/{self.team.id}/callouts{path}", self.users.get(user), body)
        assert response.status_code == status, (user, response.status_code, response.text)
        return response.json() if response.content and response.status_code < 300 else None

    async def open(self, *who, user="team_admin", status=201, **extra):
        audience = {"kind": "people", "membership_ids": [self.ids[k] for k in who]} if who else {"kind": "team"}
        return await self.call("POST", "", {**content(), "exercise": False, "audience": audience, **extra}, user, status)

    async def revise(self, callout, user="team_admin", status=200, **extra):
        return await self.call("POST", f"/{callout['id']}/revisions",
                               {**content(), "version": callout["version"], **extra}, user, status)

    async def attempt(self, callout, who, user="team_admin", status=200, **extra):
        return await self.call("POST", f"/{callout['id']}/people/{self.ids[who]}/attempts",
                               {"revision": callout["revision"]["number"], "channel": "phone", "reached": True, **extra},
                               user, status)

    async def staff_answer(self, callout, who, answer, user="team_admin", status=200, **extra):
        return await self.call("POST", f"/{callout['id']}/people/{self.ids[who]}/answers",
                               {"revision": callout["revision"]["number"], "channel": "radio", "answer": answer, **extra},
                               user, status)

    async def answer(self, callout, answer="available", user="member", status=200, **extra):
        return await self.call("POST", f"/{callout['id']}/answer",
                               {"revision": callout["revision"]["number"], "answer": answer, **extra}, user, status)

    async def read(self, callout, user="team_admin", status=200):
        return await self.call("GET", f"/{callout['id']}", user=user, status=status)

    def person(self, body, who):
        return next((p for p in body["people"] if p["membership_id"] == self.ids[who]), None)

    async def history(self):
        return (await self.db.execute(select(TeamHistory.action, TeamHistory.details).where(
            TeamHistory.action.like("callout.%")).order_by(TeamHistory.id))).all()

    async def leave(self, who):
        await self.db.execute(update(TeamMembership).where(TeamMembership.id == self.ids[who]).values(stage="historical"))
        await self.db.commit()


@pytest_asyncio.fixture()
async def w(client, db, owner):
    """The custom-fields world: "member" in North with a phone, "unit_in"
    managing North, "unit_out" managing South; plus a paper record with no
    account, and a former, an interested and an external record."""
    team, target, users, _ = await build(db, owner)
    for key, stage in (("former", "historical"), ("interested", "interested")):
        users[key] = await _extra_user(db, key)
        await _record(db, team, users[key], stage=stage)
    units = {u.name: u for u in await db.scalars(select(TeamUnit).where(TeamUnit.team_id == team.id))}
    paper = await _record(db, team, None, units=[units["North"]], first_name="Pat", last_name="Paper", phone_cell=CELL)
    external = await _record(db, team, None, stage="external", first_name="Guest")
    await db.execute(update(TeamMemberProfile).where(TeamMemberProfile.membership_id == target.id).values(
        phone_cell="207-555-0162", ok_to_call=False))
    ids = {key: mid for mid, key in ((m.id, next((k for k, u in users.items() if u.id == m.user_id), None))
                                     for m in await db.scalars(select(TeamMembership).where(TeamMembership.team_id == team.id)))
           if key}
    ids.update(paper=paper.id, external=external.id)
    await db.commit()
    return World(client, db, team, users, ids, units)


# ========== WHO READS, CHANGES, RECORDS AND ANSWERS ==========
# viewer: (list status, reads everyone, may open to the whole team, may record for the member in North)
VIEWERS = {
    "team_admin": (200, True, True, True),
    "roster_mgr": (200, True, True, True),
    "unit_in": (200, True, False, True),
    "unit_out": (200, True, False, False),
    "member": (200, False, False, False),
    "teammate": (200, False, False, False),
    "support": (403, False, False, False),
    "section_lead": (403, False, False, False),
    "stranger": (403, False, False, False),
    "former": (403, False, False, False),
    "interested": (403, False, False, False),
    "guest": (403, False, False, False),
}


@pytest.mark.parametrize("viewer", sorted(VIEWERS))
async def test_every_role_by_every_route(w, viewer):
    status, staff, whole, records = VIEWERS[viewer]
    callout = await w.open("member", "paper")
    path = f"/{callout['id']}"
    sees_it = staff or viewer == "member"

    listing = await w.call("GET", user=viewer, status=status)
    if listing:
        assert [c["id"] for c in listing["callouts"]] == ([callout["id"]] if sees_it else [])
        assert listing["sees_all"] is staff and listing["may_open"] is staff
        assert all((c["counts"] is not None) is staff for c in listing["callouts"])
    body = await w.read(callout, viewer, 200 if sees_it else 404 if status == 200 else 403)
    if sees_it:
        assert (body["people"] is not None) is staff and (body["counts"] is not None) is staff
        assert body["actions"]["answer"] is (viewer == "member")
        assert body["actions"]["change"] is records
        assert body["actions"]["print"] is staff
    await w.call("GET", "/options", user=viewer, status=200 if staff else 403)

    # Each write as this viewer, on a callout that is all in North. A member
    # and a stranger are refused by the rule, before the callout is looked up.
    denied = 403
    revised = await w.revise(callout, viewer, 200 if records else denied, title="New title")
    version = (revised or callout)["version"]
    current = revised or callout
    added = await w.call("POST", path + "/people", {"version": version, "membership_ids": [w.ids["teammate"]]}, viewer,
                         200 if whole else denied)  # the teammate is in no unit
    current = added or current
    await w.call("PUT", path + "/request", {"requested_by": "Dana"}, viewer, 200 if records else denied)
    linked = await w.call("PUT", path + "/links", {"version": current["version"]}, viewer,
                          200 if records and (whole or not added) else denied)
    current = linked or current
    await w.call("POST", path + "/printed", None, viewer, 204 if staff else denied)
    await w.attempt(current, "member", viewer, 200 if records else denied)
    await w.staff_answer(current, "member", "acknowledged", viewer, 200 if records else denied)
    await w.answer(current, user=viewer, status=200 if viewer == "member" else 404 if viewer == "teammate" and not added
                   else 403)
    await w.open(user=viewer, status=201 if whole else denied)


async def test_a_unit_manager_calls_only_their_units(w):
    north = w.units["North"].id
    options = await w.call("GET", "/options", user="unit_in")
    assert options["whole_team"] is False and [u["id"] for u in options["units"]] == [north]
    assert {p["membership_id"] for p in options["people"]} == {w.ids["member"], w.ids["paper"], w.ids["unit_in"]}
    mine = await w.open(user="unit_in", audience={"kind": "units", "unit_ids": [north]})
    assert mine["actions"]["change"] and mine["revision"]["audience"]["units"] == ["North"]
    await w.open(user="unit_in", audience={"kind": "units", "unit_ids": [w.units["South"].id]}, status=403)
    await w.open("teammate", user="unit_in", status=403)
    await w.call("POST", f"/{mine['id']}/people", {"version": 1, "membership_ids": [w.ids["teammate"]]}, "unit_in", 403)
    # One person outside their units and the callout is somebody else's to change, though its
    # calls to their own people are still theirs to record.
    mixed = await w.open("member", "teammate")
    shown = await w.read(mixed, "unit_in")
    assert shown["actions"]["change"] is False
    assert w.person(shown, "member")["may_record"] and not w.person(shown, "teammate")["may_record"]
    await w.revise(mixed, "unit_in", 403, title="Taken over")
    await w.attempt(mixed, "member", "unit_in")
    await w.attempt(mixed, "teammate", "unit_in", 403)


async def test_only_the_member_answers_for_themselves(w):
    callout = await w.open("member")
    await w.answer(callout, user="team_admin", status=403)  # staff, not on it
    await w.answer(callout, user="teammate", status=404)    # a member, not on it
    body = await w.answer(callout, note=OWN_NOTE)
    [mine] = body["my_answers"]
    assert (mine["answer"], mine["note"], mine["channel"], mine["recorded_by"]) == ("available", OWN_NOTE, "app", None)


async def test_a_member_sees_only_their_own_answers(w):
    callout = await w.open("member", "teammate", "paper")
    await w.attempt(callout, "member", note=CALL_NOTE)
    await w.staff_answer(callout, "member", "unavailable", note=STAFF_NOTE)
    await w.staff_answer(callout, "paper", "available")
    response = await call(w.client, "GET", f"/{w.team.id}/callouts/{callout['id']}", w.users["member"])
    body = response.json()
    assert body["people"] is None and body["counts"] is None and body["revision"]["audience"] is None
    assert [(a["answer"], a["note"]) for a in body["my_answers"]] == [("unavailable", None)]
    for private in (CALL_NOTE, STAFF_NOTE, "Paper", CELL, "attempts"):
        assert private not in response.text
    listing = await call(w.client, "GET", f"/{w.team.id}/callouts", w.users["member"])
    assert STAFF_NOTE not in listing.text
    assert listing.json()["callouts"][0]["my_answer"]["answer"] == "unavailable"
    assert (await w.read(callout, "teammate"))["my_answers"] == []


async def test_phone_numbers_and_notes_follow_the_record(w):
    """Running a callout opens nothing: a unit manager gets numbers and notes
    for their own unit only, as on the roster."""
    callout = await w.open("member", "paper", "teammate")
    await w.staff_answer(callout, "paper", "unavailable", note=STAFF_NOTE)
    await w.attempt(callout, "paper", note=CALL_NOTE)
    admin = await w.read(callout)
    assert w.person(admin, "paper")["phones"] == [{"kind": "cell", "number": CELL}]
    assert w.person(admin, "member")["ok_to_call"] is False
    for viewer, reads in (("team_admin", True), ("unit_in", True), ("unit_out", False)):
        person = w.person(await w.read(callout, viewer), "paper")
        assert (person["phones"] is not None) is reads
        assert person["attempts"][0]["note"] == (CALL_NOTE if reads else None)
        assert person["answers"][0]["note"] == (STAFF_NOTE if reads else None)
    # The callout answers as the record does, for every viewer and person.
    targets = await C.load_people(w.db, await A.load_team_access(w.db, w.team, w.users["unit_out"]))
    for viewer in ("team_admin", "roster_mgr", "unit_in", "unit_out"):
        access = await A.load_team_access(w.db, w.team, w.users[viewer])
        shown = await w.read(callout, viewer)
        for who in ("member", "paper", "teammate"):
            assert (w.person(shown, who)["phones"] is not None) is (
                A.CONTACT in A.member_read_groups(access, targets[w.ids[who]].target))


# ========== THE PEOPLE ARE FIXED ==========

async def test_audience_is_teammates_and_stays_as_it_was(w):
    callout = await w.open()
    on_it = {p["membership_id"] for p in callout["people"]}
    assert w.ids["paper"] in on_it and w.ids["member"] in on_it
    assert not on_it & {w.ids["former"], w.ids["interested"], w.ids["external"]}
    assert (await w.call("GET", "/options"))["left_out"] == {"historical": 1, "interested": 1, "external": 1}
    # Someone who joins, and someone who joins a unit, afterward.
    await _record(w.db, w.team, None, first_name="Newly")
    await w.db.commit()
    assert {p["membership_id"] for p in (await w.read(callout))["people"]} == on_it
    # A change that keeps the people keeps exactly these, and asking for the
    # whole team again works it out again.
    kept = await w.revise(callout, title="Changed")
    assert {p["membership_id"] for p in kept["people"]} == on_it
    again = await w.revise(kept, title="Changed", audience={"kind": "team"})
    assert len(again["people"]) == len(on_it) + 1


async def test_units_include_the_units_under_them(w):
    north = w.units["North"]
    squad = TeamUnit(team_id=w.team.id, name="Squad", parent_id=north.id, level=2, created_at=NOW)
    w.db.add(squad)
    await w.db.flush()
    w.db.add(TeamUnitAssignment(membership_id=w.ids["teammate"], unit_id=squad.id, created_at=NOW))
    await w.db.commit()
    body = await w.open(audience={"kind": "units", "unit_ids": [north.id]})
    assert {p["membership_id"] for p in body["people"]} == {w.ids[k] for k in ("member", "paper", "unit_in", "teammate")}


@pytest.mark.parametrize("audience, status", [
    ({"kind": "people", "membership_ids": []}, 422), ({"kind": "units", "unit_ids": []}, 422),
    ({"kind": "people", "membership_ids": ["former"]}, 422), ({"kind": "people", "membership_ids": ["external"]}, 422),
    ({"kind": "people", "membership_ids": [999999]}, 422), ({"kind": "units", "unit_ids": [999999]}, 422),
    ({"kind": "everyone"}, 422),
])
async def test_audience_refusals(w, audience, status):
    audience = {k: [w.ids.get(i, i) if isinstance(i, str) else i for i in v] if isinstance(v, list) else v
                for k, v in audience.items()}
    await w.open(audience=audience, status=status)
    assert await w.db.scalar(select(func.count(TeamCallout.id))) == 0


async def test_late_additions_are_marked_and_carried(w):
    callout = await w.open("member")
    path = f"/{callout['id']}/people"
    body = await w.call("POST", path, {"version": 1, "membership_ids": [w.ids["paper"], w.ids["member"]]})
    assert body["revision"]["number"] == 1 and body["version"] == 2
    late = w.person(body, "paper")
    assert late["added_at"] and late["added_by"] and w.person(body, "member")["added_at"] is None
    revised = await w.revise(body, title="Changed")
    assert w.person(revised, "paper")["added_at"] == late["added_at"]
    # Somebody already on it changes nothing; a former member can't be added.
    again = await w.call("POST", path, {"version": 3, "membership_ids": [w.ids["paper"]]})
    assert again["version"] == 3
    await w.call("POST", path, {"version": 3, "membership_ids": [w.ids["former"]]}, status=422)
    await w.call("POST", path, {"version": 1, "membership_ids": [w.ids["teammate"]]}, status=409)


# ========== REVISIONS ==========

async def test_a_revision_keeps_the_one_before_it(w):
    callout = await w.open("member", "teammate", answer_by=later(hours=1))
    await w.answer(callout, "available")
    revised = await w.revise(callout, instructions="Go to the EOC", stage="activated",
                             audience={"kind": "people", "membership_ids": [w.ids["member"], w.ids["paper"]]})
    assert (revised["revision"]["number"], revised["revision"]["instructions"]) == (2, "Go to the EOC")
    [old] = revised["earlier"]
    assert (old["number"], old["instructions"], old["stage"]) == (1, ASK, "standby")
    assert old["replaced_at"] == revised["revision"]["created_at"] and revised["revision"]["replaced_at"] is None
    assert {p["membership_id"] for p in old["audience"]["people"]} == {w.ids["member"], w.ids["teammate"]}
    # The answer stays, marked with what it answered, and they are called again.
    member = w.person(revised, "member")
    assert member["answers"][0]["revision"] == 1 and member["to_call"] == "earlier"
    assert revised["counts"]["available"] == 1 and revised["counts"]["earlier"] == 1
    # Taken off it: still reads what they were asked, and nothing after.
    left_off = await w.read(callout, "teammate")
    assert left_off["included"] is False and left_off["revision"]["number"] == 1
    assert left_off["revision"]["replaced_at"] and left_off["earlier"] == []
    assert "Go to the EOC" not in str(left_off)
    await w.answer(revised, user="teammate", status=403)
    # Added by the change: reads only from there.
    assert [r["number"] for r in (await w.read(callout, "member"))["earlier"]] == [1]


async def test_answering_or_changing_an_old_version_is_refused(w):
    callout = await w.open("member")
    await w.revise(callout, title="Changed")
    await w.answer(callout, status=409)
    await w.attempt(callout, "member", status=409)
    await w.staff_answer(callout, "member", "available", status=409)
    await w.revise(callout, title="Changed twice", status=409)
    await w.call("PUT", f"/{callout['id']}/links", {"version": 1}, status=409)
    assert await w.db.scalar(select(func.count(TeamCalloutAnswer.id))) == 0


async def test_sending_the_same_thing_adds_no_revision(w):
    callout = await w.open("member")
    same = await w.revise(callout, audience={"kind": "people", "membership_ids": [w.ids["member"]]})
    assert (same["revision"]["number"], same["version"]) == (1, 1)
    assert [action for action, _ in await w.history()] == ["callout.opened"]


async def test_only_a_new_ask_needs_a_new_answer(w):
    callout = await w.open("member")
    await w.answer(callout)
    everyone = {"kind": "people", "membership_ids": [w.ids["member"], w.ids["paper"]]}
    kept = {"title": "Changed", "next_update_at": later(hours=3), "answer_by": later(hours=1)}
    body = await w.revise(callout, **kept, audience=everyone)
    assert (body["revision"]["number"], body["asked_number"], body["counts"]["earlier"]) == (2, 1, 0)
    assert w.person(body, "member")["to_call"] is None and w.person(body, "paper")["to_call"] == "no_answer"
    for number, ask in enumerate(({"valid_until": later(hours=9)}, {"stage": "activated"},
                                  {"instructions": "Go to the EOC"}), 3):
        kept.update(ask)
        body = await w.revise(body, **kept)
        assert body["asked_number"] == number and w.person(body, "member")["to_call"] == "earlier", ask
        [item] = (await w.call("GET", "", user="member"))["callouts"]
        assert item["asked_number"] == number and item["my_answer"]["revision"] < number
        body = await w.answer(body)
        assert body["my_answers"][0]["revision"] == number
        body = await w.read(callout)


async def test_close_and_reopen(w):
    callout = await w.open("member")
    await w.answer(callout)
    closed = await w.revise(callout, stage="closed")
    # Closing asks nobody again: whoever answered has answered.
    assert w.person(closed, "member")["to_call"] is None and closed["counts"]["earlier"] == 0
    assert closed["closed_at"] and closed["actions"] == {"change": False, "reopen": True, "answer": False, "print": True,
                                                          "text": False}
    await w.answer(closed, status=400)
    await w.attempt(closed, "member", status=400)
    await w.staff_answer(closed, "member", "available", status=400)
    await w.call("POST", f"/{callout['id']}/people", {"version": 2, "membership_ids": [w.ids["paper"]]}, status=400)
    await w.revise(closed, stage="closed", title="Again", status=400)
    # The request and the links are paperwork, often finished afterward.
    await w.call("PUT", f"/{callout['id']}/request", {"requested_by": "Dana"})
    await w.call("PUT", f"/{callout['id']}/links", {"version": 2})
    reopened = await w.revise(closed)
    assert reopened["closed_at"] is None and w.person(reopened, "member")["to_call"] == "earlier"
    await w.answer(reopened)
    assert [a for a, _ in await w.history()] == [
        "callout.opened", "callout.closed", "callout.request_recorded", "callout.reopened"]
    await w.open("member", stage="closed", status=422)


async def test_exercise_is_said_everywhere_and_fixed(w):
    real, drill = await w.open("member"), await w.open("member", exercise=True)
    for viewer in ("team_admin", "member"):
        listing = {c["id"]: c["exercise"] for c in (await w.call("GET", user=viewer))["callouts"]}
        assert listing == {real["id"]: False, drill["id"]: True}
        assert (await w.read(drill, viewer))["exercise"] is True
    await w.revise(drill, exercise=False, title="Real now", status=422)
    assert (await w.revise(drill, title="Still a drill"))["exercise"] is True
    assert [json.loads(d)["exercise"] for _, d in await w.history()] == [False, True, True]
    body = {**content(), "audience": {"kind": "team"}}
    await w.call("POST", "", body, status=422)  # whoever opens it has to say


@pytest.mark.parametrize("extra", [
    {"title": "  "}, {"instructions": " "}, {"stage": "urgent"}, {"program": "weather"},
    {"answer_by": "2026-12-24T18:00:00"}, {"answer_by": later(hours=3), "valid_until": later(hours=1)},
    {"radio_plan_version_id": 999999}, {"activity_id": 999999}, {"net_id": 999999},
])
async def test_refused_content(w, extra):
    await w.open("member", status=422, **extra)
    await w.open("member", program="skywarn", answer_by=later(hours=1), valid_until=later(hours=3))


# ========== EACH FACT BY ITSELF ==========

async def test_silence_reached_and_answered_are_counted_apart(w):
    callout = await w.open("member", "paper", "teammate")
    nothing = {"reached": 0, "acknowledged": 0, "available": 0, "unavailable": 0, "needs_call": 0, "earlier": 0,
               "left_team": 0}
    assert callout["counts"] == {**nothing, "people": 3, "no_answer": 3}
    # Reached, and still no answer.
    body = await w.attempt(callout, "member")
    assert body["counts"] == {**nothing, "people": 3, "no_answer": 3, "reached": 1}
    assert w.person(body, "member")["answers"] == [] and w.person(body, "member")["to_call"] == "no_answer"
    # Answered in the app, and nobody reached them.
    body = await w.answer(callout, "available", user="teammate")
    body = await w.read(callout)
    assert body["counts"] == {**nothing, "people": 3, "no_answer": 2, "reached": 1, "available": 1}
    assert w.person(body, "teammate")["attempts"] == [] and w.person(body, "teammate")["to_call"] is None
    # Acknowledged is not available. Not reached is not unavailable.
    await w.staff_answer(callout, "member", "acknowledged")
    body = await w.attempt(callout, "paper", reached=False)
    assert body["counts"] == {**nothing, "people": 3, "no_answer": 1, "reached": 1, "available": 1, "acknowledged": 1}
    # They asked for a call: on the list again, whether or not it is made.
    await w.answer(callout, "needs_call")
    body = await w.attempt(callout, "member")
    assert w.person(body, "member")["to_call"] == "asked" and body["counts"]["needs_call"] == 1


async def test_the_latest_answer_counts_and_none_is_lost(w):
    callout = await w.open("paper")
    hour_ago = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    await w.staff_answer(callout, "paper", "unavailable")
    # Copied from paper later, given earlier: it does not outrank the newer one.
    body = await w.staff_answer(callout, "paper", "available", at=hour_ago)
    person = w.person(body, "paper")
    assert [a["answer"] for a in person["answers"]] == ["unavailable", "available"]
    assert body["counts"]["unavailable"] == 1 and body["counts"]["available"] == 0
    body = await w.staff_answer(callout, "paper", "available", available_from=later(hours=1), available_until=later(hours=5))
    assert [a["answer"] for a in w.person(body, "paper")["answers"]] == ["available", "unavailable", "available"]
    assert w.person(body, "paper")["answers"][0]["recorded_by"]


async def test_a_call_with_an_answer_stores_both(w):
    callout = await w.open("paper")
    body = await w.attempt(callout, "paper", channel="radio", note=CALL_NOTE,
                           answer={"answer": "available", "note": STAFF_NOTE})
    person = w.person(body, "paper")
    assert (person["attempts"][0]["channel"], person["attempts"][0]["note"]) == ("radio", CALL_NOTE)
    assert (person["answers"][0]["channel"], person["answers"][0]["note"]) == ("radio", STAFF_NOTE)
    await w.attempt(callout, "paper", reached=False, answer={"answer": "available"}, status=422)
    await w.attempt(callout, "paper", at=later(hours=1), status=422)
    await w.staff_answer(callout, "paper", "available", at=later(hours=1), status=422)
    await w.staff_answer(callout, "paper", "acknowledged", available_until=later(hours=1), status=422)
    await w.staff_answer(callout, "paper", "available", available_from=later(hours=2), available_until=later(hours=1),
                         status=422)
    await w.attempt(callout, "teammate", status=404)  # not on it
    assert await w.db.scalar(select(func.count(TeamCalloutAttempt.id))) == 1


async def _linked(w):
    """A callout to the member, linked to an activity and a net, each with the member in it."""
    from app.models import StationStatus
    admin = w.users["team_admin"]
    opened = await call(w.client, "POST", f"/{w.team.id}/tag-boards", admin, {"name": "Storm", "kind": "activation"})
    assert opened.status_code == 201, opened.text
    net = Net(name="Storm net", owner_id=admin.id, team_id=w.team.id, status=NetStatus.ACTIVE, started_at=NOW)
    w.db.add(net)
    await w.db.commit()
    callout = await w.open("member", activity_id=opened.json()["id"], net_id=net.id)
    assert (callout["activity"]["name"], callout["net"]["name"]) == ("Storm", "Storm net")
    return callout, opened.json()["id"], net, StationStatus


async def test_a_callout_does_nothing_to_its_activity_or_net(w):
    callout, board_id, net, _ = await _linked(w)
    net_id = net.id

    async def untouched():
        board = await w.db.get(TeamTagBoard, board_id, populate_existing=True)
        live = await w.db.get(Net, net_id, populate_existing=True)
        assert board.closed_at is None and live.status == NetStatus.ACTIVE
        assert board.authorized_by_name is None and board.authorized_by_agency is None
        for model in (TeamMemberTag, CheckIn, NetRole):
            assert await w.db.scalar(select(func.count()).select_from(model)) == 0

    grants = await w.db.scalar(select(func.count(TeamGrant.id)))
    await w.attempt(callout, "member")
    await w.answer(callout, "available")
    await untouched()
    # Authorized: only on the callout's own record, and it answers for nobody.
    body = await w.call("PUT", f"/{callout['id']}/request", {"authorized_by": "EMA Director"})
    assert body["request"]["authorized_by"] == "EMA Director"
    activity = await call(w.client, "GET", f"/{w.team.id}/tag-boards/{board_id}", w.users["team_admin"])
    assert activity.json()["request"] is None
    await untouched()
    activated = await w.revise(callout, stage="activated")
    await untouched()
    closed = await w.revise(activated, stage="closed")
    await untouched()
    unlinked = await w.call("PUT", f"/{callout['id']}/links", {"version": closed["version"]})
    assert unlinked["activity"] is None and unlinked["net"] is None
    await untouched()
    assert await w.db.scalar(select(func.count(TeamGrant.id))) == grants


async def test_an_activity_or_net_does_nothing_to_its_callout(w):
    callout, board_id, net, StationStatus = await _linked(w)
    before = await w.read(callout)
    admin, member = w.users["team_admin"], w.users["member"]
    tagged = await call(w.client, "POST", f"/{w.team.id}/tag-boards/{board_id}/tags", admin, {
        "kind": "in", "channel": "radio", "membership_id": w.ids["member"], "place": {"place_text": "EOC"}})
    assert tagged.status_code == 200, tagged.text
    checked = await w.client.post(f"/api/check-ins/nets/{net.id}/check-ins", headers=auth_headers(admin), json={
        "callsign": member.callsign, "name": "Member", "location": "EOC"})
    assert checked.status_code == 201, checked.text
    recorded = await call(w.client, "PUT", f"/{w.team.id}/tag-boards/{board_id}/request", admin,
                          {"authorized_by": "EMA Director"})
    assert recorded.status_code == 200, recorded.text
    assert await w.read(callout) == before  # present and authorized; still not reached, answered or available
    closed = await call(w.client, "POST", f"/{w.team.id}/tag-boards/{board_id}/close", admin,
                        {"acknowledged_membership_ids": [w.ids["member"]]})
    assert closed.status_code == 200, closed.text
    await w.db.execute(update(Net).where(Net.id == net.id).values(status=NetStatus.CLOSED))
    await w.db.commit()
    after = await w.read(callout)
    assert after["activity"].pop("closed") is True and before["activity"].pop("closed") is False
    assert after == before and after["closed_at"] is None


async def test_links_are_this_teams_and_survive_a_deleted_net(w):
    from app.services.net_purge import purge_net
    other = Net(name="Elsewhere", owner_id=w.users["stranger"].id, status=NetStatus.ACTIVE)
    ours = Net(name="Ours", owner_id=w.users["team_admin"].id, team_id=w.team.id, status=NetStatus.DRAFT)
    w.db.add_all([other, ours])
    await w.db.commit()
    await w.open("member", net_id=other.id, status=422)
    callout = await w.open("member", net_id=ours.id)
    assert [n["name"] for n in (await w.call("GET", "/options"))["nets"]] == ["Ours"]
    assert await w.db.scalar(select(TeamCallout.net_id).where(TeamCallout.id == callout["id"])) == ours.id
    # A deleted net leaves the callout (services/net_purge.py finds the key in the models).
    await purge_net(w.db, ours, w.users["team_admin"], "manual")
    assert await w.db.scalar(select(TeamCallout.net_id).where(TeamCallout.id == callout["id"])) is None
    assert (await w.read(callout))["net"] is None


async def test_radio_plan_version_stays_as_chosen(w):
    async def plans(method, path, body=None, status=200):
        response = await call(w.client, method, f"/{w.team.id}/radio-plans{path}", w.users["team_admin"], body)
        assert response.status_code == status, response.text
        return response.json()

    line = radio(await frequency(w.db))
    plan = await plans("POST", "", plan_body(line), 201)
    await w.open("member", radio_plan_version_id=plan["draft"]["id"], status=422)  # not adopted
    plan = await plans("POST", f"/{plan['id']}/adopt", {"version": 1})
    first = plan["adopted"]["id"]
    callout = await w.open("member", radio_plan_version_id=first)
    assert callout["revision"]["radio_plan"]["current_number"] is None
    drafted = await plans("PUT", f"/{plan['id']}/draft", plan_body(line, name="Newer", version=None))
    await plans("POST", f"/{plan['id']}/adopt", {"version": drafted["draft"]["version"]})
    shown = (await w.read(callout, "member"))["revision"]["radio_plan"]
    assert (shown["number"], shown["current_number"], shown["may_open"]) == (1, 2, True)
    # Kept through a change, but not to be chosen afresh.
    await w.revise(callout, title="Changed", radio_plan_version_id=first)
    await w.open("member", radio_plan_version_id=first, status=422)


# ========== LEAVING, ARCHIVING ==========

async def test_a_member_leaving_mid_callout(w):
    callout = await w.open("member", "paper")
    await w.answer(callout, "available", note=OWN_NOTE)
    await w.leave("member")
    body = await w.read(callout)
    gone = w.person(body, "member")
    assert gone["left_team"] and gone["answers"][0]["answer"] == "available"
    assert gone["phones"] is None and gone["to_call"] is None and gone["may_record"] is False
    assert (body["counts"]["people"], body["counts"]["available"], body["counts"]["left_team"]) == (1, 0, 1)
    await w.attempt(callout, "member", status=400)
    await w.staff_answer(callout, "member", "unavailable", status=400)
    await w.answer(callout, status=403)
    await w.read(callout, "member", 403)
    # A change that keeps the people keeps the record; choosing them again does not.
    kept = await w.revise(body, title="Changed")
    assert w.person(kept, "member")["left_team"]
    again = await w.revise(kept, title="Changed", audience={"kind": "team"})
    assert w.person(again, "member") is None


async def test_archived_team_is_read_only(w):
    callout = await w.open("member")
    await w.db.execute(update(Team).where(Team.id == w.team.id).values(archived_at=NOW))
    await w.db.commit()
    body = await w.read(callout)
    assert body["actions"] == {"change": False, "reopen": False, "answer": False, "print": True,
                                                          "text": False}
    assert not w.person(body, "member")["may_record"]
    assert (await w.read(callout, "member"))["actions"]["answer"] is False
    before = await w.history()
    path = f"/{callout['id']}"
    for method, end, sent, user in (
        ("POST", "", {**content(), "exercise": False, "audience": {"kind": "team"}}, "team_admin"),
        ("POST", path + "/revisions", {**content(title="New"), "version": 1}, "team_admin"),
        ("POST", path + "/people", {"version": 1, "membership_ids": [w.ids["paper"]]}, "team_admin"),
        ("PUT", path + "/links", {"version": 1}, "team_admin"),
        ("PUT", path + "/request", {"requested_by": "Dana"}, "team_admin"),
        ("POST", f"{path}/people/{w.ids['member']}/attempts", {"revision": 1, "channel": "phone", "reached": True}, "team_admin"),
        ("POST", f"{path}/people/{w.ids['member']}/answers", {"revision": 1, "channel": "phone", "answer": "available"}, "team_admin"),
        ("POST", path + "/answer", {"revision": 1, "answer": "available"}, "member"),
    ):
        response = await call(w.client, method, f"/{w.team.id}/callouts{end}", w.users[user], sent)
        assert response.status_code in (400, 403, 409), (method, end, response.status_code)
    assert await w.history() == before
    # Its list can still be printed, and that is written down.
    await w.call("POST", path + "/printed", status=204)


# ========== THE REQUEST RECORD ==========

async def test_request_record(w):
    agency = TeamServedAgency(team_id=w.team.id, name="County EMA", kind="emergency_management", created_at=NOW, version=1)
    old = TeamServedAgency(team_id=w.team.id, name="Old", kind="other", archived_at=NOW, created_at=NOW, version=1)
    w.db.add_all([agency, old])
    await w.db.commit()
    # A verbal request with nobody named as authorizing it stops nothing.
    callout = await w.open("member", request={"agency_id": agency.id, "requested_by": "Duty officer", "method": "phone",
                                              "requested_at": NOW.isoformat(), "limits": "County only"})
    record = callout["request"]
    assert (record["agency"], record["method"], record["authorized_by"], record["authorized_at"]) == (
        "County EMA", "phone", None, None)
    path = f"/{callout['id']}/request"
    await w.call("PUT", path, {"requested_by": "Other"}, status=409)  # read before somebody saved one
    saved = await w.call("PUT", path, {"version": 1, "requested_by": "Duty officer", "authorized_by": "Director",
                                       "incident_number": "26-114"})
    assert saved["request"]["version"] == 2 and saved["request"]["agency"] is None
    await w.call("PUT", path, {"version": 1, "requested_by": "Late"}, status=409)
    await w.call("PUT", path, {"version": 2, "agency_id": old.id}, status=422)
    await w.call("PUT", path, {"version": 2, "method": "email"}, status=422)
    # The member asked reads who authorized it; the history holds none of it.
    assert (await w.read(callout, "member"))["request"]["authorized_by"] == "Director"
    details = str(await w.history())
    assert "Duty officer" not in details and "County only" not in details and "26-114" not in details
    blank = await w.open("member")
    assert blank["request"] is None
    await w.call("PUT", f"/{blank['id']}/request", {"requested_by": "  "}, status=422)


async def test_request_on_an_activity(w):
    async def activity(kind):
        body = {"name": f"The {kind}", "kind": kind, "seen_open_ids": seen}
        if kind == "meeting":
            body["place"] = {"place_text": "Town hall"}
        response = await call(w.client, "POST", f"/{w.team.id}/tag-boards", w.users["team_admin"], body)
        assert response.status_code == 201, response.text
        seen.append(response.json()["id"])
        return response.json()

    async def record(board, user, body, status):
        response = await call(w.client, "PUT", f"/{w.team.id}/tag-boards/{board['id']}/request", w.users.get(user), body)
        assert response.status_code == status, (user, response.text)
        return response.json()

    seen = []
    board, meeting = await activity("activation"), await activity("meeting")
    assert board["actions"]["record_request"] and not meeting["actions"]["record_request"]
    await record(meeting, "team_admin", {"requested_by": "Dana"}, 403)
    for viewer in ("unit_in", "member", "stranger", "support", "section_lead", "former", "guest"):
        await record(board, viewer, {"requested_by": "Dana"}, 403)
    body = await record(board, "roster_mgr", {"requested_by": "Dana", "authorized_by": "Director"}, 200)
    assert body["request"]["authorized_by"] == "Director"
    # What the activity was opened with is its own field.
    assert body["authorized_by_name"] is None
    await record(board, "team_admin", {"requested_by": "Late"}, 409)
    assert await w.db.scalar(select(func.count(TeamServiceRequest.id))) == 1
    row = (await w.db.scalars(select(TeamHistory).where(TeamHistory.action == "team.activity_request_recorded"))).one()
    assert "Dana" not in str(row.details)


async def test_agency_activation_fields(w):
    async def agencies(method, path="", body=None, user="team_admin", status=200):
        response = await call(w.client, method, f"/{w.team.id}/agencies{path}", w.users.get(user), body)
        assert response.status_code == status, response.text
        return response.json()

    added = await agencies("POST", "", {
        "name": "County EMA", "kind": "emergency_management", "activation_by": "The director or the duty officer",
        "mission_scope": "Shelter radio", "reporting_chain": "EOC communications unit",
        "acceptor_ids": [w.ids["member"], w.ids["paper"]]}, status=201)
    assert added["mission_scope"] == "Shelter radio"
    assert {p["membership_id"] for p in added["acceptors"]} == {w.ids["member"], w.ids["paper"]}
    contact = await agencies("POST", f"/{added['id']}/contacts", {"name": "Dana", "may_activate": True}, status=201)
    assert "may_activate" in str(contact)
    # Members can tell a real request from another; names go only to who may see the directory.
    for viewer in ("member", "team_admin"):
        [agency] = (await agencies("GET", user=viewer))["agencies"]
        access = await A.load_team_access(w.db, w.team, w.users[viewer])
        assert agency["contacts"][0]["may_activate"] and agency["activation_by"]
        assert (agency["acceptors"] is not None) is A.may_see_directory(access)
    await agencies("PATCH", f"/{added['id']}", {"version": added["version"], "acceptor_ids": [w.ids["former"]]}, status=422)
    # It grants nothing: someone who may accept a request still can't open a callout.
    await w.open("member", user="member", status=403)
    assert not (await A.load_team_access(w.db, w.team, w.users["member"])).is_roster_staff
    # Someone who leaves drops off the list.
    await w.leave("member")
    [agency] = (await agencies("GET"))["agencies"]
    assert [p["membership_id"] for p in agency["acceptors"]] == [w.ids["paper"]]
    cleared = await agencies("PATCH", f"/{added['id']}", {"version": agency["version"], "acceptor_ids": []})
    assert cleared["acceptors"] == []
    assert await w.db.scalar(select(func.count(TeamAgencyAcceptor.id))) == 0
    row = (await w.db.scalars(select(TeamHistory).where(TeamHistory.action == "agency.changed"))).all()[-1]
    assert "acceptors" in str(row.details) and "Paper" not in str(row.details)


# ========== WHERE NOTES GO, AND NOTHING SENT ==========

async def test_notes_stay_out_of_history_exports_and_the_activity_log(w):
    callout = await w.open("member")
    await w.attempt(callout, "member", note=CALL_NOTE)
    await w.staff_answer(callout, "member", "unavailable", note=STAFF_NOTE)
    await w.answer(callout, "available", note=OWN_NOTE)
    await w.call("POST", f"/{callout['id']}/printed", status=204)
    own = await call(w.client, "GET", f"/{w.team.id}/me/export.json", w.users["member"])
    assert [(a["answer"], a["callout"], a["exercise"]) for a in own.json()["callout_answers"]] == [
        ("available", "Storm standby", False), ("unavailable", "Storm standby", False)]
    events = str((await w.db.execute(select(AuditEvent.details))).all())
    history = str((await w.db.scalars(select(TeamHistory.details))).all())
    history_page = await call(w.client, "GET", f"/{w.team.id}/history", w.users["team_admin"])
    for note in (*NOTES, ASK):
        for place in (own.text, events, history, history_page.text):
            assert note not in place
    # Encrypted at rest.
    for table, column in (("team_callout_attempts", "note"), ("team_callout_answers", "note"),
                          ("team_callout_revisions", "instructions")):
        stored = str((await w.db.execute(text(f"SELECT {column} FROM {table}"))).all())
        assert not any(value in stored for value in (*NOTES, ASK))
    # A teammate with no answers has no such section.
    other = await call(w.client, "GET", f"/{w.team.id}/me/export.json", w.users["teammate"])
    assert "callout_answers" not in other.json()


async def test_notes_go_after_the_teams_retention_days(w):
    """With 90 days set, a callout's notes go that long after it closes and
    everything else stays. An open callout, however old, and one reopened keep
    theirs."""
    await setting(w.client, w.team, w.users["team_admin"], "retention.tag_whereabouts_days", 90)

    async def noted(**extra):
        callout = await w.open("member", "paper", **extra)
        await w.attempt(callout, "paper", note=CALL_NOTE)
        await w.staff_answer(callout, "paper", "unavailable", note=STAFF_NOTE)
        await w.answer(callout, note=OWN_NOTE)
        return callout

    async def close(callout):
        return await w.revise(callout, stage="closed")

    async def notes_left(callout):
        rows = [note for model in (TeamCalloutAttempt, TeamCalloutAnswer)
                for note in await w.db.scalars(select(model.note).where(model.callout_id == callout["id"]))]
        return len(rows), sum(note is not None for note in rows)

    old, still_open, reopened = await noted(), await noted(title="Open"), await noted(title="Reopened")
    closed = await close(old)
    await w.revise(await close(reopened), stage="standby")
    before = await w.read(old)
    cutoff = datetime.fromisoformat(closed["closed_at"]) + timedelta(days=90)
    await apply_retention(w.db, cutoff - timedelta(microseconds=1))
    assert await notes_left(old) == (3, 3)
    assert (await apply_retention(w.db, cutoff))[w.team.id]["callout_notes_cleared"] == 3
    assert await notes_left(old) == (3, 0)
    assert await notes_left(still_open) == await notes_left(reopened) == (3, 3)
    after = await w.read(old)
    for person in before["people"]:
        for row in person["attempts"] + person["answers"]:
            row["note"] = None
    for row in before["my_answers"]:
        row["note"] = None
    assert after == before
    assert "callout_notes_cleared" not in (await apply_retention(w.db, cutoff)).get(w.team.id, {})


async def test_a_call_or_an_answer_sends_nothing(w, monkeypatch):
    from app.email import base
    callout = await w.open()
    sent = []
    # Every kind of email asks this first (app/email/base.py).
    monkeypatch.setattr(base, "_send_suppressed", lambda *a, **k: sent.append(a) or True)
    monkeypatch.setattr("app.config.settings.email_enabled", True)
    await w.attempt(callout, "member", answer={"answer": "needs_call"})
    await w.answer(callout)
    await w.staff_answer(callout, "member", "unavailable")
    assert sent == []
    await base.send_email("a@example.com", "Control", "<p>Hello</p>")
    assert len(sent) == 1


async def test_no_callout_leaves_team_pages_as_they_were(w):
    assert (await w.call("GET", user="member"))["callouts"] == []
    assert await w.history() == []
    own = await call(w.client, "GET", f"/{w.team.id}/me/export.json", w.users["member"])
    assert "callout_answers" not in own.json()


async def test_list_reads_a_fixed_number_of_times(w):
    from sqlalchemy import event
    engine = w.db.get_bind()
    counted = []
    event.listen(engine, "before_cursor_execute", lambda *a: counted.append(a[2]))

    async def cost(path):
        counted.clear()
        await w.call("GET", path)
        return len(counted)

    callout = await w.open("member")
    list_one, page_one = await cost(""), await cost(f"/{callout['id']}")
    bigger = await w.open()
    for _ in range(3):
        await w.open()
        await w.staff_answer(bigger, "paper", "available")
    assert await cost("") == list_one and await cost(f"/{bigger['id']}") == page_one
