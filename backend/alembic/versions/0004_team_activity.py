"""Link nets and schedules to a team.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for table in ("nets", "net_templates"):
        if "team_id" not in {column["name"] for column in inspector.get_columns(table)}:
            if bind.dialect.name == "sqlite":
                # SQLite can add a nullable reference inline without rebuilding either table.
                op.execute(f"ALTER TABLE {table} ADD COLUMN team_id INTEGER REFERENCES teams(id) ON DELETE SET NULL")
            else:
                op.add_column(table, sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id", ondelete="SET NULL")))
        index = f"ix_{table}_team_id"
        if index not in {entry["name"] for entry in inspector.get_indexes(table)}:
            op.create_index(index, table, ["team_id"])


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
