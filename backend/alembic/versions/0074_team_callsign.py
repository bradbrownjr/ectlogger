"""A team's callsign, and its stations beside its post offices.

Two columns by native ADD COLUMN, no table rebuild.

Revision ID: 0074
Revises: 0073
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa

revision = "0074"
down_revision = "0073"
branch_labels = None
depends_on = None

COLUMNS = {
    "teams": lambda: sa.Column("callsign", sa.String(20)),
    "team_post_offices": lambda: sa.Column("stations", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
}


def upgrade() -> None:
    # A new installation already has the columns from the models.
    inspector = sa.inspect(op.get_bind())
    for table, column in COLUMNS.items():
        if column().name not in {found["name"] for found in inspector.get_columns(table)}:
            op.add_column(table, column())


def downgrade() -> None:
    for table, column in COLUMNS.items():
        op.drop_column(table, column().name)
