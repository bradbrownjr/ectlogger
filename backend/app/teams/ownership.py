"""Owners, acquisition, ownership events, donations and disposal
(TEAM-ASSETS-CUSTODY.md 5.13 "Owners, Acquisition, Donations and Disposal";
roadmap M3A-6). The only writer of team_assets.owner_id and of ownership
events; routers/teams_ownership.py and the asset routes call it. Who may do
what is access.py (may_see_ownership_records, may_manage_ownership).

What it keeps, and what it deliberately does not:
- Owners are a team list (TeamAssetOwner). An item's owner is not typed text:
  it is the owner of the newest effective ownership event, cached in
  team_assets.owner_id by apply() in the same transaction as the event, the
  way custody keeps its cache (teams/custody.py). cache_problems() checks it.
- Ownership is separate from custody. Nothing here changes who holds an item
  or where it is; a disposal retires the item, and the existing retire rules
  apply (its contents are moved first).
- Events are append-only. A correction is a new row naming the original row it
  corrects; the newest correction of an original replaces it when the history
  is read (effective()). The "from" owner of a row is never stored: it is the
  previous effective row's to_owner, so correcting a row in the middle cannot
  leave a later row pointing at the wrong owner. The chain is checked after
  every write (check_chain): the first row is acquired (or a disposal of an
  item whose owner was never recorded), acquired appears once and first,
  disposed only last, and dates do not run backwards.
- The app prepares documents and reminders; it files nothing. What the IRS and
  2 CFR 200 documents say is cited where it is used and nowhere extended:
    * Form 8282 reminder (Form 8282, Rev. 10-2021, as the design document
      states it): a donated item whose Form 8283 Section B was signed and that
      is disposed of within 3 years of the date received, unless the donor
      stated $500 or less or it was consumed or distributed for the charitable
      purpose, is due 125 days after the disposal. Whether a disposal on the
      third anniversary itself counts as "within 3 years" is not stated in the
      design document and is UNVERIFIED: this code counts it.
    * Acknowledgment letter (IRS Publication 1771, Rev. 11-2023, p. 3): the
      organization's name, a description of the property with no value, and the
      statement that no goods or services were provided. The letter's content
      is fixed here and carries no value.
    * Grant-funded items (2 CFR 200.313(d)(1)): funding source, award number
      (FAIN) and federal share on the property record; (d)(2): a physical
      inventory at least every two years, shown as a reminder only.
- History rows (asset.ownership_*, asset.donation_*, team.asset_owner_*) name
  the item and the owner only: never money, the EIN, an address, a donor
  or a note.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import (
    TeamAsset, TeamAssetDonation, TeamAssetOwner, TeamAssetOwnershipEvent, TeamMemberProfile, TeamMembership, User,
)
from app.teams import assets as R
from app.teams import library as L
from app.teams.people import display_callsign, display_name

# ========== FIXED LISTS ==========
# Stored values, in the order the app shows them (frontend/src/utils/teamOwnership.ts).
OWNER_KINDS = ("agency", "organization", "member", "other")
EXEMPT_STATUSES = ("yes", "pending", "no")
ACQUIRED_HOW = ("purchased", "donated", "grant_funded", "on_loan", "transferred_in", "unknown")
INSURED = ("yes", "no", "unknown")
EVENT_KINDS = ("acquired", "transferred", "disposed")
DISPOSAL_REASONS = ("sold", "scrapped", "returned", "given_away", "consumed_distributed")
SOLD = "sold"
# The one disposal reason Form 8282 exempts (Rev. 10-2021): consumed or distributed for the charitable purpose.
CHARITABLE_USE = "consumed_distributed"
# What a donation's fields may say about how the item was acquired.
DONATED = "donated"
GRANT_FUNDED = "grant_funded"
# Nonprofit-only owner fields: they go with kind organization.
NONPROFIT_FIELDS = ("is_nonprofit", "exempt_501c3", "exempt_effective_on", "ein", "address")
OWNER_FIELDS = ("name", "kind", "agency_id", "membership_id", "is_nonprofit", "exempt_501c3", "exempt_effective_on",
                "ein", "address", "notes")
# Asset columns this package adds, in the order history names them.
ACQUISITION_FIELDS = ("acquired_how", "acquired_on", "acquired_from", "cost_cents", "replacement_value_cents",
                      "insured", "insured_note", "funding_source", "award_number", "federal_share_percent",
                      "last_inventory_on")
GRANT_FIELDS = ("funding_source", "award_number", "federal_share_percent")
DONATION_FIELDS = ("donor_membership_id", "donor_name", "donor_address", "received_on", "description", "condition",
                   "stated_value_cents", "section_b_signed", "stated_500_or_less")
# Form 8282 is due this many days after the disposal; the window is this many years after receipt.
FORM_8282_DAYS = 125
FORM_8282_YEARS = 3
# A grant-funded item needs a physical inventory at least this often (2 CFR 200.313(d)(2)).
INVENTORY_YEARS = 2
# A date a person typed may be this far ahead of the server's UTC day (a time zone ahead of UTC).
FUTURE_SLACK_DAYS = 1
# Wording the acknowledgment letter always carries (IRS Publication 1771, Rev. 11-2023, p. 3).
LETTER_STATEMENT = "No goods or services were provided in return for this contribution."
HOW_LABELS = {"purchased": "Purchased", "donated": "Donated", "grant_funded": "Grant-funded", "on_loan": "On loan",
              "transferred_in": "Transferred in", "unknown": "Unknown"}
REASON_LABELS = {"sold": "Sold", "scrapped": "Scrapped", "returned": "Returned", "given_away": "Given away",
                 "consumed_distributed": "Consumed or distributed for the charitable purpose"}
# A member's own item becomes a team item: their category to the register's (teams/equipment.py CATEGORIES,
# teams/constants.py ASSET_CATEGORIES).
MEMBER_CATEGORY = {"radio": "radio", "computer": "computer", "interface": "computer", "antenna": "antenna",
                   "mast": "antenna", "feed_line": "cable", "battery": "power", "power_supply": "power",
                   "other": "other"}

NO_OWNER = "No owner recorded"
# The category words the register shows (frontend/src/utils/teamEquipment.ts CATEGORY_LABELS).
CATEGORY_LABELS = {"radio": "Radio", "antenna": "Antenna", "power": "Power", "kit": "Kit or case",
                   "computer": "Computer", "cable": "Cable or accessory", "other": "Other"}


def now():
    return datetime.now(timezone.utc)


def add_years(day: date, years: int) -> date:
    """The same day `years` later. February 29 becomes March 1 in a year
    with no leap day."""
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return date(day.year + years, 3, 1)


def check_not_future(day: Optional[date], today: date, what: str):
    if day is not None and day > today + timedelta(days=FUTURE_SLACK_DAYS):
        raise HTTPException(400, f"{what} is in the future.")


# ========== OWNERS ==========

async def team_owners(db, team_id) -> dict[int, TeamAssetOwner]:
    """Every owner of the team, archived included, by id."""
    rows = (await db.scalars(select(TeamAssetOwner).where(TeamAssetOwner.team_id == team_id))).all()
    return {row.id: row for row in rows}


def sorted_owners(owners, *, include_archived: bool) -> list[TeamAssetOwner]:
    rows = [o for o in owners.values() if include_archived or o.archived_at is None]
    return sorted(rows, key=lambda o: (o.archived_at is not None, o.name.casefold(), o.id))


def owner_ref(owner) -> Optional[dict]:
    """What everyone who sees the register may read of an owner."""
    if owner is None:
        return None
    return {"id": owner.id, "name": owner.name, "kind": owner.kind, "archived": owner.archived_at is not None}


def check_owner_name(owners, name: str, own_id: Optional[int] = None):
    """The name is not another owner's, with case folded, archived included."""
    wanted = name.strip().casefold()
    for other in owners.values():
        if other.id != own_id and other.name.strip().casefold() == wanted:
            raise HTTPException(409, "An owner with that name is already on the list.")


