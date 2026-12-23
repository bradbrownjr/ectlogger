"""activities: several open at once, what kind each is, and which open meeting
the sign-in tablets show

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-23 00:09:24.736804

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0034'
down_revision: Union[str, Sequence[str], None] = '0033'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = (
    ('kind', lambda: sa.Column('kind', sa.String(length=20), nullable=True)),
    ('on_tablets', lambda: sa.Column('on_tablets', sa.Boolean(), server_default='0', nullable=False)),
)


def upgrade() -> None:
    bind = op.get_bind()
    # From here on nobody may be open at two activities. With one open board
    # per team nobody can be, and no departure is ever invented to make it so.
    twice = bind.execute(sa.text(
        "SELECT COUNT(*) FROM (SELECT t.membership_id FROM team_member_tags t "
        "JOIN team_tag_boards b ON b.id = t.board_id "
        "WHERE b.closed_at IS NULL AND t.voided_at IS NULL AND t.state IN ('en_route', 'in') "
        "GROUP BY t.membership_id HAVING COUNT(DISTINCT t.board_id) > 1) AS people")).scalar()
    if twice:
        raise RuntimeError(f"People with an open tag on two open boards: {twice}. Tag them out of one, then upgrade.")

    # Native ADD COLUMN, not a table rebuild, as 0032 does. A database built
    # from the current models already has the columns and never had the index.
    inspector = sa.inspect(bind)
    existing = {column["name"] for column in inspector.get_columns("team_tag_boards")}
    for name, column in COLUMNS:
        if name not in existing:
            op.add_column("team_tag_boards", column())
    # Any other board stays null: nobody recorded what it was.
    op.execute(sa.text("UPDATE team_tag_boards SET kind = 'meeting' WHERE is_meeting AND kind IS NULL"))
    # SQLite and PostgreSQL only: MySQL has no partial index, so 0028 never made it there.
    if "uq_team_open_tag_board" in {index["name"] for index in inspector.get_indexes("team_tag_boards")}:
        op.drop_index("uq_team_open_tag_board", table_name="team_tag_boards")


def downgrade() -> None:
    # Several boards may be open by then, which the old index refuses.
    raise NotImplementedError("Restore the backup taken before upgrading.")
