"""Emails about a deployment (app/teams/callout_emails.py).

Pinned:
- it goes at once to the people on the deployment who have an account and take
  these emails, and to nobody else
- a change is emailed only when it asks for a new answer; closing is emailed to
  those who were told it was open
- being emailed is not being reached or answering: the call list doesn't change
- one is never sent twice, or hours late, and one that failed isn't marked sent
- the instructions are never in it
Synthetic data only.
"""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select, update

from app.email import team_callout
from app.models import TeamCalloutRecipient, TeamCalloutRevision, TeamHistory, User
from app.teams.callout_emails import send_callout_emails, send_waiting
from tests.conftest import auth_headers
from tests.test_teams_callouts import ASK, later, w  # noqa: F401 (w is a fixture)

pytestmark = pytest.mark.asyncio


@pytest.fixture
def outbox(monkeypatch):
    sent = []

    async def fake(to_email, subject, html_content, unsubscribe_token=None, unsubscribe_list=None, **_):
        if fake.broken:
            raise OSError("no route")
        sent.append(dict(to=to_email, subject=subject, html=html_content, token=unsubscribe_token, list=unsubscribe_list))
        return True
    fake.broken = False
    monkeypatch.setattr("app.email.team_callout.send_email", fake)
    monkeypatch.setattr("app.config.settings.email_enabled", True)
    sent_by.fake = fake
    return sent


def sent_by():
    return sent_by.fake


def taken(outbox):
    """Who was sent what since last time, by the subject's first words."""
    found = {mail["to"]: re.match(r"(?:EXERCISE: )?[^:]+: ([^:]+): ", mail["subject"])[1] for mail in outbox}
    assert len(found) == len(outbox)  # one each
    outbox.clear()
    return found


async def test_opening_one_emails_the_people_on_it(w, outbox):
    callout = await w.open("member", "paper", exercise=True, answer_by=later(hours=2))
    assert [mail["to"] for mail in outbox] == [w.users["member"].email]  # the paper record gets a call
    mail = outbox[0]
    assert mail["subject"].startswith("EXERCISE: ") and "Storm standby" in mail["subject"]
    assert "not a real emergency" in mail["html"] and "Answer by " in mail["html"] and ASK not in mail["html"]
    assert f"/teams/{w.team.id}/deployments/{callout['id']}" in mail["html"]
    assert mail["list"] == ("team_deployments" if mail["token"] else None)
    body = await w.read(callout)
    member, paper = w.person(body, "member"), w.person(body, "paper")
    assert member["emailed_at"] and paper["emailed_at"] is None
    # Told is not reached, and not an answer.
    assert member["attempts"] == [] and member["answers"] == [] and member["to_call"] == "no_answer"
    assert body["counts"]["reached"] == 0 and body["counts"]["no_answer"] == 2
    logged = (await w.db.scalars(select(TeamHistory).where(TeamHistory.action == "callout.emailed"))).all()
    assert len(logged) == 1 and "@" not in logged[0].details
    assert "emailed_at" not in str(await w.read(callout, "member"))


@pytest.mark.parametrize("field", ["notify_team_deployments", "email_notifications", "is_active"])
async def test_whoever_turned_them_off_gets_none(w, outbox, field):
    address = w.users["member"].email
    await w.db.execute(update(User).where(User.id == w.users["member"].id).values({field: False}))
    await w.db.commit()
    callout = await w.open()
    assert outbox and address not in taken(outbox)
    assert w.person(await w.read(callout), "member")["emailed_at"] is None


async def test_changes(w, outbox):
    member, teammate = w.users["member"].email, w.users["teammate"].email
    callout = await w.open("member")
    assert taken(outbox) == {member: "Deployment"}
    # A new title asks nothing new.
    callout = await w.revise(callout, title="Storm standby, day 2")
    assert taken(outbox) == {} and w.person(callout, "member")["emailed_at"]
    # Somebody added later is told once, and nobody else again.
    callout = await w.call("POST", f"/{callout['id']}/people", {"version": callout["version"], "membership_ids": [w.ids["teammate"]]})
    assert taken(outbox) == {teammate: "Deployment"}
    callout = await w.revise(callout, title="Storm standby, day 2", stage="activated")
    assert taken(outbox) == {member: "Deployment changed", teammate: "Deployment changed"}
    callout = await w.revise(callout, title="Storm standby, day 2", stage="closed")
    assert taken(outbox) == {member: "Deployment closed", teammate: "Deployment closed"}
    await w.revise(callout, stage="standby")  # reopened
    assert set(taken(outbox).values()) == {"Deployment changed"}


async def test_closing_is_news_only_to_those_who_were_told(w, outbox):
    sent_by().broken = True
    callout = await w.open("member")
    assert w.person(await w.read(callout), "member")["emailed_at"] is None  # it failed, and says so
    sent_by().broken = False
    await w.revise(callout, stage="closed")
    assert taken(outbox) == {}


async def test_a_restart_sends_once_and_never_late(w, outbox, monkeypatch):
    monkeypatch.setattr("app.config.settings.email_enabled", False)
    callout = await w.open("member")
    monkeypatch.setattr("app.config.settings.email_enabled", True)
    soon = datetime.now(timezone.utc)
    assert await send_waiting(w.db, soon + timedelta(hours=1)) == 0
    # The first try above went by marked: an hour-old deployment stays unsent for good.
    await w.db.execute(update(TeamCalloutRecipient).values(email_tried_at=None))
    await w.db.commit()
    assert await send_waiting(w.db, soon) == 1
    assert await send_waiting(w.db, soon) == 0 and await send_callout_emails(w.db, callout["id"], soon) == 0
    assert len(outbox) == 1


async def test_the_link_turns_off_these_and_no_others(w, outbox):
    user = await w.db.get(User, w.users["member"].id, populate_existing=True)
    user.unsubscribe_token = "synthetic-token"
    await w.db.commit()
    response = await w.client.get("/api/auth/unsubscribe?token=synthetic-token&list=team_deployments")
    assert response.status_code == 200, response.text
    await w.db.refresh(user)
    assert (user.notify_team_deployments, user.notify_team_activities, user.email_notifications) == (False, True, True)
    saved = await w.client.put("/api/users/me", json={"notify_team_deployments": True}, headers=auth_headers(user))
    assert saved.status_code == 200 and saved.json()["notify_team_deployments"] is True


async def test_the_words_match_the_page(w):
    text = (Path(__file__).parents[2] / "frontend/src/utils/callouts.ts").read_text()
    for key, (label, asks) in team_callout.STAGES.items():
        line = next(x for x in text.splitlines() if x.strip().startswith(f"{key}: {{ label:"))
        assert f"'{label}'" in line and asks in line
    assert team_callout.EXERCISE_TEXT in text


async def test_nobody_left_or_replaced_is_emailed(w, outbox):
    callout = await w.open("member", "teammate")
    outbox.clear()
    await w.leave("teammate")
    callout = await w.read(callout)
    await w.revise(callout, stage="activated")
    assert taken(outbox) == {w.users["member"].email: "Deployment changed"}
    # Only the version in force is ever sent.
    await w.db.execute(update(TeamCalloutRecipient).where(TeamCalloutRecipient.revision_id.in_(
        select(TeamCalloutRevision.id).where(TeamCalloutRevision.number == 1))).values(email_tried_at=None))
    await w.db.commit()
    assert await send_waiting(w.db) == 0
