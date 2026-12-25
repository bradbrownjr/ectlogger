"""What works by radio from a team's location, and whether it takes part in SHARES.

Revision ID: 0059
Revises: 0058
Create Date: 2026-12-25
"""
from alembic import op
import sqlalchemy as sa


revision = '0059'
down_revision = '0058'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A database created from the current models already has these columns.
    have = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('team_locations')}
    if 'radio_capabilities' not in have:
        op.add_column('team_locations', sa.Column('radio_capabilities', sa.Text(), nullable=True))
    if 'shares_station' not in have:
        op.add_column('team_locations', sa.Column('shares_station', sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column('team_locations', 'shares_station')
    op.drop_column('team_locations', 'radio_capabilities')
