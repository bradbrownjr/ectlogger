"""Sent-log timestamps and migration backfill."""
import importlib.util
import json
import sqlite3
import asyncio
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import CheckIn, CheckInRevision, CoverageSite, Frequency, Net, NetStatus, User, UserRole
from app.services.log_corrections import lock_sent_log, reconstruct_check_ins, record_check_in_changes, snapshot_check_in
from tests.conftest import auth_headers
from tests.test_net_log_hold import _active_net, _close, sent_logs  # noqa: F401


def test_reconstruction_undoes_edits_and_deletions():
    changes = [
        SimpleNamespace(revision=1, check_in_id=1, before='{"id": 1, "name": "First"}'),
        SimpleNamespace(revision=2, check_in_id=1, before='{"id": 1, "name": "Second"}'),
    ]
    assert reconstruct_check_ins([], changes, 0) == [{"id": 1, "name": "First"}]
    assert reconstruct_check_ins([], changes, 1) == [{"id": 1, "name": "Second"}]
    assert reconstruct_check_ins([], changes, 2) == []


def test_sent_log_backfill_is_idempotent(tmp_path):
    path = tmp_path / "migration.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE nets (id INTEGER PRIMARY KEY, status TEXT, closed_at DATETIME, log_held_since DATETIME)")
        db.executemany("INSERT INTO nets VALUES (?, ?, ?, ?)", [
            (1, "CLOSED", "2026-01-01", None),
            (2, "archived", "2026-01-02", None),
            (3, "CLOSED", "2026-01-03", "2026-01-03"),
            (4, "ACTIVE", None, None),
        ])
    migration = Path(__file__).resolve().parents[1] / "migrations" / "109_add_log_corrections.py"
    spec = importlib.util.spec_from_file_location("migration_109", migration)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.migrate(str(path))
    module.migrate(str(path))
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT log_sent_at FROM nets ORDER BY id").fetchall() == [
            ("2026-01-01",), ("2026-01-02",), (None,), (None,),
        ]
        assert db.execute("SELECT log_revision FROM nets ORDER BY id").fetchall() == [(0,), (0,), (None,), (None,)]


def _migration_110():
    path = Path(__file__).resolve().parents[1] / "migrations" / "110_renumber_log_revisions.py"
    spec = importlib.util.spec_from_file_location("migration_110", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_renumbering_moves_everything_down_once(tmp_path):
    """Old numbering: sent log 1, first correction 2. Rerunning changes nothing."""
    path = tmp_path / "renumber.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE nets (id INTEGER PRIMARY KEY, log_revision INTEGER)")
        db.execute("CREATE TABLE check_in_revisions (id INTEGER PRIMARY KEY, revision INTEGER)")
        db.executemany("INSERT INTO nets VALUES (?, ?)", [(1, 1), (2, 3), (3, None)])
        db.executemany("INSERT INTO check_in_revisions VALUES (?, ?)", [(1, 2), (2, 3)])
    module = _migration_110()
    module.migrate(str(path))
    module.migrate(str(path))
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT log_revision FROM nets ORDER BY id").fetchall() == [(0,), (2,), (None,)]
        assert db.execute("SELECT revision FROM check_in_revisions ORDER BY id").fetchall() == [(1,), (2,)]


def test_renumbering_rerun_with_only_corrected_logs(tmp_path):
    """No uncorrected log left at 0: the correction numbered 1 still stops a rerun."""
    path = tmp_path / "renumber.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE nets (id INTEGER PRIMARY KEY, log_revision INTEGER)")
        db.execute("CREATE TABLE check_in_revisions (id INTEGER PRIMARY KEY, revision INTEGER)")
        db.execute("INSERT INTO nets VALUES (1, 2)")
        db.execute("INSERT INTO check_in_revisions VALUES (1, 2)")
    module = _migration_110()
    module.migrate(str(path))
    module.migrate(str(path))
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT log_revision FROM nets").fetchall() == [(1,)]
        assert db.execute("SELECT revision FROM check_in_revisions").fetchall() == [(1,)]


