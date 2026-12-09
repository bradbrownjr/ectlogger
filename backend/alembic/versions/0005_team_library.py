"""Teams library: shared references (links to outside documents every team
can read) and each team's own library of files, links, pages and pinned
references, with file and page history.

New tables only; nothing existing changes. The shared references the app
ships are added at startup by app/teams/library_seed.py, not here, because a
revision is schema only.

Design: docs/concepts/TEAM-ACTIVATION-CALLOUTS.md 5.18.

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-09
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create each table unless it is there already: a database built
    from the models (a test or seeded copy) has them (tests/test_alembic.py)."""
    existing = set(sa.inspect(op.get_bind()).get_table_names())

    if 'library_references' not in existing:
        op.create_table('library_references',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('organization', sa.String(length=200), nullable=False),
        sa.Column('url', sa.String(length=2000), nullable=False),
        sa.Column('category', sa.String(length=30), nullable=False),
        sa.Column('edition', sa.String(length=200), nullable=True),
        sa.Column('published_on', sa.Date(), nullable=True),
        sa.Column('last_reviewed_on', sa.Date(), nullable=True),
        sa.Column('applies_to', sa.Text(), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('superseded_by_id', sa.Integer(), nullable=True),
        sa.Column('seed_key', sa.String(length=64), nullable=True),
        sa.Column('retired_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_library_references_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['superseded_by_id'], ['library_references.id'], name=op.f('fk_library_references_superseded_by_id_library_references'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_library_references_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_library_references')),
        sa.UniqueConstraint('seed_key')
        )
        with op.batch_alter_table('library_references', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_library_references_id'), ['id'], unique=False)

    if 'team_library_items' not in existing:
        op.create_table('team_library_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('category', sa.String(length=20), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('url', sa.String(length=2000), nullable=True),
        sa.Column('body', sa.Text(), nullable=True),
        sa.Column('reference_id', sa.Integer(), nullable=True),
        sa.Column('edition', sa.String(length=200), nullable=True),
        sa.Column('effective_on', sa.Date(), nullable=True),
        sa.Column('review_on', sa.Date(), nullable=True),
        sa.Column('owner_membership_id', sa.Integer(), nullable=True),
        sa.Column('deputy_membership_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('superseded_by_id', sa.Integer(), nullable=True),
        sa.Column('visibility', sa.String(length=10), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_library_items_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['deputy_membership_id'], ['team_memberships.id'], name=op.f('fk_team_library_items_deputy_membership_id_team_memberships'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['owner_membership_id'], ['team_memberships.id'], name=op.f('fk_team_library_items_owner_membership_id_team_memberships'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['reference_id'], ['library_references.id'], name=op.f('fk_team_library_items_reference_id_library_references'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['superseded_by_id'], ['team_library_items.id'], name=op.f('fk_team_library_items_superseded_by_id_team_library_items'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_library_items_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_library_items_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_library_items')),
        sa.UniqueConstraint('team_id', 'reference_id', name='uq_team_library_reference')
        )
        with op.batch_alter_table('team_library_items', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_library_items_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_library_items_reference_id'), ['reference_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_library_items_team_id'), ['team_id'], unique=False)

    if 'team_library_files' not in existing:
        op.create_table('team_library_files',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('item_id', sa.Integer(), nullable=False),
        sa.Column('file_name', sa.String(length=255), nullable=False),
        sa.Column('stored_name', sa.String(length=64), nullable=False),
        sa.Column('content_type', sa.String(length=100), nullable=False),
        sa.Column('size', sa.Integer(), nullable=False),
        sa.Column('sha256', sa.String(length=64), nullable=False),
        sa.Column('uploaded_by_id', sa.Integer(), nullable=True),
        sa.Column('uploaded_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('is_current', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['item_id'], ['team_library_items.id'], name=op.f('fk_team_library_files_item_id_team_library_items'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploaded_by_id'], ['users.id'], name=op.f('fk_team_library_files_uploaded_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_library_files')),
        sa.UniqueConstraint('stored_name')
        )
        with op.batch_alter_table('team_library_files', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_library_files_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_library_files_item_id'), ['item_id'], unique=False)

    if 'team_library_page_versions' not in existing:
        op.create_table('team_library_page_versions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('item_id', sa.Integer(), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('saved_by_id', sa.Integer(), nullable=True),
        sa.Column('saved_at', app.types.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['item_id'], ['team_library_items.id'], name=op.f('fk_team_library_page_versions_item_id_team_library_items'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['saved_by_id'], ['users.id'], name=op.f('fk_team_library_page_versions_saved_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_library_page_versions'))
        )
        with op.batch_alter_table('team_library_page_versions', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_library_page_versions_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_library_page_versions_item_id'), ['item_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
