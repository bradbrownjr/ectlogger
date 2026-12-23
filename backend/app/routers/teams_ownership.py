"""Who owns the team's equipment, how it was acquired, what it is worth, who
gave it, and how it left (TEAM-ASSETS-CUSTODY.md 5.13 "Owners, Acquisition,
Donations and Disposal"; roadmap M3A-6). The rules are app/teams/ownership.py;
who may do what is app/teams/access.py.

- Owners (/asset-owners): the team's own list. Everyone who sees the register
  reads each owner's name and type; the nonprofit details, notes and counts go
  to team administrators and equipment managers only (may_see_ownership_records).
  Changes: may_manage_ownership, under the team's write lock, at the owner's
  version.
- An item's ownership history (/assets/{id}/ownership): events, corrections,
  one document per row, and the donation record of an acquired row, its
  acknowledgment letter and its Form 8282 reminder. Staff only, in both
  directions. The acquisition and value fields are on the item (routers/
  teams_assets.py).
- "Give to the team" (/members/{id}/equipment/{item}/give-to-team): one
  transaction that registers the member's item as a team item with an
  acquired row (donated, the member the donor) and takes it off their list.
- Reports (/asset-reports): assets by owner and donations by year, as CSV.

Every write takes the team's write lock first and refuses a stale version
with 409. History rows name the item and the owner, never money, the EIN, an
address, a donor or a note.
"""
import csv
import io
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select

from app import schemas as S
from app.models import TeamAsset, TeamAssetDonation, TeamAssetOwner, TeamServedAgency, User
from app.routers.teams_assets import _about, _detail, _holder_choices, _ref, _team_asset
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_equipment import _item
from app.routers.teams_export import download_headers
from app.routers.teams_members import _member
from app.teams import access as A
from app.teams import assets as R
from app.teams import custody as C
from app.teams import library as L
from app.teams import ownership as O
from app.teams.equipment_writes import remove_item, stations_using
from app.teams.constants import TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.members import check_version
from app.teams.people import account_label
from app.teams.review import today_utc
from app.utils_csv import spreadsheet_cell

router = APIRouter()

OWNER_NOT_FOUND = "Owner not found."
EVENT_NOT_FOUND = "Ownership row not found."
DONATION_NOT_FOUND = "No donation is recorded on this row."
DOCUMENT_NOT_FOUND = "Document not found."
OWNER_ARCHIVED = "This owner is archived. Restore it before changing it."
DOCUMENT_FILE = "PDF, JPG or PNG, 20 MB at most"


# ========== LOADING ==========

async def _owner(owners, owner_id):
    owner = owners.get(owner_id)
    if owner is None:
        raise HTTPException(404, OWNER_NOT_FOUND)
    return owner


async def _staff_asset(db, team_id, asset_id, user, *, write: bool):
    """The item, for someone who may read (or write) ownership records. A
    teammate who may not gets 403, as for any other staff-only part of the register."""
    rule = A.may_manage_ownership if write else A.may_see_ownership_records
    team, access = await _team_for(db, team_id, user, rule, write=write)
    assets = await R.team_assets(db, team.id)
    return team, access, assets, await _team_asset(assets, asset_id)


def _original(events, event_id):
    """The original row with this id (a correction's id names its original), or 404."""
    found = O.original_event(events, event_id)
    if found is None:
        raise HTTPException(404, EVENT_NOT_FOUND)
    return found


async def _donation_of(db, event):
    donation = await O.donation_for(db, event.id)
    if donation is None:
        raise HTTPException(404, DONATION_NOT_FOUND)
    return donation


# ========== RESPONSES ==========

def _owner_ref(owners, owner_id):
    ref = O.owner_ref(owners.get(owner_id)) if owner_id is not None else None
    return S.TeamAssetOwnerRef(**ref) if ref else None


