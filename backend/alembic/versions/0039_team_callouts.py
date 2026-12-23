"""team callouts

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-23 05:56:43.578968

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0039'
down_revision: Union[str, Sequence[str], None] = '0038'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models can already have all of this.
    inspector = sa.inspect(op.get_bind())
    existing = set(inspector.get_table_names())

    # ---------- Who may activate the team, on the agency record ----------
    for table, column in (
        ('team_agency_contacts', sa.Column('may_activate', sa.Boolean(), server_default='0', nullable=False)),
        ('team_served_agencies', sa.Column('activation_by', sa.String(length=300), nullable=True)),
        ('team_served_agencies', sa.Column('mission_scope', sa.String(length=1000), nullable=True)),
        ('team_served_agencies', sa.Column('reporting_chain', sa.String(length=500), nullable=True)),
    ):
        if column.name not in {found["name"] for found in inspector.get_columns(table)}:
            op.add_column(table, column)

    # ---------- Tables ----------
    if "team_agency_acceptors" not in existing:
        op.create_table('team_agency_acceptors',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('agency_id', sa.Integer(), nullable=False),
            sa.Column('membership_id', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['agency_id'], ['team_served_agencies.id'], name=op.f('fk_team_agency_acceptors_agency_id_team_served_agencies'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_agency_acceptors_membership_id_team_memberships'), ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_agency_acceptors')),
            sa.UniqueConstraint('agency_id', 'membership_id', name='uq_team_agency_acceptor')
        )
        op.create_index('ix_team_agency_acceptors_membership_id', 'team_agency_acceptors', ['membership_id'], unique=False)

    if "team_callouts" not in existing:
        op.create_table('team_callouts',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('exercise', sa.Boolean(), nullable=False),
            sa.Column('opened_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('opened_by_id', sa.Integer(), nullable=True),
            sa.Column('opened_by_label', sa.String(length=255), nullable=True),
            sa.Column('closed_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('board_id', sa.Integer(), nullable=True),
            sa.Column('net_id', sa.Integer(), nullable=True),
            sa.Column('version', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['board_id'], ['team_tag_boards.id'], name=op.f('fk_team_callouts_board_id_team_tag_boards'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['net_id'], ['nets.id'], name=op.f('fk_team_callouts_net_id_nets'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['opened_by_id'], ['users.id'], name=op.f('fk_team_callouts_opened_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_callouts_team_id_teams'), ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_callouts'))
        )
        op.create_index('ix_team_callouts_board_id', 'team_callouts', ['board_id'], unique=False)
        op.create_index('ix_team_callouts_net_id', 'team_callouts', ['net_id'], unique=False)
        op.create_index('ix_team_callouts_team_id', 'team_callouts', ['team_id'], unique=False)

    if "team_callout_answers" not in existing:
        op.create_table('team_callout_answers',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('callout_id', sa.Integer(), nullable=False),
            sa.Column('membership_id', sa.Integer(), nullable=False),
            sa.Column('revision_number', sa.Integer(), nullable=False),
            sa.Column('answer', sa.String(length=20), nullable=False),
            sa.Column('available_from', app.types.UTCDateTime(), nullable=True),
            sa.Column('available_until', app.types.UTCDateTime(), nullable=True),
            sa.Column('note', sa.Text(), nullable=True),
            sa.Column('channel', sa.String(length=10), nullable=False),
            sa.Column('at', app.types.UTCDateTime(), nullable=False),
            sa.Column('recorded_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('recorded_by_id', sa.Integer(), nullable=True),
            sa.Column('recorded_by_label', sa.String(length=255), nullable=True),
            sa.ForeignKeyConstraint(['callout_id'], ['team_callouts.id'], name=op.f('fk_team_callout_answers_callout_id_team_callouts'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_callout_answers_membership_id_team_memberships'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], name=op.f('fk_team_callout_answers_recorded_by_id_users'), ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_callout_answers'))
        )
        op.create_index('ix_team_callout_answers_callout_id', 'team_callout_answers', ['callout_id'], unique=False)
        op.create_index('ix_team_callout_answers_membership_id', 'team_callout_answers', ['membership_id'], unique=False)

    if "team_callout_attempts" not in existing:
        op.create_table('team_callout_attempts',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('callout_id', sa.Integer(), nullable=False),
            sa.Column('membership_id', sa.Integer(), nullable=False),
            sa.Column('channel', sa.String(length=10), nullable=False),
            sa.Column('reached', sa.Boolean(), nullable=False),
            sa.Column('at', app.types.UTCDateTime(), nullable=False),
            sa.Column('note', sa.Text(), nullable=True),
            sa.Column('recorded_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('recorded_by_id', sa.Integer(), nullable=True),
            sa.Column('recorded_by_label', sa.String(length=255), nullable=True),
            sa.ForeignKeyConstraint(['callout_id'], ['team_callouts.id'], name=op.f('fk_team_callout_attempts_callout_id_team_callouts'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_callout_attempts_membership_id_team_memberships'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], name=op.f('fk_team_callout_attempts_recorded_by_id_users'), ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_callout_attempts'))
        )
        op.create_index('ix_team_callout_attempts_callout_id', 'team_callout_attempts', ['callout_id'], unique=False)
        op.create_index('ix_team_callout_attempts_membership_id', 'team_callout_attempts', ['membership_id'], unique=False)

    if "team_callout_revisions" not in existing:
        op.create_table('team_callout_revisions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('callout_id', sa.Integer(), nullable=False),
            sa.Column('number', sa.Integer(), nullable=False),
            sa.Column('title', sa.String(length=200), nullable=False),
            sa.Column('stage', sa.String(length=20), nullable=False),
            sa.Column('program', sa.String(length=20), nullable=True),
            sa.Column('asks_again', sa.Boolean(), nullable=False),
            sa.Column('audience_kind', sa.String(length=10), nullable=False),
            sa.Column('audience_units', sa.JSON(), nullable=False),
            sa.Column('instructions', sa.Text(), nullable=False),
            sa.Column('answer_by', app.types.UTCDateTime(), nullable=True),
            sa.Column('valid_until', app.types.UTCDateTime(), nullable=True),
            sa.Column('next_update_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('radio_plan_version_id', sa.Integer(), nullable=True),
            sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('created_by_id', sa.Integer(), nullable=True),
            sa.Column('created_by_label', sa.String(length=255), nullable=True),
            sa.ForeignKeyConstraint(['callout_id'], ['team_callouts.id'], name=op.f('fk_team_callout_revisions_callout_id_team_callouts'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_callout_revisions_created_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['radio_plan_version_id'], ['team_radio_plan_versions.id'], name='fk_team_callout_revisions_radio_plan', ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_callout_revisions')),
            sa.UniqueConstraint('callout_id', 'number', name='uq_team_callout_revision')
        )

    if "team_service_requests" not in existing:
        op.create_table('team_service_requests',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('callout_id', sa.Integer(), nullable=True),
            sa.Column('board_id', sa.Integer(), nullable=True),
            sa.Column('agency_id', sa.Integer(), nullable=True),
            sa.Column('requested_by', sa.String(length=200), nullable=True),
            sa.Column('requested_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('method', sa.String(length=10), nullable=True),
            sa.Column('authorized_by', sa.String(length=200), nullable=True),
            sa.Column('authorized_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('incident_number', sa.String(length=100), nullable=True),
            sa.Column('limits', sa.Text(), nullable=True),
            sa.Column('recorded_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('recorded_by_id', sa.Integer(), nullable=True),
            sa.Column('recorded_by_label', sa.String(length=255), nullable=True),
            sa.Column('version', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['agency_id'], ['team_served_agencies.id'], name=op.f('fk_team_service_requests_agency_id_team_served_agencies'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['board_id'], ['team_tag_boards.id'], name=op.f('fk_team_service_requests_board_id_team_tag_boards'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['callout_id'], ['team_callouts.id'], name=op.f('fk_team_service_requests_callout_id_team_callouts'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], name=op.f('fk_team_service_requests_recorded_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_service_requests_team_id_teams'), ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_service_requests')),
            sa.UniqueConstraint('board_id', name='uq_team_service_request_board'),
            sa.UniqueConstraint('callout_id', name='uq_team_service_request_callout')
        )
        op.create_index('ix_team_service_requests_team_id', 'team_service_requests', ['team_id'], unique=False)

    if "team_callout_recipients" not in existing:
        op.create_table('team_callout_recipients',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('revision_id', sa.Integer(), nullable=False),
            sa.Column('membership_id', sa.Integer(), nullable=False),
            sa.Column('added_at', app.types.UTCDateTime(), nullable=True),
            sa.Column('added_by_id', sa.Integer(), nullable=True),
            sa.Column('added_by_label', sa.String(length=255), nullable=True),
            sa.ForeignKeyConstraint(['added_by_id'], ['users.id'], name=op.f('fk_team_callout_recipients_added_by_id_users'), ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_callout_recipients_membership_id_team_memberships'), ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['revision_id'], ['team_callout_revisions.id'], name=op.f('fk_team_callout_recipients_revision_id_team_callout_revisions'), ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_team_callout_recipients')),
            sa.UniqueConstraint('revision_id', 'membership_id', name='uq_team_callout_recipient')
        )
        op.create_index('ix_team_callout_recipients_membership_id', 'team_callout_recipients', ['membership_id'], unique=False)


def downgrade() -> None:
    op.drop_table('team_callout_recipients')
    op.drop_table('team_service_requests')
    op.drop_table('team_callout_revisions')
    op.drop_table('team_callout_attempts')
    op.drop_table('team_callout_answers')
    op.drop_table('team_callouts')
    op.drop_table('team_agency_acceptors')
    for name in ('reporting_chain', 'mission_scope', 'activation_by'):
        op.drop_column('team_served_agencies', name)
    op.drop_column('team_agency_contacts', 'may_activate')
