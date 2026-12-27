"""Teams equipment owners, acquisition and value, ownership events and
donations (docs/concepts/TEAM-ASSETS-CUSTODY.md 5.13 "Owners, Acquisition,
Donations and Disposal"; roadmap M3A-6).

Three new tables (team_asset_owners, team_asset_ownership_events,
team_asset_donations) and twelve nullable columns on team_assets: owner_id
(the cache of the newest ownership row; app/teams/ownership.py) and the
acquisition and value fields.

Data: each distinct non-blank team_assets.legal_owner value on a team becomes
one owner of type "other" (staff can change its type), distinct with case
folded and spaces trimmed, spelled the way most of that team's items spelled it
(the first one on a tie). Each item that had an owner text points at its owner
and gets one "acquired" ownership row marked from_register, with no date, no
note and no recorder: nothing is made up about when or how it was acquired.
An item with no owner text stays without an owner. legal_owner itself is
left as it was; 0068 drops it.

An item or owner already there is skipped, so a database built from the models
(a test or seeded copy) upgrades cleanly (tests/test_alembic.py).

Downgrade is not supported: restore the backup taken before the upgrade.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-16
"""
from collections import Counter
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.types


# revision identifiers, used by Alembic.
revision: str = '0024'
down_revision: Union[str, Sequence[str], None] = '0023'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (name, type) of each column added to team_assets; owner_id also has its reference and index below.
ASSET_COLUMNS = (
    ('acquired_how', sa.String(length=20)), ('acquired_on', sa.Date()), ('acquired_from', sa.String(length=200)),
    ('cost_cents', sa.Integer()), ('replacement_value_cents', sa.Integer()), ('insured', sa.String(length=10)),
    # Encrypted at rest (app/encrypted_types.py), stored as text.
    ('insured_note', sa.Text()), ('funding_source', sa.String(length=200)), ('award_number', sa.String(length=100)),
    ('federal_share_percent', sa.Float()), ('last_inventory_on', sa.Date()),
)


