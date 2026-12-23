"""The agencies a team serves and the people there (app/teams/agencies.py;
TEAM-ACTIVATION-CALLOUTS.md 5.14).

Every read goes through access.may_see_agencies, and notes and the
agreement only through access.may_see_agency_notes. Every write goes through
access.may_manage_agencies under the team's write lock, and takes the
version of the agency or contact it changes (409 when someone else changed
it first). An agency or contact of another team answers 404.

History rows name the agency and the contact only, never a phone, an email,
a note or the agreement.
"""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app import schemas as S
from app.models import TeamAgencyContact, TeamServedAgency
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A
from app.teams import agencies as R
from app.teams.history import record_team_history
from app.teams.members import check_version

router = APIRouter()

AGENCY_NOT_FOUND = "Agency not found."
CONTACT_NOT_FOUND = "Contact not found."
ARCHIVED = "This agency is archived. Restore it before changing it."


# ========== LOADING ==========

async def _agency(db, team_id, agency_id) -> TeamServedAgency:
    agency = await db.scalar(select(TeamServedAgency).where(
        TeamServedAgency.id == agency_id, TeamServedAgency.team_id == team_id))
    if agency is None:
        raise HTTPException(404, AGENCY_NOT_FOUND)
    return agency


def _contact(contacts, contact_id) -> TeamAgencyContact:
    contact = next((c for c in contacts if c.id == contact_id), None)
    if contact is None:
        raise HTTPException(404, CONTACT_NOT_FOUND)
    return contact


async def _managed_agency(db, team_id, agency_id, user, *, open_only=True):
    team, access = await _team_for(db, team_id, user, A.may_manage_agencies, write=True)
    agency = await _agency(db, team.id, agency_id)
    if open_only and agency.archived_at is not None:
        raise HTTPException(400, ARCHIVED)
    return team, access, agency


async def _acceptors(db, access, agency_ids):
    """A function from an agency id to its acceptors as this viewer may see them."""
    if not A.may_see_directory(access):
        return lambda _: None
    found = await R.acceptors_by_agency(db, agency_ids)
    return lambda agency_id: found.get(agency_id, [])


async def _response(db, access, agency) -> S.TeamAgencyResponse:
    contacts = await R.agency_contacts(db, agency)
    acceptors = await _acceptors(db, access, [agency.id])
    return S.TeamAgencyResponse(**R.agency_response(agency, contacts, notes=A.may_see_agency_notes(access),
                                                    acceptors=acceptors(agency.id)))


# ========== READS ==========

@router.get("/{team_id}/agencies", response_model=S.TeamAgencyList)
async def list_agencies(team_id: int, db: Db, user: Viewer,
                        include_archived: Annotated[bool, Query()] = False):
    """The team's agencies by name, each with its contacts in order.
    Archived agencies only with include_archived (listed after the others).
    Teammates and staff; notes and the agreement for staff only. Strangers,
    applicants, former members, section leadership and signed-out visitors
    get 403 (404 for a hidden team)."""
    team, access = await _team_for(db, team_id, user, A.may_see_agencies)
    notes = A.may_see_agency_notes(access)
    rows = await R.team_agencies(db, team.id, include_archived=include_archived)
    acceptors = await _acceptors(db, access, [agency.id for agency, _ in rows])
    response = S.TeamAgencyList(
        agencies=[S.TeamAgencyResponse(**R.agency_response(a, c, notes=notes, acceptors=acceptors(a.id))) for a, c in rows],
        may_manage=A.may_manage_agencies(access), may_see_notes=notes,
        archived_count=await R.archived_count(db, team.id),
    )
    if A.note_support_read(db, access, user, team, "served agencies", rule=A.may_see_agencies):
        await db.commit()
    return response


# ========== AGENCIES ==========

@router.post("/{team_id}/agencies", response_model=S.TeamAgencyResponse, status_code=201)
async def add_agency(team_id: int, data: S.TeamAgencyCreate, db: Db, user: Viewer):
    """Add an agency. Request: name, kind, and optionally agreement,
    agreement_review_on, activation_by, mission_scope, reporting_chain,
    acceptor_ids (team members, by membership id) and notes. Response: the
    agency, with no contacts."""
    team, access = await _team_for(db, team_id, user, A.may_manage_agencies, write=True)
    agency = TeamServedAgency(team_id=team.id, **data.model_dump(exclude={"acceptor_ids"}), created_at=R.now(), created_by_id=user.id,
                              version=1)
    db.add(agency)
    await db.flush()
    await R.set_acceptors(db, agency, data.acceptor_ids or [])
    record_team_history(db, team.id, "agency.added", user, details=R.agency_details(agency))
    await db.commit()
    return await _response(db, access, agency)


