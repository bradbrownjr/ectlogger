import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { Alert, Autocomplete, Box, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, Stack, TextField, Typography } from '@mui/material';
import TeamError from './TeamError';
import { useManagementMutation } from './manage/managementRequests';
import TitleLink from '../shared/TitleLink';
import type { TeamLibraryPerson } from '../../services/api';
import { teamHandoverApi, type MemberHoldings } from '../../services/teamOpenActions';
import { getErrorMessage } from '../../utils/apiErrors';
import { holdsAnything, movable } from '../../utils/openActions';
import { GRANT_KIND_LABELS } from '../../utils/teamHistory';
import { libraryDate, libraryPersonLabel } from '../../utils/teamLibrary';

function useHoldings(teamId: number, memberId: number, version?: number) {
  const [held, setHeld] = useState<MemberHoldings>();
  const [error, setError] = useState('');
  const load = useCallback(() => {
    let active = true;
    teamHandoverApi.holdings(teamId, memberId).then(({ data }) => { if (active) { setHeld(data); setError(''); } })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load what this person holds.')); });
    return () => { active = false; };
  }, [teamId, memberId]);
  // The record's version moves when something on it is saved, so the list is read again.
  useEffect(() => load(), [load, version]);
  return { held, setHeld, error, load };
}

// One titled list of the dialog; nothing when the person holds none of it.
function Held({ title, note, rows }: { title: string; note?: ReactNode; rows: { key: string; content: ReactNode }[] }) {
  if (!rows.length) return null;
  return (
    <Box component="section" aria-label={title}>
      <Typography variant="subtitle1" component="h3">{title}</Typography>
      {note && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{note}</Typography>}
      <Box component="ul" sx={{ m: 0, pl: 3 }}>{rows.map((row) => <Typography component="li" key={row.key} sx={{ overflowWrap: 'anywhere' }}>{row.content}</Typography>)}</Box>
    </Box>
  );
}

// ========== HAND OVER (team administrators) ==========
// Everything this person holds. Library items and open actions go to one teammate in one save. Permissions,
// activities and equipment are listed with a link to where each is changed, and never moved from here.
export default function HandOverDialog({ teamId, memberId, onClose, onChanged }: {
  teamId: number;
  memberId: number;
  onClose: () => void;
  onChanged: () => void;
}) {
  const { held, setHeld, error: loadError, load } = useHoldings(teamId, memberId);
  const [to, setTo] = useState<TeamLibraryPerson | null>(null);
  const [done, setDone] = useState('');
  const { busy, error, run, clearError } = useManagementMutation();
  const what = held ? movable(held) : '';
  const team = `/teams/${teamId}`;

  const save = () => held && to && void run('hand-over', 'Could not hand these over.', async () => {
    const { data } = await teamHandoverApi.handOver(teamId, memberId, to.membership_id, held);
    setDone(`${what.charAt(0).toUpperCase()}${what.slice(1)} handed over to ${libraryPersonLabel(to)}.`);
    setHeld(data);
    setTo(null);
    onChanged();
  });

  return <Dialog open fullWidth maxWidth="sm" onClose={busy ? undefined : onClose} aria-labelledby="hand-over-title">
    <DialogTitle id="hand-over-title">Hand over{held ? ` from ${libraryPersonLabel(held.member) || 'this member'}` : ''}</DialogTitle>
    <DialogContent>
      <Stack spacing={2} sx={{ pt: 1 }}>
        {loadError && <Alert severity="error">{loadError}</Alert>}
        {error && <TeamError message={error} onReload={() => { clearError(); load(); }} />}
        {done && <Alert severity="success">{done}</Alert>}
        {!held && !loadError && <CircularProgress aria-label="Loading what this person holds" />}
        {held && !holdsAnything(held) && <Typography>This person holds no library items, open actions, activities, equipment or permissions.</Typography>}
        {held && <>
          {/* ---------- Moves together ---------- */}
          <Held title="Library items" rows={held.library.map((item) => ({ key: `${item.item_id}-${item.role}`, content: <>{item.title} ({item.role})</> }))} />
          <Held title="Open actions" rows={held.actions.map((action) => ({ key: String(action.id),
            content: [action.what, action.due_on && `due ${libraryDate(action.due_on)}`].filter(Boolean).join(', ') }))} />
          {what && <Autocomplete options={held.people} value={to} disabled={Boolean(busy)} onChange={(_, person) => setTo(person)}
            getOptionLabel={(person) => libraryPersonLabel(person) || 'Unnamed member'} getOptionKey={(person) => person.membership_id}
            isOptionEqualToValue={(a, b) => a.membership_id === b.membership_id} noOptionsText="No one on the roster."
            renderInput={(params) => <TextField {...params} label="Hand over to" helperText={`Moves ${what}.`} />} />}
          {/* ---------- Listed only ---------- */}
          <Held title="Activities they keep" note="Hand over each one on its own page."
            rows={held.activities.map((row) => ({ key: String(row.id), content: <TitleLink to={`${team}/activities/${row.id}`}>{row.name}</TitleLink> }))} />
          <Held title="Equipment" note="Record who has it now on the item's page."
            rows={held.equipment.map((row) => ({ key: String(row.id), content: <TitleLink to={`${team}/equipment/${row.id}`}>{row.name}</TitleLink> }))} />
          <Held title="Permissions" note={<>Not moved. Give or take back a permission on the <TitleLink to={`${team}/manage?tab=permissions`}>Permissions tab</TitleLink>.</>}
            rows={held.permissions.map((row, index) => ({ key: String(index), content: [GRANT_KIND_LABELS[row.kind] ?? row.kind, row.unit].filter(Boolean).join(', ') }))} />
        </>}
      </Stack>
    </DialogContent>
    <DialogActions sx={{ flexWrap: 'wrap', gap: 1 }}>
      <Button variant="outlined" color="inherit" disabled={Boolean(busy)} onClick={onClose} sx={{ minHeight: 44 }}>{what ? 'Cancel' : 'Close'}</Button>
      {what && <Button variant="contained" disabled={!to || Boolean(busy)} onClick={save} startIcon={busy ? <CircularProgress size={20} /> : undefined} sx={{ minHeight: 44 }}>Hand over</Button>}
    </DialogActions>
  </Dialog>;
}

// ========== SOMEONE WHO IS LEAVING, OR HAS LEFT ==========
// Shows on the Staff tab while the stage is Former, saved or not. It names what is still with them and
// never blocks the save.
export function LeavingHoldings({ teamId, memberId, version, onHandOver }: {
  teamId: number;
  memberId: number;
  version: number;
  onHandOver: () => void;
}) {
  const { held, error } = useHoldings(teamId, memberId, version);
  if (error) return <Alert severity="error">{error}</Alert>;
  if (!held || !holdsAnything(held)) return null;
  const list = [
    ...held.library.map((item) => item.title), ...held.actions.map((action) => action.what), ...held.activities.map((row) => row.name),
    ...held.equipment.map((row) => row.name), ...held.permissions.map((row) => GRANT_KIND_LABELS[row.kind] ?? row.kind),
  ];
  return <Alert severity="info" action={<Button color="inherit" onClick={onHandOver} sx={{ minHeight: 44 }}>Hand over</Button>}>
    Still with this person: {[...new Set(list)].join('; ')}.
  </Alert>;
}
