"""Teams equipment register: team_assets.

One new table; nothing existing changes. Registration, legal owner versus
managing team, kit containment (parent_id), condition, status and the last
known holder (TEAM-ASSETS-CUSTODY.md 5.13, M3A-2). The equipment_manager
grant is a new value in team_grants.kind, which is a plain string, so it
needs no schema change.

Named 0008 alongside another branch's 0008: whichever merges second
renumbers (down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the table unless it is there already: a database built from
    the models (a test or seeded copy) has it (tests/test_alembic.py)."""
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if 'team_assets' in existing:
        return
    op.create_table('team_assets',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('category', sa.String(length=20), nullable=False),
    sa.Column('make', sa.String(length=100), nullable=True),
    sa.Column('model', sa.String(length=100), nullable=True),
    sa.Column('serial_number', sa.String(length=100), nullable=True),
    sa.Column('asset_tag', sa.String(length=100), nullable=True),
    sa.Column('legal_owner', sa.String(length=200), nullable=True),
    sa.Column('parent_id', sa.Integer(), nullable=True),
    sa.Column('condition', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('held_by_membership_id', sa.Integer(), nullable=True),
    sa.Column('held_since', sa.Date(), nullable=True),
    sa.Column('held_note', sa.String(length=500), nullable=True),
    sa.Column('usual_location', sa.String(length=200), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_by_id', sa.Integer(), nullable=True),
    sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
    sa.Column('updated_by_id', sa.Integer(), nullable=True),
    sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('archived_at', app.types.UTCDateTime(), nullable=True),
    sa.Column('archived_by_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['archived_by_id'], ['users.id'], name=op.f('fk_team_assets_archived_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_assets_created_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['held_by_membership_id'], ['team_memberships.id'], name=op.f('fk_team_assets_held_by_membership_id_team_memberships'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['parent_id'], ['team_assets.id'], name=op.f('fk_team_assets_parent_id_team_assets'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_assets_team_id_teams'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_assets_updated_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_team_assets'))
    )
    with op.batch_alter_table('team_assets', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_team_assets_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_team_assets_parent_id'), ['parent_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_team_assets_team_id'), ['team_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
