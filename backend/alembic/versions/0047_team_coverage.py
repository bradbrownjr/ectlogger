"""team coverage: a net's site matched to a team location, the radio a station
used, setting up a radio at a location, and results typed in by hand

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-24 04:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


revision: str = '0047'
down_revision: Union[str, Sequence[str], None] = '0046'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = (
    ('check_ins', 'radio_placement', sa.String(length=20)),
    ('check_ins', 'radio_model', sa.String(length=100)),
    ('team_locations', 'backup_power', sa.String(length=20)),
    ('team_locations', 'radio_position', sa.Text()),
    ('team_locations', 'antenna_options', sa.Text()),
    ('team_locations', 'installed_radio', sa.Text()),
)


def upgrade() -> None:
    bind = op.get_bind()
    # A database built from the current models already has all of this.
    if 'team_coverage_results' in sa.inspect(bind).get_table_names():
        return
    for table, name, kind in COLUMNS:
        op.add_column(table, sa.Column(name, kind, nullable=True))
    if bind.dialect.name == 'sqlite':
        # As 0021: SQLite adds a nullable reference inline without rebuilding the table.
        op.execute("ALTER TABLE coverage_sites ADD COLUMN team_location_id INTEGER "
                   "REFERENCES team_locations(id) ON DELETE SET NULL")
    else:
        op.add_column('coverage_sites', sa.Column(
            'team_location_id', sa.Integer(), sa.ForeignKey('team_locations.id', ondelete='SET NULL'), nullable=True))
    op.create_index(op.f('ix_coverage_sites_team_location_id'), 'coverage_sites', ['team_location_id'], unique=False)

    op.create_table('team_coverage_results',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('from_location_id', sa.Integer(), nullable=False),
    sa.Column('to_location_id', sa.Integer(), nullable=True),
    sa.Column('to_text', sa.String(length=100), nullable=True),
    sa.Column('channel', sa.String(length=100), nullable=True),
    sa.Column('result', sa.String(length=20), nullable=False),
    sa.Column('tested_on', sa.Date(), nullable=False),
    sa.Column('source', sa.String(length=200), nullable=True),
    sa.Column('radio_placement', sa.String(length=20), nullable=True),
    sa.Column('radio_model', sa.String(length=100), nullable=True),
    sa.Column('power', sa.String(length=100), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('entered_by_id', sa.Integer(), nullable=True),
    sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['entered_by_id'], ['users.id'], name=op.f('fk_team_coverage_results_entered_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['from_location_id'], ['team_locations.id'], name=op.f('fk_team_coverage_results_from_location_id_team_locations'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_coverage_results_team_id_teams'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['to_location_id'], ['team_locations.id'], name=op.f('fk_team_coverage_results_to_location_id_team_locations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_team_coverage_results'))
    )
    for name in ('team_id', 'from_location_id', 'to_location_id'):
        op.create_index(op.f(f'ix_team_coverage_results_{name}'), 'team_coverage_results', [name], unique=False)


def downgrade() -> None:
    op.drop_table('team_coverage_results')
    # SQLite can't drop a column that carries a reference, so the table is rebuilt.
    with op.batch_alter_table('coverage_sites', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_coverage_sites_team_location_id'))
        batch_op.drop_column('team_location_id')
    for table, name, _ in reversed(COLUMNS):
        op.drop_column(table, name)
