"""Teams background check steps: the yes/no/unknown answer becomes a step with
a date for each, and an optional agency that checked. Design:
docs/concepts/TEAM-ROSTER-DATA-POINTS.md "Background check"; Brad's decisions
of 2026-12-16.

On team_member_profiles:
- background_check is widened to 20 characters (the new "not_started" does not
  fit the old 10; SQLite does not enforce a length, other databases do).
- Three nullable columns: background_check_sent_on, background_check_submitted_on
  and background_check_agency_id (a served agency of the team). The approved
  date is the existing background_check_on, kept as it is.
- The old values become steps: yes -> approved (its date kept), no ->
  not_started, unknown stays. Any other stored text is left alone, so nothing
  is guessed.

The policy key background_check_required (hidden, never read) is renamed to
background_check.required on the teams that have the row, keeping its value
and version. The three new keys get no rows: a team without the row reads the
register default, as with the review and retention keys.

The form, a date of birth and any result are never stored.

Named 0020 after 0019; another branch with its own 0020 renumbers whichever
merges second (down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0020'
down_revision: Union[str, Sequence[str], None] = '0019'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add each part unless it is there already: a database built from the
    models (a test or seeded copy) has them (tests/test_alembic.py)."""
    bind = op.get_bind()
    have = {column["name"] for column in sa.inspect(bind).get_columns("team_member_profiles")}
    for name in ("background_check_sent_on", "background_check_submitted_on"):
        if name not in have:
            op.add_column("team_member_profiles", sa.Column(name, sa.Date(), nullable=True))
    if "background_check_agency_id" not in have:
        if bind.dialect.name == "sqlite":
            # SQLite can add a nullable reference inline without rebuilding the table
            # (as 0004 and 0017 do); Alembic's add_column refuses a constraint there.
            op.execute("ALTER TABLE team_member_profiles ADD COLUMN background_check_agency_id INTEGER "
                       "REFERENCES team_served_agencies(id) ON DELETE SET NULL")
        else:
            op.add_column("team_member_profiles", sa.Column(
                "background_check_agency_id", sa.Integer(),
                sa.ForeignKey("team_served_agencies.id", ondelete="SET NULL"), nullable=True))
    if bind.dialect.name != "sqlite":
        op.alter_column("team_member_profiles", "background_check", existing_type=sa.String(length=10),
                        type_=sa.String(length=20), existing_nullable=False)

    # The old answers become steps. Exact matches only: another value is left as it is.
    op.execute("UPDATE team_member_profiles SET background_check = 'approved' WHERE background_check = 'yes'")
    op.execute("UPDATE team_member_profiles SET background_check = 'not_started' WHERE background_check = 'no'")

    # The hidden policy row keeps its value under its new name, unless the new name already exists.
    op.execute(
        "UPDATE team_policy_settings SET key = 'background_check.required' "
        "WHERE key = 'background_check_required' AND NOT EXISTS ("
        "SELECT 1 FROM team_policy_settings other WHERE other.team_id = team_policy_settings.team_id "
        "AND other.key = 'background_check.required')")


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
