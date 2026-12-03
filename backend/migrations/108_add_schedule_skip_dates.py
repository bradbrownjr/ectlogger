"""
Migration 108: skip dates for recurring schedules (GitHub #25)

Changes:
  schedule_skip_dates - dates a recurring schedule does not meet, as rules a
                        net manager writes (one date, the same date every
                        year, the nth or last weekday of a month, or the
                        weekday on or before a date). services/skip_dates.py
                        expands them.
  net_templates
      - rotation_skip_mode: 'sit_out' (the on-duty operator misses that date,
        the default and how a rotation cancel has always worked) or 'wait'
        (the rotation does not move on a skipped date).
      - rotation_skip_mode_since: when the schedule was switched to 'wait'.
        Only skipped dates from then on hold the rotation, so switching never
        moves an operator's date by itself.

Additive. Safe to re-run. Run after migration 107 and a database backup.
"""
import os
import sqlite3
import sys

COLUMNS = [
    ("net_templates", "rotation_skip_mode", "VARCHAR(20) NOT NULL DEFAULT 'sit_out'"),
    ("net_templates", "rotation_skip_mode_since", "DATETIME NULL"),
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
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='schedule_skip_dates'")
        if cursor.fetchone():
            print("Table schedule_skip_dates already exists. Skipping.")
        else:
            cursor.execute("""
                CREATE TABLE schedule_skip_dates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    template_id INTEGER NOT NULL REFERENCES net_templates(id) ON DELETE CASCADE,
                    label VARCHAR(100) NOT NULL,
                    rule VARCHAR(20) NOT NULL,
                    on_date DATE,
                    month INTEGER,
                    day INTEGER,
                    weekday INTEGER,
                    nth INTEGER,
                    created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cursor.execute("CREATE INDEX ix_schedule_skip_dates_id ON schedule_skip_dates(id)")
            cursor.execute("CREATE INDEX ix_schedule_skip_dates_template_id ON schedule_skip_dates(template_id)")
            print("Created schedule_skip_dates.")

        for table, column, sql_type in COLUMNS:
            existing = {row[1] for row in cursor.execute(f"PRAGMA table_info({table})")}
            if column in existing:
                print(f"{table}.{column} already exists. Skipping.")
                continue
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}")
            print(f"Added {table}.{column}.")
        conn.commit()
        print("Migration 108 complete.")
    except Exception as e:
        conn.rollback()
        print(f"Migration 108 failed: {e}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate(sys.argv[1] if len(sys.argv) > 1 else None)
