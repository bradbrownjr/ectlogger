"""Open actions and handing over (app/teams/open_actions.py, handover.py;
TEAM-ACTIVATION-CALLOUTS.md 5.18). Synthetic data only."""
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.models import (
    TeamAsset, TeamCallout, TeamCalloutRecipient, TeamCalloutRevision, TeamGrant, TeamHistory, TeamLibraryItem,
    TeamMembership, TeamOpenAction, TeamRadioPlan, TeamRadioPlanVersion, TeamTagBoard, TeamUnit,
)
from tests.test_teams_library import NOW, _member, _user, add_item, build as _build, headers, viewer

pytestmark = pytest.mark.asyncio
MANAGERS = ("admin", "roster", "editor")
OUTSIDERS = ("signed_out", "stranger", "interested", "historical", "other_admin")


async def build(db):
    """test_teams_library.build, with ids that can still be read after db.expire_all()."""
    w = await _build(db)
    w.m = {key: SimpleNamespace(id=member.id) for key, member in w.m.items()}
    return w


def path(w, rest=""):
    return f"/api/teams/{w.T}/open-actions{rest}"


async def call(client, w, who, method, address, expect=200, **body):
    r = await client.request(method, address, headers=headers(viewer(w, who)), **({"json": body} if body else {}))
    assert r.status_code == expect, (who, method, address, r.status_code, r.text[:300])
    return r.json() if r.content else None


async def add(client, w, who="admin", expect=201, **fields):
    return await call(client, w, who, "POST", path(w), expect, **{"what": "Replace the battery", **fields})


async def listed(client, w, who="teammate"):
    return await call(client, w, who, "GET", path(w))


async def attention(client, w, who):
    rows = (await call(client, w, who, "GET", f"/api/teams/{w.T}/attention"))["items"]
    return {r["kind"]: r for r in rows if "action" in r["kind"]}


async def unit_manager(db, w):
    unit = TeamUnit(team_id=w.T, name="North", level=1, sort_order=1, created_at=NOW)
    db.add(unit)
    await db.flush()
    w.u["unit"] = await _user(db, "unit")
    await _member(db, w.team, w.u["unit"], grant="roster_manager", unit=unit.id)
    await db.commit()


# ========== WHO ==========

async def test_who_reads_adds_changes_and_closes(client, db):
    w = await build(db)
    await unit_manager(db, w)
    for who in MANAGERS:
        row = await add(client, w, who)
        row = await call(client, w, who, "PATCH", path(w, f"/{row['id']}"), version=row["version"], due_on="2027-01-01")
        assert row["actions"] == {"edit": True, "close": True}
        await call(client, w, who, "GET", path(w, "/options"))
        done = await call(client, w, who, "POST", path(w, f"/{row['id']}/close"), version=row["version"], how="Done")
        assert done["closed_by"] == w.u[who].callsign and done["closed_how"] == "Done"
    row = await add(client, w)
    # Read only: a teammate, a manager over a unit, and support access.
    for who in ("teammate", "unit", "site_admin"):
        seen = await listed(client, w, who)
        assert len(seen["open"]) == 1 and len(seen["closed"]) == 3 and seen["may_add"] is False
        assert seen["open"][0]["actions"] == {"edit": False, "close": False}
        await add(client, w, who, 403)
        await call(client, w, who, "GET", path(w, "/options"), 403)
        await call(client, w, who, "PATCH", path(w, f"/{row['id']}"), 403, version=1, what="X")
        await call(client, w, who, "POST", path(w, f"/{row['id']}/close"), 403, version=1, how="X")
    for who in OUTSIDERS:
        r = await client.get(path(w), headers=headers(viewer(w, who)))
        assert r.status_code == 403 and "battery" not in r.text, who
        await add(client, w, who, 403)
    assert await db.scalar(select(func.count(TeamOpenAction.id))) == 4


