"""Deployments by text and the replies (app/teams/callout_texts.py, routers/texting.py webhooks).

What must hold: nobody gets a text without an agreement that stands when it
leaves; one version never texts a phone twice; over a limit none go and the
sender is told; a text never holds the instructions; only Twilio can report or
reply; STOP ends every team's texts; a reply is an answer only when it can mean
one thing. Twilio is a fake here: no test sends anything.
"""
import asyncio
import base64
import hashlib
import hmac
from datetime import timedelta
from types import SimpleNamespace
from urllib.parse import urlencode

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import func, select, update

from app.config import settings
from app.models import (
    SupportSettings, Team, TeamCalloutAnswer, TeamHistory, TeamMembership, TextConsent, TextMessage, TextNumber,
    TextReply, User,
)
from app.services import texting as X
from app.teams import callout_texts as T
from app.teams import texting as TX
from app.teams.planned_emails import PlannedEmailService
from app.teams.retention import apply_retention
from app.teams.service import create_team
from tests.conftest import auth_headers
from tests.test_teams_callouts import ASK, content, later, w  # noqa: F401 (w is a fixture)
from tests.test_teams_tag_boards import setting
from tests.test_teams_texting import FULL, Twilio, site

pytestmark = pytest.mark.asyncio
PHONES = {"member": "+12075550171", "teammate": "+12075550172", "team_admin": "+12075550173"}
HERE = "https://ectlogger.example.com"


@pytest_asyncio.fixture
async def t(w, monkeypatch):  # noqa: F811
    """Texting on, with three people signed up: the callout World plus the fake Twilio."""
    fake = Twilio()
    fake.count = 0

    async def post(url, data, auth):
        fake.count += 1
        if not isinstance(fake.answer, Exception) and "sid" in fake.answer[1]:
            fake.answer = (201, {**fake.answer[1], "sid": f"SM{fake.count:032d}"})
        return await fake.post(url, data, auth)

    async def no_mail(*_, **__):
        return True
    monkeypatch.setattr(X, "_post", post)
    monkeypatch.setattr(settings, "email_enabled", True)
    monkeypatch.setattr(settings, "frontend_url", HERE)
    monkeypatch.setattr("app.email.team_callout.send_email", no_mail)

    async def in_turn(*senders):  # the tests' sessions share one connection, so theirs can't overlap
        for sender in senders:
            await sender
    monkeypatch.setattr(T, "_side_by_side", in_turn)
    await site(w.db)
    await w.db.execute(update(Team).where(Team.id == w.team.id).values(texting_enabled=True))
    for who in PHONES:
        await sign_up(w, who)
    w.twilio = fake
    return w


async def sign_up(w, who, phone=None, team_id=None):  # noqa: F811
    phone, user_id = phone or PHONES[who], w.users[who].id
    key = X.number_key(phone)
    if await w.db.scalar(select(TextNumber.id).where(TextNumber.user_id == user_id)) is None:
        w.db.add(TextNumber(user_id=user_id, number=phone, number_key=key, confirmed_at=X.now(), created_at=X.now(), code_tries=0))
    w.db.add(TextConsent(user_id=user_id, team_id=team_id or w.team.id, number_key=key, notice_version="1",
                         notice_text="words", agreed_at=X.now()))
    await w.db.commit()


def to(t):
    """Who was texted since last time, by name."""
    names = {number: who for who, number in PHONES.items()}
    found = [names.get(sent["To"], sent["To"]) for sent in t.twilio.sent]
    t.twilio.sent.clear()
    return sorted(found)


async def rows(t, **where):
    return (await t.db.execute(select(TextMessage.status, TextMessage.reason).filter_by(**where)
                               .order_by(TextMessage.id))).all()


async def hook(t, path, fields, *, token=FULL["auth_token"], query="", base=HERE, signature=None):
    """Post as Twilio does, signed its way."""
    fields = {"AccountSid": FULL["account_sid"], **fields}
    signed = base + path + query + "".join(name + fields[name] for name in sorted(fields))
    made = base64.b64encode(hmac.new(token.encode(), signed.encode(), hashlib.sha1).digest()).decode()
    return await t.client.post(path + query, content=urlencode(fields), headers={
        "Content-Type": "application/x-www-form-urlencoded", "X-Twilio-Signature": signature or made})


async def reply(t, who, body, sid=None, status=200, **extra):
    reply.count = getattr(reply, "count", 0) + 1
    answer = await hook(t, X.REPLY_PATH, {"MessageSid": sid or f"MM{reply.count:032d}", "To": FULL["from_number"],
                                          "From": PHONES.get(who, who), "Body": body, **extra})
    assert answer.status_code == status, answer.text
    assert status != 200 or (answer.text == "<Response/>" and answer.headers["content-type"].startswith("text/xml"))
    return answer


async def report(t, message_id, sid, status, code=None):
    fields = {"MessageSid": sid, "MessageStatus": status, **({"ErrorCode": str(code)} if code else {})}
    return await hook(t, X.STATUS_PATH, fields, query=f"?m={message_id}")


# ========== WHO GETS ONE ==========

