"""Join the swap revision, released from main, to the Teams revisions.

No schema change.

Revision ID: 0077
Revises: 0076, 0005_swap_shifts
Create Date: 2027-01-01
"""
from typing import Sequence, Union


revision: str = '0077'
down_revision: Union[str, Sequence[str], None] = ('0076', '0005_swap_shifts')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
