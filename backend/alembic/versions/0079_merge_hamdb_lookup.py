"""Join the HamDB.org lookup revision, released from main, to the Teams revisions.

No schema change.

Revision ID: 0079
Revises: 0078, 0007_hamdb_lookup
Create Date: 2027-01-01
"""
from typing import Sequence, Union


revision: str = '0079'
down_revision: Union[str, Sequence[str], None] = ('0078', '0007_hamdb_lookup')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
