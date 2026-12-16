"""Saved roster views (roadmap M3-5, TM-04): a team's named roster questions.

Who lists them is access.may_see_saved_views (roster staff, and a support
administrator whose read is logged); who saves one is access.may_save_view
(roster staff, team not archived); who changes or deletes one is
access.may_change_saved_view (whoever saved it, or a team administrator).
These tests check that matrix on every route, that a view never widens what
its runner may search (a unit manager running a view saved by the team
administrator searches only their units), that the stored search is
validated by the very schema the station search reads, name uniqueness and
the limit, versions, and that the history holds the name only.

Synthetic data only: example.com addresses, invented callsigns.
"""
import json
from types import SimpleNamespace
from urllib.parse import quote

import pytest
from sqlalchemy import select

from app.models import AuditEvent, TeamHistory, TeamMembership, TeamSavedView, TeamStationCombination, TeamStationConfig
from app.teams.saved_views import MAX_VIEWS
from app.teams.service import create_team
from tests.test_teams_custom_fields import NOW, build, call

pytestmark = pytest.mark.asyncio

# Only on the views' searches: it must never reach the history.
SEARCH = {"lines": [{"kinds": [], "band": "70cm", "mode": "FM voice", "function": None, "path": None, "power": None,
                     "min_watts": None}], "join": "all", "tested": False, "reviewed": False,
          "include": [], "training": None}
ROSTER_STAFF = ("team_admin", "roster_mgr", "unit_in", "unit_out")
NOT_STAFF = ("member", "teammate", "section_lead", "stranger", "guest")


def _id(users, key):
    user = users.get(key)
    return SimpleNamespace(id=user.id) if user is not None else None


async def _save(client, team_id, user, name="HF net control", **extra):
    body = {"name": name, "builtin": "deployable", "search": SEARCH, **extra}
    return await call(client, "POST", f"/{team_id}/roster/views", user, body)


# ========== WHO LISTS ==========
# viewer: (status, may_save)
LIST = {
    "team_admin": (200, True), "roster_mgr": (200, True), "unit_in": (200, True), "unit_out": (200, True),
    "support": (200, False),
    "member": (403, None), "teammate": (403, None), "section_lead": (403, None), "stranger": (403, None),
    "guest": (403, None),
}


@pytest.mark.parametrize("viewer", sorted(LIST))
async def test_list_access_matrix(client, db, owner, viewer):
    team, _, users, _ = await build(db, owner)
    team_id = team.id
    created = await _save(client, team_id, owner, name="Secret view name")
    assert created.status_code == 201, created.text
    response = await call(client, "GET", f"/{team_id}/roster/views", users.get(viewer))
    status, may_save = LIST[viewer]
    assert response.status_code == status, response.text
    if status != 200:
        assert "Secret view name" not in response.text and "70cm" not in response.text
        return
    body = response.json()
    assert body["may_save"] is may_save and body["limit"] == MAX_VIEWS
    [view] = body["views"]
    assert view["name"] == "Secret view name" and view["search"] == SEARCH and view["saved_by"] == users["team_admin"].callsign
    if viewer == "support":
        assert "team.support_read" in (await db.scalars(select(AuditEvent.action))).all()


async def test_a_team_with_no_views_lists_nothing(client, db, owner):
    team, _, users, _ = await build(db, owner)
    body = (await call(client, "GET", f"/{team.id}/roster/views", owner)).json()
    assert body == {"views": [], "may_save": True, "limit": MAX_VIEWS}


async def test_views_are_the_teams_not_private(client, db, owner):
    team, _, users, _ = await build(db, owner)
    saved = await _save(client, team.id, users["unit_in"], name="From a unit manager")
    assert saved.status_code == 201
    for viewer in ROSTER_STAFF:
        names = [v["name"] for v in (await call(client, "GET", f"/{team.id}/roster/views", users[viewer])).json()["views"]]
        assert names == ["From a unit manager"], viewer


async def test_a_view_of_another_team_is_not_found_here(client, db, owner):
    team, _, users, _ = await build(db, owner)
    other = await create_team(db, users["stranger"], name="Other team")
    await db.commit()
    saved = (await _save(client, other.id, users["stranger"], name="Theirs")).json()
    assert [v["name"] for v in (await call(client, "GET", f"/{team.id}/roster/views", owner)).json()["views"]] == []
    for method, body in (("PATCH", {"version": 1, "name": "Mine"}), ("DELETE", {"version": 1})):
        response = await call(client, method, f"/{team.id}/roster/views/{saved['id']}", owner, body)
        assert response.status_code == 404, (method, response.text)
    assert (await db.get(TeamSavedView, saved["id"])).name == "Theirs"


