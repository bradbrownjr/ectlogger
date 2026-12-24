"""reopen a net closed by mistake

Revision ID: 0051
Revises: 0050
Create Date: 2026-12-24 07:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0051'
down_revision: Union[str, Sequence[str], None] = '0050'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


COLUMNS = (('reopened_at', sa.DateTime(timezone=True)), ('log_replaces_sent_at', sa.DateTime(timezone=True)), ('reopen_state', sa.Text()))


def upgrade() -> None:
    # A database built from the models has them already. Plain ADD COLUMN:
    # rebuilding nets would drop what SQLite can't reflect.
    have = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('nets')}
    for name, kind in COLUMNS:
        if name not in have:
            op.add_column('nets', sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    for name, _ in reversed(COLUMNS):
        op.drop_column('nets', name)
