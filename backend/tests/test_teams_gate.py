"""M1-G gate: every Teams route, probed directly through the API.

TEAM-MANAGEMENT-NOTES.md section 7 and the Release and Validation Checklist:
"Test permission boundaries through direct API requests ... include revoked
grants and altered team/unit identifiers", and "Do not rely on hidden buttons
or a team ID supplied by the browser as authorization."

For every route under /api/teams (read from the app itself, so a new route
fails here until it has a case), one test:

1. Another team's administrator, with every id from team B: refused, no
   private value of team B in the answer, and team B's records unchanged.
2. The same administrator on their own team's URL with team B's record ids
   (an altered identifier): refused, team B unchanged.
3. People a grant or stage must not empower on team B: a revoked roster
   manager, an administrator grant held at the historical or interested
   stage (lifecycle suppression), a plain member, a signed-in stranger, a
   unit manager acting outside their unit, and a site administrator in admin
   mode (read-only support access). None may write; none but the support
   administrator reads a private value.
4. The right person: the same request succeeds. That is what makes 1-3 mean
   something: they were refused for who sent them, not for a bad request.
   After it, no account's site role changed and no net permission appeared
   (M1 exit: "no team action changes unrelated account/net permissions").
"""
import hashlib
import json
from urllib.parse import quote
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Awaitable, Callable, Dict, Optional

import pytest
from sqlalchemy import delete, func, select, update

from tests import exercise_gate_cases, incident_gate_cases
from tests import meeting_attendance_gate_cases
from tests import announcement_gate_cases, binder_gate_cases, callout_gate_cases, county_gate_cases, coverage_gate_cases, guide_gate_cases, procedure_gate_cases, radio_plan_gate_cases, sweep_gate_cases, texting_gate_cases
from app.database import Base
from app.main import app
from app.models import (
    LibraryReference, Net, NetRole, Team, TeamAsset, TeamAssetCustodyEvent, TeamAssetDonation, TeamAssetOwner,
    TeamAssetOwnershipEvent, TeamCustomField, TeamCustomValue, TeamLibraryFile, TeamLibraryItem, TeamLibraryPageVersion, TeamApplication, TeamAppointment, TeamChangeRequest, TeamGrant, TeamMemberInvite,
    TeamMemberProfile, TeamMembership, TeamPolicySetting, TeamSectionLink, TeamStationCombination, TeamStationConfig,
    TeamStationTest, TeamUnit, TeamUnitAssignment, TeamIssuedItem,
    TeamLocation, TeamMemberEquipment, TeamSavedView, TeamStationEquipment, TeamServedAgency, TeamAgencyContact, TeamTrainingCourse, TeamTrainingLevelRecord, TeamTrainingRecord,
    TeamTrainingRequirement,
    TemplateStaff, User, UserRole,
)
from app.teams import library as library_files
from app.teams.service import create_team
from app.auth import create_access_token

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)

# Values only team B's staff (and support access) may ever read.
SECRETS = (meeting_attendance_gate_cases.SECRET, *exercise_gate_cases.SECRETS, *incident_gate_cases.SECRETS, *callout_gate_cases.SECRETS, *announcement_gate_cases.SECRETS, *coverage_gate_cases.SECRETS, *county_gate_cases.SECRETS, *procedure_gate_cases.SECRETS, *radio_plan_gate_cases.SECRETS, *texting_gate_cases.SECRETS, "tag-place-b-secret", "planned-place-b-secret", "planned-details-b-secret", "tag-device-b-secret", "guide-problem-b-secret", "b-secret@example.com", "207-555-0199", "staff-note-b-secret", "b-open@example.com", "b-held@example.com",
           "library-staff-title", "library-staff-body", "library-file-bytes", "asset-serial-b-secret",
           "asset-note-b-secret", "station-note-b-secret", "custom-staff-secret", "issued-note-b-secret",
           "ISSUED-NUMBER-B-SECRET", "agency-note-b-secret", "agency-contact-note-b-secret", "AGENCY-MOU-B-SECRET",
           "training-note-b-secret", "TRAINING-CERT-B-SECRET", "training-level-comment-b-secret",
           "station-test-note-b-secret", "station-test-endpoint-b-secret", "training-certificate-file-bytes",
           "training-certificate-name-b-secret", "EQUIPMENT-SERIAL-B-SECRET", "equipment-note-b-secret", "saved-view-b-secret",
           "location-address-b-secret", "LOCATION-COORDS-B-SECRET", "location-note-b-secret", "LOCATION-DETAIL-B-SECRET",
           "Location Unstaffed B Secret", "custody-note-b-secret",
           # Owners, acquisition, ownership rows, donations and documents: team admin and equipment manager only.
           "00-0000042", "owner-address-b-secret", "owner-note-b-secret", "insured-note-b-secret",
           "acquired-from-b-secret", "funding-source-b-secret", "ownership-note-b-secret", "donor-name-b-secret",
           "donor-address-b-secret", "ownership-document-bytes", "ownership-document-name-b-secret",
           "disposal-note-b-secret", "maintenance-procedure-b-secret", "maintenance-finding-b-secret",
           "maintenance-evidence-b-secret", "sweep-summary-b-secret", "sweep-setup-b-secret")



# ========== THE WORLD ==========

@dataclass
class World:
    users: Dict[str, User] = field(default_factory=dict)
    a: Team = None
    b: Team = None
    s: Team = None
    ids: Dict[str, int] = field(default_factory=dict)  # team B's objects by name
    uid: Dict[str, int] = field(default_factory=dict)  # account ids, safe after expire_all
    A: int = 0
    B: int = 0
    S: int = 0
    tokens: Dict[str, str] = field(default_factory=dict)


async def _user(db, key, role=UserRole.USER, **extra):
    user = User(email=f"{key}@example.com", callsign=f"N1{key[:3].upper()}{len(key)}", name=key.replace("_", " ").title(),
                role=role, is_active=True, schedule_age_bypass=True, **extra)
    # Early access, so the POST /api/teams probes reach the route instead of
    # the new-account limits (tests/test_team_creation_limits.py covers those).
    db.add(user)
    await db.flush()
    return user


async def _membership(db, team, user=None, stage="active", **profile):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage,
                            stage_changed_at=NOW, created_at=NOW)
    if stage == "historical":
        member.historical_disposition, member.historical_on = "left", date(2024, 1, 1)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, email_mode="account" if user else "own", **profile))
    await db.flush()
    return member


def _grant(db, member, kind, unit=None, revoked=False):
    db.add(TeamGrant(membership_id=member.id, kind=kind, unit_id=unit.id if unit else None, granted_at=NOW,
                     revoked_at=NOW if revoked else None))


def _invite(db, member, email, token, **values):
    db.add(TeamMemberInvite(membership_id=member.id, email=email, token_hash=hashlib.sha256(token.encode()).hexdigest(),
                            sent_at=NOW, expires_at=NOW + timedelta(days=14), **values))


