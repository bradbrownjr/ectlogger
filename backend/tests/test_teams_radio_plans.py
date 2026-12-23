"""A team's radio plans (app/teams/radio_plans.py, routers/teams_radio_plans.py).

Checks who reads adopted plans, drafts and earlier versions, and who changes
them; that a draft leaves the adopted version in force; that an adopted
version keeps its text and channel settings whatever happens to the shared
frequency (edit, merge, delete); that a net's or schedule's frequency list
gets the adopted plans' channels first, for the team's own people only, and
nothing else from a plan; and that no net or schedule changes with a plan.

Synthetic data only: example.com addresses, 555-01xx numbers, invented names.
"""
import json
from datetime import timedelta

import pytest
import pytest_asyncio
from sqlalchemy import insert, select, text, update

from app.models import (
    AuditEvent, Frequency, Net, NetStatus, NetTemplate, TeamHistory, TeamPolicySetting, TeamRadioPlan,
    TeamRadioPlanEntry, TeamRadioPlanVersion, net_frequencies,
)
from tests.conftest import auth_headers
from tests.test_teams_agencies import _extra_user
from tests.test_teams_custom_fields import NOW, _record, build, call

pytestmark = pytest.mark.asyncio

# None of these may reach a net, a schedule, the team history or someone outside the team.
SITE, SWITCH, PURPOSE, PHONE = "Mount Hope tower", "No answer after two calls", "Storm watch only", "207-555-0142"
PRIVATE = (SITE, SWITCH, PURPOSE, PHONE)


def radio(frequency, role="primary", **extra):
    return {"role": role, "kind": "radio", "frequency_id": frequency.id, **extra}


def plan_body(*entries, name="Storm activation", **extra):
    return {"name": name, "purpose": PURPOSE, "start_when": "When the EMA calls",
            "windows": [{"when": "First ten minutes of each hour", "start": "18:00", "end": "22:00"}],
            "if_unheard": "Move to the alternate", "switch_authority": "Net control",
            "entries": list(entries), **extra}


async def frequency(db, value="146.940", **extra):
    row = Frequency(**{"frequency": value, "mode": "FM", "offset": "-0.6", "tx_tone": "100.0",
                       "description": f"Repeater {value}", **extra})
    db.add(row)
    await db.commit()
    return row


async def setting(db, team, key, value):
    await db.execute(update(TeamPolicySetting).where(TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == key)
                     .values(value=json.dumps(value)))
    await db.commit()


class World:
    def __init__(self, client, db, team, users, first, second):
        self.client, self.db, self.team, self.users = client, db, team, users
        self.first, self.second = first, second

    async def call(self, method, path="", body=None, user="team_admin", status=200):
        response = await call(self.client, method, f"/{self.team.id}/radio-plans{path}", self.users.get(user), body)
        assert response.status_code == status, (user, response.status_code, response.text)
        return response.json() if response.content else None

    async def add(self, *entries, **extra):
        return await self.call("POST", body=plan_body(*(entries or self.entries()), **extra), status=201)

    async def adopt(self, plan, **extra):
        return await self.call("POST", f"/{plan['id']}/adopt", {"version": plan["draft"]["version"], **extra})

    async def adopted(self, *entries, **extra):
        return await self.adopt(await self.add(*entries, **extra), approved_by="Dana, County EMA")

    async def channels(self, user="team_admin", query="", status=200):
        body = await self.call("GET", "/channels" + query, user=user, status=status)
        # The team is named only beside channels, so an empty answer tells nobody anything.
        assert body["team"] == (self.team.name if body["channels"] else None)
        return body["channels"]

    def entries(self):
        return [radio(self.first, depends_on=[SITE], switch_when=SWITCH, tested_on="2026-11-01", test_result="Loud"),
                radio(self.second, "alternate"),
                {"role": "contingency", "kind": "telephone", "detail": PHONE}]


