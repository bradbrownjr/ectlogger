"""a teammate's request for a new team administrator

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-23 18:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401


revision: str = '0044'
down_revision: Union[str, Sequence[str], None] = '0043'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models can already have it.
    if 'team_admin_requests' in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        'team_admin_requests',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('reason', sa.String(length=500), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('requested_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('requested_by_id', sa.Integer(), nullable=True),
        sa.Column('requested_by_label', sa.String(length=255), nullable=True),
        sa.Column('decided_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('decided_by_id', sa.Integer(), nullable=True),
        sa.Column('decided_by_label', sa.String(length=255), nullable=True),
        sa.Column('early_reason', sa.String(length=500), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['decided_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['requested_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_team_admin_requests_team_id', 'team_admin_requests', ['team_id'])
    op.create_index('ix_team_admin_requests_membership_id', 'team_admin_requests', ['membership_id'])


def downgrade() -> None:
    op.drop_table('team_admin_requests')
