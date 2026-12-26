import { useState } from 'react';
import { Alert, Box, Paper, Stack, Typography } from '@mui/material';
import AnswerFields from './AnswerFields';
import TeamError from '../TeamError';
import { ManagementButton, stripedRows } from '../manage/ManagementControls';
import { useManagementMutation } from '../manage/managementRequests';
import { SensitiveText } from '../../shared/Sensitive';
import { teamCalloutApi, type Callout } from '../../../services/teamCallouts';
import { answerInput, answerSource, answerText, EMPTY_ANSWER } from '../../../utils/callouts';

// ========== THE MEMBER'S OWN ANSWER ==========
// The latest one, a form to answer or answer again, and the ones before it. Keyed by version on the page, so a
// changed callout starts a fresh answer.
export default function OwnAnswer({ teamId, callout, onSaved, onReload }: {
  teamId: number; callout: Callout; onSaved: (callout: Callout) => void; onReload: () => void;
}) {
  const { my_answers: answers, timezone: zone, revision } = callout;
  const latest = answers[0];
  const stale = Boolean(latest && latest.revision < callout.asked_number);
  const [asking, setAsking] = useState(!latest || stale);
  const [draft, setDraft] = useState(EMPTY_ANSWER);
  const { busy, error, run } = useManagementMutation();
  const send = () => {
    const { answer } = draft;
    if (!answer) return;
    void run('answer', 'Could not save your answer.', async () => {
      onSaved((await teamCalloutApi(teamId).answer(callout.id, { revision: revision.number, ...answerInput({ ...draft, answer }, zone) })).data);
      setDraft(EMPTY_ANSWER);
      setAsking(false);
    });
  };
  return (
    <Paper component="section" aria-label="Your answer" sx={{ p: { xs: 2, sm: 3 } }}><Stack spacing={2}>
      <Box>
        <Typography variant="h6" component="h2">{answerText(latest, zone)}</Typography>
        {latest && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Your latest answer. {answerSource(latest, zone)}</Typography>}
        {latest?.note && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}><SensitiveText text={latest.note} /></Typography>}
      </Box>
      {callout.actions.answer && <>
        {stale && <Alert severity="warning">You answered version {latest.revision}. The deployment has changed since, so answer again.</Alert>}
        {asking ? <Box component="form" onSubmit={(event) => { event.preventDefault(); send(); }}><Stack spacing={2}>
          <AnswerFields own draft={draft} onChange={setDraft} zone={zone} />
          {error && <TeamError message={error} onReload={onReload} />}
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
            <ManagementButton type="submit" variant="contained" busy={Boolean(busy)} disabled={!draft.answer}>Send answer</ManagementButton>
            {latest && !stale && <ManagementButton variant="outlined" color="inherit" onClick={() => setAsking(false)}>Cancel</ManagementButton>}
          </Box>
        </Stack></Box>
          : <Box><ManagementButton variant="outlined" onClick={() => setAsking(true)}>Change answer</ManagementButton></Box>}
      </>}
      {answers.length > 1 && <Box component="details">
        <Typography component="summary" sx={{ cursor: 'pointer', py: 1 }}>Earlier answers ({answers.length - 1})</Typography>
        <Stack component="ul" sx={stripedRows}>
          {answers.slice(1).map((answer) => <li key={answer.id}>
            <Typography variant="body2">{answerText(answer, zone)}</Typography>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{answerSource(answer, zone)}, to version {answer.revision}</Typography>
          </li>)}
        </Stack>
      </Box>}
    </Stack></Paper>
  );
}