@pytest.mark.asyncio
async def test_close_and_held_send_stamp_time(client, db, owner, sent_logs):
    plain_id = await _active_net(client, db, owner)
    assert (await _close(client, plain_id, owner)).status_code == 200
    await db.refresh(await db.get(Net, plain_id))
    assert (await db.get(Net, plain_id)).log_sent_at is not None

    held_id = await _active_net(client, db, owner)
    assert (await _close(client, held_id, owner, hold_log=True)).status_code == 200
    held = await db.get(Net, held_id)
    await db.refresh(held)
    assert held.log_sent_at is None
    response = await client.post(f"/api/nets/{held_id}/send-log", headers=auth_headers(owner))
    assert response.status_code == 200
    await db.refresh(held)
    assert held.log_sent_at is not None


@pytest.mark.asyncio
async def test_close_keeps_existing_sent_time(client, db, owner, sent_logs):
    from datetime import datetime, timezone

    original = datetime(2026, 1, 1, tzinfo=timezone.utc)
    net_id = await _active_net(client, db, owner, log_sent_at=original)
    assert (await _close(client, net_id, owner)).status_code == 200
    net = await db.get(Net, net_id)
    await db.refresh(net)
    assert net.log_sent_at.replace(tzinfo=timezone.utc) == original


async def _log_fixture(db, owner, *, sent=True, held=False, rows=1):
    now = datetime.now(timezone.utc)
    net = Net(name="Corrections", owner_id=owner.id, status=NetStatus.CLOSED if held or sent else NetStatus.ACTIVE,
              log_sent_at=now if sent else None, log_revision=0 if sent else None,
              log_held_since=now if held else None)
    db.add(net)
    await db.flush()
    check_ins = [CheckIn(net_id=net.id, callsign="W1TEST", name="Original", location="Town",
                         notes="call 207-555-1212", checked_in_at=now) for _ in range(rows)]
    db.add_all(check_ins)
    await db.commit()
    return net.id, [row.id for row in check_ins]


@pytest.mark.asyncio
@pytest.mark.parametrize("held", [False, True])
async def test_open_and_held_edits_are_not_corrections(client, db, owner, held):
    net_id, ids = await _log_fixture(db, owner, sent=False, held=held)
    response = await client.put(f"/api/check-ins/check-ins/{ids[0]}", json={"name": "Changed"}, headers=auth_headers(owner))
    assert response.status_code == 200, response.text
    assert (await db.execute(select(CheckInRevision).where(CheckInRevision.net_id == net_id))).scalars().all() == []


@pytest.mark.asyncio
async def test_edits_deletion_reconstruction_and_guest_redaction(client, db, owner):
    net_id, ids = await _log_fixture(db, owner)
    endpoint = f"/api/check-ins/check-ins/{ids[0]}"
    headers = auth_headers(owner)
    # Hand raising is excluded from the document fields.
    assert (await client.put(endpoint, json={"hand_raised": True}, headers=headers)).status_code == 200
    assert (await client.put(endpoint, json={"name": "Original"}, headers=headers)).status_code == 200
    assert (await client.put(endpoint, json={"name": "Second"}, headers=headers)).status_code == 200
    assert (await client.put(endpoint, json={"name": "Third"}, headers=headers)).status_code == 200
    assert (await client.delete(endpoint, headers=headers)).status_code == 204
    net = (await client.get(f"/api/nets/{net_id}", headers=headers)).json()
    assert net['log_revision'] == 3 and net['log_revision_at'] is not None
    history = (await client.get(f"/api/nets/{net_id}/revisions")).json()
    assert [item['number'] for item in history] == [0, 1, 2, 3]
    assert history[1]['who'] == owner.callsign and 'name' in history[1]['summary']
    for rev, name in [(0, 'Original'), (1, 'Second'), (2, 'Third'), (3, 'Third')]:
        response = await client.get(f"/api/check-ins/nets/{net_id}/check-ins", params={"revision": rev})
        assert response.status_code == 200, response.text
        row = response.json()[0]
        assert row['name'] == name and row['deleted'] == (rev == 3)
        assert '207-555-1212' not in str(row)
        if rev > 0:
            assert row['original_values']['name'] == 'Original'
            assert '207-555-1212' not in str(row['original_values'])
    assert (await client.get(f"/api/check-ins/nets/{net_id}/check-ins?revision=4")).status_code == 400
    csv = await client.get(f"/api/nets/{net_id}/export/csv")
    assert '-rev3.csv' in csv.headers['content-disposition']
    assert csv.text.startswith('Check-in Time,')