def _donation_response(donation, item, history, owners) -> S.TeamAssetDonationResponse:
    donee = O.donee_of(donation, history, owners)
    disposal = O.disposal_of(history)
    return S.TeamAssetDonationResponse(
        id=donation.id, event_id=donation.event_id, asset=_ref(item),
        donor=S.TeamDonorRecord(membership_id=donation.donor_membership_id, name=donation.donor_name,
                                address=donation.donor_address),
        received_on=donation.received_on, description=donation.description, condition=donation.condition,
        stated_value_cents=donation.stated_value_cents,
        owner=_owner_ref(owners, donee.id) if donee is not None else None,
        acknowledgment_sent_on=donation.acknowledgment_sent_on, section_b_signed=bool(donation.section_b_signed),
        stated_500_or_less=bool(donation.stated_500_or_less), form_8282_due_on=O.form_8282_due_on(donation, disposal),
        form_8282_filed_on=donation.form_8282_filed_on,
        letter_available=donee is not None and bool(donee.is_nonprofit), version=donation.version)


async def _ownership(db, team, access, assets, item) -> S.TeamAssetOwnership:
    """The item's whole ownership history, newest row first."""
    owners = await O.team_owners(db, team.id)
    events = await O.load_events(db, team.id, item.id)
    history = O.effective(events)
    by_original = {step.id: step for step in history}
    newest_fix = {}
    for event in events:
        if event.corrects_event_id is not None:
            newest_fix[event.corrects_event_id] = event.id
    donations = {d.event_id: d for d in (await db.scalars(
        select(TeamAssetDonation).where(TeamAssetDonation.asset_id == item.id))).all()}
    user_ids = {e.recorded_by_id for e in events} - {None}
    users = {u.id: u for u in (await db.scalars(select(User).where(User.id.in_(user_ids)))).all()} if user_ids else {}
    rows = []
    for event in sorted(events, key=lambda e: e.id, reverse=True):
        original_id = event.corrects_event_id or event.id
        step = by_original.get(original_id)
        donation = donations.get(event.id)
        rows.append(S.TeamOwnershipEventResponse(
            id=event.id, kind=event.kind, corrects_event_id=event.corrects_event_id,
            corrected_by_event_id=newest_fix.get(event.id), from_owner=_owner_ref(owners, step.from_owner_id) if step else None,
            to_owner=_owner_ref(owners, event.to_owner_id), happened_on=event.happened_on, recorded_at=event.recorded_at,
            recorded_by=account_label(users.get(event.recorded_by_id)), note=event.note,
            disposal_reason=event.disposal_reason, sale_price_cents=event.sale_price_cents,
            document=S.TeamOwnershipDocument(**O.document_response(event)) if event.document_stored_name else None,
            from_register=bool(event.from_register),
            donation=_donation_response(donation, item, history, owners) if donation is not None else None))
    return S.TeamAssetOwnership(
        asset=_ref(item), owner=_owner_ref(owners, item.owner_id), disposed=O.disposal_of(history) is not None,
        events=rows, owner_choices=[S.TeamAssetOwnerRef(**O.owner_ref(o)) for o in O.sorted_owners(owners, include_archived=False)],
        may_manage=A.may_manage_ownership(access),
        restore_blocked=O.restore_blocked(history), version=item.version)


async def _result(db, team, access, assets, item) -> S.TeamOwnershipResult:
    return S.TeamOwnershipResult(asset=await _detail(db, team.id, access, assets, item),
                                 ownership=await _ownership(db, team, access, assets, item))


# ========== OWNERS ==========

