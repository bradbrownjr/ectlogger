"""how far each team is through guided setup

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-23 03:08:00.250241

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0037'
down_revision: Union[str, Sequence[str], None] = '0036'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models can already have it.
    if "team_setups" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table('team_setups',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('steps', sa.Text(), nullable=False),
            sa.Column('finished_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('dismissed_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('updated_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('updated_by_id', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_setups_team_id_teams'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_setups_updated_by_id_users'), ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_setups')),
            sa.UniqueConstraint('team_id')
        )


def downgrade() -> None:
    op.drop_table('team_setups')
