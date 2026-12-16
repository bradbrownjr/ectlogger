"""Background check steps (Brad, 2026-12-16): the step, a date for each, and
Checked by on a member's record; the team's "Members need a background check"
setting; the member's own "I sent the form"; Needs attention for the member and
for staff; the roster view; the export columns, the import's old Yes and No, and
the history that holds the step only.

The app never stores the form, a date of birth or a result, and a step never
blocks anything: no test here needs a step to be anything but information for
a check-in, a net role or a callout, and none of those rules read it.

Synthetic data only: example.com addresses, 555-01xx numbers, fictional callsigns.
"""
import csv
import io
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text

from alembic import command
from app.database import BASELINE_REVISION, alembic_config
from app.models import (
    TeamGrant, TeamHistory, TeamLibraryItem, TeamMemberProfile, TeamMembership, TeamPolicySetting,
    TeamServedAgency, TeamUnit, TeamUnitAssignment, User,
)
from app.teams import access as A
from app.teams import background_check as BG
from app.teams.imports.rows import recognize
from app.teams.imports.targets import TARGETS
from app.teams.service import create_team
from tests.conftest import auth_headers
from tests.test_alembic import _baseline_engine

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
TODAY = NOW.date()


async def call(client, method, path, user, body=None):
    kwargs = {"headers": auth_headers(user)} if user is not None else {}
    if body is not None:
        kwargs["json"] = body
    return await client.request(method, "/api/teams" + path, **kwargs)


async def make_user(db, n, **values):
    user = User(email=f"bgc{n}@example.com", callsign=f"KC1B{chr(65 + n)}{chr(66 + n)}", name=f"Tester {n}",
                is_active=True, **values)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def set_policy(db, team, **values):
    """Save settings straight to the register's rows. A dotted key is passed with __ for the dot."""
    for key, value in values.items():
        key = key.replace("__", ".")
        row = await db.scalar(select(TeamPolicySetting).where(
            TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == key))
        row.value = json.dumps(value)
    await db.commit()


async def record(db, team, user=None, *, stage="active", units=(), grants=(), step="unknown", approved_on=None, **profile):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, created_at=NOW,
                            stage_changed_at=NOW, joined_on=date(2020, 1, 1),
                            historical_disposition="left" if stage == "historical" else None,
                            historical_on=TODAY if stage == "historical" else None)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, first_name=profile.pop("first_name", "Pat"),
                             email_mode="own", background_check=step, background_check_on=approved_on, **profile))
    for unit in units:
        db.add(TeamUnitAssignment(membership_id=member.id, unit_id=unit.id, created_at=NOW))
    for kind, unit in grants:
        db.add(TeamGrant(membership_id=member.id, kind=kind, unit_id=unit.id if unit else None, granted_at=NOW))
    await db.commit()
    return member


async def profile_of(db, membership_id):
    return await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == membership_id)
                           .execution_options(populate_existing=True))


async def world(db, owner):
    """A team with an agency, two units, a roster manager over everything, a unit manager over North,
    a member in South (the viewer for the member's own path) and a second member in North."""
    team = await create_team(db, owner, name="Example County ARES")
    agency = TeamServedAgency(team_id=team.id, name="Example County EMA", kind="emergency_management", created_at=NOW)
    north, south = TeamUnit(team_id=team.id, name="North", created_at=NOW), TeamUnit(team_id=team.id, name="South", created_at=NOW)
    db.add_all([agency, north, south])
    await db.commit()
    people = {n: await make_user(db, i) for i, n in enumerate(("roster", "unit", "member", "north", "trainee"), 1)}
    await record(db, team, people["roster"], grants=[("roster_manager", None)])
    await record(db, team, people["unit"], units=[north], grants=[("roster_manager", north)])
    mine = await record(db, team, people["member"], units=[south], step="not_started")
    theirs = await record(db, team, people["north"], units=[north], step="sent")
    trainee = await record(db, team, people["trainee"], stage="trainee", units=[north])
    return team, agency, people, {"mine": mine, "theirs": theirs, "trainee": trainee, "north": north, "south": south}


async def patch(client, team, member, user, body):
    page = (await call(client, "GET", f"/{team.id}/members/{member.id}", user)).json()
    return await call(client, "PATCH", f"/{team.id}/members/{member.id}/profile", user,
                      {"version": page["profile_version"], **body})


# =============================================================================
# THE RULE: who still needs a check, renewal, and the member's one transition
# =============================================================================