@pytest_asyncio.fixture()
async def w(client, db, owner):
    team, _, users, _ = await build(db, owner)
    users["library_editor"] = await _extra_user(db, "library")
    await _record(db, team, users["library_editor"], grants=[("library_editor", None)])
    users["former"] = await _extra_user(db, "former")
    await _record(db, team, users["former"], stage="historical", grants=[("library_editor", None)])
    users["interested"] = await _extra_user(db, "interested")
    await _record(db, team, users["interested"], stage="interested")
    await setting(db, team, "timezone", "America/New_York")
    await db.commit()
    return World(client, db, team, users, await frequency(db), await frequency(db, "147.090", offset="+0.6"))


# ========== WHO READS AND WHO CHANGES ==========
# viewer: (status, reads drafts and earlier versions, may edit, gets channels in a net's list)
VIEWERS = {
    "team_admin": (200, True, True, True),
    "library_editor": (200, True, True, True),
    "roster_mgr": (200, True, False, True),
    "unit_in": (200, True, False, True),
    "member": (200, False, False, True),
    "teammate": (200, False, False, True),
    "support": (200, False, False, False),
    "section_lead": (403, False, False, False),
    "stranger": (403, False, False, False),
    "former": (403, False, False, False),
    "interested": (403, False, False, False),
    "guest": (403, False, False, False),
}


@pytest.mark.parametrize("viewer", sorted(VIEWERS))
async def test_who_reads_and_changes(w, viewer):
    status, staff, edits, listed = VIEWERS[viewer]
    plan = await w.adopted()
    plan = await w.call("PUT", f"/{plan['id']}/draft", plan_body(radio(w.first), name="Draft name", version=None))
    only_draft = await w.add(name="Not adopted yet")
    first_version = plan["adopted"]["id"]

    listing = await w.call("GET", user=viewer, status=status)
    detail = await w.call("GET", f"/{plan['id']}", user=viewer, status=status)
    # A plan with only a draft is missing to anyone who may not read drafts.
    unseen = await w.call("GET", f"/{only_draft['id']}", user=viewer,
                          status=status if status != 200 or staff else 404)
    missing = await w.call("GET", "/999999", user=viewer, status=status if status != 200 else 404)
    if status == 200 and not staff:
        assert unseen == missing
    await w.call("GET", f"/{plan['id']}/versions/{first_version}", user=viewer, status=200 if staff else 403)
    if status == 200:
        assert listing["may_edit"] is edits
        assert [p["id"] for p in listing["plans"]] == ([only_draft["id"]] if staff else []) + [plan["id"]]
        assert detail["adopted"]["name"] == "Storm activation"
        assert (detail["draft"] is not None) is staff
        assert ("Draft name" in json.dumps([listing, detail])) is staff
    else:
        assert "Storm" not in json.dumps([listing, detail])
        assert detail == missing  # refused before any plan is looked up
    # A former library editor's grant doesn't count, and support access is written down.
    assert bool(await w.channels(viewer)) is listed
    events = (await w.db.scalars(select(AuditEvent.action))).all()
    assert ("team.support_read" in events) is (viewer == "support")

    writes = [("POST", "", plan_body()), ("PUT", f"/{plan['id']}/draft", plan_body(version=1)),
              ("POST", f"/{plan['id']}/adopt", {"version": 1}), ("DELETE", f"/{plan['id']}/draft", {"version": 1}),
              ("POST", f"/{plan['id']}/archive", {"version": 1}), ("POST", f"/{plan['id']}/restore", {"version": 2})]
    for method, path, body in writes:
        if not edits:
            await w.call(method, path, body, user=viewer, status=403)
    if edits:
        added = await w.call("POST", "", plan_body(radio(w.first)), user=viewer, status=201)
        await w.call("PUT", f"/{added['id']}/draft", plan_body(radio(w.second), version=1), user=viewer)
        await w.call("POST", f"/{added['id']}/adopt", {"version": 2}, user=viewer)
        await w.call("POST", f"/{added['id']}/archive", {"version": 1}, user=viewer)
        await w.call("POST", f"/{added['id']}/restore", {"version": 2}, user=viewer)


async def test_a_hidden_team_and_a_missing_one_answer_alike(w):
    await w.adopted()
    w.team.discoverable = False
    await w.db.commit()
    hidden = await call(w.client, "GET", f"/{w.team.id}/radio-plans", w.users["stranger"])
    missing = await call(w.client, "GET", "/999999/radio-plans", w.users["stranger"])
    assert (hidden.status_code, hidden.json()) == (missing.status_code, missing.json())
    assert hidden.status_code == 404
    # The net form's list: the same empty answer with a plan, without one, and with no such team.
    assert await w.channels("stranger") == []
    nothing = await call(w.client, "GET", "/999999/radio-plans/channels", w.users["stranger"])
    assert (nothing.status_code, nothing.json()) == (200, {"team": None, "channels": []})


