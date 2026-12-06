#!/usr/bin/env python3
"""Bring the database up to the code's schema.

Run from backend/ with the venv's Python, after a backup:

    venv/bin/python scripts/upgrade_db.py           # upgrade
    venv/bin/python scripts/upgrade_db.py --check   # report only; exit 1 if behind

It uses the app's own database address (backend/.env, DATABASE_URL).

- An empty database is built from the models and marked current.
- A database from before Alembic must have had every numbered migration
  (backend/migrations/, through 111). It is marked at revision 0001, the
  baseline, and then upgraded. If migration 111 has not run it stops and says so.
- Then every Alembic revision the database lacks runs, oldest first.

Exit codes: 0 done (or up to date with --check), 1 behind (--check only),
2 cannot upgrade.
"""
import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import inspect  # noqa: E402

from app.database import (  # noqa: E402
    BASELINE_MARKER_TABLE, BASELINE_REVISION, alembic_config, create_and_stamp,
    current_and_head, engine, schema_state,
)


def _upgrade(sync_conn, check: bool) -> int:
    from alembic import command

    state = schema_state(sync_conn)
    if state == "empty":
        if check:
            print("Database is empty; the app builds it on first start.")
            return 0
        create_and_stamp(sync_conn)
        print("Built a new database from the models; it is current.")
        return 0

    if state == "unstamped":
        if BASELINE_MARKER_TABLE not in inspect(sync_conn).get_table_names():
            print("This database has not had every numbered migration: run the scripts in "
                  "backend/migrations/ through 111 first, then this again.")
            return 2
        if check:
            print("Database predates Alembic; it would be marked at the baseline and upgraded.")
            return 1
        command.stamp(alembic_config(sync_conn), BASELINE_REVISION)
        print(f"Marked the database at the baseline, revision {BASELINE_REVISION}.")

    current, head = current_and_head(sync_conn)
    if current == head:
        print(f"Database is current (revision {head}).")
        return 0
    if check:
        print(f"Database is at revision {current}; the code expects {head}.")
        return 1
    command.upgrade(alembic_config(sync_conn), "head")
    print(f"Upgraded the database from revision {current} to {head}.")
    return 0


async def main(check: bool) -> int:
    # Not atomic on SQLite: Python's sqlite3 driver runs schema changes made
    # before the first data change outside the transaction (SQLAlchemy's
    # SQLite dialect docs, "Transactional DDL"). If a revision fails, restore
    # the backup taken before this ran.
    async with engine.begin() as conn:
        code = await conn.run_sync(_upgrade, check)
    await engine.dispose()
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="report only; change nothing")
    sys.exit(asyncio.run(main(parser.parse_args().check)))
