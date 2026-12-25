"""Private team activities and their tag boards. Team history and each change
commit together. Only the people route returns names of participants."""
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A
from app.teams import activity_records as records
from app.teams import library as L
from app.teams import meetings
from app.teams import service_requests, training_sessions
from app.teams import tag_boards as boards
from app.teams.history import record_team_history

router = APIRouter(prefix="/{team_id}/tag-boards")


async def _board_for(db, team_id, board_id, user, *, write=False):
    team, access = await _team_for(db, team_id, user, A.may_see_tag_boards, write=write)
    return access, await boards.get_board(db, team.id, board_id)


async def _commit_and_broadcast(db, board, *, left=None, meetings=False, **change):
    """Use ConnectionManager's targeted delivery, as for restricted net chat.
    Prepare under the team lock. No socket I/O until the lock is released.
    left: the (board, row) that changed at another activity with this one.
    meetings: the other open meetings may show something else about the tablets."""
    from app.main import tag_board_manager, tag_list_manager

    team_id = board.team_id
    changes = [(board, change)]
    if left is not None:
        changes.append((left[0], dict(row=left[1])))
    if meetings:
        changes += [(other, {}) for other in await boards.open_meetings(db, team_id) if other.id != board.id]
    updates = []
    for item, what in changes:
        audience = tag_board_manager.get_online_users(item.id)
        if audience:
            updates.append((item.id, await boards.live_updates(db, item, audience, **what)))
    await db.commit()
    timestamp = datetime.now(timezone.utc).isoformat()
    for board_id, messages in updates:
        for user_id, payload in messages.items():
            await tag_board_manager.broadcast(
                dict(payload, timestamp=timestamp), board_id, only_for_user_ids={user_id})
    # Carries nothing: each list is read again by whoever has it open.
    await tag_list_manager.broadcast(dict(type="tag_boards_changed", timestamp=timestamp), team_id)


# ========== BOARD READS ==========

@router.get("", response_model=S.TeamTagBoardList, response_model_exclude_unset=True)
async def list_boards(team_id: int, db: Db, user: Viewer):
    """Board headers, newest first, and whether this viewer may open one."""
    _, access = await _team_for(db, team_id, user, A.may_see_tag_boards)
    return await boards.list_boards(db, access)


@router.get("/meeting-options", response_model=S.TeamMeetingOptions)
async def meeting_options(team_id: int, db: Db, user: Viewer, name: str | None = Query(None, max_length=200),
                          kind: S.ActivityKind = "meeting", board_id: int | None = None):
    """What the last meeting of this name can lend a new one. Also who can be
    listed at it, for someone who may type attendance in."""
    _, access = await _team_for(db, team_id, user, A.may_see_tag_boards)
    board = await boards.get_board(db, team_id, board_id) if board_id is not None else None
    return await meetings.options(db, access, name, kind, board)


@router.get("/training-options", response_model=S.ActivityTrainingChoices)
async def training_options(team_id: int, db: Db, user: Viewer):
    """Courses and member trainers for the activity form."""
    _, access = await _team_for(db, team_id, user, A.may_see_tag_boards)
    return await training_sessions.choices(db, access)


@router.get("/{board_id}/training-credit", response_model=S.ActivityCreditOptions)
async def training_credit_options(team_id: int, board_id: int, db: Db, user: Viewer):
    """List attendance and courses for staff awarding credit."""
    access, board = await _board_for(db, team_id, board_id, user)
    return await training_sessions.options(db, access, board)


@router.post("/{board_id}/training-credit", response_model=S.ActivityCreditSummary)
async def give_training_credit(team_id: int, board_id: int, data: S.ActivityCreditInput, db: Db, user: Viewer):
    """Give checked credit for the selected people and courses."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result = await training_sessions.give_credit(db, access, board, user, data)
    await _commit_and_broadcast(db, board)
    return result


@router.get("/{board_id}/code", response_model=S.TeamTagBoardCode)
async def board_code(team_id: int, board_id: int, db: Db, user: Viewer):
    """An open activity's address and its QR code. Reading either tags nobody."""
    access, board = await _board_for(db, team_id, board_id, user)
    return meetings.board_code(access, board)


