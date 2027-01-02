from pydantic import AwareDatetime as AnyAwareDatetime, BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from typing import Annotated, Optional, List, Literal, Dict, Any, Union, get_args
from pydantic import AfterValidator, PlainSerializer, StringConstraints
from datetime import date, datetime, time, timedelta, timezone
from app.models import LOCKABLE_USER_FIELDS, UserRole, NetStatus, StationStatus, FormDisposition, TrafficAction, RelayMethod, TrafficTestCategory
from app.auth import validate_password_strength
from app.utils import normalize_email, normalize_spotter_number, looks_like_email_or_url, safe_redirect_path
from app.logo_accent import logo_accent_colors
from app.services.report_sections import parse_sections, validate_section_keys
from app.services.skip_dates import LABEL_MAX_LENGTH, normalized_fields, validate_rule
from app.teams import site_radio
from app.teams.constants import MAX_UNIT_NUMBER, PROGRAMS
from app.teams.stations import (
    BANDS as STATION_BANDS, MAX_COMBINATIONS as STATION_MAX_COMBINATIONS, MODES as STATION_MODES,
    POWER_SOURCES as STATION_POWER_SOURCES, ordered as ordered_station_values,
)
from app.services.channel_plan import (
    ICS_FUNCTIONS, PLAN_ROLES, channel_plan_response, check_unique_frequencies, clean_text,
    normalize_bandwidth, normalize_offset, normalize_tone,
)
import json
import re


# Named theme keys, mirrored from frontend/src/theme/themes.ts. Kept as a
# plain tuple (not an Enum) so adding a theme only requires touching that
# one frontend file plus this list, not a schema migration.
# 'custom' is always accepted even if no admin-defined custom theme exists
# yet (Admin -> Branding) - selecting it before one is configured just
# falls back to the default theme on the frontend until an admin sets one.
VALID_THEME_KEYS = ('ectlogger-blue', 'ocean', 'forest', 'sunset', 'berry', 'custom')


def public_display_name(name: Optional[str], is_authenticated: bool) -> Optional[str]:
    """Reduce a display name for unauthenticated callers.

    Authenticated users see the full name. Guests see only the first token
    (typically the first name) so callsign + first name are visible without
    exposing surnames or other PII. Returns None unchanged.
    """
    if not name or is_authenticated:
        return name
    first = name.strip().split()
    # Never an email address, whatever ended up in the name.
    if not first or "@" in first[0]:
        return None
    return first[0]


# User Schemas
class UserBase(BaseModel):
    email: EmailStr
    name: Optional[str] = Field(None, max_length=100, min_length=1)
    callsign: Optional[str] = Field(None, max_length=20, min_length=3, pattern=r'^[A-Z0-9/]+$')
    callsigns: Optional[List[str]] = Field(default_factory=list)
    role: UserRole = UserRole.USER

    @field_validator('email')
    @classmethod
    def normalize_email_field(cls, v: str) -> str:
        return normalize_email(v)

    @field_validator('callsign')
    @classmethod
    def validate_callsign(cls, v: Optional[str]) -> Optional[str]:
        if v and not re.match(r'^[A-Z0-9/]+$', v):
            raise ValueError('Callsign must contain only uppercase letters, numbers, and forward slashes')
        return v
    
    @field_validator('callsigns')
    @classmethod
    def validate_callsigns(cls, v: Optional[List[str]]) -> List[str]:
        if v:
            for callsign in v:
                if callsign and not re.match(r'^[A-Z0-9/]+$', callsign):
                    raise ValueError(f'Callsign {callsign} must contain only uppercase letters, numbers, and forward slashes')
        return v or []


# A time with its offset. Years outside these bounds are typing mistakes, and
# the ends of Python's own range fail when moved to another time zone.
AwareDatetime = Annotated[AnyAwareDatetime, Field(ge=datetime(1900, 1, 1, tzinfo=timezone.utc), le=datetime(2200, 1, 1, tzinfo=timezone.utc))]


class UserCreate(UserBase):
    oauth_provider: str
    oauth_id: str


class AdminUserCreate(BaseModel):
    """Schema for admin to create/invite a user"""
    email: EmailStr
    name: Optional[str] = Field(None, max_length=100)
    callsign: Optional[str] = Field(None, max_length=20, pattern=r'^[A-Z0-9/]+$')
    role: UserRole = UserRole.USER

    @field_validator('email')
    @classmethod
    def normalize_email_field(cls, v: str) -> str:
        return normalize_email(v)

    @field_validator('callsign')
    @classmethod
    def validate_callsign(cls, v: Optional[str]) -> Optional[str]:
        if v and not re.match(r'^[A-Z0-9/]+$', v):
            raise ValueError('Callsign must contain only uppercase letters, numbers, and forward slashes')
        return v


class AdminUserUpdate(BaseModel):
    """Schema for an admin editing another user's identity and/or role
    (admin only). All fields optional -- only supplied fields are changed.
    Recovery path for an account that lost access to its sign-up email, or
    a callsign/name that needs correcting, without deleting and recreating
    the account (which would lose check-in history and role assignments)."""
    name: Optional[str] = Field(None, max_length=100)
    callsign: Optional[str] = Field(None, max_length=20, min_length=3)
    email: Optional[EmailStr] = None
    role: Optional[UserRole] = None
    gmrs_callsign: Optional[str] = Field(None, max_length=20)
    callsigns: Optional[List[str]] = None
    location: Optional[str] = Field(None, max_length=200)
    skywarn_number: Optional[str] = Field(None, max_length=50)
    website_url: Optional[str] = Field(None, max_length=500)
    # Padlocks: the fields the user's own PUT /users/me may no longer change
    # (see update_my_profile). Replaces the whole list when supplied. 'email'
    # is accepted but currently inert -- there is no self-service email
    # field to block yet.
    locked_fields: Optional[List[str]] = None

    @model_validator(mode='before')
    @classmethod
    def empty_strings_to_none(cls, values: dict) -> dict:
        # Unique-constrained columns must store NULL rather than "".
        if isinstance(values, dict):
            for field in ('callsign', 'gmrs_callsign'):
                if values.get(field) == '':
                    values[field] = None
        return values

    @field_validator('skywarn_number')
    @classmethod
    def validate_skywarn_number(cls, v: Optional[str]) -> Optional[str]:
        return normalize_spotter_number(v)

    @field_validator('callsigns')
    @classmethod
    def validate_callsigns(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v:
            for callsign in v:
                if callsign and not re.match(r'^[A-Z0-9/]+$', callsign):
                    raise ValueError(f'Callsign {callsign} must contain only uppercase letters, numbers, and forward slashes')
        return v

    @field_validator('locked_fields')
    @classmethod
    def validate_locked_fields(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return v
        unknown = [f for f in v if f not in LOCKABLE_USER_FIELDS]
        if unknown:
            raise ValueError(f"Can't lock unknown field(s): {', '.join(unknown)}")
        # Stored sorted and de-duplicated so the audit log compares lists,
        # not the order the dialog happened to send them in.
        return sorted(set(v))

    @field_validator('email')
    @classmethod
    def normalize_email_field(cls, v: Optional[str]) -> Optional[str]:
        return normalize_email(v) if v is not None else v

    @field_validator('callsign')
    @classmethod
    def validate_callsign(cls, v: Optional[str]) -> Optional[str]:
        if v and not re.match(r'^[A-Z0-9/]+$', v):
            raise ValueError('Callsign must contain only uppercase letters, numbers, and forward slashes')
        return v


NetToolbar = Literal["grouped", "earlier"]


class UserUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100, min_length=1)
    callsign: Optional[str] = Field(None, max_length=20, min_length=3)
    gmrs_callsign: Optional[str] = Field(None, max_length=20)
    callsigns: Optional[List[str]] = None
    email_notifications: Optional[bool] = None
    notify_net_start: Optional[bool] = None
    notify_net_close: Optional[bool] = None
    notify_net_reminder: Optional[bool] = None
    notify_traffic_reminder: Optional[bool] = None
    notify_team_activities: Optional[bool] = None
    notify_team_deployments: Optional[bool] = None
    notify_team_announcements: Optional[bool] = None
    notify_ics309: Optional[bool] = None
    notify_whats_new: Optional[bool] = None
    timezone: Optional[str] = Field(None, max_length=64)
    show_activity_in_chat: Optional[bool] = None
    hide_while_watching: Optional[bool] = None
    net_toolbar: Optional[NetToolbar] = None
    location_awareness: Optional[bool] = None
    sms_gateway: Optional[str] = Field(None, max_length=100)
    skywarn_number: Optional[str] = Field(None, max_length=50)
    location: Optional[str] = Field(None, max_length=200)
    prefer_utc: Optional[bool] = None
    walkthrough_seen: Optional[bool] = None
    dashboard_sort_order: Optional[Literal['status', 'alpha']] = None
    schedule_sort_order: Optional[Literal['alpha', 'date']] = None
    theme: Optional[str] = Field(None, max_length=32)  # Null = follow system default
    website_url: Optional[str] = Field(None, max_length=500)  # Personal website / YouTube channel link

    @model_validator(mode='before')
    @classmethod
    def empty_strings_to_none(cls, values: dict) -> dict:
        # Unique-constrained columns must store NULL rather than "" so that
        # multiple users without a value don't collide on the unique index.
        for field in ('callsign', 'gmrs_callsign'):
            if values.get(field) == '':
                values[field] = None
        return values

    @field_validator('net_toolbar')
    @classmethod
    def net_toolbar_not_null(cls, value: Optional[NetToolbar]) -> NetToolbar:
        # The default is for omitted fields. Only the server records "never switched".
        if value is None:
            raise ValueError('net_toolbar must be grouped or earlier')
        return value

    @field_validator('hide_while_watching')
    @classmethod
    def hide_while_watching_not_null(cls, v: Optional[bool]) -> Optional[bool]:
        # The column is NOT NULL; leave the field out to keep it unchanged.
        if v is None:
            raise ValueError('hide_while_watching must be true or false')
        return v

    @field_validator('callsign')
    @classmethod
    def validate_callsign(cls, v: Optional[str]) -> Optional[str]:
        if v and not re.match(r'^[A-Z0-9/]+$', v):
            raise ValueError('Callsign must contain only uppercase letters, numbers, and forward slashes')
        return v
    
    @field_validator('callsigns')
    @classmethod
    def validate_callsigns(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v:
            for callsign in v:
                if callsign and not re.match(r'^[A-Z0-9/]+$', callsign):
                    raise ValueError(f'Callsign {callsign} must contain only uppercase letters, numbers, and forward slashes')
        return v

    @field_validator('timezone')
    @classmethod
    def validate_timezone(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            from zoneinfo import available_timezones
            if v not in available_timezones():
                raise ValueError(f'"{v}" is not a valid IANA timezone')
        return v

    @field_validator('theme')
    @classmethod
    def validate_theme(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in VALID_THEME_KEYS:
            raise ValueError(f'"{v}" is not a recognized theme')
        return v

    @field_validator('skywarn_number')
    @classmethod
    def validate_skywarn_number(cls, v: Optional[str]) -> Optional[str]:
        return normalize_spotter_number(v)

    # Name and Location are auto-filled into check-in forms, where the spam
    # guard (routers/check_ins.py) rejects a link or email. Checking here
    # means the station finds out when they save their own profile, instead
    # of net control finding out mid-net. Website is the one field meant to
    # hold a link, so it is deliberately not checked.
    @field_validator('name')
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if looks_like_email_or_url(v):
            raise ValueError("Name can't contain a link or email address")
        return v

    @field_validator('location')
    @classmethod
    def validate_location(cls, v: Optional[str]) -> Optional[str]:
        if looks_like_email_or_url(v):
            raise ValueError("Default location can't contain a link or email address")
        return v


class UserResponse(UserBase):
    id: int
    is_active: bool
    email_notifications: bool
    notify_net_start: bool = True
    notify_net_close: bool = True
    notify_net_reminder: bool = False
    notify_traffic_reminder: bool = True
    notify_team_activities: bool = True
    notify_team_deployments: bool = True
    notify_team_announcements: bool = True
    notify_ics309: bool = False
    notify_whats_new: bool = False
    timezone: Optional[str] = None
    show_activity_in_chat: bool = True
    hide_while_watching: bool = False
    location_awareness: bool = False
    gmrs_callsign: Optional[str] = None
    skywarn_number: Optional[str] = None
    location: Optional[str] = None
    prefer_utc: bool = False
    walkthrough_seen: bool = False
    dashboard_sort_order: str = 'status'
    schedule_sort_order: str = 'date'
    theme: Optional[str] = None
    previous_callsigns: List[str] = Field(default_factory=list)
    # The primary callsign a ban freed (see User.banned_callsign).
    banned_callsign: Optional[str] = None
    last_active: Optional[datetime] = None
    schedule_age_bypass: bool = False
    # Whether this user has ever held the NCS role on any net. Computed live by
    # list_users() via an EXISTS subquery - not a real column on User, so it
    # always defaults to False when a UserResponse is built from a bare User
    # (e.g. /users/me). Only the admin users list (GET /users) sets it.
    is_ncs: bool = False
    email_blocked: bool = False  # admin users list only (app/email/blocks.py)
    created_at: datetime
    live_location: Optional[str] = None
    live_location_updated: Optional[datetime] = None
    live_location_town: Optional[str] = None
    avatar_url: Optional[str] = None
    website_url: Optional[str] = None
    # Never the hash itself -- just whether a password fallback is set up,
    # so the frontend knows whether to ask for a "current password" on
    # change and whether to offer password login at all.
    has_password: bool = False
    mfa_enabled: bool = False
    # Admin-set field locks (Admin Users "Edit User" dialog), enforced
    # server-side in update_my_profile. See User.locked_fields.
    locked_fields: List[str] = Field(default_factory=list)
    # Admin mode for the browser session making the request (app/admin_mode.py).
    # Always false for anyone but the signed-in admin themselves.
    admin_mode_open: bool = False
    admin_mode_closes_at: Optional[datetime] = None

    class Config:
        from_attributes = True

    @classmethod
    def from_orm(cls, obj):
        import json
        from app.utils import get_avatar_url
        from app.admin_mode import admin_mode_closes_at, admin_mode_open
        obj.has_password = bool(getattr(obj, 'password_hash', None))
        obj.admin_mode_open = admin_mode_open(obj)
        obj.admin_mode_closes_at = admin_mode_closes_at(obj)
        # Deserialize callsigns JSON field
        if hasattr(obj, 'callsigns') and obj.callsigns:
            try:
                obj.callsigns = json.loads(obj.callsigns) if isinstance(obj.callsigns, str) else obj.callsigns
            except (json.JSONDecodeError, TypeError):
                obj.callsigns = []
        else:
            obj.callsigns = []
        # Deserialize previous_callsigns JSON field
        if hasattr(obj, 'previous_callsigns') and obj.previous_callsigns:
            try:
                obj.previous_callsigns = json.loads(obj.previous_callsigns) if isinstance(obj.previous_callsigns, str) else obj.previous_callsigns
            except (json.JSONDecodeError, TypeError):
                obj.previous_callsigns = []
        else:
            obj.previous_callsigns = []
        # Deserialize locked_fields JSON field
        obj.locked_fields = obj.get_locked_fields() if hasattr(obj, 'get_locked_fields') else []
        # Compute avatar URL (Gravatar or custom upload)
        obj.avatar_url = get_avatar_url(
            getattr(obj, 'email', None),
            getattr(obj, 'avatar_url', None),
        )
        return super().from_orm(obj)


# Self responses include private preferences. Admin and public reads use
# their own schemas so a preference never leaves the account.
class OwnUserResponse(UserResponse):
    net_toolbar: Optional[NetToolbar] = None


# Directory entry — minimal user info for staff/rotation pickers and
# any authenticated UI that needs to display "who is who" by callsign.
# Intentionally excludes email, role, last_active, notification prefs, etc.
class UserDirectoryEntry(BaseModel):
    """Minimal user info for authenticated user pickers (staff/rotation/etc.)."""
    id: int
    callsign: Optional[str] = None
    name: Optional[str] = None  # full display name; pickers render `CALLSIGN (Name)`

    class Config:
        from_attributes = True


class LiveLocationUpdate(BaseModel):
    """PUT /users/me/location. Empty location clears the live position.

    lat/lon are optional so an older open tab that sends only the grid keeps
    working (it just gets no town). The browser rounds them to 2 decimal places
    (about 1 km) before sending: enough to name a town, no more.
    """
    location: str = Field(default='', max_length=10)
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lon: Optional[float] = Field(None, ge=-180, le=180)


# Callsign Lookup Response (limited info for privacy)
class CallsignLookupResponse(BaseModel):
    """Limited user info returned when looking up by callsign - for NCS auto-fill.
    Source indicates where the data came from: 'user', 'contact', 'hamdb', or None if unknown.
    """
    name: Optional[str] = None
    location: Optional[str] = None  # Live town (or grid) if recent, else the profile location
    skywarn_number: Optional[str] = None
    source: Optional[str] = None  # 'user', 'contact' or 'hamdb' — helps NCS know data origin
    # Which of the fields above came from HamDB.org, for the pop-up that says so.
    # Not the same as source: an account with no location can still get a town.
    hamdb_fields: List[str] = []

    class Config:
        from_attributes = True


# Contact Schemas (station contacts from check-in history)
class ContactBase(BaseModel):
    callsign: str = Field(max_length=50, min_length=2, pattern=r'^[A-Z0-9/]+$')
    name: Optional[str] = Field(None, max_length=255)
    location: Optional[str] = Field(None, max_length=255)
    email: Optional[EmailStr] = None
    skywarn_number: Optional[str] = Field(None, max_length=50)
    notes: Optional[str] = None

    @field_validator('email')
    @classmethod
    def normalize_email_field(cls, v: Optional[str]) -> Optional[str]:
        return normalize_email(v) if v else v

    @field_validator('callsign')
    @classmethod
    def validate_callsign(cls, v: str) -> str:
        if not re.match(r'^[A-Z0-9/]+$', v):
            raise ValueError('Callsign must contain only uppercase letters, numbers, and forward slashes')
        return v


class ContactCreate(ContactBase):
    # On Create/Update only, never ContactBase: ContactResponse inherits it,
    # and a stored pre-rule value would then fail every read.
    @field_validator('skywarn_number')
    @classmethod
    def validate_skywarn_number(cls, v: Optional[str]) -> Optional[str]:
        return normalize_spotter_number(v)


class ContactUpdate(BaseModel):
    """All fields optional for partial updates."""
    callsign: Optional[str] = Field(None, max_length=50, pattern=r'^[A-Z0-9/]+$')
    name: Optional[str] = Field(None, max_length=255)
    location: Optional[str] = Field(None, max_length=255)
    email: Optional[EmailStr] = None
    skywarn_number: Optional[str] = Field(None, max_length=50)
    notes: Optional[str] = None

    @field_validator('email')
    @classmethod
    def normalize_email_field(cls, v: Optional[str]) -> Optional[str]:
        return normalize_email(v) if v else v

    @field_validator('skywarn_number')
    @classmethod
    def validate_skywarn_number(cls, v: Optional[str]) -> Optional[str]:
        return normalize_spotter_number(v)

    @field_validator('callsign')
    @classmethod
    def validate_callsign(cls, v: Optional[str]) -> Optional[str]:
        if v and not re.match(r'^[A-Z0-9/]+$', v):
            raise ValueError('Callsign must contain only uppercase letters, numbers, and forward slashes')
        return v


class ContactResponse(ContactBase):
    id: int
    user_id: Optional[int] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# User Popup ("Who is this?") Schemas
class PopupNetEntry(BaseModel):
    net_id: int
    net_name: str
    date: Optional[datetime] = None
    check_in_count: int = 0


class UserPopupResponse(BaseModel):
    # None for a guest/accountless callsign (GET /users/callsign/{callsign}/popup) --
    # everything else in this shape is identical between the two popup endpoints.
    user_id: Optional[int] = None
    callsign: str
    name: Optional[str] = None
    avatar_url: Optional[str] = None
    website_url: Optional[str] = None
    net_role: Optional[str] = None
    total_check_ins: int = 0
    unique_nets: int = 0
    recent_nets: List[PopupNetEntry] = []
    top_nets: List[PopupNetEntry] = []


# Frequency Schemas
# The one list of modes a shared frequency may have. The frontend's pickers
# read frontend/src/utils/frequencyModes.ts, and tests/test_frequency_modes.py
# fails if the two lists drift. Until 2026-09-25 this was a regex that
# disagreed with both pickers: Admin > Frequencies offered NXDN, M17, VARA,
# Winlink and Other, and saving any of them was rejected. USB, LSB, FUSION and
# DIGITAL were dropped at the same time: no picker offered them and no
# production row used them.
FREQUENCY_MODES = (
    "FM", "AM", "SSB", "CW", "GMRS",
    "DMR", "D-STAR", "YSF", "P25", "NXDN", "M17",
    "VARA", "Winlink", "JS8Call", "Packet",
    # Data: any other digital mode run on a frequency (FLDIGI modes such as
    # PSK31, Olivia or MT63), when none of the named modes fit.
    "Data",
    "Other",
)
FREQUENCY_MODE_PATTERN = "^(" + "|".join(re.escape(m) for m in FREQUENCY_MODES) + ")$"


class FrequencyBase(BaseModel):
    frequency: Optional[str] = Field(None, max_length=50)
    # Validated against FREQUENCY_MODES on input only (FrequencyCreate), so a
    # row saved under an older list still loads instead of failing the whole
    # frequency list.
    mode: str = Field(max_length=20)
    network: Optional[str] = Field(None, max_length=100)  # e.g., "Wires-X", "Brandmeister", "REF030C"
    talkgroup: Optional[str] = Field(None, max_length=50)  # e.g., "31665", "Room 12345"
    description: Optional[str] = Field(None, max_length=500)
    # Repeater details for the ICS-205 (migration 102). Normalized on input
    # only (FrequencyCreate), by services/channel_plan.py.
    offset: Optional[str] = Field(None, max_length=16)     # "-0.600", "+5.000"; null = simplex
    tx_tone: Optional[str] = Field(None, max_length=16)    # "100.0", "D023", "NAC 293"
    rx_tone: Optional[str] = Field(None, max_length=16)
    bandwidth: Optional[str] = Field(None, max_length=16)  # "N" or "W"


class FrequencyCreate(FrequencyBase):
    mode: str = Field(max_length=20, pattern=FREQUENCY_MODE_PATTERN)

    @field_validator('offset')
    @classmethod
    def _offset(cls, v):
        return normalize_offset(v)

    @field_validator('tx_tone', 'rx_tone')
    @classmethod
    def _tone(cls, v):
        return normalize_tone(v)

    @field_validator('bandwidth')
    @classmethod
    def _bandwidth(cls, v):
        return normalize_bandwidth(v)

    @model_validator(mode='after')
    def validate_freq_or_network(self):
        """Ensure either frequency or network is provided."""
        if not self.frequency and not self.network:
            raise ValueError('Either frequency or network must be provided')
        return self


class FrequencyResponse(FrequencyBase):
    id: int
    created_at: datetime
    # Amateur band label (e.g. "2m", "40m") derived from `frequency` - see
    # Frequency.band / band_utils.py. None for digital-mode entries or
    # values outside every mapped band.
    band: Optional[str] = None
    # Why the viewer may not change or delete it themselves, in their words,
    # or None when they may. Same rule PUT/DELETE enforce
    # (routers/frequencies.py::change_refusal), judged in the form the list
    # was asked for (net_id / template_id).
    edit_refused: Optional[str] = None
    delete_refused: Optional[str] = None

    class Config:
        from_attributes = True


class FrequencyChangeRequest(BaseModel):
    """Ask the admins to change or delete a frequency the requester may not."""
    action: Literal['edit', 'delete']
    proposed: Optional[FrequencyCreate] = None  # required for 'edit'
    note: Optional[str] = Field(None, max_length=1000)
    net_id: Optional[int] = None
    template_id: Optional[int] = None

    @model_validator(mode='after')
    def edit_needs_proposal(self):
        if self.action == 'edit' and self.proposed is None:
            raise ValueError('Say what the frequency should be changed to')
        return self


class FrequencyWithUsageResponse(FrequencyBase):
    """Frequency response with usage counts for the admin view. Any non-zero
    count means delete_frequency will refuse it (see frequency_uses)."""
    id: int
    created_at: datetime
    band: Optional[str] = None
    net_count: int = 0
    schedule_count: int = 0
    check_in_count: int = 0
    # Other entries on the same frequency and mode (or, with no frequency,
    # the same network and talkgroup): candidates for a merge
    # (services/frequency_merge.py::duplicate_key).
    possible_duplicate_ids: List[int] = []

    class Config:
        from_attributes = True


class FrequencyMergeRequest(BaseModel):
    """Merge entry drop_id into keep_id (admin). choices maps a field
    (frequency_merge.MERGE_FIELDS) to the entry whose value the kept entry
    ends up with; a field left out keeps the kept entry's value. The
    preview ignores choices."""
    keep_id: int
    drop_id: int
    choices: Dict[str, Literal["keep", "drop"]] = Field(default_factory=dict)


class FrequencyMergeUse(BaseModel):
    label: str
    count: int


class FrequencyMergeSide(FrequencyBase):
    id: int
    created_at: Optional[datetime] = None
    # Callsign (or email) of whoever added it; None for entries added
    # before that was recorded.
    created_by: Optional[str] = None
    uses: List[FrequencyMergeUse] = []


class FrequencyMergePreview(BaseModel):
    """The two entries and where each is used. Changes nothing."""
    keep: FrequencyMergeSide
    drop: FrequencyMergeSide


# traffic_form_types is stored as a JSON array in a TEXT column on both nets
# and net_templates (migration 056) but travels the API as a real list. Shared
# by NetResponse.from_orm and NetTemplateResponse.from_orm so the two can't
# drift. Tolerates junk rather than 500ing a whole net fetch over one column.
def _parse_frequency_id_list(raw) -> List[int]:
    """coverage_excluded_frequency_ids: a JSON list of ints in a TEXT column."""
    parsed = _parse_traffic_form_types(raw) or []
    return sorted({int(v) for v in parsed if isinstance(v, int) or (isinstance(v, str) and v.isdigit())})


def _parse_traffic_form_types(raw) -> Optional[List[str]]:
    if not raw:
        return None
    if isinstance(raw, list):
        return raw
    import json
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, list) else None


# report_sections: the closing email's optional sections, as keys from
# services/report_sections.py. Unknown keys are a 422; the list comes back in
# the catalogue's order. Null = never set up (today's email), [] = none.
ReportSectionList = Annotated[List[str], Field(max_length=20), AfterValidator(validate_section_keys)]


class ChannelPlanItem(BaseModel):
    """One channel's line on the ICS-205 (models.ChannelPlanEntry). The
    list's order is the channel order. For a signed-out viewer only
    frequency_id and plan_role are filled in (services/channel_plan.py)."""
    frequency_id: int
    plan_role: Optional[Literal[PLAN_ROLES]] = None
    ics_function: Optional[Literal[ICS_FUNCTIONS]] = None
    assignment: Optional[str] = Field(None, max_length=100)
    remarks: Optional[str] = Field(None, max_length=255)

    @field_validator('assignment', 'remarks')
    @classmethod
    def _blank_is_none(cls, v):
        return clean_text(v)


# A channel at most once; same 50 cap as a net's frequency_ids.
ChannelPlanList = Annotated[List[ChannelPlanItem], Field(max_length=50), AfterValidator(check_unique_frequencies)]
ICS205_INSTRUCTIONS_MAX = 5000
# ICS 205 block 5. Blank is stored as null.
Ics205Instructions = Annotated[str, Field(max_length=ICS205_INSTRUCTIONS_MAX), AfterValidator(clean_text)]


def _clean_distribution_list(value: Optional[str]) -> Optional[str]:
    """A blank box clears the address; anything else must be one email
    address, stored the way every other address is (normalize_email)."""
    if value is None or not value.strip():
        return None
    from pydantic import TypeAdapter
    try:
        TypeAdapter(EmailStr).validate_python(value.strip())
    except Exception:
        raise ValueError("Enter one email address, such as yourgroup@groups.io")
    return normalize_email(value)


# models.Net.distribution_list: one group address, or null.
DistributionList = Annotated[Optional[str], Field(max_length=254), AfterValidator(_clean_distribution_list)]


# Net Schemas
class TeamIdentity(BaseModel):
    id: int
    name: str


class NetBase(BaseModel):
    name: str = Field(max_length=200, min_length=1)
    description: Optional[str] = Field(None, max_length=2000)
    info_url: Optional[str] = Field(None, max_length=500)
    stream_url: Optional[str] = Field(None, max_length=500)
    script: Optional[str] = Field(None, max_length=50000)
    announcements: Optional[str] = Field(None, max_length=50000)
    field_config: Optional[dict] = None
    ics309_enabled: Optional[bool] = False
    # On by default: excludes a net-muted station's chat rows from the
    # ICS-309 log -- see models.Net.ics309_hide_muted_stations.
    ics309_hide_muted_stations: Optional[bool] = True
    propagation_logging_enabled: Optional[bool] = False
    self_can_hear_enabled: Optional[bool] = True
    # The net's frequencies that don't collect coverage reports; see
    # models.Net.coverage_excluded_frequency_ids. Empty = every frequency.
    coverage_excluded_frequency_ids: Optional[List[int]] = Field(None, max_length=50)
    # The closing email's sections (Reports tab); see ReportSectionList.
    report_sections: Optional[ReportSectionList] = None
    # ICS-205 (Communication Plan tab): the switch, block 5, and each
    # channel's line. Entries for frequencies the net doesn't use are dropped.
    ics205_enabled: Optional[bool] = False
    ics205_special_instructions: Optional[Ics205Instructions] = None
    channel_plan: ChannelPlanList = []
    # Opt-in, matching the two EmComm toggles above. Nets created before the
    # settings toggle existed keep their stored True -- see migration 056.
    traffic_enabled: Optional[bool] = False
    # Form types this net takes; null/empty = every enabled definition.
    traffic_form_types: Optional[List[str]] = Field(None, max_length=50)
    # Either a defined RRI/WX strip type, or a raw pasted origin strip whose
    # fields are then positional. Both optional and independent.
    traffic_strip_form_type: Optional[str] = Field(None, max_length=32)
    traffic_strip_template: Optional[str] = Field(None, max_length=10000)
    mobile_priority_sort: Optional[bool] = True
    chat_grace_period_minutes: Optional[int] = None
    self_checkin_enabled: Optional[bool] = True
    # Minutes before the scheduled start to auto-open the lobby; null = disabled
    auto_lobby_minutes: Optional[int] = Field(None, ge=0, le=1440)
    # Minutes of inactivity (no check-in/recheck/chat) after which an ACTIVE
    # net closes itself; null = disabled (the default)
    auto_close_after_minutes: Optional[int] = Field(None, ge=15, le=1440)
    # Topic of the Week / Poll features
    topic_of_week_enabled: Optional[bool] = False
    topic_of_week_prompt: Optional[str] = Field(None, max_length=500)
    poll_enabled: Optional[bool] = False
    poll_question: Optional[str] = Field(None, max_length=500)
    # Lets NCS/Logger reveal a station's current TOTP code to confirm identity
    authenticated: Optional[bool] = False
    # For the stations taking part only (models.Net.participants_only)
    participants_only: Optional[bool] = False
    # The team's members and the people running it only (services/team_nets.py)
    team_only: Optional[bool] = False
    # One group address for the reminder and the log (models.Net.distribution_list)
    distribution_list: DistributionList = None
    # Scheduled start time for countdown display
    scheduled_start_time: Optional[datetime] = None


class NetCreate(NetBase):
    team_id: int | None = None
    frequency_ids: List[int] = []


class NetCancelRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)


class NetUpdate(BaseModel):
    team_id: int | None = None
    name: Optional[str] = Field(None, max_length=200, min_length=1)
    description: Optional[str] = Field(None, max_length=2000)
    info_url: Optional[str] = Field(None, max_length=500)
    stream_url: Optional[str] = Field(None, max_length=500)
    script: Optional[str] = Field(None, max_length=50000)
    announcements: Optional[str] = Field(None, max_length=50000)
    status: Optional[NetStatus] = None
    active_frequency_id: Optional[int] = None
    frequency_ids: Optional[List[int]] = Field(None, max_length=50)
    field_config: Optional[dict] = None
    ics309_enabled: Optional[bool] = None
    ics309_hide_muted_stations: Optional[bool] = None
    propagation_logging_enabled: Optional[bool] = None
    self_can_hear_enabled: Optional[bool] = None
    coverage_excluded_frequency_ids: Optional[List[int]] = Field(None, max_length=50)
    # An explicit null resets to "never set up" (update_net applies every
    # field the request sent); [] turns every optional section off.
    report_sections: Optional[ReportSectionList] = None
    ics205_enabled: Optional[bool] = None
    ics205_special_instructions: Optional[Ics205Instructions] = None
    # Replaces the plan when sent; null or left out keeps it (still pruned to
    # the net's frequencies when frequency_ids changes).
    channel_plan: Optional[ChannelPlanList] = None
    traffic_enabled: Optional[bool] = None
    traffic_form_types: Optional[List[str]] = Field(None, max_length=50)
    traffic_strip_form_type: Optional[str] = Field(None, max_length=32)
    traffic_strip_template: Optional[str] = Field(None, max_length=10000)
    mobile_priority_sort: Optional[bool] = None
    chat_grace_period_minutes: Optional[int] = None
    self_checkin_enabled: Optional[bool] = None
    auto_lobby_minutes: Optional[int] = Field(None, ge=0, le=1440)
    auto_close_after_minutes: Optional[int] = Field(None, ge=15, le=1440)
    # Topic of the Week / Poll features
    topic_of_week_enabled: Optional[bool] = None
    topic_of_week_prompt: Optional[str] = Field(None, max_length=500)
    poll_enabled: Optional[bool] = None
    poll_question: Optional[str] = Field(None, max_length=500)
    authenticated: Optional[bool] = None
    participants_only: Optional[bool] = None
    team_only: Optional[bool] = None  # Needs a team; null leaves it
    # An explicit null or "" clears it; left out keeps it
    distribution_list: DistributionList = None
    # Scheduled start time for countdown display
    scheduled_start_time: Optional[datetime] = None
    # Allow NCS/admin to adjust actual start/end timestamps
    started_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    
    @field_validator('frequency_ids')
    @classmethod
    def validate_frequency_ids(cls, v: Optional[List[int]]) -> Optional[List[int]]:
        if v and len(v) > 50:
            raise ValueError('Maximum 50 frequencies allowed per net')
        return v


class LongStayAnswer(BaseModel):
    """One answer about one stay (services/long_stays.py): either when the
    station checked out, or whole_time, which keeps the end the stay has now.
    check_in_ids are the stay's rows as GET /nets/{id}/long-stays gave them."""
    check_in_ids: List[int] = Field(min_length=1, max_length=200)
    checked_out_at: Optional[datetime] = None
    whole_time: bool = False

    @model_validator(mode="after")
    def one_answer(self):
        if self.whole_time == (self.checked_out_at is not None):
            raise ValueError("Give a check-out time or whole_time, one of the two")
        return self


class LongStaysRequest(BaseModel):
    """POST /nets/{id}/long-stays, on a closed or archived net. ended_at
    corrects when the net ended (people who may edit the net only)."""
    ended_at: Optional[datetime] = None
    answers: List[LongStayAnswer] = Field(default_factory=list, max_length=1000)


class LongStay(BaseModel):
    check_in_ids: List[int]
    started_at: datetime
    ended_at: datetime             # what the log credits now
    seconds: int
    last_heard_at: datetime
    last_heard_in: Literal["check_in", "chat"]
    suggested_at: datetime         # last heard, within earliest_at..latest_at
    earliest_at: datetime          # a check-out time has to fall in here
    latest_at: datetime


class LongStayPerson(BaseModel):
    callsign: str
    name: Optional[str] = None
    stays: List[LongStay]


class LongStaysResponse(BaseModel):
    """GET and POST /nets/{id}/long-stays."""
    people: List[LongStayPerson]
    started_at: Optional[datetime] = None
    ended_at: datetime             # the close, the ended_at asked about, or now
    earliest_end: Optional[datetime] = None  # the net can't end before its last check-in
    can_change_end: bool = False
    # Check-outs later than ended_at, which move to it
    check_outs_after_end: int = 0
    # POST only: stations somebody else answered for first; left as they are
    already_answered: List[str] = []
    long_stay_hours: int           # services/long_stays.py LONG_STAY


class CloseNetRequest(BaseModel):
    """POST /nets/{id}/close. hold_log closes the net without emailing its
    log; POST /nets/{id}/send-log sends it once net control has finished.
    ncs_check_in_id answers "Who ran this net?": required when nobody would
    otherwise be credited as NCS (services/ncs_attribution.py::ncs_needed)."""
    hold_log: bool = False
    ncs_check_in_id: Optional[int] = None
    # Demo nets only: close without any email, then delete the net and
    # everything in it (services/net_purge.py). The response is 204.
    delete_demo: bool = False
    # Long stays with no stated check-out (services/long_stays.py): when the
    # net ended, if earlier than now, and answers for the people listed.
    # Leaving both out closes the net as it stands.
    ended_at: Optional[datetime] = None
    long_stays: List[LongStayAnswer] = Field(default_factory=list, max_length=1000)


class ReopenNetRequest(BaseModel):
    """POST /nets/{id}/reopen. undo: only if the closing log hasn't gone out
    yet, so nobody was told the net closed (services/net_log_due.py)."""
    undo: bool = False


class SendLogRequest(BaseModel):
    """POST /nets/{id}/send-log. Same ncs_check_in_id as CloseNetRequest."""
    ncs_check_in_id: Optional[int] = None


class ResendLogRequest(BaseModel):
    """POST /nets/{id}/resend-log: who gets the log again. "me" is the
    signed-in user's own address; "subscribers" everyone who gets it at
    close (services/net_closure.py::closing_log_recipients); "list" the
    net's distribution list."""
    to: Literal["me", "subscribers", "list"]


class ResendLogResponse(BaseModel):
    to: str


class NetActions(BaseModel):
    """Which net actions the current user may take, one flag per server
    action, each computed by the same rule the action itself enforces
    (permissions.net_actions). The toolbar and the dashboard cards show a
    button only when its flag is true, so a button can no longer offer
    something the server will refuse."""
    edit: bool = False               # Edit net, Go live
    start: bool = False              # Start
    close: bool = False              # Close net, Reopen (within 24 hours, services/net_reopen.py)
    import_check_ins: bool = False   # Import
    lifecycle: bool = False          # Cancel, Restore, Archive, Unarchive, Delete
    claim_ncs: bool = False          # Claim NCS
    manage_roles: bool = False       # Roles dialog
    email_subscribers: bool = False  # Email subscribers
    record_coverage: bool = False    # "Who can this station hear?" on any row
    run_drill: bool = False          # Drill plan: read it, mark messages sent
    log_off_net: bool = False        # Off-net log: add for any station, no review
    review_off_net_log: bool = False # Off-net log: accept, reject, edit any entry
    block_station: bool = False      # Remove and block a station from the net
    prepare_ics214: bool = False     # ICS-214: open, edit and download (closed nets)
    see_watchers: bool = False       # Online chip: who is watching without checking in
    confirm_stays: bool = False      # Check-out times: answer for long stays with no stated check-out
    delete_demo: bool = False        # Delete a demo net that is not running (permissions.may_delete_demo_net)


class NetWatcher(BaseModel):
    """One signed-in viewer of a net who has not checked in on it."""
    user_id: int
    callsign: str
    name: Optional[str] = None


class NetWatchersResponse(BaseModel):
    """GET /nets/{id}/watchers (routers/net_watchers.py). Only for an active
    NCS on the net or an admin (permissions.may_see_watchers)."""
    watchers: List[NetWatcher] = []
    # Watching, not checked in, with User.hide_while_watching on: counted,
    # never named.
    hidden_count: int = 0
    # Signed-out viewers.
    guest_count: int = 0


class NetResponse(NetBase):
    team: TeamIdentity | None = None
    id: int
    status: NetStatus
    owner_id: int
    owner_callsign: Optional[str] = None
    owner_name: Optional[str] = None
    # Net Control Station(s) for this net: every active NetRole.role == "NCS",
    # oldest assignment first, comma-joined ("KU1U" or "WO1J, NB1T, N1HPR").
    # A net can legitimately have several at once (multi-desk SKYWARN
    # exercises), so this is not a single operator. May differ from the owner
    # (the "Net Manager"), since the manager is whoever created/owns the
    # net while the NCS is whoever is actually running it on the air.
    ncs_callsign: Optional[str] = None
    ncs_name: Optional[str] = None
    # Uploaded via POST /nets/{id}/logo, not settable through NetCreate/NetUpdate
    # (mirrors User.avatar_url) -- see routers/nets_core.py.
    logo_url: Optional[str] = None
    # Report accent colors picked from the logo file (app/logo_accent.py):
    # 0-2 standard palette hex values, [] = use the app's own primary color.
    logo_accent_colors: List[str] = []
    template_id: Optional[int] = None  # ID of the template this net was created from
    active_frequency_id: Optional[int] = None
    field_config: Optional[dict] = None
    ics309_enabled: bool = False
    ics309_hide_muted_stations: bool = True
    propagation_logging_enabled: bool = False
    self_can_hear_enabled: bool = True
    traffic_enabled: bool = True
    traffic_form_types: Optional[List[str]] = None
    traffic_strip_form_type: Optional[str] = None
    traffic_strip_template: Optional[str] = None
    ics205_enabled: bool = False
    scheduled_start_time: Optional[datetime] = None
    started_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    # Set while a closed net's log is waiting to be sent (Net.log_held_since).
    # The app marks the report a draft and holds archive until it's cleared.
    log_held_since: Optional[datetime] = None
    log_sent_at: Optional[datetime] = None
    # Closed a few minutes ago: when its log goes out, and until when the close
    # can be undone with nobody emailed (services/net_log_due.py)
    log_due_at: Optional[datetime] = None
    # Until when a closed net can be reopened (services/net_reopen.py)
    reopen_until: Optional[datetime] = None
    # Reopened after closing (services/net_reopen.py), and when the log this one replaces was sent
    reopened_at: Optional[datetime] = None
    log_replaces_sent_at: Optional[datetime] = None
    log_revision: Optional[int] = None
    log_revision_at: Optional[datetime] = None
    # Net control was asked about long stays on this net, so the ones nobody
    # answered read "Not confirmed" (services/long_stays.py).
    long_stays_asked: bool = False
    cancelled_at: Optional[datetime] = None
    cancel_reason: Optional[str] = None
    created_at: datetime
    # Set while the net has an assigned NCS but none are actively present
    # (all away/not checked in); null otherwise. total_paused_seconds
    # accumulates each past paused window and is folded in at close.
    paused_at: Optional[datetime] = None
    total_paused_seconds: int = 0
    frequencies: List[FrequencyResponse] = []
    check_in_count: Optional[int] = None
    can_manage: bool = False  # True if current user can edit (owner, admin, or NCS)
    # Per-action permissions (see NetActions). An admin outside admin mode
    # gets a regular user's answers (app/admin_mode.py).
    actions: NetActions = NetActions()
    is_owner_or_ncs: bool = False  # True if user has non-admin access (owner/NCS/staff)
    current_user_ncs_eligible: bool = False  # True if checking in would auto-grant current user NCS (see permissions.is_eligible_for_ncs_auto_grant) — drives the NCS/Standard choice on the check-in prompt/dialog
    section_net: bool = False  # A section's net asks which county a check-in is for (services/section_check_ins.py). Only on GET /nets/{id}.
    current_user_logger_eligible: bool = False  # True if checking in would auto-grant current user LOGGER (see permissions.is_eligible_for_logger_self_grant) — drives the Logger choice on the check-in prompt/dialog
    user_attended: Optional[bool] = None  # True if current user checked into this net
    user_ran: Optional[bool] = None       # True if current user owned/ran this net
    # schedule_type of the template this net was created from ('ad_hoc',
    # 'one_time', 'daily', 'weekly', 'monthly', ...), or None if the net has
    # no template at all. Lets the frontend tell "this net will never recur"
    # (ad_hoc/one_time/None) apart from "this is one occurrence of an
    # ongoing schedule" without a second request — see NetViewHeader.tsx's
    # edit-net visibility and the post-close subscribe prompt in NetView.tsx.
    template_schedule_type: Optional[str] = None
    # False when the net is team only and the viewer is outside the team: the
    # server refuses their check-ins and chat (services/team_nets.py), and the
    # app says why. get_net and the net list compute it; the other responses
    # go to people running the net, who may always take part.
    may_take_part: bool = True
    # When this net will close itself if nothing resets the inactivity clock
    # first (routers/nets_core.py::get_net computes this via
    # services/net_closure.py::compute_auto_close_at). None whenever
    # auto_close_after_minutes is off, the net isn't ACTIVE, or this response
    # wasn't built with a value (only get_net computes it, not the list view).
    auto_close_at: Optional[datetime] = None
    # Whether the net has a drill plan (routers/drill_plans.py), so the
    # toolbar can offer it. Like auto_close_at, only get_net fills it in.
    has_drill_plan: bool = False
    has_distribution_list: bool = False
    # A demo net (Net.is_demo, services/demo_nets.py) and when the scheduler
    # deletes it: 24 hours after it closes, or after creation if it never runs.
    is_demo: bool = False
    delete_after: Optional[datetime] = None

    @classmethod
    def from_orm(cls, net, *, signed_in: bool, owner_callsign: str = None, owner_name: str = None, check_in_count: int = None, can_manage: bool = False, actions: dict = None, is_owner_or_ncs: bool = False, current_user_ncs_eligible: bool = False, current_user_logger_eligible: bool = False, ncs_callsign: str = None, ncs_name: str = None, user_attended: bool = None, user_ran: bool = None, template_schedule_type: str = None, auto_close_at: datetime = None, has_drill_plan: bool = False, team: TeamIdentity | None = None, may_take_part: bool = True, section_net: bool = False):
        import json
        from app.services.net_reopen import reopen_until
        data = {
            'id': net.id,
            'name': net.name,
            'team': team,
            'description': net.description,
            'info_url': net.info_url,
            'stream_url': net.stream_url,
            'script': net.script,
            'announcements': net.announcements,
            'status': net.status,
            'owner_id': net.owner_id,
            'owner_callsign': owner_callsign,
            'owner_name': owner_name,
            'ncs_callsign': ncs_callsign,
            'ncs_name': ncs_name,
            'logo_url': net.logo_url,
            'logo_accent_colors': logo_accent_colors(net.logo_url),
            'template_id': net.template_id,
            'active_frequency_id': net.active_frequency_id,
            'field_config': json.loads(net.field_config) if net.field_config else None,
            'ics309_enabled': net.ics309_enabled or False,
            'ics309_hide_muted_stations': net.ics309_hide_muted_stations if net.ics309_hide_muted_stations is not None else True,
            'propagation_logging_enabled': net.propagation_logging_enabled or False,
            'self_can_hear_enabled': net.self_can_hear_enabled if net.self_can_hear_enabled is not None else True,
            'coverage_excluded_frequency_ids': _parse_frequency_id_list(net.coverage_excluded_frequency_ids),
            'report_sections': parse_sections(net.report_sections),
            # signed_in is required (keyword-only) so no caller can forget
            # it: a guest gets each channel's role only, and no special
            # instructions (services/channel_plan.py::channel_plan_response).
            'ics205_enabled': bool(net.ics205_enabled),
            'ics205_special_instructions': net.ics205_special_instructions if signed_in else None,
            'channel_plan': channel_plan_response(net, net.frequencies, signed_in),
            'traffic_enabled': net.traffic_enabled if net.traffic_enabled is not None else True,
            'traffic_form_types': _parse_traffic_form_types(net.traffic_form_types),
            'traffic_strip_form_type': net.traffic_strip_form_type,
            'traffic_strip_template': net.traffic_strip_template,
            'mobile_priority_sort': net.mobile_priority_sort if net.mobile_priority_sort is not None else True,
            'chat_grace_period_minutes': net.chat_grace_period_minutes,
            'self_checkin_enabled': net.self_checkin_enabled if net.self_checkin_enabled is not None else True,
            'auto_lobby_minutes': net.auto_lobby_minutes,
            'auto_close_after_minutes': net.auto_close_after_minutes,
            'topic_of_week_enabled': net.topic_of_week_enabled or False,
            'topic_of_week_prompt': net.topic_of_week_prompt,
            'poll_enabled': net.poll_enabled or False,
            'poll_question': net.poll_question,
            'authenticated': net.authenticated or False,
            'participants_only': net.participants_only or False,
            'team_only': bool(net.team_only),
            # A group's address is for the people who can edit the net, not
            # every viewer (it would hand anyone a way to mail the group).
            'distribution_list': net.distribution_list if (actions or {}).get('edit') else None,
            # Whether there is one, for Email log again (net control can send
            # to it without being able to edit the net)
            # A demo net never mails its list (services/demo_nets.py).
            'has_distribution_list': bool(net.distribution_list) and signed_in and not getattr(net, 'is_demo', False),
            'scheduled_start_time': net.scheduled_start_time,
            'started_at': net.started_at,
            'closed_at': net.closed_at,
            'log_held_since': net.log_held_since,
            'log_sent_at': net.log_sent_at,
            'log_due_at': net.log_due_at,
            'reopen_until': reopen_until(net),
            'reopened_at': net.reopened_at,
            'log_replaces_sent_at': net.log_replaces_sent_at,
            'log_revision': net.log_revision,
            'log_revision_at': (net.log_revision_at or net.log_sent_at) if net.log_sent_at else None,
            'long_stays_asked': net.long_stays_asked_at is not None,
            'cancelled_at': net.cancelled_at,
            'cancel_reason': net.cancel_reason,
            'created_at': net.created_at,
            'paused_at': net.paused_at,
            'total_paused_seconds': net.total_paused_seconds or 0,
            'frequencies': [FrequencyResponse.model_validate(f) for f in net.frequencies],
            'check_in_count': check_in_count,
            'can_manage': can_manage,
            'actions': actions or {},
            'is_owner_or_ncs': is_owner_or_ncs,
            'current_user_ncs_eligible': current_user_ncs_eligible,
            'current_user_logger_eligible': current_user_logger_eligible,
            'section_net': section_net,
            'user_attended': user_attended,
            'user_ran': user_ran,
            'template_schedule_type': template_schedule_type,
            'may_take_part': may_take_part,
            'auto_close_at': auto_close_at,
            'has_drill_plan': has_drill_plan,
            'is_demo': bool(getattr(net, 'is_demo', False)),
            'delete_after': getattr(net, 'delete_after', None),
        }
        return cls(**data)

    class Config:
        from_attributes = True


# Net Template Schemas
class NetTemplateBase(BaseModel):
    name: str = Field(max_length=200, min_length=1)
    description: Optional[str] = Field(None, max_length=2000)
    info_url: Optional[str] = Field(None, max_length=500)
    stream_url: Optional[str] = Field(None, max_length=500)  # Default audio stream URL for nets created from this schedule
    script: Optional[str] = None  # Net script template
    announcements: Optional[str] = None  # Default announcements/traffic carried into nets from this schedule
    field_config: Optional[dict] = None
    schedule_type: Optional[str] = Field(default='ad_hoc')  # ad_hoc, daily, weekly, monthly
    schedule_config: Optional[dict] = Field(default_factory=dict)  # {day_of_week, week_of_month, time}
    fifth_week_user_id: Optional[int] = None
    # The 5th-week operator by callsign when they have no account yet; never
    # set together with fifth_week_user_id (services/callsign_people.py).
    fifth_week_callsign: Optional[str] = None
    ics309_enabled: bool = False  # Enable ICS-309 format for net close emails
    ics309_hide_muted_stations: bool = True  # Seeds Net.ics309_hide_muted_stations for nets created from this template
    propagation_logging_enabled: bool = False  # Seeds propagation_logging_enabled for nets created from this template
    self_can_hear_enabled: bool = True  # Seeds self_can_hear_enabled for nets created from this template
    coverage_excluded_frequency_ids: Optional[List[int]] = Field(None, max_length=50)  # Seeds the net's copy
    report_sections: Optional[ReportSectionList] = None  # Seeds the net's copy; see ReportSectionList
    # Seed the net's ICS-205 switch, block 5 and channel plan; see NetBase.
    ics205_enabled: bool = False
    ics205_special_instructions: Optional[Ics205Instructions] = None
    channel_plan: ChannelPlanList = []
    traffic_enabled: bool = False  # Seeds traffic_enabled for nets created from this template
    # Seed the three per-net traffic settings; same null semantics as NetBase.
    traffic_form_types: Optional[List[str]] = Field(None, max_length=50)
    traffic_strip_form_type: Optional[str] = Field(None, max_length=32)
    traffic_strip_template: Optional[str] = Field(None, max_length=10000)
    mobile_priority_sort: Optional[bool] = True
    chat_grace_period_minutes: Optional[int] = None
    self_checkin_enabled: Optional[bool] = True
    # Default minutes before the scheduled start to auto-open the lobby for nets
    # created from this schedule; null = disabled
    auto_lobby_minutes: Optional[int] = Field(None, ge=0, le=1440)
    # Default auto-close-on-inactivity minutes for nets created from this
    # schedule; null = disabled (the default)
    auto_close_after_minutes: Optional[int] = Field(None, ge=15, le=1440)
    # Topic of the Week / Poll features
    topic_of_week_enabled: Optional[bool] = False
    topic_of_week_prompt: Optional[str] = Field(None, max_length=500)
    poll_enabled: Optional[bool] = False
    poll_question: Optional[str] = Field(None, max_length=500)
    authenticated: Optional[bool] = False
    participants_only: Optional[bool] = False
    team_only: Optional[bool] = False  # Seeds Net.team_only; needs a team
    distribution_list: DistributionList = None  # Seeds Net.distribution_list


class NetTemplateCreate(NetTemplateBase):
    team_id: int | None = None
    frequency_ids: Optional[List[int]] = []
    owner_id: Optional[int] = None  # Admin can assign to another user


class NetTemplateUpdate(BaseModel):
    team_id: int | None = None
    name: Optional[str] = Field(None, max_length=200, min_length=1)
    description: Optional[str] = Field(None, max_length=2000)
    info_url: Optional[str] = Field(None, max_length=500)
    stream_url: Optional[str] = Field(None, max_length=500)
    script: Optional[str] = None
    announcements: Optional[str] = None
    field_config: Optional[dict] = None
    frequency_ids: Optional[List[int]] = None
    is_active: Optional[bool] = None
    schedule_type: Optional[str] = None
    schedule_config: Optional[dict] = None
    fifth_week_user_id: Optional[int] = None
    fifth_week_callsign: Optional[str] = None
    owner_id: Optional[int] = None  # Allow changing the owner (admin only or current owner)
    ics309_enabled: Optional[bool] = None
    ics309_hide_muted_stations: Optional[bool] = None
    propagation_logging_enabled: Optional[bool] = None
    self_can_hear_enabled: Optional[bool] = None
    coverage_excluded_frequency_ids: Optional[List[int]] = Field(None, max_length=50)
    # Applied by model_fields_set: an explicit null resets to "never set up".
    report_sections: Optional[ReportSectionList] = None
    ics205_enabled: Optional[bool] = None
    ics205_special_instructions: Optional[Ics205Instructions] = None
    # Same as NetUpdate.channel_plan. Save to Schedule sends it with the
    # net's frequency_ids; frequencies are one shared list, so the ids match.
    channel_plan: Optional[ChannelPlanList] = None
    traffic_enabled: Optional[bool] = None
    traffic_form_types: Optional[List[str]] = Field(None, max_length=50)
    traffic_strip_form_type: Optional[str] = Field(None, max_length=32)
    traffic_strip_template: Optional[str] = Field(None, max_length=10000)
    mobile_priority_sort: Optional[bool] = None
    chat_grace_period_minutes: Optional[int] = None
    self_checkin_enabled: Optional[bool] = None
    auto_lobby_minutes: Optional[int] = Field(None, ge=0, le=1440)
    auto_close_after_minutes: Optional[int] = Field(None, ge=15, le=1440)
    # Topic of the Week / Poll features
    topic_of_week_enabled: Optional[bool] = None
    topic_of_week_prompt: Optional[str] = Field(None, max_length=500)
    poll_enabled: Optional[bool] = None
    poll_question: Optional[str] = Field(None, max_length=500)
    authenticated: Optional[bool] = None
    participants_only: Optional[bool] = None
    team_only: Optional[bool] = None  # Needs a team; null leaves it
    distribution_list: DistributionList = None
    # What a skipped date does to the NCS rotation (services/skip_dates.py)
    rotation_skip_mode: Optional[Literal['sit_out', 'wait']] = None


class NetTemplateResponse(NetTemplateBase):
    team: TeamIdentity | None = None
    id: int
    owner_id: int
    owner_callsign: Optional[str] = None
    owner_name: Optional[str] = None
    fifth_week_user_callsign: Optional[str] = None
    fifth_week_user_name: Optional[str] = None
    fifth_week_has_account: bool = True
    # Uploaded via POST /templates/{id}/logo, not settable through
    # NetTemplateCreate/Update (mirrors User.avatar_url and NetResponse.logo_url).
    logo_url: Optional[str] = None
    logo_accent_colors: List[str] = []  # see NetResponse.logo_accent_colors
    is_active: bool
    created_at: datetime
    frequencies: List[FrequencyResponse] = []
    subscriber_count: int = 0
    is_subscribed: bool = False
    can_manage: bool = False  # True if current user can edit this template
    can_create_net: bool = False  # True if current user can create a net from this template (admin, owner, or NCS staff)
    # True owner/staff/rotation-member access, WITHOUT the admin blanket
    # bypass can_manage/can_create_net carry -- see permissions.py's
    # check_template_staff_access(). Mirrors NetResponse.is_owner_or_ncs;
    # used by the frontend's admin "View as Regular User" simulation.
    is_owner_or_staff: bool = False
    # The schedule's manager or an active co-manager, no admin bypass:
    # templates_core.may_administer_schedule, for the Merge and Delete buttons.
    is_owner_or_co_manager: bool = False
    rotation_skip_mode: str = 'sit_out'

    @classmethod
    def from_orm(cls, template, subscriber_count: int = 0, is_subscribed: bool = False, owner_callsign: str = None, owner_name: str = None, can_manage: bool = False, can_create_net: bool = False, is_owner_or_staff: bool = False, signed_in: bool = False, is_owner_or_co_manager: bool = False, team: TeamIdentity | None = None):
        import json
        data = {
            'id': template.id,
            'name': template.name,
            'team': team,
            'description': template.description,
            'info_url': template.info_url,
            'stream_url': template.stream_url,
            'script': template.script,
            'announcements': template.announcements,
            'owner_id': template.owner_id,
            'owner_callsign': owner_callsign,
            'owner_name': owner_name,
            'fifth_week_user_id': template.fifth_week_user_id,
            'fifth_week_callsign': template.fifth_week_callsign,
            'fifth_week_user_callsign': template.fifth_week_user.callsign if template.fifth_week_user else template.fifth_week_callsign,
            'fifth_week_user_name': public_display_name(template.fifth_week_user.name if template.fifth_week_user else None, signed_in),
            'fifth_week_has_account': template.fifth_week_callsign is None or not signed_in,
            'logo_url': template.logo_url,
            'logo_accent_colors': logo_accent_colors(template.logo_url),
            'field_config': json.loads(template.field_config) if template.field_config else None,
            'schedule_type': template.schedule_type,
            'schedule_config': json.loads(template.schedule_config) if template.schedule_config else {},
            'ics309_enabled': template.ics309_enabled or False,
            'ics309_hide_muted_stations': template.ics309_hide_muted_stations if template.ics309_hide_muted_stations is not None else True,
            'propagation_logging_enabled': template.propagation_logging_enabled or False,
            'self_can_hear_enabled': template.self_can_hear_enabled if template.self_can_hear_enabled is not None else True,
            'coverage_excluded_frequency_ids': _parse_frequency_id_list(template.coverage_excluded_frequency_ids),
            'report_sections': parse_sections(template.report_sections),
            'ics205_enabled': bool(template.ics205_enabled),
            'ics205_special_instructions': template.ics205_special_instructions if signed_in else None,
            'channel_plan': channel_plan_response(template, template.frequencies, signed_in),
            'traffic_enabled': template.traffic_enabled if template.traffic_enabled is not None else True,
            'traffic_form_types': _parse_traffic_form_types(template.traffic_form_types),
            'traffic_strip_form_type': template.traffic_strip_form_type,
            'traffic_strip_template': template.traffic_strip_template,
            'mobile_priority_sort': template.mobile_priority_sort if template.mobile_priority_sort is not None else True,
            'chat_grace_period_minutes': template.chat_grace_period_minutes,
            'self_checkin_enabled': template.self_checkin_enabled if template.self_checkin_enabled is not None else True,
            'auto_lobby_minutes': template.auto_lobby_minutes,
            'auto_close_after_minutes': template.auto_close_after_minutes,
            'topic_of_week_enabled': template.topic_of_week_enabled or False,
            'topic_of_week_prompt': template.topic_of_week_prompt,
            'poll_enabled': template.poll_enabled or False,
            'poll_question': template.poll_question,
            'authenticated': template.authenticated or False,
            'participants_only': template.participants_only or False,
            'team_only': bool(template.team_only),
            # Only for the people who can edit the schedule (see NetResponse)
            'distribution_list': template.distribution_list if can_manage else None,
            'is_active': template.is_active,
            'created_at': template.created_at,
            'frequencies': [FrequencyResponse.model_validate(f) for f in template.frequencies],
            'subscriber_count': subscriber_count,
            'is_subscribed': is_subscribed,
            'can_manage': can_manage,
            'can_create_net': can_create_net,
            'is_owner_or_staff': is_owner_or_staff,
            'is_owner_or_co_manager': is_owner_or_co_manager,
            'rotation_skip_mode': template.rotation_skip_mode or 'sit_out',
        }
        return cls(**data)

    class Config:
        from_attributes = True


class TemplateMergeRequest(BaseModel):
    """Request to merge multiple templates into a single target template"""
    target_template_id: int = Field(description="The template that will survive the merge")
    source_template_ids: List[int] = Field(min_length=1, description="Templates to merge into the target (will be deleted)")


class NetTemplateLinkRequest(BaseModel):
    """Request to attach (or detach) an existing net to a schedule/template"""
    template_id: Optional[int] = Field(None, description="Template to link this net to. Pass null to detach.")


class CreateNetFromTemplateRequest(BaseModel):
    """Optional override for the net's scheduled start time when creating from a template.

    Only meaningful for one-time schedules: daily/weekly/monthly templates compute
    their own next occurrence server-side, and ad-hoc templates have no start time
    at all. A one-time schedule has neither, so this is the only way to give its
    single net an official start time (and therefore an auto-lobby window).
    """
    scheduled_start_time: Optional[datetime] = None


class TemplateMergeConflict(BaseModel):
    """A field where the source template differs from the target"""
    field: str
    target_value: Optional[str] = None
    source_value: Optional[str] = None
    source_template_name: str
    source_template_id: Optional[int] = None


class ReportSectionInfo(BaseModel):
    """GET /report-sections: one optional section of the closing email
    (services/report_sections.py::REPORT_SECTIONS)."""
    key: str
    label: str
    help: str
    requires_any: List[str] = []
    legacy_plain: bool = False
    legacy_ics309: bool = False


class ClosingEmailPreviewRequest(BaseModel):
    """POST /nets/{id}/closing-email-preview and
    /templates/{id}/closing-email-preview: the sections to preview, null
    for a never-set-up net's email."""
    report_sections: Optional[ReportSectionList] = None


class ClosingEmailPreview(BaseModel):
    subject: str
    html: str
    format: Literal["plain", "ics309"]
    # "net": a real net's data; "example": made-up stations
    source: Literal["net", "example"]


class TemplateMergePreview(BaseModel):
    """Preview of what a merge operation will do"""
    target_template_id: int
    target_template_name: str
    source_templates: List[dict]  # [{id, name, net_count, subscriber_count}]
    total_nets_moved: int
    total_subscribers_moved: int
    total_staff_moved: int
    total_rotation_members_moved: int
    conflicts: List[TemplateMergeConflict] = []


class TemplateMergeResponse(BaseModel):
    """Result of a merge operation"""
    target_template_id: int
    nets_moved: int
    subscribers_moved: int
    staff_moved: int
    rotation_members_moved: int
    templates_deleted: int


class NetTemplateSubscriptionResponse(BaseModel):
    id: int
    template_id: int
    user_id: int
    subscribed_at: datetime

    class Config:
        from_attributes = True


class NetTemplateSubscriptionDetailResponse(NetTemplateSubscriptionResponse):
    user_email: Optional[EmailStr] = None
    user_name: Optional[str] = None
    user_callsign: Optional[str] = None

    @classmethod
    def from_orm_with_user(cls, subscription):
        return cls(
            id=subscription.id,
            template_id=subscription.template_id,
            user_id=subscription.user_id,
            subscribed_at=subscription.subscribed_at,
            user_email=subscription.user.email if subscription.user else None,
            user_name=subscription.user.name if subscription.user else None,
            user_callsign=subscription.user.callsign if subscription.user else None,
        )


# CheckIn Schemas
# How the radio was set up where the station is: part of the building, in a
# vehicle, brought and set up for the day, or carried.
RadioPlacement = Literal["installed", "mobile", "portable", "handheld"]
# Who a station on a section's net answered as (services/section_check_ins.py).
RepresentsAs = Literal["agency", "member", "iss", "general"]


class CheckInBase(BaseModel):
    callsign: str = Field(max_length=20, min_length=3, pattern=r'^[A-Z0-9/]+$')
    name: Optional[str] = Field(default='', max_length=100)
    location: Optional[str] = Field(default='', max_length=200)
    skywarn_number: Optional[str] = Field(None, max_length=50)
    weather_observation: Optional[str] = Field(None, max_length=2000)
    power_source: Optional[str] = Field(None, max_length=100)
    power: Optional[str] = Field(None, max_length=100)
    feedback: Optional[str] = Field(None, max_length=1000)
    notes: Optional[str] = Field(None, max_length=2000)
    relayed_by: Optional[str] = Field(None, max_length=50)
    operating_position: Optional[str] = Field(None, max_length=50)
    # The net's coverage site (CoverageSite) this row is at; see models.CheckIn.
    coverage_site_id: Optional[int] = None
    # The radio there. Its output is `power`.
    radio_placement: Optional[RadioPlacement] = None
    radio_model: Optional[str] = Field(None, max_length=100)
    # Topic of the Week / Poll responses
    topic_response: Optional[str] = Field(None, max_length=2000)
    poll_response: Optional[str] = Field(None, max_length=255)
    # The county or agency it is for, on a section's net. Ignored on any other.
    represents: Optional[str] = Field(None, max_length=200)
    represents_county_id: Optional[int] = None
    represents_as: Optional[RepresentsAs] = None
    represents_remote: Optional[bool] = None

    @field_validator('callsign')
    @classmethod
    def validate_callsign(cls, v: str) -> str:
        if not re.match(r'^[A-Z0-9/]+$', v):
            raise ValueError('Callsign must contain only uppercase letters, numbers, and forward slashes')
        return v


class CheckInCreate(CheckInBase):
    frequency_id: Optional[int] = None
    available_frequency_ids: Optional[List[int]] = Field(default_factory=list)
    custom_fields: Optional[dict] = Field(default_factory=dict, max_length=50)
    status: Optional[StationStatus] = None
    # Which role this self-check-in requests, when the caller is eligible for
    # one (see is_eligible_for_ncs_auto_grant / is_eligible_for_logger_self_grant
    # and check_ins.py's grant block). Ignored for staff-entered check-ins,
    # which never grant regardless of this value.
    #
    # Defaults to 'standard' (fail SAFE): omitting the field checks in as a
    # Standard participant. Becoming NCS or Logger requires this to be
    # explicitly set to that value -- an affirmative choice. This field used
    # to be a bool (check_in_as_standard, default True) with the same
    # fail-safe intent; that default was itself False until 2026-09-03, which
    # meant any caller that forgot to send the field requested NCS, and the
    # whole safety of the flow rested on ~7 scattered frontend literals
    # staying correct -- three of them (the initial check-in form state and
    # two form resets) were in fact still false, so an eligible operator
    # typing their own callsign into the inline check-in form was silently
    # made NCS (the same failure as the 2026-08-30 ME Dirigo Net incident,
    # through a different entry point). Keep the same discipline here: never
    # make anything other than 'standard' the default.
    # 'participant' is the explicit opposite: Check In as Participant, which
    # also steps the person down from an NCS or Logger role they already
    # hold on this net (assigned ahead of time by the rotation, say). Never
    # the default either: 'standard' leaves any role alone, so a recheck or
    # a client that omits the field can't strip someone's role.
    self_role_choice: Optional[Literal['standard', 'participant', 'ncs', 'logger']] = 'standard'
    # Only for a net closed to finish its log (Net.log_held_since): when the
    # station was on the net, from a paper log. Left out, nobody recorded the
    # time (CheckIn.time_not_recorded). Ignored on a running net, where a
    # check-in is always stamped as it happens.
    checked_in_at: Optional[datetime] = None
    # Given to the entry on the device that typed it. The same id sent again
    # (the connection dropped before the answer came) returns the check-in
    # already logged.
    client_id: Optional[str] = Field(None, min_length=8, max_length=36, pattern=r'^[A-Za-z0-9-]+$')
    # Only on an entry that waited for a connection: how long ago it was
    # typed (services/queued_check_ins.py).
    queued_seconds: Optional[float] = Field(None, ge=0, allow_inf_nan=False)

    # On CheckInCreate/CheckInUpdate only, never CheckInBase: CheckInResponse
    # inherits it, and a stored pre-rule value would then fail every read.
    @field_validator('skywarn_number')
    @classmethod
    def validate_skywarn_number(cls, v: Optional[str]) -> Optional[str]:
        return normalize_spotter_number(v)

    @field_validator('custom_fields')
    @classmethod
    def validate_custom_fields(cls, v: dict) -> dict:
        if not v:
            return v
        if len(v) > 50:
            raise ValueError('Maximum 50 custom fields allowed')
        for key, value in v.items():
            if not isinstance(key, str) or len(key) > 100:
                raise ValueError('Custom field keys must be strings with max 100 characters')
            if isinstance(value, str) and len(value) > 5000:
                raise ValueError('Custom field string values must be max 5000 characters')
            if not isinstance(value, (str, int, float, bool, type(None))):
                raise ValueError('Custom field values must be strings, numbers, booleans, or null')
        return v


class CheckInUpdate(BaseModel):
    callsign: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=200)
    location: Optional[str] = Field(None, max_length=200)
    status: Optional[StationStatus] = None
    skywarn_number: Optional[str] = Field(None, max_length=50)
    weather_observation: Optional[str] = Field(None, max_length=2000)
    power_source: Optional[str] = Field(None, max_length=100)
    power: Optional[str] = Field(None, max_length=100)
    feedback: Optional[str] = Field(None, max_length=1000)
    notes: Optional[str] = Field(None, max_length=2000)
    relayed_by: Optional[str] = Field(None, max_length=50)
    operating_position: Optional[str] = Field(None, max_length=50)
    coverage_site_id: Optional[int] = None
    radio_placement: Optional[RadioPlacement] = None
    radio_model: Optional[str] = Field(None, max_length=100)
    # The frequency the station checked in on. Sent as null, the check-in has
    # none recorded (In person always has none).
    frequency_id: Optional[int] = None
    available_frequency_ids: Optional[List[int]] = None
    custom_fields: Optional[dict] = None
    # Topic of the Week / Poll responses
    topic_response: Optional[str] = Field(None, max_length=2000)
    poll_response: Optional[str] = Field(None, max_length=255)
    hand_raised: Optional[bool] = None
    represents: Optional[str] = Field(None, max_length=200)
    represents_county_id: Optional[int] = None
    represents_as: Optional[RepresentsAs] = None
    represents_remote: Optional[bool] = None

    @field_validator('skywarn_number')
    @classmethod
    def validate_skywarn_number(cls, v: Optional[str]) -> Optional[str]:
        return normalize_spotter_number(v)


class CheckInResponse(CheckInBase):
    id: int
    net_id: int
    user_id: Optional[int] = None
    status: StationStatus
    frequency_id: Optional[int] = None
    available_frequencies: List[int] = Field(default_factory=list)
    custom_fields: Optional[dict] = Field(default_factory=dict)
    hand_raised: bool = False
    is_recheck: bool
    parent_check_in_id: Optional[int] = None
    checked_in_by_id: Optional[int] = None
    checked_in_at: datetime
    # Added to a held log with no time: show "Not recorded", not checked_in_at.
    time_not_recorded: bool = False
    in_person: bool = False
    checked_out_at: Optional[datetime] = None
    # Set by the server only (live_location_for_check_in), never accepted from
    # a client, so it can't disagree with the town shown in location.
    grid_square: Optional[str] = None
    avatar_url: Optional[str] = None
    # Authenticated nets (Net.authenticated) -- meaningless otherwise.
    identity_verified: bool = False
    identity_verified_at: Optional[datetime] = None
    # Whether the linked account has MFA enrolled, so the client can grey out
    # the verify action rather than offering it and failing. False (not just
    # absent) for guest/unlinked check-ins, which have no account to check.
    identity_verifiable: bool = False
    corrected: bool = False
    deleted: bool = False
    original_values: Optional[dict] = None

    class Config:
        from_attributes = True

    @classmethod
    def from_orm(cls, obj, redact: bool = False):
        import json
        from app.utils import get_avatar_url
        # Deserialize available_frequencies JSON field
        if hasattr(obj, 'available_frequencies') and obj.available_frequencies:
            try:
                obj.available_frequencies = json.loads(obj.available_frequencies) if isinstance(obj.available_frequencies, str) else obj.available_frequencies
            except (json.JSONDecodeError, TypeError):
                obj.available_frequencies = []
        else:
            obj.available_frequencies = []
        # Deserialize custom_fields JSON field
        if hasattr(obj, 'custom_fields') and obj.custom_fields:
            try:
                obj.custom_fields = json.loads(obj.custom_fields) if isinstance(obj.custom_fields, str) else obj.custom_fields
            except (json.JSONDecodeError, TypeError):
                obj.custom_fields = {}
        else:
            obj.custom_fields = {}
        # Attach avatar from associated user (guests have no user, so None)
        if obj.user:
            obj.avatar_url = get_avatar_url(
                getattr(obj.user, 'email', None),
                getattr(obj.user, 'avatar_url', None),
            )
        else:
            obj.avatar_url = None
        obj.identity_verifiable = bool(obj.user and getattr(obj.user, 'mfa_enabled', False))
        result = super().from_orm(obj)
        if redact:
            from app.utils import GUEST_REDACTED_CHECK_IN_FIELDS, redact_contact_info
            result = result.model_copy(update={
                **{f: redact_contact_info(getattr(result, f)) for f in GUEST_REDACTED_CHECK_IN_FIELDS},
                'custom_fields': {
                    k: (redact_contact_info(v) if isinstance(v, str) else v)
                    for k, v in (result.custom_fields or {}).items()
                },
            })
        return result


class CheckInDifference(BaseModel):
    """A queued entry's value that isn't what the log says. field: a check-in
    field, "status", or a custom field's name."""
    field: str
    logged: str
    entered: str


class CheckInCreated(CheckInResponse):
    """merged: the station was already logged, so a queued entry became part
    of that check-in (services/queued_check_ins.py)."""
    merged: bool = False
    differences: List[CheckInDifference] = Field(default_factory=list)



class ExpectedCodeResponse(BaseModel):
    """NCS/Logger-only: the station's currently-valid TOTP code(s), computed
    server-side. Never carries the secret itself."""
    enrolled: bool
    current_code: Optional[str] = None
    previous_code: Optional[str] = None


class VerifyIdentityRequest(BaseModel):
    verified: bool


# Custom Field Schemas
class CustomFieldBase(BaseModel):
    name: str = Field(max_length=100, min_length=1)
    field_type: str = Field(max_length=50, pattern=r'^(text|number|select|checkbox|radio|textarea|date|time)$')
    options: Optional[str] = Field(None, max_length=5000)


class CustomFieldCreate(CustomFieldBase):
    pass


class CustomFieldResponse(CustomFieldBase):
    id: int
    created_by_id: int
    created_at: datetime

    class Config:
        from_attributes = True


# Chat Message Schemas
# Length of the quoted-message preview carried on a reply. Long enough to
# recognize which message is being answered, short enough that a wall-of-text
# original doesn't dominate the reply that quotes it.
REPLY_PREVIEW_MAX_CHARS = 140


def decode_mentioned_user_ids(raw) -> List[int]:
    """ChatMessage.mentioned_user_ids is JSON-as-Text (same pattern as
    CheckIn.custom_fields). Rows written before migration 067, or by anything
    that ever wrote a non-list, decode to an empty list rather than raising:
    a mention is a highlight cue, never worth failing a message fetch over."""
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return []
    if not isinstance(parsed, list):
        return []
    return [value for value in parsed if isinstance(value, int)]


def build_reply_preview(parent, redact: bool = False) -> Optional[dict]:
    """Denormalized quote block for a reply, so the frontend never has to look
    the original message up separately. Returns None when the quoted message is
    gone (deleted, or a dangling id -- SQLite does not enforce the SET NULL),
    which the UI renders as a reply with no quote rather than an error."""
    if parent is None:
        return None
    from app.utils import guest_chat_text
    # A guest's copy of a quoted photo comes from its image row (needs
    # parent.images eager-loaded), the same as the message itself.
    text = (guest_chat_text(parent) if redact else parent.message) or ''
    if len(text) > REPLY_PREVIEW_MAX_CHARS:
        text = text[:REPLY_PREVIEW_MAX_CHARS] + '...'
    return {
        'id': parent.id,
        'callsign': chat_user_label(parent.user, parent.is_system),
        'message': text,
    }


def chat_user_label(user, is_system: bool = False) -> str:
    """The name chat shows for an account: its callsign, else a placeholder.
    Never an email address or a real name."""
    if user and user.callsign:
        return user.callsign
    return 'System' if is_system else 'Unknown'


def build_reaction_maps(reactions) -> tuple[dict, dict]:
    """Group ChatReaction rows into (reactions, reactors), both keyed by emoji
    and in the same order: reactions is a list of user_ids, reactors the
    matching callsigns. The one builder for the REST response and the
    chat_reaction broadcast, so the two cannot disagree. Each row's `user`
    must be eager-loaded."""
    ids: dict = {}
    names: dict = {}
    for r in reactions or []:
        ids.setdefault(r.emoji, []).append(r.user_id)
        names.setdefault(r.emoji, []).append(chat_user_label(r.user))
    return ids, names


class ChatMessageCreate(BaseModel):
    message: str = Field(max_length=5000, min_length=1)
    reply_to_message_id: Optional[int] = None


class ChatMessageEdit(BaseModel):
    message: str = Field(max_length=5000, min_length=1)


class ChatMuteCreate(BaseModel):
    muted_user_id: int


class ChatMuteResponse(BaseModel):
    """A personal, per-net chat mute. `callsign` is denormalized at read time
    so the client never needs a second lookup to render the manage-mutes list."""
    muted_user_id: int
    callsign: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ChatNetMuteCreate(BaseModel):
    muted_user_id: int


class ChatNetMuteResponse(BaseModel):
    """A net-wide, staff-applied chat mute. Unlike ChatMuteResponse this
    carries who applied it, since the audit trail is part of the feature
    (any NCS/Logger can see who muted whom and lift it, not just the one
    who applied it)."""
    muted_user_id: int
    callsign: Optional[str] = None
    applied_by_user_id: int
    applied_by_callsign: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ChatImageUploadResponse(BaseModel):
    id: int
    image_url: str
    thumb_url: str
    width: int
    height: int
    size_bytes: int
    marker: str


class ChatMessageResponse(BaseModel):
    id: int
    net_id: int
    user_id: Optional[int] = None
    callsign: Optional[str] = None
    message: str
    is_system: bool = False
    created_at: datetime
    edited_at: Optional[datetime] = None
    reactions: dict = {}  # emoji -> list of user_ids
    reactors: dict = {}  # emoji -> callsigns, same order as reactions[emoji]
    avatar_url: Optional[str] = None
    mentioned_user_ids: List[int] = []
    reply_to_message_id: Optional[int] = None
    reply_to: Optional[dict] = None  # {id, callsign, message} preview of the quoted message

    class Config:
        from_attributes = True

    @classmethod
    def from_orm(cls, obj, redact: bool = False):
        from app.utils import get_avatar_url, guest_chat_text
        # emoji -> user_ids, and emoji -> callsigns in the same order
        reactions, reactors = build_reaction_maps(getattr(obj, 'reactions', None))

        # Compute avatar URL from user relationship (None for system messages)
        avatar_url = None
        if obj.user and not (hasattr(obj, 'is_system') and obj.is_system):
            avatar_url = get_avatar_url(
                getattr(obj.user, 'email', None),
                getattr(obj.user, 'avatar_url', None),
            )

        # Include callsign from user relationship
        data = {
            'id': obj.id,
            'net_id': obj.net_id,
            'user_id': obj.user_id,
            'callsign': chat_user_label(obj.user, obj.is_system),
            'message': guest_chat_text(obj) if redact else obj.message,
            'is_system': obj.is_system if hasattr(obj, 'is_system') else False,
            'created_at': obj.created_at,
            'edited_at': getattr(obj, 'edited_at', None),
            'reactions': reactions,
            'reactors': reactors,
            'avatar_url': avatar_url,
            'mentioned_user_ids': decode_mentioned_user_ids(getattr(obj, 'mentioned_user_ids', None)),
            'reply_to_message_id': getattr(obj, 'reply_to_message_id', None),
            'reply_to': build_reply_preview(getattr(obj, 'reply_to', None), redact=redact),
        }
        return cls(**data)


class NetToolbarCounts(BaseModel):
    earlier: int = 0
    grouped: int = 0
    never_switched: int = 0


# Authentication Schemas
class Token(BaseModel):
    access_token: str
    token_type: str
    user: OwnUserResponse


class MagicLinkRequest(BaseModel):
    email: EmailStr
    # Where the emailed link lands after sign-in (a path in this app), so a
    # visitor who had to sign in first, e.g. from a schedule's subscribe
    # link, returns to what they were doing instead of the dashboard.
    redirect: Optional[str] = None

    @field_validator('email')
    @classmethod
    def normalize_email_field(cls, v: str) -> str:
        return normalize_email(v)

    @field_validator('redirect')
    @classmethod
    def validate_redirect(cls, v: Optional[str]) -> Optional[str]:
        return safe_redirect_path(v)


class MagicLinkResend(BaseModel):
    token: str = Field(max_length=500)
    # Carried over from the expired link's own URL so the replacement lands
    # in the same place.
    redirect: Optional[str] = None

    @field_validator('redirect')
    @classmethod
    def validate_redirect(cls, v: Optional[str]) -> Optional[str]:
        return safe_redirect_path(v)


class MagicLinkVerify(BaseModel):
    token: str
    # Only consulted when the account is an admin without MFA satisfied yet
    # (see routers/auth.py::_resolve_mfa) -- the magic-link token itself is
    # not consumed until MFA passes, so a code-less first attempt doesn't
    # burn the single-use link.
    totp_code: Optional[str] = None


# Password login accepts either a callsign or an email in one field,
# disambiguated by the presence of "@" (see routers/auth.py::_find_by_identifier).
class PasswordLoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    totp_code: Optional[str] = None


# Discriminated result of a login attempt (password or magic-link). "ok"
# carries a normal session token. "mfa_required" means the first factor
# succeeded but a TOTP/backup code is still needed -- resubmit the same
# request with totp_code filled in. "mfa_setup_required" means the account
# is an admin without MFA enrolled yet; a token IS issued, but it only
# reaches /auth/me and /auth/mfa/setup/* until enrollment completes (see
# app.dependencies.get_admin_user).
class LoginResult(BaseModel):
    login_status: Literal["ok", "mfa_required", "mfa_setup_required"]
    access_token: Optional[str] = None
    token_type: Optional[str] = None
    user: Optional[OwnUserResponse] = None


class PasswordSetRequest(BaseModel):
    # Omitted only when the account has no password yet; required to change
    # an existing one.
    current_password: Optional[str] = Field(None, max_length=128)
    new_password: str = Field(min_length=12, max_length=72)

    @field_validator('new_password')
    @classmethod
    def _check_password_strength(cls, v: str) -> str:
        error = validate_password_strength(v)
        if error:
            raise ValueError(error)
        return v


class AdminPasswordResetResult(BaseModel):
    temporary_password: str


class AccountMergeRequest(BaseModel):
    """Merge account source_id into the account in the path (admin)."""
    source_id: int
    mfa_code: str = Field(min_length=1, max_length=32)
    # Which account each profile value comes from (account_merge.CHOOSABLE_FIELDS);
    # a field left out keeps the kept account's value, its blanks filled.
    choices: Dict[str, Literal["source", "target"]] = Field(default_factory=dict)


class AccountMergeSide(BaseModel):
    id: int
    email: str
    callsign: Optional[str] = None
    name: Optional[str] = None
    gmrs_callsign: Optional[str] = None
    location: Optional[str] = None
    skywarn_number: Optional[str] = None
    website_url: Optional[str] = None
    timezone: Optional[str] = None
    created_at: Optional[datetime] = None
    last_active: Optional[datetime] = None


class AccountMergeItem(BaseModel):
    label: str
    count: int


class DuplicateAccountPair(BaseModel):
    """Two accounts that are probably one operator (services/account_duplicates.py)."""
    user_ids: List[int]
    reasons: List[str]
    keep_id: int  # the suggested account to merge into


class AccountMergePreview(BaseModel):
    """What a merge would do: everything listed moves from source to target."""
    source: AccountMergeSide
    target: AccountMergeSide
    moves: List[AccountMergeItem]


class MfaSetupStartResult(BaseModel):
    secret: str
    otpauth_url: str
    qr_code_data_uri: str


class MfaSetupConfirmRequest(BaseModel):
    totp_code: str = Field(min_length=6, max_length=10)


class MfaSetupConfirmResult(BaseModel):
    backup_codes: List[str]


class MfaReplaceStartRequest(BaseModel):
    # Proven by account password, not a TOTP code -- this flow exists
    # specifically for "I lost the device with the old code."
    password: str = Field(min_length=1, max_length=128)


class AdminModeRequest(BaseModel):
    """A two-factor code, or a backup code, to open admin mode."""
    totp_code: str = Field(min_length=6, max_length=20)


class AdminModeStatus(BaseModel):
    admin_mode_open: bool
    admin_mode_closes_at: Optional[datetime] = None
    # Set when the request's token had no session id (issued before admin
    # mode existed): the app must switch to this token, which carries the
    # session the admin mode was opened for.
    access_token: Optional[str] = None


class MfaDisableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class EmailChangeRequest(BaseModel):
    new_email: EmailStr
    # Required when the account has two-factor turned on, so a signed-in
    # browser left open can't move the account to someone else's mailbox.
    totp_code: Optional[str] = Field(None, max_length=32)

    @field_validator('new_email')
    @classmethod
    def normalize_email_field(cls, v: str) -> str:
        return normalize_email(v)


class EmailChangeConfirm(BaseModel):
    token: str = Field(min_length=1, max_length=1000)


class BackupEmailAction(BaseModel):
    """Add, remove, or make primary one backup sign-in address."""
    email: EmailStr
    # Required when the account has two-factor turned on, as for an email
    # change: each of these changes who can sign in.
    totp_code: Optional[str] = Field(None, max_length=32)

    @field_validator('email')
    @classmethod
    def normalize_email_field(cls, v: str) -> str:
        return normalize_email(v)


class BackupEmailEntry(BaseModel):
    id: int
    email: str
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class AccountEmailsResponse(BaseModel):
    """The addresses an account signs in with."""
    primary: str
    backups: List[BackupEmailEntry]
    max_backups: int


# App Settings Schemas
class FieldConfigItem(BaseModel):
    enabled: bool = True
    required: bool = False
    label: Optional[str] = None


HEX_COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')


class CustomThemeVariant(BaseModel):
    primary: str
    secondary: str
    background: str
    paper: str

    @field_validator('primary', 'secondary', 'background', 'paper')
    @classmethod
    def validate_hex(cls, v: str) -> str:
        if not HEX_COLOR_RE.match(v):
            raise ValueError(f'"{v}" is not a valid 6-digit hex color')
        return v


class CustomTheme(BaseModel):
    """Admin-defined instance theme (Admin -> Branding). A single site-wide
    slot, not per-user-created - mirrors frontend/src/theme/themes.ts's
    ThemeDefinition shape so it can be injected as a 6th swatch at runtime."""
    name: str = Field(default='Custom', max_length=50)
    light: CustomThemeVariant
    dark: CustomThemeVariant


class AppSettingsResponse(BaseModel):
    default_field_config: dict
    field_labels: dict
    # The address the app's email comes from (SMTP_FROM_EMAIL), for the
    # Distribution list note: a group has to accept mail from it.
    email_from_address: Optional[str] = None
    # Schedule creation limits
    schedule_min_account_age_days: int = 7
    schedule_min_net_participations: int = 1
    schedule_max_per_day: int = 5
    # Session settings
    session_lifetime_days: int = 90
    session_rolling_renewal: bool = True
    # Maintenance banner
    maintenance_banner_enabled: bool = False
    maintenance_banner_message: Optional[str] = None
    maintenance_banner_dismissible: bool = True
    maintenance_banner_scheduled_start: Optional[datetime] = None
    maintenance_banner_scheduled_end: Optional[datetime] = None
    # Theming
    default_theme: str = 'ectlogger-blue'
    # Branding
    default_color_mode: Literal['light', 'dark'] = 'light'
    custom_theme: Optional[CustomTheme] = None
    custom_logo_url: Optional[str] = None
    # Avatars — when false no Gravatar URL is issued, so no browser contacts
    # gravatar.com. Uploaded profile photos are unaffected.
    gravatar_enabled: bool = True
    # Fill in new stations from HamDB.org (services/hamdb.py)
    hamdb_lookup_enabled: bool = False
    # Security alerts (app/security_alerts.py)
    signin_alert_enabled: bool = True
    signin_alert_threshold: int = 5
    signin_alert_window_minutes: int = 15
    mute_alert_enabled: bool = True
    mute_alert_threshold: int = 3
    mute_alert_window_days: int = 30

    class Config:
        from_attributes = True


class AppSettingsUpdate(BaseModel):
    default_field_config: Optional[dict] = None
    field_labels: Optional[dict] = None
    # Schedule creation limits
    schedule_min_account_age_days: Optional[int] = None
    schedule_min_net_participations: Optional[int] = None
    schedule_max_per_day: Optional[int] = None
    # Session settings
    session_lifetime_days: Optional[int] = None
    session_rolling_renewal: Optional[bool] = None
    # Maintenance banner
    maintenance_banner_enabled: Optional[bool] = None
    maintenance_banner_message: Optional[str] = None
    maintenance_banner_dismissible: Optional[bool] = None
    maintenance_banner_scheduled_start: Optional[datetime] = None
    maintenance_banner_scheduled_end: Optional[datetime] = None
    # Theming
    default_theme: Optional[str] = None
    # Branding (custom_logo_url is not settable here - it's only ever written
    # by the dedicated upload/delete endpoints in routers/settings.py, which
    # validate and save the actual file)
    default_color_mode: Optional[Literal['light', 'dark']] = None
    custom_theme: Optional[CustomTheme] = None
    # Avatars
    gravatar_enabled: Optional[bool] = None
    # Callsign lookup
    hamdb_lookup_enabled: Optional[bool] = None
    # Security alerts
    signin_alert_enabled: Optional[bool] = None
    signin_alert_threshold: Optional[int] = Field(None, ge=1, le=50)
    signin_alert_window_minutes: Optional[int] = Field(None, ge=1, le=1440)
    mute_alert_enabled: Optional[bool] = None
    mute_alert_threshold: Optional[int] = Field(None, ge=1, le=100)
    mute_alert_window_days: Optional[int] = Field(None, ge=1, le=365)

    @field_validator('default_theme')
    @classmethod
    def validate_default_theme(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in VALID_THEME_KEYS:
            raise ValueError(f'"{v}" is not a recognized theme')
        return v


# Field Definition Schemas
class FieldDefinitionBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=50, pattern=r'^[a-z][a-z0-9_]*$')
    label: str = Field(..., min_length=1, max_length=100)
    field_type: str = Field(default='text', pattern=r'^(text|textarea|number|select|checkbox)$')
    options: Optional[List[str]] = None  # For select type
    placeholder: Optional[str] = Field(None, max_length=200)
    default_enabled: bool = False
    default_required: bool = False
    sort_order: int = Field(default=100, ge=0)
    # Rejects a submitted value that looks like a URL/email for this field.
    # On by default -- see models.FieldDefinition.spam_guard_enabled.
    spam_guard_enabled: bool = True


class FieldDefinitionCreate(FieldDefinitionBase):
    pass


class FieldDefinitionUpdate(BaseModel):
    label: Optional[str] = Field(None, min_length=1, max_length=100)
    field_type: Optional[str] = Field(None, pattern=r'^(text|textarea|number|select|checkbox)$')
    options: Optional[List[str]] = None
    placeholder: Optional[str] = Field(None, max_length=200)
    default_enabled: Optional[bool] = None
    default_required: Optional[bool] = None
    is_archived: Optional[bool] = None
    sort_order: Optional[int] = Field(None, ge=0)
    spam_guard_enabled: Optional[bool] = None


class FieldDefinitionResponse(BaseModel):
    id: int
    name: str
    label: str
    field_type: str
    options: Optional[List[str]] = None
    placeholder: Optional[str] = None
    default_enabled: bool
    default_required: bool
    is_builtin: bool
    is_archived: bool
    sort_order: int
    spam_guard_enabled: bool
    created_at: datetime


    class Config:
        from_attributes = True

    @classmethod
    def from_orm(cls, field):
        import json
        return cls(
            id=field.id,
            name=field.name,
            label=field.label,
            field_type=field.field_type,
            options=json.loads(field.options) if field.options else None,
            placeholder=field.placeholder,
            default_enabled=field.default_enabled,
            default_required=field.default_required,
            is_builtin=field.is_builtin,
            is_archived=field.is_archived,
            sort_order=field.sort_order,
            spam_guard_enabled=field.spam_guard_enabled,
            created_at=field.created_at,
        )


# NCS Rotation Schemas
class NCSRotationMemberBase(BaseModel):
    # None for an operator added by callsign who has no account yet.
    user_id: Optional[int] = None
    position: int
    is_active: bool = True


class PersonRef(BaseModel):
    """Names an operator: an account, or a callsign that has no account yet.

    Exactly one of the two. A callsign that belongs to an account resolves to
    that account (services/callsign_people.py::resolve_person)."""
    user_id: Optional[int] = None
    callsign: Optional[str] = Field(None, max_length=20)


class PlaceholderInvite(PersonRef):
    """PersonRef plus an optional address to invite a callsign-only operator at."""
    invite_email: Optional[EmailStr] = None

    @field_validator('invite_email')
    @classmethod
    def normalize_invite_email(cls, v):
        return normalize_email(v) if v else v


class NCSRotationMemberCreate(PlaceholderInvite):
    pass


class NCSRotationMemberReorder(BaseModel):
    """Request body for reordering rotation members"""
    member_ids: List[int]


class NCSRotationMemberResponse(NCSRotationMemberBase):
    id: int
    template_id: int
    created_at: datetime
    # User info for display. No email address: this list is public (guests
    # can open a schedule's Staff view), see from_orm_with_user.
    user_name: Optional[str] = None
    user_callsign: Optional[str] = None
    # False for an operator added by callsign who has no account yet.
    has_account: bool = True
    # Callsign-only entry whose callsign now belongs to an account the manager
    # can link by hand (the claim was held: see callsign_people.py).
    account_available: bool = False

    class Config:
        from_attributes = True

    @classmethod
    def from_orm_with_user(cls, member, signed_in: bool, account_available: bool = False):
        """``signed_in`` has no default on purpose: every caller must say who
        is looking, and a guest gets only the first name (public_display_name)."""
        return cls(
            id=member.id,
            template_id=member.template_id,
            user_id=member.user_id,
            position=member.position,
            is_active=member.is_active,
            created_at=member.created_at,
            user_name=public_display_name(member.user.name if member.user else None, signed_in),
            user_callsign=member.user.callsign if member.user else member.callsign,
            # Whether an entry has an account is for signed-in viewers only.
            has_account=member.user_id is not None or not signed_in,
            account_available=account_available and signed_in,
        )


class NCSScheduleOverrideCreate(BaseModel):
    scheduled_date: datetime
    # Neither set = cancel the net. replacement_callsign names an operator
    # with no account yet (resolved to an account when it has one).
    replacement_user_id: Optional[int] = None
    replacement_callsign: Optional[str] = Field(None, max_length=20)
    reason: Optional[str] = Field(None, max_length=500)
    # Move the replaced operator and everyone after down one date. Ignored
    # for a cancel, which follows the schedule's rotation_skip_mode.
    shifts_rotation: bool = False
    # Trade one for one: the later date the replacement is on duty, which the
    # operator they replaced takes.
    trade_date: Optional[datetime] = None


class NCSRotationStartUpdate(BaseModel):
    # The local date the current order begins; null = the next net.
    start_date: Optional[date] = None


class NCSScheduleOverrideResponse(BaseModel):
    id: int
    template_id: int
    scheduled_date: datetime
    original_user_id: Optional[int]
    replacement_user_id: Optional[int]
    reason: Optional[str]
    created_by_id: Optional[int]
    created_at: datetime
    # User info for display
    original_user_name: Optional[str] = None
    original_user_callsign: Optional[str] = None
    replacement_user_name: Optional[str] = None
    replacement_user_callsign: Optional[str] = None
    is_cancellation: bool = False
    shifts_rotation: bool = False
    trade_date: Optional[datetime] = None

    class Config:
        from_attributes = True

    @classmethod
    def from_orm_with_users(cls, override, signed_in: bool):
        """Public list; a guest gets first names only (see NCSRotationMemberResponse)."""
        return cls(
            id=override.id,
            template_id=override.template_id,
            scheduled_date=override.scheduled_date,
            original_user_id=override.original_user_id,
            replacement_user_id=override.replacement_user_id,
            reason=override.reason,
            shifts_rotation=override.shifts_rotation,
            trade_date=override.trade_date,
            created_by_id=override.created_by_id,
            created_at=override.created_at,
            original_user_name=public_display_name(override.original_user.name if override.original_user else None, signed_in),
            original_user_callsign=override.original_user.callsign if override.original_user else override.original_callsign,
            replacement_user_name=public_display_name(override.replacement_user.name if override.replacement_user else None, signed_in),
            replacement_user_callsign=override.replacement_user.callsign if override.replacement_user else override.replacement_callsign,
            is_cancellation=override.replacement_user_id is None and not override.replacement_callsign,
        )


class NCSScheduleEntry(BaseModel):
    """A single entry in the computed NCS schedule"""
    date: datetime
    user_id: Optional[int]
    user_name: Optional[str]
    user_callsign: Optional[str]
    # False when the operator on duty was added by callsign and has no
    # account yet: they get no reminder email, and the role on the net is
    # credit only (NetCallsignRole). A slot is staffed when user_id or
    # user_callsign is set (see is_staffed).
    has_account: bool = True
    is_override: bool = False
    is_fifth_week: bool = False
    is_cancelled: bool = False
    override_reason: Optional[str] = None
    override_id: Optional[int] = None  # ID of the override, if this is an override
    shifts_rotation: bool = False  # The override moved everyone after it down one date
    trade_date: Optional[datetime] = None  # The other date, when the override is half of a trade
    # A skip date or a cancelled net (services/skip_dates.py), with its label.
    # is_cancelled is also True, so code that only asks "is anyone on duty"
    # treats it like a rotation cancel.
    is_skipped: bool = False
    skip_label: Optional[str] = None

    @property
    def is_staffed(self) -> bool:
        return not self.is_cancelled and bool(self.user_id or self.user_callsign)


class NCSScheduleResponse(BaseModel):
    """Response containing the computed NCS schedule for multiple dates"""
    template_id: int
    fifth_week_user_id: Optional[int] = None
    fifth_week_user_callsign: Optional[str] = None
    fifth_week_user_name: Optional[str] = None
    fifth_week_has_account: bool = True
    schedule: List[NCSScheduleEntry]
    rotation_members: List[NCSRotationMemberResponse]
    # The date a new order begins, while it is still to come.
    rotation_start_date: Optional[date] = None


# ========== SKIP DATES (services/skip_dates.py) ==========

SkipRuleKind = Literal['date', 'yearly', 'nth_weekday', 'weekday_before']


class ScheduleSkipDateIn(BaseModel):
    """One skip rule, for add and edit. Only the fields its rule uses are
    kept; the others are stored as null."""
    label: str = Field(min_length=1, max_length=LABEL_MAX_LENGTH)
    rule: SkipRuleKind
    on_date: Optional[date] = None
    month: Optional[int] = None
    day: Optional[int] = None
    weekday: Optional[int] = None
    nth: Optional[int] = None

    @field_validator('label')
    @classmethod
    def _plain_label(cls, value: str) -> str:
        # Plain text on one line: it shows on the calendar and the rotation.
        value = ' '.join(value.split())
        if not value:
            raise ValueError('Give the date a name.')
        return value

    @model_validator(mode='after')
    def _valid_rule(self):
        validate_rule(self.rule, self.on_date, self.month, self.day, self.weekday, self.nth)
        for key, value in normalized_fields(
            self.rule, self.on_date, self.month, self.day, self.weekday, self.nth
        ).items():
            setattr(self, key, value)
        return self


class ScheduleSkipDateResponse(BaseModel):
    id: int
    template_id: int
    label: str
    rule: str
    on_date: Optional[date] = None
    month: Optional[int] = None
    day: Optional[int] = None
    weekday: Optional[int] = None
    nth: Optional[int] = None
    # Every date the rule lands on in the next 12 months, and which of those
    # are days the schedule meets.
    next_dates: List[date] = []
    skipped_net_dates: List[date] = []


class ScheduleSkipDatesResponse(BaseModel):
    template_id: int
    rotation_skip_mode: str = 'sit_out'
    can_edit: bool = False
    skip_dates: List[ScheduleSkipDateResponse] = []


class ScheduleSkipDatesCopyRequest(BaseModel):
    from_template_id: int


class CalendarFeedResponse(BaseModel):
    enabled: bool
    # Active schedules the owner subscribes to: the feed is empty at 0.
    subscribed_schedules: int = 0
    url: Optional[str] = None
    webcal_url: Optional[str] = None
    created_at: Optional[datetime] = None
    last_fetched_at: Optional[datetime] = None

    @field_validator("created_at", "last_fetched_at")
    @classmethod
    def utc_timestamp(cls, value):
        # SQLite returns the stored UTC instant without its timezone.
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


class CalendarOccurrence(BaseModel):
    """One net on the Schedule page's month calendar.

    ``source`` says where it came from: ``"net"`` is a real Net row (what actually
    happened, or a net already created for an upcoming slot); ``"projected"`` is a
    future slot computed from the schedule's recurrence that has no Net row yet.
    Projections never fall before the current moment. ``start`` is timezone-aware
    UTC; the page places it on a day in the viewer's own timezone.
    """
    source: str
    team_id: int | None = Field(default=None, exclude=True)
    start: datetime
    name: str
    template_id: Optional[int] = None
    net_id: Optional[int] = None
    status: Optional[str] = None  # NetStatus value; None for a projection
    started_at: Optional[datetime] = None
    is_cancelled: bool = False
    cancel_reason: Optional[str] = None
    # A skip date (services/skip_dates.py); is_cancelled is also True and
    # cancel_reason holds the skip date's label.
    is_skipped: bool = False
    is_override: bool = False
    is_fifth_week: bool = False
    ncs_callsign: Optional[str] = None
    check_in_count: Optional[int] = None
    # Net rows only: what a net with no schedule needs for its own details.
    description: Optional[str] = None
    owner_callsign: Optional[str] = None
    frequencies: List[FrequencyResponse] = []


# Template Staff Schemas (separate from rotation)
class TemplateStaffCreate(PlaceholderInvite):
    """Request to add a staff member: an account, or a callsign with no
    account yet (optionally with an address to invite them at)."""


class NetBlockCreate(BaseModel):
    """Remove the station on this check-in from the net and block it."""
    check_in_id: int


class NetBlockResponse(BaseModel):
    id: int
    net_id: int
    callsign: str
    user_id: Optional[int] = None
    blocked_by_callsign: Optional[str] = None
    created_at: Optional[datetime] = None


class TemplateStaffResponse(BaseModel):
    """Response for a template staff member"""
    id: int
    template_id: int
    user_id: Optional[int] = None
    is_active: bool
    is_co_manager: bool = False
    has_account: bool = True
    account_available: bool = False
    # Callsign-only entries: whether a sign-up invite went out. Signed-in
    # viewers only; the address itself is never returned.
    invited: bool = False
    # With account_available: who a Link would connect, so the manager can
    # check it's really them (name and a masked address). Team managers only.
    available_account_name: Optional[str] = None
    available_account_email: Optional[str] = None
    created_at: datetime
    # User info for display. No email address: this list is public (guests
    # can open a schedule's Staff view); the avatar URL is resolved server-side.
    user_name: Optional[str] = None
    user_callsign: Optional[str] = None
    avatar_url: Optional[str] = None

    class Config:
        from_attributes = True

    @classmethod
    def from_orm_with_user(cls, staff, signed_in: bool, account_available: bool = False, invited: bool = False,
                           available_account=None):
        """A guest gets only the first name (public_display_name).
        `available_account` is set by the router only for a team manager."""
        from app.utils import get_avatar_url
        from app.utils import mask_email
        show_account = available_account is not None and account_available and signed_in
        return cls(
            id=staff.id,
            template_id=staff.template_id,
            user_id=staff.user_id,
            is_active=staff.is_active,
            is_co_manager=getattr(staff, 'is_co_manager', False),
            created_at=staff.created_at,
            user_name=public_display_name(staff.user.name if staff.user else None, signed_in),
            user_callsign=staff.user.callsign if staff.user else staff.callsign,
            has_account=staff.user_id is not None or not signed_in,
            account_available=account_available and signed_in,
            invited=invited and signed_in,
            available_account_name=available_account.name if show_account else None,
            available_account_email=mask_email(available_account.email) if show_account else None,
            avatar_url=get_avatar_url(
                staff.user.email if staff.user else None,
                getattr(staff.user, 'avatar_url', None) if staff.user else None,
            ),
        )


# Statistics Schemas

class TimeSeriesDataPoint(BaseModel):
    """A single data point for time-series charts"""
    label: str  # Display label (e.g., "11/30", "2024-W48")
    value: int  # The count/value
    date: str  # ISO date string for reference


# ========== Check-In Map Schemas ==========

class CheckInMapDataPoint(BaseModel):
    """A geographic region with aggregated check-in count for the statistics map.
    Locations are coarsened to 4-char Maidenhead grid squares (~100km) or
    state/province centroids to protect individual privacy."""
    region: str  # 4-char grid square (e.g., "FN43") or state/province code
    latitude: float
    longitude: float
    count: int


class CheckInMapResponse(BaseModel):
    """Response for the check-in geographic distribution map"""
    regions: List[CheckInMapDataPoint]
    total_locations: int  # Number of distinct raw locations parsed


class TopOperator(BaseModel):
    """Top operator by check-in count, with tie-breaking by earliest check-in"""
    callsign: str
    check_in_count: int
    first_check_in: datetime  # Used for tie-breaking - earlier check-in wins


class NetParticipation(BaseModel):
    """User's participation in a specific net"""
    net_id: int
    net_name: str
    template_id: Optional[int] = None
    check_in_count: int
    first_check_in: datetime
    last_check_in: datetime


class NcsNetEntry(BaseModel):
    """A net where the user ran as NCS"""
    net_id: int
    net_name: str
    started_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None


class CheckInsByNet(BaseModel):
    """Check-in count for a net (used in favorites)"""
    net_id: int
    net_name: str
    count: int


class TrafficHandledEntry(BaseModel):
    """One row of a user's "traffic handled" drill-down (see ActivityTab.tsx's
    traffic drill-down, following the same DrillDownTable contract as
    nets_as_ncs_list). One row per distinct form the user has any
    traffic_log_entries row on, with the most recent action they logged for
    it. Never carries the message body -- only promoted Form columns."""
    form_id: int
    net_id: Optional[int] = None
    net_name: Optional[str] = None
    form_type: str
    message_number: Optional[str] = None
    action: TrafficAction
    occurred_at: datetime


class TopNetEntry(BaseModel):
    """One row of the most-attended-nets scoreboard (Statistics.tsx). One row
    per schedule (net template), not per net occurrence, aggregated within
    whatever window GET /statistics/global was asked for."""
    template_id: int
    template_name: str
    total_check_ins: int
    occurrence_count: int


class TopOperatorEntry(BaseModel):
    """One row of the most-active-operators scoreboard (Statistics.tsx):
    a callsign and the number of distinct held nets it checked into within
    the window. `user_id` is set when any of those check-ins is linked to an
    account, so the page can open that profile."""
    callsign: str
    first_name: Optional[str] = None
    user_id: Optional[int] = None
    nets_attended: int


class GlobalStatsResponse(BaseModel):
    """Global platform statistics. `total_*`, `active_nets`, `scheduled_nets`,
    `ad_hoc_nets`, `first_net_at`,
    `avg_check_ins_per_net`, and `traffic_handled`/`traffic_by_action` are
    lifetime/current-moment figures and are not affected by the `days`
    window on GET /statistics/global; `window_*`, `top_nets`,
    `top_operators`, and the `*_over_time` series all are."""
    # All-time / current-moment totals
    total_nets: int
    total_check_ins: int
    total_users: int
    unique_operators: int
    active_nets: int
    scheduled_nets: int = 0
    ad_hoc_nets: int = 0
    first_net_at: Optional[datetime] = None

    # Windowed activity
    window_nets: int
    window_check_ins: int
    window_unique_operators: int
    window_avg_check_ins_per_net: float
    window_new_operators: int = 0
    window_traffic_handled: int = 0

    # All-time mean check-ins per finished net
    avg_check_ins_per_net: float = 0

    # Assisted Traffic Handling: distinct forms with any traffic_log_entries
    # row, platform-wide, broken out by action (see
    # TRAFFIC-HANDLING-DESIGN.md section 3.5).
    traffic_handled: int = 0
    traffic_by_action: dict = Field(default_factory=dict)

    # Most-attended nets scoreboard, windowed
    top_nets: List[TopNetEntry] = Field(default_factory=list)
    top_operators: List[TopOperatorEntry] = Field(default_factory=list)

    # Time series for charts. Bucket granularity (daily/weekly/monthly) is
    # chosen server-side from the requested window.
    nets_over_time: List[TimeSeriesDataPoint]
    check_ins_over_time: List[TimeSeriesDataPoint]
    unique_operators_over_time: List[TimeSeriesDataPoint]
    traffic_over_time: List[TimeSeriesDataPoint] = Field(default_factory=list)


class NetStatsResponse(BaseModel):
    """Statistics for a specific net"""
    net_id: int
    net_name: str
    status: str
    # Closed with its log still waiting to be sent (Net.log_held_since): the
    # statistics page marks itself a draft.
    log_held: bool = False
    template_id: Optional[int] = None  # ID of the recurring net template, if any
    
    # Counts
    total_check_ins: int
    unique_callsigns: int
    rechecks: int
    
    # Timing
    duration_minutes: Optional[int]
    started_at: Optional[datetime]
    closed_at: Optional[datetime]
    
    # Breakdowns
    status_counts: dict  # {"checked_in": 5, "checked_out": 3, ...}
    check_ins_timeline: List[TimeSeriesDataPoint]  # Check-ins over time during net
    top_operators: List[TopOperator]  # All operators in this net, sorted by check-in count
    check_ins_by_frequency: dict  # {"146.520 MHz": 10, "Wires-X Room 12345": 5}
    frequency_count: int = 0  # Total frequencies in the net's Communications Plan

    # Assisted Traffic Handling: distinct forms with any traffic_log_entries
    # row whose own net_id is this net (the hop happened during this net's
    # session -- see TRAFFIC-HANDLING-DESIGN.md R4), broken out by action.
    traffic_handled: int = 0
    traffic_by_action: dict = Field(default_factory=dict)  # {"originated": 2, "relayed": 1, ...}


class FrequentNetStats(BaseModel):
    """Statistics about a user's participation in a recurring net"""
    net_name: str
    template_id: Optional[int] = None
    check_ins: int
    total_instances: int = 0  # Total instances of this recurring net
    participation_rate: Optional[float] = None  # 0-1, percentage of instances checked into


class UserStatsResponse(BaseModel):
    """Statistics for a user"""
    user_id: int
    callsign: Optional[str]
    
    # Totals
    total_check_ins: int
    unique_nets: int
    nets_participated: int = 0  # Alias for unique_nets for backwards compat
    nets_as_ncs: int = 0  # Number of nets where user was NCS
    last_30_days_check_ins: int = 0  # Check-ins in last 30 days
    
    # Participation details - kept for backwards compat
    nets_participated_list: List[NetParticipation] = []
    check_ins_by_month: List[TimeSeriesDataPoint] = []  # Last 12 months
    favorite_nets: List[CheckInsByNet] = []  # Top 5 nets by check-in count

    # New field for recurring net participation
    frequent_nets: List[FrequentNetStats] = []  # Recurring nets with participation rates
    nets_as_ncs_list: List[NcsNetEntry] = []  # Nets where user ran as NCS

    # Assisted Traffic Handling: distinct forms with any traffic_log_entries
    # row reported by this user, broken out by action (originated/relayed/
    # delivered/etc.), plus the drill-down list. See
    # TRAFFIC-HANDLING-DESIGN.md section 3.5.
    traffic_handled: int = 0
    traffic_by_action: dict = Field(default_factory=dict)
    traffic_handled_list: List[TrafficHandledEntry] = []



# ========== Topic History Schemas ==========

class TopicHistoryBase(BaseModel):
    topic: str = Field(max_length=500)
    used_date: datetime


class TopicHistoryCreate(TopicHistoryBase):
    # template_id comes from the URL path (POST /templates/{template_id}/topic-history)
    # and net_id is always None for a manually-added entry -- the route never reads
    # either off this body, so requiring them here only rejected every legitimate
    # request. See routers/templates_topics.py::add_topic_history.
    pass


class TopicHistoryUpdate(BaseModel):
    topic: Optional[str] = Field(None, max_length=500)
    used_date: Optional[datetime] = None


# ========== Can Hear (Station-to-Station Coverage) Schemas ==========

# ========== ICS-214 ACTIVITY LOG (routers/ics214.py) ==========

class Ics214Header(BaseModel):
    """Blocks 1-5 and 8 of the ICS-214. On save, a value equal to its
    default is stored as the default, so the form follows later fixes."""
    incident_name: str = Field("", max_length=200)
    period_from: Optional[datetime] = None
    period_to: Optional[datetime] = None
    unit_name: str = Field("", max_length=200)
    leader: str = Field("", max_length=200)
    home_agency: str = Field("", max_length=200)
    prepared_name: str = Field("", max_length=200)
    prepared_position: str = Field("", max_length=200)


class Ics214Line(BaseModel):
    key: str
    at: Optional[datetime] = None   # None: no time was recorded
    text: str
    default_text: str
    kind: str                       # net, role, station, channel, traffic, entry
    hidden: bool = False
    entry_id: Optional[int] = None  # a line written by hand (ActivityEntry)


class Ics214Resource(BaseModel):
    key: str
    callsign: str
    name: str
    default_name: str
    position: str
    default_position: str
    agency: str = ""
    hidden: bool = False


class Ics214Response(BaseModel):
    header: Ics214Header
    defaults: Ics214Header
    resources: List[Ics214Resource]
    lines: List[Ics214Line]
    # The net has a drill plan: every page is marked EXERCISE
    exercise: bool = False


class Ics214LineEdit(BaseModel):
    hidden: bool = False
    text: Optional[str] = Field(None, max_length=2000)


class Ics214ResourceEdit(BaseModel):
    hidden: bool = False
    name: Optional[str] = Field(None, max_length=200)
    position: Optional[str] = Field(None, max_length=200)
    agency: Optional[str] = Field(None, max_length=200)


class Ics214Save(BaseModel):
    header: Ics214Header
    line_edits: Dict[str, Ics214LineEdit] = {}
    resource_edits: Dict[str, Ics214ResourceEdit] = {}


class ActivityEntryWrite(BaseModel):
    occurred_at: datetime
    text: str = Field(..., min_length=1, max_length=2000)


class StationChannelMarkResponse(BaseModel):
    """A channel net control marked offline at a station's place
    (models.StationChannelMark). Open while restored_at is null."""
    id: int
    net_id: int
    station_key: str
    frequency_id: int
    offline_at: datetime
    offline_by_id: Optional[int] = None
    restored_at: Optional[datetime] = None
    restored_by_id: Optional[int] = None

    class Config:
        from_attributes = True


class CanHearReportResponse(BaseModel):
    id: int
    net_id: int
    reporter_check_in_id: int
    heard_check_in_id: int
    reporter_callsign: str
    heard_callsign: str
    frequency_id: Optional[int] = None
    # Amateur band label (e.g. "2m", "40m") derived from frequency_id's
    # frequency string, or - when frequency_id is null - from the net's
    # PACE plan if it has exactly one frequency (see band_utils.py). None
    # when neither source resolves to a known band.
    band: Optional[str] = None
    reported_by_user_id: Optional[int] = None
    reported_at: datetime
    # The other station heard this one back on the same frequency, from the
    # same places (site_coverage.station_reach): it reported so, or one of
    # them logged the other's check-in, which is a two-way contact.
    two_way: bool = False
    # Two-way only because of a logged check-in, not a second report.
    two_way_by_check_in: bool = False

    class Config:
        from_attributes = True


class CanHearReportSave(BaseModel):
    reporter_check_in_id: int
    heard_check_in_ids: List[int]
    frequency_id: Optional[int] = None
    operating_position: Optional[str] = Field(None, max_length=50)
    # Travels with operating_position: whenever a position is sent, the
    # reporter's row is put at this site (null = not at one of the net's
    # sites). Ignored when operating_position is omitted.
    coverage_site_id: Optional[int] = None
    # The reporter's radio, each kept as it is when left out.
    radio_placement: Optional[RadioPlacement] = None
    radio_model: Optional[str] = Field(None, max_length=100)
    power: Optional[str] = Field(None, max_length=100)


# ========== Coverage sites and contacts outside the net ==========

class CoverageSiteItem(BaseModel):
    """One site in PUT /nets/{id}/coverage-sites. An id keeps an existing
    site (and every check-in placed at it); no id adds a new one."""
    id: Optional[int] = None
    name: str = Field(min_length=1, max_length=100)
    location: Optional[str] = Field(None, max_length=255)
    site_type: Literal['eoc', 'office', 'shelter', 'pod', 'staging', 'hospital', 'other', 'infrastructure'] = 'shelter'
    is_primary: bool = False
    # Infrastructure only: which of the net's frequencies it's on.
    frequency_id: Optional[int] = None
    address: Optional[str] = Field(None, max_length=255)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    notes: Optional[str] = Field(None, max_length=4000)
    # The source spreadsheet's other columns, label to value.
    details: Optional[Dict[str, str]] = None
    is_supported: bool = True
    # The same place on the net's team's list. Left out, a match is kept.
    team_location_id: Optional[int] = None

    @field_validator('details')
    @classmethod
    def validate_details(cls, v):
        if v is None:
            return v
        if len(v) > 40:
            raise ValueError('At most 40 details per site')
        return {str(k)[:100]: str(val)[:1000] for k, val in v.items() if str(val).strip()}


class CoverageSiteResponse(BaseModel):
    """address, notes and details are filled in for net staff only
    (routers/coverage_sites.py::list_coverage_sites)."""
    id: int
    net_id: int
    name: str
    location: Optional[str] = None
    site_type: str
    is_primary: bool
    sort_order: int
    frequency_id: Optional[int] = None
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_supported: bool = True
    in_use: bool = True
    notes: Optional[str] = None
    details: Optional[Dict[str, str]] = None
    team_location_id: Optional[int] = None  # net staff only


class SiteFileResponse(BaseModel):
    """A spreadsheet read for the site import: its sheets, and the chosen
    sheet's cells as text, first row first. Nothing is saved."""
    sheets: List[str]
    sheet: Optional[str] = None
    rows: List[List[str]]
    truncated: bool = False


class CoverageContactItem(BaseModel):
    """One station reached outside the net. A callsign or a station name is
    required; the county is what the Counties reached list is built from."""
    frequency_id: Optional[int] = None
    callsign: Optional[str] = Field(None, max_length=20)
    station: Optional[str] = Field(None, max_length=100)
    county: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=50)
    two_way: bool = True

    @field_validator('callsign')
    @classmethod
    def normalize_callsign(cls, v: Optional[str]) -> Optional[str]:
        v = (v or '').strip().upper()
        return v or None

    @model_validator(mode='after')
    def needs_callsign_or_station(self):
        if not self.callsign and not (self.station or '').strip():
            raise ValueError('Give a callsign or a station name for each contact')
        return self


class CoverageContactsSave(BaseModel):
    """Replaces every outside contact the reporting check-in has recorded."""
    reporter_check_in_id: int
    contacts: List[CoverageContactItem] = Field(default_factory=list, max_length=100)


class CoverageContactResponse(BaseModel):
    id: int
    net_id: int
    reporter_check_in_id: int
    frequency_id: Optional[int] = None
    callsign: Optional[str] = None
    station: Optional[str] = None
    county: Optional[str] = None
    state: Optional[str] = None
    two_way: bool
    reported_by_user_id: Optional[int] = None
    reported_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class CoverageAccessItem(BaseModel):
    """One repeater or node a station tried: reached it or not, and why."""
    target_site_id: int
    reached: bool
    note: Optional[str] = Field(None, max_length=500)


class CoverageAccessSave(BaseModel):
    """Replaces every repeater/node result the reporting check-in has. A
    target left out is "didn't try"."""
    reporter_check_in_id: int
    results: List[CoverageAccessItem] = Field(default_factory=list, max_length=50)


class CoverageAccessResponse(BaseModel):
    id: int
    net_id: int
    reporter_check_in_id: int
    target_site_id: int
    reached: bool
    note: Optional[str] = None
    reported_by_user_id: Optional[int] = None
    reported_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SiteCoverageTarget(BaseModel):
    site_id: int
    name: str
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    frequency_id: Optional[int] = None


class SiteAccessAttempt(BaseModel):
    callsign: str
    reached: bool
    note: Optional[str] = None


class SiteAccessCell(BaseModel):
    node_key: str
    target_site_id: int
    reached: bool
    attempts: List[SiteAccessAttempt] = []


class SiteCoverageNode(BaseModel):
    key: str
    kind: Literal['site', 'station']
    name: str
    site_id: Optional[int] = None
    site_type: Optional[str] = None
    is_primary: bool = False
    location: Optional[str] = None
    callsigns: List[str] = []
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class SiteCoverageLink(BaseModel):
    from_key: str
    to_key: str
    frequency_id: Optional[int] = None
    two_way: bool


class SiteReachTarget(BaseModel):
    primary_key: str
    status: Literal['two_way', 'relay', 'one_way', 'none']
    two_way_frequency_ids: List[Optional[int]] = []
    one_way_frequency_ids: List[Optional[int]] = []
    relay_keys: List[str] = []


class SiteReach(BaseModel):
    site_key: str
    targets: List[SiteReachTarget] = []


class SiteCoverageContact(BaseModel):
    id: int
    from_key: str
    reporter_callsign: str
    frequency_id: Optional[int] = None
    callsign: Optional[str] = None
    station: Optional[str] = None
    county: Optional[str] = None
    state: Optional[str] = None
    two_way: bool


class SiteCoverageCounty(BaseModel):
    county: str
    state: Optional[str] = None
    from_keys: List[str] = []
    frequency_ids: List[Optional[int]] = []
    two_way: bool


class SiteCoverageResponse(BaseModel):
    """GET /nets/{id}/site-coverage: services/site_coverage.py's rollup."""
    nodes: List[SiteCoverageNode] = []
    links: List[SiteCoverageLink] = []
    reach: List[SiteReach] = []
    contacts: List[SiteCoverageContact] = []
    counties: List[SiteCoverageCounty] = []
    targets: List[SiteCoverageTarget] = []
    access: List[SiteAccessCell] = []


# ========== DRILL PLANS (routers/drill_plans.py) ==========

class DrillMessage(BaseModel):
    """A prepared ICS-213, in the ICS213 form definition's field names.
    Partial while the plan is drafted; the required fields are checked when
    it is sent, by the same rule as filing any form."""
    to_name: Optional[str] = Field(None, max_length=100)
    to_position: Optional[str] = Field(None, max_length=100)
    from_name: Optional[str] = Field(None, max_length=100)
    from_position: Optional[str] = Field(None, max_length=100)
    subject: Optional[str] = Field(None, max_length=200)
    message: Optional[str] = Field(None, max_length=5000)
    priority: Optional[Literal['Routine', 'Urgent', 'Emergency']] = 'Routine'
    reply_requested: Optional[Literal['Yes', 'No']] = 'No'


class DrillObjectiveItem(BaseModel):
    id: Optional[int] = None
    heading: Optional[str] = Field(None, max_length=200)
    text: str = Field(..., min_length=1, max_length=2000)
    rating: Optional[Literal['P', 'S', 'M', 'U']] = None
    result_note: Optional[str] = Field(None, max_length=4000)


class DrillEventItem(BaseModel):
    """One schedule row as the editor saves it. form_id is never accepted:
    only sending a message sets it."""
    id: Optional[int] = None
    time_label: Optional[str] = Field(None, max_length=40)
    initiator: Optional[str] = Field(None, max_length=120)
    receiver: Optional[str] = Field(None, max_length=120)
    event_type: Optional[str] = Field(None, max_length=40)
    method: Optional[str] = Field(None, max_length=80)
    description: Optional[str] = Field(None, max_length=4000)
    expected_actions: Optional[str] = Field(None, max_length=4000)
    site_id: Optional[int] = None
    message: Optional[DrillMessage] = None


class DrillPlanSave(BaseModel):
    exercise_name: Optional[str] = Field(None, max_length=200)
    exercise_when: Optional[str] = Field(None, max_length=200)
    location: Optional[str] = Field(None, max_length=200)
    purpose: Optional[str] = Field(None, max_length=8000)
    scenario: Optional[str] = Field(None, max_length=8000)
    announcement: Optional[str] = Field(None, max_length=2000)
    objectives: List[DrillObjectiveItem] = Field(default_factory=list, max_length=200)
    events: List[DrillEventItem] = Field(default_factory=list, max_length=200)


class DrillObjectiveResponse(DrillObjectiveItem):
    id: int
    sort_order: int


class DrillEventResponse(BaseModel):
    id: int
    sort_order: int
    time_label: Optional[str] = None
    initiator: Optional[str] = None
    receiver: Optional[str] = None
    event_type: Optional[str] = None
    method: Optional[str] = None
    description: Optional[str] = None
    expected_actions: Optional[str] = None
    site_id: Optional[int] = None
    message: Optional[DrillMessage] = None
    # Set once the message is sent: the drill form it was filed as, and that
    # form's latest step ("originated", "received", "relayed", "delivered").
    form_id: Optional[int] = None
    form_status: Optional[str] = None
    form_message_number: Optional[str] = None
    sent_at: Optional[datetime] = None


class DrillPlanResponse(BaseModel):
    id: int
    net_id: int
    exercise_name: Optional[str] = None
    exercise_when: Optional[str] = None
    location: Optional[str] = None
    purpose: Optional[str] = None
    scenario: Optional[str] = None
    announcement: Optional[str] = None
    objectives: List[DrillObjectiveResponse] = Field(default_factory=list)
    events: List[DrillEventResponse] = Field(default_factory=list)
    updated_at: Optional[datetime] = None
    can_edit: bool = False


class DrillMessageSend(BaseModel):
    """Marking a prepared message sent. handled_by is the station that sent
    it over the air, when that isn't the person logging it."""
    handled_by: Optional[str] = Field(None, max_length=200)
    occurred_at: Optional[datetime] = None


class CanHearReportFrequencyUpdate(BaseModel):
    """Corrects a single already-recorded report's frequency - e.g. one
    logged with 'no specific frequency' before the reporter's actual
    frequency was known. Does not touch which stations were heard."""
    frequency_id: Optional[int] = None


class CoverageStationResponse(BaseModel):
    """Phase 5 personal coverage rollup entry (see routers/can_hear.py for
    the data model; its roadmap item was pruned when it shipped). One row per
    heard station, aggregated across all of the current user's own "can
    hear" reports made while operating from home. Rows are grouped by
    (callsign, band) rather than callsign alone, since the same station
    heard on 2m and on 40m represents two very different propagation data
    points - see band_utils.py. last_heard is a MAX(reported_at) rollup
    across every net the callsign was heard on that band, not a single
    net's timestamp; confirmation_count is the number of distinct nets it
    was confirmed on (on that band); location is the heard check-in's
    location from whichever report is most recent (a station's location can
    vary across nets, e.g. a mobile station)."""
    callsign: str
    band: Optional[str] = None
    last_heard: datetime
    confirmation_count: int
    location: Optional[str] = None

    class Config:
        from_attributes = True


class TopicHistoryResponse(TopicHistoryBase):
    id: int
    template_id: int
    net_id: Optional[int] = None

    class Config:
        from_attributes = True


# ========== Traffic (Assisted Traffic Handling & Forms) Schemas ==========
# See docs/concepts/TRAFFIC-HANDLING-DESIGN.md sections 2 and 3.

class FormDefinitionFieldResponse(BaseModel):
    id: int
    definition_id: int
    name: str
    label: str
    field_type: str
    description: Optional[str] = None
    help_text: Optional[str] = None
    is_required: bool
    max_length: Optional[int] = None
    choices: Optional[List[str]] = None
    validator: Optional[str] = None
    default_now: Optional[str] = None
    auto_fill: Optional[str] = None
    nts_normalize: bool
    arl_enabled: bool
    starts_new_section: bool
    sort_order: int

    class Config:
        from_attributes = True

    @classmethod
    def from_orm(cls, field):
        import json
        return cls(
            id=field.id,
            definition_id=field.definition_id,
            name=field.name,
            label=field.label,
            field_type=field.field_type,
            description=field.description,
            help_text=field.help_text,
            is_required=field.is_required,
            max_length=field.max_length,
            choices=json.loads(field.choices) if field.choices else None,
            validator=field.validator,
            default_now=field.default_now,
            auto_fill=field.auto_fill,
            nts_normalize=field.nts_normalize,
            arl_enabled=field.arl_enabled,
            starts_new_section=field.starts_new_section,
            sort_order=field.sort_order,
        )


class FormDefinitionFieldOverride(BaseModel):
    """One field's admin override within a FormDefinitionUpdate. Only label
    and description may be overridden -- the field set of a builtin cannot
    be changed (TRAFFIC-HANDLING-DESIGN.md D1)."""
    id: int
    label: Optional[str] = Field(None, min_length=1, max_length=120)
    description: Optional[str] = None


class FormDefinitionUpdate(BaseModel):
    is_enabled: Optional[bool] = None
    sort_order: Optional[int] = Field(None, ge=0)
    field_overrides: Optional[List[FormDefinitionFieldOverride]] = None


class FormDefinitionResponse(BaseModel):
    id: int
    form_type: str
    title: str
    description: Optional[str] = None
    version: str
    output_format: str
    is_builtin: bool
    is_enabled: bool
    sort_order: int
    # RRI strip types only (null on every other output_format): the leading
    # keyword of the canonical slash-delimited string. Usually the form_type
    # itself, but not always -- GYX-CAR-SKYWARN goes on the air as
    # "GYX WEATHER". Published so the composer can build the same string
    # rri_strip.format_rri_strip() will.
    strip_keyword: Optional[str] = None
    fields: List[FormDefinitionFieldResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True

    @classmethod
    def from_orm(cls, definition):
        fields = [FormDefinitionFieldResponse.from_orm(f) for f in definition.fields]
        strip_keyword = None
        if definition.output_format == 'rri_strip':
            from app.traffic.rri_strip import strip_layout
            strip_keyword, sections = strip_layout(definition.form_type, definition)
            # A pinned builtin (WXOBS, GYX-CAR-SKYWARN) keeps its "/ /"
            # section breaks in Python, not in form_definition_fields, so the
            # stored starts_new_section flags are all False and would render a
            # strip with no section breaks. Stamp the real layout onto the
            # response instead of shipping a wrong one; for a dynamically
            # defined type this is a no-op, since the layout came from those
            # same flags.
            section_starts = set()
            for section in sections[1:]:
                if section:
                    section_starts.add(section[0])
            for field in fields:
                field.starts_new_section = field.name in section_starts
        return cls(
            id=definition.id,
            form_type=definition.form_type,
            title=definition.title,
            description=definition.description,
            version=definition.version,
            output_format=definition.output_format,
            is_builtin=definition.is_builtin,
            is_enabled=definition.is_enabled,
            sort_order=definition.sort_order,
            strip_keyword=strip_keyword,
            fields=fields,
            created_at=definition.created_at,
            updated_at=definition.updated_at,
        )


class ArlMessageResponse(BaseModel):
    """One entry of the ARL numbered-message catalog, for the ArlMessagePicker.

    Static reference data (not DB-backed), so this mirrors the JSON shape in
    app/traffic/definitions/arl_messages.json directly rather than an ORM row.
    """
    num: int
    word: str
    group: str
    text: str
    blanks: List[str] = Field(default_factory=list)


class TrafficLogEntryCreate(BaseModel):
    action: TrafficAction
    method: Optional[RelayMethod] = None
    method_note: Optional[str] = Field(None, max_length=255)
    path_name: Optional[str] = Field(None, max_length=200)
    handed_to: Optional[str] = Field(None, max_length=200)
    handed_to_user_id: Optional[int] = None
    handled_by: Optional[str] = Field(None, max_length=200)
    net_id: Optional[int] = None
    occurred_at: Optional[datetime] = None
    note: Optional[str] = Field(None, max_length=2000)

    @model_validator(mode='after')
    def validate_method_note_required_for_other(self):
        if self.method == RelayMethod.OTHER and not self.method_note:
            raise ValueError('method_note is required when method is "other"')
        return self


class TrafficLogEntryResponse(BaseModel):
    id: int
    form_id: int
    sequence: int
    action: TrafficAction
    method: Optional[RelayMethod] = None
    method_note: Optional[str] = None
    path_name: Optional[str] = None
    handed_to: Optional[str] = None
    handed_to_user_id: Optional[int] = None
    handled_by: Optional[str] = None
    reported_by_user_id: Optional[int] = None
    net_id: Optional[int] = None
    note: Optional[str] = None
    occurred_at: datetime
    created_at: datetime

    class Config:
        from_attributes = True


class FormCreate(BaseModel):
    form_type: str = Field(..., max_length=32)
    net_id: Optional[int] = None
    field_values: dict = Field(default_factory=dict)
    initial_log_entry: Optional[TrafficLogEntryCreate] = None
    test_category: Optional[TrafficTestCategory] = None

    @field_validator('field_values')
    @classmethod
    def validate_field_values(cls, v: dict) -> dict:
        if len(v) > 100:
            raise ValueError('Maximum 100 field values allowed')
        for key, value in v.items():
            if not isinstance(key, str) or len(key) > 64:
                raise ValueError('Field value keys must be strings with max 64 characters')
            if isinstance(value, str) and len(value) > 10000:
                raise ValueError('Field value strings must be max 10000 characters')
        return v


class FormUpdate(BaseModel):
    field_values: Optional[dict] = None

    @field_validator('field_values')
    @classmethod
    def validate_field_values(cls, v: Optional[dict]) -> Optional[dict]:
        if v is None:
            return v
        if len(v) > 100:
            raise ValueError('Maximum 100 field values allowed')
        return v


class FormTestCategoryUpdate(BaseModel):
    """Set or clear a form's drill/demo label. A dedicated endpoint/schema,
    separate from FormUpdate, because this is allowed regardless of
    append-only/log-entry state -- see traffic_forms.py::set_test_category."""
    test_category: Optional[TrafficTestCategory] = None


class FormResponse(BaseModel):
    id: int
    definition_id: int
    form_type: str
    definition_version: str
    net_id: Optional[int] = None
    created_by_id: Optional[int] = None
    field_values: dict = Field(default_factory=dict)
    subject: Optional[str] = None
    addressee_display: Optional[str] = None
    message_number: Optional[str] = None
    precedence: Optional[str] = None
    handling: Optional[str] = None
    station_of_origin: Optional[str] = None
    check_count: Optional[int] = None
    check_stated: Optional[int] = None
    normalized_text: Optional[str] = None
    held_by_user_id: Optional[int] = None
    held_since: Optional[datetime] = None
    last_action: Optional[TrafficAction] = None
    disposition: FormDisposition
    test_category: Optional[TrafficTestCategory] = None
    filed_at: datetime
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True

    @classmethod
    def from_orm(cls, obj):
        import json
        from app.traffic.log import derive_disposition
        field_values = obj.field_values
        if isinstance(field_values, str):
            try:
                field_values = json.loads(field_values) if field_values else {}
            except (json.JSONDecodeError, TypeError):
                field_values = {}
        return cls(
            id=obj.id,
            definition_id=obj.definition_id,
            form_type=obj.form_type,
            definition_version=obj.definition_version,
            net_id=obj.net_id,
            created_by_id=obj.created_by_id,
            field_values=field_values,
            subject=obj.subject,
            addressee_display=obj.addressee_display,
            message_number=obj.message_number,
            precedence=obj.precedence,
            handling=obj.handling,
            station_of_origin=obj.station_of_origin,
            check_count=obj.check_count,
            check_stated=obj.check_stated,
            normalized_text=obj.normalized_text,
            held_by_user_id=obj.held_by_user_id,
            held_since=obj.held_since,
            last_action=obj.last_action,
            disposition=derive_disposition(obj),
            test_category=obj.test_category,
            filed_at=obj.filed_at,
            created_at=obj.created_at,
            updated_at=obj.updated_at,
        )


class FormListResponse(BaseModel):
    """Paginated /traffic/forms response. total reflects the visibility-scoped
    WHERE clause (app/traffic/visibility.py), not the unfiltered table -- a
    caller who can see 1 of 3 forms gets total=1, never 3."""
    items: List[FormResponse]
    total: int


class FormDetailResponse(FormResponse):
    """GET /traffic/forms/{id}: the full instance plus its definition
    snapshot and chain-of-custody log entries."""
    definition: FormDefinitionResponse
    log_entries: List[TrafficLogEntryResponse] = Field(default_factory=list)

    class Config:
        from_attributes = True

    @classmethod
    def from_orm(cls, obj):
        base = FormResponse.from_orm(obj)
        entries = sorted(obj.log_entries, key=lambda e: e.sequence)
        return cls(
            **base.model_dump(),
            definition=FormDefinitionResponse.from_orm(obj.definition),
            log_entries=[TrafficLogEntryResponse.from_orm(e) for e in entries],
        )


class TrafficSummaryResponse(BaseModel):
    """GET /traffic/nets/{net_id}/summary: counts by derived disposition plus
    a simple outstanding/stale count for the per-net traffic panel's summary
    strip and the manager badge. `outstanding` is currently a fixed
    24-hour-held placeholder -- Stage C's reminder service will supersede it
    with the real precedence-scaled staleness ladder (see
    TRAFFIC-HANDLING-DESIGN.md D4)."""
    net_id: int
    draft: int = 0
    pending: int = 0
    relayed: int = 0
    delivered: int = 0
    cancelled: int = 0
    outstanding: int = 0


class ImportPreviewRequest(BaseModel):
    """POST /traffic/import/preview body. Stateless parse-only per
    TRAFFIC-HANDLING-DESIGN.md D5 -- this request never causes a write.
    max_length here is a blunt outer safety net against absurdly large
    payloads; the authoritative 32 KB cap (measured in UTF-8 bytes, not
    characters) and the empty-input rejection both live in
    app/traffic/formatters.py::parse_any() and its underlying parsers, whose
    ValueError the router turns into the actual 400 response."""
    text: str = Field(..., max_length=200_000)


class ImportFieldResult(BaseModel):
    """One field of a parse_any() result. Mirrors parse_nts_radiogram's and
    parse_ics213's per-field dict shape exactly (see
    TRAFFIC-HANDLING-DESIGN.md D5): value/source/confidence."""
    value: Optional[Union[str, int]] = None
    source: Literal['bt_block', 'heuristic', 'label_match', 'unparsed']
    confidence: Literal['high', 'low']


class ImportPreviewResponse(BaseModel):
    """POST /traffic/import/preview response -- a light reshape of whatever
    app/traffic/formatters.py::parse_any() returns, not a transformation of
    its semantics. check_stated/check_count are radiogram-only (None for
    ICS-213 and unknown); raw_text is only populated for form_type ==
    "unknown", so nothing the operator pasted is lost."""
    form_type: str
    fields: Dict[str, ImportFieldResult] = Field(default_factory=dict)
    check_stated: Optional[int] = None
    check_count: Optional[int] = None
    warnings: List[str] = Field(default_factory=list)
    unparsed_lines: List[str] = Field(default_factory=list)
    raw_text: Optional[str] = None


class StripTemplateTokenizeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=32000)


class StripTemplateToken(BaseModel):
    """One field-to-be-labeled from a pasted RRI strip example. Mirrors
    app/traffic/rri_strip.py::tokenize_strip's dict shape."""
    value: str
    starts_new_section: bool


class StripTemplateTokenizeResponse(BaseModel):
    """POST /traffic/strip-templates/tokenize -- stateless, writes nothing
    (D5 shape, like ImportPreviewResponse). suggested_form_type is the
    paste's leading slash-token (RRI's own strip keyword convention, e.g.
    "SITREP"), offered as a starting point for the form_type field on
    StripTemplateCreate -- the operator can still change it."""
    suggested_form_type: str
    tokens: List[StripTemplateToken] = Field(default_factory=list)


class StripTemplateFieldCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    starts_new_section: bool = False
    value: str = Field(default="", max_length=10000)


class StripTemplateCreate(BaseModel):
    """POST /traffic/strip-templates: define a new, reusable RRI strip type
    from a labeled set of fields, and file the first Form from their values
    in the same call. See routers/traffic_strip_templates.py."""
    form_type: str = Field(..., min_length=1, max_length=32)
    title: str = Field(..., min_length=1, max_length=120)
    net_id: Optional[int] = None
    fields: List[StripTemplateFieldCreate]
    # The Import flow defines a type *from* a real received strip, so filing
    # that first report is the point. Net settings (TrafficSettingsPanel.tsx)
    # defines the type up front from a blank example, where filing a form full
    # of placeholder values would be noise -- hence the opt-out.
    file_first_form: bool = True

    @field_validator('fields')
    @classmethod
    def validate_fields(cls, v: List[StripTemplateFieldCreate]) -> List[StripTemplateFieldCreate]:
        if not v:
            raise ValueError('at least one field is required')
        if len(v) > 100:
            raise ValueError('maximum 100 fields allowed')
        return v


class StripTemplateCreateResponse(BaseModel):
    """POST /traffic/strip-templates. `form` is null when the caller passed
    file_first_form=False -- the type was defined but nothing was filed."""
    definition: FormDefinitionResponse
    form: Optional[FormDetailResponse] = None


class TrafficInboxResponse(BaseModel):
    """GET /traffic/inbox: the caller's pending-held traffic, oldest first.
    Backs both the navbar badge (count only) and the Profile "My Traffic" tab
    and TrafficInbox.tsx (count + items). See TRAFFIC-HANDLING-DESIGN.md
    section 2.5 -- the inbox is a query, not a table."""
    count: int
    items: List[FormResponse] = Field(default_factory=list)


class Ics309LogEntryResponse(BaseModel):
    """One row of the ICS-309 Communications Log table -- same shape the CSV
    exporter has always written (routers/nets_export.py), just structured
    instead of comma-joined."""
    time: str
    from_station: str
    # The form's FROM/TO "Msg #" columns (services/ics309_log.py); blank when
    # the row has no message number
    from_msg_number: str = ''
    to_station: str
    to_msg_number: str = ''
    message: str
    corrected: bool = False
    deleted: bool = False
    original_values: Optional[dict] = None
    check_in_details: Optional[dict] = None


class Ics309LogResponse(BaseModel):
    """GET /nets/{id}/export/ics309?format=json: the same header info and log
    rows the CSV export writes, structured for the frontend's ICS309PrintView
    so both formats render from one query (nets_export.py::_build_ics309_data)
    instead of two divergent implementations."""
    incident_name: str
    operational_period_from: Optional[str] = None
    operational_period_to: Optional[str] = None
    radio_operator: str
    channel: str
    entries: List[Ics309LogEntryResponse] = Field(default_factory=list)
    prepared_by: str
    prepared_at: Optional[str] = None


# ========== BACKUPS ==========
# Admin > Backups (routers/backups.py). Responses never carry a passphrase,
# a private key, or an S3 secret -- only whether one is set.

_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class BackupSettingsUpdate(BaseModel):
    enabled: bool
    schedule_mode: Literal["daily", "interval"]
    daily_time: str = "03:00"
    schedule_timezone: str = "UTC"
    interval_hours: int = Field(24, ge=1, le=168)
    keep_daily: int = Field(7, ge=0, le=365)
    keep_weekly: int = Field(4, ge=0, le=260)
    keep_monthly: int = Field(6, ge=0, le=120)
    notify_on_failure: bool = True

    @field_validator("daily_time")
    @classmethod
    def _check_time(cls, value: str) -> str:
        if not _HHMM_RE.match(value):
            raise ValueError("Use 24-hour HH:MM")
        return value

    @field_validator("schedule_timezone")
    @classmethod
    def _check_timezone(cls, value: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Unknown time zone")
        return value


class BackupKeyRequest(BaseModel):
    passphrase: str = Field(..., max_length=1024)
    # Changing the passphrase of an existing key needs the current one.
    current_passphrase: Optional[str] = Field(None, max_length=1024)
    # Make a brand-new key instead (the current passphrase is forgotten).
    replace: bool = False


class BackupPassphrase(BaseModel):
    passphrase: str = Field(..., max_length=1024)


class BackupDownloadRequest(BaseModel):
    mfa_code: str = Field(..., max_length=16)


class BackupTargetResult(BaseModel):
    target_id: Optional[int] = None
    name: str
    ok: bool
    message: str = ""


class BackupRunResponse(BaseModel):
    id: int
    trigger: str
    triggered_by_callsign: Optional[str] = None
    status: str
    started_at: datetime
    finished_at: Optional[datetime] = None
    filename: Optional[str] = None
    size_bytes: Optional[int] = None
    key_fingerprint: Optional[str] = None
    target_results: List[BackupTargetResult] = []
    error: Optional[str] = None
    verified_at: Optional[datetime] = None
    verify_ok: Optional[bool] = None
    verify_detail: Optional[str] = None
    file_available: bool = False  # still on this server (not pruned)


class BackupTargetBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    enabled: bool = True
    prune_enabled: bool = False
    # sftp
    host: Optional[str] = Field(None, max_length=255)
    port: Optional[int] = Field(None, ge=1, le=65535)
    username: Optional[str] = Field(None, max_length=100)
    path: Optional[str] = Field(None, max_length=500)
    # s3
    endpoint_url: Optional[str] = Field(None, max_length=255)
    region: Optional[str] = Field(None, max_length=64)
    bucket: Optional[str] = Field(None, max_length=255)
    prefix: Optional[str] = Field(None, max_length=255)
    access_key_id: Optional[str] = Field(None, max_length=255)


class BackupTargetCreate(BackupTargetBase):
    kind: Literal["sftp", "s3"]
    secret_access_key: Optional[str] = Field(None, max_length=255)  # s3 only; sftp keys are generated

    @model_validator(mode="after")
    def _check_required(self):
        needed = ("host", "username", "path") if self.kind == "sftp" else \
            ("bucket", "access_key_id", "secret_access_key")
        missing = [name for name in needed if not getattr(self, name)]
        if missing:
            raise ValueError(f"Required for {self.kind}: {', '.join(missing)}")
        return self


class BackupTargetUpdate(BackupTargetBase):
    # Blank keeps the stored secret.
    secret_access_key: Optional[str] = Field(None, max_length=255)


class BackupTargetResponse(BaseModel):
    id: int
    name: str
    kind: str
    enabled: bool
    prune_enabled: bool
    host: Optional[str] = None
    port: Optional[int] = None
    username: Optional[str] = None
    path: Optional[str] = None
    endpoint_url: Optional[str] = None
    region: Optional[str] = None
    bucket: Optional[str] = None
    prefix: Optional[str] = None
    access_key_id: Optional[str] = None
    has_secret: bool
    public_key: Optional[str] = None  # sftp: paste into the server's authorized_keys
    host_key_fingerprint: Optional[str] = None  # sftp: the trusted one, if any
    last_result: Optional[BackupTargetResult] = None


class BackupTargetTestResult(BaseModel):
    ok: bool
    message: str
    # Set when an SFTP server's host key is not trusted yet (or has changed):
    # the admin compares the fingerprint, then sends host_key back to trust it.
    host_key: Optional[str] = None
    host_key_fingerprint: Optional[str] = None
    host_key_changed: bool = False


class BackupTrustHostKey(BaseModel):
    host_key: str = Field(..., max_length=2000)


class BackupOverview(BaseModel):
    enabled: bool
    enabled_at: Optional[datetime] = None
    schedule_mode: str
    daily_time: str
    schedule_timezone: str
    interval_hours: int
    keep_daily: int
    keep_weekly: int
    keep_monthly: int
    notify_on_failure: bool
    key_fingerprint: Optional[str] = None
    key_created_at: Optional[datetime] = None
    scheduler_mode: str  # BACKUP_SCHEDULER: cron | internal | off
    last_scheduler_check_at: Optional[datetime] = None
    scheduler_note: Optional[str] = None  # set when the scheduler looks absent
    backup_dir: str
    local_count: int
    local_bytes: int
    last_success_at: Optional[datetime] = None
    overdue: bool
    running: bool


# ========== Off-net log ==========

class OffNetLogEntryCreate(BaseModel):
    """POST/PUT /nets/{id}/off-net-log. A station logging its own activity
    has from_station set to its own callsign server-side, whatever it sends."""
    occurred_at: datetime
    from_station: Optional[str] = Field(None, max_length=100)
    to_station: str = Field(min_length=1, max_length=200)
    channel: Optional[str] = Field(None, max_length=200)
    message: str = Field(min_length=1, max_length=1000)
    message_id: Optional[str] = Field(None, max_length=100)

    @field_validator('occurred_at')
    @classmethod
    def to_utc(cls, v: datetime) -> datetime:
        # SQLite keeps the wall-clock digits and drops the offset, so store UTC.
        from datetime import timezone
        return v.astimezone(timezone.utc) if v.tzinfo else v.replace(tzinfo=timezone.utc)

    @field_validator('from_station', 'to_station', 'channel', 'message', 'message_id')
    @classmethod
    def strip_text(cls, v):
        if v is None:
            return v
        v = v.strip()
        return v or None


class OffNetLogReview(BaseModel):
    status: Literal['accepted', 'rejected']


class OffNetLogEntryResponse(BaseModel):
    id: int
    net_id: int
    occurred_at: datetime
    from_station: str
    to_station: str
    channel: Optional[str] = None
    message: str
    message_id: Optional[str] = None
    status: str
    entered_by_user_id: Optional[int] = None
    entered_by_callsign: Optional[str] = None
    reviewed_by_callsign: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    # What the viewer may do with this entry (routers/off_net_log.py).
    can_edit: bool = False
    can_review: bool = False


class OffNetLogListResponse(BaseModel):
    entries: List[OffNetLogEntryResponse]
    # The viewer's own abilities on this net, for the add form.
    can_add: bool = False          # checked in, or net control staff
    adds_accepted: bool = False    # entries count without review (may_log_off_net)
    can_review: bool = False
    own_callsign: Optional[str] = None
    pending_count: int = 0


# ========== TRAINING SESSIONS (Help > Training) ==========

def _naive_utc(v: Optional[datetime]) -> Optional[datetime]:
    """A posted time as naive UTC, the way every instant is stored. The app
    sends an ISO string ending in Z; a value with no zone is taken as UTC."""
    if v is not None and v.tzinfo is not None:
        return v.astimezone(timezone.utc).replace(tzinfo=None)
    return v


class TrainingSessionBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    starts_at: datetime
    ends_at: Optional[datetime] = None
    location: Optional[str] = Field(None, max_length=300)
    online_url: Optional[str] = Field(None, max_length=500)
    details: Optional[str] = Field(None, max_length=4000)  # Markdown

    @field_validator('title')
    @classmethod
    def strip_title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError('Title is required')
        return v

    @field_validator('location', 'details')
    @classmethod
    def blank_to_none(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator('online_url')
    @classmethod
    def http_url_only(cls, v: Optional[str]) -> Optional[str]:
        # Only web links: the link is rendered as a button that opens in a new tab.
        if v is None:
            return None
        v = v.strip()
        if not v:
            return None
        if not re.match(r'^https?://\S+$', v, re.IGNORECASE):
            raise ValueError('The online meeting link must start with http:// or https://')
        return v

    @field_validator('starts_at', 'ends_at')
    @classmethod
    def to_naive_utc(cls, v: Optional[datetime]) -> Optional[datetime]:
        return _naive_utc(v)

    @model_validator(mode='after')
    def ends_after_starts(self):
        if self.ends_at is not None and self.ends_at <= self.starts_at:
            raise ValueError('The end time must be after the start time')
        return self


class TrainingSessionCreate(TrainingSessionBase):
    pass


class TrainingSessionUpdate(TrainingSessionBase):
    """The edit form sends every field, so an update replaces the whole session."""


class TrainingSessionResponse(BaseModel):
    id: int
    title: str
    starts_at: datetime
    ends_at: Optional[datetime] = None
    location: Optional[str] = None
    # Null for a signed-out visitor, who is told one exists via has_online_link.
    online_url: Optional[str] = None
    has_online_link: bool = False
    details: Optional[str] = None
    # The signed-in viewer closed this session's banner. Always False for a
    # guest, whose browser remembers it instead.
    banner_dismissed: bool = False


# ========== NET AND SCHEDULE LOGO LIBRARY (routers/net_logos.py) ==========

class LogoLibraryEntry(BaseModel):
    """One logo already on the site, with the schedules and nets using it."""
    logo_url: str
    used_by: List[str]


class LogoUseNet(BaseModel):
    id: int
    name: str
    status: NetStatus
    date: Optional[datetime] = None  # started_at, else scheduled_start_time


class LogoUseSchedule(BaseModel):
    id: int
    name: str


class LogoUses(BaseModel):
    """Nets and schedules the viewer may change that show one logo."""
    nets: List[LogoUseNet]
    schedules: List[LogoUseSchedule]


class LogoApplyRequest(BaseModel):
    """Point these nets and schedules at a logo already in use."""
    logo_url: str = Field(..., max_length=500)
    net_ids: List[int] = Field(default_factory=list, max_length=500)
    schedule_ids: List[int] = Field(default_factory=list, max_length=500)


class LogoApplyResponse(BaseModel):
    logo_url: str
    updated_nets: int
    updated_schedules: int


# ========== SIGN-IN PROVIDERS (Google, Microsoft, other OpenID Connect) ==========
# services/sign_in_providers.py, routers/sign_in_providers.py.

_PROVIDER_KINDS = ("google", "microsoft", "oidc")
_SLUG_RE = r"^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$"
_DOMAIN_RE = r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$"
_TENANT_RE = r"^[A-Za-z0-9.-]{1,64}$"


def _clean_domains(value: Optional[List[str]]) -> Optional[List[str]]:
    import re
    if value is None:
        return None
    cleaned = []
    for raw in value:
        domain = (raw or "").strip().lower().lstrip("@")
        if not domain:
            continue
        if not re.match(_DOMAIN_RE, domain):
            raise ValueError(f"{raw!r} isn't a domain, like example.org")
        if domain not in cleaned:
            cleaned.append(domain)
    return cleaned


def _clean_tenant(value: Optional[str]) -> Optional[str]:
    import re
    value = (value or "").strip()
    if not value or value.lower() == "common":
        return None
    if not re.match(_TENANT_RE, value):
        raise ValueError("Enter the tenant ID, or the organization's domain, like contoso.onmicrosoft.com")
    return value


def _clean_issuer(value: Optional[str]) -> Optional[str]:
    value = (value or "").strip().rstrip("/")
    if not value:
        return None
    if not value.startswith("https://") or any(ch.isspace() for ch in value):
        raise ValueError("The issuer address must start with https://")
    return value


class SignInProviderPublic(BaseModel):
    """What the sign-in page and Profile show: enabled providers only."""
    slug: str
    label: str
    kind: str


class SignInProviderAdmin(BaseModel):
    """A provider as Admin > Security shows it. The client secret is never
    sent back, only whether one is set and still readable."""
    id: int
    slug: str
    kind: str
    label: str
    enabled: bool
    client_id: str
    has_client_secret: bool
    client_secret_readable: bool
    issuer_url: Optional[str] = None
    microsoft_tenant: Optional[str] = None
    allowed_domains: List[str] = []
    allow_signup: bool
    redirect_uri: str
    linked_accounts: int = 0


class SignInProviderCreate(BaseModel):
    kind: Literal["google", "microsoft", "oidc"]
    # Google and Microsoft default to their own name. Other needs one.
    slug: Optional[str] = Field(None, pattern=_SLUG_RE)
    label: str = Field(..., min_length=1, max_length=60)
    enabled: bool = False
    client_id: str = Field(..., min_length=1, max_length=255)
    client_secret: Optional[str] = Field(None, max_length=1000)
    issuer_url: Optional[str] = None
    microsoft_tenant: Optional[str] = None
    allowed_domains: List[str] = []
    allow_signup: bool = True

    _domains = field_validator("allowed_domains")(_clean_domains)
    _tenant = field_validator("microsoft_tenant")(_clean_tenant)
    _issuer = field_validator("issuer_url")(_clean_issuer)

    @model_validator(mode="after")
    def _kind_rules(self):
        self.label = self.label.strip()
        self.client_id = self.client_id.strip()
        if self.client_secret is not None:
            self.client_secret = self.client_secret.strip() or None
        if self.kind in ("google", "microsoft"):
            self.slug = self.slug or self.kind
            self.issuer_url = None
        elif not self.slug:
            raise ValueError("Give this provider a short name for its address, like authentik")
        elif not self.issuer_url:
            raise ValueError("Enter the provider's issuer address")
        if self.kind != "microsoft":
            self.microsoft_tenant = None
        return self


class SignInProviderUpdate(BaseModel):
    """Every field optional. client_secret: leave out to keep the one saved."""
    label: Optional[str] = Field(None, min_length=1, max_length=60)
    enabled: Optional[bool] = None
    client_id: Optional[str] = Field(None, min_length=1, max_length=255)
    client_secret: Optional[str] = Field(None, max_length=1000)
    issuer_url: Optional[str] = None
    microsoft_tenant: Optional[str] = None
    allowed_domains: Optional[List[str]] = None
    allow_signup: Optional[bool] = None

    _domains = field_validator("allowed_domains")(_clean_domains)
    _tenant = field_validator("microsoft_tenant")(_clean_tenant)
    _issuer = field_validator("issuer_url")(_clean_issuer)


class SignInProviderTestResult(BaseModel):
    ok: bool
    problems: List[str] = []
    issuer: Optional[str] = None


class ProviderExchangeRequest(BaseModel):
    code: str = Field(..., min_length=10, max_length=200)


class ProviderLinkStart(BaseModel):
    """The address the browser opens to link a provider to this account."""
    url: str


class LinkedSignIn(BaseModel):
    id: int
    provider_slug: str
    provider_label: str
    kind: str
    email_at_link: Optional[str] = None
    linked_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None


# ========== TEAMS ==========

class TeamActions(BaseModel):
    see_members_view: bool
    see_directory: bool
    see_full_roster: bool
    edit_team: bool
    change_settings: bool
    manage_units: bool
    manage_grants: bool
    review_applications: bool
    create_member_record: bool
    see_history: bool
    export_directory: bool
    export_staff_roster: bool
    link_section: bool
    answer_section_link: bool
    see_section_share: bool
    see_county_sheet: bool
    see_counties: bool
    apply: bool
    # Team pages only (teams_core.py::_overview), so the roster's actions read as before.
    manage_training: bool = False
    see_tag_boards: bool = False
    see_hours: bool = False
    manage_tag_devices: bool = False
    see_setup: bool = False
    see_decisions: bool = False


def _team_name(value: str) -> str:
    """One printable line. It goes into email subjects, file names and page
    titles, so no line break, tab or other control character."""
    from unicodedata import category

    name = value.strip()
    if not name:
        raise ValueError("Enter a name")
    if any(category(ch) in ("Cc", "Zl", "Zp") for ch in name):
        raise ValueError("Enter a name on one line, without tabs or control characters")
    return name


def _team_programs(values: list[str]) -> list[str]:
    if any(value not in PROGRAMS for value in values):
        raise ValueError("Choose a listed program")
    return list(dict.fromkeys(values))


TeamName = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_team_name)]
def _team_country(value: str) -> str:
    from app.teams.constants import COUNTRY_CODES

    if value not in COUNTRY_CODES:
        raise ValueError("Choose a listed country")
    return value


# A station's callsign as it is given on the air: WS1EC, WS1EC/HF.
StationCallsign = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, max_length=20, pattern=r"^[A-Za-z0-9]{3,10}(/[A-Za-z0-9]{1,8})*$")]
TeamCountry = Annotated[str, Field(pattern=r"^[A-Z]{2}$", min_length=2, max_length=2), AfterValidator(_team_country)]
# What a member or staff write about themselves, a record or a team.
TeamLongText = Annotated[str, Field(max_length=4000)]
TeamRegion = Annotated[str, Field(max_length=100)]
TeamPrograms = Annotated[list[str], AfterValidator(_team_programs)]


class TeamCreate(BaseModel):
    name: TeamName
    kind: Literal["team", "section"] = "team"
    description: TeamLongText | None = None
    region: TeamRegion | None = None
    country: TeamCountry | None = None
    programs: TeamPrograms = Field(default_factory=list)
    # The creator's browser time zone (IANA). Unknown names are ignored, not
    # refused: the team falls back to the creator's profile zone, then UTC.
    timezone: str | None = Field(None, max_length=64)


class TeamGettingStartedStep(BaseModel):
    key: Literal["add_members", "invite_members", "name_manager", "link_section", "add_agency", "choose_training",
                 "add_library"]
    done: bool


class TeamGettingStarted(BaseModel):
    steps: list[TeamGettingStartedStep]


class TeamVersion(BaseModel):
    version: int = Field(ge=1, strict=True)


class TeamDeletion(TeamVersion):
    """POST /teams/{id}/delete. name: the team's name, typed to confirm."""
    name: str = Field(max_length=200)


class TeamClearContact(TeamVersion):
    """POST .../clear-contact. delete_training (off unless sent): also delete
    the former member's training records, level sign-offs and certificate
    files, when the member asks for that."""
    delete_training: bool = Field(False, strict=True)


class TeamUpdate(BaseModel):
    version: int = Field(ge=1, strict=True)
    name: TeamName = Field(default_factory=str)
    callsign: StationCallsign | None = None
    description: TeamLongText | None = None
    region: TeamRegion | None = None
    country: TeamCountry | None = None
    programs: TeamPrograms = Field(default_factory=list)
    discoverable: bool = False


class LinkedSchedule(TeamIdentity):
    is_active: bool
    team_only: bool


class LinkedNet(TeamIdentity):
    team_only: bool
    status: NetStatus
    scheduled_start_time: datetime | None
    started_at: datetime | None


class TeamLinkedActivity(BaseModel):
    schedules: list[LinkedSchedule]
    nets: list[LinkedNet]
    may_unlink: bool


class TeamOverview(TeamIdentity):
    callsign: str | None
    kind: str
    region: str | None
    country: str | None
    programs: list[str]
    discoverable: bool
    archived: bool
    # The date an archived team is deleted, when an administrator asked for that.
    delete_after: datetime | None = None
    actions: TeamActions


class TeamListItem(TeamOverview):
    member_count: int


class MyTeamListItem(TeamListItem):
    stage: str


class TeamList(BaseModel):
    my_teams: list[MyTeamListItem]
    other_teams: list[TeamListItem]


class TeamStats(BaseModel):
    member_count: int
    hours_this_month: float | None
    hours_this_year: float | None


class TeamOwnSectionLink(BaseModel):
    """A team's own pending or active link, for whoever may manage it."""
    id: int
    version: int
    section_team_id: int
    name: str
    status: str
    requested_at: datetime
    accepted_at: datetime | None


class TeamDetailActions(TeamActions):
    see_section_calendar: bool
    see_section_meeting_attendance: bool = False
    see_section_capabilities: bool = False
    see_section_check_ins: bool = False
    see_exercises: bool
    see_incidents: bool = False


class TeamDetail(TeamOverview):
    actions: TeamDetailActions
    may_import_kinds: list[str] = Field(default_factory=list)
    description: str | None
    stats: TeamStats | None = None
    section: TeamIdentity | None = None
    section_link: TeamOwnSectionLink | None = None
    version: int | None = None
    # Sent to a team administrator only: the team page offers Setup while true.
    setup_unfinished: bool | None = None
    # Sent to team staff only: the decision log has an entry to open.
    has_decisions: bool | None = None


# Why a team chose a value, for the decision log. Never required.
DecisionReason = Annotated[str, Field(max_length=500)]


class TeamSettingUpdate(TeamVersion):
    value: Any
    reason: DecisionReason | None = None


class TeamSettingResponse(BaseModel):
    version: int
    key: str
    label: str
    value: Any
    default: Any
    governs: str
    changed_at: datetime | None
    may_change: bool


class TeamSetupStep(BaseModel):
    key: str
    status: Literal["done", "skipped"] | None


class TeamSetupStepUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    status: Literal["done", "skipped"]


class TeamBackupLeader(BaseModel):
    membership_id: int
    appointment_id: int
    name: str | None
    callsign: str | None


class TeamSetupResponse(BaseModel):
    steps: list[TeamSetupStep]
    finished: bool
    may_change: bool
    my_membership_id: int | None
    backup: TeamBackupLeader | None
    backup_title: str


class TeamDecisionHint(BaseModel):
    """A hint as it read when the decision was made."""
    key: str
    strength: Literal["requirement", "recommendation", "delegated", "local_example"]
    text: str
    source_title: str
    edition: str
    url: str


class TeamHint(TeamDecisionHint):
    attaches_to: str
    reviewed: date
    stale: bool
    conflict: str | None


class TeamHintList(BaseModel):
    catalog_version: str
    hints: list[TeamHint]


class TeamDecision(BaseModel):
    id: int
    created_at: datetime
    actor_label: str | None
    setting: str
    label: str
    previous: Any
    value: Any
    hint: TeamDecisionHint | None
    reason: str | None


class TeamDecisionList(BaseModel):
    entries: list[TeamDecision]
    next_before_id: int | None


class TeamUnitCreate(BaseModel):
    name: TeamName
    parent_id: int | None = None
    sort_order: int = 0


class TeamUnitUpdate(TeamVersion):
    name: TeamName = Field(default_factory=str)
    parent_id: int | None = None
    sort_order: int = 0


class TeamUnitResponse(TeamIdentity):
    version: int
    parent_id: int | None
    level: int
    sort_order: int
    created_at: datetime
    archived_at: datetime | None


class TeamGrantCreate(BaseModel):
    membership_id: int
    kind: str
    unit_id: int | None = None
    include_descendants: bool = False

    @field_validator("kind")
    @classmethod
    def known_grant_kind(cls, value: str) -> str:
        from app.teams.constants import GRANT_KINDS

        if value not in GRANT_KINDS:
            raise ValueError("Choose a listed grant")
        return value


class TeamGrantResponse(BaseModel):
    version: int
    id: int
    membership_id: int
    name: str | None
    callsign: str | None
    kind: str
    unit_id: int | None
    include_descendants: bool
    granted_at: datetime
    granted_by_id: int | None
    granted_by: str | None


class TeamSectionLinkEnd(TeamVersion):
    link_id: int


class TeamSectionLinkCreate(BaseModel):
    section_team_id: int


class TeamSectionLinkResponse(BaseModel):
    version: int
    id: int
    team_id: int
    section_team_id: int
    name: str
    region: str | None
    status: str
    requested_at: datetime
    accepted_at: datetime | None
    ended_at: datetime | None
    # Whether the viewer may open the linked team's page. Set only by the
    # section's list, so the page links only the rows that will open.
    may_open: bool = False


class TeamSectionContact(BaseModel):
    email: str | None
    phone_cell: str | None
    phone_home: str | None
    ok_to_text: bool | None
    ok_to_call: bool | None


# ========== CONTACTS (app/teams/contacts.py) ==========
# A node that holds Winlink or packet mail for pickup with no internet.

def _packet_address(value: str) -> str:
    """CALL@BBS, with the area parts after the BBS if given
    (addressee@BBS.#area.state.country.continent)."""
    value = re.sub(r"\s+", "", value).upper()
    if value and not re.fullmatch(r"[A-Z0-9]+(-\d{1,2})?@[A-Z0-9]+(-\d{1,2})?(\.#?[A-Z0-9]+)*", value):
        raise ValueError("Enter a packet address such as W1AW@W1AW.#AREA.CT.USA.NOAM.")
    return value


PacketAddress = Annotated[str, StringConstraints(max_length=100), AfterValidator(_packet_address)]
# Kept as text in the stored list, so a saved list and a new one compare equal.
PostOfficeDay = Annotated[date, PlainSerializer(lambda day: day.isoformat(), return_type=str)]
PostOfficeText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class PostOffice(BaseModel):
    """kind: winlink holds what is left there until it is collected from the
    same node; pickup is a station in Winlink's radio-only network, which other
    gateways relay to; bbs is a packet mailbox. no_internet_on: the day
    someone confirmed it holds mail with no internet, None while unconfirmed."""
    model_config = {"extra": "forbid"}
    callsign: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9/]{3,10}(-\d{1,2})?$")]
    kind: Literal["winlink", "pickup", "bbs"]
    reach: PostOfficeText = ""   # frequency and mode
    place: PostOfficeText = ""
    check: PostOfficeText = ""   # when mail there is checked
    no_internet_on: PostOfficeDay | None = None
    no_internet_by: PostOfficeText = ""
    tested_on: PostOfficeDay | None = None


def _no_repeats(nodes: list[PostOffice]) -> list[PostOffice]:
    if len({(node.callsign, node.kind) for node in nodes}) != len(nodes):
        raise ValueError("A node is on the list twice.")
    return nodes


PostOffices = Annotated[list[PostOffice], Field(max_length=10), AfterValidator(_no_repeats)]


class HamExtension(BaseModel):
    """An extension on a phone system run by hams, which the public phone
    network doesn't reach. extension: as dialed inside that service."""
    model_config = {"extra": "forbid"}
    service: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    extension: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9*#+.-]{1,20}$")]


def _extensions_once(extensions: list[HamExtension]) -> list[HamExtension]:
    if len({(one.service.casefold(), one.extension.casefold()) for one in extensions}) != len(extensions):
        raise ValueError("An extension is on the list twice.")
    return extensions


HamExtensions = Annotated[list[HamExtension], Field(max_length=10), AfterValidator(_extensions_once)]
StationName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]


class TeamStationDesk(BaseModel):
    """One position at a station, such as the HF desk. What is blank is the
    station's own."""
    model_config = {"extra": "forbid"}
    name: Annotated[StationName, StringConstraints(min_length=1)]
    callsign: StationCallsign | Literal[""] = ""
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    winlink_address: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    packet_address: PacketAddress = ""
    extensions: HamExtensions = Field(default_factory=list)


def _desks_once(desks: list[TeamStationDesk]) -> list[TeamStationDesk]:
    if len({desk.name.casefold() for desk in desks}) != len(desks):
        raise ValueError("Give each desk its own name.")
    return desks


class TeamOwnStation(TeamStationDesk):
    """A station of the team's own, such as the EOC's radio room, and how to
    reach it. Never a password: anyone on the team reads this. Two stations can
    share a callsign, so a name tells them apart."""
    name: StationName = ""
    callsign: StationCallsign
    use: PostOfficeText = ""     # where it is, or when it is on the air
    email: EmailStr | Literal[""] = ""
    desks: Annotated[list[TeamStationDesk], Field(max_length=10), AfterValidator(_desks_once)] = Field(default_factory=list)


def _stations_once(stations: list[TeamOwnStation]) -> list[TeamOwnStation]:
    if len({(station.name or station.callsign).casefold() for station in stations}) != len(stations):
        raise ValueError("Give each station its own name.")
    return stations


TeamOwnStations = Annotated[list[TeamOwnStation], Field(max_length=10), AfterValidator(_stations_once)]


class TeamContactsUpdate(BaseModel):
    """version is 0 for a list nobody has saved yet. stations: left as they
    are when not sent."""
    version: int = Field(ge=0, strict=True)
    nodes: PostOffices
    stations: TeamOwnStations | None = None


class TeamContactsResponse(BaseModel):
    version: int
    nodes: list[PostOffice]
    stations: list[TeamOwnStation]
    updated_at: datetime | None
    may_edit: bool


class TeamMemberContact(BaseModel):
    """Everything but the name, callsign and titles is None unless the member
    shares their contact details with the team."""
    id: int
    name: str | None
    callsign: str | None
    titles: list[str]
    shared: bool
    email: str | None = None
    phone_cell: str | None = None
    phone_home: str | None = None
    ok_to_text: bool | None = None
    ok_to_call: bool | None = None
    winlink_address: str | None = None
    packet_address: str | None = None
    ham_extensions: list[HamExtension] | None = None


class TeamSectionPerson(BaseModel):
    name: str | None
    callsign: str | None
    titles: list[str]
    # Leaders only. The mail addresses and nodes only with their contact details.
    license_class: str | None = None
    winlink_address: str | None = None
    packet_address: str | None = None
    post_offices: list[PostOffice] | None = None
    contact: TeamSectionContact | None = None


class MeetingRepresentative(BaseModel):
    name: str | None
    callsign: str | None
    titles: list[str]


class SectionMeetingLine(BaseModel):
    date: date
    name: str
    who: list[MeetingRepresentative]
    count: int


class SectionMeetingCell(BaseModel):
    status: Literal["present", "not_recorded", "not_shared", "no_ec", "not_linked"]
    who: list[MeetingRepresentative]
    count: int
    represented_by: str | None
    version: int


class SectionMeetingCounty(BaseModel):
    county_id: int | None
    team_id: int | None
    name: str
    cells: list[SectionMeetingCell]
    attended: int
    counted: int


class SectionMeetingHeading(BaseModel):
    id: int
    date: date
    name: str
    open: bool
    may_open: bool


class SectionMeetingAttendance(BaseModel):
    section_name: str
    month: str
    timezone: str
    actions: dict[str, bool]
    meetings: list[SectionMeetingHeading]
    counties: list[SectionMeetingCounty]


class SectionMeetingEntry(BaseModel):
    county_id: int | None = Field(default=None, gt=0)
    team_id: int | None = Field(default=None, gt=0)
    represented_by: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    version: int = Field(ge=0, strict=True)


class CapabilityCounts(BaseModel):
    reported: int
    tested: int
    needs_confirmation: int
    not_stated: int


class CapabilityHeading(BaseModel):
    label: str
    definition: str


class CapabilityShare(BaseModel):
    active_members: int
    headings: list[CapabilityHeading]
    counts: list[CapabilityCounts]


# FEMA, Homeland Security Exercise and Evaluation Program (HSEEP), January 2020,
# tables 2.3 to 2.9: four discussion-based exercises, then three operations-based ones.
# https://www.fema.gov/sites/default/files/2020-04/Homeland-Security-Exercise-and-Evaluation-Program-Doctrine-2020-Revision-2-2-25.pdf
ExerciseType = Literal["seminar", "workshop", "tabletop", "game", "drill", "functional", "full-scale"]
ExerciseMode = Literal["at_table", "from_home", "deployed"]
ExerciseNumber = Annotated[int, Field(strict=True, ge=0, le=1_000_000)]


class ExerciseChange(BaseModel):
    """What someone saves about one exercise. Null is "nobody has said"."""
    exercise_type: ExerciseType | None = None
    modes: list[ExerciseMode] = Field(default_factory=list, max_length=3)
    message_goal: ExerciseNumber | None = None
    messages_passed: ExerciseNumber | None = None
    counts_as_exercise: bool = False
    version: int = Field(ge=0)


class ExerciseEditor(ExerciseChange):
    # Its kind and purposes don't already say it is an exercise.
    may_mark: bool
    # Drill messages filed on its net, as a suggestion. Null with no net.
    filed_messages: int | None


class ExerciseLine(BaseModel):
    """One exercise as a section reads it: no link, place, name of a person or words of a report."""
    name: str
    date: date
    status: Literal["planned", "started", "finished"]
    exercise_type: ExerciseType | None
    modes: list[ExerciseMode]
    took_part: int
    message_goal: int | None
    messages_passed: int | None
    # Null until it is finished, and for a net with no activity, which has nowhere to write one.
    report_written: bool | None
    to_fix: int


class ExerciseCounty(BaseModel):
    """took_part and messages_passed add up finished exercises. Nulls where the
    county shares nothing, never zeros."""
    name: str
    status: Literal["shared", "not_shared", "no_team"]
    finished: int | None = None
    planned: int | None = None
    took_part: int | None = None
    messages_passed: int | None = None
    exercises: list[ExerciseLine] = []


class ExerciseProgress(BaseModel):
    year: int
    count: int
    goal: int | None


class ExercisePerson(BaseModel):
    membership_id: int
    name: str | None
    callsign: str | None


class ExerciseMemberCount(ExercisePerson):
    count: int


class TeamExerciseLine(ExerciseLine):
    """The same on the team's own page. people: null when this viewer may not
    read who was there; url: null for section leadership from outside the team."""
    kind: Literal["planned", "board", "net"]
    id: int
    url: str | None
    people: list[ExercisePerson] | None
    may_edit: bool


class ExerciseYear(BaseModel):
    year: int
    current_year: int
    team_name: str
    goal: int | None
    finished: int
    own: ExerciseProgress | None
    # With members, for those who may read everyone's participation.
    member_goal: int | None
    members: list[ExerciseMemberCount] | None
    exercises: list[TeamExerciseLine]
    # A section's page only.
    counties: list[ExerciseCounty] | None


class TeamSectionShare(BaseModel):
    leadership: list[TeamSectionPerson] | None = None
    member_list: list[TeamSectionPerson] | None = None
    deputy_named: bool | None = None
    monthly_report: dict | None = None
    net_participation: int | None = None
    meeting_attendance: list[SectionMeetingLine] | None = None
    capabilities: CapabilityShare | None = None
    exercises: ExerciseCounty | None = None


class TeamMemberCreate(BaseModel):
    first_name: str | None = Field(None, max_length=100)
    last_name: str | None = Field(None, max_length=100)
    callsign: str | None = Field(None, max_length=50)
    email: EmailStr | None = Field(None, max_length=255)
    phone_cell: str | None = Field(None, max_length=40)
    phone_home: str | None = Field(None, max_length=40)
    ok_to_text: bool | None = None
    ok_to_call: bool | None = None
    stage: Literal["interested", "trainee", "active", "reserve", "historical", "external"] = "interested"
    historical_disposition: Literal["left", "transferred", "silent_key", "other"] | None = None
    historical_on: date | None = None
    units: list[int] = Field(default_factory=list)

    @model_validator(mode="after")
    def has_name(self):
        if not ((self.first_name or "").strip() or (self.last_name or "").strip()):
            raise ValueError("Enter a first or last name")
        if self.stage == "historical" and (self.historical_disposition is None or self.historical_on is None):
            raise ValueError("Enter why they left and the date they left")
        if self.stage != "historical" and (self.historical_disposition is not None or self.historical_on is not None):
            raise ValueError("Why they left and the date left apply only to a Former record")
        return self


class TeamProfileUpdate(BaseModel):
    model_config = {"extra": "allow"}
    version: int = Field(ge=1, strict=True)
    at_member_request: bool = False
    first_name: str | None = Field(None, max_length=100)
    last_name: str | None = Field(None, max_length=100)
    callsign: str | None = Field(None, max_length=50)
    gmrs_callsign: str | None = Field(None, max_length=50)
    email: EmailStr | None = Field(None, max_length=255)
    email_mode: Literal["account", "own"] | None = None
    phone_cell: str | None = Field(None, max_length=40)
    phone_home: str | None = Field(None, max_length=40)
    ok_to_text: bool | None = None
    ok_to_call: bool | None = None
    address: TeamLongText | None = None
    town: str | None = Field(None, max_length=100)
    county: str | None = Field(None, max_length=100)
    deployment: Literal["willing", "unable", "not_willing", "conditional", "unknown"] | None = None
    participation: list[Literal["home", "mobile", "field", "remote"]] | None = None
    skills: TeamLongText | None = None
    other_memberships: TeamLongText | None = None
    license_class: str | None = Field(None, max_length=40)
    winlink_address: str | None = Field(None, max_length=100)
    packet_address: PacketAddress | None = None
    ham_extensions: Annotated[HamExtensions | None, AfterValidator(lambda extensions: extensions or None)] = None
    # null or an empty list goes back to the team's list.
    post_offices: Annotated[PostOffices | None, AfterValidator(lambda nodes: nodes or None)] = None
    # The step, and each step's date (background_check_on is the approved
    # date); Checked by is one of the team's served agencies. Who may set which
    # is access.py (BACKGROUND, may_mark_background_submitted).
    background_check: Literal["unknown", "not_started", "sent", "submitted", "approved"] | None = None
    background_check_on: date | None = None
    background_check_sent_on: date | None = None
    background_check_submitted_on: date | None = None
    background_check_agency_id: int | None = None
    share_with_team: bool | None = None
    share_with_section: bool | None = None
    staff_note: TeamLongText | None = None
    # The team's own fields: {key: value, or null to clear}. Checked per
    # field kind in app/teams/custom_fields.py::parse_value; who may set
    # each is access.custom_field_write.
    custom_fields: dict[str, Any] | None = None


# ========== MEMBER STATIONS (teams/stations.py) ==========
def _station_list(allowed):
    def check(values):
        return ordered_station_values(values, allowed)
    return check


StationBands = Annotated[list[str], AfterValidator(_station_list(STATION_BANDS))]
StationModes = Annotated[list[str], AfterValidator(_station_list(STATION_MODES))]
StationPowerSources = Annotated[list[str], AfterValidator(_station_list(STATION_POWER_SOURCES))]
StationKind = Literal["home", "vehicle", "portable", "deployable"]
StationFunction = Literal["net_control", "relay", "messages", "winlink_client", "winlink_rms", "packet_bbs",
                          "aprs", "other"]
StationPath = Literal["telnet", "rf_gateway", "rf_peer"]


def _one_of(allowed, what):
    def check(value):
        if value is not None and value not in allowed:
            raise ValueError(f"Choose a listed {what}.")
        return value
    return check


StationBand = Annotated[str, AfterValidator(_one_of(STATION_BANDS, "band"))]
StationMode = Annotated[str, AfterValidator(_one_of(STATION_MODES, "mode"))]


class TeamStationCombinationIn(BaseModel):
    """One combination in a station edit: a band and mode that work together
    on the station, with an optional function and Winlink path. id names an
    existing combination to keep (changed or not); leave it out to add one.
    Which path goes with which combination is checked in
    stations.combination_problem."""
    model_config = {"extra": "forbid"}
    id: int | None = None
    band: StationBand
    mode: StationMode
    function: StationFunction | None = None
    path: StationPath | None = None


class TeamStationFields(BaseModel):
    """What a member or staff may set on a station. An empty list means
    "not stated", never "none". combinations, when sent, is the station's
    whole list: an existing one left out is removed (its tests stay)."""
    model_config = {"extra": "forbid"}
    combinations: list[TeamStationCombinationIn] | None = Field(None, max_length=STATION_MAX_COMBINATIONS)
    kind: StationKind | None = None
    name: str | None = Field(None, min_length=1, max_length=60)
    bands: StationBands | None = Field(None, max_length=40)
    modes: StationModes | None = Field(None, max_length=40)
    max_power_watts: float | None = Field(None, gt=0, le=1500)
    power_sources: StationPowerSources | None = Field(None, max_length=10)
    backup_hours: float | None = Field(None, ge=0, le=1000)
    antenna: str | None = Field(None, max_length=1000)
    notes: str | None = Field(None, max_length=2000)
    # The member's equipment items this station uses, the whole list (an
    # item left out is no longer used by it). Each must be on the same
    # member's list (routers/teams_stations.py::_apply_items).
    item_ids: list[int] | None = Field(None, max_length=60)

    @field_validator("name", "antenna", "notes")
    @classmethod
    def _strip(cls, value):
        if value is None:
            return None
        value = value.strip()
        return value or None


class TeamStationCreate(TeamStationFields):
    kind: StationKind
    name: str = Field(min_length=1, max_length=60)

    @field_validator("name")
    @classmethod
    def _named(cls, value):
        if not value:
            raise ValueError("Enter a name for the station.")
        return value


class TeamStationUpdate(TeamStationFields):
    version: int = Field(ge=1, strict=True)


class TeamStationResponse(BaseModel):
    id: int
    kind: str
    name: str
    bands: list[str]
    modes: list[str]
    max_power_watts: float | None = None
    power_sources: list[str]
    backup_hours: float | None = None
    antenna: str | None = None
    notes: str | None = None
    status: str
    updated_at: datetime | None = None
    version: int
    # The member page and the station routes: each combination with its
    # readiness, and the station's tests newest first.
    combinations: list["TeamStationCombinationResponse"] | None = None
    tests: list["TeamStationTestResponse"] | None = None
    # Only when the station uses items (left out otherwise, so a member with
    # none reads exactly what they did): the items, and the derived lines
    # where it shares them with another station (teams/equipment.py).
    equipment: list["TeamStationItem"] | None = None
    shared: "TeamStationShared | None" = None


class TeamStationItem(BaseModel):
    """An item as a station lists it: never the serial or the note."""
    id: int
    category: str
    make_model: str
    status: str
    out_of_service_reason: str | None = None


class TeamStationSharedLine(BaseModel):
    station_id: int
    station: str
    kind: str
    items: list[str]  # make and model of each item the two stations share


class TeamStationShared(BaseModel):
    """Derived on read from the shared items, never stored. taken_from: on a
    portable or deployable station, each home or vehicle station it shares
    items with. used_by: on a home or vehicle station, each portable or
    deployable station that shares items with it (the station is without
    them while that one is out). also_used_by: every other pair that shares
    items (home and vehicle, kit and kit), on both stations; nothing says
    either one is without the item."""
    taken_from: list[TeamStationSharedLine]
    used_by: list[TeamStationSharedLine]
    also_used_by: list[TeamStationSharedLine]


class TeamStationReadiness(BaseModel):
    """Derived from the combination's tests (stations.readiness), never stored.
    state: not_tested, worked, retest, partial or failed."""
    state: str
    worked_on: date | None = None
    reviewed: bool
    last_tested_on: date | None = None
    changed: list[str]  # setup fields changed since the newest test


class TeamStationCombinationResponse(BaseModel):
    id: int
    band: str
    mode: str
    function: str | None = None
    path: str | None = None
    readiness: TeamStationReadiness


class TeamStationTestResponse(BaseModel):
    id: int
    combination_id: int | None = None  # None once the combination was removed
    combination: dict[str, Any]  # band, mode, function, path as tested
    tested_on: date
    result: str
    path: str | None = None
    endpoint: str | None = None
    notes: str | None = None
    status: str
    recorded_by: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    may_change: bool
    version: int


class TeamStationTestFields(BaseModel):
    """What may be set on a station test. path only on a Winlink
    combination's test (stations.test_problem)."""
    model_config = {"extra": "forbid"}
    tested_on: date | None = None
    result: Literal["worked", "partial", "failed"] | None = None
    path: StationPath | None = None
    endpoint: str | None = Field(None, max_length=100)
    notes: str | None = Field(None, max_length=2000)

    @field_validator("endpoint", "notes")
    @classmethod
    def _strip(cls, value):
        if value is None:
            return None
        value = value.strip()
        return value or None


class TeamStationTestCreate(TeamStationTestFields):
    combination_id: int
    tested_on: date
    result: Literal["worked", "partial", "failed"]


class TeamStationTestUpdate(TeamStationTestFields):
    version: int = Field(ge=1, strict=True)


class TeamStationRequirementIn(BaseModel):
    """One requirement line of the station search: every part set must hold
    on the same station (stations.Requirement)."""
    model_config = {"extra": "forbid"}
    kinds: list[StationKind] = Field(default_factory=list, max_length=4)
    band: StationBand | None = None
    mode: StationMode | None = None
    function: StationFunction | None = None
    path: StationPath | None = None
    power: Literal["battery", "backup"] | None = None
    min_watts: float | None = Field(None, gt=0, le=1500)

    @model_validator(mode="after")
    def _something(self):
        if not (self.kinds or self.band or self.mode or self.function or self.path or self.power
                or self.min_watts is not None):
            raise ValueError("Choose at least one thing this line needs.")
        return self


class TeamStationSearch(BaseModel):
    """The roster's station search (GET /roster/station-search?q=<this as JSON>).
    join: every line ("all") or at least one ("any"). tested: each line
    needs a worked test on the setup as it is now; reviewed: one staff
    reviewed (implies tested). include: reserve and trainee records besides
    active ones; former records are never searched. training: the team's
    required training recorded ("recorded") or checked by staff ("checked"),
    required on top of the lines."""
    model_config = {"extra": "forbid"}
    lines: list[TeamStationRequirementIn] = Field(default_factory=list, max_length=10)
    join: Literal["all", "any"] = "all"
    tested: bool = False
    reviewed: bool = False
    include: list[Literal["reserve", "trainee"]] = Field(default_factory=list, max_length=2)
    training: Literal["recorded", "checked"] | None = None

    @model_validator(mode="after")
    def _asked(self):
        if not self.lines and self.training is None:
            raise ValueError("Add a requirement to search for.")
        if self.reviewed:
            self.tested = True
        return self


class SectionCapabilitySearch(BaseModel):
    """Alternatives within bands and modes, with all other parts required on one line."""
    model_config = {"extra": "forbid"}
    bands: list[Literal["all_hf"] | StationBand] = Field(default_factory=list, max_length=18)
    modes: list[StationMode] = Field(default_factory=list, max_length=15)
    function: StationFunction | None = None
    path: StationPath | None = None
    backup_power: bool = Field(False, strict=True)
    tested: bool = Field(False, strict=True)

    @model_validator(mode="after")
    def _asked(self):
        if not (self.bands or self.modes or self.function or self.path or self.backup_power or self.tested):
            raise ValueError("Choose a capability to search for.")
        return self


# ========== SAVED ROSTER VIEWS ==========
# The built-in roster views a saved view starts from: the chip ids of
# frontend/src/utils/teams.ts::ROSTER_VIEWS. The review and training ones are
# accepted whatever the team has set; a roster that does not offer one opens
# the view on All.
SavedViewBuiltin = Literal[
    "all", "deployable", "unable", "reserve", "home", "trainee", "interested", "historical", "unclassified",
    "review_overdue", "review_due", "training", "background", "asked", "no_account",
]


def _saved_view_name(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("Enter a name for the view.")
    if len(value) > 60:
        raise ValueError("A view name is at most 60 characters.")
    if any(ord(char) < 32 for char in value):
        raise ValueError("A view name is plain text.")
    return value


SavedViewName = Annotated[str, Field(max_length=200), AfterValidator(_saved_view_name)]


class TeamSavedViewCreate(BaseModel):
    """POST /teams/{id}/roster/views. search is a TeamStationSearch, the same
    schema the station search endpoint reads (never a second validator), or
    null for a built-in view alone."""
    model_config = {"extra": "forbid"}
    name: SavedViewName
    builtin: SavedViewBuiltin = "all"
    search: TeamStationSearch | None = None


class TeamSavedViewUpdate(TeamVersion):
    """PATCH: send only what changes. search null clears the search."""
    model_config = {"extra": "forbid"}
    name: SavedViewName | None = None
    builtin: SavedViewBuiltin | None = None
    search: TeamStationSearch | None = None

    @model_validator(mode="after")
    def _not_null(self):
        for field in ("name", "builtin"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be cleared.")
        return self


class TeamSavedViewResponse(BaseModel):
    """saved_by is the saver's callsign, else name; null once the account is gone.
    can_change: this viewer saved it, or administers the team."""
    id: int
    name: str
    builtin: SavedViewBuiltin
    search: TeamStationSearch | None = None
    # The stored search no longer fits the search options: it is sent as null until Save changes replaces it.
    needs_update: bool = False
    saved_by: str | None = None
    saved_at: datetime
    updated_at: datetime | None = None
    version: int
    can_change: bool


class TeamSavedViewList(BaseModel):
    views: list[TeamSavedViewResponse]
    may_save: bool
    limit: int


class TeamStationSearchStation(BaseModel):
    id: int
    name: str
    kind: str
    combination_ids: list[int]


class TeamStationSearchLine(BaseModel):
    """One line's result for one member (stations.evaluate_line). result:
    match, confirm or no. Reasons, each a list of part names (kind, band,
    mode, function, path, power, watts):
    missing         stated and missing (result no)
    unstated        not stated on the closest station or combination
    no_combination  no combination on the station holds the line's band,
                    mode, function and path together
    lists_only      with no_combination: the station's lists state the
                    band and mode, but no combination pairs them
    from_lists      matched from the station's lists, which hold one band
                    or one mode and so name the pairing (reported)
    test            not_tested, failed, partial, retest or not_reviewed
    changed         the setup fields changed since the closest
                    combination's newest test (with test failed, partial
                    or retest; "equipment" when the items it uses differ)
    equipment       the out-of-service items the closest station uses"""
    result: str
    stations: list[TeamStationSearchStation]
    missing: list[str]
    unstated: list[str]
    no_combination: bool
    lists_only: bool
    from_lists: bool
    test: str | None = None
    changed: list[str]
    # Only when a station's out-of-service item is why the line needs
    # confirming: the make and model of each, in the station's order.
    equipment: list[str] | None = None


class TeamStationSearchTraining(BaseModel):
    result: str
    missing: int     # required courses with no record (or only an expired one)
    unchecked: int   # with training=checked: required courses recorded but not yet checked


class TeamStationSearchMember(BaseModel):
    membership_id: int
    group: Literal["matches", "needs_confirmation", "does_not_match", "not_stated"]
    lines: list[TeamStationSearchLine]  # one per asked line, in order; empty for not_stated
    training: TeamStationSearchTraining | None = None


class TeamStationSearchResponse(BaseModel):
    members: list[TeamStationSearchMember]
    # Records in the searched stages whose stations this viewer may not read
    # (a unit manager's records outside their units): counted, never searched.
    not_searched: int


# TeamStationResponse names the combination and test responses, defined below it.
TeamStationResponse.model_rebuild()


# ========== MEMBER EQUIPMENT (teams/equipment.py) ==========
EquipmentCategory = Literal["radio", "computer", "interface", "antenna", "mast", "feed_line", "battery",
                            "power_supply", "other"]
EquipmentStatus = Literal["in_service", "out_of_service"]


class TeamEquipmentFields(BaseModel):
    """What a member or staff may set on an item. A blank text is None. The
    reason goes only with an out-of-service item (equipment.equipment_problem);
    an item put back in service loses its reason."""
    model_config = {"extra": "forbid"}
    category: EquipmentCategory | None = None
    make_model: str | None = Field(None, min_length=1, max_length=100)
    serial: str | None = Field(None, max_length=60)
    note: str | None = Field(None, max_length=1000)
    status: EquipmentStatus | None = None
    out_of_service_reason: str | None = Field(None, max_length=200)

    @field_validator("make_model", "serial", "note", "out_of_service_reason")
    @classmethod
    def _strip(cls, value):
        if value is None:
            return None
        value = value.strip()
        return value or None


class TeamEquipmentCreate(TeamEquipmentFields):
    category: EquipmentCategory
    make_model: str = Field(min_length=1, max_length=100)

    @field_validator("make_model")
    @classmethod
    def _named(cls, value):
        if not value:
            raise ValueError("Enter the make and model, or a short description.")
        return value


class TeamEquipmentUpdate(TeamEquipmentFields):
    version: int = Field(ge=1, strict=True)


class TeamEquipmentRemove(BaseModel):
    """Remove an item at the version the editor saw. An item a station uses
    is refused (409, naming the stations) unless unlink_stations is true, which
    takes it off each of them first."""
    model_config = {"extra": "forbid"}
    version: int = Field(ge=1, strict=True)
    unlink_stations: bool = False


class TeamEquipmentStation(BaseModel):
    id: int
    name: str


class TeamEquipmentResponse(BaseModel):
    """An item as the member page shows it. serial: left out for anyone who
    may not read it (access.may_see_member_equipment_serials). used_by: the
    member's stations that use it."""
    id: int
    category: str
    make_model: str
    serial: str | None = None
    note: str | None = None
    status: str
    out_of_service_reason: str | None = None
    confirmed_on: date
    updated_at: datetime | None = None
    version: int
    used_by: list[TeamEquipmentStation]


# ========== ISSUED ITEMS (teams/issued_items.py) ==========
IssuedKind = Literal["id_badge", "uniform_shirt", "vest", "helmet", "door_access", "kit", "other"]


class TeamIssuedItemFields(BaseModel):
    """What staff may set on an issued item. Every field is optional; a
    blank text is None. Which fields go with which kind is checked against
    the item as a whole (issued_items.item_problem), since an edit sends
    only what changed. issued_on is never filled in when left out."""
    model_config = {"extra": "forbid"}
    name: str | None = Field(None, max_length=60)
    size: str | None = Field(None, max_length=20)
    number: str | None = Field(None, max_length=40)
    issued_on: date | None = None
    returned_on: date | None = None
    note: str | None = Field(None, max_length=500)

    @field_validator("name", "size", "number", "note")
    @classmethod
    def _strip(cls, value):
        if value is None:
            return None
        value = value.strip()
        return value or None


class TeamIssuedItemCreate(TeamIssuedItemFields):
    """version: the record's version, as every Staff tab action sends."""
    version: int = Field(ge=1, strict=True)
    kind: IssuedKind


class TeamIssuedItemUpdate(TeamIssuedItemFields):
    version: int = Field(ge=1, strict=True)


class TeamIssuedItemReturn(TeamVersion):
    returned_on: date


class TeamIssuedItemResponse(BaseModel):
    id: int
    kind: str
    name: str | None = None
    size: str | None = None
    number: str | None = None
    issued_on: date | None = None
    returned_on: date | None = None
    # Restricted: only to staff over the record (access.may_see_issued_item_notes).
    note: str | None = None
    version: int


class TeamIssuedItemResult(BaseModel):
    item: TeamIssuedItemResponse | None = None
    # The record's new version.
    version: int


class TeamMembershipUpdate(TeamVersion):
    stage: Literal["interested", "trainee", "active", "reserve", "historical", "external"] | None = None
    historical_disposition: Literal["left", "transferred", "silent_key", "other"] | None = None
    historical_on: date | None = None
    joined_on: date | None = None


class TeamNumberUpdate(TeamVersion):
    number: int | None = Field(None, ge=1, le=MAX_UNIT_NUMBER, strict=True)


class TeamAppointmentCreate(TeamVersion):
    title: str = Field(min_length=1, max_length=60)
    unit_id: int | None = None
    appointed_by: str | None = Field(None, max_length=200)
    starts_on: date | None = None


class TeamAppointmentEnd(TeamVersion):
    ends_on: date


class TeamAssignmentCreate(TeamVersion):
    unit_id: int
    is_primary: bool = False


class TeamAssignmentUpdate(TeamVersion):
    is_primary: bool


class TeamNoteUpdate(TeamVersion):
    staff_note: TeamLongText | None


class TeamChangeCreate(BaseModel):
    field: Literal["stage", "title", "unit_number"]
    proposed: Any
    note: TeamLongText | None = None


class TeamChangeDecision(BaseModel):
    version: int = Field(ge=1, strict=True)


# ========== TEAM ROSTER IMPORT (app/teams/imports/) ==========

class TeamImportMapping(TeamVersion):
    """What each column of an uploaded file holds. columns: {header: target
    key} (app/teams/imports/targets.py); a header left out is not imported.
    value_maps: {target: {source value: what it means}}."""
    columns: dict[str, str] = Field(default_factory=dict)
    key_column: str | None = None
    namespace: str | None = Field(None, min_length=1, max_length=100)
    date_format: Literal["YYYY-MM-DD", "M/D/YYYY", "D/M/YYYY"] = "YYYY-MM-DD"
    update_policy: Literal["fill_blanks", "update"] = "fill_blanks"
    value_maps: dict[str, dict[str, Any]] = Field(default_factory=dict)


# ========== TEAM FIELDS (app/teams/custom_fields.py) ==========

class TeamCustomChoice(BaseModel):
    """One option of a choice field. The code is what a value stores and
    stays fixed once a value uses it; the label can change."""
    code: str = Field(pattern=r"^[a-z0-9_]{1,40}$")
    label: str = Field(min_length=1, max_length=60)


class TeamCustomFieldSettings(BaseModel):
    model_config = {"extra": "forbid"}
    label: str | None = Field(None, min_length=1, max_length=60)
    help: str | None = Field(None, max_length=300)
    kind: Literal["text", "choice", "yes_no", "date", "number"] | None = None
    choices: list[TeamCustomChoice] | None = Field(None, max_length=50)
    audience: Literal["staff", "member", "team"] | None = None
    editors: Literal["staff", "member"] | None = None
    exportable: bool | None = None
    contact_detail: bool | None = None


class TeamCustomFieldCreate(TeamCustomFieldSettings):
    """A new team field. key is made from the label when left out; it can
    never change and is never reused."""
    key: str | None = Field(None, pattern=r"^[a-z][a-z0-9_]{0,39}$")
    label: str = Field(min_length=1, max_length=60)
    kind: Literal["text", "choice", "yes_no", "date", "number"]
    choices: list[TeamCustomChoice] = Field(default_factory=list, max_length=50)
    audience: Literal["staff", "member", "team"] = "staff"
    editors: Literal["staff", "member"] = "staff"
    exportable: bool = True
    contact_detail: bool = False


class TeamCustomFieldUpdate(TeamCustomFieldSettings):
    """Change a field's settings at its version. Only the settings sent change."""
    version: int = Field(ge=1, strict=True)


class TeamCustomFieldOrder(BaseModel):
    """Every active field's id, in the new order."""
    ids: list[int]


class TeamImportRowDecision(TeamVersion):
    """accept with match_membership_id null makes a new record."""
    decision: Literal["accept", "skip"]
    match_membership_id: int | None = None


class TeamAnswerSection(BaseModel):
    model_config = {"extra": "forbid"}
    state: Literal["answered", "skipped", "private"]
    values: dict[str, Any] = Field(default_factory=dict)


class TeamApplicationInput(BaseModel):
    model_config = {"extra": "forbid"}
    answers: dict[str, TeamAnswerSection] = Field(default_factory=dict)
    data_use_accepted: bool = False
    submit: bool = False

    @field_validator("answers")
    @classmethod
    def validate_answers(cls, sections):
        from app.teams.constants import DEPLOYMENT, PARTICIPATION

        allowed = {"about", "contact", "participation", "training", "stations"}
        if set(sections) - allowed:
            raise ValueError("Unknown application section")
        for key, section in sections.items():
            if section.state != "answered":
                section.values = {}
                continue
            if len(json.dumps(section.values, ensure_ascii=False)) > 4000:
                raise ValueError("Application section exceeds 4000 characters")
            values = section.values
            if key == "about":
                if set(values) - {"first_name", "last_name", "callsign", "interests"}:
                    raise ValueError("Unknown about field")
                for field, value in values.items():
                    limit = 50 if field == "callsign" else 100 if field in {"first_name", "last_name"} else 4000
                    if not isinstance(value, str) or len(value) > limit:
                        raise ValueError("Invalid about field")
            elif key == "contact":
                if set(values) - {"email", "phone", "ok_to_text", "ok_to_call"}:
                    raise ValueError("Unknown contact field")
                if "email" in values and values["email"] is not None:
                    from pydantic import TypeAdapter
                    values["email"] = str(TypeAdapter(EmailStr).validate_python(values["email"]))
                    if len(values["email"]) > 255:
                        raise ValueError("Email is too long")
                if "phone" in values and values["phone"] is not None:
                    if not isinstance(values["phone"], str) or len(values["phone"]) > 40:
                        raise ValueError("Invalid phone")
                if any(type(values[key]) is not bool and values[key] is not None
                       for key in ("ok_to_text", "ok_to_call") if key in values):
                    raise ValueError("Invalid contact preference")
            elif key == "participation":
                if set(values) - {"deployment", "participation"}:
                    raise ValueError("Unknown participation field")
                if "deployment" in values and values["deployment"] not in DEPLOYMENT:
                    raise ValueError("Invalid deployment value")
                choices = values.get("participation", [])
                if not isinstance(choices, list) or any(choice not in PARTICIPATION for choice in choices):
                    raise ValueError("Invalid participation value")
        return sections


class TeamApplicationUpdate(TeamApplicationInput):
    version: int = Field(ge=1, strict=True)


class TeamApplicationSubmit(TeamVersion):
    data_use_accepted: bool


class TeamApplicationApprove(TeamVersion):
    next_step: Literal["meeting", "coordinator_call", "orientation", "mentor", "training", "introductory_net", "other"]
    # The reviewer's own wording, required for "other" and dropped for the rest.
    next_step_note: str | None = Field(None, max_length=200)
    stage: Literal["interested", "trainee", "active", "reserve"]
    link_membership_id: int | None = None

    @model_validator(mode="after")
    def note_only_for_other(self):
        note = (self.next_step_note or "").strip()
        if self.next_step == "other" and not note:
            raise ValueError("Describe the next step.")
        self.next_step_note = note if self.next_step == "other" else None
        return self


class TeamApplicationDecline(TeamVersion):
    note: TeamLongText | None = None


class TeamMemberActions(BaseModel):
    manage: bool
    request_change: bool
    confirm: bool
    # Member page only (left out of the roster): approve or decline a title
    # an import added (access.may_review_appointment).
    review_titles: bool | None = None
    # Member page only: record a phone, paper or in-person follow-up
    # (access.may_record_follow_up).
    follow_up: bool | None = None
    # Member page only: add, change, return and remove issued items
    # (access.may_manage_issued_items).
    issued_items: bool | None = None
    # Member page only: record tests as reviewed and mark reported ones
    # reviewed (access.may_review_station_tests).
    review_station_tests: bool | None = None
    # Member page only, and only when true: a Former record still holds
    # training records or level sign-offs that staff may delete on the
    # member's request (access.may_delete_former_training).
    delete_training: bool | None = None
    # Member page only, and only when true: see what this person holds and
    # hand it over (access.may_hand_over).
    hand_over: bool | None = None
    # Member page only, and only when true: give one of this person's own
    # equipment items to the team (access.may_give_equipment_to_team).
    give_equipment: bool | None = None
    # Member page only, and only when true: contact details of a Former record
    # are left to remove (retention.contact_left).
    clear_contact: bool | None = None
    # Member page only, and only when true: this person has permissions, so only
    # a team administrator moves them in or out of the teammate stages
    # (access.may_change_stage).
    stage_needs_admin: bool | None = None
    # Member page only, and only when true: offer "Use my sign-in address"
    # (access.may_use_account_email).
    use_account_email: bool | None = None


class TeamFollowUpCreate(TeamVersion):
    """A follow-up staff made to check a record (5.11). contacted_on defaults
    to today (UTC) when left out."""
    method: Literal["phone", "paper", "in_person", "other"]
    contacted_on: date | None = None
    outcome: Literal["confirmed", "updated", "no_answer", "wrong_number", "left_message"]
    note: str | None = Field(None, max_length=500)


class TeamFollowUpResponse(BaseModel):
    id: int
    method: str
    contacted_on: date
    outcome: str
    note: str | None = None
    recorded_at: datetime
    # The recorder's account label (callsign or name), never an address.
    recorded_by: str | None = None


class TeamFollowUpResult(BaseModel):
    follow_up: TeamFollowUpResponse
    version: int
    last_confirmed_at: datetime | None = None


class TeamAttentionItem(BaseModel):
    """One row of the Needs attention panel (routers/teams_attention.py).
    kind names the row; the app words it and builds its link.
    `on` is the day the row sorts by (soonest first):
    - second_admin: the team has one administrator, and somebody who could be another.
    - applications, change_requests, claims: count waiting, `on` the oldest.
    - reviews: records in the viewer's scope, overdue and due_soon counts,
      `on` the earliest review date.
    - own_review: the viewer's own record, status and its review date.
    - own_asked: the viewer's own record, which staff asked them to check, and
      the day they asked. Shown in place of own_review.
    - library_review: one library item, status and its review date.
    - training: members in the viewer's scope missing a required course or
      with a renewal due soon (missing, due_soon).
    - own_background_check: the viewer's own record, its step (or "renewal"),
      the team's agency name, the blank form's library item (item_id,
      item_kind, title) when the viewer may read it, and `on` the renewal date.
    - background_checks: members in the viewer's scope who still need one,
      counted by why (steps).
    - equipment_acknowledge: an item handed to the viewer, not yet
      acknowledged (item_id, title the item's name, `on` the handoff day).
    - own_equipment_overdue: an item the viewer holds past its due or review
      date (item_id, title, status "overdue", `on` that date, item_kind "due"
      or "review").
    - equipment_overdue: custodians, items past their due or review date
      (count, `on` the earliest date).
    - equipment_to_recover: custodians, items still assigned to someone who
      is no longer a trainee, active member or reserve (count).
    - form_8282: equipment staff, one donated item whose Form 8282 is due
      (item_id, title the item's name, `on` the due date, status "due" or
      "overdue"), until it is marked filed.
    - grant_inventory: equipment staff, grant-funded items whose last physical
      inventory is missing or over two years old (count, `on` the earliest day
      one fell due, none when every one has no date).
    - library_confirm: a page or file the viewer is asked to confirm they have
      read and hasn't (item_id, item_kind, title).
    - own_action_overdue: an open action the viewer has, past its due date
      (item_id the action's id, title what it says, status "overdue", `on`).
    - actions_overdue: team administrators, open actions past their due date
      (count, `on` the earliest)."""
    kind: Literal["second_admin", "applications", "change_requests", "claims", "reviews", "own_review", "own_asked", "training", "library_review",
                  "own_background_check", "background_checks", "equipment_acknowledge", "own_equipment_overdue",
                  "equipment_overdue", "equipment_to_recover", "form_8282", "grant_inventory",
                  "own_maintenance", "maintenance_overdue", "maintenance_failed_blocking", "antenna_sweep_needed", "antenna_sweep_review",
                  "kit_guide_review", "kit_guide_problems", "library_confirm", "own_action_overdue", "actions_overdue"]
    on: date | None = None
    count: int | None = None
    # training: members missing a required course (missing), members with a
    # renewal due soon (due_soon), members with either (count); `on` the
    # earliest renewal date.
    missing: int | None = None
    overdue: int | None = None
    due_soon: int | None = None
    status: Literal["due", "overdue"] | None = None
    membership_id: int | None = None
    item_id: int | None = None
    item_kind: str | None = None
    task_id: int | None = None
    title: str | None = None
    step: Literal["unknown", "not_started", "sent", "submitted", "renewal"] | None = None
    agency: str | None = None
    steps: dict[str, int] | None = None


class TeamAttentionResponse(BaseModel):
    items: list[TeamAttentionItem]


class TeamMemberInviteInput(BaseModel):
    email: EmailStr | None = Field(None, max_length=255)


class TeamAskUpdate(BaseModel):
    """send false: only say who would be asked, and send nothing."""
    membership_ids: list[Annotated[int, Field(strict=True, gt=0)]] = Field(min_length=1, max_length=1000)
    send: bool = Field(False, strict=True)


class TeamAskSkipped(BaseModel):
    membership_id: int
    reason: Literal["self", "stage", "held", "recent", "email_off", "no_email", "blocked", "address_limit", "daily_limit"]


class TeamAskUpdateResult(BaseModel):
    sent: bool
    invites: int
    asks: int
    skipped: list[TeamAskSkipped]
    reply_to: str


class TeamMemberInviteSummary(BaseModel):
    id: int
    email: str
    sent_at: datetime
    expires_at: datetime
    status: Literal["open", "expired", "used", "revoked", "held", "declined"]


class TeamMemberInviteLookup(BaseModel):
    team_id: int
    team_name: str
    status: str
    expires_at: datetime
    email_matches: bool | None = None


class TeamBackgroundCheckForm(BaseModel):
    """The team's blank background check form: a library item this viewer may read."""
    id: int
    kind: str
    title: str


class TeamBackgroundCheckInfo(BaseModel):
    """What the team's background check setting asks of one record, on the
    member page (teams/background_check.py). required: the team asks for a
    check (off: the steps are information only). needed: why this record still
    needs one, null when it does not (see TeamMemberResponse.background_check_needed).
    agency and form: the team's own, for a teammate's record only; form only
    when the viewer may read that library item. renewal_due_on: when an
    approved check is due again, null when the team never renews or the record
    has no approved date. may_submit: this viewer may mark the form sent
    ("I sent the form")."""
    required: bool
    needed: Literal["unknown", "not_started", "sent", "submitted", "renewal"] | None = None
    agency: str | None = None
    form: TeamBackgroundCheckForm | None = None
    renew_months: int | None = None
    renewal_due_on: date | None = None
    may_submit: bool = False


class TeamMemberResponse(BaseModel):
    invite: TeamMemberInviteSummary | None = None
    id: int
    actions: TeamMemberActions
    # Whether the record is linked to an account: name and callsign then come
    # from the account and are not editable here, and the account email can be used.
    has_account: bool | None = None
    name: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    callsign: str | None = None
    gmrs_callsign: str | None = None
    titles: list[str] | None = None
    unit_number: int | None = None
    appointments: list[dict[str, Any]] | None = None
    unit_assignments: list[dict[str, Any]] | None = None
    stage: str | None = None
    historical_disposition: str | None = None
    historical_on: date | None = None
    joined_on: date | None = None
    stage_changed_at: datetime | None = None
    last_confirmed_at: datetime | None = None
    last_confirmed_by_id: int | None = None
    deployment: str | None = None
    participation: list[str] | None = None
    email: str | None = None
    email_mode: str | None = None
    phone_cell: str | None = None
    phone_home: str | None = None
    ok_to_text: bool | None = None
    ok_to_call: bool | None = None
    address: str | None = None
    town: str | None = None
    county: str | None = None
    share_with_team: bool | None = None
    share_with_section: bool | None = None
    share_changed_at: datetime | None = None
    share_changed_by_id: int | None = None
    share_changed_reason: str | None = None
    skills: str | None = None
    other_memberships: str | None = None
    license_class: str | None = None
    winlink_address: str | None = None
    packet_address: str | None = None
    ham_extensions: list[HamExtension] | None = None
    post_offices: list[PostOffice] | None = None  # null: the team's list
    background_check: str | None = None
    background_check_on: date | None = None
    background_check_sent_on: date | None = None
    background_check_submitted_on: date | None = None
    background_check_agency_id: int | None = None
    # Member page only: the agency's name (never its notes), and what the
    # team's setting asks of this record (teams/background_check.py).
    background_check_agency: str | None = None
    background_check_info: TeamBackgroundCheckInfo | None = None
    # Roster staff over the record, once the team asks for a background check:
    # why the record still needs one (its step, or "renewal"), null when it
    # does not. Left out entirely while the setting is off.
    background_check_needed: Literal["unknown", "not_started", "sent", "submitted", "renewal"] | None = None
    staff_note: str | None = None
    stations: list[TeamStationResponse] | None = None
    # Member page only, and only when the member has items: their equipment
    # list (access.may_see_member_equipment; serial numbers only for those
    # who may read them).
    equipment: list[TeamEquipmentResponse] | None = None
    # Member page only: staff over the record and the member on their own
    # record (access.may_see_issued_items), oldest first.
    issued_items: list[TeamIssuedItemResponse] | None = None
    write_groups: list[str] | None = None
    version: int | None = None
    profile_version: int | None = None
    change_requests: list[dict[str, Any]] | None = None
    # Training (5.9): roster staff over the record only, and only once the
    # team chose its training; null for every other row then, absent before.
    training_missing: int | None = None
    training_needs: Optional[dict[Literal["missing", "due_soon"], list[str]]] = None
    training_due_soon: int | None = None
    # The member's Task Book level (the highest level signed "recommended"),
    # beside the counts and with the same visibility.
    training_level: str | None = None
    # Review (5.11). review_status and review_due_on only once the team has a
    # review period; status is "due", "overdue" or null.
    review_status: Literal["due", "overdue"] | None = None
    review_due_on: date | None = None
    # Sent only while an ask to check the record is unanswered
    # (teams/update_requests.py::ask_status).
    update_asked_at: datetime | None = None
    update_ask_status: Literal["waiting", "sending", "not_sent"] | None = None
    # Their own record only: exercises they took part in this year, and the team's goal.
    exercise_progress: ExerciseProgress | None = None
    # Member page only: who confirmed it last. by_self: the member's own
    # account; otherwise last_confirmed_by is the staff member's label.
    last_confirmed_by_self: bool | None = None
    last_confirmed_by: str | None = None
    last_review_reminder_at: datetime | None = None
    # Restricted: roster staff over the record, newest first.
    follow_ups: list[TeamFollowUpResponse] | None = None
    # The team's own fields this viewer reads on this record (member page
    # only, and only when there is one): [{field_id, key, label, kind,
    # value, display, archived, editable}]; value null is unknown.
    custom_fields: list[dict[str, Any]] | None = None


class TeamRosterResponse(BaseModel):
    members: list[TeamMemberResponse]
    actions: TeamActions
    # Roster staff only: whether their grant covers the whole team, and if not,
    # the units it covers (with descendants), so the page offers only those.
    manages_whole_team: bool | None = None
    manageable_unit_ids: list[int] | None = None
    # Sent only when the team has a review period, for the review filters.
    review_period_days: int | None = None


class TeamHistoryMember(BaseModel):
    # Null when the record no longer exists and only the row's own label remains.
    id: int | None = None
    name: str | None = None
    callsign: str | None = None


class TeamHistoryEntry(BaseModel):
    id: int
    created_at: datetime
    action: str
    actor_label: str | None = None
    # The record the change was about, from its current name; the row's own
    # label when the record is gone. Null for a change to the team itself.
    member: TeamHistoryMember | None = None
    details: Any = None


class TeamHistoryResponse(BaseModel):
    entries: list[TeamHistoryEntry]
    # Pass as before_id for the next, older page; null on the last page.
    next_before_id: int | None = None


class TeamApplicationResponse(BaseModel):
    id: int
    status: str
    answers: dict[str, TeamAnswerSection]
    data_use_accepted_at: datetime | None
    submitted_at: datetime | None
    decided_at: datetime | None
    next_step: str | None
    next_step_note: str | None = None
    membership_id: int | None
    created_at: datetime
    updated_at: datetime | None
    version: int
    decision_note: str | None = None
    user_id: int | None = None


# ========== TEAMS LIBRARY (routers/teams_library.py) ==========
# Shared references (site-wide links) and each team's own library. Every
# value here is checked against app/teams/constants.py; who may read or
# change what is app/teams/access.py.

def _web_address(value: str) -> str:
    """http or https with a host, nothing else: a javascript:, data: or
    file: address would run or open something other than a page."""
    from urllib.parse import urlsplit

    address = value.strip()
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in address):
        raise ValueError("Enter a web address with no spaces")
    parts = urlsplit(address)
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise ValueError("Enter a web address starting with http:// or https://")
    return address


def _library_text(message: str):
    def check(value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError(message)
        return text
    return check


def _applies_to(values: list[str]) -> list[str]:
    from app.teams.constants import REFERENCE_APPLIES_TO

    if any(value not in REFERENCE_APPLIES_TO for value in values):
        raise ValueError("Choose a listed group")
    return list(dict.fromkeys(values))


WebAddress = Annotated[str, Field(min_length=1, max_length=2000), AfterValidator(_web_address)]
LibraryTitle = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_library_text("Enter a title"))]
LibraryOrganization = Annotated[str, Field(min_length=1, max_length=200),
                                AfterValidator(_library_text("Enter who published it"))]
LibraryEdition = Annotated[str, Field(max_length=200)]
LibraryDescription = Annotated[str, Field(max_length=20_000)]
ReferenceCategory = Literal[
    "plan_and_doctrine", "task_book", "manual_and_guide", "form", "training", "checklist",
    "law_and_regulation", "example_from_a_team", "other",
]
ReferenceStatus = Literal["current", "superseded", "link_broken"]
AppliesTo = Annotated[list[str], AfterValidator(_applies_to)]
LibraryCategory = Literal[
    "manual", "procedure", "checklist", "agreement", "form", "training", "site_guide", "reference", "other",
]
LibraryItemStatus = Literal["draft", "adopted", "superseded"]
LibraryVisibility = Literal["public", "members", "staff"]
PageBody = Annotated[str, Field(max_length=100_000)]


def _no_nulls(model, fields):
    """A PATCH may leave a required field out, but may not clear it."""
    for name in fields:
        if name in model.model_fields_set and getattr(model, name) is None:
            raise ValueError(f"{name.replace('_', ' ').capitalize()} cannot be empty")
    return model


class LibraryReferenceCreate(BaseModel):
    title: LibraryTitle
    organization: LibraryOrganization
    url: WebAddress
    category: ReferenceCategory
    edition: LibraryEdition | None = None
    published_on: date | None = None
    last_reviewed_on: date | None = None
    applies_to: AppliesTo = Field(default_factory=list)
    description: LibraryDescription | None = None
    status: ReferenceStatus = "current"
    superseded_by_id: int | None = None


class LibraryReferenceUpdate(TeamVersion):
    """Send only the fields to change."""
    title: LibraryTitle | None = None
    organization: LibraryOrganization | None = None
    url: WebAddress | None = None
    category: ReferenceCategory | None = None
    edition: LibraryEdition | None = None
    published_on: date | None = None
    last_reviewed_on: date | None = None
    applies_to: AppliesTo | None = None
    description: LibraryDescription | None = None
    status: ReferenceStatus | None = None
    superseded_by_id: int | None = None

    @model_validator(mode="after")
    def required_stay_set(self):
        return _no_nulls(self, ("title", "organization", "url", "category", "applies_to", "status"))


class LibraryReferenceResponse(BaseModel):
    id: int
    title: str
    organization: str
    url: str
    category: str
    edition: str | None = None
    published_on: date | None = None
    last_reviewed_on: date | None = None
    applies_to: list[str]
    description: str | None = None
    status: str
    superseded_by_id: int | None = None
    # True once a site admin retired it; only a team that pinned it earlier still shows it.
    retired: bool = False
    updated_at: datetime | None = None
    version: int


class TeamLibraryItemFields(BaseModel):
    """What every kind of team library item has."""
    title: LibraryTitle
    category: LibraryCategory
    description: LibraryDescription | None = None
    edition: LibraryEdition | None = None
    effective_on: date | None = None
    review_on: date | None = None
    owner_membership_id: int | None = None
    deputy_membership_id: int | None = None
    status: LibraryItemStatus = "draft"
    superseded_by_id: int | None = None
    visibility: LibraryVisibility = "members"
    sort_order: int = Field(0, ge=0, le=100_000, strict=True)


class TeamLibraryItemCreate(TeamLibraryItemFields):
    """A link, page or pinned reference. A file item is uploaded with
    POST /teams/{team_id}/library/files instead."""
    kind: Literal["link", "page", "reference"]
    url: WebAddress | None = None
    body: PageBody | None = None
    reference_id: int | None = None

    @model_validator(mode="after")
    def fits_kind(self):
        needs = {"link": "url", "page": "body", "reference": "reference_id"}[self.kind]
        if getattr(self, needs) is None:
            raise ValueError({"url": "Enter the web address", "body": "Enter the page text",
                              "reference_id": "Choose a shared reference"}[needs])
        for other in ("url", "body", "reference_id"):
            if other != needs and getattr(self, other) is not None:
                raise ValueError(f"A {self.kind} item has no {other.replace('_id', '').replace('_', ' ')}")
        return self


class TeamLibraryFileItemCreate(TeamLibraryItemFields):
    """The `data` field of the upload form, as JSON."""


class TeamLibraryItemUpdate(TeamVersion):
    """Send only the fields to change. url belongs to a link, body to a
    page, reference_id to a pinned reference; the kind never changes."""
    title: LibraryTitle | None = None
    category: LibraryCategory | None = None
    description: LibraryDescription | None = None
    url: WebAddress | None = None
    body: PageBody | None = None
    reference_id: int | None = None
    edition: LibraryEdition | None = None
    effective_on: date | None = None
    review_on: date | None = None
    owner_membership_id: int | None = None
    deputy_membership_id: int | None = None
    status: LibraryItemStatus | None = None
    superseded_by_id: int | None = None
    visibility: LibraryVisibility | None = None
    sort_order: int | None = Field(None, ge=0, le=100_000, strict=True)
    # Ask teammates to confirm they have read the version in force.
    confirm_requested: bool | None = None

    @model_validator(mode="after")
    def required_stay_set(self):
        return _no_nulls(self, ("title", "category", "url", "body", "reference_id", "status", "visibility",
                                "sort_order", "confirm_requested"))


class TeamLibraryAdopt(TeamVersion):
    """Put a draft in force. approved_by is who agreed to it, as typed. Left
    out, the item reads "Approved by: not recorded"."""
    model_config = {"extra": "forbid"}
    approved_by: Annotated[str, Field(max_length=200), AfterValidator(clean_text)] | None = None
    effective_on: date | None = None
    # When teammates are being asked to read the item: ask everyone again.
    ask_again: bool = False


class TeamLibraryConfirm(BaseModel):
    """version_id: the version that was read, so a newer one is never confirmed by mistake."""
    model_config = {"extra": "forbid"}
    version_id: int = Field(gt=0, strict=True)


class TeamLibraryPerson(BaseModel):
    membership_id: int
    name: str | None = None
    callsign: str | None = None


# ---------- A request for a new team administrator (app/teams/admin_requests.py) ----------
AdminRequestReason = Annotated[str, Field(min_length=1, max_length=500)]


class AdminRequestCreate(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    membership_id: int = Field(gt=0, strict=True)
    reason: AdminRequestReason


class AdminRequestApprove(TeamVersion):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    early_reason: AdminRequestReason | None = None


class AdminRequestResponse(BaseModel):
    id: int
    team_id: int
    team_name: str
    person: TeamLibraryPerson
    reason: str
    requested_at: datetime
    requested_by: str | None
    # Until then only the team's administrators may approve without a reason.
    # Null when the team has none who can sign in.
    waits_until: datetime | None
    version: int
    may_approve: bool
    needs_early_reason: bool
    may_decline: bool
    may_withdraw: bool


class AdminRequestState(BaseModel):
    pending: AdminRequestResponse | None
    may_request: bool
    people: list[TeamLibraryPerson]  # who can be proposed; empty when may_request is false
    has_administrator: bool


class TeamLibraryFileSummary(BaseModel):
    """A file's name, type and size. Never its stored name."""
    id: int
    file_name: str
    content_type: str
    size: int
    uploaded_at: datetime
    is_current: bool
    # Who uploaded it: only in the file history, which only editors see.
    uploaded_by: Optional[str] = None


class TeamLibraryItemActions(BaseModel):
    edit: bool
    delete: bool
    replace_file: bool
    see_history: bool
    # Read and understood: answer for oneself, and see who has.
    confirm: bool
    see_confirmations: bool
    # Put the draft in force: the one beside it, or the item itself.
    adopt: bool = False


class TeamLibraryAdoption(BaseModel):
    """A version of a page or file as it was adopted. A null adopted_at is an
    item adopted before versions were kept."""
    version_id: int
    number: int
    adopted_at: datetime | None = None
    effective_on: date | None = None
    # The team's own readers only.
    approved_by: str | None = None
    # Directory viewers only.
    adopted_by: str | None = None


class TeamLibraryOwnConfirmation(BaseModel):
    """The viewer's own answer to "read and understood", null while not confirmed."""
    confirmed_at: datetime | None = None
    number: int | None = None
    recorded_by: str | None = None


class TeamLibraryItemResponse(BaseModel):
    id: int
    kind: str
    title: str
    category: str
    description: str | None = None
    url: str | None = None
    # The pinned shared reference, for a reference item.
    reference: LibraryReferenceResponse | None = None
    edition: str | None = None
    effective_on: date | None = None
    review_on: date | None = None
    # Owner and deputy are sent only to viewers who may see the team's directory.
    owner: TeamLibraryPerson | None = None
    deputy: TeamLibraryPerson | None = None
    status: str
    superseded_by_id: int | None = None
    visibility: str
    sort_order: int
    # The current file, for a file item.
    file: TeamLibraryFileSummary | None = None
    # The version in force, for a page or file out of draft.
    adoption: TeamLibraryAdoption | None = None
    # Library editors only: a draft is waiting, and teammates are asked to read it.
    has_draft: bool | None = None
    confirm_requested: bool | None = None
    # Only while the viewer is being asked.
    confirmation: TeamLibraryOwnConfirmation | None = None
    created_at: datetime
    updated_at: datetime | None = None
    # Library editors only, who send it back with a change.
    version: int | None = None
    actions: TeamLibraryItemActions


class TeamLibraryList(BaseModel):
    items: list[TeamLibraryItemResponse]
    may_edit: bool


class TeamLibraryPageVersionSummary(BaseModel):
    id: int
    saved_at: datetime
    saved_by: str | None = None
    is_current: bool


class TeamLibraryDraft(BaseModel):
    """The change waiting beside the version in force."""
    number: int
    body: str | None = None
    file: TeamLibraryFileSummary | None = None
    updated_at: datetime
    updated_by: str | None = None


class TeamLibraryEarlierVersion(TeamLibraryAdoption):
    # The file it adopted, for a file item. A page's text is read by version.
    file: TeamLibraryFileSummary | None = None


class TeamLibraryAdoptedText(TeamLibraryAdoption):
    body: str


class TeamLibraryConfirmationPerson(BaseModel):
    member: TeamLibraryPerson
    confirmed_at: datetime | None = None
    number: int | None = None
    recorded_by: str | None = None
    # Staff may write it down for this person, who has no account.
    may_record: bool = False


class TeamLibraryConfirmations(BaseModel):
    """Who has confirmed reading an item. people is null for a viewer who may
    not see the team's directory, who gets the counts."""
    version_id: int
    number: int
    confirmed: int
    not_confirmed: int
    people: list[TeamLibraryConfirmationPerson] | None = None


class TeamLibraryItemDetail(TeamLibraryItemResponse):
    guide_kits: list["TeamAssetRef"] | None = None
    # What is in force; never the draft.
    body: str | None = None
    # Library editors only.
    draft: TeamLibraryDraft | None = None
    earlier: list[TeamLibraryEarlierVersion] | None = None
    # History, sent only to those who may edit the library: every saved page
    # body (without the text) and every file ever uploaded, newest first.
    page_versions: list[TeamLibraryPageVersionSummary] | None = None
    files: list[TeamLibraryFileSummary] | None = None


class TeamLibraryPageVersionResponse(TeamLibraryPageVersionSummary):
    body: str


# ========== OPEN ACTIONS AND HANDING OVER (teams/open_actions.py, handover.py) ==========
ActionLinkKind = Literal["library", "activity", "callout", "kit", "radio_plan"]
ActionWhat = Annotated[str, Field(min_length=1, max_length=500), AfterValidator(_library_text("Say what needs doing"))]
ActionClosing = Annotated[str, Field(min_length=1, max_length=2000), AfterValidator(_library_text("Say how it was closed"))]
ActionRetestResult = Annotated[str, Field(max_length=2000), AfterValidator(clean_text)]
ActionSource = Annotated[str, Field(max_length=300), AfterValidator(clean_text)]


class OpenActionLinkInput(BaseModel):
    model_config = {"extra": "forbid"}
    kind: ActionLinkKind
    id: int = Field(gt=0, strict=True)


class OpenActionCreate(BaseModel):
    model_config = {"extra": "forbid"}
    what: ActionWhat
    holder_membership_id: int | None = Field(None, gt=0, strict=True)
    due_on: date | None = None
    source: ActionSource | None = None
    link: OpenActionLinkInput | None = None
    retest_on: date | None = None


class OpenActionUpdate(TeamVersion):
    """Send only the fields to change. A closed action takes only its retest."""
    model_config = {"extra": "forbid"}
    what: ActionWhat | None = None
    holder_membership_id: int | None = Field(None, gt=0, strict=True)
    due_on: date | None = None
    source: ActionSource | None = None
    link: OpenActionLinkInput | None = None
    retest_on: date | None = None
    retest_result: ActionRetestResult | None = None

    @model_validator(mode="after")
    def required_stay_set(self):
        return _no_nulls(self, ("what",))


class OpenActionClose(TeamVersion):
    model_config = {"extra": "forbid"}
    how: ActionClosing


class OpenActionLink(BaseModel):
    kind: ActionLinkKind
    id: int
    title: str
    # A library link: a page opens on its own page, a link or reference in the list.
    item_kind: str | None = None


class OpenActionHolder(TeamLibraryPerson):
    on_team: bool


class OpenActionActions(BaseModel):
    edit: bool
    close: bool


class OpenActionResponse(BaseModel):
    id: int
    what: str
    # Null with holder_hidden: someone has it, and the viewer may not see the directory.
    holder: OpenActionHolder | None = None
    holder_hidden: bool = False
    mine: bool = False
    due_on: date | None = None
    overdue: bool = False
    source: str | None = None
    link: OpenActionLink | None = None
    # Someone who may change the action, but not open what it links to.
    link_hidden: bool = False
    created_at: datetime
    created_by: str | None = None
    closed_at: datetime | None = None
    closed_by: str | None = None
    closed_how: str | None = None
    retest_on: date | None = None
    retest_result: str | None = None
    version: int
    actions: OpenActionActions


class OpenActionList(BaseModel):
    open: list[OpenActionResponse]
    # Newest first.
    closed: list[OpenActionResponse]
    may_add: bool


class OpenActionOptions(BaseModel):
    """What the form offers. people is null when the viewer may not see the directory."""
    people: list[TeamLibraryPerson] | None = None
    links: list[OpenActionLink]


class HeldLibraryItem(BaseModel):
    item_id: int
    title: str
    kind: str
    status: str
    role: Literal["owner", "deputy"]


class HeldAction(BaseModel):
    id: int
    what: str
    due_on: date | None = None


class HeldPermission(BaseModel):
    kind: str
    unit: str | None = None


class TeamMemberHoldings(BaseModel):
    """Everything a member holds. library and actions can be handed over; the
    rest is changed where it lives."""
    member: TeamLibraryPerson
    library: list[HeldLibraryItem]
    actions: list[HeldAction]
    activities: list["TeamIdentity"]
    equipment: list["TeamAssetRef"]
    permissions: list[HeldPermission]
    # Teammates it can go to.
    people: list[TeamLibraryPerson]


class HandOverItem(BaseModel):
    model_config = {"extra": "forbid"}
    item_id: int = Field(gt=0, strict=True)
    role: Literal["owner", "deputy"]


class TeamHandOver(BaseModel):
    """library and actions: the list as it was shown. 409 when it has changed."""
    model_config = {"extra": "forbid"}
    to_membership_id: int = Field(gt=0, strict=True)
    library: list[HandOverItem] = Field(max_length=5000)
    actions: list[Annotated[int, Field(gt=0, strict=True)]] = Field(max_length=5000)

# ========== TEAMS EQUIPMENT (routers/teams_assets.py) ==========
# The team's equipment register (TEAM-ASSETS-CUSTODY.md 5.13, M3A-2). Values
# match app/teams/constants.py; who reads which field is app/teams/access.py.

AssetName = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_library_text("Enter a name"))]
AssetCategory = Literal["radio", "antenna", "power", "kit", "computer", "cable", "other"]
AssetCondition = Literal["good", "fair", "needs_repair", "out_of_service", "unknown"]
AssetStatus = Literal["in_service", "out_for_repair", "missing"]
AssetShortText = Annotated[str, Field(max_length=100)]
AssetText = Annotated[str, Field(max_length=200)]
AssetHeldNote = Annotated[str, Field(max_length=500)]
AssetNotes = Annotated[str, Field(max_length=20_000)]


def _blank_to_none(model, fields):
    """An empty optional text field is stored as not recorded."""
    for name in fields:
        value = getattr(model, name, None)
        if isinstance(value, str) and not value.strip():
            setattr(model, name, None)
        elif isinstance(value, str):
            setattr(model, name, value.strip())
    return model


ASSET_OPTIONAL_TEXT = ("make", "model", "serial_number", "asset_tag", "held_note", "usual_location", "notes",
                       "acquired_from", "insured_note", "funding_source", "award_number")

# Owners, acquisition and value (app/teams/ownership.py). Money is whole cents; at most $100 million.
Cents = Annotated[int, Field(ge=0, le=10_000_000_000, strict=True)]
AcquiredHow = Literal["purchased", "donated", "grant_funded", "on_loan", "transferred_in", "unknown"]
InsuredAnswer = Literal["yes", "no", "unknown"]


class TeamAssetAcquisitionFields(BaseModel):
    """The acquisition and value fields an item carries. Team administrators
    and equipment managers only (they are the ones who may write an item).
    funding_source, award_number and federal_share_percent go with grant-funded
    items (2 CFR 200.313(d)(1))."""
    acquired_how: AcquiredHow | None = None
    acquired_on: date | None = None
    acquired_from: AssetText | None = None
    cost_cents: Cents | None = None
    replacement_value_cents: Cents | None = None
    insured: InsuredAnswer | None = None
    insured_note: AssetHeldNote | None = None
    funding_source: AssetText | None = None
    award_number: AssetShortText | None = None
    federal_share_percent: Annotated[float, Field(ge=0, le=100)] | None = None
    last_inventory_on: date | None = None


class TeamAssetCreate(TeamAssetAcquisitionFields):
    """owner_id puts the item's first ownership row on it (the owner, dated
    acquired_on); who owns it afterwards changes only by ownership events.
    The legal_owner text no longer exists on the form (migration 0024)."""
    name: AssetName
    category: AssetCategory
    make: AssetShortText | None = None
    model: AssetShortText | None = None
    serial_number: AssetShortText | None = None
    asset_tag: AssetShortText | None = None
    owner_id: int | None = None
    parent_id: int | None = None
    # Unknown until someone records it: never assumed good.
    condition: AssetCondition = "unknown"
    status: AssetStatus = "in_service"
    held_by_membership_id: int | None = None
    held_since: date | None = None
    held_note: AssetHeldNote | None = None
    usual_location: AssetText | None = None
    # A place on the team's list of locations. One or the other of the two (teams/locations.py::settle_usual_place).
    usual_location_id: int | None = None
    notes: AssetNotes | None = None

    @model_validator(mode="after")
    def tidy(self):
        return _blank_to_none(self, ASSET_OPTIONAL_TEXT)


class TeamAssetUpdate(TeamAssetAcquisitionFields, TeamVersion):
    """Send only the fields to change. parent_id, the holder fields and
    status are refused (400): they change through the custody routes. owner_id
    is refused too: the owner changes through ownership events."""
    name: AssetName | None = None
    category: AssetCategory | None = None
    make: AssetShortText | None = None
    model: AssetShortText | None = None
    serial_number: AssetShortText | None = None
    asset_tag: AssetShortText | None = None
    owner_id: int | None = None
    parent_id: int | None = None
    condition: AssetCondition | None = None
    status: AssetStatus | None = None
    held_by_membership_id: int | None = None
    held_since: date | None = None
    held_note: AssetHeldNote | None = None
    usual_location: AssetText | None = None
    usual_location_id: int | None = None
    notes: AssetNotes | None = None

    @model_validator(mode="after")
    def tidy(self):
        _no_nulls(self, ("name", "category", "condition", "status"))
        return _blank_to_none(self, ASSET_OPTIONAL_TEXT)


class TeamLocationChoice(BaseModel):
    """A place an equipment item may be kept at: id, name and type only."""
    id: int
    name: str
    location_type: str


class TeamAssetRef(BaseModel):
    id: int
    name: str


class TeamAssetMaintenance(BaseModel):
    state: Literal["not_reviewed", "tasks", "no_scheduled_maintenance"]
    due: bool


class TeamAssetActions(BaseModel):
    see_maintenance: bool
    manage_maintenance: bool
    see_maintenance_history: bool
    edit: bool
    retire: bool
    restore: bool
    # Ownership, acquisition and donations (routers/teams_ownership.py): the
    # viewer may read the ownership history and the acquisition fields, and
    # may record ownership events, documents and donations.
    see_ownership: bool = False
    manage_ownership: bool = False
    # Custody (routers/teams_custody.py). Each is the server's own rule for this
    # item and viewer (app/teams/access.py and teams/custody.py MOVES).
    checkout: bool = False
    transfer: bool = False
    return_item: bool = False
    to_repair: bool = False
    from_repair: bool = False
    mark_missing: bool = False
    found: bool = False
    correct: bool = False
    acknowledge: bool = False
    record_acknowledgment: bool = False
    report_problem: bool = False
    see_custody: bool = False


class TeamAssetAssignment(BaseModel):
    """One custody assignment (teams/custody.py): where an item is or was.
    member is the holder for "member", the team liaison for
    "out_for_repair" and the person following it up for "missing"; place is
    "Other place" text, or the repair destination; kit is the kit for
    "in_kit", or the kit a missing or repaired item is expected back in.
    A name the viewer may not read is left out (the kind is always sent)."""
    kind: Literal["location", "member", "in_kit", "out_for_repair", "missing"]
    member: TeamLibraryPerson | None = None
    location_id: int | None = None
    location_name: str | None = None
    location_archived: bool = False
    place: str | None = None
    kit: TeamAssetRef | None = None
    # A place or location is recorded but this viewer may not read it.
    place_hidden: bool = False
    since: datetime | None = None


class TeamAssetCustodyTerms(BaseModel):
    """The terms of the current handoff, for custodians, roster staff and the
    holder (access.may_see_custody_terms). For an item inside a kit, the kit's."""
    purpose: str | None = None
    due_on: date | None = None
    ongoing: bool = False
    review_on: date | None = None
    # The due or review date that has passed, if any. Shown, never acted on.
    overdue_since: date | None = None
    expected_return_on: date | None = None
    acknowledgment: Literal["in_app", "phone", "in_person", "paper"] | None = None
    acknowledged_at: datetime | None = None
    acknowledgment_pending: bool = False
    # When the item's whereabouts were last recorded (its newest handoff), and
    # for a missing item, where it was last confirmed and since when.
    last_confirmed_at: datetime | None = None
    last_confirmed: TeamAssetAssignment | None = None
    from_register: bool = False


class TeamAssetOwnerRef(BaseModel):
    """An owner as everyone who sees the register reads it: name and type."""
    id: int
    name: str
    kind: Literal["agency", "organization", "member", "other"]
    archived: bool = False


class TeamAssetAcquisition(TeamAssetAcquisitionFields):
    """The item's acquisition and value fields, with how it ended if it did
    (the newest ownership row is a disposal). Only for
    access.may_see_ownership_records."""
    disposed_on: date | None = None
    disposal_reason: str | None = None
    # A grant-funded item whose last physical inventory is missing or over two years old.
    inventory_overdue: bool = False


class TeamAssetResponse(BaseModel):
    id: int
    name: str
    category: str
    make: str | None = None
    model: str | None = None
    asset_tag: str | None = None
    owner: TeamAssetOwnerRef | None = None
    acquisition: TeamAssetAcquisition | None = None
    parent: TeamAssetRef | None = None
    # Items directly inside this one that are not retired.
    content_count: int = 0
    condition: str
    status: str
    retired: bool
    # Last known holder (an observed snapshot, not a checkout). For an item
    # inside a kit, the holder of the outermost kit, named in held_with.
    holder: TeamLibraryPerson | None = None
    held_with: TeamAssetRef | None = None
    held_by_membership_id: int | None = None
    held_since: date | None = None
    # The current custody assignment (TEAM-ASSETS-CUSTODY.md 5.13). For an
    # item inside a kit, kit_assignment is the outermost kit's (outer_kit):
    # "In Go-kit 2, with N1ABC".
    assignment: TeamAssetAssignment | None = None
    outer_kit: TeamAssetRef | None = None
    kit_assignment: TeamAssetAssignment | None = None
    custody: TeamAssetCustodyTerms | None = None
    # The viewer holds this item (or the kit it is in).
    held_by_me: bool = False
    # Custody staff only: the holder (of the item or its kit) is no longer a
    # trainee, active member or reserve, so it is waiting to be recovered.
    holder_left: bool = False
    usual_location: str | None = None
    # The place picked from the team's locations. The name is sent only to a viewer who may read
    # that location (access.may_see_location_details, or a supported, unarchived one for a member).
    usual_location_id: int | None = None
    usual_location_name: str | None = None
    usual_location_archived: bool = False
    # Only for viewers who may see the details (access.may_see_equipment_details).
    serial_number: str | None = None
    held_note: str | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime | None = None
    version: int
    maintenance: TeamAssetMaintenance | None = None
    actions: TeamAssetActions


class TeamAssetDetail(TeamAssetResponse):
    contents: list[TeamAssetResponse] = Field(default_factory=list)


class TeamAssetList(BaseModel):
    may_see_maintenance: bool
    items: list[TeamAssetResponse]
    may_edit: bool
    may_see_details: bool
    # People an editor may record as holder: teammates, names only.
    holder_choices: list[TeamLibraryPerson] | None = None
    # Kits an item may be put in (not retired). Editors only.
    kits: list[TeamAssetRef] | None = None
    # The team's locations an item may be kept at (not archived). Editors only.
    location_choices: list[TeamLocationChoice] | None = None


# ========== TEAMS EQUIPMENT OWNERSHIP (routers/teams_ownership.py) ==========
# Owners, ownership events, documents, donations, the acknowledgment letter, the
# Form 8282 reminder and "Give to the team" (TEAM-ASSETS-CUSTODY.md 5.13, M3A-6).
# Who may read or write each is app/teams/access.py.

OwnerKind = Literal["agency", "organization", "member", "other"]
ExemptStatus = Literal["yes", "pending", "no"]
EventKind = Literal["acquired", "transferred", "disposed"]
DisposalReason = Literal["sold", "scrapped", "returned", "given_away", "consumed_distributed"]
OwnerName = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_library_text("Enter a name"))]
Ein = Annotated[str, Field(pattern=r"^\d{2}-\d{7}$")]
OwnerAddress = Annotated[str, Field(max_length=500)]
OwnerNotes = Annotated[str, Field(max_length=2000)]
OwnershipNote = Annotated[str, Field(max_length=500)]
OWNER_OPTIONAL_TEXT = ("ein", "address", "notes", "exempt_501c3")


class TeamAssetOwnerFields(BaseModel):
    kind: OwnerKind
    agency_id: int | None = None
    membership_id: int | None = None
    is_nonprofit: bool = Field(False, strict=True)
    exempt_501c3: ExemptStatus | None = None
    exempt_effective_on: date | None = None
    ein: Ein | None = None
    address: OwnerAddress | None = None
    notes: OwnerNotes | None = None


class TeamAssetOwnerCreate(TeamAssetOwnerFields):
    name: OwnerName

    @model_validator(mode="after")
    def tidy(self):
        return _blank_to_none(self, OWNER_OPTIONAL_TEXT)


class TeamAssetOwnerUpdate(TeamVersion):
    """Send only the fields to change; a field sent as null is cleared."""
    name: OwnerName | None = None
    kind: OwnerKind | None = None
    agency_id: int | None = None
    membership_id: int | None = None
    is_nonprofit: bool | None = Field(None, strict=True)
    exempt_501c3: ExemptStatus | None = None
    exempt_effective_on: date | None = None
    ein: Ein | None = None
    address: OwnerAddress | None = None
    notes: OwnerNotes | None = None

    @model_validator(mode="after")
    def tidy(self):
        _no_nulls(self, ("name", "kind", "is_nonprofit"))
        return _blank_to_none(self, OWNER_OPTIONAL_TEXT)


class TeamAssetOwnerResponse(TeamAssetOwnerRef):
    """Name, type and archived for everyone who sees the register; the rest
    for team administrators and equipment managers only."""
    agency_id: int | None = None
    membership_id: int | None = None
    is_nonprofit: bool | None = None
    exempt_501c3: str | None = None
    exempt_effective_on: date | None = None
    ein: str | None = None
    address: str | None = None
    notes: str | None = None
    # Items not retired that this owner owns.
    asset_count: int | None = None
    version: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TeamAssetOwnerList(BaseModel):
    owners: list[TeamAssetOwnerResponse]
    may_manage: bool
    may_see_details: bool
    archived_count: int = 0
    # Staff only, for the owner form: served agencies and roster records an owner may link to.
    agency_choices: list[TeamAssetRef] | None = None
    member_choices: list[TeamLibraryPerson] | None = None


class TeamOwnershipEventCreate(TeamVersion):
    """Record that the item became an owner's, moved to another, or left the
    team. version is the item's. A transfer or disposal needs its date; a sale
    price goes with a sale only."""
    kind: EventKind
    to_owner_id: int | None = None
    happened_on: date | None = None
    note: OwnershipNote | None = None
    disposal_reason: DisposalReason | None = None
    sale_price_cents: Cents | None = None

    @model_validator(mode="after")
    def tidy(self):
        return _blank_to_none(self, ("note",))


class TeamOwnershipCorrection(TeamOwnershipEventCreate):
    """A new row naming the original it corrects; nothing is edited or deleted.
    It says what the original should have said. The note says what was wrong."""
    note: OwnershipNote

    @model_validator(mode="after")
    def need_note(self):
        # The parent's tidy() has already turned a blank note into None.
        if not self.note:
            raise ValueError("Say what was wrong")
        return self


class TeamOwnershipDocument(BaseModel):
    file_name: str
    content_type: str
    size: int
    uploaded_at: datetime | None = None


class TeamDonorRecord(BaseModel):
    membership_id: int | None = None
    name: str | None = None
    address: str | None = None


class TeamAssetDonationFields(BaseModel):
    """What a donation record holds. The donor is a roster record of this
    team, a name, or both; a linked record with no name typed takes the
    record's name. stated_value_cents is what the donor said it was worth."""
    donor_membership_id: int | None = None
    donor_name: Annotated[str, Field(max_length=200)] | None = None
    donor_address: OwnerAddress | None = None
    received_on: date
    description: Annotated[str, Field(min_length=1, max_length=500), AfterValidator(_library_text("Describe the item"))]
    condition: AssetText | None = None
    stated_value_cents: Cents | None = None
    section_b_signed: bool = Field(False, strict=True)
    stated_500_or_less: bool = Field(False, strict=True)

    @model_validator(mode="after")
    def tidy(self):
        return _blank_to_none(self, ("donor_name", "donor_address", "condition"))


class TeamAssetDonationCreate(TeamAssetDonationFields):
    pass


class TeamAssetDonationUpdate(TeamVersion):
    donor_membership_id: int | None = None
    donor_name: Annotated[str, Field(max_length=200)] | None = None
    donor_address: OwnerAddress | None = None
    received_on: date | None = None
    description: Annotated[str, Field(min_length=1, max_length=500), AfterValidator(_library_text("Describe the item"))] | None = None
    condition: AssetText | None = None
    stated_value_cents: Cents | None = None
    section_b_signed: bool | None = Field(None, strict=True)
    stated_500_or_less: bool | None = Field(None, strict=True)

    @model_validator(mode="after")
    def tidy(self):
        _no_nulls(self, ("received_on", "description", "section_b_signed", "stated_500_or_less"))
        return _blank_to_none(self, ("donor_name", "donor_address", "condition"))


class TeamDonationMark(TeamVersion):
    """Record the day the acknowledgment letter went out, or the day Form 8282
    was filed: the day sent in `on`, today when it is left out, cleared when
    it is null."""
    on: date | None = None


class TeamAssetDonationResponse(BaseModel):
    id: int
    event_id: int
    asset: TeamAssetRef
    donor: TeamDonorRecord
    received_on: date
    description: str
    condition: str | None = None
    stated_value_cents: int | None = None
    # The owner that received it, as the history now reads the row.
    owner: TeamAssetOwnerRef | None = None
    acknowledgment_sent_on: date | None = None
    section_b_signed: bool
    stated_500_or_less: bool
    # Form 8282 (Rev. 10-2021): when it is due, if this donation's item was disposed of
    # so that it is; and the day staff marked it filed.
    form_8282_due_on: date | None = None
    form_8282_filed_on: date | None = None
    # The owner is a nonprofit, so an acknowledgment letter can be printed.
    letter_available: bool = False
    version: int


class TeamDonationLetter(BaseModel):
    """What the acknowledgment letter says (IRS Publication 1771, Rev. 11-2023, p. 3).
    There is no value in it, whatever the donor stated. `missing` names what the
    owner's record lacks (EIN, mailing address)."""
    organization_name: str
    ein: str | None = None
    organization_address: str | None = None
    donor_name: str
    donor_address: str | None = None
    received_on: date
    description: str
    statement: str
    missing: list[str] = Field(default_factory=list)


class TeamOwnershipEventResponse(BaseModel):
    id: int
    kind: EventKind
    # The row that replaces this one when the history is read, and the row this one replaces.
    corrects_event_id: int | None = None
    corrected_by_event_id: int | None = None
    from_owner: TeamAssetOwnerRef | None = None
    to_owner: TeamAssetOwnerRef | None = None
    happened_on: date | None = None
    recorded_at: datetime
    recorded_by: str | None = None
    note: str | None = None
    disposal_reason: str | None = None
    sale_price_cents: int | None = None
    document: TeamOwnershipDocument | None = None
    from_register: bool = False
    donation: TeamAssetDonationResponse | None = None


class TeamAssetOwnership(BaseModel):
    """An item's ownership history, newest first, with its current owner."""
    asset: TeamAssetRef
    owner: TeamAssetOwnerRef | None = None
    disposed: bool = False
    events: list[TeamOwnershipEventResponse]
    # Owners a row may name (not archived), for the forms.
    owner_choices: list[TeamAssetOwnerRef] = Field(default_factory=list)
    may_manage: bool
    # Why the item cannot simply be restored, when it was disposed of.
    restore_blocked: str | None = None
    version: int


class TeamOwnershipResult(BaseModel):
    asset: TeamAssetDetail
    ownership: TeamAssetOwnership


class TeamGiveToTeam(BaseModel):
    """Give a member's own item to the team (it becomes a team item, donated by
    the member, with the owner chosen from the team's list). confirm must be
    true. version is the member item's. An item a station uses is refused
    with 409 naming the stations, unless unlink_stations is true."""
    version: int = Field(ge=1, strict=True)
    owner_id: int
    confirm: bool = Field(strict=True)
    unlink_stations: bool = Field(False, strict=True)

    @model_validator(mode="after")
    def must_confirm(self):
        if not self.confirm:
            raise ValueError("Confirm that the item is being given to the team")
        return self


class TeamGiveToTeamResult(BaseModel):
    asset: TeamAssetRef
    donation_id: int


# ========== TEAMS EQUIPMENT CUSTODY (routers/teams_custody.py) ==========
# Checkout, transfer, return, repair, missing and found (TEAM-ASSETS-CUSTODY.md
# 5.13, M3A-1). Every write carries the item's version and the client's
# request_id (a retry with the same id returns the first result).

CustodyText = Annotated[str, Field(max_length=200)]
CustodyNote = Annotated[str, Field(max_length=500)]
CustodyRequestId = Annotated[str, Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
StaffAckMethod = Literal["phone", "in_person", "paper"]
CUSTODY_TEXT = ("purpose", "note", "place", "destination")


class TeamCustodyPlace(BaseModel):
    """Where an item goes: a place (a team location or "Other place" text),
    a member, or inside a kit."""
    kind: Literal["location", "member", "in_kit"]
    membership_id: int | None = None
    location_id: int | None = None
    place: CustodyText | None = None
    kit_id: int | None = None

    @model_validator(mode="after")
    def tidy(self):
        return _blank_to_none(self, ("place",))


class TeamCustodyBase(TeamVersion):
    request_id: CustodyRequestId
    # The actual handoff time; now when left out. May be earlier than now.
    happened_at: AwareDatetime | None = None
    note: CustodyNote | None = None
    condition: AssetCondition | None = None
    # How the receiving member acknowledged, when staff record it at the handoff.
    acknowledgment: StaffAckMethod | None = None

    @model_validator(mode="after")
    def tidy_text(self):
        return _blank_to_none(self, CUSTODY_TEXT)


class TeamCustodyTerms(TeamCustodyBase):
    """Terms of a handoff to a member: a due date, or ongoing with a review date."""
    purpose: CustodyText | None = None
    due_on: date | None = None
    ongoing: bool = False
    review_on: date | None = None

    @model_validator(mode="after")
    def one_kind_of_date(self):
        if self.ongoing and self.due_on is not None:
            raise ValueError("An ongoing assignment has a review date, not a due date")
        if not self.ongoing and self.review_on is not None:
            raise ValueError("A review date is for an ongoing assignment")
        return self


class TeamCustodyCheckout(TeamCustodyTerms):
    membership_id: int


class TeamCustodyTransfer(TeamCustodyTerms):
    to: TeamCustodyPlace


class TeamCustodyReturn(TeamCustodyBase):
    """to: the actual destination (a place or a kit, never a member).
    For a kit: came_back lists the contents that came back (left out: all of
    them); the rest are recorded missing, last confirmed with the returning
    holder. damaged lists items (the kit or its contents) that came back
    needing repair."""
    to: TeamCustodyPlace
    came_back: list[int] | None = None
    damaged: list[int] = Field(default_factory=list)
    # Who follows up the items that did not come back; the person recording when left out.
    investigator_membership_id: int | None = None


class TeamCustodyToRepair(TeamCustodyBase):
    destination: CustodyText
    liaison_membership_id: int
    expected_return_on: date | None = None


class TeamCustodyFromRepair(TeamCustodyTerms):
    to: TeamCustodyPlace


class TeamCustodyMissing(TeamCustodyBase):
    investigator_membership_id: int


class TeamCustodyFound(TeamCustodyTerms):
    to: TeamCustodyPlace


class TeamCustodyCorrectionTarget(BaseModel):
    """What the record should have said: any assignment."""
    kind: Literal["location", "member", "in_kit", "out_for_repair", "missing"]
    membership_id: int | None = None
    location_id: int | None = None
    place: CustodyText | None = None
    kit_id: int | None = None
    expected_return_on: date | None = None

    @model_validator(mode="after")
    def tidy(self):
        return _blank_to_none(self, ("place",))


class TeamCustodyCorrection(TeamCustodyTerms):
    """A new row naming the one it corrects; nothing is edited or deleted.
    The note says what was wrong."""
    corrects_event_id: int
    to: TeamCustodyCorrectionTarget
    note: CustodyNote


class TeamCustodyAcknowledge(BaseModel):
    """The holder sends nothing (in the app). Staff name how it was done."""
    method: Literal["in_app", "phone", "in_person", "paper"] | None = None


class TeamCustodyProblem(BaseModel):
    request_id: CustodyRequestId
    note: CustodyNote

    @model_validator(mode="after")
    def tidy(self):
        if not self.note.strip():
            raise ValueError("Describe the problem")
        self.note = self.note.strip()
        return self


class TeamCustodyManifestItem(BaseModel):
    id: int
    name: str
    parent_id: int | None = None
    kind: str | None = None
    kit_id: int | None = None


class TeamCustodyManifest(BaseModel):
    """A kit's contents as handed over: present at every depth, and expected
    items away (missing or out for repair). On a return, which came back,
    which did not (recorded missing), and which came back damaged."""
    present: list[TeamCustodyManifestItem] = Field(default_factory=list)
    away: list[TeamCustodyManifestItem] = Field(default_factory=list)
    came_back: list[int] | None = None
    not_back: list[int] = Field(default_factory=list)
    damaged: list[int] = Field(default_factory=list)


class TeamCustodyEventResponse(BaseModel):
    id: int
    kind: str
    asset: TeamAssetRef
    # Set when the row is a kit's handoff the item moved with.
    via_kit: TeamAssetRef | None = None
    from_assignment: TeamAssetAssignment | None = None
    to_assignment: TeamAssetAssignment | None = None
    happened_at: datetime
    recorded_at: datetime
    recorded_by: str | None = None
    purpose: str | None = None
    due_on: date | None = None
    ongoing: bool = False
    review_on: date | None = None
    expected_return_on: date | None = None
    acknowledgment: str | None = None
    acknowledged_at: datetime | None = None
    acknowledged_by: str | None = None
    condition: str | None = None
    # Custodians and roster staff; the holder only on a note they wrote.
    note: str | None = None
    manifest: TeamCustodyManifest | None = None
    corrects_event_id: int | None = None
    corrected_by_event_id: int | None = None
    from_register: bool = False


class TeamCustodyEventList(BaseModel):
    """Newest first. own_rows_only: the viewer is the holder and sees only
    the rows that name them."""
    events: list[TeamCustodyEventResponse]
    own_rows_only: bool = False


class TeamCustodyResult(BaseModel):
    """A custody write: the item as it is now and the event recorded (on a
    retry with the same request_id, the event the first attempt recorded)."""
    asset: TeamAssetDetail
    event: TeamCustodyEventResponse


# ========== TEAMS SERVED AGENCIES (routers/teams_agencies.py) ==========
# The agencies a team works for and the people there (TEAM-ACTIVATION-CALLOUTS.md
# 5.14). Values match app/teams/agencies.py; who reads which field is
# app/teams/access.py (may_see_agencies, may_see_agency_notes).

AgencyKind = Literal["emergency_management", "public_safety", "health_hospital", "shelter_relief", "government", "other"]
AgencyName = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_library_text("Enter a name"))]
ContactRole = Literal["primary", "alternate"]
AGENCY_OPTIONAL_TEXT = ("agreement", "activation_by", "mission_scope", "reporting_chain", "notes")
CONTACT_OPTIONAL_TEXT = ("title", "phone", "phone_alt", "email", "notes")


def _agency_email(value):
    """A blank box is no address; anything else must be one email address,
    stored the way every other address is (normalize_email)."""
    if value is None or not value.strip():
        return None
    from pydantic import TypeAdapter
    try:
        TypeAdapter(EmailStr).validate_python(value.strip())
    except Exception:
        raise ValueError("Enter one email address")
    return normalize_email(value)


AgencyEmail = Annotated[str, Field(max_length=255), AfterValidator(_agency_email)]


AgencyAcceptors = Annotated[list[int], Field(max_length=50)]


class TeamAgencyCreate(BaseModel):
    model_config = {"extra": "forbid"}
    name: AgencyName
    kind: AgencyKind = "emergency_management"
    agreement: str | None = Field(None, max_length=200)
    agreement_review_on: date | None = None
    activation_by: str | None = Field(None, max_length=300)
    mission_scope: str | None = Field(None, max_length=1000)
    reporting_chain: str | None = Field(None, max_length=500)
    # Team members who may accept a request, by membership id: the whole list.
    acceptor_ids: AgencyAcceptors | None = None
    notes: str | None = Field(None, max_length=1000)

    @model_validator(mode="after")
    def tidy(self):
        return _blank_to_none(self, AGENCY_OPTIONAL_TEXT)


class TeamAgencyUpdate(TeamVersion):
    """Send only the fields to change; null clears an optional one."""
    model_config = {"extra": "forbid"}
    name: AgencyName | None = None
    kind: AgencyKind | None = None
    agreement: str | None = Field(None, max_length=200)
    agreement_review_on: date | None = None
    activation_by: str | None = Field(None, max_length=300)
    mission_scope: str | None = Field(None, max_length=1000)
    reporting_chain: str | None = Field(None, max_length=500)
    # Team members who may accept a request, by membership id: the whole list.
    acceptor_ids: AgencyAcceptors | None = None
    notes: str | None = Field(None, max_length=1000)

    @model_validator(mode="after")
    def tidy(self):
        _no_nulls(self, ("name", "kind", "acceptor_ids"))
        return _blank_to_none(self, AGENCY_OPTIONAL_TEXT)


class TeamAgencyContactCreate(BaseModel):
    model_config = {"extra": "forbid"}
    name: AgencyName
    title: str | None = Field(None, max_length=100)
    contact_role: ContactRole | None = None
    may_activate: bool = Field(False, strict=True)
    phone: str | None = Field(None, max_length=40)
    phone_alt: str | None = Field(None, max_length=40)
    email: AgencyEmail | None = None
    notes: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def tidy(self):
        return _blank_to_none(self, CONTACT_OPTIONAL_TEXT)


class TeamAgencyContactUpdate(TeamVersion):
    """Send only the fields to change; null clears an optional one."""
    model_config = {"extra": "forbid"}
    name: AgencyName | None = None
    title: str | None = Field(None, max_length=100)
    contact_role: ContactRole | None = None
    may_activate: bool = Field(False, strict=True)
    phone: str | None = Field(None, max_length=40)
    phone_alt: str | None = Field(None, max_length=40)
    email: AgencyEmail | None = None
    notes: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def tidy(self):
        _no_nulls(self, ("name", "may_activate"))
        return _blank_to_none(self, CONTACT_OPTIONAL_TEXT)


class TeamAgencyContactOrder(BaseModel):
    """Every contact of the agency, by id, in the new order."""
    ids: list[int]


class TeamAgencyContactResponse(BaseModel):
    id: int
    name: str
    title: str | None = None
    contact_role: str | None = None
    may_activate: bool = False
    phone: str | None = None
    phone_alt: str | None = None
    email: str | None = None
    # Only for viewers who may see agency notes (access.may_see_agency_notes).
    notes: str | None = None
    sort_order: int
    version: int


class TeamAgencyAcceptorResponse(BaseModel):
    membership_id: int
    name: str | None = None
    callsign: str | None = None


class TeamAgencyResponse(BaseModel):
    id: int
    name: str
    kind: str
    activation_by: str | None = None
    mission_scope: str | None = None
    reporting_chain: str | None = None
    # Null for a viewer who may not see the team's directory. Only people still on the team.
    acceptors: list[TeamAgencyAcceptorResponse] | None = None
    # Only for viewers who may see agency notes (access.may_see_agency_notes).
    agreement: str | None = None
    agreement_review_on: date | None = None
    notes: str | None = None
    archived: bool
    contacts: list[TeamAgencyContactResponse]
    created_at: datetime
    updated_at: datetime | None = None
    version: int


class TeamAgencyList(BaseModel):
    agencies: list[TeamAgencyResponse]
    may_manage: bool
    may_see_notes: bool
    # Archived agencies, counted even when they are not listed (the Show archived chip).
    archived_count: int


# ========== TEAM RADIO PLANS (routers/teams_radio_plans.py) ==========
# A plan prints on one Letter page, which these limits keep readable.
# frontend/src/utils/radioPlan.ts holds the same numbers.
RadioPlanRole = Literal[PLAN_ROLES]
RadioPlanKind = Literal["radio", "telephone", "winlink", "other"]
RadioPlanName = Annotated[str, Field(min_length=1, max_length=100), AfterValidator(_library_text("Enter a name"))]
RadioPlanText = Annotated[str, Field(max_length=250), AfterValidator(clean_text)]
ClockTime = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class RadioPlanWindow(BaseModel):
    """When to listen: words ("The first ten minutes of each hour"), a time
    range in the plan's time zone, or both."""
    model_config = {"extra": "forbid"}
    when: Annotated[str, Field(max_length=80), AfterValidator(clean_text)] | None = None
    start: ClockTime | None = None
    end: ClockTime | None = None

    @model_validator(mode="after")
    def says_when(self):
        if not self.when and not self.start:
            raise ValueError("Say when to listen, or give a start time")
        if self.end and not self.start:
            raise ValueError("Give the listening window a start time")
        return self


class RadioPlanEntryInput(BaseModel):
    """One line. For a radio line, frequency_id. A line whose shared
    frequency has since been deleted keeps its saved settings when id names
    it and frequency_id is null."""
    model_config = {"extra": "forbid"}
    id: int | None = None
    role: RadioPlanRole
    kind: RadioPlanKind = "radio"
    frequency_id: int | None = None
    detail: Annotated[str, Field(max_length=100), AfterValidator(clean_text)] | None = None
    depends_on: list[Annotated[str, Field(max_length=50)]] = Field(default_factory=list, max_length=4)
    switch_when: Annotated[str, Field(max_length=100), AfterValidator(clean_text)] | None = None
    tested_on: date | None = None
    test_result: Annotated[str, Field(max_length=60), AfterValidator(clean_text)] | None = None

    @model_validator(mode="after")
    def complete(self):
        if self.kind == "radio":
            if self.frequency_id is None and self.id is None:
                raise ValueError("Choose a frequency")
            self.detail = None
        else:
            if not self.detail:
                raise ValueError("Enter the number, address or method")
            self.frequency_id = None
        # Each dependency once, ignoring case and outer spaces.
        names = {}
        for name in self.depends_on:
            if name.strip():
                names.setdefault(name.strip().casefold(), name.strip())
        self.depends_on = list(names.values())
        return self


class RadioPlanContent(BaseModel):
    """Everything a person writes in a plan."""
    model_config = {"extra": "forbid"}
    name: RadioPlanName
    purpose: RadioPlanText | None = None
    start_when: RadioPlanText | None = None
    windows: list[RadioPlanWindow] = Field(default_factory=list, max_length=4)
    if_unheard: RadioPlanText | None = None
    switch_authority: RadioPlanText | None = None
    entries: list[RadioPlanEntryInput] = Field(default_factory=list, max_length=12)


class RadioPlanDraftSave(RadioPlanContent):
    """version is the draft's, or null to start a draft beside the adopted version."""
    version: int | None = Field(None, ge=1, strict=True)


class RadioPlanAdopt(TeamVersion):
    model_config = {"extra": "forbid"}
    approved_by: Annotated[str, Field(max_length=200), AfterValidator(clean_text)] | None = None


class RadioPlanChannel(BaseModel):
    """A frequency's settings, as copied into a plan (radio_plans.CHANNEL_FIELDS)."""
    frequency: str | None = None
    mode: str
    network: str | None = None
    talkgroup: str | None = None
    description: str | None = None
    offset: str | None = None
    tx_tone: str | None = None
    rx_tone: str | None = None
    bandwidth: str | None = None


class RadioPlanEntryResponse(BaseModel):
    id: int
    role: str
    kind: str
    frequency_id: int | None = None
    channel: RadioPlanChannel | None = None
    # The shared entry as it reads now, only when it differs from channel.
    shared_now: RadioPlanChannel | None = None
    # A radio line whose shared entry has been deleted.
    not_shared: bool = False
    detail: str | None = None
    depends_on: list[str]
    switch_when: str | None = None
    tested_on: date | None = None
    test_result: str | None = None


class RadioPlanVersionResponse(BaseModel):
    id: int
    number: int
    state: str
    name: str
    purpose: str | None = None
    start_when: str | None = None
    windows: list[RadioPlanWindow]
    if_unheard: str | None = None
    switch_authority: str | None = None
    timezone: str
    approved_by: str | None = None
    adopted_at: datetime | None = None
    # Only for viewers who may see the team's directory.
    adopted_by: str | None = None
    updated_at: datetime
    version: int
    entries: list[RadioPlanEntryResponse]


class RadioPlanVersionSummary(BaseModel):
    id: int
    number: int
    name: str
    approved_by: str | None = None
    adopted_at: datetime | None = None


class RadioPlanResponse(BaseModel):
    id: int
    archived: bool
    version: int
    adopted: RadioPlanVersionResponse | None = None
    # Staff only (access.may_see_radio_plan_drafts).
    draft: RadioPlanVersionResponse | None = None
    earlier: list[RadioPlanVersionSummary] = []


class RadioPlanList(BaseModel):
    plans: list[RadioPlanResponse]
    may_edit: bool
    # Archived plans, for staff, counted even when they are not listed.
    archived_count: int
    timezone: str  # the team's setting, which a draft's times are read in


class RadioPlanChannelUse(BaseModel):
    plan: str
    role: str


class RadioPlanNetChannel(BaseModel):
    """One frequency for the top of a net's list: the shared entry, which
    plans use it as what, and whether it has changed since any of them was
    adopted. Nothing else from a plan."""
    frequency: FrequencyResponse
    uses: list[RadioPlanChannelUse]
    changed: bool


class RadioPlanNetChannels(BaseModel):
    """team is the name to head the group with, null when there is nothing to show."""
    team: str | None = None
    channels: list[RadioPlanNetChannel] = []


# ========== TEAM CALLOUTS (routers/teams_callouts.py) ==========
# Values match app/teams/callouts.py and app/teams/service_requests.py.
# frontend/src/utils/callouts.ts holds the words for them.
CalloutStage = Literal["normal", "advisory", "standby", "activated", "demobilizing", "closed"]
CalloutProgram = Literal[tuple(PROGRAMS)]
# One line: it goes in an email's subject.
CalloutTitle = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_library_text("Enter a title")),
                         AfterValidator(lambda title: " ".join(title.split()))]
CalloutInstructions = Annotated[str, Field(min_length=1, max_length=2000), AfterValidator(_library_text("Say what people are asked to do"))]
CalloutNote = Annotated[str, Field(max_length=1000), AfterValidator(clean_text)]
CalloutIds = Annotated[list[Annotated[int, Field(strict=True, gt=0)]], Field(max_length=1000)]
CalloutVoice = Literal["phone", "radio"]
CalloutAnswerKind = Literal["acknowledged", "available", "unavailable", "needs_call"]


class ServiceRequestFields(BaseModel):
    """Who asked for the team and who authorized it, as told. Send the whole
    record. version is the saved one's, or null for the first."""
    model_config = {"extra": "forbid"}
    version: int | None = Field(None, ge=1, strict=True)
    agency_id: int | None = None
    requested_by: Annotated[str, Field(max_length=200), AfterValidator(clean_text)] | None = None
    requested_at: AwareDatetime | None = None
    method: Literal["phone", "radio", "in_person", "written"] | None = None
    authorized_by: Annotated[str, Field(max_length=200), AfterValidator(clean_text)] | None = None
    authorized_at: AwareDatetime | None = None
    incident_number: Annotated[str, Field(max_length=100), AfterValidator(clean_text)] | None = None
    limits: Annotated[str, Field(max_length=1000), AfterValidator(clean_text)] | None = None


class ServiceRequestResponse(BaseModel):
    """A null field is "Not recorded"."""
    agency_id: int | None = None
    agency: str | None = None
    requested_by: str | None = None
    requested_at: datetime | None = None
    method: str | None = None
    authorized_by: str | None = None
    authorized_at: datetime | None = None
    incident_number: str | None = None
    limits: str | None = None
    recorded_at: datetime
    recorded_by: str | None = None
    version: int


# teams/callouts.py MEMBER_GROUPS
# county_leaders: a section's own choice (teams/county_leaders.py).
MemberGroup = Literal["active", "iss", "reserve", "trainee", "county_leaders"]


class CalloutAudience(BaseModel):
    """The whole team, some groups, or picked people. kind "units" is groups:
    the chosen kinds of member, and the chosen units with the units under
    them. Someone in more than one is counted once."""
    model_config = {"extra": "forbid"}
    kind: Literal["team", "units", "people"]
    unit_ids: CalloutIds = Field(default_factory=list)
    groups: list[MemberGroup] = Field(default_factory=list, max_length=5)
    membership_ids: CalloutIds = Field(default_factory=list)

    @model_validator(mode="after")
    def names_somebody(self):
        if self.kind == "units" and not self.unit_ids and not self.groups:
            raise ValueError("Choose at least one group")
        if self.kind == "people" and not self.membership_ids:
            raise ValueError("Choose at least one person")
        self.unit_ids = list(dict.fromkeys(self.unit_ids)) if self.kind == "units" else []
        self.groups = [group for group in get_args(MemberGroup) if self.kind == "units" and group in self.groups]
        self.membership_ids = list(dict.fromkeys(self.membership_ids)) if self.kind == "people" else []
        return self


class CalloutContent(BaseModel):
    """What one revision says."""
    model_config = {"extra": "forbid"}
    title: CalloutTitle
    stage: CalloutStage
    program: CalloutProgram | None = None
    instructions: CalloutInstructions
    answer_by: AwareDatetime | None = None
    valid_until: AwareDatetime | None = None
    next_update_at: AwareDatetime | None = None
    radio_plan_version_id: int | None = None

    @model_validator(mode="after")
    def times_in_order(self):
        if self.answer_by and self.valid_until and self.answer_by > self.valid_until:
            raise ValueError("The answer-by time is after the deployment stops being valid")
        return self


class CalloutTextPreviewInput(BaseModel):
    """What a deployment is about to say. audience null: the people on callout_id."""
    model_config = {"extra": "forbid"}
    callout_id: int | None = None
    exercise: bool = False  # the saved one counts when there is a callout_id
    title: CalloutTitle
    stage: CalloutStage
    answer_by: AwareDatetime | None = None
    audience: CalloutAudience | None = None
    adding: bool = False  # these people are being added to the version in force

    @model_validator(mode="after")
    def goes_to_somebody(self):
        if self.callout_id is None and self.audience is None:
            raise ValueError("Choose who this goes to")
        return self


class CalloutOpen(CalloutContent):
    also_text: bool = Field(False, strict=True)  # teams/callout_texts.py
    # No default: whoever opens it says which.
    exercise: bool = Field(strict=True)
    audience: CalloutAudience
    activity_id: int | None = None
    net_id: int | None = None
    request: ServiceRequestFields | None = None

    @model_validator(mode="after")
    def starts_open(self):
        if self.stage == "closed":
            raise ValueError("Open the deployment at another stage")
        return self


class CalloutRevise(CalloutContent):
    """A null audience keeps the people already on it."""
    version: int = Field(ge=1, strict=True)
    audience: CalloutAudience | None = None
    also_text: bool = Field(False, strict=True)


class CalloutAddPeople(TeamVersion):
    model_config = {"extra": "forbid"}
    membership_ids: CalloutIds = Field(min_length=1)
    also_text: bool = Field(False, strict=True)


class CalloutLinks(TeamVersion):
    """Both links, null for none."""
    model_config = {"extra": "forbid"}
    activity_id: int | None = None
    net_id: int | None = None


class CalloutAnswerFields(BaseModel):
    model_config = {"extra": "forbid"}
    answer: CalloutAnswerKind
    available_from: AwareDatetime | None = None
    available_until: AwareDatetime | None = None
    note: CalloutNote | None = None

    @model_validator(mode="after")
    def times_go_with_available(self):
        if self.answer != "available" and (self.available_from or self.available_until):
            raise ValueError("Only an available answer has times")
        if self.available_from and self.available_until and self.available_from >= self.available_until:
            raise ValueError("The end time must be after the start time")
        return self


class CalloutOwnAnswer(CalloutAnswerFields):
    """revision is the one the member was reading."""
    revision: int = Field(ge=1, strict=True)


class CalloutStaffAnswer(CalloutOwnAnswer):
    channel: CalloutVoice
    at: AwareDatetime | None = None  # now when left out


class CalloutAttemptCreate(BaseModel):
    """One call. answer is what they said, if they gave one."""
    model_config = {"extra": "forbid"}
    revision: int = Field(ge=1, strict=True)
    channel: CalloutVoice
    reached: bool = Field(strict=True)
    at: AwareDatetime | None = None
    note: CalloutNote | None = None
    answer: CalloutAnswerFields | None = None

    @model_validator(mode="after")
    def answer_needs_somebody(self):
        if self.answer is not None and not self.reached:
            raise ValueError("Someone who was not reached has not answered")
        return self


class CalloutRadioPlan(BaseModel):
    plan_id: int
    version_id: int
    number: int
    name: str
    # The version in force now, when that is another one.
    current_number: int | None = None
    # Whether this viewer can open the plan's page.
    may_open: bool


class CalloutPerson(BaseModel):
    membership_id: int
    name: str | None = None
    callsign: str | None = None
    # The county team they lead, for somebody on a section's list who isn't on its own team.
    county: str | None = None


class CalloutAudienceResponse(BaseModel):
    kind: str
    unit_ids: list[int]
    groups: list[str] = []
    units: list[str]
    count: int
    # Named on a replaced revision. The current one's are CalloutResponse.people.
    people: list[CalloutPerson] | None = None


class CalloutRevisionResponse(BaseModel):
    number: int
    title: str
    stage: str
    program: str | None = None
    instructions: str
    answer_by: datetime | None = None
    valid_until: datetime | None = None
    next_update_at: datetime | None = None
    radio_plan: CalloutRadioPlan | None = None
    created_at: datetime
    created_by: str | None = None
    # When the next revision replaced this one.
    replaced_at: datetime | None = None
    # Staff only.
    audience: CalloutAudienceResponse | None = None


class CalloutAttemptResponse(BaseModel):
    id: int
    channel: str
    reached: bool
    at: datetime
    note: str | None = None
    recorded_at: datetime
    recorded_by: str | None = None


class CalloutAnswerResponse(BaseModel):
    id: int
    revision: int
    answer: str
    available_from: datetime | None = None
    available_until: datetime | None = None
    note: str | None = None
    channel: str
    at: datetime
    recorded_at: datetime
    # Null when they answered for themselves.
    recorded_by: str | None = None


class CalloutPhone(BaseModel):
    kind: Literal["cell", "home"]
    number: str


class CalloutPersonText(BaseModel):
    """The latest text about it. delivered means the phone got it, not that
    anyone read it. stopped: the phone has replied STOP, or they took back
    their agreement."""
    status: Literal["sending", "sent", "delivered", "failed", "unknown", "not_sent"]
    at: datetime
    revision: int
    stopped: bool


class CalloutReply(BaseModel):
    """A text they sent back that wasn't an answer. note: what it said, null when
    this viewer may not read notes or it has been cleared."""
    id: int
    at: datetime
    note: str | None = None


class CalloutTextWithout(CalloutPerson):
    # other_team: they may have agreed to their county's texts. This team's need an agreement of their own.
    reason: Literal["no_account", "not_signed_up", "same_phone", "other_team"]


class CalloutTextPreview(BaseModel):
    body: str
    segments: int
    count: int
    cost: float  # dollars, about
    left: int  # deployment texts left this month
    support_open: bool  # whether the site has a Support page to mention
    without: list[CalloutTextWithout]


class CalloutPersonResponse(CalloutPerson):
    """One person on the current revision, for staff. Each fact is its own
    field: attempts, answers and whether they have left the team."""
    left_team: bool
    added_at: datetime | None = None
    added_by: str | None = None
    # When an email about it last went out. It says nothing about whether they read it.
    emailed_at: datetime | None = None
    text: CalloutPersonText | None = None
    replies: list[CalloutReply]
    # Null when this viewer may not see their contact details.
    phones: list[CalloutPhone] | None = None
    ok_to_call: bool | None = None
    attempts: list[CalloutAttemptResponse]
    # Newest first; the first one counts.
    answers: list[CalloutAnswerResponse]
    # Why they are on the call list: they asked for a call, they have not
    # answered, or they answered an earlier revision. Null when they are not.
    to_call: Literal["asked", "no_answer", "earlier"] | None = None
    may_record: bool


class CalloutCounts(BaseModel):
    """People on the current revision who are still on the team. Each number
    counts one fact; they overlap and none is worked out from another."""
    people: int
    reached: int
    no_answer: int
    acknowledged: int
    available: int
    unavailable: int
    needs_call: int
    # Whose latest answer was to a revision before asked_number, included above too.
    earlier: int
    left_team: int


class CalloutLinkedActivity(BaseModel):
    id: int
    name: str
    closed: bool


class CalloutLinkedNet(BaseModel):
    id: int
    name: str


class CalloutActions(BaseModel):
    change: bool = False
    # Reopen a closed callout: change, once it is closed.
    reopen: bool = False
    answer: bool = False
    print: bool = False
    # Also text people when saving a change (teams/callout_texts.py).
    text: bool = False


class CalloutListItem(BaseModel):
    id: int
    exercise: bool
    title: str
    stage: str
    program: str | None = None
    number: int
    asked_number: int
    answer_by: datetime | None = None
    valid_until: datetime | None = None
    opened_at: datetime
    closed_at: datetime | None = None
    # Whether the viewer is on the current revision.
    included: bool
    # The viewer's own latest answer, when they are on it.
    my_answer: CalloutAnswerResponse | None = None
    counts: CalloutCounts | None = None  # staff only


class CalloutFromSection(CalloutListItem):
    section: TeamIdentity


class CalloutList(BaseModel):
    callouts: list[CalloutListItem]
    # The section's, for a leader of this team that they name.
    from_section: list[CalloutFromSection] = []
    may_open: bool
    # The viewer reads every callout, not only their own.
    sees_all: bool
    timezone: str


class CalloutResponse(BaseModel):
    id: int
    exercise: bool
    version: int
    timezone: str
    opened_at: datetime
    opened_by: str | None = None
    closed_at: datetime | None = None
    # Staff: the revision in force. A member no longer on it: the last one that named them.
    revision: CalloutRevisionResponse
    # The newest revision that asked for an answer. One to an earlier revision is out of date.
    asked_number: int
    earlier: list[CalloutRevisionResponse]
    included: bool
    my_answers: list[CalloutAnswerResponse]
    request: ServiceRequestResponse | None = None
    activity: CalloutLinkedActivity | None = None
    net: CalloutLinkedNet | None = None
    # The section's name, for a county's leader who isn't on its team.
    section: str | None = None
    actions: CalloutActions
    # Staff only.
    counts: CalloutCounts | None = None
    people: list[CalloutPersonResponse] | None = None


class CalloutOptionPerson(CalloutPerson):
    unit_ids: list[int]
    group: str


class CalloutOptionPlan(BaseModel):
    version_id: int
    name: str
    number: int


class CountyLeftOut(BaseModel):
    name: str
    reason: Literal["no_team", "no_leader", "not_shared"]


class CountyLeaders(BaseModel):
    """Who "County leaders" is now, and the counties it leaves out."""
    membership_ids: list[int]
    counties: int
    left_out: list[CountyLeftOut]


class CalloutOptions(BaseModel):
    """Everything the callout form offers this viewer, in one answer."""
    whole_team: bool
    people: list[CalloutOptionPerson]
    units: list[TeamIdentity]
    # Units, each with the units under it, by id: {unit: [every unit it covers]}.
    unit_covers: dict[int, list[int]]
    # Roster records a callout leaves out, by stage.
    left_out: dict[str, int]
    radio_plans: list[CalloutOptionPlan]
    activities: list[CalloutLinkedActivity]
    nets: list[CalloutLinkedNet]
    programs: list[str]
    timezone: str
    may_text: bool
    # For a section's staff over the whole team.
    county_leaders: CountyLeaders | None = None


# ========== TEAM ANNOUNCEMENTS (routers/teams_announcements.py) ==========

class AnnouncementSend(BaseModel):
    model_config = {"extra": "forbid"}
    subject: CalloutTitle
    message: Annotated[str, Field(min_length=1, max_length=5000), AfterValidator(_library_text("Write the announcement"))]
    exercise: bool = Field(default=False, strict=True)
    audience: CalloutAudience
    # How long the app shows it.
    show_days: int = Field(default=3, ge=1, le=30)


class AnnouncementNow(BaseModel):
    id: int
    team: TeamIdentity
    subject: str
    message: str
    exercise: bool
    sent_at: datetime
    sent_by: str | None = None
    show_until: datetime


class AnnouncementAudience(BaseModel):
    """Whom it went to, for staff. Who read or hid it is never here."""
    kind: str
    groups: list[str]
    people: int
    emailed: int
    # Not yet tried. It goes out within a few minutes.
    sending: int
    not_emailed: list[CalloutPerson]


class AnnouncementItem(AnnouncementNow):
    audience: AnnouncementAudience | None = None
    may_delete: bool


class AnnouncementPage(BaseModel):
    announcements: list[AnnouncementItem]
    # Ask again with this for the ones before. Null at the end.
    before: int | None = None
    may_send: bool
    timezone: str


# ========== TEAMS LOCATIONS (routers/teams_locations.py) ==========
# The places a team supports or works from (TEAM-MANAGEMENT-NOTES.md 5.6).
# Values match app/teams/locations.py; who reads which field is
# app/teams/access.py (may_see_locations, may_see_location_details).

LocationType = Literal["eoc", "ema_office", "shelter", "pod", "staging", "hospital", "fire_station",
                       "warming_cooling", "repeater_site", "other"]
LocationName = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_library_text("Enter a name"))]
LOCATION_OPTIONAL_TEXT = ("address", "coordinates", "notes", "radio_position", "antenna_options", "installed_radio")
# What a site has when the grid is down, in the Montana Disaster Facility
# Survey's words (TEAM-ROSTER-DATA-POINTS.md section 5): nothing, a place to
# set up a generator, an inlet to plug one into the building, or fixed backup.
BackupPower = Literal["none", "generator_spot", "generator_inlet", "fixed"]
LocationRadioText = Annotated[str, Field(max_length=1000)]
MAX_LOCATION_DETAILS = 40


def _location_details(value):
    """The other columns of an imported list: label to value, blanks dropped."""
    if value is None:
        return None
    if len(value) > MAX_LOCATION_DETAILS:
        raise ValueError(f"At most {MAX_LOCATION_DETAILS} extra columns")
    cleaned = {}
    for label, text in value.items():
        label, text = str(label).strip(), str(text).strip()
        if len(label) > 100 or len(text) > 1000:
            raise ValueError("An extra column is too long")
        if label and text:
            cleaned[label] = text
    return cleaned or None


LocationDetails = Annotated[dict[str, str], AfterValidator(_location_details)]


class SiteRadioLine(BaseModel):
    """One thing that works by radio from a place, and its last test
    (app/teams/site_radio.py). Never what equipment is there."""
    model_config = {"extra": "forbid"}
    band: StationBand
    mode: StationMode
    function: StationFunction | None = None
    path: StationPath | None = None
    tested_on: date | None = None
    result: Literal["worked", "partial", "failed"] | None = None

    @model_validator(mode="after")
    def check(self):
        problem = site_radio.line_problem(self.model_dump())
        if problem:
            raise ValueError(problem)
        return self


def _site_radio_lines(lines):
    values = [line.model_dump() for line in lines]
    problem = site_radio.lines_problem(values)
    if problem:
        raise ValueError(problem)
    return sorted(lines, key=lambda line: site_radio.sort_key(line.model_dump()))


SiteRadioLines = Annotated[list[SiteRadioLine], AfterValidator(_site_radio_lines)]


class TeamLocationCreate(BaseModel):
    model_config = {"extra": "forbid"}
    name: LocationName
    location_type: LocationType = "other"
    address: str | None = Field(None, max_length=255)
    # "43.1, -70.7" or a grid square: text the check-in map's parser reads.
    coordinates: str | None = Field(None, max_length=100)
    notes: str | None = Field(None, max_length=4000)
    details: LocationDetails | None = None
    is_supported: bool = Field(False, strict=True)
    backup_power: BackupPower | None = None
    radio_position: LocationRadioText | None = None
    antenna_options: LocationRadioText | None = None
    installed_radio: LocationRadioText | None = None
    radio_capabilities: SiteRadioLines | None = None
    shares_station: bool | None = Field(None, strict=True)

    @model_validator(mode="after")
    def tidy(self):
        return _blank_to_none(self, LOCATION_OPTIONAL_TEXT)


class TeamLocationUpdate(TeamVersion):
    """Send only the fields to change; null clears an optional one."""
    model_config = {"extra": "forbid"}
    name: LocationName | None = None
    location_type: LocationType | None = None
    address: str | None = Field(None, max_length=255)
    coordinates: str | None = Field(None, max_length=100)
    notes: str | None = Field(None, max_length=4000)
    details: LocationDetails | None = None
    is_supported: bool | None = Field(None, strict=True)
    backup_power: BackupPower | None = None
    radio_position: LocationRadioText | None = None
    antenna_options: LocationRadioText | None = None
    installed_radio: LocationRadioText | None = None
    radio_capabilities: SiteRadioLines | None = None
    shares_station: bool | None = Field(None, strict=True)

    @model_validator(mode="after")
    def tidy(self):
        _no_nulls(self, ("name", "location_type", "is_supported"))
        return _blank_to_none(self, LOCATION_OPTIONAL_TEXT)


class TeamLocationResponse(BaseModel):
    id: int
    name: str
    location_type: str
    is_supported: bool
    archived: bool
    # What works by radio from here. Members read it too: they may be sent there.
    radio_capabilities: list[SiteRadioLine]
    shares_station: bool | None
    # Only for viewers who may see location details (access.may_see_location_details).
    address: str | None = None
    coordinates: str | None = None
    notes: str | None = None
    details: dict[str, str] | None = None
    backup_power: str | None = None
    radio_position: str | None = None
    antenna_options: str | None = None
    installed_radio: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    version: int


class TeamLocationList(BaseModel):
    locations: list[TeamLocationResponse]
    may_manage: bool
    # Whether this viewer reads every location and its details, or only the supported ones by name.
    may_see_details: bool
    # Archived locations, counted even when they are not listed. Staff only; 0 for everyone else.
    archived_count: int


class TeamLocationImport(BaseModel):
    """The rows of an agency's site list, already matched to columns by the app."""
    model_config = {"extra": "forbid"}
    items: list[TeamLocationCreate] = Field(max_length=500)


class TeamLocationImportRow(BaseModel):
    name: str
    # new, already_on_list (a location with that name exists) or repeated (named twice in the file).
    status: Literal["new", "already_on_list", "repeated"]


class TeamLocationImportPreview(BaseModel):
    rows: list[TeamLocationImportRow]
    new: int
    already_on_list: int
    repeated: int


class TeamLocationImportResult(BaseModel):
    added: int
    already_on_list: int
    repeated: int


# ========== TEAM COVERAGE (routers/teams_coverage.py, teams/coverage.py) ==========
# From the location's own end: both ways, it heard them, they heard it, or
# tried without success.
CoverageResult = Literal["two_way", "heard", "heard_by", "not_reached"]
CoverageText = Annotated[str, Field(min_length=1, max_length=100)]


class CoverageResultInput(BaseModel):
    """A result typed in. The far end is one of the team's locations or typed text."""
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    from_location_id: int = Field(gt=0, strict=True)
    to_location_id: int | None = Field(None, gt=0, strict=True)
    to_text: CoverageText | None = None
    channel: CoverageText | None = None
    result: CoverageResult
    tested_on: date = Field(ge=date(1950, 1, 1))
    source: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    radio_placement: RadioPlacement | None = None
    radio_model: CoverageText | None = None
    power: CoverageText | None = None
    note: Annotated[str, Field(min_length=1, max_length=1000)] | None = None

    @model_validator(mode="after")
    def two_ends(self):
        if (self.to_location_id is None) == (self.to_text is None):
            raise ValueError("Choose the other location or type who was at the other end.")
        if self.to_location_id == self.from_location_id:
            raise ValueError("Choose two different locations.")
        return self


class CoverageResultUpdate(CoverageResultInput):
    version: int = Field(ge=1, strict=True)


class CoverageResultResponse(BaseModel):
    id: int
    from_location_id: int
    to_location_id: int | None
    to_text: str | None
    channel: str | None
    result: CoverageResult
    tested_on: date
    source: str | None
    radio_placement: str | None
    radio_model: str | None
    power: str | None
    note: str | None
    version: int


class CoverageRadio(BaseModel):
    callsign: str | None
    radio_placement: str | None
    radio_model: str | None
    power: str | None


class CoveragePath(BaseModel):
    """One result between a location and one other end, on one channel."""
    to_kind: Literal["location", "site", "station", "outside", "repeater"]
    to_location_id: int | None
    to_name: str
    channel: str | None  # null: not recorded, or a repeater
    channel_key: str  # case-folded as in the rollup, empty for a null channel
    result: CoverageResult
    tested_on: date
    net_id: int | None
    net_name: str | None
    entry_id: int | None  # typed in by hand
    source: str | None
    radios: list[CoverageRadio]  # at the location
    note: str | None  # team staff only


class CoveragePosition(BaseModel):
    lat: float
    lon: float
    approximate: bool


class CoverageLocation(BaseModel):
    id: int
    name: str
    location_type: str
    is_supported: bool
    # hub: an EOC. The others say how this location reaches one.
    status: Literal["hub", "repeater", "two_way", "relay", "one_way", "no_path", "untested", "tested"]
    last_tested: date | None
    relays: list[str]
    paths: list[CoveragePath]
    coordinates: str | None  # team staff only
    position: CoveragePosition | None


class TeamCoverage(BaseModel):
    locations: list[CoverageLocation]
    has_hub: bool
    may_manage: bool
    may_see_details: bool


class CoverageNetSite(BaseModel):
    id: int
    name: str
    location: str | None
    site_type: str
    team_location_id: int | None
    suggested_location_id: int | None


class CoverageNet(BaseModel):
    id: int
    name: str
    date: date
    sites: list[CoverageNetSite]


class CoverageSiteMatch(BaseModel):
    model_config = {"extra": "forbid"}
    site_id: int = Field(gt=0, strict=True)
    location_id: int | None = Field(None, gt=0, strict=True)
    # Put the site on the team's list as a new location, and match it.
    add: bool = Field(False, strict=True)

    @model_validator(mode="after")
    def one_choice(self):
        if self.add and self.location_id is not None:
            raise ValueError("Choose a location or add a new one, not both.")
        return self


class CoverageMatches(BaseModel):
    model_config = {"extra": "forbid"}
    matches: list[CoverageSiteMatch] = Field(min_length=1, max_length=500)


# ========== TEAMS TRAINING (routers/teams_training.py) ==========
# The built-in catalog and starting points are app/teams/training_catalog.py;
# the team's list, own courses and records are app/teams/training.py. Who
# reads which field is app/teams/access.py (may_see_training_list,
# may_see_training_records, may_see_training_notes).

TrainingStart = Literal["ares_task_book", "cert", "nims", "blank"]
TrainingDesignation = Literal["R", "E", "O"]
TrainingKind = Literal["course", "task"]
TrainingCategory = Literal["participation", "proficiency", "leadership"]
TaskBookLevel = Literal["Basic", "Intermediate", "Advanced"]
TrainingLevelOutcome = Literal["recommended", "needs_training"]
TrainingCourseName = Annotated[str, Field(min_length=1, max_length=120), AfterValidator(_library_text("Enter a name"))]
TrainingLevel = Annotated[str, Field(min_length=1, max_length=40), AfterValidator(_library_text("Enter a level"))]


def _training_url(value):
    """A web link only (it opens in a new tab); a blank box is no link."""
    import re
    if value is None or not value.strip():
        return None
    value = value.strip()
    if not re.match(r"^https?://\S+$", value, re.IGNORECASE):
        raise ValueError("The link must start with http:// or https://")
    return value


TrainingUrl = Annotated[str, Field(max_length=500), AfterValidator(_training_url)]
RenewalMonths = Annotated[int, Field(ge=1, le=120, strict=True)]


class TeamTrainingStart(TeamVersion):
    """version: the team's training choice version (TeamTrainingList.start_version)."""
    model_config = {"extra": "forbid"}
    start: TrainingStart
    reason: DecisionReason | None = None


class TeamTrainingRequirementCreate(BaseModel):
    """course_key (a built-in course) or course_id (the team's own), exactly one."""
    model_config = {"extra": "forbid"}
    course_key: str | None = Field(None, max_length=40)
    course_id: int | None = None
    level: TrainingLevel | None = None
    required: bool = False

    @model_validator(mode="after")
    def one_course(self):
        if (self.course_key is None) == (self.course_id is None):
            raise ValueError("Choose one course")
        return self


class TeamTrainingItemRef(BaseModel):
    """One item: course_key (built-in) or course_id (the team's own), exactly one."""
    model_config = {"extra": "forbid"}
    course_key: str | None = Field(None, max_length=40)
    course_id: int | None = None

    @model_validator(mode="after")
    def one_course(self):
        if (self.course_key is None) == (self.course_id is None):
            raise ValueError("Choose one course")
        return self


class TeamTrainingRequirementUpdate(TeamVersion):
    """Send only what changes: required, the level (null for none), or the
    items accepted in this row's place (the whole list; empty or null for none)."""
    model_config = {"extra": "forbid"}
    required: bool | None = None
    level: TrainingLevel | None = None
    accepts: list[TeamTrainingItemRef] | None = Field(None, max_length=10)

    @model_validator(mode="after")
    def tidy(self):
        return _no_nulls(self, ("required",))


class TeamTrainingOrder(BaseModel):
    """Every row of the team's list, by id, in the new order."""
    ids: list[int]


def _item_shape(kind, category, renewal_months):
    """A category is a task's only; a task never expires."""
    if kind != "task" and category is not None:
        raise ValueError("Only a task has a category")
    if kind == "task" and renewal_months is not None:
        raise ValueError("A task does not expire")


class TeamTrainingCourseCreate(BaseModel):
    """A team's own item: a course (the default) or a task."""
    model_config = {"extra": "forbid"}
    kind: TrainingKind = "course"
    category: TrainingCategory | None = None
    name: TrainingCourseName
    description: str | None = Field(None, max_length=300)
    url: TrainingUrl | None = None
    renewal_months: RenewalMonths | None = None

    @model_validator(mode="after")
    def tidy(self):
        _item_shape(self.kind, self.category, self.renewal_months)
        return _blank_to_none(self, ("description",))


class TeamTrainingCourseUpdate(TeamVersion):
    """Send only the fields to change; null clears an optional one. The
    result is checked as a whole (routers/teams_training.py): a category
    only on a task, and no renewal on a task."""
    model_config = {"extra": "forbid"}
    kind: TrainingKind | None = None
    category: TrainingCategory | None = None
    name: TrainingCourseName | None = None
    description: str | None = Field(None, max_length=300)
    url: TrainingUrl | None = None
    renewal_months: RenewalMonths | None = None

    @model_validator(mode="after")
    def tidy(self):
        _no_nulls(self, ("name", "kind"))
        return _blank_to_none(self, ("description",))


class TeamTrainingCourseResponse(BaseModel):
    id: int
    kind: TrainingKind
    category: TrainingCategory | None = None
    name: str
    description: str | None = None
    url: str | None = None
    renewal_months: int | None = None
    archived: bool
    version: int


class TeamTrainingCatalogCourse(BaseModel):
    """A built-in item (key set, id null) or the team's own (id set, key
    null, title is its name, retired when archived). kind task: a Task Book
    line or the team's own task, with a category and never a code or renewal."""
    id: int | None = None
    key: str | None = None
    kind: TrainingKind = "course"
    category: TrainingCategory | None = None
    code: str | None = None
    title: str
    issuer: str | None = None
    description: str | None = None
    url: str | None = None
    programs: list[str]
    renewal_months: int | None = None
    retired: bool


class TeamTrainingStartingPointRow(BaseModel):
    course_key: str
    level: str | None = None
    source_designation: str | None = None
    required: bool


class TeamTrainingStartingPoint(BaseModel):
    key: str
    name: str
    description: str
    source: str
    program: str | None = None
    task_book_edition: str | None = None
    note: str | None = None
    rows: list[TeamTrainingStartingPointRow]


class TeamTrainingRequirementResponse(BaseModel):
    id: int
    course_key: str | None = None
    course_id: int | None = None
    level: str | None = None
    level_order: int
    sort_order: int
    source_designation: str | None = None
    required: bool
    course: TeamTrainingCatalogCourse | None = None
    # Items accepted in this row's place ("counts as"), in the order chosen.
    accepts: list["TeamTrainingRequired"] = []
    version: int


class TeamTrainingList(BaseModel):
    """GET /teams/{id}/training: the catalog, the starting points, and the
    team's own list. start null: not chosen yet."""
    start: TrainingStart | None = None
    task_book_edition: str | None = None
    # Managers only: the version a new starting point is applied against.
    start_version: int | None = None
    courses: list[TeamTrainingCatalogCourse]
    own_courses: list[TeamTrainingCourseResponse]
    starting_points: list[TeamTrainingStartingPoint]
    requirements: list[TeamTrainingRequirementResponse]
    may_manage: bool
    # Managers only: the list came from the ARES Task Book and holds no task
    # row, so the app offers "Add the Task Book's tasks".
    task_book_tasks_offered: bool = False


class TeamTrainingRecordFields(BaseModel):
    """What a record holds. completed_on left out stays unknown: nothing
    fills it in. note: staff only."""
    model_config = {"extra": "forbid"}
    completed_on: date | None = None
    certificate_number: str | None = Field(None, max_length=60)
    note: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def tidy(self):
        return _blank_to_none(self, ("certificate_number", "note"))


class TeamTrainingRecordCreate(TeamTrainingRecordFields):
    """version: the member record's version. course_key or course_id, exactly one."""
    version: int = Field(ge=1, strict=True)
    course_key: str | None = Field(None, max_length=40)
    course_id: int | None = None

    @model_validator(mode="after")
    def one_course(self):
        if (self.course_key is None) == (self.course_id is None):
            raise ValueError("Choose one course")
        return self


class TeamTrainingRecordUpdate(TeamTrainingRecordFields):
    """Send only the fields to change; null clears one. The course does not change."""
    version: int = Field(ge=1, strict=True)


class TeamTrainingCertificate(BaseModel):
    """A record's certificate file. The bytes come only from
    GET .../training/{record_id}/certificate."""
    file_name: str
    content_type: str
    size: int
    uploaded_at: datetime | None = None


class TeamTrainingCreditSource(BaseModel):
    name: str
    date: date
    taught: bool
    board_id: int | None = None


class TeamTrainingRecordResponse(BaseModel):
    session: TeamTrainingCreditSource | None = Field(default=None, exclude_if=lambda value: value is None)
    id: int
    course_key: str | None = None
    course_id: int | None = None
    completed_on: date | None = None
    certificate_number: str | None = None
    status: Literal["reported", "checked"]
    checked_at: datetime | None = None
    # Who checked it (a course) or signed it off (a task): their callsign,
    # else name. Null while reported, or when the account is gone.
    checked_by: str | None = None
    expires_on: date | None = None
    expired: bool
    due_soon: bool
    # The course's newest record: the one that counts.
    current: bool
    # Restricted: only to staff over the record (access.may_see_training_notes).
    note: str | None = None
    # Whether this viewer may change or remove it (and replace or remove its certificate).
    may_change: bool
    # Its certificate file, or null. Only whoever reads the record gets it.
    certificate: TeamTrainingCertificate | None = None
    version: int


class TeamTrainingLevelProgress(BaseModel):
    level: str | None = None
    level_order: int
    required_total: int
    required_done: int
    listed_total: int
    listed_done: int


class TeamTrainingRequired(BaseModel):
    """An item named by reference with its details: a required course at the
    team's first level the member still needs, or an item a row accepts."""
    course_key: str | None = None
    course_id: int | None = None
    course: TeamTrainingCatalogCourse | None = None


# TeamTrainingRequirementResponse.accepts names TeamTrainingRequired, defined above it.
TeamTrainingRequirementResponse.model_rebuild()
TeamTrainingList.model_rebuild()


class TeamTrainingLevelRecordFields(BaseModel):
    model_config = {"extra": "forbid"}
    signed_on: date | None = None
    outcome: TrainingLevelOutcome | None = None
    comments: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def tidy(self):
        return _blank_to_none(self, ("comments",))


class TeamTrainingLevelRecordCreate(TeamTrainingLevelRecordFields):
    """version: the member record's version. A Task Book level, the date it
    was signed and the outcome; comments optional."""
    version: int = Field(ge=1, strict=True)
    level: TaskBookLevel
    signed_on: date
    outcome: TrainingLevelOutcome


class TeamTrainingLevelRecordUpdate(TeamTrainingLevelRecordFields):
    """version: the member record's version. Send only what changes; null
    clears the comments. The level does not change."""
    version: int = Field(ge=1, strict=True)

    @model_validator(mode="after")
    def keep(self):
        return _no_nulls(self, ("signed_on", "outcome"))


class TeamTrainingLevelRecordResponse(BaseModel):
    id: int
    level: str
    signed_on: date
    # Who signed it: their callsign, else name; null when the account is gone.
    signed_by: str | None = None
    outcome: TrainingLevelOutcome
    # Staff over the record and the member themselves (access.may_see_training_levels).
    comments: str | None = None
    may_change: bool
    version: int


class TeamMemberTraining(BaseModel):
    """GET /teams/{id}/members/{mid}/training."""
    start: TrainingStart | None = None
    records: list[TeamTrainingRecordResponse]
    courses: list[TeamTrainingCatalogCourse]  # every course a record or the list names
    levels: list[TeamTrainingLevelProgress]
    missing: list[TeamTrainingRequired]
    due_soon: list[TeamTrainingRequired]
    may_add: bool
    may_check: bool
    # The highest Task Book level signed "recommended", or null.
    task_book_level: str | None = None
    level_records: list[TeamTrainingLevelRecordResponse] = []
    # Staff over the record on a list from the ARES Task Book: the app offers
    # "Sign off <level>" for each of TASK_BOOK_LEVELS.
    may_sign_levels: bool = False
    # The member record's version, which every record change takes.
    version: int


class TeamTrainingLevelRecordResult(BaseModel):
    level_record: TeamTrainingLevelRecordResponse | None = None
    task_book_level: str | None = None
    # The member record's new version.
    version: int


class TeamTrainingRecordResult(BaseModel):
    record: TeamTrainingRecordResponse | None = None
    # The member record's new version.
    version: int


# ========== EMAIL BLOCKS (app/email/blocks.py) ==========

class EmailBlockAccount(BaseModel):
    id: int
    callsign: Optional[str] = None
    name: Optional[str] = None


class EmailBlockResponse(BaseModel):
    """An address its mail server refused outright, so nothing more is sent to it."""
    id: int
    email: str
    smtp_code: int
    smtp_reply: str
    blocked_at: datetime
    skipped_count: int = 0
    last_skipped_at: Optional[datetime] = None
    account: Optional[EmailBlockAccount] = None  # admin list only

    class Config:
        from_attributes = True


class EmailBlockList(BaseModel):
    blocks: List[EmailBlockResponse]
    # Set while blocking is paused: too many addresses refused in the last
    # hour, which points at the mail server rather than the addresses.
    paused_at: Optional[datetime] = None


class EmailTestResult(BaseModel):
    delivered: bool
    message: str


# ========== TEAM EQUIPMENT MAINTENANCE ==========
MaintenanceText = Annotated[str, Field(max_length=10000)]
MaintenanceName = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
MaintenanceTrigger = Literal["after_return", "after_repair", "before_checkout"]


class MaintenanceDefinition(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    name: MaintenanceName
    procedure: MaintenanceText = ""
    acceptance: MaintenanceText = ""
    impact: Literal["advisory", "review", "blocking"] = "advisory"
    interval_count: int | None = Field(None, gt=0, le=3650)
    interval_unit: Literal["days", "weeks", "months", "years"] | None = None
    mode: Literal["fixed", "after_completion"] = "fixed"
    triggers: list[MaintenanceTrigger] = Field(default_factory=list, max_length=3)
    reminder_days: int = Field(14, ge=0, le=3650)

    @model_validator(mode="after")
    def interval_pair(self):
        if (self.interval_count is None) != (self.interval_unit is None):
            raise ValueError("Give both the interval and its unit.")
        if len(set(self.triggers)) != len(self.triggers):
            raise ValueError("Choose each trigger once.")
        return self


class MaintenanceTemplateInput(MaintenanceDefinition):
    category: Literal["radio", "antenna", "power", "kit", "computer", "cable", "other"]


class MaintenanceTaskInput(MaintenanceDefinition):
    first_due_on: date | None = None
    responsible_id: int | None = None
    backup_id: int | None = None
    library_item_id: int | None = None

    @model_validator(mode="after")
    def calendar_start(self):
        if self.interval_count and self.first_due_on is None:
            raise ValueError("Give the first due date for this interval.")
        return self


class MaintenancePlanInput(BaseModel):
    state: Literal["not_reviewed", "no_scheduled_maintenance"]
    reason: MaintenanceName | None = None
    review_on: date | None = None

    @model_validator(mode="after")
    def review(self):
        if self.state == "no_scheduled_maintenance" and not (self.reason and self.review_on):
            raise ValueError("Give the reason and review date.")
        return self


class MaintenanceWork(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    task_id: int | None = None
    version_id: int | None = None
    due_on: date | None = None
    done_on: date
    performer_id: int | None = None
    performer_name: MaintenanceName | None = None
    work: Annotated[str, Field(min_length=1, max_length=10000)]
    findings: MaintenanceText = ""
    parts: MaintenanceText = ""
    next_action: MaintenanceText = ""
    result: Literal["pass", "fail", "inconclusive"]
    past_record: bool = False
    source: MaintenanceName | None = None

    @model_validator(mode="after")
    def attribution(self):
        if (self.performer_id is None) == (self.performer_name is None):
            raise ValueError("Choose a member or enter the performer's name.")
        if self.past_record and not self.source:
            raise ValueError("Name the past record.")
        return self


class MaintenanceDeferralInput(BaseModel):
    due_on: date
    target_on: date
    reason: MaintenanceName


class MaintenanceApply(BaseModel):
    template_id: int
    first_due_on: date | None = None


class AntennaSetup(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    name: MaintenanceName
    kit_id: int | None = None
    component_ids: list[int] = Field(min_length=1)
    location_id: int | None = None
    place: MaintenanceName | None = None
    installation: MaintenanceText = ""
    notes: MaintenanceText = ""

    @model_validator(mode="after")
    def check_setup(self):
        if len(set(self.component_ids)) != len(self.component_ids):
            raise ValueError("List each component once.")
        if self.location_id is not None and self.place:
            raise ValueError("Choose a team location or enter a place.")
        return self


class SweepReading(BaseModel):
    model_config = {"extra": "forbid", "allow_inf_nan": False}
    frequency_mhz: float = Field(gt=0)
    swr: float = Field(ge=1)
    upper_limit: float | None = Field(None, ge=1)


class AntennaSweepInput(BaseModel):
    model_config = {"extra": "forbid", "allow_inf_nan": False, "str_strip_whitespace": True}
    tested_on: date
    operator_id: int | None = None
    operator_name: MaintenanceName | None = None
    purpose: Literal["baseline", "periodic", "after_repair", "changed_setup"]
    instrument: MaintenanceName
    calibration: MaintenanceText = ""
    measurement_point: MaintenanceName
    start_mhz: float = Field(gt=0)
    end_mhz: float = Field(gt=0)
    sample_spacing_khz: float | None = Field(None, gt=0)
    antenna_position_height: MaintenanceText = ""
    feed_line_arrangement: MaintenanceText = ""
    tuner_state: MaintenanceText = ""
    weather_surroundings: MaintenanceText = ""
    readings: list[SweepReading] = Field(max_length=2000)
    limit_from: MaintenanceName | None = None
    limit_library_item_id: int | None = None
    result: Literal["pass", "fail", "inconclusive"]
    summary: Annotated[str, Field(max_length=9800)] = ""
    outcome_note: MaintenanceText | None = None
    past_record: bool = False
    source: MaintenanceName | None = None
    task_id: int | None = None

    @model_validator(mode="after")
    def check_evidence(self):
        if (self.operator_id is None) == (self.operator_name is None):
            raise ValueError("Choose a member or enter the operator's name.")
        if self.past_record and not self.source:
            raise ValueError("Name the past record.")
        if self.limit_from and self.limit_library_item_id is not None:
            raise ValueError("Choose a library item or enter the limit source.")
        if self.start_mhz > self.end_mhz:
            raise ValueError("Check the frequency range.")
        if len({row.frequency_mhz for row in self.readings}) != len(self.readings):
            raise ValueError("List each frequency once.")
        if any(not self.start_mhz <= row.frequency_mhz <= self.end_mhz for row in self.readings):
            raise ValueError("Keep readings within the sweep range.")
        return self


class SweepReview(BaseModel):
    outcome_note: Annotated[str, Field(min_length=1, max_length=10000, pattern=r"\S")]


# ========== KIT OPERATING GUIDES ==========
class KitGuideLink(BaseModel):
    model_config = {"extra": "forbid"}
    item_id: int


class KitGuideDraft(BaseModel):
    model_config = {"extra": "forbid"}
    title: LibraryTitle


class KitGuideRuntime(TeamVersion):
    model_config = {"extra": "forbid", "allow_inf_nan": False, "str_strip_whitespace": True}
    hours: float | None = Field(None, ge=0)
    measured_on: date | None = None
    battery: AssetText | None = None
    transmit_share: AssetText | None = None
    power_level: AssetText | None = None
    temperature: AssetText | None = None


GuideNote = Annotated[str, Field(min_length=1, max_length=10000, pattern=r"\S")]


class KitGuideProblem(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    problem: GuideNote


class KitGuideResolution(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    resolution: GuideNote


# ========== TAG BOARD (5.19) ==========
TagChannel = Literal["self", "radio", "phone", "in_person", "paper"]
TagLabel = Annotated[str, Field(min_length=1, max_length=200)]
TravelMinutes = Annotated[int, Field(strict=True, ge=0, le=2147483647)]


class TagBoardInput(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}


# 5.19 "Logging a meeting or work session". Which ARRL Form 2 row each counts in is M4 work.
MeetingPurpose = Literal["business_meeting", "training", "exercise", "equipment_maintenance", "public_service",
                         "community_service", "emergency", "skywarn", "other"]
MeetingNotes = Annotated[str, Field(max_length=10000)]
# What an activity is. The first two are run as meetings (teams/meetings.py).
ActivityKind = Literal["meeting", "work_session", "drill", "activation"]
MEETING_KINDS = ("meeting", "work_session")


class MeetingPlace(TagBoardInput):
    location_id: int | None = None
    place_text: TagLabel | None = None

    @model_validator(mode="after")
    def one_place(self):
        if (self.location_id is None) == (self.place_text is None):
            raise ValueError("Choose a team location or type a place.")
        return self


class ActivityCourseRef(TagBoardInput):
    course_key: str | None = Field(None, max_length=40)
    course_id: int | None = Field(None, gt=0, strict=True)

    @model_validator(mode="after")
    def one_course(self):
        if (self.course_key is None) == (self.course_id is None):
            raise ValueError("Choose one course")
        return self


class ActivityTrainingInput(TagBoardInput):
    courses: list[ActivityCourseRef] = Field(default_factory=list, max_length=100)
    trainer_ids: list[Annotated[int, Field(gt=0, strict=True)]] = Field(default_factory=list, max_length=100)
    trainer_name: TagLabel | None = None
    trainer_organization: TagLabel | None = None


class ActivityTrainingCourse(ActivityCourseRef):
    name: str


class ActivityTrainingPerson(BaseModel):
    membership_id: int
    name: str | None = None
    callsign: str | None = None


class ActivityTrainingSession(ActivityTrainingInput):
    courses: list[ActivityTrainingCourse]
    trainers: list[ActivityTrainingPerson]


class ActivityCreditPerson(ActivityTrainingPerson):
    confirmed: bool
    taught: bool


class ActivityCreditOptions(BaseModel):
    courses: list[ActivityTrainingCourse]
    people: list[ActivityCreditPerson]


class ActivityCreditInput(TagBoardInput):
    courses: list[ActivityCourseRef] = Field(min_length=1, max_length=100)
    membership_ids: list[Annotated[int, Field(gt=0, strict=True)]] = Field(min_length=1, max_length=10000)


class ActivityCreditSummary(BaseModel):
    count: int
    people: list[ActivityTrainingPerson]


class ActivityTrainingChoices(BaseModel):
    courses: list[ActivityTrainingCourse]
    trainers: list[ActivityTrainingPerson]


class ActivityCreditAfterVoid(BaseModel):
    count: int
    courses: list[str]
    may_remove: bool


class MeetingFields(TagBoardInput):
    training_session: ActivityTrainingInput | None = None
    purposes: list[MeetingPurpose] = Field(default_factory=list, max_length=9)
    notes: MeetingNotes | None = None

    @field_validator("purposes")
    @classmethod
    def each_purpose_once(cls, value):
        return list(dict.fromkeys(value))


class TeamTagBoardOpen(MeetingFields):
    name: TagLabel
    # Left out: an activity of no stated kind.
    kind: ActivityKind | None = None
    # The open activities the person was shown before starting another. One
    # that is missing here refuses the start (tag_boards.open_board).
    seen_open_ids: list[Annotated[int, Field(strict=True, gt=0)]] = Field(default_factory=list, max_length=500)
    place: MeetingPlace | None = None
    authorized_by_name: TagLabel | None = None
    authorized_by_role: TagLabel | None = None
    authorized_by_agency: TagLabel | None = None
    net_id: int | None = None
    incident_label: TagLabel | None = None
    # Left out: the team's setting, or 0 for a meeting. 0 turns the timer off for this board.
    check_minutes: Annotated[int, Field(strict=True, ge=0, le=1440)] | None = None

    @property
    def is_meeting(self) -> bool:
        """Run as a meeting: a place of its own, and everyone tagged out at the end."""
        return self.kind in MEETING_KINDS

    @model_validator(mode="after")
    def meeting_fields(self):
        meeting = self.is_meeting
        if meeting and self.place is None:
            raise ValueError("Choose the meeting's place.")
        if not meeting and (self.place or self.notes or (self.purposes and self.kind is None)):
            raise ValueError("Only a meeting or work session has a place and notes.")
        return self


class TeamActivityKindChange(TagBoardInput):
    kind: ActivityKind
    # Only when a drill or activation becomes a meeting or work session.
    place: MeetingPlace | None = None


class TeamMeetingDetails(MeetingFields):
    """Replaces the purposes, and the notes when they are sent."""


# ---------- Notes and after-action report (teams/activity_records.py) ----------
ActivityRecordSection = Literal["notes", "after_action"]


class TeamActivityNotes(TagBoardInput):
    notes: MeetingNotes | None = None
    # notes_version as it was read. A newer one refuses the save.
    version: int = Field(ge=0, strict=True)


Objectives = Literal["met", "not_met", "none_set"]
ReportLine = Annotated[str, Field(max_length=200)]


class AfterActionFields(TagBoardInput):
    written_on: date | None = None
    completed_by: ReportLine | None = None
    position: ReportLine | None = None
    objectives: Objectives | None = None
    not_met_reason: MeetingNotes | None = None
    other: MeetingNotes | None = None
    went_well: MeetingNotes | None = None
    to_improve: MeetingNotes | None = None


class TeamActivityReport(AfterActionFields):
    follow_up: MeetingNotes | None = None
    version: int = Field(ge=0, strict=True)


class TeamActivityFileResponse(BaseModel):
    id: int
    section: ActivityRecordSection
    file_name: str
    size: int
    added_by: str | None
    added_at: datetime


# ---------- Planned activities (teams/planned.py) ----------
ActivityRepeat = Literal["weekly", "two_weeks", "monthly", "quarterly", "yearly"]
MONTHLY_REPEATS = ("monthly", "quarterly", "yearly")
PlanScope = Literal["one", "all"]


PlannedAnswer = Literal["going", "maybe", "no"]


class TeamPlannedFields(TagBoardInput):
    training_session: ActivityTrainingInput | None = None
    kind: ActivityKind
    name: TagLabel
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    place: MeetingPlace | None = None
    purposes: list[MeetingPurpose] = Field(default_factory=list, max_length=9)
    details: Annotated[str, Field(max_length=5000)] | None = None
    repeat: ActivityRepeat | None = None
    # "The last Thursday" when the 4th Thursday is also the last one.
    repeat_last: bool = Field(False, strict=True)
    # Email the team, up to a week ahead, to ask who's coming.
    ask_answers: bool = Field(False, strict=True)
    on_section_calendar: bool = Field(False, strict=True)

    @field_validator("purposes")
    @classmethod
    def each_purpose_once(cls, value):
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def check_plan(self):
        if self.kind in MEETING_KINDS and self.place is None:
            raise ValueError("Choose the meeting's place.")
        if self.starts_at >= self.ends_at:
            raise ValueError("The end must be later than the start.")
        if self.ends_at - self.starts_at > timedelta(days=14):
            raise ValueError("An activity can be planned for up to 14 days.")
        if self.repeat_last and self.repeat not in MONTHLY_REPEATS:
            raise ValueError("Only a monthly, quarterly or yearly activity can be on the last one of the month.")
        return self


class TeamPlannedChange(TeamPlannedFields):
    version: int = Field(ge=1, strict=True)
    # all: this date and every later one.
    scope: PlanScope = "one"


class TeamPlannedCancel(TagBoardInput):
    version: int = Field(ge=1, strict=True)
    scope: PlanScope = "one"


class TeamPlannedVersion(TagBoardInput):
    version: int = Field(ge=1, strict=True)


class TeamPlannedAnswerInput(TagBoardInput):
    answer: PlannedAnswer | None  # null takes it back


class TeamPlannedStart(TagBoardInput):
    # As TeamTagBoardOpen.
    seen_open_ids: list[Annotated[int, Field(strict=True, gt=0)]] = Field(default_factory=list, max_length=500)


class TeamPlannedAnswerCounts(BaseModel):
    going: int
    maybe: int
    no: int


class TeamPlannedMyAnswer(BaseModel):
    answer: PlannedAnswer
    # False when the time has changed since.
    current: bool


class TeamPlannedPerson(BaseModel):
    membership_id: int
    name: str | None
    callsign: str | None
    answer: PlannedAnswer
    current: bool


class TeamPlannedResponse(BaseModel):
    training_session: ActivityTrainingSession | None = None
    id: int
    version: int
    kind: ActivityKind
    name: str
    starts_at: datetime
    ends_at: datetime
    timezone: str
    place: str | None
    location_id: int | None
    place_text: str | None
    purposes: list[str]
    details: str | None
    repeat: ActivityRepeat | None
    # The day the repeat is counted from, and whether it is the last one of its month.
    repeat_from: date
    repeat_last: bool
    cancelled: bool
    # Its end has passed and it was never started.
    past: bool
    planned_by: str | None
    board_id: int | None
    ask_answers: bool
    on_section_calendar: bool
    # Counted for the time it is planned for now.
    answers: TeamPlannedAnswerCounts
    my_answer: TeamPlannedMyAnswer | None
    actions: dict[str, bool]


class TeamPlannedList(BaseModel):
    planned: list[TeamPlannedResponse]
    actions: dict[str, bool]


class TeamPlannedNext(BaseModel):
    id: int
    starts_at: datetime


class TeamPlannedLast(BaseModel):
    id: int
    name: str
    kind: ActivityKind | None
    date: date


class TeamPlannedDetail(TeamPlannedResponse):
    # The open activity this address is for: its own, or another date's of the same series.
    open_board_id: int | None
    # For a date that is over: the series' next one.
    next: TeamPlannedNext | None
    # The last activity of this name, or of this kind, to read up on.
    last: TeamPlannedLast | None
    people: list[TeamPlannedPerson]
    # Teammates with no answer for this time.
    unanswered: int


class AttendanceTimes(TagBoardInput):
    """A person's own times. Left out: the meeting's."""
    in_at: AwareDatetime | None = None
    out_at: AwareDatetime | None = None
    travel_minutes: TravelMinutes | None = None


class MeetingAttendee(AttendanceTimes):
    membership_id: int


class MeetingGuest(AttendanceTimes):
    name: str = Field(min_length=1, max_length=100)
    agency: TagLabel | None = None
    title: TagLabel | None = None
    phone: str | None = Field(None, max_length=40)
    email: EmailStr | None = Field(None, max_length=255)


MAX_MEETING_ATTENDEES = 500


class TeamMeetingAttendees(TagBoardInput):
    channel: Literal["paper", "in_person"]
    attendees: list[MeetingAttendee] = Field(default_factory=list, max_length=MAX_MEETING_ATTENDEES)
    guests: list[MeetingGuest] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def each_person_once(self):
        ids = [person.membership_id for person in self.attendees]
        if len(ids) != len(set(ids)):
            raise ValueError("List each person once.")
        return self


class PastActivityFields(MeetingFields):
    kind: ActivityKind = "meeting"
    name: TagLabel
    # A drill or activation may have had several, so it can be left out.
    place: MeetingPlace | None = None
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class TeamMeetingLog(TeamMeetingAttendees, PastActivityFields):
    # The planned activity this was, when nobody started it here.
    planned_id: int | None = None

    @model_validator(mode="after")
    def meeting_has_place(self):
        if self.kind in MEETING_KINDS and self.place is None:
            raise ValueError("Choose the meeting's place.")
        return self


class TeamTagClaimRequest(TagBoardInput):
    in_at: AwareDatetime
    out_at: AwareDatetime
    travel_minutes: TravelMinutes | None = None
    note: str | None = Field(None, max_length=2000)


class TeamTagVersion(TagBoardInput):
    version: int = Field(ge=1, strict=True)


class TeamTagEveryoneOut(TagBoardInput):
    # Left out: now.
    at: AwareDatetime | None = None


class TeamTagBoardClose(TagBoardInput):
    acknowledged_membership_ids: list[Annotated[int, Field(strict=True, gt=0)]] = Field(default_factory=list)


class TeamTagBoardHandover(TagBoardInput):
    membership_id: int
    briefing: str = Field(min_length=1, max_length=2000)
    effective_at: AwareDatetime | None = None


class TeamTagGuest(TagBoardInput):
    name: str = Field(min_length=1, max_length=100)
    agency: TagLabel | None = None
    title: TagLabel | None = None
    phone: str | None = Field(None, max_length=40)
    email: EmailStr | None = Field(None, max_length=255)
    unit_id: int | None = None
    # The answer to "is this the member of that name?" was no.
    not_on_roster: bool = Field(False, strict=True)


class TeamTagPlace(TagBoardInput):
    location_id: int | None = None
    place_text: TagLabel | None = None
    mobile: bool = Field(False, strict=True)

    @model_validator(mode="after")
    def one_place(self):
        if sum((self.location_id is not None, self.place_text is not None, self.mobile)) != 1:
            raise ValueError("Choose a team location, type a place or choose Mobile.")
        return self


class TeamTagFields(TagBoardInput):
    channel: TagChannel
    note: str | None = Field(None, max_length=2000)
    place: TeamTagPlace | None = None
    task_label: TagLabel | None = None
    expected_out_at: AwareDatetime | None = None
    # For someone en route: with En route, or a later correction.
    expected_in_at: AwareDatetime | None = None
    travel_minutes: TravelMinutes | None = None


class TeamMemberTagChange(TeamTagFields):
    membership_id: int
    kind: Literal["en_route", "in", "moved", "out"]
    at: AwareDatetime | None = None
    # Only a new visit omits the id and version. Never apply a stale
    # departure to a later visit by the same person.
    member_tag_id: int | None = None
    version: int | None = Field(None, ge=1, strict=True)
    # A yes to "tag out there and tag in here?": the reference that question
    # came with (tag_boards._leave_elsewhere).
    moving_from: str | None = Field(None, min_length=1, max_length=64)

    @model_validator(mode="after")
    def check_transition(self):
        if self.moving_from is not None and self.member_tag_id is not None:
            raise ValueError("Only a new tag can move someone from another activity.")
        if (self.member_tag_id is None) != (self.version is None):
            raise ValueError("Send the tag ID and version together.")
        if self.kind in ("out", "moved") and self.member_tag_id is None:
            raise ValueError("Choose the tag to change.")
        # A new visit to a meeting may leave the place out (tag_boards.change_tag).
        if self.kind == "moved" and self.place is None:
            raise ValueError("Choose a place.")
        if self.kind == "out" and self.model_fields_set & {"place", "task_label", "expected_out_at"}:
            raise ValueError("Only travel minutes and a note can be added at tag out.")
        # Refused even as null, so an arrival never erases what was expected.
        if self.kind != "en_route" and "expected_in_at" in self.model_fields_set:
            raise ValueError("Expected arrival is only for En route.")
        return self


class TeamMemberTagEdit(TeamTagFields):
    version: int = Field(ge=1, strict=True)
    en_route_at: AwareDatetime | None = None
    in_at: AwareDatetime | None = None
    out_at: AwareDatetime | None = None


class TeamMemberTagVoid(TagBoardInput):
    remove_training_credit: bool | None = None
    version: int = Field(ge=1, strict=True)
    reason: str = Field(min_length=1, max_length=2000)
    channel: TagChannel


class TeamMemberTagHeard(TagBoardInput):
    channel: Literal["self", "radio", "phone", "in_person"]
    # A relayed report can be older than the moment it is recorded.
    at: AwareDatetime | None = None
    note: str | None = Field(None, max_length=2000)

    @model_validator(mode="after")
    def self_answers_now(self):
        if self.channel == "self" and self.model_fields_set & {"at", "note"}:
            raise ValueError("Your own answer is recorded at the current time.")
        return self


class TeamTagPerson(BaseModel):
    membership_id: int
    name: str | None
    callsign: str | None


class TeamTagEventResponse(BaseModel):
    id: int
    kind: str
    at: datetime
    recorded_at: datetime
    recorded_by_id: int | None
    # The person's label, or the sign-in tablet's name when recorded_at_device.
    recorded_by: str | None
    recorded_at_device: bool
    # "board": written by the board itself, not a contact with the person.
    # "tablet": made at a sign-in tablet. Neither can be sent by a person.
    channel: TagChannel | Literal["board", "tablet"]
    note: str | None
    travel_minutes: int | None
    from_keeper_id: int | None
    to_keeper_id: int | None


class TeamMemberTagResponse(TeamTagPerson):
    id: int
    board_id: int
    ordinal: int
    version: int
    state: Literal["en_route", "in", "out"]
    place: str | None
    location_id: int | None
    place_text: str | None
    mobile: bool
    task_label: str | None
    en_route_at: datetime | None
    in_at: datetime | None
    out_at: datetime | None
    expected_out_at: datetime | None
    expected_in_at: datetime | None
    # Still en route past expected_in_at. overdue is true as well.
    past_arrival: bool
    travel_minutes: int | None
    presence_minutes: int | None
    # Past the expected departure. not_heard is the check interval's own overdue.
    overdue: bool
    last_heard_at: datetime | None
    # A tag channel, or net_check_in, net_recheck or net_chat.
    last_heard_source: str | None
    not_heard: bool
    # Has not answered the open roll call.
    unanswered: bool
    voided_at: datetime | None
    open_at_close: bool
    # The person's own "I was there", not confirmed.
    pending: bool
    events: list[TeamTagEventResponse]
    held_equipment: list[str]
    equipment_note: str | None
    actions: dict[str, bool]


class TeamTagAfterVoid(BaseModel):
    """What striking a visit does to where the person is (tag_boards.void_tag)."""
    # How they are shown again at the activity they were moved from, or null.
    # "elsewhere" when the viewer may not see that activity.
    state: Literal["en_route", "in", "elsewhere"] | None
    # That activity, for a viewer who may see it.
    activity: str | None
    # The visit began as a move and can't be undone, so no activity has them.
    nowhere: bool
    training_credit: ActivityCreditAfterVoid | None = Field(default=None, exclude_if=lambda value: value is None)


class TeamMemberTagVoided(TeamMemberTagResponse):
    after_void: TeamTagAfterVoid


class TeamTagClaim(BaseModel):
    """The viewer's own "I was there" on this board."""
    status: Literal["waiting", "declined"]
    in_at: datetime
    out_at: datetime
    travel_minutes: int | None


class TeamTagBoardHeader(BaseModel):
    training_session: ActivityTrainingSession | None = None
    training_credit: ActivityCreditSummary | None = None
    id: int
    team_id: int
    name: str
    opened_by_id: int | None
    opened_by: str | None
    keeper_id: int | None
    # Null on an open one with nobody running it: see tag_boards.keepers_present.
    keeper: str | None
    opened_at: datetime
    date: date
    timezone: str
    closed_at: datetime | None
    in_count: int
    my_membership_id: int
    actions: dict[str, bool]
    # Null on one started before there were kinds.
    kind: ActivityKind | None
    is_meeting: bool
    # With several meetings open, for someone who may choose which one the
    # sign-in tablets show: this one, another one, or nobody has chosen.
    tablets: Literal["here", "elsewhere", "choose"] | None = None
    # Typed in afterward.
    logged: bool
    my_claim: TeamTagClaim | None = None
    # Omitted entirely on the limited header.
    attended_count: int | None = None
    # Entries waiting, for someone who may confirm all of them.
    pending_count: int | None = None
    purposes: list[str] | None = None
    place: str | None = None
    # Whether there is something to read. The text and files come with one
    # activity, not with the list.
    has_notes: bool = False
    has_report: bool = False
    notes: str | None = None
    notes_version: int | None = None
    written_on: date | None = None
    completed_by: str | None = None
    position: str | None = None
    objectives: Objectives | None = None
    not_met_reason: str | None = None
    other: str | None = None
    went_well: str | None = None
    to_improve: str | None = None
    follow_up: str | None = None
    report_version: int | None = None
    files: list[TeamActivityFileResponse] | None = None
    # What was written when it was planned.
    agenda: str | None = None
    en_route_count: int | None = None
    overdue_count: int | None = None
    check_minutes: int | None = None
    roll_call_started_at: datetime | None = None
    unanswered_count: int | None = None
    closed_with_open_tags: bool | None = None
    closed_by_id: int | None = None
    authorized_by_name: str | None = None
    authorized_by_agency: str | None = None
    authorized_by_role: str | None = None
    net_id: int | None = None
    incident_label: str | None = None


# ========== SIGN-IN TABLETS (app/teams/tag_devices.py) ==========

class TeamTagDeviceName(TagBoardInput):
    name: str = Field(min_length=1, max_length=80)


class TeamTagDeviceCodeResponse(BaseModel):
    """Shown once. Only the code's hash is kept."""
    code: str
    url: str
    image: str
    expires_at: datetime


class TeamTagDeviceResponse(BaseModel):
    id: int
    name: str
    paired_by: str | None
    paired_at: datetime
    last_used_at: datetime | None
    # Not used for 90 days, so it no longer works.
    unused: bool


class TeamTagDeviceMeeting(BaseModel):
    id: int
    name: str
    keeper: str | None
    opened_at: datetime
    # The one the tablets show now (tag_boards.meeting_on_tablets).
    shown: bool


class TeamTagDeviceList(BaseModel):
    devices: list[TeamTagDeviceResponse]
    # The open meetings and work sessions.
    meetings: list[TeamTagDeviceMeeting]
    # False while the team keeps its directory from members: a tablet then
    # shows the meeting and its QR code and searches nobody.
    search: bool


# What a tablet itself sends and reads. Anyone in the room can read these, so
# a field added here is public (TeamTagBoardHeader is never reused).

class TabletPair(TagBoardInput):
    code: str = Field(min_length=1, max_length=40)


class TabletKey(BaseModel):
    key: str


class TabletMeeting(BaseModel):
    name: str
    place: str | None
    code_image: str
    search: bool


class TabletState(BaseModel):
    team: str
    device: str
    meeting: TabletMeeting | None
    # Several are open and nobody has said which one this is for.
    choose: bool


class TabletSearch(TagBoardInput):
    text: str = Field(max_length=100)


class TabletPerson(BaseModel):
    # Good for this tap at this tablet only (tag_devices._reference).
    person: str
    name: str | None
    callsign: str | None
    action: Literal["in", "out"]


class TabletPeople(BaseModel):
    people: list[TabletPerson]
    more: bool
    # Only when nobody matched: whom to ask.
    keeper_callsign: str | None


class TabletTag(TagBoardInput):
    person: str = Field(min_length=1, max_length=64)


class TabletTagged(BaseModel):
    name: str | None
    callsign: str | None
    action: Literal["in", "out"]


# ========== TEAM HOURS (app/teams/hours.py) ==========

class TeamHoursFigures(BaseModel):
    """minutes = board_minutes + net_minutes + reported_minutes. The rest is never part of it."""
    minutes: int
    board_minutes: int
    net_minutes: int
    reported_minutes: int
    overlap_here_minutes: int
    overlap_elsewhere_minutes: int
    travel_minutes: int


class TeamHoursTotals(TeamHoursFigures):
    people: int


class TeamHoursTeamTotals(TeamHoursTotals):
    activities: int


class TeamHoursRow(TeamHoursFigures):
    membership_id: int
    name: str | None
    callsign: str | None


class TeamHoursPerson(TeamHoursRow):
    activities: int


class TeamHoursIssue(BaseModel):
    """Somebody whose time is not in the hours, or is and awaits confirming, and why."""
    membership_id: int
    name: str | None
    callsign: str | None
    source: Literal["board", "net", "reported"]
    reason: str
    message: str


class TimeEntryInput(BaseModel):
    """Time a member put in on their own: a start and an end by the team's clock, or a total."""
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    what: str = Field(min_length=1, max_length=200)
    purpose: MeetingPurpose
    day: date = Field(ge=date(2000, 1, 1), le=date(2200, 1, 1))
    start: time | None = None
    end: time | None = None  # at or before start means the next day
    minutes: int | None = Field(None, ge=1, le=1440, strict=True)
    travel_minutes: int = Field(0, ge=0, le=1440, strict=True)

    @model_validator(mode="after")
    def one_way(self):
        if (self.start is None) != (self.end is None) or (self.start is None) == (self.minutes is None):
            raise ValueError("Enter a start and an end, or a total.")
        if any(at is not None and at.tzinfo is not None for at in (self.start, self.end)):
            raise ValueError("Use the team's local time.")
        if self.start is not None and self.start == self.end:
            raise ValueError("The start and the end are the same.")
        return self


class TimeEntryUpdate(TimeEntryInput):
    version: int


class TeamHoursEntry(BaseModel):
    """One time entry. start and end are in the team's time zone."""
    id: int
    membership_id: int
    what: str
    purpose: MeetingPurpose
    day: date
    start: time | None
    end: time | None
    minutes: int
    travel_minutes: int
    version: int
    may_change: bool


class TeamHoursActivity(BaseModel):
    key: str
    name: str
    net_id: int | None
    board_ids: list[int]
    started_at: datetime
    date: date
    open: bool
    people: list[TeamHoursRow]
    missing: list[TeamHoursIssue]
    unconfirmed: list[TeamHoursIssue] = Field(default_factory=list)  # counted, awaiting a check-out time
    unresolved: list[TeamHoursIssue]
    not_counted: list[TeamHoursIssue]
    entries: list[TeamHoursEntry]  # when it is time members reported, not a net or board
    # Sent only with the whole team's result.
    totals: TeamHoursTotals | None = None
    externals: list[TeamHoursRow] | None = None


class TeamHoursResponse(BaseModel):
    period: str
    first_day: date
    last_day: date
    timezone: str
    as_of: datetime
    whole_team: bool
    team_name: str
    # export_csv: GET .../hours.csv (access.may_see_team_hours).
    actions: dict[str, bool]
    totals: TeamHoursTeamTotals
    people: list[TeamHoursPerson]
    activities: list[TeamHoursActivity]
    external_totals: TeamHoursTotals | None = None
    externals: list[TeamHoursPerson] | None = None


# ---------- The monthly report, ARRL Form 2 (app/teams/monthly_report.py) ----------
TeamReportValueKey = Literal[
    "members", "net_sessions", "nts_sessions", "net_participants",
    "count_8", "hours_8", "count_9", "hours_9", "count_10", "hours_10", "count_11", "hours_11",
    "count_12", "hours_12", "count_13", "hours_13", "count_14", "hours_14", "count_15", "hours_15"]
TeamReportRow = Literal["net", "8", "9", "10", "11", "12", "13", "14", "15", "off"]
TeamReportTypedNumber = Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)]


class TeamReportPlacement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    row: TeamReportRow
    reason: str | None = Field(None, max_length=200)


class TeamMonthlyReportEdit(BaseModel):
    """Only the keys sent change. null goes back to what ECTLogger works out."""
    model_config = ConfigDict(extra="forbid")
    values: dict[TeamReportValueKey, TeamReportTypedNumber | None] = Field(default_factory=dict)
    texts: dict[Literal["activity_details", "comments"],
                Annotated[str, Field(max_length=8000)] | None] = Field(default_factory=dict)
    header: dict[Literal["section", "jurisdiction", "ec_name"],
                 Annotated[str, Field(max_length=200)] | None] = Field(default_factory=dict)
    placements: dict[str, TeamReportPlacement | None] = Field(default_factory=dict, max_length=500)


class TeamMonthlyReportSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # What the page showed, so nothing unseen is submitted.
    fingerprint: str = Field(max_length=64)
    confirmed_attention: int = 0


class TeamReportText(BaseModel):
    """value is typed when somebody typed one, otherwise drafted."""
    drafted: str
    typed: str | None
    value: str


class TeamReportValue(BaseModel):
    """computed is None for an item ECTLogger can't count. minutes is set for
    person-hours: the exact figure behind computed."""
    computed: int | float | None
    typed: int | float | None
    value: int | float | None
    minutes: int | None


class TeamReportPerson(BaseModel):
    membership_id: int
    name: str | None
    callsign: str | None


class TeamReportMember(TeamReportPerson):
    stage: str


class TeamReportUnknownMember(TeamReportPerson):
    reason: str
    message: str


class TeamReportAttendee(TeamReportPerson):
    minutes: int


class TeamReportActivity(BaseModel):
    key: str
    name: str
    date: date
    started_at: datetime
    open: bool
    net_id: int | None
    board_ids: list[int]
    row: TeamReportRow
    # Counted in items 5 and 7, alone or beside its row.
    net_session: bool
    default_row: TeamReportRow
    why: str
    moved: bool
    reason: str | None
    minutes: int
    people: list[TeamReportAttendee]
    guests: list[TeamReportAttendee]
    stations: list[str]
    missing: list[TeamHoursIssue]
    unconfirmed: list[TeamHoursIssue] = Field(default_factory=list)  # counted, awaiting a check-out time
    unresolved: list[TeamHoursIssue]


class TeamReportSubmitted(BaseModel):
    at: datetime
    by: str | None


class TeamReportChange(BaseModel):
    key: str
    item: str
    label: str
    was: int | float | None
    now: int | float | None


class TeamMonthlyReportResponse(BaseModel):
    month: str
    # Items 8 to 15: number to name.
    categories: dict[str, str]
    first_day: date
    last_day: date
    timezone: str
    team_name: str
    as_of: datetime
    over: bool
    mapping_version: str
    header: dict[str, TeamReportText]
    values: dict[str, TeamReportValue]
    texts: dict[str, TeamReportText]
    activities: list[TeamReportActivity]
    members: list[TeamReportMember]
    unknown_members: list[TeamReportUnknownMember]
    attention_count: int
    submitted: TeamReportSubmitted | None
    changed: list[TeamReportChange]
    # The section team that reads the month once it is submitted, or null.
    section_reads: str | None = None
    fingerprint: str
    # edit, submit, reopen, export_csv (access.may_*_monthly_report and the month's state).
    actions: dict[str, bool]


# ---------- Maine's annual CERT report (app/teams/cert_report.py) ----------

class CertReportSummary(BaseModel):
    members: int
    exercises: int
    deployments: int
    training_events: int
    nets: int
    person_hours: float
    courses: int


class CertReportActivity(BaseModel):
    key: str
    date: date
    name: str
    type: str
    people: int
    person_hours: float
    details: str  # what was recorded about an exercise, or ""


class CertReportCompleted(BaseModel):
    membership_id: int
    name: str
    callsign: str
    course: str
    completed_on: date
    checked: bool


class CertReportScheduled(BaseModel):
    id: int
    date: date
    name: str
    place: str
    courses: str
    repeats: str


class CertReportMember(BaseModel):
    """No date of birth (not kept) and no address: only the download has those columns."""
    membership_id: int
    name: str
    callsign: str
    status: str
    certifications: str
    unit: str
    duties: str


class TeamCertReport(BaseModel):
    team_name: str
    timezone: str
    ending: date
    first_day: date
    last_day: date
    next_first_day: date
    next_last_day: date
    summary: CertReportSummary
    unrecorded: int  # entries Hours can't count yet, so in no figure here
    activities: list[CertReportActivity]
    completed: list[CertReportCompleted]
    scheduled: list[CertReportScheduled]
    roster: list[CertReportMember]


# ---------- A section's monthly report, ARRL Form 4 (teams/section_report.py) ----------

class SectionReportEdit(BaseModel):
    """Only the keys sent change. null on a text goes back to the drafted one."""
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0, strict=True)
    positions: int | None = Field(None, ge=0, le=1000, strict=True)
    dec_callsigns: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    activity_details: str | None = Field(None, max_length=60_000)
    comments: str | None = Field(None, max_length=60_000)


class SectionCountyReportEntry(BaseModel):
    """county_id, or team_id for a linked team that isn't on the section's list.
    A figure left out or null is one the county didn't give, not zero."""
    model_config = ConfigDict(extra="forbid")
    county_id: int | None = None
    team_id: int | None = None
    version: int = Field(ge=0, strict=True)
    values: dict[TeamReportValueKey, TeamReportTypedNumber | None]
    reporter: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    activity_details: Annotated[str, StringConstraints(strip_whitespace=True, max_length=8000)] = ""
    comments: Annotated[str, StringConstraints(strip_whitespace=True, max_length=8000)] = ""


class SectionReportSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fingerprint: str = Field(max_length=64)
    # How many counties the page said are not in the figures.
    confirmed_missing: int = 0


class SectionReportCounty(BaseModel):
    """status: reported (its team submitted), entered (the section typed it in),
    waiting (the team hasn't submitted), not_shared, no_report (no team here), vacant."""
    county_id: int | None
    team_id: int | None
    name: str
    status: Literal["reported", "entered", "waiting", "not_shared", "no_report", "vacant"]
    at: datetime | None
    values: dict[TeamReportValueKey, int | float | None]
    reporter: str
    activity_details: str
    comments: str
    entry_version: int


class SectionReportTotal(BaseModel):
    """value: the sum of the figures given, or null when no county gave one."""
    value: int | float | None
    not_stated: list[str]


class SectionReportChange(BaseModel):
    name: str
    what: Literal["added", "changed", "removed"]


class SectionReportResponse(BaseModel):
    month: str
    categories: dict[str, str]
    timezone: str
    section_name: str
    over: bool
    counties: list[SectionReportCounty]
    totals: dict[TeamReportValueKey, SectionReportTotal]
    # Counties not in the figures: awaited, and those with no EC to report.
    missing: list[str]
    vacant: list[str]
    positions: int | None
    positions_carried: bool
    dec_callsigns: str
    reporters: int
    reporter_callsigns: list[str]
    no_callsign: list[str]
    texts: dict[Literal["activity_details", "comments"], TeamReportText]
    version: int
    fingerprint: str
    submitted: TeamReportSubmitted | None
    changed: list[SectionReportChange]
    actions: dict[str, bool]


class TeamTagBoardList(BaseModel):
    boards: list[TeamTagBoardHeader]
    # What a new board starts with (tag_board.check_minutes).
    check_minutes: int
    actions: dict[str, bool]


class TeamTagBoardCode(BaseModel):
    url: str
    image: str


class TeamMeetingLast(BaseModel):
    """What the newest board of the same name can lend a new one."""
    date: date
    ids: list[int]
    location_id: int | None
    place_text: str | None
    purposes: list[str]


class TeamMeetingOptions(BaseModel):
    name: str
    timezone: str
    # Empty for someone who only starts a meeting and types nobody in.
    people: list[TeamTagPerson]
    last: TeamMeetingLast | None


class TeamTagBoardResponse(TeamTagBoardHeader):
    # Who asked for the team. Null when nobody has recorded it.
    request: ServiceRequestResponse | None = None
    tags: list[TeamMemberTagResponse]
    handovers: list[TeamTagEventResponse]
    tag_choices: list[TeamTagPerson]
    keeper_choices: list[TeamTagPerson]
    guest_unit_ids: list[int]


# ========== TAG BOARD EXPORTS AND SIGN-IN SHEET (5.19) ==========
RosterHeading = Annotated[str, Field(max_length=80)]


class TeamRosterTemplateLabels(TagBoardInput):
    """Headings that differ from the plain ones. A blank keeps the plain one."""
    occasion: RosterHeading | None = None
    date: RosterHeading | None = None
    start: RosterHeading | None = None
    end: RosterHeading | None = None
    name: RosterHeading | None = None
    title: RosterHeading | None = None
    agency: RosterHeading | None = None
    phone: RosterHeading | None = None
    email: RosterHeading | None = None
    travel: RosterHeading | None = None
    time_in: RosterHeading | None = None
    time_out: RosterHeading | None = None


class TeamRosterTemplateWrite(BaseModel):
    # Not TagBoardInput: the agency's footer is kept exactly as given.
    model_config = {"extra": "forbid"}
    title: str = Field(min_length=1, max_length=200)
    agency_id: int | None = None
    labels: TeamRosterTemplateLabels = Field(default_factory=TeamRosterTemplateLabels)
    footer_text: str | None = Field(None, max_length=5000)
    source: str | None = Field(None, max_length=500)
    revision_date: date | None = None
    published: bool = False

    @field_validator("title", "source", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("footer_text")
    @classmethod
    def blank_footer(cls, value):
        return value if value and value.strip() else None


class TeamRosterTemplateUpdate(TeamRosterTemplateWrite):
    version: int = Field(ge=1)


class TeamRosterTemplateResponse(BaseModel):
    id: int
    version: int
    title: str
    agency_id: int | None
    agency: str | None
    labels: dict[str, str]
    footer_text: str | None
    source: str | None
    revision_date: date | None
    published: bool
    is_default: bool


class TeamRosterTemplateList(BaseModel):
    templates: list[TeamRosterTemplateResponse]
    actions: dict[str, bool]


class TeamTagSheetOptions(BaseModel):
    people: list[TeamTagPerson]
    # Everyone tagged on the newest other board with the same name.
    last_ids: list[int]
    last_date: date | None
    templates: list[TeamRosterTemplateResponse]
    default_template_id: int | None


class TeamTagSheetRequest(TagBoardInput):
    board_id: int | None = None
    blank: bool = False
    # The occasion, date and people of a blank sheet.
    name: TagLabel | None = None
    on: date | None = None
    membership_ids: list[Annotated[int, Field(strict=True, gt=0)]] = Field(default_factory=list, max_length=1000)
    # Left out: the team's chosen layout. Null: plain headings.
    template_id: int | None = None

    @model_validator(mode="after")
    def complete(self):
        if self.board_id is None and not (self.blank and self.name):
            raise ValueError("A sheet with no activity is blank and needs a name.")
        if not self.blank and (self.name or self.on or self.membership_ids):
            raise ValueError("A filled sheet takes its name, date and people from the activity.")
        return self


class TeamTagSheetLayout(BaseModel):
    title: str
    agency: str | None
    labels: dict[str, str]
    footer_text: str | None
    source: str | None
    revision_date: date | None


class TeamTagSheetRow(BaseModel):
    membership_id: int
    name: str | None
    callsign: str | None
    title: str | None
    agency: str | None
    phone: str | None
    email: str | None
    travel_minutes: int | None
    time_in: datetime | None
    time_out: datetime | None


class TeamTagSheet(BaseModel):
    occasion: str
    date: date | None
    start: datetime | None
    end: datetime | None
    timezone: str
    team_name: str
    blank: bool
    layout: TeamTagSheetLayout
    rows: list[TeamTagSheetRow]


# ========== COUNTY INFORMATION SHEETS (app/teams/county_sheets.py) ==========

CountyText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
CountyLine = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


def _web_address(value: str) -> str:
    """Empty, or an http(s) address: these are shown as links."""
    if value and not re.match(r"https?://[^\s/]+", value, re.I):
        raise ValueError("Enter a web address that starts with https://")
    return value


CountyLink = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500), AfterValidator(_web_address)]


class CountySheetFields(BaseModel):
    """What no other record holds. Empty means not stated."""
    website: CountyLink = ""
    meetings: CountyText = ""
    meeting_link: CountyLink = ""
    other_nets: CountyText = ""
    repeaters: CountyText = ""
    events: CountyText = ""


class SectionEocRadio(BaseModel):
    """What a section wrote down about an EOC it can work with (app/teams/site_radio.py)."""
    model_config = {"extra": "forbid"}
    lines: SiteRadioLines = Field(default_factory=list)
    backup_power: BackupPower | None = None
    shares_station: bool | None = Field(None, strict=True)


class CountyEoc(SectionEocRadio):
    name: str


class CapabilityEocLine(BaseModel):
    band: StationBand
    mode: StationMode
    function: StationFunction | None
    path: StationPath | None
    tested_on: date | None
    result: Literal["worked", "partial", "failed"] | None
    status: Literal["reported", "tested", "not_sure"]


class CapabilityEoc(BaseModel):
    name: str
    backup_power: BackupPower | None
    status: Literal["reported", "tested", "not_sure", "not_stated", "none_reported"]
    lines: list[CapabilityEocLine]


class CountyCapabilityCell(BaseModel):
    members: CapabilityCounts | None
    eocs: list[CapabilityEoc] | None


class CountyCapabilities(BaseModel):
    name: str
    county_id: int | None
    team_id: int | None
    member_status: Literal["shared", "not_shared", "no_team"]
    active_members: int | None
    cells: list[CountyCapabilityCell]


class SectionCapabilities(BaseModel):
    section_name: str
    made_on: date
    headings: list[CapabilityHeading]
    counties: list[CountyCapabilities]


class SectionCountyFields(CountySheetFields):
    """A section's own notes for a county with no team here."""
    eoc_radio: SectionEocRadio = Field(default_factory=SectionEocRadio)
    ec: CountyLine = ""
    alternate: CountyLine = ""
    contact: CountyLine = ""
    agencies: CountyText = ""
    post_offices: PostOffices = Field(default_factory=list)
    stations: TeamOwnStations = Field(default_factory=list)


class CountySheetUpdate(BaseModel):
    """version is 0 for a sheet nobody has saved yet."""
    version: int = Field(ge=0, strict=True)
    fields: CountySheetFields | None = None
    confirm: bool = False


class CountySheetNet(BaseModel):
    id: int
    name: str
    when: str
    frequencies: list[str]


class CountySheetBase(BaseModel):
    team_id: int
    team_name: str
    leaders: list[TeamSectionPerson] | None  # null: the team doesn't share its leadership
    agencies: list[str]
    nets: list[CountySheetNet]
    eocs: list[CountyEoc] | None  # null: the team doesn't share what its EOC can work
    fields: CountySheetFields
    team_callsign: str | None
    stations: list[TeamOwnStation]
    post_offices: list[PostOffice]
    confirmed_at: datetime | None
    missing: list[str]
    version: int


class CountySheet(CountySheetBase):
    may_edit: bool
    shared: bool


class SectionCountyCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    team_id: int | None = None
    vacant: bool = False
    fields: SectionCountyFields | None = None  # null leaves what the section wrote down


class SectionCountyUpdate(SectionCountyCreate):
    version: int = Field(ge=1, strict=True)


class SectionCountyRow(BaseModel):
    """source: team (its sheet), section (what the section wrote) or
    not_shared. id is null for a linked team not on the section's list."""
    id: int | None
    version: int | None
    name: str
    vacant: bool
    team_id: int | None
    team_name: str | None
    source: Literal["team", "section", "not_shared"]
    section_fields: SectionCountyFields | None
    sheet: CountySheetBase | None
    confirmed_at: datetime | None
    missing: list[str]
    # Monthly figures the section typed in, which removing the county deletes.
    typed_months: int = 0


class SectionDirectory(BaseModel):
    counties: list[SectionCountyRow]
    may_edit: bool


# ========== TEAM BINDER (app/teams/binder.py) ==========

BinderSection = Literal["roster", "radio_plans", "library", "agencies", "locations", "equipment", "forms", "my_pages", "for_leaders"]
BinderPaperSize = Literal["letter", "a4"]
BINDER_OWN_PARTS = frozenset({"my_stations", "my_training", "antenna_systems", "training_status"})
BinderKind = Literal["own", "team"]


class TeamBinderUpdate(BaseModel):
    """version is 0 for a binder nobody has saved yet."""
    version: int = Field(ge=0, strict=True)
    sections: list[BinderSection] = Field(min_length=1, max_length=9)
    left_out: list[Annotated[str, StringConstraints(pattern=r"^(library|radio_plan):[1-9][0-9]{0,17}$")]] = Field(max_length=1000)


class TeamBinderPdfFallback(BaseModel):
    key: Annotated[str, StringConstraints(pattern=r"^library:[1-9][0-9]{0,17}$")]
    digest: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{1,32}$")]
    reason: Literal["unavailable", "encrypted", "damaged", "filled_in", "page_limit", "size_limit"]


class TeamBinderPart(BaseModel):
    """One part of a printed binder: a page of the library, a plan, a list."""
    key: Annotated[str, StringConstraints(pattern=r"^[a-z_]+(:[1-9][0-9]{0,17})?$", max_length=40)]
    title: Annotated[str, StringConstraints(min_length=1, max_length=250)]
    digest: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{1,32}$")]
    pdf_fallbacks: list[TeamBinderPdfFallback] = Field(default_factory=list, max_length=1000)


class TeamBinderCopyInput(BaseModel):
    kind: BinderKind
    parts: list[TeamBinderPart] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def handout_parts(self):
        if self.kind == "team" and any(part.key.split(":")[0] in BINDER_OWN_PARTS for part in self.parts):
            raise ValueError("Personal and leader pages belong in your own copy.")
        return self


class TeamBinderCopyResponse(TeamBinderCopyInput):
    made_at: datetime


class TeamBinderResponse(BaseModel):
    """sections is null until someone saves a choice. leader: this viewer reads
    more than a teammate, so they choose whose copy to print."""
    version: int
    sections: list[BinderSection] | None
    left_out: list[str]
    updated_at: datetime | None
    updated_by: str | None
    may_change: bool
    may_print: bool
    leader: bool
    copies: list[TeamBinderCopyResponse]
    paper_size: BinderPaperSize
    own_member_id: int | None
    may_read_own_stations: bool
    may_read_own_training: bool
    may_read_antenna_systems: bool
    may_read_training_status: bool


# ========== TEXT MESSAGES (services/texting.py, teams/texting.py) ==========

class OwnTexting(BaseModel):
    """The viewer's own sign-up for one team's texts. offered: they may sign up
    now. can_confirm: the site can send the code. confirmed is about the number,
    which is one for the whole account. other_teams: whose texts stop if the
    number changes."""
    offered: bool
    can_confirm: bool
    notice_version: str | None
    notice_text: str | None
    agreed_at: datetime | None
    number: str | None
    suggested_number: str | None
    confirmed: bool
    code_sent: bool
    # The phone replied STOP before, so no code reaches it until it texts START to this number.
    text_start_to: str | None
    texts_from: str | None
    other_teams: list[str]


class AgreeToTexts(BaseModel):
    """Sent only when the person ticks the box. There is no "agree: false"."""
    model_config = ConfigDict(extra="forbid")
    agree: Literal[True]
    number: str = Field(..., max_length=40)
    notice_version: str = Field(..., max_length=20)


class ConfirmTextCode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(..., pattern=r"^\d{6}$")


class TextingPublic(BaseModel):
    """For the public pages about texts. Everything is null while texting is off."""
    open: bool
    operator_name: str | None = None
    support_email: str | None = None
    from_number: str | None = None
    notice_text: str | None = None
    code_sample: str | None = None
    welcome_sample: str | None = None
    deployment_sample: str | None = None


class TextingTeam(BaseModel):
    id: int
    name: str
    enabled: bool
    signed_up: int  # with a confirmed number
    limit: int  # deployment texts a month
    sent_this_month: int


class TextingAdmin(BaseModel):
    """Admin > Texting. Never the secret or the token, only whether each is
    saved and readable. outgoing_off: EMAIL_ENABLED is off, so nothing is sent."""
    mode: Literal["off", "signup", "on"]
    account_sid: str | None
    api_key_sid: str | None
    has_api_key_secret: bool
    has_auth_token: bool
    from_number: str | None
    operator_name: str | None
    support_email: str | None
    monthly_limit: int
    missing: list[str]
    outgoing_off: bool
    sent_this_month: int
    reply_url: str  # where Twilio has to send replies
    teams: list[TextingTeam]


class TextingSettingsUpdate(BaseModel):
    """A field left out keeps its value; so does a blank secret or token."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    mode: Literal["off", "signup", "on"] | None = None
    account_sid: str | None = Field(None, pattern=r"^(AC[0-9a-fA-F]{32})?$")
    api_key_sid: str | None = Field(None, pattern=r"^(SK[0-9a-fA-F]{32})?$")
    api_key_secret: str | None = Field(None, max_length=200)
    auth_token: str | None = Field(None, max_length=200)
    from_number: str | None = Field(None, max_length=40)
    operator_name: str | None = Field(None, max_length=120)
    support_email: str | None = Field(None, max_length=255, pattern=r"^([^@\s]+@[^@\s]+\.[^@\s]+)?$")
    monthly_limit: int | None = Field(None, ge=0, le=100_000)


class TextingTeamUpdate(BaseModel):
    """A field left out keeps its value."""
    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    limit: int | None = Field(None, ge=0, le=100_000)


class TextingCheck(BaseModel):
    problems: list[str]


# ========== SUPPORT PAGE (routers/support.py) ==========

SupportCurrency = Literal["USD", "CAD", "GBP", "EUR", "AUD"]


class SupportCostFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, from_attributes=True)
    name: str = Field(min_length=1, max_length=80)
    note: str | None = Field(None, max_length=200)
    amount_cents: Cents
    per: Literal["month", "year"]


class SupportMonth(BaseModel):
    """What came in during one month, as a total."""
    model_config = ConfigDict(from_attributes=True)
    month: str  # "2026-12"
    amount_cents: int


class SupportPublic(BaseModel):
    """For anyone. Nothing but "open: false" where the site takes no donations."""
    open: bool
    kofi_name: str | None = None
    message: str | None = None
    currency: SupportCurrency | None = None
    costs: list[SupportCostFields] | None = None
    donations: list[SupportMonth] | None = None  # the last twelve entered, newest first


class SupportAdmin(BaseModel):
    """Admin > Support. message is null until the first save."""
    kofi_name: str | None
    message: str | None
    currency: SupportCurrency
    costs: list[SupportCostFields]
    donations: list[SupportMonth]


class SupportUpdate(BaseModel):
    """The whole form: the costs replace the saved ones, in this order."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kofi_name: str = Field(max_length=200)  # a page name or its address; "" closes the page
    message: str = Field(max_length=1000)
    currency: SupportCurrency
    costs: list[SupportCostFields] = Field(max_length=50)


class SupportMonthUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount_cents: Cents


# ========== SECTION NET CHECK-INS (services/section_participation.py) ==========

class SectionNetChoice(BaseModel):
    county_id: int | None
    name: str


class SectionNetAnswer(BaseModel):
    represents: str | None = None
    represents_county_id: int | None = None
    represents_as: RepresentsAs | None = None
    represents_remote: bool | None = None


class SectionNetChoices(BaseModel):
    """For the check-in form on a section's net. last: what the station said before."""
    section: str
    counties: list[SectionNetChoice]
    last: SectionNetAnswer | None = None


class ParticipationLine(BaseModel):
    name: str
    county_id: int | None
    listed: bool
    check_ins: int
    nets: int
    rechecks: int
    remote: int
    kinds: dict[str, int]
    stations: list[str]


class ParticipationNet(BaseModel):
    id: int
    name: str
    started_at: datetime
    check_ins: int


class Participation(BaseModel):
    check_ins: int
    stations: int
    rechecks: int
    counties_heard: int
    counties: int
    lines: list[ParticipationLine]
    nets: list[ParticipationNet]


class SectionNetCheckIns(Participation):
    section_name: str
    timezone: str
    first: date
    last: date
    # Every net in the range, whether or not it is one of those counted.
    available: list[ParticipationNet]


class CountyCheckIn(BaseModel):
    callsign: str
    kind: str | None
    remote: bool | None


class CountyNet(BaseModel):
    id: int
    name: str
    started_at: datetime
    check_ins: list[CountyCheckIn]


class CountyNetCheckIns(BaseModel):
    """A county team's own part in its section's nets."""
    section_name: str | None
    timezone: str
    first: date
    last: date
    nets: list[CountyNet]


# ========== INCIDENTS (teams/incidents.py) ==========

IncidentKind = Literal["real", "drill", "exercise", "event"]
IncidentName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
RemindMinutes = Literal[5, 10, 15, 30, 60]


class IncidentFields(BaseModel):
    model_config = {"extra": "forbid"}
    name: IncidentName
    kind: IncidentKind
    agency: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
    agency_reference: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None


class IncidentUpdate(IncidentFields):
    version: int = Field(ge=1, strict=True)
    closed: bool = False


class IncidentPeriodFields(BaseModel):
    model_config = {"extra": "forbid"}
    id: int | None = Field(default=None, gt=0)
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class IncidentPeriods(BaseModel):
    model_config = {"extra": "forbid"}
    version: int = Field(ge=1, strict=True)
    periods: list[IncidentPeriodFields] = Field(max_length=60)


class IncidentLink(BaseModel):
    """Attach one of the team's own records, or take it off."""
    model_config = {"extra": "forbid"}
    kind: Literal["net", "activity", "deployment"]
    id: int = Field(gt=0)
    attached: bool


class IncidentNetsCreate(BaseModel):
    """One net from the schedule at each time."""
    model_config = {"extra": "forbid"}
    template_id: int = Field(gt=0)
    starts: list[AwareDatetime] = Field(min_length=1, max_length=48)


class IncidentReminderFields(BaseModel):
    """Whom the team reminds before each net. No minutes: nobody."""
    model_config = {"extra": "forbid"}
    version: int = Field(ge=0, strict=True)
    minutes: RemindMinutes | None
    groups: list[MemberGroup] = Field(default_factory=list, max_length=5)
    unit_ids: CalloutIds = Field(default_factory=list)


class IncidentOwnReminder(BaseModel):
    """minutes null: whatever the team chose. 0: none."""
    model_config = {"extra": "forbid"}
    minutes: Literal[0, 5, 10, 15, 30, 60] | None


class StatusQuestion(BaseModel):
    """No choices: the answer is typed."""
    model_config = {"extra": "forbid"}
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    choices: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]] = Field(
        default_factory=list, max_length=8)


class StatusQuestions(BaseModel):
    questions: list[StatusQuestion]
    version: int
    timezone: str


class StatusQuestionsUpdate(BaseModel):
    """No questions: go back to the ones the app starts with."""
    model_config = {"extra": "forbid"}
    questions: list[StatusQuestion] = Field(max_length=20)
    version: int = Field(ge=0, strict=True)


class StatusAnswer(BaseModel):
    model_config = {"extra": "forbid"}
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    answer: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class StatusReportCreate(BaseModel):
    model_config = {"extra": "forbid"}
    period_id: int | None = Field(default=None, gt=0)
    county_id: int = Field(gt=0)
    answers: list[StatusAnswer] = Field(min_length=1, max_length=20)
    reported_by: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    reported_at: AwareDatetime | None = None


class IncidentSummary(BaseModel):
    id: int
    name: str
    kind: str
    opened_at: datetime
    closed_at: datetime | None
    team: TeamIdentity
    nets: int


class IncidentList(BaseModel):
    incidents: list[IncidentSummary]
    timezone: str
    may_open: bool


class IncidentPeriodResponse(BaseModel):
    id: int
    starts_at: datetime
    ends_at: datetime


class IncidentNet(BaseModel):
    id: int
    name: str
    status: str
    starts_at: datetime | None
    team: TeamIdentity
    period_id: int | None
    check_ins: int


class IncidentRecord(BaseModel):
    kind: str
    id: int
    name: str
    closed: bool
    starts_at: datetime | None = None


class StatusReport(BaseModel):
    id: int
    answers: list[StatusAnswer]
    reported_by: str | None
    reported_at: datetime
    entered_by: str | None


class StatusCounty(BaseModel):
    county_id: int
    name: str
    # The newest first. None: not heard.
    reports: list[StatusReport]


class StatusBoard(BaseModel):
    period_id: int | None
    counties: list[StatusCounty]


class IncidentReminders(BaseModel):
    version: int
    minutes: int | None
    groups: list[str]
    unit_ids: list[int]
    # How many people that reaches by email.
    people: int | None = None


class IncidentActions(BaseModel):
    manage: bool
    attach: bool
    report_status: bool


class IncidentReportFields(AfterActionFields):
    group_name: str = Field(min_length=1, max_length=200)
    version: int = Field(ge=0, strict=True)


class ReceivedReportFields(IncidentReportFields):
    county_id: int | None = Field(default=None, gt=0)
    version: int = Field(default=0, ge=0, strict=True)


class IncidentReportBlank(AfterActionFields):
    group_name: str
    starts_from: TeamIdentity | None = None
    # Show both activity texts in full even when the writer needs to shorten them.
    other: str | None = None


class IncidentReportFile(BaseModel):
    id: int
    added_by: str | None
    added_at: datetime
    file_name: str
    content_type: str
    size: int


class IncidentReport(IncidentReportFields):
    id: int
    team_id: int
    on_behalf: bool
    county_id: int | None
    created_at: datetime
    updated_at: datetime
    updated_by: str | None
    sent_at: datetime | None
    files: list[IncidentReportFile]


class AfterActionIncident(BaseModel):
    id: int
    name: str
    kind: str
    team: TeamIdentity
    timezone: str
    closed_at: datetime | None


class WaitingCounty(BaseModel):
    county_id: int
    name: str


class AfterActionActions(BaseModel):
    write: bool
    send: bool
    enter: bool


class IncidentAfterActionPage(BaseModel):
    incident: AfterActionIncident
    own: IncidentReport | None
    blank: IncidentReportBlank | None
    received: list[IncidentReport]
    waiting: list[WaitingCounty]
    counties: list[TeamIdentity]
    actions: AfterActionActions


class AfterActionSummary(BaseModel):
    own: Literal["none", "draft", "sent", "written"]
    received: int | None
    waiting: int | None


class IncidentDetail(IncidentFields):
    model_config = {"extra": "ignore"}
    id: int
    team: TeamIdentity
    timezone: str
    opened_at: datetime
    opened_by: str | None
    closed_at: datetime | None
    version: int
    periods: list[IncidentPeriodResponse]
    nets: list[IncidentNet]
    records: list[IncidentRecord]
    teams: list[TeamIdentity]
    # A section's incident only.
    participation: Participation | None = None
    own_check_ins: list[CountyNet] | None = None
    status: list[StatusBoard] | None = None
    questions: list[StatusQuestion] | None = None
    own_county_id: int | None = None
    # The team's choice, for those who make it; the viewer's own, for everyone.
    reminders: IncidentReminders | None = None
    team_minutes: int | None = None
    own_minutes: int | None = None
    actions: IncidentActions
    after_action: AfterActionSummary


class IncidentSchedule(BaseModel):
    id: int
    name: str


class IncidentOptions(BaseModel):
    """What the team may attach, and the schedules it may make nets from."""
    records: list[IncidentRecord]
    schedules: list[IncidentSchedule]
    units: list[TeamIdentity]
    county_leaders: CountyLeaders | None = None


class NetDue(BaseModel):
    net_id: int
    name: str
    incident: str
    starts_at: datetime


# ========== END INCIDENTS ==========
