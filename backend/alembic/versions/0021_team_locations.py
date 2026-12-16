"""Teams named locations: team_locations (the places a team supports or works
from) and team_assets.usual_location_id (an equipment item's usual place, picked
from that list). Design: docs/concepts/TEAM-MANAGEMENT-NOTES.md 5.6 "Named
locations" and TEAM-ROSTER-DATA-POINTS.md section 5.

A new table and one nullable column; nothing existing changes. The existing
free text in team_assets.usual_location is not converted: the design forbids
matching it to a location by its text.

Named 0021 after 0020; another branch with its own 0021 renumbers whichever
merges second (down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0021'
down_revision: Union[str, Sequence[str], None] = '0020'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add each part unless it is there already: a database built from the
    models (a test or seeded copy) has them (tests/test_alembic.py)."""
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    if 'team_locations' not in existing:
        op.create_table('team_locations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('location_type', sa.String(length=30), nullable=False),
        # address, coordinates, notes and details are encrypted at rest (app/encrypted_types.py), stored as text.
        sa.Column('address', sa.Text(), nullable=True),
        sa.Column('coordinates', sa.Text(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('details', sa.Text(), nullable=True),
        sa.Column('is_supported', sa.Boolean(), nullable=False),
        sa.Column('archived_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('archived_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['archived_by_id'], ['users.id'], name=op.f('fk_team_locations_archived_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_locations_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_locations_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_locations_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_locations')),
        sa.UniqueConstraint('team_id', 'name', name='uq_team_location_name')
        )
        with op.batch_alter_table('team_locations', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_locations_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_locations_team_id'), ['team_id'], unique=False)

    have = {column["name"] for column in sa.inspect(bind).get_columns("team_assets")}
    if "usual_location_id" not in have:
        if bind.dialect.name == "sqlite":
            # SQLite can add a nullable reference inline without rebuilding the table
            # (as 0004, 0017 and 0020 do); Alembic's add_column refuses a constraint there.
            op.execute("ALTER TABLE team_assets ADD COLUMN usual_location_id INTEGER "
                       "REFERENCES team_locations(id) ON DELETE SET NULL")
        else:
            op.add_column("team_assets", sa.Column(
                "usual_location_id", sa.Integer(), sa.ForeignKey("team_locations.id", ondelete="SET NULL"), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
