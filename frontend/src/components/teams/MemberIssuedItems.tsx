import { useRef, useState, type ReactElement } from 'react';
import { Autocomplete, Box, Button, IconButton, MenuItem, Stack, TextField, Tooltip, Typography } from '@mui/material';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import AssignmentReturnOutlinedIcon from '@mui/icons-material/AssignmentReturnOutlined';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import { teamApi, type TeamIssuedItem, type TeamIssuedItemKind, type TeamMemberResponse } from '../../services/api';
import {
  emptyIssuedItemDraft, ISSUED_KIND_LABELS, issuedItemBody, issuedItemDraft, issuedItemLine, issuedItemProblem, NUMBERED_KINDS,
  SIZED_KINDS, SIZES, sortIssuedItems, type IssuedItemDraft,
} from '../../utils/issuedItems';
import { localDate, memberError } from '../../utils/teams';
import MemberDialog from './MemberDialog';
import TitleLink from '../shared/TitleLink';
import { MemberDateField, recordDate } from './MemberFields';
import TeamError from './TeamError';

type Dialog =
  | { kind: 'add' }
  | { kind: 'edit'; item: TeamIssuedItem }
  | { kind: 'return'; item: TeamIssuedItem }
  | { kind: 'remove'; item: TeamIssuedItem };

const line = (item: TeamIssuedItem) => issuedItemLine(item, recordDate);

// ========== ONE ITEM'S TEXT ==========
// The one line, and under it the staff note when the API sent one (staff over the record only).
function ItemText({ item, onOpen }: { item: TeamIssuedItem; onOpen?: () => void }) {
  return (
    <Box sx={{ overflowWrap: 'anywhere', minWidth: 0 }}>
      <Typography color={item.returned_on ? 'textSecondary' : undefined}><TitleLink onClick={onOpen}>{line(item)}</TitleLink></Typography>
      {item.note && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{item.note}</Typography>}
    </Box>
  );
}

// ========== READ-ONLY LIST ==========
// What the member was issued, on their own record's About tab. Shown only when there is something.
export function IssuedItemsList({ items }: { items: TeamIssuedItem[] }) {
  if (!items.length) return null;
  return <Stack spacing={1} component="section" aria-label="Issued items">
    <Typography variant="subtitle1" component="h2">Issued items</Typography>
    {sortIssuedItems(items).map((item) => <ItemText key={item.id} item={item} />)}
  </Stack>;
}

// ========== ADD OR EDIT DIALOG ==========
// The item select decides which fields show: a size for a shirt, vest or helmet, a number for an
// ID badge or door access, and a required name for Other. The kind can't change on an edit.
function ItemDialog({ item, busy, error, onSubmit, onClose, onReload }: {
  item?: TeamIssuedItem; busy: boolean; error: string;
  onSubmit: (draft: IssuedItemDraft) => void; onClose: () => void; onReload: () => void;
}) {
  const [draft, setDraft] = useState<IssuedItemDraft>(item ? issuedItemDraft(item) : emptyIssuedItemDraft());
  const set = (key: keyof IssuedItemDraft, value: string) => setDraft((current) => ({ ...current, [key]: value }));
  const kind = draft.kind;
  const problem = issuedItemProblem(draft);
  const sized = kind !== '' && SIZED_KINDS.includes(kind);
  const numbered = kind !== '' && NUMBERED_KINDS.includes(kind);
  return (
    <MemberDialog title={item ? `Edit ${ISSUED_KIND_LABELS[item.kind]}` : 'Add an issued item'} action={item ? 'Save' : 'Add item'}
      busy={busy} error={error} onReload={onReload} disabled={problem != null} onClose={onClose} onSubmit={() => onSubmit(draft)}>
      {!item && <TextField select required label="Item" fullWidth value={kind} disabled={busy}
        onChange={(event) => set('kind', event.target.value)}>
        {(Object.keys(ISSUED_KIND_LABELS) as TeamIssuedItemKind[]).map((value) => <MenuItem key={value} value={value}>{ISSUED_KIND_LABELS[value]}</MenuItem>)}
      </TextField>}
      {kind !== '' && <>
        <TextField label={kind === 'other' ? 'What it is' : 'Label'} required={kind === 'other'} fullWidth value={draft.name} disabled={busy}
          helperText={kind === 'door_access' ? 'Such as EOC side door.' : undefined} onChange={(event) => set('name', event.target.value)}
          slotProps={{
            htmlInput: { maxLength: 60 }
          }} />
        {/* A size from the list, or any other short size the team uses. */}
        {sized && <Autocomplete freeSolo options={SIZES} value={draft.size} disabled={busy}
          onInputChange={(_event, value) => set('size', value)}
          renderInput={(params) => <TextField {...params} label="Size" slotProps={{
            ...params.slotProps,
            htmlInput: { ...params.slotProps.htmlInput, maxLength: 20 }
          }} />} />}
        {numbered && <TextField label={kind === 'id_badge' ? 'Badge number' : 'Card or key number'} fullWidth value={draft.number} disabled={busy}
          helperText="Never a door code." onChange={(event) => set('number', event.target.value)} slotProps={{
          htmlInput: { maxLength: 40 }
        }} />}
        <MemberDateField label="Date issued" value={draft.issued_on} disabled={busy}
          helperText="Leave blank if you don't know." onChange={(event) => set('issued_on', event.target.value)} />
        {/* Only an item already on the record has a return date to change; a new one is marked returned later. */}
        {item && <MemberDateField label="Date returned" value={draft.returned_on} disabled={busy}
          error={problem === 'The return date is before the issue date.'}
          helperText={problem === 'The return date is before the issue date.' ? problem : undefined}
          onChange={(event) => set('returned_on', event.target.value)} />}
        <TextField label="Note" fullWidth multiline minRows={2} value={draft.note} disabled={busy} helperText="Only team staff can read this."
          onChange={(event) => set('note', event.target.value)} slotProps={{
          htmlInput: { maxLength: 500 }
        }} />
      </>}
    </MemberDialog>
  );
}

