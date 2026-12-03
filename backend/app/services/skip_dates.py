"""
Skip dates: the dates a recurring schedule does not meet (GitHub #25).

One place decides whether an occurrence is skipped. An occurrence is skipped
when any of these holds:

- one of the schedule's skip rules lands on its local date (the schedule's own
  timezone, never UTC: an 8 PM Eastern net is already "tomorrow" in UTC);
- the NCS rotation has a cancel for that date (an NCSScheduleOverride with no
  replacement, from Staff > Schedule "Swap or cancel");
- a CANCELLED net sits in its slot (the same +/- 5 minute window the
  scheduler uses to decide a slot already has a net).

The background scheduler asks ``is_skipped_occurrence`` before it creates a
net, reminds anyone, or opens a lobby on its own. Until 2026-12-03 the loops
only knew about the CANCELLED net, so a rotation cancel stopped the NCS duty
reminder and nothing else (tests/test_skip_dates_scheduler.py).

A skipped date never blocks a person: Create Net on a schedule still makes a
net for a skipped date, as it always has for a cancelled one.

Rules (``ScheduleSkipDate.rule``):

- ``date``            one date (``on_date``)
- ``yearly``          ``month``/``day`` every year; Feb 29 lands only in leap years
- ``nth_weekday``     the ``nth`` (1-5, or -1 for last) ``weekday`` of ``month``
                      every year; a 5th that a month doesn't have lands nowhere
- ``weekday_before``  the ``weekday`` on or before ``month``/``day`` every year
                      (Canada's Victoria Day: the Monday on or before May 24)

``weekday`` is Python's: 0 = Monday ... 6 = Sunday. The pure functions at the
top take anything with these attributes (an ORM row or a ``SkipRule``), so
they are unit-tested without a database.
"""
import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

SKIP_RULES = ("date", "yearly", "nth_weekday", "weekday_before")
ROTATION_SKIP_MODES = ("sit_out", "wait")
MAX_SKIP_DATES_PER_SCHEDULE = 100
LABEL_MAX_LENGTH = 100

# What a CANCELLED net with no reason is called where a skipped date shows.
CANCELLED_NET_LABEL = "Net cancelled"

# Same tolerance the scheduler uses when deciding a slot already has a net.
SLOT_TOLERANCE = timedelta(minutes=5)

# A leap year, so Feb 29 counts as a real day when validating a yearly rule.
_LEAP_YEAR = 2000
_COMMON_YEAR = 2001


@dataclass(frozen=True)
class SkipRule:
    """A detached copy of one rule, safe to use after its session is gone."""
    label: str
    rule: str
    on_date: Optional[date] = None
    month: Optional[int] = None
    day: Optional[int] = None
    weekday: Optional[int] = None
    nth: Optional[int] = None
    id: Optional[int] = None
    created_at: Optional[datetime] = None

    @classmethod
    def of(cls, row) -> "SkipRule":
        return cls(
            label=row.label, rule=row.rule, on_date=row.on_date, month=row.month,
            day=row.day, weekday=row.weekday, nth=row.nth,
            id=getattr(row, "id", None), created_at=getattr(row, "created_at", None),
        )


# ========== PURE RULE MATH ==========

def rule_date_in_year(rule, year: int) -> Optional[date]:
    """The date the rule lands on in `year`, or None when it lands nowhere."""
    kind = rule.rule
    if kind == "date":
        return rule.on_date if rule.on_date and rule.on_date.year == year else None
    if kind == "yearly":
        if rule.month == 2 and rule.day == 29 and not calendar.isleap(year):
            return None
        return date(year, rule.month, rule.day)
    if kind == "nth_weekday":
        days_in_month = calendar.monthrange(year, rule.month)[1]
        if rule.nth == -1:
            last = date(year, rule.month, days_in_month)
            return last - timedelta(days=(last.weekday() - rule.weekday) % 7)
        first = date(year, rule.month, 1)
        first_match = first + timedelta(days=(rule.weekday - first.weekday()) % 7)
        landed = first_match + timedelta(weeks=rule.nth - 1)
        return landed if landed.month == rule.month else None
    if kind == "weekday_before":
        target = date(year, rule.month, rule.day)
        return target - timedelta(days=(target.weekday() - rule.weekday) % 7)
    return None


def rule_dates_between(rule, start: date, end: date) -> List[date]:
    """Every date the rule lands on in [start, end], inclusive, in order."""
    found = []
    for year in range(start.year, end.year + 1):
        landed = rule_date_in_year(rule, year)
        if landed is not None and start <= landed <= end:
            found.append(landed)
    return found


def rule_label_on(rules: Iterable, day: date) -> Optional[str]:
    """The label of the first rule that lands on `day`, or None."""
    for rule in rules:
        if rule_date_in_year(rule, day.year) == day:
            return rule.label
    return None


def validate_rule(rule: str, on_date: Optional[date], month: Optional[int], day: Optional[int],
                  weekday: Optional[int], nth: Optional[int]) -> None:
    """Raise ValueError with a message for a person when the fields don't
    make a rule. The fields a rule doesn't use are ignored, and the caller
    stores them as null (see normalized_fields)."""
    if rule not in SKIP_RULES:
        raise ValueError("Choose how the date repeats.")
    if rule == "date":
        if on_date is None:
            raise ValueError("Choose a date.")
        return
    if month is None or not 1 <= month <= 12:
        raise ValueError("Choose a month.")
    if rule in ("yearly", "weekday_before"):
        if day is None:
            raise ValueError("Choose a day of the month.")
        # Feb 29 is a real date for a yearly rule (it lands in leap years);
        # "on or before Feb 29" would move every three years in four, so not there.
        year = _LEAP_YEAR if rule == "yearly" else _COMMON_YEAR
        if not 1 <= day <= calendar.monthrange(year, month)[1]:
            raise ValueError("That month doesn't have that day.")
    if rule in ("nth_weekday", "weekday_before"):
        if weekday is None or not 0 <= weekday <= 6:
            raise ValueError("Choose a day of the week.")
    if rule == "nth_weekday":
        if nth not in (1, 2, 3, 4, 5, -1):
            raise ValueError("Choose which week of the month.")


