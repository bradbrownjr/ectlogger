"""
Pure schedule computation functions for NCS rotation.

These are free of FastAPI and database dependencies — they take model
objects as arguments and return computed schedules.  Extracted here so
they can be unit-tested without a running database.
"""
import json
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from dateutil.relativedelta import relativedelta
from dateutil.rrule import DAILY, WEEKLY, rrule
from sqlalchemy.orm import selectinload

from app.models import NCSPreviousRotationMember, NCSRotationMember, NCSScheduleOverride, NetTemplate
from app.schemas import NCSScheduleEntry
from app.services.demo_nets import is_manual_start
from app.services.skip_dates import SkipSet, wait_since_local


def ncs_schedule_load_options() -> tuple:
    """Eager loads for a NetTemplate query whose result is passed to
    compute_anchored_ncs_schedule / compute_ncs_schedule.

    Those functions read every rotation member's .user, every override's
    .replacement_user, and the template's .fifth_week_user. Under AsyncSession a
    relationship that was not eager-loaded raises MissingGreenlet when touched -
    unless the related User happens to already sit in the session's identity map,
    in which case it silently works. That is what hid this from 2026-06 until
    2026-10-04: the 1h reminder path loaded the on-duty NCS to email them, so the
    same call succeeded there, while the 24h auto-create and auto-lobby jobs (fresh
    sessions) failed every tick, the net only appearing at the 1h fallback and its
    lobby never auto-opening. Every caller uses this tuple instead of its own list.
    """
    return (
        selectinload(NetTemplate.rotation_members).selectinload(NCSRotationMember.user),
        selectinload(NetTemplate.schedule_overrides).selectinload(NCSScheduleOverride.replacement_user),
        selectinload(NetTemplate.fifth_week_user),
    )

def _template_local_tz(template: NetTemplate):
    """Resolve the template's scheduling timezone, defaulting to America/New_York."""
    import zoneinfo
    config = json.loads(template.schedule_config) if isinstance(template.schedule_config, str) else (template.schedule_config or {})
    tz_name = config.get('timezone', 'America/New_York')
    try:
        return zoneinfo.ZoneInfo(tz_name)
    except Exception:
        return zoneinfo.ZoneInfo('America/New_York')


def template_local_to_utc(template: NetTemplate, local_dt: datetime) -> datetime:
    """Convert a naive datetime expressed in the template's scheduling timezone to naive UTC.

    calculate_schedule_dates() returns naive datetimes whose wall-clock value is the
    net's *local* start time (from schedule_config 'time'/'timezone'). Callers that
    compare against datetime.utcnow() (e.g. the reminder service) must convert first,
    or reminders fire hours early. Returns a naive UTC datetime to match utcnow().
    """
    local_tz = _template_local_tz(template)
    return local_dt.replace(tzinfo=local_tz).astimezone(timezone.utc).replace(tzinfo=None)


def template_utc_to_local(template: NetTemplate, utc_dt: datetime) -> datetime:
    """Convert a UTC datetime to a naive datetime in the template's scheduling timezone.

    Inverse of template_local_to_utc(). Used to match a stored (UTC) net start time
    back to the local-naive dates produced by calculate_schedule_dates().
    """
    if utc_dt.tzinfo is None:
        utc_dt = utc_dt.replace(tzinfo=timezone.utc)
    return utc_dt.astimezone(_template_local_tz(template)).replace(tzinfo=None)


