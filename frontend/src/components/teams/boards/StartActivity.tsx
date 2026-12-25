import { useRef, useState } from 'react';
import { FormControlLabel, Radio, RadioGroup } from '@mui/material';
import type { TeamIdentity } from '../../../services/api';
import { tagBoards, type ActivityKind, type Header, type MeetingOpening, type OpenActivity, type Opening } from '../../../services/teamTagBoards';
import { activityKinds, kindLabels, openActivitiesIn, runsAsMeeting } from '../../../utils/activities';
import { getErrorMessage } from '../../../utils/apiErrors';
import AlreadyOpen from './AlreadyOpen';
import BoardDialog from './BoardDialog';
import MeetingDialog, { type MeetingDraft } from './MeetingDialog';
import { sessionInput } from './SessionFields';

interface Props {
  team: number;
  /** The activities open when Start was pressed. They are shown first. */
  open: OpenActivity[];
  checkMinutes?: number;
  locations: TeamIdentity[];
  names: string[];
  /** Already typed in Add a past activity, for one that turned out to be going on now. */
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
  const [kind, setKind] = useState<ActivityKind>(draft?.kind ?? 'meeting');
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
      : <BoardDialog team={team} checkMinutes={checkMinutes} command={{ kind: 'open' }} name={draft?.name} start={data => start({ ...data, kind, ...(draft?.training_session && draft.purposes.includes('training')
        ? { purposes: draft.purposes, training_session: sessionInput(draft.purposes, draft.training_session) } : {}) })} dismiss={dismiss}>{kindChoice}</BoardDialog>)}
    {question && <AlreadyOpen open={question.open} busy={busy} error={error} dismiss={dismiss} another={() => void another()} go={go} />}
  </>;
}
