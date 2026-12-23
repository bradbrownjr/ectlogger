"""team radio plans

Revision ID: 0038
Revises: 0036
Create Date: 2026-12-23 04:48:11.993658

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0038'
down_revision: Union[str, Sequence[str], None] = '0036'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models can already have all of this.
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "team_radio_plans" not in existing:
        op.create_table('team_radio_plans',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('created_by_id', sa.Integer(), nullable=True),
            sa.Column('archived_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('archived_by_id', sa.Integer(), nullable=True),
            sa.Column('version', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['archived_by_id'], ['users.id'], name=op.f('fk_team_radio_plans_archived_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_radio_plans_created_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_radio_plans_team_id_teams'), ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_radio_plans'))
        )
        op.create_index('ix_team_radio_plans_team_id', 'team_radio_plans', ['team_id'], unique=False)

    if "team_radio_plan_versions" not in existing:
        op.create_table('team_radio_plan_versions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('plan_id', sa.Integer(), nullable=False),
            sa.Column('number', sa.Integer(), nullable=False),
            sa.Column('state', sa.String(length=10), nullable=False),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('purpose', sa.Text(), nullable=True),
            sa.Column('start_when', sa.Text(), nullable=True),
            sa.Column('windows', sa.JSON(), nullable=False),
            sa.Column('if_unheard', sa.Text(), nullable=True),
            sa.Column('switch_authority', sa.Text(), nullable=True),
            sa.Column('timezone', sa.String(length=64), nullable=True),
            sa.Column('approved_by', sa.String(length=200), nullable=True),
            sa.Column('adopted_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('adopted_by_id', sa.Integer(), nullable=True),
            sa.Column('adopted_by_label', sa.String(length=255), nullable=True),
            sa.Column('updated_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('updated_by_id', sa.Integer(), nullable=True),
            sa.Column('version', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['adopted_by_id'], ['users.id'], name=op.f('fk_team_radio_plan_versions_adopted_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['plan_id'], ['team_radio_plans.id'], name=op.f('fk_team_radio_plan_versions_plan_id_team_radio_plans'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_radio_plan_versions_updated_by_id_users'), ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_radio_plan_versions')),
            sa.UniqueConstraint('plan_id', 'number', name='uq_team_radio_plan_version')
        )
        op.create_index('ix_team_radio_plan_versions_plan_id', 'team_radio_plan_versions', ['plan_id'], unique=False)
        # One draft and one adopted version for a plan (app/models.py TeamRadioPlanVersion).
        if op.get_bind().dialect.name in ("sqlite", "postgresql"):
            for state in ('draft', 'adopted'):
                op.create_index(f'uq_team_radio_plan_{state}', 'team_radio_plan_versions', ['plan_id'], unique=True,
                                sqlite_where=sa.text(f"state = '{state}'"),
                                postgresql_where=sa.text(f"state = '{state}'"))

    if "team_radio_plan_entries" not in existing:
        op.create_table('team_radio_plan_entries',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('position', sa.Integer(), nullable=False),
            sa.Column('role', sa.String(length=16), nullable=False),
            sa.Column('kind', sa.String(length=10), nullable=False),
            sa.Column('frequency_id', sa.Integer(), nullable=True),
            sa.Column('channel', sa.JSON(), nullable=True),
            sa.Column('detail', sa.Text(), nullable=True),
            sa.Column('depends_on', sa.JSON(), nullable=False),
            sa.Column('switch_when', sa.String(length=300), nullable=True),
            sa.Column('tested_on', sa.Date(), nullable=True),
            sa.Column('test_result', sa.String(length=200), nullable=True),
            sa.ForeignKeyConstraint(['frequency_id'], ['frequencies.id'], name=op.f('fk_team_radio_plan_entries_frequency_id_frequencies'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['version_id'], ['team_radio_plan_versions.id'], name=op.f('fk_team_radio_plan_entries_version_id_team_radio_plan_versions'), ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_radio_plan_entries'))
        )
        op.create_index('ix_team_radio_plan_entries_frequency_id', 'team_radio_plan_entries', ['frequency_id'], unique=False)
        op.create_index('ix_team_radio_plan_entries_version_id', 'team_radio_plan_entries', ['version_id'], unique=False)


def downgrade() -> None:
    op.drop_table('team_radio_plan_entries')
    op.drop_table('team_radio_plan_versions')
    op.drop_table('team_radio_plans')
