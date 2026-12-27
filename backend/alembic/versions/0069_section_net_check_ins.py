"""Which county or agency a check-in on a section's net is for
(app/services/section_check_ins.py). Null on every existing row and on every
net that isn't a section's.

- represents: the name as logged. represents_county_id: the county on the
  section's list, set null when the county is removed.
- represents_as: agency, member, iss or general. represents_remote: the
  station isn't at the agency. Null: not stated.

Native ADD COLUMN and CREATE INDEX, no table rebuild.

Revision ID: 0069
Revises: 0068
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa

revision = "0069"
down_revision = "0068"
branch_labels = None
depends_on = None

INDEX = "ix_check_ins_represents_county_id"


def upgrade() -> None:
    # A new installation's tables come from the models, already in this shape.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {c["name"] for c in inspector.get_columns("check_ins")}
    if "represents" not in existing:
        op.add_column("check_ins", sa.Column("represents", sa.String(200), nullable=True))
    if "represents_county_id" not in existing:
        if bind.dialect.name == "sqlite":
            # Inline, as 0066 does; Alembic's add_column refuses a constraint here.
            op.execute("ALTER TABLE check_ins ADD COLUMN represents_county_id INTEGER "
                       "REFERENCES team_section_counties (id) ON DELETE SET NULL")
        else:
            op.add_column("check_ins", sa.Column(
                "represents_county_id", sa.Integer(),
                sa.ForeignKey("team_section_counties.id", ondelete="SET NULL"), nullable=True))
    if "represents_as" not in existing:
        op.add_column("check_ins", sa.Column("represents_as", sa.String(12), nullable=True))
    if "represents_remote" not in existing:
        op.add_column("check_ins", sa.Column("represents_remote", sa.Boolean(), nullable=True))
    if INDEX not in {i["name"] for i in inspector.get_indexes("check_ins")}:
        op.create_index(INDEX, "check_ins", ["represents_county_id"])


def downgrade() -> None:
    op.drop_index(INDEX, table_name="check_ins")
    with op.batch_alter_table("check_ins") as batch:
        for name in ("represents_remote", "represents_as", "represents_county_id", "represents"):
            batch.drop_column(name)
