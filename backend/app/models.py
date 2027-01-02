from sqlalchemy import BigInteger, JSON, Column, Float, Integer, String, Boolean, Date, DateTime, ForeignKey, Text, Enum, Table, UniqueConstraint, Index
from sqlalchemy.orm import relationship, validates, column_property
from sqlalchemy import false, select, text
from sqlalchemy.sql import func
from app.database import Base
from app.band_utils import band_from_frequency_string
import enum
import json


# Association tables for many-to-many relationships
net_frequencies = Table(
    'net_frequencies',
    Base.metadata,
    Column('net_id', Integer, ForeignKey('nets.id', ondelete='CASCADE')),
    Column('frequency_id', Integer, ForeignKey('frequencies.id', ondelete='CASCADE'))
)

net_invitations = Table(
    'net_invitations',
    Base.metadata,
    Column('net_id', Integer, ForeignKey('nets.id', ondelete='CASCADE')),
    Column('user_id', Integer, ForeignKey('users.id', ondelete='CASCADE')),
    Column('accepted', Boolean, default=False),
    Column('invited_at', DateTime(timezone=True), server_default=func.now())
)

net_template_frequencies = Table(
    'net_template_frequencies',
    Base.metadata,
    Column('template_id', Integer, ForeignKey('net_templates.id', ondelete='CASCADE')),
    Column('frequency_id', Integer, ForeignKey('frequencies.id', ondelete='CASCADE'))
)


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    NCS = "ncs"
    USER = "user"
    GUEST = "guest"


class NetStatus(str, enum.Enum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    LOBBY = "lobby"  # Pre-net mode: check-ins and chat allowed, countdown to official start
    ACTIVE = "active"
    CLOSED = "closed"
    ARCHIVED = "archived"
    # Terminal, like ARCHIVED, but for an occurrence that never happened at all
    # (e.g. cancelled ahead of time). Kept as a row instead of deleted so the
    # reminder scheduler can see "this slot was intentionally skipped" and the
    # cancellation stays visible/findable instead of just disappearing. Only
    # reachable from DRAFT/SCHEDULED - see cancel_net in routers/nets_export.py.
    CANCELLED = "cancelled"


class StationStatus(str, enum.Enum):
    CHECKED_IN = "checked_in"
    HAS_TRAFFIC = "has_traffic"
    LISTENING = "listening"
    RELAY = "relay"
    AWAY = "away"
    ANNOUNCEMENTS = "announcements"
    MOBILE = "mobile"
    # Checked in on site with no radio (staff at an EOC or shelter during an
    # exercise or incident), so net control doesn't call them on the air. An
    # in-person check-in has no frequency (routers/check_ins.py).
    IN_PERSON = "in_person"
    CHECKED_OUT = "checked_out"


class FormDisposition(str, enum.Enum):
    """Derived from the traffic log, never stored. Defined here so schemas and
    query filters share one vocabulary."""
    DRAFT = "draft"
    PENDING = "pending"
    RELAYED = "relayed"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class TrafficAction(str, enum.Enum):
    ORIGINATED = "originated"
    RECEIVED = "received"
    RELAYED = "relayed"
    DELIVERED = "delivered"
    SERVICED = "serviced"
    CANCELLED = "cancelled"


class RelayMethod(str, enum.Enum):
    VOICE_NET = "voice_net"
    CW_NET = "cw_net"
    DIGITAL_NET = "digital_net"
    PHONE = "phone"
    EMAIL = "email"
    IN_PERSON = "in_person"
    POSTAL = "postal"
    OTHER = "other"


class TrafficTestCategory(str, enum.Enum):
    """A Form's real/not-real status. None (unset) means real traffic.
    DRILL simulates a real incident and is deliberately NOT exempted from
    anything -- same reminder ladder, same append-only chain of custody,
    same appearance in ICS-309/Net Report exports -- it only carries a label
    for after-action review. DEMO is throwaway test data: excluded from
    reminders and from ICS-309/Net Report/summary-count output, and
    deletable by its creator or an admin regardless of log-entry history."""
    DRILL = "drill"
    DEMO = "demo"


# Profile fields an admin can padlock so the user can't change them from
# their own Profile page (User.locked_fields, enforced in
# routers/users.py::update_my_profile). Every one of these is also editable
# in the Admin Users "Edit User" dialog. 'email' is lockable but currently
# inert: there is no self-service email field to block yet.
LOCKABLE_USER_FIELDS = (
    'name', 'callsign', 'email', 'gmrs_callsign', 'callsigns',
    'location', 'skywarn_number', 'website_url',
)


class User(Base):
    __tablename__ = "users"

    def get_locked_fields(self) -> list:
        """locked_fields decoded; a malformed value locks nothing.
        UserResponse.from_orm replaces the column with the decoded list in
        place (same as callsigns), so a list is accepted as-is."""
        if isinstance(self.locked_fields, list):
            return self.locked_fields
        try:
            value = json.loads(self.locked_fields or '[]')
        except (json.JSONDecodeError, TypeError):
            return []
        return value if isinstance(value, list) else []

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    name = Column(String(255))
    callsign = Column(String(50), unique=True, index=True)  # Primary callsign (Amateur Radio)
    locked_fields = Column(Text, default='[]', nullable=False)  # JSON array of LOCKABLE_USER_FIELDS an admin has padlocked: the user's own PUT /users/me can't change them. Replaced name_locked/callsign_locked/email_locked (migration 079)
    gmrs_callsign = Column(String(50), unique=True, index=True, nullable=True)  # GMRS callsign (e.g., WROP123)
    callsigns = Column(Text, default='[]')  # JSON array of additional callsigns
    previous_callsigns = Column(Text, default='[]', nullable=False)  # JSON array of former primary callsigns (auto-populated on callsign change)
    banned_callsign = Column(String(50), nullable=True)  # Primary callsign a ban took off this account, so the real operator can use it; unban puts it back if still free (routers/users.py)
    role = Column(Enum(UserRole), default=UserRole.USER, index=True)
    oauth_provider = Column(String(50))  # google, microsoft, github, email
    oauth_id = Column(String(255), unique=True, index=True)
    is_active = Column(Boolean, default=True, index=True)
    email_notifications = Column(Boolean, default=True)  # Master switch for all emails
    notify_net_start = Column(Boolean, default=True)  # Notify when subscribed net starts
    notify_net_close = Column(Boolean, default=True)  # Notify when subscribed net closes (with log)
    notify_net_reminder = Column(Boolean, default=False)  # Reminder 1 hour before subscribed net
    notify_ics309 = Column(Boolean, default=False)  # Send ICS-309 format instead of standard log
    notify_whats_new = Column(Boolean, default=False)  # Daily 8 AM digest of new platform features (off by default)
    notify_traffic_reminder = Column(Boolean, default=True, nullable=False)  # Escalating reminder ladder for traffic you're holding too long (D4). On by default -- an operational obligation, not a passive preference.
    notify_team_activities = Column(Boolean, default=True, server_default="1", nullable=False)  # The day-before email about a team's planned activity, and one when it moves or is cancelled.
    notify_team_deployments = Column(Boolean, default=True, server_default="1", nullable=False)  # When a team deployment that includes them opens, changes or closes (teams/callout_emails.py)
    notify_team_announcements = Column(Boolean, default=True, server_default="1", nullable=False)  # What a team tells people with no answer asked (teams/announcements.py)
    timezone = Column(String(64), nullable=True)  # IANA timezone (e.g. "America/New_York") used to schedule per-user emails. Falls back to PST when unset.
    unsubscribe_token = Column(String(64), unique=True, index=True, nullable=True)  # Token for one-click email unsubscribe
    show_activity_in_chat = Column(Boolean, default=True)  # Show check-in/out activity in chat
    # Counted but not named in net control's list of people watching a net
    # without checking in (services/net_watchers.py). Off by default. Migration 106.
    hide_while_watching = Column(Boolean, default=False, nullable=False, server_default="0")
    # Null records an account that has never switched toolbar layouts.
    net_toolbar = Column(String(7), nullable=True)
    location_awareness = Column(Boolean, default=False)  # Enable browser geolocation for grid square
    sms_gateway = Column(String(255))  # email-to-sms gateway address
    skywarn_number = Column(String(50))
    location = Column(String(255))  # User's default/static location
    live_location = Column(String(50))  # GPS-derived grid square (updated automatically)
    live_location_updated = Column(DateTime(timezone=True))  # When live_location was last updated
    live_location_town = Column(String(100))  # "Town, ST" reverse-geocoded from the same GPS fix as live_location
    prefer_utc = Column(Boolean, default=False)  # Display times in UTC instead of local time
    last_active = Column(DateTime(timezone=True), index=True)  # Last API request timestamp for online tracking
    schedule_age_bypass = Column(Boolean, default=False)  # Admin-granted early access to creating schedules and teams
    walkthrough_seen = Column(Boolean, default=False, nullable=False)  # Set true after user dismisses the onboarding walkthrough
    avatar_url = Column(String(500), nullable=True)  # Custom profile image URL; overrides Gravatar when set
    website_url = Column(String(500), nullable=True)  # Personal website / YouTube channel link, shown on profile popup
    dashboard_sort_order = Column(String(16), nullable=False, default='status', server_default='status')  # 'status' (active first, then next up) or 'alpha'
    schedule_sort_order = Column(String(16), nullable=False, default='date', server_default='date')  # 'date' (next occurrence first) or 'alpha'
    theme = Column(String(32), nullable=True)  # Named color theme key; null = follow system default
    password_hash = Column(String(255), nullable=True)  # bcrypt hash; null until the user sets a password. Magic link works either way -- this is the fallback for when email delivery is down.
    failed_password_attempts = Column(Integer, default=0, nullable=False)  # Resets to 0 on a successful password login
    password_locked_until = Column(DateTime(timezone=True), nullable=True)  # Temporary lockout after MAX_FAILED_PASSWORD_ATTEMPTS in a row
    mfa_enabled = Column(Boolean, default=False, nullable=False)  # Required for UserRole.ADMIN (enforced in get_admin_user); optional self-service for everyone else
    mfa_secret_encrypted = Column(Text, nullable=True)  # Fernet-encrypted TOTP secret (key derived from secret_key via HKDF)
    mfa_backup_codes = Column(Text, nullable=True)  # JSON list of SHA-256 hashes of unused single-use backup codes
    mfa_pending_secret_encrypted = Column(Text, nullable=True)  # Staged replacement secret while self-service "replace authenticator" is in progress; not live until confirmed
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    owned_nets = relationship("Net", back_populates="owner", foreign_keys="Net.owner_id")
    owned_templates = relationship("NetTemplate", back_populates="owner", foreign_keys="NetTemplate.owner_id")
    template_subscriptions = relationship("NetTemplateSubscription", back_populates="user")
    # SQLite installations also need the ORM cascade when an account is deleted.
    calendar_feed = relationship("CalendarFeed", uselist=False, cascade="all, delete-orphan")
    check_ins = relationship("CheckIn", back_populates="user", foreign_keys="CheckIn.user_id")
    chat_messages = relationship("ChatMessage", back_populates="user")


class Net(Base):
    __tablename__ = "nets"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="SET NULL"), nullable=True, index=True)
    # The incident it belongs to (Incident). Neither opens or closes the other.
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    info_url = Column(String(500))  # URL for net, club, or organization info
    stream_url = Column(String(500))  # Audio stream URL (Shoutcast, Broadcastify, etc.)
    logo_url = Column(String(500), nullable=True)  # Uploaded club/net logo; shown on net cards and the check-in header
    script = Column(Text)  # Net script for NCS to follow during net operations
    announcements = Column(Text)  # General traffic/announcements for NCS to reference during net
    status = Column(Enum(NetStatus), default=NetStatus.DRAFT)
    owner_id = Column(Integer, ForeignKey("users.id"))
    active_frequency_id = Column(Integer, ForeignKey("frequencies.id"), nullable=True)
    template_id = Column(Integer, ForeignKey("net_templates.id"), nullable=True)
    field_config = Column(Text, default='{"name": {"enabled": true, "required": false}, "location": {"enabled": true, "required": false}, "skywarn_number": {"enabled": false, "required": false}, "weather_observation": {"enabled": false, "required": false}, "power_source": {"enabled": false, "required": false}, "power": {"enabled": false, "required": false}, "feedback": {"enabled": false, "required": false}, "notes": {"enabled": false, "required": false}}')  # JSON config for check-in fields
    ics309_enabled = Column(Boolean, default=False)  # Generate ICS-309 format on close
    # On by default: a station net-muted (ChatNetMute) for spam/disruption is
    # excluded from the ICS-309 Communications Log's chat rows -- the copy
    # that goes to a served agency -- even though the stored chat log/plain
    # net log keep everything. See app/traffic/ics309.py::get_ics309_muted_user_ids.
    ics309_hide_muted_stations = Column(Boolean, nullable=False, default=True)
    propagation_logging_enabled = Column(Boolean, default=False, nullable=False)  # Enable "can hear" station-to-station coverage logging
    self_can_hear_enabled = Column(Boolean, default=True, nullable=False)  # If False, only NCS/logger/relay may record "can hear" reports; regular stations can't self-report
    # JSON array of this net's frequency ids that do NOT collect coverage
    # reports (a drill's repeater or DMR talkgroup: everyone hears everyone
    # through it, so a station-to-station report says nothing). Null/empty =
    # every frequency collects them, which is what every net did before
    # 2026-10-21. An exclusion list rather than an inclusion list so a
    # frequency added to the net later collects reports by default.
    coverage_excluded_frequency_ids = Column(Text, nullable=True)
    # JSON array of the closing email's optional sections, set on the
    # Reports tab (services/report_sections.py holds the keys). Null = never
    # set up, and the email stays exactly as it was before the column
    # existed (migration 101). An empty list is a real choice: none of them.
    report_sections = Column(Text, nullable=True)
    # ICS-205 radio communications plan (migration 102). The switch shows the
    # channel editor on the Communication Plan tab and the /ics205 page; each
    # channel's role, ICS function, assignment and remarks are
    # ChannelPlanEntry rows (services/channel_plan.py). Special instructions
    # are ICS 205 block 5. Both are seeded from the schedule like every
    # other shared column (services/net_from_template.py).
    ics205_enabled = Column(Boolean, nullable=False, default=False)
    ics205_special_instructions = Column(Text, nullable=True)
    # Opt-in like ics309_enabled/propagation_logging_enabled above. The default
    # only applies to newly inserted rows, so nets created before the settings
    # toggle existed keep their stored True and don't lose the panel.
    traffic_enabled = Column(Boolean, default=False, nullable=False)  # Enable the per-net Traffic panel + toolbar button
    # Which form types this net takes. JSON array of form_type codes; null =
    # every enabled definition. Filters the pickers only -- the API still
    # accepts an off-list type so unusual traffic is never rejected mid-incident.
    traffic_form_types = Column(Text, nullable=True)
    # The RRI/WX strip this net collects. Either a defined type (labels come
    # from the definition) or a raw pasted origin strip (positional fields) --
    # see TrafficSettingsPanel.tsx and migration 056.
    traffic_strip_form_type = Column(String(32), nullable=True)
    traffic_strip_template = Column(Text, nullable=True)
    mobile_priority_sort = Column(Boolean, default=True, nullable=False)  # Promote mobile stations above chronological order
    chat_grace_period_minutes = Column(Integer, nullable=True)  # Minutes to keep chat open after close; null = disabled
    self_checkin_enabled = Column(Boolean, default=True, nullable=False)  # If False, only NCS/logger-entered check-ins are accepted
    # Lets NCS/Logger reveal a checked-in station's current TOTP code (never the
    # secret) to confirm they are who they claim over the air. Requires the
    # station's own account to have MFA enrolled; unenrolled stations just show
    # as unverified. See app/auth.py::current_totp_codes.
    authenticated = Column(Boolean, default=False, nullable=False)
    # A net for the stations taking part in an event or incident (a drill's
    # deployed teams), not for everyone listening. Self check-in stays open,
    # since nobody knows ahead of time who will volunteer; the net shows a
    # "Participants only" chip and the check-in form says so, and net control
    # removes anyone else with NetBlock. Not enforcement on its own.
    participants_only = Column(Boolean, default=False, nullable=False)
    # Only the team's members (Net.team_id) and the people running the net see
    # it on the Nets page, check in or chat. Means nothing without a team; see
    # services/team_nets.py. Unlike participants_only, the server enforces it.
    team_only = Column(Boolean, default=False, nullable=False, server_default="0")

    # One group address, such as a groups.io list, that gets the reminder the
    # day before (list_reminder_sent_at makes that a single send) and the
    # closing log. Its copies carry only what a signed-out visitor can see
    # (services/net_closure.py, distribution_list_*). Shown only to people
    # who can edit the net. Migration 105.
    distribution_list = Column(String(254), nullable=True)
    list_reminder_sent_at = Column(DateTime(timezone=True), nullable=True)

    # Auto-open lobby: minutes before scheduled_start_time that the scheduler
    # moves this net to LOBBY on its own. Null = disabled (the default). Copied
    # from the template at auto-create time; the per-net value is authoritative
    # so an NCS can switch it off for a single occurrence.
    auto_lobby_minutes = Column(Integer, nullable=True)
    # Auto-close on inactivity: minutes since the last check-in/recheck/chat
    # message (falling back to started_at if the net has neither) after which
    # the scheduler closes an ACTIVE net on its own. Null = disabled (the
    # default) -- a long SKYWARN/ARES activation can legitimately go hours
    # between check-ins, so this must never close a net nobody asked it to.
    # Copied from the template at auto-create time; the per-net value is
    # authoritative, same pattern as auto_lobby_minutes above.
    auto_close_after_minutes = Column(Integer, nullable=True)
    # True only when the scheduler opened the lobby. Lets the stale sweep archive
    # a lobby nobody attended without ever undoing a human's manual open.
    lobby_opened_automatically = Column(Boolean, nullable=False, default=False)
    # Set when the one-and-only "net starting" email goes out, making that send
    # idempotent across the several transitions that can trigger it.
    start_notification_sent_at = Column(DateTime(timezone=True), nullable=True)

    # Topic of the Week / Poll features for community nets
    topic_of_week_enabled = Column(Boolean, default=False)
    topic_of_week_prompt = Column(String(500))  # The topic question, e.g., "What's your favorite radio?"
    poll_enabled = Column(Boolean, default=False)
    poll_question = Column(String(500))  # The poll question, e.g., "What mode do you use most?"

    scheduled_start_time = Column(DateTime(timezone=True))  # When the net is scheduled to start
    started_at = Column(DateTime(timezone=True))
    closed_at = Column(DateTime(timezone=True))
    # Closed with "finish the log later": set at close, cleared when net
    # control sends the log (POST /nets/{id}/send-log). While set, the
    # closing email hasn't gone out, net control can still add and fix
    # check-ins, chat is closed, and the net can't be archived.
    # log_hold_reminded_at paces the daily reminder to the net's managers
    # (services/net_log_hold.py).
    log_held_since = Column(DateTime(timezone=True), nullable=True)
    log_sent_at = Column(DateTime(timezone=True), nullable=True)
    log_revision = Column(Integer, nullable=True)
    log_held_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    log_hold_reminded_at = Column(DateTime(timezone=True), nullable=True)
    # Set only when auto-close held the log because nobody would be credited
    # as NCS (migration 093): the managers are asked who ran it, and at this
    # time the log goes out anyway, with "NCS: Not recorded". A hold net
    # control chose never sends itself.
    log_hold_send_at = Column(DateTime(timezone=True), nullable=True)
    # Closed a few minutes ago: when its log goes out by itself, and who closed
    # it. Until then the close can be undone (services/net_log_due.py).
    log_due_at = Column(DateTime(timezone=True), nullable=True)
    log_due_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # Reopened after closing by mistake (services/net_reopen.py): when, when
    # the log its next one replaces went out, and until it closes again, how
    # that log stood (JSON).
    # close_recorded_at is when it was closed, which closed_at (the net's end,
    # and editable) may not be. It names that one closing: an email waiting to
    # go out for an earlier one is dropped, and reopening clears it.
    # log_emailed_at is when that closing's log started going out, and
    # log_emailed_digest is a fingerprint of what it said.
    close_recorded_at = Column(DateTime(timezone=True), nullable=True)
    log_emailed_at = Column(DateTime(timezone=True), nullable=True)
    log_emailed_digest = Column(String(64), nullable=True)
    reopened_at = Column(DateTime(timezone=True), nullable=True)
    log_replaces_sent_at = Column(DateTime(timezone=True), nullable=True)
    reopen_state = Column(Text, nullable=True)
    # When net control was asked about stations with a long stay and no stated
    # check-out: answered in the Close window, or emailed after it
    # (services/long_stays.py). Null on a net with none, on nets closed before
    # Alembic revision 0004_long_stays, and on imported ones.
    long_stays_asked_at = Column(DateTime(timezone=True), nullable=True)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    cancel_reason = Column(String(500), nullable=True)  # Optional operator-entered note, e.g. "in-person meeting instead"
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Set while the net has no actively-present NCS (assigned NCS exists but
    # all are away/not checked in); cleared and folded into
    # total_paused_seconds the moment an NCS is present again. See
    # app/net_pause.py.
    paused_at = Column(DateTime(timezone=True), nullable=True)
    total_paused_seconds = Column(Integer, default=0, nullable=False)

    # A throwaway net for trying the app out, made from a schedule whose
    # schedule_type is 'demo' (services/demo_nets.py). Set at creation and
    # never changed, so turning a demo schedule into a real one leaves the
    # nets it already made as demo nets. Listed like any net, but kept out of
    # statistics, the calendar, the feed and reminders, and deleted by the
    # scheduler at delete_after: 24 hours after creation, then 24 hours after
    # it closes (services/net_purge.py). Migration 107.
    is_demo = Column(Boolean, nullable=False, default=False, server_default="0")
    delete_after = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    owner = relationship("User", back_populates="owned_nets", foreign_keys=[owner_id])
    template = relationship("NetTemplate", back_populates="nets", foreign_keys=[template_id])
    frequencies = relationship("Frequency", secondary=net_frequencies, back_populates="nets")
    active_frequency = relationship("Frequency", foreign_keys=[active_frequency_id])
    check_ins = relationship("CheckIn", back_populates="net", cascade="all, delete-orphan")
    chat_messages = relationship("ChatMessage", back_populates="net", cascade="all, delete-orphan")
    net_roles = relationship("NetRole", back_populates="net", cascade="all, delete-orphan")
    custom_field_values = relationship("CustomFieldValue", back_populates="net", cascade="all, delete-orphan")
    can_hear_reports = relationship("CanHearReport", back_populates="net", cascade="all, delete-orphan")
    coverage_sites = relationship("CoverageSite", back_populates="net", cascade="all, delete-orphan", order_by="CoverageSite.sort_order")
    coverage_contacts = relationship("CoverageContact", back_populates="net", cascade="all, delete-orphan")
    forms = relationship("Form", back_populates="net")   # no cascade: traffic outlives the net
    drill_plan = relationship("DrillPlan", back_populates="net", uselist=False, cascade="all, delete-orphan")
    # selectin: NetResponse.from_orm reads it, and it is built from ~20
    # endpoints; eager by default keeps every one of them from lazy-loading
    # (which fails under AsyncSession). A small table, one extra query per load.
    channel_plan_entries = relationship(
        "ChannelPlanEntry", cascade="all, delete-orphan", lazy="selectin",
        order_by="ChannelPlanEntry.position",
        primaryjoin="Net.id == ChannelPlanEntry.net_id",
    )


class NetTemplate(Base):
    __tablename__ = "net_templates"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    info_url = Column(String(500))  # URL for net, club, or organization info
    stream_url = Column(String(500))  # Audio stream URL (Shoutcast, Broadcastify, etc.) - default for nets created from this schedule
    logo_url = Column(String(500), nullable=True)  # Seeds Net.logo_url for nets created from this template; also shown on the schedule card
    script = Column(Text)  # Net script template
    announcements = Column(Text)  # Default announcements/traffic carried forward to nets created from this schedule
    owner_id = Column(Integer, ForeignKey("users.id"))
    fifth_week_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    # The 5th-week operator when they have no account yet; never set together
    # with fifth_week_user_id. See services/callsign_people.py.
    fifth_week_callsign = Column(String(50), nullable=True)
    field_config = Column(Text, default='{"name": {"enabled": true, "required": false}, "location": {"enabled": true, "required": false}, "skywarn_number": {"enabled": false, "required": false}, "weather_observation": {"enabled": false, "required": false}, "power_source": {"enabled": false, "required": false}, "power": {"enabled": false, "required": false}, "feedback": {"enabled": false, "required": false}, "notes": {"enabled": false, "required": false}}')
    is_active = Column(Boolean, default=True)
    ics309_enabled = Column(Boolean, default=False)  # Enable ICS-309 format for net close emails
    ics309_hide_muted_stations = Column(Boolean, nullable=False, default=True)  # Seeds Net.ics309_hide_muted_stations for nets created from this template
    propagation_logging_enabled = Column(Boolean, default=False, nullable=False)  # Seeds Net.propagation_logging_enabled for nets created from this template
    self_can_hear_enabled = Column(Boolean, default=True, nullable=False)  # Seeds Net.self_can_hear_enabled for nets created from this template
    coverage_excluded_frequency_ids = Column(Text, nullable=True)  # Seeds Net.coverage_excluded_frequency_ids (same JSON shape)
    report_sections = Column(Text, nullable=True)  # Seeds Net.report_sections (same JSON shape, null = never set up)
    ics205_enabled = Column(Boolean, nullable=False, default=False)  # Seeds Net.ics205_enabled
    ics205_special_instructions = Column(Text, nullable=True)  # Seeds Net.ics205_special_instructions
    traffic_enabled = Column(Boolean, default=False, nullable=False)  # Seeds Net.traffic_enabled for nets created from this template
    # Seed the three per-net traffic settings above; same null semantics.
    traffic_form_types = Column(Text, nullable=True)
    traffic_strip_form_type = Column(String(32), nullable=True)
    traffic_strip_template = Column(Text, nullable=True)
    traffic_escalation_digest = Column(Boolean, default=False, nullable=False)  # Opt-in weekly stale-traffic digest to this template's manager (D4). Off by default -- a badge in the traffic panel is the default escalation path; this is for groups that need active chasing.
    mobile_priority_sort = Column(Boolean, default=True, nullable=False)  # Promote mobile stations above chronological order
    chat_grace_period_minutes = Column(Integer, nullable=True)  # Minutes to keep chat open after close; null = disabled
    self_checkin_enabled = Column(Boolean, default=True, nullable=False)  # If False, nets from this schedule accept only NCS/logger-entered check-ins
    authenticated = Column(Boolean, default=False, nullable=False)  # Seeds Net.authenticated for nets created from this template
    participants_only = Column(Boolean, default=False, nullable=False)  # Seeds Net.participants_only
    team_only = Column(Boolean, default=False, nullable=False, server_default="0")  # Seeds Net.team_only, with team_id
    distribution_list = Column(String(254), nullable=True)  # Seeds Net.distribution_list
    # Default auto-open-lobby offset for nets created from this schedule, in
    # minutes before the scheduled start. Null = disabled (the default).
    auto_lobby_minutes = Column(Integer, nullable=True)
    # Default auto-close-on-inactivity minutes for nets created from this
    # schedule. Null = disabled (the default). See Net.auto_close_after_minutes.
    auto_close_after_minutes = Column(Integer, nullable=True)

    # Topic of the Week / Poll features for community nets
    topic_of_week_enabled = Column(Boolean, default=False)
    topic_of_week_prompt = Column(String(500))  # Default topic question for nets from this template
    poll_enabled = Column(Boolean, default=False)
    poll_question = Column(String(500))  # Default poll question for nets from this template
    
    # Schedule configuration
    schedule_type = Column(String(20), default='ad_hoc')  # ad_hoc, daily, weekly, monthly
    schedule_config = Column(Text, default='{}')  # JSON: {day_of_week: 0-6, week_of_month: 1-5, time: "18:00"}

    # Movable start point for the NCS rotation. The rotation stores no "whose turn
    # is next" pointer -- each assignment is derived by counting occurrences elapsed
    # since an anchor. This column is re-stamped whenever the roster's membership or
    # order changes, so the first occurrence after an edit belongs to whoever is now
    # at position 1. Null = never edited, fall back to the created_at-derived anchor.
    # See routers/ncs_schedule.py::get_rotation_anchor_date.
    rotation_anchor_date = Column(DateTime(timezone=True), nullable=True)
    # The local date a manager picked for the current order to begin (W1BKW,
    # 2027-01-01). Dates before it run on previous_rotation_members, counted
    # from previous_rotation_anchor. Null = the order began at its last edit.
    rotation_start_date = Column(Date, nullable=True)
    previous_rotation_anchor = Column(DateTime(timezone=True), nullable=True)
    # When previous_rotation_members was saved. Null = never, which is not the
    # same as an earlier rotation that was empty.
    previous_rotation_saved_at = Column(DateTime(timezone=True), nullable=True)
    # What a skipped date does to the NCS rotation (migration 108). 'sit_out':
    # the operator on duty misses it and everyone keeps their dates (how a
    # rotation cancel has always worked). 'wait': the rotation does not move on
    # a skipped date. rotation_skip_mode_since is when 'wait' was chosen; only
    # skipped dates from then on hold the rotation, so switching modes never
    # moves anyone's date by itself. See services/skip_dates.py.
    rotation_skip_mode = Column(String(20), nullable=False, default='sit_out', server_default='sit_out')
    rotation_skip_mode_since = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    owner = relationship("User", back_populates="owned_templates", foreign_keys=[owner_id])
    fifth_week_user = relationship("User", foreign_keys=[fifth_week_user_id])
    frequencies = relationship("Frequency", secondary=net_template_frequencies)
    subscriptions = relationship("NetTemplateSubscription", back_populates="template", cascade="all, delete-orphan")
    favorites = relationship("ScheduleFavorite", cascade="all, delete-orphan")
    nets = relationship("Net", back_populates="template")
    staff = relationship("TemplateStaff", back_populates="template", cascade="all, delete-orphan")
    rotation_members = relationship("NCSRotationMember", back_populates="template", cascade="all, delete-orphan", order_by="NCSRotationMember.position")
    # selectin: the schedule math reads it wherever a template is loaded.
    previous_rotation_members = relationship(
        "NCSPreviousRotationMember", cascade="all, delete-orphan", lazy="selectin",
        order_by="NCSPreviousRotationMember.position",
    )
    schedule_overrides = relationship("NCSScheduleOverride", back_populates="template", cascade="all, delete-orphan")
    topic_history = relationship("TopicHistory", back_populates="template", cascade="all, delete-orphan")
    # Dates the schedule does not meet (migration 108). SQLite foreign keys are
    # off in this app, so the ORM cascade is what removes them with the schedule.
    skip_dates = relationship(
        "ScheduleSkipDate", back_populates="template", cascade="all, delete-orphan",
        order_by="ScheduleSkipDate.id",
    )
    # The schedule's ICS-205 channel plan, copied to each new net
    # (services/net_from_template.py). Eager for the same reason as Net's.
    channel_plan_entries = relationship(
        "ChannelPlanEntry", cascade="all, delete-orphan", lazy="selectin",
        order_by="ChannelPlanEntry.position",
        primaryjoin="NetTemplate.id == ChannelPlanEntry.template_id",
    )


class NetTemplateSubscription(Base):
    __tablename__ = "net_template_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id"))
    user_id = Column(Integer, ForeignKey("users.id"))
    subscribed_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    template = relationship("NetTemplate", back_populates="subscriptions")
    user = relationship("User", back_populates="template_subscriptions")


