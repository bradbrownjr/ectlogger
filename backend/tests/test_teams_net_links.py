"""An activity counts toward one team. Each side keeps its own permissions."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models import AuditEvent, Net, NetStatus, NetTemplate, TeamGrant, TeamHistory, TeamMembership, TemplateStaff
from app.ncs_reminder_service import NCSReminderService
from app.services.net_from_template import build_net_from_template
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)


async def decisions(db):
    rows = await db.scalars(select(TeamHistory).where(TeamHistory.action.like("activity.%")).order_by(TeamHistory.id))
    return [(r.team_id, r.action, r.actor_user_id, json.loads(r.details)) for r in rows]


@pytest.mark.parametrize("kind,route,model", [("net", "nets", Net), ("schedule", "templates", NetTemplate)])
async def test_link_move_and_clear(client, db, owner, other, admin, kind, route, model):
    source = await create_team(db, other, name="Hidden source")
    destination = await create_team(db, owner, name="Destination")
    source.discoverable = True
    destination.discoverable = True
    row = model(name="County", owner_id=owner.id)
    db.add(row)
    await db.commit()
    path = f"/api/{route}/{row.id}"

    async def edit(user, **body):
        return await client.put(path, headers=auth_headers(user), json=body)

    assert (await edit(other, team_id=source.id)).status_code == 403  # only the team right
    for user in (owner, admin):
        denied = await edit(user, team_id=source.id)
        assert denied.status_code == 403
        assert denied.json()["detail"] == "You can link only to a team you administer."
    source.discoverable = False
    await db.commit()
    for hidden in (source.id, 2000000):
        denied = await edit(owner, team_id=hidden)
        assert (denied.status_code, denied.json()["detail"]) == (422, "Choose a team you administer.")
    destination.archived_at = NOW
    await db.commit()
    assert (await edit(owner, team_id=destination.id)).status_code == 403
    destination.archived_at = None
    row.team_id = source.id
    await db.commit()

    for body in ({"description": "Edited"}, {"team_id": source.id}):
        result = await edit(owner, **body)
        assert result.status_code == 200
        assert result.json()["team"] is None
        await db.refresh(row)
        assert row.team_id == source.id
    assert await decisions(db) == []

    moved = await edit(owner, team_id=destination.id)
    assert moved.status_code == 200
    assert moved.json()["team"] == {"id": destination.id, "name": destination.name}
    row.owner_id = other.id
    await db.commit()
    assert (await edit(other, team_id=None)).status_code == 200
    await db.refresh(row)
    assert row.team_id is None
    details = {"kind": kind, "id": row.id, "name": row.name}
    assert await decisions(db) == [
        (source.id, "activity.unlinked", owner.id, details),
        (destination.id, "activity.linked", owner.id, details),
        (destination.id, "activity.unlinked", other.id, details),
    ]


@pytest.mark.parametrize("kind,route,model", [("net", "nets", Net), ("schedule", "templates", NetTemplate)])
async def test_create_and_team_side_unlink(client, db, owner, other, admin, kind, route, model):
    team = await create_team(db, owner, name="County")
    second = await create_team(db, owner, name="Another team")
    owner.schedule_age_bypass = True
    other.schedule_age_bypass = True
    team.discoverable = True
    await db.commit()
    body = {"name": "Exercise", "team_id": team.id}
    assert (await client.post(f"/api/{route}/", json=body, headers=auth_headers(other))).status_code == 403
    if kind == "schedule":
        # The creator has assigned ownership away, so cannot edit this schedule.
        assert (await client.post("/api/templates/", json={**body, "owner_id": other.id},
                                  headers=auth_headers(owner))).status_code == 403
    result = await client.post(f"/api/{route}/", json=body, headers=auth_headers(owner))
    assert result.status_code == 201, result.text
    row = await db.get(model, result.json()["id"])
    assert row.team_id == team.id
    row.owner_id = other.id
    member = TeamMembership(team_id=team.id, user_id=other.id, stage="active", created_at=NOW)
    db.add(member)
    await db.flush()
    db.add(TeamGrant(membership_id=member.id, kind="roster_manager", granted_at=NOW))
    await db.commit()
    url = f"/api/teams/{team.id}/linked/{kind}/{row.id}"
    assert (await client.delete(f"/api/teams/{second.id}/linked/{kind}/{row.id}",
                                headers=auth_headers(owner))).status_code == 404
    for user in (other, admin):
        assert (await client.delete(url, headers=auth_headers(user))).status_code == 403
    assert (await client.delete(url, headers=auth_headers(owner))).status_code == 204
    assert (await client.delete(url, headers=auth_headers(owner))).status_code == 404
    await db.refresh(row)
    assert (row.team_id, row.name, row.owner_id) == (None, "Exercise", other.id)
    details = {"kind": kind, "id": row.id, "name": row.name}
    assert await decisions(db) == [(team.id, action, owner.id, details)
                                   for action in ("activity.linked", "activity.unlinked")]


async def test_inheritance_on_both_paths_and_schedule_attachment(client, db, owner, other):
    team = await create_team(db, owner, name="County")
    schedule = NetTemplate(name="County net", owner_id=owner.id, team_id=team.id, schedule_type="ad_hoc",
                           schedule_config="{}")
    independent = Net(name="One night", owner_id=owner.id)
    db.add_all([schedule, independent])
    await db.flush()
    db.add(TemplateStaff(template_id=schedule.id, user_id=other.id))
    await db.commit()

    schedule = await db.scalar(select(NetTemplate).where(NetTemplate.id == schedule.id).options(
        selectinload(NetTemplate.frequencies), selectinload(NetTemplate.rotation_members)))
    built = build_net_from_template(schedule, owner_id=other.id, status=NetStatus.DRAFT,
                                    scheduled_start_time=None, topic_of_week_prompt=None)
    assert built.team_id == team.id
    result = await client.post(f"/api/templates/{schedule.id}/create-net", headers=auth_headers(other))
    assert result.status_code == 200, result.text
    manual = await db.get(Net, result.json()["id"])
    assert (manual.team_id, manual.owner_id) == (team.id, other.id)
    schedule.schedule_type = "weekly"
    await db.commit()
    auto_id = await NCSReminderService()._get_or_create_scheduled_net(db, schedule, datetime.utcnow() + timedelta(days=1))
    assert auto_id != manual.id
    assert (await db.get(Net, auto_id)).team_id == team.id

    result = await client.put(f"/api/nets/{independent.id}/template", json={"template_id": schedule.id},
                              headers=auth_headers(owner))
    assert result.status_code == 200
    await db.refresh(independent)
    assert (independent.team_id, independent.template_id) == (None, schedule.id)
    assert await decisions(db) == []


async def test_clone_and_public_reads(client, db, owner, other):
    team = await create_team(db, owner, name="Private county team")
    original = Net(name="Exercise", owner_id=other.id, team_id=team.id, is_demo=True)
    schedule = NetTemplate(name="Training", owner_id=other.id, team_id=team.id)
    db.add_all([original, schedule])
    await db.commit()
    for path in (f"/api/nets/{original.id}", f"/api/templates/{schedule.id}", "/api/templates/"):
        for viewer in (other, None, owner):
            result = await client.get(path, headers=auth_headers(viewer) if viewer else {})
            assert result.status_code == 200
            data = result.json()[0] if path.endswith("/") else result.json()
            assert data["team"] == ({"id": team.id, "name": team.name} if viewer == owner else None)
            assert "team_id" not in data
            if viewer != owner:
                assert team.name not in result.text
    for user in (other, owner):
        result = await client.post(f"/api/nets/{original.id}/clone", headers=auth_headers(user))
        assert result.status_code == 200
        copy = await db.get(Net, result.json()["id"])
        assert copy.team_id == (team.id if user == owner else None)
        assert copy.is_demo
    assert await decisions(db) == [
        (team.id, "activity.linked", owner.id, {"kind": "net", "id": copy.id, "name": copy.name})]


async def test_picker_and_linked_activity(client, db, owner, other, admin):
    team = await create_team(db, owner, name="County")
    alpha = await create_team(db, owner, name="Alpha")
    archived = await create_team(db, owner, name="Archived")
    archived.archived_at = NOW
    db.add(TeamMembership(team_id=alpha.id, user_id=other.id, stage="active", created_at=NOW))
    schedule = NetTemplate(name="Training", team_id=team.id, owner_id=owner.id, is_active=False)
    db.add_all([schedule, NetTemplate(name="Elsewhere", team_id=alpha.id, owner_id=owner.id)])
    for i in range(22):
        db.add(Net(name=str(i), owner_id=owner.id, team_id=team.id, status=NetStatus.CLOSED,
                   created_at=NOW + timedelta(days=i)))
    recent = Net(name="Cancelled", status=NetStatus.CANCELLED, scheduled_start_time=NOW + timedelta(days=30),
                 team_id=team.id, owner_id=owner.id)
    started = Net(name="Started", status=NetStatus.ACTIVE, started_at=NOW + timedelta(days=25), scheduled_start_time=NOW + timedelta(days=35),
                  owner_id=owner.id, team_id=team.id)
    db.add_all([recent, started, Net(name="Elsewhere", team_id=alpha.id, owner_id=owner.id)])
    await db.commit()
    picker = "/api/teams/linkable"
    assert (await client.get(picker)).status_code == 401
    assert (await client.get(picker, headers=auth_headers(owner))).json() == [
        {"id": t.id, "name": t.name} for t in (alpha, team)]
    for user in (other, admin):
        assert (await client.get(picker, headers=auth_headers(user))).json() == []

    path = f"/api/teams/{team.id}/linked"
    assert (await client.get(path, headers=auth_headers(other))).status_code == 404
    assert (await client.get(path, headers=auth_headers(owner))).json()["may_unlink"]
    result = await client.get(path, headers=auth_headers(admin))
    assert result.status_code == 200, result.text
    body = result.json()
    assert not body["may_unlink"]
    assert body["schedules"] == [{"id": schedule.id, "name": schedule.name, "is_active": False, "team_only": False}]
    assert [n["name"] for n in body["nets"]] == ["Cancelled", "Started", *map(str, range(21, 3, -1))]
    assert body["nets"][0]["status"] == "cancelled"
    audit = (await db.scalars(select(AuditEvent).where(AuditEvent.action == "team.support_read"))).one()
    assert json.loads(audit.details)["what"] == "linked activity"

    team.discoverable = True
    db.add(TeamMembership(team_id=team.id, user_id=other.id, stage="active", created_at=NOW))
    await db.commit()
    assert (await client.get(path)).json() == body
    detail = (await client.get(f"/api/nets/{recent.id}", headers=auth_headers(other))).json()
    assert not detail["actions"]["edit"] and not detail["can_manage"]
    assert not detail["current_user_ncs_eligible"] and not detail["current_user_logger_eligible"]


async def test_activity_identities_agree_with_load_team_access(db):
    """activity_team_identities rebuilds TeamAccess in one query for a page of
    schedules. It must give the same answers as load_team_access for every kind
    of viewer, or a hidden team's name leaks (or a link is refused) on list pages."""
    from app.models import Team, TeamSectionLink, User
    from app.teams import access as A
    from tests.test_teams_gate import build

    w = await build(db)
    link = await db.scalar(select(TeamSectionLink).where(TeamSectionLink.team_id == w.B))
    link.status = "active"  # the section's administrator now leads team B
    team_b = await db.get(Team, w.B)
    team_b.discoverable = False  # hidden: the public page depends on access
    team_a = await db.get(Team, w.A)
    team_a.archived_at = NOW  # archived: nobody may link to it
    await db.commit()

    teams = (await db.scalars(select(Team).order_by(Team.id))).all()
    users = [None, *(await db.scalars(select(User).order_by(User.id))).all()]
    for user in users:
        visible = await A.activity_team_identities(db, user, team_ids={t.id for t in teams})
        linkable = await A.activity_team_identities(db, user) if user is not None else {}
        for team in teams:
            access = await A.load_team_access(db, team, user)
            who = user.email if user is not None else "signed out"
            assert (team.id in visible) == A.may_see_public_page(access), (who, team.name)
            assert (team.id in linkable) == A.may_link_activity(access), (who, team.name)
