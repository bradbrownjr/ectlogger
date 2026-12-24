"""a section's monthly report, and the county figures it types in

Revision ID: 0054
Revises: 0053
Create Date: 2026-12-24 18:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


revision: str = '0054'
down_revision: Union[str, Sequence[str], None] = '0053'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models already has both.
    tables = sa.inspect(op.get_bind()).get_table_names()
    if 'team_section_reports' not in tables:
        op.create_table('team_section_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('section_team_id', sa.Integer(), nullable=False),
        sa.Column('month', sa.String(length=7), nullable=False),
        sa.Column('positions', sa.Integer(), nullable=True),
        sa.Column('dec_callsigns', sa.String(length=500), nullable=True),
        sa.Column('activity_details', sa.Text(), nullable=True),
        sa.Column('comments', sa.Text(), nullable=True),
        sa.Column('submitted_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('submitted_by_id', sa.Integer(), nullable=True),
        sa.Column('submitted_by_label', sa.String(length=255), nullable=True),
        sa.Column('snapshot', sa.JSON(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['section_team_id'], ['teams.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['submitted_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('section_team_id', 'month', name='uq_team_section_report'))
    if 'team_section_county_reports' not in tables:
        op.create_table('team_section_county_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('county_id', sa.Integer(), nullable=False),
        sa.Column('month', sa.String(length=7), nullable=False),
        sa.Column('values', sa.JSON(), nullable=False),
        sa.Column('reporter', sa.String(length=200), nullable=True),
        sa.Column('activity_details', sa.Text(), nullable=True),
        sa.Column('comments', sa.Text(), nullable=True),
        sa.Column('entered_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('entered_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['county_id'], ['team_section_counties.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['entered_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('county_id', 'month', name='uq_team_section_county_report'))


def downgrade() -> None:
    op.drop_table('team_section_county_reports')
    op.drop_table('team_section_reports')