def test_need_names_the_step_and_asks_nothing_when_the_setting_is_off():
    on = BG.BackgroundSettings(required=True)
    off = BG.BackgroundSettings()
    for step in ("unknown", "not_started", "sent", "submitted"):
        assert BG.need(step, None, "active", on, TODAY) == step
        assert BG.need(step, None, "active", off, TODAY) is None
    assert BG.need("approved", TODAY, "active", on, TODAY) is None
    # Teammates only: active, reserve and trainee.
    for stage in ("interested", "external", "historical"):
        assert BG.need("not_started", None, stage, on, TODAY) is None
    for stage in ("active", "reserve", "trainee"):
        assert BG.need("not_started", None, stage, on, TODAY) == "not_started"


def test_renewal_is_due_months_after_the_approved_date_and_never_for_a_blank_period():
    settings = BG.BackgroundSettings(required=True, renew_months=24)
    approved = date(2024, 1, 31)
    assert BG.renewal_due_on("approved", approved, 24) == date(2026, 1, 31)
    assert BG.need("approved", approved, "active", settings, date(2026, 1, 30)) is None
    assert BG.need("approved", approved, "active", settings, date(2026, 1, 31)) == "renewal"
    # A blank period never renews (WSSM-ECT), and an approval with no date has no renewal date to pass.
    assert BG.need("approved", approved, "active", BG.BackgroundSettings(required=True), date(2090, 1, 1)) is None
    assert BG.need("approved", None, "active", settings, date(2090, 1, 1)) is None
    # A 31st lands on the month's last day.
    assert BG.add_months(date(2025, 8, 31), 6) == date(2026, 2, 28)
    assert BG.add_months(date(2025, 12, 15), 1) == date(2026, 1, 15)


def test_the_member_may_say_sent_only_from_an_open_step_on_their_own_record():
    own = A.MemberTarget(membership_id=5, stage="active")
    other = A.MemberTarget(membership_id=6, stage="active")
    me = A.TeamAccess(team_id=1, discoverable=True, archived=False, is_section_team=False, signed_in=True,
                      user_id=9, stage="active", membership_id=5)
    for step in ("unknown", "not_started", "sent"):
        assert A.may_mark_background_submitted(me, own, step, True)
    # Never when it is already submitted, never approved, never someone else's, never while the setting is off.
    assert not A.may_mark_background_submitted(me, own, "submitted", True)
    assert not A.may_mark_background_submitted(me, own, "approved", True)
    # An approved check that is due again may be sent once more; one that is not due may not.
    assert A.may_mark_background_submitted(me, own, "approved", True, renewal_due=True)
    assert not A.may_mark_background_submitted(me, own, "approved", True, renewal_due=False)
    assert not A.may_mark_background_submitted(me, own, "submitted", True, renewal_due=True)
    assert not A.may_mark_background_submitted(me, other, "approved", True, renewal_due=True)
    assert not A.may_mark_background_submitted(me, own, "approved", False, renewal_due=True)
    assert not A.may_mark_background_submitted(me, other, "not_started", True)
    assert not A.may_mark_background_submitted(me, own, "not_started", False)
    archived = A.TeamAccess(team_id=1, discoverable=True, archived=True, is_section_team=False, signed_in=True,
                            user_id=9, stage="active", membership_id=5)
    assert not A.may_mark_background_submitted(archived, own, "not_started", True)
    assert not A.may_mark_background_submitted(me, A.MemberTarget(membership_id=5, stage="interested"), "not_started", True)


# =============================================================================
# THE VALUE MIGRATION
# =============================================================================

async def test_the_migration_turns_yes_into_approved_no_into_not_started_and_keeps_the_rest(tmp_path):
    engine = _baseline_engine(tmp_path)
    with engine.begin() as conn:
        command.stamp(alembic_config(conn), BASELINE_REVISION)
        command.upgrade(alembic_config(conn), "0019")
    columns = {}
    with engine.begin() as conn:
        for _, name, kind, notnull, default, _pk in conn.execute(text("PRAGMA table_info(team_member_profiles)")):
            columns[name] = (kind, notnull, default)
        rows = [("yes", "2024-01-02"), ("no", None), ("unknown", None), ("pending", None)]
        for i, (value, on) in enumerate(rows, 1):
            values = {name: ("x" if "CHAR" in kind.upper() or "TEXT" in kind.upper() else 0)
                      for name, (kind, notnull, default) in columns.items() if notnull and default is None}
            values.update(id=i, membership_id=100 + i, background_check=value, background_check_on=on,
                          participation="[]")
            conn.execute(text(f"INSERT INTO team_member_profiles ({', '.join(values)}) VALUES "
                              f"({', '.join(':' + k for k in values)})"), values)
        # The hidden setting row, on a team that has it and one that already has the new key.
        for team_id, key in ((1, "background_check_required"), (2, "background_check_required"), (2, "background_check.required")):
            conn.execute(text("INSERT INTO team_policy_settings (team_id, key, value, default_value, version) "
                              "VALUES (:t, :k, 'false', 'false', 1)"), {"t": team_id, "k": key})
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "head")
    with engine.connect() as conn:
        found = conn.execute(text("SELECT background_check, background_check_on, background_check_sent_on, "
                                  "background_check_submitted_on, background_check_agency_id "
                                  "FROM team_member_profiles ORDER BY id")).fetchall()
        # yes keeps its date as the approved date; an unrecognized value is left alone, never guessed.
        assert found == [("approved", "2024-01-02", None, None, None), ("not_started", None, None, None, None),
                         ("unknown", None, None, None, None), ("pending", None, None, None, None)]
        keys = conn.execute(text("SELECT team_id, key FROM team_policy_settings ORDER BY team_id, key")).fetchall()
        assert keys == [(1, "background_check.required"), (2, "background_check.required"), (2, "background_check_required")]


