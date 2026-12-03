"""
Migration 107: demo nets

Changes:
  nets
      - is_demo: set on every net made from a schedule whose type is
        'demo'. A demo net is listed and works like any other net, but it
        is kept out of statistics, the calendar, the feed and reminders, and
        it deletes itself (services/demo_nets.py, services/net_purge.py).
      - delete_after: when the expiry job deletes a demo net. Set to 24
        hours after creation, then to 24 hours after the net closes.

Additive. Safe to re-run. Run after migration 106 and a database backup.
"""
import os
import sqlite3
import sys

COLUMNS = [
    ("nets", "is_demo", "BOOLEAN NOT NULL DEFAULT 0"),
    ("nets", "delete_after", "DATETIME NULL"),
]


def migrate(db_path: str = None):
    if db_path is None:
        db_path = os.path.join(os.path.dirname(__file__), '..', 'ectlogger.db')

    if not os.path.exists(db_path):
        print(f"Database not found at {db_path}")
        return

    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        for table, column, sql_type in COLUMNS:
            existing = {row[1] for row in cursor.execute(f"PRAGMA table_info({table})")}
            if column in existing:
                print(f"{table}.{column} already exists. Skipping.")
                continue
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}")
            print(f"Added {table}.{column}.")
        conn.commit()
        print("Migration 107 complete.")
    except Exception as e:
        conn.rollback()
        print(f"Migration 107 failed: {e}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate(sys.argv[1] if len(sys.argv) > 1 else None)
