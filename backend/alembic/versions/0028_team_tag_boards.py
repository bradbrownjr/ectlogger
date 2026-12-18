"""team tag boards

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-18 09:29:22.660076

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0028'
down_revision: Union[str, Sequence[str], None] = '0027'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models can already have these tables.
    inspector = sa.inspect(op.get_bind())
    existing = set(inspector.get_table_names())
    partial_indexes = op.get_bind().dialect.name in ("sqlite", "postgresql")
    if "team_tag_boards" not in existing:
        op.create_table('team_tag_boards',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(length=200), nullable=False),
            sa.Column('opened_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('opened_by_id', sa.Integer(), nullable=True),
            sa.Column('keeper_id', sa.Integer(), nullable=True),
            sa.Column('authorized_by_name', sa.String(length=200), nullable=True),
            sa.Column('authorized_by_role', sa.String(length=200), nullable=True),
            sa.Column('authorized_by_agency', sa.String(length=200), nullable=True),
            sa.Column('net_id', sa.Integer(), nullable=True),
            sa.Column('incident_label', sa.String(length=200), nullable=True),
            sa.Column('closed_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('closed_by_id', sa.Integer(), nullable=True),
            sa.Column('closed_with_open_tags', sa.Boolean(), nullable=False),
            sa.ForeignKeyConstraint(['closed_by_id'], ['users.id'], name=op.f('fk_team_tag_boards_closed_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['keeper_id'], ['users.id'], name=op.f('fk_team_tag_boards_keeper_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['net_id'], ['nets.id'], name=op.f('fk_team_tag_boards_net_id_nets'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['opened_by_id'], ['users.id'], name=op.f('fk_team_tag_boards_opened_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_tag_boards_team_id_teams'), ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_tag_boards'))
        )
        op.create_index('ix_team_tag_boards_team_id', 'team_tag_boards', ['team_id'], unique=False)
        if partial_indexes:
            op.create_index('uq_team_open_tag_board', 'team_tag_boards', ['team_id'], unique=True,
                            sqlite_where=sa.text('closed_at IS NULL'),
                            postgresql_where=sa.text('closed_at IS NULL'))

    if "team_member_tags" not in existing:
        op.create_table('team_member_tags',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('board_id', sa.Integer(), nullable=False),
            sa.Column('membership_id', sa.Integer(), nullable=False),
            sa.Column('ordinal', sa.Integer(), nullable=False),
            sa.Column('state', sa.String(length=12), nullable=False),
            sa.Column('en_route_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('in_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('out_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('expected_out_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('location_id', sa.Integer(), nullable=True),
            sa.Column('place_text', sa.Text(), nullable=True),
            sa.Column('mobile', sa.Boolean(), nullable=False),
            sa.Column('task_label', sa.Text(), nullable=True),
            sa.Column('travel_minutes', sa.Integer(), nullable=True),
            sa.Column('voided_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('open_at_close', sa.Boolean(), nullable=False),
            sa.Column('version', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['board_id'], ['team_tag_boards.id'], name=op.f('fk_team_member_tags_board_id_team_tag_boards'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['location_id'], ['team_locations.id'], name=op.f('fk_team_member_tags_location_id_team_locations'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_member_tags_membership_id_team_memberships')),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_member_tags')),
            sa.UniqueConstraint('board_id', 'membership_id', 'ordinal', name='uq_team_member_tag_visit')
        )
        op.create_index('ix_team_member_tags_membership_id', 'team_member_tags', ['membership_id'], unique=False)
        if partial_indexes:
            op.create_index('uq_team_open_member_tag', 'team_member_tags', ['board_id', 'membership_id'], unique=True,
                            sqlite_where=sa.text("voided_at IS NULL AND state IN ('en_route', 'in')"),
                            postgresql_where=sa.text("voided_at IS NULL AND state IN ('en_route', 'in')"))

    if "team_tag_board_exports" not in existing:
        op.create_table('team_tag_board_exports',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('board_id', sa.Integer(), nullable=False),
            sa.Column('export_number', sa.Integer(), nullable=False),
            sa.Column('exported_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('exported_by_id', sa.Integer(), nullable=True),
            sa.Column('row_count', sa.Integer(), nullable=False),
            sa.Column('row_ids', sa.JSON(), nullable=False),
            sa.ForeignKeyConstraint(['board_id'], ['team_tag_boards.id'], name=op.f('fk_team_tag_board_exports_board_id_team_tag_boards'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['exported_by_id'], ['users.id'], name=op.f('fk_team_tag_board_exports_exported_by_id_users'), ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_tag_board_exports')),
            sa.UniqueConstraint('board_id', 'export_number', name='uq_team_tag_board_export')
        )

    if "team_member_tag_events" not in existing:
        op.create_table('team_member_tag_events',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('board_id', sa.Integer(), nullable=False),
            sa.Column('member_tag_id', sa.Integer(), nullable=True),
            sa.Column('kind', sa.String(length=30), nullable=False),
            sa.Column('at', app.types.UTCDateTime(), nullable=False),
            sa.Column('recorded_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('recorded_by_id', sa.Integer(), nullable=True),
            sa.Column('channel', sa.String(length=12), nullable=False),
            sa.Column('note', sa.Text(), nullable=True),
            sa.Column('travel_minutes', sa.Integer(), nullable=True),
            sa.Column('from_keeper_id', sa.Integer(), nullable=True),
            sa.Column('to_keeper_id', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['board_id'], ['team_tag_boards.id'], name=op.f('fk_team_member_tag_events_board_id_team_tag_boards'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['from_keeper_id'], ['users.id'], name=op.f('fk_team_member_tag_events_from_keeper_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['member_tag_id'], ['team_member_tags.id'], name=op.f('fk_team_member_tag_events_member_tag_id_team_member_tags'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], name=op.f('fk_team_member_tag_events_recorded_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['to_keeper_id'], ['users.id'], name=op.f('fk_team_member_tag_events_to_keeper_id_users'), ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_member_tag_events'))
        )
        op.create_index('ix_team_member_tag_events_board_id', 'team_member_tag_events', ['board_id'], unique=False)
        op.create_index('ix_team_member_tag_events_member_tag_id', 'team_member_tag_events', ['member_tag_id'], unique=False)

    # Native ADD COLUMN preserves SQLite dates and inline ON DELETE rules.
    # Existing teams read the new register defaults until first save (policy.py).
    columns = {column["name"] for column in inspector.get_columns("team_member_profiles")}
    for name in ("guest_agency", "guest_title"):
        if name not in columns:
            op.add_column("team_member_profiles", sa.Column(name, sa.String(200), nullable=True))


def downgrade() -> None:
    op.drop_table("team_member_tag_events")
    op.drop_table("team_tag_board_exports")
    op.drop_table("team_member_tags")
    op.drop_table("team_tag_boards")
    op.drop_column("team_member_profiles", "guest_title")
    op.drop_column("team_member_profiles", "guest_agency")
