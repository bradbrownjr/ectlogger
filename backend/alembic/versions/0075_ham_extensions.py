"""A member's extensions on ham radio phone systems.

One column by native ADD COLUMN, no table rebuild.

Revision ID: 0075
Revises: 0074
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa

revision = "0075"
down_revision = "0074"
branch_labels = None
depends_on = None

TABLE = "team_member_profiles"


def upgrade() -> None:
    # A new installation already has the column from the models.
    if "ham_extensions" not in {found["name"] for found in sa.inspect(op.get_bind()).get_columns(TABLE)}:
        op.add_column(TABLE, sa.Column("ham_extensions", sa.JSON()))


def downgrade() -> None:
    op.drop_column(TABLE, "ham_extensions")
