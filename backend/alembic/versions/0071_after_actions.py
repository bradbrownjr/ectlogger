"""Incident after-action reports and the rest of the activity report form.

Revision ID: 0071
Revises: 0070
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa

revision = "0071"
down_revision = "0070"
branch_labels = None
depends_on = None

TABLE, FILES = "incident_after_actions", "incident_after_action_files"
ADDITIONS = {"written_on": sa.Date(), "completed_by": sa.String(200), "position": sa.String(200),
             "objectives": sa.String(10), "not_met_reason": sa.Text(), "other": sa.Text()}


def upgrade() -> None:
    # A new installation already has the columns and table from the models.
    inspector = sa.inspect(op.get_bind())
    existing = {column["name"] for column in inspector.get_columns("team_tag_boards")}
    for name, kind in ADDITIONS.items():
        if name not in existing:
            op.add_column("team_tag_boards", sa.Column(name, kind))
    if inspector.has_table(TABLE):
        return
    references = {"incident_id": ("incidents", "CASCADE"), "team_id": ("teams", "CASCADE"),
                  "county_id": ("team_section_counties", "SET NULL"), "updated_by_id": ("users", "SET NULL"),
                  "sent_by_id": ("users", "SET NULL")}
    op.create_table(
        TABLE, sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("incident_id", sa.Integer(), nullable=False), sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("on_behalf", sa.Boolean(), nullable=False), sa.Column("county_id", sa.Integer()),
        sa.Column("group_name", sa.String(200), nullable=False),
        *(sa.Column(name, kind) for name, kind in ADDITIONS.items()),
        sa.Column("went_well", sa.Text()), sa.Column("to_improve", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by_id", sa.Integer()), sa.Column("updated_by_label", sa.String(255)),
        sa.Column("sent_at", sa.DateTime(timezone=True)), sa.Column("sent_by_id", sa.Integer()),
        sa.Column("version", sa.Integer(), nullable=False),
        *(sa.ForeignKeyConstraint([key], [f"{table}.id"], name=op.f(f"fk_{TABLE}_{key}_{table}"), ondelete=rule)
          for key, (table, rule) in references.items()),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{TABLE}")))
    for column in ("incident_id", "team_id", "county_id"):
        op.create_index(op.f(f"ix_{TABLE}_{column}"), TABLE, [column])
    op.create_table(
        FILES, sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("after_action_id", sa.Integer(), nullable=False),
        sa.Column("stored_name", sa.String(80), nullable=False), sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False), sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False), sa.Column("added_by_id", sa.Integer()),
        sa.Column("added_by_label", sa.String(255)), sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["after_action_id"], [f"{TABLE}.id"], ondelete="CASCADE",
                                name=op.f(f"fk_{FILES}_after_action_id_{TABLE}")),
        sa.ForeignKeyConstraint(["added_by_id"], ["users.id"], ondelete="SET NULL",
                                name=op.f(f"fk_{FILES}_added_by_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{FILES}")))
    op.create_index(op.f(f"ix_{FILES}_after_action_id"), FILES, ["after_action_id"])


def downgrade() -> None:
    op.drop_table(FILES)
    op.drop_table(TABLE)
    for name in reversed(ADDITIONS):
        op.drop_column("team_tag_boards", name)