class CalendarFeed(Base):
    """One revocable calendar link per account (migration 111)."""
    __tablename__ = "calendar_feeds"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    token_hash = Column(String(64), unique=True, index=True, nullable=False)
    token_encrypted = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_fetched_at = Column(DateTime(timezone=True))


class ScheduleFavorite(Base):
    """A schedule someone starred. Starred schedules lead the Schedule page and
    their nets lead the dashboard (routers/schedule_favorites.py). Saved per
    account so the stars follow the person to every device; until 2026-10-30
    they lived in each browser's localStorage only (Brad). Account merge picks
    this table up by its foreign key and drops a duplicate star via the
    unique constraint (services/account_merge.py)."""
    __tablename__ = "schedule_favorites"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('user_id', 'template_id', name='uq_schedule_favorite'),
    )


class Frequency(Base):
    __tablename__ = "frequencies"

    id = Column(Integer, primary_key=True, index=True)
    frequency = Column(String(50), nullable=True)  # e.g., "146.520 MHz" (optional for digital modes)
    mode = Column(String(50), nullable=False)  # e.g., "FM", "SSB", "DMR", "YSF", "D-STAR"
    network = Column(String(100), nullable=True)  # e.g., "Wires-X", "Brandmeister", "REF030C"
    talkgroup = Column(String(50), nullable=True)  # e.g., "31665", "Room 12345"
    description = Column(String(255))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    # Who added it to the shared list (migration 086). They may fix or remove
    # it while no other net uses it (routers/frequencies.py::change_refusal).
    # Null for rows added before 086, which stay admin-only.
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # Repeater details for the ICS-205 and the frequency chips (migration
    # 102), stored normalized by services/channel_plan.py: offset as signed
    # MHz ("-0.600", "+5.000", null = simplex), tones as "100.0" (CTCSS),
    # "D023" (DCS) or "NAC 293" (P25), bandwidth "N" or "W".
    offset = Column(String(16), nullable=True)
    tx_tone = Column(String(16), nullable=True)
    rx_tone = Column(String(16), nullable=True)
    bandwidth = Column(String(1), nullable=True)

    @property
    def band(self):
        """Amateur band label (e.g. "2m", "40m") derived from `frequency`.
        See band_utils.py; None for digital-mode entries with no analog
        frequency, or a value outside every mapped band."""
        return band_from_frequency_string(self.frequency)

    # Relationships
    nets = relationship("Net", secondary=net_frequencies, back_populates="frequencies")


class ChannelPlanEntry(Base):
    """One channel's line on a net's or schedule's ICS-205 (block 4): its
    PACE role, ICS function, assignment and remarks. Exactly one of net_id /
    template_id is set. Position is the channel's order on the form.

    A table of its own rather than columns on net_frequencies /
    net_template_frequencies, because saving the frequency list replaces
    those rows and would wipe the plan with them. Entries for a frequency
    the net no longer uses are dropped on save (services/channel_plan.py).
    No user column, so account merge has nothing to move here.
    """
    __tablename__ = "channel_plan_entries"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=True, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=True, index=True)
    frequency_id = Column(Integer, ForeignKey("frequencies.id", ondelete="CASCADE"), nullable=False)
    position = Column(Integer, nullable=False, default=0)
    plan_role = Column(String(16), nullable=True)     # primary / alternate / contingency / emergency
    ics_function = Column(String(16), nullable=True)  # command / tactical / ground_to_air / air_to_air / support / dispatch
    assignment = Column(String(100), nullable=True)
    remarks = Column(String(255), nullable=True)

    __table_args__ = (
        UniqueConstraint('net_id', 'frequency_id', name='uq_channel_plan_net_frequency'),
        UniqueConstraint('template_id', 'frequency_id', name='uq_channel_plan_template_frequency'),
    )


class TopicHistory(Base):
    __tablename__ = "topic_history"
    # Indexes production already has (added by numbered migrations) are
    # declared here so Alembic never proposes dropping them.
    __table_args__ = (
        Index('idx_topic_history_template_id', 'template_id'),
    )

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=False)
    topic = Column(Text, nullable=False)
    used_date = Column(DateTime(timezone=True), nullable=False)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="SET NULL"), nullable=True)
    
    # Relationships
    template = relationship("NetTemplate", back_populates="topic_history")
    net = relationship("Net")


class NetRole(Base):
    __tablename__ = "net_roles"
    # Indexes production already has (added by numbered migrations) are
    # declared here so Alembic never proposes dropping them.
    __table_args__ = (
        Index('ix_net_roles_net_id_role', 'net_id', 'role'),
    )

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"))
    user_id = Column(Integer, ForeignKey("users.id"))
    role = Column(String(50), nullable=False)  # NCS, LOGGER, RELAY
    active_frequency_id = Column(Integer, ForeignKey("frequencies.id", ondelete="SET NULL"), nullable=True)  # Frequency this NCS is monitoring
    assigned_at = Column(DateTime(timezone=True), server_default=func.now())
    is_active = Column(Boolean, default=True, nullable=False)  # False when operator has temporarily stepped down to participant
    # True only for the NCS role _assign_duty_ncs stamps from the rotation at
    # auto-create time. Lets a later roster edit find and replace just the
    # rotation's own pick on a not-yet-started net -- never a human's choice.
    auto_assigned = Column(Boolean, default=False, nullable=False)

    # Relationships
    net = relationship("Net", back_populates="net_roles")
    user = relationship("User")
    active_frequency = relationship("Frequency")


class CheckInRevision(Base):
    __tablename__ = "check_in_revisions"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False, index=True)
    # Deliberately not a foreign key: deletion must retain the original row.
    check_in_id = Column(Integer, nullable=False)
    # 1 and up. Below 0, it corrected a log that was replaced when the net was
    # reopened (services/net_reopen.py); every read leaves those out.
    revision = Column(Integer, nullable=False)
    action = Column(String(10), nullable=False)
    before = Column(Text, nullable=False)
    after = Column(Text, nullable=True)
    changed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    changed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (Index("ix_check_in_revisions_net_revision", "net_id", "revision"),)


Net.log_revision_at = column_property(
    select(CheckInRevision.changed_at).where(CheckInRevision.net_id == Net.id, CheckInRevision.revision > 0)
    .order_by(CheckInRevision.revision.desc(), CheckInRevision.id.desc()).limit(1)
    .correlate_except(CheckInRevision).scalar_subquery(), expire_on_flush=False
)


class CheckIn(Base):
    __tablename__ = "check_ins"
    # Indexes production already has (added by numbered migrations) are
    # declared here so Alembic never proposes dropping them.
    __table_args__ = (
        Index('ix_check_ins_net_id_checked_in_at', 'net_id', 'checked_in_at'),
        Index('ix_check_ins_net_id_client_id', 'net_id', 'client_id', unique=True),
    )

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"))
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    
    # Required fields
    callsign = Column(String(50), nullable=False)
    name = Column(String(255), nullable=False)
    location = Column(String(255), nullable=False)
    grid_square = Column(String(10))  # Station's live grid, kept when location is the town it resolved to (live_location_for_check_in)
    
    # Optional fields
    skywarn_number = Column(String(50))
    weather_observation = Column(Text)
    power_source = Column(String(255))
    power = Column(String(255))  # Power output (e.g., "100W", "50W mobile")
    feedback = Column(Text)
    notes = Column(Text)
    relayed_by = Column(String(50))  # Callsign of relay station if this check-in was relayed
    
    # Topic of the Week / Poll responses
    topic_response = Column(Text)  # Free-form answer to topic of the week
    poll_response = Column(String(255))  # Answer to poll question
    
    # Custom field values (JSON object: {"field_name": "value", ...})
    custom_fields = Column(Text, default='{}')
    
    # Status and tracking
    status = Column(Enum(StationStatus), default=StationStatus.CHECKED_IN)
    frequency_id = Column(Integer, ForeignKey("frequencies.id"))  # Frequency they checked in on
    available_frequencies = Column(Text, default='[]')  # JSON array of frequency IDs they can reach
    is_recheck = Column(Boolean, default=False)
    parent_check_in_id = Column(Integer, ForeignKey("check_ins.id", ondelete="SET NULL"), nullable=True)
    checked_in_by_id = Column(Integer, ForeignKey("users.id"))  # Who logged this check-in
    hand_raised = Column(Boolean, default=False)  # Hand raised to indicate comments/questions
    operating_position = Column(String(50), nullable=True)  # Classifier for the reporting station, e.g. "Home"/"Field Deployed" (freeSolo, not an enum)
    # The net's coverage site this station is operating from (a shelter, an
    # EMA office). Per check-in ROW, not per callsign: an operator who checks
    # out at one shelter and rechecks from another gets a new row at the new
    # site, and the reports made from the first visit stay with the first
    # site. See services/site_coverage.py.
    coverage_site_id = Column(Integer, ForeignKey("coverage_sites.id", ondelete="SET NULL"), nullable=True, index=True)
    # The radio in use there (schemas.RadioPlacement: installed at the site, in
    # a vehicle, set up for the day, or a handheld). Its output is `power`.
    radio_placement = Column(String(20), nullable=True)
    radio_model = Column(String(100), nullable=True)

    # Authenticated nets: set once NCS/Logger has compared the station's live
    # TOTP code to the server-computed expected code and confirmed a match.
    # Only meaningful when Net.authenticated is True; otherwise unused.
    identity_verified = Column(Boolean, default=False, nullable=False)
    identity_verified_at = Column(DateTime(timezone=True), nullable=True)
    identity_verified_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    checked_in_at = Column(DateTime(timezone=True), server_default=func.now())
    # A station added to a held log whose time nobody wrote down (migration
    # 097). checked_in_at is then the net's close, so the row sorts last;
    # reports print no time and time-based statistics leave it out.
    time_not_recorded = Column(Boolean, nullable=False, default=False)
    # The station was checked in In person, with no radio. Kept after it
    # checks out (which overwrites status), so the ICS-309, a log of radio
    # traffic, can leave the row out. Set from status by _track_in_person.
    in_person = Column(Boolean, nullable=False, default=False)
    checked_out_at = Column(DateTime(timezone=True))
    # Net control confirmed this row's check-out time after being asked about
    # a long stay (services/long_stays.py). Cleared when the station goes
    # back on the air.
    stay_confirmed_at = Column(DateTime(timezone=True), nullable=True)
    stay_confirmed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    # The id the entry was given on the device that typed it, so one sent
    # again after a lost connection is logged once (services/queued_check_ins.py).
    client_id = Column(String(36), nullable=True)
    # Which county or agency the station answered for, on a section's own net
    # only (services/section_check_ins.py). The name stays as it was logged.
    represents = Column(String(200), nullable=True)
    represents_county_id = Column(Integer, ForeignKey("team_section_counties.id", ondelete="SET NULL"),
                                  nullable=True, index=True)
    represents_as = Column(String(12), nullable=True)  # agency, member, iss or general
    represents_remote = Column(Boolean, nullable=True)  # not at the agency; null: not stated

    @validates('status')
    def _track_in_person(self, _key, status):
        # Every way a status is set goes through here (check-in, edit,
        # import). Checking out keeps the flag; any other status clears it,
        # since the station is back on the air.
        if status == StationStatus.IN_PERSON:
            self.in_person = True
        elif status is not None and status != StationStatus.CHECKED_OUT:
            self.in_person = False
        return status

    # Relationships
    net = relationship("Net", back_populates="check_ins")
    user = relationship("User", foreign_keys=[user_id], back_populates="check_ins")
    checked_in_by = relationship("User", foreign_keys=[checked_in_by_id])
    identity_verified_by = relationship("User", foreign_keys=[identity_verified_by_id])
    stay_confirmed_by = relationship("User", foreign_keys=[stay_confirmed_by_id])
    frequency = relationship("Frequency")
    parent_check_in = relationship("CheckIn", remote_side="CheckIn.id", foreign_keys=[parent_check_in_id])
    custom_values = relationship("CustomFieldValue", back_populates="check_in", cascade="all, delete-orphan")
    coverage_site = relationship("CoverageSite")
    coverage_contacts = relationship(
        "CoverageContact", foreign_keys="CoverageContact.reporter_check_in_id",
        back_populates="reporter_check_in", cascade="all, delete-orphan"
    )
    coverage_access = relationship(
        "CoverageAccess", foreign_keys="CoverageAccess.reporter_check_in_id",
        back_populates="reporter_check_in", cascade="all, delete-orphan"
    )
    can_hear_reports_as_reporter = relationship(
        "CanHearReport", foreign_keys="CanHearReport.reporter_check_in_id",
        back_populates="reporter_check_in", cascade="all, delete-orphan"
    )
    can_hear_reports_as_heard = relationship(
        "CanHearReport", foreign_keys="CanHearReport.heard_check_in_id",
        back_populates="heard_check_in", cascade="all, delete-orphan"
    )


class OffNetLogEntry(Base):
    """Something a station did off this net that belongs in the net's
    communications log: a check-in to another net, a call on a statewide
    talkgroup, a Winlink message sent to another county. One row becomes one
    ICS-309 row (services/ics309_log.py).

    It records that the contact happened, never its content: a Winlink
    message's text stays with the station (message_id lets the printed copy
    be matched to its row). It is not a situational-awareness report about
    someone else; see the "Log what you hear once" roadmap item.

    Entries from net staff count straight away. A station's own entry waits
    for NCS, Logger or a net manager (permissions.may_review_off_net_log)
    before it reaches the ICS-309.
    """
    __tablename__ = "off_net_log_entries"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False, index=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    from_station = Column(String(100), nullable=False)
    to_station = Column(String(200), nullable=False)    # "Maine ARES Net", "York County EMA"
    channel = Column(String(200), nullable=True)        # "3.940 LSB", "DMR TG 3123", "Winlink"
    message = Column(String(1000), nullable=False)      # what happened, one line
    message_id = Column(String(100), nullable=True)     # Winlink or other message ID
    status = Column(String(20), nullable=False, default="accepted")  # see OFF_NET_LOG_STATUSES
    entered_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    entered_by = relationship("User", foreign_keys=[entered_by_user_id])
    reviewed_by = relationship("User", foreign_keys=[reviewed_by_user_id])


# pending: a station's own entry, not on the ICS-309 until reviewed.
OFF_NET_LOG_STATUSES = ("pending", "accepted", "rejected")


class CoverageSite(Base):
    """A place a coverage drill is testing from, such as a shelter or an EMA
    office, listed on one net by its manager. Coverage between sites is a
    read-time rollup over CanHearReport rows grouped by each check-in's
    coverage_site_id (services/site_coverage.py), never a stored matrix.

    Net-scoped on purpose: this is the short-term form of the team's
    supported locations (docs/concepts/TEAM-MANAGEMENT-NOTES.md section 5.6,
    TeamLocation), and its fields match that design so the list can move to
    team settings later.
    """
    __tablename__ = "coverage_sites"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    # Town and state, or a grid square: anything the check-in map can place.
    location = Column(String(255), nullable=True)
    site_type = Column(String(20), nullable=False, default="shelter")  # see COVERAGE_SITE_TYPES
    # Infrastructure only: the net frequency it's on, when it's one of them.
    frequency_id = Column(Integer, ForeignKey("frequencies.id"), nullable=True)
    # A site every other site is graded against ("can it reach the EMA?").
    is_primary = Column(Boolean, nullable=False, default=False)
    # Imported from an EMA's list (routers/coverage_sites.py::parse_site_file).
    # Street address and exact coordinates; the map uses the coordinates
    # when there are any.
    address = Column(String(255), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    # Net staff only, always: contacts, capacity, generator, and every other
    # column of the source spreadsheet (details is a JSON object of them).
    notes = Column(Text, nullable=True)
    details = Column(Text, nullable=True)
    # A site the net is staffing. Only supported sites, primaries, repeaters
    # and nodes, and sites someone has checked in at are shown to anyone but
    # net staff: an EMA's full shelter list must never read as a list of open
    # shelters (see coverage_site_in_use).
    is_supported = Column(Boolean, nullable=False, default=True)
    # The same place on the team's list, when a team administrator matched it
    # (app/teams/coverage.py). It counts only while the net is linked to that
    # location's team, so a net that changes team shows the new one nothing.
    team_location_id = Column(Integer, ForeignKey("team_locations.id", ondelete="SET NULL"), nullable=True, index=True)
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    net = relationship("Net", back_populates="coverage_sites")
    access_reports = relationship("CoverageAccess", foreign_keys="CoverageAccess.target_site_id", cascade="all, delete-orphan")


# "infrastructure" is a repeater, packet node or Winlink gateway: a target a
# site tries to get into (CoverageAccess), not a place operators report from.
COVERAGE_SITE_TYPES = ("eoc", "office", "shelter", "pod", "staging", "hospital", "other", "infrastructure")


class CoverageAccess(Base):
    """Whether a check-in got into one of the net's repeaters or nodes (a
    CoverageSite of type "infrastructure"). Unlike CanHearReport, a failure
    is recorded too: "couldn't reach the UHF repeater from the hospital" is
    a finding, not missing data. No row means nobody tried."""
    __tablename__ = "coverage_access"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False, index=True)
    reporter_check_in_id = Column(Integer, ForeignKey("check_ins.id", ondelete="CASCADE"), nullable=False, index=True)
    target_site_id = Column(Integer, ForeignKey("coverage_sites.id", ondelete="CASCADE"), nullable=False, index=True)
    reached = Column(Boolean, nullable=False)
    note = Column(String(500), nullable=True)
    reported_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reported_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('reporter_check_in_id', 'target_site_id', name='uq_coverage_access'),
    )

    reporter_check_in = relationship("CheckIn", foreign_keys=[reporter_check_in_id], back_populates="coverage_access")


class CoverageContact(Base):
    """A station reached that never checked into the net, such as a
    neighboring county's EOC, recorded by the station that reached it. Kept
    apart from CanHearReport because there is no check-in on the far end to
    point at, and so no reciprocal report: direction is recorded instead."""
    __tablename__ = "coverage_contacts"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False, index=True)
    reporter_check_in_id = Column(Integer, ForeignKey("check_ins.id", ondelete="CASCADE"), nullable=False, index=True)
    frequency_id = Column(Integer, ForeignKey("frequencies.id"), nullable=True)
    callsign = Column(String(20), nullable=True)
    station = Column(String(100), nullable=True)  # "York County EOC"
    county = Column(String(100), nullable=True)
    state = Column(String(50), nullable=True)
    two_way = Column(Boolean, nullable=False, default=True)  # False = heard them only
    reported_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reported_at = Column(DateTime(timezone=True), server_default=func.now())

    net = relationship("Net", back_populates="coverage_contacts")
    reporter_check_in = relationship("CheckIn", foreign_keys=[reporter_check_in_id], back_populates="coverage_contacts")


# Ratings an after-action report gives each objective, from the Homeland
# Security Exercise and Evaluation Program (HSEEP) AAR/IP template.
DRILL_OBJECTIVE_RATINGS = {
    'P': 'Performed without Challenges',
    'S': 'Performed with Some Challenges',
    'M': 'Performed with Major Challenges',
    'U': 'Unable to be Performed',
}


