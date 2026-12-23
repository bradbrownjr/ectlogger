"""planned activities, and an activity's after-action report and files

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-23 22:34:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


revision: str = '0046'
down_revision: Union[str, Sequence[str], None] = '0045'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models already has all of this.
    if 'team_planned_activities' in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table('team_activity_series',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('repeat', sa.String(length=20), nullable=False),
    sa.Column('nth', sa.Integer(), nullable=True),
    sa.Column('last_on', sa.Date(), nullable=False),
    sa.Column('start_time', sa.String(length=5), nullable=False),
    sa.Column('minutes', sa.Integer(), nullable=False),
    sa.Column('location_id', sa.Integer(), nullable=True),
    sa.Column('place_text', sa.Text(), nullable=True),
    sa.Column('purposes', sa.JSON(), nullable=True),
    sa.Column('details', sa.Text(), nullable=True),
    sa.Column('created_by_id', sa.Integer(), nullable=True),
    sa.Column('ended_at', app.types.UTCDateTime(), nullable=True),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_activity_series_created_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['location_id'], ['team_locations.id'], name=op.f('fk_team_activity_series_location_id_team_locations'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_activity_series_team_id_teams'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_team_activity_series'))
    )
    with op.batch_alter_table('team_activity_series', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_team_activity_series_team_id'), ['team_id'], unique=False)

    op.create_table('team_activity_files',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('board_id', sa.Integer(), nullable=False),
    sa.Column('section', sa.String(length=20), nullable=False),
    sa.Column('stored_name', sa.String(length=80), nullable=False),
    sa.Column('file_name', sa.Text(), nullable=False),
    sa.Column('content_type', sa.String(length=100), nullable=False),
    sa.Column('size', sa.Integer(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('added_by_id', sa.Integer(), nullable=True),
    sa.Column('added_at', app.types.UTCDateTime(), nullable=False),
    sa.ForeignKeyConstraint(['added_by_id'], ['users.id'], name=op.f('fk_team_activity_files_added_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['board_id'], ['team_tag_boards.id'], name=op.f('fk_team_activity_files_board_id_team_tag_boards'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_team_activity_files'))
    )
    with op.batch_alter_table('team_activity_files', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_team_activity_files_board_id'), ['board_id'], unique=False)

    op.create_table('team_planned_activities',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('series_id', sa.Integer(), nullable=True),
    sa.Column('regular_on', sa.Date(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('starts_at', app.types.UTCDateTime(), nullable=False),
    sa.Column('ends_at', app.types.UTCDateTime(), nullable=False),
    sa.Column('location_id', sa.Integer(), nullable=True),
    sa.Column('place_text', sa.Text(), nullable=True),
    sa.Column('purposes', sa.JSON(), nullable=True),
    sa.Column('details', sa.Text(), nullable=True),
    sa.Column('created_by_id', sa.Integer(), nullable=True),
    sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
    sa.Column('cancelled_at', app.types.UTCDateTime(), nullable=True),
    sa.Column('cancelled_by_id', sa.Integer(), nullable=True),
    sa.Column('board_id', sa.Integer(), nullable=True),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['board_id'], ['team_tag_boards.id'], name=op.f('fk_team_planned_activities_board_id_team_tag_boards'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['cancelled_by_id'], ['users.id'], name=op.f('fk_team_planned_activities_cancelled_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_planned_activities_created_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['location_id'], ['team_locations.id'], name=op.f('fk_team_planned_activities_location_id_team_locations'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['series_id'], ['team_activity_series.id'], name=op.f('fk_team_planned_activities_series_id_team_activity_series'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_planned_activities_team_id_teams'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_team_planned_activities')),
    sa.UniqueConstraint('series_id', 'regular_on', name='uq_team_planned_activity_date')
    )
    with op.batch_alter_table('team_planned_activities', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_team_planned_activities_board_id'), ['board_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_team_planned_activities_series_id'), ['series_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_team_planned_activities_team_id'), ['team_id'], unique=False)

    with op.batch_alter_table('team_tag_boards', schema=None) as batch_op:
        batch_op.add_column(sa.Column('went_well', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('to_improve', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('follow_up', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('notes_version', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('report_version', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    with op.batch_alter_table('team_tag_boards', schema=None) as batch_op:
        batch_op.drop_column('report_version')
        batch_op.drop_column('notes_version')
        batch_op.drop_column('follow_up')
        batch_op.drop_column('to_improve')
        batch_op.drop_column('went_well')

    with op.batch_alter_table('team_planned_activities', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_team_planned_activities_team_id'))
        batch_op.drop_index(batch_op.f('ix_team_planned_activities_series_id'))
        batch_op.drop_index(batch_op.f('ix_team_planned_activities_board_id'))

    op.drop_table('team_planned_activities')
    with op.batch_alter_table('team_activity_files', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_team_activity_files_board_id'))

    op.drop_table('team_activity_files')
    with op.batch_alter_table('team_activity_series', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_team_activity_series_team_id'))

    op.drop_table('team_activity_series')