async def test_only_when_asked_and_only_those_who_agreed(t):
    await t.open()
    assert to(t) == []  # off unless the box is ticked
    callout = await t.open(also_text=True)
    assert to(t) == ["member", "team_admin", "teammate"]
    body = await t.read(callout)
    member, paper = t.person(body, "member"), t.person(body, "paper")
    assert member["text"]["status"] == "sending" and paper["text"] is None
    # Told is not reached, and not an answer.
    assert member["attempts"] == member["answers"] == [] and member["to_call"] == "no_answer"
    assert "\"text\": {" not in str(await t.read(callout, "member"))
    logged = (await t.db.scalars(select(TeamHistory.details).where(TeamHistory.action == "callout.texted"))).all()
    assert len(logged) == 1 and "555" not in logged[0] and '"people": 3' in logged[0]


async def test_the_words(t):
    callout = await t.open("member", also_text=True, exercise=True, title="Storm \u201cstandby\u201d \u2014 east", answer_by=later(days=2))
    sent = t.twilio.sent[0]
    body = sent["Body"]
    assert body.startswith(f"ECTLogger, {t.team.name}: EXERCISE. Standby: Storm \"standby\" - east. Answer by ")
    assert f"{HERE}/teams/{t.team.id}/deployments/{callout['id']}" in body and body.endswith("Reply STOP to opt out.")
    assert ASK not in body and "Reply 1 if available, 2 if not, 3 to ask your team for a call." in body
    assert X.segments(body) == 2  # plain letters, not 70 to a segment
    assert sent["StatusCallback"].startswith(f"{HERE}{X.STATUS_PATH}?m=") and sent["ValidityPeriod"] == "3600"


async def test_the_preview_says_whether_the_site_takes_donations(t, db):
    ask = {"title": "Storm standby", "stage": "standby", "audience": {"kind": "team"}}
    assert (await t.call("POST", "/text-preview", ask))["support_open"] is False
    db.add(SupportSettings(id=1, kofi_name="example_ect"))
    await db.commit()
    assert (await t.call("POST", "/text-preview", ask))["support_open"] is True


async def test_the_preview_is_what_goes(t):
    ask = {"title": "Storm standby", "stage": "standby", "exercise": True, "answer_by": later(hours=1),
           "audience": {"kind": "team"}}
    shown = await t.call("POST", "/text-preview", ask)
    assert shown["count"] == 3 and shown["left"] == 200 and shown["segments"] == 2
    assert shown["cost"] == round(3 * (2 + 1) * X.SEGMENT_COST, 2)  # and one to say each answer was heard
    why = {p["membership_id"]: p["reason"] for p in shown["without"]}
    assert why[t.ids["paper"]] == "no_account" and why[t.ids["unit_in"]] == "not_signed_up"
    assert "555" not in str(shown) and t.twilio.sent == [] and await rows(t) == []
    callout = await t.open(also_text=True, exercise=True, answer_by=ask["answer_by"])
    assert t.twilio.sent[0]["Body"] == shown["body"].replace("deployments/...", f"deployments/{callout['id']}")
    # For one already open: its own people, and its own exercise label whatever is sent.
    again = await t.call("POST", "/text-preview", {"title": "Storm standby", "stage": "standby", "callout_id": callout["id"],
                                                   "answer_by": ask["answer_by"]})
    assert again["body"] == t.twilio.sent[0]["Body"] and again["count"] == 3


@pytest.mark.parametrize("user,audience,status", [
    ("member", "team", 403), ("stranger", "team", 403), ("guest", "team", 403), ("section_lead", "team", 403),
    ("unit_in", "team", 403), ("unit_out", "member", 403), ("unit_in", "member", 200), ("roster_mgr", "team", 200)])
async def test_who_may_preview_and_send(t, user, audience, status):
    chosen = {"kind": "team"} if audience == "team" else {"kind": "people", "membership_ids": [t.ids["member"]]}
    await t.call("POST", "/text-preview", {"title": "Storm", "stage": "standby", "audience": chosen}, user, status)
    await t.call("POST", "", {"title": "Storm", "stage": "standby", "instructions": ASK, "exercise": False,
                              "audience": chosen, "also_text": True}, user, 201 if status == 200 else status)
    assert bool(to(t)) == (status == 200)


async def test_a_unit_manager_cannot_preview_someone_elses(t):
    callout = await t.open("member")
    ask = {"title": "Storm", "stage": "closed", "callout_id": callout["id"]}
    await t.call("POST", "/text-preview", ask, "unit_out", 403)
    await t.call("POST", "/text-preview", ask, "unit_in", 200)


@pytest.mark.parametrize("off", ["team", "site", "server"])
async def test_texting_off_saves_nothing(t, monkeypatch, off):
    if off == "team":
        await t.db.execute(update(Team).where(Team.id == t.team.id).values(texting_enabled=False))
        await t.db.commit()
    elif off == "site":
        await site(t.db, "signup")
    else:
        monkeypatch.setattr(settings, "email_enabled", False)
    assert (await t.call("GET", "/options"))["may_text"] is False
    await t.open("member", also_text=True, status=409)
    assert (await t.call("GET"))["callouts"] == [] and await rows(t) == []
    assert (await t.open("member"))["actions"]["text"] is False