async def check_owner_links(db, team_id, values: dict, current: Optional[TeamAssetOwner] = None):
    """kind agency may name one of this team's agencies and kind member one of
    its roster records; any other kind names neither. Another team's id looks
    the same as a missing one. The nonprofit fields go with kind organization."""
    from app.models import TeamServedAgency
    kind = values.get("kind", current.kind if current else None)
    for column, wanted in (("agency_id", "agency"), ("membership_id", "member")):
        value = values.get(column, getattr(current, column, None) if current else None)
        if value is not None and kind != wanted:
            raise HTTPException(400, f"A {column.split('_')[0]} link goes with an owner of type {wanted} only.")
    agency_id = values.get("agency_id")
    if agency_id is not None and (current is None or agency_id != current.agency_id):
        found = await db.scalar(select(TeamServedAgency).where(
            TeamServedAgency.id == agency_id, TeamServedAgency.team_id == team_id,
            TeamServedAgency.archived_at.is_(None)))
        if found is None:
            raise HTTPException(400, "Choose an agency from this team's list.")
    membership_id = values.get("membership_id")
    if membership_id is not None and (current is None or membership_id != current.membership_id):
        found = await db.scalar(select(TeamMembership.id).where(
            TeamMembership.id == membership_id, TeamMembership.team_id == team_id))
        if found is None:
            raise HTTPException(400, "Choose someone on this team's roster.")
    if kind != "organization":
        for field in NONPROFIT_FIELDS:
            value = values.get(field, getattr(current, field, None) if current else None)
            if value not in (None, False, ""):
                raise HTTPException(400, "Nonprofit details go with an owner of type organization only.")


