"""tag board accountability

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-22 17:44:23.940509

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0030'
down_revision: Union[str, Sequence[str], None] = '0029'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = (
    # A board opened before this has no check interval: 0 is off.
    ('check_minutes', lambda: sa.Column('check_minutes', sa.Integer(), server_default='0', nullable=False)),
    ('roll_call_started_at', lambda: sa.Column('roll_call_started_at', app.types.UTCDateTime(), nullable=True)),
    ('digest_sent_at', lambda: sa.Column('digest_sent_at', app.types.UTCDateTime(), nullable=True)),
)


def upgrade() -> None:
    # Native ADD COLUMN, not a table rebuild, keeps the inline ON DELETE rules
    # and the partial index (as 0028 does). A database built from the current
    # models already has the columns. Teams read the tag_board.check_minutes
    # default until it is first saved (policy.py), so no rows are added.
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("team_tag_boards")}
    for name, column in COLUMNS:
        if name not in existing:
            op.add_column("team_tag_boards", column())


def downgrade() -> None:
    for name, _ in reversed(COLUMNS):
        op.drop_column("team_tag_boards", name)
