"""
Migration 106: hide while watching

Changes:
  users
      - hide_while_watching: when on, the watchers list net control sees
        (GET /nets/{id}/watchers) counts this account without naming it
        while it watches a net without checking in. Off by default.

Additive. Safe to re-run. Run after migration 105 and a database backup.
"""
import os
import sqlite3
import sys

COLUMNS = [
    ("users", "hide_while_watching", "BOOLEAN NOT NULL DEFAULT 0"),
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
        print("Migration 106 complete.")
    except Exception as e:
        conn.rollback()
        print(f"Migration 106 failed: {e}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate(sys.argv[1] if len(sys.argv) > 1 else None)