async def build(db) -> World:
    w = World()
    for key in ("a_admin", "b_admin", "s_admin", "b_unit_mgr", "b_member", "b_revoked", "b_hist_admin",
                "b_interested_admin", "b_applicant", "b_pending", "stranger", "claimant", "b_open_owner"):
        w.users[key] = await _user(db, key)
    w.users["site_admin"] = await _user(db, "site_admin", role=UserRole.ADMIN, mfa_enabled=True)
    # The invited address belongs to this account, so its claim links at once.
    w.users["b_open_owner"].email = "b-open@example.com"

    w.a = await create_team(db, w.users["a_admin"], name="Team A")
    w.b = await create_team(db, w.users["b_admin"], name="Team B")
    w.s = await create_team(db, w.users["s_admin"], name="Section S", kind="section")
    for team in (w.a, w.b, w.s):
        team.discoverable = True
    await db.flush()
    w.A, w.B, w.S = w.a.id, w.b.id, w.s.id
    w.uid = {key: user.id for key, user in w.users.items()}

    b = w.b
    north = TeamUnit(team_id=b.id, name="North", level=1, sort_order=1, created_at=NOW)
    south = TeamUnit(team_id=b.id, name="South", level=1, sort_order=2, created_at=NOW)
    spare = TeamUnit(team_id=b.id, name="Spare", level=1, sort_order=3, created_at=NOW)
    db.add_all([north, south, spare])
    await db.flush()

    # A record outside the unit manager's unit, holding every private value.
    south_rec = await _membership(db, b, first_name="Sue", last_name="South", callsign="N1SUE",
                                  email="b-secret@example.com", phone_cell="207-555-0199",
                                  staff_note="staff-note-b-secret", share_with_team=False)
    db.add(TeamUnitAssignment(membership_id=south_rec.id, unit_id=south.id, is_primary=True, created_at=NOW))
    db.add(TeamAppointment(membership_id=south_rec.id, title="Secretary", created_at=NOW))
    # A title an import added, waiting for a team administrator's review.
    db.add(TeamAppointment(membership_id=south_rec.id, title="Imported EC", pending_since=NOW, created_at=NOW))
    station = TeamStationConfig(membership_id=south_rec.id, kind="home", name="Home station", bands='["2m"]',
                                modes='["FM voice"]', power_sources="[]", notes="station-note-b-secret", created_at=NOW)
    db.add(station)
    await db.flush()
    combination = TeamStationCombination(station_id=station.id, band="2m", mode="FM voice", function="relay",
                                         created_at=NOW)
    db.add(combination)
    await db.flush()
    station_test = TeamStationTest(station_id=station.id, combination_id=combination.id, tested_on=NOW.date(),
                                   result="worked", endpoint="station-test-endpoint-b-secret",
                                   notes="station-test-note-b-secret", status="reported", setup="{}",
                                   created_at=NOW, version=1)
    db.add(station_test)
    # Member equipment: one item a station uses (its serial and note are private), one unused.
    equipment = TeamMemberEquipment(membership_id=south_rec.id, category="radio", make_model="Yaesu FT-991A",
                                    serial="EQUIPMENT-SERIAL-B-SECRET", note="equipment-note-b-secret",
                                    status="in_service", confirmed_on=NOW.date(), created_at=NOW, version=1)
    spare_item = TeamMemberEquipment(membership_id=south_rec.id, category="antenna", make_model="Spare dipole",
                                     status="in_service", confirmed_on=NOW.date(), created_at=NOW, version=1)
    db.add_all([equipment, spare_item])
    await db.flush()
    db.add(TeamStationEquipment(station_id=station.id, equipment_id=equipment.id))
    issued = TeamIssuedItem(membership_id=south_rec.id, kind="id_badge", number="ISSUED-NUMBER-B-SECRET",
                            note="issued-note-b-secret", created_at=NOW, version=1)
    db.add(issued)
    open_rec = await _membership(db, b, first_name="Olive", last_name="Open", email="b-open@example.com")
    held_rec = await _membership(db, b, first_name="Hal", last_name="Held", email="b-held@example.com")
    hist_rec = await _membership(db, b, stage="historical", first_name="Hank", last_name="Former",
                                 email="b-secret@example.com", phone_cell="207-555-0199")
    member = await _membership(db, b, w.users["b_member"])
    db.add(TeamUnitAssignment(membership_id=member.id, unit_id=north.id, is_primary=True, created_at=NOW))
    unit_mgr = await _membership(db, b, w.users["b_unit_mgr"])
    db.add(TeamUnitAssignment(membership_id=unit_mgr.id, unit_id=north.id, is_primary=True, created_at=NOW))
    _grant(db, unit_mgr, "roster_manager", north)
    revoked = await _membership(db, b, w.users["b_revoked"])
    _grant(db, revoked, "roster_manager", revoked=True)
    hist_admin = await _membership(db, b, w.users["b_hist_admin"], stage="historical")
    _grant(db, hist_admin, "team_admin")
    interested_admin = await _membership(db, b, w.users["b_interested_admin"], stage="interested")
    _grant(db, interested_admin, "team_admin")
    await db.flush()

    w.tokens = {"open": "gate-open-token-0000000000000000", "held": "gate-held-token-0000000000000000"}
    _invite(db, open_rec, "b-open@example.com", w.tokens["open"])
    _invite(db, held_rec, "b-held@example.com", w.tokens["held"], used_at=NOW,
            used_by_id=w.users["claimant"].id, claim_status="held")
    change = TeamChangeRequest(membership_id=member.id, field="stage", proposed=json.dumps("reserve"),
                               status="pending", requested_at=NOW, requested_by_id=w.users["b_member"].id)
    answers = json.dumps({"about": {"state": "answered", "values": {"first_name": "Abe", "interests": "Nets"}}})
    draft = TeamApplication(team_id=b.id, user_id=w.users["b_applicant"].id, status="draft", answers=answers,
                            created_at=NOW, updated_at=NOW)
    pending = TeamApplication(team_id=b.id, user_id=w.users["b_pending"].id, status="pending", answers="{}",
                              data_use_accepted_at=NOW, submitted_at=NOW, created_at=NOW, updated_at=NOW)
    link = TeamSectionLink(team_id=b.id, section_team_id=w.s.id, status="pending", requested_at=NOW,
                           requested_by_id=w.users["b_admin"].id)
    net = Net(name="County net", owner_id=w.uid["stranger"], team_id=w.B)
    db.add_all([change, draft, pending, link, net])
    # Library: a shared reference, and two staff-only items on team B.
    reference = LibraryReference(title="Shared plan", organization="ARRL", url="https://example.com/plan.pdf",
                                 category="plan_and_doctrine", applies_to="[]", created_at=NOW)
    page = TeamLibraryItem(team_id=b.id, kind="page", title="library-staff-title page", category="procedure",
                           body="library-staff-body", status="adopted", visibility="staff", created_at=NOW)
    file_item = TeamLibraryItem(team_id=b.id, kind="file", title="library-staff-title file", category="manual",
                                status="adopted", visibility="staff", created_at=NOW)
    db.add_all([reference, page, file_item])
    await db.flush()
    page_version = TeamLibraryPageVersion(item_id=page.id, body="library-staff-body", saved_at=NOW)
    stored = "0" * 32 + ".txt"
    path = library_files.file_path(b.id, stored)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"library-file-bytes")
    stored_file = TeamLibraryFile(item_id=file_item.id, file_name="notes.txt", stored_name=stored,
                                  content_type="text/plain", size=18, sha256="0" * 64, uploaded_at=NOW, is_current=True)
    db.add_all([page_version, stored_file])
    # Equipment: a kit holding a radio, a loose item, and a retired one. The
    # serial number and notes are for full readers only (teammates never).
    kit = TeamAsset(team_id=b.id, name="Go-kit 2", category="kit", serial_number="asset-serial-b-secret",
                    notes="asset-note-b-secret", held_by_membership_id=member.id, created_at=NOW)
    loose = TeamAsset(team_id=b.id, name="Spare battery", category="power", notes="asset-note-b-secret", created_at=NOW)
    retired_asset = TeamAsset(team_id=b.id, name="Old radio", category="radio", archived_at=NOW, created_at=NOW)
    db.add_all([kit, loose, retired_asset])
    await db.flush()
    db.add(TeamAsset(team_id=b.id, name="FT-891 #1", category="radio", parent_id=kit.id,
                     serial_number="asset-serial-b-secret", created_at=NOW))
    # The kit's custody row from the register; its note is for custody staff only.
    kit_event = TeamAssetCustodyEvent(team_id=b.id, asset_id=kit.id, kind="initial", to_kind="member",
                                      to_membership_id=member.id, happened_at=NOW, recorded_at=NOW,
                                      note="custody-note-b-secret", from_register=True, ongoing=False)
    db.add(kit_event)
    # Served agencies: one open with a contact, one archived. Notes and the
    # agreement are for agency staff only; the phone is for every teammate.
    agency = TeamServedAgency(team_id=b.id, name="County EMA", kind="emergency_management",
                              agreement="AGENCY-MOU-B-SECRET", notes="agency-note-b-secret", created_at=NOW, version=1)
    archived_agency = TeamServedAgency(team_id=b.id, name="Old shelter", kind="shelter_relief", archived_at=NOW,
                                       created_at=NOW, version=1)
    db.add_all([agency, archived_agency])
    await db.flush()
    agency_contact = TeamAgencyContact(agency_id=agency.id, name="Dana Director", phone="207-555-0142",
                                       notes="agency-contact-note-b-secret", sort_order=0, created_at=NOW, version=1)
    db.add(agency_contact)
    # Locations: a supported one and an unstaffed one, each with a private address, coordinates,
    # notes and an extra column, and an archived one to restore. A member may read the supported
    # one's name and type, and nothing else, not even the unstaffed one's name.
    location_values = dict(address="location-address-b-secret", coordinates="LOCATION-COORDS-B-SECRET",
                           notes="location-note-b-secret", details=json.dumps({"Generator": "LOCATION-DETAIL-B-SECRET"}))
    location = TeamLocation(team_id=b.id, name="Team B EOC", location_type="eoc", is_supported=True,
                            created_at=NOW, version=1, **location_values)
    unstaffed_location = TeamLocation(team_id=b.id, name="Location Unstaffed B Secret", location_type="shelter",
                                      created_at=NOW, version=1, **location_values)
    archived_location = TeamLocation(team_id=b.id, name="Team B old armory", location_type="staging", is_supported=True,
                                     archived_at=NOW, created_at=NOW, version=1, **location_values)
    db.add_all([location, unstaffed_location, archived_location])
    # A saved roster view, named so the leak check can find it.
    saved_view = TeamSavedView(team_id=b.id, name="saved-view-b-secret", name_key="saved-view-b-secret", builtin="all",
                               created_at=NOW, created_by_id=w.users["b_admin"].id, version=1)
    db.add(saved_view)
    await db.flush()
    # Training: a team course on the list, a spare one to archive, and a
    # reported record on south_rec. The certificate number and the note are
    # for staff over the record (and the member, the number only).
    training_course = TeamTrainingCourse(team_id=b.id, name="County orientation", created_at=NOW, version=1)
    spare_course = TeamTrainingCourse(team_id=b.id, name="Old orientation", created_at=NOW, version=1)
    db.add_all([training_course, spare_course])
    await db.flush()
    training_req = TeamTrainingRequirement(team_id=b.id, course_id=training_course.id, required=True, created_at=NOW,
                                           version=1)
    # Its certificate file: the bytes and the file name are for whoever reads the record.
    cert_stored = "1" * 32 + ".pdf"
    cert_path = library_files.file_path(b.id, cert_stored, library_files.CERTIFICATE_DIR)
    cert_path.parent.mkdir(parents=True, exist_ok=True)
    cert_path.write_bytes(b"%PDF-1.4 training-certificate-file-bytes")
    training_record = TeamTrainingRecord(membership_id=south_rec.id, course_key="is-100", status="reported",
                                         certificate_number="TRAINING-CERT-B-SECRET", note="training-note-b-secret",
                                         created_at=NOW, version=1, certificate_stored_name=cert_stored,
                                         certificate_file_name="training-certificate-name-b-secret.pdf",
                                         certificate_content_type="application/pdf", certificate_size=40,
                                         certificate_uploaded_at=NOW)
    # A Task Book level record on south_rec: its comments are for staff over
    # the record and the member themselves.
    training_level = TeamTrainingLevelRecord(membership_id=south_rec.id, level="Basic", signed_on=date(2026, 3, 4),
                                             outcome="recommended", comments="training-level-comment-b-secret",
                                             created_at=NOW, version=1)
    db.add_all([training_req, training_record, training_level])
    # Team fields: a staff-only field with a value on south_rec, an unused one
    # to change, archive and remove, and an archived one to restore.
    staff_field = TeamCustomField(team_id=b.id, key="door_access", label="Door access", kind="text",
                                  audience="staff", editors="staff", sort_order=0, created_at=NOW)
    spare_field = TeamCustomField(team_id=b.id, key="shirt_issued", label="Shirt issued", kind="yes_no",
                                  audience="team", editors="member", sort_order=1, created_at=NOW)
    old_field = TeamCustomField(team_id=b.id, key="old_badge", label="Old badge", kind="text", sort_order=2,
                                created_at=NOW, archived_at=NOW)
    db.add_all([staff_field, spare_field, old_field])
    await db.flush()
    db.add(TeamCustomValue(membership_id=south_rec.id, field_id=staff_field.id, value="custom-staff-secret",
                           updated_at=NOW))
    await db.commit()

    # Owners, acquisition, ownership rows, donations and a private document (M3A-6). Every
    # detail below is for team admin and equipment manager only; the owner's name is not.
    owner_club = TeamAssetOwner(team_id=b.id, name="Example Gate Club", kind="organization", is_nonprofit=True,
                                exempt_501c3="yes", ein="00-0000042", address="owner-address-b-secret",
                                notes="owner-note-b-secret", created_at=NOW, version=1)
    owner_ema = TeamAssetOwner(team_id=b.id, name="Gate County EMA", kind="agency", created_at=NOW, version=1)
    db.add_all([owner_club, owner_ema])
    await db.flush()
    gift_day = NOW.date() - timedelta(days=400)

    def owned_asset(name, owner, **values):
        return TeamAsset(team_id=b.id, name=name, category="radio", owner_id=owner.id, created_at=NOW, version=1,
                         acquired_how=values.pop("acquired_how", "donated"), acquired_on=gift_day,
                         acquired_from="acquired-from-b-secret", cost_cents=1234, replacement_value_cents=2345,
                         insured="yes", insured_note="insured-note-b-secret", funding_source="funding-source-b-secret",
                         **values)
    owned = owned_asset("Gate donated radio", owner_club)
    owned2 = owned_asset("Gate second radio", owner_ema, acquired_how="unknown")
    gift = owned_asset("Gate gift sold", owner_club, archived_at=NOW)
    db.add_all([owned, owned2, gift])
    await db.flush()
    doc_stored = "2" * 32 + ".pdf"
    doc_path = library_files.file_path(b.id, doc_stored, library_files.OWNERSHIP_DOCUMENT_DIR)
    doc_path.parent.mkdir(parents=True, exist_ok=True)
    doc_path.write_bytes(b"%PDF-1.4 ownership-document-bytes")

    def acquired(item, owner, **values):
        return TeamAssetOwnershipEvent(team_id=b.id, asset_id=item.id, kind="acquired", to_owner_id=owner.id,
                                       happened_on=gift_day, recorded_at=NOW, note="ownership-note-b-secret", **values)
    ev_doc = acquired(owned, owner_club, document_stored_name=doc_stored,
                      document_file_name="ownership-document-name-b-secret.pdf", document_content_type="application/pdf",
                      document_size=32, document_uploaded_at=NOW)
    ev_nodoc = acquired(owned2, owner_ema)
    ev_gift = acquired(gift, owner_club)
    ev_sold = TeamAssetOwnershipEvent(team_id=b.id, asset_id=gift.id, kind="disposed", happened_on=NOW.date() - timedelta(days=10),
                                      recorded_at=NOW, disposal_reason="sold", sale_price_cents=999,
                                      note="disposal-note-b-secret")
    db.add_all([ev_doc, ev_nodoc, ev_gift, ev_sold])
    await db.flush()
    donation_values = dict(team_id=b.id, donor_name="donor-name-b-secret", donor_address="donor-address-b-secret",
                           received_on=gift_day, description="Gate radio", created_at=NOW, version=1)
    donation = TeamAssetDonation(asset_id=owned.id, event_id=ev_doc.id, **donation_values)
    gift_donation = TeamAssetDonation(asset_id=gift.id, event_id=ev_gift.id, section_b_signed=True, **donation_values)
    db.add_all([donation, gift_donation])
    await db.commit()

    imports = await _imports(db, w)

    grant_id = await db.scalar(select(TeamGrant.id).where(TeamGrant.membership_id == unit_mgr.id))
    appointment_id = await db.scalar(select(TeamAppointment.id).where(
        TeamAppointment.membership_id == south_rec.id, TeamAppointment.pending_since.is_(None)))
    pending_title_id = await db.scalar(select(TeamAppointment.id).where(
        TeamAppointment.membership_id == south_rec.id, TeamAppointment.pending_since.is_not(None)))
    assignment_id = await db.scalar(select(TeamUnitAssignment.id).where(TeamUnitAssignment.membership_id == south_rec.id))
    invites = dict((await db.execute(select(TeamMemberInvite.membership_id, TeamMemberInvite.id))).all())
    w.ids = dict(net=net.id, north=north.id, south=south.id, spare=spare.id, south_rec=south_rec.id, open_rec=open_rec.id,
                 held_rec=held_rec.id, hist_rec=hist_rec.id, member=member.id, unit_mgr=unit_mgr.id,
                 grant=grant_id, appointment=appointment_id, pending_title=pending_title_id, assignment=assignment_id,
                 open_invite=invites[open_rec.id], held_invite=invites[held_rec.id], change=change.id,
                 draft=draft.id, pending=pending.id, link=link.id, reference=reference.id, page=page.id,
                 page_version=page_version.id, file_item=file_item.id, file=stored_file.id, kit=kit.id,
                 loose=loose.id, retired_asset=retired_asset.id, kit_event=kit_event.id, station=station.id, issued=issued.id,
                 combination=combination.id, station_test=station_test.id, equipment=equipment.id,
                 spare_item=spare_item.id,
                 staff_field=staff_field.id, spare_field=spare_field.id, old_field=old_field.id,
                 agency=agency.id, location=location.id, unstaffed_location=unstaffed_location.id, archived_location=archived_location.id, saved_view=saved_view.id, archived_agency=archived_agency.id, agency_contact=agency_contact.id,
                 training_course=training_course.id, spare_course=spare_course.id, training_req=training_req.id,
                 training_record=training_record.id, training_level=training_level.id,
                 owner_club=owner_club.id, owner_ema=owner_ema.id, owned=owned.id, owned2=owned2.id, gift=gift.id,
                 ev_doc=ev_doc.id, ev_nodoc=ev_nodoc.id, ev_gift=ev_gift.id, donation=donation.id,
                 gift_donation=gift_donation.id, **imports)
    return w


async def _imports(db, w):
    """Two imports on team B, made the way the API makes them: a draft whose
    one row holds a private value, and a committed one (its row skipped) to
    reverse."""
    from app.schemas import TeamImportMapping, TeamImportRowDecision
    from app.teams.access import load_team_access
    from app.teams.imports import rows as R
    from app.teams.imports import service as I

    access = await load_team_access(db, w.b, w.users["b_admin"])
    ids = {}
    for name in ("import_draft", "import_done"):
        data = b"First,Email\r\nGate,b-secret@example.com\r\n"
        batch = await I.create_batch(db, w.b, w.users["b_admin"], filename="gate.csv", data=data,
                                     kind="members", namespace=None)
        state = await R.load_state(db, w.b.id, batch.namespace, access)
        await I.set_mapping(db, batch, TeamImportMapping(
            version=batch.version, columns={"First": "first_name", "Email": "email"}), state)
        row = (await I.batch_rows(db, batch))[0]
        ids[name], ids[name + "_row"] = batch.id, row.id
        if name == "import_done":
            await I.decide_row(db, batch, row, TeamImportRowDecision(version=batch.version, decision="skip"), state)
            await I.commit_batch(db, w.b, batch, batch.version, state, w.users["b_admin"])
    await db.commit()
    return ids


async def version(db, model, id_):
    db.expire_all()
    return (await db.get(model, id_)).version


async def profile_version(db, membership_id):
    db.expire_all()
    return await db.scalar(select(TeamMemberProfile.version).where(TeamMemberProfile.membership_id == membership_id))


# ========== ONE CASE PER ROUTE ==========

@dataclass
class Multipart:
    """A form upload instead of a JSON body."""
    files: dict
    data: dict

Body = Callable[[object, World], Awaitable[Optional[dict]]]


@dataclass
class Case:
    actor: str                      # who may do it
    params: Callable[[World], dict]  # team B's ids for the path
    body: Optional[Body] = None
    query: str = ""
    public: bool = False            # anyone may call it; check only for leaks
    token: bool = False             # authorized by the token alone (covered in test_teams_claims_api.py)
    prepare: Optional[Callable] = None
    staff: bool = True              # step 3 applies: a staff route nobody else may write
    multipart: bool = False         # body is {"files": ..., "data": ...}, sent as a form upload
    teammates: bool = False         # any teammate may read it, so step 3 leaves out b_member and b_revoked
    whole_team: bool = False        # a unit-scoped manager is refused too (roster import)


