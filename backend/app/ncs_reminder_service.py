"""
NCS Reminder Service

Background task service that sends email reminders to NCS operators
24 hours and 1 hour before their scheduled net.
"""

import asyncio
import traceback
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import selectinload
from app.database import AsyncSessionLocal
from app.net_start import auto_open_lobby, lobby_open_due
from app.services.callsign_people import duty_ncs_role
from app.services.ncs_attribution import ncs_on_duty
from app.utils import display_callsign, format_net_date
from app.audit import record_net_event
from app.models import CheckIn, ChatMessage, NetTemplate, NCSRotationMember, NCSReminderLog, NCSScheduleOverride, User, NetTemplateSubscription, Net, NetStatus, TemplateStaff
from app.email_service import EmailService
from app.services.net_claim import claim_net, reload_net
from app.services.net_closure import archive_earlier_nets, close_net_and_notify, get_last_activity_at
from app.services.demo_nets import DEMO_LIFETIME, DEMO_SCHEDULE_TYPE, is_manual_start
from app.services.skip_dates import is_skipped_occurrence, load_skip_set
from app.config import settings
from app.logger import logger

# Import the schedule calculation functions from the router
from app.routers.ncs_rotation import (
    compute_anchored_ncs_schedule, calculate_schedule_dates,
)
# template_*_to_* are defined in ncs_schedule; import them from there rather than
# through ncs_rotation, which only ever passed them along.
from app.routers.ncs_schedule import (
    ncs_schedule_load_options, template_local_to_utc, template_utc_to_local,
)


def _reminder_frequencies(template: NetTemplate) -> list:
    """The schedule's frequencies as the reminder emails list them.

    Shared by the NCS, staff and subscriber reminders. The subscriber copy
    had a talkgroup's name and number the wrong way round until 2026-10-29.
    """
    frequencies = []
    for freq in template.frequencies:
        if freq.frequency:
            frequencies.append({'frequency': str(freq.frequency), 'mode': freq.mode})
        elif freq.talkgroup:
            frequencies.append({
                'talkgroup_name': freq.network or freq.talkgroup,
                'talkgroup_id': freq.talkgroup,
            })
    return frequencies