async def test_a_plan_is_reached_only_through_its_own_team(w, db, other):
    from app.teams.service import create_team
    plan = await w.adopted()
    elsewhere = await create_team(db, other, name="Elsewhere")
    await db.commit()
    for method, path, body in (("GET", "", None), ("GET", f"/versions/{plan['adopted']['id']}", None),
                               ("PUT", "/draft", plan_body(version=None)), ("POST", "/archive", {"version": 1})):
        response = await call(w.client, method, f"/{elsewhere.id}/radio-plans/{plan['id']}{path}", other, body)
        assert response.status_code == 404, (method, path)


async def test_an_archived_team_is_read_only(w):
    plan = await w.adopted()
    w.team.archived_at = NOW
    await w.db.commit()
    listing = await w.call("GET")
    assert len(listing["plans"]) == 1 and listing["may_edit"] is False
    await w.call("PUT", f"/{plan['id']}/draft", plan_body(version=None), status=403)
    assert await w.channels() == []


async def test_who_adopted_it_follows_the_directory(w):
    plan = await w.adopted()
    assert (await w.call("GET", f"/{plan['id']}", user="teammate"))["adopted"]["adopted_by"]
    await setting(w.db, w.team, "roster_visible_to_members", False)
    seen = (await w.call("GET", f"/{plan['id']}", user="teammate"))["adopted"]
    assert seen["adopted_by"] is None and seen["approved_by"] == "Dana, County EMA"


# ========== DRAFTS, ADOPTING, EARLIER VERSIONS ==========

async def test_the_adopted_plan_stays_in_force_until_the_draft_is_adopted(w):
    plan = await w.add()
    assert plan["adopted"] is None and plan["draft"]["number"] == 1
    plan = await w.adopt(plan, approved_by="  Dana, County EMA ")
    first = plan["adopted"]
    assert (plan["draft"], plan["earlier"]) == (None, [])
    assert (first["approved_by"], first["timezone"], first["number"]) == ("Dana, County EMA", "America/New_York", 1)
    assert first["adopted_at"] and first["adopted_by"]

    body = plan_body(radio(w.second), name="Second", version=None)
    plan = await w.call("PUT", f"/{plan['id']}/draft", body)
    assert plan["adopted"] == first
    assert (plan["draft"]["name"], plan["draft"]["number"]) == ("Second", 2)
    assert (await w.call("GET", f"/{plan['id']}", user="member"))["adopted"]["name"] == "Storm activation"
    assert [c["frequency"]["id"] for c in await w.channels()] == [w.first.id, w.second.id]

    plan = await w.adopt(plan)
    assert (plan["adopted"]["name"], plan["adopted"]["approved_by"]) == ("Second", None)
    assert [(v["number"], v["name"], v["approved_by"]) for v in plan["earlier"]] == [
        (1, "Storm activation", "Dana, County EMA")]
    earlier = await w.call("GET", f"/{plan['id']}/versions/{first['id']}")
    assert {**earlier, "state": "adopted"} == first
    assert [c["frequency"]["id"] for c in await w.channels()] == [w.second.id]


async def test_saves_carry_the_version_they_read(w):
    plan = await w.add()
    path = f"/{plan['id']}"
    saved = await w.call("PUT", path + "/draft", plan_body(radio(w.first), version=1))
    assert saved["draft"]["version"] == 2 and saved["draft"]["number"] == 1
    for version in (1, None):  # an old copy, and "start a draft" when there is one
        await w.call("PUT", path + "/draft", plan_body(radio(w.second), version=version), status=409)
    await w.call("POST", path + "/adopt", {"version": 1}, status=409)
    await w.call("DELETE", path + "/draft", {"version": 1}, status=409)
    await w.call("POST", path + "/adopt", {"version": 2})
    # The draft that page was editing is gone.
    for method, tail, body in (("PUT", "/draft", plan_body(version=2)), ("POST", "/adopt", {"version": 2}),
                               ("DELETE", "/draft", {"version": 2})):
        await w.call(method, path + tail, body, status=409)
    await w.call("POST", path + "/archive", {"version": 7}, status=409)


