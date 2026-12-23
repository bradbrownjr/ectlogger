"""The directory setting becomes the tablet's name search setting.

Teammates always see their team's directory, so "Members see the team
directory" is gone. Its other effect, whether a sign-in tablet finds people by
name, stays as its own setting and keeps each team's choice.

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-23
"""
from typing import Sequence, Union

from alembic import op


revision: str = '0042'
down_revision: Union[str, Sequence[str], None] = '0041'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE team_policy_settings SET key = 'tag_board.tablet_search' "
               "WHERE key = 'roster_visible_to_members'")


def downgrade() -> None:
    op.execute("UPDATE team_policy_settings SET key = 'roster_visible_to_members' "
               "WHERE key = 'tag_board.tablet_search'")
