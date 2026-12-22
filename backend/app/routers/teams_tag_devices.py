"""Manage > Sign-in tablets: a team administrator pairs, renames and revokes
them. What a tablet itself may call is routers/tablet.py."""
from fastapi import APIRouter, Response

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A
from app.teams import tag_devices as devices

router = APIRouter(prefix="/{team_id}/tag-devices")


@router.get("", response_model=S.TeamTagDeviceList)
async def list_devices(team_id: int, db: Db, user: Viewer):
    """The team's paired tablets. Revoked ones are only in the history."""
    _, access = await _team_for(db, team_id, user, A.may_manage_tag_devices)
    return await devices.list_devices(db, access)


@router.post("/code", response_model=S.TeamTagDeviceCodeResponse, status_code=201)
async def make_code(team_id: int, data: S.TeamTagDeviceName, response: Response, db: Db, user: Viewer):
    """A pairing code for a tablet of this name. It replaces the last one."""
    _, access = await _team_for(db, team_id, user, A.may_manage_tag_devices, write=True)
    result = await devices.make_code(db, access, user, data.name)
    await db.commit()
    response.headers["Cache-Control"] = "private, no-store"
    return result


@router.patch("/{device_id}", response_model=S.TeamTagDeviceResponse)
async def rename_device(team_id: int, device_id: int, data: S.TeamTagDeviceName, db: Db, user: Viewer):
    """Rename a tablet. Entries already made there show the new name."""
    _, access = await _team_for(db, team_id, user, A.may_manage_tag_devices, write=True)
    result = await devices.rename(db, access, user, device_id, data.name)
    await db.commit()
    return result


@router.post("/{device_id}/revoke", status_code=204)
async def revoke_device(team_id: int, device_id: int, db: Db, user: Viewer):
    """The tablet's next request is refused. It can't be undone: pair again."""
    _, access = await _team_for(db, team_id, user, A.may_manage_tag_devices, write=True)
    await devices.revoke(db, access, user, device_id)
    await db.commit()
