"""monthly reports: the header the team types once, what was changed on a
month, and each submitted month's snapshot

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-23 00:16:18.830502

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0035'
down_revision: Union[str, Sequence[str], None] = '0034'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models can already have all of this.
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "team_report_headers" not in existing:
        op.create_table('team_report_headers',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('section', sa.String(length=200), nullable=True),
            sa.Column('jurisdiction', sa.String(length=200), nullable=True),
            sa.Column('ec_name', sa.String(length=200), nullable=True),
            sa.Column('updated_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('updated_by_id', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_report_headers_team_id_teams'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_report_headers_updated_by_id_users'), ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_report_headers')),
            sa.UniqueConstraint('team_id')
        )

    if "team_monthly_reports" not in existing:
        op.create_table('team_monthly_reports',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('month', sa.String(length=7), nullable=False),
            sa.Column('edits', sa.JSON(), nullable=False),
            sa.Column('updated_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('updated_by_id', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_monthly_reports_team_id_teams'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_monthly_reports_updated_by_id_users'), ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_monthly_reports')),
            sa.UniqueConstraint('team_id', 'month', name='uq_team_monthly_report')
        )

    if "team_monthly_submissions" not in existing:
        op.create_table('team_monthly_submissions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('month', sa.String(length=7), nullable=False),
            sa.Column('submitted_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('submitted_by_id', sa.Integer(), nullable=True),
            sa.Column('submitted_by_label', sa.String(length=255), nullable=True),
            sa.Column('mapping_version', sa.String(length=60), nullable=False),
            sa.Column('snapshot', sa.JSON(), nullable=False),
            sa.Column('reopened_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('reopened_by_id', sa.Integer(), nullable=True),
            sa.Column('reopened_by_label', sa.String(length=255), nullable=True),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_monthly_submissions_team_id_teams'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['submitted_by_id'], ['users.id'], name=op.f('fk_team_monthly_submissions_submitted_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['reopened_by_id'], ['users.id'], name=op.f('fk_team_monthly_submissions_reopened_by_id_users'), ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_monthly_submissions'))
        )
        op.create_index('ix_team_monthly_submissions_team_id', 'team_monthly_submissions', ['team_id'], unique=False)
        # One standing submission for a month (app/models.py TeamMonthlySubmission).
        if op.get_bind().dialect.name in ("sqlite", "postgresql"):
            op.create_index('uq_team_monthly_submission', 'team_monthly_submissions', ['team_id', 'month'],
                            unique=True, sqlite_where=sa.text('reopened_at IS NULL'),
                            postgresql_where=sa.text('reopened_at IS NULL'))


def downgrade() -> None:
    op.drop_table('team_monthly_submissions')
    op.drop_table('team_monthly_reports')
    op.drop_table('team_report_headers')