@router.get("/{team_id}/asset-owners", response_model=S.TeamAssetOwnerList, response_model_exclude_unset=True)
async def list_owners(team_id: int, db: Db, user: Viewer, include_archived: Annotated[bool, Query()] = False):
    """The team's owners by name. Everyone who sees the register reads each
    owner's name and type; team administrators and equipment managers also
    read the nonprofit details, notes and how many items each owns, and may
    list archived owners (listed after the others). Teammates and staff;
    strangers and signed-out visitors get 403."""
    team, access = await _team_for(db, team_id, user, A.may_see_equipment)
    detail = A.may_see_ownership_records(access)
    owners = await O.team_owners(db, team.id)
    counts = await O.owned_counts(db, team.id) if detail else {}
    rows = O.sorted_owners(owners, include_archived=detail and include_archived)
    response = S.TeamAssetOwnerList(
        owners=[S.TeamAssetOwnerResponse(**O.owner_response(o, detail=detail, count=counts.get(o.id, 0))) for o in rows],
        may_manage=A.may_manage_ownership(access), may_see_details=detail,
        archived_count=sum(1 for o in owners.values() if o.archived_at is not None) if detail else 0,
        agency_choices=[S.TeamAssetRef(id=a.id, name=a.name) for a in (await db.scalars(
            select(TeamServedAgency).where(TeamServedAgency.team_id == team.id, TeamServedAgency.archived_at.is_(None))
            .order_by(TeamServedAgency.name))).all()] if A.may_manage_ownership(access) else None,
        member_choices=await _holder_choices(db, team.id) if A.may_manage_ownership(access) else None)
    if A.note_support_read(db, access, user, team, "equipment owners", rule=A.may_see_equipment):
        await db.commit()
    return response


@router.post("/{team_id}/asset-owners", response_model=S.TeamAssetOwnerResponse, status_code=201)
async def add_owner(team_id: int, data: S.TeamAssetOwnerCreate, db: Db, user: Viewer):
    """Add an owner. Request: name and type (agency, organization, member or
    other); optionally a link to one of the team's agencies or a roster record,
    and for an organization the nonprofit details (is_nonprofit, exempt_501c3,
    exempt_effective_on, ein as 12-3456789, address, notes). Team
    administrators and equipment managers."""
    team, access = await _team_for(db, team_id, user, A.may_manage_ownership, write=True)
    owners = await O.team_owners(db, team.id)
    O.check_owner_name(owners, data.name)
    values = data.model_dump()
    await O.check_owner_links(db, team.id, values)
    owner = TeamAssetOwner(team_id=team.id, **values, created_at=O.now(), created_by_id=user.id, version=1)
    db.add(owner)
    await db.flush()
    record_team_history(db, team.id, "team.asset_owner_added", user, details=O.owner_details(owner))
    await db.commit()
    return S.TeamAssetOwnerResponse(**O.owner_response(owner, detail=True))