def check_owner_choice(owners, owner_id, *, keep: Optional[int] = None, staff: bool = True) -> TeamAssetOwner:
    """The owner picked on an item is on this team's list and not archived
    (the one it already has may stay). staff: the caller may list archived
    owners; anyone else gets the answer an unknown owner gets."""
    owner = owners.get(owner_id)
    if owner is None or (owner.archived_at is not None and owner_id != keep and not staff):
        raise HTTPException(400, "Choose an owner from this team's list.")
    if owner.archived_at is not None and owner_id != keep:
        raise HTTPException(400, f"{owner.name} is archived. Choose an owner that is in use.")
    return owner


def owner_response(owner, *, detail: bool, count: int = 0) -> dict:
    """An owner as the list sends it. detail: the viewer may see ownership
    records (nonprofit fields, notes, how many items it owns)."""
    out = owner_ref(owner)
    if detail:
        out.update(agency_id=owner.agency_id, membership_id=owner.membership_id, is_nonprofit=bool(owner.is_nonprofit),
                   exempt_501c3=owner.exempt_501c3, exempt_effective_on=owner.exempt_effective_on, ein=owner.ein,
                   address=owner.address, notes=owner.notes, asset_count=count, version=owner.version,
                   created_at=owner.created_at, updated_at=owner.updated_at)
    return out


def owner_details(owner, **extra) -> dict:
    """History for an owner: its name, never the EIN, the address or the notes."""
    return {"owner_id": owner.id, "name": owner.name, **extra}


async def owned_counts(db, team_id) -> dict:
    """{owner id: items not retired that it owns}."""
    return dict((await db.execute(
        select(TeamAsset.owner_id, func.count(TeamAsset.id))
        .where(TeamAsset.team_id == team_id, TeamAsset.archived_at.is_(None), TeamAsset.owner_id.is_not(None))
        .group_by(TeamAsset.owner_id))).all())


# ========== THE HISTORY, AS IT STANDS ==========

@dataclass(frozen=True)
class Effective:
    """One original row as the history now reads it: `event` is the original
    (its id, its document, whether it came from the register) and `row` the
    row that says what it is now (the original, or its newest correction).
    from_owner_id is the previous effective row's to_owner_id."""
    event: TeamAssetOwnershipEvent
    row: TeamAssetOwnershipEvent
    from_owner_id: Optional[int] = None

    @property
    def id(self):
        return self.event.id

    @property
    def kind(self):
        return self.row.kind

    @property
    def to_owner_id(self):
        return self.row.to_owner_id

    @property
    def happened_on(self):
        return self.row.happened_on

    @property
    def note(self):
        return self.row.note

    @property
    def disposal_reason(self):
        return self.row.disposal_reason

    @property
    def sale_price_cents(self):
        return self.row.sale_price_cents

    @property
    def corrected(self):
        return self.row is not self.event


def effective(events) -> list[Effective]:
    """The original rows in the order they were recorded, each replaced by its
    newest correction, with each row's from owner worked out from the one
    before it."""
    # A row not yet flushed has no id and is the newest.
    ordered = sorted(events, key=lambda e: (e.id is None, e.id or 0))
    newest = {e.corrects_event_id: e for e in ordered if e.corrects_event_id is not None}
    out, previous = [], None
    for event in ordered:
        if event.corrects_event_id is not None:
            continue
        row = newest.get(event.id, event)
        out.append(Effective(event, row, previous))
        previous = row.to_owner_id
    return out


