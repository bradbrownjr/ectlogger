"""
Who is watching a net without checking in (GitHub #20).

GET /nets/{id}/watchers names signed-in viewers of a net who have not checked
in on it, for an active NCS on the net or an admin in admin mode
(permissions.may_see_watchers). Rules guarded here:

- only an active NCS or an admin in admin mode gets the list; Logger, Relay,
  the net's manager, schedule staff, a plain user, a guest, a stepped-down
  NCS and an admin outside admin mode get 403 (401 for a guest);
- a checked-in station is not a watcher, matched by account and by callsign;
- an account with hide_while_watching on is counted, never named;
- guests are counted; the requester is left out; several tabs count once;
- NetResponse.actions.see_watchers follows the same rule;
- hide_while_watching defaults off and is saved by PUT /users/me.
"""
import pytest
from sqlalchemy import select

from app.main import manager
from app.models import CheckIn, Net, NetRole, NetTemplate, TemplateStaff, User, UserRole
from app.permissions import NetAccess, may_see_watchers
from tests.conftest import auth_headers


class _FakeSocket:
    """Stands in for a live WebSocket in manager.active_connections."""


@pytest.fixture()
def connected():
    touched = []

    def _connect(net_id, *user_ids):
        touched.append(net_id)
        conns = manager.active_connections.setdefault(net_id, [])
        for uid in user_ids:
            conns.append((_FakeSocket(), uid))

    yield _connect
    for net_id in touched:
        manager.active_connections.pop(net_id, None)


async def _user(db, callsign, **kw):
    user = User(email=f"{callsign.lower()}@test.com", callsign=callsign, role=UserRole.USER, is_active=True, **kw)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _net(db, owner, **kw):
    net = Net(name="Office Hours", owner_id=owner.id, status="active", **kw)
    db.add(net)
    await db.commit()
    await db.refresh(net)
    return net


async def _role(db, net, user, role, is_active=True):
    db.add(NetRole(net_id=net.id, user_id=user.id, role=role, is_active=is_active))
    await db.commit()


async def _check_in(db, net, callsign, user=None):
    db.add(CheckIn(net_id=net.id, user_id=user.id if user else None, callsign=callsign, name="", location=""))
    await db.commit()


async def _get(client, net, user=None):
    headers = auth_headers(user) if user else {}
    return await client.get(f"/api/nets/{net.id}/watchers", headers=headers)


# ---------------------------------------------------------------------------
# The rule
# ---------------------------------------------------------------------------

def _access(roles=(), admin=False, owner=False, staff=False, template_owner=False, co=False):
    return NetAccess(
        is_admin=admin, is_owner=owner, active_roles=frozenset(roles), has_template=staff or template_owner or co,
        is_template_staff=staff or template_owner, is_template_owner=template_owner, is_template_co_manager=co,
    )


def test_rule_is_active_ncs_or_admin():
    assert may_see_watchers(_access(roles={"NCS"}))
    assert may_see_watchers(_access(roles={"NCS", "LOGGER"}))
    assert may_see_watchers(_access(admin=True))
    for access in (
        _access(),
        _access(roles={"LOGGER"}),
        _access(roles={"RELAY"}),
        _access(owner=True),
        _access(staff=True),
        _access(template_owner=True),
        _access(co=True),
    ):
        assert not may_see_watchers(access)


# ---------------------------------------------------------------------------
# The endpoint: who may read it
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_ncs_sees_the_list(client, db, owner, connected):
    net = await _net(db, owner)
    ncs = await _user(db, "W1BKW")
    await _role(db, net, ncs, "NCS")
    watcher = await _user(db, "W1WAT", name="Pat")
    connected(net.id, ncs.id, watcher.id, 0, 0)

    resp = await _get(client, net, ncs)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "watchers": [{"user_id": watcher.id, "callsign": "W1WAT", "name": "Pat"}],
        "hidden_count": 0,
        "guest_count": 2,
    }


@pytest.mark.asyncio
async def test_ncs_among_several_active_ncs_sees_the_list(client, db, owner, connected):
    net = await _net(db, owner)
    first = await _user(db, "W1ONE")
    second = await _user(db, "W1TWO")
    await _role(db, net, first, "NCS")
    await _role(db, net, second, "NCS")
    await _role(db, net, second, "NCS")  # duplicate row: no uniqueness constraint
    connected(net.id, first.id)

    assert (await _get(client, net, second)).status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["LOGGER", "RELAY"])
async def test_logger_and_relay_are_refused(client, db, owner, role):
    net = await _net(db, owner)
    staff = await _user(db, "W1STF")
    await _role(db, net, staff, role)
    assert (await _get(client, net, staff)).status_code == 403


@pytest.mark.asyncio
async def test_stepped_down_ncs_is_refused(client, db, owner):
    net = await _net(db, owner)
    ncs = await _user(db, "W1OLD")
    await _role(db, net, ncs, "NCS", is_active=False)
    assert (await _get(client, net, ncs)).status_code == 403


@pytest.mark.asyncio
async def test_net_manager_plain_user_and_guest_are_refused(client, db, owner, other):
    net = await _net(db, owner)
    assert (await _get(client, net, owner)).status_code == 403
    assert (await _get(client, net, other)).status_code == 403
    assert (await _get(client, net)).status_code in (401, 403)


@pytest.mark.asyncio
async def test_schedule_manager_and_staff_are_refused(client, db, owner, other):
    template = NetTemplate(name="Weekly", owner_id=owner.id)
    db.add(template)
    await db.commit()
    await db.refresh(template)
    db.add(TemplateStaff(template_id=template.id, user_id=other.id, is_active=True, is_co_manager=True))
    await db.commit()
    net = await _net(db, owner, template_id=template.id)

    assert (await _get(client, net, owner)).status_code == 403
    assert (await _get(client, net, other)).status_code == 403


