"""Incidents: one record that ties a storm's nets, activities and deployments
together (docs/ROADMAP.md, "Incident Operations Log"; app/teams/incidents.py).

- incidents, incident_periods, incident_teams, incident_reminders,
  incident_reminders_sent, incident_status_reports, section_status_questions.
- nets, team_tag_boards and team_callouts gain incident_id. Null on every
  existing row. Native ADD COLUMN, no table rebuild.

Revision ID: 0070
Revises: 0069
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa

revision = "0070"
down_revision = "0069"
branch_labels = None
depends_on = None

LINKED = ("nets", "team_tag_boards", "team_callouts")
TABLES = ("incidents", "incident_periods", "incident_teams", "incident_reminders", "incident_reminders_sent",
          "incident_status_reports", "section_status_questions")


def _table(name, *parts, references, indexes=(), unique=None):
    """references: {column: (table, on delete)}."""
    columns = [sa.Column("id", sa.Integer(), nullable=False), *parts]
    keys = [sa.ForeignKeyConstraint([column], [f"{table}.id"], name=op.f(f"fk_{name}_{column}_{table}"), ondelete=rule)
            for column, (table, rule) in references.items()]
    rules = [sa.UniqueConstraint(*unique[1], name=unique[0])] if unique else []
    op.create_table(name, *columns, *keys, *rules, sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{name}")))
    for column in indexes:
        op.create_index(op.f(f"ix_{name}_{column}"), name, [column])


def _int(name, nullable=False):
    return sa.Column(name, sa.Integer(), nullable=nullable)


def _time(name, nullable=False):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _text(name, length, nullable=True):
    return sa.Column(name, sa.String(length), nullable=nullable)


def upgrade() -> None:
    # A new installation's tables come from the models, already in this shape.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("incidents"):
        _table("incidents", _int("team_id"), _text("name", 200, False), _text("kind", 20, False),
               _text("agency", 200), _text("agency_reference", 100), _time("opened_at"), _int("opened_by_id", True),
               _time("closed_at", True), _int("closed_by_id", True), _int("version"),
               references={"team_id": ("teams", "CASCADE"), "opened_by_id": ("users", "SET NULL"),
                           "closed_by_id": ("users", "SET NULL")}, indexes=("team_id",))
        _table("incident_periods", _int("incident_id"), _time("starts_at"), _time("ends_at"),
               references={"incident_id": ("incidents", "CASCADE")}, indexes=("incident_id",))
        _table("incident_teams", _int("incident_id"), _int("team_id"), _time("joined_at"), _int("joined_by_id", True),
               _int("remind_minutes", True), sa.Column("remind_groups", sa.JSON(), nullable=False),
               sa.Column("remind_unit_ids", sa.JSON(), nullable=False), _int("version"),
               references={"incident_id": ("incidents", "CASCADE"), "team_id": ("teams", "CASCADE"),
                           "joined_by_id": ("users", "SET NULL")},
               indexes=("team_id",), unique=("uq_incident_team", ("incident_id", "team_id")))
        _table("incident_reminders", _int("incident_id"), _int("user_id"), _int("minutes"),
               references={"incident_id": ("incidents", "CASCADE"), "user_id": ("users", "CASCADE")},
               indexes=("user_id",), unique=("uq_incident_reminder", ("incident_id", "user_id")))
        _table("incident_reminders_sent", _int("net_id"), _int("user_id"), _time("sent_at"),
               references={"net_id": ("nets", "CASCADE"), "user_id": ("users", "CASCADE")},
               indexes=("user_id",), unique=("uq_incident_reminder_sent", ("net_id", "user_id")))
        _table("incident_status_reports", _int("incident_id"), _int("period_id", True), _int("county_id", True),
               _text("county_name", 200, False), sa.Column("answers", sa.Text(), nullable=False),
               _text("reported_by", 100), _time("reported_at"), _int("entered_by_id", True),
               _text("entered_by_label", 255), _time("entered_at"),
               references={"incident_id": ("incidents", "CASCADE"), "period_id": ("incident_periods", "SET NULL"),
                           "county_id": ("team_section_counties", "SET NULL"), "entered_by_id": ("users", "SET NULL")},
               indexes=("incident_id", "period_id", "county_id"))
        _table("section_status_questions", _int("team_id"), sa.Column("questions", sa.JSON(), nullable=False),
               _time("updated_at"), _int("updated_by_id", True), _int("version"),
               references={"team_id": ("teams", "CASCADE"), "updated_by_id": ("users", "SET NULL")},
               unique=(None, ("team_id",)))
    for table in LINKED:
        if "incident_id" in {c["name"] for c in inspector.get_columns(table)}:
            continue
        if bind.dialect.name == "sqlite":
            # Inline, as 0066 does; Alembic's add_column refuses a constraint here.
            op.execute(f"ALTER TABLE {table} ADD COLUMN incident_id INTEGER REFERENCES incidents (id) ON DELETE SET NULL")
        else:
            op.add_column(table, sa.Column("incident_id", sa.Integer(),
                                           sa.ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True))
        op.create_index(op.f(f"ix_{table}_incident_id"), table, ["incident_id"])


def downgrade() -> None:
    for table in LINKED:
        op.drop_index(op.f(f"ix_{table}_incident_id"), table_name=table)
        with op.batch_alter_table(table) as batch:
            batch.drop_column("incident_id")
    for table in reversed(TABLES):
        op.drop_table(table)
