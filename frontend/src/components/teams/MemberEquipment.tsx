import { useState } from 'react';
import { Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, MenuItem, Stack, TextField, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import CardGiftcardOutlinedIcon from '@mui/icons-material/CardGiftcardOutlined';
import { managementRow, stripedRows } from './manage/ManagementControls';
import MemberDialog from './MemberDialog';
import TitleLink from '../shared/TitleLink';
import GiveToTeamDialog from './equipment/GiveToTeamDialog';
import TeamError from './TeamError';
import { teamApi, type TeamEquipmentResponse } from '../../services/api';
import { memberError } from '../../utils/teams';
import {
  draftFromItem, emptyItem, EQUIPMENT_CATEGORIES, EQUIPMENT_STATUSES, isOutOfService, itemIsValid, itemLine, itemToSend,
  removeItemMessage, type ItemDraft,
} from '../../utils/teamMemberEquipment';

// ========== ADD OR EDIT AN ITEM ==========
// One item the member owns. Opened from the Equipment list, and from the station dialog's "Add an
// item". The serial number is private (the member and team staff over the record), and says so.
export function ItemDialog({ teamId, memberId, item, onClose, onReload, onSaved }: {
  teamId: number; memberId: number; item: TeamEquipmentResponse | null; onClose: () => void;
  /** Offered beside a stale-item message: close and fetch the other person's change. */
  onReload: () => void;
  /** The item as saved: a new item's id is what the station dialog ticks. */
  onSaved: (saved: TeamEquipmentResponse) => void;
}) {
  const [draft, setDraft] = useState<ItemDraft>(() => (item ? draftFromItem(item) : emptyItem()));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const set = <K extends keyof ItemDraft>(key: K, value: ItemDraft[K]) => setDraft((current) => ({ ...current, [key]: value }));
  // An item whose serial the server left out is edited without it.
  const canSetSerial = !item || item.serial !== undefined;

  const save = async () => {
    setBusy(true); setError('');
    const body = itemToSend(draft, canSetSerial);
    try {
      const saved = item
        ? await teamApi.updateEquipment(teamId, memberId, item.id, { ...body, version: item.version })
        : await teamApi.addEquipment(teamId, memberId, body);
      onSaved(saved.data);
    } catch (err) {
      setError(memberError(err, 'Could not save the item.', true).message);
      setBusy(false);
    }
  };

  return (
    <MemberDialog title={item ? 'Edit item' : 'Add an item'} action={item ? 'Save' : 'Add'} busy={busy} error={error}
      disabled={!itemIsValid(draft)} onClose={onClose} onSubmit={save} onReload={onReload}>
      <TextField select label="Category" value={draft.category} required disabled={busy} fullWidth
        onChange={(event) => set('category', event.target.value as ItemDraft['category'])}>
        {EQUIPMENT_CATEGORIES.map((category) => <MenuItem key={category.id} value={category.id}>{category.label}</MenuItem>)}
      </TextField>
      <TextField label="Make and model" value={draft.make_model} required disabled={busy} fullWidth autoFocus
        placeholder="Yaesu FT-991A" helperText="Or a short description, such as 30 ft mast." onChange={(event) => set('make_model', event.target.value)}
        slotProps={{
          htmlInput: { maxLength: 100 }
        }} />
      {canSetSerial && <TextField label="Serial number" value={draft.serial} disabled={busy} fullWidth helperText="Only you and team staff can see this."
        onChange={(event) => set('serial', event.target.value)} slotProps={{
        htmlInput: { maxLength: 60 }
      }} />}
      <TextField select label="Status" value={draft.status} disabled={busy} fullWidth
        onChange={(event) => set('status', event.target.value as ItemDraft['status'])}>
        {EQUIPMENT_STATUSES.map((status) => <MenuItem key={status.id} value={status.id}>{status.label}</MenuItem>)}
      </TextField>
      {/* Shows when the item is out of service. */}
      {draft.status === 'out_of_service' && <TextField label="What is wrong" value={draft.out_of_service_reason} disabled={busy} fullWidth
        helperText="Optional." onChange={(event) => set('out_of_service_reason', event.target.value)} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />}
      <TextField label="Note" value={draft.note} disabled={busy} fullWidth multiline minRows={2} onChange={(event) => set('note', event.target.value)}
        slotProps={{
          htmlInput: { maxLength: 1000 }
        }} />
    </MemberDialog>
  );
}

// ========== EQUIPMENT SECTION (the Stations tab) ==========
// The member's own items, one striped row each. The items belong to the member: nothing here
// lends, reserves or moves one. Stations pick the items they use in the station dialog.
export default function MemberEquipment({ teamId, member, items, editable, mayGive, onChanged }: {
  teamId: number; member: { id: number }; items: TeamEquipmentResponse[]; editable: boolean; mayGive: boolean; onChanged: () => void;
}) {
  const [editing, setEditing] = useState<TeamEquipmentResponse | null | 'new'>(null);
  const [removing, setRemoving] = useState<TeamEquipmentResponse | null>(null);
  const [giving, setGiving] = useState<TeamEquipmentResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  // Removing an item some station uses is confirmed in the dialog, which names the stations, so the request says so.
  const remove = async () => {
    if (!removing) return;
    setBusy(true); setError('');
    try {
      await teamApi.removeEquipment(teamId, member.id, removing.id, removing.version, removing.used_by.length > 0);
      setRemoving(null);
      onChanged();
    } catch (err) {
      setError(memberError(err, 'Could not remove the item.', true).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack spacing={1} component="section" aria-label="Equipment">
      <Typography variant="subtitle1" component="h2">Equipment</Typography>
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        What you own and use: radios, antennas, batteries and the rest. A station lists the items it uses, and one item can be in
        several stations.
      </Typography>
      {error && !removing && <TeamError message={error} onReload={() => { setError(''); onChanged(); }} />}
      {!items.length && <Typography sx={{
        color: "text.secondary"
      }}>No equipment listed.</Typography>}
      {items.length > 0 && <Stack component="ul" spacing={0.5} sx={stripedRows}>
        {items.map((item) => <Box component="li" key={item.id} sx={managementRow}>
          <Box sx={{ minWidth: 0, flex: '1 1 14rem' }}>
            <Typography variant="body2">
              <TitleLink onClick={editable ? () => setEditing(item) : undefined}>{itemLine(item)}</TitleLink>
            </Typography>
            {item.note && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{item.note}</Typography>}
            {isOutOfService(item) && <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 0.5, mt: 0.5 }}>
              <Chip size="small" color="warning" label="Out of service" />
              {item.out_of_service_reason && <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>{item.out_of_service_reason}</Typography>}
            </Box>}
          </Box>
          {/* Shows for the member and roster staff over the record. */}
          {editable && <Stack
            direction="row"
            sx={{
              alignItems: "center",
              flexShrink: 0
            }}>
            <Tooltip title="Edit"><span><IconButton aria-label={`Edit: ${itemLine(item)}`} disabled={busy}
              onClick={() => setEditing(item)} sx={{ minWidth: 44, minHeight: 44 }}><EditOutlinedIcon /></IconButton></span></Tooltip>
            {/* Shows for a teammate on their own record and for equipment staff. */}
            {mayGive && <Tooltip title="Give to the team"><span><IconButton aria-label={`Give to the team: ${itemLine(item)}`} disabled={busy}
              onClick={() => setGiving(item)} sx={{ minWidth: 44, minHeight: 44 }}><CardGiftcardOutlinedIcon /></IconButton></span></Tooltip>}
            <Tooltip title="Remove"><span><IconButton aria-label={`Remove: ${itemLine(item)}`} color="error" disabled={busy}
              onClick={() => { setError(''); setRemoving(item); }} sx={{ minWidth: 44, minHeight: 44 }}><DeleteOutlineIcon /></IconButton></span></Tooltip>
          </Stack>}
        </Box>)}
      </Stack>}
      {/* Shows for the member and roster staff over the record. */}
      {editable && <Box><Button variant="outlined" startIcon={<AddIcon />} sx={{ minHeight: 44 }} onClick={() => setEditing('new')}>Add an item</Button></Box>}
      {editing && <ItemDialog teamId={teamId} memberId={member.id} item={editing === 'new' ? null : editing}
        onClose={() => setEditing(null)} onReload={() => { setEditing(null); onChanged(); }}
        onSaved={() => { setEditing(null); onChanged(); }} />}
      {giving && <GiveToTeamDialog teamId={teamId} memberId={member.id} item={giving} onClose={() => setGiving(null)}
        onReload={() => { setGiving(null); onChanged(); }} onGiven={() => { setGiving(null); onChanged(); }} />}
      {removing && <Dialog open onClose={busy ? undefined : () => setRemoving(null)}>
        <DialogTitle>Remove {removing.make_model}?</DialogTitle>
        <DialogContent>
          {error && <TeamError message={error} onReload={() => { setError(''); setRemoving(null); onChanged(); }} />}
          <Typography variant="body2">{removeItemMessage(removing)}</Typography>
        </DialogContent>
        <DialogActions>
          <Button color="inherit" onClick={() => setRemoving(null)} disabled={busy} sx={{ minHeight: 44 }}>Cancel</Button>
          <Button color="error" variant="contained" onClick={remove} disabled={busy} sx={{ minHeight: 44 }}>Remove</Button>
        </DialogActions>
      </Dialog>}
    </Stack>
  );
}
