"""Signing up for a team's texts (app/teams/texting.py, app/services/texting.py).

What must hold: only the member agrees, for themselves; nothing is sent while
the site or team has texting off; a code goes only to a number its owner agreed
to; the agreement ends with the number or the membership; the secrets never
come back. Twilio is a fake here: no test sends anything.

Synthetic data only: example.com addresses, 555-01xx numbers, fictional callsigns.
"""
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import delete, func, select, text, update

from app.config import settings
from app.models import (
    AuditEvent, Team, TeamHistory, TeamMemberProfile, TeamMembership, TextConsent, TextingSettings, TextMessage,
    TextNumber, User,
)
from app.services import texting as X
from app.services.account_merge import merge_accounts
from app.teams import texting as TX
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
CELL, OTHER_CELL = "+12075550123", "+12075550124"
FULL = dict(account_sid="AC" + "a" * 32, api_key_sid="SK" + "b" * 32, api_key_secret="key-secret",
            auth_token="auth-token", from_number="+18335550100", operator_name="Pat Example",
            support_email="help@example.com")


class Twilio:
    """Stands in for the network: keeps what was sent, answers as told."""
    def __init__(self):
        self.sent, self.answer = [], (201, {"sid": "SM" + "1" * 32, "status": "queued", "num_segments": "2"})

    async def post(self, url, data, auth):
        self.sent.append({"url": url, "auth": auth, **data})
        if isinstance(self.answer, Exception):
            raise self.answer
        return httpx.Response(self.answer[0], json=self.answer[1])

    @property
    def code(self):
        return self.sent[-1]["Body"].split(": ")[1][:6]


@pytest.fixture
def twilio(monkeypatch):
    fake = Twilio()
    monkeypatch.setattr(X, "_post", fake.post)
    monkeypatch.setattr(settings, "email_enabled", True)
    monkeypatch.setattr(TX, "CODE_GAP", timedelta(0))
    return fake


async def make_user(db, n, **values):
    user = User(email=f"txt{n}@example.com", callsign=f"KC1T{chr(65 + n)}X", name=f"Tester {n}", is_active=True, **values)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def join(db, team, user, stage="active", cell=None):
    member = TeamMembership(team_id=team.id, user_id=user.id, stage=stage, created_at=NOW, stage_changed_at=NOW,
                            joined_on=date(2024, 1, 1))
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, phone_cell=cell, ok_to_text=True))
    await db.commit()
    return member


async def site(db, mode="on", **values):
    row = await db.get(TextingSettings, 1)
    if row is None:
        row = TextingSettings(id=1, monthly_limit=500, **FULL)
        db.add(row)
    row.mode = mode
    for name, value in values.items():
        setattr(row, name, value)
    await db.commit()


@pytest.fixture
async def world(db):
    """Two teams with texting on; lead runs both, pat is active on both."""
    lead, pat = await make_user(db, 0), await make_user(db, 1)
    teams = []
    for name in ("Example County ARES", "Other County CERT"):
        team = await create_team(db, name=name, creator=lead)
        team.texting_enabled = True
        teams.append(team)
        await join(db, team, pat, cell="(207) 555-0123")
    await db.commit()
    return lead, pat, teams


async def call(client, method, team, user, tail="", body=None):
    kwargs = {"json": body} if body is not None else {}
    return await client.request(method, f"/api/teams/{team.id}/texting/mine{tail}", headers=auth_headers(user), **kwargs)


async def agree(client, team, user, number="207-555-0123"):
    shown = (await call(client, "GET", team, user)).json()
    return await call(client, "PUT", team, user, body={
        "agree": True, "number": number, "notice_version": shown.get("notice_version") or "none"})


async def confirmed(client, twilio, team, user, number="207-555-0123"):
    assert (await agree(client, team, user, number)).status_code == 200
    assert (await call(client, "POST", team, user, "/code")).status_code == 200
    answer = await call(client, "POST", team, user, "/confirm", {"code": twilio.code})
    assert answer.status_code == 200 and answer.json()["confirmed"]


async def may_text(db, *teams):
    return {(t, u) for t, u, _ in (await db.execute(
        TX.agreed([team.id for team in teams]).execution_options(populate_existing=True))).all()}


# ========== NUMBERS ==========

