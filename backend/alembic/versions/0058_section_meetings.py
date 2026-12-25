"""Store county representation entered by a section.

Revision ID: 0058
Revises: 0057
Create Date: 2026-12-25
"""
from alembic import op
import sqlalchemy as sa

from app.types import UTCDateTime

revision = "0058"
down_revision = "0057"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("team_section_meeting_counties"):
        return
    op.create_table(
        "team_section_meeting_counties",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("board_id", sa.Integer(), sa.ForeignKey("team_tag_boards.id", ondelete="CASCADE"), nullable=False),
        sa.Column("county_id", sa.Integer(), sa.ForeignKey("team_section_counties.id", ondelete="CASCADE"), nullable=False),
        sa.Column("represented_by", sa.Text(), nullable=False),
        sa.Column("entered_at", UTCDateTime(), nullable=False),
        sa.Column("entered_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.UniqueConstraint("board_id", "county_id", name="uq_team_section_meeting_county"),
    )
    op.create_index("ix_team_section_meeting_counties_county_id", "team_section_meeting_counties", ["county_id"])


def downgrade() -> None:
    op.drop_table("team_section_meeting_counties")
