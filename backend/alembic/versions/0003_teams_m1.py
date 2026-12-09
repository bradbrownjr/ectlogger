"""Teams phase M1: the team, its units, memberships and their profiles,
grants, titles, applications, change requests, the policy register, section
links, member invites, issued unit numbers, and team history.

New tables only; nothing existing changes. Every row of the policy register
is written by the app when a team is created (app/teams/policy.py), so there
is no data to move: no team exists before this revision.

Design: docs/concepts/TEAM-MANAGEMENT-NOTES.md, "M0 Exit for M1".

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0003
Revises: 0003_email_blocks
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0003_email_blocks'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create each table unless it is there already: a database built
    from the models (a test or seeded copy) has them (tests/test_alembic.py)."""
    existing = set(sa.inspect(op.get_bind()).get_table_names())

    if 'teams' not in existing:
        op.create_table('teams',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('country', sa.String(length=2), nullable=True),
        sa.Column('region', sa.String(length=100), nullable=True),
        sa.Column('programs', sa.Text(), nullable=False),
        sa.Column('discoverable', sa.Boolean(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('archived_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_teams_created_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_teams'))
        )
        with op.batch_alter_table('teams', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_teams_created_by_id'), ['created_by_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_teams_id'), ['id'], unique=False)

    if 'team_memberships' not in existing:
        op.create_table('team_memberships',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('stage', sa.String(length=20), nullable=False),
        sa.Column('stage_changed_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('historical_disposition', sa.String(length=20), nullable=True),
        sa.Column('historical_on', sa.Date(), nullable=True),
        sa.Column('unit_number', sa.Integer(), nullable=True),
        sa.Column('joined_on', sa.Date(), nullable=True),
        sa.Column('last_confirmed_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('last_confirmed_by_id', sa.Integer(), nullable=True),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_memberships_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['last_confirmed_by_id'], ['users.id'], name=op.f('fk_team_memberships_last_confirmed_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_memberships_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_team_memberships_user_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_memberships')),
        sa.UniqueConstraint('team_id', 'user_id', name='uq_team_membership_user')
        )
        with op.batch_alter_table('team_memberships', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_memberships_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_memberships_team_id'), ['team_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_memberships_user_id'), ['user_id'], unique=False)

    if 'team_policy_settings' not in existing:
        op.create_table('team_policy_settings',
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('key', sa.String(length=64), nullable=False),
        sa.Column('value', sa.Text(), nullable=False),
        sa.Column('default_value', sa.Text(), nullable=False),
        sa.Column('changed_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('changed_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['changed_by_id'], ['users.id'], name=op.f('fk_team_policy_settings_changed_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_policy_settings_team_id_teams'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_policy_settings')),
        sa.UniqueConstraint('team_id', 'key', name='uq_team_policy_setting')
        )
        with op.batch_alter_table('team_policy_settings', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_policy_settings_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_policy_settings_team_id'), ['team_id'], unique=False)

    if 'team_section_links' not in existing:
        op.create_table('team_section_links',
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('section_team_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('requested_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('requested_by_id', sa.Integer(), nullable=True),
        sa.Column('accepted_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('accepted_by_id', sa.Integer(), nullable=True),
        sa.Column('ended_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('ended_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['accepted_by_id'], ['users.id'], name=op.f('fk_team_section_links_accepted_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['ended_by_id'], ['users.id'], name=op.f('fk_team_section_links_ended_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['requested_by_id'], ['users.id'], name=op.f('fk_team_section_links_requested_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['section_team_id'], ['teams.id'], name=op.f('fk_team_section_links_section_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_section_links_team_id_teams'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_section_links'))
        )
        with op.batch_alter_table('team_section_links', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_section_links_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_section_links_section_team_id'), ['section_team_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_section_links_team_id'), ['team_id'], unique=False)

    if 'team_units' not in existing:
        op.create_table('team_units',
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('parent_id', sa.Integer(), nullable=True),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('level', sa.Integer(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('archived_at', app.types.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(['parent_id'], ['team_units.id'], name=op.f('fk_team_units_parent_id_team_units'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_units_team_id_teams'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_units'))
        )
        with op.batch_alter_table('team_units', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_units_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_units_parent_id'), ['parent_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_units_team_id'), ['team_id'], unique=False)

    if 'team_applications' not in existing:
        op.create_table('team_applications',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('answers', sa.Text(), nullable=False),
        sa.Column('data_use_accepted_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('submitted_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('decided_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('decided_by_id', sa.Integer(), nullable=True),
        sa.Column('next_step', sa.String(length=30), nullable=True),
        sa.Column('next_step_note', sa.String(length=200), nullable=True),
        sa.Column('decision_note', sa.Text(), nullable=True),
        sa.Column('membership_id', sa.Integer(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['decided_by_id'], ['users.id'], name=op.f('fk_team_applications_decided_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_applications_membership_id_team_memberships'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_applications_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_team_applications_user_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_applications'))
        )
        with op.batch_alter_table('team_applications', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_applications_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_applications_team_id'), ['team_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_applications_user_id'), ['user_id'], unique=False)

    if 'team_appointments' not in existing:
        op.create_table('team_appointments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=60), nullable=False),
        sa.Column('unit_id', sa.Integer(), nullable=True),
        sa.Column('appointed_by', sa.String(length=200), nullable=True),
        sa.Column('starts_on', sa.Date(), nullable=True),
        sa.Column('ends_on', sa.Date(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_appointments_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_appointments_membership_id_team_memberships'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['unit_id'], ['team_units.id'], name=op.f('fk_team_appointments_unit_id_team_units'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_appointments'))
        )
        with op.batch_alter_table('team_appointments', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_appointments_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_appointments_membership_id'), ['membership_id'], unique=False)

    if 'team_change_requests' not in existing:
        op.create_table('team_change_requests',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('field', sa.String(length=40), nullable=False),
        sa.Column('proposed', sa.Text(), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('requested_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('requested_by_id', sa.Integer(), nullable=True),
        sa.Column('decided_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('decided_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['decided_by_id'], ['users.id'], name=op.f('fk_team_change_requests_decided_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_change_requests_membership_id_team_memberships'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['requested_by_id'], ['users.id'], name=op.f('fk_team_change_requests_requested_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_change_requests'))
        )
        with op.batch_alter_table('team_change_requests', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_change_requests_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_change_requests_membership_id'), ['membership_id'], unique=False)

    if 'team_grants' not in existing:
        op.create_table('team_grants',
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=30), nullable=False),
        sa.Column('unit_id', sa.Integer(), nullable=True),
        sa.Column('include_descendants', sa.Boolean(), nullable=False),
        sa.Column('granted_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('granted_by_id', sa.Integer(), nullable=True),
        sa.Column('revoked_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('revoked_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['granted_by_id'], ['users.id'], name=op.f('fk_team_grants_granted_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_grants_membership_id_team_memberships'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['revoked_by_id'], ['users.id'], name=op.f('fk_team_grants_revoked_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['unit_id'], ['team_units.id'], name=op.f('fk_team_grants_unit_id_team_units'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_grants'))
        )
        with op.batch_alter_table('team_grants', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_grants_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_grants_membership_id'), ['membership_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_grants_unit_id'), ['unit_id'], unique=False)

    if 'team_history' not in existing:
        op.create_table('team_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=64), nullable=False),
        sa.Column('actor_user_id', sa.Integer(), nullable=True),
        sa.Column('actor_label', sa.String(length=255), nullable=True),
        sa.Column('subject_label', sa.String(length=255), nullable=True),
        sa.Column('details', sa.Text(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], name=op.f('fk_team_history_actor_user_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_history_membership_id_team_memberships'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_history_team_id_teams'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_history'))
        )
        with op.batch_alter_table('team_history', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_history_created_at'), ['created_at'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_history_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_history_membership_id'), ['membership_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_history_team_id'), ['team_id'], unique=False)

    if 'team_member_invites' not in existing:
        op.create_table('team_member_invites',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('sent_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('sent_by_id', sa.Integer(), nullable=True),
        sa.Column('expires_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('used_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('used_by_id', sa.Integer(), nullable=True),
        sa.Column('revoked_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('claim_status', sa.String(length=20), nullable=True),
        sa.Column('claim_decided_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('claim_decided_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['claim_decided_by_id'], ['users.id'], name=op.f('fk_team_member_invites_claim_decided_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_member_invites_membership_id_team_memberships'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['sent_by_id'], ['users.id'], name=op.f('fk_team_member_invites_sent_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['used_by_id'], ['users.id'], name=op.f('fk_team_member_invites_used_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_member_invites'))
        )
        with op.batch_alter_table('team_member_invites', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_member_invites_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_member_invites_membership_id'), ['membership_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_member_invites_token_hash'), ['token_hash'], unique=True)

    if 'team_member_profiles' not in existing:
        op.create_table('team_member_profiles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('first_name', sa.String(length=100), nullable=True),
        sa.Column('last_name', sa.String(length=100), nullable=True),
        sa.Column('callsign', sa.String(length=50), nullable=True),
        sa.Column('gmrs_callsign', sa.String(length=50), nullable=True),
        sa.Column('email_mode', sa.String(length=10), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=True),
        sa.Column('phone_cell', sa.String(length=40), nullable=True),
        sa.Column('phone_home', sa.String(length=40), nullable=True),
        sa.Column('ok_to_text', sa.Boolean(), nullable=True),
        sa.Column('ok_to_call', sa.Boolean(), nullable=True),
        sa.Column('address', sa.Text(), nullable=True),
        sa.Column('town', sa.String(length=100), nullable=True),
        sa.Column('county', sa.String(length=100), nullable=True),
        sa.Column('deployment', sa.String(length=20), nullable=False),
        sa.Column('participation', sa.Text(), nullable=False),
        sa.Column('skills', sa.Text(), nullable=True),
        sa.Column('other_memberships', sa.Text(), nullable=True),
        sa.Column('background_check', sa.String(length=10), nullable=False),
        sa.Column('background_check_on', sa.Date(), nullable=True),
        sa.Column('share_with_team', sa.Boolean(), nullable=False),
        sa.Column('share_with_section', sa.Boolean(), nullable=False),
        sa.Column('share_changed_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('share_changed_by_id', sa.Integer(), nullable=True),
        sa.Column('share_changed_reason', sa.String(length=20), nullable=True),
        sa.Column('staff_note', sa.Text(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_member_profiles_membership_id_team_memberships'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['share_changed_by_id'], ['users.id'], name=op.f('fk_team_member_profiles_share_changed_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_member_profiles_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_member_profiles'))
        )
        with op.batch_alter_table('team_member_profiles', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_member_profiles_callsign'), ['callsign'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_member_profiles_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_member_profiles_membership_id'), ['membership_id'], unique=True)

    if 'team_unit_assignments' not in existing:
        op.create_table('team_unit_assignments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('unit_id', sa.Integer(), nullable=False),
        sa.Column('is_primary', sa.Boolean(), nullable=False),
        sa.Column('starts_on', sa.Date(), nullable=True),
        sa.Column('ends_on', sa.Date(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_unit_assignments_membership_id_team_memberships'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['unit_id'], ['team_units.id'], name=op.f('fk_team_unit_assignments_unit_id_team_units'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_unit_assignments'))
        )
        with op.batch_alter_table('team_unit_assignments', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_unit_assignments_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_unit_assignments_membership_id'), ['membership_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_unit_assignments_unit_id'), ['unit_id'], unique=False)

    if 'team_unit_numbers' not in existing:
        op.create_table('team_unit_numbers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=True),
        sa.Column('issued_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('issued_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['issued_by_id'], ['users.id'], name=op.f('fk_team_unit_numbers_issued_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_unit_numbers_membership_id_team_memberships'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_unit_numbers_team_id_teams'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_unit_numbers')),
        sa.UniqueConstraint('team_id', 'number', name='uq_team_unit_number')
        )
        with op.batch_alter_table('team_unit_numbers', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_unit_numbers_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_unit_numbers_membership_id'), ['membership_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_unit_numbers_team_id'), ['team_id'], unique=False)


def downgrade() -> None:
    """Not supported: restore the backup taken before the upgrade (the
    deploy scripts take one)."""
    raise NotImplementedError("Restore the backup taken before upgrading.")