def calculate_schedule_dates(template: NetTemplate, start_date: datetime, months_ahead: int = 6) -> List[datetime]:
    """Calculate all scheduled net dates based on template schedule config"""
    if is_manual_start(template.schedule_type):
        return []
    
    config = json.loads(template.schedule_config) if template.schedule_config else {}
    end_date = start_date + relativedelta(months=months_ahead)
    
    # Parse time from config
    time_str = config.get('time', '19:00')
    try:
        hour, minute = map(int, time_str.split(':'))
    except:
        hour, minute = 19, 0
    
    dates = []
    
    if template.schedule_type == 'daily':
        rule = rrule(DAILY, dtstart=start_date, until=end_date)
        dates = [dt.replace(hour=hour, minute=minute, second=0, microsecond=0) for dt in rule]
        
    elif template.schedule_type == 'weekly':
        day_of_week = config.get('day_of_week', 0)  # 0 = Sunday
        # Convert to Python weekday (0 = Monday)
        python_weekday = (day_of_week - 1) % 7 if day_of_week > 0 else 6
        rule = rrule(WEEKLY, byweekday=python_weekday, dtstart=start_date, until=end_date)
        dates = [dt.replace(hour=hour, minute=minute, second=0, microsecond=0) for dt in rule]
        
    elif template.schedule_type == 'monthly':
        day_of_week = config.get('day_of_week', 0)
        weeks_of_month = config.get('week_of_month', [1])  # e.g., [1, 3] for 1st and 3rd
        python_weekday = (day_of_week - 1) % 7 if day_of_week > 0 else 6
        
        # Generate dates for each week of each month
        current = start_date.replace(day=1)
        while current <= end_date:
            # Find all occurrences of the weekday in this month
            month_start = current.replace(day=1)
            month_end = (month_start + relativedelta(months=1)) - timedelta(days=1)
            
            day = month_start
            week_occurrences = []
            while day <= month_end:
                if day.weekday() == python_weekday:
                    week_occurrences.append(day)
                day += timedelta(days=1)
            
            # Select the specified weeks
            for week_num in weeks_of_month:
                if week_num == 5:  # Last occurrence
                    if week_occurrences:
                        dates.append(week_occurrences[-1].replace(hour=hour, minute=minute, second=0, microsecond=0))
                elif 1 <= week_num <= len(week_occurrences):
                    dates.append(week_occurrences[week_num - 1].replace(hour=hour, minute=minute, second=0, microsecond=0))
            
            current += relativedelta(months=1)
    
    # Filter to only dates >= start_date and sort
    dates = sorted([d for d in dates if d >= start_date])
    return dates


def is_fifth_occurrence(dt: datetime) -> bool:
    """True if dt is the 5th occurrence of its weekday in its month."""
    return (dt.day - 1) // 7 == 4


def stamp_rotation_anchor(template: NetTemplate) -> None:
    """Re-anchor the NCS rotation to right now, for the caller to commit.

    The rotation stores no "whose turn is next" pointer. Each date's assignment is
    derived by counting how many occurrences have elapsed since an anchor date and
    taking that count modulo the active-member list (see get_rotation_anchor_date
    below, which reads what this writes). Both halves of that calculation --
    the divisor and the position-to-operator mapping -- change the instant the roster
    is edited, so an anchor left back at the template's creation date puts the
    computed order permanently out of phase with the order the manager just arranged.
    It never self-corrects, which previously forced managers to fix each occurrence
    by hand with a swap, indefinitely.

    Stamping the anchor at the moment of the edit is what makes the edit take effect:
    the first occurrence after this point belongs to whoever is now at position 1,
    and the cycle carries on normally from there.

    Call this from every route that changes which members are in the rotation or what
    order they sit in, after begin_rotation_edit. Naive UTC to match the rest of the
    codebase's timestamps. An order waiting for its start date keeps that date.
    """
    if template.rotation_start_date is None:
        template.rotation_anchor_date = datetime.utcnow()


# ========== ROTATION START DATE ==========
# A manager can pick the date a new order begins; dates before it run on the
# order before this one. That order is saved by the first edit after it last
# ran a net, so it doesn't matter whether the date is picked before the edits
# or after them.

def rotation_start_local(template: NetTemplate) -> Optional[datetime]:
    """Local midnight of the date the current order begins, if one was picked."""
    start = getattr(template, 'rotation_start_date', None)
    return datetime(start.year, start.month, start.day) if start else None


def _local_now(template: NetTemplate) -> datetime:
    return template_utc_to_local(template, datetime.utcnow())


def _save_previous_rotation(template: NetTemplate, members: List[NCSRotationMember]) -> None:
    template.previous_rotation_members = [
        NCSPreviousRotationMember(user_id=m.user_id, callsign=m.callsign, position=i)
        for i, m in enumerate(sorted((m for m in members if m.is_active), key=lambda m: m.position), start=1)
    ]
    template.previous_rotation_anchor = template.rotation_anchor_date
    template.previous_rotation_saved_at = datetime.utcnow()