async def test_one_phone_one_text_whoever_shares_it(t):
    key = X.number_key(PHONES["member"])
    for model in (TextNumber, TextConsent):
        await t.db.execute(update(model).where(model.user_id == t.users["teammate"].id).values(number_key=key))
    await t.db.execute(update(TextNumber).where(TextNumber.user_id == t.users["teammate"].id).values(number=PHONES["member"]))
    await t.db.commit()
    shown = await t.call("POST", "/text-preview", {"title": "Storm", "stage": "standby", "audience": {"kind": "team"}})
    assert shown["count"] == 2 and "same_phone" in {p["reason"] for p in shown["without"]}
    callout = await t.open(also_text=True)
    assert to(t) == ["member", "team_admin"]
    # Either of them may have typed it, so it is nobody's answer.
    await reply(t, "member", "1")
    body = await t.read(callout)
    assert body["counts"]["available"] == 0 and "More than one member uses this phone" in t.twilio.sent[0]["Body"]


# ========== LIMITS ==========

@pytest.mark.parametrize("which", ["team", "site"])
async def test_over_a_limit_none_go_and_the_sender_is_told(t, which):
    if which == "team":
        await t.db.execute(update(Team).where(Team.id == t.team.id).values(texting_limit=2))
        await t.db.commit()
    else:
        await site(t.db, monthly_limit=2)
    answer = await t.client.post(f"/api/teams/{t.team.id}/callouts", headers=auth_headers(t.users["team_admin"]), json={
        "title": "Storm", "stage": "standby", "instructions": ASK, "exercise": False, "audience": {"kind": "team"},
        "also_text": True})
    assert answer.status_code == 409 and "needs 3 texts, and 2 are left" in answer.json()["detail"]
    assert to(t) == [] and (await t.call("GET"))["callouts"] == []
    await t.open("member", "teammate", also_text=True)
    assert to(t) == ["member", "teammate"]


async def test_codes_cannot_use_up_a_deployments_texts(t):
    await site(t.db, monthly_limit=10)
    number = await TX.own_number(t.db, t.users["member"].id)
    row = await X.load_settings(t.db)
    taken = 0
    while await TX.reserve(t.db, row, "code", t.team.id, number):
        taken += 1
    await t.db.commit()
    assert taken == 8
    await t.open("member", "teammate", also_text=True)
    assert to(t) == ["member", "teammate"]


async def test_a_text_that_never_went_is_not_counted(t):
    t.twilio.answer = (400, {"code": 21211})
    callout = await t.open("member", also_text=True)
    assert t.person(await t.read(callout), "member")["text"]["status"] == "failed"
    assert await X.texts_this_month(t.db) == 0


# ========== VERSIONS ==========

async def test_each_version_texts_a_phone_once(t):
    callout = await t.open("member", also_text=True)
    assert to(t) == ["member"]
    # Saying the same again makes no version and texts nobody, so the sender isn't left thinking it did.
    refused = await t.client.post(f"/api/teams/{t.team.id}/callouts/{callout['id']}/revisions", headers=auth_headers(
        t.users["team_admin"]), json={**content(), "version": callout["version"], "also_text": True})
    assert refused.status_code == 409 and "already tried" in refused.json()["detail"] and to(t) == []
    same = await t.read(callout)
    assert same["revision"]["number"] == 1
    added = await t.call("POST", f"/{callout['id']}/people", {"version": same["version"], "also_text": True,
                                                              "membership_ids": [t.ids["teammate"]]})
    assert to(t) == ["teammate"]
    changed = await t.revise(added, stage="activated", also_text=True)
    assert to(t) == ["member", "teammate"] and changed["revision"]["number"] == 2
    await t.revise(changed, stage="activated", title="Coastal storm")
    assert to(t) == []


async def test_someone_added_who_shares_a_phone_already_texted(t):
    callout = await t.open("member", also_text=True)
    for model in (TextNumber, TextConsent):
        await t.db.execute(update(model).where(model.user_id == t.users["teammate"].id).values(number_key=X.number_key(PHONES["member"])))
    await t.db.commit()
    ask = {"title": "Storm standby", "stage": "standby", "callout_id": callout["id"],
           "audience": {"kind": "people", "membership_ids": [t.ids["teammate"]]}}
    shown = await t.call("POST", "/text-preview", {**ask, "adding": True})
    assert shown["count"] == 0 and [p["reason"] for p in shown["without"]] == ["same_phone"]
    # A new version goes to that phone again.
    assert (await t.call("POST", "/text-preview", ask))["count"] == 1


async def test_ticking_the_box_later_texts_the_version_in_force(t):
    callout = await t.open("member")
    assert to(t) == []
    await t.revise(callout, also_text=True)
    assert to(t) == ["member"]


async def test_closing_texts_only_those_who_were_texted(t):
    callout = await t.open("member", also_text=True)
    added = await t.call("POST", f"/{callout['id']}/people", {"version": callout["version"], "membership_ids": [t.ids["teammate"]]})
    to(t)
    shown = await t.call("POST", "/text-preview", {"title": "Storm standby", "stage": "closed", "callout_id": callout["id"]})
    assert shown["count"] == 1 and "Closed: Storm standby. Nothing more is asked of you." in shown["body"]
    assert "Reply 1" not in shown["body"]
    await t.revise(added, stage="closed", also_text=True)
    assert t.twilio.sent[0]["Body"] == shown["body"] and to(t) == ["member"]


# ========== TEXTS NEVER HOLD UP THE EMAILS ==========

async def test_emails_go_while_twilio_hangs(monkeypatch):
    emailed = asyncio.Event()

    async def texts(*_):
        await asyncio.wait_for(emailed.wait(), 5)

    async def emails(*_):
        emailed.set()
    monkeypatch.setattr(T, "_send_later", texts)
    monkeypatch.setattr(T.callout_emails, "_send_later", emails)
    await T._send_both(None, 1)