def team(w):
    return {"team_id": w.B}


def lib(name):
    return lambda w: {"team_id": w.B, "item_id": w.ids[name]}


def asset(name):
    return lambda w: {"team_id": w.B, "asset_id": w.ids[name]}


def asset_ver(key, **extra):
    async def body(db, w):
        return {"version": await version(db, TeamAsset, w.ids[key]), **extra}
    return body


def custody_body(key, request_id, **fields):
    """A custody write: the item's version now, a fixed request id (a refused
    request stores nothing, so the right person's call is still the first),
    and fields that may name team B's records (callables of w)."""
    async def body(db, w):
        values = {k: (v(w) if callable(v) else v) for k, v in fields.items()}
        return {"version": await version(db, TeamAsset, w.ids[key]), "request_id": request_id, **values}
    return body


def _custody_prepare(verb, key, **fields):
    """Put an item in the state a custody route needs, as team B's administrator."""
    async def prepare(client, db, w):
        values = {k: (v(w) if callable(v) else v) for k, v in fields.items()}
        body = {"version": await version(db, TeamAsset, w.ids[key]), "request_id": f"gate-prepare-{verb}", **values}
        response = await _call(client, "POST", f"/api/teams/{w.B}/assets/{w.ids[key]}/{verb}", w.uid["b_admin"], body)
        assert response.status_code == 201, response.text
    return prepare



# ========== OWNERS, OWNERSHIP ROWS AND DONATIONS (routers/teams_ownership.py) ==========

def owner(name):
    return lambda w: {"team_id": w.B, "owner_id": w.ids[name]}


def ownership(asset_key, event_key):
    return lambda w: {"team_id": w.B, "asset_id": w.ids[asset_key], "event_id": w.ids[event_key]}


def owner_ver(name, **extra):
    async def body(db, w):
        return {"version": await version(db, TeamAssetOwner, w.ids[name]), **extra}
    return body


def donation_ver(name, **extra):
    async def body(db, w):
        return {"version": await version(db, TeamAssetDonation, w.ids[name]), **extra}
    return body


def asset_event_body(key, **fields):
    """An ownership write: the item's version now, and fields that may name team B's records."""
    async def body(db, w):
        values = {k: (v(w) if callable(v) else v) for k, v in fields.items()}
        return {"version": await version(db, TeamAsset, w.ids[key]), **values}
    return body


async def _document_body(db, w):
    return Multipart(files={"file": ("memo.pdf", b"%PDF-1.4 new memo", "application/pdf")}, data={})


async def _give_body(db, w):
    return {"version": await version(db, TeamMemberEquipment, w.ids["spare_item"]), "owner_id": w.ids["owner_ema"],
            "confirm": True, "unlink_stations": True}


def _day(n):
    return (NOW.date() - timedelta(days=n)).isoformat()


def agency(name):
    return lambda w: {"team_id": w.B, "agency_id": w.ids[name]}


def location(name):
    return lambda w: {"team_id": w.B, "location_id": w.ids[name]}


def saved_view(w):
    return {"team_id": w.B, "view_id": w.ids["saved_view"]}


def agency_contact(w):
    return {"team_id": w.B, "agency_id": w.ids["agency"], "contact_id": w.ids["agency_contact"]}


def training_row(w):
    return {"team_id": w.B, "row_id": w.ids["training_req"]}


def training_course(name):
    return lambda w: {"team_id": w.B, "course_id": w.ids[name]}


def training_record(w):
    return {"team_id": w.B, "membership_id": w.ids["south_rec"], "record_id": w.ids["training_record"]}


def training_level(w):
    return {"team_id": w.B, "membership_id": w.ids["south_rec"], "level_id": w.ids["training_level"]}


async def _task_book_start(client, db, w):
    """Team B's list from the ARES Task Book, which the Task Book routes need."""
    row = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == w.B, TeamPolicySetting.key == "training.start"))
    if row is None:
        db.add(TeamPolicySetting(team_id=w.B, key="training.start", value=json.dumps("ares_task_book"),
                                 default_value=json.dumps(None), version=1))
    else:
        row.value = json.dumps("ares_task_book")
    await db.commit()


async def _training_start_body(db, w):
    db.expire_all()
    v = await db.scalar(select(TeamPolicySetting.version).where(
        TeamPolicySetting.team_id == w.B, TeamPolicySetting.key == "training.start"))
    return {"version": v, "start": "cert"}


def rec(name):
    return lambda w: {"team_id": w.B, "membership_id": w.ids[name]}


def field(name):
    return lambda w: {"team_id": w.B, "field_id": w.ids[name]}


async def _field_body(db, w, name, **extra):
    return {"version": await version(db, TeamCustomField, w.ids[name]), **extra}


def batch(name):
    return lambda w: {"team_id": w.B, "batch_id": w.ids[name]}


def batch_ver(name, **extra):
    async def body(db, w):
        from app.models import TeamImportBatch
        return {"version": await version(db, TeamImportBatch, w.ids[name]), **extra}
    return body


def ver(model, name=None, team_version=False):
    async def body(db, w):
        id_ = w.B if team_version else w.ids[name]
        return {"version": await version(db, model, id_)}
    return body


def _station_test(w):
    return {**rec("south_rec")(w), "station_id": w.ids["station"], "test_id": w.ids["station_test"]}


def member_ver(name, **extra):
    async def body(db, w):
        return {"version": await version(db, TeamMembership, w.ids[name]), **extra}
    return body


async def _const(value):
    return value


def const(value):
    return lambda db, w: _const(value)


async def _activate_link(client, db, w):
    link = await db.get(TeamSectionLink, w.ids["link"])
    link.status, link.accepted_at = "active", NOW
    link.version += 1
    await db.commit()


async def _drop_link(client, db, w):
    await db.execute(delete(TeamSectionLink).where(TeamSectionLink.id == w.ids["link"]))
    await db.commit()


async def _archive_b(client, db, w):
    db.expire_all()
    team_b = await db.get(Team, w.B)
    team_b.archived_at = NOW
    team_b.version += 1
    await db.commit()


async def _issue_number(client, db, w):
    v = await version(db, TeamMembership, w.ids["south_rec"])
    r = await client.post(f"/api/teams/{w.B}/members/{w.ids['south_rec']}/unit-number",
                          headers=_headers(w.uid["b_admin"]), json={"version": v, "number": 7})
    assert r.status_code == 200, r.text


async def _link_body(db, w):
    return {"version": await version(db, TeamSectionLink, w.ids["link"])}


async def _team_end_body(db, w):
    return {"version": await version(db, TeamSectionLink, w.ids["link"]), "link_id": w.ids["link"]}


async def _setting_body(db, w):
    db.expire_all()
    v = await db.scalar(select(TeamPolicySetting.version).where(
        TeamPolicySetting.team_id == w.B, TeamPolicySetting.key == "needs_attention_days"))
    return {"version": v, "value": 45}


async def _profile_body(db, w):
    return {"version": await profile_version(db, w.ids["south_rec"]), "town": "Gorham"}


async def _approve_change_body(db, w):
    return {"version": await version(db, TeamMembership, w.ids["member"])}


async def _grant_body(db, w):
    return {"membership_id": w.ids["member"], "kind": "roster_manager"}


async def _unit_patch_body(db, w):
    return {"version": await version(db, TeamUnit, w.ids["north"]), "name": "North Shore"}


async def _assign_body(db, w):
    return {"version": await version(db, TeamMembership, w.ids["south_rec"]), "unit_id": w.ids["north"]}


async def _draft_body(db, w, **extra):
    return {"version": await version(db, TeamApplication, w.ids["draft"]), **extra}


async def _pending_body(db, w, **extra):
    return {"version": await version(db, TeamApplication, w.ids["pending"]), **extra}


async def _ask_body(db, w):
    return {"membership_ids": [w.ids["open_rec"]], "send": True}


async def _held_body(db, w):
    return {"version": await version(db, TeamMembership, w.ids["held_rec"])}


async def _archive_owner(client, db, w):
    v = await version(db, TeamAssetOwner, w.ids["owner_ema"])
    response = await _call(client, "POST", f"/api/teams/{w.B}/asset-owners/{w.ids['owner_ema']}/archive",
                           w.uid["b_admin"], {"version": v})
    assert response.status_code == 200, response.text


async def _owner_restore_body(db, w):
    return {"version": await version(db, TeamAssetOwner, w.ids["owner_ema"])}


# Maintenance gate fixtures are needed only for the maintenance routes.
async def seed_maintenance(db, w):
    from app.models import (TeamMaintenanceTask, TeamMaintenanceVersion, TeamMaintenanceRecord,
                            TeamMaintenanceTemplate, TeamMaintenanceDocument)
    from app.schemas import MaintenanceDefinition
    definition = MaintenanceDefinition(name="Inspect connectors", procedure="maintenance-procedure-b-secret").model_dump()
    task = TeamMaintenanceTask(team_id=w.B, asset_id=w.ids["owned"], version=1, archived=False)
    template = TeamMaintenanceTemplate(team_id=w.B, category="radio", version=1, archived=False, **definition)
    db.add_all([task, template])
    await db.flush()
    edition = TeamMaintenanceVersion(task_id=task.id, number=1, first_due_on=NOW.date(), recorded_at=NOW, **definition)
    db.add(edition)
    await db.flush()
    record = TeamMaintenanceRecord(asset_id=task.asset_id, task_id=task.id, version_id=edition.id,
                                   due_on=NOW.date(), calendar_due_on=NOW.date(), done_on=NOW.date(),
                                   performer_name="Casey", work="Inspect connectors", findings="maintenance-finding-b-secret",
                                   result="fail", next_action="", parts="", past_record=False, recorded_at=NOW)
    db.add(record)
    await db.flush()
    stored = "3" * 32 + ".pdf"
    path = library_files.file_path(w.B, stored, library_files.MAINTENANCE_DOCUMENT_DIR)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = b"%PDF-1.4 maintenance-evidence-b-secret"
    path.write_bytes(content)
    doc = TeamMaintenanceDocument(record_id=record.id, recorded_at=NOW, stored_name=stored, size=len(content),
                                  file_name="Inspection.pdf", content_type="application/pdf",
                                  sha256=__import__("hashlib").sha256(content).hexdigest())
    db.add(doc)
    await db.commit()
    w.ids.update(task_id=task.id, record_id=record.id, document_id=doc.id, template_id=template.id)


def maintenance_params(*keys, item=True):
    def params(w):
        return {**(asset("owned")(w) if item else team(w)), **{k: w.ids[k] for k in keys}}
    return params


MI = "/api/teams/{team_id}/assets/{asset_id}/maintenance"
MT = "/api/teams/{team_id}/maintenance"
WORK = {"done_on": NOW.date().isoformat(), "due_on": NOW.date().isoformat(),
        "performer_name": "Casey", "work": "Checked connections", "result": "fail"}


async def maintenance_work(db, w):
    return {**WORK, "task_id": w.ids["task_id"]}


MAINTENANCE_CASES = {
    ("GET", MI): Case("b_admin", asset("owned")),
    ("GET", MI + "/readiness"): Case("b_admin", asset("owned")),
    ("PUT", MI): Case("b_admin", asset("owned2"), const({"state": "no_scheduled_maintenance",
                      "reason": "Spare case", "review_on": NOW.date().isoformat()})),
    ("POST", MI + "/tasks"): Case("b_admin", asset("owned"), const({"name": "Battery check"})),
    ("POST", MI + "/apply-template"): Case("b_admin", asset("owned"), const({"template_id": -2})),
    ("GET", MI + "/tasks/{task_id}/versions"): Case("b_admin", maintenance_params("task_id")),
    ("PUT", MI + "/tasks/{task_id}"): Case("b_admin", maintenance_params("task_id"),
                                          const({"name": "Connector check"}), query="?version=1"),
    ("POST", MI + "/tasks/{task_id}/archive"): Case("b_admin", maintenance_params("task_id"), const({"version": 1})),
    ("POST", MI + "/tasks/{task_id}/deferrals"): Case("b_admin", maintenance_params("task_id"),
           const({"due_on": NOW.date().isoformat(), "target_on": (NOW.date()+timedelta(days=1)).isoformat(),
                  "reason": "Waiting for parts"})),
    ("GET", MI + "/records"): Case("b_admin", asset("owned")),
    ("POST", MI + "/records"): Case("b_admin", asset("owned"), maintenance_work),
    ("POST", MI + "/records/{record_id}/corrections"): Case("b_admin", maintenance_params("record_id"), maintenance_work),
    ("POST", MI + "/records/{record_id}/documents"): Case("b_admin", maintenance_params("record_id"), _document_body),
    ("GET", MI + "/records/{record_id}/documents/{document_id}"): Case("b_admin", maintenance_params("record_id", "document_id")),
    ("GET", MT + "/templates"): Case("b_admin", team),
    ("POST", MT + "/templates"): Case("b_admin", team, const({"category": "radio", "name": "Radio check"})),
    ("PUT", MT + "/templates/{template_id}"): Case("b_admin", maintenance_params("template_id", item=False),
                                                  const({"category": "radio", "name": "Check"}), query="?version=1"),
    ("POST", MT + "/templates/{template_id}/archive"): Case("b_admin", maintenance_params("template_id", item=False),
                                                           const({"version": 1})),
    ("GET", MT + "/queue"): Case("b_admin", team),
    ("GET", MT + "/work-list"): Case("b_admin", team),
}


# ========== TAG BOARD ==========
BOARD_LIST = "/api/teams/{team_id}/tag-boards"
BOARD = BOARD_LIST + "/{board_id}"
VISIT = BOARD + "/tags/{member_tag_id}"


# ---------- Monthly report ----------
# Maine's annual CERT report: only a Maine team has it (_in_maine).
CERT = "/api/teams/{team_id}/cert-report"
MONTHLY = "/api/teams/{team_id}/monthly-report"
# A month long over, so it can be submitted.
MONTH_QUERY = "?month=2026-01"


