"""A closed net's log waits a few minutes before it is emailed, so the close
can be undone (app/services/net_log_due.py).

- nets.log_due_at: when it goes out. Null on every existing net: their logs
  have gone, or are held.
- nets.log_due_user_id: who closed the net.

Native ADD COLUMN, no table rebuild, with the foreign key written out: see
0004_long_stays.

Revision ID: 0066
Revises: 0065
Create Date: 2026-12-25
"""
from alembic import op
import sqlalchemy as sa

revision = "0066"
down_revision = "0065"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A new installation's tables come from the models, already in this shape.
    nets = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("nets")}
    if "log_due_at" not in nets:
        op.add_column("nets", sa.Column("log_due_at", sa.DateTime(timezone=True), nullable=True))
    if "log_due_user_id" not in nets:
        op.execute("ALTER TABLE nets ADD COLUMN log_due_user_id INTEGER REFERENCES users (id) ON DELETE SET NULL")


def downgrade() -> None:
    with op.batch_alter_table("nets") as batch:
        batch.drop_column("log_due_user_id")
        batch.drop_column("log_due_at")
