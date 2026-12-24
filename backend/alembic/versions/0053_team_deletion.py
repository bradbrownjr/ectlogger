"""when a team set to be deleted goes

Revision ID: 0053
Revises: 0052
Create Date: 2026-12-24 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


revision: str = '0053'
down_revision: Union[str, Sequence[str], None] = '0052'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models already has it.
    if 'delete_after' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('teams')}:
        op.add_column('teams', sa.Column('delete_after', app.types.UTCDateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column('teams', 'delete_after')