async def _submit_body(db, w):
    from app.teams import monthly_report
    content = await monthly_report.build(db, await db.get(Team, w.B), "UTC", "2026-01", NOW, None, {})
    return {"fingerprint": monthly_report.fingerprint(content), "confirmed_attention": content["attention_count"]}


async def _submitted(client, db, w):
    from app.models import TeamMonthlySubmission
    db.add(TeamMonthlySubmission(team_id=w.B, month="2026-01", submitted_at=NOW, mapping_version="test",
                                 snapshot={}))
    await db.commit()


async def seed_tag_board(db, w):
    from app.models import TeamMemberTag, TeamTagBoard

    board = TeamTagBoard(team_id=w.B, name="Drill", opened_at=NOW,
                         opened_by_id=w.uid["b_admin"], keeper_id=w.uid["b_admin"])
    db.add(board)
    await db.flush()
    visit = TeamMemberTag(board_id=board.id, membership_id=w.ids["south_rec"], ordinal=1,
                          state="in", in_at=NOW, place_text="tag-place-b-secret")
    db.add(visit)
    await db.commit()
    w.ids.update(board_id=board.id, member_tag_id=visit.id)


async def _open_roll_call(client, db, w):
    from app.models import TeamTagBoard

    (await db.get(TeamTagBoard, w.ids["board_id"])).roll_call_started_at = NOW
    await db.commit()


def board_params(w):
    return {**team(w), "board_id": w.ids["board_id"]}


def visit_params(w):
    return {**board_params(w), "member_tag_id": w.ids["member_tag_id"]}


async def _make_drill(client, db, w):
    """Only a drill or an activation keeps who asked for the team."""
    from app.models import TeamTagBoard
    await db.execute(update(TeamTagBoard).where(TeamTagBoard.id == w.ids["board_id"]).values(kind="drill"))
    await db.commit()


ADMIN_REQUESTS = "/api/teams/{team_id}/admin-requests"


def admin_request_params(w):
    return {**team(w), "request_id": 1}


async def _admin_request(client, db, w):
    from app.models import TeamAdminRequest
    db.add(TeamAdminRequest(id=1, team_id=w.B, membership_id=w.ids["member"], reason="Not answering", status="pending",
                            requested_at=NOW, requested_by_id=w.uid["b_member"], version=1))
    await db.commit()


async def _ask_for_admin(db, w):
    return {"membership_id": w.ids["member"], "reason": "Not answering"}


TIME_ENTRIES = "/api/teams/{team_id}/hours/entries"
TIME_ENTRY = {"what": "Returned a radio", "purpose": "other", "day": "2026-03-10", "minutes": 30}


def entry_params(w):
    return {**team(w), "entry_id": 1}


async def _time_entry(client, db, w):
    from datetime import date
    from app.models import TeamTimeEntry
    db.add(TeamTimeEntry(id=1, team_id=w.B, membership_id=w.ids["south_rec"], what="Cleaned the van", purpose="other",
                         day=date(2026, 3, 9), minutes=30, travel_minutes=0, created_at=NOW))
    await db.commit()


BOARD_CASES = {
    # Read with a seeded board, so a leaked place or task would show.
    ("GET", "/api/teams/{team_id}/hours"): Case("b_admin", team),
    ("GET", "/api/teams/{team_id}/hours.csv"): Case("b_admin", team),
    ("GET", "/api/teams/admin-requests"): Case("site_admin", lambda w: {}),
    ("GET", ADMIN_REQUESTS): Case("b_member", team),
    ("POST", ADMIN_REQUESTS): Case("b_member", team, _ask_for_admin, staff=False),
    ("POST", ADMIN_REQUESTS + "/{request_id}/approve"): Case("b_admin", admin_request_params, const({"version": 1}), prepare=_admin_request),
    ("POST", ADMIN_REQUESTS + "/{request_id}/decline"): Case("b_admin", admin_request_params, const({"version": 1}), prepare=_admin_request),
    ("POST", ADMIN_REQUESTS + "/{request_id}/withdraw"): Case("b_member", admin_request_params, const({"version": 1}), prepare=_admin_request),
    ("POST", TIME_ENTRIES): Case("b_member", team, const(TIME_ENTRY), staff=False),
    ("PUT", TIME_ENTRIES + "/{entry_id}"): Case("b_admin", entry_params, const({**TIME_ENTRY, "version": 1}), prepare=_time_entry),
    ("DELETE", TIME_ENTRIES + "/{entry_id}"): Case("b_admin", entry_params, query="?version=1", prepare=_time_entry),
    ("GET", MONTHLY): Case("b_admin", team, query=MONTH_QUERY),
    ("GET", MONTHLY + ".csv"): Case("b_admin", team, query=MONTH_QUERY),
    ("PATCH", MONTHLY): Case("b_admin", team, const({"values": {"nts_sessions": 1}}), query=MONTH_QUERY,
                             whole_team=True),
    ("POST", MONTHLY + "/submit"): Case("b_admin", team, _submit_body, query=MONTH_QUERY, whole_team=True),
    ("POST", MONTHLY + "/reopen"): Case("b_admin", team, query=MONTH_QUERY, whole_team=True, prepare=_submitted),
    ("GET", CERT): Case("b_admin", team, whole_team=True),
    ("GET", CERT + ".xlsx"): Case("b_admin", team, whole_team=True),
    ("GET", BOARD_LIST): Case("b_member", team),
    ("POST", BOARD_LIST): Case("b_member", team, const({"name": "Drill"}), staff=False),
    ("GET", BOARD + "/header"): Case("b_member", board_params),
    ("PUT", BOARD + "/request"): Case("b_admin", board_params, const({"requested_by": "EOC duty officer"}),
                                      whole_team=True, prepare=_make_drill),
    ("GET", BOARD): Case("b_admin", board_params, teammates=True),  # open, so every teammate sees who is where
    ("POST", BOARD + "/guests"): Case("b_admin", board_params, const({"name": "Guest"}), whole_team=True),
    ("POST", BOARD + "/handover"): Case("b_admin", board_params, lambda db, w: _const(
        {"membership_id": w.ids["member"], "briefing": "All clear"}), whole_team=True),
    ("POST", BOARD + "/close"): Case("b_admin", board_params, lambda db, w: _const(
        {"acknowledged_membership_ids": [w.ids["south_rec"]]}), whole_team=True),
    ("PUT", BOARD + "/kind"): Case("b_admin", board_params, const({"kind": "drill"}), whole_team=True),
    ("POST", BOARD + "/roll-call"): Case("b_admin", board_params, whole_team=True),
    ("POST", BOARD + "/roll-call/end"): Case("b_admin", board_params, prepare=_open_roll_call, whole_team=True),
    ("POST", BOARD + "/roll-call/cancel"): Case("b_admin", board_params, prepare=_open_roll_call, whole_team=True),
    ("POST", VISIT + "/heard"): Case("b_admin", visit_params, const({"channel": "phone"}), whole_team=True),
    ("POST", BOARD + "/tags"): Case("b_admin", board_params, lambda db, w: _const(
        {"membership_id": w.ids["open_rec"], "kind": "in", "channel": "radio", "place": {"mobile": True}}),
        whole_team=True),
    ("PATCH", VISIT): Case("b_admin", visit_params, const(
        {"channel": "phone", "version": 1, "travel_minutes": 10}), whole_team=True),
    ("GET", VISIT + "/after-void"): Case("b_admin", visit_params, whole_team=True),
    ("POST", VISIT + "/void"): Case("b_admin", visit_params, const(
        {"channel": "phone", "version": 1, "reason": "Wrong name"}), whole_team=True),
}


# ---------- Meetings, and "I was there" ----------
CLOSED = {"closed_at": NOW}
LOGGED = {"closed_at": NOW, "logged_at": NOW}
MEETING_TIMES = {"in_at": (NOW - timedelta(hours=1)).isoformat(), "out_at": NOW.isoformat()}


async def seed_meeting(db, w, route):
    """Turn the seeded board into a meeting in the state the route needs, so
    a refusal is for who asked."""
    from app.models import TeamMemberTag, TeamTagBoard

    board = await db.get(TeamTagBoard, w.ids["board_id"])
    visit = await db.get(TeamMemberTag, w.ids["member_tag_id"])
    board.is_meeting = True
    board.opened_at = NOW - timedelta(hours=1)
    for field, value in MEETING_STATES.get(route, {}).items():
        setattr(board, field, value)
    if route == ("POST", VISIT + "/confirm"):
        visit.pending, visit.state, visit.in_at, visit.out_at = True, "out", NOW - timedelta(hours=1), NOW
    if route == ("POST", VISIT + "/attendee-out"):
        # Only someone who is in at the meeting may do this.
        db.add(TeamMemberTag(board_id=board.id, membership_id=w.ids["member"], ordinal=1, state="in", in_at=NOW))
    await db.commit()


MEETING_STATES = {
    ("POST", BOARD + "/attendees"): LOGGED,
    ("POST", BOARD + "/claims"): CLOSED,
    ("POST", VISIT + "/confirm"): CLOSED,
}
MEETING_CASES = {
    ("GET", BOARD_LIST + "/meeting-options"): Case("b_member", team, query="?name=Drill"),
    ("POST", BOARD_LIST + "/meetings"): Case("b_admin", team, lambda db, w: _const({
        "name": "Monthly", "place": {"place_text": "Station"}, "channel": "paper",
        "starts_at": MEETING_TIMES["in_at"], "ends_at": MEETING_TIMES["out_at"],
        "attendees": [{"membership_id": w.ids["member"]}]}), whole_team=True),
    ("POST", BOARD + "/tablets"): Case("b_admin", board_params, whole_team=True),
    ("GET", BOARD + "/code"): Case("b_member", board_params),
    ("PUT", BOARD + "/meeting"): Case("b_admin", board_params, const(
        {"purposes": ["training"], "notes": "Went well"}), whole_team=True),
    ("POST", BOARD + "/everyone-out"): Case("b_admin", board_params, const({}), whole_team=True),
    ("POST", BOARD + "/attendees"): Case("b_admin", board_params, lambda db, w: _const(
        {"channel": "paper", "attendees": [{"membership_id": w.ids["open_rec"]}]}), whole_team=True),
    ("POST", BOARD + "/claims"): Case("b_member", board_params, const(MEETING_TIMES), staff=False),
    ("POST", VISIT + "/confirm"): Case("b_admin", visit_params, const({"version": 1}), whole_team=True),
    ("POST", VISIT + "/attendee-out"): Case("b_member", visit_params, const({"version": 1}), staff=False),
}


# ---------- Training on an activity ----------
CREDIT = BOARD + "/training-credit"
CREDIT_COURSE = {"course_key": "is-100"}


async def seed_activity_training(db, w):
    from app.models import TeamTagBoard

    board = await db.get(TeamTagBoard, w.ids["board_id"])
    board.purposes = ["training"]
    board.training_session = dict(courses=[CREDIT_COURSE], trainer_ids=[])
    await db.commit()


TRAINING_SESSION_CASES = {
    ("GET", BOARD_LIST + "/training-options"): Case("b_member", team, teammates=True),
    ("GET", CREDIT): Case("b_admin", board_params),
    ("POST", CREDIT): Case("b_admin", board_params, lambda db, w: _const({
        "courses": [CREDIT_COURSE], "membership_ids": [w.ids["south_rec"]]}), whole_team=True),
}


# ---------- Notes, after-action report and their files ----------
async def _activity_file(client, db, w):
    from app.models import TeamActivityFile
    from app.teams import library as L
    pending = L.PendingFile(w.B, "pdf", b"%PDF-1.4 minutes", L.ACTIVITY_FILE_DIR)
    pending.keep()
    db.add(TeamActivityFile(id=1, board_id=w.ids["board_id"], section="notes", stored_name=pending.stored_name,
                            file_name="minutes.pdf", content_type="application/pdf", size=pending.size,
                            sha256=pending.sha256, added_at=NOW))
    await db.commit()


async def _activity_file_body(db, w):
    return Multipart(files={"file": ("minutes.pdf", b"%PDF-1.4 minutes", "application/pdf")}, data={"section": "notes"})


def activity_file_params(w):
    return {**board_params(w), "file_id": 1}


MEETING_CASES.update({
    ("PUT", BOARD + "/notes"): Case("b_admin", board_params, const({"notes": "Went well", "version": 0}), whole_team=True),
    ("PUT", BOARD + "/after-action"): Case("b_admin", board_params, const({"went_well": "All", "version": 0}), whole_team=True),
    ("POST", BOARD + "/files"): Case("b_admin", board_params, _activity_file_body, whole_team=True),
    ("GET", BOARD + "/files/{file_id}"): Case("b_member", activity_file_params, prepare=_activity_file),
    ("DELETE", BOARD + "/files/{file_id}"): Case("b_admin", activity_file_params, prepare=_activity_file, whole_team=True),
})


# ---------- Planned activities ----------
PLANS = "/api/teams/{team_id}/planned-activities"
PLAN = PLANS + "/{planned_id}"


async def seed_planned(db, w, route):
    """One plan for next week, or in the state the route needs."""
    from app.models import TeamPlannedActivity
    now = datetime.now(timezone.utc)
    past = route[0] == "DELETE"
    starts = now + timedelta(days=-7 if past else 7)
    db.add(TeamPlannedActivity(
        id=1, team_id=w.B, regular_on=starts.date(), kind="meeting", name="Monthly", starts_at=starts,
        ends_at=starts + timedelta(hours=2), place_text="planned-place-b-secret", details="planned-details-b-secret",
        created_by_id=w.uid["b_admin"], created_at=NOW, cancelled_at=NOW if route[1].endswith("/restore") else None))
    await db.commit()


def plan_params(w):
    return {**team(w), "planned_id": 1}


async def _plan_body(db, w):
    starts = datetime.now(timezone.utc) + timedelta(days=9)
    return {"kind": "meeting", "name": "Monthly", "place": {"place_text": "Station"}, "starts_at": starts.isoformat(),
            "ends_at": (starts + timedelta(hours=2)).isoformat()}


async def _plan_change(db, w):
    return {**await _plan_body(db, w), "version": 1}


