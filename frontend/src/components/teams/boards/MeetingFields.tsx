import { useState } from 'react';
import { Box, Checkbox, FormControl, FormControlLabel, FormGroup, FormLabel, MenuItem, TextField } from '@mui/material';
import MemberDialog from '../MemberDialog';
import type { TeamIdentity } from '../../../services/api';
import { tagBoards, type Header, type Purpose } from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';
import { emptySession, SessionFields, sessionInput } from './SessionFields';
import { purposeLabels, purposes, type PlaceFields } from '../../../utils/meeting';

// ========== PURPOSES ==========
export function PurposeChoices({ value, onChange }: { value: Purpose[]; onChange: (value: Purpose[]) => void }) {
  return <FormControl component="fieldset">
    <FormLabel component="legend">Purpose</FormLabel>
    <FormGroup sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' } }}>
      {purposes.map(purpose => <FormControlLabel key={purpose} label={purposeLabels[purpose]} control={
        <Checkbox checked={value.includes(purpose)}
          onChange={(_, on) => onChange(on ? [...value, purpose] : value.filter(item => item !== purpose))} />} />)}
    </FormGroup>
  </FormControl>;
}

// ========== PLACE ==========
export function PlaceChoice({ value, onChange, locations, optional }: {
  /** A drill or activation may have no one place. */
  optional?: boolean;
  value: PlaceFields; onChange: (value: PlaceFields) => void; locations: TeamIdentity[];
}) {
  return (
    <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' } }}>
      <TextField select label="Place" value={value.site} onChange={event => onChange({ site: event.target.value, text: '' })}>
        <MenuItem value="text">Enter a place</MenuItem>
        <MenuItem value="online">Online</MenuItem>
        {locations.map(item => <MenuItem key={item.id} value={String(item.id)}>{item.name}</MenuItem>)}
      </TextField>
      {(value.site === 'text' || value.site === 'online') && <TextField required={value.site === 'text' && !optional} value={value.text}
        label={value.site === 'online' ? 'Service, such as Zoom' : 'Place name'} onChange={event => onChange({ ...value, text: event.target.value })}
        slotProps={{
          htmlInput: { maxLength: 180 }
        }} />}
    </Box>
  );
}

// ========== PURPOSES OF AN ACTIVITY ALREADY STARTED ==========
export default function MeetingDetailsDialog({ team, board, dismiss, done }: {
  team: number; board: Header; dismiss: () => void; done: (result: Header) => void;
}) {
  const [chosen, setChosen] = useState<Purpose[]>(board.purposes ?? []);
  const [session, setSession] = useState(board.training_session ?? emptySession);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const submit = async () => {
    setBusy(true);
    setError('');
    try {
      done((await tagBoards(team).editMeeting(board.id, { purposes: chosen, training_session: sessionInput(chosen, session) })).data);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save the change.'));
      setBusy(false);
    }
  };
  return <MemberDialog title="Change purpose" action="Save" maxWidth="sm" busy={busy} error={error} onClose={dismiss} onSubmit={submit}>
    <PurposeChoices value={chosen} onChange={setChosen} />
    <SessionFields team={team} purposes={chosen} initial={board.training_session} value={session} onChange={setSession} />
  </MemberDialog>;
}
