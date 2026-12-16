"""Identify the equipment or station within a member's import row."""
import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade():
    columns = sa.inspect(op.get_bind()).get_columns("team_import_rows")
    if not any(column["name"] == "record_id" for column in columns):
        op.add_column("team_import_rows", sa.Column("record_id", sa.Integer(), nullable=True))


def downgrade():
    raise NotImplementedError("Restore the backup taken before upgrading.")