PLAN_CASES = {
    ("GET", PLANS): Case("b_member", team, teammates=True),
    ("GET", PLAN): Case("b_member", plan_params, teammates=True),
    ("GET", PLAN + "/code"): Case("b_member", plan_params, teammates=True),
    ("POST", PLANS): Case("b_member", team, _plan_body, staff=False),
    ("PUT", PLAN): Case("b_admin", plan_params, _plan_change, whole_team=True),
    ("POST", PLAN + "/cancel"): Case("b_admin", plan_params, const({"version": 1}), whole_team=True),
    ("POST", PLAN + "/restore"): Case("b_admin", plan_params, const({"version": 1}), whole_team=True),
    ("DELETE", PLAN): Case("b_admin", plan_params, query="?version=1", whole_team=True),
    # Each member for themselves.
    ("PUT", PLAN + "/answer"): Case("b_member", plan_params, const({"answer": "going"}), staff=False),
    # Any teammate who may start an activity.
    ("POST", PLAN + "/start"): Case("b_member", plan_params, const({}), staff=False),
}


# ---------- Tag board exports, sign-in sheet and its layouts ----------
TEMPLATE_LIST = "/api/teams/{team_id}/roster-templates"
TEMPLATE = TEMPLATE_LIST + "/{template_id}"


async def seed_roster_template(db, w):
    from app.models import TeamRosterTemplate

    template = TeamRosterTemplate(team_id=w.B, title="County roster", labels={})
    db.add(template)
    await db.commit()
    w.ids.update(template_id=template.id)


def template_params(w):
    return {**team(w), "template_id": w.ids["template_id"]}


EXPORT_CASES = {
    ("POST", BOARD + "/export"): Case("b_admin", board_params, whole_team=True),
    ("GET", BOARD_LIST + "/sheet-options"): Case("b_admin", team, query="?name=Drill"),
    ("POST", BOARD_LIST + "/sheet"): Case("b_admin", team, const({"blank": True, "name": "Drill"}), whole_team=True),
    ("GET", TEMPLATE_LIST): Case("b_member", team, staff=False),
    ("POST", TEMPLATE_LIST): Case("b_admin", team, const({"title": "Plain"}), whole_team=True),
    ("PUT", TEMPLATE): Case("b_admin", template_params, const({"title": "Renamed", "version": 1}), whole_team=True),
    ("DELETE", TEMPLATE): Case("b_admin", template_params, query="?version=1", whole_team=True),
}


# ---------- Sign-in tablets, as their team manages them. What a tablet itself may call: test_teams_tag_devices.py ----------
DEVICE_LIST = "/api/teams/{team_id}/tag-devices"
DEVICE = DEVICE_LIST + "/{device_id}"


async def seed_tag_device(db, w):
    from app.models import TeamTagDevice

    device = TeamTagDevice(team_id=w.B, name="tag-device-b-secret", key_hash="0" * 64, paired_at=NOW,
                           paired_by_id=w.uid["b_admin"])
    db.add(device)
    await db.commit()
    w.ids.update(device_id=device.id)


def device_params(w):
    return {**team(w), "device_id": w.ids["device_id"]}


DEVICE_CASES = {
    ("GET", DEVICE_LIST): Case("b_admin", team, whole_team=True),
    ("POST", DEVICE_LIST + "/code"): Case("b_admin", team, const({"name": "Front door"}), whole_team=True),
    ("PATCH", DEVICE): Case("b_admin", device_params, const({"name": "Back door"}), whole_team=True),
    ("POST", DEVICE + "/revoke"): Case("b_admin", device_params, whole_team=True),
}


GUIDE_CASES = guide_gate_cases.cases(Case, maintenance_params, const)
SWEEP_CASES = sweep_gate_cases.cases(Case, maintenance_params, const, _document_body)
COVERAGE_CASES = coverage_gate_cases.cases(Case, const)
BINDER_CASES = binder_gate_cases.cases(Case, const)
COUNTY_CASES = county_gate_cases.cases(Case, const)
MEETING_ATTENDANCE_CASES = meeting_attendance_gate_cases.cases(Case)
SECTION_CAPABILITIES = "/api/teams/{section_id}/capabilities"
CAPABILITY_CASES = {
    ("GET", SECTION_CAPABILITIES): Case("s_admin", lambda w: {"section_id": w.S}, whole_team=True),
    ("GET", SECTION_CAPABILITIES + ".csv"): Case("s_admin", lambda w: {"section_id": w.S}, whole_team=True),
}
SECTION_CALENDAR = "/api/teams/{section_id}/calendar"
CALENDAR_DATES = "?start=2026-12-01T00:00:00Z&end=2027-01-01T00:00:00Z"
CALENDAR_CASES = {
    ("GET", SECTION_CALENDAR): Case("s_admin", lambda w: {"section_id": w.S}, query=CALENDAR_DATES),
    ("GET", SECTION_CALENDAR + "/download.ics"): Case("s_admin", lambda w: {"section_id": w.S}, query=CALENDAR_DATES),
    ("POST", SECTION_CALENDAR + "/feed"): Case("s_admin", lambda w: {"section_id": w.S}),
    ("DELETE", SECTION_CALENDAR + "/feed"): Case("s_admin", lambda w: {"section_id": w.S}),
}
RADIO_PLAN_CASES = radio_plan_gate_cases.cases(Case, const)
CALLOUT_CASES = callout_gate_cases.cases(Case, const)
PROCEDURE_CASES = procedure_gate_cases.cases(Case, const)
TEXTING_CASES = texting_gate_cases.cases(Case, const)
EXERCISE_CASES = exercise_gate_cases.cases(Case, const)
INCIDENT_CASES = incident_gate_cases.cases(Case, const)
ANNOUNCEMENT_CASES = announcement_gate_cases.cases(Case, const)


