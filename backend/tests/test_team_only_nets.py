"""
Team only nets (services/team_nets.py): a net linked to a team that only the
team, and the people running it, see on the Nets page, check into and chat on.

Every rule is asked from the outside, over the API, for every kind of viewer,
and every refusal has a control on the same net that succeeds. Also guarded:

- everything else (direct link, schedule page, report reads, feeds, calendar,
  statistics) stays as it is for a net without the switch;
- the switch needs a team on every save, and no route leaves a team only net
  open to everyone, or hidden, as a side effect;
- a net without the switch is listed and joined exactly as before, and the
  list asks for memberships once however many nets it holds.
"""
import io
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from PIL import Image
from sqlalchemy import event, select
from sqlalchemy.orm import selectinload

from app.models import (
    ChatMessage, CheckIn, NCSRotationMember, Net, NetRole, NetStatus, NetTemplate, TeamMembership,
    TemplateStaff, User, UserRole,
)
from app.ncs_reminder_service import NCSReminderService
from app.services import team_nets
from app.services.net_from_template import build_net_from_template
from app.teams.constants import STAGES, TEAMMATE_STAGES
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)

# Viewer name: whether a team only net shows on their Nets page, which is also
# whether they may check in and chat.
MEMBERS = {"trainee": True, "active": True, "reserve": True}
OUTSIDE = {"stranger": False, "interested": False, "external": False, "historical": False,
           "other_team": False, "stepped_down": False, "former_staff": False}
RUNNING = {"owner": True, "manager": True, "co_manager": True, "staff": True, "rotation": True,
           "ncs": True, "logger": True, "relay": True}
VIEWERS = {**MEMBERS, **OUTSIDE, **RUNNING}


class World:
    """One team, one schedule, a team only net and an ordinary net from it, and
    an account of every kind. Nobody running the net is on the team."""


@pytest_asyncio.fixture()
async def w(db, admin):
    w = World()
    w.admin = admin
    w.users = {}
    for i, name in enumerate(["lead", *VIEWERS]):
        w.users[name] = User(email=f"{name}@example.com", callsign=f"K1T{chr(65 + i // 26)}{chr(65 + i % 26)}",
                             role=UserRole.USER, is_active=True)
    db.add_all(w.users.values())
    await db.commit()
    u = w.users
    w.team = await create_team(db, u["lead"], name="County")
    w.elsewhere = await create_team(db, u["other_team"], name="Next county")
    for stage in ("trainee", "active", "reserve", "interested", "external", "historical"):
        db.add(TeamMembership(team_id=w.team.id, user_id=u[stage].id, stage=stage, created_at=NOW))

    w.schedule = NetTemplate(name="County net", owner_id=u["manager"].id, team_id=w.team.id, team_only=True,
                             schedule_type="ad_hoc", schedule_config="{}")
    db.add(w.schedule)
    await db.flush()
    db.add_all([
        TemplateStaff(template_id=w.schedule.id, user_id=u["staff"].id),
        TemplateStaff(template_id=w.schedule.id, user_id=u["co_manager"].id, is_co_manager=True),
        TemplateStaff(template_id=w.schedule.id, user_id=u["former_staff"].id, is_active=False),
        NCSRotationMember(template_id=w.schedule.id, user_id=u["rotation"].id, position=1),
        # A callsign-only entry has no account and must match nobody.
        TemplateStaff(template_id=w.schedule.id, user_id=None, callsign="N0ACCT"),
    ])
    w.net = await add_net(db, w, team_only=True)
    w.plain = await add_net(db, w, team_only=False)
    return w


async def add_net(db, w, **kw):
    """A running net from the schedule, linked to the team, with its net control."""
    settings = {"name": "Net", "owner_id": w.users["owner"].id, "template_id": w.schedule.id,
                "team_id": w.team.id, "status": NetStatus.ACTIVE, **kw}
    net = Net(**settings)
    db.add(net)
    await db.flush()
    for name, role, is_active in (("ncs", "NCS", True), ("logger", "LOGGER", True), ("relay", "RELAY", True),
                                  ("stepped_down", "NCS", False)):
        db.add(NetRole(net_id=net.id, user_id=w.users[name].id, role=role, is_active=is_active))
    await db.commit()
    return net


def headers(user):
    return auth_headers(user) if user is not None else {}


async def listed(client, user, **params):
    resp = await client.get("/api/nets/", params=params, headers=headers(user))
    assert resp.status_code == 200, resp.text
    return {n["id"]: n for n in resp.json()}


