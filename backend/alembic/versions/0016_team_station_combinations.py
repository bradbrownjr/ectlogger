"""Teams station combinations and station tests: team_station_combinations
(a band and mode, with an optional function and Winlink path, that works on
one station) and team_station_tests (dated tests of one combination). Design:
docs/concepts/TEAM-MANAGEMENT-NOTES.md 5.9 and 5.10; roadmap M3-1.

Two new tables only; nothing existing changes. Existing stations get no
combinations: the design forbids inferring a pairing from the station's band
and mode lists, which stay as they are. Named 0016 after 0015; another
branch with its own 0016 renumbers whichever merges second (down_revision
only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-15
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0016'
down_revision: Union[str, Sequence[str], None] = '0015'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create each table unless it is there already: a database built from
    the models (a test or seeded copy) has them (tests/test_alembic.py)."""
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if 'team_station_combinations' not in tables:
        op.create_table('team_station_combinations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('station_id', sa.Integer(), nullable=False),
        sa.Column('band', sa.String(length=10), nullable=False),
        sa.Column('mode', sa.String(length=20), nullable=False),
        sa.Column('function', sa.String(length=20), nullable=True),
        sa.Column('path', sa.String(length=20), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['station_id'], ['team_station_configs.id'], name=op.f('fk_team_station_combinations_station_id_team_station_configs'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_station_combinations'))
        )
        with op.batch_alter_table('team_station_combinations', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_station_combinations_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_station_combinations_station_id'), ['station_id'], unique=False)
    if 'team_station_tests' not in tables:
        op.create_table('team_station_tests',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('station_id', sa.Integer(), nullable=False),
        sa.Column('combination_id', sa.Integer(), nullable=True),
        sa.Column('tested_on', sa.Date(), nullable=False),
        sa.Column('result', sa.String(length=10), nullable=False),
        sa.Column('path', sa.String(length=20), nullable=True),
        sa.Column('endpoint', sa.String(length=100), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('setup', sa.Text(), nullable=False),
        sa.Column('reviewed_by_id', sa.Integer(), nullable=True),
        sa.Column('reviewed_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['combination_id'], ['team_station_combinations.id'], name=op.f('fk_team_station_tests_combination_id_team_station_combinations'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_station_tests_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['reviewed_by_id'], ['users.id'], name=op.f('fk_team_station_tests_reviewed_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['station_id'], ['team_station_configs.id'], name=op.f('fk_team_station_tests_station_id_team_station_configs'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_station_tests_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_station_tests'))
        )
        with op.batch_alter_table('team_station_tests', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_station_tests_combination_id'), ['combination_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_station_tests_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_station_tests_station_id'), ['station_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
