"""the team's printed binder

Revision ID: 0052
Revises: 0051
Create Date: 2026-12-24 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


revision: str = '0052'
down_revision: Union[str, Sequence[str], None] = '0051'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models already has both.
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table('team_binders'):
        op.create_table(
            'team_binders',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('sections', sa.Text(), nullable=False),
            sa.Column('left_out', sa.Text(), nullable=False),
            sa.Column('updated_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('updated_by_id', sa.Integer(), nullable=True),
            sa.Column('version', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('team_id'))
    if not inspector.has_table('team_binder_copies'):
        op.create_table(
            'team_binder_copies',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('membership_id', sa.Integer(), nullable=False),
            sa.Column('kind', sa.String(length=10), nullable=False),
            sa.Column('made_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('parts', sa.Text(), nullable=False),
            sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('membership_id', 'kind', name='uq_team_binder_copy'))


def downgrade() -> None:
    op.drop_table('team_binder_copies')
    op.drop_table('team_binders')