async def test_the_five_minute_job_emails_while_twilio_hangs(monkeypatch):
    emailed, service = asyncio.Event(), PlannedEmailService()

    async def texts(_):
        await asyncio.Event().wait()

    async def emails(_):
        emailed.set()
    monkeypatch.setattr(service, "INTERVAL_SECONDS", 0)
    monkeypatch.setattr(service, "_send_texts", texts)
    monkeypatch.setattr(service, "_send_emails", emails)
    await service.start()
    await asyncio.wait_for(emailed.wait(), 5)
    await service.stop()
    assert service._tasks == []


# ========== ASKED AGAIN AS IT LEAVES ==========

@pytest_asyncio.fixture
async def held(t, monkeypatch):
    """A callout whose texts are still waiting, as after a restart."""
    monkeypatch.setattr("app.routers.teams_callouts.T.schedule_callout_texts", lambda *_, **__: None)
    t.callout = await t.open("member", also_text=True)
    assert await rows(t) == [("waiting", None)] and t.twilio.sent == []
    return t


async def test_the_five_minute_job_sends_what_was_left(held):
    assert await T.send_waiting_texts(held.db) == 1 and to(held) == ["member"]
    assert await T.send_waiting_texts(held.db) == 0 and to(held) == []


@pytest.mark.parametrize("change,why", [
    ("withdrew", "signed_off"), ("left", "signed_off"), ("new number", "signed_off"), ("team off", "off"),
    ("site off", "off"), ("archived", "off"), ("replaced", "replaced"), ("late", "late")])
async def test_it_is_checked_again_as_it_leaves(held, change, why):
    t, member = held, held.users["member"].id
    if change == "withdrew":
        await t.db.execute(update(TextConsent).where(TextConsent.user_id == member).values(withdrawn_at=X.now()))
    elif change == "left":
        await t.leave("member")
    elif change == "new number":
        for model in (TextNumber, TextConsent):
            await t.db.execute(update(model).where(model.user_id == member).values(number_key=X.number_key("+12075550199")))
    elif change == "team off":
        await t.db.execute(update(Team).where(Team.id == t.team.id).values(texting_enabled=False))
    elif change == "archived":
        await t.db.execute(update(Team).where(Team.id == t.team.id).values(archived_at=X.now()))
    elif change == "site off":
        await site(t.db, "signup")
    elif change == "replaced":
        await t.revise(t.callout, title="Another title")
    else:
        await t.db.execute(update(TextMessage).values(created_at=X.now() - T.FRESH - timedelta(minutes=1)))
    await t.db.commit()
    assert await T.send_waiting_texts(t.db) == 0
    assert to(t) == [] and await rows(t) == [("skipped", why)] and await X.texts_this_month(t.db) == 0


async def test_no_answer_from_twilio_is_unknown_and_never_repeated(t):
    t.twilio.answer = httpx.ReadTimeout("slow")
    callout = await t.open("member", also_text=True)
    assert t.person(await t.read(callout), "member")["text"]["status"] == "unknown" and to(t) == ["member"]
    assert await T.send_waiting_texts(t.db) == 0 and to(t) == []
    await t.db.refresh(t.team)
    for user in t.users.values():
        await t.db.refresh(user)
    # Its report still finds it, by our own id.
    message_id = await t.db.scalar(select(TextMessage.id))
    assert (await report(t, message_id, "SM" + "7" * 32, "delivered")).status_code == 200
    assert t.person(await t.read(callout), "member")["text"]["status"] == "delivered"


# ========== REPORTS ==========

async def test_reports_only_move_a_text_forward(t):
    callout = await t.open("member", also_text=True)
    message_id, sid = (await t.db.execute(select(TextMessage.id, TextMessage.provider_sid))).one()

    async def now_reads():
        return t.person(await t.read(callout), "member")["text"]["status"]
    for status, shown in (("sent", "sent"), ("queued", "sent"), ("delivered", "delivered"), ("sent", "delivered"),
                          ("failed", "delivered"), ("nonsense", "delivered")):
        await report(t, message_id, sid, status)
        assert await now_reads() == shown
    # A report naming another message changes nothing.
    second = await t.open("teammate", also_text=True)
    other = await t.db.scalar(select(TextMessage.id).where(TextMessage.callout_id == second["id"]))
    await report(t, other, sid, "delivered")
    assert t.person(await t.read(second), "teammate")["text"]["status"] == "sending"
    assert (await t.read(callout))["counts"]["reached"] == 0


async def test_a_report_that_beats_our_own_answer_stands(t):
    message = TextMessage(purpose="deployment", number_key="k", status="sending", created_at=X.now())
    t.db.add(message)
    await t.db.commit()
    message_id = message.id
    await report(t, message_id, "SM" + "8" * 32, "delivered")
    await X.finish(t.db, message_id, X.Sent("queued", "SM" + "8" * 32, None, 2))
    assert (await t.db.execute(select(TextMessage.status, TextMessage.segments))).one() == ("delivered", 2)