@pytest.mark.asyncio
async def test_admin_in_admin_mode_sees_the_list(client, db, owner, admin, connected):
    net = await _net(db, owner)
    watcher = await _user(db, "W1WAT")
    connected(net.id, watcher.id)

    resp = await _get(client, net, admin)
    assert resp.status_code == 200, resp.text
    assert [w["callsign"] for w in resp.json()["watchers"]] == ["W1WAT"]


@pytest.mark.asyncio
@pytest.mark.real_admin_mode
async def test_admin_outside_admin_mode_is_refused_unless_ncs(client, db, owner, admin):
    net = await _net(db, owner)
    assert (await _get(client, net, admin)).status_code == 403

    await _role(db, net, admin, "NCS")
    assert (await _get(client, net, admin)).status_code == 200


@pytest.mark.asyncio
async def test_missing_net_is_404(client, admin):
    resp = await client.get("/api/nets/99999/watchers", headers=auth_headers(admin))
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# The endpoint: who is listed
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_checked_in_stations_are_not_watchers(client, db, owner, connected):
    net = await _net(db, owner)
    ncs = await _user(db, "W1BKW")
    await _role(db, net, ncs, "NCS")
    by_account = await _user(db, "W1ACC")
    await _check_in(db, net, "W1ACC", by_account)
    # Logged by callsign, no account linked.
    by_callsign = await _user(db, "W1CAL")
    await _check_in(db, net, "w1cal")
    # Checked in under an additional callsign.
    by_alias = await _user(db, "W1MAIN", callsigns='["W1ALT"]')
    await _check_in(db, net, "W1ALT")
    watcher = await _user(db, "W1WAT")
    connected(net.id, ncs.id, by_account.id, by_callsign.id, by_alias.id, watcher.id)

    body = (await _get(client, net, ncs)).json()
    assert [w["callsign"] for w in body["watchers"]] == ["W1WAT"]
    assert body["hidden_count"] == 0


@pytest.mark.asyncio
async def test_hidden_watchers_are_counted_not_named(client, db, owner, connected):
    net = await _net(db, owner)
    ncs = await _user(db, "W1BKW")
    await _role(db, net, ncs, "NCS")
    hidden = await _user(db, "W1HID", hide_while_watching=True)
    hidden_but_checked_in = await _user(db, "W1HCI", hide_while_watching=True)
    await _check_in(db, net, "W1HCI", hidden_but_checked_in)
    connected(net.id, ncs.id, hidden.id, hidden_but_checked_in.id)

    resp = await _get(client, net, ncs)
    body = resp.json()
    assert body["watchers"] == []
    assert body["hidden_count"] == 1
    assert "W1HID" not in resp.text


@pytest.mark.asyncio
async def test_requester_excluded_tabs_count_once_sorted(client, db, owner, connected):
    net = await _net(db, owner)
    ncs = await _user(db, "W1BKW")
    await _role(db, net, ncs, "NCS")
    zulu = await _user(db, "W1ZZZ")
    alpha = await _user(db, "K1AAA")
    connected(net.id, ncs.id, ncs.id, zulu.id, zulu.id, zulu.id, alpha.id)

    body = (await _get(client, net, ncs)).json()
    assert [w["callsign"] for w in body["watchers"]] == ["K1AAA", "W1ZZZ"]


@pytest.mark.asyncio
async def test_account_without_callsign_never_shows_its_email(client, db, owner, connected):
    net = await _net(db, owner)
    ncs = await _user(db, "W1BKW")
    await _role(db, net, ncs, "NCS")
    nameless = User(email="nameless@test.com", role=UserRole.USER, is_active=True)
    db.add(nameless)
    await db.commit()
    await db.refresh(nameless)
    connected(net.id, nameless.id)

    resp = await _get(client, net, ncs)
    assert "nameless@test.com" not in resp.text
    assert resp.json()["watchers"][0]["callsign"] == "No callsign"


# ---------------------------------------------------------------------------
# actions.see_watchers and the profile switch
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_net_response_carries_see_watchers(client, db, owner):
    net = await _net(db, owner)
    ncs = await _user(db, "W1BKW")
    await _role(db, net, ncs, "NCS")

    as_ncs = (await client.get(f"/api/nets/{net.id}", headers=auth_headers(ncs))).json()
    as_owner = (await client.get(f"/api/nets/{net.id}", headers=auth_headers(owner))).json()
    assert as_ncs["actions"]["see_watchers"] is True
    assert as_owner["actions"]["see_watchers"] is False


@pytest.mark.asyncio
async def test_hide_while_watching_defaults_off_and_saves(client, db, other):
    assert other.hide_while_watching is False
    me = (await client.get("/api/users/me", headers=auth_headers(other))).json()
    assert me["hide_while_watching"] is False

    resp = await client.put("/api/users/me", json={"hide_while_watching": True}, headers=auth_headers(other))
    assert resp.status_code == 200, resp.text
    assert resp.json()["hide_while_watching"] is True
    saved = (await db.execute(
        select(User.hide_while_watching).where(User.id == other.id).execution_options(populate_existing=True)
    )).scalar_one()
    assert saved is True


@pytest.mark.asyncio
async def test_hide_while_watching_rejects_null(client, other):
    resp = await client.put("/api/users/me", json={"hide_while_watching": None}, headers=auth_headers(other))
    assert resp.status_code == 422
