"""Switch for filling in new stations from HamDB.org.

app_settings.hamdb_lookup_enabled: off on every existing and new instance, since
it sends callsigns to an outside service. Native ADD COLUMN, no table rebuild:
SQLite allows NOT NULL with a non-null default
(https://www.sqlite.org/lang_altertable.html#alter_table_add_column).

Revision ID: 0007_hamdb_lookup
Revises: 0006_rotation_start
Create Date: 2027-01-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0007_hamdb_lookup'
down_revision: Union[str, Sequence[str], None] = '0006_rotation_start'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the models already has it; every revision checks
    # first (tests/test_alembic.py).
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("app_settings")}
    if "hamdb_lookup_enabled" not in columns:
        op.add_column("app_settings",
                      sa.Column("hamdb_lookup_enabled", sa.Boolean(), nullable=False, server_default="0"))


def downgrade() -> None:
    raise NotImplementedError(
        "Revision 0007_hamdb_lookup has no downgrade. Restore the database backup taken before the upgrade."
    )
