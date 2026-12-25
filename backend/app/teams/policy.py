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


# Unit level names a NEW team starts with, by kind (5.2). The register's own
# default below is what a team made before this read, so it stays as it was.
#
# Sources (read 2026-12-10): ARRL's ARES field organization has three levels.
# A Section Emergency Coordinator runs ARES "on a sectionwide basis" and
# supervises District Emergency Coordinators and Emergency Coordinators
# (https://ema.arrl.org/section-emergency-coordinator); a DEC "supervises the
# efforts of local Emergency Coordinators in the defined district"
# (https://ema.arrl.org/district-emergency-coordinator-description); an EC
# manages ARES for "communities, agencies or functions designated by the
# Section Emergency Coordinator" (https://ema.arrl.org/ares/ares-field-organization-appointments).
# ARRL does not say that a district is a group of counties, that an EC's area
# is a county, or that an EC has assistants (no AEC page was found). The
# defaults below come from the 2026-12-10 Teams review: the ARES and CERT teams
# using ECTLogger each support their county EMA (York and Cumberland County CERT
# included), so a section's districts hold counties, and a county team divides
# by assignment (EOC, shelters, hospitals), not by town. ICS calls a geographic
# area a Division and a functional one a Group
# (https://emilms.fema.gov/_is0200c/groups/107.html). A team renames them in
# Settings.
DEFAULT_UNIT_LEVELS = {
    "team": ["Group"],
    "section": ["District", "County"],
}


def default_unit_levels(kind: str) -> list:
    """The unit level names a new team of this kind starts with."""
    return list(DEFAULT_UNIT_LEVELS.get(kind, DEFAULT_UNIT_LEVELS["team"]))


REGISTER: Dict[str, PolicyEntry] = {e.key: e for e in (
    PolicyEntry("doctrine_profile", "none", GRANT_TEAM_ADMIN, "5.20",
                "Doctrine profile"),
    PolicyEntry("unit_level_names", ["Section", "District or county", "Local group"], GRANT_TEAM_ADMIN, "5.2",
                "Unit level names"),
    PolicyEntry("unit_number_label", "EMA unit", GRANT_TEAM_ADMIN, "5.8",
                "Name for the unit number"),
    PolicyEntry("unit_number_start", None, GRANT_TEAM_ADMIN, "5.8",
                "First unit number to issue"),
    # Background check (app/teams/background_check.py). required: off by
    # default; when on, members at active, reserve and trainee stages are
    # asked for a check and staff are told who has not done it. agency_id: the
    # served agency that runs it; form_id: the blank form, a library item
    # members can read; renew_months: months before an approved check is due
    # again (null: never). A team made before these keys reads their defaults
    # until one is saved, so the revision adds no rows (it only renames the
    # old hidden background_check_required row).
    PolicyEntry("background_check.required", False, GRANT_TEAM_ADMIN, "TEAM-ROSTER-DATA-POINTS 4",
                "Members need a background check"),
    PolicyEntry("background_check.agency_id", None, GRANT_TEAM_ADMIN, "TEAM-ROSTER-DATA-POINTS 4",
                "Agency that runs the check"),
    PolicyEntry("background_check.form_id", None, GRANT_TEAM_ADMIN, "TEAM-ROSTER-DATA-POINTS 4",
                "Blank form in the library"),
    PolicyEntry("background_check.renew_months", None, GRANT_TEAM_ADMIN, "TEAM-ROSTER-DATA-POINTS 4",
                "Renew after (months)"),
    PolicyEntry("needs_attention_days", 30, GRANT_TEAM_ADMIN, "5.1",
                "Due soon (days ahead)"),
    PolicyEntry("binder.paper_size", "letter", GRANT_TEAM_ADMIN, "5.21", "Paper size"),
    # The team's IANA time zone: the day every team date falls on (maintenance
    # due dates, app/teams/maintenance.py::team_day). A new team takes the
    # zone its creator's browser sends (service.py::create_team), and that is
    # the team's own default. "UTC" here is only for a team made before the
    # key, until a team admin chooses.
    PolicyEntry("timezone", "UTC", GRANT_TEAM_ADMIN, "5.13",
                "Time zone"),
    # The July 2025 ARRL ARES Plan leaves record keeping to the local SOP
    # (TEAM-ACTIVATION-CALLOUTS.md 5.19). Older teams read these defaults
    # through settings_dict until first save, as for timezone.
    PolicyEntry("tag_board.who_may_open", "members", GRANT_TEAM_ADMIN, "5.19",
                "Who may start an activity"),
    PolicyEntry("tag_board.en_route", True, GRANT_TEAM_ADMIN, "5.19",
                "Show En route on activities"),
    # Minutes without contact before someone tagged in shows as overdue; 0 is
    # off. A board keeps the value it was opened with. 60 is this project's
    # choice for a shelter shift, not a doctrine figure; a keeper can choose a
    # shorter interval for a field team.
    PolicyEntry("tag_board.check_minutes", 60, GRANT_TEAM_ADMIN, "5.19",
                "Overdue after (minutes)"),
    # Which agency layout the Tag Board's sign-in sheet starts with: the id of
    # a published TeamRosterTemplate, or null for plain headings. There is no
    # national sheet to default to (5.19). Older teams read the default, so no
    # revision adds rows.
    PolicyEntry("tag_board.roster_template", None, GRANT_TEAM_ADMIN, "5.19",
                "Sign-in sheet layout"),
    PolicyEntry("tag_board.tablet_search", True, GRANT_TEAM_ADMIN, "5.19",
                "Find people by name on sign-in tablets"),
    # Kept unless the team says otherwise: where people were and what they did is
    # part of the record of an activity (Brad, 2026-12-24).
    PolicyEntry("retention.tag_whereabouts_days", None, GRANT_TEAM_ADMIN, "5.19, 8",
                "Remove places, tasks and notes this many days after an activity or deployment closes"),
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
    # On by default: an ARES team's administrators are told about a month whose
    # Form 2 isn't marked as submitted (app/teams/report_reminders.py).
    PolicyEntry("report.reminders", True, GRANT_TEAM_ADMIN, "5.5",
                "Email administrators when a monthly report is waiting"),
    # Training (5.9, 5.16; hub "Adopted training baseline and task-book
    # edition"). training.start: the starting point the team chose
    # (training_catalog.START_KEYS), "blank" for none, or null when not
    # chosen yet. training.task_book_edition: the ARES Task Book edition the
    # list came from, or null. Set only by Manage > Training
    # (routers/teams_training.py), never from Settings, since choosing a
    # starting point also replaces the team's course list. A team made before
    # these keys reads null until it chooses, so their revision adds no rows.
    PolicyEntry("training.start", None, GRANT_TEAM_ADMIN, "5.9, 5.16",
                "Adopted training baseline"),
    PolicyEntry("training.task_book_edition", None, GRANT_TEAM_ADMIN, "5.16",
                "Task book edition"),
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
    PolicyEntry("section_share.county_sheet", True, GRANT_TEAM_ADMIN, "5.23", "Share the county information sheet"),
    PolicyEntry("section_share.eoc_radio", True, GRANT_TEAM_ADMIN, "5.23", "Share what your EOC can work by radio"),
    PolicyEntry("section_share.capabilities", True, GRANT_TEAM_ADMIN, "5.22", "Share capability counts"),
    PolicyEntry("section_share.exercises", True, GRANT_TEAM_ADMIN, "5.22", "Share this year's exercises"),
    # Shown as progress on the Exercises page (app/teams/exercises.py). Nothing
    # else reads them. Null, the default, is no goal: the ARES Plan (July 2025)
    # names no number.
    PolicyEntry("exercises.team_goal", None, GRANT_TEAM_ADMIN, "5.16", "Exercises a year for the team"),
    PolicyEntry("exercises.member_goal", None, GRANT_TEAM_ADMIN, "5.16", "Exercises a year for each member"),
)}


