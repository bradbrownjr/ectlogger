"""Imported titles wait for review: team_appointments.pending_since.

A title a roster import adds is recorded with pending_since set; it is not a
current title until a team administrator approves it (TEAM-MANAGEMENT-NOTES.md
5.11, staff appointments "pending authorized review"). Existing rows keep
null, which means current, so nothing already on a roster changes.

One nullable column; nothing else. Named 0007 alongside another branch's
custom-fields 0007: whichever merges second renumbers (down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-09
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the column unless it is there already: a database built from the
    models (a test or seeded copy) has it (tests/test_alembic.py)."""
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("team_appointments")}
    if "pending_since" not in columns:
        op.add_column("team_appointments", sa.Column("pending_since", app.types.UTCDateTime(), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
