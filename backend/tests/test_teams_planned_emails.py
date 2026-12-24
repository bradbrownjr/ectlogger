"""Emails about planned activities (app/teams/planned_emails.py; roadmap M1A-13).

Pinned:
- the reminder goes once, the day before, to linked teammates who take email
- a change people knew about is emailed once however many edits it took, and
  not at all when it was undone first
- a repeating activity on a team nobody opened still gets its reminder
- the link in the email turns off these emails and no others
Synthetic data only.
"""
import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import Team, TeamHistory, TeamMembership, TeamPlannedActivity, User
from app.teams.planned_emails import send_planned_emails
from tests.test_teams_planned import county, fields_of, let_pass, path_of, plan, soon
from tests.test_teams_tag_boards import request

pytestmark = pytest.mark.asyncio


@pytest.fixture
def outbox(monkeypatch):
    sent = []

    async def fake(to_email, subject, html_content, unsubscribe_token=None, unsubscribe_list=None, **_):
        sent.append(dict(to=to_email, subject=subject, html=html_content, token=unsubscribe_token, list=unsubscribe_list))
    monkeypatch.setattr("app.email.team_planned.send_email", fake)
    monkeypatch.setattr("app.config.settings.email_enabled", True)
    return sent


async def known(db, item):
    """As if it was planned days ago, so people have had time to read it."""
    row = await db.get(TeamPlannedActivity, item["id"], populate_existing=True)
    row.created_at -= timedelta(days=2)
    await db.commit()


async def run(db, outbox, **ahead):
    """What goes out when the job runs that far from now."""
    outbox.clear()
    await send_planned_emails(db, datetime.now(timezone.utc) + timedelta(**ahead))
    for row in list(db.identity_map.values()):
        if isinstance(row, (Team, User)):  # the test goes on using them after the job's rollback
            await db.refresh(row)
    return sorted({re.split(r"[:,] (?:now )?\w{3}, ", mail["subject"].split(": ", 1)[1])[0] for mail in outbox})


async def day_before(db, outbox, item):
    starts = datetime.fromisoformat(item["starts_at"])
    return await run(db, outbox, seconds=(starts - timedelta(hours=23) - datetime.now(timezone.utc)).total_seconds())


async def change(client, team, user, item, **fields):
    return await request(client, "PUT", path_of(team, item), user, fields_of(item, scope="one", **fields))


async def cancel(client, team, user, item, scope="one"):
    return await request(client, "POST", path_of(team, item) + "/cancel", user, {"version": item["version"], "scope": scope})


async def test_one_reminder_the_day_before(client, db, owner, outbox):
    team, _, _ = await county(client, db, owner)
    address, team_id = owner.email, team.id
    item = await plan(client, team, owner, name="Radio <night>", details="The key is under the mat")
    assert await run(db, outbox) == []  # three days off
    await day_before(db, outbox, item)
    linked = (await db.scalars(select(User.email).join(TeamMembership, TeamMembership.user_id == User.id).where(
        TeamMembership.team_id == team_id, TeamMembership.stage.in_(("trainee", "active", "reserve"))))).all()
    assert linked and sorted(mail["to"] for mail in outbox) == sorted(linked)
    mail = next(m for m in outbox if m["to"] == address)
    assert "Radio &lt;night&gt;" in mail["html"] and "7:00 PM to 9:00 PM, Eastern time" in mail["html"]
    assert "under the mat" not in mail["html"]
    assert mail["list"] == ("team_activities" if mail["token"] else None)
    assert await day_before(db, outbox, item) == []
    logged = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "team.planned_activity_emailed"))).all()
    assert len(logged) == 1 and "@" not in logged[0].details


@pytest.mark.parametrize("field, value", [
    ("notify_team_activities", False), ("email_notifications", False), ("is_active", False)])
async def test_whoever_turned_it_off_gets_none(client, db, owner, outbox, field, value):
    team, _, users = await county(client, db, owner)
    item = await plan(client, team, owner)
    member = users["member"]
    address = member.email
    setattr(await db.get(User, member.id, populate_existing=True), field, value)
    await db.commit()
    await day_before(db, outbox, item)
    assert outbox and address not in {mail["to"] for mail in outbox}


