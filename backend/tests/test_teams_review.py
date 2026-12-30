"""Record review (TEAM-MANAGEMENT-NOTES.md 5.11, 5.1): the due/overdue rule,
the review settings, confirming a record, the Needs attention panel, the
daily reminder, and staff follow-ups.

Email never leaves a test: the reminder tests replace the sender in
app.email.team_reviews and count what it was handed.
"""
import json
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text

from app.config import settings as app_settings
from app.models import (
    Team, TeamApplication, TeamChangeRequest, TeamFollowUp, TeamGrant, TeamHistory, TeamLibraryItem,
    TeamMemberInvite, TeamMemberProfile, TeamMembership, TeamPolicySetting, TeamUnit, TeamUnitAssignment, User,
    UserRole,
)
from app.teams.review import DUE, OVERDUE, review_status, send_review_reminders, utc_day
from app.teams.service import create_team
from tests.test_teams_agencies import _extra_user
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
TODAY = NOW.date()


def ago(days):
    return NOW - timedelta(days=days)


async def call(client, method, path, user, body=None):
    kwargs = {"headers": auth_headers(user)} if user is not None else {}
    if body is not None:
        kwargs["json"] = body
    return await client.request(method, "/api/teams" + path, **kwargs)


async def make_user(db, n, role=UserRole.USER, **values):
    values.setdefault("is_active", True)
    user = User(email=f"user{n}@example.test", callsign=f"KC1R{n}", name=f"Tester {n}", role=role,
                mfa_enabled=role == UserRole.ADMIN, **values)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def set_policy(db, team, **values):
    for key, value in values.items():
        row = await db.scalar(select(TeamPolicySetting).where(
            TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == key))
        row.value = json.dumps(value)
    await db.commit()


async def record(db, team, user=None, *, stage="active", confirmed=None, joined=None, created=None, units=(),
                 grants=(), email=None, mode="own"):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage,
                            created_at=created or ago(1000), last_confirmed_at=confirmed, joined_on=joined,
                            historical_disposition="left" if stage == "historical" else None,
                            historical_on=TODAY if stage == "historical" else None)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, first_name="Pat", email_mode=mode, email=email))
    for unit in units:
        db.add(TeamUnitAssignment(membership_id=member.id, unit_id=unit.id, created_at=NOW))
    for kind, unit in grants:
        db.add(TeamGrant(membership_id=member.id, kind=kind, unit_id=unit.id if unit else None, granted_at=NOW))
    await db.commit()
    return member


async def fresh(db, model, row_id):
    return await db.scalar(select(model).where(model.id == row_id).execution_options(populate_existing=True))


# =============================================================================
# THE RULE
# =============================================================================

def member(**values):
    base = dict(stage="active", last_confirmed_at=None, joined_on=None, created_at=datetime(2025, 1, 1, tzinfo=timezone.utc))
    return SimpleNamespace(**{**base, **values})


def test_no_period_means_nothing_is_ever_due():
    assert review_status(member(), None, 30, date(2030, 1, 1)) == (None, None)


def test_boundaries_count_whole_utc_days():
    confirmed = member(last_confirmed_at=datetime(2026, 1, 1, 12, tzinfo=timezone.utc))
    due_on = date(2026, 1, 1) + timedelta(days=100)
    # Not yet in the due-soon window, then its first day, the review date itself, and the day after.
    assert review_status(confirmed, 100, 30, due_on - timedelta(days=31)) == (None, due_on)
    assert review_status(confirmed, 100, 30, due_on - timedelta(days=30)) == (DUE, due_on)
    assert review_status(confirmed, 100, 30, due_on) == (DUE, due_on)
    assert review_status(confirmed, 100, 30, due_on + timedelta(days=1)) == (OVERDUE, due_on)
    # A confirmation late in the evening east of UTC... and one west of UTC: the UTC day decides.
    east = timezone(timedelta(hours=5))
    assert utc_day(datetime(2026, 3, 2, 3, 0, tzinfo=east)) == date(2026, 3, 1)
    west = timezone(timedelta(hours=-5))
    assert utc_day(datetime(2026, 3, 1, 23, 30, tzinfo=west)) == date(2026, 3, 2)
    # A naive value from SQLite is already UTC.
    assert utc_day(datetime(2026, 3, 1, 23, 30)) == date(2026, 3, 1)