@pytest.mark.parametrize("typed, number", [
    ("207-555-0123", CELL), ("(207) 555-0123", CELL), ("+1 207.555.0123", CELL), ("1 207 555 0123", CELL),
    ("555-0123", None), ("", None), ("207-555-0123 x4", None), ("+44 20 7946 0958", None), ("+2075550123", None),
    ("876-555-0123", None), ("809-555-0123", None), ("900-555-0123", None), ("833-555-0100", None),
    ("207-155-0123", None), ("787-555-0123", "+17875550123"), ("416-555-0123", "+14165550123"),
])
async def test_only_us_and_canadian_numbers_are_taken(typed, number):
    assert X.normalize_number(typed) == number


# ========== SIGNING UP ==========

async def test_nothing_is_offered_until_the_site_and_the_team_have_texting_on(client, db, world, twilio):
    _, pat, (team, _) = world
    answer = await call(client, "GET", team, pat)
    assert answer.status_code == 200 and answer.json()["offered"] is False and answer.json()["notice_text"] is None
    assert (await agree(client, team, pat)).status_code == 409
    await site(db, "signup")
    assert (await call(client, "GET", team, pat)).json()["offered"] is True
    team.texting_enabled = False
    await db.commit()
    assert (await call(client, "GET", team, pat)).json()["offered"] is False
    assert (await agree(client, team, pat)).status_code == 409
    assert twilio.sent == [] and await db.scalar(select(func.count(TextConsent.id))) == 0


async def test_the_words_name_who_texts_what_about_and_how_to_stop(client, db, world):
    _, pat, (team, _) = world
    await site(db, "signup")
    shown = (await call(client, "GET", team, pat)).json()
    for words in ("ECTLogger, run by Pat Example", team.name, "Message frequency varies",
                  "Message and data rates may apply", "STOP", "HELP", "optional"):
        assert words in shown["notice_text"]
    assert shown["suggested_number"] == CELL  # from their record, typed as (207) 555-0123


async def test_agreeing_comes_first_and_the_code_when_texts_can_go_out(client, db, world, twilio):
    _, pat, (team, _) = world
    await site(db, "signup")
    answer = (await agree(client, team, pat)).json()
    assert answer["agreed_at"] and not answer["confirmed"] and not answer["can_confirm"]
    refused = await call(client, "POST", team, pat, "/code")
    assert refused.status_code == 409 and "can't send texts yet" in refused.json()["detail"]
    assert twilio.sent == [] and await may_text(db, team) == set()

    await site(db, "on")
    sent = await call(client, "POST", team, pat, "/code")
    assert sent.status_code == 200 and sent.json()["code_sent"]
    text_ = twilio.sent[0]
    assert text_["To"] == CELL and text_["From"] == FULL["from_number"]
    assert text_["auth"] == (FULL["api_key_sid"], FULL["api_key_secret"]) and FULL["account_sid"] in text_["url"]
    assert text_["Body"].startswith("ECTLogger: ") and "Reply STOP" in text_["Body"]
    assert await may_text(db, team) == set()

    done = await call(client, "POST", team, pat, "/confirm", {"code": twilio.code})
    assert done.status_code == 200 and done.json()["confirmed"] and not done.json()["code_sent"]
    assert await may_text(db, team) == {(team.id, pat.id)}
    # One welcome text, naming the team, and no more for a repeat.
    assert len(twilio.sent) == 2 and twilio.sent[1]["Body"].startswith(f"ECTLogger, {team.name}: ")
    await call(client, "POST", team, pat, "/confirm", {"code": "000000"})
    await call(client, "DELETE", team, pat)
    await agree(client, team, pat)
    assert len(twilio.sent) == 2


async def test_the_agreement_keeps_the_words_and_the_history_keeps_no_number(client, db, world):
    _, pat, (team, _) = world
    await site(db, "signup")
    shown = (await call(client, "GET", team, pat)).json()
    await agree(client, team, pat)
    row = await db.scalar(select(TextConsent))
    assert row.notice_text == shown["notice_text"] and row.notice_version == shown["notice_version"]
    assert (await db.execute(text("SELECT number FROM text_numbers"))).scalar().startswith("enc1:")
    for (details,) in (await db.execute(select(TeamHistory.details).where(TeamHistory.action == "member.texts_on"))).all():
        assert "555" not in (details or "")


