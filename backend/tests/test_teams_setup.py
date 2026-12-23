"""Guided setup, hints and the decision log (TEAM-MANAGEMENT-NOTES.md 5.20):
who may do what, that a hint changes no write, and that a team that never
opens Setup is unchanged by it."""
import json
import re
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select

from app.models import (
    AuditEvent, TeamAppointment, TeamGrant, TeamHistory, TeamMemberProfile, TeamMembership,
    TeamSetup, TeamUnit,
)
from app.teams import hints as H
from app.teams.constants import COUNTRY_CODES, PROGRAMS
from app.teams.policy import REGISTER
from app.teams.service import create_team
from app.teams.setup import BACKUP_LEADER_TITLE, SETUP_STEPS, backup_leader
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src" / "utils"


async def _call(client, method, path, user, body=None):
    kwargs = {"headers": auth_headers(user)} if user is not None else {}
    if body is not None:
        kwargs["json"] = body
    return await client.request(method, "/api/teams" + path, **kwargs)


async def _ok(client, method, path, user, body=None):
    response = await _call(client, method, path, user, body)
    assert response.status_code < 300, (method, path, response.text)
    return response.json() if response.content else None


async def _member(db, team, user=None, stage="active", grant=None, unit=None, **profile):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, created_at=NOW)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, **profile))
    if grant:
        db.add(TeamGrant(membership_id=member.id, kind=grant, unit_id=unit.id if unit else None, granted_at=NOW))
    await db.commit()
    return member


@pytest_asyncio.fixture()
async def team(db, owner):
    """An ARES and CERT team in the US, so every hint applies."""
    made = await create_team(db, owner, name="County", country="US", programs=["ares", "cert"])
    await db.commit()
    return made


# ========== THE CATALOG ==========

async def test_every_hint_is_complete_and_attached_to_something_real():
    keys = [h.key for h in H.CATALOG]
    assert len(keys) == len(set(keys))
    assert {h.strength for h in H.CATALOG} == set(H.STRENGTHS)  # one of each at least
    for h in H.CATALOG:
        assert h.attaches_to in REGISTER or h.attaches_to in SETUP_STEPS, h.key
        assert h.programs and set(h.programs) <= set(PROGRAMS), h.key
        assert set(h.countries) <= COUNTRY_CODES, h.key
        assert h.text and h.source_title and h.edition and h.url.startswith("https://"), h.key
        assert h.reviewed <= date.today() + timedelta(days=1), h.key
    # A decision names one hint, so two may not share a setting for the same team.
    attached = [h.attaches_to for h in H.CATALOG]
    assert len(attached) == len(set(attached))


async def test_hints_follow_program_and_country():
    assert H.hints_for([], "US") == []
    assert H.hints_for(["club"], "US") == []
    assert H.hints_for(["ares"], "CA") == [] == H.hints_for(["ares"], None)
    assert {"ares" in h.programs for h in H.hints_for(["ares"], "US")} == {True}
    assert {h.key for h in H.hints_for(["cert"], "US")} == {h.key for h in H.CATALOG if "cert" in h.programs}


async def test_an_old_hint_says_so():
    hint = H.CATALOG[0]
    assert not H.is_stale(hint, hint.reviewed + timedelta(days=365))
    assert H.is_stale(hint, hint.reviewed + timedelta(days=366))
    assert H.hint_response(replace(hint, reviewed=date(2020, 1, 1)))["stale"] is True


async def test_a_team_with_no_program_sees_no_hints(client, db, owner, team):
    listed = await _ok(client, "GET", f"/{team.id}/hints", owner)
    assert [h["key"] for h in listed["hints"]] == [h.key for h in H.CATALOG]
    team.programs = "[]"
    await db.commit()
    assert (await _ok(client, "GET", f"/{team.id}/hints", owner))["hints"] == []


# ========== HINTS ENFORCE NOTHING ==========

# For every setting with a hint: a value that saves and one the setting's own rule refuses.
VALUES = {
    "unit_level_names": (["Zone", "Town"], []),
    "roster_visible_to_members": (False, "no"),
    "tag_board.who_may_open": ("staff", "nobody"),
    "retention.tag_whereabouts_days": (None, 5),
}


