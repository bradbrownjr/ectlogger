"""Alembic: the revisions bring production's schema to the models, and keep data.

alembic/baseline_schema.sql is production's schema when Alembic was adopted.
The main test builds a database from it, runs every revision, and compares the
result with the models using the same rules as autogenerate
(app/schema_compare.py). It fails when a model changes with no revision, or a
revision does something the models do not describe.
"""
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory

import app.models  # noqa: F401
from app.database import (
    BASELINE_REVISION, Base, alembic_config, create_and_stamp, schema_state,
)
from app.schema_compare import compare_type, is_sqlite_rowid_nullable, make_include_object

BASELINE = Path(__file__).resolve().parent.parent / "alembic" / "baseline_schema.sql"


def _baseline_engine(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'baseline.db'}")
    with engine.begin() as conn:
        conn.connection.executescript(BASELINE.read_text())
    return engine


def _upgrade(engine, stamp=BASELINE_REVISION):
    """What scripts/upgrade_db.py does to a database from before Alembic."""
    with engine.begin() as conn:
        if stamp:
            command.stamp(alembic_config(conn), stamp)
        command.upgrade(alembic_config(conn), "head")


def _differences(engine):
    with engine.connect() as conn:
        context = MigrationContext.configure(conn, opts={
            "compare_type": compare_type,
            "include_object": make_include_object("sqlite"),
        })
        diffs = compare_metadata(context, Base.metadata)
    flat = []
    for diff in diffs:
        flat.extend(diff if isinstance(diff, list) else [diff])
    return [d for d in flat if not is_sqlite_rowid_nullable("sqlite", d, Base.metadata)]


def _head():
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def test_one_head():
    """Two branches each adding a revision on the same parent leave two heads,
    and `alembic upgrade head` refuses to run. Merge them (`alembic merge`)."""
    assert len(ScriptDirectory.from_config(alembic_config()).get_heads()) == 1


def test_revisions_bring_production_schema_to_the_models(tmp_path):
    engine = _baseline_engine(tmp_path)
    assert _differences(engine), "the baseline should differ before upgrading"
    _upgrade(engine)
    assert _differences(engine) == []
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == _head()
        assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"


def test_database_built_from_models_upgrades_cleanly(tmp_path):
    """A database made by create_all (a test or seeded copy) then stamped at
    the baseline: every revision must cope with it already being current."""
    engine = create_engine(f"sqlite:///{tmp_path / 'models.db'}")
    with engine.begin() as conn:
        Base.metadata.create_all(conn)
    _upgrade(engine)
    assert _differences(engine) == []


def test_new_database_is_built_and_stamped(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'new.db'}")
    with engine.begin() as conn:
        assert schema_state(conn) == "empty"
        create_and_stamp(conn)
    with engine.connect() as conn:
        assert schema_state(conn) == "alembic"
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == _head()
    assert _differences(engine) == []


def test_rebuilt_tables_keep_rows_ids_and_delete_rules(tmp_path):
    engine = _baseline_engine(tmp_path)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, email, callsign, role, is_active) "
                          "VALUES (7, 'a@example.com', 'W1AW', 'USER', 1)"))
        conn.execute(text("INSERT INTO chat_mutes (id, net_id, muter_user_id, muted_user_id) "
                          "VALUES (41, 3, 7, 8)"))
        conn.execute(text("INSERT INTO chat_net_mutes (id, net_id, muted_user_id, applied_by_user_id) "
                          "VALUES (5, 3, 8, 7)"))
        conn.execute(text("INSERT INTO whats_new_send_log (id, user_id, sent_date) "
                          "VALUES (900, 7, '2026-12-01')"))
        conn.execute(text("INSERT INTO app_settings (id, maintenance_banner_scheduled_start) "
                          "VALUES (1, '2026-12-24 15:00:00.000000')"))
    _upgrade(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT id, net_id, muter_user_id, muted_user_id FROM chat_mutes")).fetchall() == [(41, 3, 7, 8)]
        assert conn.execute(text("SELECT id FROM chat_net_mutes")).scalar() == 5
        assert conn.execute(text("SELECT id, user_id, sent_date FROM whats_new_send_log")).fetchall() == [(900, 7, "2026-12-01")]
        # A declared-type change to DATETIME once turned this into 2026.
        assert conn.execute(text("SELECT maintenance_banner_scheduled_start FROM app_settings")).scalar() == "2026-12-24 15:00:00.000000"
        for table in ("chat_mutes", "chat_net_mutes", "whats_new_send_log"):
            sql = conn.execute(text("SELECT sql FROM sqlite_master WHERE name = :t"), {"t": table}).scalar()
            assert "AUTOINCREMENT" in sql, table
            actions = {row[6] for row in conn.execute(text(f"PRAGMA foreign_key_list({table})"))}
            assert actions == {"CASCADE"}, table
        # The unique rule is enforced under its new name.
        with pytest.raises(Exception, match="UNIQUE"):
            conn.execute(text("INSERT INTO chat_net_mutes (net_id, muted_user_id, applied_by_user_id) VALUES (3, 8, 9)"))


def test_unused_table_with_rows_is_not_dropped(tmp_path):
    engine = _baseline_engine(tmp_path)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO template_announcements (template_id, text) VALUES (1, 'x')"))
    with pytest.raises(RuntimeError, match="template_announcements holds 1 rows"):
        _upgrade(engine)
