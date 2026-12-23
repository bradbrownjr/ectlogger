"""Draft, submit and review team applications."""
import json
from datetime import timedelta

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select

from app import schemas as S
from app.audit import record_event
from app.email.team_applications import send_application_notice
from app.models import TeamApplication, TeamMemberProfile, TeamMembership, User
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams.administrators import administrator_addresses
from app.teams.constants import APPLICATIONS_PER_DAY
from app.teams.history import record_team_history
from app.teams.members import check_version, now, require_stage_rule

router = APIRouter()


def _response(application, *, staff=False):
    answers = json.loads(application.answers)
    # Older drafts may contain values under a section later marked private or skipped.
    for section in answers.values():
        if section.get("state") != "answered":
            section["values"] = {}
    response = {
        "id": application.id, "status": application.status, "answers": answers,
        "data_use_accepted_at": application.data_use_accepted_at, "submitted_at": application.submitted_at,
        "decided_at": application.decided_at, "next_step": application.next_step,
        "next_step_note": application.next_step_note,
        "membership_id": application.membership_id, "created_at": application.created_at,
        "updated_at": application.updated_at, "version": application.version,
    }
    if staff:
        response["decision_note"] = application.decision_note
        response["user_id"] = application.user_id
    return response


def _answered(answers, section):
    item = answers.get(section, {})
    return item.get("values", {}) if item.get("state") == "answered" else {}


def _submit(application, user, accepted):
    answers = json.loads(application.answers)
    about = _answered(answers, "about")
    contact = _answered(answers, "contact")
    if not (about.get("first_name", "").strip() or about.get("last_name", "").strip()):
        raise HTTPException(422, "Enter a name.")
    if not (contact.get("email") or contact.get("phone") or user.email):
        raise HTTPException(422, "Enter a way to reach you.")
    if not about.get("interests", "").strip():
        raise HTTPException(422, "Enter your interests.")
    if not accepted:
        raise HTTPException(422, "Accept the data use statement.")
    application.status = "pending"
    application.data_use_accepted_at = now()
    application.submitted_at = now()


def _applicant_label(user, application):
    """Name and callsign for the reviewers' notice, from the account first."""
    about = _answered(json.loads(application.answers), "about")
    name = user.name or " ".join(p for p in (about.get("first_name"), about.get("last_name")) if p) or None
    if name and user.callsign:
        return f"{name} ({user.callsign})"
    return name or user.callsign


async def _notify_administrators(db, team, application, applicant):
    async for address, unsubscribe_token in administrator_addresses(db, team.id):
        await send_application_notice(address, team, "submitted", applicant=_applicant_label(applicant, application),
                                      unsubscribe_token=unsubscribe_token)


def _require_may_apply(access):
    """Checked again at each submission, under the team write lock: a
    saved draft does not keep its applicant eligible (they may have joined
    the roster since, or the team may have stopped taking applications)."""
    if not A.may_apply(access, access.stage):
        raise HTTPException(403, "You cannot apply to this team.")


async def _check_submission_count(db, team, user):
    """Each submission emails every administrator, and withdrawing one lets
    another be sent, so an account may send only a few a day to a team. A
    submission stays a row of its own after it is withdrawn."""
    sent = await db.scalar(select(func.count()).select_from(TeamApplication).where(
        TeamApplication.team_id == team.id, TeamApplication.user_id == user.id,
        TeamApplication.submitted_at > now() - timedelta(days=1)))
    if sent >= APPLICATIONS_PER_DAY:
        raise HTTPException(429, f"You have applied to this team {APPLICATIONS_PER_DAY} times in the last day. "
                                 "Try again tomorrow.")


async def _own(db, team_id, user, *, write=False):
    team, access = await _team_for(db, team_id, user, write=write)
    application = await db.scalar(select(TeamApplication).where(
        TeamApplication.team_id == team.id, TeamApplication.user_id == (user.id if user else None),
    ).order_by(TeamApplication.id.desc()).limit(1))
    if application is None or not A.may_use_own_application(access, application):
        raise HTTPException(404, "Application not found.")
    return team, access, application


@router.post("/{team_id}/applications", status_code=201, response_model=S.TeamApplicationResponse, response_model_exclude_unset=True)
async def create_application(team_id: int, data: S.TeamApplicationInput, db: Db, user: Viewer):
    """Create a draft or submit a new application."""
    team, access = await _team_for(db, team_id, user, write=True)
    _require_may_apply(access)
    existing = await db.scalar(select(TeamApplication.id).where(
        TeamApplication.team_id == team.id, TeamApplication.user_id == user.id,
        TeamApplication.status.in_(("draft", "pending"))))
    if existing is not None:
        raise HTTPException(409, "You already have an open application.")
    application = TeamApplication(team_id=team.id, user_id=user.id, status="draft",
                                  answers=json.dumps({k: v.model_dump() for k, v in data.answers.items()}),
                                  created_at=now())
    if data.submit:
        await _check_submission_count(db, team, user)
        _submit(application, user, data.data_use_accepted)
    db.add(application)
    await db.flush()
    # A draft is the applicant's alone until they submit it, so only
    # submitting reaches the team's history (see _staff_application).
    if data.submit:
        record_team_history(db, team.id, "application.submitted", user, details={"application_id": application.id})
    await db.commit()
    if data.submit:
        await _notify_administrators(db, team, application, user)
    return _response(application)


