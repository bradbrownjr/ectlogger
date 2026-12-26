"""Teams equipment custody: team_asset_custody_events, the append-only
history of checkout, transfer, return, repair, missing and found
(docs/concepts/TEAM-ASSETS-CUSTODY.md 5.13, roadmap M3A-1).

Each existing item gets one `initial` row from its register fields, marked
from_register ("from the register before custody history"), never a
made-up checkout. The reading is a frozen copy of
app/teams/custody.py::register_reading (tests/test_teams_custody.py checks
they agree):

    status missing or out_for_repair  that, expected back in its kit if any
    in a kit                          in_kit
    a holder                          member, since the "seen with them" day
    otherwise                         location: its usual place, or none

team_assets' holder, kit and status columns become the cache of the newest
row (app/teams/custody.py). An item recorded both missing (or out for
repair) and in a kit or with a holder contradicts that, so for those rows
only the kit and holder are cleared after being copied into the initial
row (the kit as where it is expected back, the holder as last confirmed).
Every other row keeps its columns as they are. An item that already has a
custody row (a database built from the models) is skipped. The initial row's
place and note are written encrypted (EncryptedText), as the model stores them.

Named 0023 with down_revision 0021: another branch adds 0022; the one that
merges second is rechained there (down_revision only).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-16
"""
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types
from app.encrypted_types import EncryptedText

# app/models.py TEAM_PROFILE_PURPOSE; never changed once data is stored under it.
TEAM_PROFILE_PURPOSE = "ectlogger-teams-profile-v1"


# revision identifiers, used by Alembic.
revision: str = '0023'
down_revision: Union[str, Sequence[str], None] = '0022'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def register_reading(status, parent_id, held_by, usual_location_id, usual_location):
    """Frozen copy of app/teams/custody.py::register_reading:
    (kind, membership_id, location_id, place, kit_id)."""
    if status in ("missing", "out_for_repair"):
        return status, None, None, None, parent_id
    if parent_id is not None:
        return "in_kit", None, None, None, parent_id
    if held_by is not None:
        return "member", held_by, None, None, None
    return "location", None, usual_location_id, usual_location, None