@pytest.mark.asyncio
async def test_checkout_siblings_are_one_revision(client, db, owner):
    net_id, ids = await _log_fixture(db, owner, rows=2)
    response = await client.put(f"/api/check-ins/check-ins/{ids[0]}", json={"status": "checked_out"}, headers=auth_headers(owner))
    assert response.status_code == 200, response.text
    changes = (await db.execute(select(CheckInRevision).where(CheckInRevision.net_id == net_id))).scalars().all()
    assert len(changes) == 2 and {row.revision for row in changes} == {1}


@pytest.mark.asyncio
async def test_coverage_site_removal_is_one_revision(client, db, owner):
    net_id, ids = await _log_fixture(db, owner, rows=2)
    site = CoverageSite(net_id=net_id, name="Shelter", site_type="shelter")
    db.add(site)
    await db.flush()
    for row_id in ids:
        (await db.get(CheckIn, row_id)).coverage_site_id = site.id
    await db.commit()
    response = await client.put(f"/api/nets/{net_id}/coverage-sites", json=[], headers=auth_headers(owner))
    assert response.status_code == 200, response.text
    changes = (await db.execute(select(CheckInRevision).where(CheckInRevision.net_id == net_id))).scalars().all()
    assert len(changes) == 2 and {row.revision for row in changes} == {1}


@pytest.mark.asyncio
async def test_can_hear_position_records_only_document_changes(client, db, owner):
    net_id, ids = await _log_fixture(db, owner)
    net = await db.get(Net, net_id)
    net.propagation_logging_enabled = True
    await db.commit()
    endpoint = f"/api/nets/{net_id}/can-hear-reports"
    payload = {"reporter_check_in_id": ids[0], "heard_check_in_ids": []}
    assert (await client.put(endpoint, json=payload, headers=auth_headers(owner))).status_code == 200
    payload['operating_position'] = 'Field'
    response = await client.put(endpoint, json=payload, headers=auth_headers(owner))
    assert response.status_code == 200, response.text
    changes = (await db.execute(select(CheckInRevision).where(CheckInRevision.net_id == net_id))).scalars().all()
    assert len(changes) == 1 and changes[0].revision == 1


@pytest.mark.asyncio
async def test_frequency_merge_moves_snapshots_and_records_no_revision(client, db, owner, admin):
    """A merge is housekeeping, not a correction: no new revision, but saved
    snapshots point at the kept entry so a past revision still renders."""
    net_id, ids = await _log_fixture(db, owner, rows=1)
    keep = Frequency(frequency="146.700", mode="FM", description="Kept")
    drop = Frequency(frequency="146.700", mode="FM", description="Merged")
    db.add_all([keep, drop])
    await db.flush()
    keep_id = keep.id
    row = await db.get(CheckIn, ids[0])
    row.frequency_id = drop.id
    row.available_frequencies = f'[{drop.id}]'
    db.add(CheckInRevision(net_id=net_id, check_in_id=ids[0], revision=1, action="edit",
                           before=json.dumps({"id": ids[0], "frequency_id": drop.id, "available_frequencies": f"[{drop.id}]"}),
                           after=json.dumps({"id": ids[0], "frequency_id": drop.id, "available_frequencies": f"[{drop.id}]"})))
    net = await db.get(Net, net_id)
    net.log_revision = 1
    await db.commit()
    response = await client.post('/api/frequencies/admin/merge',
                                 json={'keep_id': keep.id, 'drop_id': drop.id}, headers=auth_headers(admin))
    assert response.status_code == 200, response.text
    db.expire_all()
    changes = (await db.execute(select(CheckInRevision).where(CheckInRevision.net_id == net_id))).scalars().all()
    assert len(changes) == 1
    assert (await db.get(Net, net_id)).log_revision == 1
    for snap in (json.loads(changes[0].before), json.loads(changes[0].after)):
        assert snap["frequency_id"] == keep_id
        assert json.loads(snap["available_frequencies"]) == [keep_id]


