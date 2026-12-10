"""Record review: when a member was last reminded, and staff follow-ups.

- team_memberships.last_review_reminder_at: the daily review reminder's last
  send to the record (app/teams/review.py). Null on every existing row, so
  nobody counts as already reminded.
- team_follow_ups: a phone, paper or in-person follow-up staff recorded on a
  record (TEAM-MANAGEMENT-NOTES.md 5.11). New table.

The two new policy keys (review_period_days, review_reminders) get no rows
here: a team without the row reads the register default (null and off),
the same as the retention keys.

Self-contained: follows this branch's 0009. Another branch has its
own 0007; whichever merges second renumbers (down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-09
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0010'
down_revision: Union[str, Sequence[str], None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add each part unless it is there already: a database built from the
    models (a test or seeded copy) has them (tests/test_alembic.py)."""
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("team_memberships")}
    if "last_review_reminder_at" not in columns:
        op.add_column("team_memberships", sa.Column("last_review_reminder_at", app.types.UTCDateTime(), nullable=True))

    if "team_follow_ups" not in set(sa.inspect(bind).get_table_names()):
        op.create_table('team_follow_ups',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('method', sa.String(length=20), nullable=False),
        sa.Column('contacted_on', sa.Date(), nullable=False),
        sa.Column('outcome', sa.String(length=20), nullable=False),
        # EncryptedText (app/encrypted_types.py), stored as Text.
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('recorded_by_id', sa.Integer(), nullable=True),
        sa.Column('recorded_at', app.types.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_follow_ups_membership_id_team_memberships'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], name=op.f('fk_team_follow_ups_recorded_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_follow_ups'))
        )
        with op.batch_alter_table('team_follow_ups', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_follow_ups_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_follow_ups_membership_id'), ['membership_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
