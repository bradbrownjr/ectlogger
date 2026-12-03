"""
NetResponse.actions: one flag per net action, from the same rule the action
enforces (permissions.net_actions). Fixed 2026-09-25.

The toolbar and dashboard cards used to offer Close, Import, Edit, Go live,
Archive, Cancel, Delete and Email from one broad can_manage flag, which
counted schedule staff with no role on the occurrence and any NCS row
whether or not it was still active. So staff saw buttons that 403'd, a
Logger who wasn't staff could close a net but had no button, and an NCS who
stepped down kept every management button (and, through
check_net_lifecycle_permission, the power to cancel, archive and delete).
"""
import pytest

from app.models import CheckIn, Net, NetRole, NetStatus, NetTemplate, StationStatus, TemplateStaff
from tests.conftest import auth_headers


async def _template(db, owner) -> NetTemplate:
    template = NetTemplate(name="Staff Net", owner_id=owner.id, schedule_type="ad_hoc", schedule_config="{}")
    db.add(template)
    await db.flush()
    return template


async def _net(db, owner, template=None, status=NetStatus.ACTIVE) -> Net:
    net = Net(name="Test Net", owner_id=owner.id, status=status, template_id=template.id if template else None)
    db.add(net)
    await db.flush()
    return net


async def _actions(client, net, user) -> dict:
    r = await client.get(f"/api/nets/{net.id}", headers=auth_headers(user))
    assert r.status_code == 200
    return r.json()["actions"]


@pytest.mark.asyncio
async def test_staff_with_no_role_see_only_what_the_server_allows(client, db, owner, other):
    template = await _template(db, owner)
    db.add(TemplateStaff(template_id=template.id, user_id=other.id, is_active=True, is_co_manager=False))
    net = await _net(db, owner, template)
    await db.commit()

    actions = await _actions(client, net, other)
    assert actions["import_check_ins"] is True
    assert actions["close"] is False
    assert actions["edit"] is False
    assert actions["lifecycle"] is False
    assert actions["claim_ncs"] is False
    # ...and the server agrees about the button it no longer shows.
    r = await client.post(f"/api/nets/{net.id}/close", headers=auth_headers(other))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_logger_who_is_not_staff_gets_the_close_button(client, db, owner, other):
    net = await _net(db, owner)
    db.add(NetRole(net_id=net.id, user_id=other.id, role="LOGGER", is_active=True))
    await db.commit()

    actions = await _actions(client, net, other)
    assert actions["close"] is True
    assert actions["edit"] is False
    r = await client.post(f"/api/nets/{net.id}/close", headers=auth_headers(other))
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_stepped_down_ncs_loses_management(client, db, owner, other):
    net = await _net(db, owner)
    db.add(NetRole(net_id=net.id, user_id=other.id, role="NCS", is_active=False))
    await db.commit()

    r = await client.get(f"/api/nets/{net.id}", headers=auth_headers(other))
    body = r.json()
    assert body["can_manage"] is False
    assert body["is_owner_or_ncs"] is False
    assert not any(body["actions"].values())
    r = await client.post(f"/api/nets/{net.id}/archive", headers=auth_headers(other))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_active_ncs_can_edit_and_change_lifecycle(client, db, owner, other):
    net = await _net(db, owner)
    db.add(NetRole(net_id=net.id, user_id=other.id, role="NCS", is_active=True))
    await db.commit()

    actions = await _actions(client, net, other)
    assert actions["edit"] and actions["close"] and actions["lifecycle"]
    r = await client.put(f"/api/nets/{net.id}", json={"description": "Edited"}, headers=auth_headers(other))
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_duplicate_ncs_rows_are_not_a_server_error(client, db, owner, other):
    """check_net_lifecycle_permission used scalar_one_or_none() over NetRole
    rows, and net_roles has no uniqueness constraint."""
    net = await _net(db, owner, status=NetStatus.CLOSED)
    db.add_all([
        NetRole(net_id=net.id, user_id=other.id, role="NCS", is_active=True),
        NetRole(net_id=net.id, user_id=other.id, role="NCS", is_active=True),
    ])
    await db.commit()

    r = await client.post(f"/api/nets/{net.id}/archive", headers=auth_headers(other))
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_inactive_co_manager_cannot_change_lifecycle(client, db, owner, other):
    template = await _template(db, owner)
    db.add(TemplateStaff(template_id=template.id, user_id=other.id, is_active=False, is_co_manager=True))
    net = await _net(db, owner, template, status=NetStatus.CLOSED)
    await db.commit()

    assert (await _actions(client, net, other))["lifecycle"] is False
    r = await client.post(f"/api/nets/{net.id}/archive", headers=auth_headers(other))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_admin_in_admin_mode_may_do_everything(client, db, owner, admin):
    """conftest opens admin mode for admins; tests/test_admin_mode.py covers
    an admin outside it, who gets a regular user's answers."""
    net = await _net(db, owner)
    await db.commit()

    body = (await client.get(f"/api/nets/{net.id}", headers=auth_headers(admin))).json()
    # delete_demo also needs the net to be a closed demo net, which this one
    # isn't (tests/test_demo_nets.py covers it).
    assert all(v for k, v in body["actions"].items() if k != "delete_demo")
    assert "actions_as_regular_user" not in body