def begin_rotation_edit(template: NetTemplate, members: List[NCSRotationMember]) -> None:
    """Call before changing the rotation, with its members as they stand.

    Saves the order if it has already run a net (its first date has passed).
    An order still being put together is not worth keeping: the one before it
    is, and that is already saved. A start date that has passed is cleared,
    so this edit takes effect from the next net as usual.
    """
    first = get_rotation_anchor_date(template)
    if first is None or first <= _local_now(template):
        _save_previous_rotation(template, members)
        template.rotation_start_date = None


def set_rotation_start(template: NetTemplate, members: List[NCSRotationMember], start: Optional[date]) -> None:
    """Begin the current order on a local date, or (None) at the next net."""
    begin_rotation_edit(template, members)
    if start is not None:
        if template.previous_rotation_saved_at is None:
            # Edited before orders were saved: what is on the schedule now is
            # the best record of what came before.
            _save_previous_rotation(template, members)
        template.rotation_start_date = start
        template.rotation_anchor_date = template_local_to_utc(
            template, datetime(start.year, start.month, start.day))
        return
    if template.rotation_start_date is None:
        return
    template.rotation_start_date = None
    current = [(m.user_id, m.callsign) for m in sorted(members, key=lambda m: m.position) if m.is_active]
    if current == [(m.user_id, m.callsign) for m in template.previous_rotation_members]:
        # Nothing was changed after all, so carry on where the order was
        # instead of starting it over at #1.
        template.rotation_anchor_date = template.previous_rotation_anchor
    else:
        template.rotation_anchor_date = datetime.utcnow()


def get_rotation_anchor_date(template: NetTemplate) -> Optional[datetime]:
    """First occurrence the current order counts from; see _first_occurrence."""
    # getattr keeps this safe against a model instance predating the column
    # (e.g. a database that has not run migration 061 yet).
    return _first_occurrence(template, getattr(template, 'rotation_anchor_date', None))


def _first_occurrence(template: NetTemplate, roster_anchor: Optional[datetime]) -> Optional[datetime]:
    """Return the first scheduled occurrence the rotation counts from.

    The rotation's first active member serves this anchor date, and every later
    assignment is derived from how many occurrences have elapsed since it. Anchoring
    to a fixed calendar point (instead of "the next upcoming net") is what makes the
    rotation advance week-over-week: without it, compute_ncs_schedule always pins
    position 1 to whatever the next date happens to be, so the same operator is
    perpetually "Next NCS".

    Two possible anchor sources, in priority order:

    1. ``roster_anchor``, the template's rotation_anchor_date (or
       previous_rotation_anchor for the order before it) — stamped by the roster-editing routes in
       ``ncs_rotation.py`` whenever the membership or order of the rotation changes.
       Because the divisor and the position-to-operator mapping both change on such
       an edit, a creation-date anchor would leave the computed order permanently
       out of phase with the order the manager just arranged, with no self-correction.
       Re-anchoring at the moment of the edit is what makes the arrangement take
       effect: the first occurrence *after* the edit belongs to position 1.
    2. ``template.created_at`` — the original behavior, used whenever no anchor has
       been stamped (every template whose roster has not been touched since the
       anchor column shipped), so those schedules keep computing exactly as before.

    Note the difference in how the two are floored. A creation timestamp is taken
    back to local midnight, so a template created *after* that evening's net still
    counts that same-day occurrence as its first. A roster-edit timestamp is used
    as-is, because an edit made after tonight's net has already run must not claim
    that net — the next *upcoming* occurrence is the one that belongs to position 1.

    Returns a naive *local* datetime (matching calculate_schedule_dates), or None for
    ad-hoc schedules or templates with no usable anchor timestamp.
    """
    if is_manual_start(template.schedule_type):
        return None

    source = roster_anchor or template.created_at
    if not source:
        return None

    if source.tzinfo is None:
        source = source.replace(tzinfo=timezone.utc)
    source_local = source.astimezone(_template_local_tz(template)).replace(tzinfo=None)

    if roster_anchor is None:
        # Creation anchor: floor to local midnight so the same-day occurrence counts.
        source_local = source_local.replace(hour=0, minute=0, second=0, microsecond=0)

    # Look ahead far enough to catch at least one occurrence for any cadence
    # (monthly nets may only meet once a month).
    dates = calculate_schedule_dates(template, source_local, months_ahead=4)
    return dates[0] if dates else None