async def test_discarding_a_draft(w, db):
    plan = await w.adopted()
    await w.call("PUT", f"/{plan['id']}/draft", plan_body(radio(w.second), version=None))
    left = await w.call("DELETE", f"/{plan['id']}/draft", {"version": 1})
    assert (left["draft"], left["adopted"]["id"]) == (None, plan["adopted"]["id"])
    never = await w.add(name="Never adopted")
    await w.call("DELETE", f"/{never['id']}/draft", {"version": 1}, status=204)
    await w.call("GET", f"/{never['id']}", status=404)
    assert (await db.scalars(select(TeamRadioPlan.id))).all() == [plan["id"]]
    assert set((await db.scalars(select(TeamRadioPlanEntry.version_id))).all()) == {plan["adopted"]["id"]}


async def test_an_empty_plan_is_not_adopted(w):
    plan = await w.call("POST", body=plan_body(), status=201)
    await w.call("POST", f"/{plan['id']}/adopt", {"version": 1}, status=400)
    plan = await w.call("PUT", f"/{plan['id']}/draft", plan_body(radio(w.first), version=1))
    await w.adopt(plan)


async def test_archive_and_restore(w):
    plan = await w.adopted()
    path = f"/{plan['id']}"
    assert (await w.call("POST", path + "/archive", {"version": 1}))["archived"] is True
    assert await w.call("GET") == {"plans": [], "may_edit": True, "archived_count": 1,
                                   "timezone": "America/New_York"}
    assert len((await w.call("GET", "?include_archived=true"))["plans"]) == 1
    # Members are told nothing about it, and nets stop listing it.
    assert await w.call("GET", "?include_archived=true", user="member") == {
        "plans": [], "may_edit": False, "archived_count": 0, "timezone": "America/New_York"}
    await w.call("GET", path, user="member", status=404)
    assert await w.channels() == []
    await w.call("PUT", path + "/draft", plan_body(version=None), status=400)
    restored = await w.call("POST", path + "/restore", {"version": 2})
    assert restored["adopted"] == plan["adopted"]
    assert len(await w.channels()) == 2


async def test_history_names_the_plan_and_nothing_in_it(w, db):
    plan = await w.adopted()
    await w.call("PUT", f"/{plan['id']}/draft", plan_body(*w.entries(), version=None))
    await w.call("DELETE", f"/{plan['id']}/draft", {"version": 1})
    await w.call("POST", f"/{plan['id']}/archive", {"version": 1})
    await w.call("POST", f"/{plan['id']}/restore", {"version": 2})
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("radio_plan.%"))
                             .order_by(TeamHistory.id))).all()
    assert [r.action.split(".")[1] for r in rows] == [
        "draft_saved", "adopted", "draft_saved", "draft_discarded", "archived", "restored"]
    assert json.loads(rows[1].details) == {"plan_id": plan["id"], "name": "Storm activation", "number": 1}
    assert not any(value in r.details for r in rows for value in PRIVATE)


# ========== ENTRIES ==========

async def test_entries_keep_pace_order_and_the_order_given_inside_a_role(w):
    third = await frequency(w.db, "443.200", offset="+5.0")
    plan = await w.add(radio(third, "emergency"), radio(w.second), {"role": "alternate", "kind": "winlink",
                       "detail": "W1TEST@winlink.org"}, radio(w.first))
    assert [(e["role"], e["frequency_id"], e["detail"]) for e in plan["draft"]["entries"]] == [
        ("primary", w.second.id, None), ("primary", w.first.id, None),
        ("alternate", None, "W1TEST@winlink.org"), ("emergency", third.id, None)]


async def test_a_shared_dependency_or_channel_is_never_refused(w):
    plan = await w.adopted(radio(w.first, depends_on=["Mount Hope", " mount hope ", ""]),
                           radio(w.first, "alternate", depends_on=["MOUNT HOPE"]))
    assert [e["depends_on"] for e in plan["adopted"]["entries"]] == [["Mount Hope"], ["MOUNT HOPE"]]


