"""tag board meetings and attendance waiting to be confirmed

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-22 20:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0032'
down_revision: Union[str, Sequence[str], None] = '0031'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BOARD_COLUMNS = (
    # Every board opened before this is an ordinary one.
    ('is_meeting', lambda: sa.Column('is_meeting', sa.Boolean(), server_default='0', nullable=False)),
    ('purposes', lambda: sa.Column('purposes', sa.JSON(), nullable=True)),
    # Encrypted at rest (app/encrypted_types.py), stored as text.
    ('place_text', lambda: sa.Column('place_text', sa.Text(), nullable=True)),
    ('notes', lambda: sa.Column('notes', sa.Text(), nullable=True)),
    ('logged_at', lambda: sa.Column('logged_at', app.types.UTCDateTime(), nullable=True)),
)


def upgrade() -> None:
    # Native ADD COLUMN, not a table rebuild, keeps the inline ON DELETE rules
    # and the partial indexes (as 0030 does). A database built from the current
    # models already has the columns.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {column["name"] for column in inspector.get_columns("team_tag_boards")}
    for name, column in BOARD_COLUMNS:
        if name not in existing:
            op.add_column("team_tag_boards", column())
    if "location_id" not in existing:
        if bind.dialect.name == "sqlite":
            # Inline, as 0021 and 0024 do; Alembic's add_column refuses a constraint here.
            op.execute("ALTER TABLE team_tag_boards ADD COLUMN location_id INTEGER "
                       "REFERENCES team_locations(id) ON DELETE SET NULL")
        else:
            op.add_column("team_tag_boards", sa.Column(
                "location_id", sa.Integer(), sa.ForeignKey("team_locations.id", ondelete="SET NULL"), nullable=True))
    if "pending" not in {column["name"] for column in inspector.get_columns("team_member_tags")}:
        op.add_column("team_member_tags", sa.Column("pending", sa.Boolean(), server_default="0", nullable=False))


def downgrade() -> None:
    # As 0024: SQLite cannot drop a column that carries a reference.
    raise NotImplementedError("Restore the backup taken before upgrading.")
