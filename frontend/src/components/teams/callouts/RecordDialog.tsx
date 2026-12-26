import { useState } from 'react';
import { FormControl, FormControlLabel, FormLabel, Radio, RadioGroup, TextField, Typography } from '@mui/material';
import AnswerFields from './AnswerFields';
import MemberDialog from '../MemberDialog';
import ContactLink from '../../shared/ContactLink';
import { useManagementMutation } from '../manage/managementRequests';
import { teamCalloutApi, type Callout, type CalloutListedPerson, type CalloutVoice } from '../../../services/teamCallouts';
import { answerInput, EMPTY_ANSWER, VOICES, zoneNote } from '../../../utils/callouts';
import { instant, personLabel } from '../../../utils/tagBoard';

// ========== WRITE DOWN A CALL ==========
// A call has whether they were reached, and separately what they answered. "Only their answer" is for one heard
// some other way, or to correct one: no call is added.
type Outcome = 'reached' | 'not_reached' | 'answer_only';

export default function RecordDialog({ teamId, callout, person, onClose, onSaved, onReload }: {
  teamId: number;
  callout: Callout;
  person: CalloutListedPerson;
  onClose: () => void;
  onSaved: (callout: Callout) => void;
  onReload: () => void;
}) {
  // The page keeps refreshing behind the dialog. This is the version the caller read out.
  const [revision] = useState(callout.revision.number);
  const [outcome, setOutcome] = useState<Outcome | ''>('');
  const [channel, setChannel] = useState<CalloutVoice>('phone');
  const [at, setAt] = useState('');
  const [note, setNote] = useState('');
  const [draft, setDraft] = useState(EMPTY_ANSWER);
  const { busy, error, run } = useManagementMutation();
  const zone = callout.timezone;
  const name = personLabel(person);
  const answers = outcome === 'reached' || outcome === 'answer_only';

  const save = () => void run('record', 'Could not save the call.', async () => {
    const { answer } = draft;
    const api = teamCalloutApi(teamId);
    const input = answers && answer ? answerInput({ ...draft, answer }, zone) : null;
    const base = { revision, channel, at: instant(at, zone) };
    const { data } = outcome === 'answer_only'
      ? await api.recordAnswer(callout.id, person.membership_id, { ...base, ...input! })
      : await api.attempt(callout.id, person.membership_id, { ...base, reached: outcome === 'reached', note: note.trim() || null, answer: input });
    onSaved(data);
    onClose();
  });

  return (
    <MemberDialog title={`Record a call to ${name}`} action="Save" maxWidth="sm" busy={Boolean(busy)} error={error} onClose={onClose} onSubmit={save}
      onReload={onReload} disabled={!outcome || (outcome === 'answer_only' && !draft.answer)}>
      {Boolean(person.phones?.length) && <Typography component="div">{person.phones!.map((phone) => <ContactLink key={phone.kind} kind="phone" value={phone.number} person={`${name}, ${phone.kind}`} />)}</Typography>}
      <FormControl>
        <FormLabel>What happened</FormLabel>
        <RadioGroup value={outcome} onChange={(e) => setOutcome(e.target.value as Outcome)}>
          <FormControlLabel value="reached" control={<Radio />} label="Reached them" sx={{ minHeight: 44 }} />
          <FormControlLabel value="not_reached" control={<Radio />} label="Did not reach them" sx={{ minHeight: 44 }} />
          <FormControlLabel value="answer_only" control={<Radio />} label="No call: record or correct their answer" sx={{ minHeight: 44 }} />
        </RadioGroup>
      </FormControl>
      {outcome && <>
        <FormControl>
          <FormLabel>How</FormLabel>
          <RadioGroup row value={channel} onChange={(e) => setChannel(e.target.value as CalloutVoice)}>
            {Object.entries(VOICES).map(([value, label]) => <FormControlLabel key={value} value={value} control={<Radio />} label={label} sx={{ minHeight: 44 }} />)}
          </RadioGroup>
        </FormControl>
        {answers && <AnswerFields draft={draft} onChange={setDraft} zone={zone} none={outcome === 'reached'} />}
        <TextField label="When" type="datetime-local" value={at} fullWidth onChange={(e) => setAt(e.target.value)} helperText={`Leave blank for now. ${zoneNote(zone)}`}
          slotProps={{
            inputLabel: { shrink: true }
          }} />
        {outcome !== 'answer_only' && <TextField label="Note on the call (optional)" value={note} fullWidth multiline helperText="Staff only." onChange={(e) => setNote(e.target.value)}
          slotProps={{
            htmlInput: { maxLength: 1000 }
          }} />}
      </>}
    </MemberDialog>
  );
}
