"""A start date for a new NCS rotation order, and one-for-one trades.

- net_templates.rotation_start_date / previous_rotation_anchor /
  previous_rotation_saved_at and ncs_previous_rotation_members: the order
  before the current one, used for dates before the start date.
- ncs_schedule_overrides.trade_date: links the two swaps of a trade.

All null or empty on existing schedules, so none changes. Native ADD COLUMN
and CREATE TABLE, no table rebuild.

Revision ID: 0006_rotation_start
Revises: 0005_swap_shifts
Create Date: 2027-01-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0006_rotation_start'
down_revision: Union[str, Sequence[str], None] = '0005_swap_shifts'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the models already has these; every revision
    # checks first (tests/test_alembic.py).
    inspector = sa.inspect(op.get_bind())

    def add_missing(table, *columns):
        have = {c["name"] for c in inspector.get_columns(table)}
        for column in columns:
            if column.name not in have:
                op.add_column(table, column)

    add_missing(
        "net_templates",
        sa.Column("rotation_start_date", sa.Date(), nullable=True),
        sa.Column("previous_rotation_anchor", sa.DateTime(timezone=True), nullable=True),
        sa.Column("previous_rotation_saved_at", sa.DateTime(timezone=True), nullable=True),
    )
    add_missing("ncs_schedule_overrides", sa.Column("trade_date", sa.DateTime(timezone=True), nullable=True))
    if "ncs_previous_rotation_members" not in inspector.get_table_names():
        op.create_table(
            "ncs_previous_rotation_members",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("template_id", sa.Integer(), sa.ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
            sa.Column("callsign", sa.String(50), nullable=True),
            sa.Column("position", sa.Integer(), nullable=False),
        )
        op.create_index("ix_ncs_previous_rotation_members_id", "ncs_previous_rotation_members", ["id"])
        op.create_index("ix_ncs_previous_rotation_members_template_id", "ncs_previous_rotation_members", ["template_id"])


def downgrade() -> None:
    raise NotImplementedError(
        "Revision 0006_rotation_start has no downgrade. Restore the database backup taken before the upgrade."
    )