@pytest.mark.parametrize("path", [X.REPLY_PATH, X.STATUS_PATH])
@pytest.mark.parametrize("wrong", ["token", "signature", "address", "account", "none", "not set up"])
async def test_only_twilio_is_heard(t, path, wrong):
    fields = {"MessageSid": "SM" + "9" * 32, "MessageStatus": "delivered", "To": FULL["from_number"],
              "From": PHONES["member"], "Body": "STOP"}
    query = "?m=1" if path == X.STATUS_PATH else ""
    extra = {"token": dict(token="guess"), "signature": dict(signature="AAAA"), "address": dict(base="https://elsewhere.example.com"),
             "none": dict(signature=" ")}.get(wrong, {})
    if wrong == "account":
        fields["AccountSid"] = "AC" + "f" * 32
    if wrong == "not set up":
        await site(t.db, "off", auth_token=None)
        extra = dict(token="")
    assert (await hook(t, path, fields, query=query, **extra)).status_code == 403
    assert await t.db.scalar(select(func.count(TextConsent.id)).where(TextConsent.withdrawn_at.is_not(None))) == 0


async def test_the_signature_matches_twilios_own_checker():
    """Twilio's documented scheme, worked by hand from its library's source; with and without the port."""
    fields = [("To", "+18005551212"), ("Digits", "1234"), ("From", "+14158675310"), ("Caller", "+14158675310"), ("CallSid", "CA1")]
    said = "CallSidCA1Caller+14158675310Digits1234From+14158675310To+18005551212"
    for signed in ("https://a.example.com/x?foo=1&bar=2", "https://a.example.com:443/x?foo=1&bar=2"):
        made = base64.b64encode(hmac.new(b"12345", (signed + said).encode(), hashlib.sha1).digest()).decode()
        assert X.signed_by_twilio("12345", "https://a.example.com/x?foo=1&bar=2", fields, made)
        assert not X.signed_by_twilio("12345", "https://a.example.com/x?foo=1&bar=3", fields, made)
        assert not X.signed_by_twilio("12345", "https://a.example.com/x?foo=1&bar=2", fields[1:], made)
    assert not X.signed_by_twilio(None, "https://a.example.com/x", fields, made)


# ========== REPLIES ==========

@pytest.mark.parametrize("said,answer", [("1", "available"), (" 1. ", "available"), ("Yes", "available"),
                                         ("2", "unavailable"), ("no", "unavailable"), ("3", "needs_call"), ("Call me!", "needs_call")])
async def test_a_plain_reply_is_an_answer(t, said, answer):
    callout = await t.open("member", "teammate", also_text=True)
    to(t)
    await reply(t, "member", said)
    body = await t.read(callout)
    found = t.person(body, "member")["answers"]
    assert [(a["answer"], a["channel"], a["revision"], a["recorded_by"]) for a in found] == [(answer, "text", 1, None)]
    assert t.person(body, "teammate")["answers"] == [] and body["counts"]["reached"] == 0
    # They are told it was heard, in one segment, and not again for the same answer.
    told = {"available": "You're marked available: Storm standby.", "unavailable": "You're marked unavailable: Storm standby.",
            "needs_call": "Your team can see that you want a call: Storm standby."}[answer]
    back = t.twilio.sent[0]["Body"]
    assert f"Got it. {told} To change your answer, reply 1, 2 or 3." in back and X.segments(back) == 1 and to(t) == ["member"]
    await reply(t, "member", said)
    assert to(t) == []
    assert (await t.read(callout, "member"))["my_answers"][0]["channel"] == "text"


async def test_yes_is_an_answer_even_when_twilio_marks_it_as_start(t):
    callout = await t.open("member", also_text=True)
    await reply(t, "member", "START", OptOutType="START")
    assert t.person(await t.read(callout), "member")["answers"] == []
    await reply(t, "member", "YES", OptOutType="START")
    assert t.person(await t.read(callout), "member")["answers"][0]["answer"] == "available"


async def test_the_same_reply_twice_counts_once(t):
    await t.open("member", also_text=True)
    for _ in range(2):
        await reply(t, "member", "1", sid="MM" + "5" * 32)
    assert await t.db.scalar(select(func.count(TeamCalloutAnswer.id))) == 1


async def test_a_reply_answers_the_version_that_was_texted(t):
    callout = await t.open("member", also_text=True)
    await t.revise(callout, stage="activated", instructions="Go to the EOC")
    await reply(t, "member", "1")
    member = t.person(await t.read(callout), "member")
    assert member["answers"][0]["revision"] == 1 and member["to_call"] == "earlier"
    assert "has changed since that text. Answer the new version here: https://" in t.twilio.sent[-1]["Body"]


async def test_a_changed_answer_is_acknowledged_until_the_days_limit(t):
    callout = await t.open("member", also_text=True)
    to(t)
    for said in ["1", "2"] * T.HEARD_A_DAY:
        await reply(t, "member", said)
    assert to(t) == ["member"] * T.HEARD_A_DAY
    assert t.person(await t.read(callout), "member")["answers"][0]["answer"] == "unavailable"


def test_a_long_title_is_left_out_of_the_acknowledgement():
    team = SimpleNamespace(id=1, name="Example County ARES")
    said = T.got_it(team, 1, "A very long title about a coastal storm " * 3, "available", changed=False)
    assert "coastal" not in said and X.segments(said) == 1