async def test_words_that_changed_since_the_page_opened_are_refused(client, db, world):
    _, pat, (team, _) = world
    await site(db, "signup")
    old = (await call(client, "GET", team, pat)).json()["notice_version"]
    await site(db, "signup", operator_name="Someone Else")
    answer = await call(client, "PUT", team, pat, body={"agree": True, "number": CELL, "notice_version": old})
    assert answer.status_code == 409 and "wording changed" in answer.json()["detail"]


@pytest.mark.parametrize("body", [{"number": CELL}, {"agree": False, "number": CELL},
                                  {"agree": True, "number": CELL, "user_id": 1}])
async def test_only_an_explicit_yes_counts(client, db, world, body):
    _, pat, (team, _) = world
    await site(db, "signup")
    version = (await call(client, "GET", team, pat)).json()["notice_version"]
    assert (await call(client, "PUT", team, pat, body={"notice_version": version, **body})).status_code == 422
    assert await db.scalar(select(func.count(TextConsent.id))) == 0


# ========== WHO MAY ==========

async def test_okay_to_text_is_not_an_agreement(client, db, world):
    _, pat, (team, _) = world  # both records say ok_to_text
    await site(db)
    assert await may_text(db, team) == set()
    assert (await call(client, "GET", team, pat)).json()["agreed_at"] is None


@pytest.mark.parametrize("stage", ["interested", "external", "historical"])
async def test_only_teammates_sign_up(client, db, world, stage):
    _, _, (team, _) = world
    await site(db)
    other = await make_user(db, 5)
    await join(db, team, other, stage)
    assert (await agree(client, team, other)).status_code in (403, 404, 409)
    assert await db.scalar(select(func.count(TextConsent.id))) == 0


async def test_an_outsider_a_guest_and_an_administrator_get_nothing(client, db, world, admin):
    _, pat, (team, _) = world
    await site(db)
    await agree(client, team, pat)
    for user in (await make_user(db, 6), admin):
        for method, tail, body in (("GET", "", None), ("DELETE", "", None), ("POST", "/code", None),
                                   ("PUT", "", {"agree": True, "number": CELL, "notice_version": "x"}),
                                   ("POST", "/confirm", {"code": "123456"})):
            assert (await call(client, method, team, user, tail, body)).status_code in (403, 404), (method, tail)
    assert (await client.get(f"/api/teams/{team.id}/texting/mine")).status_code in (401, 403)
    assert (await call(client, "GET", team, pat)).json()["agreed_at"]  # the control: still signed up


async def test_an_archived_team_takes_no_sign_ups_and_texts_nobody_but_can_be_left(client, db, world, twilio):
    _, pat, (team, _) = world
    await site(db)
    await confirmed(client, twilio, team, pat)
    team.archived_at = datetime.now(timezone.utc)
    await db.commit()
    assert await may_text(db, team) == set()
    assert (await agree(client, team, pat)).status_code == 409
    gone = await call(client, "DELETE", team, pat)
    assert gone.status_code == 200 and gone.json()["agreed_at"] is None


# ========== CODES ==========

async def test_a_wrong_code_is_counted_and_five_end_it(client, db, world, twilio):
    _, pat, (team, _) = world
    await site(db)
    await agree(client, team, pat)
    await call(client, "POST", team, pat, "/code")
    right = twilio.code
    wrong = "000000" if right != "000000" else "111111"
    for _ in range(5):
        assert (await call(client, "POST", team, pat, "/confirm", {"code": wrong})).status_code == 422
    assert (await call(client, "POST", team, pat, "/confirm", {"code": right})).status_code == 409
    assert await may_text(db, team) == set()


async def test_an_old_code_stops_working(client, db, world, twilio):
    _, pat, (team, _) = world
    await site(db)
    await agree(client, team, pat)
    await call(client, "POST", team, pat, "/code")
    first = twilio.code
    await db.execute(update(TextNumber).values(code_expires_at=NOW - timedelta(minutes=1)))
    await db.commit()
    assert (await call(client, "POST", team, pat, "/confirm", {"code": first})).status_code == 409