@router.get("/{board_id}/header", response_model=S.TeamTagBoardHeader, response_model_exclude_unset=True)
async def board_header(team_id: int, board_id: int, db: Db, user: Viewer):
    """Poll the header and actions without reading people or places."""
    access, board = await _board_for(db, team_id, board_id, user)
    return await boards.header(db, access, board)


@router.get("/{board_id}", response_model=S.TeamTagBoardResponse)
async def board_detail(team_id: int, board_id: int, db: Db, user: Viewer):
    """Visits, keeper handovers and available people for the two pickers."""
    access, board = await _board_for(db, team_id, board_id, user)
    return await boards.board_detail(db, access, board)


# ========== BOARD WRITES ==========

@router.post("", response_model=S.TeamTagBoardHeader, status_code=201)
async def open_board(team_id: int, data: S.TeamTagBoardOpen, db: Db, user: Viewer):
    """Start an activity. A conflict lists the open ones missing from seen_open_ids."""
    _, access = await _team_for(db, team_id, user, A.may_open_tag_board, write=True)
    board = await boards.open_board(db, access, user, data)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board, meetings=True)
    return result


@router.put("/{board_id}/kind", response_model=S.TeamTagBoardHeader)
async def change_kind(team_id: int, board_id: int, data: S.TeamActivityKindChange, db: Db, user: Viewer):
    """Correct what an activity was started as."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    await boards.change_kind(db, access, board, user, data)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board, meetings=True, reload=True)
    return result


@router.put("/{board_id}/request", response_model=S.TeamTagBoardResponse)
async def record_request(team_id: int, board_id: int, data: S.ServiceRequestFields, db: Db, user: Viewer):
    """Record who asked for the team at an activation or a drill and who
    authorized it, open or closed. It changes nothing else about the activity."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    if not A.may_record_activity_request(access, board):
        raise HTTPException(403, "You do not have permission to change this activity.")
    if await service_requests.save_request(db, team_id, data, user, board_id=board.id):
        record_team_history(db, team_id, "team.activity_request_recorded", user, details={"board_id": board.id})
        await _commit_and_broadcast(db, board, reload=True)
    return await boards.board_detail(db, access, board)


@router.post("/{board_id}/tablets", response_model=S.TeamTagBoardHeader)
async def show_on_tablets(team_id: int, board_id: int, db: Db, user: Viewer):
    """The team's sign-in tablets show this meeting until it closes."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    await boards.choose_tablet_meeting(db, access, board, user)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board, meetings=True)
    return result


@router.post("/{board_id}/handover", response_model=S.TeamTagBoardHeader, response_model_exclude_unset=True)
async def handover(team_id: int, board_id: int, data: S.TeamTagBoardHandover, db: Db, user: Viewer):
    """Record the next keeper and briefing. Return the outgoing viewer's header."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    transfer = await boards.handover(db, access, board, user, data)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board, handover=transfer)
    return result


@router.post("/{board_id}/close", response_model=S.TeamTagBoardHeader)
async def close_board(team_id: int, board_id: int, data: S.TeamTagBoardClose, db: Db, user: Viewer):
    """Acknowledge every outstanding membership ID or receive the current list."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    await boards.close_board(db, access, board, user, data)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board, meetings=True)
    return result


@router.post("/{board_id}/roll-call", response_model=S.TeamTagBoardHeader)
async def start_roll_call(team_id: int, board_id: int, db: Db, user: Viewer):
    """Ask everyone still on the board to answer. The rows show who has not."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    await boards.start_roll_call(db, access, board, user)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board)
    return result


@router.post("/{board_id}/roll-call/end", response_model=S.TeamTagBoardHeader)
async def end_roll_call(team_id: int, board_id: int, db: Db, user: Viewer):
    """End the roll call and record who never answered."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    await boards.end_roll_call(db, access, board, user)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board)
    return result


@router.post("/{board_id}/roll-call/cancel", response_model=S.TeamTagBoardHeader)
async def cancel_roll_call(team_id: int, board_id: int, db: Db, user: Viewer):
    """Stop a roll call and record nothing about whoever hasn't answered."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    await boards.cancel_roll_call(db, access, board, user)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board)
    return result