# ========== WHO SAVES ==========

@pytest.mark.parametrize("viewer", sorted(ROSTER_STAFF + NOT_STAFF + ("support",)))
async def test_who_may_save(client, db, owner, viewer):
    team, _, users, _ = await build(db, owner)
    response = await _save(client, team.id, users.get(viewer))
    if viewer in ROSTER_STAFF:
        assert response.status_code == 201, response.text
        assert response.json()["can_change"] is True and response.json()["saved_by"] == users[viewer].callsign
    else:
        assert response.status_code in (401, 403, 404), (viewer, response.status_code)
        assert (await db.scalars(select(TeamSavedView))).all() == []


async def test_an_archived_team_still_lists_but_refuses_saving(client, db, owner):
    team, _, users, _ = await build(db, owner)
    view_id = (await _save(client, team.id, owner)).json()["id"]
    team.archived_at = NOW
    await db.commit()
    listed = await call(client, "GET", f"/{team.id}/roster/views", owner)
    assert listed.status_code == 200 and listed.json()["may_save"] is False and listed.json()["views"][0]["can_change"] is False
    assert (await _save(client, team.id, owner, name="New")).status_code == 403
    assert (await call(client, "PATCH", f"/{team.id}/roster/views/{view_id}", owner, {"version": 1, "name": "X"})).status_code == 403
    assert (await call(client, "DELETE", f"/{team.id}/roster/views/{view_id}", owner, {"version": 1})).status_code == 403


# ========== WHO CHANGES ==========
# Saved by `saver`; `changer` tries to rename and then delete it. Allowed: the saver, or a team administrator.
CHANGE = [
    ("unit_in", "unit_in", True), ("roster_mgr", "roster_mgr", True), ("team_admin", "team_admin", True),
    ("unit_in", "team_admin", True), ("roster_mgr", "team_admin", True),
    ("team_admin", "unit_in", False), ("team_admin", "roster_mgr", False), ("unit_in", "roster_mgr", False),
    ("unit_in", "unit_out", False), ("roster_mgr", "unit_in", False),
    ("unit_in", "member", False), ("unit_in", "teammate", False), ("unit_in", "section_lead", False),
    ("unit_in", "stranger", False), ("unit_in", "support", False), ("unit_in", "guest", False),
]


@pytest.mark.parametrize("saver,changer,allowed", CHANGE)
async def test_who_may_change_or_delete(client, db, owner, saver, changer, allowed):
    team, _, users, _ = await build(db, owner)
    saved = (await _save(client, team.id, users[saver] if saver != "team_admin" else owner)).json()
    view_id = saved["id"]
    actor = _id(users, changer)
    renamed = await call(client, "PATCH", f"/{team.id}/roster/views/{view_id}", actor, {"version": 1, "name": "Renamed"})
    if allowed:
        assert renamed.status_code == 200, renamed.text
        assert renamed.json()["name"] == "Renamed" and renamed.json()["version"] == 2
        removed = await call(client, "DELETE", f"/{team.id}/roster/views/{view_id}", actor, {"version": 2})
        assert removed.status_code == 204, removed.text
        assert await db.scalar(select(TeamSavedView.id).where(TeamSavedView.id == view_id)) is None
    else:
        assert renamed.status_code in (401, 403, 404), renamed.text
        removed = await call(client, "DELETE", f"/{team.id}/roster/views/{view_id}", actor, {"version": 1})
        assert removed.status_code in (401, 403, 404), removed.text
        db.expire_all()
        view = await db.get(TeamSavedView, view_id)
        assert view.name == "HF net control" and view.version == 1


async def test_can_change_in_the_list_follows_who_is_asking(client, db, owner):
    team, _, users, _ = await build(db, owner)
    await _save(client, team.id, users["unit_in"], name="By unit manager")
    await _save(client, team.id, owner, name="By administrator")
    seen = {}
    for viewer in ("team_admin", "unit_in", "roster_mgr"):
        views = (await call(client, "GET", f"/{team.id}/roster/views", users[viewer])).json()["views"]
        seen[viewer] = {v["name"]: v["can_change"] for v in views}
    assert seen["team_admin"] == {"By administrator": True, "By unit manager": True}
    assert seen["unit_in"] == {"By administrator": False, "By unit manager": True}
    assert seen["roster_mgr"] == {"By administrator": False, "By unit manager": False}