@pytest.mark.parametrize("said", ["yes but not till 8", "12", "who is this", "1 2", "", "\U0001f44d"])
async def test_anything_else_is_kept_for_the_team_and_is_no_answer(t, said):
    callout = await t.open("member", also_text=True)
    to(t)
    await reply(t, "member", said)
    body = await t.read(callout)
    member = t.person(body, "member")
    assert member["answers"] == [] and member["to_call"] == "no_answer"
    assert [r["note"] for r in member["replies"]] == [said or None]
    assert "wasn't recorded as an answer" in t.twilio.sent[0]["Body"]
    assert t.twilio.sent[0]["Body"].endswith("Reply STOP to opt out.") and to(t) == ["member"]
    # Once a day, so two machines can't talk to each other all night.
    await reply(t, "member", "still not an answer")
    assert to(t) == []
    # A unit manager elsewhere sees that they replied, never the words.
    assert [r["note"] for r in t.person(await t.read(callout, "unit_out"), "member")["replies"]] == [None, None]
    stored = (await t.db.execute(select(TextReply.__table__.c.note).limit(1))).scalar()
    assert not said or stored != None  # noqa: E711


async def test_two_open_ones_make_a_reply_ambiguous(t):
    first, second = await t.open("member", also_text=True), await t.open("member", also_text=True)
    to(t)
    await reply(t, "member", "1")
    for callout in (first, second):
        member = t.person(await t.read(callout), "member")
        assert member["answers"] == member["replies"] == []
    assert "More than one deployment" in t.twilio.sent[0]["Body"]
    await t.revise(first, stage="closed")
    await settled(t, second, "delivered")
    await reply(t, "member", "1")
    assert t.person(await t.read(second), "member")["answers"][0]["answer"] == "available"


@pytest.mark.parametrize("how", ["closed", "left", "taken off", "never texted", "stranger", "withdrew"])
async def test_a_reply_about_nothing_open_changes_nothing(t, how):
    callout = await t.open("member", "teammate", also_text=how != "never texted")
    if how == "closed":
        await t.revise(callout, stage="closed")
    elif how == "left":
        await t.leave("member")
    elif how == "taken off":
        await t.revise(callout, audience={"kind": "people", "membership_ids": [t.ids["teammate"]]})
    elif how == "withdrew":
        await t.db.execute(update(TextConsent).where(TextConsent.user_id == t.users["member"].id).values(withdrawn_at=X.now()))
        await t.db.commit()
    to(t)
    await reply(t, "+12075550188" if how == "stranger" else "member", "1")
    assert await t.db.scalar(select(func.count(TeamCalloutAnswer.id))) == 0 and to(t) == []


async def test_a_reply_kept_from_before_answers_nothing_when_it_comes_again(t):
    await reply(t, "member", "1", sid="MM" + "6" * 32)
    callout = await t.open("member", also_text=True)
    await reply(t, "member", "1", sid="MM" + "6" * 32)
    assert t.person(await t.read(callout), "member")["answers"] == []
    assert (await t.db.execute(select(TextReply.meaning, TextReply.note))).all() == [("none", None)]


@pytest.mark.parametrize("how", ["closed", "closed by text", "taken off", "still on its way"])
async def test_a_late_reply_about_one_deployment_never_answers_another(t, how):
    """The drill was the last text on the phone. A "1" is about it, or may be."""
    real = await t.open("member", also_text=True, title="Coastal flood")
    drill = await t.open("member", "teammate", also_text=True, title="Drill", exercise=True)
    if how == "still on its way":  # the real one's text got there; the drill's may have
        await settled(t, real, "delivered")
    if how == "taken off":
        await t.revise(drill, title="Drill", audience={"kind": "people", "membership_ids": [t.ids["teammate"]]})
    else:
        await t.revise(drill, title="Drill", stage="closed", also_text=how == "closed by text")
    to(t)
    for said in ("1", "on my way"):
        await reply(t, "member", said)
    member = t.person(await t.read(real), "member")
    assert member["answers"] == member["replies"] == [] and member["to_call"] == "no_answer"
    body = t.twilio.sent[0]["Body"]
    assert "may have been about another deployment" in body and body.count(f"/deployments/{real['id']} ") == 1
    assert to(t) == ["member"]
    # The next text is about the real one, so the next reply is too.
    await t.revise(real, title="Coastal flood", stage="activated", also_text=True)
    await settled(t, real, "delivered")
    await reply(t, "member", "1")
    assert [a["revision"] for a in t.person(await t.read(real), "member")["answers"]] == [2]


async def settled(t, callout, status):
    """Twilio's word on the last text about this one."""
    last = await t.db.scalar(select(func.max(TextMessage.id)).where(TextMessage.callout_id == callout["id"]))
    await t.db.execute(update(TextMessage).where(TextMessage.id == last).values(status=status))
    await t.db.commit()


@pytest.mark.parametrize("first,second,version", [
    ("delivered", "undelivered", 1), ("delivered", "canceled", 1), ("delivered", "queued", 1), ("sent", "unknown", 1),
    ("delivered", "sent", 2), ("queued", "delivered", 2), ("queued", "queued", 1), ("undelivered", "queued", 2)])
async def test_a_reply_answers_the_newest_version_that_got_there(t, first, second, version):
    callout = await t.open("member", also_text=True)
    await settled(t, callout, first)
    await t.revise(callout, stage="activated", instructions="Go to the EOC", also_text=True)
    await settled(t, callout, second)
    await reply(t, "member", "1")
    member = t.person(await t.read(callout), "member")
    assert member["answers"][0]["revision"] == version and member["to_call"] == ("earlier" if version == 1 else None)