@router.get("/{team_id}/applications/mine", response_model=S.TeamApplicationResponse, response_model_exclude_unset=True)
async def get_my_application(team_id: int, db: Db, user: Viewer):
    """Return the caller's latest application."""
    team, access, application = await _own(db, team_id, user)
    await _support_read(db, access, user, team, "own application", A.may_see_public_page)
    return _response(application)


@router.patch("/{team_id}/applications/mine", response_model=S.TeamApplicationResponse, response_model_exclude_unset=True)
async def update_my_application(team_id: int, data: S.TeamApplicationUpdate, db: Db, user: Viewer):
    """Replace a draft's answers at the submitted version."""
    team, access, application = await _own(db, team_id, user, write=True)
    check_version(application, data.version)
    if application.status != "draft":
        raise HTTPException(409, "Only a draft can be changed.")
    if data.submit:
        _require_may_apply(access)
        await _check_submission_count(db, team, user)
    if "answers" in data.model_fields_set:
        answers = json.loads(application.answers)
        answers.update({key: section.model_dump() for key, section in data.answers.items()})
        application.answers = json.dumps(answers)
    application.version += 1
    application.updated_at = now()
    if data.submit:
        _submit(application, user, data.data_use_accepted)
        record_team_history(db, team.id, "application.submitted", user, details={"application_id": application.id})
    await db.commit()
    if data.submit:
        await _notify_administrators(db, team, application, user)
    return _response(application)


@router.post("/{team_id}/applications/mine/submit", response_model=S.TeamApplicationResponse, response_model_exclude_unset=True)
async def submit_my_application(team_id: int, data: S.TeamApplicationSubmit, db: Db, user: Viewer):
    """Submit a draft after accepting the data use statement."""
    team, access, application = await _own(db, team_id, user, write=True)
    check_version(application, data.version)
    if application.status != "draft":
        raise HTTPException(409, "Only a draft can be submitted.")
    _require_may_apply(access)
    await _check_submission_count(db, team, user)
    _submit(application, user, data.data_use_accepted)
    application.version += 1
    application.updated_at = now()
    record_team_history(db, team.id, "application.submitted", user, details={"application_id": application.id})
    await db.commit()
    await _notify_administrators(db, team, application, user)
    return _response(application)


