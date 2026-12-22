"""team roster templates: a served agency's sign-in sheet layout

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-22 19:04:36.449667

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0031'
down_revision: Union[str, Sequence[str], None] = '0030'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the current models can already have this table.
    if "team_roster_templates" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table('team_roster_templates',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('agency_id', sa.Integer(), nullable=True),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('labels', sa.JSON(), nullable=False),
        sa.Column('footer_text', sa.Text(), nullable=True),
        sa.Column('source', sa.String(length=500), nullable=True),
        sa.Column('revision_date', sa.Date(), nullable=True),
        sa.Column('published_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('published_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['agency_id'], ['team_served_agencies.id'], name=op.f('fk_team_roster_templates_agency_id_team_served_agencies'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['published_by_id'], ['users.id'], name=op.f('fk_team_roster_templates_published_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_roster_templates_team_id_teams'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_roster_templates'))
    )
    op.create_index('ix_team_roster_templates_team_id', 'team_roster_templates', ['team_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_team_roster_templates_team_id', table_name='team_roster_templates')
    op.drop_table('team_roster_templates')