def _plain(value):
    """A response without the ids and times that differ between two teams."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items() if not k.endswith("_at") and k not in ("id", "name")
                and not k.endswith("_id")}
    return [_plain(v) for v in value] if isinstance(value, list) else value


async def _every_write(client, db, owner, other, name):
    """Every save a hint is attached to, good and bad, on a fresh team; what
    each answered and what the team holds afterwards."""
    team = await create_team(db, owner, name=name, country="US", programs=["ares", "cert"])
    member = await _member(db, team, other)
    team_id, member_id = team.id, member.id
    results = []

    async def send(method, path, user, body):
        response = await _call(client, method, f"/{team_id}{path}", user, body)
        results.append((method, path.replace(str(member_id), "M"), response.status_code,
                        _plain(response.json()) if response.status_code < 300 and response.content else response.text))

    for key, (good, bad) in VALUES.items():
        await send("PUT", f"/settings/{key}", owner, {"version": 1, "value": bad})
        await send("PUT", f"/settings/{key}", other, {"version": 1, "value": good})  # a plain member
        await send("PUT", f"/settings/{key}", owner, {"version": 9, "value": good})
        await send("PUT", f"/settings/{key}", owner, {"version": 1, "value": good})
        await send("PUT", f"/settings/{key}", owner, {"version": 2, "value": good, "reason": "We do it differently."})
    await send("PUT", "/training/start", other, {"version": 1, "start": "blank"})
    await send("PUT", "/training/start", owner, {"version": 1, "start": "ares_task_book"})
    await send("PUT", "/training/start", owner, {"version": 2, "start": "blank", "reason": "Our own list."})
    await send("PATCH", "", other, {"version": 1, "programs": ["ares"]})
    await send("PATCH", "", owner, {"version": 1, "programs": ["ares"]})
    title = {"title": "EC", "appointed_by": "Nobody in particular", "starts_on": "2026-12-01"}
    await send("POST", f"/members/{member_id}/appointments", other, {"version": 1, **title})
    await send("POST", f"/members/{member_id}/appointments", owner, {"version": 1, **title})
    await send("POST", f"/members/{member_id}/appointments", owner, {"version": 2, "title": BACKUP_LEADER_TITLE})
    settings = _plain(await _ok(client, "GET", f"/{team_id}/settings", owner))
    actions = {who.callsign: (await _ok(client, "GET", f"/{team_id}", who))["actions"] for who in (owner, other)}
    return results, settings, actions


async def test_no_hint_changes_what_any_write_does(client, db, owner, other, monkeypatch):
    covered = set(VALUES) | {"training.start", "backup_leader", "appointment", "programs"}
    assert {h.attaches_to for h in H.CATALOG} == covered, "add the new hint's write to _every_write"
    with_hints = await _every_write(client, db, owner, other, "With hints")
    # A hint of each strength in turn on every subject, then no hints at all.
    for strength in H.STRENGTHS:
        monkeypatch.setattr(H, "CATALOG", tuple(replace(h, strength=strength) for h in H.CATALOG))
        assert await _every_write(client, db, owner, other, f"All {strength}") == with_hints
    monkeypatch.setattr(H, "CATALOG", ())
    assert await _every_write(client, db, owner, other, "Without hints") == with_hints
    # The comparison means something only if good writes saved and bad ones were refused.
    codes = [status for _, _, status, _ in with_hints[0]]
    assert {200, 201, 403, 409, 422} <= set(codes)


# ========== WHO MAY ==========

SETUP_CALLS = [("GET", "/setup", None), ("PUT", "/setup/steps/names", {"status": "done"}), ("POST", "/setup/dismiss", None)]
STAFF_READS = [("GET", "/hints", None), ("GET", "/decisions", None)]


@pytest.mark.parametrize("viewer,setup,reads", [
    ("administrator", 200, 200), ("whole_team_manager", 403, 200), ("unit_manager", 403, 200), ("member", 403, 403),
    ("titled", 403, 403), ("library_editor", 403, 403), ("former_admin", 404, 404), ("stranger", 404, 404),
    ("guest", 404, 404), ("support", 403, 200),
])
async def test_who_may_use_setup_and_read_decisions(client, db, team, other, admin, viewer, setup, reads):
    unit = TeamUnit(team_id=team.id, name="North", created_at=NOW)
    db.add(unit)
    await db.flush()
    grants = {"administrator": "team_admin", "whole_team_manager": "roster_manager", "unit_manager": "roster_manager",
              "library_editor": "library_editor", "former_admin": "team_admin"}
    if viewer not in ("stranger", "guest", "support"):
        member = await _member(db, team, other, "historical" if viewer == "former_admin" else "active",
                               grants.get(viewer), unit if viewer == "unit_manager" else None)
        if viewer == "titled":
            db.add_all([TeamAppointment(membership_id=member.id, title=t, created_at=NOW) for t in ("EC", BACKUP_LEADER_TITLE)])
            await db.commit()
    user = {"guest": None, "support": admin}.get(viewer, other)
    for calls, expected in ((SETUP_CALLS, setup), (STAFF_READS, reads)):
        for method, path, body in calls:
            response = await _call(client, method, f"/{team.id}{path}", user, body)
            wanted = 204 if expected == 200 and path == "/setup/dismiss" else expected
            assert response.status_code == wanted, (viewer, path, response.text)
    # The flags the app gates on agree with the routes.
    page = await _call(client, "GET", f"/{team.id}", user)
    if page.status_code == 200:
        body = page.json()
        assert body["actions"]["see_setup"] is (setup == 200)
        assert body["actions"]["see_decisions"] is (reads == 200)
        assert ("setup_unfinished" in body) is (setup == 200)
    if viewer == "support":
        what = {json.loads(e.details)["what"] for e in (await db.scalars(select(AuditEvent))).all()}
        assert {"hints", "decisions"} <= what


async def test_the_decision_log_cannot_be_changed(client, team, owner):
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert (await _call(client, method, f"/{team.id}/decisions", owner, {})).status_code == 405


async def test_an_archived_team_is_read_only(client, db, team, owner):
    await _ok(client, "PUT", f"/{team.id}/setup/steps/names", owner, {"status": "done"})
    await _ok(client, "POST", f"/{team.id}/archive", owner, {"version": 1})
    state = await _ok(client, "GET", f"/{team.id}/setup", owner)
    assert state["may_change"] is False and state["steps"][3] == {"key": "names", "status": "done"}
    assert "setup_unfinished" not in await _ok(client, "GET", f"/{team.id}", owner)
    for method, path, body in SETUP_CALLS[1:]:
        assert (await _call(client, method, f"/{team.id}{path}", owner, body)).status_code == 403


# ========== PROGRESS ==========

async def test_progress_is_the_teams_and_finishing_ends_the_offer(client, db, team, owner, other):
    await _member(db, team, other, grant="team_admin")
    path = f"/{team.id}/setup"
    first = await _ok(client, "GET", path, owner)
    assert [s["key"] for s in first["steps"]] == list(SETUP_STEPS)
    assert {s["status"] for s in first["steps"]} == {None}
    assert first["backup"] is None and first["may_change"] is True

    await _ok(client, "PUT", f"{path}/steps/names", owner, {"status": "done"})
    # Someone else skipping past a finished step leaves it done, and sees what the first did.
    state = await _ok(client, "PUT", f"{path}/steps/names", other, {"status": "skipped"})
    assert state["steps"][3]["status"] == "done"
    for step in SETUP_STEPS[:-1]:
        state = await _ok(client, "PUT", f"{path}/steps/{step}", other, {"status": "skipped"})
    assert state["finished"] is False
    assert (await _ok(client, "GET", f"/{team.id}", owner))["setup_unfinished"] is True
    state = await _ok(client, "PUT", f"{path}/steps/{SETUP_STEPS[-1]}", other, {"status": "skipped"})
    assert state["finished"] is True
    assert (await _ok(client, "GET", f"/{team.id}", owner))["setup_unfinished"] is False
    # A skipped step can be done later.
    state = await _ok(client, "PUT", f"{path}/steps/training", owner, {"status": "done"})
    assert state["steps"][-1]["status"] == "done"
    assert await db.scalar(select(func.count()).select_from(TeamSetup)) == 1
    for step, body in (("invented", {"status": "done"}), ("names", {"status": "later"})):
        assert (await _call(client, "PUT", f"{path}/steps/{step}", owner, body)).status_code == 422


async def test_dismissing_is_for_the_whole_team_and_setup_still_opens(client, db, team, owner, other):
    await _member(db, team, other, grant="team_admin")
    await _ok(client, "POST", f"/{team.id}/setup/dismiss", owner)
    assert (await _ok(client, "GET", f"/{team.id}", other))["setup_unfinished"] is False
    state = await _ok(client, "GET", f"/{team.id}/setup", other)
    assert state["dismissed"] is True and state["may_change"] is True


@pytest.mark.parametrize("kind", ["team", "section"])
async def test_a_team_that_never_opens_setup_is_the_same_as_one_that_went_through_it(client, db, owner, kind):
    never = await create_team(db, owner, name="Never", kind=kind, country="US", programs=["ares"])
    through = await create_team(db, owner, name="Through", kind=kind, country="US", programs=["ares"])
    await db.commit()
    ids = never.id, through.id
    for step in SETUP_STEPS:
        await _ok(client, "PUT", f"/{ids[1]}/setup/steps/{step}", owner, {"status": "skipped"})
    # Reading the team, its settings and its hints leaves no progress row behind.
    settings = [_plain(await _ok(client, "GET", f"/{id_}/settings", owner)) for id_ in ids]
    pages = [_plain(await _ok(client, "GET", f"/{id_}", owner)) for id_ in ids]
    await _ok(client, "GET", f"/{ids[0]}/hints", owner)
    assert settings[0] == settings[1]
    assert all(s["value"] == s["default"] for s in settings[0])
    assert [p.pop("setup_unfinished") for p in pages] == [True, False]
    assert pages[0] == pages[1]
    assert (await db.scalars(select(TeamSetup.team_id))).all() == [ids[1]]
    # Going through it wrote nothing else.
    rows = (await db.execute(select(TeamHistory.team_id, TeamHistory.action))).all()
    assert sorted(rows) == sorted((id_, "team.created") for id_ in ids)


# ========== BACKUP LEADER ==========

async def _name_backup(client, team_id, member_id, user, version=1, **extra):
    return await _call(client, "POST", f"/{team_id}/members/{member_id}/appointments", user,
                       {"version": version, "title": BACKUP_LEADER_TITLE, **extra})


async def test_a_backup_leader_is_recorded_and_gets_no_rights(client, db, team, owner, other):
    member = await _member(db, team, other)
    before = (await _ok(client, "GET", f"/{team.id}", other))["actions"]
    assert (await _name_backup(client, team.id, member.id, other)).status_code == 403
    assert (await _name_backup(client, team.id, member.id, owner)).status_code == 201
    backup = (await _ok(client, "GET", f"/{team.id}/setup", owner))["backup"]
    assert backup["membership_id"] == member.id and backup["callsign"] == "KC1OTH"
    assert (await _ok(client, "GET", f"/{team.id}", other))["actions"] == before
    # The backup can't give themselves, or anyone, a permission.
    for method, path, body in [("POST", "/grants", {"membership_id": member.id, "kind": "team_admin"}),
                               ("PUT", "/settings/needs_attention_days", {"version": 1, "value": 10}), *SETUP_CALLS]:
        assert (await _call(client, method, f"/{team.id}{path}", other, body)).status_code == 403
    # Control: the administrator asks for it separately, and then it works.
    await _ok(client, "POST", f"/{team.id}/grants", owner, {"membership_id": member.id, "kind": "team_admin"})
    assert (await _call(client, "GET", f"/{team.id}/setup", other)).status_code == 200


async def test_replacing_ending_and_leaving(client, db, team, owner, other):
    first, second = await _member(db, team, other), await _member(db, team, first_name="Pat")
    today = datetime.now(timezone.utc).date()
    one = (await _name_backup(client, team.id, first.id, owner, starts_on=str(today))).json()
    two = (await _name_backup(client, team.id, second.id, owner)).json()
    assert (await backup_leader(db, team.id))["membership_id"] == second.id
    # Ending the newer one today brings back the one still open; ending both leaves none.
    end = f"/{team.id}/members/{{}}/appointments/{{}}/end"
    await _ok(client, "POST", end.format(second.id, two["id"]), owner, {"version": two["version"], "ends_on": str(today)})
    assert (await backup_leader(db, team.id))["membership_id"] == first.id
    member = await db.get(TeamMembership, first.id)
    member.stage = "historical"
    await db.commit()
    assert await backup_leader(db, team.id) is None
    member.stage = "active"
    await db.commit()
    await _ok(client, "POST", end.format(first.id, one["id"]), owner, {"version": one["version"], "ends_on": str(today)})
    assert await backup_leader(db, team.id) is None


async def test_a_title_waiting_for_review_or_in_the_future_is_not_the_backup(db, team, other):
    member = await _member(db, team, other)
    db.add_all([
        TeamAppointment(membership_id=member.id, title=BACKUP_LEADER_TITLE, created_at=NOW, pending_since=NOW),
        TeamAppointment(membership_id=member.id, title=BACKUP_LEADER_TITLE, created_at=NOW,
                        starts_on=NOW.date() + timedelta(days=2)),
        TeamAppointment(membership_id=member.id, title="Assistant EC", created_at=NOW),
    ])
    await db.commit()
    assert await backup_leader(db, team.id) is None
    db.add(TeamAppointment(membership_id=member.id, title=" backup LEADER ", created_at=NOW))
    await db.commit()
    assert (await backup_leader(db, team.id))["membership_id"] == member.id


async def test_a_backup_is_not_put_on_the_sections_leadership_list(client, db, team, owner, other):
    member = await _member(db, team, other, share_with_section=True)
    await _name_backup(client, team.id, member.id, owner)
    share = await _ok(client, "GET", f"/{team.id}/section-share", owner)
    assert share["leadership"] == []
    db.add(TeamAppointment(membership_id=member.id, title="AEC", created_at=NOW))
    await db.commit()
    share = await _ok(client, "GET", f"/{team.id}/section-share", owner)
    assert [p["callsign"] for p in share["leadership"]] == ["KC1OTH"]


# ========== DECISIONS ==========

async def _set(client, team, user, key, value, version, **extra):
    return await _ok(client, "PUT", f"/{team.id}/settings/{key}", user, {"version": version, "value": value, **extra})


async def test_decisions_keep_the_value_the_hint_and_the_reason(client, db, team, owner, monkeypatch):
    key = "tag_board.who_may_open"
    await _set(client, team, owner, key, "staff", 1, reason="  Our EMA asks for it. ")
    await _set(client, team, owner, "needs_attention_days", 10, 1)  # no hint, no reason: not a decision
    await _set(client, team, owner, key, "members", 2)  # a hint, no reason: still a decision
    await _set(client, team, owner, key, "members", 3, reason="Kept on purpose.")
    # The catalog moves on; the log keeps the edition each decision was made beside.
    monkeypatch.setattr(H, "CATALOG", tuple(replace(h, edition="July 2030", text="New words.") for h in H.CATALOG))
    entries = (await _ok(client, "GET", f"/{team.id}/decisions", owner))["entries"]
    assert [(e["previous"], e["value"], e["reason"]) for e in entries] == [
        ("members", "members", "Kept on purpose."), ("staff", "members", None), ("members", "staff", "Our EMA asks for it."),
    ]
    assert {e["hint"]["edition"] for e in entries} == {"July 2025"}
    assert entries[0]["label"] == "Who may start an activity" and entries[0]["actor_label"] == "KC1OWN"


async def test_a_training_start_is_a_decision(client, team, owner):
    await _ok(client, "PUT", f"/{team.id}/training/start", owner,
              {"version": 1, "start": "blank", "reason": "Our county sets the list."})
    entry, = (await _ok(client, "GET", f"/{team.id}/decisions", owner))["entries"]
    assert (entry["setting"], entry["previous"], entry["value"]) == ("training.start", None, "blank")
    assert entry["hint"]["strength"] == "delegated" and entry["reason"] == "Our county sets the list."


async def test_a_team_with_no_program_logs_only_what_it_explains(client, db, team, owner):
    team.programs = "[]"
    await db.commit()
    await _set(client, team, owner, "tag_board.who_may_open", "staff", 1)
    await _set(client, team, owner, "roster_visible_to_members", False, 1, reason="Asked by members.")
    entry, = (await _ok(client, "GET", f"/{team.id}/decisions", owner))["entries"]
    assert entry["hint"] is None and entry["reason"] == "Asked by members."
    # The history row of a plain save is what it was before decisions existed.
    row = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "team.setting_changed")
                            .order_by(TeamHistory.id))).first()
    assert json.loads(row.details) == {"changes": {"tag_board.who_may_open": ["members", "staff"]}}


async def test_decisions_page_and_stay_with_their_team(client, db, team, owner):
    another = await create_team(db, owner, name="Another", country="US", programs=["ares"])
    await db.commit()
    await _set(client, another, owner, "tag_board.who_may_open", "staff", 1, reason="Theirs")
    # Text that looks like the marker is still only text.
    await _set(client, team, owner, "needs_attention_days", 5, 1, reason='"decision": {"setting": "x"}')
    for version, value in enumerate(("staff", "members", "staff"), 1):
        await _set(client, team, owner, "tag_board.who_may_open", value, version)
    first = await _ok(client, "GET", f"/{team.id}/decisions?limit=3", owner)
    last = await _ok(client, "GET", f"/{team.id}/decisions?limit=3&before_id={first['next_before_id']}", owner)
    assert len(first["entries"]) == 3 and last["next_before_id"] is None
    assert [e["reason"] for e in last["entries"]] == ['"decision": {"setting": "x"}']


async def test_the_team_page_says_when_there_are_decisions_to_read(client, db, team, owner, other, admin):
    """has_decisions draws the Decisions button: sent to team staff only, and
    true once the log has an entry."""
    manager = await _member(db, team, other, grant="roster_manager")
    for user in (owner, other):
        assert (await _ok(client, "GET", f"/{team.id}", user))["has_decisions"] is False
    # A saved setting with no hint and no reason is history, not a decision.
    await _set(client, team, owner, "needs_attention_days", 10, 1)
    assert (await _ok(client, "GET", f"/{team.id}", other))["has_decisions"] is False
    await _set(client, team, owner, "tag_board.who_may_open", "staff", 1)
    for user in (owner, other, admin):
        assert (await _ok(client, "GET", f"/{team.id}", user))["has_decisions"] is True
    # The same person without the permission is a member and isn't told.
    await db.execute(delete(TeamGrant).where(TeamGrant.membership_id == manager.id))
    await db.commit()
    assert "has_decisions" not in await _ok(client, "GET", f"/{team.id}", other)


async def test_a_reason_has_a_length_limit(client, team, owner):
    response = await _call(client, "PUT", f"/{team.id}/settings/needs_attention_days", owner,
                           {"version": 1, "value": 5, "reason": "x" * 501})
    assert response.status_code == 422


# ========== THE REGISTER ==========

async def test_every_register_key_is_on_a_screen_or_deliberately_hidden():
    """A new setting fails here until it is in a Settings section, a Setup
    step, the Section tab's switches, Keeping records, or HIDDEN_SETTINGS."""
    settings_page = (FRONTEND / "teams.ts").read_text()
    setup_page = (FRONTEND / "teamSetup.ts").read_text()

    def quoted(text, start, end):
        return set(re.findall(r"'([a-z_]+(?:\.[a-z_]+)?)'", text[text.index(start):text.index(end, text.index(start))]))

    hidden = quoted(settings_page, "const HIDDEN_SETTINGS", "]);")
    sections = quoted(settings_page, "export const SETTING_SECTIONS", "\n];") | quoted(
        settings_page, "export const BACKGROUND_SETTING_KEYS", "];")
    steps = quoted(setup_page, "export const SETUP_STEPS", "\n];")
    patterned = {k for k in REGISTER if k.startswith(("retention.", "section_share."))}
    assert hidden <= set(REGISTER)
    assert set(REGISTER) - hidden - sections - steps - patterned == set()
    # Setup offers nothing the Settings page hides, other than the training start it links to.
    assert steps & hidden == {"training.start"}
    # Every step the server knows has a screen, in the same order.
    assert re.findall(r"key: '([a-z_]+)'", setup_page) == list(SETUP_STEPS)