@router.post("/{board_id}/guests", response_model=S.TeamTagPerson, status_code=201)
async def add_guest(team_id: int, board_id: int, data: S.TeamTagGuest, db: Db, user: Viewer):
    """Create an external membership and return its identity for assisted tagging. A name or
    callsign on the roster is refused with on_roster until not_on_roster says it is someone else."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result = await boards.add_guest(db, access, board, user, data)
    await _commit_and_broadcast(db, board)
    return result


# ========== MEETINGS ==========

@router.post("/meetings", response_model=S.TeamTagBoardHeader, status_code=201)
async def log_meeting(team_id: int, data: S.TeamMeetingLog, db: Db, user: Viewer):
    """Record an activity that is over. An open board is not affected."""
    _, access = await _team_for(db, team_id, user, A.may_log_meeting, write=True)
    board = await meetings.log_meeting(db, access, user, data)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board)
    return result


async def _meeting_changed(db, access, board):
    """Several rows changed, or none: watchers read the board again."""
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board, reload=True)
    return result


@router.put("/{board_id}/meeting", response_model=S.TeamTagBoardHeader)
async def edit_meeting(team_id: int, board_id: int, data: S.TeamMeetingDetails, db: Db, user: Viewer):
    """Replace a meeting's purposes and notes, before or after it closes."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    await meetings.edit_meeting(db, access, board, user, data)
    return await _meeting_changed(db, access, board)


@router.post("/{board_id}/everyone-out", response_model=S.TeamTagBoardHeader)
async def everyone_out(team_id: int, board_id: int, data: S.TeamTagEveryoneOut, db: Db, user: Viewer):
    """Tag out everyone who is in at a meeting. The board stays open."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    await meetings.everyone_out(db, access, board, user, data)
    return await _meeting_changed(db, access, board)


@router.post("/{board_id}/attendees", response_model=S.TeamTagBoardHeader)
async def add_attendees(team_id: int, board_id: int, data: S.TeamMeetingAttendees, db: Db, user: Viewer):
    """Add people left out when the meeting was logged."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    await meetings.add_attendees(db, access, board, user, data)
    return await _meeting_changed(db, access, board)


@router.post("/{board_id}/claims", response_model=S.TeamTagBoardHeader, status_code=201)
async def claim_attendance(team_id: int, board_id: int, data: S.TeamTagClaimRequest, db: Db, user: Viewer):
    """Record the viewer's own "I was there" for the keeper to confirm."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    row = await meetings.claim(db, access, board, user, data)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board, row=row)
    return result


@router.post("/{board_id}/tags/{member_tag_id}/confirm", response_model=S.TeamMemberTagResponse)
async def confirm_attendance(team_id: int, board_id: int, member_tag_id: int, data: S.TeamTagVersion, db: Db,
                             user: Viewer):
    """Accept an "I was there". From now on it counts like any other visit."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result = await meetings.confirm(db, access, board, user, member_tag_id, data)
    await _commit_and_broadcast(db, board, row=result)
    return result


@router.post("/{board_id}/tags/{member_tag_id}/attendee-out", response_model=S.TeamMemberTagResponse)
async def tag_out_attendee(team_id: int, board_id: int, member_tag_id: int, data: S.TeamTagVersion, db: Db,
                           user: Viewer):
    """One attendee records that another has just left. It takes no other detail."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result = await meetings.tag_out_attendee(db, access, board, user, member_tag_id, data)
    await _commit_and_broadcast(db, board, row=result)
    return result


# ========== NOTES AND AFTER-ACTION REPORT ==========

@router.put("/{board_id}/notes", response_model=S.TeamTagBoardHeader)
async def save_notes(team_id: int, board_id: int, data: S.TeamActivityNotes, db: Db, user: Viewer):
    """Replace the activity's notes, before or after it closes. Every teammate may read them."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    await records.save_notes(db, access, board, user, data)
    return await _meeting_changed(db, access, board)