CASES: Dict[tuple, Case] = {
    **BOARD_CASES,
    **MEETING_CASES,
    **TRAINING_SESSION_CASES,
    **PLAN_CASES,
    **EXPORT_CASES,
    **DEVICE_CASES,
    **GUIDE_CASES,
    **SWEEP_CASES,
    **COVERAGE_CASES,
    **BINDER_CASES,
    **COUNTY_CASES,
    **MEETING_ATTENDANCE_CASES,
    **CAPABILITY_CASES,
    **CALENDAR_CASES,
    **RADIO_PLAN_CASES,
    **CALLOUT_CASES,
    **PROCEDURE_CASES,
    **TEXTING_CASES,
    **EXERCISE_CASES,
    **INCIDENT_CASES,
    **ANNOUNCEMENT_CASES,
    **MAINTENANCE_CASES,
    # Teams
    ("GET", "/api/teams"): Case("stranger", lambda w: {}, public=True, staff=False),
    ("POST", "/api/teams"): Case("stranger", lambda w: {}, const({"name": "Another team"}), public=True, staff=False),
    ("GET", "/api/teams/{team_id}"): Case("stranger", team, public=True, staff=False),
    ("PATCH", "/api/teams/{team_id}"): Case("b_admin", team, lambda db, w: _team_patch(db, w)),
    ("POST", "/api/teams/{team_id}/archive"): Case("b_admin", team, ver(Team, team_version=True)),
    ("POST", "/api/teams/{team_id}/delete"): Case("b_admin", team, lambda db, w: _deletion(db, w)),
    ("POST", "/api/teams/{team_id}/restore"): Case("b_admin", team, ver(Team, team_version=True), prepare=_archive_b),
    ("GET", "/api/teams/{team_id}/settings"): Case("b_admin", team),
    ("GET", "/api/teams/{team_id}/getting-started"): Case("b_admin", team),
    # Setup is the administrator's; hints and decisions are read by any team staff, so a unit manager is not refused.
    ("GET", "/api/teams/{team_id}/setup"): Case("b_admin", team),
    ("PUT", "/api/teams/{team_id}/setup/steps/{step}"): Case(
        "b_admin", lambda w: {"team_id": w.B, "step": "names"}, const({"status": "done"}), whole_team=True),
    ("GET", "/api/teams/{team_id}/hints"): Case("b_admin", team),
    ("GET", "/api/teams/{team_id}/decisions"): Case("b_admin", team),
    ("PUT", "/api/teams/{team_id}/settings/{key}"): Case(
        "b_admin", lambda w: {"team_id": w.B, "key": "needs_attention_days"}, _setting_body),
    ("GET", "/api/teams/{team_id}/units"): Case("b_admin", team),
    ("POST", "/api/teams/{team_id}/units"): Case("b_admin", team, const({"name": "East"})),
    ("PATCH", "/api/teams/{team_id}/units/{unit_id}"): Case(
        "b_admin", lambda w: {"team_id": w.B, "unit_id": w.ids["north"]}, _unit_patch_body),
    ("POST", "/api/teams/{team_id}/units/{unit_id}/archive"): Case(
        "b_admin", lambda w: {"team_id": w.B, "unit_id": w.ids["spare"]},
        lambda db, w: _version_body(db, TeamUnit, w.ids["spare"])),
    ("GET", "/api/teams/{team_id}/grants"): Case("b_admin", team),
    ("POST", "/api/teams/{team_id}/grants"): Case("b_admin", team, _grant_body),
    ("DELETE", "/api/teams/{team_id}/grants/{grant_id}"): Case(
        "b_admin", lambda w: {"team_id": w.B, "grant_id": w.ids["grant"]},
        lambda db, w: _version_body(db, TeamGrant, w.ids["grant"])),
    ("GET", "/api/teams/linkable"): Case("b_admin", lambda w: {}, public=True, staff=False),
    ("GET", "/api/teams/eligibility"): Case("stranger", lambda w: {}, public=True, staff=False),
    ("GET", "/api/teams/{team_id}/linked"): Case("stranger", team, public=True, staff=False),
    ("DELETE", "/api/teams/{team_id}/linked/{kind}/{id}"): Case(
        "b_admin", lambda w: {"team_id": w.B, "kind": "net", "id": w.ids["net"]}),
    # Section links
    ("POST", "/api/teams/{team_id}/section-link"): Case(
        "b_admin", team, lambda db, w: _const({"section_team_id": w.S}), prepare=_drop_link),
    ("POST", "/api/teams/{section_id}/section-links/{link_id}/accept"): Case(
        "s_admin", lambda w: {"section_id": w.S, "link_id": w.ids["link"]}, _link_body),
    ("POST", "/api/teams/{section_id}/section-links/{link_id}/decline"): Case(
        "s_admin", lambda w: {"section_id": w.S, "link_id": w.ids["link"]}, _link_body),
    ("POST", "/api/teams/{section_id}/section-links/{link_id}/end"): Case(
        "s_admin", lambda w: {"section_id": w.S, "link_id": w.ids["link"]}, _link_body, prepare=_activate_link),
    ("POST", "/api/teams/{team_id}/section-link/end"): Case("b_admin", team, _team_end_body, prepare=_activate_link),
    ("GET", "/api/teams/{section_id}/section-links"): Case("s_admin", lambda w: {"section_id": w.S}),
    ("GET", "/api/teams/{team_id}/section-share"): Case("b_admin", team),
    # Roster and records
    ("GET", "/api/teams/{team_id}/roster"): Case("b_admin", team),
    # The caller's own standing on the team; for anyone else it says only "not a member".
    ("GET", "/api/teams/{team_id}/me"): Case("b_member", team, public=True, staff=False),
    ("GET", "/api/teams/{team_id}/members/{membership_id}"): Case("b_admin", rec("south_rec")),
    ("POST", "/api/teams/{team_id}/members"): Case("b_admin", team, const({"first_name": "Nell", "stage": "active"})),
    ("PATCH", "/api/teams/{team_id}/members/{membership_id}/profile"): Case("b_admin", rec("south_rec"), _profile_body),
    ("PATCH", "/api/teams/{team_id}/members/{membership_id}/membership"): Case(
        "b_admin", rec("south_rec"), member_ver("south_rec", joined_on="2025-01-01")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/unit-number"): Case(
        "b_admin", rec("south_rec"), member_ver("south_rec", number=8)),
    ("DELETE", "/api/teams/{team_id}/members/{membership_id}/unit-number"): Case(
        "b_admin", rec("south_rec"), member_ver("south_rec"), prepare=_issue_number),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/appointments"): Case(
        "b_admin", rec("south_rec"), member_ver("south_rec", title="AEC")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/appointments/{appointment_id}/end"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "appointment_id": w.ids["appointment"]},
        member_ver("south_rec", ends_on=str(date.today()))),
    # Reviewing an imported title: team administrators only (access.may_review_appointment).
    ("POST", "/api/teams/{team_id}/members/{membership_id}/appointments/{appointment_id}/approve"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "appointment_id": w.ids["pending_title"]}, member_ver("south_rec")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/appointments/{appointment_id}/decline"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "appointment_id": w.ids["pending_title"]}, member_ver("south_rec")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/units"): Case("b_admin", rec("south_rec"), _assign_body),
    ("PATCH", "/api/teams/{team_id}/members/{membership_id}/units/{assignment_id}"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "assignment_id": w.ids["assignment"]},
        member_ver("south_rec", is_primary=False)),
    ("DELETE", "/api/teams/{team_id}/members/{membership_id}/units/{assignment_id}"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "assignment_id": w.ids["assignment"]}, member_ver("south_rec")),
    ("PATCH", "/api/teams/{team_id}/members/{membership_id}/staff-note"): Case(
        "b_admin", rec("south_rec"), member_ver("south_rec", staff_note="note")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/clear-contact"): Case(
        "b_admin", rec("hist_rec"), member_ver("hist_rec")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/confirm"): Case(
        "b_admin", rec("south_rec"), member_ver("south_rec")),
    # Record review (5.11): a follow-up is roster staff's, over the record.
    ("POST", "/api/teams/{team_id}/members/{membership_id}/follow-ups"): Case(
        "b_admin", rec("south_rec"), member_ver("south_rec", method="phone", outcome="no_answer")),
    # Needs attention: anyone who can see a listed team's page gets an answer, empty when they may act
    # on nothing (team A's administrator included), so it is checked for leaks only. Who sees which row
    # is tested in test_teams_review.py.
    ("GET", "/api/teams/{team_id}/attention"): Case("b_admin", team, public=True),
    # Change requests: a member asks about their own record; staff decide.
    ("POST", "/api/teams/{team_id}/members/{membership_id}/change-requests"): Case(
        "b_member", rec("member"), const({"field": "unit_number", "proposed": None}), staff=False),
    ("GET", "/api/teams/{team_id}/change-requests"): Case("b_admin", team),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/change-requests/{change_id}/withdraw"): Case(
        "b_member", lambda w: {**rec("member")(w), "change_id": w.ids["change"]}, staff=False),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/change-requests/{change_id}/approve"): Case(
        "b_admin", lambda w: {**rec("member")(w), "change_id": w.ids["change"]}, _approve_change_body),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/change-requests/{change_id}/decline"): Case(
        "b_admin", lambda w: {**rec("member")(w), "change_id": w.ids["change"]}),
    # Member stations: the member and roster staff in scope, like skills.
    ("POST", "/api/teams/{team_id}/members/{membership_id}/stations"): Case(
        "b_admin", rec("south_rec"), const({"kind": "vehicle", "name": "Truck", "bands": ["2m"]})),
    ("PATCH", "/api/teams/{team_id}/members/{membership_id}/stations/{station_id}"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "station_id": w.ids["station"]},
        lambda db, w: _station_body(db, w, name="Shack")),
    ("DELETE", "/api/teams/{team_id}/members/{membership_id}/stations/{station_id}"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "station_id": w.ids["station"]}, lambda db, w: _station_body(db, w)),
    # Member equipment: the member and roster staff in scope, like stations; the serial number is private.
    ("POST", "/api/teams/{team_id}/members/{membership_id}/equipment"): Case(
        "b_admin", rec("south_rec"), const({"category": "antenna", "make_model": "Dipole kit"})),
    ("PATCH", "/api/teams/{team_id}/members/{membership_id}/equipment/{item_id}"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "item_id": w.ids["equipment"]},
        lambda db, w: _equipment_body(db, w, "equipment", make_model="Yaesu FT-991A (new)")),
    ("DELETE", "/api/teams/{team_id}/members/{membership_id}/equipment/{item_id}"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "item_id": w.ids["spare_item"]},
        lambda db, w: _equipment_body(db, w, "spare_item")),
    # Issued items: roster staff over the record only; the member reads their own on the member page.
    ("POST", "/api/teams/{team_id}/members/{membership_id}/issued-items"): Case(
        "b_admin", rec("south_rec"), member_ver("south_rec", kind="vest", size="L")),
    ("PATCH", "/api/teams/{team_id}/members/{membership_id}/issued-items/{item_id}"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "item_id": w.ids["issued"]}, member_ver("south_rec", number="X1")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/issued-items/{item_id}/return"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "item_id": w.ids["issued"]},
        member_ver("south_rec", returned_on=NOW.date().isoformat())),
    ("DELETE", "/api/teams/{team_id}/members/{membership_id}/issued-items/{item_id}"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "item_id": w.ids["issued"]}, member_ver("south_rec")),
    # Station tests: the member records their own, staff over the record review; searched by roster staff.
    ("POST", "/api/teams/{team_id}/members/{membership_id}/stations/{station_id}/tests"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "station_id": w.ids["station"]},
        lambda db, w: _const({"combination_id": w.ids["combination"], "tested_on": NOW.date().isoformat(),
                              "result": "failed"})),
    ("PATCH", "/api/teams/{team_id}/members/{membership_id}/stations/{station_id}/tests/{test_id}"): Case(
        "b_admin", _station_test, lambda db, w: _station_test_body(db, w, result="partial")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/stations/{station_id}/tests/{test_id}/review"): Case(
        "b_admin", _station_test, lambda db, w: _station_test_body(db, w)),
    ("DELETE", "/api/teams/{team_id}/members/{membership_id}/stations/{station_id}/tests/{test_id}"): Case(
        "b_admin", _station_test, lambda db, w: _station_test_body(db, w)),
    ("GET", "/api/teams/{team_id}/roster/station-search"): Case(
        "b_admin", team, query="?q=" + quote(json.dumps({"lines": [{"band": "2m", "mode": "FM voice"}],
                                                        "tested": True}))),
    # Saved roster views: roster staff list and save; whoever saved one, or a team administrator, changes it.
    ("GET", "/api/teams/{team_id}/roster/views"): Case("b_admin", team),
    ("POST", "/api/teams/{team_id}/roster/views"): Case("b_admin", team, const({"name": "HF net control", "builtin": "reserve"})),
    ("PATCH", "/api/teams/{team_id}/roster/views/{view_id}"): Case(
        "b_admin", saved_view, lambda db, w: _version_extra(db, TeamSavedView, w.ids["saved_view"], name="Renamed view")),
    ("DELETE", "/api/teams/{team_id}/roster/views/{view_id}"): Case("b_admin", saved_view, ver(TeamSavedView, "saved_view")),
    # Team fields: administrators define them; values travel on the member routes.
    ("GET", "/api/teams/{team_id}/custom-fields"): Case("b_admin", team),
    ("POST", "/api/teams/{team_id}/custom-fields"): Case("b_admin", team, const({"label": "Apparel size", "kind": "text"})),
    ("PATCH", "/api/teams/{team_id}/custom-fields/{field_id}"): Case(
        "b_admin", field("spare_field"), lambda db, w: _field_body(db, w, "spare_field", label="Shirt given")),
    ("POST", "/api/teams/{team_id}/custom-fields/{field_id}/archive"): Case(
        "b_admin", field("spare_field"), lambda db, w: _field_body(db, w, "spare_field")),
    ("POST", "/api/teams/{team_id}/custom-fields/{field_id}/restore"): Case(
        "b_admin", field("old_field"), lambda db, w: _field_body(db, w, "old_field")),
    ("DELETE", "/api/teams/{team_id}/custom-fields/{field_id}"): Case(
        "b_admin", field("spare_field"), lambda db, w: _field_body(db, w, "spare_field")),
    ("PUT", "/api/teams/{team_id}/custom-fields/order"): Case(
        "b_admin", team, lambda db, w: _const({"ids": [w.ids["spare_field"], w.ids["staff_field"]]})),
    # Exports
    ("GET", "/api/teams/{team_id}/roster/export/preview"): Case("b_admin", team, query="?kind=staff"),
    ("GET", "/api/teams/{team_id}/roster/export.csv"): Case("b_admin", team, query="?kind=staff"),
    ("GET", "/api/teams/{team_id}/me/export.json"): Case("b_member", team, staff=False),
    # Applications
    ("POST", "/api/teams/{team_id}/applications"): Case(
        "stranger", team, const({"answers": {}, "data_use_accepted": True, "submit": False}), public=True, staff=False),
    ("GET", "/api/teams/{team_id}/applications"): Case("b_admin", team),
    ("GET", "/api/teams/{team_id}/applications/mine"): Case("b_applicant", team, staff=False),
    ("PATCH", "/api/teams/{team_id}/applications/mine"): Case(
        "b_applicant", team, lambda db, w: _draft_body(db, w, answers={}), staff=False),
    ("POST", "/api/teams/{team_id}/applications/mine/submit"): Case(
        "b_applicant", team, lambda db, w: _draft_body(db, w, data_use_accepted=True), staff=False),
    ("POST", "/api/teams/{team_id}/applications/mine/withdraw"): Case(
        "b_applicant", team, lambda db, w: _draft_body(db, w), staff=False),
    ("GET", "/api/teams/{team_id}/applications/{application_id}"): Case(
        "b_admin", lambda w: {"team_id": w.B, "application_id": w.ids["pending"]}),
    ("POST", "/api/teams/{team_id}/applications/{application_id}/approve"): Case(
        "b_admin", lambda w: {"team_id": w.B, "application_id": w.ids["pending"]},
        lambda db, w: _pending_body(db, w, next_step="meeting", stage="interested")),
    ("POST", "/api/teams/{team_id}/applications/{application_id}/decline"): Case(
        "b_admin", lambda w: {"team_id": w.B, "application_id": w.ids["pending"]}, lambda db, w: _pending_body(db, w)),
    # Invites and claims
    ("POST", "/api/teams/{team_id}/members/{membership_id}/invite"): Case("b_admin", rec("open_rec"), const({})),
    ("POST", "/api/teams/{team_id}/members/ask-update"): Case(
        "b_admin", team, _ask_body),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/invite/{invite_id}/revoke"): Case(
        "b_admin", lambda w: {**rec("open_rec")(w), "invite_id": w.ids["open_invite"]}),
    ("GET", "/api/teams/invites/{token}"): Case(
        "stranger", lambda w: {"token": w.tokens["open"]}, token=True, staff=False),
    ("POST", "/api/teams/invites/{token}/claim"): Case(
        "b_open_owner", lambda w: {"token": w.tokens["open"]}, token=True, staff=False),
    ("GET", "/api/teams/{team_id}/claims"): Case("b_admin", team),
    ("POST", "/api/teams/{team_id}/claims/{invite_id}/approve"): Case(
        "b_admin", lambda w: {"team_id": w.B, "invite_id": w.ids["held_invite"]}, _held_body),
    ("POST", "/api/teams/{team_id}/claims/{invite_id}/decline"): Case(
        "b_admin", lambda w: {"team_id": w.B, "invite_id": w.ids["held_invite"]}, _held_body),
    # History
    ("GET", "/api/teams/{team_id}/history"): Case("b_admin", team),
    # Roster import: whole-team roster staff only. Support access reads the list.
    ("GET", "/api/teams/{team_id}/imports"): Case("b_admin", team, whole_team=True),
    ("POST", "/api/teams/{team_id}/imports"): Case(
        "b_admin", team, const({"files": {"file": ("more.csv", b"First\r\nNell\r\n", "text/csv")},
                                "data": {"kind": "members"}}), multipart=True, whole_team=True),
    ("GET", "/api/teams/{team_id}/imports/reference-keys.csv"): Case(
        "b_admin", team, query="?namespace=Roster%20spreadsheet", whole_team=True),
    ("GET", "/api/teams/{team_id}/imports/template.csv"): Case("b_admin", team, query="?example=true", whole_team=True),
    ("GET", "/api/teams/{team_id}/imports/{batch_id}"): Case("b_admin", batch("import_draft"), whole_team=True),
    ("DELETE", "/api/teams/{team_id}/imports/{batch_id}"): Case(
        "b_admin", batch("import_draft"), batch_ver("import_draft"), whole_team=True),
    ("PUT", "/api/teams/{team_id}/imports/{batch_id}/mapping"): Case(
        "b_admin", batch("import_draft"), batch_ver("import_draft", columns={"First": "first_name"}), whole_team=True),
    ("GET", "/api/teams/{team_id}/imports/{batch_id}/rows"): Case("b_admin", batch("import_draft"), whole_team=True),
    ("PUT", "/api/teams/{team_id}/imports/{batch_id}/rows/{row_id}"): Case(
        "b_admin", lambda w: {**batch("import_draft")(w), "row_id": w.ids["import_draft_row"]},
        batch_ver("import_draft", decision="skip"), whole_team=True),
    ("POST", "/api/teams/{team_id}/imports/{batch_id}/rows/accept-suggested"): Case(
        "b_admin", batch("import_draft"), batch_ver("import_draft"), whole_team=True),
    ("POST", "/api/teams/{team_id}/imports/{batch_id}/commit"): Case(
        "b_admin", batch("import_draft"), batch_ver("import_draft"), whole_team=True),
    ("POST", "/api/teams/{team_id}/imports/{batch_id}/reverse"): Case(
        "b_admin", batch("import_done"), batch_ver("import_done"), whole_team=True),
    ("GET", "/api/teams/{team_id}/imports/{batch_id}/corrections.csv"): Case(
        "b_admin", batch("import_draft"), whole_team=True),
    # Shared library references: not under a team. Anyone reads them; only a
    # site admin in admin mode writes, so step 1 (another team's administrator)
    # is the refusal checked here, and test_teams_library.py covers the rest.
    ("GET", "/api/teams/library/references"): Case("stranger", lambda w: {}, public=True, staff=False),
    ("POST", "/api/teams/library/references"): Case(
        "site_admin", lambda w: {}, const({"title": "New", "organization": "FEMA", "url": "https://example.com",
                                           "category": "form"}), staff=False),
    ("PATCH", "/api/teams/library/references/{reference_id}"): Case(
        "site_admin", lambda w: {"reference_id": w.ids["reference"]}, lambda db, w: _ref_body(db, w, title="Renamed"),
        staff=False),
    ("POST", "/api/teams/library/references/{reference_id}/retire"): Case(
        "site_admin", lambda w: {"reference_id": w.ids["reference"]}, lambda db, w: _ref_body(db, w), staff=False),
    # Team library
    ("GET", "/api/teams/{team_id}/library"): Case("stranger", team, public=True),
    ("GET", "/api/teams/{team_id}/library/{item_id}"): Case("b_admin", lib("page")),
    ("GET", "/api/teams/{team_id}/library/{item_id}/versions/{version_id}"): Case(
        "b_admin", lambda w: {**lib("page")(w), "version_id": w.ids["page_version"]}),
    ("GET", "/api/teams/{team_id}/library/{item_id}/files/{file_id}"): Case(
        "b_admin", lambda w: {**lib("file_item")(w), "file_id": w.ids["file"]}),
    ("POST", "/api/teams/{team_id}/library"): Case(
        "b_admin", team, const({"kind": "link", "title": "Repeater map", "category": "reference",
                                "url": "https://example.com/map"})),
    ("POST", "/api/teams/{team_id}/library/files"): Case("b_admin", team, lambda db, w: _const(_upload())),
    ("PATCH", "/api/teams/{team_id}/library/{item_id}"): Case(
        "b_admin", lib("page"), lambda db, w: _item_body(db, w, "page", title="Renamed")),
    ("POST", "/api/teams/{team_id}/library/{item_id}/file"): Case(
        "b_admin", lib("file_item"), lambda db, w: _replace_body(db, w)),
    ("DELETE", "/api/teams/{team_id}/library/{item_id}"): Case(
        "b_admin", lib("page"), lambda db, w: _item_body(db, w, "page")),
    # Equipment: teammates read the register (never serial numbers or notes);
    # team administrators and equipment managers write.
    ("GET", "/api/teams/{team_id}/assets"): Case("b_admin", team),
    ("GET", "/api/teams/{team_id}/assets/{asset_id}"): Case("b_admin", asset("kit")),
    ("POST", "/api/teams/{team_id}/assets"): Case("b_admin", team, const({"name": "Radio", "category": "radio"})),
    ("PATCH", "/api/teams/{team_id}/assets/{asset_id}"): Case("b_admin", asset("kit"), asset_ver("kit", name="Go-kit 3")),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/retire"): Case("b_admin", asset("loose"), asset_ver("loose")),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/restore"): Case(
        "b_admin", asset("retired_asset"), asset_ver("retired_asset")),
    # Equipment custody (routers/teams_custody.py). b_member holds the kit, so
    # these also check that holding an item grants no custodian action.
    ("GET", "/api/teams/{team_id}/assets/{asset_id}/custody"): Case("b_admin", asset("kit")),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/checkout"): Case(
        "b_admin", asset("loose"), custody_body("loose", "gate-checkout-0001", membership_id=lambda w: w.ids["member"])),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/transfer"): Case(
        "b_admin", asset("loose"),
        custody_body("loose", "gate-transfer-0001", to=lambda w: {"kind": "in_kit", "kit_id": w.ids["kit"]})),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/return"): Case(
        "b_admin", asset("kit"), custody_body("kit", "gate-return-0001", to={"kind": "location", "place": "EMA office"})),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/to-repair"): Case(
        "b_admin", asset("loose"), custody_body("loose", "gate-repair-0001", destination="Radio shop",
                                                liaison_membership_id=lambda w: w.ids["member"])),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/from-repair"): Case(
        "b_admin", asset("loose"), custody_body("loose", "gate-fromrepair-0001", to={"kind": "location", "place": "Shelf"}),
        prepare=_custody_prepare("to-repair", "loose", destination="Radio shop",
                                 liaison_membership_id=lambda w: w.ids["member"])),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/missing"): Case(
        "b_admin", asset("loose"), custody_body("loose", "gate-missing-0001",
                                                investigator_membership_id=lambda w: w.ids["member"])),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/found"): Case(
        "b_admin", asset("loose"), custody_body("loose", "gate-found-0001", to={"kind": "location", "place": "Shelf"}),
        prepare=_custody_prepare("missing", "loose", investigator_membership_id=lambda w: w.ids["member"])),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/correction"): Case(
        "b_admin", asset("kit"), custody_body("kit", "gate-correction-0001", corrects_event_id=lambda w: w.ids["kit_event"],
                                              to={"kind": "location", "place": "EMA office"}, note="Never left")),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/acknowledge"): Case(
        "b_admin", asset("loose"), const({"method": "phone"}),
        prepare=_custody_prepare("checkout", "loose", membership_id=lambda w: w.ids["member"])),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/problem"): Case(
        "b_admin", asset("loose"), const({"request_id": "gate-problem-0001", "note": "Cracked case"})),
    # Served agencies: every teammate reads the list (b_member's read is checked for
    # leaks of the notes and agreement); only agency staff write. A unit manager is
    # neither, so whole_team adds them to the refused.
    ("GET", "/api/teams/{team_id}/agencies"): Case("b_admin", team, query="?include_archived=true", whole_team=True),
    ("POST", "/api/teams/{team_id}/agencies"): Case("b_admin", team, const({"name": "Red Cross"}), whole_team=True),
    ("PATCH", "/api/teams/{team_id}/agencies/{agency_id}"): Case(
        "b_admin", agency("agency"), ver(TeamServedAgency, "agency"), whole_team=True),
    ("POST", "/api/teams/{team_id}/agencies/{agency_id}/archive"): Case(
        "b_admin", agency("agency"), ver(TeamServedAgency, "agency"), whole_team=True),
    ("POST", "/api/teams/{team_id}/agencies/{agency_id}/restore"): Case(
        "b_admin", agency("archived_agency"), ver(TeamServedAgency, "archived_agency"), whole_team=True),
    ("POST", "/api/teams/{team_id}/agencies/{agency_id}/contacts"): Case(
        "b_admin", agency("agency"), const({"name": "Eve Officer"}), whole_team=True),
    ("PATCH", "/api/teams/{team_id}/agencies/{agency_id}/contacts/{contact_id}"): Case(
        "b_admin", agency_contact, ver(TeamAgencyContact, "agency_contact"), whole_team=True),
    ("DELETE", "/api/teams/{team_id}/agencies/{agency_id}/contacts/{contact_id}"): Case(
        "b_admin", agency_contact, ver(TeamAgencyContact, "agency_contact"), whole_team=True),
    ("PUT", "/api/teams/{team_id}/agencies/{agency_id}/contacts/order"): Case(
        "b_admin", agency("agency"), lambda db, w: _const({"ids": [w.ids["agency_contact"]]}), whole_team=True),
    # Locations: every teammate reads the list (b_member's read is checked for leaks of the
    # address, coordinates, notes, extra columns and the unstaffed location's name); only team
    # administrators write, so a unit manager is refused too. A unit manager holds a grant, so
    # they read every location like any other staff: the GET case does not probe them.
    ("GET", "/api/teams/{team_id}/locations"): Case("b_admin", team, query="?include_archived=true"),
    ("POST", "/api/teams/{team_id}/locations"): Case("b_admin", team, const({"name": "Team B annex"}), whole_team=True),
    ("PATCH", "/api/teams/{team_id}/locations/{location_id}"): Case(
        "b_admin", location("location"), ver(TeamLocation, "location"), whole_team=True),
    ("POST", "/api/teams/{team_id}/locations/{location_id}/archive"): Case(
        "b_admin", location("location"), ver(TeamLocation, "location"), whole_team=True),
    ("POST", "/api/teams/{team_id}/locations/{location_id}/restore"): Case(
        "b_admin", location("archived_location"), ver(TeamLocation, "archived_location"), whole_team=True),
    ("POST", "/api/teams/{team_id}/locations/import/preview"): Case(
        "b_admin", team, const({"items": [{"name": "Imported B hall"}]}), whole_team=True),
    ("POST", "/api/teams/{team_id}/locations/import"): Case(
        "b_admin", team, const({"items": [{"name": "Imported B hall"}]}), whole_team=True),
    ("GET", "/api/teams/{team_id}/locations/template.csv"): Case("b_admin", team, query="?example=true", whole_team=True),
    ("POST", "/api/teams/{team_id}/locations/read-file"): Case(
        "b_admin", team, const(Multipart(files={"file": ("sites.csv", b"Name\nHall\n", "text/csv")}, data={})), whole_team=True),
    # Training: every teammate reads the list (b_member's read is checked for leaks);
    # team administrators and whole-team roster managers change it, so a unit manager
    # is refused too. Records: staff over the record (south_rec is outside the unit
    # manager's unit); the member's own writes are tested in test_teams_training.py.
    ("GET", "/api/teams/{team_id}/training"): Case("b_admin", team, whole_team=True),
    ("PUT", "/api/teams/{team_id}/training/start"): Case("b_admin", team, _training_start_body, whole_team=True),
    ("POST", "/api/teams/{team_id}/training/requirements"): Case(
        "b_admin", team, const({"course_key": "is-120", "level": "Advanced"}), whole_team=True),
    ("PUT", "/api/teams/{team_id}/training/requirements/order"): Case(
        "b_admin", team, lambda db, w: _const({"ids": [w.ids["training_req"]]}), whole_team=True),
    ("PATCH", "/api/teams/{team_id}/training/requirements/{row_id}"): Case(
        "b_admin", training_row, lambda db, w: _version_extra(db, TeamTrainingRequirement, w.ids["training_req"],
                                                              required=False), whole_team=True),
    ("DELETE", "/api/teams/{team_id}/training/requirements/{row_id}"): Case(
        "b_admin", training_row, ver(TeamTrainingRequirement, "training_req"), whole_team=True),
    ("POST", "/api/teams/{team_id}/training/courses"): Case(
        "b_admin", team, const({"name": "Net control class"}), whole_team=True),
    ("PATCH", "/api/teams/{team_id}/training/courses/{course_id}"): Case(
        "b_admin", training_course("training_course"), lambda db, w: _version_extra(
            db, TeamTrainingCourse, w.ids["training_course"], renewal_months=12), whole_team=True),
    ("POST", "/api/teams/{team_id}/training/courses/{course_id}/archive"): Case(
        "b_admin", training_course("spare_course"), ver(TeamTrainingCourse, "spare_course"), whole_team=True),
    ("GET", "/api/teams/{team_id}/members/{membership_id}/training"): Case("b_admin", rec("south_rec")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/training"): Case(
        "b_admin", rec("south_rec"), member_ver("south_rec", course_key="is-700")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/training/check-all"): Case(
        "b_admin", rec("south_rec"), member_ver("south_rec")),
    ("PATCH", "/api/teams/{team_id}/members/{membership_id}/training/{record_id}"): Case(
        "b_admin", training_record, member_ver("south_rec", completed_on="2026-03-04")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/training/{record_id}/check"): Case(
        "b_admin", training_record, member_ver("south_rec")),
    ("DELETE", "/api/teams/{team_id}/members/{membership_id}/training/{record_id}"): Case(
        "b_admin", training_record, member_ver("south_rec")),
    # Certificates: read by whoever reads the record (its bytes and name are in
    # SECRETS), written by staff over it; the member's own are in
    # test_teams_training_certificates.py.
    ("GET", "/api/teams/{team_id}/members/{membership_id}/training/{record_id}/certificate"): Case(
        "b_admin", training_record),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/training/{record_id}/certificate"): Case(
        "b_admin", training_record, lambda db, w: _certificate_body(db, w)),
    ("DELETE", "/api/teams/{team_id}/members/{membership_id}/training/{record_id}/certificate"): Case(
        "b_admin", training_record, member_ver("south_rec")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/training/with-certificate"): Case(
        "b_admin", rec("south_rec"), lambda db, w: _record_with_certificate_body(db, w)),
    # The Task Book: adding its tasks is a list change; level records are
    # written by staff over the record (south_rec is outside the unit manager's unit).
    ("POST", "/api/teams/{team_id}/training/requirements/task-book-tasks"): Case(
        "b_admin", team, whole_team=True, prepare=_task_book_start),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/training/levels"): Case(
        "b_admin", rec("south_rec"), member_ver("south_rec", level="Intermediate", signed_on="2026-03-04",
                                                outcome="recommended"), prepare=_task_book_start),
    ("PATCH", "/api/teams/{team_id}/members/{membership_id}/training/levels/{level_id}"): Case(
        "b_admin", training_level, member_ver("south_rec", outcome="needs_training")),
    ("DELETE", "/api/teams/{team_id}/members/{membership_id}/training/levels/{level_id}"): Case(
        "b_admin", training_level, member_ver("south_rec")),
    # Owners, acquisition, ownership rows and donations. Everything but an owner's
    # name is for team admin and equipment manager only; the section leader, a
    # teammate, a holder and a roster manager read and write none of it.
    ("GET", "/api/teams/{team_id}/asset-owners"): Case("b_admin", team, query="?include_archived=true"),
    ("POST", "/api/teams/{team_id}/asset-owners"): Case("b_admin", team, const({"name": "Gate Other Owner", "kind": "other"})),
    ("PATCH", "/api/teams/{team_id}/asset-owners/{owner_id}"): Case(
        "b_admin", owner("owner_club"), owner_ver("owner_club", exempt_501c3="pending")),
    ("POST", "/api/teams/{team_id}/asset-owners/{owner_id}/archive"): Case(
        "b_admin", owner("owner_ema"), owner_ver("owner_ema")),
    ("POST", "/api/teams/{team_id}/asset-owners/{owner_id}/restore"): Case(
        "b_admin", owner("owner_ema"), lambda db, w: _owner_restore_body(db, w), prepare=_archive_owner),
    ("GET", "/api/teams/{team_id}/assets/{asset_id}/ownership"): Case("b_admin", asset("owned")),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/ownership"): Case(
        "b_admin", asset("owned"), asset_event_body("owned", kind="transferred", to_owner_id=lambda w: w.ids["owner_ema"],
                                                    happened_on=_day(5))),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/ownership/{event_id}/correction"): Case(
        "b_admin", ownership("owned", "ev_doc"),
        asset_event_body("owned", kind="acquired", to_owner_id=lambda w: w.ids["owner_club"], happened_on=_day(401),
                         note="Date was a day earlier")),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/ownership/{event_id}/document"): Case(
        "b_admin", ownership("owned2", "ev_nodoc"), _document_body),
    ("GET", "/api/teams/{team_id}/assets/{asset_id}/ownership/{event_id}/document"): Case(
        "b_admin", ownership("owned", "ev_doc")),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/ownership/{event_id}/donation"): Case(
        "b_admin", ownership("owned2", "ev_nodoc"),
        const({"donor_name": "Gate Donor", "received_on": _day(30), "description": "Gate radio"})),
    ("PATCH", "/api/teams/{team_id}/assets/{asset_id}/ownership/{event_id}/donation"): Case(
        "b_admin", ownership("owned", "ev_doc"), donation_ver("donation", condition="Works")),
    ("GET", "/api/teams/{team_id}/assets/{asset_id}/ownership/{event_id}/donation/letter"): Case(
        "b_admin", ownership("owned", "ev_doc")),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/ownership/{event_id}/donation/acknowledgment-sent"): Case(
        "b_admin", ownership("owned", "ev_doc"), donation_ver("donation")),
    ("POST", "/api/teams/{team_id}/assets/{asset_id}/ownership/{event_id}/donation/form-8282-filed"): Case(
        "b_admin", ownership("gift", "ev_gift"), donation_ver("gift_donation")),
    ("POST", "/api/teams/{team_id}/members/{membership_id}/equipment/{item_id}/give-to-team"): Case(
        "b_admin", lambda w: {**rec("south_rec")(w), "item_id": w.ids["spare_item"]}, _give_body),
    ("GET", "/api/teams/{team_id}/asset-reports/by-owner"): Case("b_admin", team),
    ("GET", "/api/teams/{team_id}/asset-reports/donations"): Case("b_admin", team, query="?year=2025"),
}


