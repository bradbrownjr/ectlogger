"""Deployments by text: which text went to whom, and the replies.

Revision ID: 0063
Revises: 0061
Create Date: 2026-12-25

0062 is the exercise year, built beside this one. Whichever merges second takes
the other as its down_revision.
"""
from alembic import op
import sqlalchemy as sa

from app.types import UTCDateTime

revision = "0063"
down_revision = "0061"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A new installation's tables come from the models, already in this shape.
    schema = sa.inspect(op.get_bind())
    if "texting_limit" not in {column["name"] for column in schema.get_columns("teams")}:
        op.add_column("teams", sa.Column("texting_limit", sa.Integer(), server_default=sa.text("200"), nullable=False))
    if "callout_id" not in {column["name"] for column in schema.get_columns("text_messages")}:
        with op.batch_alter_table("text_messages") as batch:
            batch.add_column(sa.Column("callout_id", sa.Integer()))
            batch.add_column(sa.Column("membership_id", sa.Integer()))
            batch.add_column(sa.Column("revision_number", sa.Integer()))
            batch.add_column(sa.Column("reason", sa.String(20)))
            batch.create_foreign_key("fk_text_messages_callout", "team_callouts", ["callout_id"], ["id"], ondelete="SET NULL")
            batch.create_foreign_key("fk_text_messages_membership", "team_memberships", ["membership_id"], ["id"],
                                     ondelete="SET NULL")
            batch.create_unique_constraint("uq_text_message_callout", ["callout_id", "revision_number", "number_key"])
            batch.create_index("ix_text_messages_callout_id", ["callout_id"])
            batch.create_index("ix_text_messages_membership_id", ["membership_id"])
    if not schema.has_table("text_replies"):
        op.create_table(
            "text_replies",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("provider_sid", sa.String(34), nullable=False, unique=True),
            sa.Column("meaning", sa.String(20), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
            sa.Column("callout_id", sa.Integer(), sa.ForeignKey("team_callouts.id", ondelete="CASCADE")),
            sa.Column("membership_id", sa.Integer(), sa.ForeignKey("team_memberships.id", ondelete="CASCADE")),
            sa.Column("note", sa.Text()),
            sa.Column("received_at", UTCDateTime(), nullable=False),
        )
        for column in ("user_id", "callout_id", "membership_id"):
            op.create_index(f"ix_text_replies_{column}", "text_replies", [column])


def downgrade() -> None:
    op.drop_table("text_replies")
    with op.batch_alter_table("text_messages") as batch:
        batch.drop_index("ix_text_messages_callout_id")
        batch.drop_index("ix_text_messages_membership_id")
        batch.drop_constraint("uq_text_message_callout", type_="unique")
        batch.drop_constraint("fk_text_messages_callout", type_="foreignkey")
        batch.drop_constraint("fk_text_messages_membership", type_="foreignkey")
        for column in ("callout_id", "membership_id", "revision_number", "reason"):
            batch.drop_column(column)
    op.drop_column("teams", "texting_limit")
