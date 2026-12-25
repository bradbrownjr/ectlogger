"""Text messages: the site's account, each account's number, and agreements.

Revision ID: 0061
Revises: 0060
Create Date: 2026-12-25
"""
from alembic import op
import sqlalchemy as sa

from app.types import UTCDateTime

revision = "0061"
down_revision = "0060"
branch_labels = None
depends_on = None

INDEXED = {"text_numbers": ("number_key",), "text_consents": ("user_id", "team_id", "number_key"),
           "text_messages": ("team_id", "user_id", "number_key", "provider_sid", "created_at")}


def upgrade() -> None:
    # A new installation's tables come from the models, already in this shape.
    schema = sa.inspect(op.get_bind())
    if "texting_enabled" not in {column["name"] for column in schema.get_columns("teams")}:
        op.add_column("teams", sa.Column("texting_enabled", sa.Boolean(), server_default=sa.text("0"), nullable=False))
    if schema.has_table("texting_settings"):
        return
    op.create_table(
        "texting_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("mode", sa.String(10), nullable=False),
        sa.Column("account_sid", sa.String(34)),
        sa.Column("api_key_sid", sa.String(34)),
        sa.Column("api_key_secret", sa.Text()),
        sa.Column("auth_token", sa.Text()),
        sa.Column("from_number", sa.String(16)),
        sa.Column("operator_name", sa.String(120)),
        sa.Column("support_email", sa.String(255)),
        sa.Column("monthly_limit", sa.Integer(), nullable=False),
        sa.Column("updated_at", UTCDateTime()),
        sa.Column("updated_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
    )
    op.create_table(
        "text_numbers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("number", sa.Text(), nullable=False),
        sa.Column("number_key", sa.String(64), nullable=False),
        sa.Column("confirmed_at", UTCDateTime()),
        sa.Column("code_hash", sa.String(64)),
        sa.Column("code_expires_at", UTCDateTime()),
        sa.Column("code_tries", sa.Integer(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
    )
    op.create_table(
        "text_consents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("number_key", sa.String(64), nullable=False),
        sa.Column("notice_version", sa.String(20), nullable=False),
        sa.Column("notice_text", sa.Text(), nullable=False),
        sa.Column("agreed_at", UTCDateTime(), nullable=False),
        sa.Column("withdrawn_at", UTCDateTime()),
        sa.Column("withdrawn_how", sa.String(20)),
    )
    op.create_table(
        "text_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("purpose", sa.String(20), nullable=False),
        sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id", ondelete="SET NULL")),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("number_key", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("provider_sid", sa.String(34)),
        sa.Column("error_code", sa.Integer()),
        sa.Column("segments", sa.Integer()),
        sa.Column("created_at", UTCDateTime(), nullable=False),
    )
    for table, columns in INDEXED.items():
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade() -> None:
    for table in ("text_messages", "text_consents", "text_numbers", "texting_settings"):
        op.drop_table(table)
    op.drop_column("teams", "texting_enabled")
