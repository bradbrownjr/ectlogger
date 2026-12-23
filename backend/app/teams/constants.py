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
# Numbers are issued from a ledger as the highest so far plus one, so one
# very large number would leave no next one that fits the column.
MAX_UNIT_NUMBER = 999_999
DISPOSITIONS = ("left", "transferred", "silent_key", "other")
DEPLOYMENT = ("willing", "unable", "not_willing", "conditional", "unknown")
PARTICIPATION = ("home", "mobile", "field", "remote")
# The steps of a member's background check, in the order the app shows them
# (app/teams/background_check.py). "unknown" is a record nobody has set. There
# is no "not approved" step: the app never records an outcome that did not clear.
BACKGROUND_CHECK = ("unknown", "not_started", "sent", "submitted", "approved")
EMAIL_MODES = ("account", "own")
SHARE_REASONS = ("member", "member_request")

# ========== RECORD REVIEW (5.11 Freshness) ==========
# A follow-up staff record by phone, on paper or in person, for a member who
# hasn't confirmed their record themselves (teams/review.py).
FOLLOW_UP_METHODS = ("phone", "paper", "in_person", "other")
FOLLOW_UP_OUTCOMES = ("confirmed", "updated", "no_answer", "wrong_number", "left_message")
# The outcomes that also confirm the record, as the confirm route does.
CONFIRMING_OUTCOMES = frozenset({"confirmed", "updated"})
# A member whose record stays overdue is reminded again at most this often.
REVIEW_REMINDER_INTERVAL_DAYS = 30

# ========== GRANTS (7; M0 exit for M1) ==========
# M1 ships these two. Later phases add kinds (training_reviewer, planner,
# callout) here, not new tables.
GRANT_TEAM_ADMIN = "team_admin"
GRANT_ROSTER_MANAGER = "roster_manager"
# Adds, changes and removes items in the team's library (5.18). Whole team
# only, and no roster access: access.py never counts it as roster staff.
GRANT_LIBRARY_EDITOR = "library_editor"
# Adds and changes the team's equipment register (TEAM-ASSETS-CUSTODY.md
# 5.13, M3A). Whole team only, and no roster access, like library_editor.
GRANT_EQUIPMENT_MANAGER = "equipment_manager"
GRANT_KINDS = (GRANT_TEAM_ADMIN, GRANT_ROSTER_MANAGER, GRANT_LIBRARY_EDITOR, GRANT_EQUIPMENT_MANAGER)

# ========== APPLICATIONS (5.7) ==========
APPLICATION_STATUSES = ("draft", "pending", "approved", "declined", "withdrawn")
# "other" carries the reviewer's own wording in next_step_note.
NEXT_STEPS = ("meeting", "coordinator_call", "orientation", "mentor", "training", "introductory_net", "other")
# How many times one account may submit to one team in 24 hours.
APPLICATIONS_PER_DAY = 3
ANSWER_STATES = ("answered", "skipped", "private")

# ========== STAFF REVIEW (decision 4, 2026-12-08) ==========
# A member may ask to change these; the change waits for staff. Everything
# else a member maintains takes effect at once.
REVIEWED_FIELDS = ("stage", "title", "unit_number")
CHANGE_REQUEST_STATUSES = ("pending", "approved", "declined", "withdrawn")

# ========== SECTION LINKS (5.22) ==========
LINK_STATUSES = ("pending", "active", "ended", "declined")

# ========== LIBRARY (5.18) ==========
# Shared references: links to outside documents every team can read and pin.
REFERENCE_CATEGORIES = (
    "plan_and_doctrine", "task_book", "manual_and_guide", "form", "training", "checklist",
    "law_and_regulation", "example_from_a_team", "other",
)
# Short tags for who a reference applies to. A fixed list so a filter matches.
REFERENCE_APPLIES_TO = ("ares", "races", "auxcomm", "cert", "skywarn", "ics", "us", "canada", "maine", "new_hampshire")
REFERENCE_STATUSES = ("current", "superseded", "link_broken")

# A team's own library. The list order of LIBRARY_CATEGORIES is the order the
# library is shown in.
LIBRARY_ITEM_KINDS = ("file", "link", "page", "reference")
LIBRARY_CATEGORIES = (
    "manual", "procedure", "checklist", "agreement", "form", "training", "site_guide", "reference", "other",
)
LIBRARY_ITEM_STATUSES = ("draft", "adopted", "superseded")
# public: anyone who may see the team's public page; members: teammates;
# staff: team administrators, roster managers and library editors.
LIBRARY_VISIBILITIES = ("public", "members", "staff")

# ========== EQUIPMENT (TEAM-ASSETS-CUSTODY.md 5.13, M3A-2) ==========
# The list order is the order categories are shown in. "kit" (kit or case)
# is the only category that can hold other items.
ASSET_CATEGORIES = ("radio", "antenna", "power", "kit", "computer", "cable", "other")
ASSET_KIT_CATEGORY = "kit"
# Condition is what state the item is in; "unknown" until someone records it,
# never assumed good.
ASSET_CONDITIONS = ("good", "fair", "needs_repair", "out_of_service", "unknown")
# Status is where it stands in use. Retired is not a status: it is
# TeamAsset.archived_at, set and cleared only by the retire and restore routes.
# Since M3A-1 status follows the custody assignment (teams/custody.py).
ASSET_STATUSES = ("in_service", "out_for_repair", "missing")

# ========== EQUIPMENT CUSTODY (TEAM-ASSETS-CUSTODY.md 5.13, M3A-1) ==========
# Every item has one current assignment (teams/custody.py). "Available" is
# never stored: it is worked out for a task, later. Retired stays
# TeamAsset.archived_at, alongside the last assignment.
ASSET_ASSIGNMENTS = ("location", "member", "in_kit", "out_for_repair", "missing")
# Kinds of row in an item's custody history. "problem" is a note on the
# timeline from the holder or a custodian; it moves nothing.
CUSTODY_EVENT_KINDS = ("initial", "checkout", "transfer", "return", "to_repair", "from_repair", "missing", "found",
                       "correction", "problem")
# How a handoff was acknowledged. in_app is the holder pressing Acknowledge;
# staff record the others for them.
CUSTODY_ACK_METHODS = ("in_app", "phone", "in_person", "paper")

# ========== COUNTRIES ==========
# ISO 3166-1 alpha-2 codes, from the tz database's iso3166.tab (249 entries).
# The same list is in frontend/src/utils/teamPlaces.ts; test_team_defaults.py
# fails if the two drift.
COUNTRY_CODES = frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ
BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM
DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS
GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN
KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ
MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM
PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV
SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI
VN VU WF WS YE YT ZA ZM ZW
""".split())