@pytest.mark.asyncio
async def test_owner_may_claim_ncs(client, db, owner):
    net = await _net(db, owner)
    await db.commit()

    body = (await client.get(f"/api/nets/{net.id}", headers=auth_headers(owner))).json()
    assert body["actions"]["claim_ncs"] is True


@pytest.mark.asyncio
async def test_list_carries_the_same_actions_as_the_single_net(client, db, owner, other):
    template = await _template(db, owner)
    db.add(TemplateStaff(template_id=template.id, user_id=other.id, is_active=True, is_co_manager=True))
    net = await _net(db, owner, template, status=NetStatus.SCHEDULED)
    db.add(NetRole(net_id=net.id, user_id=other.id, role="LOGGER", is_active=True))
    await db.commit()

    single = await _actions(client, net, other)
    listed = (await client.get("/api/nets/", headers=auth_headers(other))).json()
    assert next(n for n in listed if n["id"] == net.id)["actions"] == single


# ========== Recording coverage for another station ==========
# Until 2026-10-20 every row's "who can this station hear?" button was gated
# on the broad canManage, so schedule staff with no role on the occurrence
# were offered a save that can_hear.py refused.

async def _coverage_net(db, owner, template=None) -> tuple:
    net = Net(name="Coverage Net", owner_id=owner.id, status=NetStatus.ACTIVE,
              template_id=template.id if template else None, propagation_logging_enabled=True)
    db.add(net)
    await db.flush()
    a = CheckIn(net_id=net.id, callsign="KC1AAAA", name="", location="", status=StationStatus.CHECKED_IN)
    b = CheckIn(net_id=net.id, callsign="KC1BBBB", name="", location="", status=StationStatus.CHECKED_IN)
    db.add_all([a, b])
    await db.flush()
    return net, a, b


async def _save_coverage(client, net, user, reporter, heard):
    return await client.put(
        f"/api/nets/{net.id}/can-hear-reports",
        json={"reporter_check_in_id": reporter.id, "heard_check_in_ids": [heard.id]},
        headers=auth_headers(user),
    )


@pytest.mark.asyncio
async def test_staff_with_no_role_are_not_offered_coverage_for_others(client, db, owner, other):
    template = await _template(db, owner)
    db.add(TemplateStaff(template_id=template.id, user_id=other.id, is_active=True, is_co_manager=False))
    net, a, b = await _coverage_net(db, owner, template)
    await db.commit()

    assert (await _actions(client, net, other))["record_coverage"] is False
    assert (await _save_coverage(client, net, other, a, b)).status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["NCS", "LOGGER", "RELAY"])
async def test_net_control_roles_record_coverage_for_others(client, db, owner, other, role):
    net, a, b = await _coverage_net(db, owner)
    db.add(NetRole(net_id=net.id, user_id=other.id, role=role, is_active=True))
    await db.commit()

    assert (await _actions(client, net, other))["record_coverage"] is True
    assert (await _save_coverage(client, net, other, a, b)).status_code == 200


@pytest.mark.asyncio
async def test_net_manager_records_coverage_for_others(client, db, owner):
    net, a, b = await _coverage_net(db, owner)
    await db.commit()

    assert (await _actions(client, net, owner))["record_coverage"] is True
    assert (await _save_coverage(client, net, owner, a, b)).status_code == 200