async def test_an_answer_counts_after_texting_is_turned_off(t):
    callout = await t.open("member", also_text=True)
    await t.db.execute(update(Team).where(Team.id == t.team.id).values(texting_enabled=False))
    await t.db.commit()
    await reply(t, "member", "1")
    assert t.person(await t.read(callout), "member")["answers"][0]["answer"] == "available"


async def test_someone_who_only_typed_your_number_changes_nothing(t):
    """An account that entered this phone but never confirmed it."""
    stranger = t.users["stranger"].id
    t.db.add(TextNumber(user_id=stranger, number=PHONES["member"], number_key=X.number_key(PHONES["member"]),
                        created_at=X.now(), code_tries=0))
    await t.db.commit()
    callout = await t.open("member", also_text=True)
    await reply(t, "member", "1")
    assert t.person(await t.read(callout), "member")["answers"][0]["answer"] == "available"


# ========== STOP ==========

@pytest.mark.parametrize("said", ["STOP", "stop.", "Unsubscribe", "END", "cancel", "opt-out", "Stop texting me", "Please stop", "Please stop texting me", "No more texts!", "anything"])
async def test_stop_ends_every_teams_texts(t, said):
    other = await create_team(t.db, name="Another team", creator=t.users["team_admin"])
    other.texting_enabled, other_id = True, other.id
    await t.db.commit()
    await sign_up(t, "member", team_id=other_id)
    await t.open("member", also_text=True)
    to(t)
    await reply(t, "member", said, **({"OptOutType": "STOP"} if said == "anything" else {}))
    left = (await t.db.execute(select(TextConsent.withdrawn_how).where(TextConsent.user_id == t.users["member"].id))).all()
    assert left == [("stop",), ("stop",)] and to(t) == []
    # YES is one of Twilio's own words for coming back. It is not an answer, and not an agreement.
    await reply(t, "member", "yes")
    assert await t.db.scalar(select(func.count(TeamCalloutAnswer.id))) == 0
    await t.open("member", also_text=True)
    assert to(t) == []
    # The number has to be confirmed again, and the teammate is untouched.
    assert await t.db.scalar(select(TextNumber.confirmed_at).where(TextNumber.user_id == t.users["member"].id)) is None
    await t.open("teammate", also_text=True)
    assert to(t) == ["teammate"]


@pytest.mark.parametrize("said", ["START", "unstop", "Start."])
async def test_start_brings_back_what_stop_ended(t, said):
    other = await create_team(t.db, name="Another team", creator=t.users["team_admin"])
    other.texting_enabled = True
    t.db.add(TeamMembership(team_id=other.id, user_id=t.users["member"].id, stage="active", created_at=X.now(), stage_changed_at=X.now()))
    await t.db.commit()
    await sign_up(t, "member", team_id=other.id)
    await reply(t, "member", "STOP")
    assert to(t) == []
    await reply(t, "member", said, OptOutType="START")
    body = t.twilio.sent[0]["Body"]
    assert "signed up again for texts from Another team, " in body and body.endswith("STOP to opt out.") and to(t) == ["member"]
    rows_ = (await t.db.execute(select(TextConsent.withdrawn_how, TextConsent.notice_text).where(
        TextConsent.user_id == t.users["member"].id).order_by(TextConsent.id))).all()
    assert rows_ == [("stop", "words")] * 2 + [(None, "words")] * 2  # the old record stays
    await t.open("member", also_text=True)
    assert to(t) == ["member"]
    # Again and again: it still works, and only the first is answered.
    await reply(t, "member", "STOP")
    await reply(t, "member", said)
    assert to(t) == []
    await t.open("member", also_text=True)
    assert to(t) == ["member"]


@pytest.mark.parametrize("how", ["stopped in the app", "left and came back", "banned", "team off", "site off", "new number",
                                 "never stopped"])
async def test_start_brings_back_nothing_else(t, how):
    member = t.users["member"].id
    if how == "stopped in the app":
        await t.db.execute(update(TextConsent).where(TextConsent.user_id == member).values(withdrawn_at=X.now(), withdrawn_how="member"))
        await t.db.commit()
    if how != "never stopped":
        await reply(t, "member", "STOP")
    if how == "left and came back":
        await TX.left_team(t.db, await t.db.get(TeamMembership, t.ids["member"]))
    elif how == "banned":
        await t.db.execute(update(User).where(User.id == member).values(is_active=False))
    elif how == "team off":
        await t.db.execute(update(Team).where(Team.id == t.team.id).values(texting_enabled=False))
    elif how == "site off":
        await site(t.db, "signup")
    elif how == "new number":
        await t.db.execute(update(TextNumber).where(TextNumber.user_id == member).values(number_key=X.number_key("+12075550199")))
    await t.db.commit()
    before = await t.db.scalar(select(func.count(TextConsent.id)))
    await reply(t, "member", "START", OptOutType="START")
    assert to(t) == [] and await t.db.scalar(select(func.count(TextConsent.id))) == before