def compute_anchored_ncs_schedule(
    template: NetTemplate,
    target_dates: List[datetime],
    rotation_members: List[NCSRotationMember],
    overrides: List[NCSScheduleOverride],
    skips: Optional[SkipSet] = None,
) -> List[NCSScheduleEntry]:
    """Compute NCS for target_dates with the rotation anchored to the schedule's
    first occurrence, so the position advances with the calendar instead of resetting
    to position 1 for every upcoming net.

    Builds the full occurrence list from the anchor up to the latest requested date,
    runs the (unchanged) per-position rotation logic over it so fifth-week pauses and
    override progression stay correct, then returns only the requested dates.

    `skips` is the schedule's skip dates (services/skip_dates.py::load_skip_set).
    Pass it from every caller that has a database session: without it a skip
    rule or cancelled net shows as an ordinary date, and a schedule whose
    rotation waits on skipped dates computes the wrong operator.

    Dates before the template's rotation_start_date run on its previous
    rotation, whatever rotation_members says.
    """
    start = rotation_start_local(template)
    if start is not None and rotation_members:
        before = [d for d in target_dates if d < start]
        if before:
            return _compute_from_anchor(
                template, before, template.previous_rotation_members,
                _first_occurrence(template, template.previous_rotation_anchor), overrides, skips,
            ) + _compute_from_anchor(
                template, [d for d in target_dates if d >= start], rotation_members,
                get_rotation_anchor_date(template), overrides, skips,
            )
    return _compute_from_anchor(
        template, target_dates, rotation_members, get_rotation_anchor_date(template), overrides, skips)


def _compute_from_anchor(
    template: NetTemplate,
    target_dates: List[datetime],
    rotation_members: List[NCSRotationMember],
    anchor: Optional[datetime],
    overrides: List[NCSScheduleOverride],
    skips: Optional[SkipSet],
) -> List[NCSScheduleEntry]:
    """compute_anchored_ncs_schedule for one order, counted from its anchor."""
    if not target_dates or not rotation_members:
        return compute_ncs_schedule(template, target_dates, rotation_members, overrides, skips)

    window_end = max(target_dates)
    # No anchor (ad-hoc / no created_at) or the request precedes the anchor: fall back
    # to the legacy per-list-position behavior rather than guessing.
    if anchor is None or window_end < anchor:
        return compute_ncs_schedule(template, target_dates, rotation_members, overrides, skips)

    # Generate every occurrence from the anchor through the latest requested date so
    # the rotation index reflects the true elapsed-occurrence count.
    months_span = (window_end.year - anchor.year) * 12 + (window_end.month - anchor.month) + 2
    full_dates = [
        d for d in calculate_schedule_dates(template, anchor, months_ahead=months_span)
        if d <= window_end
    ]
    full_schedule = compute_ncs_schedule(template, full_dates, rotation_members, overrides, skips)

    wanted = {d.date() for d in target_dates}
    return [entry for entry in full_schedule if entry.date.date() in wanted]


