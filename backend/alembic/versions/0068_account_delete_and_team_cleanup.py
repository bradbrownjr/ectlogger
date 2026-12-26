"""A deleted account's photos stay on the net's record, and two team columns
nothing uses are dropped before Teams reaches a release.

- chat_images.user_id: may be null, and is set to null when the account is
  deleted (app/services/account_delete.py). It was required, so a photo kept
  the id of an account that no longer existed.
- team_assets.held_note: a handoff's note is on its custody event, encrypted.
  0023 set every one to null.
- team_assets.legal_owner: 0024 turned each into an owner (owner_id).

Revision ID: 0068
Revises: 0067
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa

revision = "0068"
down_revision = "0067"
branch_labels = None
depends_on = None

DROPPED = {"held_note": 500, "legal_owner": 200}


def _chat_images(required: bool) -> sa.Table:
    """The table written out, so the rebuild keeps every ON DELETE whichever
    way this database declared it."""
    return sa.Table(
        "chat_images", sa.MetaData(),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("net_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=not required),
        sa.Column("message_id", sa.Integer(), nullable=True),
        sa.Column("image_path", sa.String(500), nullable=False),
        sa.Column("thumb_path", sa.String(500), nullable=False),
        sa.Column("mime_type", sa.String(50), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.PrimaryKeyConstraint("id", name="pk_chat_images"),
        sa.ForeignKeyConstraint(["net_id"], ["nets.id"], name="fk_chat_images_net_id_nets", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_chat_images_user_id_users",
                                ondelete="CASCADE" if required else "SET NULL"),
        sa.ForeignKeyConstraint(["message_id"], ["chat_messages.id"], name="fk_chat_images_message_id_chat_messages",
                                ondelete="SET NULL"),
        sa.Index("ix_chat_images_id", "id"),
    )


def _set_required(required: bool) -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("chat_images", copy_from=_chat_images(required), recreate="always"):
            pass
        return
    name = "fk_chat_images_user_id_users"
    op.drop_constraint(name, "chat_images", type_="foreignkey")
    op.alter_column("chat_images", "user_id", existing_type=sa.Integer(), nullable=not required)
    op.create_foreign_key(name, "chat_images", "users", ["user_id"], ["id"],
                          ondelete="CASCADE" if required else "SET NULL")


def upgrade() -> None:
    # A new installation's tables come from the models, already in this shape.
    schema = sa.inspect(op.get_bind())
    if not next(c for c in schema.get_columns("chat_images") if c["name"] == "user_id")["nullable"]:
        _set_required(False)
    existing = {c["name"] for c in schema.get_columns("team_assets")}
    for name in DROPPED:
        if name in existing:
            op.drop_column("team_assets", name)


def downgrade() -> None:
    """Fails while a photo has no account: there is nobody to give it to."""
    for name, length in DROPPED.items():
        op.add_column("team_assets", sa.Column(name, sa.String(length), nullable=True))
    _set_required(True)