async def test_nothing_about_one_that_started_or_was_cancelled(client, db, owner, outbox):
    team, _, _ = await county(client, db, owner)
    started = await plan(client, team, owner)
    await request(client, "POST", path_of(team, started) + "/start", owner, {"seen_open_ids": []})
    fresh = await plan(client, team, owner, name="Typo")
    await cancel(client, team, owner, fresh)  # within the hour, before anyone was told
    assert await run(db, outbox, hours=1) == []
    assert await day_before(db, outbox, started) == []


async def test_several_edits_make_one_email(client, db, owner, outbox):
    team, _, _ = await county(client, db, owner)
    item = await plan(client, team, owner)
    await known(db, item)
    moved = await change(client, team, owner, item, **soon(days=5))
    assert await run(db, outbox, minutes=5) == []  # still being edited
    moved = await change(client, team, owner, moved, **soon(days=6))
    subjects = await run(db, outbox, minutes=15)
    assert subjects == ["Moved: Monthly"] and "It was" in outbox[0]["html"]
    was = datetime.fromisoformat(item["starts_at"])
    assert f"{was:%a, %b} {was.day}" in outbox[0]["html"]
    assert await run(db, outbox, minutes=30) == []
    assert await day_before(db, outbox, moved) == ["Monthly"]


async def test_undone_before_it_went_out(client, db, owner, outbox):
    team, _, _ = await county(client, db, owner)
    item = await plan(client, team, owner)
    await known(db, item)
    moved = await change(client, team, owner, item, **soon(days=5))
    back = await change(client, team, owner, moved, starts_at=item["starts_at"], ends_at=item["ends_at"])
    off = await cancel(client, team, owner, back)
    await request(client, "POST", path_of(team, item) + "/restore", owner, {"version": off["version"]})
    assert await run(db, outbox, minutes=15) == []


async def test_cancelled_then_back_on(client, db, owner, outbox):
    team, _, _ = await county(client, db, owner)
    item = await plan(client, team, owner)
    await known(db, item)
    off = await cancel(client, team, owner, item)
    assert await run(db, outbox, minutes=15) == ["Cancelled: Monthly"]
    assert await day_before(db, outbox, item) == []
    await request(client, "POST", path_of(team, item) + "/restore", owner, {"version": off["version"]})
    assert await run(db, outbox, minutes=15) == ["Back on: Monthly"]
    assert await day_before(db, outbox, item) == ["Monthly"]


async def test_a_new_place_is_said_only_after_the_reminder(client, db, owner, outbox):
    team, _, _ = await county(client, db, owner)
    item = await plan(client, team, owner)
    await known(db, item)
    item = await change(client, team, owner, item, place={"place_text": "Fire station"})
    assert await run(db, outbox, minutes=15) == []  # the reminder will say it
    assert await day_before(db, outbox, item) == ["Monthly"] and "Fire station" in outbox[0]["html"]
    await change(client, team, owner, item, place={"place_text": "Town hall"})
    assert await day_before(db, outbox, item) == ["New place: Monthly"] and "Town hall" in outbox[0]["html"]


async def test_a_repeating_one_on_a_team_nobody_opened(client, db, owner, outbox):
    team, _, _ = await county(client, db, owner)
    item = await plan(client, team, owner, repeat="weekly")
    await let_pass(db, item)
    await run(db, outbox)  # the job makes the next date
    rows = (await db.scalars(select(TeamPlannedActivity).order_by(TeamPlannedActivity.id)
                             .execution_options(populate_existing=True))).all()
    assert len(rows) == 2 and rows[1].starts_at > datetime.now(timezone.utc)
    assert await day_before(db, outbox, {"starts_at": rows[1].starts_at.isoformat()}) == ["Monthly"]


async def test_cancelling_all_says_so(client, db, owner, outbox):
    team, _, _ = await county(client, db, owner)
    item = await plan(client, team, owner, repeat="weekly")
    await known(db, item)
    await cancel(client, team, owner, item, "all")
    assert await run(db, outbox, minutes=15) == ["Cancelled: Monthly"]
    assert "so are the later dates" in outbox[0]["html"]


async def test_the_link_stops_these_and_no_others(client, db, owner, outbox):
    owner.unsubscribe_token = "example-token"
    await db.commit()
    for path, expected in (("unsubscribe", False), ("resubscribe", True)):
        call = client.get if path == "unsubscribe" else client.post
        response = await call(f"/api/auth/{path}?token=example-token&list=team_activities")
        assert response.status_code == 200, response.text
        user = await db.get(User, owner.id, populate_existing=True)
        assert (user.notify_team_activities, user.email_notifications) == (expected, True)