async def test_a_saver_who_lost_roster_access_cannot_change_their_view(client, db, owner):
    team, _, users, _ = await build(db, owner)
    view_id = (await _save(client, team.id, users["unit_in"])).json()["id"]
    from app.models import TeamGrant
    for grant in (await db.scalars(select(TeamGrant).where(TeamGrant.membership_id == (await db.scalar(
            select(TeamMembership.id).where(TeamMembership.user_id == users["unit_in"].id)))))).all():
        await db.delete(grant)
    await db.commit()
    response = await call(client, "PATCH", f"/{team.id}/roster/views/{view_id}", _id(users, "unit_in"), {"version": 1, "name": "X"})
    assert response.status_code == 403


# ========== A VIEW NEVER WIDENS WHAT ITS RUNNER SEES ==========

async def _station(db, membership_id, name):
    station = TeamStationConfig(membership_id=membership_id, kind="home", name=name, bands='["70cm"]', modes='["FM voice"]',
                                power_sources="[]", created_at=NOW)
    db.add(station)
    await db.flush()
    db.add(TeamStationCombination(station_id=station.id, band="70cm", mode="FM voice", created_at=NOW))


async def _run(client, team_id, user, view):
    """What the roster page does: send the view's own search to the station search."""
    return await call(client, "GET", f"/{team_id}/roster/station-search?q={quote(json.dumps(view['search']))}", user)


async def test_a_unit_manager_running_the_admins_view_sees_only_their_units(client, db, owner):
    team, target, users, _ = await build(db, owner)
    north, south = target.id, await db.scalar(select(TeamMembership.id).where(TeamMembership.user_id == users["unit_out"].id))
    await _station(db, north, "North 70cm")
    await _station(db, south, "South 70cm")
    await db.commit()
    await _save(client, team.id, owner, name="70 cm FM")
    ran = {}
    for viewer in ("team_admin", "unit_in"):
        [view] = (await call(client, "GET", f"/{team.id}/roster/views", users[viewer])).json()["views"]
        answer = (await _run(client, team.id, users[viewer], view)).json()
        ran[viewer] = ({m["membership_id"] for m in answer["members"] if m["group"] == "matches"}, answer["not_searched"])
    assert ran["team_admin"][0] == {north, south} and ran["team_admin"][1] == 0
    assert ran["unit_in"][0] == {north} and ran["unit_in"][1] >= 1
    # The saved record holds no member: nothing from a station or a person is in the view.
    stored = (await db.scalars(select(TeamSavedView))).all()
    assert all("North 70cm" not in (v.search or "") and "South 70cm" not in (v.search or "") for v in stored)


# ========== THE SHARED SEARCH SCHEMA ==========
BAD_SEARCHES = [
    {"lines": [{"band": "999m"}]},
    {"lines": []},
    {"lines": [{}]},
    {"lines": [{"band": "2m"}], "bogus": 1},
    {"lines": [{"band": "2m", "min_watts": 5000}]},
    {"lines": [{"band": "2m"}], "join": "some"},
    {"lines": [{"band": "2m"}], "include": ["active"]},
    {"lines": [{"band": "2m"}], "training": "never"},
    {"lines": [{"band": "2m"}] * 11},
]


@pytest.mark.parametrize("search", BAD_SEARCHES, ids=lambda s: json.dumps(s)[:60])
async def test_an_invalid_search_is_refused_by_the_station_searchs_own_schema(client, db, owner, search):
    team, _, users, _ = await build(db, owner)
    # Whatever the station search refuses, a view refuses with the same status.
    live = await call(client, "GET", f"/{team.id}/roster/station-search?q={quote(json.dumps(search))}", owner)
    assert live.status_code == 422
    assert (await _save(client, team.id, owner, search=search)).status_code == 422
    view_id = (await _save(client, team.id, owner, name="Good")).json()["id"]
    assert (await call(client, "PATCH", f"/{team.id}/roster/views/{view_id}", owner, {"version": 1, "search": search})).status_code == 422
    db.expire_all()
    assert json.loads((await db.get(TeamSavedView, view_id)).search) == SEARCH


async def test_a_view_may_hold_no_search_or_only_training_and_a_search_can_be_cleared(client, db, owner):
    team, _, users, _ = await build(db, owner)
    plain = await call(client, "POST", f"/{team.id}/roster/views", owner, {"name": "Reserve only", "builtin": "reserve"})
    assert plain.status_code == 201 and plain.json()["search"] is None and plain.json()["builtin"] == "reserve"
    training = await _save(client, team.id, owner, name="Trained", search={"lines": [], "training": "checked"})
    assert training.status_code == 201 and training.json()["search"]["training"] == "checked"
    cleared = await call(client, "PATCH", f"/{team.id}/roster/views/{training.json()['id']}", owner, {"version": 1, "search": None})
    assert cleared.status_code == 200 and cleared.json()["search"] is None
    unknown = await call(client, "POST", f"/{team.id}/roster/views", owner, {"name": "Odd", "builtin": "everyone"})
    assert unknown.status_code == 422
    nulls = await call(client, "PATCH", f"/{team.id}/roster/views/{training.json()['id']}", owner, {"version": 2, "name": None})
    assert nulls.status_code == 422
    stored = json.loads((await db.get(TeamSavedView, plain.json()["id"])).search or "null")
    assert stored is None