def current_owner_id(history: list[Effective]) -> Optional[int]:
    return history[-1].to_owner_id if history else None


def disposal_of(history: list[Effective]) -> Optional[Effective]:
    """The disposal that ended the item's time with the team, if the newest row is one."""
    return history[-1] if history and history[-1].kind == "disposed" else None


async def load_events(db, team_id, asset_id=None) -> list[TeamAssetOwnershipEvent]:
    query = select(TeamAssetOwnershipEvent).where(TeamAssetOwnershipEvent.team_id == team_id)
    if asset_id is not None:
        query = query.where(TeamAssetOwnershipEvent.asset_id == asset_id)
    return list((await db.scalars(query.order_by(TeamAssetOwnershipEvent.id))).all())


async def team_histories(db, team_id) -> dict[int, list[Effective]]:
    """Every item's effective history, by asset id. Teams register tens or
    hundreds of items, so the team's rows are read at once."""
    grouped: dict[int, list] = {}
    for event in await load_events(db, team_id):
        grouped.setdefault(event.asset_id, []).append(event)
    return {asset_id: effective(rows) for asset_id, rows in grouped.items()}


# ========== CHECKS ==========

def check_chain(history: list[Effective]):
    """The effective history is a possible one. Refuses, in words, the first
    thing that is not: a first row that is neither an acquisition nor a
    disposal, an acquisition that is not first, a disposal that is not last, a
    transfer to the owner it came from, a missing or unwanted owner, and
    dates that run backwards."""
    last_day = None
    for index, step in enumerate(history):
        if step.kind == "acquired":
            if index != 0:
                raise HTTPException(400, "The item already has an owner. Use Transfer ownership.")
            if step.to_owner_id is None:
                raise HTTPException(400, "Choose the owner.")
        elif step.kind == "transferred":
            if index == 0:
                raise HTTPException(400, "Record who owns the item first.")
            if step.to_owner_id is None:
                raise HTTPException(400, "Choose the new owner.")
            if step.to_owner_id == step.from_owner_id:
                raise HTTPException(400, "The item already belongs to that owner.")
        elif step.kind == "disposed":
            if index != len(history) - 1:
                raise HTTPException(400, "Nothing can be recorded after a disposal. Record a correction if it was a mistake.")
            if step.to_owner_id is not None:
                raise HTTPException(400, "A disposal has no new owner.")
        if step.happened_on is not None:
            if last_day is not None and step.happened_on < last_day:
                raise HTTPException(400, "The date is before the row it follows.")
            last_day = step.happened_on


def check_event_fields(kind: str, values: dict, today: date):
    """The fields one row may carry: transfers and disposals are dated; a sale
    price goes with a sale only; a reason with a disposal only."""
    check_not_future(values.get("happened_on"), today, "The date")
    if kind in ("transferred", "disposed") and values.get("happened_on") is None:
        raise HTTPException(400, "Enter the date.")
    if kind == "disposed":
        if values.get("to_owner_id") is not None:
            raise HTTPException(400, "A disposal has no new owner.")
        reason = values.get("disposal_reason")
        if reason is None:
            raise HTTPException(400, "Choose how it was disposed of.")
        if values.get("sale_price_cents") is not None and reason != SOLD:
            raise HTTPException(400, "A sale price goes with a sale only.")
    else:
        if values.get("disposal_reason") is not None or values.get("sale_price_cents") is not None:
            raise HTTPException(400, "A reason and a sale price go with a disposal only.")
        if values.get("to_owner_id") is None:
            raise HTTPException(400, "Choose the owner.")


def check_acquisition(values: dict):
    """The item's acquisition fields after the change: grant fields go with
    grant-funded items, and a federal share is a percentage."""
    how = values.get("acquired_how")
    if how is not None and how not in ACQUIRED_HOW:
        raise HTTPException(422, "Choose a listed way it was acquired.")
    if values.get("insured") is not None and values["insured"] not in INSURED:
        raise HTTPException(422, "Choose yes, no or unknown for insured.")
    if how != GRANT_FUNDED and any(values.get(field) not in (None, "") for field in GRANT_FIELDS):
        raise HTTPException(400, "Funding source, award number and federal share go with grant-funded items only.")


# ========== WRITING EVENTS ==========

