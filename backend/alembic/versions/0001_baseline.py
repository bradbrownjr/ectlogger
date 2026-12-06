"""Baseline: the schema after numbered migration 111.

Until 2026-12-06 the schema was changed by the hand-run scripts in
backend/migrations/ (001 to 111). This revision stands for a database that
has had all of them, and changes nothing. A database from before Alembic is
marked with it by backend/scripts/upgrade_db.py (`alembic stamp`, as
https://alembic.sqlalchemy.org/en/latest/cookbook.html "Building an
Up to Date Database from Scratch" describes for an existing schema), and
every later revision builds on it. alembic/baseline_schema.sql is that
schema as production had it, used by tests/test_alembic.py.

Revision ID: 0001
Revises:
Create Date: 2026-12-06
"""
from typing import Sequence, Union

revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