@pytest.mark.parametrize("entry", [
    {"role": "primary", "kind": "radio"},
    {"role": "backup", "kind": "telephone", "detail": "1"},
    {"role": "primary", "kind": "telephone", "detail": "  "},
    {"role": "primary", "kind": "pigeon", "detail": "Coop"},
    {"role": "primary", "kind": "other", "detail": "x" * 101},
])
async def test_an_incomplete_line_is_refused(w, entry):
    await w.call("POST", body=plan_body(entry), status=422)


@pytest.mark.parametrize("window,ok", [
    ({"when": "Hourly"}, True), ({"start": "08:00"}, True), ({"start": "22:00", "end": "02:00"}, True),
    ({}, False), ({"when": "Later", "end": "09:00"}, False), ({"start": "25:00"}, False), ({"start": "8 am"}, False),
])
async def test_listening_windows(w, window, ok):
    await w.call("POST", body=plan_body(radio(w.first), windows=[window]), status=201 if ok else 422)


async def test_a_frequency_that_does_not_exist_is_refused(w):
    await w.call("POST", body=plan_body({"role": "primary", "kind": "radio", "frequency_id": 99999}), status=400)
    await w.call("POST", body=plan_body({"role": "primary", "kind": "radio", "id": 99999}), status=400)


async def test_another_plans_line_cannot_be_borrowed_by_its_id(w):
    """A line without a shared entry is kept by its id, which must be this plan's."""
    theirs = await w.adopted()
    line = theirs["adopted"]["entries"][0]["id"]
    await w.call("POST", body=plan_body({"role": "primary", "kind": "radio", "id": line}), status=400)


async def test_phone_numbers_are_encrypted_at_rest(w, db):
    await w.adopted()
    stored = (await db.execute(text("SELECT detail FROM team_radio_plan_entries WHERE kind = 'telephone'"))).scalar()
    assert stored.startswith("enc1:") and PHONE not in stored


# ========== WHAT WAS ADOPTED NEVER CHANGES ==========

async def _stored(db, version_id):
    """Everything saved for a version except the shared entry's id."""
    fresh = {"populate_existing": True}
    version = await db.get(TeamRadioPlanVersion, version_id, populate_existing=True)
    entries = (await db.scalars(select(TeamRadioPlanEntry).where(TeamRadioPlanEntry.version_id == version_id)
                                .order_by(TeamRadioPlanEntry.position), execution_options=fresh)).all()

    def columns(row, *skip):
        return {c.name: getattr(row, c.name) for c in row.__table__.columns if c.name not in skip}
    return columns(version), [columns(e, "frequency_id") for e in entries]


async def test_editing_the_shared_frequency_leaves_the_adopted_plan_alone(w, db, admin):
    plan = await w.adopted()
    version = plan["adopted"]["id"]
    before = await _stored(db, version)
    assert plan["adopted"]["entries"][0]["shared_now"] is None
    assert [c["changed"] for c in await w.channels()] == [False, False]

    edited = await w.client.put(f"/api/frequencies/{w.first.id}", headers=auth_headers(admin), json={
        "frequency": "146.940", "mode": "FM", "offset": "-0.6", "tx_tone": "141.3", "description": "Moved"})
    assert edited.status_code == 200, edited.text
    assert await _stored(db, version) == before
    entry = (await w.call("GET", f"/{plan['id']}", user="member"))["adopted"]["entries"][0]
    assert (entry["channel"]["tx_tone"], entry["channel"]["description"]) == ("100.0", "Repeater 146.940")
    assert (entry["shared_now"]["tx_tone"], entry["shared_now"]["description"]) == ("141.3", "Moved")
    assert [c["changed"] for c in await w.channels()] == [True, False]
    # Saving a new draft takes the settings as they are now.
    plan = await w.call("PUT", f"/{plan['id']}/draft", plan_body(radio(w.first), version=None))
    assert plan["draft"]["entries"][0]["channel"]["tx_tone"] == "141.3"
    assert await _stored(db, version) == before