async def record(db, team_id, user, assets, owners, asset, values: dict, *, corrects=None, from_register=False,
                 today: Optional[date] = None, touch: bool = True):
    """Record one ownership row for `asset` and bring its cached owner, its
    retired state and its version into line with the history. The caller holds
    the team's write lock, has checked who may do this and the asset's
    version, and commits (touch=False for an item being registered, which
    starts at version 1 whether or not it has an owner). values: kind, to_owner_id, happened_on, note,
    disposal_reason, sale_price_cents. corrects: the original row this one
    replaces (None for a new row). Returns the new row.

    Order: every check first, then the writes, so a refusal leaves nothing."""
    today = today or now().date()
    kind = values["kind"]
    check_event_fields(kind, values, today)
    events = await load_events(db, team_id, asset.id)
    history = effective(events)
    if corrects is not None and corrects.corrects_event_id is not None:
        raise HTTPException(400, "Correct the original row.")
    if values.get("to_owner_id") is not None:
        # A correction may keep an owner that has since been archived.
        keep = next((s.to_owner_id for s in history if corrects is not None and s.id == corrects.id), None)
        check_owner_choice(owners, values["to_owner_id"], keep=keep)
    if corrects is None:
        if disposal_of(history) is not None:
            raise HTTPException(400, "This item was disposed of. Record a correction if that was a mistake.")
        if kind == "acquired" and history:
            raise HTTPException(400, "The item already has an owner. Use Transfer ownership.")
        if kind == "transferred" and not history:
            raise HTTPException(400, "Record who owns the item first.")
    row = TeamAssetOwnershipEvent(
        team_id=team_id, asset_id=asset.id, kind=kind, corrects_event_id=corrects.id if corrects is not None else None,
        to_owner_id=values.get("to_owner_id"), happened_on=values.get("happened_on"), recorded_at=now(),
        recorded_by_id=user.id if user is not None else None, note=values.get("note"),
        disposal_reason=values.get("disposal_reason"), sale_price_cents=values.get("sale_price_cents"),
        from_register=from_register)
    # The history as it will read once this row is in, checked before anything is written.
    proposed = effective(events + [row])
    check_chain(proposed)
    if corrects is not None and kind != corrects_kind(history, corrects):
        if await donation_for(db, corrects.id) is not None:
            raise HTTPException(400, "This row has a donation record, so its type cannot change.")
    ends_disposed = disposal_of(proposed) is not None
    if ends_disposed and asset.archived_at is None:
        R.check_retire(assets, asset)
    db.add(row)
    await db.flush()
    asset.owner_id = current_owner_id(proposed)
    stamp = now()
    if ends_disposed and asset.archived_at is None:
        asset.archived_at, asset.archived_by_id = stamp, user.id if user is not None else None
        R.touch_kits(assets, asset, user.id if user is not None else None, stamp)
    if touch:
        asset.version += 1
        asset.updated_at, asset.updated_by_id = stamp, user.id if user is not None else None
    return row


def corrects_kind(history: list[Effective], original) -> Optional[str]:
    return next((s.kind for s in history if s.id == original.id), None)


def original_event(events, event_id) -> Optional[TeamAssetOwnershipEvent]:
    """The original row with this id (a correction's id names its original)."""
    by_id = {e.id: e for e in events}
    found = by_id.get(event_id)
    if found is not None and found.corrects_event_id is not None:
        found = by_id.get(found.corrects_event_id)
    return found


def restore_blocked(history: list[Effective]) -> Optional[str]:
    """Why a disposed item may not simply be restored, or None."""
    step = disposal_of(history)
    if step is None:
        return None
    when = f" on {step.happened_on.isoformat()}" if step.happened_on else ""
    return f"This item was disposed of{when}. Record a correction if that was a mistake."


async def cache_problems(db, team_id=None) -> list:
    """Every item whose cached owner disagrees with its effective history, as
    (asset id, cached, expected). Empty when the invariant holds. An item with
    no rows must have no owner."""
    scope = [TeamAsset.team_id == team_id] if team_id is not None else []
    problems = []
    team_ids = {t for (t,) in (await db.execute(select(TeamAsset.team_id).where(*scope).distinct())).all()}
    for tid in team_ids:
        histories = await team_histories(db, tid)
        for asset in (await db.scalars(select(TeamAsset).where(TeamAsset.team_id == tid))).all():
            expected = current_owner_id(histories.get(asset.id, []))
            if asset.owner_id != expected:
                problems.append((asset.id, asset.owner_id, expected))
    return problems