async def test_section_leadership_gets_nothing(client, db):
    from app.models import TeamSectionLink
    from app.teams.service import create_team
    w = await build(db)
    w.u["section"] = await _user(db, "section")
    section = await create_team(db, w.u["section"], name="Section", kind="section")
    db.add(TeamSectionLink(team_id=w.T, section_team_id=section.id, status="active", requested_at=NOW, accepted_at=NOW))
    await db.commit()
    await add(client, w)
    await call(client, w, "section", "GET", path(w), 403)
    await call(client, w, "section", "GET", f"/api/teams/{w.T}/members/{w.m['teammate'].id}/holdings", 403)


async def test_the_holder_closes_their_own(client, db):
    w = await build(db)
    mine = await add(client, w, holder_membership_id=w.m["teammate"].id)
    other = await add(client, w, holder_membership_id=w.m["editor"].id)
    rows = {r["id"]: r for r in (await listed(client, w))["open"]}
    assert rows[mine["id"]]["mine"] and rows[mine["id"]]["actions"] == {"edit": False, "close": True}
    await call(client, w, "teammate", "PATCH", path(w, f"/{mine['id']}"), 403, version=1, what="X")
    await call(client, w, "teammate", "POST", path(w, f"/{other['id']}/close"), 403, version=1, how="Done")
    await call(client, w, "teammate", "POST", path(w, f"/{mine['id']}/close"), 422, version=1, how="  ")
    await call(client, w, "teammate", "POST", path(w, f"/{mine['id']}/close"), version=1, how="New battery fitted")
    await call(client, w, "teammate", "POST", path(w, f"/{mine['id']}/close"), 409, version=2, how="Again")


async def test_archived_team_reads_and_changes_nothing(client, db):
    w = await build(db)
    row = await add(client, w, holder_membership_id=w.m["teammate"].id, due_on="2026-01-01")
    (await db.get(type(w.team), w.T)).archived_at = NOW
    await db.commit()
    assert (await listed(client, w))["open"][0]["actions"] == {"edit": False, "close": False}
    await add(client, w, expect=403)
    for who in ("admin", "teammate"):
        await call(client, w, who, "POST", path(w, f"/{row['id']}/close"), 403, version=1, how="Done")
        assert await attention(client, w, who) == {}
    await call(client, w, "admin", "GET", f"/api/teams/{w.T}/members/{w.m['teammate'].id}/holdings", 403)


# ========== THE LIST ==========

async def test_order_overdue_and_needs_attention(client, db):
    w = await build(db)
    past, future = str((NOW - timedelta(days=5)).date()), str((NOW + timedelta(days=30)).date())
    await add(client, w, what="Undated")
    await add(client, w, what="Later", due_on=future)
    await add(client, w, what="Late", due_on=past, holder_membership_id=w.m["teammate"].id)
    seen = await listed(client, w)
    assert [(r["what"], r["overdue"]) for r in seen["open"]] == [("Late", True), ("Later", False), ("Undated", False)]
    assert (await attention(client, w, "teammate"))["own_action_overdue"]["title"] == "Late"
    assert set(await attention(client, w, "admin")) == {"actions_overdue"}
    assert (await attention(client, w, "admin"))["actions_overdue"]["count"] == 1
    for who in ("roster", "editor", "site_admin"):
        assert await attention(client, w, who) == {}
    row = seen["open"][0]
    await call(client, w, "admin", "POST", path(w, f"/{row['id']}/close"), version=row["version"], how="Done")
    assert await attention(client, w, "teammate") == {} and await attention(client, w, "admin") == {}
    assert (await listed(client, w))["closed"][0]["overdue"] is False


async def test_a_holder_who_has_left_keeps_it_until_it_is_moved(client, db):
    w = await build(db)
    row = await add(client, w, holder_membership_id=w.m["teammate"].id, due_on="2026-01-01")
    member = await db.get(TeamMembership, w.m["teammate"].id)
    member.stage, member.historical_disposition, member.historical_on = "historical", "left", NOW.date()
    await db.commit()
    seen = (await listed(client, w, "admin"))["open"][0]
    assert seen["holder"]["on_team"] is False and seen["overdue"]
    assert (await attention(client, w, "admin"))["actions_overdue"]["count"] == 1
    await call(client, w, "teammate", "GET", path(w), 403)
    await call(client, w, "teammate", "POST", path(w, f"/{row['id']}/close"), 403, version=1, how="Done")
    # Another edit leaves them on it; choosing them anew is refused.
    kept = await call(client, w, "admin", "PATCH", path(w, f"/{row['id']}"), version=1, what="Reworded",
                      holder_membership_id=w.m["teammate"].id)
    assert kept["holder"]["membership_id"] == w.m["teammate"].id
    await add(client, w, expect=400, holder_membership_id=w.m["teammate"].id)
    await add(client, w, expect=400, holder_membership_id=w.m["other_member"].id)


