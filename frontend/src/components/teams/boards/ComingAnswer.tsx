import { useState } from 'react';
import { Alert, Box, Paper, Stack, ToggleButton, ToggleButtonGroup, Typography } from '@mui/material';
import { stripedRows } from '../manage/ManagementControls';
import { plannedApi, type Planned, type PlannedAnswer, type PlannedDetail } from '../../../services/teamPlanned';
import { getErrorMessage } from '../../../utils/apiErrors';
import { answerGroups, answerLabels, plannedAnswers } from '../../../utils/planned';
import { personLabel } from '../../../utils/tagBoard';

// ========== ARE YOU COMING? ==========
// The viewer's own answer, on each planned activity in a list and on its page. Pressing the chosen one takes it back.
export function ComingAnswer({ team, plan, done }: { team: number; plan: Planned; done: (plan: PlannedDetail) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (!plan.actions.answer) return null;
  const mine = plan.my_answer;
  const say = async (answer: PlannedAnswer | null) => {
    setBusy(true);
    setError('');
    try { done((await plannedApi(team).answer(plan.id, answer)).data); } catch (err) {
      setError(getErrorMessage(err, 'Could not save your answer.'));
    } finally { setBusy(false); }
  };
  return <Box>
    <ToggleButtonGroup exclusive size="small" color="primary" disabled={busy} value={mine?.current ? mine.answer : null}
      aria-label={`Are you coming to ${plan.name}?`} onChange={(_, value: PlannedAnswer | null) => void say(value)}>
      {plannedAnswers.map(value => <ToggleButton key={value} value={value} sx={{ minHeight: 44, px: 1.5, textTransform: 'none' }}>{answerLabels[value]}</ToggleButton>)}
    </ToggleButtonGroup>
    {/* Moved since they answered, so it no longer counts. */}
    {mine && !mine.current && <Typography variant="body2" sx={{ mt: 0.5 }}>The time changed after you answered {answerLabels[mine.answer]}. Please answer again.</Typography>}
    {error && <Alert severity="error" sx={{ mt: 1 }}>{error}</Alert>}
  </Box>;
}

// ========== WHO'S COMING, on the activity's page ==========
export function WhosComing({ plan }: { plan: PlannedDetail }) {
  return (
    <Paper component="section" aria-labelledby="whos-coming" sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography id="whos-coming" component="h2" variant="h6" gutterBottom>Who&apos;s coming</Typography>
      <Stack component="ul" spacing={0.5} sx={stripedRows}>
        {answerGroups(plan.people).map(group => <Box component="li" key={group.key} sx={{ overflowWrap: 'anywhere' }}>
          <Typography component="h3" variant="subtitle2">{group.label} ({group.people.length})</Typography>
          <Typography variant="body2">{group.people.map(personLabel).join(', ')}</Typography>
        </Box>)}
      </Stack>
      <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mt: 1
        }}>No answer yet: {plan.unanswered}</Typography>
    </Paper>
  );
}