async def test_a_code_for_one_number_does_not_confirm_another(client, db, world, twilio):
    _, pat, (team, _) = world
    await site(db)
    await agree(client, team, pat)
    await call(client, "POST", team, pat, "/code")
    code = twilio.code
    await agree(client, team, pat, "207-555-0124")
    assert (await call(client, "POST", team, pat, "/confirm", {"code": code})).status_code == 409


async def test_codes_a_day_are_limited_by_account_and_by_number(client, db, world, twilio, monkeypatch):
    _, pat, (team, _) = world
    await site(db)
    await agree(client, team, pat)
    for _ in range(TX.CODES_A_DAY):
        assert (await call(client, "POST", team, pat, "/code")).status_code == 200
    assert (await call(client, "POST", team, pat, "/code")).status_code == 429
    await agree(client, team, pat, "207-555-0124")  # another number, same account
    assert (await call(client, "POST", team, pat, "/code")).status_code == 429
    other = await make_user(db, 7)
    await join(db, team, other)
    await agree(client, team, other)  # another account, same number
    assert (await call(client, "POST", team, other, "/code")).status_code == 429
    await agree(client, team, other, "207-555-0125")
    assert (await call(client, "POST", team, other, "/code")).status_code == 200  # the control
    monkeypatch.setattr(TX, "CODE_GAP", timedelta(minutes=1))
    assert (await call(client, "POST", team, other, "/code")).status_code == 429


async def test_no_code_goes_to_someone_who_has_not_agreed(client, db, world, twilio):
    _, pat, (team, second) = world
    await site(db)
    assert (await call(client, "POST", team, pat, "/code")).status_code == 409
    await agree(client, team, pat)
    assert (await call(client, "POST", second, pat, "/code")).status_code == 409
    await call(client, "DELETE", team, pat)
    assert (await call(client, "POST", team, pat, "/code")).status_code == 409
    assert twilio.sent == []


async def test_the_monthly_limit_and_the_test_server_switch_stop_every_text(client, db, world, twilio, monkeypatch):
    _, pat, (team, second) = world
    await site(db, monthly_limit=1)
    await agree(client, team, pat)
    assert (await call(client, "POST", team, pat, "/code")).status_code == 200
    # The welcome text finds the month full, and the sign-up stands.
    assert (await call(client, "POST", team, pat, "/confirm", {"code": twilio.code})).json()["confirmed"]
    assert len(twilio.sent) == 1
    other = await make_user(db, 8)
    await join(db, team, other)
    await agree(client, team, other, "207-555-0125")
    full = await call(client, "POST", team, other, "/code")
    assert full.status_code == 409 and "this month" in full.json()["detail"]
    await site(db, monthly_limit=500)
    monkeypatch.setattr(settings, "email_enabled", False)
    assert (await call(client, "POST", team, other, "/code")).status_code == 409
    assert len(twilio.sent) == 1


@pytest.mark.parametrize("answer, status, stored, said", [
    ((400, {"code": 21610}), 409, "failed", "START"), ((400, {"code": 21614}), 502, "failed", "can't get texts"),
    ((400, {"code": 99999}), 502, "failed", "couldn't be sent"), ((500, {}), 200, "unknown", None),
    (httpx.ReadTimeout("slow"), 200, "unknown", None), (httpx.ConnectError("down"), 502, "failed", "couldn't be sent"),
])
async def test_what_twilio_says_is_written_down_and_never_sent_twice(client, db, world, twilio, answer, status, stored, said):
    _, pat, (team, _) = world
    await site(db)
    await agree(client, team, pat)
    twilio.answer = answer
    got = await call(client, "POST", team, pat, "/code")
    assert got.status_code == status and (said is None or said in got.json()["detail"])
    db.expire_all()
    assert [m.status for m in await db.scalars(select(TextMessage))] == [stored] and len(twilio.sent) == 1


# ========== ENDING ==========