async def detail(client, net, user):
    resp = await client.get(f"/api/nets/{net.id}", headers=headers(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


async def check_in(client, net, user, callsign=None, **body):
    return await client.post(f"/api/check-ins/nets/{net.id}/check-ins",
                             json={"callsign": callsign or user.callsign, **body}, headers=headers(user))


async def say(client, net, user, text="Hello"):
    return await client.post(f"/api/chat/nets/{net.id}/messages", json={"message": text}, headers=headers(user))


async def send_image(client, net, user):
    data = io.BytesIO()
    Image.new("RGB", (4, 4)).save(data, "PNG")
    return await client.post(f"/api/chat/nets/{net.id}/images", headers=headers(user),
                             files={"image": ("a.png", data.getvalue(), "image/png")})


def test_every_stage_is_covered():
    """A new membership stage has to be placed inside or outside the team here."""
    assert {*MEMBERS, "interested", "external", "historical"} == set(STAGES)
    assert set(MEMBERS) == set(TEAMMATE_STAGES)


# ========== THE NETS PAGE ==========

@pytest.mark.parametrize("name", VIEWERS)
async def test_who_sees_it_on_the_nets_page(client, w, name):
    nets = await listed(client, w.users[name])
    assert (w.net.id in nets) is VIEWERS[name]
    assert w.plain.id in nets


async def test_guest_nets_page_and_archived_list(client, db, w):
    assert set(await listed(client, None)) == {w.plain.id}
    w.net.status = w.plain.status = NetStatus.ARCHIVED
    await db.commit()
    assert set(await listed(client, None, status="archived")) == {w.plain.id}
    assert set(await listed(client, w.users["stranger"], status="archived")) == {w.plain.id}
    assert set(await listed(client, w.users["active"], status="archived")) == {w.net.id, w.plain.id}


async def test_ad_hoc_net_with_no_schedule(client, db, w):
    """A NULL template_id must not drop the owner, or let a stranger in."""
    net = await add_net(db, w, team_only=True, template_id=None)
    for name in ("owner", "active", "ncs"):
        assert net.id in await listed(client, w.users[name]), name
    for name in ("staff", "manager", "stranger"):
        assert net.id not in await listed(client, w.users[name]), name


async def test_hidden_nets_do_not_use_up_the_page(client, db, w):
    """The rule is in the query, so a page of 1 is the newest net they may see."""
    newest = await add_net(db, w, team_only=True)
    newest.created_at = datetime.utcnow() + timedelta(days=1)
    await db.commit()
    assert len(await listed(client, w.users["stranger"], limit=1)) == 1
    assert set(await listed(client, w.users["active"], limit=1)) == {newest.id}


async def test_schedule_page_and_direct_link_still_show_it(client, w):
    for user in (None, w.users["stranger"], w.users["historical"]):
        nets = await listed(client, user, template_id=w.schedule.id)
        assert set(nets) == {w.net.id, w.plain.id}
        assert nets[w.net.id]["may_take_part"] is False
        assert nets[w.plain.id]["may_take_part"] is True
        assert (await detail(client, w.net, user))["team_only"] is True
        for path in (f"/api/check-ins/nets/{w.net.id}/check-ins", f"/api/chat/nets/{w.net.id}/messages",
                     f"/api/nets/{w.net.id}/stats", f"/api/statistics/nets/{w.net.id}"):
            assert (await client.get(path, headers=headers(user))).status_code == 200, path


async def test_calendar_feed_and_schedule_list_are_unchanged(client, db, w):
    """Announcements elsewhere name a team only net as they name any other."""
    start = datetime.now(timezone.utc) + timedelta(days=2)
    net = await add_net(db, w, name="Team drill", team_only=True, status=NetStatus.SCHEDULED,
                        scheduled_start_time=start)
    span = {"start": (start - timedelta(days=1)).isoformat(), "end": (start + timedelta(days=1)).isoformat()}
    calendar = await client.get("/api/templates/calendar", params=span)
    assert calendar.status_code == 200, calendar.text
    assert str(net.id) in calendar.text
    schedules = (await client.get("/api/templates/")).json()
    assert [(s["id"], s["team_only"]) for s in schedules] == [(w.schedule.id, True)]


# ========== ADMIN MODE ==========

async def test_admin_in_admin_mode(client, w):
    assert w.net.id in await listed(client, w.admin)
    assert (await detail(client, w.net, w.admin))["may_take_part"] is True
    assert (await say(client, w.net, w.admin)).status_code == 201
    assert (await check_in(client, w.net, w.admin)).status_code == 201


@pytest.mark.real_admin_mode
async def test_admin_outside_admin_mode_is_anyone_else(client, w):
    assert set(await listed(client, w.admin)) == {w.plain.id}
    assert (await detail(client, w.net, w.admin))["may_take_part"] is False
    assert (await say(client, w.net, w.admin)).status_code == 403
    assert (await check_in(client, w.net, w.admin)).status_code == 403
    assert (await check_in(client, w.plain, w.admin)).status_code == 201


# ========== CHECKING IN AND CHATTING ==========

@pytest.mark.parametrize("name", VIEWERS)
async def test_who_may_take_part(client, w, name):
    """The field the app reads, the check-in and every chat route give one answer."""
    user = w.users[name]
    allowed = VIEWERS[name]
    message = (await say(client, w.net, w.users["lead"])).json()["id"]

    assert (await detail(client, w.net, user))["may_take_part"] is allowed
    checked = await check_in(client, w.net, user)
    said = await say(client, w.net, user)
    image = await send_image(client, w.net, user)
    reacted = await client.post(f"/api/chat/nets/{w.net.id}/messages/{message}/reactions",
                                json={"emoji": "✅"}, headers=headers(user))
    codes = (checked.status_code, said.status_code, image.status_code, reacted.status_code)
    assert codes == ((201, 201, 201, 204) if allowed else (403, 403, 403, 403))
    if not allowed:
        assert checked.json()["detail"] == team_nets.TEAM_ONLY_CHECK_IN_REFUSED
        for refused in (said, image, reacted):
            assert refused.json()["detail"] == team_nets.TEAM_ONLY_CHAT_REFUSED

    # The same person on the net beside it, without the switch
    assert (await detail(client, w.plain, user))["may_take_part"] is True
    assert (await check_in(client, w.plain, user)).status_code == 201
    assert (await say(client, w.plain, user)).status_code == 201


async def test_guest(client, w):
    assert (await detail(client, w.net, None))["may_take_part"] is False
    assert (await detail(client, w.plain, None))["may_take_part"] is True
    resp = await client.post(f"/api/check-ins/nets/{w.net.id}/check-ins", json={"callsign": "K1TAA"})
    assert resp.status_code == 401
    assert (await client.post(f"/api/chat/nets/{w.net.id}/messages", json={"message": "Hi"})).status_code == 401


async def test_leaving_the_team_stops_edits_but_not_deleting_your_own_message(client, db, w):
    user = w.users["active"]
    message = (await say(client, w.net, user)).json()["id"]
    url = f"/api/chat/nets/{w.net.id}/messages/{message}"
    assert (await client.put(url, json={"message": "Edited"}, headers=headers(user))).status_code == 200
    membership = await db.scalar(select(TeamMembership).where(TeamMembership.user_id == user.id))
    membership.stage = "historical"
    await db.commit()
    assert (await client.put(url, json={"message": "Again"}, headers=headers(user))).status_code == 403
    stored = await db.scalar(select(ChatMessage).where(ChatMessage.id == message)
                             .execution_options(populate_existing=True))
    assert stored.message == "Edited"
    assert (await client.delete(url, headers=headers(user))).status_code == 204


async def test_typing_a_members_callsign_gets_nobody_in(client, db, w):
    member = w.users["active"]
    for choice in ("standard", "ncs", "logger"):
        resp = await check_in(client, w.net, w.users["stranger"], callsign=member.callsign, self_role_choice=choice)
        assert resp.status_code == 403
    assert (await db.scalars(select(CheckIn).where(CheckIn.net_id == w.net.id))).all() == []
    assert (await check_in(client, w.net, member)).status_code == 201


@pytest.mark.parametrize("name", ["owner", "manager", "ncs", "logger"])
async def test_net_control_logs_a_stranger_heard_on_the_air(client, w, name):
    stranger = w.users["stranger"]
    assert (await check_in(client, w.net, stranger)).status_code == 403
    resp = await check_in(client, w.net, w.users[name], callsign=stranger.callsign)
    assert resp.status_code == 201, resp.text
    assert resp.json()["user_id"] == stranger.id
    # Being logged doesn't open the chat to them.
    assert (await say(client, w.net, stranger)).status_code == 403


@pytest.mark.parametrize("choice,role", [("ncs", "NCS"), ("logger", "LOGGER")])
async def test_net_staff_off_the_team_may_still_take_net_control(client, db, w, choice, role):
    user = w.users["staff"]
    assert (await check_in(client, w.net, user, self_role_choice=choice)).status_code == 201
    roles = (await db.scalars(select(NetRole.role).where(NetRole.net_id == w.net.id, NetRole.user_id == user.id))).all()
    assert roles == [role]
    # Asking for the role without being staff gets nothing.
    assert (await check_in(client, w.net, w.users["stranger"], self_role_choice=choice)).status_code == 403


async def test_a_member_still_needs_self_check_in_to_be_on(client, db, w):
    """Team only adds a rule and lifts none."""
    w.net.self_checkin_enabled = False
    await db.commit()
    assert (await check_in(client, w.net, w.users["active"])).status_code == 403
    assert (await check_in(client, w.net, w.users["ncs"], callsign=w.users["active"].callsign)).status_code == 201


# ========== THE SWITCH NEEDS A TEAM ==========

@pytest.fixture()
def lead_edits(w):
    """The team's administrator owns both, so may change the link and the switch."""
    async def own(db):
        w.net.owner_id = w.schedule.owner_id = w.users["lead"].id
        w.users["lead"].schedule_age_bypass = True
        await db.commit()
        return w.users["lead"]
    return own


@pytest.mark.parametrize("route,model", [("nets", Net), ("templates", NetTemplate)])
async def test_saving_the_switch_and_the_team(client, db, w, lead_edits, route, model):
    lead = await lead_edits(db)
    row = w.net if model is Net else w.schedule
    path = f"/api/{route}/{row.id}"

    async def edit(**body):
        resp = await client.put(path, json=body, headers=headers(lead))
        await db.refresh(row)
        return resp

    # Creating one takes a team
    for team_id, expected in ((None, 422), (w.team.id, 201)):
        resp = await client.post(f"/api/{route}/", headers=headers(lead),
                                 json={"name": "New", "team_only": True, "team_id": team_id})
        assert resp.status_code == expected, resp.text
    assert resp.json()["team_only"] is True
    assert (await db.scalars(select(model).where(model.name == "New"))).one().team_only

    # Clearing the team alone would open it: refused, and nothing is saved
    resp = await edit(team_id=None, description="Changed")
    assert (resp.status_code, resp.json()["detail"]) == (422, team_nets.TEAM_ONLY_NEEDS_TEAM)
    assert (row.team_id, row.team_only) == (w.team.id, True)
    assert row.description != "Changed"

    # Other edits, and a null, leave it as it is
    assert (await edit(description="Other", team_only=None)).status_code == 200
    assert (row.team_id, row.team_only) == (w.team.id, True)

    # Both together say what is meant
    assert (await edit(team_id=None, team_only=False)).status_code == 200
    assert (row.team_id, row.team_only) == (None, False)
    assert (await edit(team_only=True)).status_code == 422
    assert (row.team_id, row.team_only) == (None, False)
    resp = await edit(team_id=w.team.id, team_only=True)
    assert resp.status_code == 200 and resp.json()["team_only"] is True
    assert (row.team_id, row.team_only) == (w.team.id, True)


async def test_moving_to_another_team_keeps_it_team_only_for_the_new_team(client, db, w, lead_edits):
    lead = await lead_edits(db)
    second = await create_team(db, lead, name="Second")
    db.add(TeamMembership(team_id=second.id, user_id=w.users["stranger"].id, stage="active", created_at=NOW))
    await db.commit()
    assert (await client.put(f"/api/nets/{w.net.id}", json={"team_id": second.id},
                             headers=headers(lead))).status_code == 200
    assert w.net.id in await listed(client, w.users["stranger"])
    assert w.net.id not in await listed(client, w.users["active"])


@pytest.mark.parametrize("kind", ["net", "schedule"])
async def test_the_team_cannot_unlink_a_team_only_net(client, db, w, kind):
    row = w.net if kind == "net" else w.schedule
    url = f"/api/teams/{w.team.id}/linked/{kind}/{row.id}"
    linked = (await client.get(f"/api/teams/{w.team.id}/linked", headers=headers(w.users["lead"]))).json()
    flags = {n["id"]: n["team_only"] for n in linked["nets" if kind == "net" else "schedules"]}
    assert flags[row.id] is True
    resp = await client.delete(url, headers=headers(w.users["lead"]))
    assert resp.status_code == 409
    await db.refresh(row)
    assert (row.team_id, row.team_only) == (w.team.id, True)
    row.team_only = False
    await db.commit()
    assert (await client.delete(url, headers=headers(w.users["lead"]))).status_code == 204


async def test_team_only_with_no_team_is_kept_to_the_people_running_it(client, db, w):
    """Left behind when the team is deleted (teams/deletion.py): it doesn't open to everyone."""
    net = await add_net(db, w, team_only=True, team_id=None)
    for outsider in (None, w.users["stranger"], w.users["lead"]):
        assert net.id not in await listed(client, outsider)
    shown = await detail(client, net, w.users["stranger"])
    assert (shown["team_only"], shown["may_take_part"]) == (True, False)
    assert (await check_in(client, net, w.users["stranger"])).status_code == 403
    runs = await db.get(User, net.owner_id)
    assert net.id in await listed(client, runs)
    assert (await check_in(client, net, runs)).status_code == 201
    # Its manager opens it.
    resp = await client.put(f"/api/nets/{net.id}", json={"team_only": False}, headers=headers(runs))
    assert resp.status_code == 200, resp.text
    assert net.id in await listed(client, None)


async def test_copying_a_net(client, db, w):
    """The copy stays team only, or isn't made: it never lists the net for everyone."""
    before = len((await db.scalars(select(Net.id))).all())
    url = f"/api/nets/{w.net.id}/clone"
    assert (await client.post(url, headers=headers(w.users["stranger"]))).status_code == 403
    assert len((await db.scalars(select(Net.id))).all()) == before
    resp = await client.post(url, headers=headers(w.users["lead"]))
    assert resp.status_code == 200, resp.text
    copy = await db.get(Net, resp.json()["id"])
    assert (copy.team_id, copy.team_only) == (w.team.id, True)
    # An ordinary linked net is copied by anyone, as before
    resp = await client.post(f"/api/nets/{w.plain.id}/clone", headers=headers(w.users["stranger"]))
    assert resp.status_code == 200 and resp.json()["team_only"] is False


async def test_schedules_pass_it_to_their_nets_on_every_path(client, db, w):
    schedule = await db.scalar(select(NetTemplate).where(NetTemplate.id == w.schedule.id).options(
        selectinload(NetTemplate.frequencies), selectinload(NetTemplate.rotation_members)))
    built = build_net_from_template(schedule, owner_id=1, status=NetStatus.DRAFT,
                                    scheduled_start_time=None, topic_of_week_prompt=None)
    assert (built.team_id, built.team_only) == (w.team.id, True)

    resp = await client.post(f"/api/templates/{schedule.id}/create-net", headers=headers(w.users["manager"]))
    assert resp.status_code == 200, resp.text
    manual = await db.get(Net, resp.json()["id"])
    schedule.schedule_type = "weekly"
    await db.commit()
    auto_id = await NCSReminderService()._get_or_create_scheduled_net(
        db, schedule, datetime.utcnow() + timedelta(days=1))
    auto = await db.get(Net, auto_id)
    assert auto.id != manual.id
    for net in (manual, auto):
        assert (net.team_id, net.team_only) == (w.team.id, True)


async def test_merging_schedules_names_the_difference(client, db, w):
    source = NetTemplate(name="Old", owner_id=w.users["manager"].id, schedule_type="ad_hoc", schedule_config="{}")
    db.add(source)
    await db.commit()
    resp = await client.post("/api/templates/merge/preview", headers=headers(w.users["manager"]),
                             json={"target_template_id": w.schedule.id, "source_template_ids": [source.id]})
    assert resp.status_code == 200, resp.text
    assert "Team only" in [c["field"] for c in resp.json()["conflicts"]]


# ========== NETS WITHOUT THE SWITCH ==========

async def test_the_list_is_unchanged_without_the_switch(client, db, w, monkeypatch):
    """With no team only net, every viewer gets the same response as with the
    rule taken out."""
    w.net.team_only = False
    await db.commit()
    viewers = [None, w.admin, *w.users.values()]
    with_rule = [(await client.get("/api/nets/", headers=headers(u))).json() for u in viewers]
    monkeypatch.setattr("app.routers.nets_core.on_net_list", lambda user: None)
    without = [(await client.get("/api/nets/", headers=headers(u))).json() for u in viewers]
    assert with_rule == without
    assert all([n["id"] for n in nets] == [n["id"] for n in with_rule[0]] and len(nets) == 2 for nets in with_rule)
    assert all(n["may_take_part"] for nets in with_rule for n in nets)


async def test_the_list_asks_for_memberships_once(client, db, engine, w):
    async def membership_reads(user, **params):
        seen = []

        def note(conn, cursor, statement, *args):
            if "team_memberships" in statement:
                seen.append(statement)
        event.listen(engine.sync_engine, "before_cursor_execute", note)
        try:
            await listed(client, user, **params)
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", note)
        return len(seen)

    user = w.users["active"]
    few = (await membership_reads(user), await membership_reads(user, template_id=w.schedule.id))
    for _ in range(5):
        await add_net(db, w, team_only=True)
    many = (await membership_reads(user), await membership_reads(user, template_id=w.schedule.id))
    assert few == many
    assert many[1] == 1