# Changed by choosing a starting point on Manage > Training, never by the
# Settings endpoint (routers/teams_core.py::set_setting refuses them).
TRAINING_KEYS = ("training.start", "training.task_book_edition")

# Settings whose value is a number of days or null (keep). The settings endpoint
# accepts null for these and checks the range below.
RETENTION_KEYS = tuple(k for k in REGISTER if k.startswith("retention."))
RETENTION_DAYS_MIN, RETENTION_DAYS_MAX = 30, 3650

# A number a year, or null for no goal.
EXERCISE_GOAL_KEYS = ("exercises.team_goal", "exercises.member_goal")
EXERCISE_GOAL_MAX = 365

# tag_board.check_minutes: 0 (off) to a day.
CHECK_MINUTES_MAX = 1440

# review_period_days, when set: a month to three years.
REVIEW_PERIOD_MIN, REVIEW_PERIOD_MAX = 30, 1095


def valid_timezone(name) -> bool:
    """An IANA zone name the server can load."""
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    if not isinstance(name, str) or not name:
        return False
    try:
        ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError):
        return False
    return True


def seed_policy_settings(team_id: int, kind: str = "team", timezone: str = "UTC") -> list:
    """The rows a new team starts with: one per register key, value equal
    to its default. The caller adds them in the team's own transaction.
    The unit level names depend on the team's kind (DEFAULT_UNIT_LEVELS), and
    the time zone is the creator's; each row records that as the team's own
    default, which Settings shows."""
    from app.models import TeamPolicySetting
    rows = []
    for e in REGISTER.values():
        default = (default_unit_levels(kind) if e.key == "unit_level_names"
                   else timezone if e.key == "timezone" else e.default)
        rows.append(TeamPolicySetting(team_id=team_id, key=e.key, value=json.dumps(default),
                                      default_value=json.dumps(default)))
    return rows


def settings_dict(rows) -> Dict[str, Any]:
    """{key: value} from a team's rows; a key with no row reads as its
    default (a team made before the key existed, until its revision runs)."""
    found = {r.key: json.loads(r.value) for r in rows}
    return {key: found.get(key, entry.default) for key, entry in REGISTER.items()}
