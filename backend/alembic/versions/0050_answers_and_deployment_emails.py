"""who's coming to a planned activity, and emails about deployments

Revision ID: 0050
Revises: 0049
Create Date: 2026-12-24 05:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


revision: str = '0050'
down_revision: Union[str, Sequence[str], None] = '0049'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def columns():
    return (
        ('users', sa.Column('notify_team_deployments', sa.Boolean(), nullable=False, server_default='1')),
        ('team_activity_series', sa.Column('ask_answers', sa.Boolean(), nullable=False, server_default='0')),
        ('team_planned_activities', sa.Column('ask_answers', sa.Boolean(), nullable=False, server_default='0')),
        ('team_planned_activities', sa.Column('asked_at', app.types.UTCDateTime(), nullable=True)),
        ('team_callout_recipients', sa.Column('email_tried_at', app.types.UTCDateTime(), nullable=True)),
        ('team_callout_recipients', sa.Column('emailed_at', app.types.UTCDateTime(), nullable=True)),
    )


def upgrade() -> None:
    # A database built from the current models already has all of this.
    inspector = sa.inspect(op.get_bind())
    for table, column in columns():
        if column.name not in {c['name'] for c in inspector.get_columns(table)}:
            op.add_column(table, column)
    if not inspector.has_table('team_planned_answers'):
        op.create_table(
            'team_planned_answers',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('planned_id', sa.Integer(), nullable=False),
            sa.Column('membership_id', sa.Integer(), nullable=False),
            sa.Column('answer', sa.String(length=10), nullable=False),
            sa.Column('starts_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('answered_at', app.types.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(['planned_id'], ['team_planned_activities.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('planned_id', 'membership_id', name='uq_team_planned_answer'))
        op.create_index('ix_team_planned_answers_membership_id', 'team_planned_answers', ['membership_id'])


def downgrade() -> None:
    op.drop_index('ix_team_planned_answers_membership_id', table_name='team_planned_answers')
    op.drop_table('team_planned_answers')
    for table, column in reversed(columns()):
        op.drop_column(table, column.name)
