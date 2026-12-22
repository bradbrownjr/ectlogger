import json
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile, status
from PIL import Image
from pydantic import BaseModel, Field
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.services.admins import active_admin_emails
from app.permissions import is_admin
from app.database import get_db
from app.dependencies import get_current_user, get_current_user_optional
from app.email_service import EmailService
from app.logger import logger
from app.services.callsign_people import resolve_person
from app.audit import record_schedule_event, user_label
from app.services.distribution_list import record_distribution_list_change
from app.models import (
    AppSettings,
    CheckIn,
    Frequency,
    NCSRotationMember,
    NetTemplate,
    NetTemplateSubscription,
    TemplateStaff,
    User,
    net_template_frequencies,
)
from app.permissions import check_template_permission, check_template_staff_access
from app.schemas import (
    NetTemplateCreate,
    NetTemplateResponse,
    NetTemplateUpdate,
    public_display_name,
)
from app.teams.access import activity_team_identities
from app.teams.activity import change_activity_team, visible_activity_team
from app.services.team_nets import check_team_only
from app.utils import NET_LOGO_DIR, save_resized_logo, user_callsigns
from app.services.net_logos import logo_url_for, release_logo
from app.services.report_sections import dump_sections
from app.services.channel_plan import apply_channel_plan
from app.services.demo_nets import DEMO_CONVERSION_REFUSED, DEMO_SCHEDULE_TYPE, not_on_demo_net
from app.routers.ncs_rotation import resync_pending_duty_ncs

# Same limits/pattern as the net logo upload (routers/nets_core.py) and the
# profile avatar upload (routers/users.py).
TEMPLATE_LOGO_MAX_BYTES = 2 * 1024 * 1024  # 2 MB
TEMPLATE_LOGO_MAX_DIM = 256
TEMPLATE_LOGO_ALLOWED_MIME = {"image/png", "image/jpeg", "image/webp"}

router = APIRouter()
_limiter = Limiter(key_func=get_remote_address)


async def is_active_co_manager(db: AsyncSession, template_id: int, user_id: int) -> bool:
    """Return True when user is an active staff member flagged as co-manager."""
    result = await db.execute(
        select(TemplateStaff).where(
            TemplateStaff.template_id == template_id,
            TemplateStaff.user_id == user_id,
            TemplateStaff.is_active == True,
            TemplateStaff.is_co_manager == True,
        )
    )
    return result.scalar_one_or_none() is not None


async def is_owner_or_co_manager(db: AsyncSession, template: NetTemplate, user: User) -> bool:
    """The schedule's manager or an active co-manager, without the admin bypass."""
    return template.owner_id == user.id or await is_active_co_manager(db, template.id, user.id)


async def may_administer_schedule(db: AsyncSession, template: NetTemplate, user: User) -> bool:
    """Delete, merge, or hand over a schedule: its manager, an active
    co-manager, or an admin. Plain staff can run and edit a schedule but not
    destroy it. NetTemplateResponse.is_owner_or_co_manager sends the same
    answer (minus the admin bypass) to the Schedule page's Merge and Delete
    buttons; until 2026-10-23 those checked manager-or-admin only, so a
    co-manager the server allowed never saw them."""
    return is_admin(user) or await is_owner_or_co_manager(db, template, user)


# Code sent in a 403's detail when the account-age or net-participation
# requirement refused a new schedule. The app keys off it to offer "Request
# early access" (POST /templates/early-access-request). The daily limit does
# not carry it, since early access does not lift that limit.
SCHEDULE_REQUIREMENTS_NOT_MET = "schedule_requirements_not_met"


@dataclass
class ScheduleEligibility:
    """Outcome of check_schedule_creation_eligibility.

    ``early_access_would_help`` is True when the refusal is one an admin's
    early access (User.schedule_age_bypass) clears: account age or net
    participation, never the daily limit. The counts and minimums are filled in
    for every non-admin so the early access request email can quote them.
    """
    eligible: bool
    message: str = ""
    early_access_would_help: bool = False
    account_age_days: int = 0
    min_age_days: int = 0
    nets_participated: int = 0
    min_participations: int = 0