async def test_the_holder_is_named_only_to_directory_viewers(client, db):
    from app.models import TeamPolicySetting
    w = await build(db)
    await add(client, w, holder_membership_id=w.m["roster"].id)
    await add(client, w, what="Mine", holder_membership_id=w.m["teammate"].id)
    setting = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == w.T, TeamPolicySetting.key == "roster_visible_to_members"))
    setting.value = json.dumps(False)
    await db.commit()
    rows = {r["what"]: r for r in (await listed(client, w))["open"]}
    assert rows["Replace the battery"]["holder"] is None and rows["Replace the battery"]["holder_hidden"] is True
    assert rows["Mine"]["holder"]["callsign"] == "N1TEAM" and rows["Mine"]["created_by"] is None
    assert (await call(client, w, "editor", "GET", path(w, "/options")))["people"] is None


async def test_closed_takes_only_its_retest(client, db):
    w = await build(db)
    row = await add(client, w, retest_on="2027-02-01")
    row = await call(client, w, "admin", "POST", path(w, f"/{row['id']}/close"), version=row["version"], how="Done")
    await call(client, w, "admin", "PATCH", path(w, f"/{row['id']}"), 400, version=row["version"], what="Other")
    row = await call(client, w, "admin", "PATCH", path(w, f"/{row['id']}"), version=row["version"],
                     retest_on="2027-03-01", retest_result="Ran six hours")
    assert row["retest_result"] == "Ran six hours" and row["closed_how"] == "Done"
    await call(client, w, "admin", "PATCH", path(w, f"/{row['id']}"), 409, version=1, retest_on=None)
    history = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("open_action.%")).order_by(TeamHistory.id))).all()
    assert [h.action for h in history] == ["open_action.added", "open_action.closed", "open_action.changed"]
    assert "Done" not in history[1].details and "six hours" not in history[2].details


# ========== LINKS ==========

async def _linkable(client, db, w):
    kit = TeamAsset(team_id=w.T, name="Go-kit", category="kit", status="out_for_repair", created_at=NOW, version=1)
    radio = TeamAsset(team_id=w.T, name="Radio", category="radio", created_at=NOW, version=1)
    board = TeamTagBoard(team_id=w.T, name="October drill", kind="drill", opened_at=NOW, keeper_id=w.u["admin"].id)
    callout = TeamCallout(team_id=w.T, exercise=True, opened_at=NOW, version=1)
    plan, draft_plan = (TeamRadioPlan(team_id=w.T, created_at=NOW, version=1) for _ in range(2))
    db.add_all([kit, radio, board, callout, plan, draft_plan])
    await db.flush()
    revision = TeamCalloutRevision(callout_id=callout.id, number=1, title="hidden-callout", stage="standby",
                                   audience_kind="people", audience_units=[], instructions="x", created_at=NOW)
    db.add(revision)
    db.add_all([TeamRadioPlanVersion(plan_id=p.id, number=1, state=state, name=name, windows=[], updated_at=NOW)
                for p, state, name in ((plan, "adopted", "Storm net"), (draft_plan, "draft", "hidden-plan"))])
    await db.flush()
    db.add(TeamCalloutRecipient(revision_id=revision.id, membership_id=w.m["roster"].id))
    await db.commit()
    page = await add_item(client, w, title="Shelter procedure", visibility="members")
    draft = await add_item(client, w, title="hidden-draft", status="draft")
    staff = await add_item(client, w, title="hidden-staff", visibility="staff")
    return {"kit": kit.id, "radio": radio.id, "activity": board.id, "callout": callout.id, "radio_plan": plan.id,
            "draft_plan": draft_plan.id, "page": page["id"], "draft": draft["id"], "staff": staff["id"]}


