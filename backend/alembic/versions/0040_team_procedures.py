"""adopted versions of library pages and files, read and understood, open actions

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-23 07:22:40.727032

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0040'
down_revision: Union[str, Sequence[str], None] = '0039'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models can already have all of this.
    inspector = sa.inspect(op.get_bind())
    existing = set(inspector.get_table_names())

    # ---------- Read and understood, asked for on an item ----------
    columns = {found["name"] for found in inspector.get_columns('team_library_items')}
    for column in (sa.Column('confirm_requested', sa.Boolean(), server_default='0', nullable=False),
                   sa.Column('confirm_from_number', sa.Integer(), nullable=True)):
        if column.name not in columns:
            op.add_column('team_library_items', column)

    # ---------- Adopted versions, and the draft beside one ----------
    if "team_library_versions" not in existing:
        op.create_table('team_library_versions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('item_id', sa.Integer(), nullable=False),
            sa.Column('number', sa.Integer(), nullable=False),
            sa.Column('state', sa.String(length=10), nullable=False),
            sa.Column('body', sa.Text(), nullable=True),
            sa.Column('file_id', sa.Integer(), nullable=True),
            sa.Column('effective_on', sa.Date(), nullable=True),
            sa.Column('approved_by', sa.String(length=200), nullable=True),
            sa.Column('adopted_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('adopted_by_id', sa.Integer(), nullable=True),
            sa.Column('adopted_by_label', sa.String(length=255), nullable=True),
            sa.Column('updated_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('updated_by_id', sa.Integer(), nullable=True),
            sa.Column('updated_by_label', sa.String(length=255), nullable=True),
            sa.ForeignKeyConstraint(['adopted_by_id'], ['users.id'], name=op.f('fk_team_library_versions_adopted_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['file_id'], ['team_library_files.id'], name=op.f('fk_team_library_versions_file_id_team_library_files'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['item_id'], ['team_library_items.id'], name=op.f('fk_team_library_versions_item_id_team_library_items'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_library_versions_updated_by_id_users'), ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_library_versions')),
            sa.UniqueConstraint('item_id', 'number', name='uq_team_library_version')
        )
        op.create_index('ix_team_library_versions_file_id', 'team_library_versions', ['file_id'], unique=False)
        op.create_index('ix_team_library_versions_item_id', 'team_library_versions', ['item_id'], unique=False)
        # One draft and one version in force for an item (app/models.py TeamLibraryVersion).
        if op.get_bind().dialect.name in ("sqlite", "postgresql"):
            for state in ('draft', 'adopted'):
                op.create_index(f'uq_team_library_version_{state}', 'team_library_versions', ['item_id'], unique=True,
                                sqlite_where=sa.text(f"state = '{state}'"),
                                postgresql_where=sa.text(f"state = '{state}'"))

    # ---------- Who has read which version ----------
    if "team_library_confirmations" not in existing:
        op.create_table('team_library_confirmations',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('membership_id', sa.Integer(), nullable=False),
            sa.Column('confirmed_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('recorded_by_id', sa.Integer(), nullable=True),
            sa.Column('recorded_by_label', sa.String(length=255), nullable=True),
            sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_library_confirmations_membership_id_team_memberships'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], name=op.f('fk_team_library_confirmations_recorded_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['version_id'], ['team_library_versions.id'], name=op.f('fk_team_library_confirmations_version_id_team_library_versions'), ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_library_confirmations')),
            sa.UniqueConstraint('version_id', 'membership_id', name='uq_team_library_confirmation')
        )
        op.create_index('ix_team_library_confirmations_membership_id', 'team_library_confirmations', ['membership_id'], unique=False)

    # ---------- Open actions ----------
    if "team_open_actions" not in existing:
        op.create_table('team_open_actions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('what', sa.String(length=500), nullable=False),
            sa.Column('holder_membership_id', sa.Integer(), nullable=True),
            sa.Column('due_on', sa.Date(), nullable=True),
            sa.Column('source', sa.String(length=300), nullable=True),
            sa.Column('library_item_id', sa.Integer(), nullable=True),
            sa.Column('board_id', sa.Integer(), nullable=True),
            sa.Column('callout_id', sa.Integer(), nullable=True),
            sa.Column('kit_id', sa.Integer(), nullable=True),
            sa.Column('radio_plan_id', sa.Integer(), nullable=True),
            sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('created_by_id', sa.Integer(), nullable=True),
            sa.Column('created_by_label', sa.String(length=255), nullable=True),
            sa.Column('closed_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('closed_by_id', sa.Integer(), nullable=True),
            sa.Column('closed_by_label', sa.String(length=255), nullable=True),
            sa.Column('closed_how', sa.Text(), nullable=True),
            sa.Column('retest_on', sa.Date(), nullable=True),
            sa.Column('retest_result', sa.Text(), nullable=True),
            sa.Column('version', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['board_id'], ['team_tag_boards.id'], name=op.f('fk_team_open_actions_board_id_team_tag_boards'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['callout_id'], ['team_callouts.id'], name=op.f('fk_team_open_actions_callout_id_team_callouts'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['closed_by_id'], ['users.id'], name=op.f('fk_team_open_actions_closed_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_open_actions_created_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['holder_membership_id'], ['team_memberships.id'], name=op.f('fk_team_open_actions_holder_membership_id_team_memberships'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['kit_id'], ['team_assets.id'], name=op.f('fk_team_open_actions_kit_id_team_assets'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['library_item_id'], ['team_library_items.id'], name=op.f('fk_team_open_actions_library_item_id_team_library_items'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['radio_plan_id'], ['team_radio_plans.id'], name=op.f('fk_team_open_actions_radio_plan_id_team_radio_plans'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_open_actions_team_id_teams'), ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_open_actions'))
        )
        op.create_index('ix_team_open_actions_board_id', 'team_open_actions', ['board_id'], unique=False)
        op.create_index('ix_team_open_actions_callout_id', 'team_open_actions', ['callout_id'], unique=False)
        op.create_index('ix_team_open_actions_holder_membership_id', 'team_open_actions', ['holder_membership_id'], unique=False)
        op.create_index('ix_team_open_actions_kit_id', 'team_open_actions', ['kit_id'], unique=False)
        op.create_index('ix_team_open_actions_library_item_id', 'team_open_actions', ['library_item_id'], unique=False)
        op.create_index('ix_team_open_actions_radio_plan_id', 'team_open_actions', ['radio_plan_id'], unique=False)
        op.create_index('ix_team_open_actions_team_id', 'team_open_actions', ['team_id'], unique=False)

    _first_versions(op.get_bind())


def _first_versions(bind) -> None:
    """Version 1 of every page and file already out of draft: its text or
    current file as it stands. Who approved it, who adopted it and when were
    not kept, so they stay blank. The item and its files are not touched, and
    an item that already has a version is left alone."""
    bind.execute(sa.text("""
        INSERT INTO team_library_versions (item_id, number, state, body, file_id, effective_on, updated_at)
        SELECT item.id, 1, 'adopted',
               CASE WHEN item.kind = 'page' THEN COALESCE(item.body, '') END,
               CASE WHEN item.kind = 'file' THEN
                   (SELECT MAX(f.id) FROM team_library_files f WHERE f.item_id = item.id AND f.is_current) END,
               item.effective_on, COALESCE(item.updated_at, item.created_at)
        FROM team_library_items item
        WHERE item.kind IN ('page', 'file') AND item.status <> 'draft'
          AND NOT EXISTS (SELECT 1 FROM team_library_versions v WHERE v.item_id = item.id)
    """))


def downgrade() -> None:
    # The version in force is on the item and its current file, so it stays.
    # Drafts, earlier adopted texts, confirmations and open actions go.
    op.drop_table('team_open_actions')
    op.drop_table('team_library_confirmations')
    op.drop_table('team_library_versions')
    with op.batch_alter_table('team_library_items', schema=None) as batch_op:
        batch_op.drop_column('confirm_from_number')
        batch_op.drop_column('confirm_requested')