async def count_nets_participated(db: AsyncSession, user: User) -> int:
    """Distinct nets this user has checked into, under any of their callsigns.

    Matches by callsign like the profile's own net count (utils.user_callsigns),
    so a station logged by voice before registering still counts.
    """
    callsigns = user_callsigns(user)
    if not callsigns:
        return 0
    # Demo nets don't count: checking into your own throwaway net must not
    # meet the participation requirement (services/demo_nets.py).
    result = await db.execute(
        select(func.count(func.distinct(CheckIn.net_id)))
        .where(CheckIn.callsign.in_(callsigns))
        .where(not_on_demo_net(CheckIn.net_id))
    )
    return result.scalar() or 0


async def check_schedule_creation_eligibility(db: AsyncSession, user: User) -> ScheduleEligibility:
    """Check if user is eligible to create schedules based on app settings.

    Admins bypass all checks. Early access (``schedule_age_bypass``) bypasses
    the account-age and participation requirements but not the daily limit.
    """
    if is_admin(user):
        return ScheduleEligibility(eligible=True)

    result = await db.execute(select(AppSettings).where(AppSettings.id == 1))
    settings = result.scalar_one_or_none()

    if not settings:
        min_age_days = 7
        min_participations = 1
        max_per_day = 5
    else:
        min_age_days = settings.schedule_min_account_age_days if settings.schedule_min_account_age_days is not None else 7
        min_participations = settings.schedule_min_net_participations if settings.schedule_min_net_participations is not None else 1
        max_per_day = settings.schedule_max_per_day if settings.schedule_max_per_day is not None else 5

    account_age_days = 0
    if user.created_at:
        account_age_days = (datetime.now(timezone.utc) - user.created_at.replace(tzinfo=timezone.utc)).days
    outcome = ScheduleEligibility(
        eligible=True,
        account_age_days=account_age_days,
        min_age_days=min_age_days,
        nets_participated=await count_nets_participated(db, user),
        min_participations=min_participations,
    )

    if not user.schedule_age_bypass:
        if min_age_days > 0 and user.created_at and account_age_days < min_age_days:
            days_remaining = min_age_days - account_age_days
            outcome.eligible = False
            outcome.early_access_would_help = True
            outcome.message = f"Your account must be at least {min_age_days} days old to create schedules. Please wait {days_remaining} more day(s)."
            return outcome

        if min_participations > 0 and outcome.nets_participated < min_participations:
            outcome.eligible = False
            outcome.early_access_would_help = True
            outcome.message = f"You must participate in at least {min_participations} net(s) before creating schedules. You have participated in {outcome.nets_participated}."
            return outcome

    if max_per_day > 0:
        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        templates_today_result = await db.execute(
            select(func.count(NetTemplate.id))
            .where(NetTemplate.owner_id == user.id)
            .where(NetTemplate.created_at >= today_start)
        )
        templates_today = templates_today_result.scalar() or 0
        if templates_today >= max_per_day:
            outcome.eligible = False
            outcome.message = f"You have reached the daily limit of {max_per_day} schedules. Please try again tomorrow."

    return outcome


class EarlyAccessRequest(BaseModel):
    note: Optional[str] = Field(None, max_length=1000)


class ScheduleEligibilityResponse(BaseModel):
    eligible: bool
    message: str = ""
    # SCHEDULE_REQUIREMENTS_NOT_MET when early access would lift the refusal
    # (the same code create_template's 403 carries), else None.
    code: Optional[str] = None