async def test_a_link_is_named_only_to_whoever_may_open_it(client, db):
    w = await build(db)
    ids = await _linkable(client, db, w)
    for name, kind, key in (("kit", "kit", "kit"), ("activity", "activity", "activity"), ("callout", "callout", "callout"),
                            ("plan", "radio_plan", "radio_plan"), ("draft plan", "radio_plan", "draft_plan"),
                            ("page", "library", "page"), ("draft", "library", "draft"), ("staff", "library", "staff")):
        await add(client, w, what=name, link={"kind": kind, "id": ids[key]})
    shown = {r["what"]: (r["link"] or {}).get("title") for r in (await listed(client, w, "admin"))["open"]}
    assert shown == {"kit": "Go-kit", "activity": "October drill", "callout": "hidden-callout", "plan": "Storm net",
                     "draft plan": "hidden-plan", "page": "Shelter procedure", "draft": "hidden-draft",
                     "staff": "hidden-staff"}
    r = await client.get(path(w), headers=headers(w.u["teammate"]))
    assert "hidden" not in r.text.replace("holder_hidden", "").replace("link_hidden", "")
    rows = {x["what"]: x for x in r.json()["open"]}
    assert rows["draft"]["link"] is None and rows["draft"]["link_hidden"] is False  # not told there is one
    assert rows["kit"]["link"]["title"] == "Go-kit" and rows["plan"]["link"]["title"] == "Storm net"
    # A library editor who is not on the callout is told there is a link they can't open, and may keep it.
    rows = {x["what"]: x for x in (await listed(client, w, "editor"))["open"]}
    assert rows["callout"]["link"] is None and rows["callout"]["link_hidden"] is True
    kept = await call(client, w, "editor", "PATCH", path(w, f"/{rows['callout']['id']}"), version=1, due_on="2027-01-01")
    assert kept["link_hidden"] is True
    await add(client, w, "editor", 400, link={"kind": "callout", "id": ids["callout"]})


async def test_what_can_be_linked(client, db):
    w = await build(db)
    ids = await _linkable(client, db, w)
    elsewhere = await add_item(client, w, "other_admin", team=w.O)
    for kind, key in (("kit", ids["radio"]), ("library", elsewhere["id"]), ("activity", 9999), ("radio_plan", 9999)):
        await add(client, w, expect=400, link={"kind": kind, "id": key})
    row = await add(client, w, link={"kind": "kit", "id": ids["kit"]})
    row = await call(client, w, "admin", "PATCH", path(w, f"/{row['id']}"), version=1, link={"kind": "library", "id": ids["page"]})
    stored = await db.get(TeamOpenAction, row["id"])
    assert (stored.kit_id, stored.library_item_id) == (None, ids["page"])
    row = await call(client, w, "admin", "PATCH", path(w, f"/{row['id']}"), version=2, link=None)
    assert row["link"] is None and row["link_hidden"] is False


async def test_closing_changes_nothing_on_the_linked_thing(client, db):
    w = await build(db)
    ids = await _linkable(client, db, w)
    before = {name: (await db.get(model, ids[name])).version for name, model in (("kit", TeamAsset), ("draft", TeamLibraryItem))}
    for kind, key in (("kit", "kit"), ("library", "draft"), ("activity", "activity")):
        row = await add(client, w, link={"kind": kind, "id": ids[key]})
        await call(client, w, "admin", "POST", path(w, f"/{row['id']}/close"), version=1, how="Done")
    db.expire_all()
    kit, draft, board = [await db.get(m, ids[k]) for m, k in ((TeamAsset, "kit"), (TeamLibraryItem, "draft"), (TeamTagBoard, "activity"))]
    assert kit.status == "out_for_repair" and kit.version == before["kit"]
    assert draft.status == "draft" and draft.version == before["draft"] and board.closed_at is None