async def _version_extra(db, model, id_, **extra):
    return {"version": await version(db, model, id_), **extra}


async def _certificate_body(db, w):
    v = await version(db, TeamMembership, w.ids["south_rec"])
    return Multipart(files={"file": ("cert.pdf", b"%PDF-1.4 new certificate", "application/pdf")}, data={"version": str(v)})


async def _record_with_certificate_body(db, w):
    v = await version(db, TeamMembership, w.ids["south_rec"])
    return Multipart(files={"file": ("cert.png", b"\x89PNG\r\n\x1a\n gate", "image/png")},
                     data={"data": json.dumps({"version": v, "course_key": "is-700"})})


def _upload():
    return Multipart(files={"file": ("plan.pdf", b"%PDF-1.4 gate", "application/pdf")},
                     data={"data": json.dumps({"title": "Plan", "category": "manual", "visibility": "staff"})})


async def _replace_body(db, w):
    v = await version(db, TeamLibraryItem, w.ids["file_item"])
    return Multipart(files={"file": ("plan.pdf", b"%PDF-1.4 new", "application/pdf")}, data={"version": str(v)})


async def _ref_body(db, w, **extra):
    return {"version": await version(db, LibraryReference, w.ids["reference"]), **extra}


async def _item_body(db, w, name, **extra):
    return {"version": await version(db, TeamLibraryItem, w.ids[name]), **extra}


