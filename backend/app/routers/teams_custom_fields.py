"""A team's own fields (TEAM-MANAGEMENT-NOTES.md 5.11): define, change,
archive, restore, remove and order them. Values travel on the member
routes (routers/teams_members.py), the roster export and the import.

Who: reading the definitions is access.may_list_custom_fields (staff see
every field with its settings; a member sees the active fields of their own
record's audiences). Every write is access.may_manage_custom_fields, a team
administrator on a team that is not archived; support access never writes.
Each write takes the field's version (the order takes the full list of
active ids) and returns the new state; a stale version is 409.

History rows name the field's label and the settings changed, never a value.
"""
import json

from fastapi import APIRouter, HTTPException

from app import schemas as S
from app.models import TeamCustomField
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams import custom_fields as C
from app.teams.history import record_team_history

router = APIRouter()

SETTINGS = ("label", "help", "kind", "choices", "audience", "editors", "exportable", "contact_detail")


def _response(field, access, in_use=None) -> dict:
    """A definition as this viewer may see it. Staff get every setting, its
    version and whether any record holds a value (which decides whether it
    can be removed or change kind); anyone else what rendering their own
    record needs."""
    result = {
        "id": field.id, "key": field.key, "label": field.label, "help": field.help, "kind": field.kind,
        "choices": C.choices_of(field), "audience": field.audience, "editors": field.editors,
        "sort_order": field.sort_order,
    }
    if A.may_see_custom_field_settings(access):
        result.update(exportable=field.exportable, contact_detail=field.contact_detail,
                      archived=field.archived_at is not None, archived_at=field.archived_at,
                      created_at=field.created_at, updated_at=field.updated_at, version=field.version,
                      in_use=bool(in_use))
    return result


async def _field(db, team, field_id) -> TeamCustomField:
    field = await db.get(TeamCustomField, field_id)
    if field is None or field.team_id != team.id:
        raise HTTPException(404, "Field not found.")
    return field


async def _manage(db, team_id, user):
    return await _team_for(db, team_id, user, A.may_manage_custom_fields, write=True)


def _check_version(field, version):
    if field.version != version:
        raise HTTPException(409, "Someone else changed this field. Reload to see their change.")


def _check_settings(kind, choices, audience, editors):
    """The rules over several settings at once."""
    if kind == "choice":
        if not choices:
            raise HTTPException(422, "Add at least one choice.")
        codes = [c["code"] for c in choices]
        if len(set(codes)) != len(codes):
            raise HTTPException(422, "Give each choice its own code.")
    elif choices:
        raise HTTPException(422, "Only a choice field has choices.")
    if editors == "member" and audience == "staff":
        raise HTTPException(422, "A field the member edits must be one the member can see.")


def _choices(items):
    return [{"code": c.code, "label": c.label.strip()} for c in items]


def _label(text):
    label = (text or "").strip()
    if not label:
        raise HTTPException(422, "Enter a label.")
    return label


@router.get("/{team_id}/custom-fields")
async def list_fields(team_id: int, db: Db, user: Viewer):
    """The team's fields this viewer may see, in display order (active by
    sort_order, then archived): [{id, key, label, help, kind, choices:
    [{code, label}], audience, editors, sort_order}], and for staff also
    {exportable, contact_detail, archived, archived_at, created_at,
    updated_at, version, in_use}."""
    team, access = await _team_for(db, team_id, user, A.may_list_custom_fields)
    fields = [f for f in await C.load_fields(db, team.id) if A.custom_field_listed(access, f)]
    used = await C.fields_in_use(db, [f.id for f in fields]) if A.may_see_custom_field_settings(access) else set()
    # Staff-only fields and settings are the support read, even on a team the
    # administrator has a record on.
    await _support_read(db, access, user, team, "team fields", A.may_see_custom_field_settings)
    return [_response(f, access, f.id in used) for f in fields]


@router.post("/{team_id}/custom-fields", status_code=201)
async def add_field(team_id: int, data: S.TeamCustomFieldCreate, db: Db, user: Viewer):
    """Add a field: {key?, label, help?, kind, choices?, audience, editors,
    exportable, contact_detail}. At most 30 active fields per team. A key
    left out is made from the label. 409 when the key is or was in use."""
    team, access = await _manage(db, team_id, user)
    label = _label(data.label)
    choices = _choices(data.choices)
    _check_settings(data.kind, choices, data.audience, data.editors)
    if await C.active_count(db, team.id) >= C.MAX_FIELDS:
        raise HTTPException(409, f"A team can have up to {C.MAX_FIELDS} fields. Archive one first.")
    key = data.key or C.slug(label)
    if data.key is None:
        # A made-up key takes the first free number, so two "Shirt" fields
        # become shirt and shirt_2.
        base, n = key, 1
        while await C.key_was_used(db, team.id, key):
            n += 1
            key = f"{base[:36]}_{n}"
    elif await C.key_was_used(db, team.id, key):
        raise HTTPException(409, "This key is or was used by another field. Choose another.")
    highest = max((f.sort_order for f in await C.load_fields(db, team.id)), default=-1)
    field = TeamCustomField(team_id=team.id, key=key, label=label, help=(data.help or "").strip() or None,
                            kind=data.kind, choices=json.dumps(choices), audience=data.audience,
                            editors=data.editors, exportable=data.exportable, contact_detail=data.contact_detail,
                            sort_order=highest + 1, created_by_id=user.id, created_at=C.now(), version=1)
    db.add(field)
    await db.flush()
    record_team_history(db, team.id, "custom_field.added", user, None,
                        {"field_id": field.id, "key": field.key, "label": field.label})
    await db.commit()
    return _response(field, access, False)


