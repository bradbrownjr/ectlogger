import { Alert, AlertTitle, Box, Chip, Link, Typography } from '@mui/material';
import { Link as RouterLink } from 'react-router-dom';
import { SensitiveText } from '../../shared/Sensitive';
import type { CalloutRevision, CalloutStage } from '../../../services/teamCallouts';
import { EXERCISE_HEADING, EXERCISE_TEXT, STAGES, timeLines, zoneNote } from '../../../utils/callouts';
import { PROGRAMS } from '../../../utils/teams';

// ========== EXERCISE, IN WORDS ==========
// Above everything else on every view of a practice callout. The color repeats what the words say.
export function ExerciseBanner() {
  return <Alert severity="info" variant="filled"><AlertTitle sx={{ fontWeight: 800, letterSpacing: '0.04em' }}>{EXERCISE_HEADING}</AlertTitle>{EXERCISE_TEXT}</Alert>;
}

// ========== LABELS: exercise or real, the stage, the program ==========
export function CalloutChips({ exercise, stage, program }: { exercise: boolean; stage: CalloutStage; program: string | null }) {
  return <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
    {/* Real is said too, so neither one is the absence of a label. */}
    <Chip size="small" color={exercise ? 'info' : 'default'} variant={exercise ? 'filled' : 'outlined'} label={exercise ? 'Exercise' : 'Real'} />
    <Chip size="small" label={STAGES[stage].label} />
    {program && <Chip size="small" variant="outlined" label={PROGRAMS[program] ?? program} />}
  </Box>;
}

// ========== WHAT ONE VERSION SAYS ==========
// The stage and what it asks, the team's instructions, the times and the radio plan.
export default function CalloutNotice({ teamId, revision, zone }: { teamId: number; revision: CalloutRevision; zone: string }) {
  const plan = revision.radio_plan;
  const times = timeLines(revision, zone);
  return (
    <Box sx={{ overflowWrap: 'anywhere' }}>
      <Typography sx={{ fontWeight: 600 }}>{STAGES[revision.stage].label}: {STAGES[revision.stage].asks}</Typography>
      <Typography sx={{ mt: 1, whiteSpace: 'pre-wrap' }}><SensitiveText text={revision.instructions} /></Typography>
      {times.length > 0 && <Box component="dl" sx={{ m: 0, mt: 1.5, display: 'grid', gridTemplateColumns: 'max-content minmax(0, 1fr)', columnGap: 1.5, rowGap: 0.5 }}>
        {times.map(({ label, text, late }) => <Box key={label} sx={{ display: 'contents' }}>
          <Typography component="dt" variant="body2" sx={{
            color: "text.secondary"
          }}>{label}</Typography>
          <Typography component="dd" variant="body2" sx={{ m: 0, fontWeight: late ? 600 : undefined }}>{text}</Typography>
        </Box>)}
      </Box>}
      {times.length > 0 && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{zoneNote(zone)}</Typography>}
      {/* The version chosen when this was written. A newer one is said, never swapped in. */}
      {plan && <Typography variant="body2" sx={{ mt: 1 }}>
        Radio plan: {plan.may_open ? <Link component={RouterLink} to={`/teams/${teamId}/radio-plans/${plan.plan_id}`}>{plan.name}</Link> : plan.name}, version {plan.number}
        {plan.current_number !== null && `. Version ${plan.current_number} is now in force`}
      </Typography>}
    </Box>
  );
}
