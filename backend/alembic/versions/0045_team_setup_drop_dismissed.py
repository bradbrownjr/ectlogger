"""drop team_setups.dismissed_at: Setup is a step of Getting started now

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-23 19:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


revision: str = '0045'
down_revision: Union[str, Sequence[str], None] = '0044'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column() -> bool:
    return 'dismissed_at' in {column['name'] for column in sa.inspect(op.get_bind()).get_columns('team_setups')}


def upgrade() -> None:
    # A database built from the current models never had it.
    if _has_column():
        op.drop_column('team_setups', 'dismissed_at')


def downgrade() -> None:
    if not _has_column():
        op.add_column('team_setups', sa.Column('dismissed_at', app.types.UTCDateTime(), nullable=True))