class DrillPlan(Base):
    """The exercise plan for one net's drill, such as an ARES Simulated
    Emergency Test: scenario, objectives, and a schedule of events whose
    message rows carry a prepared ICS-213 for the site that sends it.

    Net-scoped for now, one plan per net (one net per drill). Its shape
    follows the incident and drill planner design
    (docs/concepts/TEAM-INCIDENT-PLANNER.md section 5.12) so it can move to
    the incident record or a team later; that document lists what to carry
    over.
    """
    __tablename__ = "drill_plans"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    exercise_name = Column(String(200), nullable=True)   # also the ICS-213 incident name
    exercise_when = Column(String(200), nullable=True)   # "Saturday, October 24, 2026, 0800 to 1200"
    location = Column(String(200), nullable=True)
    purpose = Column(Text, nullable=True)
    scenario = Column(Text, nullable=True)
    # What stations announce at the start, during and end of every net, and
    # what formal messages say: "This is an exercise".
    announcement = Column(Text, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    net = relationship("Net", back_populates="drill_plan")
    objectives = relationship("DrillObjective", back_populates="plan", cascade="all, delete-orphan",
                              order_by="DrillObjective.sort_order")
    events = relationship("DrillEvent", back_populates="plan", cascade="all, delete-orphan",
                          order_by="DrillEvent.sort_order")


class DrillObjective(Base):
    """One numbered objective, grouped under a heading such as
    "Cumberland County (CDEMA - WS1EC)", with the rating it earned."""
    __tablename__ = "drill_objectives"

    id = Column(Integer, primary_key=True, index=True)
    plan_id = Column(Integer, ForeignKey("drill_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    heading = Column(String(200), nullable=True)
    text = Column(Text, nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)
    rating = Column(String(1), nullable=True)            # a DRILL_OBJECTIVE_RATINGS key
    result_note = Column(Text, nullable=True)

    plan = relationship("DrillPlan", back_populates="objectives")


class DrillEvent(Base):
    """One row of the schedule of events, in the columns ARES exercise
    plans use (and HSEEP's master scenario events list): time, initiator,
    receiver, type, method, event, expected actions.

    A row with a prepared message holds ICS-213 field values in `message`.
    Sending it files a real drill Form (form_id), so it is tracked through
    the existing chain of custody and reaches the ICS-309 like any traffic;
    the row's status is read from that form, never stored here.
    """
    __tablename__ = "drill_events"

    id = Column(Integer, primary_key=True, index=True)
    plan_id = Column(Integer, ForeignKey("drill_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    sort_order = Column(Integer, nullable=False, default=0)
    time_label = Column(String(40), nullable=True)       # "09:15", "Upon FINEX"
    initiator = Column(String(120), nullable=True)
    receiver = Column(String(120), nullable=True)
    event_type = Column(String(40), nullable=True)       # Control, Message, Admin...
    method = Column(String(80), nullable=True)           # "2m simplex", "HF Winlink"
    description = Column(Text, nullable=True)
    expected_actions = Column(Text, nullable=True)
    # The site whose packet this row goes in, and which sends its message.
    # Null = every site.
    site_id = Column(Integer, ForeignKey("coverage_sites.id", ondelete="SET NULL"), nullable=True, index=True)
    message = Column(Text, nullable=True)                # JSON ICS-213 field values
    form_id = Column(Integer, ForeignKey("forms.id", ondelete="SET NULL"), nullable=True, index=True)

    plan = relationship("DrillPlan", back_populates="events")
    site = relationship("CoverageSite")
    form = relationship("Form")


class Ics214Form(Base):
    """What net control changed on a net's ICS-214 Activity Log
    (services/ics214.py renders the rest from what was logged). One per net.

    Every header column is null while it is the default the service works
    out (the net's name, its times, the credited NCS), so a default that
    changes, such as a corrected start time, still reaches the form. The edit
    maps hide or reword lines and resources by their key; manual lines are
    ActivityEntry rows, never stored here. Nothing here records an issued
    copy: that belongs to the Incident Log (docs/ROADMAP.md).
    """
    __tablename__ = "ics214_forms"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    incident_name = Column(String(200), nullable=True)      # block 1
    period_from = Column(DateTime(timezone=True), nullable=True)  # block 2
    period_to = Column(DateTime(timezone=True), nullable=True)
    unit_name = Column(String(200), nullable=True)          # block 3
    leader = Column(String(200), nullable=True)             # block 4
    home_agency = Column(String(200), nullable=True)        # block 5
    prepared_name = Column(String(200), nullable=True)      # block 8
    prepared_position = Column(String(200), nullable=True)
    # JSON: {line key: {"hidden": bool, "text": str or null}}
    line_edits = Column(Text, nullable=False, default='{}')
    # JSON: {CALLSIGN: {"hidden": bool, "name", "position", "agency": str or null}}
    resource_edits = Column(Text, nullable=False, default='{}')
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ActivityEntry(Base):
    """Something the unit did that nobody logged on the air, written by
    hand: a briefing, a site setup, a supply run. A line on the ICS-214.

    Not the admin activity log (AuditEvent). The Incident Log will write
    these too and give them an incident, so net_id is optional from the
    start: an incident can have no net (docs/ROADMAP.md, "Incident log").
    """
    __tablename__ = "activity_entries"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=True, index=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    text = Column(Text, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class StationChannelMark(Base):
    """A channel a station had at one place, marked offline by net control:
    its radio failed, the repeater went down, the operator left the HF desk.
    The channel is never removed from the station's row (Brad, 2026-10-30:
    "the site is still reachable there"), only greyed out with the time, and
    can be brought back. One row per time it went offline; restored_at closes
    it, and marking it offline again starts a new row, so the history stays.

    Keyed by station_key (services/station_place.py::station_place_key), the
    station at that place, not by check-in row: a station has a row per
    channel it rechecked on there (migration 098)."""
    __tablename__ = "station_channel_marks"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False, index=True)
    station_key = Column(String(200), nullable=False)
    frequency_id = Column(Integer, ForeignKey("frequencies.id", ondelete="CASCADE"), nullable=False)
    offline_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    offline_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    restored_at = Column(DateTime(timezone=True), nullable=True)
    restored_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class CanHearReport(Base):
    """Directional 'can hear' propagation edge: reporter_check_in can hear heard_check_in.

    One row per checked box in the "Who can this station hear?" dialog.
    Data model: directional edges, no header table, reconcile-on-save -- the
    per-net report is the single source of truth and any coverage summary is a
    read-time rollup over these rows, never a second maintained table. The
    roadmap item carrying that rationale was pruned when the feature shipped;
    the Teams-dependent half of it lives in
    docs/concepts/TEAM-MANAGEMENT-NOTES.md section 5.6.
    """
    __tablename__ = "can_hear_reports"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False, index=True)
    reporter_check_in_id = Column(Integer, ForeignKey("check_ins.id", ondelete="CASCADE"), nullable=False)
    heard_check_in_id = Column(Integer, ForeignKey("check_ins.id", ondelete="CASCADE"), nullable=False, index=True)
    frequency_id = Column(Integer, ForeignKey("frequencies.id"), nullable=True)
    reported_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reported_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('reporter_check_in_id', 'heard_check_in_id', 'frequency_id', name='uq_can_hear_report'),
        # SQL treats NULLs as distinct, so the constraint above lets a pair be
        # reported twice with no frequency; this partial index closes that.
        Index('uq_can_hear_report_null_freq', 'reporter_check_in_id', 'heard_check_in_id',
              unique=True, sqlite_where=text('frequency_id IS NULL'),
              postgresql_where=text('frequency_id IS NULL')),
    )

    net = relationship("Net", back_populates="can_hear_reports")
    reporter_check_in = relationship("CheckIn", foreign_keys=[reporter_check_in_id], back_populates="can_hear_reports_as_reporter")
    heard_check_in = relationship("CheckIn", foreign_keys=[heard_check_in_id], back_populates="can_hear_reports_as_heard")
    reported_by = relationship("User")


class FormDefinition(Base):
    """A form type available on this instance. Builtins are seeded and upserted
    from backend/app/traffic/definitions/*.json at startup, keyed on form_type.
    Admins may enable/disable, reorder, and override labels; they may not change
    a builtin's field set. See TRAFFIC-HANDLING-DESIGN.md D1."""
    __tablename__ = "form_definitions"

    id = Column(Integer, primary_key=True, index=True)
    form_type = Column(String(32), unique=True, index=True, nullable=False)   # "RADIOGRAM", "ICS213"
    title = Column(String(120), nullable=False)                               # "ARRL Radiogram"
    description = Column(Text)
    version = Column(String(16), nullable=False)                              # "3.1", from manifest.json
    output_format = Column(String(32), nullable=False, default='generic')     # "nts_radiogram" | "generic"
    is_builtin = Column(Boolean, default=True)      # field set is code-owned and not editable
    is_enabled = Column(Boolean, default=True)      # admin toggle, per instance
    sort_order = Column(Integer, default=100)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    fields = relationship(
        "FormDefinitionField",
        back_populates="definition",
        cascade="all, delete-orphan",
        order_by="FormDefinitionField.sort_order",
    )
    forms = relationship("Form", back_populates="definition")


class FormDefinitionField(Base):
    """One row per field in a definition. Ported one-for-one from the .frm
    field objects; this is the roadmap's FormField and it belongs on the
    template side, not the value side."""
    __tablename__ = "form_definition_fields"

    id = Column(Integer, primary_key=True, index=True)
    definition_id = Column(Integer, ForeignKey("form_definitions.id", ondelete="CASCADE"),
                           nullable=False, index=True)
    name = Column(String(64), nullable=False)        # "to_city_state" — stable key into Form.field_values
    label = Column(String(120), nullable=False)      # admin-overridable display label
    field_type = Column(String(20), nullable=False, default='text')  # text|textarea|choice|yesno
    description = Column(Text)                       # admin-overridable helper text
    help_text = Column(Text)                         # multi-line help (the HX code list)
    is_required = Column(Boolean, default=False)
    max_length = Column(Integer, nullable=True)
    choices = Column(Text, nullable=True)            # JSON array for field_type == 'choice'
    validator = Column(String(32), nullable=True)    # "callsign" | "us_zip" | "hhmm" | "city_state" | "phone" | "email" | "nts_number" | "hx_code"
    default_now = Column(String(16), nullable=True)  # strftime format for auto-fill, e.g. "%H%M"
    auto_fill = Column(String(32), nullable=True)    # "callsign" | "place_of_origin" | "signature"
    nts_normalize = Column(Boolean, default=False)   # run normalize_nts_text + count_nts_check on this field
    arl_enabled = Column(Boolean, default=False)     # offer the ARL numbered-message picker
    starts_new_section = Column(Boolean, default=False, nullable=False)  # RRI "/ /" break before this field (dynamic strip types only)
    sort_order = Column(Integer, default=100)

    definition = relationship("FormDefinition", back_populates="fields")

    __table_args__ = (
        UniqueConstraint('definition_id', 'name', name='uq_form_definition_field_name'),
    )


class Form(Base):
    """A submitted form instance (a piece of formal traffic). Values live in
    field_values as JSON; the columns below are promoted because they are
    filtered, sorted, or reported on. Disposition is NOT stored — it is derived
    from traffic_log_entries. See TRAFFIC-HANDLING-DESIGN.md D2 and D7."""
    __tablename__ = "forms"

    id = Column(Integer, primary_key=True, index=True)
    definition_id = Column(Integer, ForeignKey("form_definitions.id"), nullable=False)
    form_type = Column(String(32), nullable=False, index=True)     # denormalized for cheap filtering
    definition_version = Column(String(16), nullable=False)        # version in force at submit time

    # Association — nullable so a form can be filed outside any net
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    # All field values, keyed by FormDefinitionField.name. Includes "text_raw"
    # (what the operator typed, pre-normalization) for radiograms.
    field_values = Column(Text, nullable=False, default='{}')

    # ---- Promoted columns (see D2) ----
    subject = Column(String(255))                  # one-line list label, computed at write
    addressee_display = Column(String(255))        # "JIM KUTSCH KY2D" / "PORTLAND ME"
    message_number = Column(String(16), index=True)
    precedence = Column(String(16), index=True)    # "R"|"W"|"P"|"E"|"C" for radiogram; ICS-213 word otherwise
    handling = Column(String(32))                  # HX codes, e.g. "HXD" or "HXB48"
    station_of_origin = Column(String(20), index=True)
    check_count = Column(Integer, nullable=True)   # computed by count_nts_check, authoritative
    check_stated = Column(Integer, nullable=True)  # what an imported text claimed; null when we originated
    normalized_text = Column(Text)                 # post-normalize_nts_text body, authoritative for export

    # None = real traffic. See TrafficTestCategory for DRILL vs DEMO semantics.
    test_category = Column(Enum(TrafficTestCategory), nullable=True, index=True)

    # ---- Derived-and-cached (single writer: app/traffic/log.py::append_entry) ----
    held_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"),
                             nullable=True, index=True)
    held_since = Column(DateTime(timezone=True), nullable=True)
    last_action = Column(Enum(TrafficAction), nullable=True)   # drives disposition without a join

    filed_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    definition = relationship("FormDefinition", back_populates="forms")
    net = relationship("Net", back_populates="forms")
    created_by = relationship("User", foreign_keys=[created_by_id])
    held_by = relationship("User", foreign_keys=[held_by_user_id])
    log_entries = relationship(
        "TrafficLogEntry",
        back_populates="form",
        cascade="all, delete-orphan",
        order_by="TrafficLogEntry.sequence",
    )

    __table_args__ = (
        Index('ix_forms_inbox', 'held_by_user_id', 'held_since'),
        Index('ix_forms_net_filed', 'net_id', 'filed_at'),
    )


class TrafficLogEntry(Base):
    """One hop in a form's chain of custody. Append-only; corrections are made by
    appending, not rewriting. Disposition is derived from the newest non-SERVICED
    entry. See TRAFFIC-HANDLING-DESIGN.md D7."""
    __tablename__ = "traffic_log_entries"

    id = Column(Integer, primary_key=True, index=True)
    form_id = Column(Integer, ForeignKey("forms.id", ondelete="CASCADE"),
                     nullable=False, index=True)
    sequence = Column(Integer, nullable=False)          # 1-based position in the chain
    action = Column(Enum(TrafficAction), nullable=False)

    # How it moved. Null for ORIGINATED and for SERVICED annotations.
    method = Column(Enum(RelayMethod), nullable=True)
    method_note = Column(String(255), nullable=True)    # required when method == OTHER
    path_name = Column(String(200), nullable=True)      # free text: "Pine Tree Net", "NTSD MPG"

    # Who it went to. Free text is the common case; the FK is set only when the
    # receiving operator is a known account on this instance, and is what moves
    # the item into their inbox.
    handed_to = Column(String(200), nullable=True)
    handed_to_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"),
                               nullable=True, index=True)

    # Who actually performed this hop (took the message). Free text, distinct
    # from reported_by_user_id below: the common case is the entering operator
    # logging their own action, but e.g. an NCS often logs a hop a relay
    # station reported verbally over the net -- handled_by records that
    # station, while reported_by_user_id still records the NCS as whoever
    # entered it. Purely descriptive; does not feed held_by_user_id.
    handled_by = Column(String(200), nullable=True)

    # Who asserted this entry (i.e. who is logged into ECTLogger entering it).
    # Always the current user server-side, never client-supplied -- this is an
    # audit column, not a claim about who did the work (see handled_by above).
    reported_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"),
                                 nullable=True, index=True)
    # The net this hop happened on, when it was an ECTLogger-logged net.
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="SET NULL"), nullable=True, index=True)

    note = Column(Text, nullable=True)                  # free-form operator note
    occurred_at = Column(DateTime(timezone=True), nullable=False)   # when it happened (operator-editable)
    created_at = Column(DateTime(timezone=True), server_default=func.now())  # when it was recorded

    form = relationship("Form", back_populates="log_entries")
    handed_to_user = relationship("User", foreign_keys=[handed_to_user_id])
    reported_by = relationship("User", foreign_keys=[reported_by_user_id])
    net = relationship("Net")

    __table_args__ = (
        UniqueConstraint('form_id', 'sequence', name='uq_traffic_log_form_sequence'),
    )


class TrafficReminderLog(Base):
    """Dedup log for the traffic reminder ladder (D4).

    Modeled directly on WhatsNewSendLog's cross-process atomic-insert lock:
    the UniqueConstraint(form_id, user_id, stage) is what prevents two
    processes/ticks from sending the same reminder stage to the same holder
    twice. Whichever process INSERTs first wins; the second gets an
    IntegrityError and skips the send. See
    docs/concepts/TRAFFIC-HANDLING-DESIGN.md D4 and
    app/traffic_reminder_service.py.
    """
    __tablename__ = "traffic_reminder_logs"

    id = Column(Integer, primary_key=True, index=True)
    form_id = Column(Integer, ForeignKey("forms.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    stage = Column(Integer, nullable=False)   # 1-based ladder stage (or HXB override stage)
    sent_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    form = relationship("Form")
    user = relationship("User")

    __table_args__ = (
        UniqueConstraint('form_id', 'user_id', 'stage', name='uq_traffic_reminder_log_form_user_stage'),
    )


class CustomField(Base):
    __tablename__ = "custom_fields"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    field_type = Column(String(50), nullable=False)  # text, number, textarea, select
    options = Column(Text)  # JSON string for select options
    created_by_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    created_by = relationship("User")
    values = relationship("CustomFieldValue", back_populates="field", cascade="all, delete-orphan")


class CustomFieldValue(Base):
    __tablename__ = "custom_field_values"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"))
    check_in_id = Column(Integer, ForeignKey("check_ins.id", ondelete="CASCADE"), nullable=True)
    field_id = Column(Integer, ForeignKey("custom_fields.id"))
    value = Column(Text)
    is_required = Column(Boolean, default=False)

    # Relationships
    net = relationship("Net", back_populates="custom_field_values")
    check_in = relationship("CheckIn", back_populates="custom_values")
    field = relationship("CustomField", back_populates="values")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"))
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)  # Null for system messages
    message = Column(Text, nullable=False)
    is_system = Column(Boolean, default=False)  # True for activity messages (check-in, check-out, etc.)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    # Overwrite-only edit: the text is replaced in place and this stamps when.
    # No version history table on purpose -- a net log wants the corrected
    # wording, not an audit trail of typos.
    edited_at = Column(DateTime(timezone=True), nullable=True)
    # JSON list of user ids this message @mentions, resolved against the net's
    # checked-in roster when the message is sent or edited. Same JSON-as-Text
    # pattern as CheckIn.custom_fields.
    mentioned_user_ids = Column(Text, nullable=True)
    # Signal-style quote reply (one level, no threads). SET NULL so deleting
    # the quoted message leaves the reply readable instead of cascading it
    # away, though SQLite does not enforce this without PRAGMA foreign_keys,
    # so the serializers treat a missing parent as "no quote block".
    reply_to_message_id = Column(Integer, ForeignKey("chat_messages.id", ondelete="SET NULL"), nullable=True)

    # Relationships
    net = relationship("Net", back_populates="chat_messages")
    user = relationship("User", back_populates="chat_messages")
    reply_to = relationship("ChatMessage", remote_side=[id], foreign_keys=[reply_to_message_id])
    reactions = relationship("ChatReaction", back_populates="message", cascade="all, delete-orphan")
    images = relationship("ChatImage", back_populates="message", cascade="all, delete-orphan")


class ChatReaction(Base):
    __tablename__ = "chat_reactions"

    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    emoji = Column(String(10), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('message_id', 'user_id', 'emoji', name='uq_chat_reaction'),
    )

    message = relationship("ChatMessage", back_populates="reactions")
    user = relationship("User")


class ChatImage(Base):
    __tablename__ = "chat_images"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False)
    # Null once the account is deleted: the photo is part of the net's record.
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    message_id = Column(Integer, ForeignKey("chat_messages.id", ondelete="SET NULL"), nullable=True)
    image_path = Column(String(500), nullable=False)
    thumb_path = Column(String(500), nullable=False)
    mime_type = Column(String(50), nullable=False)
    width = Column(Integer, nullable=False)
    height = Column(Integer, nullable=False)
    size_bytes = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    message = relationship("ChatMessage", back_populates="images")
    user = relationship("User")
    net = relationship("Net")


class ChatMute(Base):
    """A viewer's personal chat mute of another station, scoped to one net.
    Hides the muted station's messages from the muter's own view only -- no
    other viewer, and not the exported net log, is affected. See ChatNetMute
    below for the net-wide, staff-applied counterpart."""
    __tablename__ = "chat_mutes"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False)
    muter_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    muted_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('net_id', 'muter_user_id', 'muted_user_id', name='uq_chat_mute'),
        Index('ix_chat_mutes_muter_user_id', 'muter_user_id'),
        Index('ix_chat_mutes_net_id', 'net_id'),
    )

    net = relationship("Net")
    muter = relationship("User", foreign_keys=[muter_user_id])
    muted = relationship("User", foreign_keys=[muted_user_id])


class NetBlock(Base):
    """A station net control removed from one net and barred from checking
    itself back in (routers/net_blocks.py). Matched by callsign, and by
    account when the station has one, so a blocked operator can't return
    under another of their callsigns. Net control can still check the
    station in by hand. Scoped to one net: the schedule's next net starts
    clean, like ChatNetMute, which blocking also applies."""
    __tablename__ = "net_blocks"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False, index=True)
    callsign = Column(String(20), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    blocked_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('net_id', 'callsign', name='uq_net_block'),
    )

    blocked_by = relationship("User", foreign_keys=[blocked_by_user_id])


class ChatNetMute(Base):
    """A net-wide chat mute applied by NCS/Logger staff, scoped to one net.
    Unlike ChatMute this is a single row per (net, muted user) rather than
    per-viewer -- it's a moderation action, not a personal preference, so any
    active NCS/Logger can see it and lift it, not just whoever applied it.
    Hides the muted station's messages live for every viewer (staff and
    non-staff alike), same as ChatMute; never touches the stored messages
    table, so the net's chat log/export is unaffected. Does not persist past
    this net -- a recurring template's next occurrence starts clean."""
    __tablename__ = "chat_net_mutes"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False)
    muted_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    applied_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('net_id', 'muted_user_id', name='uq_chat_net_mute'),
        Index('ix_chat_net_mutes_net_id', 'net_id'),
    )

    net = relationship("Net")
    muted = relationship("User", foreign_keys=[muted_user_id])
    applied_by = relationship("User", foreign_keys=[applied_by_user_id])


class FieldDefinition(Base):
    """Admin-defined check-in fields that can be enabled per-net"""
    __tablename__ = "field_definitions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)  # Internal name (e.g., "skywarn_number")
    label = Column(String(100), nullable=False)  # Display label (e.g., "Spotter #")
    field_type = Column(String(20), default='text')  # text, textarea, number, select
    options = Column(Text)  # JSON array for select options
    placeholder = Column(String(200))  # Placeholder text for input
    default_enabled = Column(Boolean, default=False)  # Enabled by default for new nets
    default_required = Column(Boolean, default=False)  # Required by default for new nets
    # On by default: rejects a submitted value that looks like a URL or email
    # address for this field (routers/check_ins.py's create/update guard).
    # Meant for freeform fields (Location, Notes, ...) that were never meant
    # to carry a link -- an admin can turn this off for a field deliberately
    # meant to hold one. See app/utils.py::looks_like_email_or_url.
    spam_guard_enabled = Column(Boolean, nullable=False, default=True)
    is_builtin = Column(Boolean, default=False)  # True for system fields (name, location, etc.)
    is_archived = Column(Boolean, default=False)  # Archived fields are hidden but data preserved
    sort_order = Column(Integer, default=100)  # Display order
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class TemplateStaff(Base):
    """NCS staff who can run nets from a template (separate from rotation).

    A row names either an account (user_id) or, for an operator who has not
    signed up yet, a callsign alone (user_id NULL, callsign set). A
    callsign-only row grants nothing: every permission check compares
    user_id to the signed-in account, and NULL never matches. It becomes an
    ordinary row when that callsign's operator signs up (see
    services/callsign_people.py::claim_callsign_placeholders).
    """
    __tablename__ = "template_staff"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    callsign = Column(String(50), nullable=True)  # Set only while user_id is NULL
    is_active = Column(Boolean, default=True)  # Can be temporarily disabled
    is_co_manager = Column(Boolean, default=False)  # Elevated role within staff
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    template = relationship("NetTemplate", back_populates="staff")
    user = relationship("User")

    # Unique constraint - each user can only be staff once per template
    __table_args__ = (
        UniqueConstraint('template_id', 'user_id', name='uq_template_staff_template_user'),
    )


class NCSRotationMember(Base):
    """Members in an NCS rotation for a net template.

    Names an account or, like TemplateStaff, a callsign with no account yet.
    """
    __tablename__ = "ncs_rotation_members"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    callsign = Column(String(50), nullable=True)  # Set only while user_id is NULL
    position = Column(Integer, nullable=False)  # Order in rotation (1, 2, 3, etc.)
    is_active = Column(Boolean, default=True)  # Can be temporarily disabled
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    template = relationship("NetTemplate", back_populates="rotation_members")
    user = relationship("User")


class NCSPreviousRotationMember(Base):
    """The order a schedule's rotation ran in before the current one: its active
    operators only. Used for dates before NetTemplate.rotation_start_date.
    Written by routers/ncs_schedule.py::begin_rotation_edit."""
    __tablename__ = "ncs_previous_rotation_members"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    callsign = Column(String(50), nullable=True)  # Set only while user_id is NULL
    position = Column(Integer, nullable=False)

    user = relationship("User", lazy="selectin")

    # compute_ncs_schedule reads this off either kind of member.
    is_active = True


class NCSScheduleOverride(Base):
    """Override/swap for a specific date in the NCS rotation"""
    __tablename__ = "ncs_schedule_overrides"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=False)
    scheduled_date = Column(DateTime(timezone=True), nullable=False)  # The date being overridden
    original_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)  # Who was originally scheduled
    replacement_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)  # Who is taking over (NULL with no replacement_callsign = cancelled)
    # The same two people when they have no account yet (callsign only).
    original_callsign = Column(String(50), nullable=True)
    replacement_callsign = Column(String(50), nullable=True)
    reason = Column(String(500))  # Optional reason for the swap
    # True: the replacement is an extra turn, so the operator they replaced
    # takes the next date and everyone after moves down one (W1BKW,
    # 2027-01-01). False: this date only.
    shifts_rotation = Column(Boolean, nullable=False, default=False, server_default="0")
    # Set on both swaps of a one-for-one trade: the other one's scheduled_date.
    # Undoing either undoes both.
    trade_date = Column(DateTime(timezone=True), nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    template = relationship("NetTemplate", back_populates="schedule_overrides")
    original_user = relationship("User", foreign_keys=[original_user_id])
    replacement_user = relationship("User", foreign_keys=[replacement_user_id])
    created_by = relationship("User", foreign_keys=[created_by_id])


class ScheduleSkipDate(Base):
    """A date a recurring schedule does not meet, as a rule (migration 108).

    rule is one of services/skip_dates.py::SKIP_RULES:
      date            on_date, once
      yearly          month/day every year (Feb 29 lands only in leap years)
      nth_weekday     the nth (1-5, or -1 for last) weekday of month every year
      weekday_before  weekday on or before month/day every year
    weekday is Python's: 0 = Monday ... 6 = Sunday.
    """
    __tablename__ = "schedule_skip_dates"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=False, index=True)
    label = Column(String(100), nullable=False)
    rule = Column(String(20), nullable=False)
    on_date = Column(Date, nullable=True)
    month = Column(Integer, nullable=True)
    day = Column(Integer, nullable=True)
    weekday = Column(Integer, nullable=True)
    nth = Column(Integer, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    template = relationship("NetTemplate", back_populates="skip_dates")


class NetCallsignRole(Base):
    """An NCS, Logger or Relay credit on a net for a station with no account.

    Kept out of net_roles on purpose. Some 160 lines of code read NetRole to
    decide who may do what, and the frontend matches a role to a check-in by
    user_id, where a guest row's NULL would equal a NULL role's. A separate
    table means no existing permission check or role lookup can ever see one
    of these: they only credit the station (the report, ICS-309, net cards)
    and show its badge. When the callsign's operator signs up, the row becomes
    a real NetRole (services/callsign_people.py).
    """
    __tablename__ = "net_callsign_roles"

    id = Column(Integer, primary_key=True, index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False, index=True)
    callsign = Column(String(50), nullable=False)
    role = Column(String(50), nullable=False)  # NCS, LOGGER, RELAY
    assigned_at = Column(DateTime(timezone=True), server_default=func.now())
    # Same meaning as NetRole.auto_assigned: stamped from the rotation at
    # auto-create time, so a roster edit may replace it.
    auto_assigned = Column(Boolean, default=False, nullable=False)
    assigned_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    net = relationship("Net")

    __table_args__ = (
        UniqueConstraint('net_id', 'callsign', 'role', name='uq_net_callsign_role'),
    )


class CallsignClaim(Base):
    """An account and one schedule's callsign-only entries for its callsign.

    Per schedule, because a claim is only trusted per schedule: an account
    takes the entries over by itself only when it signed in with the address
    that schedule's manager invited the callsign at (TeamInvite). Otherwise
    the claim is "held" (rows empty) until a manager of that schedule links
    it, and the held row is what keeps the manager from being emailed about
    it again on every profile save.

    A "linked" claim records every row it converted so it can be undone
    exactly: an admin who finds someone signed up with a callsign that is not
    theirs reverts it (banning reverts all of them). `rows` is a JSON list of
    {"table", "id", "action"} where action is "linked" (user_id set on the
    row) or "merged" (the account already had an equivalent row, so the
    callsign-only one was deleted; "data" then holds what to recreate).
    See services/callsign_people.py.
    """
    __tablename__ = "callsign_claims"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    callsign = Column(String(50), nullable=False, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=True, index=True)
    # "linked" (entries converted) or "held" (waiting for a manager).
    status = Column(String(20), nullable=False, default="linked")
    rows = Column(Text, nullable=False, default='[]')
    # True when the account signed in with the address this schedule invited.
    via_invite = Column(Boolean, nullable=False, default=False)
    # The manager or admin who linked a held claim by hand, if one did.
    linked_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    claimed_at = Column(DateTime(timezone=True), server_default=func.now())
    reverted_at = Column(DateTime(timezone=True), nullable=True)
    reverted_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    user = relationship("User", foreign_keys=[user_id])
    reverted_by = relationship("User", foreign_keys=[reverted_by_id])


class TeamInvite(Base):
    """One sign-up invite a schedule manager sent for a callsign-only entry.

    The send log, and the only proof a claim is the invited operator: an
    account signed in with `email` takes over `callsign`'s entries on
    `template_id` by itself, and only there (the latest invite for that
    schedule and callsign wins). Every send is a row, so a re-send counts
    toward the inviter's and the recipient's daily limits. An invite is used
    up (`used_at`) once that schedule's entries for the callsign are linked
    to an account, so it can't vouch for a later account at the same address
    (say, after an admin deletes the first one).
    """
    __tablename__ = "team_invites"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=False, index=True)
    callsign = Column(String(50), nullable=False, index=True)
    email = Column(String(255), nullable=False, index=True)
    invited_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    sent_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    used_at = Column(DateTime(timezone=True), nullable=True)


