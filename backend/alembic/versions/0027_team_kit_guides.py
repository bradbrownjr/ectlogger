"""Kit operating guide links, review snapshots and problem reports."""
from alembic import op
import sqlalchemy as sa

from app.types import UTCDateTime

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "team_kit_guides" not in existing:
        op.create_table(
            "team_kit_guides",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("kit_id", sa.Integer, sa.ForeignKey("team_assets.id", ondelete="CASCADE"), nullable=False),
            sa.Column("item_id", sa.Integer, sa.ForeignKey("team_library_items.id"), nullable=True),
            sa.Column("reviewed_on", sa.Date, nullable=True),
            sa.Column("reviewed_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("contents", sa.Text, nullable=True),
            sa.Column("runtime", sa.Text, nullable=True),
            sa.Column("version", sa.Integer, nullable=False),
            sa.UniqueConstraint("kit_id", "item_id"),
        )
        op.create_index("ix_team_kit_guides_kit_id", "team_kit_guides", ["kit_id"])
        op.create_index("ix_team_kit_guides_item_id", "team_kit_guides", ["item_id"])
    if "team_kit_guide_reports" not in existing:
        op.create_table(
            "team_kit_guide_reports",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("guide_id", sa.Integer, sa.ForeignKey("team_kit_guides.id", ondelete="CASCADE"), nullable=False),
            sa.Column("problem", sa.Text, nullable=False),
            sa.Column("reported_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("reported_at", UTCDateTime, nullable=False),
            sa.Column("resolution", sa.Text, nullable=True),
            sa.Column("resolved_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("resolved_at", UTCDateTime, nullable=True),
        )
        op.create_index("ix_team_kit_guide_reports_guide_id", "team_kit_guide_reports", ["guide_id"])


def downgrade():
    op.drop_table("team_kit_guide_reports")
    op.drop_table("team_kit_guides")