async def test_changing_the_number_ends_every_teams_agreement(client, db, world, twilio):
    _, pat, (team, second) = world
    await site(db)
    await confirmed(client, twilio, team, pat)
    assert (await agree(client, second, pat)).json()["confirmed"]  # confirmed once, for both
    assert await may_text(db, team, second) == {(team.id, pat.id), (second.id, pat.id)}
    assert (await call(client, "GET", team, pat)).json()["other_teams"] == [second.name]
    changed = (await agree(client, team, pat, "207-555-0124")).json()
    assert changed["agreed_at"] and not changed["confirmed"] and changed["other_teams"] == []
    assert await may_text(db, team, second) == set()
    assert (await call(client, "GET", second, pat)).json()["agreed_at"] is None
    assert await db.scalar(select(func.count(TeamHistory.id)).where(
        TeamHistory.team_id == second.id, TeamHistory.action == "member.texts_off")) == 1


async def test_leaving_the_team_ends_it_and_coming_back_does_not_restore_it(client, db, world, twilio):
    lead, pat, (team, _) = world
    await site(db)
    await confirmed(client, twilio, team, pat)
    member = await db.scalar(select(TeamMembership).where(
        TeamMembership.team_id == team.id, TeamMembership.user_id == pat.id))
    path = f"/api/teams/{team.id}/members/{member.id}/membership"
    left = await client.patch(path, headers=auth_headers(lead), json={
        "version": member.version, "stage": "historical", "historical_disposition": "left", "historical_on": "2026-12-01"})
    assert left.status_code == 200, left.text
    assert await may_text(db, team) == set()
    await db.refresh(member)
    back = await client.patch(path, headers=auth_headers(lead), json={"version": member.version, "stage": "active"})
    assert back.status_code == 200, back.text
    assert await may_text(db, team) == set()
    assert (await db.scalar(select(TextConsent.withdrawn_how))) == "left_team"


async def test_a_banned_account_is_not_texted(client, db, world, twilio):
    _, pat, (team, _) = world
    await site(db)
    await confirmed(client, twilio, team, pat)
    await db.execute(update(User).where(User.id == pat.id).values(is_active=False))
    await db.commit()
    assert await may_text(db, team) == set()


async def test_deleting_an_account_takes_its_number_and_agreements(client, db, world, twilio, admin):
    _, pat, (team, _) = world
    await site(db)
    await confirmed(client, twilio, team, pat)
    assert (await client.delete(f"/api/users/{pat.id}", headers=auth_headers(admin))).status_code in (200, 204)
    db.expire_all()
    for table in (TextNumber, TextConsent):
        assert await db.scalar(select(func.count(table.id))) == 0
    assert await db.scalar(select(func.count(TextMessage.id)).where(TextMessage.user_id.is_not(None))) == 0


async def test_a_merge_keeps_the_kept_accounts_number(client, db, world, twilio):
    _, pat, (team, second) = world
    await site(db)
    await confirmed(client, twilio, team, pat)
    extra = await make_user(db, 9)
    third = await create_team(db, name="Third County ARES", creator=extra)
    third.texting_enabled = True
    await db.commit()
    await confirmed(client, twilio, third, extra, "207-555-0124")
    await merge_accounts(db, extra, pat)
    await db.commit()
    assert [n.number for n in await db.scalars(select(TextNumber))] == [CELL]
    # The merged-in agreement was about the other number, so it doesn't carry over.
    assert await may_text(db, team, third) == {(team.id, pat.id)}


@pytest.mark.parametrize("kept", ["stopped", "former", "never signed up"])
async def test_a_merge_never_brings_back_texts_somebody_ended(client, db, world, twilio, kept):
    _, pat, (team, _) = world
    await site(db)
    extra = await make_user(db, 9)
    await join(db, team, extra)
    if kept == "stopped":
        await confirmed(client, twilio, team, pat)
        await call(client, "DELETE", team, pat)
    elif kept == "former":
        await db.execute(update(TeamMembership).where(TeamMembership.user_id == pat.id).values(stage="former"))
        await db.commit()
    await confirmed(client, twilio, team, extra)  # the same phone
    await merge_accounts(db, extra, pat)
    await db.commit()
    await db.execute(update(TeamMembership).where(TeamMembership.user_id == pat.id).values(stage="active"))
    await db.commit()
    if kept == "stopped":  # nor does START
        assert await TX.phone_said_start(db, X.number_key(CELL)) is None
    # Someone who never said otherwise keeps their texts.
    assert await may_text(db, team) == ({(team.id, pat.id)} if kept == "never signed up" else set())