# ========== DOCUMENTS ==========
# A PDF, JPG or PNG, stored like a training certificate (teams/library.py): a
# folder of its own under DATA_DIR, a random stored name, downloaded only
# through the authorized route. Set once on a row and never replaced or
# removed; the files go with the asset (there is no asset purge yet, so
# document_paths is what it will call).

def document_path(team_id, event):
    if event.document_stored_name is None:
        return None
    return L.file_path(team_id, event.document_stored_name, L.OWNERSHIP_DOCUMENT_DIR)


def set_document(event, pending, file_name, content_type, user):
    event.document_stored_name = pending.stored_name
    event.document_file_name = file_name
    event.document_content_type = content_type
    event.document_size = pending.size
    event.document_uploaded_at = now()
    event.document_uploaded_by_id = user.id


def document_response(event) -> Optional[dict]:
    """The row's document as the app shows it, never the stored name."""
    if event.document_stored_name is None:
        return None
    return {"file_name": event.document_file_name, "content_type": event.document_content_type,
            "size": event.document_size, "uploaded_at": event.document_uploaded_at}


async def document_paths(db, team_id, asset_id) -> list:
    """Every document file of an item, for the caller that deletes the item."""
    events = await load_events(db, team_id, asset_id)
    return [p for p in (document_path(team_id, e) for e in events) if p is not None]


# ========== DONATIONS ==========

async def donation_for(db, event_id) -> Optional[TeamAssetDonation]:
    return await db.scalar(select(TeamAssetDonation).where(TeamAssetDonation.event_id == event_id))


async def member_label(db, team_id, membership_id) -> Optional[str]:
    """A roster record's name for a donor field (its callsign when it has no
    name), from this team only."""
    row = (await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team_id, TeamMembership.id == membership_id))).one_or_none()
    if row is None:
        return None
    membership, user, profile = row
    return display_name(membership, user, profile) or display_callsign(membership, user, profile)


async def settle_donor(db, team_id, values: dict) -> dict:
    """A donor is a roster record of this team (any stage: a former member may
    give) or just a name. A linked record with no name typed takes the record's
    name now, so the letter keeps saying it if the record is renamed."""
    membership_id = values.get("donor_membership_id")
    if membership_id is not None:
        label = await member_label(db, team_id, membership_id)
        found = await db.scalar(select(TeamMembership.id).where(
            TeamMembership.id == membership_id, TeamMembership.team_id == team_id))
        if found is None:
            raise HTTPException(400, "Choose someone on this team's roster.")
        if not values.get("donor_name"):
            values["donor_name"] = label
    if not values.get("donor_name"):
        raise HTTPException(400, "Enter the donor's name.")
    return values


def form_8282_due_on(donation, disposal: Optional[Effective]) -> Optional[date]:
    """The day Form 8282 is due for this donation, or None when none is.
    Needs Section B signed; none when the donor stated $500 or less, when the
    item was consumed or distributed for the charitable purpose, or when it
    was not disposed of within 3 years of the date received (a disposal on
    that third anniversary counts: UNVERIFIED, see the module notes)."""
    if disposal is None or not donation.section_b_signed or donation.stated_500_or_less:
        return None
    if disposal.disposal_reason == CHARITABLE_USE or disposal.happened_on is None:
        return None
    if disposal.happened_on < donation.received_on or disposal.happened_on > add_years(donation.received_on, FORM_8282_YEARS):
        return None
    return disposal.happened_on + timedelta(days=FORM_8282_DAYS)


def form_8282_open(donation, disposal) -> Optional[date]:
    """The due date while the form is not marked filed."""
    due = form_8282_due_on(donation, disposal)
    return due if donation.form_8282_filed_on is None else None


def donee_of(donation, history: list[Effective], owners) -> Optional[TeamAssetOwner]:
    """The owner that received the donation: its row's owner as the history now reads."""
    step = next((s for s in history if s.id == donation.event_id), None)
    return owners.get(step.to_owner_id) if step is not None else None


def letter(donation, owner) -> dict:
    """What the acknowledgment letter says (IRS Publication 1771, Rev. 11-2023,
    p. 3): the organization's name, EIN and address, the donor, the date
    received, what was given, and that nothing was given in return. No value,
    ever, whatever the donor stated. `missing` names what the owner's record
    lacks, so the page can say what to fill in."""
    missing = [label for label, value in (("EIN", owner.ein), ("mailing address", owner.address)) if not value]
    return {"organization_name": owner.name, "ein": owner.ein, "organization_address": owner.address,
            "donor_name": donation.donor_name, "donor_address": donation.donor_address,
            "received_on": donation.received_on, "description": donation.description,
            "statement": LETTER_STATEMENT, "missing": missing}


