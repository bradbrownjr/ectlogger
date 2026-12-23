"""Long stays with no stated check-out (app/services/long_stays.py).

- check_ins.stay_confirmed_at / stay_confirmed_by_id: net control confirmed
  this row's check-out time, when and who.
- nets.long_stays_asked_at: when net control was asked about the net's long
  stays. Null on every existing net, so none is asked about.

Native ADD COLUMN, no table rebuild: SQLite allows it for a nullable column,
including one with a REFERENCES clause when its default is NULL
(https://www.sqlite.org/lang_altertable.html#alter_table_add_column). The
clause is written out because op.add_column would emit the foreign key as a
separate ADD CONSTRAINT, which SQLite does not have.

Revision ID: 0004_long_stays
Revises: 0003_email_blocks
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0004_long_stays'
down_revision: Union[str, Sequence[str], None] = '0003_email_blocks'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the models already has them; every revision
    # checks first (tests/test_alembic.py).
    bind = op.get_bind()
    check_ins = {c["name"] for c in sa.inspect(bind).get_columns("check_ins")}
    nets = {c["name"] for c in sa.inspect(bind).get_columns("nets")}
    if "stay_confirmed_at" not in check_ins:
        op.add_column("check_ins", sa.Column("stay_confirmed_at", sa.DateTime(timezone=True), nullable=True))
    if "stay_confirmed_by_id" not in check_ins:
        op.execute("ALTER TABLE check_ins ADD COLUMN stay_confirmed_by_id INTEGER "
                   "REFERENCES users (id) ON DELETE SET NULL")
    if "long_stays_asked_at" not in nets:
        op.add_column("nets", sa.Column("long_stays_asked_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    raise NotImplementedError(
        "Revision 0004_long_stays has no downgrade. Restore the database backup taken before the upgrade."
    )