@router.put("/{board_id}/after-action", response_model=S.TeamTagBoardHeader)
async def save_report(team_id: int, board_id: int, data: S.TeamActivityReport, db: Db, user: Viewer):
    """Replace the after-action report. Every teammate may read it."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    await records.save_report(db, access, board, user, data)
    return await _meeting_changed(db, access, board)


@router.post("/{board_id}/files", response_model=S.TeamTagBoardHeader, status_code=201)
async def add_file(team_id: int, board_id: int, db: Db, user: Viewer, section: Annotated[S.ActivityRecordSection, Form()],
                   file: Annotated[UploadFile, File(description="PDF, office document, text file or image, 20 MB at most")]):
    """Attach a file to the notes or the after-action report."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    pending = await records.add_file(db, access, board, user, section, file)
    try:
        # In place before the row is, so a committed row always has its file.
        pending.keep()
        return await _meeting_changed(db, access, board)
    except BaseException:
        pending.final.unlink(missing_ok=True)
        raise


@router.get("/{board_id}/files/{file_id}")
async def read_file(team_id: int, board_id: int, file_id: int, db: Db, user: Viewer):
    """Download one attached file."""
    access, board = await _board_for(db, team_id, board_id, user)
    row = await records.get_file(db, access, board, file_id)
    path = L.file_path(team_id, row.stored_name, L.ACTIVITY_FILE_DIR)
    if not path.is_file():
        raise HTTPException(404, "File not found.")
    return FileResponse(path, media_type=row.content_type, headers={
        "Content-Disposition": L.content_disposition(row.file_name), "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"})


@router.delete("/{board_id}/files/{file_id}", response_model=S.TeamTagBoardHeader)
async def remove_file(team_id: int, board_id: int, file_id: int, db: Db, user: Viewer):
    """Remove an attached file for good."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    path = await records.remove_file(db, access, board, user, file_id)
    result = await _meeting_changed(db, access, board)
    L.remove_files([path])
    return result


# ========== VISITS ==========

@router.post("/{board_id}/tags", response_model=S.TeamMemberTagResponse)
async def change_tag(team_id: int, board_id: int, data: S.TeamMemberTagChange, db: Db, user: Viewer):
    """Record En route, Tag in, a move or Tag out and return the visit. For
    someone open at another activity the conflict describes it, and the same
    request with its reference as moving_from tags them out there as well."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result, left = await boards.change_tag(db, access, board, user, data)
    await _commit_and_broadcast(db, board, row=result, left=left)
    return result


@router.patch("/{board_id}/tags/{member_tag_id}", response_model=S.TeamMemberTagResponse)
async def edit_tag(team_id: int, board_id: int, member_tag_id: int, data: S.TeamMemberTagEdit, db: Db, user: Viewer):
    """Correct reported fields at this version and return the visit."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result = await boards.correct_tag(db, access, board, user, member_tag_id, data)
    await _commit_and_broadcast(db, board, row=result)
    return result


@router.get("/{board_id}/tags/{member_tag_id}/after-void", response_model=S.TeamTagAfterVoid)
async def after_void(team_id: int, board_id: int, member_tag_id: int, db: Db, user: Viewer):
    """Where striking this visit would leave the person, for the dialog that asks."""
    access, board = await _board_for(db, team_id, board_id, user)
    return await boards.after_void(db, access, board, member_tag_id)


@router.post("/{board_id}/tags/{member_tag_id}/void", response_model=S.TeamMemberTagVoided)
async def void_tag(team_id: int, board_id: int, member_tag_id: int, data: S.TeamMemberTagVoid, db: Db, user: Viewer):
    """Strike an incorrect visit with a reason and return the retained row. One
    that began as a move puts the person back where they were (after_void)."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result, back, files = await boards.void_tag(db, access, board, user, member_tag_id, data)
    await _commit_and_broadcast(db, board, row=result, left=back)
    L.remove_files(files)
    return result


@router.post("/{board_id}/tags/{member_tag_id}/heard", response_model=S.TeamMemberTagResponse)
async def mark_heard(team_id: int, board_id: int, member_tag_id: int, data: S.TeamMemberTagHeard, db: Db, user: Viewer):
    """Record "I'm OK" (channel self) or how the keeper heard from the person."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result = await boards.mark_heard(db, access, board, user, member_tag_id, data)
    await _commit_and_broadcast(db, board, row=result)
    return result