def test_never_confirmed_counts_from_joined_then_created():
    joined = member(joined_on=date(2026, 1, 10))
    assert review_status(joined, 30, 0, date(2026, 2, 9)) == (DUE, date(2026, 2, 9))
    created = member(created_at=datetime(2026, 1, 20, 23, 59, tzinfo=timezone.utc))
    assert review_status(created, 30, 0, date(2026, 2, 20)) == (OVERDUE, date(2026, 2, 19))


@pytest.mark.parametrize("stage", ["historical", "interested", "external"])
def test_only_teammate_stages_are_reviewed(stage):
    assert review_status(member(stage=stage), 30, 30, date(2030, 1, 1)) == (None, None)


@pytest.mark.parametrize("stage", ["trainee", "active", "reserve"])
def test_teammate_stages_are_reviewed(stage):
    assert review_status(member(stage=stage), 30, 30, date(2030, 1, 1))[0] == OVERDUE


# =============================================================================
# SETTINGS
# =============================================================================

async def test_review_settings_default_off_and_validate(db, client, owner, other):
    team = await create_team(db, owner, name="County")
    db.add(TeamMembership(team_id=team.id, user_id=other.id, stage="active", created_at=NOW))
    await db.commit()
    listed = {s["key"]: s for s in (await call(client, "GET", f"/{team.id}/settings", owner)).json()}
    assert listed["review_period_days"]["value"] is None and listed["review_reminders"]["value"] is False

    def put(key, value, user=owner):
        version = listed[key]["version"]
        return call(client, "PUT", f"/{team.id}/settings/{key}", user, {"value": value, "version": version})

    for bad in (29, 1096, True, "90", 0):
        assert (await put("review_period_days", bad)).status_code == 422, bad
    assert (await put("review_reminders", 1)).status_code == 422
    assert (await put("review_period_days", 30, other)).status_code == 403
    saved = await put("review_period_days", 1095)
    assert saved.status_code == 200 and saved.json()["value"] == 1095
    listed["review_period_days"] = saved.json()
    assert (await put("review_period_days", None)).json()["value"] is None
    assert (await put("review_reminders", True)).json()["value"] is True


async def test_a_team_with_no_review_rows_reads_the_defaults(db, client, owner):
    team = await create_team(db, owner, name="Older team")
    await db.commit()
    for row in (await db.scalars(select(TeamPolicySetting).where(TeamPolicySetting.team_id == team.id,
                TeamPolicySetting.key.in_(("review_period_days", "review_reminders"))))).all():
        await db.delete(row)
    await db.commit()
    roster = (await call(client, "GET", f"/{team.id}/roster", owner)).json()
    assert "review_period_days" not in roster and "review_status" not in roster["members"][0]


# =============================================================================
# THE RECORD: FRESHNESS FACTS, STILL CORRECT, ROSTER FILTER FIELDS
# =============================================================================

async def test_no_period_adds_nothing_to_the_roster_and_the_record_shows_never_confirmed(db, client, owner, other):
    team = await create_team(db, owner, name="County")
    mine = await record(db, team, other)
    roster = (await call(client, "GET", f"/{team.id}/roster", owner)).json()
    assert "review_period_days" not in roster
    assert all("review_status" not in m and "review_due_on" not in m for m in roster["members"])
    page = (await call(client, "GET", f"/{team.id}/members/{mine.id}", other)).json()
    assert page["last_confirmed_at"] is None and "review_status" not in page and "last_confirmed_by_self" not in page


async def test_still_correct_by_the_member_and_confirm_by_staff(db, client, owner, other):
    team = await create_team(db, owner, name="County")
    await set_policy(db, team, review_period_days=30, needs_attention_days=7)
    mine = await record(db, team, other, confirmed=ago(400))
    page = (await call(client, "GET", f"/{team.id}/members/{mine.id}", other)).json()
    assert page["review_status"] == "overdue" and page["actions"]["confirm"] is True
    assert page["last_confirmed_by_self"] is False and "last_confirmed_by" not in page  # nobody recorded
    # Editing a field is not a confirmation.
    edit = await call(client, "PATCH", f"/{team.id}/members/{mine.id}/profile", other,
                      {"version": page["profile_version"], "town": "Alfred"})
    assert edit.status_code == 200 and edit.json()["review_status"] == "overdue"

    done = await call(client, "POST", f"/{team.id}/members/{mine.id}/confirm", other, {"version": edit.json()["version"]})
    assert done.status_code == 200
    page = (await call(client, "GET", f"/{team.id}/members/{mine.id}", other)).json()
    assert page["last_confirmed_by_self"] is True and page["review_status"] is None
    assert page["review_due_on"] == (TODAY + timedelta(days=30)).isoformat()

    staff = await call(client, "POST", f"/{team.id}/members/{mine.id}/confirm", owner, {"version": page["version"]})
    assert staff.status_code == 200
    page = (await call(client, "GET", f"/{team.id}/members/{mine.id}", other)).json()
    assert page["last_confirmed_by_self"] is False and page["last_confirmed_by"] == owner.callsign

    roster = (await call(client, "GET", f"/{team.id}/roster", owner)).json()
    assert roster["review_period_days"] == 30
    assert {m["id"]: m.get("review_status") for m in roster["members"]}[mine.id] is None
    # A teammate never reads another record's review state.
    third = await make_user(db, 9)
    await record(db, team, third)
    for row in (await call(client, "GET", f"/{team.id}/roster", third)).json()["members"]:
        assert "review_status" not in row or row["id"] != mine.id
    assert "review_period_days" not in (await call(client, "GET", f"/{team.id}/roster", third)).json()


