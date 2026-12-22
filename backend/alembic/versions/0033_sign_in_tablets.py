"""sign-in tablets: paired devices, their pairing codes, and the device that
recorded a tag event

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-22 21:30:00.673929

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0033'
down_revision: Union[str, Sequence[str], None] = '0032'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models can already have all of this.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())
    if "team_tag_devices" not in existing:
        op.create_table('team_tag_devices',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(length=80), nullable=False),
            sa.Column('key_hash', sa.String(length=64), nullable=False),
            sa.Column('paired_by_id', sa.Integer(), nullable=True),
            sa.Column('paired_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('last_used_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('revoked_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('revoked_by_id', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['paired_by_id'], ['users.id'], name=op.f('fk_team_tag_devices_paired_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['revoked_by_id'], ['users.id'], name=op.f('fk_team_tag_devices_revoked_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_tag_devices_team_id_teams'), ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_tag_devices')),
            sa.UniqueConstraint('key_hash')
        )
        op.create_index('ix_team_tag_devices_team_id', 'team_tag_devices', ['team_id'], unique=False)

    if "team_tag_device_codes" not in existing:
        op.create_table('team_tag_device_codes',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('device_name', sa.String(length=80), nullable=False),
            sa.Column('code_hash', sa.String(length=64), nullable=False),
            sa.Column('created_by_id', sa.Integer(), nullable=True),
            sa.Column('expires_at', app.types.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_tag_device_codes_created_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_tag_device_codes_team_id_teams'), ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_tag_device_codes')),
            sa.UniqueConstraint('code_hash'),
            sa.UniqueConstraint('team_id')
        )

    # Every event before this was recorded by a person, so none needs a value.
    if "recorded_by_device_id" not in {column["name"] for column in inspector.get_columns("team_member_tag_events")}:
        if bind.dialect.name == "sqlite":
            # Inline, as 0032 does; Alembic's add_column refuses a constraint here.
            op.execute("ALTER TABLE team_member_tag_events ADD COLUMN recorded_by_device_id INTEGER "
                       "REFERENCES team_tag_devices(id) ON DELETE SET NULL")
        else:
            op.add_column("team_member_tag_events", sa.Column(
                "recorded_by_device_id", sa.Integer(), sa.ForeignKey("team_tag_devices.id", ondelete="SET NULL"),
                nullable=True))


def downgrade() -> None:
    # As 0024: SQLite cannot drop a column that carries a reference.
    raise NotImplementedError("Restore the backup taken before upgrading.")
