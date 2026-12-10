"""Teams issued items: team_issued_items, one row per thing a team issued
to a member (ID badge, uniform shirt, vest, helmet, door access, team kit,
other), with its size or number, the dates issued and returned, and a staff
note. Design: docs/concepts/TEAM-ROSTER-DATA-POINTS.md sections 2 to 4.

A new table only; nothing existing changes. Named 0012 after 0011; another
branch with its own 0012 renumbers whichever merges second (down_revision
only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0012'
down_revision: Union[str, Sequence[str], None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the table unless it is there already: a database built from
    the models (a test or seeded copy) has it (tests/test_alembic.py)."""
    if 'team_issued_items' in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table('team_issued_items',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('membership_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=True),
    sa.Column('size', sa.String(length=20), nullable=True),
    # number and note are encrypted at rest (app/encrypted_types.py), stored as text.
    sa.Column('number', sa.Text(), nullable=True),
    sa.Column('issued_on', sa.Date(), nullable=True),
    sa.Column('returned_on', sa.Date(), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
    sa.Column('created_by_id', sa.Integer(), nullable=True),
    sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
    sa.Column('updated_by_id', sa.Integer(), nullable=True),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_issued_items_created_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_issued_items_membership_id_team_memberships'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_issued_items_updated_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_team_issued_items'))
    )
    with op.batch_alter_table('team_issued_items', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_team_issued_items_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_team_issued_items_membership_id'), ['membership_id'], unique=False)


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