async def _station_test_body(db, w, **extra):
    return {"version": await version(db, TeamStationTest, w.ids["station_test"]), **extra}


async def _equipment_body(db, w, name, **extra):
    return {"version": await version(db, TeamMemberEquipment, w.ids[name]), **extra}


async def _station_body(db, w, **extra):
    return {"version": await version(db, TeamStationConfig, w.ids["station"]), **extra}


async def _team_patch(db, w):
    return {"version": await version(db, Team, w.B), "description": "Changed"}


async def _deletion(db, w):
    return {"version": await version(db, Team, w.B), "name": await db.scalar(select(Team.name).where(Team.id == w.B))}


async def _version_body(db, model, id_):
    return {"version": await version(db, model, id_)}


async def _in_maine(db, w):
    """Teams A and B, so a refusal is for who asked and not for where the team is."""
    for team_id in (w.A, w.B):
        row = await db.get(Team, team_id)
        row.country, row.region, row.programs = "US", "ME", json.dumps(["ares"])
    await db.commit()


def teams_routes():
    spec = app.openapi()
    return sorted((method.upper(), path) for path, ops in spec["paths"].items()
                  if path.startswith("/api/teams") for method in ops)


def test_every_teams_route_has_a_gate_case():
    """A new route fails here until it is probed below."""
    assert set(teams_routes()) == set(CASES)


# ========== PROBES ==========

def _url(path, params, query=""):
    return path.format(**params) + query


def _headers(user_id):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(user_id)})}"}


async def _call(client, method, url, user_id, body, multipart=False):
    kwargs = {"headers": _headers(user_id)}
    if multipart:
        kwargs.update(body)
    elif isinstance(body, Multipart):
        kwargs["files"], kwargs["data"] = body.files, body.data
    elif body is not None:
        kwargs["json"] = body
    return await client.request(method, url, **kwargs)


async def fingerprint(db):
    """Every Teams row except the history (a refusal may be logged there)."""
    db.expire_all()
    rows = {}
    for table in Base.metadata.sorted_tables:
        if (table.name == "teams" or table.name.startswith(("team_", "text_", "incident", "section_status"))) and table.name not in ("team_history", "team_invites"):
            rows[table.name] = [tuple(r) for r in (await db.execute(select(table).order_by(*table.primary_key.columns))).all()]
    return rows


def _leaks(response):
    text = response.text
    return [s for s in SECRETS if s in text]


def _ok(response):
    return 200 <= response.status_code < 300


async def _sub_ids_from_b(w, params):
    """The altered identifier: team A's id in the path, every other id team B's."""
    altered = dict(params)
    if "team_id" in altered:
        altered["team_id"] = w.A
    if "section_id" in altered:
        altered["section_id"] = w.A
    return altered


SUPPRESSED = ("b_revoked", "b_hist_admin", "b_interested_admin", "b_member", "stranger", "site_admin", "a_admin")


@pytest.mark.parametrize("route", sorted(CASES), ids=lambda r: f"{r[0]} {r[1]}")
async def test_gate(client, db, route, monkeypatch):
    method, path = route
    case = CASES[route]
    w = await build(db)
    if (route in BOARD_CASES and route != ("POST", BOARD_LIST)) or route in EXPORT_CASES or route in MEETING_CASES:
        await seed_tag_board(db, w)
    if route[1] == CREDIT:
        await seed_tag_board(db, w)
        await seed_activity_training(db, w)
    if route in MEETING_CASES:
        await seed_meeting(db, w, route)
    if route in PLAN_CASES:
        await seed_planned(db, w, route)
    if route in EXPORT_CASES:
        await seed_roster_template(db, w)
    if route in DEVICE_CASES:
        await seed_tag_device(db, w)
    if route in GUIDE_CASES:
        await guide_gate_cases.seed(db, w, NOW)
    if route in SWEEP_CASES:
        await sweep_gate_cases.seed(client, db, w)
    if route in COVERAGE_CASES:
        await coverage_gate_cases.seed(db, w, NOW)
    if route in MEETING_ATTENDANCE_CASES:
        await meeting_attendance_gate_cases.seed(db, w)
    if route in COUNTY_CASES:
        await county_gate_cases.seed(db, w, NOW)
    if route in RADIO_PLAN_CASES:
        await radio_plan_gate_cases.seed(db, w, NOW)
    if route in CALLOUT_CASES:
        await callout_gate_cases.seed(db, w, NOW)
    if route in PROCEDURE_CASES:
        await procedure_gate_cases.seed(db, w, NOW)
    if route in TEXTING_CASES or route[1].endswith("/callouts/text-preview"):
        await texting_gate_cases.seed(db, w, NOW, monkeypatch)
    if route in EXERCISE_CASES:
        await exercise_gate_cases.seed(db, w, NOW)
    if route in ANNOUNCEMENT_CASES:
        await announcement_gate_cases.seed(db, w, NOW)
    if route in INCIDENT_CASES:
        await incident_gate_cases.seed(db, w, NOW)
    if route in MAINTENANCE_CASES:
        await seed_maintenance(db, w)
    if route[1].startswith(CERT):
        await _in_maine(db, w)
    params = case.params(w)

    async def body():
        return await case.body(db, w) if case.body else None

    roles_before = dict((await db.execute(select(User.id, User.role))).all())

    if not case.token:
        # 1. Another team's administrator, team B's ids.
        before = await fingerprint(db)
        response = await _call(client, method, _url(path, params, case.query), w.uid["a_admin"], await body(), case.multipart)
        assert not _leaks(response), (response.status_code, _leaks(response))
        if not case.public:
            assert not _ok(response), f"team A's administrator reached team B: {response.status_code} {response.text[:200]}"
            assert await fingerprint(db) == before, "a refused request changed team records"

        # 2. Altered identifier: team A's URL, team B's record ids.
        # Only ids are team B's; a setting key or setup step names the same thing on every team.
        if set(params) - {"team_id", "section_id", "key", "step"}:
            altered = await _sub_ids_from_b(w, params)
            before = await fingerprint(db)
            response = await _call(client, method, _url(path, altered, case.query), w.uid["a_admin"], await body(), case.multipart)
            assert not _ok(response), f"altered id reached team B: {response.status_code} {response.text[:200]}"
            assert not _leaks(response)
            assert await fingerprint(db) == before

    # 3. People a grant or stage must not empower.
    if case.staff:
        actors = [key for key in SUPPRESSED if not (case.teammates and key in ("b_member", "b_revoked"))]
        # The unit manager covers North only. Every record probed is outside it
        # except b_member's, which they may manage.
        if ("membership_id" in params or "invite_id" in params) and params.get("membership_id") != w.ids["member"]:
            actors.append("b_unit_mgr")
        if case.whole_team:
            actors.append("b_unit_mgr")
        for actor in actors:
            before = await fingerprint(db)
            response = await _call(client, method, _url(path, params, case.query), w.uid[actor], await body(), case.multipart)
            if actor == "site_admin" and method == "GET":
                continue  # read-only support access; its logging is tested in test_team_access.py
            if method == "GET":
                assert not (_ok(response) and _leaks(response)), f"{actor} read a private value"
            else:
                assert not _ok(response), f"{actor} wrote: {response.status_code} {response.text[:200]}"
                assert await fingerprint(db) == before, f"{actor}'s refused request changed team records"

    # 4. The right person succeeds with the same request.
    if case.prepare:
        await case.prepare(client, db, w)
    response = await _call(client, method, _url(path, params, case.query), w.uid[case.actor], await body(), case.multipart)
    assert _ok(response), f"control failed for {case.actor}: {response.status_code} {response.text[:300]}"

    # No team action changes a site role or grants a net permission.
    db.expire_all()
    assert dict((await db.execute(select(User.id, User.role))).all()) == {
        **roles_before, **{uid: UserRole.USER for uid in set(dict((await db.execute(select(User.id, User.role))).all())) - set(roles_before)}}
    assert await db.scalar(select(func.count()).select_from(NetRole)) == 0
    assert await db.scalar(select(func.count()).select_from(TemplateStaff)) == 0


@pytest.mark.asyncio
async def test_section_calendar_token_gate(client, db):
    """The signed-out feed uses a token alone. A session cannot bypass it."""
    w = await build(db)
    root = f"/api/teams/{w.S}/calendar"
    response = await client.post(root + "/feed", headers=_headers(w.uid["s_admin"]))
    assert response.status_code == 200
    link = response.json()["url"].split("/api/", 1)[1]
    good = await client.get("/api/" + link)
    assert good.status_code == 200 and good.text.startswith("BEGIN:VCALENDAR")
    refused = await client.get("/api/section-calendar-feed/invalid.ics", headers=_headers(w.uid["s_admin"]))
    assert refused.status_code == 404


async def test_past_activity_import_gate(client, db):
    """Every shared import route checks the past-activity rule and the batch's team."""
    w = await build(db)
    owner, unit_manager = w.uid["b_admin"], w.uid["b_unit_mgr"]
    whole_user = await _user(db, "b_whole_import")
    whole_member = await _membership(db, w.b, whole_user)
    _grant(db, whole_member, "roster_manager")
    await db.commit()
    whole = whole_user.id
    root = f"/api/teams/{w.B}/imports"
    kind = "?kind=past_activities"
    csv = (b"Activity key,Activity name,Kind,Date,Start,End,Callsign\n"
           + f"gate-1,Gate practice,Drill,2025-01-02,10:00,11:00,{w.users['b_member'].callsign}\n".encode())
    multipart = {"files": {"file": ("gate.csv", csv, "text/csv")}, "data": {"kind": "past_activities"}}
    denied = [unit_manager, *(w.uid[key] for key in (
        "a_admin", "b_member", "b_revoked", "b_hist_admin", "b_interested_admin", "stranger", "site_admin"))]

    async def try_route(method, url, actor, body=None, *, files=False):
        return await _call(client, method, root + url, actor, body, multipart=files)

    async def probe(method, url, expected, body=None, *, files=False, actor=whole):
        for viewer in denied:
            refused = await try_route(method, url, viewer, body, files=files)
            assert refused.status_code in (403, 404), refused.text
            assert "Gate practice" not in refused.text
        response = await try_route(method, url, actor, body, files=files)
        assert response.status_code == expected, response.text
        return response.json() if response.headers.get("content-type", "").startswith("application/json") else response

    for viewer in (owner, whole, unit_manager, w.uid["b_member"], w.uid["site_admin"]):
        page = await _call(client, "GET", f"/api/teams/{w.B}", viewer, None)
        assert page.status_code == 200
        assert ("past_activities" in page.json().get("may_import_kinds", [])) == (viewer in (owner, whole))

    await probe("GET", "/template.csv" + kind, 200)
    await probe("GET", "/reference-keys.csv" + kind + "&namespace=Roster%20spreadsheet", 200)
    draft = await probe("POST", "", 201, multipart, files=True)
    path = f"/{draft['id']}"
    for method, ending, body in (
        ("GET", "", None), ("PUT", "/mapping", {**draft["suggested_mapping"], "version": draft["version"]}),
        ("GET", "/rows", None), ("POST", "/commit", {"version": draft["version"]}),
    ):
        other = await _call(client, method, f"/api/teams/{w.A}/imports{path}{ending}", w.uid["a_admin"], body)
        assert other.status_code == 404, other.text
    await probe("GET", path, 200)
    mapped = await probe("PUT", path + "/mapping", 200, {**draft["suggested_mapping"], "version": draft["version"]})
    lines = await probe("GET", path + "/rows", 200)
    row_path = path + f"/rows/{lines['rows'][0]['id']}"
    skipped = await probe("PUT", row_path, 200, {"version": mapped["version"], "decision": "skip"})
    allowed = await probe("PUT", row_path, 200, {"version": skipped["version"], "decision": "accept"})
    accepted = await probe("POST", path + "/rows/accept-suggested", 200, {"version": allowed["version"]})
    await probe("GET", path + "/corrections.csv", 200)
    saved = await probe("POST", path + "/commit", 200, {"version": accepted["version"]})
    assert saved["counts"] == {"rows": 1, "created": 1}
    await probe("POST", path + "/reverse", 200, {"version": saved["version"]}, actor=owner)
    disposable = await probe("POST", "", 201, multipart, files=True)
    await probe("DELETE", f"/{disposable['id']}", 200, {"version": disposable["version"]})

    listing = await try_route("GET", "", whole)
    assert any(row["kind"] == "past_activities" for row in listing.json())
    support_listing = await try_route("GET", "", w.uid["site_admin"])
    assert support_listing.status_code == 200 and "Gate practice" not in support_listing.text
    list_as_unit = await try_route("GET", "", unit_manager)
    assert list_as_unit.status_code in (403, 404)

    w.b.archived_at = NOW
    await db.commit()
    assert (await try_route("GET", "/template.csv" + kind, owner)).status_code == 403
    assert (await try_route("POST", "", owner, multipart, files=True)).status_code == 403
    assert (await try_route("GET", path, whole)).status_code == 403
