"""Private team Tag Board REST endpoints. Team history and each change
commit together. Only the people route returns names of participants."""
from datetime import datetime, timezone

from fastapi import APIRouter

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A
from app.teams import tag_boards as boards

router = APIRouter(prefix="/{team_id}/tag-boards")


async def _board_for(db, team_id, board_id, user, *, write=False):
    team, access = await _team_for(db, team_id, user, A.may_see_tag_boards, write=write)
    return access, await boards.get_board(db, team.id, board_id)


async def _commit_and_broadcast(db, board, **change):
    """Use ConnectionManager's targeted delivery, as for restricted net chat.
    Prepare under the team lock. No socket I/O until the lock is released."""
    from app.main import tag_board_manager

    board_id = board.id
    audience = tag_board_manager.get_online_users(board_id)
    updates = await boards.live_updates(db, board, audience, **change) if audience else {}
    await db.commit()
    timestamp = datetime.now(timezone.utc).isoformat()
    for user_id, payload in updates.items():
        await tag_board_manager.broadcast(
            dict(payload, timestamp=timestamp), board_id, only_for_user_ids={user_id})


# ========== BOARD READS ==========

@router.get("", response_model=S.TeamTagBoardList, response_model_exclude_unset=True)
async def list_boards(team_id: int, db: Db, user: Viewer):
    """Board headers, newest first, and whether this viewer may open one."""
    _, access = await _team_for(db, team_id, user, A.may_see_tag_boards)
    return await boards.list_boards(db, access)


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
    """Open a named board. A conflict returns the existing board ID."""
    _, access = await _team_for(db, team_id, user, A.may_open_tag_board, write=True)
    board = await boards.open_board(db, access, user, data)
    result = await boards.header(db, access, board)
    await _commit_and_broadcast(db, board)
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
    await _commit_and_broadcast(db, board)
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


@router.post("/{board_id}/guests", response_model=S.TeamTagPerson, status_code=201)
async def add_guest(team_id: int, board_id: int, data: S.TeamTagGuest, db: Db, user: Viewer):
    """Create an external membership and return its identity for assisted tagging."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result = await boards.add_guest(db, access, board, user, data)
    await _commit_and_broadcast(db, board)
    return result


# ========== VISITS ==========

@router.post("/{board_id}/tags", response_model=S.TeamMemberTagResponse)
async def change_tag(team_id: int, board_id: int, data: S.TeamMemberTagChange, db: Db, user: Viewer):
    """Record En route, Tag in, a move or Tag out and return the visit."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result = await boards.change_tag(db, access, board, user, data)
    await _commit_and_broadcast(db, board, row=result)
    return result


@router.patch("/{board_id}/tags/{member_tag_id}", response_model=S.TeamMemberTagResponse)
async def edit_tag(team_id: int, board_id: int, member_tag_id: int, data: S.TeamMemberTagEdit, db: Db, user: Viewer):
    """Correct reported fields at this version and return the visit."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result = await boards.correct_tag(db, access, board, user, member_tag_id, data)
    await _commit_and_broadcast(db, board, row=result)
    return result


@router.post("/{board_id}/tags/{member_tag_id}/void", response_model=S.TeamMemberTagResponse)
async def void_tag(team_id: int, board_id: int, member_tag_id: int, data: S.TeamMemberTagVoid, db: Db, user: Viewer):
    """Strike an incorrect visit with a reason and return the retained row."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result = await boards.correct_tag(db, access, board, user, member_tag_id, data, void=True)
    await _commit_and_broadcast(db, board, row=result)
    return result


@router.post("/{board_id}/tags/{member_tag_id}/heard", response_model=S.TeamMemberTagResponse)
async def mark_heard(team_id: int, board_id: int, member_tag_id: int, data: S.TeamMemberTagHeard, db: Db, user: Viewer):
    """Record "I'm OK" (channel self) or how the keeper heard from the person."""
    access, board = await _board_for(db, team_id, board_id, user, write=True)
    result = await boards.mark_heard(db, access, board, user, member_tag_id, data)
    await _commit_and_broadcast(db, board, row=result)
    return result
