"""Teams phase M2: roster import batches, their rows, and source keys.

New tables only; nothing existing changes. team_import_rows.raw and
.changes are EncryptedText (app/encrypted_types.py), stored as Text.

Design: docs/concepts/TEAM-MANAGEMENT-NOTES.md 5.11; app/teams/imports/.

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-09
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (app.types.UTCDateTime)


# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create each table unless it is there already: a database built
    from the models (a test or seeded copy) has them (tests/test_alembic.py)."""
    existing = set(sa.inspect(op.get_bind()).get_table_names())

    if 'team_import_batches' not in existing:
        op.create_table('team_import_batches',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('template_version', sa.String(length=60), nullable=True),
        sa.Column('source_name', sa.String(length=200), nullable=False),
        sa.Column('namespace', sa.String(length=100), nullable=False),
        sa.Column('key_column', sa.Text(), nullable=True),
        sa.Column('headers', sa.Text(), nullable=False),
        sa.Column('mapping', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('counts', sa.Text(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('committed_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('committed_by_id', sa.Integer(), nullable=True),
        sa.Column('reversed_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('reversed_by_id', sa.Integer(), nullable=True),
        sa.Column('purged_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['committed_by_id'], ['users.id'], name=op.f('fk_team_import_batches_committed_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_import_batches_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['reversed_by_id'], ['users.id'], name=op.f('fk_team_import_batches_reversed_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_import_batches_team_id_teams'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_import_batches'))
        )
        with op.batch_alter_table('team_import_batches', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_import_batches_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_import_batches_team_id'), ['team_id'], unique=False)

    if 'team_import_rows' not in existing:
        op.create_table('team_import_rows',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('batch_id', sa.Integer(), nullable=False),
        sa.Column('row_number', sa.Integer(), nullable=False),
        sa.Column('key_value', sa.String(length=200), nullable=True),
        sa.Column('outcome', sa.String(length=20), nullable=False),
        sa.Column('decision', sa.String(length=10), nullable=True),
        sa.Column('membership_id', sa.Integer(), nullable=True),
        sa.Column('match_membership_id', sa.Integer(), nullable=True),
        sa.Column('target_version', sa.Integer(), nullable=True),
        sa.Column('target_profile_version', sa.Integer(), nullable=True),
        sa.Column('messages', sa.Text(), nullable=False),
        sa.Column('raw', sa.Text(), nullable=True),
        sa.Column('changes', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['batch_id'], ['team_import_batches.id'], name=op.f('fk_team_import_rows_batch_id_team_import_batches'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['match_membership_id'], ['team_memberships.id'], name=op.f('fk_team_import_rows_match_membership_id_team_memberships'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_import_rows_membership_id_team_memberships'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_import_rows'))
        )
        with op.batch_alter_table('team_import_rows', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_import_rows_batch_id'), ['batch_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_import_rows_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_import_rows_membership_id'), ['membership_id'], unique=False)

    if 'team_external_keys' not in existing:
        op.create_table('team_external_keys',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('namespace', sa.String(length=100), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('key', sa.String(length=200), nullable=False),
        sa.Column('record_id', sa.Integer(), nullable=False),
        sa.Column('batch_id', sa.Integer(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['batch_id'], ['team_import_batches.id'], name=op.f('fk_team_external_keys_batch_id_team_import_batches'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_external_keys_team_id_teams'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_external_keys')),
        sa.UniqueConstraint('team_id', 'namespace', 'kind', 'key', name='uq_team_external_key')
        )
        with op.batch_alter_table('team_external_keys', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_external_keys_batch_id'), ['batch_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_external_keys_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_external_keys_record_id'), ['record_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_external_keys_team_id'), ['team_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
