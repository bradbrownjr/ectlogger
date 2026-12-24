"""section calendar

Revision ID: 0055_section_calendar
Revises: 0054
Create Date: 2026-12-24 18:31:10.764464

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types  # noqa: F401  (autogenerate writes app.types.UTCDateTime())


# revision identifiers, used by Alembic.
revision: str = '0055_section_calendar'
down_revision: Union[str, Sequence[str], None] = '0054'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    schema = sa.inspect(op.get_bind())
    if not schema.has_table('team_calendar_feeds'):
        op.create_table(
            'team_calendar_feeds',
            sa.Column('team_id', sa.Integer(), nullable=False),
            sa.Column('token_hash', sa.String(length=64), nullable=False),
            sa.Column('token_encrypted', sa.Text(), nullable=False),
            sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
            sa.Column('last_fetched_at', app.types.UTCDateTime(), nullable=True),
            sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('team_id'),
        )
        op.create_index('ix_team_calendar_feeds_token_hash', 'team_calendar_feeds', ['token_hash'], unique=True)
    for table in ('team_activity_series', 'team_planned_activities'):
        if 'on_section_calendar' not in {column['name'] for column in schema.get_columns(table)}:
            op.add_column(table, sa.Column('on_section_calendar', sa.Boolean(), server_default='0', nullable=False))


def downgrade() -> None:
    for table in ('team_planned_activities', 'team_activity_series'):
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column('on_section_calendar')
    op.drop_table('team_calendar_feeds')