def upgrade() -> None:
    """Add the table unless it is there already: a database built from the
    models (a test or seeded copy) has it (tests/test_alembic.py)."""
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    if 'team_asset_custody_events' not in existing:
        op.create_table('team_asset_custody_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('asset_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('corrects_event_id', sa.Integer(), nullable=True),
        sa.Column('from_kind', sa.String(length=20), nullable=True),
        sa.Column('from_membership_id', sa.Integer(), nullable=True),
        sa.Column('from_location_id', sa.Integer(), nullable=True),
        # from_place, to_place and note are encrypted at rest (app/encrypted_types.py), stored as text.
        sa.Column('from_place', sa.Text(), nullable=True),
        sa.Column('from_kit_id', sa.Integer(), nullable=True),
        sa.Column('from_since', app.types.UTCDateTime(), nullable=True),
        sa.Column('to_kind', sa.String(length=20), nullable=True),
        sa.Column('to_membership_id', sa.Integer(), nullable=True),
        sa.Column('to_location_id', sa.Integer(), nullable=True),
        sa.Column('to_place', sa.Text(), nullable=True),
        sa.Column('to_kit_id', sa.Integer(), nullable=True),
        sa.Column('expected_return_on', sa.Date(), nullable=True),
        sa.Column('happened_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('recorded_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('recorded_by_id', sa.Integer(), nullable=True),
        sa.Column('purpose', sa.String(length=200), nullable=True),
        sa.Column('due_on', sa.Date(), nullable=True),
        sa.Column('ongoing', sa.Boolean(), nullable=False),
        sa.Column('review_on', sa.Date(), nullable=True),
        sa.Column('acknowledgment', sa.String(length=20), nullable=True),
        sa.Column('acknowledged_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('acknowledged_by_id', sa.Integer(), nullable=True),
        sa.Column('condition', sa.String(length=20), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('manifest', sa.Text(), nullable=True),
        sa.Column('from_register', sa.Boolean(), nullable=False),
        sa.Column('request_id', sa.String(length=64), nullable=True),
        sa.ForeignKeyConstraint(['acknowledged_by_id'], ['users.id'], name=op.f('fk_team_asset_custody_events_acknowledged_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['asset_id'], ['team_assets.id'], name=op.f('fk_team_asset_custody_events_asset_id_team_assets'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['corrects_event_id'], ['team_asset_custody_events.id'], name=op.f('fk_team_asset_custody_events_corrects_event_id_team_asset_custody_events'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['from_kit_id'], ['team_assets.id'], name=op.f('fk_team_asset_custody_events_from_kit_id_team_assets'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['from_location_id'], ['team_locations.id'], name=op.f('fk_team_asset_custody_events_from_location_id_team_locations'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['from_membership_id'], ['team_memberships.id'], name=op.f('fk_team_asset_custody_events_from_membership_id_team_memberships'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], name=op.f('fk_team_asset_custody_events_recorded_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_asset_custody_events_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['to_kit_id'], ['team_assets.id'], name=op.f('fk_team_asset_custody_events_to_kit_id_team_assets'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['to_location_id'], ['team_locations.id'], name=op.f('fk_team_asset_custody_events_to_location_id_team_locations'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['to_membership_id'], ['team_memberships.id'], name=op.f('fk_team_asset_custody_events_to_membership_id_team_memberships'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_asset_custody_events')),
        sa.UniqueConstraint('team_id', 'request_id', name='uq_team_asset_custody_request')
        )
        with op.batch_alter_table('team_asset_custody_events', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_asset_custody_events_asset_id'), ['asset_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_asset_custody_events_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_asset_custody_events_team_id'), ['team_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_asset_custody_events_to_membership_id'), ['to_membership_id'], unique=False)

    # A database built from the models is past 0068, which drops the note: it has no register to read.
    if "held_note" not in {c["name"] for c in sa.inspect(bind).get_columns("team_assets")}:
        return
    _initial_rows(bind)
    # The handoff note now lives only on the event, encrypted; the plain copy on the asset goes.
    bind.execute(sa.text("UPDATE team_assets SET held_note = NULL"))


def _initial_rows(bind):
    """One initial row per item that has none, from its register fields."""
    assets = sa.table('team_assets', sa.column('id'), sa.column('team_id'), sa.column('status'),
                      sa.column('parent_id'), sa.column('held_by_membership_id'), sa.column('held_since', sa.Date),
                      sa.column('held_note'), sa.column('usual_location_id'), sa.column('usual_location'),
                      sa.column('created_at', app.types.UTCDateTime()), sa.column('created_by_id'))
    events = sa.table('team_asset_custody_events', *(sa.column(name) for name in (
        'team_id', 'asset_id', 'kind', 'from_kind', 'from_membership_id', 'from_location_id', 'from_place',
        'from_kit_id', 'to_kind', 'to_membership_id', 'to_location_id', 'to_kit_id', 'ongoing',
        'from_register', 'recorded_by_id')),
        # Encrypted on the way in, as the model does.
        sa.column('to_place', EncryptedText(TEAM_PROFILE_PURPOSE)), sa.column('note', EncryptedText(TEAM_PROFILE_PURPOSE)),
        sa.column('happened_at', app.types.UTCDateTime()), sa.column('recorded_at', app.types.UTCDateTime()),
        sa.column('from_since', app.types.UTCDateTime()))
    have = {row[0] for row in bind.execute(sa.text("SELECT DISTINCT asset_id FROM team_asset_custody_events"))}
    stamp = datetime.now(timezone.utc)
    rows = bind.execute(sa.select(assets)).mappings().all()
    for asset in rows:
        if asset['id'] in have:
            continue
        kind, member, location, place, kit = register_reading(
            asset['status'], asset['parent_id'], asset['held_by_membership_id'], asset['usual_location_id'],
            asset['usual_location'])
        held_since = (datetime.combine(asset['held_since'], datetime.min.time(), tzinfo=timezone.utc)
                      if asset['held_since'] is not None and asset['held_by_membership_id'] is not None else None)
        # When it began: the "seen with them" day for a holder, else when it was registered.
        happened = held_since if kind == 'member' and held_since is not None else asset['created_at']
        values = dict(team_id=asset['team_id'], asset_id=asset['id'], kind='initial', to_kind=kind,
                      to_membership_id=member, to_location_id=location, to_place=place, to_kit_id=kit,
                      ongoing=False, from_register=True, happened_at=happened, recorded_at=stamp,
                      recorded_by_id=None, note=asset['held_note'] if kind == 'member' else None,
                      from_kind=None, from_membership_id=None, from_location_id=None, from_place=None,
                      from_kit_id=None, from_since=None)
        contradicts = kind in ('missing', 'out_for_repair') and (
            asset['parent_id'] is not None or asset['held_by_membership_id'] is not None)
        if contradicts and asset['held_by_membership_id'] is not None:
            # The last confirmed assignment of a missing (or repaired) item: who had it.
            values.update(from_kind='member', from_membership_id=asset['held_by_membership_id'], from_since=held_since)
        bind.execute(events.insert().values(**values))
        if contradicts:
            bind.execute(assets.update().where(assets.c.id == asset['id']).values(
                parent_id=None, held_by_membership_id=None, held_since=None, held_note=None))


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
