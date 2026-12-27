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


def test_adopted_library_items_become_version_1(tmp_path):
    """0040: every page and file out of draft keeps its text or file as
    version 1, and nothing already stored changes."""
    engine = create_engine(f"sqlite:///{tmp_path / 'library.db'}")
    with engine.begin() as conn:
        create_and_stamp(conn)
        command.downgrade(alembic_config(conn), "0039")
        item = text("INSERT INTO team_library_items (id, team_id, kind, title, category, body, url, status, visibility, "
                    "sort_order, effective_on, created_at, updated_at, version) VALUES (:id, 1, :kind, 'T', 'procedure', "
                    ":body, :url, :status, 'members', 0, '2026-01-02', '2026-01-01 00:00:00.000000', :updated, 4)")
        for id_, kind, status, body in ((1, "page", "adopted", "# One\n\n\"quoted\""), (2, "page", "draft", "not yet"),
                                        (3, "page", "superseded", None), (4, "file", "adopted", None),
                                        (5, "link", "adopted", None), (6, "file", "draft", None),
                                        (7, "file", "adopted", None)):
            conn.execute(item, dict(id=id_, kind=kind, status=status, body=body,
                                    url="https://example.com" if kind == "link" else None,
                                    updated="2026-02-02 00:00:00.000000" if id_ == 1 else None))
        for id_, item_id, current in ((11, 4, 0), (12, 4, 1), (13, 6, 1)):
            conn.execute(text("INSERT INTO team_library_files (id, item_id, file_name, stored_name, content_type, size, "
                              "sha256, uploaded_at, is_current) VALUES (:id, :item, 'a.pdf', :stored, 'application/pdf', 1, "
                              "'0', '2026-01-01 00:00:00.000000', :current)"),
                         dict(id=id_, item=item_id, stored=f"{id_}.pdf", current=current))
        read = "SELECT id, team_id, kind, title, body, url, status, effective_on, updated_at, version FROM team_library_items"
        items, files = conn.execute(text(read)).fetchall(), conn.execute(text("SELECT * FROM team_library_files")).fetchall()
        command.upgrade(alembic_config(conn), "head")
        assert conn.execute(text(read)).fetchall() == items
        assert conn.execute(text("SELECT * FROM team_library_files")).fetchall() == files
        rows = conn.execute(text("SELECT item_id, number, state, body, file_id, effective_on, updated_at, adopted_at, "
                                 "approved_by, adopted_by_label FROM team_library_versions ORDER BY item_id")).fetchall()
        created, unknown = "2026-01-01 00:00:00.000000", (None, None, None)
        assert rows == [
            (1, 1, "adopted", "# One\n\n\"quoted\"", None, "2026-01-02", "2026-02-02 00:00:00.000000", *unknown),
            (3, 1, "adopted", "", None, "2026-01-02", created, *unknown),
            (4, 1, "adopted", None, 12, "2026-01-02", created, *unknown),
            (7, 1, "adopted", None, None, "2026-01-02", created, *unknown),
        ]
        assert set(conn.execute(text("SELECT confirm_requested, confirm_from_number FROM team_library_items")).fetchall()) == {(0, None)}
    assert _differences(engine) == []


def test_photos_keep_their_rows_and_may_lose_their_account(tmp_path):
    """0068 rebuilds chat_images so user_id can be null, and drops two columns."""
    engine = _baseline_engine(tmp_path)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO chat_images (id, net_id, user_id, message_id, image_path, thumb_path, mime_type, "
                          "width, height, size_bytes, created_at) VALUES (9, 3, 7, 41, '3/a.png', '3/a.webp', 'image/png', "
                          "4, 5, 6, '2026-12-01 10:00:00')"))
    _upgrade(engine)
    with engine.begin() as conn:
        assert [tuple(r) for r in conn.execute(text("SELECT * FROM chat_images"))] == [
            (9, 3, 7, 41, "3/a.png", "3/a.webp", "image/png", 4, 5, 6, "2026-12-01 10:00:00")]
        rules = {r[3]: r[6] for r in conn.execute(text("PRAGMA foreign_key_list(chat_images)"))}
        assert rules == {"net_id": "CASCADE", "user_id": "SET NULL", "message_id": "SET NULL"}
        conn.execute(text("UPDATE chat_images SET user_id = NULL"))
        assert not {"held_note", "legal_owner"} & {r[1] for r in conn.execute(text("PRAGMA table_info(team_assets)"))}