@pytest.mark.parametrize("since", ["stopped", "changed the number"])
async def test_the_welcome_is_asked_again_as_it_leaves(client, db, world, twilio, since):
    _, pat, (team, _) = world
    await site(db)
    await confirmed(client, twilio, team, pat)
    await db.execute(delete(TextMessage))
    if since == "stopped":
        await db.execute(update(TextConsent).values(withdrawn_at=X.now()))
    else:
        await db.execute(update(TextNumber).values(confirmed_at=None))
    await db.commit()
    assert await TX.start_welcome(db, team, pat) is None


def test_a_curly_quote_in_the_teams_name_costs_nothing_extra():
    name = "Smith\u2019s Corner ARES"
    assert X.segments(TX.code_text(name, "123456")) == 1 and "Smith's Corner" in TX.welcome_text(name)


async def test_my_record_download_has_it_only_once_there_is_something(client, db, world):
    _, pat, (team, _) = world
    path = f"/api/teams/{team.id}/me/export.json"
    await site(db, "signup")
    first = await client.get(path, headers=auth_headers(pat))
    assert first.status_code == 200 and "texts" not in first.json()
    await agree(client, team, pat)
    texts = (await client.get(path, headers=auth_headers(pat))).json()["texts"]
    assert texts["number"] == CELL and team.name in texts["agreements"][0]["agreed_to"] and texts["sent"] == []
    db.add(TextMessage(purpose="welcome", team_id=team.id, user_id=pat.id, number_key="k", status="delivered", created_at=NOW))
    await db.commit()
    sent = (await client.get(path, headers=auth_headers(pat))).json()["texts"]["sent"]
    assert [(row["kind"], row["status"]) for row in sent] == [("welcome", "delivered")]


# ========== THE SITE'S SETTINGS ==========

async def test_only_an_administrator_reads_or_changes_them(client, db, world):
    lead, _, (team, _) = world
    for method, path, body in (("GET", "", None), ("PUT", "", {"mode": "on"}), ("POST", "/check", None),
                               ("PUT", f"/teams/{team.id}", {"enabled": True})):
        kwargs = {"json": body} if body else {}
        assert (await client.request(method, "/api/admin/texting" + path, headers=auth_headers(lead), **kwargs)
                ).status_code == 403


async def test_secrets_go_in_encrypted_and_never_come_out(client, db, admin):
    headers = auth_headers(admin)
    refused = await client.put("/api/admin/texting", headers=headers, json={"mode": "on"})
    assert refused.status_code == 422 and "Account SID" in refused.json()["detail"]
    assert (await client.put("/api/admin/texting", headers=headers, json={"mode": "signup"})).status_code == 422
    saved = await client.put("/api/admin/texting", headers=headers,
                             json={**FULL, "from_number": "833-555-0100", "mode": "on"})
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["from_number"] == "+18335550100" and body["has_api_key_secret"] and body["has_auth_token"]
    assert body["missing"] == [] and "key-secret" not in saved.text and "auth-token" not in saved.text
    stored = (await db.execute(text("SELECT api_key_secret, auth_token FROM texting_settings"))).one()
    assert all(value.startswith("enc1:") for value in stored)
    # A blank secret keeps the saved one, and the log says only that one was replaced.
    assert (await client.put("/api/admin/texting", headers=headers, json={"auth_token": ""})).json()["has_auth_token"]
    logged = "".join((await db.scalars(select(AuditEvent.details).where(
        AuditEvent.action == "admin.texting_changed"))).all())
    assert "replaced" in logged and "key-secret" not in logged and "auth-token" not in logged


async def test_settings_from_another_server_cannot_send(client, db, world, twilio, monkeypatch):
    """A copy of the database has the secrets, but not the key that reads them."""
    _, pat, (team, _) = world
    await site(db)
    assert (await agree(client, team, pat)).json()["can_confirm"]  # the control
    monkeypatch.setattr(settings, "secret_key", "another-servers-secret-key-000000")
    row = await X.load_settings(db)
    assert "API key secret" in X.missing(row) and not X.sending_ready(row)
    assert (await call(client, "POST", team, pat, "/code")).status_code == 409 and twilio.sent == []