class NCSReminderService:
    """Service for sending NCS duty reminder emails"""
    
    REMINDER_HOURS = [24, 1]  # Send reminders 24 hours and 1 hour before
    # How often the loop below ticks. Every check here is dedup-gated (a log
    # row, an idempotent status transition, or a re-derivable existence check),
    # so running them often is safe - see e.g. _get_or_create_scheduled_net's
    # docstring. Was 15 until 2026-07-29: auto-lobby's smallest offset is also
    # 15 minutes, so a poll tick could land just before a net's open-lobby
    # window and the next one just before its official start, opening the
    # lobby with almost no lead time. The 30-minute catch-up tolerances used
    # elsewhere in this file (reminder timing, auto-create) have plenty of
    # headroom at this tighter interval.
    CHECK_INTERVAL_MINUTES = 1

    # All reminder_type values that represent the same "~1 hour before the net"
    # email. A user should receive AT MOST ONE of these per net occurrence, so
    # every 1h-class sender deduplicates against the whole set — not just its own
    # type. Priority (NCS > staff > subscriber) is enforced by loop order: the NCS
    # reminder runs first and logs "1h", so an on-duty NCS who is also staff or a
    # subscriber gets only the NCS-styled email, never a second "starting soon".
    ONE_HOUR_REMINDER_TYPES = ("1h", "staff_1h", "subscriber_1h")

    @staticmethod
    def _in_reminder_window(hours_until: float, reminder_hours: float, catch_up_hours: float = 0.5) -> bool:
        """True from the target lead time down to catch_up_hours before it.

        One-sided by design: the upper bound is reminder_hours itself, so this
        goes true on the first poll tick at or after "reminder_hours before
        start" and stays true for catch_up_hours after that. catch_up_hours only
        exists to survive a missed tick or brief downtime — it never lets the
        reminder fire earlier than what its subject line claims. A symmetric
        ±catch_up_hours window (the previous behavior) fires on the *first*
        tick anywhere in that range, which in practice meant "1 hour before"
        emails consistently went out ~90 minutes before start; verified against
        real production sends before this was narrowed.
        """
        return reminder_hours - catch_up_hours <= hours_until <= reminder_hours

    def __init__(self):
        self.running = False
        self._task = None
    
    async def start(self):
        """Start the background reminder service"""
        if self.running:
            logger.warning("NCS_REMINDER", "Service already running")
            return
        
        self.running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info("NCS_REMINDER", "NCS Reminder service started")
    
    async def stop(self):
        """Stop the background reminder service"""
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("NCS_REMINDER", "NCS Reminder service stopped")
    
    async def _run_loop(self):
        """Main loop that periodically checks for reminders to send"""
        while self.running:
            try:
                # On its own, and first: it is minutes ahead of a net, so neither
                # a slow step nor a failing one below may hold it up.
                await self._check_and_send_incident_reminders()
            except Exception as e:
                logger.error("NCS_REMINDER", f"Error sending incident net reminders: {str(e)}")
            try:
                await self._check_and_auto_create_nets()
                await self._check_and_auto_open_lobbies()
                await self._check_and_send_ncs_reminders()
                await self._check_and_send_staff_reminders()
                await self._check_and_send_subscriber_reminders()
                await self._check_and_send_list_reminders()
                await self._check_and_archive_stale_scheduled_nets()
                await self._check_and_close_inactive_nets()
                await self._check_and_send_log_hold_reminders()
                await self._check_and_purge_demo_nets()
                await self._check_and_ask_about_team_nets()
            except Exception as e:
                logger.error("NCS_REMINDER", f"Error in reminder loop: {str(e)}")

            # Wait before next check
            await asyncio.sleep(self.CHECK_INTERVAL_MINUTES * 60)
    
    async def _get_or_create_scheduled_net(self, db, template: NetTemplate, scheduled_dt: datetime) -> int | None:
        """
        Find an existing open net for this template near scheduled_dt,
        or auto-create a SCHEDULED net so the NCS has a direct link.
        Returns the net ID, or None on failure.
        """
        from app.models import net_frequencies as net_freq_table

        # Look for any non-closed net for this template at exactly this scheduled time
        # (±5 min tolerance guards against floating-point datetime drift between scheduler runs)
        window_start = scheduled_dt - timedelta(minutes=5)
        window_end = scheduled_dt + timedelta(minutes=5)
        result = await db.execute(
            select(Net)
            .where(
                and_(
                    Net.template_id == template.id,
                    Net.status.notin_(['closed', 'archived']),
                    Net.scheduled_start_time >= window_start,
                    Net.scheduled_start_time <= window_end,
                )
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            return existing.id

        # Auto-create the net from the template as SCHEDULED
        try:
            from app.services.topic_history import seed_topic_from_history
            topic_prompt = await seed_topic_from_history(db, template, scheduled_dt.date())

            from app.services.net_from_template import build_net_from_template
            net = build_net_from_template(
                template,
                owner_id=template.owner_id,
                status=NetStatus.SCHEDULED,
                scheduled_start_time=scheduled_dt,
                topic_of_week_prompt=topic_prompt,
            )
            db.add(net)
            await db.flush()
            for freq in template.frequencies:
                await db.execute(
                    net_freq_table.insert().values(net_id=net.id, frequency_id=freq.id)
                )
            # Assign the duty NCS from the rotation as a NetRole so the
            # dashboard can display who is running the net.
            await self._assign_duty_ncs(db, net.id, template.id, scheduled_dt)
            await db.commit()
            logger.info("NCS_REMINDER", f"Auto-created net {net.id} for template {template.id} on {scheduled_dt.date()}")

            # Auto-archive all previously closed nets from the same schedule.
            try:
                archived = await archive_earlier_nets(db, net)
                if archived:
                    logger.info("NCS_REMINDER", f"Auto-archived {archived} closed net(s) for template {template.id}")
            except Exception as e:
                logger.error("NCS_REMINDER", f"Failed to auto-archive closed nets for template {template.id}: {e}")

            return net.id
        except Exception as e:
            logger.error("NCS_REMINDER", f"Failed to auto-create net for template {template.id}: {e}\n{traceback.format_exc()}")
            await db.rollback()
            return None

    async def _assign_duty_ncs(self, db, net_id: int, template_id: int, scheduled_dt: datetime):
        """Create a NetRole(NCS) for the rotation member whose turn falls on scheduled_dt.

        Loads rotation members, overrides, and the fifth-week user fresh from the
        database so this method is safe to call regardless of what relationships are
        already eager-loaded on the template object.
        """
        tpl_result = await db.execute(
            select(NetTemplate)
            .options(*ncs_schedule_load_options())
            .where(NetTemplate.id == template_id)
        )
        tpl = tpl_result.scalar_one_or_none()
        if not tpl or not tpl.rotation_members:
            return

        # scheduled_dt is stored UTC; the anchored schedule works in the template's
        # local-naive dates, so convert before matching the occurrence.
        local_dt = template_utc_to_local(tpl, scheduled_dt)
        schedule = compute_anchored_ncs_schedule(
            tpl,
            [local_dt],
            tpl.rotation_members,
            tpl.schedule_overrides,
            await load_skip_set(db, tpl),
        )
        # An operator on the rotation by callsign alone (no account yet) is
        # credited as the net's NCS with a NetCallsignRole, which grants
        # nothing; see services/callsign_people.py.
        role = duty_ncs_role(net_id, schedule[0] if schedule else None)
        if role is not None:
            db.add(role)

    async def _check_and_auto_create_nets(self):
        """Ensure a SCHEDULED net instance exists ~24h before every recurring template.

        Decoupled from NCS rotation so nets without a rotation still appear on the
        dashboard a full day in advance. _get_or_create_scheduled_net is idempotent,
        so running this every 15 minutes is safe.
        """
        logger.debug("NCS_REMINDER", "Checking for nets to auto-create...")

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(NetTemplate)
                .options(selectinload(NetTemplate.frequencies))
                .where(NetTemplate.is_active == True)
            )
            templates = result.scalars().all()

            now = datetime.utcnow()
            created = 0

            for template in templates:
                if is_manual_start(template.schedule_type):
                    continue
                try:
                    # calculate_schedule_dates matches weekdays against the calendar
                    # date of the datetime it's given, so it must be fed the template's
                    # local "now" — not naive UTC. For evening-scheduled nets (e.g. 8 PM
                    # Eastern = midnight UTC), naive UTC's calendar date is already
                    # tomorrow during 8 PM-midnight local time, causing weekday matching
                    # to skip the correct day and land a full week later.
                    now_local = template_utc_to_local(template, now)
                    dates = calculate_schedule_dates(template, now_local, months_ahead=1)
                    if not dates:
                        continue
                    next_local = dates[0]
                    next_utc = template_local_to_utc(template, next_local)
                except Exception as e:
                    logger.error("NCS_REMINDER", f"Auto-create: error calculating dates for template {template.id}: {e}")
                    continue

                hours_until = (next_utc - now).total_seconds() / 3600
                if abs(hours_until - 24) <= 0.5:
                    if await is_skipped_occurrence(db, template, next_utc):
                        continue
                    net_id = await self._get_or_create_scheduled_net(db, template, next_utc)
                    if net_id:
                        created += 1

            if created > 0:
                logger.info("NCS_REMINDER", f"Auto-created {created} scheduled net(s)")

    async def _is_occurrence_staffed(self, db, net: Net) -> bool:
        """Whether someone is on duty for this net's occurrence.

        An automated lobby must not open for a net whose duty was cancelled or
        whose rotation has a gap - an unstaffed open lobby is worse than leaving
        the net scheduled, because it looks to everyone like the net is on.

        The rotation is recomputed rather than trusting the NetRole assigned at
        auto-create time, because a duty can be cancelled (an NCSScheduleOverride
        with no replacement) after the net row already exists, and that path does
        not touch the net.

        Nets with no rotation to consult (ad hoc nets, or a schedule that never
        set one up) are treated as staffed: the owner is the de facto NCS, and
        refusing to fire would silently disable a setting they turned on.
        """
        if not net.template_id:
            return True

        tpl_result = await db.execute(
            select(NetTemplate)
            .options(*ncs_schedule_load_options())
            .where(NetTemplate.id == net.template_id)
        )
        tpl = tpl_result.scalar_one_or_none()
        if not tpl or not tpl.rotation_members:
            return True

        # scheduled_start_time is stored UTC; the anchored schedule works in the
        # template's local-naive dates, so convert before matching the occurrence.
        local_dt = template_utc_to_local(tpl, net.scheduled_start_time)
        schedule = compute_anchored_ncs_schedule(
            tpl, [local_dt], tpl.rotation_members, tpl.schedule_overrides,
            await load_skip_set(db, tpl),
        )
        if not schedule:
            return True  # Occurrence isn't in the rotation's view; don't block on it

        # A callsign-only operator on duty counts: the net is run by whoever
        # logs it (often a Logger checking that NCS in), not by the app.
        return schedule[0].is_staffed

    async def _find_lobby_candidates(self, db):
        """Nets that might need their lobby auto-opened, before the offset/staffing checks.

        Matches both DRAFT and SCHEDULED nets. Only the recurring background
        auto-create job (_get_or_create_scheduled_net) produces SCHEDULED nets;
        every manually created net - including a one-time net given a specific
        start time and offset - starts life as DRAFT. A net with no
        scheduled_start_time at all (an ad-hoc net, or a one-time net set to open
        "now") never matches this query regardless of status: it has nothing for
        lobby_open_due() to count down from; its lobby is opened by hand
        (Open lobby, routers/nets_core.py::open_lobby()).

        Split out from _check_and_auto_open_lobbies so the status filter can be
        tested directly against a test session, the same as _find_stale_nets.
        """
        result = await db.execute(
            select(Net)
            .options(selectinload(Net.frequencies))
            .where(
                and_(
                    Net.status.in_([NetStatus.DRAFT, NetStatus.SCHEDULED]),
                    Net.auto_lobby_minutes.isnot(None),
                    Net.scheduled_start_time.isnot(None),
                )
            )
        )
        return result.scalars().all()

    async def _check_and_auto_open_lobbies(self):
        """Open the lobby for scheduled nets whose auto_lobby_minutes offset has arrived.

        Reads the per-net auto_lobby_minutes only, never the template's: the value
        was copied forward at auto-create time, so an NCS who switched it off for
        a single occurrence cannot have that decision undone here.
        """
        logger.debug("NCS_REMINDER", "Checking for lobbies to auto-open...")

        async with AsyncSessionLocal() as db:
            candidates = await self._find_lobby_candidates(db)

            opened = 0
            for net in candidates:
                try:
                    if not lobby_open_due(net):
                        continue

                    # Nothing happens on its own on a skipped date, even for a
                    # net someone made by hand: they open its lobby themselves.
                    if net.template_id is not None:
                        template = await db.get(NetTemplate, net.template_id)
                        if template is not None and await is_skipped_occurrence(
                            db, template, net.scheduled_start_time
                        ):
                            continue

                    if not await self._is_occurrence_staffed(db, net):
                        logger.info(
                            "NCS_REMINDER",
                            f"Skipping auto-lobby for net {net.id} ({net.name}) - "
                            f"no NCS on duty for this occurrence",
                        )
                        continue

                    if await auto_open_lobby(db, net):
                        opened += 1
                except Exception as e:
                    logger.error("NCS_REMINDER", f"Auto-lobby failed for net {net.id}: {e}\n{traceback.format_exc()}")
                    await db.rollback()

            if opened > 0:
                logger.info("NCS_REMINDER", f"Auto-opened {opened} net lobby/lobbies")

    async def _check_and_send_staff_reminders(self):
        """Send 1h reminders to all active template staff for upcoming nets.

        Staff reminders are operational — they go to everyone listed as staff for
        the template regardless of whether they've subscribed via the bell icon.
        The master email_notifications switch is respected; notify_net_reminder is
        not required (staff have a duty, not a passive preference).

        Staff members who already received a subscriber_1h reminder for this
        net are skipped to avoid a duplicate email.
        """
        logger.debug("NCS_REMINDER", "Checking for staff reminders to send...")

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(NetTemplate)
                .options(
                    selectinload(NetTemplate.frequencies),
                    selectinload(NetTemplate.staff).selectinload(TemplateStaff.user),
                )
                .where(NetTemplate.is_active == True)
            )
            templates = result.scalars().all()

            now = datetime.utcnow()
            reminders_sent = 0

            for template in templates:
                active_staff = [s for s in template.staff if s.is_active and s.user]
                if not active_staff:
                    continue
                if is_manual_start(template.schedule_type):
                    continue

                try:
                    now_local = template_utc_to_local(template, now)
                    dates = calculate_schedule_dates(template, now_local, months_ahead=1)
                    if not dates:
                        continue
                    next_local = dates[0]
                    next_utc = template_local_to_utc(template, next_local)
                except Exception as e:
                    logger.error("NCS_REMINDER", f"Staff reminder: error calculating dates for template {template.id}: {e}")
                    continue

                hours_until = (next_utc - now).total_seconds() / 3600
                if not self._in_reminder_window(hours_until, 1.0):
                    continue

                if await is_skipped_occurrence(db, template, next_utc):
                    continue

                # Find the net instance (should exist from _check_and_auto_create_nets)
                net_result = await db.execute(
                    select(Net).where(
                        and_(
                            Net.template_id == template.id,
                            Net.status.notin_(['closed', 'archived']),
                            Net.scheduled_start_time >= next_utc - timedelta(minutes=5),
                            Net.scheduled_start_time <= next_utc + timedelta(minutes=5),
                        )
                    )
                )
                existing_net = net_result.scalar_one_or_none()
                if not existing_net:
                    existing_net_id = await self._get_or_create_scheduled_net(db, template, next_utc)
                    net_id = existing_net_id
                    # A freshly created net is always SCHEDULED - nothing to check into yet.
                    net_is_open = False
                else:
                    net_id = existing_net.id
                    net_is_open = existing_net.status in (NetStatus.LOBBY, NetStatus.ACTIVE)

                net_url = f"{settings.frontend_url}/nets/{net_id}" if net_id else f"{settings.frontend_url}/dashboard"
                lobby_url = f"{net_url}?open_lobby=1" if net_id else net_url

                frequencies = _reminder_frequencies(template)
                ncs_name, ncs_callsign = await ncs_on_duty(db, net_id, template.id)

                for staff_entry in active_staff:
                    user = staff_entry.user
                    if not user.email or not user.email_notifications:
                        continue

                    # One pre-net reminder per user per occurrence: skip if they
                    # already got an NCS, staff, or subscriber 1h reminder for this
                    # net (the NCS reminder runs first, so on-duty NCS are covered).
                    if await self._already_reminded_1h(db, template.id, user.id, next_utc):
                        continue

                    try:
                        await EmailService.send_staff_reminder(
                            to_email=user.email,
                            recipient_name=user.name or display_callsign(user) or "Operator",
                            recipient_callsign=display_callsign(user) or "N/A",
                            net_name=template.name,
                            net_date=format_net_date(next_local, long=True),
                            net_short_date=format_net_date(next_local),
                            net_time=next_local.strftime("%I:%M %p"),
                            frequencies=frequencies,
                            net_url=net_url,
                            lobby_url=lobby_url,
                            unsubscribe_token=user.unsubscribe_token,
                            ncs_name=ncs_name,
                            ncs_callsign=ncs_callsign,
                            net_is_open=net_is_open,
                        )
                        db.add(NCSReminderLog(
                            template_id=template.id,
                            user_id=user.id,
                            scheduled_date=next_utc,
                            reminder_type="staff_1h",
                            sent_at=datetime.utcnow(),
                        ))
                        await db.commit()
                        reminders_sent += 1
                        logger.info("NCS_REMINDER", f"Sent staff 1h reminder to {user.email} for {template.name} on {next_local.date()}")
                    except Exception as e:
                        logger.error("NCS_REMINDER", f"Failed to send staff reminder to {user.email}: {e}")

            if reminders_sent > 0:
                logger.info("NCS_REMINDER", f"Sent {reminders_sent} staff reminder(s)")

    async def _check_and_send_ncs_reminders(self):
        """Check for upcoming nets and send reminders if needed"""
        logger.debug("NCS_REMINDER", "Checking for NCS reminders to send...")
        
        async with AsyncSessionLocal() as db:
            # Get all active templates with rotation members and overrides
            result = await db.execute(
                select(NetTemplate)
                .options(
                    *ncs_schedule_load_options(),
                    selectinload(NetTemplate.schedule_overrides).selectinload(NCSScheduleOverride.original_user),
                    selectinload(NetTemplate.frequencies)
                )
                .where(NetTemplate.is_active == True)
            )
            templates = result.scalars().all()
            
            now = datetime.utcnow()
            reminders_sent = 0
            
            for template in templates:
                # Skip templates with no rotation members
                if not template.rotation_members:
                    continue

                # Calculate upcoming schedule dates for this template, anchored to the
                # template's local midnight (not UTC midnight) so weekday matching
                # doesn't skip a day for templates scheduled in the local evening.
                now_local = template_utc_to_local(template, now)
                start_date = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
                try:
                    dates = calculate_schedule_dates(template, start_date, months_ahead=1)
                    if not dates:
                        continue
                    skips = await load_skip_set(db, template)
                    schedule = compute_anchored_ncs_schedule(
                        template,
                        dates,
                        template.rotation_members,
                        template.schedule_overrides,
                        skips,
                    )
                except Exception as e:
                    logger.error("NCS_REMINDER", f"Error computing schedule for template {template.id}: {str(e)}")
                    continue
                
                for entry in schedule:
                    if not entry.user_id or entry.is_cancelled:
                        continue

                    # entry.date is a naive *local* datetime; convert to UTC so the
                    # window math and dedup compare against datetime.utcnow() correctly.
                    scheduled_local = entry.date
                    scheduled_utc = template_local_to_utc(template, scheduled_local)

                    # Calculate hours until the net
                    time_until = scheduled_utc - now
                    hours_until = time_until.total_seconds() / 3600

                    # The same check as is_skipped_occurrence, on the skip
                    # dates already loaded for this schedule.
                    if skips.is_skipped(scheduled_local, scheduled_utc):
                        continue

                    # Check if we should send a reminder
                    for reminder_hours in self.REMINDER_HOURS:
                        if self._in_reminder_window(hours_until, reminder_hours):
                            reminder_type = f"{reminder_hours}h"
                            already_sent = await self._check_reminder_sent(
                                db, template.id, entry.user_id,
                                scheduled_utc, reminder_type
                            )

                            if not already_sent:
                                user = await self._get_user(db, entry.user_id)
                                # Respect the master email switch even for duty
                                # reminders — a user who turned off all email
                                # should never be forced a reminder.
                                if user and user.email and user.email_notifications:
                                    await self._send_reminder(
                                        db, template, user, scheduled_local, scheduled_utc, reminder_hours
                                    )
                                    reminders_sent += 1
            
            if reminders_sent > 0:
                logger.info("NCS_REMINDER", f"Sent {reminders_sent} NCS reminder(s)")
    
    async def _check_reminder_sent(
        self, 
        db, 
        template_id: int, 
        user_id: int, 
        scheduled_date, 
        reminder_type: str
    ) -> bool:
        """Check if a reminder has already been sent"""
        result = await db.execute(
            select(NCSReminderLog)
            .where(
                and_(
                    NCSReminderLog.template_id == template_id,
                    NCSReminderLog.user_id == user_id,
                    NCSReminderLog.scheduled_date == scheduled_date,
                    NCSReminderLog.reminder_type == reminder_type
                )
            )
        )
        return result.scalar_one_or_none() is not None

    async def _already_reminded_1h(
        self, db, template_id: int, user_id: int, scheduled_utc
    ) -> bool:
        """True if this user already received any ~1h-before reminder for this occurrence.

        Unifies dedup across the NCS, staff, and subscriber reminder paths so a
        user who holds more than one role (e.g. on-duty NCS who also subscribed)
        gets a single pre-net reminder instead of two or three near-identical
        emails. See ONE_HOUR_REMINDER_TYPES for the priority rationale.
        """
        result = await db.execute(
            select(NCSReminderLog).where(
                and_(
                    NCSReminderLog.template_id == template_id,
                    NCSReminderLog.user_id == user_id,
                    NCSReminderLog.scheduled_date == scheduled_utc,
                    NCSReminderLog.reminder_type.in_(self.ONE_HOUR_REMINDER_TYPES),
                )
            )
        )
        return result.scalar_one_or_none() is not None

    async def _get_user(self, db, user_id: int):
        """Get user by ID"""
        result = await db.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()
    
    async def _send_reminder(
        self,
        db,
        template: NetTemplate,
        user: User,
        scheduled_local: datetime,
        scheduled_utc: datetime,
        hours_until: int
    ):
        """Send a reminder email and log it.

        scheduled_local is the net's local wall-clock time (used for email display);
        scheduled_utc is the UTC equivalent (used for net lookups and dedup logging).
        """
        try:
            frequencies = _reminder_frequencies(template)
            
            # Get operator name and callsign
            operator_name = user.name or display_callsign(user) or "Operator"
            operator_callsign = display_callsign(user) or "N/A"
            
            # Build URLs
            scheduler_url = f"{settings.frontend_url}/scheduler"

            # For the 24h reminder, auto-create the net now so the NCS has a
            # direct link to the waiting net in their email.
            net_url = None
            if hours_until >= 20:  # ~24h window
                net_id = await self._get_or_create_scheduled_net(db, template, scheduled_utc)
                if net_id:
                    net_url = f"{settings.frontend_url}/nets/{net_id}"
            else:
                # 1h reminder — find existing net; auto-create if the 24h window was missed
                result = await db.execute(
                    select(Net)
                    .where(
                        and_(
                            Net.template_id == template.id,
                            Net.status.notin_(['closed', 'archived']),
                            Net.scheduled_start_time >= scheduled_utc - timedelta(minutes=5),
                            Net.scheduled_start_time <= scheduled_utc + timedelta(minutes=5),
                        )
                    )
                )
                existing = result.scalar_one_or_none()
                if existing:
                    net_url = f"{settings.frontend_url}/nets/{existing.id}?open_lobby=1"
                else:
                    net_id = await self._get_or_create_scheduled_net(db, template, scheduled_utc)
                    if net_id:
                        net_url = f"{settings.frontend_url}/nets/{net_id}?open_lobby=1"

            await EmailService.send_ncs_reminder(
                to_email=user.email,
                operator_name=operator_name,
                operator_callsign=operator_callsign,
                net_name=template.name,
                net_date=format_net_date(scheduled_local, long=True),
                net_time=scheduled_local.strftime("%I:%M %p"),
                frequencies=frequencies,
                hours_until=hours_until,
                scheduler_url=scheduler_url,
                net_url=net_url,
                unsubscribe_token=user.unsubscribe_token
            )

            # Log that we sent this reminder (keyed on UTC for stable dedup)
            reminder_log = NCSReminderLog(
                template_id=template.id,
                user_id=user.id,
                scheduled_date=scheduled_utc,
                reminder_type=f"{hours_until}h",
                sent_at=datetime.utcnow()
            )
            db.add(reminder_log)
            await db.commit()

            logger.info(
                "NCS_REMINDER",
                f"Sent {hours_until}h reminder to {user.email} for {template.name} on {scheduled_local.date()}"
            )
            
        except Exception as e:
            logger.error(
                "NCS_REMINDER", 
                f"Failed to send reminder to {user.email}: {str(e)}"
            )

    async def _check_and_send_subscriber_reminders(self):
        """Check for upcoming nets and send reminders to subscribers who want them"""
        logger.debug("SUBSCRIBER_REMINDER", "Checking for subscriber reminders to send...")
        
        async with AsyncSessionLocal() as db:
            from app.routers.ncs_rotation import calculate_schedule_dates
            
            # Get all active templates
            result = await db.execute(
                select(NetTemplate)
                .options(
                    selectinload(NetTemplate.frequencies),
                    selectinload(NetTemplate.subscriptions).selectinload(NetTemplateSubscription.user)
                )
                .where(NetTemplate.is_active == True)
            )
            templates = result.scalars().all()
            
            now = datetime.utcnow()
            reminders_sent = 0
            
            for template in templates:
                # Skip templates with no subscribers
                if not template.subscriptions:
                    continue
                
                # Calculate the next scheduled date for this template
                try:
                    now_local = template_utc_to_local(template, now)
                    dates = calculate_schedule_dates(template, now_local, months_ahead=1)
                    if not dates:
                        continue

                    next_local = dates[0]  # Next scheduled date (naive local time)
                    # Convert to UTC so window math and dedup match datetime.utcnow().
                    next_date = template_local_to_utc(template, next_local)
                except Exception as e:
                    logger.error("SUBSCRIBER_REMINDER", f"Error calculating dates for template {template.id}: {str(e)}")
                    continue

                # Calculate hours until the net
                time_until = next_date - now
                hours_until = time_until.total_seconds() / 3600
                
                if not self._in_reminder_window(hours_until, 1.0):
                    continue

                if await is_skipped_occurrence(db, template, next_date):
                    continue

                # Get subscribers who want reminders
                for sub in template.subscriptions:
                    user = sub.user
                    if not user or not user.email:
                        continue
                    
                    # Check user preferences
                    if not user.email_notifications or not user.notify_net_reminder:
                        continue
                    
                    # One pre-net reminder per user per occurrence: skip if they
                    # already got an NCS, staff, or subscriber 1h reminder for this net.
                    if await self._already_reminded_1h(db, template.id, user.id, next_date):
                        continue
                    
                    # Send the reminder
                    try:
                        await self._send_subscriber_reminder(db, template, user, next_local, next_date)
                        reminders_sent += 1
                    except Exception as e:
                        logger.error("SUBSCRIBER_REMINDER", f"Failed to send reminder to {user.email}: {str(e)}")
            
            if reminders_sent > 0:
                logger.info("SUBSCRIBER_REMINDER", f"Sent {reminders_sent} subscriber reminder(s)")

    async def _send_subscriber_reminder(
        self,
        db,
        template: NetTemplate,
        user: User,
        scheduled_local: datetime,
        scheduled_utc: datetime
    ):
        """Send a subscriber reminder email and log it.

        scheduled_local is the net's local wall-clock time (used for email display);
        scheduled_utc is the UTC equivalent (used for net lookup and dedup logging).
        """
        frequencies = _reminder_frequencies(template)

        # Get user name and callsign
        recipient_name = user.name or display_callsign(user) or "Operator"
        recipient_callsign = display_callsign(user) or "N/A"

        # Build net URL — find the open/scheduled net for this template
        net_url = f"{settings.frontend_url}/dashboard"
        result = await db.execute(
            select(Net)
            .where(
                and_(
                    Net.template_id == template.id,
                    Net.status.notin_(['closed', 'archived']),
                    Net.scheduled_start_time >= scheduled_utc - timedelta(hours=4),
                    Net.scheduled_start_time <= scheduled_utc + timedelta(hours=4),
                )
            )
        )
        existing_net = result.scalar_one_or_none()
        if existing_net:
            net_url = f"{settings.frontend_url}/nets/{existing_net.id}"
        ncs_name, ncs_callsign = await ncs_on_duty(db, existing_net.id if existing_net else None, template.id)

        await EmailService.send_subscriber_reminder(
            to_email=user.email,
            recipient_name=recipient_name,
            recipient_callsign=recipient_callsign,
            net_name=template.name,
            net_date=format_net_date(scheduled_local, long=True),
            net_short_date=format_net_date(scheduled_local),
            net_time=scheduled_local.strftime("%I:%M %p"),
            frequencies=frequencies,
            net_url=net_url,
            unsubscribe_token=user.unsubscribe_token,
            ncs_name=ncs_name,
            ncs_callsign=ncs_callsign,
        )

        # Log that we sent this reminder (keyed on UTC for stable dedup)
        reminder_log = NCSReminderLog(
            template_id=template.id,
            user_id=user.id,
            scheduled_date=scheduled_utc,
            reminder_type="subscriber_1h",
            sent_at=datetime.utcnow()
        )
        db.add(reminder_log)
        await db.commit()

        logger.info(
            "SUBSCRIBER_REMINDER",
            f"Sent 1h reminder to {user.email} for {template.name} on {scheduled_local.date()}"
        )


    async def _find_stale_nets(self, db, cutoff: datetime):
        """Nets scheduled before `cutoff` that never actually happened.

        Split out from the sweep so the two "didn't happen" shapes can be tested
        without the background loop's own session - see
        _check_and_archive_stale_scheduled_nets for what each one means.
        """
        # Nets with at least one check-in were attended, so they happened even
        # if the NCS never pressed "go live".
        attended = select(CheckIn.net_id).where(CheckIn.net_id == Net.id)

        result = await db.execute(
            select(Net).where(
                and_(
                    Net.scheduled_start_time.isnot(None),
                    Net.scheduled_start_time < cutoff,
                    or_(
                        Net.status == NetStatus.SCHEDULED,
                        and_(
                            Net.status == NetStatus.LOBBY,
                            Net.lobby_opened_automatically == True,
                            Net.started_at.is_(None),
                            ~attended.exists(),
                        ),
                    ),
                )
            )
        )
        return result.scalars().all()

    async def _check_and_archive_stale_scheduled_nets(self):
        """Auto-archive nets that never actually happened, 24+ hours after their start time.

        Two shapes of "didn't happen":

        1. Still SCHEDULED. The net was pre-created by the reminder service and
           nobody ever opened it.
        2. In LOBBY, but the lobby opened itself (auto_lobby_minutes), never went
           live, and nobody checked in. Without this case an auto-opened lobby
           would sit on the dashboard forever, because leaving SCHEDULED is the
           only signal case 1 has. A lobby a human opened is never swept: the
           scheduler must not undo a deliberate action.
        """
        logger.debug("NCS_REMINDER", "Checking for stale scheduled nets...")

        async with AsyncSessionLocal() as db:
            cutoff = datetime.utcnow() - timedelta(hours=24)
            stale = await self._find_stale_nets(db, cutoff)

            if not stale:
                return

            archived = 0
            for net in stale:
                if not await claim_net(db, net):
                    continue  # somebody started or cancelled it a moment ago
                reason = (
                    "auto-opened lobby, nobody attended"
                    if net.status == NetStatus.LOBBY
                    else "never opened"
                )
                net.status = NetStatus.ARCHIVED
                archived += 1
                record_net_event(db, "net.auto_archived", None, net, details={"reason": reason})
                logger.info(
                    "NCS_REMINDER",
                    f"Auto-archived stale scheduled net {net.id} "
                    f"({net.name}) — scheduled {net.scheduled_start_time}, {reason}",
                )

            await db.commit()
            logger.info("NCS_REMINDER", f"Auto-archived {archived} stale scheduled net(s)")

    async def _find_auto_close_candidates(self, db):
        """ACTIVE nets that opted into auto-close-on-inactivity.

        Scoped to ACTIVE only -- a quiet LOBBY nobody attended is already
        handled by the stale-net sweep above (archived, not closed, since it
        never really happened). A net that's paused mid-net (net.paused_at
        set) is left alone here too: NCS stepping away is exactly why pause
        exists, and it doesn't move net.status off ACTIVE, but the pause
        itself is not "activity" that should reset the clock either -- see
        _last_activity_at below, which only looks at check-ins and chat.
        """
        result = await db.execute(
            select(Net).where(
                and_(
                    Net.status == NetStatus.ACTIVE,
                    Net.auto_close_after_minutes.isnot(None),
                )
            )
        )
        return result.scalars().all()

    async def _last_activity_at(self, db, net_id: int, started_at):
        """Most recent of: a check-in/recheck, a chat message, or the net's own start.

        Delegates to the shared implementation in net_closure.py so the
        scheduler and the net-detail endpoint's auto_close_at preview
        (routers/nets_core.py) never drift apart. The started_at fallback
        means a net with zero check-ins and zero chat (opened and then
        completely forgotten) still has a baseline to count from, rather than
        never becoming eligible for auto-close at all.
        """
        return await get_last_activity_at(db, net_id, started_at)

    async def _idle_minutes(self, db, net: Net, now: datetime):
        """How long *net* has been quiet, once that is long enough for it to
        close itself; None otherwise. now is aware UTC."""
        last_activity = await self._last_activity_at(db, net.id, net.started_at)
        if last_activity is None or net.auto_close_after_minutes is None:
            return None
        if last_activity.tzinfo is None:
            last_activity = last_activity.replace(tzinfo=timezone.utc)
        elapsed = (now - last_activity).total_seconds() / 60
        return elapsed if elapsed >= net.auto_close_after_minutes else None

    async def _check_and_send_list_reminders(self):
        """The day-before reminder to each net's distribution list
        (services/distribution_list.py)."""
        from app.services.distribution_list import send_due_list_reminders
        async with AsyncSessionLocal() as db:
            sent = await send_due_list_reminders(db)
            if sent:
                logger.info("LIST_REMINDER", f"Sent {sent} distribution list reminder(s)")

    async def _check_and_send_log_hold_reminders(self):
        """Daily reminder for nets closed with their log held, and the
        automatic send of an auto-close hold whose 24 hours to name the NCS
        are up (services/net_log_hold.py)."""
        from app.services.net_log_hold import send_due_held_logs, send_due_log_hold_reminders
        async with AsyncSessionLocal() as db:
            released = await send_due_held_logs(db)
            if released:
                logger.info("NCS_REMINDER", f"Sent {released} held log(s) with no NCS named in time")
            sent = await send_due_log_hold_reminders(db)
            if sent:
                logger.info("NCS_REMINDER", f"Sent held-log reminders for {sent} net(s)")

    async def _check_and_send_incident_reminders(self):
        """A few minutes before each net of an open incident (teams/incident_reminders.py)."""
        from app.teams.incident_reminders import send_due_reminders
        async with AsyncSessionLocal() as db:
            sent = await send_due_reminders(db)
            if sent:
                logger.info("NCS_REMINDER", f"Sent {sent} incident net reminder(s)")

    async def _check_and_ask_about_team_nets(self):
        """Long stays on team nets that closed before they were asked about
        at the close (teams/long_stays.py)."""
        from app.teams.long_stays import ask_about_older_team_nets
        async with AsyncSessionLocal() as db:
            asked = await ask_about_older_team_nets(db)
            if asked:
                logger.info("LONG_STAYS", f"Asked about long stays on {len(asked)} older team net(s)")

    async def _check_and_close_inactive_nets(self):
        """Close an ACTIVE net that opted into auto-close once it's been quiet
        past its own configured threshold.

        Off by default (Net.auto_close_after_minutes is null) -- added after
        the ME Dirigo Net (net 92, 2026-09-14) was left open for hours after
        the NCS said the net was complete and forgot to press Close. Goes
        through the exact same close_net_and_notify() a manual close uses (so
        the log email/ICS-309/broadcast are all identical to a human closing
        it), just with its own system chat message in place of the default
        "closed by X" line, since there is no human actor to credit.
        """
        logger.debug("NCS_REMINDER", "Checking for inactive nets to auto-close...")

        async with AsyncSessionLocal() as db:
            candidates = await self._find_auto_close_candidates(db)
            if not candidates:
                return

            now = datetime.now(timezone.utc)
            closed = 0
            # Ids first: a failed close rolls back, which expires every object
            # the session holds, so each net is loaded on its turn.
            for net_id in [net.id for net in candidates]:
                try:
                    net = await db.get(Net, net_id)
                    if net is None or await self._idle_minutes(db, net, now) is None:
                        continue

                    # Closed by hand since the query above? Then leave it be.
                    # Read again with what close_net_and_notify needs: that
                    # query is deliberately unadorned since most ticks close
                    # nothing.
                    if not await claim_net(db, net):
                        await db.commit()  # nothing changed; lets go of the database
                        continue
                    full_net = await reload_net(db, net.id)
                    # Chat, a check-in or a longer time limit since then?
                    elapsed_minutes = await self._idle_minutes(db, full_net, now)
                    if elapsed_minutes is None:
                        await db.commit()
                        continue

                    hours = full_net.auto_close_after_minutes / 60
                    hours_label = f"{hours:g} hour" + ("s" if hours != 1 else "")
                    owner_result = await db.execute(select(User).where(User.id == full_net.owner_id))
                    owner = owner_result.scalar_one_or_none()
                    # Nobody would be credited as NCS (the rotation's pick
                    # never turned up, say): hold the log and ask the net's
                    # managers who ran it, rather than mail it out with no
                    # NCS. It sends itself after NCS_GRACE_PERIOD.
                    from app.services.ncs_attribution import ncs_needed
                    from app.services.net_log_hold import NCS_GRACE_PERIOD, ask_who_ran
                    # A demo net's log goes to its manager straight away:
                    # nobody is asked who ran a throwaway net.
                    hold = False if full_net.is_demo else await ncs_needed(db, full_net)
                    if hold:
                        full_net.log_hold_send_at = now + NCS_GRACE_PERIOD
                    record_net_event(db, "net.auto_closed", None, full_net,
                                     details={"idle_minutes": round(elapsed_minutes), "log_held": hold} if hold
                                     else {"idle_minutes": round(elapsed_minutes)})
                    await close_net_and_notify(db, full_net, owner, hold_log=hold, chat_message=(
                        f"Net automatically closed after {hours_label} of inactivity."))
                    if hold:
                        await ask_who_ran(db, full_net)
                    if full_net.log_due_at is None:  # else asked as the log goes out
                        from app.services.long_stays import ask_about_long_stays
                        await ask_about_long_stays(db, [full_net])

                    closed += 1
                    logger.info(
                        "NCS_REMINDER",
                        f"Auto-closed inactive net {full_net.id} ({full_net.name}) "
                        f"after {elapsed_minutes:.0f} min with no check-in/chat activity",
                    )
                except Exception as e:
                    logger.error("NCS_REMINDER", f"Error auto-closing net {net_id}: {str(e)}")
                    await db.rollback()

            if closed:
                logger.info("NCS_REMINDER", f"Auto-closed {closed} inactive net(s)")

    async def _find_demo_nets_to_purge(self, db, now: datetime):
        """[(net, reason)] for every demo net the expiry job deletes now
        (services/demo_nets.py):

        - "expired": not running and past delete_after (24 hours after it
          closed, or after it was created if it never ran). Archiving does
          not stop it.
        - "abandoned": still ACTIVE or LOBBY with nothing for 24 hours (no
          check-in, chat or start; get_last_activity_at, else creation).

        now is naive UTC. Split out so tests can call it with a session."""
        running = [NetStatus.ACTIVE, NetStatus.LOBBY]
        found = []
        expired = (await db.execute(
            select(Net).where(
                Net.is_demo == True,  # noqa: E712
                Net.status.notin_(running),
                Net.delete_after.isnot(None),
                Net.delete_after < now,
            )
        )).scalars().all()
        found.extend((net, "expired") for net in expired)

        open_nets = (await db.execute(
            select(Net).where(Net.is_demo == True, Net.status.in_(running))  # noqa: E712
        )).scalars().all()
        for net in open_nets:
            if await self._demo_net_is_due(db, net, now):
                found.append((net, "abandoned"))
        return found

    async def _demo_net_is_due(self, db, net: Net, now: datetime) -> bool:
        """Whether demo net *net*'s time is up, as _find_demo_nets_to_purge says."""
        if net.status in (NetStatus.ACTIVE, NetStatus.LOBBY):
            last, allowed = await get_last_activity_at(db, net.id, net.started_at) or net.created_at, DEMO_LIFETIME
        else:
            last, allowed = net.delete_after, timedelta(0)
        if last is None:
            return False
        if last.tzinfo is not None:
            last = last.astimezone(timezone.utc).replace(tzinfo=None)
        return now - last >= allowed

    async def _find_empty_demo_schedules(self, db, now: datetime):
        """Demo schedules more than 24 hours old with no nets left. now is
        naive UTC."""
        has_nets = select(Net.id).where(Net.template_id == NetTemplate.id)
        return (await db.execute(
            select(NetTemplate).where(
                NetTemplate.schedule_type == DEMO_SCHEDULE_TYPE,
                NetTemplate.created_at < now - DEMO_LIFETIME,
                ~has_nets.exists(),
            )
        )).scalars().all()

    async def _check_and_purge_demo_nets(self):
        """Delete demo nets whose time is up, then demo schedules left with
        no nets (services/net_purge.py). Each delete commits on its own and a
        failure is logged and skipped, so one bad net never stops the rest."""
        from app.services.net_purge import purge_net, purge_template

        logger.debug("NCS_REMINDER", "Checking for demo nets to delete...")
        async with AsyncSessionLocal() as db:
            now = datetime.utcnow()
            purged = 0
            # Ids first: a failed purge rolls back, which expires every
            # object the session holds, so each net is loaded on its turn.
            due = [(net.id, reason) for net, reason in await self._find_demo_nets_to_purge(db, now)]
            for net_id, reason in due:
                try:
                    net = await db.get(Net, net_id)
                    if net is None:
                        continue
                    # In use again, or closed, since the query above? Then it
                    # has another 24 hours. Holding it, so that can't change.
                    held = await claim_net(db, net)
                    if held:
                        await db.refresh(net)
                    if not held or not await self._demo_net_is_due(db, net, now):
                        await db.commit()  # nothing changed; lets go of the database
                        continue
                    if not await purge_net(db, net, None, reason):
                        continue
                    purged += 1
                    logger.info("NCS_REMINDER", f"Deleted demo net {net_id} ({reason})")
                except Exception as e:
                    logger.error("NCS_REMINDER", f"Error deleting demo net {net_id}: {e}\n{traceback.format_exc()}")
                    await db.rollback()

            empty = [t.id for t in await self._find_empty_demo_schedules(db, now)]
            for template_id in empty:
                try:
                    template = await db.get(NetTemplate, template_id)
                    if template is None:
                        continue
                    await purge_template(db, template, None, "expired")
                    purged += 1
                    logger.info("NCS_REMINDER", f"Deleted empty demo schedule {template_id}")
                except Exception as e:
                    logger.error("NCS_REMINDER", f"Error deleting demo schedule {template_id}: {e}\n{traceback.format_exc()}")
                    await db.rollback()

            if purged:
                logger.info("NCS_REMINDER", f"Deleted {purged} demo net(s) and schedule(s)")


# Global instance
ncs_reminder_service = NCSReminderService()