class NCSReminderLog(Base):
    """Track sent NCS reminders to prevent duplicates"""
    __tablename__ = "ncs_reminder_logs"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("net_templates.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    scheduled_date = Column(DateTime(timezone=True), nullable=False)
    reminder_type = Column(String(20), nullable=False)  # '24_hour' or '1_hour'
    sent_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    template = relationship("NetTemplate")
    user = relationship("User")


class WhatsNewSendLog(Base):
    """Track sent What's New digest emails for cross-process deduplication.

    The UNIQUE constraint on (user_id, sent_date) is the atomic lock that
    prevents two uvicorn processes from sending the same day's digest to
    the same user.  Whichever process INSERTs first wins; the second gets
    an IntegrityError and skips the send.
    """
    __tablename__ = "whats_new_send_log"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    sent_date = Column(String(10), nullable=False)   # ISO date, e.g. "2026-05-09"
    sent_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('user_id', 'sent_date', name='uq_whats_new_send_log_user_date'),
    )

    user = relationship("User")


class Contact(Base):
    """Known station contacts built from check-in history.
    
    Auto-populated when a callsign checks in for the first time.
    Admin can edit to fix names, add emails, and send invites.
    When a contact creates an account, their user_id links here.
    """
    __tablename__ = "contacts"

    id = Column(Integer, primary_key=True, index=True)
    callsign = Column(String(50), unique=True, index=True, nullable=False)  # Primary identifier
    name = Column(String(255))  # Operator name (may be corrected by admin)
    location = Column(String(255))  # Home QTH / default location
    email = Column(String(255))  # For sending invites
    skywarn_number = Column(String(50))
    notes = Column(Text)  # Admin notes about this contact
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)  # Linked user account
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    user = relationship("User", foreign_keys=[user_id])


class AuditEvent(Base):
    """The activity log: one row per security- or moderation-relevant action,
    readable by admins only (Admin > Activity, routers/audit.py). Written by
    app/audit.py::record_event in the same transaction as the change it
    describes, so a rolled-back change leaves no event and the reverse.

    Every reference is copied as a label as well as an id, because the thing
    acted on is often gone (a deleted net, a deleted account) and SQLite
    reuses the highest id after a delete. Deleting an account clears its ids
    here and keeps the labels (routers/users.py::delete_user), so a new
    account given the same id never inherits this history.

    ip and user_agent are personal data under GDPR and are blanked after
    AUDIT_IP_RETENTION_DAYS; the row itself is pruned after
    AUDIT_RETENTION_DAYS (app/audit.py). Replaced admin_audit_log
    (migration 088 copied its rows in)."""
    __tablename__ = "audit_events"

    id = Column(Integer, primary_key=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    action = Column(String(64), nullable=False, index=True)  # e.g. "net.deleted", see app/audit.py
    # Who did it. Null actor_user_id with a label: a failed sign-in, or a
    # deleted account. Null both: the system (a scheduled job).
    actor_user_id = Column(Integer, nullable=True, index=True)
    actor_label = Column(String(255), nullable=True)
    ip = Column(String(64), nullable=True, index=True)
    user_agent = Column(String(255), nullable=True)
    # Where the address was at the time, from the local GeoIP file
    # (app/geoip.py): "City, Region, CC". Cleared along with ip.
    location = Column(String(120), nullable=True)
    # What it was done to.
    target_type = Column(String(32), nullable=True)  # user, net, schedule, check_in, chat_message, ...
    target_id = Column(Integer, nullable=True)
    target_label = Column(String(255), nullable=True)
    # The person it was about, when that isn't the actor (an admin banning
    # someone, NCS deleting a station's check-in). "Show activity" for a user
    # matches actor_user_id or subject_user_id.
    subject_user_id = Column(Integer, nullable=True, index=True)
    net_id = Column(Integer, nullable=True, index=True)
    template_id = Column(Integer, nullable=True, index=True)
    details = Column(Text, nullable=True)  # JSON: {"changes": {field: [old, new]}, ...}


class AppSettings(Base):
    """Global application settings - singleton table with one row"""
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, default=1)
    # Default field configuration for new nets
    default_field_config = Column(Text, default='{"name": {"enabled": true, "required": false, "label": "Name"}, "location": {"enabled": true, "required": false, "label": "Location"}, "skywarn_number": {"enabled": false, "required": false, "label": "Spotter #"}, "weather_observation": {"enabled": false, "required": false, "label": "Weather"}, "power_source": {"enabled": false, "required": false, "label": "Power Src"}, "power": {"enabled": false, "required": false, "label": "Power"}, "feedback": {"enabled": false, "required": false, "label": "Feedback"}, "notes": {"enabled": false, "required": false, "label": "Notes"}}')
    # Field labels (for display across the app)
    field_labels = Column(Text, default='{"name": "Name", "location": "Location", "skywarn_number": "Spotter #", "weather_observation": "Weather", "power_source": "Power Src", "power": "Power", "feedback": "Feedback", "notes": "Notes"}')
    
    # Schedule creation limits (anti-abuse)
    schedule_min_account_age_days = Column(Integer, default=7)  # Minimum days since account creation
    schedule_min_net_participations = Column(Integer, default=1)  # Minimum net check-ins
    schedule_max_per_day = Column(Integer, default=5)  # Maximum schedules per day

    # Session / authentication settings
    session_lifetime_days = Column(Integer, default=90)  # JWT lifetime in days
    session_rolling_renewal = Column(Boolean, default=True)  # Auto-refresh when < 7 days remain

    # Theming
    default_theme = Column(String(32), default='ectlogger-blue', nullable=False)  # System-wide default theme key for users with no personal preference

    # Branding
    default_color_mode = Column(String(5), default='light', nullable=False)  # 'light' or 'dark' - only affects a browser's very first visit
    custom_theme_json = Column(Text, nullable=True)  # Admin-defined instance theme: {name, light: {...}, dark: {...}}
    custom_logo_url = Column(String(255), nullable=True)  # Uploaded logo path, replaces the built-in SVG mark when set

    # Maintenance banner (in-app, DB-backed)
    maintenance_banner_enabled = Column(Boolean, default=False, nullable=False)
    maintenance_banner_message = Column(Text, nullable=True)
    maintenance_banner_dismissible = Column(Boolean, default=True, nullable=False)
    # When set, banner is only active within this window (null = always active when enabled)
    maintenance_banner_scheduled_start = Column(DateTime(timezone=True), nullable=True)
    maintenance_banner_scheduled_end = Column(DateTime(timezone=True), nullable=True)

    # Assisted Traffic Handling
    traffic_reminder_enabled = Column(Boolean, default=True, nullable=False)  # Master switch for the precedence-scaled reminder ladder (D4)

    # Avatars. When false, no Gravatar URL is ever handed to a client, so no
    # browser contacts gravatar.com -- for self-hosted instances on isolated
    # or privacy-restricted networks (EOC, hospital, agency). Uploaded profile
    # photos are unaffected; only the third-party lookup is disabled.
    gravatar_enabled = Column(Boolean, default=True)

    # Fill in the name and town of a station ECTLogger doesn't know from
    # HamDB.org (services/hamdb.py). Off until an admin turns it on, because
    # it sends callsigns to an outside service.
    hamdb_lookup_enabled = Column(Boolean, default=False, server_default="0", nullable=False)

    # Security alerts (app/security_alerts.py). Failed sign-ins email the
    # account's owner and every admin; a wrong two-factor code alerts on
    # the first one, since it means the password was right. Being muted by
    # this many different people emails admins only.
    signin_alert_enabled = Column(Boolean, default=True)
    signin_alert_threshold = Column(Integer, default=5)
    signin_alert_window_minutes = Column(Integer, default=15)
    mute_alert_enabled = Column(Boolean, default=True)
    mute_alert_threshold = Column(Integer, default=3)
    mute_alert_window_days = Column(Integer, default=30)

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


# ========== BACKUPS ==========
# See app/backup/ and docs/DEVELOPMENT.md "Backups". Kept out of AppSettings
# because these rows hold key material and credentials, which must never ride
# along on the general GET /settings response.

class BackupSettings(Base):
    """Backup schedule, retention and key - singleton table with one row (id=1)."""
    __tablename__ = "backup_settings"

    id = Column(Integer, primary_key=True, default=1)
    enabled = Column(Boolean, nullable=False, default=False)
    enabled_at = Column(DateTime(timezone=True), nullable=True)  # last switched on; the overdue clock starts here
    # 'daily' runs once a day at daily_time in schedule_timezone;
    # 'interval' runs every interval_hours after the last successful backup.
    schedule_mode = Column(String(16), nullable=False, default="daily")
    daily_time = Column(String(5), nullable=False, default="03:00")  # HH:MM
    schedule_timezone = Column(String(64), nullable=False, default="UTC")  # IANA name
    interval_hours = Column(Integer, nullable=False, default=24)
    # Local retention (newest per day / ISO week / month -- see backup/retention.py)
    keep_daily = Column(Integer, nullable=False, default=7)
    keep_weekly = Column(Integer, nullable=False, default=4)
    keep_monthly = Column(Integer, nullable=False, default=6)
    notify_on_failure = Column(Boolean, nullable=False, default=True)
    # Encryption key (backup/keys.py). The passphrase itself is never stored:
    # only the age public key, and the private key wrapped by the passphrase.
    key_recipient = Column(String(100), nullable=True)
    key_wrapped_identity = Column(Text, nullable=True)  # base64 of the age passphrase file
    key_fingerprint = Column(String(16), nullable=True)
    key_created_at = Column(DateTime(timezone=True), nullable=True)
    # Heartbeat from whatever runs run-if-due, so the admin panel can tell
    # "no backup is due" apart from "nothing is checking".
    last_scheduler_check_at = Column(DateTime(timezone=True), nullable=True)
    # Set when the "no successful backup lately" email goes out, cleared by the
    # next success, so that alert is sent once rather than on every check.
    overdue_alert_sent_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class BackupTarget(Base):
    """An off-site destination every backup is copied to."""
    __tablename__ = "backup_targets"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    kind = Column(String(16), nullable=False)  # 'sftp' | 's3'
    enabled = Column(Boolean, nullable=False, default=True)
    # Non-secret connection details as JSON: sftp {host, port, username, path},
    # s3 {endpoint_url, region, bucket, prefix, access_key_id}.
    config_json = Column(Text, nullable=False, default="{}")
    # SFTP private key or S3 secret key, Fernet-encrypted (backup/targets.py).
    secret_encrypted = Column(Text, nullable=True)
    # SFTP only: the server host key an admin confirmed, "type base64".
    trusted_host_key = Column(Text, nullable=True)
    # Delete old backups on this target by the same retention rule as local.
    # Off by default: a drop point that sweeps uploads away should be pruned
    # by its own server, and a server that can delete off-site copies is
    # exactly what an attacker on this one would want.
    prune_enabled = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class BackupRun(Base):
    """One backup attempt, scheduled or manual, and how each target fared."""
    __tablename__ = "backup_runs"

    id = Column(Integer, primary_key=True, index=True)
    trigger = Column(String(16), nullable=False)  # 'scheduled' | 'manual'
    triggered_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # 'running' | 'success' | 'partial' (built, but a target failed) | 'failed'
    status = Column(String(16), nullable=False, default="running", index=True)
    started_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    filename = Column(String(100), nullable=True)
    size_bytes = Column(BigInteger, nullable=True)
    sha256 = Column(String(64), nullable=True)
    key_fingerprint = Column(String(16), nullable=True)
    # JSON list: [{target_id, name, ok, message}]
    target_results = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    # Filled in by "Verify": when it was last decrypted and checked, and the result.
    verified_at = Column(DateTime(timezone=True), nullable=True)
    verify_ok = Column(Boolean, nullable=True)
    verify_detail = Column(Text, nullable=True)

    triggered_by = relationship("User", foreign_keys=[triggered_by_id])


class UserEmail(Base):
    """A backup sign-in address for an account (migration 092). The primary
    address stays on User.email and is where everything is sent; a backup
    only signs in and gets security notices, so losing the primary mailbox
    doesn't lock anyone out. Rows exist only once confirmed (the pending
    state is the emailed link itself), or after an admin merge.

    One address belongs to one account across both User.email and this
    table: services/account_email.py::email_owner is the check, since no
    database constraint spans two tables. Find an account by address with
    services/account_email.py::find_user_by_email, never User.email alone.
    """
    __tablename__ = "user_emails"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    email = Column(String(255), nullable=False, unique=True, index=True)  # normalized (app.utils.normalize_email)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TrainingSession(Base):
    """A scheduled training session an admin posted (routers/training.py,
    migration 095), listed in the top bar's Help > Training dialog until it is
    over. Times are naive UTC like every other stored instant (see
    DEVELOPMENT.md "Date & Time Handling"); the browser converts them. The
    online link is withheld from signed-out visitors by the router. Account
    merge picks created_by_id up by its foreign key."""
    __tablename__ = "training_sessions"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    starts_at = Column(DateTime, nullable=False)
    ends_at = Column(DateTime, nullable=True)
    location = Column(String(300), nullable=True)
    online_url = Column(String(500), nullable=True)
    details = Column(Text, nullable=True)  # Markdown
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class TrainingBannerDismissal(Base):
    """A signed-in user closed the training banner for one session
    (components/TrainingBanner.tsx, routers/training.py, migration 096). Saved
    per account so a dismissed announcement stays gone on every device (Brad,
    2026-10-30: "I don't want to hound my users"). A row is only useful until
    its session is over, so the router deletes it then, and with its session.
    Account merge picks it up by its foreign key and drops a duplicate via the
    unique constraint."""
    __tablename__ = "training_banner_dismissals"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = Column(Integer, ForeignKey("training_sessions.id", ondelete="CASCADE"), nullable=False)
    dismissed_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('user_id', 'session_id', name='uq_training_banner_dismissal'),
    )


class AdminSession(Base):
    """Admin mode for one browser session (migration 103). An admin acts as a
    regular user until they enter a two-factor code (POST /auth/admin-mode),
    which opens a row here keyed by the token's `sid` claim, so opening it on
    one device never opens it on another. It is open while `closed_at` is null
    and `last_used_at` is within ADMIN_MODE_IDLE_MINUTES (app/admin_mode.py);
    any request the admin makes themselves moves `last_used_at` on, background
    polls do not. Lock admin sets `closed_at`. See
    docs/concepts/SIGN-IN-PROVIDERS-AND-ADMIN-MODE.md."""
    __tablename__ = "admin_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    sid = Column(String(64), nullable=False, index=True)
    opened_at = Column(DateTime(timezone=True), nullable=False)
    last_used_at = Column(DateTime(timezone=True), nullable=False)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    ip = Column(String(64), nullable=True)
    user_agent = Column(String(255), nullable=True)


class SignInProvider(Base):
    """A Google, Microsoft or other OpenID Connect sign-in an admin set up in
    Admin > Security (migration 104). Read from the database on each sign-in,
    so a change applies at once. The redirect address the provider sends
    people back to is /api/auth/providers/<slug>/callback, keyed by slug so it
    can be registered in the provider's console first. The client secret is
    stored encrypted (services/sign_in_providers.py) and never sent back to
    the app. See docs/concepts/SIGN-IN-PROVIDERS-AND-ADMIN-MODE.md."""
    __tablename__ = "sign_in_providers"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(40), nullable=False, unique=True, index=True)
    kind = Column(String(20), nullable=False)  # "google", "microsoft" or "oidc"
    label = Column(String(60), nullable=False)
    enabled = Column(Boolean, nullable=False, default=False)
    client_id = Column(String(255), nullable=False)
    client_secret_encrypted = Column(Text, nullable=True)
    # Other (OIDC) only: the issuer, whose discovery document is at
    # <issuer>/.well-known/openid-configuration.
    issuer_url = Column(String(255), nullable=True)
    # Microsoft only: null for any Microsoft account (the "common" endpoint),
    # or one organization's tenant ID.
    microsoft_tenant = Column(String(64), nullable=True)
    # JSON list of email domains a first sign-in may create an account for;
    # null or empty allows any.
    allowed_domains = Column(Text, nullable=True)
    allow_signup = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    @property
    def allowed_domain_list(self) -> list:
        try:
            value = json.loads(self.allowed_domains) if self.allowed_domains else []
        except (TypeError, ValueError):
            return []
        return [d for d in value if isinstance(d, str) and d]


class UserIdentity(Base):
    """One provider account linked to one ECTLogger account (migration 104).
    `subject` is the provider's own permanent id for the person: the ID
    token's `sub`, or for Microsoft its tenant and object ids (`tid:oid`),
    never an email address. Kept apart from User.oauth_provider/oauth_id,
    which hold the magic-link address."""
    __tablename__ = "user_identities"
    __table_args__ = (UniqueConstraint("provider_id", "subject", name="uq_user_identity_provider_subject"),)

    id = Column(Integer, primary_key=True, index=True)
    provider_id = Column(Integer, ForeignKey("sign_in_providers.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject = Column(String(255), nullable=False)
    email_at_link = Column(String(255), nullable=True)
    linked_at = Column(DateTime(timezone=True), server_default=func.now())
    last_used_at = Column(DateTime(timezone=True), nullable=True)


class ProviderSignInCode(Base):
    """A short-lived, single-use code (migration 104), stored as a hash.

    purpose "signin": the provider callback hands the app this code in the
    address bar, and the app trades it for the usual token at
    POST /auth/providers/exchange, so the token itself never goes in a URL.
    purpose "link": a signed-in user asks to link a provider from Profile, and
    the browser carries this code to the provider's start address, which
    cannot see the user's token."""
    __tablename__ = "provider_sign_in_codes"

    id = Column(Integer, primary_key=True, index=True)
    code_hash = Column(String(64), nullable=False, unique=True, index=True)
    purpose = Column(String(10), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_id = Column(Integer, ForeignKey("sign_in_providers.id", ondelete="CASCADE"), nullable=True)
    login_status = Column(String(30), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)


# =============================================================================
# TEAMS (Team Management module, phase M1)
# =============================================================================
# Design: docs/concepts/TEAM-MANAGEMENT-NOTES.md (sections 5.2, 5.3, 5.7, 5.8,
# 5.20, 5.22, 6.1, 7, 8, and "M0 Exit for M1"). Who may do what is decided in
# app/teams/access.py and nowhere else.
#
# Three rules every table here keeps:
# - Values that look like an enum are plain strings checked against
#   app/teams/constants.py. SQLAlchemy's Enum stores the member *name*, and
#   SQLite compares case-sensitively; that mismatch broke two checks in 2026.
# - Every instant is a UTCDateTime (app/types.py). A day with no time (a
#   course date, an appointment's effective date) is a Date.
# - Every reference to an account has a foreign key to users.id, so the
#   account merge (services/account_merge.py) finds it. Account ids are
#   reused after a delete, so routers/users.py::delete_user unlinks
#   memberships and applications first (app/teams/accounts.py).

from app.types import UTCDateTime  # noqa: E402  (kept beside the tables that use it)
from app.encrypted_types import EncryptedText  # noqa: E402

# The key purpose for the encrypted Teams profile fields. Never change it once data is stored.
TEAM_PROFILE_PURPOSE = "ectlogger-teams-profile-v1"


class Team(Base):
    """A team, and the privacy boundary around everything it holds (5.2).

    kind "section" is a section team (5.22): its leadership are the SEC and
    DECs, and county teams link to it. A link shows the section a share the
    county team controls, never the county team's records.

    discoverable: listed on Teams with an application page. Off by default
    (decision 3, 2026-12-08); neither setting shows the roster.
    """
    __tablename__ = "teams"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    callsign = Column(String(20), nullable=True)  # the team or club's own, shown wherever the team is listed
    description = Column(Text, nullable=True)
    kind = Column(String(20), nullable=False, default="team")  # constants.TEAM_KINDS
    country = Column(String(2), nullable=True)  # ISO 3166-1 alpha-2: "US", "CA"
    region = Column(String(100), nullable=True)  # state or province, as written
    programs = Column(Text, nullable=False, default="[]")  # JSON list of constants.PROGRAMS keys
    discoverable = Column(Boolean, nullable=False, default=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(UTCDateTime, nullable=False)
    updated_at = Column(UTCDateTime, nullable=True)
    archived_at = Column(UTCDateTime, nullable=True)
    # When the daily job removes the team and its records; only on an archived team (teams/deletion.py).
    delete_after = Column(UTCDateTime, nullable=True)
    # The last email about a monthly report not yet submitted (teams/report_reminders.py).
    report_reminded_at = Column(UTCDateTime, nullable=True)
    # A site administrator lets this team's members sign up for texts (services/texting.py).
    texting_enabled = Column(Boolean, nullable=False, default=False, server_default=text("0"))
    # The most deployment texts this team may send in a calendar month (UTC).
    texting_limit = Column(Integer, nullable=False, default=200, server_default=text("200"))
    version = Column(Integer, nullable=False, default=1)  # stale-edit check (6.1)


class TeamUnit(Base):
    """A named part of a team: section, district or county, local group (5.2).
    Level names and depth are a team setting (policy register). The parent
    must be in the same team and may not be the unit or one of its
    descendants; app/teams/units.py checks both, since SQLite can't."""
    __tablename__ = "team_units"

    version = Column(Integer, nullable=False, default=1)

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_id = Column(Integer, ForeignKey("team_units.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(200), nullable=False)
    level = Column(Integer, nullable=False, default=0)  # 0 = top level of the team's level names
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(UTCDateTime, nullable=False)
    archived_at = Column(UTCDateTime, nullable=True)


class TeamMembership(Base):
    """One person on one team's roster: the stable identity the rest hangs
    from (5.3). May exist with no account (a record the lead keeps for
    someone who never signs in); user_id is set when an account links to it.
    A linked account holds at most one membership per team.

    stage: constants.STAGES. Only trainee, active and reserve are teammates
    (see app/teams/access.py); interested and external see no directory, and
    historical keeps history but grants nothing.

    unit_number: the EMA call number. Issued from team_unit_numbers, which
    keeps every number ever issued so none is reused (Brad, 2026-12-08).
    """
    __tablename__ = "team_memberships"
    __table_args__ = (UniqueConstraint("team_id", "user_id", name="uq_team_membership_user"),)

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    stage = Column(String(20), nullable=False, default="interested")
    stage_changed_at = Column(UTCDateTime, nullable=True)
    historical_disposition = Column(String(20), nullable=True)  # constants.DISPOSITIONS, when stage is historical
    historical_on = Column(Date, nullable=True)
    unit_number = Column(Integer, nullable=True)
    joined_on = Column(Date, nullable=True)
    last_confirmed_at = Column(UTCDateTime, nullable=True)  # "Confirm still correct"
    last_confirmed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # When the daily job last emailed this member that their record review is
    # overdue (app/teams/review.py), so it never sends twice in 30 days.
    last_review_reminder_at = Column(UTCDateTime, nullable=True)
    # When staff last asked this member to check their record, and when that
    # email went out (app/teams/update_requests.py).
    update_asked_at = Column(UTCDateTime, nullable=True)
    update_asked_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    update_ask_emailed_at = Column(UTCDateTime, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    updated_at = Column(UTCDateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamMemberProfile(Base):
    """What the team holds about a member (one per membership), apart from
    the account (6.1; decision 1, 2026-12-08).

    Name and callsigns: for a member with an account they come from the
    account, and these columns are ignored. They hold the values only for a
    record with no account.

    email_mode "account": the team email is the account's sign-in address
    and follows it. "own": `email` below. A record with no account is always
    "own". A lead's edit never changes a sign-in address (5.3), and only the
    member chooses "account" (access.may_use_account_email).

    share_with_team / share_with_section: the member's own consent to show
    contact details to teammates, and to linked section leadership (5.22).
    A lead may change either only at the member's request, and
    share_changed_reason records which it was.
    """
    __tablename__ = "team_member_profiles"

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    first_name = Column(String(100), nullable=True)
    last_name = Column(String(100), nullable=True)
    callsign = Column(String(50), nullable=True, index=True)
    gmrs_callsign = Column(String(50), nullable=True)
    email_mode = Column(String(10), nullable=False, default="account")
    email = Column(String(255), nullable=True)
    phone_cell = Column(String(40), nullable=True)
    phone_home = Column(String(40), nullable=True)
    ok_to_text = Column(Boolean, nullable=True)  # None = not answered
    ok_to_call = Column(Boolean, nullable=True)
    address = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)  # encrypted at rest (app/encrypted_types.py)
    town = Column(String(100), nullable=True)
    county = Column(String(100), nullable=True)
    deployment = Column(String(20), nullable=False, default="unknown")  # constants.DEPLOYMENT
    participation = Column(Text, nullable=False, default="[]")  # JSON list of constants.PARTICIPATION
    skills = Column(Text, nullable=True)
    other_memberships = Column(Text, nullable=True)
    license_class = Column(String(40))  # as the member says it: "General", "Amateur Extra"
    winlink_address = Column(String(100))
    packet_address = Column(String(100))  # home BBS address: W1AW@W1AW.#AREA.CT.USA.NOAM
    # Phone systems run by hams (Hams Over IP and others): a list of
    # schemas.HamExtension.
    ham_extensions = Column(JSON(none_as_null=True))
    # Where this member leaves and picks up mail with no internet: a list of
    # schemas.PostOffice in order. None: the team's list (TeamPostOffices).
    post_offices = Column(JSON(none_as_null=True))
    # External attendees (5.19). Their agency title is not a team appointment.
    guest_agency = Column(String(200))
    guest_title = Column(String(200))
    # The step of the member's background check (constants.BACKGROUND_CHECK),
    # each step with its own date; background_check_on is the approved date.
    # Never the form, the date of birth or any result detail: the agency keeps
    # those (app/teams/background_check.py).
    background_check = Column(String(20), nullable=False, default="unknown")
    background_check_on = Column(Date, nullable=True)
    background_check_sent_on = Column(Date, nullable=True)
    background_check_submitted_on = Column(Date, nullable=True)
    # Checked by: one of the team's served agencies (checked on write, since
    # SQLite enforces no foreign key here).
    background_check_agency_id = Column(Integer, ForeignKey("team_served_agencies.id", ondelete="SET NULL"), nullable=True)
    share_with_team = Column(Boolean, nullable=False, default=False)
    share_with_section = Column(Boolean, nullable=False, default=False)
    share_changed_at = Column(UTCDateTime, nullable=True)
    share_changed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    share_changed_reason = Column(String(20), nullable=True)  # "member", "member_request"
    # restricted: roster staff only, never the member or the section. Encrypted at rest.
    staff_note = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamFollowUp(Base):
    """A follow-up staff made by phone, on paper, in person or otherwise to
    check a member's record (5.11: "support recorded phone/paper follow-up").
    method and outcome: constants.FOLLOW_UP_METHODS / FOLLOW_UP_OUTCOMES.
    An outcome of "confirmed" or "updated" also confirmed the record at
    recorded_at (app/teams/review.py::confirm_record). The note is
    restricted (roster staff over the record) and encrypted at rest, like
    the staff note."""
    __tablename__ = "team_follow_ups"

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    method = Column(String(20), nullable=False)
    contacted_on = Column(Date, nullable=False)
    outcome = Column(String(20), nullable=False)
    note = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_at = Column(UTCDateTime, nullable=False)


class TeamUnitNumber(Base):
    """Every EMA unit number a team has issued, so none is given out twice
    (Brad, 2026-12-08). A row is never deleted; membership_id goes null when
    the record it was issued to is removed, and the number stays retired."""
    __tablename__ = "team_unit_numbers"
    __table_args__ = (UniqueConstraint("team_id", "number", name="uq_team_unit_number"),)

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    number = Column(Integer, nullable=False)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True, index=True)
    issued_at = Column(UTCDateTime, nullable=False)
    issued_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TeamUnitAssignment(Base):
    """A member's place in a unit, with dates (5.2). One may be primary.
    A person counts once in team headcounts however many units they serve."""
    __tablename__ = "team_unit_assignments"

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    unit_id = Column(Integer, ForeignKey("team_units.id", ondelete="CASCADE"), nullable=False, index=True)
    is_primary = Column(Boolean, nullable=False, default=False)
    starts_on = Column(Date, nullable=True)
    ends_on = Column(Date, nullable=True)
    created_at = Column(UTCDateTime, nullable=False)


class TeamAppointment(Base):
    """A title someone holds (EC, AEC, DEC...), who made the appointment, and
    when (6.1). ARRL field appointments are made by the Section Manager, not
    in this app: a row records an appointment and confers nothing. Access
    comes only from TeamGrant.

    pending_since: set on a title a roster import added (5.11: "pending
    authorized review"). A pending title is not current for any purpose
    (members.py::_is_current) and only staff see it, until a team
    administrator approves it (it becomes current from that day) or declines
    it (the row is deleted). Null means current, as every hand-added title is."""
    __tablename__ = "team_appointments"

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(60), nullable=False)
    unit_id = Column(Integer, ForeignKey("team_units.id", ondelete="SET NULL"), nullable=True)
    appointed_by = Column(String(200), nullable=True)  # as written: "Section Manager", a name
    starts_on = Column(Date, nullable=True)
    ends_on = Column(Date, nullable=True)
    pending_since = Column(UTCDateTime, nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TeamStationConfig(Base):
    """One way a member can operate: a home station, a vehicle install, a
    portable or deployable setup (TEAM-MANAGEMENT-NOTES.md 5.9 "Personal
    Equipment and Operating Configurations"). Read and edited like skills
    (access.SKILLS): the member and roster staff in scope.

    kind, bands, modes, power_sources: fixed lists in app/teams/stations.py,
    the last three stored as JSON lists. An empty list means "not stated",
    never "none": a search treats it as unknown (5.10).

    status: always "reported" (entered by the member or staff). What has
    been shown to work is per combination (TeamStationCombination), from
    its dated tests (TeamStationTest), never a state of the whole station.

    The items a station uses (one FT-991A used by two stations) are the
    member's equipment list (TeamMemberEquipment) linked through
    TeamStationEquipment; antenna and notes stay free text beside them."""
    __tablename__ = "team_station_configs"

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)
    name = Column(String(60), nullable=False)
    bands = Column(Text, nullable=False, default="[]")
    modes = Column(Text, nullable=False, default="[]")
    max_power_watts = Column(Float, nullable=True)  # None = not stated
    power_sources = Column(Text, nullable=False, default="[]")
    backup_hours = Column(Float, nullable=True)  # hours on backup power; None = not stated
    antenna = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="reported")
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamStationCombination(Base):
    """One pairing that works on a station: a band and a mode, with an
    optional function and, on a Winlink combination, an optional path
    (TEAM-MANAGEMENT-NOTES.md 5.9 "Capabilities are combinations"). The
    station's band and mode lists stay its broad summary; a pairing is
    never inferred from them, so existing stations have none until the
    member adds one.

    A child table rather than a JSON column on the station: a station test
    points at one combination by id, and that id must stay the same while
    the combination is edited. Added, changed and removed only through the
    station edit (routers/teams_stations.py), at the station's version.

    band, mode, function, path: fixed lists in app/teams/stations.py. None
    for function or path means not stated."""
    __tablename__ = "team_station_combinations"

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, ForeignKey("team_station_configs.id", ondelete="CASCADE"), nullable=False, index=True)
    band = Column(String(10), nullable=False)
    mode = Column(String(20), nullable=False)
    function = Column(String(20), nullable=True)
    path = Column(String(20), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)


class TeamStationTest(Base):
    """A dated test of one combination on a station (TEAM-MANAGEMENT-NOTES.md
    5.9 "Demonstrated Station Readiness"). A combination's readiness is
    derived from these (app/teams/stations.py::readiness), never stored.

    result: worked, partial or failed. path: the Winlink path tested, on a
    Winlink combination only. status: reported (the member recorded it) or
    reviewed (staff over the record recorded or reviewed it), as training
    records are reported or checked. setup: the station's bands, modes,
    power, power sources and antenna and the combination itself as they were
    when the test was recorded, as JSON; a later difference means the
    combination needs a retest.

    combination_id is None once its combination is removed: the test stays
    in the station's history, and setup still names what was tested. Read
    and changed through access.may_see_stations and friends."""
    __tablename__ = "team_station_tests"

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, ForeignKey("team_station_configs.id", ondelete="CASCADE"), nullable=False, index=True)
    combination_id = Column(Integer, ForeignKey("team_station_combinations.id", ondelete="SET NULL"),
                            nullable=True, index=True)
    tested_on = Column(Date, nullable=False)
    result = Column(String(10), nullable=False)
    path = Column(String(20), nullable=True)
    endpoint = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(String(10), nullable=False, default="reported")
    setup = Column(Text, nullable=False)
    reviewed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(UTCDateTime, nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamSavedView(Base):
    """A team's saved roster view (roadmap M3-5, TM-04): a name, one built-in
    roster view (`builtin`, the chip id in frontend utils/teams.ts) and,
    optionally, a station search (`search`, a TeamStationSearch as JSON,
    validated by the same schema the search endpoint reads). Team-wide, never
    private. Holds no member data: each run is live and scoped by the runner's
    own access (teams/saved_views.py, access.may_*_view).

    name_key is the casefolded name, unique per team, so two names that differ
    only in case cannot both exist."""
    __tablename__ = "team_saved_views"
    __table_args__ = (UniqueConstraint('team_id', 'name_key', name='uq_team_saved_view_name'),)

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(60), nullable=False)
    name_key = Column(String(180), nullable=False)
    builtin = Column(String(30), nullable=False, default="all")
    search = Column(Text, nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamMemberEquipment(Base):
    """One physical item a member owns and offers: a radio, an antenna, a
    battery (TEAM-MANAGEMENT-NOTES.md 5.9 "Personal Equipment and Operating
    Configurations"). Member-owned always; nothing here changes ownership or
    custody, and it is not the team's own register (TeamAsset).

    category: teams/equipment.py CATEGORIES. make_model: a make and model or
    a short description. serial: optional, encrypted at rest, read by the
    member and roster staff over the record only. status: in_service or
    out_of_service, with an optional out_of_service_reason that goes only
    with the second. confirmed_on: the day the member (or staff for them)
    last saved it as correct.

    Read and changed through access.may_see_member_equipment and
    may_change_member_equipment (the record's SKILLS group, like stations)."""
    __tablename__ = "team_member_equipment"

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(20), nullable=False)
    make_model = Column(String(100), nullable=False)
    serial = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    note = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="in_service")
    out_of_service_reason = Column(String(200), nullable=True)
    confirmed_on = Column(Date, nullable=False)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamStationEquipment(Base):
    """One item a station uses. An item may be used by several stations (the
    same FT-991A in the home station and the go kit), a station may use none.
    "Taken from" and "Used by" lines are derived from these rows on read
    (teams/equipment.py::shared_lines), never stored. Written only through
    the station routes (item_ids) and the equipment removal that unlinks."""
    __tablename__ = "team_station_equipment"
    __table_args__ = (UniqueConstraint("station_id", "equipment_id", name="uq_team_station_equipment"),)

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, ForeignKey("team_station_configs.id", ondelete="CASCADE"), nullable=False, index=True)
    equipment_id = Column(Integer, ForeignKey("team_member_equipment.id", ondelete="CASCADE"), nullable=False, index=True)


