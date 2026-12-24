"""county information sheets, a section's counties, and two member details

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-24 05:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


revision: str = '0049'
down_revision: Union[str, Sequence[str], None] = '0048'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models already has all of this.
    inspector = sa.inspect(op.get_bind())
    tables = inspector.get_table_names()
    have = {c['name'] for c in inspector.get_columns('team_member_profiles')}
    for name, size in (('license_class', 40), ('winlink_address', 100)):
        if name not in have:
            op.add_column('team_member_profiles', sa.Column(name, sa.String(length=size), nullable=True))
    if 'team_county_sheets' not in tables:
        op.create_table('team_county_sheets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('fields', sa.Text(), nullable=False),
        sa.Column('confirmed_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('confirmed_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['confirmed_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('team_id'))
    if 'team_section_counties' not in tables:
        op.create_table('team_section_counties',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('section_team_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=True),
        sa.Column('vacant', sa.Boolean(), server_default='0', nullable=False),
        sa.Column('fields', sa.Text(), nullable=False),
        sa.Column('confirmed_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['section_team_id'], ['teams.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'))
        op.create_index('ix_team_section_counties_section_team_id', 'team_section_counties', ['section_team_id'])
        op.create_index('ix_team_section_counties_team_id', 'team_section_counties', ['team_id'])


def downgrade() -> None:
    op.drop_table('team_section_counties')
    op.drop_table('team_county_sheets')
    op.drop_column('team_member_profiles', 'winlink_address')
    op.drop_column('team_member_profiles', 'license_class')
