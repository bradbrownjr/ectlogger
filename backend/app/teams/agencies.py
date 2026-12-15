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
- Activation authority, approved delegates and the reporting chain are
  callouts (M5), not this slice.
"""
from datetime import datetime, timezone

from sqlalchemy import select

# ========== FIXED LISTS ==========
# Stored values, in the order the app shows them (frontend/src/utils/teamAgencies.ts).
AGENCY_KINDS = ("emergency_management", "public_safety", "health_hospital", "shelter_relief", "government", "other")
CONTACT_ROLES = ("primary", "alternate")
AGENCY_FIELDS = ("name", "kind", "agreement", "agreement_review_on", "notes")
CONTACT_FIELDS = ("name", "title", "contact_role", "phone", "phone_alt", "email", "notes")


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
        "phone": contact.phone, "phone_alt": contact.phone_alt, "email": contact.email,
        "notes": contact.notes if notes else None, "sort_order": contact.sort_order, "version": contact.version,
    }


def agency_response(agency, contacts, *, notes: bool) -> dict:
    """One agency as the list sends it. notes: whether this viewer reads the
    notes and the agreement (access.may_see_agency_notes)."""
    return {
        "id": agency.id, "name": agency.name, "kind": agency.kind,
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