class TeamIssuedItem(Base):
    """Something the team issued to a member: an ID badge, a uniform shirt,
    a vest, a helmet, door access, a team kit (TEAM-ROSTER-DATA-POINTS.md
    sections 2 to 4). A custody record, read and changed through
    access.may_see_issued_items / may_manage_issued_items: roster staff over
    the record, and the member on their own record (without the note).

    kind: teams/issued_items.py ISSUED_KINDS. name: required only for
    "other". size: shirt, vest and helmet only. number: a badge or card
    number for ID badge and door access only, never a door code. issued_on:
    None is unknown and is never filled in for anyone. returned_on set means
    the item came back; the row stays.

    number and note are encrypted at rest, like the staff note."""
    __tablename__ = "team_issued_items"

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)
    name = Column(String(60), nullable=True)
    size = Column(String(20), nullable=True)
    number = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    issued_on = Column(Date, nullable=True)
    returned_on = Column(Date, nullable=True)
    note = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamTrainingCourse(Base):
    """An item the team keeps for itself, beside the built-in catalog
    (app/teams/training_catalog.py): a course (a county orientation, a net
    control class) or a task (kind "task": "Set up the EOC radio room",
    signed off by staff; category training_catalog.TASK_CATEGORIES or None,
    and never a renewal). Read by any teammate (the list and its link);
    changed through access.may_manage_training. archived_at hides it from the
    picker; its records stay, so an item is archived, never deleted."""
    __tablename__ = "team_training_courses"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(10), nullable=False, default="course", server_default="course")
    category = Column(String(20), nullable=True)
    name = Column(String(120), nullable=False)
    description = Column(String(300), nullable=True)
    url = Column(String(500), nullable=True)  # http or https only (schemas.py)
    renewal_months = Column(Integer, nullable=True)
    archived_at = Column(UTCDateTime, nullable=True)
    archived_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamTrainingRequirement(Base):
    """One course on the team's adopted training list (app/teams/training.py).

    Names exactly one course: a built-in one by course_key, or the team's own
    by course_id. level: the starting point's level ("Basic", "Members"), or
    None. source_designation: R, E or O as the starting point's source marks
    it, or None; read-only. required: what the team lead ticks.

    One row per (team, course, level). SQLite treats NULLs as distinct in a
    unique constraint, and both course columns and level may be NULL, so the
    rule is checked in app/teams/training.py under the team's write lock."""
    __tablename__ = "team_training_requirements"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    course_key = Column(String(40), nullable=True)
    course_id = Column(Integer, ForeignKey("team_training_courses.id", ondelete="CASCADE"), nullable=True, index=True)
    level = Column(String(40), nullable=True)
    level_order = Column(Integer, nullable=False, default=0)
    sort_order = Column(Integer, nullable=False, default=0)
    source_designation = Column(String(1), nullable=True)
    required = Column(Boolean, nullable=False, default=False)
    # Other items that satisfy this row ("counts as"): a JSON list of
    # {"course_key": ...} or {"course_id": ...}, or None for none. Kept on the
    # row, not in a child table: it is read and written with the row, under
    # the row's version, and nothing looks rows up by an accepted item.
    accepts = Column(Text, nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamTrainingRecord(Base):
    """A course a member completed (TEAM-MANAGEMENT-NOTES.md 5.9). Names one
    course: built-in (course_key) or the team's own (course_id). A member may
    have several records for one course (renewals); the newest completed_on
    counts (app/teams/training.py).

    completed_on None is an unknown date, never filled in for anyone (an
    imported "Yes" is a reported completion with no date). status: reported
    (the member or an import said so) or checked (staff checked it; staff
    add records as checked). certificate_number and note are encrypted at
    rest like the other restricted Teams fields; the note is staff only.
    Read and changed through access.may_see_training_records and friends.

    certificate_*: at most one certificate file (a PDF or a photo, migration
    0017). The bytes are at DATA_DIR/team_certificates/<team_id>/<stored
    name>, a random name, never served as a static file: only the download
    route, after access.may_download_training_certificate, sends them
    (app/teams/library.py). certificate_file_name is the uploaded name,
    cleaned; the stored name never leaves the server. The file is deleted
    with its record, and kept when the member leaves."""
    __tablename__ = "team_training_records"

    # Separate indexes enforce uniqueness on each kind of course reference.
    # A manual record or one detached from a deleted board has a null board.
    __table_args__ = (
        Index("uq_training_session_builtin", "session_board_id", "membership_id", "course_key", unique=True),
        Index("uq_training_session_own", "session_board_id", "membership_id", "course_id", unique=True),
    )

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    course_key = Column(String(40), nullable=True)
    course_id = Column(Integer, ForeignKey("team_training_courses.id", ondelete="CASCADE"), nullable=True, index=True)
    session_board_id = Column(Integer, ForeignKey("team_tag_boards.id", ondelete="SET NULL"))
    session_name = Column(String(200))
    session_date = Column(Date)
    session_taught = Column(Boolean)
    completed_on = Column(Date, nullable=True)
    certificate_number = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    note = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    status = Column(String(10), nullable=False, default="reported")
    checked_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    checked_at = Column(UTCDateTime, nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)
    certificate_stored_name = Column(String(64), nullable=True)
    certificate_file_name = Column(String(255), nullable=True)  # as uploaded, cleaned, for the download
    certificate_content_type = Column(String(100), nullable=True)  # from the extension allow-list, never the browser's
    certificate_size = Column(Integer, nullable=True)
    certificate_uploaded_at = Column(UTCDateTime, nullable=True)
    certificate_uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TeamTrainingLevelRecord(Base):
    """A Task Book level completion record (Task Book v3.0 pp. 8, 12 and
    14): staff over the record sign a member's level, recommending them as
    certified for it or noting they need more training. One per membership
    and level. Offered only on a list that came from the ARES Task Book
    (app/teams/training.py). A member's Task Book level is the highest level
    with a "recommended" record, never computed from their items.

    signed_by_id: the account that signed (the EC or the EC's designee),
    set to whoever last changed the date or the outcome. comments are
    encrypted at rest and read by staff over the record and the member
    themselves (access.may_see_training_levels); history never holds them."""
    __tablename__ = "team_training_level_records"
    __table_args__ = (UniqueConstraint("membership_id", "level", name="uq_team_training_level_record"),)

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    level = Column(String(40), nullable=False)
    signed_on = Column(Date, nullable=False)
    signed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    outcome = Column(String(20), nullable=False)  # recommended, needs_training
    comments = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamServedAgency(Base):
    """An agency the team works for: the county EMA, a hospital, the Red
    Cross chapter running a shelter (TEAM-ACTIVATION-CALLOUTS.md 5.14, the
    served-agency record; TEAM-ROSTER-DATA-POINTS.md "Agreements with served
    agencies"). Read and changed through access.may_see_agencies,
    may_see_agency_notes and may_manage_agencies.

    kind: teams/agencies.py AGENCY_KINDS. agreement: the MOU or procedure's
    name or reference, as typed; agreement_review_on is its review date.
    activation_by says who there may activate the team when it isn't one of
    the contacts marked may_activate. mission_scope is what the team may do
    for the agency, and reporting_chain who the team answers to. The team's
    own people who may accept a request are TeamAgencyAcceptor. archived_at
    hides the agency from the list; the row and its contacts are kept."""
    __tablename__ = "team_served_agencies"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    kind = Column(String(30), nullable=False)
    agreement = Column(String(200), nullable=True)
    agreement_review_on = Column(Date, nullable=True)
    activation_by = Column(String(300), nullable=True)
    mission_scope = Column(String(1000), nullable=True)
    reporting_chain = Column(String(500), nullable=True)
    notes = Column(String(1000), nullable=True)
    archived_at = Column(UTCDateTime, nullable=True)
    archived_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamAgencyAcceptor(Base):
    """Someone on the team's roster who may accept a request from the agency.
    A record of what was agreed with the agency: it grants nothing in the app."""
    __tablename__ = "team_agency_acceptors"
    __table_args__ = (UniqueConstraint("agency_id", "membership_id", name="uq_team_agency_acceptor"),)

    id = Column(Integer, primary_key=True)
    agency_id = Column(Integer, ForeignKey("team_served_agencies.id", ondelete="CASCADE"), nullable=False)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)


class TeamLocation(Base):
    """A named place a team supports or works from: an EOC, a shelter, a
    point of distribution, a hospital (TEAM-MANAGEMENT-NOTES.md 5.6 "Named
    locations"; TEAM-ROSTER-DATA-POINTS.md section 5). Owned by one team;
    the name is unique within it (teams/locations.py checks it with case
    folded, archived rows included).

    location_type: teams/locations.py LOCATION_TYPES. coordinates is text the
    check-in map's parser reads ("43.1, -70.7" or a grid square). details is
    a JSON object of label to value, the other columns of an imported site
    list. address, coordinates, notes and details are encrypted at rest and
    go only to team staff; a member reads a supported location's name, type
    and what works by radio from it (access.may_see_location_details). is_supported
    means the team staffs or serves it. archived_at hides the row from the
    list; it is kept, and an equipment item that points at it keeps the
    pointer."""
    __tablename__ = "team_locations"
    __table_args__ = (UniqueConstraint("team_id", "name", name="uq_team_location_name"),)

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    location_type = Column(String(30), nullable=False)
    address = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    coordinates = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    notes = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    details = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    # Setting up a radio there (schemas.BackupPower; TEAM-ROSTER-DATA-POINTS.md
    # section 5). Staff only, like the notes.
    backup_power = Column(String(20), nullable=True)
    radio_position = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    antenna_options = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    installed_radio = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    # What works by radio from here: a JSON list of schemas.SiteRadioLine
    # (teams/site_radio.py). NULL is not stated. Members read it for a
    # supported location, and the section reads it for a supported EOC.
    radio_capabilities = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    shares_station = Column(Boolean, nullable=True)  # takes part in SHARES; NULL is not stated
    is_supported = Column(Boolean, nullable=False, default=False)
    archived_at = Column(UTCDateTime, nullable=True)
    archived_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)



class TeamCoverageResult(Base):
    """One coverage result typed in from an older report, or tested without a
    net (app/teams/coverage.py). What a net logged is never copied here: it is
    read from the net. The far end is a location of the team's or typed text."""
    __tablename__ = "team_coverage_results"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    from_location_id = Column(Integer, ForeignKey("team_locations.id", ondelete="CASCADE"), nullable=False, index=True)
    to_location_id = Column(Integer, ForeignKey("team_locations.id", ondelete="CASCADE"), nullable=True, index=True)
    to_text = Column(String(100), nullable=True)
    channel = Column(String(100), nullable=True)  # as typed: "146.52 simplex"
    result = Column(String(20), nullable=False)  # schemas.CoverageResult, from the first end
    tested_on = Column(Date, nullable=False)
    source = Column(String(200), nullable=True)  # "2024 SET report"
    radio_placement = Column(String(20), nullable=True)
    radio_model = Column(String(100), nullable=True)
    power = Column(String(100), nullable=True)
    note = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    entered_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    version = Column(Integer, nullable=False, default=1)


class TeamAgencyContact(Base):
    """A person at a served agency (TeamServedAgency): the director, the EOC
    duty officer, a shelter manager. Never a team member: not on the roster,
    never counted, emailed or exported with it, and with no account link
    (Brad, 2026-12-10).

    contact_role: "primary", "alternate" or None; at most one primary per
    agency (teams/agencies.py). phone, phone_alt, email and notes are
    encrypted at rest, like a member's contact details. Removing a contact
    deletes the row: it is not a custody record."""
    __tablename__ = "team_agency_contacts"

    id = Column(Integer, primary_key=True, index=True)
    agency_id = Column(Integer, ForeignKey("team_served_agencies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    title = Column(String(100), nullable=True)
    contact_role = Column(String(20), nullable=True)
    # May activate the team for the agency. A record only.
    may_activate = Column(Boolean, nullable=False, default=False, server_default="0")
    phone = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    phone_alt = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    email = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    notes = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamGrant(Base):
    """What a member may do on the team, and where (5.2, 7).

    kind: constants.GRANT_KINDS. unit_id null means the whole team; a unit
    grant covers that unit, and its descendants only when
    include_descendants is set (5.2: belonging to a parent is not a blanket
    rule). A revoked grant (revoked_at) grants nothing, and neither does any
    grant held by a membership that is not a teammate stage.
    """
    __tablename__ = "team_grants"

    version = Column(Integer, nullable=False, default=1)

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(30), nullable=False)
    unit_id = Column(Integer, ForeignKey("team_units.id", ondelete="CASCADE"), nullable=True, index=True)
    include_descendants = Column(Boolean, nullable=False, default=False)
    granted_at = Column(UTCDateTime, nullable=False)
    granted_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    revoked_at = Column(UTCDateTime, nullable=True)
    revoked_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TeamApplication(Base):
    """An application to join, apart from the roster (5.2, 5.7). Saving a
    draft or applying grants no directory access. Applying needs an account.

    answers: JSON {section key: {"state": "answered"|"skipped"|"private",
    "values": {...}}}. "private" is "Prefer not to say", kept apart from a
    skipped section so the lead can tell them apart.
    """
    __tablename__ = "team_applications"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(20), nullable=False, default="draft")  # constants.APPLICATION_STATUSES
    answers = Column(Text, nullable=False, default="{}")
    data_use_accepted_at = Column(UTCDateTime, nullable=True)
    submitted_at = Column(UTCDateTime, nullable=True)
    decided_at = Column(UTCDateTime, nullable=True)
    decided_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    next_step = Column(String(30), nullable=True)  # constants.NEXT_STEPS, required to approve
    next_step_note = Column(String(200), nullable=True)  # the wording when next_step is "other"
    decision_note = Column(Text, nullable=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    updated_at = Column(UTCDateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamChangeRequest(Base):
    """A member's change to a field that waits for staff review (decision 4,
    2026-12-08): stage, a title, the unit number. The last approved value
    stays in force until staff decide."""
    __tablename__ = "team_change_requests"

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    field = Column(String(40), nullable=False)  # constants.REVIEWED_FIELDS
    proposed = Column(Text, nullable=False)  # JSON value
    note = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="pending")  # pending, approved, declined, withdrawn
    requested_at = Column(UTCDateTime, nullable=False)
    requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decided_at = Column(UTCDateTime, nullable=True)
    decided_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TeamAdminRequest(Base):
    """A teammate asking for a new team administrator, for when the team's own
    can't act (app/teams/admin_requests.py). One is pending per team at a time,
    kept so by the team's write lock."""
    __tablename__ = "team_admin_requests"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    # The person proposed.
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    reason = Column(String(500), nullable=False)
    status = Column(String(20), nullable=False, default="pending")  # pending, approved, declined, withdrawn
    requested_at = Column(UTCDateTime, nullable=False)
    requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    requested_by_label = Column(String(255))
    decided_at = Column(UTCDateTime)
    decided_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    decided_by_label = Column(String(255))
    # Why a site administrator approved it before the team's administrators had their time.
    early_reason = Column(String(500))
    version = Column(Integer, nullable=False, default=1)


class TeamPolicySetting(Base):
    """One per-team policy decision: the 5.20 register. Every key in
    app/teams/policy.py::REGISTER gets a row when the team is created, with
    the default it was created under, so a later change to a default never
    changes an existing team's value. Which role may change a key, and the
    section that governs it, are in the register."""
    __tablename__ = "team_policy_settings"

    version = Column(Integer, nullable=False, default=1)
    __table_args__ = (UniqueConstraint("team_id", "key", name="uq_team_policy_setting"),)

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    key = Column(String(64), nullable=False)
    value = Column(Text, nullable=False)  # JSON
    default_value = Column(Text, nullable=False)  # JSON, as shipped when the row was made
    changed_at = Column(UTCDateTime, nullable=True)
    changed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TeamSetup(Base):
    """How far a team is through guided setup (app/teams/setup.py). Progress
    only: every value Setup saves lives where it always did. No row means
    nobody on the team has used it."""
    __tablename__ = "team_setups"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, unique=True)
    steps = Column(Text, nullable=False, default="{}")  # JSON {step: "done" | "skipped"}
    finished_at = Column(UTCDateTime, nullable=True)
    updated_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TeamSectionLink(Base):
    """A county team reporting to a section team (5.22). The team's
    administrator asks, the section's administrator accepts, and either can
    end it. While active, the section's leadership read the share the
    team's policy settings allow (section_share.* keys), never its records.
    At most one active or pending link per team, checked in
    app/teams/sections.py."""
    __tablename__ = "team_section_links"

    version = Column(Integer, nullable=False, default=1)

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    section_team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="pending")  # pending, active, ended, declined
    requested_at = Column(UTCDateTime, nullable=False)
    requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    accepted_at = Column(UTCDateTime, nullable=True)
    accepted_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    ended_at = Column(UTCDateTime, nullable=True)
    ended_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TeamCountySheet(Base):
    """What a team's county information sheet says that no other record holds
    (5.23): meetings, repeaters, nets run elsewhere. One per team, made on the
    first save. The rest of the sheet is read from the roster, agencies and
    schedules each time (app/teams/county_sheets.py).

    fields: a JSON object, schemas.CountySheetFields. Encrypted, since a
    meeting link lets anyone in."""
    __tablename__ = "team_county_sheets"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, unique=True)
    fields = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    confirmed_at = Column(UTCDateTime)
    confirmed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)


class TeamBinder(Base):
    """What goes in the team's printed binder (app/teams/binder.py). One per
    team, made on the first save. sections: JSON list of the sections in it.
    left_out: JSON list of "library:12" and "radio_plan:3", the pages and
    plans of a chosen section that stay out."""
    __tablename__ = "team_binders"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, unique=True)
    sections = Column(Text, nullable=False)
    left_out = Column(Text, nullable=False)
    updated_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)


class TeamBinderCopy(Base):
    """The newest binder a member made of each kind, so the page can say which
    parts have changed since. parts: JSON list of {key, title, digest}; a
    digest is worked out in the browser from what was printed."""
    __tablename__ = "team_binder_copies"
    __table_args__ = (UniqueConstraint("membership_id", "kind", name="uq_team_binder_copy"),)

    id = Column(Integer, primary_key=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False)
    kind = Column(String(10), nullable=False)  # own, or team: what any teammate may read
    made_at = Column(UTCDateTime, nullable=False)
    parts = Column(Text, nullable=False)


