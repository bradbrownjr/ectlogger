"""Courses on activities and their training credit.

Revision ID: 0060
Revises: 0059
Create Date: 2026-12-25
"""
from alembic import op
import sqlalchemy as sa

revision = "0060"
down_revision = "0059"
branch_labels = None
depends_on = None

ACTIVITIES = ("team_activity_series", "team_planned_activities", "team_tag_boards")
RECORDS = "team_training_records"
LINK = "fk_training_record_session"
INDEXES = {"uq_training_session_builtin": "course_key", "uq_training_session_own": "course_id"}


def upgrade() -> None:
    schema = sa.inspect(op.get_bind())
    for table in ACTIVITIES:
        if "training_session" not in {column["name"] for column in schema.get_columns(table)}:
            op.add_column(table, sa.Column("training_session", sa.JSON()))
    existing = {column["name"] for column in schema.get_columns(RECORDS)}
    if "session_board_id" not in existing:
        if op.get_bind().dialect.name == "sqlite":
            # Adding a nullable inline reference avoids rebuilding the training table.
            op.execute("ALTER TABLE team_training_records ADD COLUMN session_board_id "
                       "INTEGER REFERENCES team_tag_boards(id) ON DELETE SET NULL")
        else:
            op.add_column(RECORDS, sa.Column("session_board_id", sa.Integer()))
            op.create_foreign_key(LINK, RECORDS, "team_tag_boards", ["session_board_id"], ["id"], ondelete="SET NULL")
    for name, type_ in (("session_name", sa.String(200)), ("session_date", sa.Date()), ("session_taught", sa.Boolean())):
        if name not in existing:
            op.add_column(RECORDS, sa.Column(name, type_))
    existing_indexes = {row["name"] for row in schema.get_indexes(RECORDS)}
    for name, course in INDEXES.items():
        if name not in existing_indexes:
            op.create_index(name, RECORDS, ["session_board_id", "membership_id", course], unique=True)


def downgrade() -> None:
    for name in INDEXES:
        op.drop_index(name, table_name=RECORDS)
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint(LINK, RECORDS, type_="foreignkey")
    with op.batch_alter_table(RECORDS) as batch:
        for name in ("session_taught", "session_date", "session_name", "session_board_id"):
            batch.drop_column(name)
    for table in ACTIVITIES:
        op.drop_column(table, "training_session")
