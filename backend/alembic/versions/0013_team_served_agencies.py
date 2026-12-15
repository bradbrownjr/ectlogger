"""Teams served agencies: team_served_agencies (the agencies a team works
for, with the agreement and its review date) and team_agency_contacts (the
people at each one). Design: docs/concepts/TEAM-ACTIVATION-CALLOUTS.md 5.14
and TEAM-ROSTER-DATA-POINTS.md "Agreements with served agencies".

New tables only; nothing existing changes. Named 0013 after 0012; another
branch with its own 0013 renumbers whichever merges second (down_revision
only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-15
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0013'
down_revision: Union[str, Sequence[str], None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create each table unless it is there already: a database built from
    the models (a test or seeded copy) has them (tests/test_alembic.py)."""
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if 'team_served_agencies' not in existing:
        op.create_table('team_served_agencies',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('kind', sa.String(length=30), nullable=False),
        sa.Column('agreement', sa.String(length=200), nullable=True),
        sa.Column('agreement_review_on', sa.Date(), nullable=True),
        sa.Column('notes', sa.String(length=1000), nullable=True),
        sa.Column('archived_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('archived_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['archived_by_id'], ['users.id'], name=op.f('fk_team_served_agencies_archived_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_served_agencies_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_served_agencies_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_served_agencies_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_served_agencies'))
        )
        with op.batch_alter_table('team_served_agencies', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_served_agencies_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_served_agencies_team_id'), ['team_id'], unique=False)

    if 'team_agency_contacts' not in existing:
        op.create_table('team_agency_contacts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('agency_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('title', sa.String(length=100), nullable=True),
        sa.Column('contact_role', sa.String(length=20), nullable=True),
        # phone, phone_alt, email and notes are encrypted at rest (app/encrypted_types.py), stored as text.
        sa.Column('phone', sa.Text(), nullable=True),
        sa.Column('phone_alt', sa.Text(), nullable=True),
        sa.Column('email', sa.Text(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['agency_id'], ['team_served_agencies.id'], name=op.f('fk_team_agency_contacts_agency_id_team_served_agencies'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_agency_contacts_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_agency_contacts_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_agency_contacts'))
        )
        with op.batch_alter_table('team_agency_contacts', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_agency_contacts_agency_id'), ['agency_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_agency_contacts_id'), ['id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