class TeamSectionCounty(Base):
    """A county on a section's own list (5.23). team_id: the linked team that
    covers it, whose sheet is shown while the link is active. fields: what the
    section wrote down itself (schemas.SectionCountyFields), for a county with
    no team here. It is kept when a team takes over and is never copied into
    the team's records. Names are unique in a section with case folded;
    county_sheets.py checks it."""
    __tablename__ = "team_section_counties"

    id = Column(Integer, primary_key=True)
    section_team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="SET NULL"), index=True)
    vacant = Column(Boolean, nullable=False, default=False, server_default="0")  # known to have no EC
    fields = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    confirmed_at = Column(UTCDateTime)
    version = Column(Integer, nullable=False, default=1)


class TeamMemberInvite(Base):
    """An invite for a record with no account to link to one (5.3). Single
    use, expires, can be revoked. Only the hash of the token is stored.
    (team_invites is the schedule staff invite, a different table.)"""
    __tablename__ = "team_member_invites"

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    email = Column(String(255), nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    # Sent to the address already on the roster record, which has its own daily limit.
    from_record = Column(Boolean, nullable=False, default=False, server_default=false())
    sent_at = Column(UTCDateTime, nullable=False)
    sent_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    expires_at = Column(UTCDateTime, nullable=False)
    used_at = Column(UTCDateTime, nullable=True)
    used_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    revoked_at = Column(UTCDateTime, nullable=True)
    claim_status = Column(String(20), nullable=True)
    claim_decided_at = Column(UTCDateTime, nullable=True)
    claim_decided_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TeamHistory(Base):
    """The team's own record of who changed what (6.1), readable by its
    administrators. Labels are copied, like AuditEvent's, because the person
    or record may be gone. A site admin's support read goes to the site
    activity log instead (decision 2, 2026-12-08)."""
    __tablename__ = "team_history"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(64), nullable=False)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_label = Column(String(255), nullable=True)
    subject_label = Column(String(255), nullable=True)
    details = Column(Text, nullable=True)  # JSON
    created_at = Column(UTCDateTime, nullable=False, index=True)


class TeamImportBatch(Base):
    """One uploaded roster file and what became of it (5.11): a draft while
    the importer maps and reviews it, then committed, then perhaps reversed.
    app/teams/imports/ holds the rules; routers/teams_imports.py the API.

    headers: JSON list of the file's column names, made unique ("Name",
    "Name (2)"). mapping: JSON {columns: {header: target}, key_column,
    date_format, update_policy, value_maps}, null until the importer saves
    one. counts: JSON, by row outcome (app/teams/imports/rows.py).
    purged_at: when the retention job removed the rows' original cells and
    applied changes; a purged batch can no longer be reversed.
    """
    __tablename__ = "team_import_batches"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(20), nullable=False, default="members")  # handler name in teams/imports/kinds.py
    template_version = Column(String(60), nullable=True)  # "members v1" from the template's marker line
    source_name = Column(String(200), nullable=False)
    namespace = Column(String(100), nullable=False)  # the source key namespace, e.g. "Roster spreadsheet"
    key_column = Column(Text, nullable=True)
    headers = Column(Text, nullable=False, default="[]")
    mapping = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="draft")  # draft, committed, reversed
    counts = Column(Text, nullable=False, default="{}")
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    committed_at = Column(UTCDateTime, nullable=True)
    committed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reversed_at = Column(UTCDateTime, nullable=True)
    reversed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    purged_at = Column(UTCDateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)


# The key purpose for an import's original cells and applied changes. Never change it once data is stored.
TEAM_IMPORT_PURPOSE = "ectlogger-teams-import-v1"


class TeamImportRow(Base):
    """One data row of an imported file, as it is in the file (row_number
    counts the header as row 1) and what the import does with it.

    outcome: see app/teams/imports/rows.py for the scheme. messages: JSON
    list of {column, text}; they name the column and the problem, never the
    value. raw (every cell, restricted) and changes (the preview while a
    draft, then what commit applied, which reversal needs) are encrypted at
    rest and cleared by retention.

    membership_id: the member this row belongs to. record_id: the item within
    that membership, or null for a member row. match_membership_id:
    the record the reviewer chose, or the one suggestion preselected.
    target_version / target_profile_version: the record's versions the
    preview was computed against; after commit, the versions commit left.
    """
    __tablename__ = "team_import_rows"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("team_import_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    row_number = Column(Integer, nullable=False)
    key_value = Column(String(200), nullable=True)
    outcome = Column(String(20), nullable=False)
    decision = Column(String(10), nullable=True)  # accept, skip, or null
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True, index=True)
    match_membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    target_version = Column(Integer, nullable=True)
    record_id = Column(Integer, nullable=True)  # non-member target, identified by the batch kind
    target_profile_version = Column(Integer, nullable=True)
    messages = Column(Text, nullable=False, default="[]")
    raw = Column(EncryptedText(TEAM_IMPORT_PURPOSE), nullable=True)
    changes = Column(EncryptedText(TEAM_IMPORT_PURPOSE), nullable=True)