async def test_the_stored_search_is_the_schemas_own_json(client, db, owner):
    team, _, users, _ = await build(db, owner)
    saved = await _save(client, team.id, owner, search={"lines": [{"band": "2m", "kinds": ["home"], "min_watts": 50}], "tested": True,
                                                        "reviewed": True, "include": ["reserve"]})
    assert saved.status_code == 201
    # reviewed implies tested; defaults filled in; nothing unknown kept.
    assert saved.json()["search"] == {
        "lines": [{"kinds": ["home"], "band": "2m", "mode": None, "function": None, "path": None, "power": None, "min_watts": 50.0}],
        "join": "all", "tested": True, "reviewed": True, "include": ["reserve"], "training": None}


# ========== NAMES AND THE LIMIT ==========

async def test_names_are_unique_in_the_team_whatever_their_case(client, db, owner):
    team, _, users, _ = await build(db, owner)
    first = (await _save(client, team.id, owner, name="HF net control")).json()
    assert (await _save(client, team.id, owner, name="hf NET   control")).status_code == 409
    second = (await _save(client, team.id, users["unit_in"], name="VHF")).json()
    taken = await call(client, "PATCH", f"/{team.id}/roster/views/{second['id']}", users["unit_in"], {"version": 1, "name": "HF Net Control"})
    assert taken.status_code == 409
    # Its own name in another case is the same view, not a clash.
    again = await call(client, "PATCH", f"/{team.id}/roster/views/{first['id']}", owner, {"version": 1, "name": "hf net control"})
    assert again.status_code == 200 and again.json()["name"] == "hf net control"
    # The same name on another team is fine.
    other = await create_team(db, users["stranger"], name="Other team")
    await db.commit()
    assert (await _save(client, other.id, users["stranger"], name="VHF")).status_code == 201


@pytest.mark.parametrize("name,status", [("", 422), ("   ", 422), ("x" * 61, 422), ("x" * 60, 201), ("a\x01b", 422)])
async def test_name_length_and_blank(client, db, owner, name, status):
    team, _, users, _ = await build(db, owner)
    assert (await _save(client, team.id, owner, name=name)).status_code == status


async def test_whitespace_in_a_name_is_tidied(client, db, owner):
    team, _, users, _ = await build(db, owner)
    assert (await _save(client, team.id, owner, name="  Two   words  ")).json()["name"] == "Two words"


async def test_a_team_keeps_at_most_fifty_views(client, db, owner):
    team, _, users, _ = await build(db, owner)
    for number in range(MAX_VIEWS):
        db.add(TeamSavedView(team_id=team.id, name=f"View {number}", name_key=f"view {number}", builtin="all", created_at=NOW,
                             created_by_id=owner.id, version=1))
    await db.commit()
    refused = await _save(client, team.id, owner, name="One too many")
    assert refused.status_code == 400 and "50" in refused.json()["detail"]
    other = await create_team(db, users["stranger"], name="Other team")
    await db.commit()
    assert (await _save(client, other.id, users["stranger"], name="Fresh")).status_code == 201
    first = (await call(client, "GET", f"/{team.id}/roster/views", owner)).json()["views"][0]
    assert (await call(client, "DELETE", f"/{team.id}/roster/views/{first['id']}", owner, {"version": 1})).status_code == 204
    assert (await _save(client, team.id, owner, name="One too many")).status_code == 201


# ========== VERSIONS ==========

async def test_a_stale_version_is_refused(client, db, owner):
    team, _, users, _ = await build(db, owner)
    view_id = (await _save(client, team.id, owner)).json()["id"]
    path = f"/{team.id}/roster/views/{view_id}"
    assert (await call(client, "PATCH", path, owner, {"version": 1, "name": "Second"})).status_code == 200
    stale = await call(client, "PATCH", path, owner, {"version": 1, "name": "Third"})
    assert stale.status_code == 409
    assert (await call(client, "DELETE", path, owner, {"version": 1})).status_code == 409
    assert (await call(client, "PATCH", path, owner, {"name": "No version"})).status_code == 422
    assert (await call(client, "DELETE", path, owner, {"version": 2})).status_code == 204


