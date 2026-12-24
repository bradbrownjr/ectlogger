"""Deleting a team (app/teams/deletion.py).

Pinned:
- only a team administrator, with the name typed, and only when nobody is signed in to an activity
- nothing goes until the date, and Restore stops it
- the purge leaves no row naming the team, in any table the models hang off it
- its nets, schedules, accounts, files of other teams and the activity log stay
- a Team only net doesn't open to everyone
Synthetic data only.
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

import app.email.team_deletion as notices
from app.models import AuditEvent, CoverageSite, Net, NetStatus, NetTemplate, Team, TeamHistory, TeamLocation, TeamTagBoard, User
from app.services import net_purge
from app.teams import deletion
from tests.test_demo_nets import _dangling_references, _ensure_row, _tables_hanging_off
from tests.test_teams_custom_fields import build, call

pytestmark = pytest.mark.asyncio


@pytest.fixture
def mailed(monkeypatch):
    sent = []

    async def fake(to_email, subject, html_content):
        sent.append((to_email, subject, html_content))
    monkeypatch.setattr(notices, "send_email", fake)
    return sent


@pytest.fixture
def folders(monkeypatch, tmp_path):
    for name in ("LIBRARY_DIR", "CERTIFICATE_DIR", "MAINTENANCE_DOCUMENT_DIR", "OWNERSHIP_DOCUMENT_DIR", "ACTIVITY_FILE_DIR"):
        monkeypatch.setattr(deletion.library, name, tmp_path / name)

    def fill(team_id):
        for folder in deletion.file_folders(team_id):
            folder.mkdir(parents=True)
            (folder / "a.pdf").write_bytes(b"%PDF-")
    return fill


async def ask(client, team, user, name=None, version=None):
    return await call(client, "POST", f"/{team.id}/delete", user,
                      json={"version": version or team.version, "name": team.name if name is None else name})


async def later(db, days):
    return await deletion.purge_due_teams(db, datetime.now(timezone.utc) + timedelta(days=days))


async def test_who_and_how(client, db, owner, mailed):
    team, target, users, _ = await build(db, owner)
    assert (await ask(client, team, users["teammate"])).status_code == 403
    assert (await ask(client, team, owner, name="Something else")).status_code == 422
    assert (await ask(client, team, owner, version=team.version + 1)).status_code == 409
    board = TeamTagBoard(team_id=team.id, name="Drill", kind="training", opened_at=datetime.now(timezone.utc))
    db.add(board)
    await db.commit()
    assert (await ask(client, team, owner)).status_code == 409
    assert mailed == []
    board.closed_at = datetime.now(timezone.utc)
    await db.commit()

    resp = await ask(client, team, owner, name=f"  {team.name} ")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["archived"] is True
    left = datetime.fromisoformat(body["delete_after"].replace("Z", "+00:00")) - datetime.now(timezone.utc)
    assert timedelta(days=29, hours=23) < left <= timedelta(days=30)
    assert [address for address, *_ in mailed] == [owner.email]
    assert team.name in mailed[0][1]
    # Asking again neither moves the date nor sends another email.
    again = await ask(client, team, owner, version=body["version"])
    assert (again.status_code, again.json()["delete_after"]) == (200, body["delete_after"])
    assert len(mailed) == 1
    # A teammate still reads it, with the date.
    seen = (await call(client, "GET", f"/{team.id}", users["teammate"])).json()
    assert seen["delete_after"] == body["delete_after"]


async def test_asking_again_and_again_stops_emailing(client, db, owner, mailed):
    team, *_ = await build(db, owner)
    version = team.version
    for _ in range(5):
        version = (await ask(client, team, owner, version=version)).json()["version"]
        version = (await call(client, "POST", f"/{team.id}/restore", owner, json={"version": version})).json()["version"]
    assert len(mailed) == 3


async def test_nothing_goes_early_and_restore_stops_it(client, db, owner, mailed, folders):
    team, *_ = await build(db, owner)
    folders(team.id)
    body = (await ask(client, team, owner)).json()
    assert await later(db, 29) == []
    resp = await call(client, "POST", f"/{team.id}/restore", owner, json={"version": body["version"]})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["archived"], resp.json()["delete_after"]) == (False, None)
    assert await later(db, 365) == []
    assert all(folder.is_dir() for folder in deletion.file_folders(team.id))
    # An archived team nobody asked to delete stays, however old.
    row = await db.get(Team, team.id, populate_existing=True)
    row.archived_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
    await db.commit()
    assert await later(db, 365) == []


async def test_the_purge_leaves_no_row_behind(client, db, owner, mailed, folders):
    team, *_ = await build(db, owner)
    other = Team(name="Keep", kind="team", created_at=datetime.now(timezone.utc))
    db.add(other)
    await db.flush()
    team_id, other_id, owner_id = team.id, other.id, owner.id
    template = NetTemplate(name="Weekly", owner_id=owner.id, team_id=team_id, team_only=True)
    net = Net(name="Linked", owner_id=owner.id, status=NetStatus.CLOSED, team_id=team_id, team_only=True)
    kept_net = Net(name="Other", owner_id=owner.id, status=NetStatus.CLOSED, team_id=other_id)
    place = TeamLocation(team_id=team_id, name="Shelter", location_type="shelter", is_supported=True, created_at=datetime.now(timezone.utc))
    db.add_all([template, net, kept_net, place])
    await db.flush()
    site = CoverageSite(net_id=net.id, name="Shelter", site_type="shelter", team_location_id=place.id)
    db.add(site)
    await db.commit()

    # Asked first: the made-up rows below are only good for deleting.
    assert (await ask(client, team, owner)).status_code == 200
    # One row in every table with a path to teams, whatever they are today.
    fixed = {"teams": team_id, "users": owner.id, "nets": net.id, "net_templates": template.id,
             "coverage_sites": site.id, "team_locations": place.id}
    made: dict = {}
    # team_invites is a schedule's staff invite, and the schedule stays.
    hanging = [t for t in _tables_hanging_off("teams") if t.name.startswith("team_") and t.name != "team_invites"]
    assert len(hanging) > 80
    for table in hanging:
        # A table the fixture filled already has one, and may allow only one.
        found = await db.scalar(select(table.c.id).order_by(table.c.id).limit(1)) if "id" in table.c else None
        if found is not None:
            fixed.setdefault(table.name, found)
        await _ensure_row(db, table, made, fixed, {})
    await db.commit()
    before = await _dangling_references(db)
    folders(team_id)
    folders(other_id)
    ids = net.id, template.id, kept_net.id, site.id

    assert await later(db, 31) == [team_id]
    db.expire_all()

    assert await db.scalar(select(Team.id).where(Team.id == team_id)) is None
    assert before == [] and await _dangling_references(db) == []
    for table in hanging:
        if table.name in made and "id" in table.c:
            assert await db.scalar(select(table.c.id).where(table.c.id == made[table.name])) is None, table.name
    net, template, kept_net, site = [await db.get(model, id_) for model, id_ in zip((Net, NetTemplate, Net, CoverageSite), ids)]
    assert (net.team_id, template.team_id, kept_net.team_id, site.team_location_id) == (None, None, other_id, None)
    # Still closed to everyone outside (tests/test_team_only_nets.py reads one).
    assert net.team_only and template.team_only
    assert await db.get(User, owner_id) is not None
    assert not any(folder.exists() for folder in deletion.file_folders(team_id))
    assert all(folder.is_dir() for folder in deletion.file_folders(other_id))
    logged = (await db.scalars(select(AuditEvent.action).where(AuditEvent.target_type == "team", AuditEvent.target_id == team_id)
                               .order_by(AuditEvent.id))).all()
    assert logged[-2:] == ["team.deletion_scheduled", "team.deleted"]
    assert await later(db, 31) == []


async def test_more_rows_than_one_statement_takes(client, db, owner, mailed, monkeypatch):
    monkeypatch.setattr(net_purge, "MAX_IDS", 7)
    team, *_ = await build(db, owner)
    db.add_all([TeamHistory(team_id=team.id, action="team.updated", created_at=datetime.now(timezone.utc)) for _ in range(40)])
    await db.commit()
    team_id = team.id
    assert (await ask(client, team, owner)).status_code == 200
    assert await later(db, 31) == [team_id]
    left = (await db.execute(select(TeamHistory.team_id, TeamHistory.action))).all()
    assert [row for row in left if row[0] == team_id] == [], left
    assert await _dangling_references(db) == []


async def test_one_that_fails_does_not_hold_back_the_next(client, db, owner, mailed, monkeypatch):
    first, *_ = await build(db, owner)
    second = Team(name="Second", kind="team", created_at=datetime.now(timezone.utc))
    db.add(second)
    await db.flush()
    for row in (first, second):
        row.archived_at = row.delete_after = datetime(2026, 1, 1, tzinfo=timezone.utc)
    await db.commit()
    first_id, second_id = first.id, second.id
    real = deletion.delete_table_rows

    async def flaky(session, table, ids):
        if ids == {first_id}:
            raise RuntimeError("no")
        return await real(session, table, ids)
    monkeypatch.setattr(deletion, "delete_table_rows", flaky)
    assert await later(db, 0) == [second_id]
    assert await db.scalar(select(Team.id).where(Team.id == first_id)) == first_id