# =============================================================================
# NEEDS ATTENTION
# =============================================================================

async def attention_world(db, owner):
    """A team with one of everything the panel lists, and a viewer of each kind."""
    team = await create_team(db, owner, name="County")
    team.discoverable = True
    north, south = TeamUnit(team_id=team.id, name="North", created_at=NOW), TeamUnit(team_id=team.id, name="South", created_at=NOW)
    db.add_all([north, south])
    await db.commit()
    await set_policy(db, team, review_period_days=100, needs_attention_days=30)
    users = {name: await make_user(db, n) for n, name in enumerate(
        ("roster_manager", "unit_manager", "member", "teammate", "library_owner", "library_editor", "stranger"), 1)}
    users["support_admin"] = await make_user(db, 20, role=UserRole.ADMIN)
    users["team_admin"] = owner
    await record(db, team, users["roster_manager"], confirmed=NOW, grants=[("roster_manager", None)])
    await record(db, team, users["unit_manager"], confirmed=NOW, units=[north], grants=[("roster_manager", north)])
    # The member's own record is overdue, in the South unit (outside the unit manager's scope).
    member = await record(db, team, users["member"], confirmed=ago(200), units=[south])
    await record(db, team, users["teammate"], confirmed=NOW)
    owner_record = await record(db, team, users["library_owner"], confirmed=NOW)
    await record(db, team, users["library_editor"], confirmed=NOW, grants=[("library_editor", None)])
    # In North: one record due soon, with a change request and a held claim waiting.
    north_record = await record(db, team, confirmed=ago(80), units=[north])
    await record(db, team, stage="historical", confirmed=ago(900))  # never reviewed
    own = await db.scalar(select(TeamMembership).where(TeamMembership.user_id == owner.id))
    own.last_confirmed_at = NOW
    db.add(TeamApplication(team_id=team.id, user_id=users["stranger"].id, status="pending", submitted_at=ago(3),
                           created_at=ago(3)))
    db.add(TeamChangeRequest(membership_id=north_record.id, field="title", proposed='"EC"', status="pending",
                             requested_at=ago(2)))
    db.add(TeamMemberInvite(membership_id=north_record.id, email="n@example.test", token_hash="h" * 64, sent_at=ago(5),
                            expires_at=NOW + timedelta(days=9), used_at=ago(1), used_by_id=users["stranger"].id,
                            claim_status="held"))
    item = TeamLibraryItem(team_id=team.id, kind="page", title="Shelter plan", category="procedure", status="adopted",
                           visibility="members", review_on=TODAY - timedelta(days=1), owner_membership_id=owner_record.id,
                           created_at=NOW)
    later = TeamLibraryItem(team_id=team.id, kind="link", title="Far off", category="procedure", status="adopted",
                            visibility="members", review_on=TODAY + timedelta(days=200), created_at=NOW)
    old = TeamLibraryItem(team_id=team.id, kind="link", title="Old", category="procedure", status="superseded",
                          visibility="members", review_on=TODAY - timedelta(days=5), created_at=NOW)
    db.add_all([item, later, old])
    await db.commit()
    return team, users, member, item


def kinds(response):
    return [(row["kind"], row.get("count"), row.get("status")) for row in response.json()["items"]]


