"""Served agencies: the agencies a team works for and the people there
(TEAM-ACTIVATION-CALLOUTS.md 5.14: "a served-agency record with mission
scope, agreement/procedure reference and review date, primary/alternate
agency contacts"; TEAM-ROSTER-DATA-POINTS.md "Agreements with served
agencies").

Who reads and changes them is in access.py (may_see_agencies,
may_see_agency_notes, may_manage_agencies); routers/teams_agencies.py is the
only writer.

Decided rules (Brad, 2026-12-10):
- A contact is a person at the agency, never a team member. Contacts are
  on their own list beside the roster: no roster count, export, readiness
  check, member email or outreach reads this table.
- At most one primary contact per agency. Making a contact primary moves
  the agency's earlier primary to alternate (set_primary), so the rule
  holds without asking the editor to clear the old one first.
- Removing a contact deletes it: it is not a custody record. An agency is
  archived instead, and keeps its contacts.
- History rows name the agency and the contact by name only, never a
  phone, email, note or agreement.
- Who may activate the team is a contact marked may_activate, or typed
  (activation_by). The team's own people who may accept a request are roster
  records (TeamAgencyAcceptor). These are records of what was agreed: no
  access rule reads them.
"""
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import delete, select

from app.teams.constants import TEAMMATE_STAGES
from app.teams.people import display_callsign, display_name

# ========== FIXED LISTS ==========
# Stored values, in the order the app shows them (frontend/src/utils/teamAgencies.ts).
AGENCY_KINDS = ("emergency_management", "public_safety", "health_hospital", "shelter_relief", "government", "other")
CONTACT_ROLES = ("primary", "alternate")
AGENCY_FIELDS = ("name", "kind", "agreement", "agreement_review_on", "activation_by", "mission_scope",
                 "reporting_chain", "notes")
CONTACT_FIELDS = ("name", "title", "contact_role", "may_activate", "phone", "phone_alt", "email", "notes")


def now():
    return datetime.now(timezone.utc)


# ========== READS ==========

async def team_agencies(db, team_id, *, include_archived: bool):
    """The team's agencies, by name, each with its contacts in order:
    [(agency, [contacts])]."""
    from app.models import TeamServedAgency
    query = select(TeamServedAgency).where(TeamServedAgency.team_id == team_id)
    if not include_archived:
        query = query.where(TeamServedAgency.archived_at.is_(None))
    agencies = (await db.execute(query)).scalars().all()
    contacts = await _contacts_by_agency(db, [a.id for a in agencies])
    agencies = sorted(agencies, key=lambda a: (a.archived_at is not None, a.name.casefold(), a.id))
    return [(agency, contacts.get(agency.id, [])) for agency in agencies]


async def _contacts_by_agency(db, agency_ids):
    from app.models import TeamAgencyContact
    if not agency_ids:
        return {}
    rows = (await db.execute(
        select(TeamAgencyContact).where(TeamAgencyContact.agency_id.in_(agency_ids))
    )).scalars().all()
    grouped = {}
    for contact in sorted(rows, key=contact_sort_key):
        grouped.setdefault(contact.agency_id, []).append(contact)
    return grouped


async def agency_contacts(db, agency):
    return (await _contacts_by_agency(db, [agency.id])).get(agency.id, [])


async def acceptors_by_agency(db, agency_ids) -> dict:
    """{agency id: [the team's people who may accept its requests]}, by name.
    Someone who has left the team is not listed."""
    from app.models import TeamAgencyAcceptor, TeamMemberProfile, TeamMembership, User
    if not agency_ids:
        return {}
    rows = await db.execute(
        select(TeamAgencyAcceptor.agency_id, TeamMembership, User, TeamMemberProfile)
        .join(TeamMembership, TeamMembership.id == TeamAgencyAcceptor.membership_id)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamAgencyAcceptor.agency_id.in_(agency_ids), TeamMembership.stage.in_(TEAMMATE_STAGES)))
    grouped = {}
    for agency_id, member, user, profile in rows:
        grouped.setdefault(agency_id, []).append({
            "membership_id": member.id, "name": display_name(member, user, profile),
            "callsign": display_callsign(member, user, profile)})
    for people in grouped.values():
        people.sort(key=lambda p: ((p["name"] or p["callsign"] or "").casefold(), p["membership_id"]))
    return grouped