class TeamExternalKey(Base):
    """A source system's key for a team record, so a re-import finds the same
    record (5.11). Keys are text, compared exactly after trimming, leading
    zeros kept. record_id names a row of the table `kind` stands for
    (member: team_memberships, equipment: team_member_equipment,
    asset: team_assets, station: team_station_configs, sweep: team_antenna_sweeps,
    activity: team_tag_boards). Deleting a
    record removes its keys explicitly because the target table varies."""
    __tablename__ = "team_external_keys"
    __table_args__ = (UniqueConstraint("team_id", "namespace", "kind", "key", name="uq_team_external_key"),)

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    namespace = Column(String(100), nullable=False)
    kind = Column(String(20), nullable=False)
    key = Column(String(200), nullable=False)
    record_id = Column(Integer, nullable=False, index=True)
    batch_id = Column(Integer, ForeignKey("team_import_batches.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(UTCDateTime, nullable=False)
# =============================================================================
# LIBRARY (TEAM-ACTIVATION-CALLOUTS.md 5.18; Brad, 2026-12-09)
# =============================================================================
# Two libraries. Shared references are links to outside documents, readable
# by everyone and changed only by a site admin in admin mode. A team library
# holds the team's own files, links, pages, and the shared references it pins.
# Who may read or change an item is decided in app/teams/access.py.


class LibraryReference(Base):
    """A public document outside ECTLogger (a plan, task book, form, law),
    linked and never copied. Fields the source does not state stay null:
    edition and published_on are never guessed.

    seed_key marks a row app/teams/library_seed.py added. The seed inserts a
    missing key and never updates an existing row, so an admin's edit wins
    and a retired row (retired_at) is never added back.
    """
    __tablename__ = "library_references"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    organization = Column(String(200), nullable=False)  # issuer or author, as the source names it
    url = Column(String(2000), nullable=False)  # http or https only
    category = Column(String(30), nullable=False)  # constants.REFERENCE_CATEGORIES
    edition = Column(String(200), nullable=True)  # as written: "v3.0, July 2024"
    published_on = Column(Date, nullable=True)
    last_reviewed_on = Column(Date, nullable=True)
    applies_to = Column(Text, nullable=False, default="[]")  # JSON list of constants.REFERENCE_APPLIES_TO
    description = Column(Text, nullable=True)  # plain text
    status = Column(String(20), nullable=False, default="current")  # constants.REFERENCE_STATUSES
    superseded_by_id = Column(Integer, ForeignKey("library_references.id", ondelete="SET NULL"), nullable=True)
    seed_key = Column(String(64), nullable=True, unique=True)
    retired_at = Column(UTCDateTime, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamLibraryItem(Base):
    """One item in a team's library (5.18).

    kind "file": the current TeamLibraryFile row holds the upload. "link":
    url. "page": body, Markdown, with every saved body in
    team_library_page_versions. "reference": a shared reference pinned into
    this team's view; description is the team's own note about it. A team
    pins a reference at most once.

    visibility decides who reads it (constants.LIBRARY_VISIBILITIES); a draft
    is read only by those who may edit the library. owner, deputy and
    superseded_by must belong to the same team, checked in
    app/teams/library.py, since SQLite enforces no foreign key here.

    Once a page or file is out of draft, body and the current
    TeamLibraryFile are the version in force, which is what every reader
    gets. A change to either waits on a TeamLibraryVersion in state "draft"
    and reaches this row only when it is adopted (teams/library_versions.py).
    """
    __tablename__ = "team_library_items"
    __table_args__ = (UniqueConstraint("team_id", "reference_id", name="uq_team_library_reference"),)

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(10), nullable=False)  # constants.LIBRARY_ITEM_KINDS
    title = Column(String(200), nullable=False)
    category = Column(String(20), nullable=False)  # constants.LIBRARY_CATEGORIES
    description = Column(Text, nullable=True)
    url = Column(String(2000), nullable=True)  # link kind, http or https only
    body = Column(Text, nullable=True)  # page kind, Markdown
    reference_id = Column(Integer, ForeignKey("library_references.id", ondelete="SET NULL"), nullable=True, index=True)
    edition = Column(String(200), nullable=True)
    effective_on = Column(Date, nullable=True)
    review_on = Column(Date, nullable=True)
    owner_membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    deputy_membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(20), nullable=False, default="draft")  # constants.LIBRARY_ITEM_STATUSES
    superseded_by_id = Column(Integer, ForeignKey("team_library_items.id", ondelete="SET NULL"), nullable=True)
    visibility = Column(String(10), nullable=False, default="members")  # constants.LIBRARY_VISIBILITIES
    sort_order = Column(Integer, nullable=False, default=0)
    # Teammates are asked to confirm they have read it. A confirmation counts
    # when it is of this version number or a later one.
    confirm_requested = Column(Boolean, nullable=False, default=False, server_default="0")
    confirm_from_number = Column(Integer, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamLibraryFile(Base):
    """An uploaded file of a library item. Replacing the file adds a row and
    sets is_current false on the old one, which is the item's file history.

    The bytes are at DATA_DIR/team_library/<team_id>/<stored_name>, a random
    name, never served as a static file: only the download route, after the
    item's read rule, sends them (app/teams/library.py).
    """
    __tablename__ = "team_library_files"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("team_library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    file_name = Column(String(255), nullable=False)  # as uploaded, for the download
    stored_name = Column(String(64), nullable=False, unique=True)
    content_type = Column(String(100), nullable=False)  # from the extension allow-list, never the browser's
    size = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    uploaded_at = Column(UTCDateTime, nullable=False)
    is_current = Column(Boolean, nullable=False, default=True)


class TeamLibraryPageVersion(Base):
    """Every saved body of a page item, newest last: a row is added when the
    page is created and each time its body changes."""
    __tablename__ = "team_library_page_versions"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("team_library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    body = Column(Text, nullable=False)
    saved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    saved_at = Column(UTCDateTime, nullable=False)


class TeamLibraryVersion(Base):
    """An adopted version of a page or file, or the draft waiting to replace
    it (app/teams/library_versions.py). state: "draft" (at most one per item,
    beside the version in force), "adopted" (in force, at most one) or
    "replaced" (an earlier adopted one). A version keeps its own copy of a
    page's text, and names its file. Once adopted, neither is written again.

    An item that was never adopted has none: its text is on the item itself.
    adopted_at null is an item adopted before versions were kept."""
    __tablename__ = "team_library_versions"
    # MySQL has no partial indexes; all writers also serialize under the team lock.
    __table_args__ = (
        UniqueConstraint("item_id", "number", name="uq_team_library_version"),
        Index("uq_team_library_version_draft", "item_id", unique=True,
              sqlite_where=text("state = 'draft'"), postgresql_where=text("state = 'draft'"))
        .ddl_if(dialect=("sqlite", "postgresql")),
        Index("uq_team_library_version_adopted", "item_id", unique=True,
              sqlite_where=text("state = 'adopted'"), postgresql_where=text("state = 'adopted'"))
        .ddl_if(dialect=("sqlite", "postgresql")),
    )

    id = Column(Integer, primary_key=True)
    item_id = Column(Integer, ForeignKey("team_library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    number = Column(Integer, nullable=False)
    state = Column(String(10), nullable=False, default="draft")
    body = Column(Text)  # page kind
    file_id = Column(Integer, ForeignKey("team_library_files.id", ondelete="SET NULL"), index=True)  # file kind
    effective_on = Column(Date)
    approved_by = Column(String(200))  # as typed, often the EMA
    adopted_at = Column(UTCDateTime)
    adopted_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    adopted_by_label = Column(String(255))
    updated_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by_label = Column(String(255))


class TeamLibraryConfirmation(Base):
    """A member has read a version of a library item and understood it. Not
    training: nothing about courses, levels or task books reads it, and
    nothing depends on it. recorded_by is set when staff wrote it down for
    someone with no account."""
    __tablename__ = "team_library_confirmations"
    __table_args__ = (UniqueConstraint("version_id", "membership_id", name="uq_team_library_confirmation"),)

    id = Column(Integer, primary_key=True)
    version_id = Column(Integer, ForeignKey("team_library_versions.id", ondelete="CASCADE"), nullable=False)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    confirmed_at = Column(UTCDateTime, nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    recorded_by_label = Column(String(255))


class TeamOpenAction(Base):
    """Something the team has to do (app/teams/open_actions.py): what, who has
    it, by when, where it came from and how it was closed. The source is typed
    or one of the links; closing an action changes nothing on what it links
    to. Open while closed_at is null. The retest is an optional second look."""
    __tablename__ = "team_open_actions"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    what = Column(String(500), nullable=False)
    holder_membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), index=True)
    due_on = Column(Date)
    source = Column(String(300))  # as typed: "After-action review, October drill"
    # At most one of these (open_actions.LINKS).
    library_item_id = Column(Integer, ForeignKey("team_library_items.id", ondelete="SET NULL"), index=True)
    board_id = Column(Integer, ForeignKey("team_tag_boards.id", ondelete="SET NULL"), index=True)
    callout_id = Column(Integer, ForeignKey("team_callouts.id", ondelete="SET NULL"), index=True)
    kit_id = Column(Integer, ForeignKey("team_assets.id", ondelete="SET NULL"), index=True)
    radio_plan_id = Column(Integer, ForeignKey("team_radio_plans.id", ondelete="SET NULL"), index=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_by_label = Column(String(255))
    closed_at = Column(UTCDateTime)
    closed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    closed_by_label = Column(String(255))
    closed_how = Column(Text)
    retest_on = Column(Date)
    retest_result = Column(Text)
    version = Column(Integer, nullable=False, default=1)


class TeamPostOffices(Base):
    """The nodes a team leaves and picks up Winlink and packet mail on when
    the internet is down, in the order to try them (app/teams/contacts.py).
    One row per team, made on the first save. nodes: a list of
    schemas.PostOffice. A member without a list of their own uses this one.
    stations: the team's own stations and how to reach each, a list of
    schemas.TeamOwnStation. The Contacts page shows both."""
    __tablename__ = "team_post_offices"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, unique=True)
    nodes = Column(JSON, nullable=False, default=list)
    stations = Column(JSON, nullable=False, default=list, server_default=text("'[]'"))
    updated_at = Column(UTCDateTime)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)


class TeamRadioPlan(Base):
    """One of a team's radio plans ("Storm activation"): the channels and other
    methods the team agreed to use, in order (TEAM-ACTIVATION-CALLOUTS.md
    5.14). This row only holds the versions together; everything a person
    reads is on TeamRadioPlanVersion. An archived plan is kept and offered
    nowhere."""
    __tablename__ = "team_radio_plans"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    archived_at = Column(UTCDateTime)
    archived_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)


class TeamRadioPlanVersion(Base):
    """A radio plan's text at one version. state: "draft" (being written, at
    most one per plan), "adopted" (in force, at most one per plan) or
    "replaced" (an earlier adopted one). Once adopted, a version and its
    entries are never written again, except state and an entry's
    frequency_id (app/teams/radio_plans.py)."""
    __tablename__ = "team_radio_plan_versions"
    # MySQL has no partial indexes; all writers also serialize under the team lock.
    __table_args__ = (
        UniqueConstraint("plan_id", "number", name="uq_team_radio_plan_version"),
        Index("uq_team_radio_plan_draft", "plan_id", unique=True,
              sqlite_where=text("state = 'draft'"), postgresql_where=text("state = 'draft'"))
        .ddl_if(dialect=("sqlite", "postgresql")),
        Index("uq_team_radio_plan_adopted", "plan_id", unique=True,
              sqlite_where=text("state = 'adopted'"), postgresql_where=text("state = 'adopted'"))
        .ddl_if(dialect=("sqlite", "postgresql")),
    )

    id = Column(Integer, primary_key=True)
    plan_id = Column(Integer, ForeignKey("team_radio_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    number = Column(Integer, nullable=False)
    state = Column(String(10), nullable=False, default="draft")
    name = Column(String(100), nullable=False)
    purpose = Column(Text)
    start_when = Column(Text)
    windows = Column(JSON, nullable=False, default=list)  # schemas.RadioPlanWindow, in order
    if_unheard = Column(Text)
    switch_authority = Column(Text)
    # The team's time zone when it was adopted, which its times are read in.
    # Null on a draft, which follows the team's setting.
    timezone = Column(String(64))
    approved_by = Column(String(200))  # as typed, often the EMA
    adopted_at = Column(UTCDateTime)
    adopted_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    adopted_by_label = Column(String(255))
    updated_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)


class TeamRadioPlanEntry(Base):
    """One line of a radio plan version, in PACE order. kind "radio" is a
    shared Frequency; "telephone", "winlink" and "other" are described in
    detail.

    channel is a copy of the frequency's settings when the version was last
    saved, and is what the plan and its card show. frequency_id only ties the
    line to the shared list: a merge moves it
    (services/frequency_merge.py), deleting the entry clears it, and neither
    touches channel."""
    __tablename__ = "team_radio_plan_entries"

    id = Column(Integer, primary_key=True)
    version_id = Column(Integer, ForeignKey("team_radio_plan_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    role = Column(String(16), nullable=False)  # services/channel_plan.py::PLAN_ROLES
    kind = Column(String(10), nullable=False)
    frequency_id = Column(Integer, ForeignKey("frequencies.id", ondelete="SET NULL"), index=True)
    channel = Column(JSON)
    # Encrypted like an agency contact's phone: this is often a phone number.
    detail = Column(EncryptedText(TEAM_PROFILE_PURPOSE))
    depends_on = Column(JSON, nullable=False, default=list)
    switch_when = Column(String(300))
    tested_on = Column(Date)
    test_result = Column(String(200))


class TeamAsset(Base):
    """One item in a team's equipment register (TEAM-ASSETS-CUSTODY.md 5.13,
    M3A-2: registration, ownership, containment, condition).

    team_id is the managing team. owner_id is who owns it, never inferred;
    null means not recorded. parent_id puts the item inside a kit of the same team
    (category "kit"); a kit's contents are its children. No cycles, no
    cross-team parent, and an item inside a kit has no holder of its own: it
    is held with the kit. All checked in app/teams/assets.py, since SQLite
    enforces no foreign key here.

    held_by_membership_id, held_since, parent_id and status are the
    current-state cache of the item's custody history
    (TeamAssetCustodyEvent): only teams/custody.py::apply writes them, in the
    same transaction as the event. condition starts "unknown". archived_at is
    retired: hidden from the main list, kept with its history.
    """
    __tablename__ = "team_assets"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    category = Column(String(20), nullable=False)  # constants.ASSET_CATEGORIES
    make = Column(String(100), nullable=True)
    model = Column(String(100), nullable=True)
    serial_number = Column(String(100), nullable=True)
    asset_tag = Column(String(100), nullable=True)
    parent_id = Column(Integer, ForeignKey("team_assets.id", ondelete="SET NULL"), nullable=True, index=True)
    condition = Column(String(20), nullable=False, default="unknown")  # constants.ASSET_CONDITIONS
    status = Column(String(20), nullable=False, default="in_service")  # constants.ASSET_STATUSES
    held_by_membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    held_since = Column(Date, nullable=True)
    usual_location = Column(String(200), nullable=True)
    # A place on the team's list (TeamLocation), instead of the free text above.
    # One or the other: teams/locations.py::settle_usual_place keeps them apart.
    usual_location_id = Column(Integer, ForeignKey("team_locations.id", ondelete="SET NULL"), nullable=True)
    notes = Column(Text, nullable=True)
    # Owners, acquisition and value (TEAM-ASSETS-CUSTODY.md 5.13 "Owners, Acquisition, Donations and
    # Disposal"; app/teams/ownership.py). owner_id is a cache of the newest effective ownership event
    # (TeamAssetOwnershipEvent), written only by ownership.apply, like the custody columns above.
    # Everything below is for team administrators and equipment managers only
    # (access.may_see_ownership_records). Money is whole cents.
    owner_id = Column(Integer, ForeignKey("team_asset_owners.id", ondelete="SET NULL"), nullable=True, index=True)
    acquired_how = Column(String(20), nullable=True)  # ownership.ACQUIRED_HOW
    acquired_on = Column(Date, nullable=True)
    acquired_from = Column(String(200), nullable=True)
    cost_cents = Column(Integer, nullable=True)
    replacement_value_cents = Column(Integer, nullable=True)
    insured = Column(String(10), nullable=True)  # yes, no, unknown; null is not recorded
    insured_note = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    # Grant-funded items only (2 CFR 200.313(d)(1)): where the money came from and the federal share.
    funding_source = Column(String(200), nullable=True)
    award_number = Column(String(100), nullable=True)
    federal_share_percent = Column(Float, nullable=True)
    last_inventory_on = Column(Date, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)
    archived_at = Column(UTCDateTime, nullable=True)
    archived_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TeamAssetOwner(Base):
    """Who owns equipment, as a team's own list (TEAM-ASSETS-CUSTODY.md 5.13
    "Owners, Acquisition, Donations and Disposal"; roadmap M3A-6): the county
    EMA, the club, a member, anyone else. The name is unique within the team
    with case folded, archived rows included (teams/ownership.py checks it).

    kind: ownership.OWNER_KINDS. agency_id (kind agency) and membership_id
    (kind member) optionally link the entry to a served agency or a roster
    record; the name is its own text, so it reads the same to everyone who
    sees the register. The nonprofit fields go with kind organization only:
    is_nonprofit decides whether a donation to it gets an acknowledgment
    letter; exempt_501c3 (yes, pending, no, or null for not recorded),
    exempt_effective_on, ein, address (the mailing address) and notes are
    what the letter and a Form 8282 need. ein, address and notes are
    encrypted at rest and go only to team administrators and equipment
    managers (access.may_see_ownership_records). archived_at hides the owner
    from choices; the row is kept and equipment that points at it keeps the
    pointer. The team history never holds the EIN, address or notes."""
    __tablename__ = "team_asset_owners"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    kind = Column(String(20), nullable=False)
    agency_id = Column(Integer, ForeignKey("team_served_agencies.id", ondelete="SET NULL"), nullable=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    is_nonprofit = Column(Boolean, nullable=False, default=False)
    exempt_501c3 = Column(String(10), nullable=True)
    exempt_effective_on = Column(Date, nullable=True)
    ein = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    address = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    notes = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    archived_at = Column(UTCDateTime, nullable=True)
    archived_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamAssetOwnershipEvent(Base):
    """One entry in an equipment item's ownership history (roadmap M3A-6).
    Append-only, like TeamAssetCustodyEvent, and separate from it: owning an
    item and holding it are different facts, and nothing here moves custody.

    kind: acquired (the item became this owner's), transferred (from one
    owner to another) or disposed (the item left the team: sold, scrapped,
    returned, given away, or consumed or distributed for the charitable
    purpose). A mistake is fixed by a new row naming the one it corrects
    (corrects_event_id, always the original row); the row then says what the
    original should have said, and the newest correction of an original
    replaces it when the history is read (ownership.effective). Nothing is
    edited or deleted. The item's current owner is the newest effective
    row's to_owner_id (none after a disposal); team_assets.owner_id is the
    cache of that. The owner a row is "from" is never stored: it is the
    previous effective row's to_owner_id (ownership.effective), so a
    correction in the middle of the history cannot leave a later row
    pointing at the wrong owner.

    happened_on is the day it took effect; null only for an acquired row
    whose day nobody recorded and for the rows migration 0024 made from the
    register (from_register). sale_price_cents goes with a sale only. The
    optional document (a PDF, JPG or PNG: a transfer memo, a bill of sale)
    is stored like a training certificate, under DATA_DIR/team_ownership_documents/
    <team_id>/ with a random name; set once on a row, never replaced or
    removed, and deleted only with the asset. note is encrypted at rest."""
    __tablename__ = "team_asset_ownership_events"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    asset_id = Column(Integer, ForeignKey("team_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)
    corrects_event_id = Column(Integer, ForeignKey("team_asset_ownership_events.id", ondelete="SET NULL"), nullable=True)
    to_owner_id = Column(Integer, ForeignKey("team_asset_owners.id", ondelete="SET NULL"), nullable=True)
    happened_on = Column(Date, nullable=True)
    recorded_at = Column(UTCDateTime, nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    note = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    disposal_reason = Column(String(30), nullable=True)
    sale_price_cents = Column(Integer, nullable=True)
    document_stored_name = Column(String(64), nullable=True)
    document_file_name = Column(String(255), nullable=True)  # as uploaded, cleaned, for the download
    document_content_type = Column(String(100), nullable=True)  # from the extension allow-list, never the browser's
    document_size = Column(Integer, nullable=True)
    document_uploaded_at = Column(UTCDateTime, nullable=True)
    document_uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    from_register = Column(Boolean, nullable=False, default=False)


class TeamAssetDonation(Base):
    """The donation record of an acquired ownership row whose item was
    donated (roadmap M3A-6): at most one per row. The donor is a roster
    record (donor_membership_id) or just a name; donor_name and
    donor_address are encrypted at rest. stated_value_cents is what the donor
    said it was worth, never the team's own figure, and it never goes on the
    acknowledgment letter. section_b_signed: the donee signed Form 8283
    Section B; stated_500_or_less: the donor stated $500 or less (which
    excludes the item from the Form 8282 reminder). acknowledgment_sent_on
    and form_8282_filed_on are dates staff record; the app files and sends
    nothing. Read and changed only by team administrators and equipment
    managers."""
    __tablename__ = "team_asset_donations"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    asset_id = Column(Integer, ForeignKey("team_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id = Column(Integer, ForeignKey("team_asset_ownership_events.id", ondelete="CASCADE"), nullable=False,
                      unique=True)
    donor_membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    donor_name = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    donor_address = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    received_on = Column(Date, nullable=False)
    description = Column(String(500), nullable=False)
    condition = Column(String(200), nullable=True)
    stated_value_cents = Column(Integer, nullable=True)
    acknowledgment_sent_on = Column(Date, nullable=True)
    section_b_signed = Column(Boolean, nullable=False, default=False)
    stated_500_or_less = Column(Boolean, nullable=False, default=False)
    form_8282_filed_on = Column(Date, nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamAssetCustodyEvent(Base):
    """One entry in an equipment item's custody history (TEAM-ASSETS-CUSTODY.md
    5.13 "Checkout, Transfer, Return, and Service", M3A-1). Append-only: a
    mistake is fixed by a new `correction` row naming the one it corrects
    (corrects_event_id); no row is edited or deleted. The one exception is the
    acknowledgment, filled in once after the handoff (acknowledgment,
    acknowledged_at, acknowledged_by_id) and never changed after.

    kind: teams/custody.py EVENT_KINDS. from_* and to_* are the assignment
    before and after (teams/custody.py ASSIGNMENT_KINDS): the membership is
    the member for "member", the team liaison for "out_for_repair" and the
    investigator for "missing"; the place is "Other place" text for
    "location" and the repair destination for "out_for_repair"; the kit is
    the kit for "in_kit", and for "missing" or "out_for_repair" the kit the
    item was taken from (it is still expected there). For "in_kit" on the
    from side, from_membership_id is who held the kit then. A "missing"
    row's from_* and from_since are the last confirmed assignment and since
    when. A "problem" row is a note on the timeline and moves nothing
    (to_kind null).

    The item's newest row other than a problem note is its current
    assignment. team_assets.held_by_membership_id, held_since, parent_id
    and status are a cache of it, written in the same transaction
    by teams/custody.py (and nowhere else).

    manifest: for a kit, JSON of what moved with it (present contents, items
    away from it, and on a return what came back). request_id: the client's
    retry key, unique per team. from_register: an `initial` row made from the
    register before custody history was kept (migration 0023).

    note, from_place and to_place are encrypted at rest (app/encrypted_types.py):
    a place can be a member's home and a note can say what is wrong at a site
    (hub section 8, holder location details). Never compared in SQL."""
    __tablename__ = "team_asset_custody_events"
    __table_args__ = (UniqueConstraint("team_id", "request_id", name="uq_team_asset_custody_request"),)

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    asset_id = Column(Integer, ForeignKey("team_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)
    corrects_event_id = Column(Integer, ForeignKey("team_asset_custody_events.id", ondelete="SET NULL"), nullable=True)
    from_kind = Column(String(20), nullable=True)
    from_membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    from_location_id = Column(Integer, ForeignKey("team_locations.id", ondelete="SET NULL"), nullable=True)
    from_place = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    from_kit_id = Column(Integer, ForeignKey("team_assets.id", ondelete="SET NULL"), nullable=True)
    from_since = Column(UTCDateTime, nullable=True)
    to_kind = Column(String(20), nullable=True)
    to_membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True, index=True)
    to_location_id = Column(Integer, ForeignKey("team_locations.id", ondelete="SET NULL"), nullable=True)
    to_place = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    to_kit_id = Column(Integer, ForeignKey("team_assets.id", ondelete="SET NULL"), nullable=True)
    expected_return_on = Column(Date, nullable=True)
    happened_at = Column(UTCDateTime, nullable=False)
    recorded_at = Column(UTCDateTime, nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    purpose = Column(String(200), nullable=True)
    due_on = Column(Date, nullable=True)
    ongoing = Column(Boolean, nullable=False, default=False)
    review_on = Column(Date, nullable=True)
    acknowledgment = Column(String(20), nullable=True)
    acknowledged_at = Column(UTCDateTime, nullable=True)
    acknowledged_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    condition = Column(String(20), nullable=True)
    note = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    manifest = Column(Text, nullable=True)
    from_register = Column(Boolean, nullable=False, default=False)
    request_id = Column(String(64), nullable=True)


# =============================================================================
# TEAM FIELDS (TEAM-MANAGEMENT-NOTES.md 5.11, last paragraph)
# =============================================================================
# A team's own typed fields for local facts the shared record has no column
# for (door access, IaR account, shirt issued, apparel size). Who reads and
# writes each one is decided in app/teams/access.py (custom_field_read,
# custom_field_write); the values are checked in app/teams/custom_fields.py.


class TeamCustomField(Base):
    """One field a team defines. key is a stable slug, unique per team and
    never reused, even after the field is removed (custom_fields.py checks
    the history). kind: text, choice, yes_no, date, number; never changed
    once a value exists. choices: JSON list of {code, label} for a choice
    field; a code a value uses cannot be removed.

    audience: staff (read like the restricted group), member (also the
    member), team (also teammates who see the directory, never section
    leadership). editors: staff, or member (also the member on their own
    record). exportable: offered as a roster export column. contact_detail:
    cleared with the other contact details (app/teams/retention.py).
    archived_at: hidden from forms; values kept and readable by staff."""
    __tablename__ = "team_custom_fields"
    __table_args__ = (UniqueConstraint("team_id", "key", name="uq_team_custom_field_key"),)

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    key = Column(String(40), nullable=False)
    label = Column(String(60), nullable=False)
    help = Column(String(300), nullable=True)
    kind = Column(String(10), nullable=False)  # custom_fields.KINDS
    choices = Column(Text, nullable=False, default="[]")
    audience = Column(String(10), nullable=False, default="staff")  # custom_fields.AUDIENCES
    editors = Column(String(10), nullable=False, default="staff")  # custom_fields.EDITORS
    exportable = Column(Boolean, nullable=False, default=True)
    contact_detail = Column(Boolean, nullable=False, default=False)
    sort_order = Column(Integer, nullable=False, default=0)
    archived_at = Column(UTCDateTime, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamCustomValue(Base):
    """One record's value for one team field. No row means unknown: a yes/no
    field with no row is neither yes nor no. value is the canonical text:
    a choice code, "yes" or "no", an ISO date, a decimal number, or the
    text. A write takes a new profile version (TeamMemberProfile.version),
    so it goes through the same stale-edit check as the other profile fields."""
    __tablename__ = "team_custom_values"
    __table_args__ = (UniqueConstraint("membership_id", "field_id", name="uq_team_custom_value"),)

    id = Column(Integer, primary_key=True, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    field_id = Column(Integer, ForeignKey("team_custom_fields.id", ondelete="CASCADE"), nullable=False, index=True)
    value = Column(Text, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(UTCDateTime, nullable=True)


class EmailBlock(Base):
    """An address our mail server refused outright, so nothing more is sent
    to it (app/email/blocks.py). Recorded only for a permanent (5xx) refusal
    of that one recipient (RFC 5321 section 4.2.1; RFC 3463 "5.XXX.XXX
    Permanent Failure"), never for a sign-in, sender or connection error.

    A sign-in link or address confirmation is still sent, since the person
    asked for it; if the mail server accepts one, the block is lifted.
    Unblocking (admin, or the person's own test email) deletes the row and
    is recorded in the activity log.
    """
    __tablename__ = "email_blocks"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), nullable=False, unique=True, index=True)  # normalized (app.utils.normalize_email)
    smtp_code = Column(Integer, nullable=False)
    smtp_reply = Column(String(500), nullable=False)
    blocked_at = Column(DateTime(timezone=True), nullable=False)
    skipped_count = Column(Integer, nullable=False, default=0)
    last_skipped_at = Column(DateTime(timezone=True), nullable=True)


# Team asset maintenance (TEAM-ASSETS-CUSTODY.md 5.13).


class TeamMaintenancePlan(Base):
    """An explicit exemption. Absence means tasks or not reviewed."""
    __tablename__ = "team_maintenance_plans"
    __table_args__ = (UniqueConstraint('asset_id'),)

    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey("team_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    reason = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    review_on = Column(Date, nullable=False)


class TeamMaintenanceTemplate(Base):
    __tablename__ = "team_maintenance_templates"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(20), nullable=False)
    name = Column(String(200), nullable=False)
    procedure = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    acceptance = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    impact = Column(String(12), nullable=False)
    interval_count = Column(Integer, nullable=True)
    interval_unit = Column(String(8), nullable=True)
    mode = Column(String(20), nullable=False)
    triggers = Column(JSON, nullable=False)
    reminder_days = Column(Integer, nullable=False)
    version = Column(Integer, nullable=False)
    archived = Column(Boolean, nullable=False)


class TeamMaintenanceTask(Base):
    __tablename__ = "team_maintenance_tasks"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    asset_id = Column(Integer, ForeignKey("team_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    version = Column(Integer, nullable=False)
    archived = Column(Boolean, nullable=False)


class TeamMaintenanceVersion(Base):
    """The numbered instructions and schedule in force when work was entered."""
    __tablename__ = "team_maintenance_versions"
    __table_args__ = (UniqueConstraint('task_id', 'number'),)

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("team_maintenance_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    number = Column(Integer, nullable=False)
    name = Column(String(200), nullable=False)
    procedure = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    acceptance = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    impact = Column(String(12), nullable=False)
    interval_count = Column(Integer, nullable=True)
    interval_unit = Column(String(8), nullable=True)
    mode = Column(String(20), nullable=False)
    triggers = Column(JSON, nullable=False)
    reminder_days = Column(Integer, nullable=False)
    first_due_on = Column(Date, nullable=True)
    library_item_id = Column(Integer, ForeignKey("team_library_items.id", ondelete="SET NULL"), nullable=True)
    responsible_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    backup_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_at = Column(UTCDateTime, nullable=False)


class TeamMaintenanceTrigger(Base):
    """One open job a custody event (or adding the task) started. kind:
    after_return and after_repair are due on opened_on; before_checkout has
    no due date: it is due before the item next goes out, and never overdue.
    event_id is null when adding the task opened it."""
    __tablename__ = "team_maintenance_triggers"
    __table_args__ = (UniqueConstraint('task_id', 'event_id', 'kind'),)

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("team_maintenance_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id = Column(Integer, ForeignKey("team_asset_custody_events.id", ondelete="CASCADE"), nullable=True)
    kind = Column(String(20), nullable=False)
    opened_on = Column(Date, nullable=False)


class TeamMaintenanceRecord(Base):
    __tablename__ = "team_maintenance_records"
    __table_args__ = (UniqueConstraint('corrects_id'),)

    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey("team_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(Integer, ForeignKey("team_maintenance_tasks.id", ondelete="CASCADE"), nullable=True, index=True)
    version_id = Column(Integer, ForeignKey("team_maintenance_versions.id", ondelete="CASCADE"), nullable=True)
    corrects_id = Column(Integer, ForeignKey("team_maintenance_records.id", ondelete="CASCADE"), nullable=True)
    due_on = Column(Date, nullable=True)
    calendar_due_on = Column(Date, nullable=True)
    trigger_id = Column(Integer, ForeignKey("team_maintenance_triggers.id", ondelete="CASCADE"), nullable=True)
    done_on = Column(Date, nullable=False)
    performer_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    performer_name = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    work = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    findings = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    parts = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    next_action = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    result = Column(String(16), nullable=False)
    past_record = Column(Boolean, nullable=False)
    source = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_at = Column(UTCDateTime, nullable=False)


class TeamMaintenanceDeferral(Base):
    __tablename__ = "team_maintenance_deferrals"

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("team_maintenance_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    due_on = Column(Date, nullable=False)
    target_on = Column(Date, nullable=False)
    trigger_id = Column(Integer, ForeignKey("team_maintenance_triggers.id", ondelete="CASCADE"), nullable=True)
    reason = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_at = Column(UTCDateTime, nullable=False)


class TeamMaintenanceDocument(Base):
    __tablename__ = "team_maintenance_documents"

    id = Column(Integer, primary_key=True)
    record_id = Column(Integer, ForeignKey("team_maintenance_records.id", ondelete="CASCADE"), nullable=False, index=True)
    stored_name = Column(String(80), nullable=False)
    file_name = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    content_type = Column(String(100), nullable=False)
    size = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_at = Column(UTCDateTime, nullable=False)


class TeamAntennaSystem(Base):
    """Named setup. Only custody owns the component and kit assignments."""
    __tablename__ = "team_antenna_systems"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    notes = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    kit_id = Column(Integer, ForeignKey("team_assets.id"), nullable=True)
    version = Column(Integer, nullable=False)
    archived_at = Column(UTCDateTime, nullable=True)


class TeamAntennaSystemVersion(Base):
    __tablename__ = "team_antenna_system_versions"
    __table_args__ = (UniqueConstraint("system_id", "number"),)

    id = Column(Integer, primary_key=True)
    system_id = Column(Integer, ForeignKey("team_antenna_systems.id", ondelete="CASCADE"), nullable=False, index=True)
    number = Column(Integer, nullable=False)
    snapshot = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    changed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    changed_at = Column(UTCDateTime, nullable=False)


class TeamAntennaSweep(Base):
    """Immutable test context and readings. Review is filled in once."""
    __tablename__ = "team_antenna_sweeps"
    __table_args__ = (UniqueConstraint("corrects_id"), UniqueConstraint("record_id"))

    id = Column(Integer, primary_key=True)
    system_id = Column(Integer, ForeignKey("team_antenna_systems.id", ondelete="CASCADE"), nullable=False, index=True)
    version_id = Column(Integer, ForeignKey("team_antenna_system_versions.id"), nullable=False)
    tested_on = Column(Date, nullable=False)
    purpose = Column(String(16), nullable=False)
    result = Column(String(16), nullable=False)
    evidence = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    operator_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL"), nullable=True)
    task_id = Column(Integer, ForeignKey("team_maintenance_tasks.id"), nullable=True)
    record_id = Column(Integer, ForeignKey("team_maintenance_records.id"), nullable=True)
    corrects_id = Column(Integer, ForeignKey("team_antenna_sweeps.id"), nullable=True)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_at = Column(UTCDateTime, nullable=False)
    reviewed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(UTCDateTime, nullable=True)
    outcome_note = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)


class TeamAntennaSweepDocument(Base):
    __tablename__ = "team_antenna_sweep_documents"

    id = Column(Integer, primary_key=True)
    sweep_id = Column(Integer, ForeignKey("team_antenna_sweeps.id", ondelete="CASCADE"), nullable=False, index=True)
    stored_name = Column(String(80), nullable=False)
    file_name = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    content_type = Column(String(100), nullable=False)
    size = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_at = Column(UTCDateTime, nullable=False)


class TeamKitGuide(Base):
    """An association with a library item. Unlinking preserves its review and reports."""
    __tablename__ = "team_kit_guides"
    __table_args__ = (UniqueConstraint("kit_id", "item_id"),)

    id = Column(Integer, primary_key=True)
    kit_id = Column(Integer, ForeignKey("team_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("team_library_items.id"), nullable=True, index=True)
    reviewed_on = Column(Date, nullable=True)
    reviewed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    contents = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    runtime = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    version = Column(Integer, nullable=False, default=1)


class TeamKitGuideReport(Base):
    """A relief operator's discrepancy and the equipment staff's resolution."""
    __tablename__ = "team_kit_guide_reports"

    id = Column(Integer, primary_key=True)
    guide_id = Column(Integer, ForeignKey("team_kit_guides.id", ondelete="CASCADE"), nullable=False, index=True)
    problem = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    reported_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reported_at = Column(UTCDateTime, nullable=False)
    resolution = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=True)
    resolved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at = Column(UTCDateTime, nullable=True)


# ========== TAG BOARD (TEAM-ACTIVATION-CALLOUTS.md 5.19) ==========
TEAM_TAG_PURPOSE = "ectlogger-teams-presence-v1"


class TeamTagBoard(Base):
    """An activity (a meeting, drill, activation or work session) and its live
    sign-in sheet, the tag board. A team may have several open at once.
    Neither the authorizing person nor the optional net link confers any
    authority. The keeper starts as the opener."""
    __tablename__ = "team_tag_boards"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    opened_at = Column(UTCDateTime, nullable=False)
    opened_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    keeper_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    authorized_by_name = Column(String(200))
    authorized_by_role = Column(String(200))
    authorized_by_agency = Column(String(200))
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="SET NULL"))
    # The incident it belongs to (Incident). Neither opens or closes the other.
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True)
    incident_label = Column(String(200))
    closed_at = Column(UTCDateTime)
    closed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    closed_with_open_tags = Column(Boolean, nullable=False, default=False)
    # Accountability (app/teams/accountability.py). Minutes without contact
    # before someone tagged in is overdue; 0 is off.
    check_minutes = Column(Integer, nullable=False, default=0, server_default="0")
    # Set while a roll call is open. Its answers are events on each tag.
    roll_call_started_at = Column(UTCDateTime)
    # The keeper's last overdue email (app/teams/tag_digest.py). Kept here so
    # a restart never sends early; cleared once nobody is overdue.
    digest_sent_at = Column(UTCDateTime)
    # Meetings (app/teams/meetings.py). A meeting's place is where its
    # attendees are unless their own tag says otherwise.
    is_meeting = Column(Boolean, nullable=False, default=False, server_default="0")
    # schemas.ActivityKind. Null on a board opened before there were kinds.
    # is_meeting always agrees with it (tag_boards.MEETING_KINDS).
    kind = Column(String(20))
    # The meeting somebody chose for the team's sign-in tablets while several
    # are open. At most one per team (tag_devices.choose_meeting).
    on_tablets = Column(Boolean, nullable=False, default=False, server_default="0")
    purposes = Column(JSON)  # schemas.MeetingPurpose
    training_session = Column(JSON, nullable=True)
    location_id = Column(Integer, ForeignKey("team_locations.id", ondelete="SET NULL"))
    place_text = Column(EncryptedText(TEAM_TAG_PURPOSE))
    notes = Column(EncryptedText(TEAM_TAG_PURPOSE))
    # The after-action report (app/teams/activity_records.py).
    # Every teammate may read these and the notes. Each version number stops
    # one person's save from replacing another's.
    written_on = Column(Date)
    completed_by = Column(String(200))
    position = Column(String(200))
    objectives = Column(String(10))
    not_met_reason = Column(EncryptedText(TEAM_TAG_PURPOSE))
    other = Column(EncryptedText(TEAM_TAG_PURPOSE))
    went_well = Column(EncryptedText(TEAM_TAG_PURPOSE))
    to_improve = Column(EncryptedText(TEAM_TAG_PURPOSE))
    follow_up = Column(EncryptedText(TEAM_TAG_PURPOSE))
    notes_version = Column(Integer, nullable=False, default=0, server_default="0")
    report_version = Column(Integer, nullable=False, default=0, server_default="0")
    # Set when the board was typed in afterward. opened_at and closed_at are
    # then the activity's own start and end.
    logged_at = Column(UTCDateTime)


class TeamActivityFile(Base):
    """A file attached to an activity's notes or its after-action report. Stored
    as a library file is (app/teams/library.py), in a folder of its own."""
    __tablename__ = "team_activity_files"

    id = Column(Integer, primary_key=True)
    board_id = Column(Integer, ForeignKey("team_tag_boards.id", ondelete="CASCADE"), nullable=False, index=True)
    section = Column(String(20), nullable=False)  # schemas.ActivityRecordSection
    stored_name = Column(String(80), nullable=False)
    file_name = Column(EncryptedText(TEAM_TAG_PURPOSE), nullable=False)
    content_type = Column(String(100), nullable=False)
    size = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False)
    added_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    added_at = Column(UTCDateTime, nullable=False)


class TeamCalendarFeed(Base):
    """One revocable calendar link per section team."""
    __tablename__ = "team_calendar_feeds"

    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    token_hash = Column(String(64), unique=True, index=True, nullable=False)
    token_encrypted = Column(Text, nullable=False)
    created_at = Column(UTCDateTime, nullable=False)
    last_fetched_at = Column(UTCDateTime)


class TeamActivitySeries(Base):
    """A planned activity that repeats (app/teams/planned.py). It holds what each
    new date starts with. Times are by the team's clock, so 7 PM stays 7 PM
    when daylight saving time changes."""
    __tablename__ = "team_activity_series"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)
    name = Column(String(200), nullable=False)
    repeat = Column(String(20), nullable=False)  # schemas.ActivityRepeat
    # Which one of the month, 1 to 4, or -1 for the last. Null when it repeats by weeks.
    nth = Column(Integer)
    # The newest date made so far, before anyone moved it. The next is counted from here.
    last_on = Column(Date, nullable=False)
    start_time = Column(String(5), nullable=False)  # "19:00"
    minutes = Column(Integer, nullable=False)
    location_id = Column(Integer, ForeignKey("team_locations.id", ondelete="SET NULL"))
    place_text = Column(EncryptedText(TEAM_TAG_PURPOSE))
    purposes = Column(JSON)
    training_session = Column(JSON, nullable=True)
    on_section_calendar = Column(Boolean, nullable=False, default=False, server_default="0")
    ask_answers = Column(Boolean, nullable=False, default=False, server_default="0")
    details = Column(EncryptedText(TEAM_TAG_PURPOSE))
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    ended_at = Column(UTCDateTime)


class TeamPlannedActivity(Base):
    """One date of an activity that hasn't started. It is not a TeamTagBoard, so
    nothing that looks for open activities can find it. Starting it opens a
    board and sets board_id."""
    __tablename__ = "team_planned_activities"
    __table_args__ = (UniqueConstraint("series_id", "regular_on", name="uq_team_planned_activity_date"),)

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    series_id = Column(Integer, ForeignKey("team_activity_series.id", ondelete="SET NULL"), index=True)
    # The day the series gave it, by the team's clock. It stays when the date is moved.
    regular_on = Column(Date, nullable=False)
    kind = Column(String(20), nullable=False)
    name = Column(String(200), nullable=False)
    starts_at = Column(UTCDateTime, nullable=False)
    ends_at = Column(UTCDateTime, nullable=False)
    location_id = Column(Integer, ForeignKey("team_locations.id", ondelete="SET NULL"))
    place_text = Column(EncryptedText(TEAM_TAG_PURPOSE))
    purposes = Column(JSON)
    training_session = Column(JSON, nullable=True)
    details = Column(EncryptedText(TEAM_TAG_PURPOSE))
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(UTCDateTime, nullable=False)
    cancelled_at = Column(UTCDateTime)
    cancelled_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    board_id = Column(Integer, ForeignKey("team_tag_boards.id", ondelete="SET NULL"), index=True)
    # Emails to the team (teams/planned_emails.py). notice is the change still
    # to be sent: moved, place, cancelled or restored. moved_from is the start
    # people last knew, kept until the notice goes out.
    reminded_at = Column(UTCDateTime)
    notice = Column(String(12))
    notice_at = Column(UTCDateTime)
    moved_from = Column(UTCDateTime)
    # The section's calendar and its public link show the name, kind and times, and nothing else.
    on_section_calendar = Column(Boolean, nullable=False, default=False, server_default="0")
    # Email the team up to a week ahead to ask who's coming, and when that went out.
    ask_answers = Column(Boolean, nullable=False, default=False, server_default="0")
    asked_at = Column(UTCDateTime)
    version = Column(Integer, nullable=False, default=1)


class TeamExercise(Base):
    """What an exercise adds to one planned date, activity or net of the team
    (teams/exercises.py). Everything is optional, and null means nobody has
    said, never zero. Exactly one of planned_id, board_id and net_id is set; the row
    follows a planned date to its activity."""
    __tablename__ = "team_exercises"

    id = Column(Integer, primary_key=True)
    planned_id = Column(Integer, ForeignKey("team_planned_activities.id", ondelete="CASCADE"), unique=True)
    board_id = Column(Integer, ForeignKey("team_tag_boards.id", ondelete="CASCADE"), unique=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), unique=True)
    exercise_type = Column(String(20))  # schemas.ExerciseType
    modes = Column(JSON)  # list of schemas.ExerciseMode, or null
    message_goal = Column(Integer)
    messages_passed = Column(Integer)
    # For Field Day and the like: an activity whose kind and purposes don't say so.
    counts_as_exercise = Column(Boolean, nullable=False, default=False)
    version = Column(Integer, nullable=False, default=1)


class TeamPlannedAnswer(Base):
    """One member's own answer to "are you coming?" (teams/planned_answers.py).
    starts_at is the time they answered for. It is never attendance."""
    __tablename__ = "team_planned_answers"
    __table_args__ = (UniqueConstraint("planned_id", "membership_id", name="uq_team_planned_answer"),)

    id = Column(Integer, primary_key=True)
    planned_id = Column(Integer, ForeignKey("team_planned_activities.id", ondelete="CASCADE"), nullable=False)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    answer = Column(String(10), nullable=False)  # going, maybe or no
    starts_at = Column(UTCDateTime, nullable=False)
    answered_at = Column(UTCDateTime, nullable=False)


class TeamMemberTag(Base):
    """One visit. The ordinal survives edits and voids for the agency's row ID.
    Keep the Cumberland County EMA attendance roster's round-trip minutes
    separate from the interval between arrival and departure (5.19)."""
    __tablename__ = "team_member_tags"
    # MySQL has no partial indexes. Never turn this into unconditional
    # uniqueness there. All writers also serialize under the team lock, which
    # is what keeps a person at one open activity (tag_boards.new_visit).
    __table_args__ = (
        UniqueConstraint("board_id", "membership_id", "ordinal", name="uq_team_member_tag_visit"),
        Index("uq_team_open_member_tag", "board_id", "membership_id", unique=True,
              sqlite_where=text("voided_at IS NULL AND state IN ('en_route', 'in')"),
              postgresql_where=text("voided_at IS NULL AND state IN ('en_route', 'in')"))
        .ddl_if(dialect=("sqlite", "postgresql")),
    )

    id = Column(Integer, primary_key=True)
    board_id = Column(Integer, ForeignKey("team_tag_boards.id", ondelete="CASCADE"), nullable=False)
    membership_id = Column(Integer, ForeignKey("team_memberships.id"), nullable=False, index=True)
    ordinal = Column(Integer, nullable=False)
    state = Column(String(12), nullable=False)
    en_route_at = Column(UTCDateTime)
    in_at = Column(UTCDateTime)
    out_at = Column(UTCDateTime)
    expected_out_at = Column(UTCDateTime)
    # When someone en route should get there. Means nothing once they're in.
    expected_in_at = Column(UTCDateTime)
    location_id = Column(Integer, ForeignKey("team_locations.id", ondelete="SET NULL"))
    place_text = Column(EncryptedText(TEAM_TAG_PURPOSE))
    mobile = Column(Boolean, nullable=False, default=False)
    task_label = Column(EncryptedText(TEAM_TAG_PURPOSE))
    travel_minutes = Column(Integer)
    voided_at = Column(UTCDateTime)
    open_at_close = Column(Boolean, nullable=False, default=False)
    # The person's own "I was there", waiting for the keeper. It counts for
    # nothing (hours, exports, counts, access) until confirmed.
    pending = Column(Boolean, nullable=False, default=False, server_default="0")
    version = Column(Integer, nullable=False, default=1)


class TeamMemberTagEvent(Base):
    """Append-only recorder and channel. A handover belongs to the board
    itself and carries a briefing instead of a member tag reference."""
    __tablename__ = "team_member_tag_events"

    id = Column(Integer, primary_key=True)
    board_id = Column(Integer, ForeignKey("team_tag_boards.id", ondelete="CASCADE"), nullable=False, index=True)
    member_tag_id = Column(Integer, ForeignKey("team_member_tags.id", ondelete="CASCADE"), index=True)
    kind = Column(String(30), nullable=False)
    at = Column(UTCDateTime, nullable=False)
    recorded_at = Column(UTCDateTime, nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    # Set instead of recorded_by_id when the change was made at a sign-in
    # tablet: nobody is signed in there, so no person is ever named.
    recorded_by_device_id = Column(Integer, ForeignKey("team_tag_devices.id", ondelete="SET NULL"))
    channel = Column(String(12), nullable=False)
    note = Column(EncryptedText(TEAM_TAG_PURPOSE))
    # Which entry supplied a travel figure stays clear after later moves.
    travel_minutes = Column(Integer)
    from_keeper_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    to_keeper_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))


class TeamTagDevice(Base):
    """A sign-in tablet (app/teams/tag_devices.py). The key itself is returned
    once and never stored. A row is kept after it is revoked, because the
    events recorded at the device name it."""
    __tablename__ = "team_tag_devices"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(80), nullable=False)
    key_hash = Column(String(64), nullable=False, unique=True)
    # The administrator who made the pairing code.
    paired_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    paired_at = Column(UTCDateTime, nullable=False)
    last_used_at = Column(UTCDateTime)
    revoked_at = Column(UTCDateTime)
    revoked_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))


class TeamTagDeviceCode(Base):
    """The team's one pairing code, as a hash. Making another replaces it and
    using it deletes it."""
    __tablename__ = "team_tag_device_codes"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, unique=True)
    device_name = Column(String(80), nullable=False)
    code_hash = Column(String(64), nullable=False, unique=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    expires_at = Column(UTCDateTime, nullable=False)


class TeamTagBoardExport(Base):
    """Receipt for a set of rows sent to the agency's master spreadsheet."""
    __tablename__ = "team_tag_board_exports"
    __table_args__ = (UniqueConstraint("board_id", "export_number", name="uq_team_tag_board_export"),)

    id = Column(Integer, primary_key=True)
    board_id = Column(Integer, ForeignKey("team_tag_boards.id", ondelete="CASCADE"), nullable=False)
    export_number = Column(Integer, nullable=False)
    exported_at = Column(UTCDateTime, nullable=False)
    exported_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    row_count = Column(Integer, nullable=False)
    row_ids = Column(JSON, nullable=False)


# ========== CALLOUTS (TEAM-ACTIVATION-CALLOUTS.md 5.14, 5.15) ==========
TEAM_CALLOUT_PURPOSE = "ectlogger-teams-callouts-v1"


class TeamCallout(Base):
    """One callout to a team, by phone and radio (app/teams/callouts.py). This
    row holds the revisions, answers and links together; what people were asked
    is on TeamCalloutRevision. Emails about it are teams/callout_emails.py.

    exercise never changes after opening. board_id and net_id only say which
    activity and net go with it: neither changes the other."""
    __tablename__ = "team_callouts"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    exercise = Column(Boolean, nullable=False)
    opened_at = Column(UTCDateTime, nullable=False)
    opened_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    opened_by_label = Column(String(255))
    # Set exactly while the newest revision's stage is "closed".
    closed_at = Column(UTCDateTime)
    board_id = Column(Integer, ForeignKey("team_tag_boards.id", ondelete="SET NULL"), index=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="SET NULL"), index=True)
    # The incident it belongs to (Incident). Neither opens or closes the other.
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True)
    version = Column(Integer, nullable=False, default=1)


class TeamCalloutRevision(Base):
    """What a callout asked, and of whom, at one revision. Never written again:
    a change adds the next number, and the highest number is in force."""
    __tablename__ = "team_callout_revisions"
    __table_args__ = (UniqueConstraint("callout_id", "number", name="uq_team_callout_revision"),)

    id = Column(Integer, primary_key=True)
    callout_id = Column(Integer, ForeignKey("team_callouts.id", ondelete="CASCADE"), nullable=False)
    number = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    stage = Column(String(20), nullable=False)  # teams/callouts.py STAGES
    program = Column(String(20))  # constants.PROGRAMS: SKYWARN, ARES. A label, never a stage.
    # Whether an answer to an earlier revision no longer counts as an answer to this one.
    asks_again = Column(Boolean, nullable=False, default=True)
    audience_kind = Column(String(10), nullable=False)  # team, units or people
    # kind units: the groups, as they were. {"id", "name"} for a unit, {"group", "name"} for a kind of member.
    audience_units = Column(JSON, nullable=False, default=list)
    instructions = Column(EncryptedText(TEAM_CALLOUT_PURPOSE), nullable=False)
    answer_by = Column(UTCDateTime)
    valid_until = Column(UTCDateTime)
    next_update_at = Column(UTCDateTime)
    radio_plan_version_id = Column(Integer, ForeignKey(
        # Named: the usual name is longer than PostgreSQL and MySQL allow.
        "team_radio_plan_versions.id", ondelete="SET NULL", name="fk_team_callout_revisions_radio_plan"))
    created_at = Column(UTCDateTime, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_by_label = Column(String(255))


class TeamCalloutRecipient(Base):
    """One person a revision was addressed to, worked out when it was made and
    not again. added_at is set on someone added by hand afterward, and is
    carried to the next revision with them."""
    __tablename__ = "team_callout_recipients"
    __table_args__ = (UniqueConstraint("revision_id", "membership_id", name="uq_team_callout_recipient"),)

    id = Column(Integer, primary_key=True)
    revision_id = Column(Integer, ForeignKey("team_callout_revisions.id", ondelete="CASCADE"), nullable=False)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    added_at = Column(UTCDateTime)
    added_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    added_by_label = Column(String(255))
    # When an email about this version was tried, and when one last went out (teams/callout_emails.py).
    email_tried_at = Column(UTCDateTime)
    emailed_at = Column(UTCDateTime)


class TeamAnnouncement(Base):
    """Something a team told people, with no answer asked (app/teams/announcements.py).
    Never changed once sent: the email has gone."""
    __tablename__ = "team_announcements"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    subject = Column(String(200), nullable=False)
    message = Column(EncryptedText(TEAM_CALLOUT_PURPOSE), nullable=False)  # Markdown
    exercise = Column(Boolean, nullable=False)
    # As TeamCalloutRevision stores them.
    audience_kind = Column(String(10), nullable=False)
    audience_units = Column(JSON, nullable=False, default=list)
    sent_at = Column(UTCDateTime, nullable=False)
    sent_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    sent_by_label = Column(String(255))
    # When the app stops showing it on its own.
    show_until = Column(UTCDateTime, nullable=False)


class TeamAnnouncementRecipient(Base):
    """One person it was sent to. hidden_at is theirs, and shown to nobody."""
    __tablename__ = "team_announcement_recipients"
    __table_args__ = (UniqueConstraint("announcement_id", "membership_id", name="uq_team_announcement_recipient"),)

    id = Column(Integer, primary_key=True)
    announcement_id = Column(Integer, ForeignKey(
        # Named, both: the usual names are longer than PostgreSQL and MySQL allow.
        "team_announcements.id", ondelete="CASCADE", name="fk_team_announcement_recipients_row"), nullable=False)
    membership_id = Column(Integer, ForeignKey(
        "team_memberships.id", ondelete="CASCADE", name="fk_team_announcement_recipients_member"), nullable=False, index=True)
    email_tried_at = Column(UTCDateTime)
    emailed_at = Column(UTCDateTime)
    hidden_at = Column(UTCDateTime)


class TeamCalloutAttempt(Base):
    """One try at reaching someone. reached means somebody spoke to them, and
    is not an answer. Append only."""
    __tablename__ = "team_callout_attempts"

    id = Column(Integer, primary_key=True)
    callout_id = Column(Integer, ForeignKey("team_callouts.id", ondelete="CASCADE"), nullable=False, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String(10), nullable=False)  # phone or radio
    reached = Column(Boolean, nullable=False)
    at = Column(UTCDateTime, nullable=False)
    note = Column(EncryptedText(TEAM_CALLOUT_PURPOSE))
    recorded_at = Column(UTCDateTime, nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    recorded_by_label = Column(String(255))


class TeamCalloutAnswer(Base):
    """What someone answered, and to which revision. Append only: the latest by
    time counts, and a correction is another row."""
    __tablename__ = "team_callout_answers"

    id = Column(Integer, primary_key=True)
    callout_id = Column(Integer, ForeignKey("team_callouts.id", ondelete="CASCADE"), nullable=False, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_number = Column(Integer, nullable=False)
    answer = Column(String(20), nullable=False)  # teams/callouts.py ANSWERS
    available_from = Column(UTCDateTime)
    available_until = Column(UTCDateTime)
    note = Column(EncryptedText(TEAM_CALLOUT_PURPOSE))
    channel = Column(String(10), nullable=False)  # app or text when they answered themselves, else phone or radio
    at = Column(UTCDateTime, nullable=False)
    recorded_at = Column(UTCDateTime, nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    recorded_by_label = Column(String(255))


class TeamServiceRequest(Base):
    """Who asked for the team and who authorized it, for one callout or one
    activity (app/teams/service_requests.py). Every field is as it was told and
    may be blank, which reads "Not recorded" and stops nothing."""
    __tablename__ = "team_service_requests"
    __table_args__ = (UniqueConstraint("callout_id", name="uq_team_service_request_callout"),
                      UniqueConstraint("board_id", name="uq_team_service_request_board"))

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    callout_id = Column(Integer, ForeignKey("team_callouts.id", ondelete="CASCADE"))
    board_id = Column(Integer, ForeignKey("team_tag_boards.id", ondelete="CASCADE"))
    agency_id = Column(Integer, ForeignKey("team_served_agencies.id", ondelete="SET NULL"))
    requested_by = Column(String(200))
    requested_at = Column(UTCDateTime)
    method = Column(String(10))  # teams/service_requests.py METHODS
    authorized_by = Column(String(200))
    authorized_at = Column(UTCDateTime)
    incident_number = Column(String(100))
    limits = Column(EncryptedText(TEAM_CALLOUT_PURPOSE))
    recorded_at = Column(UTCDateTime, nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    recorded_by_label = Column(String(255))
    version = Column(Integer, nullable=False, default=1)


class TeamRosterTemplate(Base):
    """A served agency's (or the team's) sign-in sheet layout (5.19). The
    agency's own wording is stored and printed verbatim, with where it came
    from and its revision date. A layout with no recorded source stays a
    draft: routers never publish it."""
    __tablename__ = "team_roster_templates"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    # Null: the layout is for the whole team rather than one agency.
    agency_id = Column(Integer, ForeignKey("team_served_agencies.id", ondelete="CASCADE"))
    title = Column(String(200), nullable=False)
    # Only the headings that differ from the plain ones (teams/roster_templates.py).
    labels = Column(JSON, nullable=False, default=dict)
    footer_text = Column(Text)
    source = Column(String(500))
    revision_date = Column(Date)
    published_at = Column(UTCDateTime)
    published_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)


class TeamSectionReport(Base):
    """One month of a section's report, ARRL Form 4 (teams/section_report.py):
    the lines no county's report holds, and what was marked as submitted.
    snapshot is set with submitted_at and cleared when the month is reopened."""
    __tablename__ = "team_section_reports"
    __table_args__ = (UniqueConstraint("section_team_id", "month", name="uq_team_section_report"),)

    id = Column(Integer, primary_key=True)
    section_team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    month = Column(String(7), nullable=False)  # 2026-12, in the section's time zone
    positions = Column(Integer)  # item 3, carried to later months until typed again
    dec_callsigns = Column(String(500))
    activity_details = Column(Text)  # null: drafted from the counties' reports
    comments = Column(Text)
    submitted_at = Column(UTCDateTime)
    submitted_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    submitted_by_label = Column(String(255))
    snapshot = Column(JSON)
    version = Column(Integer, nullable=False, default=1)


class TeamSectionCountyReport(Base):
    """A county's month as the section typed it in, for a county that reports on
    ARRL's site or on paper. A report its own team submits is used instead."""
    __tablename__ = "team_section_county_reports"
    __table_args__ = (UniqueConstraint("county_id", "month", name="uq_team_section_county_report"),)

    id = Column(Integer, primary_key=True)
    county_id = Column(Integer, ForeignKey("team_section_counties.id", ondelete="CASCADE"), nullable=False)
    month = Column(String(7), nullable=False)
    values = Column(JSON, nullable=False)  # only the figures the county gave
    reporter = Column(String(200))  # who reported: the EC's name and callsign
    activity_details = Column(Text)
    comments = Column(Text)
    entered_at = Column(UTCDateTime, nullable=False)
    entered_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)


class TeamSectionMeetingCounty(Base):
    """Who the section recorded for a county on a meeting's sign-in sheet."""
    __tablename__ = "team_section_meeting_counties"
    __table_args__ = (UniqueConstraint("board_id", "county_id", name="uq_team_section_meeting_county"),)

    id = Column(Integer, primary_key=True)
    board_id = Column(Integer, ForeignKey("team_tag_boards.id", ondelete="CASCADE"), nullable=False)
    county_id = Column(Integer, ForeignKey("team_section_counties.id", ondelete="CASCADE"), nullable=False, index=True)
    represented_by = Column(EncryptedText(TEAM_PROFILE_PURPOSE), nullable=False)
    entered_at = Column(UTCDateTime, nullable=False)
    entered_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)


class TeamReportHeader(Base):
    """What the team's monthly report says about itself and no setting holds
    (teams/monthly_report.py): typed once, carried to the next month."""
    __tablename__ = "team_report_headers"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, unique=True)
    section = Column(String(200))
    jurisdiction = Column(String(200))
    ec_name = Column(String(200))
    updated_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))


class TeamTimeEntry(Base):
    """Time a member put in on their own, as they reported it (teams/hours.py).
    With started_at and ended_at it is on the clock, so it never counts a minute
    a net or board already has. With only minutes, day says when."""
    __tablename__ = "team_time_entries"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), nullable=False, index=True)
    what = Column(String(200), nullable=False)
    purpose = Column(String(30), nullable=False)  # schemas.MeetingPurpose, which picks the Form 2 item
    day = Column(Date, nullable=False)  # in the team's time zone
    started_at = Column(UTCDateTime)
    ended_at = Column(UTCDateTime)
    minutes = Column(Integer, nullable=False)
    travel_minutes = Column(Integer, nullable=False, default=0)
    created_at = Column(UTCDateTime, nullable=False)
    updated_at = Column(UTCDateTime)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)


class TeamMonthlyReport(Base):
    """What somebody changed on one month's report: typed figures, edited text
    and where an activity is counted. Everything else is read from the records."""
    __tablename__ = "team_monthly_reports"
    __table_args__ = (UniqueConstraint("team_id", "month", name="uq_team_monthly_report"),)

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    month = Column(String(7), nullable=False)  # 2026-12, in the team's time zone
    edits = Column(JSON, nullable=False, default=dict)  # schemas.TeamMonthlyReportEdit, merged
    updated_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))


class TeamMonthlySubmission(Base):
    """A month marked as submitted. snapshot is never changed afterward;
    reopening only stamps the row, and submitting again adds another."""
    __tablename__ = "team_monthly_submissions"
    # MySQL has no partial indexes; all writers also serialize under the team lock.
    __table_args__ = (
        Index("uq_team_monthly_submission", "team_id", "month", unique=True,
              sqlite_where=text("reopened_at IS NULL"), postgresql_where=text("reopened_at IS NULL"))
        .ddl_if(dialect=("sqlite", "postgresql")),
    )

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    month = Column(String(7), nullable=False)
    submitted_at = Column(UTCDateTime, nullable=False)
    submitted_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    submitted_by_label = Column(String(255))
    mapping_version = Column(String(60), nullable=False)
    snapshot = Column(JSON, nullable=False)
    reopened_at = Column(UTCDateTime)
    reopened_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    reopened_by_label = Column(String(255))


# =============================================================================
# TEXT MESSAGES (Twilio; TEAM-ACTIVATION-CALLOUTS.md 5.15, M3B-4)
#
# One texting account serves the whole site, so one opt-out (STOP) covers every
# team. Numbers are encrypted; number_key is a keyed hash of the number, for
# matching and counting without decrypting (services/texting.py::number_key).
# =============================================================================

TEXTING_PURPOSE = "ectlogger-texting-v1"


class TextingSettings(Base):
    """The site's texting account, set in Admin > Texting. One row, id 1.

    mode: "off"; "signup" (members may agree to texts, and none is sent, while
    the provider reviews the number); "on". The secret and the auth token are
    never sent back to the app."""
    __tablename__ = "texting_settings"

    id = Column(Integer, primary_key=True, default=1)
    mode = Column(String(10), nullable=False, default="off")
    account_sid = Column(String(34))
    api_key_sid = Column(String(34))
    api_key_secret = Column(EncryptedText(TEXTING_PURPOSE))
    auth_token = Column(EncryptedText(TEXTING_PURPOSE))  # checks the signature on Twilio's own requests
    from_number = Column(String(16))
    # Who runs the program and where to ask for help: public, on the terms and privacy pages.
    operator_name = Column(String(120))
    support_email = Column(String(255))
    monthly_limit = Column(Integer, nullable=False, default=500)  # texts a calendar month (UTC), every kind
    updated_at = Column(UTCDateTime)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))


class TextNumber(Base):
    """The one number an account gets texts at, whatever teams it is on.
    Confirmed once by a code sent to it; a new number starts unconfirmed."""
    __tablename__ = "text_numbers"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    number = Column(EncryptedText(TEXTING_PURPOSE), nullable=False)
    number_key = Column(String(64), nullable=False, index=True)
    confirmed_at = Column(UTCDateTime)
    code_hash = Column(String(64))
    code_expires_at = Column(UTCDateTime)
    code_tries = Column(Integer, nullable=False, default=0)
    created_at = Column(UTCDateTime, nullable=False)


class TextConsent(Base):
    """One agreement by a member to get one team's texts at one number. Kept
    after it is withdrawn, as the record of what they agreed to and when; a
    new agreement is a new row. It counts only while withdrawn_at is null and
    number_key is still the account's number (teams/texting.py)."""
    __tablename__ = "text_consents"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    number_key = Column(String(64), nullable=False, index=True)
    notice_version = Column(String(20), nullable=False)
    notice_text = Column(Text, nullable=False)  # the words shown beside the box they ticked
    agreed_at = Column(UTCDateTime, nullable=False)
    withdrawn_at = Column(UTCDateTime)
    withdrawn_how = Column(String(20))  # member, number_changed, left_team, account_merged,
    # stop (START from the phone brings it back), stop_final (it doesn't)


class TextMessage(Base):
    """One text the site sent or tried to send, for the monthly limit and the
    bill. Never the words or the number.

    status: "waiting" (a deployment's, not handed over yet), "sending" until the
    provider answers, then its own status, "failed", "skipped" (not sent, with
    the reason), or "unknown" when no answer came (never sent again on its own).

    A deployment's text names the callout, its version and the person. The
    unique rule is what keeps one version from texting a phone twice."""
    __tablename__ = "text_messages"
    __table_args__ = (UniqueConstraint("callout_id", "revision_number", "number_key", name="uq_text_message_callout"),)

    id = Column(Integer, primary_key=True)
    purpose = Column(String(20), nullable=False)  # code, welcome, deployment, reply, answered, restart
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="SET NULL"), index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True)
    number_key = Column(String(64), nullable=False, index=True)
    status = Column(String(20), nullable=False)
    provider_sid = Column(String(34), index=True)
    error_code = Column(Integer)
    segments = Column(Integer)
    created_at = Column(UTCDateTime, nullable=False, index=True)
    # Named, so the migration that added them can find them again.
    callout_id = Column(Integer, ForeignKey("team_callouts.id", ondelete="SET NULL", name="fk_text_messages_callout"),
                        index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="SET NULL",
                                               name="fk_text_messages_membership"), index=True)
    revision_number = Column(Integer)
    reason = Column(String(20))  # why it was skipped: off, signed_off, replaced or late