@router.patch("/{team_id}/agencies/{agency_id}", response_model=S.TeamAgencyResponse)
async def update_agency(team_id: int, agency_id: int, data: S.TeamAgencyUpdate, db: Db, user: Viewer):
    """Change the supplied fields at the agency's version (409 otherwise).
    A field sent as null is cleared; one left out stays."""
    team, access, agency = await _managed_agency(db, team_id, agency_id, user)
    check_version(agency, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    changed = R.apply_changes(agency, values, R.AGENCY_FIELDS)
    if "acceptor_ids" in values and await R.set_acceptors(db, agency, values["acceptor_ids"]):
        changed.append("acceptors")
    if changed:
        R.touch(agency, user)
        record_team_history(db, team.id, "agency.changed", user, details=R.agency_details(agency, fields=changed))
        await db.commit()
    return await _response(db, access, agency)


@router.post("/{team_id}/agencies/{agency_id}/archive", response_model=S.TeamAgencyResponse)
async def archive_agency(team_id: int, agency_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Take an agency off the list. It is kept, with its contacts, and can be restored."""
    team, access, agency = await _managed_agency(db, team_id, agency_id, user, open_only=False)
    check_version(agency, data.version)
    if agency.archived_at is None:
        agency.archived_at, agency.archived_by_id = R.now(), user.id
        R.touch(agency, user)
        record_team_history(db, team.id, "agency.archived", user, details=R.agency_details(agency))
        await db.commit()
    return await _response(db, access, agency)


@router.post("/{team_id}/agencies/{agency_id}/restore", response_model=S.TeamAgencyResponse)
async def restore_agency(team_id: int, agency_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Bring an archived agency back to the list, as it was."""
    team, access, agency = await _managed_agency(db, team_id, agency_id, user, open_only=False)
    check_version(agency, data.version)
    if agency.archived_at is not None:
        agency.archived_at = agency.archived_by_id = None
        R.touch(agency, user)
        record_team_history(db, team.id, "agency.restored", user, details=R.agency_details(agency))
        await db.commit()
    return await _response(db, access, agency)


# ========== CONTACTS ==========

def _note_moved(db, team, user, agency, moved):
    """A contact set_primary moved from primary to alternate."""
    for other in moved:
        record_team_history(db, team.id, "agency.contact_changed", user,
                            details=R.contact_details(agency, other, fields=["contact_role"]))


@router.post("/{team_id}/agencies/{agency_id}/contacts", response_model=S.TeamAgencyResponse, status_code=201)
async def add_contact(team_id: int, agency_id: int, data: S.TeamAgencyContactCreate, db: Db, user: Viewer):
    """Add a person at the agency, last in its list. Request: name, and
    optionally title, contact_role (primary or alternate), may_activate,
    phone, phone_alt, email and notes. A new primary makes the earlier primary
    alternate. Response: the agency with its contacts."""
    team, access, agency = await _managed_agency(db, team_id, agency_id, user)
    contacts = await R.agency_contacts(db, agency)
    contact = TeamAgencyContact(agency_id=agency.id, **data.model_dump(), created_at=R.now(), created_by_id=user.id,
                                sort_order=max((c.sort_order for c in contacts), default=-1) + 1, version=1)
    db.add(contact)
    await db.flush()
    moved = R.set_primary(contacts, contact, user) if contact.contact_role == "primary" else []
    record_team_history(db, team.id, "agency.contact_added", user, details=R.contact_details(agency, contact))
    _note_moved(db, team, user, agency, moved)
    await db.commit()
    return await _response(db, access, agency)


@router.patch("/{team_id}/agencies/{agency_id}/contacts/{contact_id}", response_model=S.TeamAgencyResponse)
async def update_contact(team_id: int, agency_id: int, contact_id: int, data: S.TeamAgencyContactUpdate,
                         db: Db, user: Viewer):
    """Change the supplied fields at the contact's version (409 otherwise).
    Making a contact primary makes the earlier primary alternate."""
    team, access, agency = await _managed_agency(db, team_id, agency_id, user)
    contacts = await R.agency_contacts(db, agency)
    contact = _contact(contacts, contact_id)
    check_version(contact, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    changed = R.apply_changes(contact, values, R.CONTACT_FIELDS)
    if changed:
        R.touch(contact, user)
        moved = R.set_primary(contacts, contact, user) if "contact_role" in changed and contact.contact_role == "primary" else []
        record_team_history(db, team.id, "agency.contact_changed", user,
                            details=R.contact_details(agency, contact, fields=changed))
        _note_moved(db, team, user, agency, moved)
        await db.commit()
    return await _response(db, access, agency)


@router.delete("/{team_id}/agencies/{agency_id}/contacts/{contact_id}", response_model=S.TeamAgencyResponse)
async def remove_contact(team_id: int, agency_id: int, contact_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Delete a contact at its version. It is not kept: a contact is not a custody record."""
    team, access, agency = await _managed_agency(db, team_id, agency_id, user)
    contact = _contact(await R.agency_contacts(db, agency), contact_id)
    check_version(contact, data.version)
    details = R.contact_details(agency, contact)
    await db.delete(contact)
    record_team_history(db, team.id, "agency.contact_removed", user, details=details)
    await db.commit()
    return await _response(db, access, agency)


@router.put("/{team_id}/agencies/{agency_id}/contacts/order", response_model=S.TeamAgencyResponse)
async def order_contacts(team_id: int, agency_id: int, data: S.TeamAgencyContactOrder, db: Db, user: Viewer):
    """Set the order of the agency's contacts. ids must name every contact
    once (409 when the list changed since it was read)."""
    team, access, agency = await _managed_agency(db, team_id, agency_id, user)
    contacts = {c.id: c for c in await R.agency_contacts(db, agency)}
    if len(data.ids) != len(set(data.ids)) or set(data.ids) != set(contacts):
        raise HTTPException(409, "The contacts changed since you loaded them. Reload and try again.")
    moved = False
    for position, contact_id in enumerate(data.ids):
        if contacts[contact_id].sort_order != position:
            contacts[contact_id].sort_order = position
            contacts[contact_id].version += 1
            moved = True
    if moved:
        record_team_history(db, team.id, "agency.changed", user, details=R.agency_details(agency, fields=["contact_order"]))
        await db.commit()
    return await _response(db, access, agency)