async def test_a_change_that_changes_nothing_makes_no_version_and_no_history(client, db, owner):
    team, _, users, _ = await build(db, owner)
    saved = (await _save(client, team.id, owner)).json()
    path = f"/{team.id}/roster/views/{saved['id']}"
    same = await call(client, "PATCH", path, owner, {"version": 1, "name": saved["name"], "builtin": saved["builtin"], "search": SEARCH})
    assert same.status_code == 200 and same.json()["version"] == 1
    assert [r.action for r in (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("team.view_%")))).all()] == ["team.view_saved"]


# ========== UNKNOWN IDS ==========

async def test_an_unknown_view_id_is_not_found(client, db, owner):
    team, _, users, _ = await build(db, owner)
    for method, body in (("PATCH", {"version": 1, "name": "X"}), ("DELETE", {"version": 1})):
        assert (await call(client, method, f"/{team.id}/roster/views/9999", owner, body)).status_code == 404
        assert (await call(client, method, f"/{team.id}/roster/views/9999", users["unit_in"], body)).status_code == 404


# ========== HISTORY ==========

async def test_the_history_holds_the_name_only(client, db, owner):
    team, _, users, _ = await build(db, owner)
    saved = (await _save(client, team.id, owner, name="HF net control")).json()
    path = f"/{team.id}/roster/views/{saved['id']}"
    await call(client, "PATCH", path, owner, {"version": 1, "name": "HF nets", "builtin": "reserve", "search": {"lines": [{"band": "6m"}]}})
    await call(client, "DELETE", path, owner, {"version": 2})
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("team.view_%")).order_by(TeamHistory.id))).all()
    assert [r.action for r in rows] == ["team.view_saved", "team.view_changed", "team.view_deleted"]
    assert [json.loads(r.details) for r in rows] == [{"name": "HF net control"}, {"name": "HF nets", "was": "HF net control"}, {"name": "HF nets"}]
    text = " ".join(r.details for r in rows)
    for question in ("70cm", "6m", "FM voice", "reserve", "deployable"):
        assert question not in text
    assert all(r.actor_label == owner.callsign for r in rows)


# ========== A STORED SEARCH THAT NO LONGER FITS ==========

@pytest.mark.parametrize("blob", ['{"lines": [{"band": "999m"}]}', "not json at all", '{"lines": [], "old_option": true}'])
async def test_a_stored_search_that_no_longer_validates_never_breaks_the_list(client, db, owner, blob):
    team, _, users, _ = await build(db, owner)
    team_id = team.id
    actors = {key: _id(users, key) for key in ("team_admin", "unit_in")}
    admin = SimpleNamespace(id=owner.id)
    good = (await _save(client, team.id, owner, name="Good")).json()
    bad = (await _save(client, team.id, owner, name="Old view")).json()
    row = await db.get(TeamSavedView, bad["id"])
    row.search = blob
    await db.commit()
    for viewer in ("team_admin", "unit_in"):
        listed = await call(client, "GET", f"/{team_id}/roster/views", actors[viewer])
        assert listed.status_code == 200, listed.text
        by_name = {v["name"]: v for v in listed.json()["views"]}
        assert by_name["Old view"]["search"] is None and by_name["Old view"]["needs_update"] is True
        assert by_name["Old view"]["builtin"] == "deployable"
        assert by_name["Good"]["needs_update"] is False and by_name["Good"]["search"] == SEARCH
    # Reading did not rewrite it.
    db.expire_all()
    assert await db.scalar(select(TeamSavedView.search).where(TeamSavedView.id == bad["id"])) == blob
    # Renaming leaves the stored blob alone; Save changes (a new search) replaces it and clears the flag.
    path = f"/{team_id}/roster/views/{bad['id']}"
    renamed = await call(client, "PATCH", path, admin, {"version": 1, "name": "Renamed"})
    assert renamed.status_code == 200 and renamed.json()["needs_update"] is True
    fixed = await call(client, "PATCH", path, admin, {"version": 2, "search": SEARCH})
    assert fixed.status_code == 200 and fixed.json()["needs_update"] is False and fixed.json()["search"] == SEARCH
    # Clearing the search also settles it.
    row = await db.get(TeamSavedView, bad["id"])
    row.search = blob
    await db.commit()
    cleared = await call(client, "PATCH", path, admin, {"version": 3, "search": None})
    assert cleared.status_code == 200 and cleared.json()["needs_update"] is False and cleared.json()["search"] is None
    assert good["id"] != bad["id"]
