import { useState } from 'react';
import { Checkbox, FormControl, FormControlLabel, FormGroup, FormLabel, TextField } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { tagBoards, type Header, type Purpose } from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';
import { purposeLabels, purposes } from '../../../utils/meeting';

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

// ========== PURPOSES AND NOTES OF A MEETING ALREADY ON THE BOARD ==========
export default function MeetingDetailsDialog({ team, board, dismiss, done }: {
  team: number; board: Header; dismiss: () => void; done: (result: Header) => void;
}) {
  const [chosen, setChosen] = useState<Purpose[]>(board.purposes ?? []);
  const [notes, setNotes] = useState(board.notes ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const submit = async () => {
    setBusy(true);
    setError('');
    try {
      done((await tagBoards(team).editMeeting(board.id, { purposes: chosen, notes: notes.trim() || null })).data);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save the change.'));
      setBusy(false);
    }
  };
  return <MemberDialog title="Purpose and notes" action="Save" maxWidth="sm" busy={busy} error={error} onClose={dismiss} onSubmit={submit}>
    <PurposeChoices value={chosen} onChange={setChosen} />
    <TextField multiline minRows={4} label="Notes" inputProps={{ maxLength: 10000 }} value={notes} onChange={event => setNotes(event.target.value)} />
  </MemberDialog>;
}
