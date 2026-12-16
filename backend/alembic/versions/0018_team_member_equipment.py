"""Teams personal equipment shared between stations: team_member_equipment
(one physical item a member owns: category, make and model, an encrypted
serial number, a note, in or out of service, a confirmed date) and
team_station_equipment (the items a station uses, unique per pair). Design:
docs/concepts/TEAM-MANAGEMENT-NOTES.md 5.9; roadmap M3-3.

Two new tables only; nothing existing changes. Existing stations get no
items, and their free-text antenna and notes stay as they are.

Named 0018 after 0017; another branch with its own 0018 renumbers whichever
merges second (down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0018'
down_revision: Union[str, Sequence[str], None] = '0017'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create each table unless it is there already: a database built from
    the models (a test or seeded copy) has them (tests/test_alembic.py)."""
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if 'team_member_equipment' not in tables:
        op.create_table('team_member_equipment',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('category', sa.String(length=20), nullable=False),
        sa.Column('make_model', sa.String(length=100), nullable=False),
        # serial is encrypted at rest (app/encrypted_types.py), stored as text.
        sa.Column('serial', sa.Text(), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('out_of_service_reason', sa.String(length=200), nullable=True),
        sa.Column('confirmed_on', sa.Date(), nullable=False),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_member_equipment_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_member_equipment_membership_id_team_memberships'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_member_equipment_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_member_equipment'))
        )
        with op.batch_alter_table('team_member_equipment', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_member_equipment_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_member_equipment_membership_id'), ['membership_id'], unique=False)
    if 'team_station_equipment' not in tables:
        op.create_table('team_station_equipment',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('station_id', sa.Integer(), nullable=False),
        sa.Column('equipment_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['equipment_id'], ['team_member_equipment.id'], name=op.f('fk_team_station_equipment_equipment_id_team_member_equipment'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['station_id'], ['team_station_configs.id'], name=op.f('fk_team_station_equipment_station_id_team_station_configs'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_station_equipment')),
        sa.UniqueConstraint('station_id', 'equipment_id', name='uq_team_station_equipment')
        )
        with op.batch_alter_table('team_station_equipment', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_station_equipment_equipment_id'), ['equipment_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_station_equipment_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_station_equipment_station_id'), ['station_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
