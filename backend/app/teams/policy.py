"""The 5.20 policy register: every per-team setting, its shipped default,
who may change it, and the section of TEAM-MANAGEMENT-NOTES.md that governs
it.

Every key gets a TeamPolicySetting row when a team is created
(seed_policy_settings), holding the default it was created under. A new
per-team setting is added here in the same change that introduces it, and
a revision that adds a key also adds its row to existing teams; otherwise
the register stops covering the team's policy (5.20).

Values are JSON. A few keys are registered ahead of the phase that reads
them, so a team records the default it was created under; the app hides
those until then (frontend/src/utils/teams.ts::HIDDEN_SETTINGS). Later
phases append the rest (the 5.20 table lists what is coming).
"""
import json
from dataclasses import dataclass
from typing import Any, Dict

from app.teams.constants import GRANT_TEAM_ADMIN


@dataclass(frozen=True)
class PolicyEntry:
    key: str
    default: Any
    changed_by: str  # the grant kind that may change it
    governs: str  # section of TEAM-MANAGEMENT-NOTES.md
    label: str


REGISTER: Dict[str, PolicyEntry] = {e.key: e for e in (
    PolicyEntry("doctrine_profile", "none", GRANT_TEAM_ADMIN, "5.20",
                "Doctrine profile"),
    PolicyEntry("unit_level_names", ["Section", "District or county", "Local group"], GRANT_TEAM_ADMIN, "5.2",
                "Unit level names"),
    PolicyEntry("roster_visible_to_members", True, GRANT_TEAM_ADMIN, "5.1, 8",
                "Members see the team directory"),
    PolicyEntry("unit_number_label", "EMA unit", GRANT_TEAM_ADMIN, "5.8",
                "Name for the unit number"),
    PolicyEntry("unit_number_start", None, GRANT_TEAM_ADMIN, "5.8",
                "First unit number to issue"),
    PolicyEntry("background_check_required", False, GRANT_TEAM_ADMIN, "TEAM-ROSTER-DATA-POINTS 4",
                "Background check required"),
    PolicyEntry("needs_attention_days", 30, GRANT_TEAM_ADMIN, "5.1",
                "Days ahead that count as due soon"),
    # Record review (5.11 Freshness; 5.20 "Confirmation-age threshold that
    # marks a record stale: Unset; staleness shown but unjudged"). Null: no
    # record is ever called due or overdue, and no reminder is sent
    # (app/teams/review.py). Like the retention keys, a team made before these
    # keys reads their defaults (settings_dict) until one is saved, so their
    # revision adds no rows.
    PolicyEntry("review_period_days", None, GRANT_TEAM_ADMIN, "5.11, 5.20",
                "Days between record reviews"),
    PolicyEntry("review_reminders", False, GRANT_TEAM_ADMIN, "5.11",
                "Email members whose record review is overdue"),
    # Retention (8): a whole number of days, or null to keep. Applied once a day
    # by app/teams/retention.py; the team's history is never pruned. A team made
    # before these keys reads their defaults (settings_dict) until one is saved,
    # so they have no revision.
    PolicyEntry("retention.closed_application_days", 365, GRANT_TEAM_ADMIN, "8",
                "Delete declined and withdrawn applications after this many days"),
    PolicyEntry("retention.draft_application_days", 90, GRANT_TEAM_ADMIN, "8",
                "Delete unsent application drafts after this many days"),
    PolicyEntry("retention.former_contact_days", 730, GRANT_TEAM_ADMIN, "8",
                "Remove a former member's contact details after this many days"),
    # An import's original cells and applied changes (app/teams/imports/);
    # its counts and row outcomes stay. Unsent drafts go after 14 days.
    PolicyEntry("retention.import_source_days", 90, GRANT_TEAM_ADMIN, "5.11, 8",
                "Delete imported files' original rows after this many days"),
    # What linked section leadership may read (5.22). Contact details of
    # members are never in the share; each member's own consent is.
    PolicyEntry("section_share.monthly_report", True, GRANT_TEAM_ADMIN, "5.22", "Share the monthly report"),
    PolicyEntry("section_share.leadership", True, GRANT_TEAM_ADMIN, "5.22", "Share leadership and their contact details"),
    PolicyEntry("section_share.member_list", True, GRANT_TEAM_ADMIN, "5.22", "Share the member list (names, callsigns, titles)"),
    PolicyEntry("section_share.net_participation", True, GRANT_TEAM_ADMIN, "5.22", "Share section net participation"),
    PolicyEntry("section_share.meeting_attendance", True, GRANT_TEAM_ADMIN, "5.22", "Share section meeting attendance"),
    PolicyEntry("section_share.deputy_named", True, GRANT_TEAM_ADMIN, "5.22", "Share whether a deputy is named"),
    PolicyEntry("section_share.capabilities", True, GRANT_TEAM_ADMIN, "5.22", "Share capability counts"),
)}


# Settings whose value is a number of days or null (keep). The settings endpoint
# accepts null for these and checks the range below.
RETENTION_KEYS = tuple(k for k in REGISTER if k.startswith("retention."))
RETENTION_DAYS_MIN, RETENTION_DAYS_MAX = 30, 3650

# review_period_days, when set: a month to three years.
REVIEW_PERIOD_MIN, REVIEW_PERIOD_MAX = 30, 1095


def seed_policy_settings(team_id: int) -> list:
    """The rows a new team starts with: one per register key, value equal
    to its default. The caller adds them in the team's own transaction."""
    from app.models import TeamPolicySetting
    return [
        TeamPolicySetting(team_id=team_id, key=e.key, value=json.dumps(e.default),
                          default_value=json.dumps(e.default))
        for e in REGISTER.values()
    ]


def settings_dict(rows) -> Dict[str, Any]:
    """{key: value} from a team's rows; a key with no row reads as its
    default (a team made before the key existed, until its revision runs)."""
    found = {r.key: json.loads(r.value) for r in rows}
    return {key: found.get(key, entry.default) for key, entry in REGISTER.items()}
