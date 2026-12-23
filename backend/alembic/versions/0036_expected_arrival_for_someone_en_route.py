"""expected arrival for someone en route, on team_member_tags

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-23 03:05:12.346690

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0036'
down_revision: Union[str, Sequence[str], None] = '0035'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Native ADD COLUMN, not a table rebuild, as 0034 does. A database built
    # from the current models already has the column.
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("team_member_tags")}
    if "expected_in_at" not in existing:
        op.add_column("team_member_tags", sa.Column("expected_in_at", app.types.UTCDateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("team_member_tags", "expected_in_at")
