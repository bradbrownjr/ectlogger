"""A swap can move the rest of the NCS rotation down one date.

ncs_schedule_overrides.shifts_rotation: false on every existing swap, so no
schedule changes. Native ADD COLUMN, no table rebuild: SQLite allows NOT NULL
with a non-null default
(https://www.sqlite.org/lang_altertable.html#alter_table_add_column).

Revision ID: 0005_swap_shifts
Revises: 0004_long_stays
Create Date: 2027-01-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005_swap_shifts'
down_revision: Union[str, Sequence[str], None] = '0004_long_stays'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the models already has it; every revision checks
    # first (tests/test_alembic.py).
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("ncs_schedule_overrides")}
    if "shifts_rotation" not in columns:
        op.add_column("ncs_schedule_overrides",
                      sa.Column("shifts_rotation", sa.Boolean(), nullable=False, server_default="0"))


def downgrade() -> None:
    raise NotImplementedError(
        "Revision 0005_swap_shifts has no downgrade. Restore the database backup taken before the upgrade."
    )