@router.get("/eligibility", response_model=ScheduleEligibilityResponse)
async def get_schedule_eligibility(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Whether the signed-in user may create a schedule right now, asked when
    the new-schedule page opens so a refusal comes before the form is filled
    in (KD1OM, 2026-11-13). The same check create_template makes on save.
    Response: { eligible, message, code }."""
    outcome = await check_schedule_creation_eligibility(db, current_user)
    return ScheduleEligibilityResponse(
        eligible=outcome.eligible,
        message=outcome.message,
        code=SCHEDULE_REQUIREMENTS_NOT_MET if outcome.early_access_would_help else None,
    )


@router.post("/early-access-request")
@_limiter.limit("3/day")
async def request_early_access(
    request: Request,
    data: EarlyAccessRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Ask the admins, by private email, for early access to schedule creation.

    Request: ``{"note": optional str}``. Response: ``{"message": str}``.
    400 when the requirements a grant would lift aren't what is holding this
    user back (already eligible, already granted, or only the daily limit).
    """
    outcome = await check_schedule_creation_eligibility(db, current_user)
    if not outcome.early_access_would_help:
        raise HTTPException(status_code=400, detail="You don't need early access to create schedules.")

    admin_emails = await active_admin_emails(db)
    if not admin_emails:
        logger.warning("SCHEDULE", f"Early access requested by {current_user.email}, but there are no admins to ask")
        raise HTTPException(status_code=503, detail="There is no administrator to send this to. Please try again later.")

    requester_display = current_user.callsign or current_user.name or current_user.email
    if current_user.callsign and current_user.name:
        requester_display = f"{current_user.callsign} ({current_user.name})"
    note = (data.note or "").strip() or None

    for admin_email in admin_emails:
        try:
            await EmailService.send_early_access_request(
                to_email=admin_email,
                requester_display=requester_display,
                requester_email=current_user.email,
                account_age_days=outcome.account_age_days,
                min_age_days=outcome.min_age_days,
                nets_participated=outcome.nets_participated,
                min_participations=outcome.min_participations,
                note=note,
            )
        except Exception as e:
            logger.error("SCHEDULE", f"Failed to send early access request to admin {admin_email}: {e}")

    logger.info("SCHEDULE", f"Early access to schedule creation requested by {requester_display}")
    return {"message": "Your request was sent to the administrators."}


@router.post("/", response_model=NetTemplateResponse, status_code=status.HTTP_201_CREATED)
async def create_template(
    template_data: NetTemplateCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a new net template"""
    # Check eligibility for schedule creation (admins bypass)
    eligibility = await check_schedule_creation_eligibility(db, current_user)
    if not eligibility.eligible:
        if eligibility.early_access_would_help:
            raise HTTPException(status_code=403, detail={
                "code": SCHEDULE_REQUIREMENTS_NOT_MET,
                "message": eligibility.message,
            })
        raise HTTPException(status_code=403, detail=eligibility.message)
    
    # Serialize field_config and schedule_config to JSON
    field_config_json = json.dumps(template_data.field_config) if template_data.field_config else None
    schedule_config_json = json.dumps(template_data.schedule_config) if template_data.schedule_config else '{}'
    
    # Determine owner - creator can assign to another user
    owner_id = current_user.id
    if template_data.owner_id:
        # Verify the target user exists
        target_user = await db.execute(select(User).where(User.id == template_data.owner_id))
        if target_user.scalar_one_or_none():
            owner_id = template_data.owner_id

    # The 5th-week operator is an account or a callsign with no account yet
    # (services/callsign_people.py::resolve_person).
    fifth_week_user_id, fifth_week_callsign = None, None
    if template_data.fifth_week_user_id is not None or template_data.fifth_week_callsign:
        person = await resolve_person(db, template_data.fifth_week_user_id, template_data.fifth_week_callsign)
        fifth_week_user_id, fifth_week_callsign = person.user_id, person.callsign
    
    template = NetTemplate(
        name=template_data.name,
        description=template_data.description,
        info_url=template_data.info_url,
        stream_url=template_data.stream_url,
        script=template_data.script,
        announcements=template_data.announcements,
        owner_id=owner_id,
        fifth_week_user_id=fifth_week_user_id,
        fifth_week_callsign=fifth_week_callsign,
        field_config=field_config_json,
        schedule_type=template_data.schedule_type,
        schedule_config=schedule_config_json,
        ics309_enabled=template_data.ics309_enabled or False,
        ics309_hide_muted_stations=template_data.ics309_hide_muted_stations if template_data.ics309_hide_muted_stations is not None else True,
        propagation_logging_enabled=template_data.propagation_logging_enabled or False,
        self_can_hear_enabled=template_data.self_can_hear_enabled if template_data.self_can_hear_enabled is not None else True,
        coverage_excluded_frequency_ids=json.dumps(template_data.coverage_excluded_frequency_ids) if template_data.coverage_excluded_frequency_ids else None,
        report_sections=dump_sections(template_data.report_sections),
        ics205_enabled=bool(template_data.ics205_enabled),
        ics205_special_instructions=template_data.ics205_special_instructions,
        channel_plan_entries=[],
        traffic_enabled=template_data.traffic_enabled or False,
        traffic_form_types=json.dumps(template_data.traffic_form_types) if template_data.traffic_form_types else None,
        traffic_strip_form_type=template_data.traffic_strip_form_type,
        traffic_strip_template=template_data.traffic_strip_template,
        self_checkin_enabled=template_data.self_checkin_enabled if template_data.self_checkin_enabled is not None else True,
        auto_lobby_minutes=template_data.auto_lobby_minutes,
        auto_close_after_minutes=template_data.auto_close_after_minutes,
        topic_of_week_enabled=template_data.topic_of_week_enabled or False,
        topic_of_week_prompt=template_data.topic_of_week_prompt,
        poll_enabled=template_data.poll_enabled or False,
        poll_question=template_data.poll_question,
        authenticated=template_data.authenticated or False,
        participants_only=template_data.participants_only or False,
        team_only=template_data.team_only or False,
        distribution_list=template_data.distribution_list,
    )
    db.add(template)
    await db.flush()
    if template_data.team_id is not None:
        # A creator may have assigned the schedule to someone else.
        if not await check_template_permission(db, template, current_user):
            raise HTTPException(403, "Not authorized to update this template")
        await change_activity_team(db, template, template_data.team_id, current_user)
    check_team_only(template)
    record_distribution_list_change(db, current_user, template, None, template.distribution_list)
    
    # Add frequencies
    if template_data.frequency_ids:
        for freq_id in template_data.frequency_ids:
            await db.execute(
                net_template_frequencies.insert().values(
                    template_id=template.id,
                    frequency_id=freq_id
                )
            )
    # Channels the schedule doesn't use are dropped (services/channel_plan.py).
    apply_channel_plan(template, template_data.channel_plan,
                       await _existing_frequency_ids(db, template_data.frequency_ids or []))

    await db.commit()
    await db.refresh(template)
    
    # Load frequencies
    result = await db.execute(
        select(NetTemplate)
        .options(
            selectinload(NetTemplate.frequencies),
            selectinload(NetTemplate.fifth_week_user),
        )
        .where(NetTemplate.id == template.id)
    )
    template = result.scalar_one()

    # can_manage/can_create_net are unconditionally True here -- reaching
    # this point already required create-eligibility above. is_owner_or_staff
    # is computed for real, though: owner_id can be reassigned to a
    # different user via template_data.owner_id above, in which case the
    # creator themselves is not actually that template's owner or staff.
    is_owner_or_staff = await check_template_staff_access(db, template, current_user)
    return NetTemplateResponse.from_orm(template, team=await visible_activity_team(db, template, current_user), subscriber_count=0, is_subscribed=False, can_manage=True, can_create_net=True, is_owner_or_staff=is_owner_or_staff, signed_in=True, is_owner_or_co_manager=await is_owner_or_co_manager(db, template, current_user))


async def _existing_frequency_ids(db: AsyncSession, ids) -> list[int]:
    """The ids in *ids* that are real frequencies. A schedule's frequency
    list is saved unchecked, so this is what its channel plan may refer to."""
    if not ids:
        return []
    return list((await db.execute(select(Frequency.id).where(Frequency.id.in_(ids)))).scalars().all())


async def _template_response_for_viewer(
    db: AsyncSession, template: NetTemplate, current_user: Optional[User], team
) -> NetTemplateResponse:
    """Build one schedule's response for whoever is asking, guest included.

    Shared by the list and the single-schedule endpoint so a schedule reads
    the same from both. `template.owner` must already be loaded.
    """
    count_result = await db.execute(
        select(func.count(NetTemplateSubscription.id))
        .where(NetTemplateSubscription.template_id == template.id)
    )
    subscriber_count = count_result.scalar() or 0

    # Guests are never subscribed and can manage nothing
    is_subscribed = False
    can_manage = False
    is_owner_or_staff = False
    owner_or_co_manager = False
    if current_user:
        subscription_result = await db.execute(
            select(NetTemplateSubscription)
            .where(
                NetTemplateSubscription.template_id == template.id,
                NetTemplateSubscription.user_id == current_user.id
            )
        )
        is_subscribed = subscription_result.scalar_one_or_none() is not None

        # Check if user can manage (owner, admin, or NCS rotation member)
        can_manage = await check_template_permission(db, template, current_user)
        # Same, minus the admin bypass -- see check_template_staff_access's
        # docstring for why the frontend needs this reported separately.
        is_owner_or_staff = await check_template_staff_access(db, template, current_user)
        owner_or_co_manager = await is_owner_or_co_manager(db, template, current_user)

    return NetTemplateResponse.from_orm(
        template,
        team=team,
        subscriber_count=subscriber_count,
        is_subscribed=is_subscribed,
        owner_callsign=template.owner.callsign if template.owner else None,
        owner_name=public_display_name(template.owner.name if template.owner else None, current_user is not None),
        can_manage=can_manage,
        can_create_net=can_manage,  # Same permission - owner, admin, or NCS staff
        is_owner_or_staff=is_owner_or_staff,
        is_owner_or_co_manager=owner_or_co_manager,
        signed_in=current_user is not None,
    )


@router.get("/", response_model=List[NetTemplateResponse])
async def list_templates(
    skip: int = 0,
    limit: int = 100,
    include_inactive: bool = False,
    my_templates: bool = False,
    current_user: User = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db)
):
    """List net templates (no auth required for guest access)"""
    query = select(NetTemplate).options(
        selectinload(NetTemplate.frequencies),
        selectinload(NetTemplate.owner),
        selectinload(NetTemplate.rotation_members),
        selectinload(NetTemplate.fifth_week_user),
    )
    
    if not include_inactive:
        query = query.where(NetTemplate.is_active == True)
    
    if my_templates and current_user:
        # Include templates user owns OR is in the NCS rotation for
        rotation_template_ids = await db.execute(
            select(NCSRotationMember.template_id)
            .where(NCSRotationMember.user_id == current_user.id)
            .where(NCSRotationMember.is_active == True)
        )
        rotation_ids = [row[0] for row in rotation_template_ids.fetchall()]
        query = query.where(
            (NetTemplate.owner_id == current_user.id) | 
            (NetTemplate.id.in_(rotation_ids))
        )
    
    query = query.offset(skip).limit(limit).order_by(NetTemplate.name)
    
    result = await db.execute(query)
    templates = result.scalars().all()
    
    teams = await activity_team_identities(db, current_user, team_ids={t.team_id for t in templates if t.team_id is not None})
    return [await _template_response_for_viewer(db, template, current_user, teams.get(template.team_id)) for template in templates]


@router.get("/{template_id}", response_model=NetTemplateResponse)
async def get_template(
    template_id: int,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db)
):
    """Get one schedule by ID.

    No auth required, same as the list above and returning the same fields:
    a schedule's subscribe link (/subscribe/{id}) has to show a signed-out
    visitor which net they are about to subscribe to. A guest gets
    is_subscribed/can_manage False and a redacted owner_name.
    """
    result = await db.execute(
        select(NetTemplate)
        .options(
            selectinload(NetTemplate.frequencies),
            selectinload(NetTemplate.owner),
            selectinload(NetTemplate.fifth_week_user),
        )
        .where(NetTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    team = await visible_activity_team(db, template, current_user)
    return await _template_response_for_viewer(db, template, current_user, team)


# Schedule text fields that may be emptied from Edit Schedule (see update_template).
CLEARABLE_TEXT_FIELDS = (
    "description", "info_url", "stream_url", "script", "announcements",
    "topic_of_week_prompt", "poll_question",
)


@router.put("/{template_id}", response_model=NetTemplateResponse)
async def update_template(
    template_id: int,
    template_data: NetTemplateUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update a template"""
    result = await db.execute(
        select(NetTemplate).where(NetTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    # Check permissions (owner, admin, or NCS rotation member)
    if not await check_template_permission(db, template, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to update this template")
    
    # Update fields
    if template_data.name is not None:
        template.name = template_data.name
    if "team_id" in template_data.model_fields_set:
        await change_activity_team(db, template, template_data.team_id, current_user)
    # Text a manager can clear: an explicit null (the form sends `|| null` for
    # an emptied field) must clear it, so these go by model_fields_set, not
    # "is not None". Until 2026-11-12 a null was skipped, and the ME Dirigo
    # Net's Default Topic Prompt could not be deleted from Edit Schedule.
    for field in CLEARABLE_TEXT_FIELDS:
        if field in template_data.model_fields_set:
            setattr(template, field, getattr(template_data, field))
    # Clearable too, and every change goes in the activity log
    if 'distribution_list' in template_data.model_fields_set:
        record_distribution_list_change(db, current_user, template, template.distribution_list,
                                        template_data.distribution_list)
        template.distribution_list = template_data.distribution_list
    if template_data.field_config is not None:
        template.field_config = json.dumps(template_data.field_config)
    if template_data.is_active is not None:
        template.is_active = template_data.is_active
    if template_data.schedule_type is not None:
        # A Demo schedule may become a real one (the nets it already made
        # stay demo nets and are still deleted), never the other way round:
        # its existing nets would stay real while new ones vanished.
        if (template_data.schedule_type == DEMO_SCHEDULE_TYPE
                and template.schedule_type != DEMO_SCHEDULE_TYPE):
            raise HTTPException(status_code=400, detail=DEMO_CONVERSION_REFUSED)
        template.schedule_type = template_data.schedule_type
    if template_data.schedule_config is not None:
        template.schedule_config = json.dumps(template_data.schedule_config)
    if {"fifth_week_user_id", "fifth_week_callsign"} & template_data.model_fields_set:
        # Setting either replaces the 5th-week operator; both empty clears it.
        if template_data.fifth_week_user_id is None and not template_data.fifth_week_callsign:
            template.fifth_week_user_id = None
            template.fifth_week_callsign = None
        else:
            person = await resolve_person(db, template_data.fifth_week_user_id, template_data.fifth_week_callsign)
            template.fifth_week_user_id = person.user_id
            template.fifth_week_callsign = person.callsign
    if template_data.ics309_enabled is not None:
        template.ics309_enabled = template_data.ics309_enabled
    if template_data.ics309_hide_muted_stations is not None:
        template.ics309_hide_muted_stations = template_data.ics309_hide_muted_stations
    if template_data.propagation_logging_enabled is not None:
        template.propagation_logging_enabled = template_data.propagation_logging_enabled
    if template_data.self_can_hear_enabled is not None:
        template.self_can_hear_enabled = template_data.self_can_hear_enabled
    if template_data.traffic_enabled is not None:
        template.traffic_enabled = template_data.traffic_enabled
    # model_fields_set for all three: clearing a restriction (null/empty list)
    # or clearing a stored strip template are meaningful edits, not "unset".
    if 'coverage_excluded_frequency_ids' in template_data.model_fields_set:
        template.coverage_excluded_frequency_ids = (
            json.dumps(template_data.coverage_excluded_frequency_ids) if template_data.coverage_excluded_frequency_ids else None
        )
    # null resets to "never set up" (today's email); [] turns every optional
    # section off, so it is stored as "[]", not folded into null.
    if 'report_sections' in template_data.model_fields_set:
        template.report_sections = dump_sections(template_data.report_sections)
    if 'traffic_form_types' in template_data.model_fields_set:
        template.traffic_form_types = (
            json.dumps(template_data.traffic_form_types) if template_data.traffic_form_types else None
        )
    if 'traffic_strip_form_type' in template_data.model_fields_set:
        template.traffic_strip_form_type = template_data.traffic_strip_form_type
    if 'traffic_strip_template' in template_data.model_fields_set:
        template.traffic_strip_template = template_data.traffic_strip_template
    if template_data.mobile_priority_sort is not None:
        template.mobile_priority_sort = template_data.mobile_priority_sort
    if 'chat_grace_period_minutes' in template_data.model_fields_set:
        template.chat_grace_period_minutes = template_data.chat_grace_period_minutes
    if template_data.self_checkin_enabled is not None:
        template.self_checkin_enabled = template_data.self_checkin_enabled
    # model_fields_set, not "is not None": null is the meaningful "disabled" value
    if 'auto_lobby_minutes' in template_data.model_fields_set:
        template.auto_lobby_minutes = template_data.auto_lobby_minutes
    if 'auto_close_after_minutes' in template_data.model_fields_set:
        template.auto_close_after_minutes = template_data.auto_close_after_minutes
    if template_data.topic_of_week_enabled is not None:
        template.topic_of_week_enabled = template_data.topic_of_week_enabled
    if template_data.poll_enabled is not None:
        template.poll_enabled = template_data.poll_enabled
    if template_data.authenticated is not None:
        template.authenticated = template_data.authenticated
    if template_data.participants_only is not None:
        template.participants_only = template_data.participants_only
    if template_data.team_only is not None:
        template.team_only = template_data.team_only
    # The switch and the team are both settled by now, whichever was sent.
    check_team_only(template)
    if template_data.ics205_enabled is not None:
        template.ics205_enabled = template_data.ics205_enabled
    if 'ics205_special_instructions' in template_data.model_fields_set:
        template.ics205_special_instructions = template_data.ics205_special_instructions
    # What a skipped date does to the NCS rotation. The time 'wait' was chosen
    # is kept: only skipped dates from then on hold the rotation, so the
    # switch itself never moves anyone's date (services/skip_dates.py).
    skip_mode_changed = (
        template_data.rotation_skip_mode is not None
        and template_data.rotation_skip_mode != (template.rotation_skip_mode or 'sit_out')
    )
    if skip_mode_changed:
        record_schedule_event(db, "schedule.rotation_skip_mode_changed", current_user, template,
                              details={"from": template.rotation_skip_mode or 'sit_out',
                                       "to": template_data.rotation_skip_mode})
        template.rotation_skip_mode = template_data.rotation_skip_mode
        template.rotation_skip_mode_since = (
            datetime.utcnow() if template_data.rotation_skip_mode == 'wait' else None
        )

    # Update owner if provided (owner/admin/co-manager can transfer ownership)
    if template_data.owner_id is not None and template_data.owner_id != template.owner_id:
        if not await may_administer_schedule(db, template, current_user):
            raise HTTPException(
                status_code=403,
                detail="Only the schedule owner, a co-manager, or an admin can transfer ownership",
            )

        # Verify new owner exists
        new_owner_result = await db.execute(select(User).where(User.id == template_data.owner_id))
        new_owner = new_owner_result.scalar_one_or_none()
        if not new_owner:
            raise HTTPException(status_code=404, detail="New owner not found")
        old_owner = (await db.execute(select(User).where(User.id == template.owner_id))).scalar_one_or_none()
        record_schedule_event(db, "schedule.manager_changed", current_user, template, subject=new_owner,
                              details={"from": user_label(old_owner), "to": user_label(new_owner)})
        template.owner_id = template_data.owner_id
    
    # Update frequencies if provided
    if template_data.frequency_ids is not None:
        # Remove existing frequencies
        await db.execute(
            delete(net_template_frequencies).where(
                net_template_frequencies.c.template_id == template_id
            )
        )
        # Add new frequencies
        for freq_id in template_data.frequency_ids:
            await db.execute(
                net_template_frequencies.insert().values(
                    template_id=template_id,
                    frequency_id=freq_id
                )
            )
    # Replace the plan when one was sent, and drop lines for any frequency
    # the schedule no longer uses either way.
    if template_data.channel_plan is not None or template_data.frequency_ids is not None:
        if template_data.frequency_ids is not None:
            selected = await _existing_frequency_ids(db, template_data.frequency_ids)
        else:
            selected = (await db.execute(
                select(net_template_frequencies.c.frequency_id)
                .where(net_template_frequencies.c.template_id == template_id)
            )).scalars().all()
        apply_channel_plan(template, template_data.channel_plan, selected)
    
    await db.commit()
    if skip_mode_changed:
        await resync_pending_duty_ncs(db, template_id, background_tasks)
    
    # Reload with frequencies
    result = await db.execute(
        select(NetTemplate)
        .options(
            selectinload(NetTemplate.frequencies),
            selectinload(NetTemplate.fifth_week_user),
        )
        .where(NetTemplate.id == template_id)
    )
    template = result.scalar_one()
    
    # Get subscriber count
    count_result = await db.execute(
        select(func.count(NetTemplateSubscription.id))
        .where(NetTemplateSubscription.template_id == template_id)
    )
    subscriber_count = count_result.scalar() or 0
    
    # Check if current user is subscribed
    subscription_result = await db.execute(
        select(NetTemplateSubscription)
        .where(
            NetTemplateSubscription.template_id == template_id,
            NetTemplateSubscription.user_id == current_user.id
        )
    )
    is_subscribed = subscription_result.scalar_one_or_none() is not None

    # can_manage/can_create_net are unconditionally True -- the permission
    # check above already required it to reach here, and that check is
    # admin-bypassable, so is_owner_or_staff still needs computing for real
    # rather than assumed true (an admin editing a template they aren't
    # actually owner/staff of is exactly the case this field exists for).
    is_owner_or_staff = await check_template_staff_access(db, template, current_user)
    return NetTemplateResponse.from_orm(template, team=await visible_activity_team(db, template, current_user), subscriber_count=subscriber_count, is_subscribed=is_subscribed, can_manage=True, can_create_net=True, is_owner_or_staff=is_owner_or_staff, signed_in=True, is_owner_or_co_manager=await is_owner_or_co_manager(db, template, current_user))


@router.post("/{template_id}/logo", response_model=NetTemplateResponse)
async def upload_template_logo(
    template_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload this schedule's logo image. Replaces any existing upload and
    seeds Net.logo_url for nets created from this schedule going forward.
    Accepted: PNG, JPEG, WebP. Max 2 MB. Resized to 256x256 max."""
    result = await db.execute(select(NetTemplate).where(NetTemplate.id == template_id))
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    if not await check_template_permission(db, template, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to update this template")

    if file.content_type not in TEMPLATE_LOGO_ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Unsupported image type. Use PNG, JPEG, or WebP.")

    file_bytes = await file.read()
    if len(file_bytes) > TEMPLATE_LOGO_MAX_BYTES:
        raise HTTPException(status_code=400, detail="Image too large (max 2 MB).")

    try:
        pil_image = Image.open(BytesIO(file_bytes))
        pil_image.load()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid or corrupt image.") from exc

    dest = save_resized_logo(pil_image, NET_LOGO_DIR, TEMPLATE_LOGO_MAX_DIM)

    # Nets already made from this schedule keep the logo they had: they point
    # at the old file, which release_logo leaves in place while they do.
    previous = template.logo_url
    template.logo_url = logo_url_for(dest)
    await db.commit()
    if previous != template.logo_url:
        await release_logo(db, previous)
    result = await db.execute(
        select(NetTemplate)
        .options(selectinload(NetTemplate.frequencies), selectinload(NetTemplate.fifth_week_user))
        .where(NetTemplate.id == template.id)
    )
    template = result.scalar_one()
    return NetTemplateResponse.from_orm(template, signed_in=True)


@router.delete("/{template_id}/logo", response_model=NetTemplateResponse)
async def delete_template_logo(
    template_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove this schedule's uploaded logo."""
    result = await db.execute(select(NetTemplate).where(NetTemplate.id == template_id))
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    if not await check_template_permission(db, template, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to update this template")

    # Nets already made from this schedule still point at this file, so it
    # is only deleted once nothing does (services/net_logos.py).
    previous = template.logo_url
    template.logo_url = None
    await db.commit()
    await release_logo(db, previous)
    result = await db.execute(
        select(NetTemplate)
        .options(selectinload(NetTemplate.frequencies), selectinload(NetTemplate.fifth_week_user))
        .where(NetTemplate.id == template.id)
    )
    template = result.scalar_one()
    return NetTemplateResponse.from_orm(template, signed_in=True)


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a template"""
    result = await db.execute(
        select(NetTemplate).where(NetTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    # Deletion is restricted to owner/co-manager/admin.
    # Active staff and NCS rotation members can manage schedule settings
    # but should not be able to permanently destroy a schedule.
    if not await may_administer_schedule(db, template, current_user):
        raise HTTPException(status_code=403, detail="Only the schedule owner, a co-manager, or an admin can delete a schedule")
    
    record_schedule_event(db, "schedule.deleted", current_user, template)
    await db.delete(template)
    await db.commit()


# ========== MERGE TEMPLATES ==========


