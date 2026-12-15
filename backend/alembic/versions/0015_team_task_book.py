"""Teams training, Task Book slice: a kind (course or task) and a task
category on a team's own items, accepted equivalents ("counts as") on a
list row, and the Task Book level completion record table. Design:
docs/concepts/TEAM-MANAGEMENT-NOTES.md 5.9 and 5.16; the built-in tasks are
code (app/teams/training_catalog.py TASKS).

Existing own items become courses (server default), which is what they
were. accepts is a JSON list kept on the row (null: none). Named 0015
after 0014; another branch with its own 0015 renumbers whichever merges
second (down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-15
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0015'
down_revision: Union[str, Sequence[str], None] = '0014'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add each column and the table unless it is there already: a database
    built from the models (a test or seeded copy) has them
    (tests/test_alembic.py)."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    courses = {column["name"] for column in inspector.get_columns("team_training_courses")}
    if "kind" not in courses:
        op.add_column("team_training_courses",
                      sa.Column("kind", sa.String(length=10), nullable=False, server_default="course"))
    if "category" not in courses:
        op.add_column("team_training_courses", sa.Column("category", sa.String(length=20), nullable=True))
    rows = {column["name"] for column in inspector.get_columns("team_training_requirements")}
    if "accepts" not in rows:
        op.add_column("team_training_requirements", sa.Column("accepts", sa.Text(), nullable=True))

    if "team_training_level_records" not in set(inspector.get_table_names()):
        op.create_table('team_training_level_records',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('level', sa.String(length=40), nullable=False),
        sa.Column('signed_on', sa.Date(), nullable=False),
        sa.Column('signed_by_id', sa.Integer(), nullable=True),
        sa.Column('outcome', sa.String(length=20), nullable=False),
        # EncryptedText (app/encrypted_types.py), stored as Text.
        sa.Column('comments', sa.Text(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_training_level_records_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_training_level_records_membership_id_team_memberships'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['signed_by_id'], ['users.id'], name=op.f('fk_team_training_level_records_signed_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_training_level_records_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_training_level_records')),
        sa.UniqueConstraint('membership_id', 'level', name='uq_team_training_level_record')
        )
        with op.batch_alter_table('team_training_level_records', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_training_level_records_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_training_level_records_membership_id'), ['membership_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
