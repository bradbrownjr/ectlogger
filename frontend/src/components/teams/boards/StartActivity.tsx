import { useRef, useState } from 'react';
import { Button, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, Radio, RadioGroup, Stack, Typography } from '@mui/material';
import TeamError from '../TeamError';
import type { TeamIdentity } from '../../../services/api';
import { tagBoards, type ActivityKind, type Header, type MeetingOpening, type OpenActivity, type Opening } from '../../../services/teamTagBoards';
import { activityKinds, alreadyOpenQuestion, kindLabels, openActivitiesIn, runsAsMeeting } from '../../../utils/activities';
import { getErrorMessage } from '../../../utils/apiErrors';
import BoardDialog from './BoardDialog';
import MeetingDialog, { type MeetingDraft } from './MeetingDialog';

interface Props {
  team: number;
  /** The activities open when Start was pressed. They are shown first. */
  open: OpenActivity[];
  checkMinutes?: number;
  locations: TeamIdentity[];
  names: string[];
  /** Already typed in Add a past meeting, for one that turned out to be going on now. */
  draft?: MeetingDraft;
  dismiss: () => void;
  go: (id: number) => void;
}

// ========== START AN ACTIVITY ==========
export default function StartActivity({ team, open, checkMinutes, locations, names, draft, dismiss, go }: Props) {
  // The question goes up before the form when something is open, and again over the form if somebody
  // started one meanwhile. data is what was being started then, so nothing is typed twice.
  const [question, setQuestion] = useState<{ open: OpenActivity[]; data?: Opening | MeetingOpening } | undefined>(open.length ? { open } : undefined);
  const [form, setForm] = useState(!open.length);
  const [kind, setKind] = useState<ActivityKind>('meeting');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  // What this person has been told is open. The server refuses the start if there is one more.
  const seen = useRef<number[]>([]);

  const start = async (data: Opening | MeetingOpening) => {
    let result: Header;
    try {
      result = (await tagBoards(team).open(data, seen.current)).data;
    } catch (err) {
      const unseen = openActivitiesIn(err);
      if (!unseen) throw err;
      setQuestion({ open: unseen, data });
      return;
    }
    go(result.id);
  };
  const another = async () => {
    if (!question) return;
    seen.current = [...seen.current, ...question.open.map(item => item.id)];
    if (!question.data) {
      setQuestion(undefined);
      setForm(true);
      return;
    }
    setBusy(true);
    setError('');
    try {
      // Replaces the question if yet another one has been started, and leaves for the new activity if not.
      await start(question.data);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not start the activity.'));
    } finally {
      setBusy(false);
    }
  };

  const kindChoice = <RadioGroup aria-label="Kind" value={kind} sx={{ display: 'grid', gridTemplateColumns: 'auto 1fr' }} onChange={(_, value) => setKind(value as ActivityKind)}>
    {activityKinds.map(value => <FormControlLabel key={value} value={value} control={<Radio />} label={kindLabels[value]} />)}
  </RadioGroup>;
  return <>
    {form && (runsAsMeeting(kind)
      ? <MeetingDialog key={kind} team={team} mode="live" kind={kind} start={start} draft={draft} locations={locations} names={names} dismiss={dismiss}>{kindChoice}</MeetingDialog>
      : <BoardDialog team={team} checkMinutes={checkMinutes} command={{ kind: 'open' }} start={data => start({ ...data, kind })} dismiss={dismiss}>{kindChoice}</BoardDialog>)}
    {/* ---------- Something is already open ---------- */}
    {question && <Dialog open fullWidth maxWidth="xs" onClose={busy ? undefined : dismiss} aria-labelledby="already-open-title">
      <DialogTitle id="already-open-title">Already open</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ overflowWrap: 'anywhere' }}>
          {error && <TeamError message={error} />}
          <Typography>{alreadyOpenQuestion(question.open)}</Typography>
          {question.open.map(item => <Button key={item.id} variant="contained" disabled={busy} onClick={() => go(item.id)}
            sx={{ minHeight: 44, textTransform: 'none' }}>Go to {item.name}</Button>)}
        </Stack>
      </DialogContent>
      <DialogActions sx={{ flexWrap: 'wrap', gap: 1 }}>
        <Button variant="outlined" color="inherit" disabled={busy} onClick={dismiss} sx={{ minHeight: 44 }}>Cancel</Button>
        <Button variant="outlined" disabled={busy} onClick={() => void another()} sx={{ minHeight: 44 }}>Start another</Button>
      </DialogActions>
    </Dialog>}
  </>;
}