async def test_a_change_between_saving_and_adopting_is_shown_not_adopted(w, db):
    """What someone reads on the draft is what they adopt."""
    plan = await w.add(radio(w.first))
    row = await db.get(Frequency, w.first.id, populate_existing=True)
    row.tx_tone = "141.3"
    await db.commit()
    assert (await w.call("GET", f"/{plan['id']}"))["draft"]["entries"][0]["shared_now"]["tx_tone"] == "141.3"
    adopted = (await w.adopt(plan))["adopted"]["entries"][0]
    assert (adopted["channel"]["tx_tone"], adopted["shared_now"]["tx_tone"]) == ("100.0", "141.3")


async def test_merging_shared_frequencies_carries_the_lines_and_no_snapshot(w, db, admin):
    copy = await frequency(db, "146.940", tx_tone=None, description="146.94 machine", mode="FM ")
    # Both entries in one plan: neither line may be dropped by the merge.
    plan = await w.adopted(radio(w.first), radio(copy, "alternate"), radio(w.second, "emergency"))
    plan = await w.call("PUT", f"/{plan['id']}/draft", plan_body(radio(copy), version=None))
    versions = [plan["adopted"]["id"], plan["draft"]["id"]]
    before = [await _stored(db, v) for v in versions]

    merged = await w.client.post("/api/frequencies/admin/merge", headers=auth_headers(admin),
                                 json={"keep_id": w.first.id, "drop_id": copy.id, "choices": {}})
    assert merged.status_code == 200, merged.text
    assert [await _stored(db, v) for v in versions] == before
    plan = await w.call("GET", f"/{plan['id']}")
    assert [e["frequency_id"] for e in plan["adopted"]["entries"]] == [w.first.id, w.first.id, w.second.id]
    assert plan["draft"]["entries"][0]["frequency_id"] == w.first.id
    assert plan["adopted"]["entries"][1]["channel"]["description"] == "146.94 machine"
    # One row in a net's list, at its best role.
    listed = await w.channels()
    assert [(c["frequency"]["id"], [u["role"] for u in c["uses"]]) for c in listed] == [
        (w.first.id, ["primary", "alternate"]), (w.second.id, ["emergency"])]


async def test_deleting_the_shared_frequency_keeps_the_line(w, db, admin):
    plan = await w.adopted()
    before = await _stored(db, plan["adopted"]["id"])
    gone = await w.client.delete(f"/api/frequencies/{w.first.id}", headers=auth_headers(admin))
    assert gone.status_code == 204, gone.text
    assert await _stored(db, plan["adopted"]["id"]) == before
    line = (await w.call("GET", f"/{plan['id']}"))["adopted"]["entries"][0]
    assert (line["frequency_id"], line["not_shared"], line["channel"]["frequency"]) == (None, True, "146.940")
    assert [c["frequency"]["id"] for c in await w.channels()] == [w.second.id]
    # The line can stay in the next draft, with its saved settings.
    kept = {"role": "primary", "kind": "radio", "id": line["id"], "frequency_id": None}
    plan = await w.call("PUT", f"/{plan['id']}/draft", plan_body(kept, version=None))
    assert plan["draft"]["entries"][0]["channel"] == line["channel"]
    kept["id"] = plan["draft"]["entries"][0]["id"]
    await w.call("PUT", f"/{plan['id']}/draft", plan_body(kept, version=1))


async def test_a_plan_does_not_show_in_why_a_frequency_cannot_change(w):
    """Whoever may edit or delete a frequency is decided as before, and a refusal says nothing of a plan."""
    listing = await w.client.get("/api/frequencies", headers=auth_headers(w.users["stranger"]))
    before = listing.json()
    assert len(before) == 2
    await w.adopted()
    listing = await w.client.get("/api/frequencies", headers=auth_headers(w.users["stranger"]))
    assert listing.json() == before


# ========== A NET'S AND A SCHEDULE'S FREQUENCY LIST ==========

