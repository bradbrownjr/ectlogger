"""Teams training certificates: one certificate file on a training record
(a PDF, or a JPG or PNG photo of a paper certificate). Design:
docs/concepts/TEAM-MANAGEMENT-NOTES.md 5.9 ("Training evidence uploads ...
need private storage, authorized downloads, size/type limits, and a
deletion policy"); Brad's decisions of 2026-12-15.

Six nullable columns on team_training_records, added with ALTER TABLE ADD
COLUMN, so the table is not rebuilt and existing records are untouched
(they have no certificate). Columns rather than a child table: a record
holds at most one file, and keeping it on the row means every path that
deletes a record already finds its file. The bytes live under
DATA_DIR/team_certificates, not in the database. Named 0017 after 0016;
another branch with its own 0017 renumbers whichever merges second
(down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-15
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0017'
down_revision: Union[str, Sequence[str], None] = '0016'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add each column unless it is there already: a database built from
    the models (a test or seeded copy) has them (tests/test_alembic.py)."""
    bind = op.get_bind()
    have = {column["name"] for column in sa.inspect(bind).get_columns("team_training_records")}
    columns = (
        sa.Column("certificate_stored_name", sa.String(length=64), nullable=True),
        sa.Column("certificate_file_name", sa.String(length=255), nullable=True),
        sa.Column("certificate_content_type", sa.String(length=100), nullable=True),
        sa.Column("certificate_size", sa.Integer(), nullable=True),
        sa.Column("certificate_uploaded_at", app.types.UTCDateTime(), nullable=True),
    )
    for column in columns:
        if column.name not in have:
            op.add_column("team_training_records", column)
    if "certificate_uploaded_by_id" not in have:
        if bind.dialect.name == "sqlite":
            # SQLite can add a nullable reference inline without rebuilding the table
            # (as 0004 does); Alembic's add_column refuses a constraint there.
            op.execute("ALTER TABLE team_training_records ADD COLUMN certificate_uploaded_by_id INTEGER "
                       "REFERENCES users(id) ON DELETE SET NULL")
        else:
            op.add_column("team_training_records", sa.Column(
                "certificate_uploaded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
