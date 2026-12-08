"""Add email_blocks: addresses whose mail server refused our email outright.

A new table only; no existing table or row changes, and a database that
already has the table is left alone. See app/email/blocks.py
for what counts as a refusal.

Revision ID: 0003_email_blocks
Revises: 0002
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0003_email_blocks'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built from the models (create_all, then stamped) already
    # has it; every revision checks first (tests/test_alembic.py).
    if "email_blocks" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        'email_blocks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('smtp_code', sa.Integer(), nullable=False),
        sa.Column('smtp_reply', sa.String(length=500), nullable=False),
        sa.Column('blocked_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('skipped_count', sa.Integer(), nullable=False),
        sa.Column('last_skipped_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_email_blocks')),
    )
    with op.batch_alter_table('email_blocks', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_email_blocks_email'), ['email'], unique=True)
        batch_op.create_index(batch_op.f('ix_email_blocks_id'), ['id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('email_blocks', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_email_blocks_id'))
        batch_op.drop_index(batch_op.f('ix_email_blocks_email'))
    op.drop_table('email_blocks')