class TextReply(Base):
    """One text a member sent back. Kept so the same one, delivered twice, counts
    once. note holds the words only when they weren't an answer, for the team's
    staff to read; it is cleared with the deployment's other notes."""
    __tablename__ = "text_replies"

    id = Column(Integer, primary_key=True)
    provider_sid = Column(String(34), nullable=False, unique=True)
    meaning = Column(String(20), nullable=False)  # stop, start, answer, unclear, or none when nothing was open
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True)
    callout_id = Column(Integer, ForeignKey("team_callouts.id", ondelete="CASCADE"), index=True)
    membership_id = Column(Integer, ForeignKey("team_memberships.id", ondelete="CASCADE"), index=True)
    note = Column(EncryptedText(TEXTING_PURPOSE))
    received_at = Column(UTCDateTime, nullable=False)


# ========== SUPPORT PAGE ==========
# What the site costs to run and what came in, for the public page /support (routers/support.py). Nothing to do
# with equipment given to a team, which is teams_ownership. Money is whole cents of SupportSettings.currency.

class SupportSettings(Base):
    """Admin > Support. One row, id 1. The page is open once kofi_name is set."""
    __tablename__ = "support_settings"

    id = Column(Integer, primary_key=True, default=1)
    kofi_name = Column(String(50))
    message = Column(Text, nullable=False, default="")  # plain text
    currency = Column(String(3), nullable=False, default="USD")
    updated_at = Column(UTCDateTime)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))


class SupportCost(Base):
    """One thing the site pays for, by the month or the year."""
    __tablename__ = "support_costs"

    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    note = Column(String(200))
    amount_cents = Column(BigInteger, nullable=False)
    per = Column(String(5), nullable=False)  # month or year
    position = Column(Integer, nullable=False)


class SupportDonation(Base):
    """What came in during one month, as a total. Never who gave it."""
    __tablename__ = "support_donations"

    id = Column(Integer, primary_key=True)
    month = Column(String(7), nullable=False, unique=True)  # "2026-12"
    amount_cents = Column(BigInteger, nullable=False)


# ========== INCIDENTS (docs/ROADMAP.md, "Incident Operations Log") ==========

class Incident(Base):
    """One operation, such as a storm, that ties its records together: nets,
    activities and deployments name it (their incident_id). It holds identity
    and status and nothing else: no shifts, assignments, roster or attendance.
    It opens nothing and closes nothing, and may have no net at all.

    team_id is the team that opened it. A section's incident is also its
    linked county teams' (IncidentTeam); each sees its own records and never
    another's (app/teams/incidents.py)."""
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    kind = Column(String(20), nullable=False)  # incidents.KINDS: real, drill, exercise, event
    # The served agency's own name and number for it, when one was given.
    agency = Column(String(200))
    agency_reference = Column(String(100))
    opened_at = Column(UTCDateTime, nullable=False)
    opened_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    closed_at = Column(UTCDateTime)
    closed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)


class IncidentPeriod(Base):
    """An operational period. A net belongs to the one it started in, worked
    out from its time and never stored."""
    __tablename__ = "incident_periods"

    id = Column(Integer, primary_key=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    starts_at = Column(UTCDateTime, nullable=False)
    ends_at = Column(UTCDateTime, nullable=False)


class IncidentTeam(Base):
    """A team taking part: the one that opened it, and a county that joined.
    Also who that team reminds before each net, chosen by its own leads:
    remind_groups and remind_unit_ids, as a deployment is addressed."""
    __tablename__ = "incident_teams"
    __table_args__ = (UniqueConstraint("incident_id", "team_id", name="uq_incident_team"),)

    id = Column(Integer, primary_key=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    joined_at = Column(UTCDateTime, nullable=False)
    joined_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    remind_minutes = Column(Integer)  # null: this team reminds nobody
    remind_groups = Column(JSON, nullable=False, default=list)
    remind_unit_ids = Column(JSON, nullable=False, default=list)
    version = Column(Integer, nullable=False, default=1)


class IncidentReminder(Base):
    """One person's own choice about an incident's nets, over their team's.
    minutes 0: no reminders."""
    __tablename__ = "incident_reminders"
    __table_args__ = (UniqueConstraint("incident_id", "user_id", name="uq_incident_reminder"),)

    id = Column(Integer, primary_key=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    minutes = Column(Integer, nullable=False)


class IncidentReminderSent(Base):
    """Written before a reminder leaves, so nobody gets two for one net."""
    __tablename__ = "incident_reminders_sent"
    __table_args__ = (UniqueConstraint("net_id", "user_id", name="uq_incident_reminder_sent"),)

    id = Column(Integer, primary_key=True)
    net_id = Column(Integer, ForeignKey("nets.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    sent_at = Column(UTCDateTime, nullable=False)


class IncidentStatusReport(Base):
    """What one county said when asked for its status. Never changed: a later
    report is a new row, and the newest in a period is shown. A county with
    none reads "Not heard", which is never taken to mean all is well.
    answers: [{"question", "answer"}] with the questions as asked, so changing
    them later leaves this as it was."""
    __tablename__ = "incident_status_reports"

    id = Column(Integer, primary_key=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    period_id = Column(Integer, ForeignKey("incident_periods.id", ondelete="SET NULL"), index=True)
    county_id = Column(Integer, ForeignKey("team_section_counties.id", ondelete="SET NULL"), index=True)
    county_name = Column(String(200), nullable=False)
    answers = Column(EncryptedText(TEAM_TAG_PURPOSE), nullable=False)
    reported_by = Column(String(100))  # the station that said it, as logged
    reported_at = Column(UTCDateTime, nullable=False)
    entered_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    entered_by_label = Column(String(255))
    entered_at = Column(UTCDateTime, nullable=False)


class IncidentAfterAction(Base):
    """A team's report or one the section entered for another group."""
    __tablename__ = "incident_after_actions"

    id = Column(Integer, primary_key=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    on_behalf = Column(Boolean, nullable=False, default=False)
    county_id = Column(Integer, ForeignKey("team_section_counties.id", ondelete="SET NULL"), index=True)
    group_name = Column(String(200), nullable=False)
    written_on = Column(Date)
    completed_by = Column(String(200))
    position = Column(String(200))
    objectives = Column(String(10))
    not_met_reason = Column(EncryptedText(TEAM_TAG_PURPOSE))
    other = Column(EncryptedText(TEAM_TAG_PURPOSE))
    went_well = Column(EncryptedText(TEAM_TAG_PURPOSE))
    to_improve = Column(EncryptedText(TEAM_TAG_PURPOSE))
    created_at = Column(UTCDateTime, nullable=False)
    updated_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by_label = Column(String(255))
    sent_at = Column(UTCDateTime)
    sent_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)


class IncidentAfterActionFile(Base):
    """A form filled in by hand or in another program, photos, anything else
    with the report. It may be the whole report. Stored in the folder of the
    team that holds the report (app/teams/library.py)."""
    __tablename__ = "incident_after_action_files"

    id = Column(Integer, primary_key=True)
    after_action_id = Column(Integer, ForeignKey("incident_after_actions.id", ondelete="CASCADE"), nullable=False, index=True)
    stored_name = Column(String(80), nullable=False)
    file_name = Column(EncryptedText(TEAM_TAG_PURPOSE), nullable=False)
    content_type = Column(String(100), nullable=False)
    size = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False)
    added_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    added_by_label = Column(String(255))
    added_at = Column(UTCDateTime, nullable=False)


class SectionStatusQuestions(Base):
    """The questions a section asks each county. No row: the defaults
    (app/teams/incident_status.py)."""
    __tablename__ = "section_status_questions"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, unique=True)
    questions = Column(JSON, nullable=False)  # [{"question", "choices": [str]}]
    updated_at = Column(UTCDateTime, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    version = Column(Integer, nullable=False, default=1)