def compute_ncs_schedule(
    template: NetTemplate,
    dates: List[datetime],
    rotation_members: List[NCSRotationMember],
    overrides: List[NCSScheduleOverride],
    skips: Optional[SkipSet] = None,
) -> List[NCSScheduleEntry]:
    """Compute who is NCS for each date, applying overrides and skip dates.

    A skipped date (a skip rule or a cancelled net, from `skips`) or a rotation
    cancel (an override with no replacement) has no operator. What it does to
    everyone after it is the schedule's rotation_skip_mode:

    - 'sit_out' (default): the rotation moves on as if the date were held, so
      the operator on duty misses it and everyone else keeps their dates. This
      is how a rotation cancel has always worked.
    - 'wait': the rotation does not move, so everyone after moves to the next
      date, like a 5th-week slot. Only for skipped dates on or after
      rotation_skip_mode_since: dates before it already happened as sit-out,
      and recounting them would move every later operator the moment a
      manager switched.

    A swap with shifts_rotation set also holds the rotation: the replacement
    is an extra turn, so the operator they replaced takes the next date and
    everyone after moves down one. Any other swap changes its own date only.
    """
    if not rotation_members or not dates:
        return []
    
    # Get active members in order
    active_members = sorted(
        [m for m in rotation_members if m.is_active],
        key=lambda m: m.position
    )
    
    if not active_members:
        return []
    
    # Build override lookup by date (normalized to date only)
    override_lookup = {}
    for override in overrides:
        date_key = override.scheduled_date.date()
        override_lookup[date_key] = override
    
    schedule = []
    member_count = len(active_members)
    normal_index = 0
    fifth_week_user = template.fifth_week_user
    # The 5th-week operator is an account, or a callsign with no account yet
    # (fifth_week_callsign), which has no is_active to check.
    fifth_week_callsign = getattr(template, 'fifth_week_callsign', None)
    use_fifth_week_override = template.schedule_type == 'weekly' and (
        (
            template.fifth_week_user_id is not None
            and fifth_week_user is not None
            and fifth_week_user.is_active
        )
        or bool(fifth_week_callsign)
    )
    
    holds_since = wait_since_local(template)

    for date in dates:
        date_key = date.date()
        is_fifth_week_slot = is_fifth_occurrence(date) and use_fifth_week_override
        # On a 'wait' schedule, a skipped date from rotation_skip_mode_since on
        # holds the rotation where it is.
        holds_rotation = holds_since is not None and date >= holds_since

        # Check for override
        override = override_lookup.get(date_key)
        # A swap that moves everyone down. The rotation's own operator was
        # never on duty for this date, even if the date is skipped later.
        swap_shifts = override is not None and bool(override.shifts_rotation)
        skip_label = skips.skip_label(date, template_local_to_utc(template, date)) if skips else None

        if skip_label is not None:
            # A skip rule or a cancelled net: no net, so nobody on duty. An
            # override on the same date stays listed so it can be removed.
            entry = NCSScheduleEntry(
                date=date,
                user_id=None,
                user_name=None,
                user_callsign=None,
                is_override=False,
                is_fifth_week=False,
                is_cancelled=True,
                is_skipped=True,
                skip_label=skip_label,
                override_id=override.id if override else None,
            )
            if not is_fifth_week_slot and not holds_rotation and not swap_shifts:
                normal_index += 1
        elif override:
            replacement_callsign = getattr(override, 'replacement_callsign', None)
            if override.replacement_user_id is None and not replacement_callsign:
                # Net is cancelled
                entry = NCSScheduleEntry(
                    date=date,
                    user_id=None,
                    user_name=None,
                    user_callsign=None,
                    is_override=True,
                    is_fifth_week=False,
                    is_cancelled=True,
                    override_reason=override.reason,
                    override_id=override.id
                )
            else:
                # Swap to different user
                entry = NCSScheduleEntry(
                    date=date,
                    user_id=override.replacement_user_id,
                    user_name=override.replacement_user.name if override.replacement_user else None,
                    user_callsign=override.replacement_user.callsign if override.replacement_user else replacement_callsign,
                    has_account=override.replacement_user_id is not None,
                    is_override=True,
                    is_fifth_week=False,
                    is_cancelled=False,
                    override_reason=override.reason,
                    override_id=override.id,
                    shifts_rotation=swap_shifts,
                    trade_date=override.trade_date,
                )
            # Overrides should preserve the normal rotation progression so
            # downstream assignments don't shift. The exceptions are a
            # configured fifth-week slot, which intentionally pauses rotation,
            # a cancel on a schedule whose rotation waits, and a swap the
            # manager asked to move everyone down.
            if not is_fifth_week_slot and not swap_shifts and not (entry.is_cancelled and holds_rotation):
                normal_index += 1
        elif is_fifth_week_slot:
            entry = NCSScheduleEntry(
                date=date,
                user_id=template.fifth_week_user_id,
                user_name=fifth_week_user.name if fifth_week_user else None,
                user_callsign=fifth_week_user.callsign if fifth_week_user else fifth_week_callsign,
                has_account=template.fifth_week_user_id is not None,
                is_override=False,
                is_fifth_week=True,
                is_cancelled=False,
            )
        else:
            # Normal rotation
            member = active_members[normal_index % member_count]
            normal_index += 1
            entry = NCSScheduleEntry(
                date=date,
                user_id=member.user_id,
                user_name=member.user.name if member.user else None,
                user_callsign=member.user.callsign if member.user else member.callsign,
                has_account=member.user_id is not None,
                is_override=False,
                is_fifth_week=False,
                is_cancelled=False
            )
        
        schedule.append(entry)
    
    return schedule