def donation_details(asset, owner=None, **extra) -> dict:
    """History for a donation: the item and the owner, never a donor, a value or an address."""
    details = {"asset_id": asset.id, "name": asset.name, **extra}
    if owner is not None:
        details["owner"] = owner.name
    return details


# ========== GRANT INVENTORY ==========

def inventory_overdue(asset, today: date) -> bool:
    """A grant-funded item in use whose last physical inventory is missing or
    more than two years ago (2 CFR 200.313(d)(2)). A reminder only."""
    if asset.acquired_how != GRANT_FUNDED or asset.archived_at is not None:
        return False
    return asset.last_inventory_on is None or add_years(asset.last_inventory_on, INVENTORY_YEARS) < today


# ========== REPORTS ==========

def dollars(cents: Optional[int]) -> str:
    return "" if cents is None else f"{cents // 100}.{cents % 100:02d}"


def asset_status(asset, disposal) -> str:
    if disposal is not None:
        return "Disposed"
    if asset.archived_at is not None:
        return "Retired"
    return {"in_service": "In service", "out_for_repair": "Out for repair", "missing": "Missing"}.get(
        asset.status, asset.status)


BY_OWNER_COLUMNS = ("Owner", "Owner type", "Item", "Category", "Make", "Model", "Serial number", "Asset tag",
                    "How acquired", "Date acquired", "Cost", "Replacement value", "Insured", "Funding source",
                    "Award number", "Federal share (%)", "Last inventory", "Status", "Disposal date", "Disposal price")
DONATION_COLUMNS = ("Donor", "Date received", "Description", "Stated value", "Owner", "Acknowledgment sent")
KIND_LABELS = {"agency": "Agency", "organization": "Organization", "member": "Member", "other": "Other"}


def by_owner_rows(assets, owners, histories) -> list[list]:
    """One row per item (retired and disposed too), by owner then name. A
    disposed item's owner is the one it left. Money is dollars and cents."""
    rows = []
    for asset in assets:
        history = histories.get(asset.id, [])
        disposal = disposal_of(history)
        owner = owners.get(disposal.from_owner_id if disposal is not None else asset.owner_id)
        percent = asset.federal_share_percent
        rows.append((
            (owner.name.casefold() if owner else "￿", asset.name.casefold(), asset.id),
            [owner.name if owner else NO_OWNER, KIND_LABELS.get(owner.kind, "") if owner else "", asset.name,
             CATEGORY_LABELS.get(asset.category, asset.category), asset.make or "", asset.model or "",
             asset.serial_number or "", asset.asset_tag or "", HOW_LABELS.get(asset.acquired_how, ""),
             asset.acquired_on.isoformat() if asset.acquired_on else "", dollars(asset.cost_cents),
             dollars(asset.replacement_value_cents),
             {"yes": "Yes", "no": "No", "unknown": "Unknown"}.get(asset.insured, ""),
             asset.funding_source or "", asset.award_number or "",
             "" if percent is None else f"{percent:g}",
             asset.last_inventory_on.isoformat() if asset.last_inventory_on else "", asset_status(asset, disposal),
             disposal.happened_on.isoformat() if disposal is not None and disposal.happened_on else "",
             dollars(disposal.sale_price_cents) if disposal is not None else ""]))
    return [row for _, row in sorted(rows, key=lambda pair: pair[0])]


def donation_rows(donations, histories, owners, year: int) -> list[list]:
    """The donations received in a year, by date then donor: donor, date,
    description, the value the donor stated (if any), the owner that received
    it, and the day its acknowledgment was sent."""
    rows = []
    for donation in donations:
        if donation.received_on.year != year:
            continue
        owner = donee_of(donation, histories.get(donation.asset_id, []), owners)
        rows.append(((donation.received_on, (donation.donor_name or "").casefold(), donation.id), [
            donation.donor_name or "", donation.received_on.isoformat(), donation.description,
            dollars(donation.stated_value_cents), owner.name if owner else NO_OWNER,
            donation.acknowledgment_sent_on.isoformat() if donation.acknowledgment_sent_on else ""]))
    return [row for _, row in sorted(rows, key=lambda pair: pair[0])]