async def test_attention_shows_each_viewer_only_what_they_may_act_on(db, client, owner):
    team, users, member, item = await attention_world(db, owner)
    path = f"/{team.id}/attention"
    seen = {}
    for name, user in users.items():
        response = await call(client, "GET", path, user)
        assert response.status_code == 200, name
        seen[name] = kinds(response)

    # Team administrator: everything, overdue first; whole-team staff count both review records.
    # Soonest first: the overdue review, then each queue by its oldest item. The claim and the
    # library item share a day; the fixed kind order breaks the tie.
    assert seen["team_admin"] == [
        ("reviews", 2, None), ("applications", 1, None), ("change_requests", 1, None), ("claims", 1, None),
        ("library_review", None, "overdue"), ("second_admin", None, None)]
    reviews = (await call(client, "GET", path, owner)).json()["items"][0]
    assert reviews["overdue"] == 1 and reviews["due_soon"] == 1
    # A whole-team roster manager decides applications too, but does not keep the library.
    assert seen["roster_manager"] == [("reviews", 2, None), ("applications", 1, None),
                                      ("change_requests", 1, None), ("claims", 1, None)]
    # A unit manager: only North's waiting items and its record due soon (its date is ahead, so last);
    # no applications, and not the member's overdue record in South.
    assert seen["unit_manager"] == [("change_requests", 1, None), ("claims", 1, None), ("reviews", 1, None)]
    # The member sees their own record and nothing else.
    assert seen["member"] == [("own_review", None, "overdue")]
    mine = (await call(client, "GET", path, users["member"])).json()["items"][0]
    assert mine["membership_id"] == member.id
    assert seen["library_owner"] == [("library_review", None, "overdue")]
    assert seen["library_editor"] == [("library_review", None, "overdue")]
    for nobody in ("teammate", "stranger", "support_admin"):
        assert seen[nobody] == [], nobody


async def test_attention_gates(db, client, owner, other):
    team, users, _, _ = await attention_world(db, owner)
    assert (await call(client, "GET", f"/{team.id}/attention", None)).status_code in (401, 403)
    hidden = await create_team(db, other, name="Hidden")
    await db.commit()
    assert (await call(client, "GET", f"/{hidden.id}/attention", users["stranger"])).status_code == 404
    assert (await call(client, "GET", "/99999/attention", owner)).status_code == 404
    # Nothing to act on in an archived team.
    team = await db.get(Team, team.id)
    team.archived_at = NOW
    await db.commit()
    assert (await call(client, "GET", f"/{team.id}/attention", owner)).json()["items"] == []


async def test_without_a_review_period_no_record_is_listed(db, client, owner):
    team, users, _, _ = await attention_world(db, owner)
    await set_policy(db, team, review_period_days=None)
    assert all(k[0] not in ("reviews", "own_review") for k in kinds(await call(client, "GET", f"/{team.id}/attention", owner)))
    assert kinds(await call(client, "GET", f"/{team.id}/attention", users["member"])) == []


async def test_clearing_an_item_clears_the_row(db, client, owner):
    team, users, member, _ = await attention_world(db, owner)
    page = (await call(client, "GET", f"/{team.id}/members/{member.id}", users["member"])).json()
    await call(client, "POST", f"/{team.id}/members/{member.id}/confirm", users["member"], {"version": page["version"]})
    assert kinds(await call(client, "GET", f"/{team.id}/attention", users["member"])) == []


# =============================================================================
# REMINDERS
# =============================================================================

@pytest.fixture()
def outbox(monkeypatch):
    """Email on, and the sender replaced: nothing reaches SMTP."""
    sent = []

    async def fake_send(to_email, subject, html_content, unsubscribe_token=None, **_):
        sent.append({"to": to_email, "subject": subject, "html": html_content, "token": unsubscribe_token})

    monkeypatch.setattr(app_settings, "email_enabled", True)
    monkeypatch.setattr("app.email.team_reviews.send_email", fake_send)
    return sent


async def reminder_team(db, owner, *, reminders=True, period=100):
    team = await create_team(db, owner, name="County")
    await db.commit()
    await set_policy(db, team, review_period_days=period, review_reminders=reminders)
    return team


async def test_reminders_are_off_by_default(db, owner, other, outbox):
    team = await create_team(db, owner, name="County")
    await db.commit()
    await set_policy(db, team, review_period_days=30)  # a period alone sends nothing
    await record(db, team, other, confirmed=ago(400), mode="account")
    assert await send_review_reminders(db) == {} and outbox == []