@router.post("/{team_id}/applications/mine/withdraw", response_model=S.TeamApplicationResponse, response_model_exclude_unset=True)
async def withdraw_my_application(team_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Withdraw the caller's draft or pending application."""
    team, _, application = await _own(db, team_id, user, write=True)
    check_version(application, data.version)
    if application.status not in ("draft", "pending"):
        raise HTTPException(409, "This application has already been decided.")
    application.status = "withdrawn"
    application.updated_at = now()
    application.version += 1
    # Withdrawing a draft nobody else saw leaves no trace in the team's history.
    if application.submitted_at is not None:
        record_team_history(db, team.id, "application.withdrawn", user, details={"application_id": application.id})
    await db.commit()
    return _response(application)


@router.get("/{team_id}/applications")
async def list_applications(team_id: int, db: Db, user: Viewer):
    """List pending applications with summary fields and section states."""
    team, access = await _team_for(db, team_id, user, A.may_see_applications)
    applications = (await db.scalars(select(TeamApplication).where(
        TeamApplication.team_id == team.id, TeamApplication.status == "pending",
    ).order_by(TeamApplication.submitted_at, TeamApplication.id))).all()
    result = []
    for application in applications:
        answers = json.loads(application.answers)
        about = _answered(answers, "about")
        result.append({
            "id": application.id,
            "name": " ".join(filter(None, [about.get("first_name"), about.get("last_name")])) or None,
            "interests": about.get("interests"), "submitted_at": application.submitted_at,
            "sections": {key: value["state"] for key, value in answers.items()},
        })
    await _support_read(db, access, user, team, "applications", A.may_see_applications)
    return result


async def _staff_application(db, team_id, application_id, user, *, write=False):
    rule = A.may_review_applications if write else A.may_see_applications
    team, access = await _team_for(db, team_id, user, rule, write=write)
    # Staff never see an application its applicant has not submitted: before
    # that it is a private draft, contact details and all, and they have not
    # yet accepted the data use statement. A withdrawn draft stays private too.
    application = await db.scalar(select(TeamApplication).where(
        TeamApplication.team_id == team.id, TeamApplication.id == application_id,
        TeamApplication.submitted_at.is_not(None)))
    if application is None:
        raise HTTPException(404, "Application not found.")
    return team, access, application


@router.get("/{team_id}/applications/{application_id}", response_model=S.TeamApplicationResponse, response_model_exclude_unset=True)
async def get_application(team_id: int, application_id: int, db: Db, user: Viewer):
    """Return one application to a reviewer."""
    team, access, application = await _staff_application(db, team_id, application_id, user)
    await _support_read(db, access, user, team, "application", A.may_see_applications)
    return _response(application, staff=True)


@router.post("/{team_id}/applications/{application_id}/approve", response_model=S.TeamApplicationResponse, response_model_exclude_unset=True)
async def approve_application(team_id: int, application_id: int, data: S.TeamApplicationApprove, db: Db, user: Viewer):
    """Approve a pending application and create or link the membership."""
    team, access, application = await _staff_application(db, team_id, application_id, user, write=True)
    check_version(application, data.version)
    if application.status != "pending":
        raise HTTPException(409, "This application has already been decided.")
    applicant = await db.get(User, application.user_id) if application.user_id else None
    if applicant is None:
        raise HTTPException(409, "The applicant's account is no longer available.")
    applicant_access = await A.load_team_access(db, team, applicant)
    existing = await db.get(TeamMembership, applicant_access.membership_id) if applicant_access.membership_id else None
    if existing and existing.stage != "external":
        raise HTTPException(409, "This account already has a membership on this team.")
    if data.link_membership_id is not None:
        linked = await db.scalar(select(TeamMembership).where(
            TeamMembership.team_id == team.id, TeamMembership.id == data.link_membership_id))
        if linked is None:
            raise HTTPException(404, "Member not found.")
        if linked.user_id is not None:
            raise HTTPException(409, "This record is already linked to an account.")
        if existing is not None:
            raise HTTPException(409, "This account already has a membership on this team.")
        await require_stage_rule(db, linked, data.stage, access, linking=True)
        member = linked
    elif existing is not None:
        await require_stage_rule(db, existing, data.stage, access)
        member = existing
    else:
        member = TeamMembership(team_id=team.id, created_at=now(), created_by_id=user.id)
        db.add(member)
        await db.flush()
    member.user_id = applicant.id
    member.stage, member.stage_changed_at = data.stage, now()
    member.historical_disposition, member.historical_on = None, None
    member.updated_at = now()
    member.version = (member.version or 1) + 1
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id))
    if profile is None:
        profile = TeamMemberProfile(membership_id=member.id)
        db.add(profile)
    else:
        profile.version += 1
    answers = json.loads(application.answers)
    contact = _answered(answers, "contact")
    participation = _answered(answers, "participation")
    # M3: Copy answered training and stations when those records exist.
    # The record follows the sign-in address only when that is the address they
    # gave. With Contact private, skipped or left without one, the team holds
    # no address rather than one the applicant kept from it.
    email = contact.get("email")
    if email:
        profile.email_mode = "own" if email.lower() != applicant.email.lower() else "account"
        profile.email = email if profile.email_mode == "own" else None
    elif profile.email_mode != "own":
        profile.email_mode, profile.email = "own", None
    # The application asks for a cell phone (it carries "OK to text"). Fill the
    # profile's cell number only when it is empty, never over a number on file.
    if contact.get("phone") and not profile.phone_cell:
        profile.phone_cell = contact["phone"]
    for source, destination in (("ok_to_text", "ok_to_text"), ("ok_to_call", "ok_to_call")):
        if source in contact:
            setattr(profile, destination, contact[source])
    if "deployment" in participation:
        profile.deployment = participation["deployment"]
    if "participation" in participation:
        profile.participation = json.dumps(participation["participation"])
    application.status, application.next_step, application.membership_id = "approved", data.next_step, member.id
    application.next_step_note = data.next_step_note
    application.decided_at, application.decided_by_id, application.updated_at = now(), user.id, now()
    application.version += 1
    record_team_history(db, team.id, "application.approved", user, member,
                        {"application_id": application.id, "next_step": data.next_step,
                         "next_step_note": data.next_step_note})
    record_event(db, "team.application_approved", user, target_type="team", target_id=team.id,
                 target_label=team.name, subject_user_id=applicant.id,
                 details={"application_id": application.id, "membership_id": member.id, "stage": member.stage})
    await db.commit()
    await send_application_notice(applicant.email, team, "approved", next_step=data.next_step,
                                  next_step_note=data.next_step_note,
                                  unsubscribe_token=applicant.unsubscribe_token)
    return _response(application, staff=True)


@router.post("/{team_id}/applications/{application_id}/decline", response_model=S.TeamApplicationResponse, response_model_exclude_unset=True)
async def decline_application(team_id: int, application_id: int, data: S.TeamApplicationDecline, db: Db, user: Viewer):
    """Decline a pending application; the note stays with the staff record."""
    team, _, application = await _staff_application(db, team_id, application_id, user, write=True)
    check_version(application, data.version)
    if application.status != "pending":
        raise HTTPException(409, "This application has already been decided.")
    applicant = await db.get(User, application.user_id) if application.user_id else None
    application.status, application.decision_note = "declined", data.note
    application.decided_at, application.decided_by_id, application.updated_at = now(), user.id, now()
    application.version += 1
    record_team_history(db, team.id, "application.declined", user, details={"application_id": application.id})
    await db.commit()
    if applicant is not None:
        await send_application_notice(applicant.email, team, "declined", unsubscribe_token=applicant.unsubscribe_token)
    return _response(application, staff=True)
