"""when a net was closed, and when its closing log went out

Revision ID: 0056
Revises: 0055_section_calendar
Create Date: 2026-12-25 00:30:00

Both stay null on nets closed before this: they can't be reopened, and no
email of theirs is waiting.

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0056'
down_revision: Union[str, Sequence[str], None] = '0055_section_calendar'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


COLUMNS = ('close_recorded_at', 'log_emailed_at')


def upgrade() -> None:
    # A database built from the models has them already. Plain ADD COLUMN:
    # rebuilding nets would drop what SQLite can't reflect.
    have = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('nets')}
    for name in COLUMNS:
        if name not in have:
            op.add_column('nets', sa.Column(name, sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for name in reversed(COLUMNS):
        op.drop_column('nets', name)
