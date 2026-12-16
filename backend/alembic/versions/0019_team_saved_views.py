"""Teams saved roster views: team_saved_views (a team's named roster question:
a built-in view plus, optionally, a station search as JSON; created by and
updated by, a version, and a casefolded name unique per team). Design:
docs/concepts/TEAM-MANAGEMENT-NOTES.md TM-04; roadmap M3-5.

One new table only; nothing existing changes. A team starts with no saved
views, so its roster page reads as before.

Named 0019 after 0018; another branch with its own 0019 renumbers whichever
merges second (down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0019'
down_revision: Union[str, Sequence[str], None] = '0018'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the table unless it is there already: a database built from
    the models (a test or seeded copy) has it (tests/test_alembic.py)."""
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if 'team_saved_views' not in tables:
        op.create_table('team_saved_views',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=60), nullable=False),
        sa.Column('name_key', sa.String(length=180), nullable=False),
        sa.Column('builtin', sa.String(length=30), nullable=False),
        sa.Column('search', sa.Text(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_saved_views_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_saved_views_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_saved_views_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_saved_views')),
        sa.UniqueConstraint('team_id', 'name_key', name='uq_team_saved_view_name')
        )
        with op.batch_alter_table('team_saved_views', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_saved_views_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_saved_views_team_id'), ['team_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