async def test_once_on_becoming_overdue_then_not_for_30_days(db, owner, other, outbox):
    team = await reminder_team(db, owner)
    other.unsubscribe_token = "token-for-other"
    await db.commit()
    late = await record(db, team, other, confirmed=ago(101), mode="account")
    soon = await _extra_user(db, "soon")
    await record(db, team, soon, mode="own", email="due-soon@example.test", confirmed=ago(90))  # due, not overdue

    # Every call names its moment: NOW is fixed when this file is imported, maybe minutes ago.
    assert await send_review_reminders(db, NOW) == {team.id: 1}
    assert [m["to"] for m in outbox] == [other.email]
    assert "Confirm record" in outbox[0]["html"] and f"/teams/{team.id}/members/{late.id}" in outbox[0]["html"]
    # The account's own address: the personal unsubscribe footer.
    assert outbox[0]["token"] == other.unsubscribe_token and "unsubscribe" in outbox[0]["html"].lower()

    mine = lambda: [m for m in outbox if m["to"] == other.email]  # noqa: E731
    await send_review_reminders(db, NOW + timedelta(days=29))
    assert len(mine()) == 1
    # Meanwhile the record that was only due soon became overdue, and got its first reminder.
    assert [m["to"] for m in outbox[1:]] == ["due-soon@example.test"]
    await send_review_reminders(db, NOW + timedelta(days=30, minutes=1))
    assert len(mine()) == 2

    # The stage is never changed by a reminder going unanswered.
    assert (await fresh(db, TeamMembership, late.id)).stage == "active"


async def test_a_new_overdue_spell_is_reminded_at_once(db, owner, other, outbox):
    team = await reminder_team(db, owner, period=30)
    late = await record(db, team, other, confirmed=ago(31), mode="account")
    row = await fresh(db, TeamMembership, late.id)
    # Reminded 10 days ago about an earlier review, then confirmed and overdue again since.
    row.last_review_reminder_at = ago(35)
    await db.commit()
    await send_review_reminders(db)
    assert len(outbox) == 1


async def test_who_is_never_reminded(db, owner, outbox):
    team = await reminder_team(db, owner)
    quiet = await make_user(db, 1, email_notifications=False)
    banned = await make_user(db, 2, is_active=False)
    await record(db, team, quiet, confirmed=ago(400), mode="account")          # opted out of email
    await record(db, team, banned, confirmed=ago(400), mode="account")         # account disabled
    await record(db, team, stage="historical", email="gone@example.test", confirmed=ago(400))
    await record(db, team, stage="interested", email="new@example.test", confirmed=ago(400))
    await record(db, team, confirmed=ago(400))                                 # no email at all
    assert await send_review_reminders(db) == {} and outbox == []


async def test_a_team_held_address_gets_the_team_footer(db, owner, other, outbox):
    team = await reminder_team(db, owner)
    await record(db, team, other, confirmed=ago(400), mode="own", email="shared-box@example.test")
    # Without an account they could not open the record it links to (teams/update_requests.py invites them instead).
    await record(db, team, confirmed=ago(400), email="no-account@example.test")
    await send_review_reminders(db)
    assert {m["to"] for m in outbox} == {"shared-box@example.test"}
    for mail in outbox:
        assert mail["token"] is None
        assert "address on your team record" in mail["html"] and "Unsubscribe" not in mail["html"]


async def test_no_send_and_no_record_while_email_is_off(db, owner, other, outbox, monkeypatch):
    team = await reminder_team(db, owner)
    late = await record(db, team, other, confirmed=ago(400), mode="account")
    monkeypatch.setattr(app_settings, "email_enabled", False)
    assert await send_review_reminders(db) == {} and outbox == []
    assert (await fresh(db, TeamMembership, late.id)).last_review_reminder_at is None


async def test_reminders_skip_archived_teams_and_history_holds_no_address(db, owner, other, outbox):
    team = await reminder_team(db, owner)
    late = await record(db, team, other, confirmed=ago(400), mode="own", email="pat-team@example.test")
    await send_review_reminders(db)
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "membership.review_reminded"))).all()
    assert len(rows) == 1 and rows[0].membership_id == late.id and rows[0].actor_label == "ECTLogger"
    assert "@" not in (rows[0].details or "") and other.email not in (rows[0].details or "")
    assert (await fresh(db, TeamMembership, late.id)).last_review_reminder_at is not None

    archived = await reminder_team(db, owner)
    archived = await db.get(Team, archived.id)
    archived.archived_at = NOW
    await db.commit()
    await record(db, archived, email="arch@example.test", confirmed=ago(400))
    before = len(outbox)
    await send_review_reminders(db, NOW + timedelta(days=31))
    assert all(m["to"] != "arch@example.test" for m in outbox[before:])


