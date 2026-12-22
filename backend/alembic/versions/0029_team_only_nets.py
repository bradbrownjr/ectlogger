"""team only nets

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0029'
down_revision: Union[str, Sequence[str], None] = '0028'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Off for every existing net and schedule. The server default lets SQLite add
    the NOT NULL column without rebuilding either table, which would lose their
    inline ON DELETE rules. A database built from the models has the columns."""
    inspector = sa.inspect(op.get_bind())
    for table in ("nets", "net_templates"):
        if "team_only" not in {column["name"] for column in inspector.get_columns(table)}:
            op.add_column(table, sa.Column("team_only", sa.Boolean(), nullable=False, server_default="0"))


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
