"""Team announcements, and the switch that turns their emails off.

users gains a column by native ADD COLUMN, no table rebuild.

Revision ID: 0072
Revises: 0071
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa

revision = "0072"
down_revision = "0071"
branch_labels = None
depends_on = None

ROWS, PEOPLE = "team_announcements", "team_announcement_recipients"


def upgrade() -> None:
    # A new installation already has the column and tables from the models.
    inspector = sa.inspect(op.get_bind())
    if "notify_team_announcements" not in {column["name"] for column in inspector.get_columns("users")}:
        op.add_column("users", sa.Column("notify_team_announcements", sa.Boolean(), nullable=False, server_default="1"))
    if inspector.has_table(ROWS):
        return
    at = lambda name, nullable=True: sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)  # noqa: E731
    op.create_table(
        ROWS, sa.Column("id", sa.Integer(), nullable=False), sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False), sa.Column("message", sa.Text(), nullable=False),
        sa.Column("exercise", sa.Boolean(), nullable=False), sa.Column("audience_kind", sa.String(10), nullable=False),
        sa.Column("audience_units", sa.JSON(), nullable=False), at("sent_at", False),
        sa.Column("sent_by_id", sa.Integer()), sa.Column("sent_by_label", sa.String(255)), at("show_until", False),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], name=op.f(f"fk_{ROWS}_team_id_teams"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sent_by_id"], ["users.id"], name=op.f(f"fk_{ROWS}_sent_by_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{ROWS}")))
    op.create_index(op.f(f"ix_{ROWS}_team_id"), ROWS, ["team_id"])
    op.create_table(
        PEOPLE, sa.Column("id", sa.Integer(), nullable=False), sa.Column("announcement_id", sa.Integer(), nullable=False),
        sa.Column("membership_id", sa.Integer(), nullable=False), at("email_tried_at"), at("emailed_at"), at("hidden_at"),
        # Named: the usual names are longer than PostgreSQL and MySQL allow.
        sa.ForeignKeyConstraint(["announcement_id"], [f"{ROWS}.id"], name="fk_team_announcement_recipients_row", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["membership_id"], ["team_memberships.id"], name="fk_team_announcement_recipients_member",
                                ondelete="CASCADE"),
        sa.UniqueConstraint("announcement_id", "membership_id", name="uq_team_announcement_recipient"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{PEOPLE}")))
    op.create_index(op.f(f"ix_{PEOPLE}_membership_id"), PEOPLE, ["membership_id"])


def downgrade() -> None:
    op.drop_table(PEOPLE)
    op.drop_table(ROWS)
    op.drop_column("users", "notify_team_announcements")