# =============================================================================
# FOLLOW-UPS
# =============================================================================

async def follow_up_world(db, owner):
    team = await create_team(db, owner, name="County")
    north, south = TeamUnit(team_id=team.id, name="North", created_at=NOW), TeamUnit(team_id=team.id, name="South", created_at=NOW)
    db.add_all([north, south])
    await db.commit()
    await set_policy(db, team, review_period_days=30, needs_attention_days=7)
    member_user, unit_manager, teammate = await make_user(db, 1), await make_user(db, 2), await make_user(db, 3)
    target = await record(db, team, member_user, confirmed=ago(400), units=[south])
    await record(db, team, unit_manager, units=[north], grants=[("roster_manager", north)])
    await record(db, team, teammate)
    return team, target, member_user, unit_manager, teammate


def body(version, **values):
    return {"version": version, "method": "phone", "outcome": "no_answer", **values}


async def test_follow_up_gates(db, client, owner, admin):
    team, target, member_user, unit_manager, teammate = await follow_up_world(db, owner)
    path = f"/{team.id}/members/{target.id}/follow-ups"
    version = target.version
    for user in (member_user, unit_manager, admin):
        assert (await call(client, "POST", path, user, body(version))).status_code == 403
    # A teammate can't read the record's staff fields at all.
    assert (await call(client, "POST", path, teammate, body(version))).status_code in (403, 404)
    assert (await call(client, "POST", path, None, body(version))).status_code in (401, 403, 404)
    assert (await call(client, "POST", path, owner, body(version + 5))).status_code == 409
    for bad in ({"method": "fax"}, {"outcome": "maybe"}, {"note": "x" * 501},
                {"contacted_on": (TODAY + timedelta(days=2)).isoformat()}):
        assert (await call(client, "POST", path, owner, body(version, **bad))).status_code == 422, bad
    assert (await call(client, "POST", f"/{team.id}/members/99999/follow-ups", owner, body(version))).status_code == 404
    team = await db.get(Team, team.id)
    team.archived_at = NOW
    await db.commit()
    assert (await call(client, "POST", path, owner, body(version))).status_code == 403


async def test_follow_ups_record_and_confirm(db, client, owner):
    team, target, member_user, _, _ = await follow_up_world(db, owner)
    path = f"/{team.id}/members/{target.id}/follow-ups"
    first = await call(client, "POST", path, owner, body(target.version, note="Rang twice"))
    assert first.status_code == 201
    data = first.json()
    assert data["follow_up"]["contacted_on"] == TODAY.isoformat() and data["follow_up"]["recorded_by"] == owner.callsign
    # No answer confirms nothing.
    assert data["last_confirmed_at"] is not None  # the record's old confirmation
    page = (await call(client, "GET", f"/{team.id}/members/{target.id}", owner)).json()
    assert page["review_status"] == "overdue"

    second = await call(client, "POST", path, owner, body(data["version"], method="paper", outcome="updated",
                                                            contacted_on=(TODAY - timedelta(days=3)).isoformat()))
    assert second.status_code == 201
    page = (await call(client, "GET", f"/{team.id}/members/{target.id}", owner)).json()
    assert page["review_status"] is None and page["last_confirmed_by"] == owner.callsign
    assert [f["outcome"] for f in page["follow_ups"]] == ["updated", "no_answer"]  # newest first
    assert page["actions"]["follow_up"] is True

    # The member never sees follow-ups or their notes.
    own = (await call(client, "GET", f"/{team.id}/members/{target.id}", member_user)).json()
    assert "follow_ups" not in own and own["actions"]["follow_up"] is False

    history = (await db.scalars(select(TeamHistory).where(TeamHistory.action.in_(
        ("membership.follow_up_recorded", "membership.confirmed"))).order_by(TeamHistory.id))).all()
    assert [h.action for h in history] == ["membership.follow_up_recorded", "membership.follow_up_recorded",
                                           "membership.confirmed"]
    assert json.loads(history[0].details) == {"method": "phone", "outcome": "no_answer"}
    assert json.loads(history[2].details) == {"via": "follow_up"}
    # The note is encrypted at rest and never in the history.
    assert all("Rang twice" not in (h.details or "") for h in history)
    raw = (await db.execute(text("SELECT note FROM team_follow_ups WHERE membership_id = :m"), {"m": target.id})).all()
    assert all(value is None or "Rang twice" not in str(value) for (value,) in raw)
