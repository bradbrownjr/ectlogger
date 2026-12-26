"""Check-ins entered without a connection are sent again when it returns, and
one that had already arrived must not be logged twice
(app/services/queued_check_ins.py).

- check_ins.client_id: the id the entry was given on the device. Null on
  every existing row, and on a row imported or added by the server.
- One row per id on a net. NULLs never collide.

Native ADD COLUMN and CREATE INDEX, no table rebuild.

Revision ID: 0067
Revises: 0066
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa

revision = "0067"
down_revision = "0066"
branch_labels = None
depends_on = None

INDEX = "ix_check_ins_net_id_client_id"


def upgrade() -> None:
    # A new installation's tables come from the models, already in this shape.
    inspector = sa.inspect(op.get_bind())
    if "client_id" not in {c["name"] for c in inspector.get_columns("check_ins")}:
        op.add_column("check_ins", sa.Column("client_id", sa.String(36), nullable=True))
    if INDEX not in {i["name"] for i in inspector.get_indexes("check_ins")}:
        op.create_index(INDEX, "check_ins", ["net_id", "client_id"], unique=True)


def downgrade() -> None:
    op.drop_index(INDEX, table_name="check_ins")
    op.drop_column("check_ins", "client_id")