@router.patch("/{team_id}/custom-fields/{field_id}")
async def update_field(team_id: int, field_id: int, data: S.TeamCustomFieldUpdate, db: Db, user: Viewer):
    """Change the settings sent, at the field's version. The kind changes
    only while no record holds a value; a choice a value uses cannot be
    removed (relabel it, or archive the field). The key never changes."""
    team, access = await _manage(db, team_id, user)
    field = await _field(db, team, field_id)
    _check_version(field, data.version)
    sent = data.model_dump(exclude_unset=True, exclude={"version"})
    for name in ("label", "kind", "audience", "editors", "exportable", "contact_detail"):
        if name in sent and sent[name] is None:
            raise HTTPException(422, f"{name} cannot be empty.")
    new = {
        "label": _label(sent["label"]) if "label" in sent else field.label,
        "help": ((sent["help"] or "").strip() or None) if "help" in sent else field.help,
        "kind": sent.get("kind", field.kind),
        "choices": _choices(data.choices) if data.choices is not None else C.choices_of(field),
        "audience": sent.get("audience", field.audience),
        "editors": sent.get("editors", field.editors),
        "exportable": sent.get("exportable", field.exportable),
        "contact_detail": sent.get("contact_detail", field.contact_detail),
    }
    if new["kind"] != "choice" and data.choices is None:
        new["choices"] = []  # a field moving off "choice" keeps no choices
    _check_settings(new["kind"], new["choices"], new["audience"], new["editors"])
    current = {name: getattr(field, name) for name in SETTINGS}
    current["choices"] = C.choices_of(field)
    changed = [name for name in SETTINGS if new[name] != current[name]]
    if not changed:
        return _response(field, access, await C.field_in_use(db, field.id))
    in_use = await C.field_in_use(db, field.id)
    if "kind" in changed and in_use:
        raise HTTPException(409, "A record holds a value for this field, so its kind cannot change.")
    if "choices" in changed and in_use:
        removed = {c["code"] for c in current["choices"]} - {c["code"] for c in new["choices"]}
        if removed & await C.codes_in_use(db, field.id):
            raise HTTPException(409, "A record uses a choice you removed. Relabel it, or archive the field.")
    for name in changed:
        setattr(field, name, json.dumps(new[name]) if name == "choices" else new[name])
    field.version += 1
    field.updated_at, field.updated_by_id = C.now(), user.id
    record_team_history(db, team.id, "custom_field.changed", user, None,
                        {"field_id": field.id, "key": field.key, "label": field.label, "fields": changed})
    await db.commit()
    return _response(field, access, in_use)


async def _set_archived(db, team_id, field_id, data, user, *, archived):
    team, access = await _manage(db, team_id, user)
    field = await _field(db, team, field_id)
    _check_version(field, data.version)
    if (field.archived_at is not None) == archived:
        raise HTTPException(409, "This field is already archived." if archived else "This field is not archived.")
    if not archived:
        if await C.active_count(db, team.id) >= C.MAX_FIELDS:
            raise HTTPException(409, f"A team can have up to {C.MAX_FIELDS} fields. Archive one first.")
        # A restored field goes to the end of the active list.
        field.sort_order = max((f.sort_order for f in await C.load_fields(db, team.id) if f.archived_at is None),
                               default=-1) + 1
    field.archived_at = C.now() if archived else None
    field.version += 1
    field.updated_at, field.updated_by_id = C.now(), user.id
    record_team_history(db, team.id, "custom_field.archived" if archived else "custom_field.restored", user, None,
                        {"field_id": field.id, "key": field.key, "label": field.label})
    in_use = await C.field_in_use(db, field.id)
    await db.commit()
    return _response(field, access, in_use)


@router.post("/{team_id}/custom-fields/{field_id}/archive")
async def archive_field(team_id: int, field_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Hide a field from forms and imports. Its values stay, readable and
    exportable by staff."""
    return await _set_archived(db, team_id, field_id, data, user, archived=True)


@router.post("/{team_id}/custom-fields/{field_id}/restore")
async def restore_field(team_id: int, field_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Bring an archived field back, at the end of the list. Counts toward the 30."""
    return await _set_archived(db, team_id, field_id, data, user, archived=False)


@router.delete("/{team_id}/custom-fields/{field_id}")
async def remove_field(team_id: int, field_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Remove a field no record holds a value for (409 otherwise: archive
    it). Its key is never used again."""
    team, _ = await _manage(db, team_id, user)
    field = await _field(db, team, field_id)
    _check_version(field, data.version)
    if await C.field_in_use(db, field.id):
        raise HTTPException(409, "A record holds a value for this field. Archive it instead.")
    record_team_history(db, team.id, "custom_field.removed", user, None,
                        {"field_id": field.id, "key": field.key, "label": field.label})
    await db.delete(field)
    await db.commit()
    return {"id": field_id}


@router.put("/{team_id}/custom-fields/order")
async def order_fields(team_id: int, data: S.TeamCustomFieldOrder, db: Db, user: Viewer):
    """Set the order of the active fields. ids must name every active field
    once (409 when the list changed since it was read). Returns the list."""
    team, access = await _manage(db, team_id, user)
    fields = await C.load_fields(db, team.id)
    active = {f.id: f for f in fields if f.archived_at is None}
    if len(data.ids) != len(set(data.ids)) or set(data.ids) != set(active):
        raise HTTPException(409, "The fields changed since you loaded them. Reload and try again.")
    moved = False
    for position, field_id in enumerate(data.ids):
        if active[field_id].sort_order != position:
            active[field_id].sort_order = position
            moved = True
    if moved:
        record_team_history(db, team.id, "custom_field.reordered", user, None, {"count": len(data.ids)})
    used = await C.fields_in_use(db, [f.id for f in fields])
    await db.commit()
    return [_response(f, access, f.id in used) for f in await C.load_fields(db, team.id)]