async def test_discarding_a_linked_plan_draft_leaves_the_action(client, db):
    w = await build(db)
    ids = await _linkable(client, db, w)
    await add(client, w, link={"kind": "radio_plan", "id": ids["draft_plan"]})
    await call(client, w, "admin", "DELETE", f"/api/teams/{w.T}/radio-plans/{ids['draft_plan']}/draft", 204, version=1)
    assert (await db.scalar(select(TeamOpenAction))).radio_plan_id is None
    assert (await listed(client, w, "admin"))["open"][0]["link_hidden"] is False


# ========== HANDING OVER ==========

async def _holder(client, db):
    """The library editor holds one of everything."""
    w = await build(db)
    me, other = w.m["editor"].id, w.m["teammate"].id
    owned = await add_item(client, w, title="Plan", owner_membership_id=me)
    deputy = await add_item(client, w, title="Map", owner_membership_id=other, deputy_membership_id=me)
    apart = await add_item(client, w, title="Not theirs", owner_membership_id=w.m["roster"].id)
    action = await add(client, w, what="Test the generator", holder_membership_id=me)
    closed = await add(client, w, what="Old one", holder_membership_id=me)
    await call(client, w, "admin", "POST", path(w, f"/{closed['id']}/close"), version=1, how="Done")
    kit = TeamAsset(team_id=w.T, name="Go-kit", category="kit", held_by_membership_id=me, created_at=NOW, version=1)
    board = TeamTagBoard(team_id=w.T, name="Drill", kind="drill", opened_at=NOW, keeper_id=w.u["editor"].id)
    over = TeamTagBoard(team_id=w.T, name="Past", kind="drill", opened_at=NOW, closed_at=NOW, keeper_id=w.u["editor"].id)
    db.add_all([kit, board, over])
    await db.commit()
    w.ids = dict(owned=owned["id"], deputy=deputy["id"], apart=apart["id"], action=action["id"], closed=closed["id"],
                 kit=kit.id, board=board.id)
    await db.commit()
    return w, f"/api/teams/{w.T}/members/{me}"


def _shown(held):
    return {"library": [{"item_id": i["item_id"], "role": i["role"]} for i in held["library"]],
            "actions": [a["id"] for a in held["actions"]]}


async def test_holdings_lists_everything_and_hand_over_moves_only_two_kinds(client, db):
    w, member = await _holder(client, db)
    held = await call(client, w, "admin", "GET", member + "/holdings")
    assert [(i["title"], i["role"]) for i in held["library"]] == [("Map", "deputy"), ("Plan", "owner")]
    assert [a["what"] for a in held["actions"]] == ["Test the generator"]
    assert [a["name"] for a in held["activities"]] == ["Drill"] and [a["name"] for a in held["equipment"]] == ["Go-kit"]
    assert held["permissions"] == [{"kind": "library_editor", "unit": None}]
    to, keeper = w.m["roster"].id, w.u["editor"].id
    grants = (await db.execute(select(TeamGrant.id, TeamGrant.membership_id, TeamGrant.kind, TeamGrant.revoked_at))).all()
    await db.commit()

    after = await call(client, w, "admin", "POST", member + "/hand-over", to_membership_id=to, **_shown(held))
    assert after["library"] == after["actions"] == []
    assert after["activities"] and after["equipment"] and after["permissions"]
    db.expire_all()
    owned, deputy, apart = [await db.get(TeamLibraryItem, w.ids[k]) for k in ("owned", "deputy", "apart")]
    assert owned.owner_membership_id == to and deputy.deputy_membership_id == to
    assert deputy.owner_membership_id == w.m["teammate"].id and apart.version == 1
    assert (await db.get(TeamOpenAction, w.ids["action"])).holder_membership_id == to
    # Closed work stays with who did it. Custody, the keeper and every permission are as they were.
    assert (await db.get(TeamOpenAction, w.ids["closed"])).holder_membership_id == w.m["editor"].id
    assert (await db.get(TeamAsset, w.ids["kit"])).held_by_membership_id == w.m["editor"].id
    assert (await db.get(TeamTagBoard, w.ids["board"])).keeper_id == keeper
    assert (await db.execute(select(TeamGrant.id, TeamGrant.membership_id, TeamGrant.kind, TeamGrant.revoked_at))).all() == grants

    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "membership.handed_over"))).all()
    assert len(rows) == 1 and rows[0].membership_id == w.m["editor"].id
    assert json.loads(rows[0].details) == {
        "to_membership_id": to, "to": "N1ROST", "count": 3, "actions": ["Test the generator"],
        "library": [{"title": "Map", "role": "deputy"}, {"title": "Plan", "role": "owner"}]}


