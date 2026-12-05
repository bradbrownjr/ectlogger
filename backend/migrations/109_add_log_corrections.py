"""Migration 109: sent-log timestamps and check-in correction history.

Additive and safe to rerun. Run after migration 108 and a database backup.
"""
import os
import sqlite3
import sys


def migrate(db_path: str = None):
    if db_path is None:
        db_path = os.path.join(os.path.dirname(__file__), '..', 'ectlogger.db')
    if not os.path.exists(db_path):
        print(f"Database not found at {db_path}")
        return
    conn = sqlite3.connect(db_path)
    try:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(nets)")}
        if 'log_sent_at' not in columns:
            conn.execute("ALTER TABLE nets ADD COLUMN log_sent_at DATETIME")
            conn.execute("""
                UPDATE nets SET log_sent_at = closed_at
                WHERE UPPER(status) IN ('CLOSED', 'ARCHIVED')
                  AND log_held_since IS NULL
            """)
        if 'log_revision' not in columns:
            conn.execute("ALTER TABLE nets ADD COLUMN log_revision INTEGER")
            conn.execute("UPDATE nets SET log_revision = 1 WHERE log_sent_at IS NOT NULL")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS check_in_revisions (
                id INTEGER PRIMARY KEY,
                net_id INTEGER NOT NULL REFERENCES nets(id) ON DELETE CASCADE,
                check_in_id INTEGER NOT NULL,
                revision INTEGER NOT NULL,
                action VARCHAR(10) NOT NULL,
                before TEXT NOT NULL,
                after TEXT,
                changed_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                changed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS ix_check_in_revisions_id ON check_in_revisions(id)")
        conn.execute("CREATE INDEX IF NOT EXISTS ix_check_in_revisions_net_id ON check_in_revisions(net_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS ix_check_in_revisions_net_revision ON check_in_revisions(net_id, revision)")
        conn.commit()
        print("Migration 109 complete.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate(sys.argv[1] if len(sys.argv) > 1 else None)