@router.patch("/{team_id}/asset-owners/{owner_id}", response_model=S.TeamAssetOwnerResponse)
async def update_owner(team_id: int, owner_id: int, data: S.TeamAssetOwnerUpdate, db: Db, user: Viewer):
    """Change the supplied fields at the owner's version (409 otherwise). A
    field sent as null is cleared; one left out stays."""
    team, access = await _team_for(db, team_id, user, A.may_manage_ownership, write=True)
    owners = await O.team_owners(db, team.id)
    owner = await _owner(owners, owner_id)
    if owner.archived_at is not None:
        raise HTTPException(400, OWNER_ARCHIVED)
    check_version(owner, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    if "name" in values:
        O.check_owner_name(owners, values["name"], owner.id)
    await O.check_owner_links(db, team.id, values, owner)
    changed = [f for f in O.OWNER_FIELDS if f in values and getattr(owner, f) != values[f]]
    for field in changed:
        setattr(owner, field, values[field])
    if changed:
        owner.version += 1
        owner.updated_at, owner.updated_by_id = O.now(), user.id
        record_team_history(db, team.id, "team.asset_owner_changed", user, details=O.owner_details(owner, fields=changed))
        await db.commit()
    return S.TeamAssetOwnerResponse(**O.owner_response(owner, detail=True, count=(await O.owned_counts(db, team.id)).get(owner.id, 0)))


async def _archive(db, team_id, owner_id, data, user, *, archive: bool):
    team, access = await _team_for(db, team_id, user, A.may_manage_ownership, write=True)
    owner = await _owner(await O.team_owners(db, team.id), owner_id)
    check_version(owner, data.version)
    if (owner.archived_at is None) == archive:
        owner.archived_at, owner.archived_by_id = (O.now(), user.id) if archive else (None, None)
        owner.version += 1
        owner.updated_at, owner.updated_by_id = O.now(), user.id
        record_team_history(db, team.id, "team.asset_owner_archived" if archive else "team.asset_owner_restored", user,
                            details=O.owner_details(owner))
        await db.commit()
    return S.TeamAssetOwnerResponse(**O.owner_response(owner, detail=True, count=(await O.owned_counts(db, team.id)).get(owner.id, 0)))


@router.post("/{team_id}/asset-owners/{owner_id}/archive", response_model=S.TeamAssetOwnerResponse)
async def archive_owner(team_id: int, owner_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Take an owner off the choices. It is kept, and items that point at it keep it."""
    return await _archive(db, team_id, owner_id, data, user, archive=True)


@router.post("/{team_id}/asset-owners/{owner_id}/restore", response_model=S.TeamAssetOwnerResponse)
async def restore_owner(team_id: int, owner_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Bring an archived owner back to the choices, as it was."""
    return await _archive(db, team_id, owner_id, data, user, archive=False)


# ========== AN ITEM'S OWNERSHIP HISTORY ==========

@router.get("/{team_id}/assets/{asset_id}/ownership", response_model=S.TeamAssetOwnership)
async def ownership_history(team_id: int, asset_id: int, db: Db, user: Viewer):
    """The item's ownership history, newest row first, each row with its
    document and, on an acquired row, its donation record. Team
    administrators and equipment managers only."""
    team, access, assets, item = await _staff_asset(db, team_id, asset_id, user, write=False)
    return await _ownership(db, team, access, assets, item)


def _history(db, team, user, item, owners, kind, values, **extra):
    """The history row for an ownership row: the item, and the owners it moved between; never a price or a note."""
    to = owners.get(values.get("to_owner_id"))
    details = _about(item, **({"owner": to.name} if to is not None else {}), **extra)
    if kind == "disposed" and values.get("disposal_reason"):
        details["reason"] = values["disposal_reason"]
    if kind == "acquired":
        action = "asset.ownership_acquired"
    elif kind == "transferred":
        action = "asset.ownership_transferred"
    else:
        action = "asset.ownership_disposed"
    record_team_history(db, team.id, action, user, details=details)


@router.post("/{team_id}/assets/{asset_id}/ownership", response_model=S.TeamOwnershipResult, status_code=201)
async def record_ownership(team_id: int, asset_id: int, data: S.TeamOwnershipEventCreate, db: Db, user: Viewer):
    """Record who the item belongs to, a transfer, or its disposal, at the
    item's version (409 otherwise). acquired: only on an item with no owner
    yet. transferred: to another owner, dated. disposed: dated, with a reason
    (and a price for a sale); it retires the item, which must have nothing
    inside it, and changes nobody's custody. The owner changes nothing about
    who holds the item."""
    team, access, assets, item = await _staff_asset(db, team_id, asset_id, user, write=True)
    check_version(item, data.version)
    owners = await O.team_owners(db, team.id)
    values = data.model_dump(exclude={"version"})
    was_live = item.archived_at is None
    await O.record(db, team.id, user, assets, owners, item, values)
    _history(db, team, user, item, owners, values["kind"], values,
             **({"retired": True} if values["kind"] == "disposed" and was_live else {}))
    await db.commit()
    return await _result(db, team, access, assets, item)


@router.post("/{team_id}/assets/{asset_id}/ownership/{event_id}/correction", response_model=S.TeamOwnershipResult,
             status_code=201)
async def correct_ownership(team_id: int, asset_id: int, event_id: int, data: S.TeamOwnershipCorrection, db: Db,
                            user: Viewer):
    """A new row naming the original it corrects (event_id may be a correction
    of it: the original is used). It says what the original should have said;
    nothing is edited or deleted, its document stays, and the history reads the
    newest correction in its place. The note says what was wrong. A
    correction that makes the newest row a disposal retires the item, and one
    that undoes a disposal does not restore it."""
    team, access, assets, item = await _staff_asset(db, team_id, asset_id, user, write=True)
    check_version(item, data.version)
    events = await O.load_events(db, team.id, item.id)
    original = _original(events, event_id)
    owners = await O.team_owners(db, team.id)
    values = data.model_dump(exclude={"version"})
    await O.record(db, team.id, user, assets, owners, item, values, corrects=original)
    record_team_history(db, team.id, "asset.ownership_corrected", user, details=_about(item))
    await db.commit()
    return await _result(db, team, access, assets, item)


# ========== DOCUMENTS ==========

@router.post("/{team_id}/assets/{asset_id}/ownership/{event_id}/document", response_model=S.TeamOwnershipResult)
async def put_document(team_id: int, asset_id: int, event_id: int, db: Db, user: Viewer,
                       file: Annotated[UploadFile, File(description=DOCUMENT_FILE)]):
    """Attach a document (a PDF, JPG or PNG up to 20 MB: a transfer memo, a
    bill of sale) to an ownership row that has none. Set once: never replaced
    or removed, so a correction carries its own. Kept private and sent only
    through the download route."""
    team, access, assets, item = await _staff_asset(db, team_id, asset_id, user, write=True)
    event = next((e for e in await O.load_events(db, team.id, item.id) if e.id == event_id), None)
    if event is None:
        raise HTTPException(404, EVENT_NOT_FOUND)
    if event.document_stored_name is not None:
        raise HTTPException(409, "This row already has a document. Attach the new one to a correction.")
    file_name = L.clean_file_name(file.filename)
    content = await L.read_upload(file)
    ext, content_type = L.check_upload(file_name, content, L.CERTIFICATE_TYPES, L.CERTIFICATE_REFUSED)
    pending = await L.store_file(db, team.id, ext, content, L.OWNERSHIP_DOCUMENT_DIR)
    try:
        O.set_document(event, pending, file_name, content_type, user)
        record_team_history(db, team.id, "asset.ownership_document_added", user, details=_about(item))
        await db.commit()
    except BaseException:
        pending.discard()
        raise
    pending.keep()
    return await _result(db, team, access, assets, item)


@router.get("/{team_id}/assets/{asset_id}/ownership/{event_id}/document")
async def download_document(team_id: int, asset_id: int, event_id: int, db: Db, user: Viewer):
    """The document's bytes, as an attachment named as uploaded, for team
    administrators and equipment managers. Never shown inline or cached; the
    type is the one stored at upload."""
    team, access, assets, item = await _staff_asset(db, team_id, asset_id, user, write=False)
    event = next((e for e in await O.load_events(db, team.id, item.id) if e.id == event_id), None)
    path = O.document_path(team.id, event) if event is not None else None
    if path is None or not path.is_file():
        raise HTTPException(404, DOCUMENT_NOT_FOUND)
    return FileResponse(path, media_type=event.document_content_type, headers={
        "Content-Disposition": L.content_disposition(event.document_file_name),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    })


# ========== DONATIONS ==========

async def _donation_target(db, team_id, asset_id, event_id, user):
    """(team, access, assets, item, the acquired row's original event, its history) for a donation write."""
    team, access, assets, item = await _staff_asset(db, team_id, asset_id, user, write=True)
    events = await O.load_events(db, team.id, item.id)
    event = _original(events, event_id)
    return team, access, assets, item, event, O.effective(events)


@router.post("/{team_id}/assets/{asset_id}/ownership/{event_id}/donation", response_model=S.TeamAssetDonationResponse,
             status_code=201)
async def add_donation(team_id: int, asset_id: int, event_id: int, data: S.TeamAssetDonationCreate, db: Db, user: Viewer):
    """Record that the row's item was donated: donor (a roster record, a name,
    or both), date received, description, condition, the value the donor
    stated, and whether Form 8283 Section B was signed or the donor stated
    $500 or less. On the row that recorded the item being acquired, once. It
    sets the item's acquisition to Donated (an item recorded as purchased,
    grant-funded, on loan or transferred in is refused)."""
    team, access, assets, item, event, history = await _donation_target(db, team_id, asset_id, event_id, user)
    step = next((s for s in history if s.id == event.id), None)
    if step is None or step.kind != "acquired":
        raise HTTPException(400, "A donation goes on the row that records the item being acquired.")
    if await O.donation_for(db, event.id) is not None:
        raise HTTPException(409, "A donation is already recorded on this row.")
    if item.acquired_how not in (None, "unknown", O.DONATED):
        raise HTTPException(400, f"This item is recorded as {O.HOW_LABELS[item.acquired_how].lower()}. "
                                 "Change how it was acquired to Donated first.")
    values = await O.settle_donor(db, team.id, data.model_dump())
    O.check_not_future(values["received_on"], today_utc(), "The date received")
    donation = TeamAssetDonation(team_id=team.id, asset_id=item.id, event_id=event.id, **values,
                                 created_at=O.now(), created_by_id=user.id, version=1)
    db.add(donation)
    if item.acquired_how != O.DONATED:
        item.acquired_how = O.DONATED
        item.version += 1
        item.updated_at, item.updated_by_id = O.now(), user.id
    await db.flush()
    owners = await O.team_owners(db, team.id)
    donee = O.donee_of(donation, history, owners)
    record_team_history(db, team.id, "asset.donation_recorded", user, details=O.donation_details(item, donee))
    await db.commit()
    return _donation_response(donation, item, history, owners)


@router.patch("/{team_id}/assets/{asset_id}/ownership/{event_id}/donation", response_model=S.TeamAssetDonationResponse)
async def update_donation(team_id: int, asset_id: int, event_id: int, data: S.TeamAssetDonationUpdate, db: Db,
                          user: Viewer):
    """Change the supplied fields at the donation's version (409 otherwise). A
    field sent as null is cleared where it may be. Changing the donor's roster
    record without a name takes the new record's name."""
    team, access, assets, item, event, history = await _donation_target(db, team_id, asset_id, event_id, user)
    donation = await _donation_of(db, event)
    check_version(donation, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    if "donor_membership_id" in values and "donor_name" not in values:
        values["donor_name"] = None
    if {"donor_membership_id", "donor_name"} & values.keys():
        merged = {"donor_membership_id": donation.donor_membership_id, "donor_name": donation.donor_name, **values}
        settled = await O.settle_donor(db, team.id, merged)
        values["donor_membership_id"], values["donor_name"] = settled["donor_membership_id"], settled["donor_name"]
    if "received_on" in values:
        O.check_not_future(values["received_on"], today_utc(), "The date received")
    changed = [f for f in O.DONATION_FIELDS if f in values and getattr(donation, f) != values[f]]
    for field in changed:
        setattr(donation, field, values[field])
    owners = await O.team_owners(db, team.id)
    if changed:
        donation.version += 1
        donation.updated_at, donation.updated_by_id = O.now(), user.id
        record_team_history(db, team.id, "asset.donation_changed", user,
                            details=O.donation_details(item, O.donee_of(donation, history, owners), fields=changed))
        await db.commit()
    return _donation_response(donation, item, history, owners)


@router.get("/{team_id}/assets/{asset_id}/ownership/{event_id}/donation/letter", response_model=S.TeamDonationLetter)
async def donation_letter(team_id: int, asset_id: int, event_id: int, db: Db, user: Viewer):
    """What the acknowledgment letter says, for a donation to an owner marked
    a nonprofit: the organization's name, EIN and address, the donor, the date
    received, a description of the property, and that no goods or services
    were provided in return (IRS Publication 1771, Rev. 11-2023, p. 3). It
    never carries a value, whatever the donor stated. Printing it records
    nothing: use acknowledgment-sent for that. Team administrators and
    equipment managers."""
    team, access, assets, item = await _staff_asset(db, team_id, asset_id, user, write=False)
    events = await O.load_events(db, team.id, item.id)
    event = _original(events, event_id)
    donation = await _donation_of(db, event)
    owner = O.donee_of(donation, O.effective(events), await O.team_owners(db, team.id))
    if owner is None or not owner.is_nonprofit:
        raise HTTPException(400, "The owner that received this is not marked as a nonprofit, so it has no acknowledgment letter.")
    return S.TeamDonationLetter(**O.letter(donation, owner))


@router.post("/{team_id}/assets/{asset_id}/ownership/{event_id}/donation/acknowledgment-sent",
             response_model=S.TeamAssetDonationResponse)
async def mark_acknowledgment_sent(team_id: int, asset_id: int, event_id: int, data: S.TeamDonationMark, db: Db,
                                   user: Viewer):
    """Record the day the acknowledgment letter was sent (today when `on` is
    left out; null clears it). The app sends nothing."""
    team, access, assets, item, event, history = await _donation_target(db, team_id, asset_id, event_id, user)
    donation = await _donation_of(db, event)
    check_version(donation, data.version)
    day = data.on if "on" in data.model_fields_set else today_utc()
    O.check_not_future(day, today_utc(), "The date sent")
    owners = await O.team_owners(db, team.id)
    if donation.acknowledgment_sent_on != day:
        donation.acknowledgment_sent_on = day
        donation.version += 1
        donation.updated_at, donation.updated_by_id = O.now(), user.id
        record_team_history(db, team.id, "asset.donation_acknowledged", user,
                            details=O.donation_details(item, O.donee_of(donation, history, owners),
                                                       cleared=day is None))
        await db.commit()
    return _donation_response(donation, item, history, owners)


@router.post("/{team_id}/assets/{asset_id}/ownership/{event_id}/donation/form-8282-filed",
             response_model=S.TeamAssetDonationResponse)
async def mark_form_8282_filed(team_id: int, asset_id: int, event_id: int, data: S.TeamDonationMark, db: Db,
                               user: Viewer):
    """Record the day Form 8282 was filed (today when `on` is left out; null
    clears it), which clears its Needs attention row. Refused when no Form
    8282 is due for this donation. The app files nothing."""
    team, access, assets, item, event, history = await _donation_target(db, team_id, asset_id, event_id, user)
    donation = await _donation_of(db, event)
    check_version(donation, data.version)
    day = data.on if "on" in data.model_fields_set else today_utc()
    O.check_not_future(day, today_utc(), "The date filed")
    if day is not None and O.form_8282_due_on(donation, O.disposal_of(history)) is None:
        raise HTTPException(400, "No Form 8282 is due for this donation.")
    owners = await O.team_owners(db, team.id)
    if donation.form_8282_filed_on != day:
        donation.form_8282_filed_on = day
        donation.version += 1
        donation.updated_at, donation.updated_by_id = O.now(), user.id
        record_team_history(db, team.id, "asset.donation_form_filed", user,
                            details=O.donation_details(item, O.donee_of(donation, history, owners), cleared=day is None))
        await db.commit()
    return _donation_response(donation, item, history, owners)


# ========== GIVE TO THE TEAM ==========

@router.post("/{team_id}/members/{membership_id}/equipment/{item_id}/give-to-team",
             response_model=S.TeamGiveToTeamResult, status_code=201)
async def give_to_team(team_id: int, membership_id: int, item_id: int, data: S.TeamGiveToTeam, db: Db, user: Viewer):
    """Give a member's own item to the team, in one transaction: it becomes a
    team item (its category mapped to the register's, its make and model and
    serial carried over), recorded as acquired by the owner chosen from the
    team's list and donated by the member, received today; and it comes off
    the member's list. An item a station uses is refused with 409 naming the
    stations, unless unlink_stations is true. A teammate (who must confirm) or
    equipment staff over their record; where the item is held does not change:
    it stays with the member who gave it."""
    team, access, member, _, _, target = await _member(db, team_id, membership_id, user, write=True)
    if not A.may_give_equipment_to_team(access, target):
        raise HTTPException(403, "You do not have permission for this member action.")
    item = await _item(db, member, item_id)
    check_version(item, data.version)
    owners = await O.team_owners(db, team.id)
    owner = O.check_owner_choice(owners, data.owner_id, staff=A.may_see_ownership_records(access))
    used, _stations = await stations_using(db, item, member)
    if used and not data.unlink_stations:
        names = ", ".join(station["name"] for station in used)
        raise HTTPException(409, f"This item is used by {names}. Remove it from those stations first, or confirm "
                                 "that it can come off them.")
    today, stamp = today_utc(), O.now()
    donor = await O.member_label(db, team.id, member.id) or "Team member"
    assets = await R.team_assets(db, team.id)
    teammate = member.stage in TEAMMATE_STAGES
    asset = TeamAsset(
        team_id=team.id, name=item.make_model[:200], category=O.MEMBER_CATEGORY.get(item.category, "other"),
        model=item.make_model[:100], serial_number=(item.serial or "")[:100] or None,
        condition="out_of_service" if item.status == "out_of_service" else "unknown", status="in_service",
        held_by_membership_id=member.id if teammate else None, held_since=today if teammate else None,
        acquired_how=O.DONATED, acquired_on=today, acquired_from=donor[:200], created_by_id=user.id, created_at=stamp)
    db.add(asset)
    await db.flush()
    assets[asset.id] = asset
    to = C.register_reading(asset)
    await C.apply(db, team.id, user, assets, {}, asset, "initial", to,
                  happened_at=C.day_start(today) if to.kind == "member" else stamp)
    record_team_history(db, team.id, "asset.added", user, details=_about(asset))
    row = await O.record(db, team.id, user, assets, owners, asset,
                         {"kind": "acquired", "to_owner_id": owner.id, "happened_on": today}, today=today, touch=False)
    record_team_history(db, team.id, "asset.ownership_acquired", user, details=_about(asset, owner=owner.name))
    donation = TeamAssetDonation(
        team_id=team.id, asset_id=asset.id, event_id=row.id, donor_membership_id=member.id, donor_name=donor,
        received_on=today, description=item.make_model, condition=None, created_at=stamp, created_by_id=user.id,
        version=1)
    db.add(donation)
    await db.flush()
    record_team_history(db, team.id, "asset.donation_recorded", user, details=O.donation_details(asset, owner))
    # The personal item comes off their list, and off every station that used it.
    await remove_item(db, team, member, item, user, unlink_stations=data.unlink_stations)
    await db.commit()
    return S.TeamGiveToTeamResult(asset=_ref(asset), donation_id=donation.id)


# ========== REPORTS ==========

def _csv(team, rows, columns, name) -> Response:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(columns)
    writer.writerows([spreadsheet_cell(value) for value in row] for row in rows)
    return Response(buffer.getvalue().encode("utf-8-sig"), media_type="text/csv", headers=download_headers(team, name))


@router.get("/{team_id}/asset-reports/by-owner")
async def assets_by_owner_report(team_id: int, db: Db, user: Viewer):
    """Every item, retired and disposed ones too, by owner (a disposed item
    under the owner it left), as a spreadsheet: item, category, make, model,
    serial, tag, owner, how and when acquired, cost, replacement value,
    insured, funding source, award number, federal share, last inventory,
    status, disposal date and price. For the club's insurer and its own books.
    Team administrators and equipment managers."""
    team, access = await _team_for(db, team_id, user, A.may_see_ownership_records)
    assets = await R.team_assets(db, team.id)
    rows = O.by_owner_rows(list(assets.values()), await O.team_owners(db, team.id), await O.team_histories(db, team.id))
    record_team_history(db, team.id, "team.asset_report_exported", user, details={"report": "by_owner", "rows": len(rows)})
    await db.commit()
    return _csv(team, rows, O.BY_OWNER_COLUMNS, "equipment-by-owner-{day}.csv")


@router.get("/{team_id}/asset-reports/donations")
async def donations_report(team_id: int, db: Db, user: Viewer, year: Annotated[int | None, Query(ge=1900, le=2200)] = None):
    """Donations received in a year (this year when none is given), by date:
    donor, date received, description, the value the donor stated if any, the
    owner that received it, and the day its acknowledgment was sent. Team
    administrators and equipment managers."""
    team, access = await _team_for(db, team_id, user, A.may_see_ownership_records)
    year = year or today_utc().year
    donations = (await db.scalars(select(TeamAssetDonation).where(TeamAssetDonation.team_id == team.id))).all()
    rows = O.donation_rows(donations, await O.team_histories(db, team.id), await O.team_owners(db, team.id), year)
    record_team_history(db, team.id, "team.asset_report_exported", user,
                        details={"report": "donations", "year": year, "rows": len(rows)})
    await db.commit()
    return _csv(team, rows, O.DONATION_COLUMNS, f"donations-{year}-{{day}}.csv")
