"""Migration 110: the log as sent is revision 0, the first correction revision 1.

Migration 109 as first shipped (2026-12-05) numbered the log as sent 1, so
every sent log printed "Revision 1" in its footers with nothing corrected.
This moves every number down by one: nets.log_revision and
check_in_revisions.revision.

Safe to rerun. It runs only while the old numbering is still in place: no
net at revision 0 and no correction numbered 1. Under the old numbering an
uncorrected sent log is 1 and the first correction is 2, so neither exists;
after this runs, every uncorrected sent log is 0 and every corrected log has
a correction numbered 1, so a second run finds one or the other and stops.
Run after migration 109 and a database backup.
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
        if 'log_revision' not in columns:
            print("Migration 109 has not run; nothing to renumber.")
            return
        at_zero = conn.execute("SELECT COUNT(*) FROM nets WHERE log_revision = 0").fetchone()[0]
        first = conn.execute("SELECT COUNT(*) FROM check_in_revisions WHERE revision = 1").fetchone()[0]
        if at_zero or first:
            print("Migration 110: already renumbered.")
            return
        nets = conn.execute("UPDATE nets SET log_revision = log_revision - 1 WHERE log_revision IS NOT NULL").rowcount
        changes = conn.execute("UPDATE check_in_revisions SET revision = revision - 1").rowcount
        conn.commit()
        print(f"Migration 110 complete: {nets} sent logs and {changes} corrections renumbered.")
    finally:
        conn.close()


if __name__ == '__main__':
    migrate(sys.argv[1] if len(sys.argv) > 1 else None)