async def test_channels_come_in_pace_order_across_plans(w):
    third = await frequency(w.db, "443.200", offset="+5.0")
    await w.adopted(radio(w.second), radio(third, "alternate"), name="SKYWARN")
    await w.adopted(radio(w.first), radio(w.second, "contingency"), name="Storm")
    await w.add(radio(await frequency(w.db, "145.110")), name="Still a draft")
    listed = await w.channels("member")
    assert [(c["frequency"]["frequency"], c["uses"]) for c in listed] == [
        ("147.090", [{"plan": "SKYWARN", "role": "primary"}, {"plan": "Storm", "role": "contingency"}]),
        ("146.940", [{"plan": "Storm", "role": "primary"}]),
        ("443.200", [{"plan": "SKYWARN", "role": "alternate"}]),
    ]


async def test_channels_carry_nothing_else_from_a_plan(w):
    await w.adopted()
    listed = await w.channels()
    assert {frozenset(c) for c in listed} == {frozenset({"frequency", "uses", "changed"})}
    assert {frozenset(u) for c in listed for u in c["uses"]} == {frozenset({"plan", "role"})}
    assert not any(value in json.dumps(listed) for value in PRIVATE)
    # Each entry reads as the ordinary list has it, with what this user may do to it.
    ordinary = await w.client.get("/api/frequencies", headers=auth_headers(w.users["team_admin"]))
    rows = {f["id"]: f for f in ordinary.json()}
    assert [c["frequency"] for c in listed] == [rows[w.first.id], rows[w.second.id]]


async def test_a_plan_never_reaches_a_net_or_schedule_and_never_changes_one(w, db):
    manager = w.users["team_admin"]
    net = Net(name="County net", owner_id=manager.id, team_id=w.team.id, status=NetStatus.ACTIVE, started_at=NOW)
    schedule = NetTemplate(name="County schedule", owner_id=manager.id, team_id=w.team.id, is_active=True)
    db.add_all([net, schedule])
    await db.flush()
    await db.execute(insert(net_frequencies).values(net_id=net.id, frequency_id=w.first.id))
    await db.commit()
    paths = [f"/api/nets/{net.id}", f"/api/nets/{net.id}/stats", f"/api/check-ins/nets/{net.id}/check-ins", "/api/nets/",
             f"/api/templates/{schedule.id}", "/api/templates/", f"/api/nets/{net.id}/export/ics309",
             "/api/frequencies"]

    async def outputs():
        found = {}
        for path in paths:
            for name in ("team_admin", "stranger", "guest"):
                user = w.users.get(name)
                response = await w.client.get(path, headers=auth_headers(user) if user else {})
                found[path, name] = (response.status_code, response.text)
        return found

    before = await outputs()
    assert {before[path, "team_admin"][0] for path in paths} == {200}
    assert before[paths[0], "guest"][0] == 200 and before[paths[4], "guest"][0] == 200
    plan = await w.adopted()
    await w.adopt(await w.call("PUT", f"/{plan['id']}/draft", plan_body(radio(w.second), version=None)))
    after = await outputs()
    # The ICS-309 prints the time it was made, so it is only searched.
    same = [k for k in before if "ics309" not in k[0]]
    assert {k: after[k] for k in same} == {k: before[k] for k in same}
    assert not any(value in text for _, text in after.values() for value in (*PRIVATE, "Storm activation"))


async def test_a_net_manager_outside_the_team_gets_nothing_extra(w, db):
    stranger = w.users["stranger"]
    net = Net(name="Linked net", owner_id=stranger.id, team_id=w.team.id, status=NetStatus.SCHEDULED,
              scheduled_start_time=NOW + timedelta(days=1))
    db.add(net)
    await db.commit()
    await w.adopted()
    assert await w.channels("stranger", f"?net_id={net.id}") == []
    assert len(await w.channels("member", f"?net_id={net.id}")) == 2


async def test_no_request_per_channel(w, engine):
    """The list costs the same number of queries however many channels a plan has."""
    from sqlalchemy import event
    counted = []
    event.listen(engine.sync_engine, "before_cursor_execute", lambda *a: counted.append(a[2]))
    plan = await w.adopted(radio(w.first))

    async def cost():
        counted.clear()
        await w.channels()
        await w.call("GET")
        return len(counted)

    one = await cost()
    more = [radio(await frequency(w.db, f"145.{n}10")) for n in range(1, 9)]
    plan = await w.call("PUT", f"/{plan['id']}/draft", plan_body(*more, version=None))
    await w.adopt(plan)
    assert len(await w.channels()) == 8
    assert await cost() == one