async def archived_count(db, team_id) -> int:
    from sqlalchemy import func
    from app.models import TeamServedAgency
    return await db.scalar(select(func.count(TeamServedAgency.id)).where(
        TeamServedAgency.team_id == team_id, TeamServedAgency.archived_at.is_not(None)))


def contact_sort_key(contact):
    return (contact.sort_order, contact.id)


# ========== RESPONSES ==========

def contact_response(contact, *, notes: bool) -> dict:
    return {
        "id": contact.id, "name": contact.name, "title": contact.title, "contact_role": contact.contact_role,
        "may_activate": contact.may_activate,
        "phone": contact.phone, "phone_alt": contact.phone_alt, "email": contact.email,
        "notes": contact.notes if notes else None, "sort_order": contact.sort_order, "version": contact.version,
    }


def agency_response(agency, contacts, *, notes: bool, acceptors=None) -> dict:
    """One agency as the list sends it. notes: whether this viewer reads the
    notes and the agreement (access.may_see_agency_notes). acceptors: null for
    a viewer who may not see the team's directory."""
    return {
        "id": agency.id, "name": agency.name, "kind": agency.kind,
        "activation_by": agency.activation_by, "mission_scope": agency.mission_scope,
        "reporting_chain": agency.reporting_chain, "acceptors": acceptors,
        "agreement": agency.agreement if notes else None,
        "agreement_review_on": agency.agreement_review_on if notes else None,
        "notes": agency.notes if notes else None,
        "archived": agency.archived_at is not None,
        "contacts": [contact_response(c, notes=notes) for c in contacts],
        "created_at": agency.created_at, "updated_at": agency.updated_at, "version": agency.version,
    }


# ========== HISTORY DETAILS ==========
# Names only: never a phone, an email, a note or the agreement.

def agency_details(agency, **extra) -> dict:
    return {"agency_id": agency.id, "name": agency.name, **extra}


def contact_details(agency, contact, **extra) -> dict:
    return {"agency_id": agency.id, "agency": agency.name, "contact_id": contact.id, "name": contact.name, **extra}


# ========== WRITES ==========
# Each adds to the caller's transaction. The caller checks permission and
# versions first, and writes the history row.

def touch(row, actor):
    row.version += 1
    row.updated_at = now()
    row.updated_by_id = actor.id


def apply_changes(row, values, fields) -> list[str]:
    """Write the fields in `values` that differ; return their names."""
    changed = [f for f in fields if f in values and getattr(row, f) != values[f]]
    for field in changed:
        setattr(row, field, values[field])
    return changed


def set_primary(contacts, chosen, actor) -> list:
    """Make `chosen` the agency's only primary: any other primary becomes
    alternate. Returns the contacts moved, for the caller's history."""
    moved = []
    for other in contacts:
        if other.id != chosen.id and other.contact_role == "primary":
            other.contact_role = "alternate"
            touch(other, actor)
            moved.append(other)
    return moved


async def set_acceptors(db, agency, membership_ids) -> bool:
    """Replace who may accept the agency's requests. Each must be a teammate.
    Returns whether the list changed."""
    from app.models import TeamAgencyAcceptor, TeamMembership
    wanted = set(membership_ids)
    known = set(await db.scalars(select(TeamMembership.id).where(
        TeamMembership.id.in_(wanted), TeamMembership.team_id == agency.team_id,
        TeamMembership.stage.in_(TEAMMATE_STAGES)))) if wanted else set()
    if known != wanted:
        raise HTTPException(422, "Choose people who are on the team.")
    held = set(await db.scalars(select(TeamAgencyAcceptor.membership_id).where(
        TeamAgencyAcceptor.agency_id == agency.id)))
    if held == wanted:
        return False
    if held - wanted:
        await db.execute(delete(TeamAgencyAcceptor).where(
            TeamAgencyAcceptor.agency_id == agency.id, TeamAgencyAcceptor.membership_id.in_(held - wanted)))
    db.add_all(TeamAgencyAcceptor(agency_id=agency.id, membership_id=mid) for mid in sorted(wanted - held))
    return True
