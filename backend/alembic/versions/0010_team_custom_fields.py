"""Team fields: a team's own typed fields (text, choice, yes/no, date,
number) and each record's values for them.

New tables only; nothing existing changes.

Design: docs/concepts/TEAM-MANAGEMENT-NOTES.md 5.11 (last paragraph).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0010'
down_revision: Union[str, Sequence[str], None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create each table unless it is there already: a database built
    from the models (a test or seeded copy) has them (tests/test_alembic.py)."""
    existing = set(sa.inspect(op.get_bind()).get_table_names())

    if 'team_custom_fields' not in existing:
        op.create_table('team_custom_fields',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('key', sa.String(length=40), nullable=False),
        sa.Column('label', sa.String(length=60), nullable=False),
        sa.Column('help', sa.String(length=300), nullable=True),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('choices', sa.Text(), nullable=False),
        sa.Column('audience', sa.String(length=10), nullable=False),
        sa.Column('editors', sa.String(length=10), nullable=False),
        sa.Column('exportable', sa.Boolean(), nullable=False),
        sa.Column('contact_detail', sa.Boolean(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('archived_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_custom_fields_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_custom_fields_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_custom_fields_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_custom_fields')),
        sa.UniqueConstraint('team_id', 'key', name='uq_team_custom_field_key')
        )
        with op.batch_alter_table('team_custom_fields', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_custom_fields_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_custom_fields_team_id'), ['team_id'], unique=False)

    if 'team_custom_values' not in existing:
        op.create_table('team_custom_values',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('field_id', sa.Integer(), nullable=False),
        sa.Column('value', sa.Text(), nullable=False),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(['field_id'], ['team_custom_fields.id'], name=op.f('fk_team_custom_values_field_id_team_custom_fields'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_custom_values_membership_id_team_memberships'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_custom_values_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_custom_values')),
        sa.UniqueConstraint('membership_id', 'field_id', name='uq_team_custom_value')
        )
        with op.batch_alter_table('team_custom_values', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_custom_values_field_id'), ['field_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_custom_values_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_custom_values_membership_id'), ['membership_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Downgrade is not supported: restore the backup taken before the upgrade.")
