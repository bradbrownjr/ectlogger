"""Asking members to check their record: when, by whom, and whether the email went out.

Native ADD COLUMN only, no table rebuild.

Revision ID: 0076
Revises: 0075
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa

revision = "0076"
down_revision = "0075"
branch_labels = None
depends_on = None

MEMBERS, INVITES = "team_memberships", "team_member_invites"


def _columns(table):
    return {found["name"] for found in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # A new installation already has the columns from the models.
    have = _columns(MEMBERS)
    if "update_asked_at" not in have:
        op.add_column(MEMBERS, sa.Column("update_asked_at", sa.DateTime(timezone=True)))
    if "update_asked_by_id" not in have:
        if op.get_bind().dialect.name == "sqlite":
            # Inline, as 0070 does; Alembic's add_column refuses a constraint here.
            op.execute(f"ALTER TABLE {MEMBERS} ADD COLUMN update_asked_by_id INTEGER REFERENCES users (id) ON DELETE SET NULL")
        else:
            op.add_column(MEMBERS, sa.Column("update_asked_by_id", sa.Integer(),
                                             sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    if "update_ask_emailed_at" not in have:
        op.add_column(MEMBERS, sa.Column("update_ask_emailed_at", sa.DateTime(timezone=True)))
    if "from_record" not in _columns(INVITES):
        op.add_column(INVITES, sa.Column("from_record", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column(INVITES, "from_record")
    # SQLite can't drop a column that carries a foreign key, so the table is rebuilt.
    with op.batch_alter_table(MEMBERS) as batch:
        batch.drop_column("update_ask_emailed_at")
        batch.drop_column("update_asked_by_id")
        batch.drop_column("update_asked_at")
