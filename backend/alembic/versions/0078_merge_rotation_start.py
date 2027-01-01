"""Join the rotation start revision, released from main, to the Teams revisions.

No schema change.

Revision ID: 0078
Revises: 0077, 0006_rotation_start
Create Date: 2027-01-01
"""
from typing import Sequence, Union


revision: str = '0078'
down_revision: Union[str, Sequence[str], None] = ('0077', '0006_rotation_start')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
