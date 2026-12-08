"""Fixed vocabularies stored as plain strings in the team tables.

Plain strings rather than SQLAlchemy Enum, because Enum stores the member
name and SQLite compares case-sensitively (see the TEAMS header in
app/models.py). Every value here is lower case and is the stored value.
"""

# ========== TEAMS ==========
TEAM_KINDS = ("team", "section")

# Programs a team can serve, any number at once (5.20 "Profile scoping").
# Country-neutral keys; the label is what the app shows.
PROGRAMS = {
    "ares": "ARES",
    "races": "RACES",
    "cert": "CERT",
    "skywarn": "SKYWARN",
    "canwarn": "CANWARN",
    "acs": "ACS",  # RAC Auxiliary Communications Service (Canada)
    "auxcomm": "AUXCOMM",
    "mars": "MARS",
    "shares": "SHARES",
    "club": "Club",
    "other": "Other",
}

# ========== MEMBERSHIP (5.8) ==========
STAGES = ("interested", "trainee", "active", "reserve", "historical", "external")
# The stages that make someone a teammate: they see the team's directory,
# and their grants count. Everything else grants nothing (5.2, 5.8).
TEAMMATE_STAGES = frozenset({"trainee", "active", "reserve"})
DISPOSITIONS = ("left", "transferred", "silent_key", "other")
DEPLOYMENT = ("willing", "unable", "not_willing", "conditional", "unknown")
PARTICIPATION = ("home", "mobile", "field", "remote")
BACKGROUND_CHECK = ("yes", "no", "unknown")
EMAIL_MODES = ("account", "own")
SHARE_REASONS = ("member", "member_request")

# ========== GRANTS (7; M0 exit for M1) ==========
# M1 ships these two. Later phases add kinds (training_reviewer, planner,
# asset_manager, callout) here, not new tables.
GRANT_TEAM_ADMIN = "team_admin"
GRANT_ROSTER_MANAGER = "roster_manager"
GRANT_KINDS = (GRANT_TEAM_ADMIN, GRANT_ROSTER_MANAGER)

# ========== APPLICATIONS (5.7) ==========
APPLICATION_STATUSES = ("draft", "pending", "approved", "declined", "withdrawn")
# "other" carries the reviewer's own wording in next_step_note.
NEXT_STEPS = ("meeting", "coordinator_call", "orientation", "mentor", "training", "introductory_net", "other")
ANSWER_STATES = ("answered", "skipped", "private")

# ========== STAFF REVIEW (decision 4, 2026-12-08) ==========
# A member may ask to change these; the change waits for staff. Everything
# else a member maintains takes effect at once.
REVIEWED_FIELDS = ("stage", "title", "unit_number")
CHANGE_REQUEST_STATUSES = ("pending", "approved", "declined", "withdrawn")

# ========== SECTION LINKS (5.22) ==========
LINK_STATUSES = ("pending", "active", "ended", "declined")
