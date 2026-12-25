"""Store each account's net toolbar choice.

Revision ID: 0057
Revises: 0056
Create Date: 2026-12-25
"""
from alembic import op
import sqlalchemy as sa


revision = '0057'
down_revision = '0056'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A database created from the current models already has this column.
    have = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('users')}
    if 'net_toolbar' not in have:
        op.add_column('users', sa.Column('net_toolbar', sa.String(7), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'net_toolbar')
