"""Teams member stations: team_station_configs, one row per way a member can
operate (home, vehicle, portable, deployable) with its bands, modes, power
and power sources (TEAM-MANAGEMENT-NOTES.md 5.9, M3).

A new table only; nothing existing changes. Named 0008 alongside another
branch's 0008: whichever merges second renumbers (down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the table unless it is there already: a database built from
    the models (a test or seeded copy) has it (tests/test_alembic.py)."""
    if 'team_station_configs' in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table('team_station_configs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('membership_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('bands', sa.Text(), nullable=False),
    sa.Column('modes', sa.Text(), nullable=False),
    sa.Column('max_power_watts', sa.Float(), nullable=True),
    sa.Column('power_sources', sa.Text(), nullable=False),
    sa.Column('backup_hours', sa.Float(), nullable=True),
    sa.Column('antenna', sa.Text(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
    sa.Column('created_by_id', sa.Integer(), nullable=True),
    sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
    sa.Column('updated_by_id', sa.Integer(), nullable=True),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_station_configs_created_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_station_configs_membership_id_team_memberships'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_station_configs_updated_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_team_station_configs'))
    )
    with op.batch_alter_table('team_station_configs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_team_station_configs_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_team_station_configs_membership_id'), ['membership_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
