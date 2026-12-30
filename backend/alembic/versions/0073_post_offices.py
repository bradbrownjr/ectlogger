"""Post offices for mail with no internet, and a member's packet address.

team_member_profiles gains two columns by native ADD COLUMN, no table rebuild.

Revision ID: 0073
Revises: 0072
Create Date: 2026-12-29
"""
from alembic import op
import sqlalchemy as sa

revision = "0073"
down_revision = "0072"
branch_labels = None
depends_on = None

TABLE, PROFILES = "team_post_offices", "team_member_profiles"


def upgrade() -> None:
    # A new installation already has the columns and table from the models.
    inspector = sa.inspect(op.get_bind())
    present = {column["name"] for column in inspector.get_columns(PROFILES)}
    for column in (sa.Column("packet_address", sa.String(100)), sa.Column("post_offices", sa.JSON())):
        if column.name not in present:
            op.add_column(PROFILES, column)
    if inspector.has_table(TABLE):
        return
    op.create_table(
        TABLE, sa.Column("id", sa.Integer(), nullable=False), sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("nodes", sa.JSON(), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.Column("updated_by_id", sa.Integer()), sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], name=op.f(f"fk_{TABLE}_team_id_teams"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], name=op.f(f"fk_{TABLE}_updated_by_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{TABLE}")),
        sa.UniqueConstraint("team_id", name=op.f(f"uq_{TABLE}_team_id")))


def downgrade() -> None:
    op.drop_table(TABLE)
    op.drop_column(PROFILES, "post_offices")
    op.drop_column(PROFILES, "packet_address")
