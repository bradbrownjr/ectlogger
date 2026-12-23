import { useRef, useState } from 'react';
import { FormControlLabel, Radio, RadioGroup, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { plannedApi, type Planned, type PlanScope } from '../../../services/teamPlanned';
import type { OpenActivity } from '../../../services/teamTagBoards';
import { openActivitiesIn } from '../../../utils/activities';
import { getErrorMessage } from '../../../utils/apiErrors';
import { planWhen } from '../../../utils/planned';
import AlreadyOpen from './AlreadyOpen';

// ========== START A PLANNED ACTIVITY ==========
export function StartPlanned({ team, plan, dismiss, go }: { team: number; plan: Planned; dismiss: () => void; go: (id: number) => void }) {
  const [question, setQuestion] = useState<OpenActivity[]>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  // What this person has been told is open. The server refuses the start if there is one more.
  const seen = useRef<number[]>([]);
  const start = async () => {
    setBusy(true);
    setError('');
    try {
      go((await plannedApi(team).start(plan.id, seen.current)).data.id);
    } catch (err) {
      const unseen = openActivitiesIn(err);
      if (unseen) setQuestion(unseen);
      else setError(getErrorMessage(err, 'Could not start the activity.'));
      setBusy(false);
    }
  };
  if (question) return <AlreadyOpen open={question} busy={busy} error={error} dismiss={dismiss} go={go}
    another={() => { seen.current = [...seen.current, ...question.map(item => item.id)]; void start(); }} />;
  return <MemberDialog title={`Start ${plan.name}?`} action="Start" busy={busy} error={error} onClose={dismiss} onSubmit={() => void start()}>
    <Typography>Planned for {planWhen(plan)}.</Typography>
    <Typography>Once you start it, people can tag in. You run it until you hand over.</Typography>
  </MemberDialog>;
}

// ========== CANCEL ONE DATE, OR ALL OF THEM ==========
export function CancelPlanned({ team, plan, dismiss, done }: { team: number; plan: Planned; dismiss: () => void; done: () => void }) {
  const [scope, setScope] = useState<PlanScope>('one');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const submit = async () => {
    setBusy(true);
    setError('');
    try {
      await plannedApi(team).cancel(plan.id, plan.version, scope);
      done();
    } catch (err) {
      setError(getErrorMessage(err, 'Could not cancel it.'));
      setBusy(false);
    }
  };
  return <MemberDialog title={`Cancel ${plan.name}?`} action="Cancel it" color="error" busy={busy} error={error} onClose={dismiss} onSubmit={submit}>
    <Typography>{planWhen(plan)}</Typography>
    {plan.repeat && <RadioGroup aria-label="Which dates to cancel" value={scope} onChange={(_, value) => setScope(value as PlanScope)}>
      <FormControlLabel value="one" control={<Radio />} label="Only this date" />
      <FormControlLabel value="all" control={<Radio />} label="This date and all later ones" />
    </RadioGroup>}
    <Typography>It stays listed as cancelled until the date passes. ECTLogger doesn't email anyone about it.</Typography>
  </MemberDialog>;
}