# =============================================================================
# STAFF SET ANY STEP; THE MEMBER SAYS "I SENT THE FORM"
# =============================================================================

async def test_staff_set_any_step_and_a_change_of_step_fills_its_date(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    await set_policy(db, team, background_check__required=True, background_check__agency_id=agency.id)
    for step, date_field in (("sent", "background_check_sent_on"), ("submitted", "background_check_submitted_on"),
                             ("approved", "background_check_on")):
        response = await patch(client, team, rows["mine"], people["roster"], {"background_check": step})
        assert response.status_code == 200, response.text
        assert response.json()["background_check"] == step
        assert response.json()[date_field] == TODAY.isoformat()
    # Approved also takes the team's agency when none was named.
    assert response.json()["background_check_agency_id"] == agency.id
    assert response.json()["background_check_agency"] == "Example County EMA"
    # Any step, back and forth, with dates given by hand kept as typed.
    again = await patch(client, team, rows["mine"], people["roster"],
                        {"background_check": "not_started", "background_check_sent_on": "2026-01-02"})
    assert again.status_code == 200 and again.json()["background_check"] == "not_started"
    assert again.json()["background_check_sent_on"] == "2026-01-02"
    # Each step keeps its own date: going back keeps the others.
    assert again.json()["background_check_on"] == TODAY.isoformat()


async def test_staff_may_name_only_the_teams_own_active_agency(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    other_team = await create_team(db, owner, name="Another Team")
    foreign = TeamServedAgency(team_id=other_team.id, name="Elsewhere EMA", kind="emergency_management", created_at=NOW)
    archived = TeamServedAgency(team_id=team.id, name="Old Agency", kind="other", created_at=NOW, archived_at=NOW)
    db.add_all([foreign, archived])
    await db.commit()
    for bad in (foreign.id, archived.id, 99999):
        response = await patch(client, team, rows["mine"], people["roster"], {"background_check_agency_id": bad})
        assert response.status_code == 422, bad
    ok = await patch(client, team, rows["mine"], people["roster"], {"background_check_agency_id": agency.id})
    assert ok.status_code == 200 and ok.json()["background_check_agency"] == "Example County EMA"
    cleared = await patch(client, team, rows["mine"], people["roster"], {"background_check_agency_id": None})
    assert cleared.status_code == 200 and cleared.json()["background_check_agency_id"] is None
    # A step outside the list is refused, and so are the old yes and no.
    for bad in ("yes", "no", "rejected", "not_approved"):
        assert (await patch(client, team, rows["mine"], people["roster"], {"background_check": bad})).status_code == 422


async def test_a_unit_manager_sets_steps_only_in_their_units(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    inside = await patch(client, team, rows["theirs"], people["unit"], {"background_check": "approved"})
    assert inside.status_code == 200 and inside.json()["background_check"] == "approved"
    # South is outside: the record is not even readable in full, and the write is refused.
    page = (await call(client, "GET", f"/{team.id}/members/{rows['mine'].id}", people["unit"]))
    assert page.status_code == 200 and "background_check" not in page.json()
    outside = await call(client, "PATCH", f"/{team.id}/members/{rows['mine'].id}/profile", people["unit"],
                         {"version": 1, "background_check": "approved"})
    assert outside.status_code == 403
    assert (await profile_of(db, rows["mine"].id)).background_check == "not_started"


async def test_the_member_marks_their_own_record_submitted_and_nothing_else(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    await set_policy(db, team, background_check__required=True)
    me = people["member"]
    page = (await call(client, "GET", f"/{team.id}/members/{rows['mine'].id}", me)).json()
    assert page["background_check_info"]["may_submit"] is True
    # Never approved, never a date, never the agency, never alongside either.
    for body in ({"background_check": "approved"}, {"background_check": "sent"}, {"background_check_on": "2026-01-02"},
                 {"background_check_submitted_on": "2026-01-02"}, {"background_check_agency_id": 1},
                 {"background_check": "submitted", "background_check_on": "2026-01-02"},
                 {"background_check": "submitted", "background_check_agency_id": 1}):
        response = await call(client, "PATCH", f"/{team.id}/members/{rows['mine'].id}/profile", me,
                              {"version": page["profile_version"], **body})
        assert response.status_code == 403, body
    assert (await profile_of(db, rows["mine"].id)).background_check == "not_started"
    done = await call(client, "PATCH", f"/{team.id}/members/{rows['mine'].id}/profile", me,
                      {"version": page["profile_version"], "background_check": "submitted"})
    assert done.status_code == 200, done.text
    assert done.json()["background_check"] == "submitted"
    assert done.json()["background_check_submitted_on"] == TODAY.isoformat()
    assert done.json()["background_check_info"]["may_submit"] is False
    # Again, now that it is submitted: nothing left to say.
    again = await call(client, "PATCH", f"/{team.id}/members/{rows['mine'].id}/profile", me,
                       {"version": done.json()["profile_version"], "background_check": "submitted"})
    assert again.status_code == 403
    # Someone else's record, never.
    other = await call(client, "PATCH", f"/{team.id}/members/{rows['theirs'].id}/profile", me,
                       {"version": 1, "background_check": "submitted"})
    assert other.status_code in (403, 404)


async def test_a_member_whose_check_is_due_again_may_say_sent_and_keeps_the_approved_date(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    await set_policy(db, team, background_check__required=True, background_check__renew_months=12)
    me = people["member"]
    approved_on = TODAY - timedelta(days=400)
    profile = await profile_of(db, rows["mine"].id)
    profile.background_check, profile.background_check_on = "approved", approved_on
    profile.background_check_submitted_on = approved_on - timedelta(days=20)  # last cycle's date
    profile.background_check_agency_id = agency.id
    await db.commit()
    page = (await call(client, "GET", f"/{team.id}/members/{rows['mine'].id}", me)).json()
    assert page["background_check_info"]["needed"] == "renewal" and page["background_check_info"]["may_submit"] is True
    done = await call(client, "PATCH", f"/{team.id}/members/{rows['mine'].id}/profile", me,
                      {"version": page["profile_version"], "background_check": "submitted"})
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["background_check"] == "submitted"
    assert body["background_check_submitted_on"] == TODAY.isoformat()  # the new date, not last cycle's
    assert body["background_check_on"] == approved_on.isoformat()  # history, until staff approve again
    assert body["background_check_agency_id"] == agency.id
    assert body["background_check_info"]["needed"] == "submitted" and body["background_check_info"]["may_submit"] is False
    # Staff approve it again, and the member cannot do it twice.
    again = await call(client, "PATCH", f"/{team.id}/members/{rows['mine'].id}/profile", me,
                       {"version": body["profile_version"], "background_check": "submitted"})
    assert again.status_code == 403


async def test_an_approved_check_that_is_not_due_cannot_be_sent_again(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    me = people["member"]
    profile = await profile_of(db, rows["mine"].id)
    profile.background_check, profile.background_check_on = "approved", TODAY - timedelta(days=30)
    await db.commit()
    for renew in (None, 12):
        await set_policy(db, team, background_check__required=True, background_check__renew_months=renew)
        page = (await call(client, "GET", f"/{team.id}/members/{rows['mine'].id}", me)).json()
        assert page["background_check_info"]["may_submit"] is False
        refused = await call(client, "PATCH", f"/{team.id}/members/{rows['mine'].id}/profile", me,
                             {"version": page["profile_version"], "background_check": "submitted"})
        assert refused.status_code == 403, renew
    # With the setting off, even a lapsed record cannot be sent.
    await set_policy(db, team, background_check__required=False, background_check__renew_months=1)
    refused = await call(client, "PATCH", f"/{team.id}/members/{rows['mine'].id}/profile", me,
                         {"version": 1, "background_check": "submitted"})
    assert refused.status_code == 403


async def test_the_members_day_is_taken_within_a_day_of_utc_today_and_otherwise_refused(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    await set_policy(db, team, background_check__required=True)
    me = people["member"]
    send = lambda version, **extra: call(client, "PATCH", f"/{team.id}/members/{rows['mine'].id}/profile", me,
                                         {"version": version, "background_check": "submitted", **extra})
    version = (await call(client, "GET", f"/{team.id}/members/{rows['mine'].id}", me)).json()["profile_version"]
    # Two days away either side: refused, and nothing is written.
    for far in (TODAY - timedelta(days=2), TODAY + timedelta(days=2), date(2026, 1, 2)):
        refused = await send(version, background_check_submitted_on=far.isoformat())
        assert refused.status_code == 422, far
    assert (await profile_of(db, rows["mine"].id)).background_check == "not_started"
    # A day either side is the member's own calendar day, and is kept as sent.
    for near in (TODAY - timedelta(days=1), TODAY + timedelta(days=1), TODAY):
        profile = await profile_of(db, rows["mine"].id)
        profile.background_check, profile.background_check_submitted_on = "not_started", None
        await db.commit()
        version = (await call(client, "GET", f"/{team.id}/members/{rows['mine'].id}", me)).json()["profile_version"]
        done = await send(version, background_check_submitted_on=near.isoformat())
        assert done.status_code == 200, (near, done.text)
        assert done.json()["background_check_submitted_on"] == near.isoformat()
    # No day sent: today's UTC date (covered above too, in the first member test).
    profile = await profile_of(db, rows["mine"].id)
    profile.background_check, profile.background_check_submitted_on = "sent", date(2020, 1, 1)
    await db.commit()
    version = (await call(client, "GET", f"/{team.id}/members/{rows['mine'].id}", me)).json()["profile_version"]
    assert (await send(version)).json()["background_check_submitted_on"] == TODAY.isoformat()
    # The date still never rides along with another background field, nor stands alone.
    profile = await profile_of(db, rows["mine"].id)
    profile.background_check = "not_started"
    await db.commit()
    version = (await call(client, "GET", f"/{team.id}/members/{rows['mine'].id}", me)).json()["profile_version"]
    for body in ({"background_check": "submitted", "background_check_submitted_on": TODAY.isoformat(), "background_check_on": TODAY.isoformat()},
                 {"background_check": "sent", "background_check_submitted_on": TODAY.isoformat()},
                 {"background_check_submitted_on": TODAY.isoformat()}):
        response = await call(client, "PATCH", f"/{team.id}/members/{rows['mine'].id}/profile", me, {"version": version, **body})
        assert response.status_code == 403, body


async def test_staff_dates_are_not_checked_against_today(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    for day in ("2019-03-04", (TODAY + timedelta(days=40)).isoformat()):
        response = await patch(client, team, rows["mine"], people["roster"],
                               {"background_check": "submitted", "background_check_submitted_on": day})
        assert response.status_code == 200, response.text
        assert response.json()["background_check_submitted_on"] == day


async def test_the_member_may_say_sent_from_unknown_and_from_sent(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    await set_policy(db, team, background_check__required=True)
    unknown = await call(client, "PATCH", f"/{team.id}/members/{rows['trainee'].id}/profile", people["trainee"],
                         {"version": 1, "background_check": "submitted"})
    assert unknown.status_code == 200 and unknown.json()["background_check"] == "submitted"
    sent = await call(client, "PATCH", f"/{team.id}/members/{rows['theirs'].id}/profile", people["north"],
                      {"version": 1, "background_check": "submitted"})
    assert sent.status_code == 200 and sent.json()["background_check"] == "submitted"


async def test_with_the_setting_off_the_steps_are_information_only(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    me = people["member"]
    page = (await call(client, "GET", f"/{team.id}/members/{rows['mine'].id}", me)).json()
    assert page["background_check_info"] == {"required": False, "may_submit": False}
    # The member cannot move their own step, but staff still record it.
    refused = await call(client, "PATCH", f"/{team.id}/members/{rows['mine'].id}/profile", me,
                         {"version": page["profile_version"], "background_check": "submitted"})
    assert refused.status_code == 403
    staff = await patch(client, team, rows["mine"], people["roster"], {"background_check": "approved"})
    assert staff.status_code == 200
    # Nothing is asked: no Needs attention row for anyone, no roster flag.
    for user in (me, people["roster"], owner):
        items = (await call(client, "GET", f"/{team.id}/attention", user)).json()["items"]
        assert not [i for i in items if "background" in i["kind"]]
    roster = (await call(client, "GET", f"/{team.id}/roster", owner)).json()["members"]
    assert all("background_check_needed" not in row for row in roster)


# =============================================================================
# NEEDS ATTENTION, THE ROSTER VIEW AND SCOPE
# =============================================================================

async def test_the_member_is_asked_for_each_open_step_and_waits_once_submitted(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    form = TeamLibraryItem(team_id=team.id, kind="file", title="Background Check Authorization Form", category="form",
                           status="adopted", visibility="members", created_at=NOW)
    db.add(form)
    await db.commit()
    await set_policy(db, team, background_check__required=True, background_check__agency_id=agency.id,
                     background_check__form_id=form.id)
    me = people["member"]

    async def own_item():
        items = (await call(client, "GET", f"/{team.id}/attention", me)).json()["items"]
        return next((i for i in items if i["kind"] == "own_background_check"), None)

    for step in ("not_started", "sent", "unknown"):
        profile = await profile_of(db, rows["mine"].id)
        profile.background_check = step
        await db.commit()
        item = await own_item()
        assert item["step"] == step and item["agency"] == "Example County EMA"
        assert item["item_id"] == form.id and item["membership_id"] == rows["mine"].id
    profile = await profile_of(db, rows["mine"].id)
    profile.background_check = "submitted"
    await db.commit()
    assert (await own_item())["step"] == "submitted"
    profile = await profile_of(db, rows["mine"].id)
    profile.background_check, profile.background_check_on = "approved", TODAY
    await db.commit()
    assert await own_item() is None


async def test_the_forms_link_is_left_off_when_the_member_cannot_read_it(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    staff_only = TeamLibraryItem(team_id=team.id, kind="file", title="Staff copy", category="form", status="adopted",
                                 visibility="staff", created_at=NOW)
    db.add(staff_only)
    await db.commit()
    # Written straight to the row: the settings route would refuse a staff-only form (tested below).
    await set_policy(db, team, background_check__required=True, background_check__form_id=staff_only.id)
    item = next(i for i in (await call(client, "GET", f"/{team.id}/attention", people["member"])).json()["items"]
                if i["kind"] == "own_background_check")
    assert "item_id" not in item


async def test_a_renewal_brings_the_row_back_with_its_date(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    await set_policy(db, team, background_check__required=True, background_check__renew_months=12)
    profile = await profile_of(db, rows["mine"].id)
    profile.background_check, profile.background_check_on = "approved", TODAY - timedelta(days=366)
    await db.commit()
    item = next(i for i in (await call(client, "GET", f"/{team.id}/attention", people["member"])).json()["items"]
                if i["kind"] == "own_background_check")
    assert item["step"] == "renewal" and item["on"] == BG.add_months(TODAY - timedelta(days=366), 12).isoformat()
    page = (await call(client, "GET", f"/{team.id}/members/{rows['mine'].id}", people["member"])).json()
    assert page["background_check_info"]["needed"] == "renewal"
    # With no renew period the same record is done for good.
    await set_policy(db, team, background_check__renew_months=None)
    items = (await call(client, "GET", f"/{team.id}/attention", people["member"])).json()["items"]
    assert not [i for i in items if i["kind"] == "own_background_check"]


async def test_staff_see_counts_by_step_and_only_for_their_scope(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    await set_policy(db, team, background_check__required=True)
    # roster manager's own and the unit manager's records are unknown (nobody set them); mine not_started,
    # theirs sent, trainee unknown. A former and an interested record are never counted.
    await record(db, team, stage="historical", step="not_started")
    await record(db, team, stage="interested", step="not_started")

    def counted(response):
        return next((i for i in response.json()["items"] if i["kind"] == "background_checks"), None)

    whole = counted(await call(client, "GET", f"/{team.id}/attention", people["roster"]))
    assert whole["steps"] == {"unknown": 4, "not_started": 1, "sent": 1} and whole["count"] == 6
    # The unit manager counts only North: their own record, the sent one and the trainee.
    scoped = counted(await call(client, "GET", f"/{team.id}/attention", people["unit"]))
    assert scoped["steps"] == {"unknown": 2, "sent": 1} and scoped["count"] == 3
    # A member without a grant is told nothing about anyone else.
    assert counted(await call(client, "GET", f"/{team.id}/attention", people["north"])) is None


async def test_the_roster_flags_each_record_for_staff_in_scope_only(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    await set_policy(db, team, background_check__required=True)
    flags = {r["id"]: r.get("background_check_needed", "absent")
             for r in (await call(client, "GET", f"/{team.id}/roster", people["roster"])).json()["members"]}
    assert flags[rows["mine"].id] == "not_started" and flags[rows["theirs"].id] == "sent"
    assert flags[rows["trainee"].id] == "unknown"
    # The unit manager's flag is on North's records alone: South's record is read as a bare listing.
    scoped = {r["id"]: r.get("background_check_needed", "absent")
              for r in (await call(client, "GET", f"/{team.id}/roster", people["unit"])).json()["members"]}
    assert scoped[rows["theirs"].id] == "sent" and scoped[rows["mine"].id] == "absent"
    # A teammate's roster carries no background fields at all.
    teammate = (await call(client, "GET", f"/{team.id}/roster", people["north"])).json()["members"]
    assert all("background_check_needed" not in r and "background_check" not in r
               for r in teammate if r["id"] != rows["theirs"].id)
    # Approved clears it.
    profile = await profile_of(db, rows["mine"].id)
    profile.background_check = "approved"
    await db.commit()
    again = {r["id"]: r.get("background_check_needed") for r in (await call(client, "GET", f"/{team.id}/roster", owner)).json()["members"]}
    assert again[rows["mine"].id] is None


async def test_a_step_never_blocks_a_check_in_or_a_net_role(db, client, owner):
    """Nothing reads the step outside the team pages: the record may stay Not started while the member works."""
    import app.permissions as permissions
    import app.routers.check_ins as check_ins
    import inspect
    for module in (permissions, check_ins):
        assert "background_check" not in inspect.getsource(module)


# =============================================================================
# SETTINGS
# =============================================================================

async def test_the_background_settings_validate_and_default_off(db, client, owner, other):
    team, agency, people, rows = await world(db, owner)
    form = TeamLibraryItem(team_id=team.id, kind="link", title="Form", category="form", status="adopted",
                           visibility="members", url="https://example.com/form.pdf", created_at=NOW)
    draft = TeamLibraryItem(team_id=team.id, kind="link", title="Draft form", category="form", status="draft",
                            visibility="members", url="https://example.com/draft.pdf", created_at=NOW)
    staff_only = TeamLibraryItem(team_id=team.id, kind="link", title="Staff form", category="form", status="adopted",
                                 visibility="staff", url="https://example.com/staff.pdf", created_at=NOW)
    elsewhere = await create_team(db, owner, name="Elsewhere")
    foreign = TeamLibraryItem(team_id=elsewhere.id, kind="link", title="Foreign", category="form", status="adopted",
                              visibility="members", url="https://example.com/foreign.pdf", created_at=NOW)
    archived = TeamServedAgency(team_id=team.id, name="Old", kind="other", created_at=NOW, archived_at=NOW)
    db.add_all([form, draft, staff_only, foreign, archived])
    await db.commit()
    listed = {s["key"]: s for s in (await call(client, "GET", f"/{team.id}/settings", owner)).json()}
    assert listed["background_check.required"]["value"] is False
    assert [listed[k]["value"] for k in ("background_check.agency_id", "background_check.form_id",
                                          "background_check.renew_months")] == [None, None, None]
    assert "background_check_required" not in listed

    async def put(key, value, user=owner):
        response = await call(client, "PUT", f"/{team.id}/settings/{key}", user, {"value": value, "version": listed[key]["version"]})
        if response.status_code == 200:
            listed[key] = response.json()
        return response

    assert (await put("background_check.required", 1)).status_code == 422
    assert (await put("background_check.required", True, people["member"])).status_code == 403
    assert (await put("background_check.required", True, people["roster"])).status_code == 403
    assert (await put("background_check.required", True)).json()["value"] is True
    for bad in (0, 121, True, "24"):
        assert (await put("background_check.renew_months", bad)).status_code == 422, bad
    assert (await put("background_check.renew_months", 36)).json()["value"] == 36
    assert (await put("background_check.renew_months", None)).json()["value"] is None
    for bad in (agency.id + 1000, archived.id, "1", True):
        assert (await put("background_check.agency_id", bad)).status_code == 422, bad
    assert (await put("background_check.agency_id", agency.id)).json()["value"] == agency.id
    for bad in (draft.id, staff_only.id, foreign.id, 99999):
        assert (await put("background_check.form_id", bad)).status_code == 422, bad
    assert (await put("background_check.form_id", form.id)).json()["value"] == form.id
    history = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "team.setting_changed"))).all()
    assert history, "a setting change is recorded"


async def test_a_team_with_no_background_rows_reads_the_defaults(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    for row in (await db.scalars(select(TeamPolicySetting).where(
            TeamPolicySetting.team_id == team.id, TeamPolicySetting.key.like("background_check%")))).all():
        await db.delete(row)
    await db.commit()
    assert await BG.load_settings(db, team.id) == BG.BackgroundSettings()
    roster = (await call(client, "GET", f"/{team.id}/roster", owner)).json()["members"]
    assert all("background_check_needed" not in row for row in roster)
    # The first save of one of them creates its row.
    saved = await call(client, "PUT", f"/{team.id}/settings/background_check.required", owner, {"value": True, "version": 1})
    assert saved.status_code == 200 and (await BG.load_settings(db, team.id)).required is True


# =============================================================================
# HISTORY HOLDS THE STEP ONLY
# =============================================================================

async def test_history_names_the_step_and_nothing_else(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    await set_policy(db, team, background_check__required=True)
    await patch(client, team, rows["mine"], people["roster"],
                {"background_check": "approved", "background_check_agency_id": agency.id, "background_check_on": "2024-05-06"})
    events = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "membership.background_check_changed"))).all()
    assert [json.loads(e.details) for e in events] == [{"step": "approved"}]
    # The step's date and agency are part of that one change: no second row listing them.
    assert not (await db.scalars(select(TeamHistory).where(TeamHistory.action == "membership.profile_updated"))).all()
    blob = " ".join(e.details or "" for e in (await db.scalars(select(TeamHistory))).all())
    assert "2024-05-06" not in blob and "Example County EMA" not in blob
    # A date or agency changed on its own is listed by field name, never its value.
    await patch(client, team, rows["mine"], people["roster"], {"background_check_on": "2024-07-08"})
    updated = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "membership.profile_updated"))).all()
    assert [json.loads(e.details) for e in updated] == [{"fields": ["background_check_on"]}]
    # The member's own "I sent the form" is recorded the same way.
    await set_policy(db, team, background_check__required=True)
    done = await call(client, "PATCH", f"/{team.id}/members/{rows['theirs'].id}/profile", people["north"],
                      {"version": 1, "background_check": "submitted"})
    assert done.status_code == 200
    steps = [json.loads(e.details) for e in (await db.scalars(select(TeamHistory).where(
        TeamHistory.action == "membership.background_check_changed").order_by(TeamHistory.id))).all()]
    assert steps == [{"step": "approved"}, {"step": "submitted"}]


# =============================================================================
# EXPORT AND IMPORT
# =============================================================================

async def test_the_export_has_the_step_its_dates_and_checked_by(db, client, owner):
    team, agency, people, rows = await world(db, owner)
    profile = await profile_of(db, rows["mine"].id)
    profile.background_check, profile.background_check_agency_id = "approved", agency.id
    profile.background_check_sent_on, profile.background_check_submitted_on = date(2026, 1, 2), date(2026, 1, 9)
    profile.background_check_on = date(2026, 2, 3)
    await db.commit()
    fields = "name,background_check,background_check_sent_on,background_check_submitted_on,background_check_on,background_check_agency_id"
    response = await call(client, "GET", f"/{team.id}/roster/export.csv?kind=staff&fields={fields}", owner)
    assert response.status_code == 200, response.text
    table = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert table[0] == ["Name", "Background check", "Background check sent", "Background check submitted",
                        "Background check approved", "Checked by"]
    mine = next(row for row in table if row[1] == "Approved")
    assert mine[2:] == ["2026-01-02", "2026-01-09", "2026-02-03", "Example County EMA"]
    # Not-started and unknown read as words, not codes.
    assert {row[1] for row in table[1:]} <= {"Approved", "Sent", "Not started", "Unknown"}
    # The directory download holds none of it.
    refused = await call(client, "GET", f"/{team.id}/roster/export.csv?kind=directory&fields=background_check", owner)
    assert refused.status_code == 422


async def test_the_import_still_reads_yes_and_no_and_the_new_words():
    target = TARGETS["background_check"]
    assert recognize(target, "Yes") == "approved" and recognize(target, " yes ") == "approved"
    assert recognize(target, "No") == "not_started"
    for word, code in (("Approved", "approved"), ("not started", "not_started"), ("Sent", "sent"),
                       ("Submitted", "submitted"), ("Unknown", "unknown")):
        assert recognize(target, word) == code
    assert recognize(target, "Rejected") is None
    assert TARGETS["background_check_on"].label == "Background check approved"
    from app.teams.imports.targets import suggest_columns
    assert suggest_columns(["Background check date", "Background check sent"]) == {
        "Background check date": "background_check_on", "Background check sent": "background_check_sent_on"}


async def test_an_import_writes_the_step_and_dates_from_an_old_file(client, db):
    from tests.test_teams_import import csv_bytes, make_team, make_user as import_user, mapped, rows_of, commit
    from tests.test_teams_import_gate import keyed, profile_of as gate_profile
    owner = await import_user(db, "owner")
    team = await make_team(db, owner)
    yes = await keyed(db, team, "y", first_name="Yan")
    no = await keyed(db, team, "n", first_name="Nan")
    data = csv_bytes("Key,BG,BG on", "y,Yes,2025-01-20", "n,No,")
    batch = await mapped(client, team, owner, data, {"Key": "key", "BG": "background_check", "BG on": "background_check_on"})
    await rows_of(client, team, owner, batch["id"])
    await commit(client, team, owner, batch)
    db.expunge_all()
    approved = await gate_profile(db, yes.id)
    assert (approved.background_check, approved.background_check_on) == ("approved", date(2025, 1, 20))
    assert (await gate_profile(db, no.id)).background_check == "not_started"