@pytest.mark.asyncio
async def test_concurrent_revision_allocation(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'concurrent.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        user = User(email="concurrent@example.com", callsign="W1TEST", role=UserRole.USER, is_active=True)
        db.add(user)
        await db.flush()
        net_id, ids = await _log_fixture(db, user, rows=2)
        user_id = user.id

    async def change(row_id):
        async with factory() as db:
            net = await db.get(Net, net_id)
            user = await db.get(User, user_id)
            row = await db.get(CheckIn, row_id)
            before = snapshot_check_in(row)
            row.name = "Changed"
            number = await record_check_in_changes(db, net, user, [(row, before, 'edit')])
            await db.commit()
            return number

    assert sorted(await asyncio.gather(*(change(row_id) for row_id in ids))) == [1, 2]

    async def change_same(name):
        async with factory() as db:
            net = await db.get(Net, net_id)
            user = await db.get(User, user_id)
            row = await db.get(CheckIn, ids[0])
            await lock_sent_log(db, net)
            await db.refresh(row)
            before = snapshot_check_in(row)
            row.name = name
            number = await record_check_in_changes(db, net, user, [(row, before, 'edit')])
            await db.commit()
            return number

    assert sorted(await asyncio.gather(change_same('Fourth'), change_same('Fifth'))) == [3, 4]
    async with factory() as db:
        changes = (await db.execute(select(CheckInRevision).where(
            CheckInRevision.net_id == net_id, CheckInRevision.revision.in_([3, 4])
        ).order_by(CheckInRevision.revision))).scalars().all()
        assert json.loads(changes[1].before)['name'] == json.loads(changes[0].after)['name']
    await engine.dispose()

@pytest.mark.asyncio
async def test_ics309_revisions_and_guest_redaction(client, db, owner):
    net_id, ids = await _log_fixture(db, owner)
    endpoint = f"/api/check-ins/check-ins/{ids[0]}"
    headers = auth_headers(owner)
    export = f"/api/nets/{net_id}/export/ics309"
    assert (await client.put(endpoint, json={"callsign": "W1EDIT", "location": "call 207-555-1212"}, headers=headers)).status_code == 200
    assert (await client.delete(endpoint, headers=headers)).status_code == 204
    for revision in (0, 1, 2):
        response = await client.get(export, params={"format": "json", "revision": revision})
        assert response.status_code == 200, response.text
        entry = response.json()['entries'][0]
        assert entry['from_station'] == ('W1TEST' if revision == 0 else 'W1EDIT')
        assert entry['deleted'] == (revision == 2)
        assert entry['corrected'] == (revision > 0)
        assert '207-555-1212' not in str(entry)
        if revision > 0:
            assert entry['original_values']['from_station'] == 'W1TEST'
    assert (await client.get(export, params={"format": "json", "revision": 3})).status_code == 400

@pytest.mark.asyncio
async def test_ics309_unchanged_and_in_person_correction(client, db, owner):
    net_id, ids = await _log_fixture(db, owner)
    export = f"/api/nets/{net_id}/export/ics309"
    before = await client.get(export, params={"format": "json"})
    assert before.status_code == 200
    assert before.json()['entries'][0]['corrected'] is False
    update = await client.put(f"/api/check-ins/check-ins/{ids[0]}", json={"status": "in_person"}, headers=auth_headers(owner))
    assert update.status_code == 200, update.text
    current = await client.get(export, params={"format": "json"})
    assert current.status_code == 200, current.text
    entry = current.json()['entries'][0]
    assert entry['deleted'] is True and entry['from_station'] == 'W1TEST'
    assert (await client.get(export, params={"format": "json", "revision": 0})).json()["entries"][0]["deleted"] is False