def normalized_fields(rule: str, on_date, month, day, weekday, nth) -> dict:
    """Only the fields this rule uses; the rest are null."""
    used = {
        "date": ("on_date",),
        "yearly": ("month", "day"),
        "nth_weekday": ("month", "weekday", "nth"),
        "weekday_before": ("month", "day", "weekday"),
    }[rule]
    values = {"on_date": on_date, "month": month, "day": day, "weekday": weekday, "nth": nth}
    return {key: (values[key] if key in used else None) for key in values}


def same_rule(a, b) -> bool:
    """Two rules that land on the same dates with the same label."""
    return (
        a.rule == b.rule and a.on_date == b.on_date and a.month == b.month and a.day == b.day
        and a.weekday == b.weekday and a.nth == b.nth and a.label.strip() == b.label.strip()
    )


# ========== EVERYTHING THAT SKIPS A SCHEDULE'S DATES ==========

@dataclass
class SkipSet:
    """A schedule's rules, rotation cancels and cancelled nets, loaded once.

    Rotation cancels are keyed by local date, like compute_ncs_schedule's
    override lookup; cancelled nets by their UTC slot.
    """
    rules: List[SkipRule] = field(default_factory=list)
    cancelled_override_dates: Dict[date, Optional[str]] = field(default_factory=dict)
    cancelled_net_slots: List[Tuple[datetime, str]] = field(default_factory=list)

    def rule_label(self, local_day: date) -> Optional[str]:
        return rule_label_on(self.rules, local_day)

    def cancelled_net_label(self, utc_dt: datetime) -> Optional[str]:
        for slot, label in self.cancelled_net_slots:
            if abs(utc_dt - slot) <= SLOT_TOLERANCE:
                return label
        return None

    def skip_label(self, local_dt: datetime, utc_dt: datetime) -> Optional[str]:
        """A rule's label or a cancelled net's reason. Rotation cancels are
        left to compute_ncs_schedule, which already handles overrides."""
        label = self.rule_label(local_dt.date())
        return label if label is not None else self.cancelled_net_label(utc_dt)

    def is_skipped(self, local_dt: datetime, utc_dt: datetime) -> bool:
        return (
            self.skip_label(local_dt, utc_dt) is not None
            or local_dt.date() in self.cancelled_override_dates
        )


def _naive_utc(dt: datetime) -> datetime:
    from datetime import timezone
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


async def load_skip_sets(db, template_ids: Sequence[int]) -> Dict[int, SkipSet]:
    """One SkipSet per schedule, in three queries however many schedules."""
    from sqlalchemy import select
    from app.models import NCSScheduleOverride, Net, NetStatus, ScheduleSkipDate

    sets: Dict[int, SkipSet] = {tid: SkipSet() for tid in template_ids}
    if not template_ids:
        return sets
    ids = list(template_ids)

    for row in (await db.execute(
        select(ScheduleSkipDate).where(ScheduleSkipDate.template_id.in_(ids)).order_by(ScheduleSkipDate.id)
    )).scalars().all():
        sets[row.template_id].rules.append(SkipRule.of(row))

    for template_id, scheduled, reason in (await db.execute(
        select(NCSScheduleOverride.template_id, NCSScheduleOverride.scheduled_date, NCSScheduleOverride.reason)
        .where(NCSScheduleOverride.template_id.in_(ids))
        .where(NCSScheduleOverride.replacement_user_id.is_(None))
        .where(NCSScheduleOverride.replacement_callsign.is_(None))
    )).all():
        sets[template_id].cancelled_override_dates[scheduled.date()] = reason

    for template_id, start, reason in (await db.execute(
        select(Net.template_id, Net.scheduled_start_time, Net.cancel_reason)
        .where(Net.template_id.in_(ids))
        .where(Net.status == NetStatus.CANCELLED)
        .where(Net.scheduled_start_time.isnot(None))
    )).all():
        sets[template_id].cancelled_net_slots.append((_naive_utc(start), reason or CANCELLED_NET_LABEL))
    return sets


async def load_skip_set(db, template) -> SkipSet:
    return (await load_skip_sets(db, [template.id]))[template.id]


async def is_skipped_occurrence(db, template, scheduled_utc: datetime) -> bool:
    """True when the background scheduler must leave this occurrence alone.

    `scheduled_utc` is the occurrence's naive UTC start. See the module
    docstring for the three things that skip one.
    """
    from app.routers.ncs_schedule import template_utc_to_local

    scheduled_utc = _naive_utc(scheduled_utc)
    skips = await load_skip_set(db, template)
    return skips.is_skipped(template_utc_to_local(template, scheduled_utc), scheduled_utc)


def wait_since_local(template) -> Optional[datetime]:
    """When the rotation started waiting on skipped dates, in the schedule's
    local time, or None when the operator on duty sits a skipped date out."""
    if getattr(template, "rotation_skip_mode", "sit_out") != "wait":
        return None
    since = getattr(template, "rotation_skip_mode_since", None)
    if since is None:
        return None
    from app.routers.ncs_schedule import template_utc_to_local
    return template_utc_to_local(template, since)
