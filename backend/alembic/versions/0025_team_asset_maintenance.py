"""Team asset maintenance. Existing assets start with an unreviewed plan."""
from alembic import op
import sqlalchemy as sa
from app.types import UTCDateTime

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "team_maintenance_plans" not in existing:
        op.create_table(
            "team_maintenance_plans",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("asset_id", sa.Integer, sa.ForeignKey("team_assets.id", ondelete="CASCADE"), nullable=False),
            sa.Column("reason", sa.Text, nullable=False),
            sa.Column("review_on", sa.Date, nullable=False),
            sa.UniqueConstraint('asset_id'),
        )
        op.create_index("ix_team_maintenance_plans_asset_id", "team_maintenance_plans", ["asset_id"])
    if "team_maintenance_templates" not in existing:
        op.create_table(
            "team_maintenance_templates",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("team_id", sa.Integer, sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
            sa.Column("category", sa.String(20), nullable=False),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("procedure", sa.Text, nullable=False),
            sa.Column("acceptance", sa.Text, nullable=False),
            sa.Column("impact", sa.String(12), nullable=False),
            sa.Column("interval_count", sa.Integer, nullable=True),
            sa.Column("interval_unit", sa.String(8), nullable=True),
            sa.Column("mode", sa.String(20), nullable=False),
            sa.Column("triggers", sa.JSON, nullable=False),
            sa.Column("reminder_days", sa.Integer, nullable=False),
            sa.Column("version", sa.Integer, nullable=False),
            sa.Column("archived", sa.Boolean, nullable=False),
        )
        op.create_index("ix_team_maintenance_templates_team_id", "team_maintenance_templates", ["team_id"])
    if "team_maintenance_tasks" not in existing:
        op.create_table(
            "team_maintenance_tasks",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("team_id", sa.Integer, sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
            sa.Column("asset_id", sa.Integer, sa.ForeignKey("team_assets.id", ondelete="CASCADE"), nullable=False),
            sa.Column("version", sa.Integer, nullable=False),
            sa.Column("archived", sa.Boolean, nullable=False),
        )
        op.create_index("ix_team_maintenance_tasks_team_id", "team_maintenance_tasks", ["team_id"])
        op.create_index("ix_team_maintenance_tasks_asset_id", "team_maintenance_tasks", ["asset_id"])
    if "team_maintenance_versions" not in existing:
        op.create_table(
            "team_maintenance_versions",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("task_id", sa.Integer, sa.ForeignKey("team_maintenance_tasks.id", ondelete="CASCADE"), nullable=False),
            sa.Column("number", sa.Integer, nullable=False),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("procedure", sa.Text, nullable=False),
            sa.Column("acceptance", sa.Text, nullable=False),
            sa.Column("impact", sa.String(12), nullable=False),
            sa.Column("interval_count", sa.Integer, nullable=True),
            sa.Column("interval_unit", sa.String(8), nullable=True),
            sa.Column("mode", sa.String(20), nullable=False),
            sa.Column("triggers", sa.JSON, nullable=False),
            sa.Column("reminder_days", sa.Integer, nullable=False),
            sa.Column("first_due_on", sa.Date, nullable=True),
            sa.Column("library_item_id", sa.Integer, sa.ForeignKey("team_library_items.id", ondelete="SET NULL"), nullable=True),
            sa.Column("responsible_id", sa.Integer, sa.ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True),
            sa.Column("backup_id", sa.Integer, sa.ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True),
            sa.Column("recorded_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("recorded_at", UTCDateTime, nullable=False),
            sa.UniqueConstraint('task_id', 'number'),
        )
        op.create_index("ix_team_maintenance_versions_task_id", "team_maintenance_versions", ["task_id"])
    if "team_maintenance_triggers" not in existing:
        op.create_table(
            "team_maintenance_triggers",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("task_id", sa.Integer, sa.ForeignKey("team_maintenance_tasks.id", ondelete="CASCADE"), nullable=False),
            sa.Column("event_id", sa.Integer, sa.ForeignKey("team_asset_custody_events.id", ondelete="CASCADE"), nullable=True),
            sa.Column("kind", sa.String(20), nullable=False),
            sa.Column("opened_on", sa.Date, nullable=False),
            sa.UniqueConstraint('task_id', 'event_id', 'kind'),
        )
        op.create_index("ix_team_maintenance_triggers_task_id", "team_maintenance_triggers", ["task_id"])
    if "team_maintenance_records" not in existing:
        op.create_table(
            "team_maintenance_records",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("asset_id", sa.Integer, sa.ForeignKey("team_assets.id", ondelete="CASCADE"), nullable=False),
            sa.Column("task_id", sa.Integer, sa.ForeignKey("team_maintenance_tasks.id", ondelete="CASCADE"), nullable=True),
            sa.Column("version_id", sa.Integer, sa.ForeignKey("team_maintenance_versions.id", ondelete="CASCADE"), nullable=True),
            sa.Column("corrects_id", sa.Integer, sa.ForeignKey("team_maintenance_records.id", ondelete="CASCADE"), nullable=True),
            sa.Column("due_on", sa.Date, nullable=True),
            sa.Column("calendar_due_on", sa.Date, nullable=True),
            sa.Column("trigger_id", sa.Integer, sa.ForeignKey("team_maintenance_triggers.id", ondelete="CASCADE"), nullable=True),
            sa.Column("done_on", sa.Date, nullable=False),
            sa.Column("performer_id", sa.Integer, sa.ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True),
            sa.Column("performer_name", sa.Text, nullable=True),
            sa.Column("work", sa.Text, nullable=False),
            sa.Column("findings", sa.Text, nullable=False),
            sa.Column("parts", sa.Text, nullable=False),
            sa.Column("next_action", sa.Text, nullable=False),
            sa.Column("result", sa.String(16), nullable=False),
            sa.Column("past_record", sa.Boolean, nullable=False),
            sa.Column("source", sa.Text, nullable=True),
            sa.Column("recorded_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("recorded_at", UTCDateTime, nullable=False),
            sa.UniqueConstraint('corrects_id'),
        )
        op.create_index("ix_team_maintenance_records_asset_id", "team_maintenance_records", ["asset_id"])
        op.create_index("ix_team_maintenance_records_task_id", "team_maintenance_records", ["task_id"])
    if "team_maintenance_deferrals" not in existing:
        op.create_table(
            "team_maintenance_deferrals",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("task_id", sa.Integer, sa.ForeignKey("team_maintenance_tasks.id", ondelete="CASCADE"), nullable=False),
            sa.Column("due_on", sa.Date, nullable=False),
            sa.Column("target_on", sa.Date, nullable=False),
            sa.Column("trigger_id", sa.Integer, sa.ForeignKey("team_maintenance_triggers.id", ondelete="CASCADE")),
            sa.Column("reason", sa.Text, nullable=False),
            sa.Column("recorded_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("recorded_at", UTCDateTime, nullable=False),
        )
        op.create_index("ix_team_maintenance_deferrals_task_id", "team_maintenance_deferrals", ["task_id"])
    if "team_maintenance_documents" not in existing:
        op.create_table(
            "team_maintenance_documents",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("record_id", sa.Integer, sa.ForeignKey("team_maintenance_records.id", ondelete="CASCADE"), nullable=False),
            sa.Column("stored_name", sa.String(80), nullable=False),
            sa.Column("file_name", sa.Text, nullable=False),
            sa.Column("content_type", sa.String(100), nullable=False),
            sa.Column("size", sa.Integer, nullable=False),
            sa.Column("sha256", sa.String(64), nullable=False),
            sa.Column("recorded_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("recorded_at", UTCDateTime, nullable=False),
        )
        op.create_index("ix_team_maintenance_documents_record_id", "team_maintenance_documents", ["record_id"])


def downgrade():
    raise NotImplementedError("Restore the backup taken before upgrading.")
