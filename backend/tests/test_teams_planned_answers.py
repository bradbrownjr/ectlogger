"""Who's coming to a planned activity (app/teams/planned_answers.py).

Pinned:
- each member answers for themselves, and nobody for somebody else
- an answer counts for the time it was given for
- it is never attendance, and a deleted plan takes its answers with it
- the team is asked by email only when whoever planned it chose to, once, and
  whoever can't come gets no reminder
Synthetic data only.
"""
import pytest
from sqlalchemy import func, select

from app.models import TeamMemberTag, TeamPlannedAnswer
from tests.test_teams_custom_fields import call
from tests.test_teams_planned import begin, coming, county, let_pass, path_of, plan, soon
from tests.test_teams_planned_emails import cancel, change, day_before, known, outbox, run  # noqa: F401 (outbox is a fixture)
from tests.test_teams_tag_boards import request

pytestmark = pytest.mark.asyncio


async def say(client, team, user, item, answer, status=200):
    return await request(client, "PUT", path_of(team, item) + "/answer", user, {"answer": answer}, status)


async def test_members_answer_and_see_who_is_coming(client, db, owner):
    team, target, users = await county(client, db, owner)
    item = await plan(client, team, owner)
    assert item["answers"] == {"going": 0, "maybe": 0, "no": 0} and item["my_answer"] is None and item["actions"]["answer"]
    await say(client, team, owner, item, "going")
    body = await say(client, team, users["member"], item, "maybe")
    assert body["answers"] == {"going": 1, "maybe": 1, "no": 0} and body["my_answer"] == {"answer": "maybe", "current": True}
    assert {p["callsign"]: p["answer"] for p in body["people"]} == {owner.callsign: "going", users["member"].callsign: "maybe"}
    unanswered = body["unanswered"]
    body = await say(client, team, users["member"], item, "no")  # changed their mind
    assert body["answers"] == {"going": 1, "maybe": 0, "no": 1} and body["unanswered"] == unanswered
    body = await say(client, team, users["member"], item, None)
    assert body["my_answer"] is None and body["unanswered"] == unanswered + 1
    listed = (await coming(client, team, owner))[0]
    assert listed["answers"]["going"] == 1 and listed["my_answer"]["answer"] == "going" and "people" not in listed


@pytest.mark.parametrize("who", ["stranger", "support"])
async def test_nobody_else_answers(client, db, owner, who):
    team, _, users = await county(client, db, owner)
    item = await plan(client, team, owner)
    response = await call(client, "PUT", path_of(team, item) + "/answer", users[who], {"answer": "going"})
    assert response.status_code == 403
    assert await db.scalar(select(func.count(TeamPlannedAnswer.id))) == 0


async def test_an_answer_is_for_the_time_it_was_given_for(client, db, owner):
    team, _, users = await county(client, db, owner)
    item = await plan(client, team, owner)
    await say(client, team, users["member"], item, "going")
    moved = await change(client, team, owner, item, **soon(days=5))
    assert moved["answers"]["going"] == 0
    seen = await request(client, "GET", path_of(team, item), users["member"])
    assert seen["my_answer"] == {"answer": "going", "current": False}
    assert [(p["answer"], p["current"]) for p in seen["people"]] == [("going", False)]
    back = await change(client, team, owner, {**moved}, **soon())
    assert back["answers"]["going"] == 1
    # A new place or name keeps them.
    assert (await change(client, team, owner, back, name="Monthly meeting"))["answers"]["going"] == 1


async def test_only_one_still_to_come(client, db, owner):
    team, _, _ = await county(client, db, owner)
    item = await plan(client, team, owner)
    off = await cancel(client, team, owner, item)
    assert off["actions"]["answer"] is False
    await say(client, team, owner, item, "going", 409)
    started = await plan(client, team, owner, name="Now")
    await say(client, team, owner, started, "going")
    await begin(client, team, owner, started)
    await say(client, team, owner, started, "no", 409)
    # Saying so put nobody on the board but whoever started it, if they are.
    assert await db.scalar(select(func.count(TeamMemberTag.id))) <= 1
    gone = await plan(client, team, owner, name="Gone")
    await let_pass(db, gone)
    await say(client, team, owner, gone, "going", 409)


async def test_a_removed_plan_takes_its_answers(client, db, owner):
    team, _, _ = await county(client, db, owner)
    item = await plan(client, team, owner)
    await say(client, team, owner, item, "going")
    await let_pass(db, item)
    gone = await call(client, "DELETE", path_of(team, item) + f"?version={item['version']}", owner)
    assert gone.status_code == 204
    assert await db.scalar(select(func.count(TeamPlannedAnswer.id))) == 0


async def test_my_download_has_them(client, db, owner):
    team, _, users = await county(client, db, owner)
    path = f"/{team.id}/me/export.json"
    assert "planned_answers" not in (await call(client, "GET", path, users["member"])).json()
    await say(client, team, users["member"], await plan(client, team, owner), "maybe")
    assert [(a["activity"], a["answer"]) for a in (await call(client, "GET", path, users["member"])).json()["planned_answers"]] == [("Monthly", "maybe")]


# ---------- Emails ----------

async def test_the_team_is_asked_once_when_chosen(client, db, owner, outbox):  # noqa: F811
    team, _, users = await county(client, db, owner)
    member = users["member"].email
    quiet = await plan(client, team, owner, name="Quiet", **soon(days=5))
    item = await plan(client, team, owner, name="Asked", ask_answers=True, **soon(days=9))
    assert quiet["ask_answers"] is False and item["ask_answers"] is True
    assert await run(db, outbox, days=1) == []  # still more than a week off
    await run(db, outbox, days=3)
    assert {mail["subject"].split(": ", 1)[1].split(",")[0] for mail in outbox} == {"Can you make it? Asked"}
    assert "Say whether you" in outbox[0]["html"]
    assert await run(db, outbox, days=3, hours=1) == []
    # Whoever can't come gets no reminder. Everybody else does.
    await say(client, team, users["member"], item, "no")
    await day_before(db, outbox, item)
    assert outbox and member not in {mail["to"] for mail in outbox}


async def test_a_repeating_one_asks_each_time(client, db, owner):
    team, _, _ = await county(client, db, owner)
    item = await plan(client, team, owner, ask_answers=True, repeat="weekly")
    await say(client, team, owner, item, "going")
    await let_pass(db, item)
    following = (await coming(client, team, owner))[-1]
    assert following["id"] != item["id"] and following["ask_answers"] and following["answers"]["going"] == 0


async def test_a_move_asks_those_who_answered_again(client, db, owner, outbox):  # noqa: F811
    team, _, users = await county(client, db, owner)
    item = await plan(client, team, owner)
    await known(db, item)
    await say(client, team, users["member"], item, "no")
    await change(client, team, owner, item, **soon(days=4))
    await run(db, outbox, minutes=11)
    assert {mail["subject"].split(": ", 1)[1].split(",")[0] for mail in outbox} == {"Moved: Monthly"}
    assert users["member"].email in {mail["to"] for mail in outbox} and "answer again" in outbox[0]["html"]
