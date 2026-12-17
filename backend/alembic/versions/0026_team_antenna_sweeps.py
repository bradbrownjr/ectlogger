"""Versioned team antenna systems and private sweep evidence."""
from alembic import op
import sqlalchemy as sa
from app.types import UTCDateTime

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "team_antenna_systems" not in existing:
        op.create_table(
            "team_antenna_systems",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("team_id", sa.Integer, sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.Text, nullable=False),
            sa.Column("notes", sa.Text, nullable=False),
            sa.Column("kit_id", sa.Integer, sa.ForeignKey("team_assets.id"), nullable=True),
            sa.Column("version", sa.Integer, nullable=False),
            sa.Column("archived_at", UTCDateTime, nullable=True),
        )
        op.create_index("ix_team_antenna_systems_team_id", "team_antenna_systems", ["team_id"])
    if "team_antenna_system_versions" not in existing:
        op.create_table(
            "team_antenna_system_versions",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("system_id", sa.Integer, sa.ForeignKey("team_antenna_systems.id", ondelete="CASCADE"), nullable=False),
            sa.Column("number", sa.Integer, nullable=False),
            sa.Column("snapshot", sa.Text, nullable=False),
            sa.Column("changed_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("changed_at", UTCDateTime, nullable=False),
            sa.UniqueConstraint("system_id", "number"),
        )
        op.create_index("ix_team_antenna_system_versions_system_id", "team_antenna_system_versions", ["system_id"])
    if "team_antenna_sweeps" not in existing:
        op.create_table(
            "team_antenna_sweeps",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("system_id", sa.Integer, sa.ForeignKey("team_antenna_systems.id", ondelete="CASCADE"), nullable=False),
            sa.Column("version_id", sa.Integer, sa.ForeignKey("team_antenna_system_versions.id"), nullable=False),
            sa.Column("tested_on", sa.Date, nullable=False),
            sa.Column("purpose", sa.String(16), nullable=False),
            sa.Column("result", sa.String(16), nullable=False),
            sa.Column("evidence", sa.Text, nullable=False),
            sa.Column("operator_id", sa.Integer, sa.ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True),
            sa.Column("task_id", sa.Integer, sa.ForeignKey("team_maintenance_tasks.id"), nullable=True),
            sa.Column("record_id", sa.Integer, sa.ForeignKey("team_maintenance_records.id"), nullable=True),
            sa.Column("corrects_id", sa.Integer, sa.ForeignKey("team_antenna_sweeps.id"), nullable=True),
            sa.Column("recorded_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("recorded_at", UTCDateTime, nullable=False),
            sa.Column("reviewed_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("reviewed_at", UTCDateTime, nullable=True),
            sa.Column("outcome_note", sa.Text, nullable=True),
            sa.UniqueConstraint("corrects_id"),
            sa.UniqueConstraint("record_id"),
        )
        op.create_index("ix_team_antenna_sweeps_system_id", "team_antenna_sweeps", ["system_id"])
    if "team_antenna_sweep_documents" not in existing:
        op.create_table(
            "team_antenna_sweep_documents",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("sweep_id", sa.Integer, sa.ForeignKey("team_antenna_sweeps.id", ondelete="CASCADE"), nullable=False),
            sa.Column("stored_name", sa.String(80), nullable=False),
            sa.Column("file_name", sa.Text, nullable=False),
            sa.Column("content_type", sa.String(100), nullable=False),
            sa.Column("size", sa.Integer, nullable=False),
            sa.Column("sha256", sa.String(64), nullable=False),
            sa.Column("recorded_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("recorded_at", UTCDateTime, nullable=False),
        )
        op.create_index("ix_team_antenna_sweep_documents_sweep_id", "team_antenna_sweep_documents", ["sweep_id"])


def downgrade():
    op.drop_table("team_antenna_sweep_documents")
    op.drop_table("team_antenna_sweeps")
    op.drop_table("team_antenna_system_versions")
    op.drop_table("team_antenna_systems")