def upgrade() -> None:
    """Add each part unless it is there already."""
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    if 'team_asset_owners' not in existing:
        op.create_table('team_asset_owners',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('agency_id', sa.Integer(), nullable=True),
        sa.Column('membership_id', sa.Integer(), nullable=True),
        sa.Column('is_nonprofit', sa.Boolean(), nullable=False),
        sa.Column('exempt_501c3', sa.String(length=10), nullable=True),
        sa.Column('exempt_effective_on', sa.Date(), nullable=True),
        # ein, address and notes are encrypted at rest (app/encrypted_types.py), stored as text.
        sa.Column('ein', sa.Text(), nullable=True),
        sa.Column('address', sa.Text(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('archived_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('archived_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['agency_id'], ['team_served_agencies.id'], name=op.f('fk_team_asset_owners_agency_id_team_served_agencies'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['archived_by_id'], ['users.id'], name=op.f('fk_team_asset_owners_archived_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_asset_owners_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['membership_id'], ['team_memberships.id'], name=op.f('fk_team_asset_owners_membership_id_team_memberships'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_asset_owners_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_asset_owners_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_asset_owners'))
        )
        with op.batch_alter_table('team_asset_owners', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_asset_owners_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_asset_owners_team_id'), ['team_id'], unique=False)

    if 'team_asset_ownership_events' not in existing:
        op.create_table('team_asset_ownership_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('asset_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('corrects_event_id', sa.Integer(), nullable=True),
        sa.Column('to_owner_id', sa.Integer(), nullable=True),
        sa.Column('happened_on', sa.Date(), nullable=True),
        sa.Column('recorded_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('recorded_by_id', sa.Integer(), nullable=True),
        # note is encrypted at rest (app/encrypted_types.py), stored as text.
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('disposal_reason', sa.String(length=30), nullable=True),
        sa.Column('sale_price_cents', sa.Integer(), nullable=True),
        sa.Column('document_stored_name', sa.String(length=64), nullable=True),
        sa.Column('document_file_name', sa.String(length=255), nullable=True),
        sa.Column('document_content_type', sa.String(length=100), nullable=True),
        sa.Column('document_size', sa.Integer(), nullable=True),
        sa.Column('document_uploaded_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('document_uploaded_by_id', sa.Integer(), nullable=True),
        sa.Column('from_register', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['asset_id'], ['team_assets.id'], name=op.f('fk_team_asset_ownership_events_asset_id_team_assets'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['corrects_event_id'], ['team_asset_ownership_events.id'], name=op.f('fk_team_asset_ownership_events_corrects_event_id_team_asset_ownership_events'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['document_uploaded_by_id'], ['users.id'], name=op.f('fk_team_asset_ownership_events_document_uploaded_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], name=op.f('fk_team_asset_ownership_events_recorded_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_asset_ownership_events_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['to_owner_id'], ['team_asset_owners.id'], name=op.f('fk_team_asset_ownership_events_to_owner_id_team_asset_owners'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_asset_ownership_events'))
        )
        with op.batch_alter_table('team_asset_ownership_events', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_asset_ownership_events_asset_id'), ['asset_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_asset_ownership_events_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_asset_ownership_events_team_id'), ['team_id'], unique=False)

    if 'team_asset_donations' not in existing:
        op.create_table('team_asset_donations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('asset_id', sa.Integer(), nullable=False),
        sa.Column('event_id', sa.Integer(), nullable=False),
        sa.Column('donor_membership_id', sa.Integer(), nullable=True),
        # donor_name and donor_address are encrypted at rest (app/encrypted_types.py), stored as text.
        sa.Column('donor_name', sa.Text(), nullable=True),
        sa.Column('donor_address', sa.Text(), nullable=True),
        sa.Column('received_on', sa.Date(), nullable=False),
        sa.Column('description', sa.String(length=500), nullable=False),
        sa.Column('condition', sa.String(length=200), nullable=True),
        sa.Column('stated_value_cents', sa.Integer(), nullable=True),
        sa.Column('acknowledgment_sent_on', sa.Date(), nullable=True),
        sa.Column('section_b_signed', sa.Boolean(), nullable=False),
        sa.Column('stated_500_or_less', sa.Boolean(), nullable=False),
        sa.Column('form_8282_filed_on', sa.Date(), nullable=True),
        sa.Column('created_at', app.types.UTCDateTime(), nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', app.types.UTCDateTime(), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['asset_id'], ['team_assets.id'], name=op.f('fk_team_asset_donations_asset_id_team_assets'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_team_asset_donations_created_by_id_users'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['donor_membership_id'], ['team_memberships.id'], name=op.f('fk_team_asset_donations_donor_membership_id_team_memberships'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['event_id'], ['team_asset_ownership_events.id'], name=op.f('fk_team_asset_donations_event_id_team_asset_ownership_events'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_asset_donations_team_id_teams'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_team_asset_donations_updated_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_team_asset_donations')),
        sa.UniqueConstraint('event_id')
        )
        with op.batch_alter_table('team_asset_donations', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_team_asset_donations_asset_id'), ['asset_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_asset_donations_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_team_asset_donations_team_id'), ['team_id'], unique=False)

    have = {column["name"] for column in sa.inspect(bind).get_columns("team_assets")}
    if "owner_id" not in have:
        if bind.dialect.name == "sqlite":
            # SQLite can add a nullable reference inline without rebuilding the table
            # (as 0021 does); Alembic's add_column refuses a constraint there.
            op.execute("ALTER TABLE team_assets ADD COLUMN owner_id INTEGER "
                       "REFERENCES team_asset_owners(id) ON DELETE SET NULL")
        else:
            op.add_column("team_assets", sa.Column(
                "owner_id", sa.Integer(), sa.ForeignKey("team_asset_owners.id", ondelete="SET NULL"), nullable=True))
        op.create_index(op.f('ix_team_assets_owner_id'), 'team_assets', ['owner_id'], unique=False)
    for name, type_ in ASSET_COLUMNS:
        if name not in have:
            op.add_column("team_assets", sa.Column(name, type_, nullable=True))

    # A database built from the models is past 0068, which drops the text.
    if "legal_owner" in {c["name"] for c in sa.inspect(bind).get_columns("team_assets")}:
        _owners_from_legal_owner(bind)


def _owners_from_legal_owner(bind):
    """One owner per distinct legal_owner text on a team, and each item that had
    one points at it with a from_register acquired row."""
    assets = sa.table('team_assets', sa.column('id'), sa.column('team_id'), sa.column('legal_owner'),
                      sa.column('owner_id'))
    owners = sa.table('team_asset_owners', sa.column('id'), sa.column('team_id'), sa.column('name'),
                      sa.column('kind'), sa.column('is_nonprofit'), sa.column('created_at', app.types.UTCDateTime()),
                      sa.column('version'))
    events = sa.table('team_asset_ownership_events', sa.column('team_id'), sa.column('asset_id'), sa.column('kind'),
                      sa.column('to_owner_id'), sa.column('recorded_at', app.types.UTCDateTime()),
                      sa.column('from_register'))
    stamp = datetime.now(timezone.utc)
    rows = bind.execute(sa.select(assets.c.id, assets.c.team_id, assets.c.legal_owner)
                        .where(assets.c.legal_owner.is_not(None), assets.c.owner_id.is_(None))
                        .order_by(assets.c.id)).all()
    groups = {}  # (team id, folded text) -> [(asset id, text as typed)]
    for asset_id, team_id, text in rows:
        text = (text or "").strip()
        if text:
            groups.setdefault((team_id, text.casefold()), []).append((asset_id, text))
    have_rows = {r[0] for r in bind.execute(sa.text("SELECT DISTINCT asset_id FROM team_asset_ownership_events"))}
    existing = {(team_id, name.strip().casefold()): owner_id for owner_id, team_id, name in bind.execute(
        sa.select(owners.c.id, owners.c.team_id, owners.c.name))}
    for (team_id, folded), members in groups.items():
        owner_id = existing.get((team_id, folded))
        if owner_id is None:
            spellings = Counter(text for _, text in members)
            best = max(spellings.values())
            name = next(text for _, text in members if spellings[text] == best)
            bind.execute(owners.insert().values(
                team_id=team_id, name=name, kind='other', is_nonprofit=False, created_at=stamp, version=1))
            owner_id = bind.execute(sa.select(owners.c.id).where(
                owners.c.team_id == team_id, owners.c.name == name).order_by(owners.c.id.desc())).scalar()
        for asset_id, _ in members:
            bind.execute(assets.update().where(assets.c.id == asset_id).values(owner_id=owner_id))
            if asset_id not in have_rows:
                bind.execute(events.insert().values(
                    team_id=team_id, asset_id=asset_id, kind='acquired', to_owner_id=owner_id, recorded_at=stamp,
                    from_register=True))


def downgrade() -> None:
    raise NotImplementedError("Restore the backup taken before upgrading.")
