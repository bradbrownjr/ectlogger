"""A member's own sign-up for a team's texts (app/teams/texting.py).

Every route is about the signed-in person's own record: there is no member id
in any of them, so nobody, an administrator included, can agree for someone else.
A text is sent only after the transaction that counted it has ended.
"""
from fastapi import APIRouter, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app import schemas as S
from app.models import TeamMembership
from app.routers.teams_core import Db, SignedIn, _team_for
from app.services import texting as X
from app.teams import access as A
from app.teams import texting as TX

router = APIRouter()
_limiter = Limiter(key_func=get_remote_address, key_style="endpoint")
MINE = "/{team_id}/texting/mine"


async def _send(db, prepared):
    message_id, account, number, words = prepared
    result = await X.send(account, number, words, message_id)
    await X.finish(db, message_id, result)
    return result


async def _welcome(db, team_id, user):
    """Best effort: the sign-up already stands."""
    team, _ = await _team_for(db, team_id, user, A.may_read_own_texting, write=True)
    prepared = await TX.start_welcome(db, team, user)
    await db.commit()
    if prepared:
        await _send(db, prepared)


async def _answer(db, team_id, user):
    team, access = await _team_for(db, team_id, user, A.may_read_own_texting)
    return await TX.status(db, team, access, user)


@router.get(MINE, response_model=S.OwnTexting)
async def own_texting(team_id: int, db: Db, user: SignedIn):
    """Whether this team offers texts, the words to agree to, and where the
    viewer's own sign-up stands."""
    return await _answer(db, team_id, user)


@router.put(MINE, response_model=S.OwnTexting)
async def agree_to_texts(team_id: int, data: S.AgreeToTexts, db: Db, user: SignedIn):
    """Agree, with the number and the version of the words that were shown."""
    team, access = await _team_for(db, team_id, user, A.may_read_own_texting, write=True)
    membership = await db.get(TeamMembership, access.membership_id)
    welcome = await TX.agree(db, team, access, user, membership, data.number, data.notice_version)
    await db.commit()
    if welcome:
        await _welcome(db, team_id, user)
    return await _answer(db, team_id, user)


@router.delete(MINE, response_model=S.OwnTexting)
async def stop_texts(team_id: int, db: Db, user: SignedIn):
    """Take the agreement back. Works whether or not the team still offers texts."""
    team, access = await _team_for(db, team_id, user, A.may_read_own_texting, write=True)
    await TX.stop(db, team, user, await db.get(TeamMembership, access.membership_id))
    await db.commit()
    return await _answer(db, team_id, user)


@router.post(MINE + "/code", response_model=S.OwnTexting)
@_limiter.limit("10/minute")
async def send_code(request: Request, team_id: int, db: Db, user: SignedIn):
    """Text a code to the number. 502 when Twilio refused it; when nothing came
    back the code may still arrive, so the page asks for it either way."""
    team, access = await _team_for(db, team_id, user, A.may_read_own_texting, write=True)
    prepared = await TX.start_code(db, team, access, user)
    await db.commit()
    result = await _send(db, prepared)
    if result.status == "failed":
        if result.error_code == X.OPTED_OUT:
            raise HTTPException(409, "This phone replied STOP to ECTLogger. Text START to "
                                     f"{prepared[1].from_number} from it, then ask for a code again.")
        raise HTTPException(502, X.REFUSED.get(result.error_code, "The text couldn't be sent. Try again later."))
    return await _answer(db, team_id, user)


@router.post(MINE + "/confirm", response_model=S.OwnTexting)
@_limiter.limit("20/minute")
async def confirm_number(request: Request, team_id: int, data: S.ConfirmTextCode, db: Db, user: SignedIn):
    """Confirm the number with the code that was texted to it."""
    team, access = await _team_for(db, team_id, user, A.may_read_own_texting, write=True)
    outcome = await TX.confirm_code(db, team, access, user, data.code)
    await db.commit()
    if outcome == "wrong":
        raise HTTPException(422, "That code isn't right. Check the text and try again.")
    if outcome == "confirmed":
        await _welcome(db, team_id, user)
    return await _answer(db, team_id, user)
