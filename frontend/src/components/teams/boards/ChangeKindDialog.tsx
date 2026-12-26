import { useState } from 'react';
import { Alert, FormControlLabel, Radio, RadioGroup, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import type { TeamIdentity } from '../../../services/api';
import { tagBoards, type ActivityKind, type Header } from '../../../services/teamTagBoards';
import { activityKinds, kindLabels, runsAsMeeting } from '../../../utils/activities';
import { getErrorMessage } from '../../../utils/apiErrors';
import { placeValue } from '../../../utils/meeting';
import { PlaceChoice } from './MeetingFields';

// ========== CORRECTING WHAT AN ACTIVITY WAS STARTED AS ==========
export default function ChangeKindDialog({ team, board, locations, dismiss, done }: {
  team: number; board: Header; locations: TeamIdentity[]; dismiss: () => void; done: (result: Header) => void;
}) {
  const [kind, setKind] = useState<ActivityKind | null>(board.kind);
  const [place, setPlace] = useState({ site: 'text', text: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const crosses = (value: ActivityKind) => runsAsMeeting(value) !== board.is_meeting;
  const needsPlace = !!kind && crosses(kind) && runsAsMeeting(kind);
  const submit = async () => {
    setBusy(true);
    setError('');
    try {
      done((await tagBoards(team).changeKind(board.id, kind!, needsPlace ? placeValue(place) : undefined)).data);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save the change.'));
      setBusy(false);
    }
  };
  return (
    <MemberDialog title="Change kind" action="Save" busy={busy} error={error} disabled={!kind || kind === board.kind} onClose={dismiss} onSubmit={submit}>
      <RadioGroup aria-label="Kind" value={kind ?? ''} onChange={(_, value) => setKind(value as ActivityKind)}>
        {activityKinds.map(value => <FormControlLabel key={value} value={value} control={<Radio />} label={kindLabels[value]}
          disabled={crosses(value) && !board.actions.change_line} />)}
      </RadioGroup>
      {/* Shows once somebody is listed, or it has closed. */}
      {!board.actions.change_line && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        {board.is_meeting ? "Once someone is tagged in or it closes, a meeting or work session can't become a drill or activation."
          : "Once someone is tagged in or it closes, it can't become a meeting or work session."}
      </Typography>}
      {/* Crossing between sign-in styles resets the activity's purposes. */}
      {kind && crosses(kind) && board.training_session &&
        <Alert severity="info">Saving will remove the training courses and trainers from this activity.</Alert>}
      {needsPlace && <PlaceChoice value={place} onChange={setPlace} locations={locations} />}
    </MemberDialog>
  );
}
