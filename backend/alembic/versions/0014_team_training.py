"""Teams training: team_training_courses (a team's own courses),
team_training_requirements (the courses a team adopted, from a starting
point or by hand) and team_training_records (the courses each member
completed). Design: docs/concepts/TEAM-MANAGEMENT-NOTES.md 5.9 and 5.16;
the built-in catalog is code (app/teams/training_catalog.py).

New tables only; nothing existing changes. The team settings training.start
and training.task_book_edition are policy register keys (app/teams/policy.py)
that read their default (null, not chosen) until a team chooses, like the
retention keys, so this revision adds no setting rows. Named 0014 after
0013; another branch with its own 0014 renumbers whichever merges second
(down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-15
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0014'
down_revision: Union[str, Sequence[str], None] = '0013'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _who(table):
    """created_by, updated_by: users.id, set null when the account goes."""
    return [
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f(f'fk_{table}_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f(f'fk_{table}_updated_by_id_users'), ondelete='SET NULL'),
    ]


def upgrade() -> None:
    """Create each table unless it is there already: a database built from
    the models (a test or seeded copy) has them (tests/test_alembic.py)."""
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if 'team_training_courses' not in existing:
        op.create_table('team_training_courses',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('description', sa.String(length=300), nullable=True),
        sa.Column('url', sa.String(length=500), nullable=True),
        sa.Column('renewal_months', sa.Integer(), nullable=True),
        sa.Column('archived_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('archived_by_id', sa.Integer(), nullable=True),
        *_who('team_training_courses'),
        sa.ForeignKeyConstraint(['archived_by_id'], ['users.id'], name=op.f('fk_team_training_courses_archived_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_training_courses_team_id_teams'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_training_courses'))
        )
        with op.batch_alter_table('team_training_courses', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_training_courses_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_training_courses_team_id'), ['team_id'], unique=False)

    if 'team_training_requirements' not in existing:
        op.create_table('team_training_requirements',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('course_key', sa.String(length=40), nullable=True),
        sa.Column('course_id', sa.Integer(), nullable=True),
        sa.Column('level', sa.String(length=40), nullable=True),
        sa.Column('level_order', sa.Integer(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('source_designation', sa.String(length=1), nullable=True),
        sa.Column('required', sa.Boolean(), nullable=False),
        *_who('team_training_requirements'),
        sa.ForeignKeyConstraint(['course_id'], ['team_training_courses.id'], name=op.f('fk_team_training_requirements_course_id_team_training_courses'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_training_requirements_team_id_teams'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_training_requirements'))
        )
        with op.batch_alter_table('team_training_requirements', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_training_requirements_course_id'), ['course_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_training_requirements_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_training_requirements_team_id'), ['team_id'], unique=False)

    if 'team_training_records' not in existing:
        op.create_table('team_training_records',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('course_key', sa.String(length=40), nullable=True),
        sa.Column('course_id', sa.Integer(), nullable=True),
        sa.Column('completed_on', sa.Date(), nullable=True),
        # certificate_number and note are encrypted at rest (app/encrypted_types.py), stored as text.
        sa.Column('certificate_number', sa.Text(), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('checked_by_id', sa.Integer(), nullable=True),
        sa.Column('checked_at', app.types.UTCDateTime(), nullable=True),
        *_who('team_training_records'),
        sa.ForeignKeyConstraint(['checked_by_id'], ['users.id'], name=op.f('fk_team_training_records_checked_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['course_id'], ['team_training_courses.id'], name=op.f('fk_team_training_records_course_id_team_training_courses'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_training_records_membership_id_team_memberships'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_training_records'))
        )
        with op.batch_alter_table('team_training_records', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_training_records_course_id'), ['course_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_training_records_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_training_records_membership_id'), ['membership_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