async def test_the_team_list_counts_people_and_logs_the_switch(client, db, world, twilio, admin):
    _, pat, (team, second) = world
    await site(db)
    await confirmed(client, twilio, team, pat)
    headers = auth_headers(admin)
    listed = {t["id"]: t for t in (await client.get("/api/admin/texting", headers=headers)).json()["teams"]}
    assert listed[team.id]["signed_up"] == 1 and listed[second.id]["signed_up"] == 0
    off = await client.put(f"/api/admin/texting/teams/{team.id}", headers=headers, json={"enabled": False})
    assert not next(t for t in off.json()["teams"] if t["id"] == team.id)["enabled"]
    assert await may_text(db, team) == set()
    assert await db.scalar(select(func.count(AuditEvent.id)).where(AuditEvent.action == "admin.team_texting_changed")) == 1


async def test_the_check_names_what_is_wrong_and_sends_nothing(client, db, admin, twilio, monkeypatch):
    await site(db)
    asked = []

    def answers(numbers, account):
        async def get(url, auth, params=None):
            asked.append((url, auth))
            return numbers if "IncomingPhoneNumbers" in url else account
        monkeypatch.setattr(X, "_get", get)

    async def problems():
        return (await client.post("/api/admin/texting/check", headers=auth_headers(admin))).json()["problems"]

    good = httpx.Response(200, json={"incoming_phone_numbers": [
        {"capabilities": {"sms": True}, "sms_url": X.public_url(X.REPLY_PATH) + X.RETRY, "sms_method": "POST"}]})
    active = httpx.Response(200, json={"status": "active"})
    answers(good, active)
    assert await problems() == []
    assert asked[0][1] == (FULL["api_key_sid"], FULL["api_key_secret"])
    assert asked[1][1] == (FULL["account_sid"], FULL["auth_token"])
    answers(httpx.Response(200, json={"incoming_phone_numbers": []}), httpx.Response(401))
    assert len(await problems()) == 2
    answers(httpx.Response(401), active)
    assert "API key" in (await problems())[0]
    # Replies, STOP among them, come here only when the number is told to send them.
    answers(httpx.Response(200, json={"incoming_phone_numbers": [
        {"capabilities": {"sms": True}, "sms_url": "https://demo.twilio.com/welcome/sms/reply"}]}), active)
    assert X.REPLY_PATH in (await problems())[0]
    assert twilio.sent == []


async def test_the_public_page_says_who_and_what_only_while_sign_ups_are_open(client, db):
    assert (await client.get("/api/texting")).json()["open"] is False
    await site(db, "off")
    assert (await client.get("/api/texting")).json()["operator_name"] is None
    await site(db, "signup")
    shown = await client.get("/api/texting")
    body = shown.json()
    assert body["open"] and body["operator_name"] == "Pat Example" and body["support_email"] == "help@example.com"
    assert FULL["account_sid"] not in shown.text and "secret" not in shown.text


async def test_the_number_to_expect_shows_once_entered_and_only_to_people_signed_in(client, db, world):
    _, pat, (team, _) = world
    await site(db, "signup", from_number=None)
    assert (await call(client, "GET", team, pat)).json()["texts_from"] is None
    row = await db.get(TextingSettings, 1)
    row.from_number = FULL["from_number"]
    await db.commit()
    assert (await call(client, "GET", team, pat)).json()["texts_from"] == FULL["from_number"]
    assert (await client.get("/api/texting", headers=auth_headers(pat))).json()["from_number"] == FULL["from_number"]
    guest = await client.get("/api/texting")
    assert guest.json()["open"] and FULL["from_number"] not in guest.text and "833" not in guest.text
    row.mode = "off"
    await db.commit()
    assert (await call(client, "GET", team, pat)).json()["texts_from"] is None


async def test_deleting_a_team_deletes_its_agreements_and_keeps_the_bill(client, db, world, twilio):
    from app.services.net_purge import delete_table_rows
    _, pat, (team, _) = world
    await site(db)
    await confirmed(client, twilio, team, pat)
    await delete_table_rows(db, Team.__table__, {team.id})
    await db.commit()
    db.expire_all()
    assert await db.scalar(select(func.count(TextConsent.id))) == 0
    messages = (await db.scalars(select(TextMessage))).all()
    assert len(messages) == 2 and all(m.team_id is None for m in messages)
    assert await db.scalar(select(func.count(TextNumber.id))) == 1
