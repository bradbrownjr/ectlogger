"""A team's exercise year: details for one date, activity or net.

Revision ID: 0064
Revises: 0063
Create Date: 2026-12-25

There is no 0062: this was built as that while 0063 was, and took the next
number when it merged second.
"""
from alembic import op
import sqlalchemy as sa

revision = "0064"
down_revision = "0063"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A new installation's tables come from the models, already in this shape.
    if sa.inspect(op.get_bind()).has_table("team_exercises"):
        return
    op.create_table(
        "team_exercises",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("planned_id", sa.Integer(), nullable=True),
        sa.Column("board_id", sa.Integer(), nullable=True),
        sa.Column("net_id", sa.Integer(), nullable=True),
        sa.Column("exercise_type", sa.String(length=20), nullable=True),
        sa.Column("modes", sa.JSON(), nullable=True),
        sa.Column("message_goal", sa.Integer(), nullable=True),
        sa.Column("messages_passed", sa.Integer(), nullable=True),
        sa.Column("counts_as_exercise", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["board_id"], ["team_tag_boards.id"],
                                name=op.f("fk_team_exercises_board_id_team_tag_boards"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["net_id"], ["nets.id"], name=op.f("fk_team_exercises_net_id_nets"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["planned_id"], ["team_planned_activities.id"],
                                name=op.f("fk_team_exercises_planned_id_team_planned_activities"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_team_exercises")),
        sa.UniqueConstraint("board_id"), sa.UniqueConstraint("net_id"), sa.UniqueConstraint("planned_id"))


def downgrade() -> None:
    op.drop_table("team_exercises")
