"""time members report, and the monthly report reminder

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-23 17:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401


revision: str = '0043'
down_revision: Union[str, Sequence[str], None] = '0042'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models can already have all of this.
    inspector = sa.inspect(op.get_bind())
    if 'report_reminded_at' not in {column['name'] for column in inspector.get_columns('teams')}:
        op.add_column('teams', sa.Column('report_reminded_at', app.types.UTCDateTime(), nullable=True))
    if 'team_time_entries' in inspector.get_table_names():
        return
    op.create_table(
        'team_time_entries',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('what', sa.String(length=200), nullable=False),
        sa.Column('purpose', sa.String(length=30), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('started_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('ended_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('minutes', sa.Integer(), nullable=False),
        sa.Column('travel_minutes', sa.Integer(), nullable=False),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_team_time_entries_team_id', 'team_time_entries', ['team_id'])
    op.create_index('ix_team_time_entries_membership_id', 'team_time_entries', ['membership_id'])


def downgrade() -> None:
    op.drop_table('team_time_entries')
    with op.batch_alter_table('teams') as batch:
        batch.drop_column('report_reminded_at')
