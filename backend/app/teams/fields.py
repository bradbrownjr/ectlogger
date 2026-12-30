"""Field groups used by member responses and edits."""
from app.teams import access as A

FIELD_GROUPS = {
    "id": A.IDENTITY, "version": A.IDENTITY, "profile_version": A.CONTACT,
    "name": A.IDENTITY, "first_name": A.IDENTITY, "last_name": A.IDENTITY,
    "callsign": A.IDENTITY, "gmrs_callsign": A.IDENTITY, "titles": A.IDENTITY,
    "unit_number": A.IDENTITY, "appointments": A.IDENTITY,
    # Why someone left is restricted: staff outside the record's units see
    # that it is historical (stage, historical_on), not why.
    "historical_disposition": A.RESTRICTED,
    "stage": A.ROSTER, "historical_on": A.ROSTER,
    "joined_on": A.ROSTER, "stage_changed_at": A.ROSTER, "last_confirmed_at": A.ROSTER,
    "last_confirmed_by_id": A.ROSTER, "unit_assignments": A.ROSTER,
    "deployment": A.ROSTER, "participation": A.ROSTER,
    "email": A.CONTACT, "email_mode": A.CONTACT, "phone_cell": A.CONTACT,
    "phone_home": A.CONTACT, "ok_to_text": A.CONTACT, "ok_to_call": A.CONTACT, "ham_extensions": A.CONTACT,
    "address": A.ADDRESS, "town": A.ADDRESS, "county": A.ADDRESS,
    "share_with_team": A.SHARING, "share_with_section": A.SHARING,
    "share_changed_at": A.SHARING, "share_changed_by_id": A.SHARING,
    "share_changed_reason": A.SHARING, "skills": A.SKILLS, "other_memberships": A.SKILLS,
    "license_class": A.SKILLS, "winlink_address": A.SKILLS,
    "packet_address": A.SKILLS, "post_offices": A.SKILLS,
    "background_check": A.BACKGROUND, "background_check_on": A.BACKGROUND,
    "background_check_sent_on": A.BACKGROUND, "background_check_submitted_on": A.BACKGROUND,
    "background_check_agency_id": A.BACKGROUND,
    "staff_note": A.RESTRICTED,
}
# Invite metadata is response-only. The shared profile editor has no invite field.
# Stations are read like skills and changed through their own routes
# (routers/teams_stations.py), never the profile edit; the member's equipment
# list the same way (routers/teams_equipment.py).
RESPONSE_FIELD_GROUPS = {**FIELD_GROUPS, "invite": A.INVITE, "stations": A.SKILLS, "equipment": A.SKILLS}
APPOINTMENT_FIELDS = {
    "id": A.IDENTITY, "title": A.IDENTITY, "unit_id": A.IDENTITY,
    "appointed_by": A.IDENTITY, "starts_on": A.IDENTITY, "ends_on": A.IDENTITY,
    "pending_since": A.IDENTITY,  # only staff are sent a pending title (members.py::_record_values)
}
ASSIGNMENT_FIELDS = {
    "id": A.ROSTER, "unit_id": A.ROSTER, "is_primary": A.ROSTER,
    "starts_on": A.ROSTER, "ends_on": A.ROSTER,
}
SELF_ROSTER_FIELDS = frozenset({"deployment", "participation"})


def may_write_field(field, groups):
    group = FIELD_GROUPS.get(field)
    if group is None:
        return False
    return group in groups or (field in SELF_ROSTER_FIELDS and field in groups)