async def test_start_gives_nothing_to_someone_who_only_typed_the_number(t):
    """They agreed with somebody else's number and never confirmed it. The holder's START isn't theirs."""
    stranger = t.users["unit_in"].id
    key = X.number_key(PHONES["member"])
    t.db.add(TextNumber(user_id=stranger, number=PHONES["member"], number_key=key, created_at=X.now(), code_tries=0))
    t.db.add(TextConsent(user_id=stranger, team_id=t.team.id, number_key=key, notice_version="1", notice_text="words", agreed_at=X.now()))
    await t.db.commit()
    await reply(t, "member", "STOP")
    await reply(t, "member", "START")
    standing = (await t.db.scalars(select(TextConsent.user_id).where(TextConsent.withdrawn_at.is_(None), TextConsent.number_key == key))).all()
    assert standing == [t.users["member"].id]
    assert await t.db.scalar(select(TextNumber.confirmed_at).where(TextNumber.user_id == stranger)) is None


@pytest.mark.parametrize("said", ["end of shift at 6", "cancel that, I can come", "please stop by my house first", "START", "help"])
async def test_not_every_message_with_the_word_is_stop(t, said):
    await t.open("member", also_text=True)
    await reply(t, "member", said)
    assert await t.db.scalar(select(func.count(TextConsent.id)).where(TextConsent.withdrawn_at.is_not(None))) == 0


async def test_stop_counts_on_a_number_the_site_used_before(t):
    await t.open("member", also_text=True)
    await site(t.db, from_number="+18335550111")
    await reply(t, "member", "1", status=403)
    await reply(t, "member", "STOP")
    assert await t.db.scalar(select(TextConsent.withdrawn_how).where(TextConsent.user_id == t.users["member"].id)) == "stop"


@pytest.mark.parametrize("when", ["at once", "in a report"])
async def test_twilio_saying_the_phone_stopped_ends_them_too(t, when):
    if when == "at once":
        t.twilio.answer = (400, {"code": X.OPTED_OUT})
    callout = await t.open("member", also_text=True)
    if when != "at once":
        message_id, sid = (await t.db.execute(select(TextMessage.id, TextMessage.provider_sid))).one()
        await report(t, message_id, sid, "undelivered", X.OPTED_OUT)
    text = t.person(await t.read(callout), "member")["text"]
    assert text["status"] == "failed" and text["stopped"]
    assert await t.db.scalar(select(TextConsent.withdrawn_how).where(TextConsent.user_id == t.users["member"].id)) == "stop"


async def test_a_blocked_welcome_ends_the_sign_up(t):
    """Their number was confirmed for another team, and our copy of their STOP never came."""
    member = t.users["member"].id
    await t.db.execute(update(TextConsent).where(TextConsent.user_id == member).values(withdrawn_at=X.now()))
    await t.db.commit()
    mine, who = f"/api/teams/{t.team.id}/texting/mine", auth_headers(t.users["member"])
    t.twilio.answer = (400, {"code": X.OPTED_OUT})
    version = (await t.client.get(mine, headers=who)).json()["notice_version"]
    now = await t.client.put(mine, headers=who, json={"agree": True, "number": PHONES["member"], "notice_version": version})
    assert now.status_code == 200 and now.json()["agreed_at"] is None and now.json()["confirmed"] is False


async def test_a_blocked_code_says_to_text_start_and_keeps_the_agreement(t):
    member = t.users["member"].id
    await t.db.execute(update(TextNumber).where(TextNumber.user_id == member).values(confirmed_at=None))
    await t.db.commit()
    mine = f"/api/teams/{t.team.id}/texting/mine"
    sent = await t.client.post(f"{mine}/code", headers=auth_headers(t.users["member"]))
    assert sent.status_code == 200 and sent.json()["text_start_to"] is None
    message_id, sid = (await t.db.execute(select(TextMessage.id, TextMessage.provider_sid))).one()
    await report(t, message_id, sid, "undelivered", X.OPTED_OUT)
    now = (await t.client.get(mine, headers=auth_headers(t.users["member"]))).json()
    assert now["text_start_to"] == FULL["from_number"] and now["agreed_at"]


# ========== KEPT, AND CLEARED ==========

async def test_what_a_reply_said_is_cleared_with_the_other_notes(t):
    callout = await t.open("member", also_text=True)
    await reply(t, "member", "my mother is ill")
    mine = (await t.client.get(f"/api/teams/{t.team.id}/me/export.json", headers=auth_headers(t.users["member"])))
    assert mine.status_code == 200 and "my mother is ill" in mine.text
    await t.revise(callout, stage="closed")
    await setting(t.client, t.team, t.users["team_admin"], "retention.tag_whereabouts_days", 30)
    await apply_retention(t.db, X.now() + timedelta(days=29))
    assert t.person(await t.read(callout), "member")["replies"][0]["note"] == "my mother is ill"
    await apply_retention(t.db, X.now() + timedelta(days=31))
    kept = t.person(await t.read(callout), "member")["replies"]
    assert len(kept) == 1 and kept[0]["note"] is None


def test_length():
    assert [X.segments("a" * n) for n in (160, 161, 306, 307)] == [1, 2, 2, 3]
    assert X.segments("[" * 80) == 1 and X.segments("[" * 81) == 2
    assert X.segments("\u4e2d" * 70) == 1 and X.segments("\u4e2d" * 71) == 2


def test_a_long_title_is_cut():
    team = SimpleNamespace(id=1, name="Example")
    body = T.words(team, 1, exercise=False, stage="standby", title="word " * 60, answer_by=None, zone="America/New_York", told_at=X.now())
    assert "..." in body and X.segments(body) <= 2