function ReturnDialog({ item, busy, error, onSubmit, onClose, onReload }: {
  item: TeamIssuedItem; busy: boolean; error: string; onSubmit: (on: string) => void; onClose: () => void; onReload: () => void;
}) {
  const [on, setOn] = useState(localDate());
  const early = Boolean(item.issued_on && on < item.issued_on);
  return <MemberDialog title="Mark returned" action="Mark returned" busy={busy} error={error} onReload={onReload} disabled={!on || early}
    onClose={onClose} onSubmit={() => onSubmit(on)}>
    <Typography>{line(item)}</Typography>
    <MemberDateField label="Date returned" required value={on} disabled={busy} error={early}
      helperText={early ? 'The return date is before the issue date.' : 'The item stays on the record as returned.'}
      onChange={(event) => setOn(event.target.value)} />
  </MemberDialog>;
}

// ========== STAFF SECTION ==========
// The record's issued items with Add, Edit, Mark returned and Remove. Each is its own request at
// the record's version, like titles and follow-ups, and reloads the record.
export default function MemberIssuedItems({ teamId, member, onChanged }: {
  teamId: number; member: TeamMemberResponse; onChanged: () => void;
}) {
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const working = useRef(false);
  const version = member.version;
  if (version == null) return null;
  const items = sortIssuedItems(member.issued_items ?? []);

  const submit = async (call: () => Promise<unknown>, fallback: string) => {
    if (working.current) return;
    working.current = true;
    setBusy(true); setError('');
    try {
      await call();
      setDialog(null);
      onChanged();
    } catch (err) {
      setError(memberError(err, fallback).message);
    } finally {
      working.current = false;
      setBusy(false);
    }
  };
  const open = (next: Dialog) => { setError(''); setDialog(next); };
  const close = () => { if (!busy) { setError(''); setDialog(null); } };
  const reload = () => { setError(''); setDialog(null); onChanged(); };
  const dialogProps = { busy, error, onClose: close, onReload: reload };
  const action = { variant: 'outlined' as const, disabled: busy, sx: { minHeight: 44 } };

  // One line per item, its actions as icon buttons at the end of the line (as on the equipment list).
  const iconAction = (item: TeamIssuedItem, label: string, icon: ReactElement, onClick: () => void, color?: 'error') =>
    <Tooltip title={label}><span><IconButton aria-label={`${label}: ${line(item)}`} color={color} disabled={busy} onClick={onClick}>{icon}</IconButton></span></Tooltip>;
  return (
    <Stack spacing={1}>
      {items.length ? items.map((item) => <Stack
        key={item.id}
        direction="row"
        spacing={1}
        sx={{
          alignItems: "center",
          justifyContent: "space-between"
        }}>
        <ItemText item={item} onOpen={() => open({ kind: 'edit', item })} />
        <Stack direction="row" sx={{
          flexShrink: 0
        }}>
          {iconAction(item, 'Edit', <EditOutlinedIcon />, () => open({ kind: 'edit', item }))}
          {/* Only an item still out can be marked returned. */}
          {!item.returned_on && iconAction(item, 'Mark returned', <AssignmentReturnOutlinedIcon />, () => open({ kind: 'return', item }))}
          {iconAction(item, 'Remove', <DeleteOutlineIcon />, () => open({ kind: 'remove', item }), 'error')}
        </Stack>
      </Stack>) : <Typography sx={{
        color: "text.secondary"
      }}>No items recorded.</Typography>}
      <Box><Button {...action} onClick={() => open({ kind: 'add' })}>Add an item</Button></Box>

      {dialog?.kind === 'add' && <ItemDialog {...dialogProps}
        onSubmit={(draft) => submit(() => teamApi.addIssuedItem(teamId, member.id, {
          version, kind: draft.kind as TeamIssuedItemKind, ...issuedItemBody(draft),
        }), 'Could not add the item.')} />}
      {dialog?.kind === 'edit' && <ItemDialog item={dialog.item} {...dialogProps}
        onSubmit={(draft) => submit(() => teamApi.updateIssuedItem(teamId, member.id, dialog.item.id, { version, ...issuedItemBody(draft) }),
          'Could not save the item.')} />}
      {dialog?.kind === 'return' && <ReturnDialog item={dialog.item} {...dialogProps}
        onSubmit={(on) => submit(() => teamApi.returnIssuedItem(teamId, member.id, dialog.item.id, { version, returned_on: on }),
          'Could not mark the item returned.')} />}
      {dialog?.kind === 'remove' && <MemberDialog title="Remove this item?" action="Remove" color="error" {...dialogProps}
        onSubmit={() => submit(() => teamApi.removeIssuedItem(teamId, member.id, dialog.item.id, version), 'Could not remove the item.')}>
        <Typography>{line(dialog.item)}</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Remove an item recorded by mistake. When an item comes back, mark it returned instead.</Typography>
      </MemberDialog>}
      {error && !dialog && <TeamError message={error} onReload={reload} />}
    </Stack>
  );
}
