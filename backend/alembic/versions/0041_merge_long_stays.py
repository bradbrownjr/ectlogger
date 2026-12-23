"""Join the long stays revision, released from main, to the Teams revisions.

No schema change.

Revision ID: 0041
Revises: 0040, 0004_long_stays
Create Date: 2026-12-23
"""
from typing import Sequence, Union


revision: str = '0041'
down_revision: Union[str, Sequence[str], None] = ('0040', '0004_long_stays')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
