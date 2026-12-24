"""emails about planned activities, and the switch that turns them off

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-24 04:20:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


revision: str = '0048'
down_revision: Union[str, Sequence[str], None] = '0047'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PLANNED = (('reminded_at', app.types.UTCDateTime()), ('notice', sa.String(length=12)),
           ('notice_at', app.types.UTCDateTime()), ('moved_from', app.types.UTCDateTime()))


def upgrade() -> None:
    # A database built from the current models already has all of this.
    inspector = sa.inspect(op.get_bind())
    if 'notify_team_activities' not in {c['name'] for c in inspector.get_columns('users')}:
        op.add_column('users', sa.Column('notify_team_activities', sa.Boolean(), nullable=False, server_default='1'))
    have = {c['name'] for c in inspector.get_columns('team_planned_activities')}
    for name, kind in PLANNED:
        if name not in have:
            op.add_column('team_planned_activities', sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    for name, _ in reversed(PLANNED):
        op.drop_column('team_planned_activities', name)
    op.drop_column('users', 'notify_team_activities')