async def test_hand_over_to_the_other_role_keeps_one(client, db):
    w, member = await _holder(client, db)
    held = await call(client, w, "admin", "GET", member + "/holdings")
    # The teammate already owns the item this person is deputy of.
    await call(client, w, "admin", "POST", member + "/hand-over", to_membership_id=w.m["teammate"].id, **_shown(held))
    db.expire_all()
    item = await db.get(TeamLibraryItem, w.ids["deputy"])
    assert item.owner_membership_id == w.m["teammate"].id and item.deputy_membership_id is None


async def test_hand_over_refusals_change_nothing(client, db):
    w, member = await _holder(client, db)
    held = await call(client, w, "admin", "GET", member + "/holdings")
    to = w.m["roster"].id
    await unit_manager(db, w)
    for who in ("roster", "editor", "teammate", "unit", "site_admin", *OUTSIDERS):
        await call(client, w, who, "GET", member + "/holdings", 403)
        await call(client, w, who, "POST", member + "/hand-over", 403, to_membership_id=to, **_shown(held))
    for wrong in (w.m["editor"].id, w.m["historical"].id, w.m["interested"].id, w.m["other_member"].id, 9999):
        await call(client, w, "admin", "POST", member + "/hand-over", 400, to_membership_id=wrong, **_shown(held))
    # The list has changed since it was shown.
    for changed in ({"library": []}, {"actions": []}, {"actions": [w.ids["action"], w.ids["closed"]]}):
        await call(client, w, "admin", "POST", member + "/hand-over", 409, to_membership_id=to, **{**_shown(held), **changed})
    # Another team's administrator, and this member's record asked for through their team.
    r = await client.get(f"/api/teams/{w.O}/members/{w.m['editor'].id}/holdings", headers=headers(w.u["other_admin"]))
    assert r.status_code == 404
    db.expire_all()
    assert (await db.get(TeamLibraryItem, w.ids["owned"])).owner_membership_id == w.m["editor"].id
    assert await db.scalar(select(TeamHistory.id).where(TeamHistory.action == "membership.handed_over")) is None


async def test_someone_who_has_left_can_still_be_handed_over(client, db):
    w, member = await _holder(client, db)
    row = await db.get(TeamMembership, w.m["editor"].id)
    version = row.version
    await db.commit()
    # Changing the stage is not blocked by what they hold.
    seen = await call(client, w, "admin", "PATCH", member + "/membership", version=version, stage="historical",
                      historical_disposition="left", historical_on=str(NOW.date()))
    assert seen["actions"]["hand_over"] is True
    held = await call(client, w, "admin", "GET", member + "/holdings")
    assert len(held["library"]) == 2 and len(held["actions"]) == 1
    await call(client, w, "admin", "POST", member + "/hand-over", to_membership_id=w.m["roster"].id, **_shown(held))
    # The action appears on the record for team administrators only.
    for who in ("roster", "teammate"):
        r = await client.get(f"/api/teams/{w.T}/members/{w.m['teammate'].id}", headers=headers(w.u[who]))
        assert "hand_over" not in r.json()["actions"]


async def test_own_download_lists_the_actions_they_have(client, db):
    w = await build(db)
    await add(client, w, holder_membership_id=w.m["teammate"].id)
    await add(client, w, what="Someone else's", holder_membership_id=w.m["roster"].id)
    record = await call(client, w, "teammate", "GET", f"/api/teams/{w.T}/me/export.json")
    assert [a["what"] for a in record["open_actions"]] == ["Replace the battery"]
