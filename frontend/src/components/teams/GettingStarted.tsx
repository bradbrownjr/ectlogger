import { useEffect, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Box, Button, Link, Paper, Stack, Typography } from '@mui/material';
import RadioButtonUncheckedIcon from '@mui/icons-material/RadioButtonUnchecked';
import { teamApi, type TeamGettingStartedStep } from '../../services/api';
import { hide, isHidden, showGettingStarted, splitSteps, stepInfo, stepsRemaining } from '../../utils/teamGettingStarted';

// ========== GETTING STARTED ==========
// A checklist for the team's administrator, ticked from the team's real records. Mounted only
// for a team administrator of a team that is not archived; it disappears when every step is done
// or when this administrator hides it (remembered in this browser).
export default function GettingStarted({ teamId, userId }: { teamId: number; userId?: number }) {
  const [steps, setSteps] = useState<TeamGettingStartedStep[]>([]);
  const [hidden, setHidden] = useState(() => isHidden(teamId, userId));

  useEffect(() => {
    let active = true;
    // The panel is an extra: a failed read leaves it out rather than showing an error on the home page.
    teamApi.gettingStarted(teamId).then((response) => { if (active) setSteps(response.data.steps); }).catch(() => undefined);
    return () => { active = false; };
  }, [teamId]);

  if (!showGettingStarted(steps, hidden)) return null;
  const { todo, doneTitles } = splitSteps(steps, teamId);
  return <Paper component="section" aria-labelledby="team-getting-started" sx={{ p: { xs: 2, sm: 3 } }}>
    <Stack direction="row" useFlexGap flexWrap="wrap" justifyContent="space-between" alignItems="center" spacing={1} sx={{ mb: 0.5 }}>
      <Typography id="team-getting-started" variant="h6" component="h2">Getting started</Typography>
      <Typography variant="body2" color="text.secondary">{stepsRemaining(steps)} of {steps.length} to do</Typography>
    </Stack>
    {/* Finished steps are one muted line; only what is left gets its hint and links. */}
    {doneTitles.length > 0 && <Typography variant="body2" color="text.secondary" sx={{ mb: 1, overflowWrap: 'anywhere' }}>Done: {doneTitles.join(', ')}</Typography>}
    <Stack component="ul" spacing={1.5} sx={{ listStyle: 'none', m: 0, p: 0 }}>
      {todo.map((step) => {
        const info = stepInfo(step.key, teamId);
        return <Box component="li" key={step.key} sx={{ display: 'flex', gap: 1.5, alignItems: 'flex-start' }}>
          <RadioButtonUncheckedIcon color="action" aria-label="To do" sx={{ mt: 0.25 }} />
          <Box sx={{ minWidth: 0 }}>
            <Typography sx={{ overflowWrap: 'anywhere' }}>{info.title}</Typography>
            <Typography variant="body2" color="text.secondary">{info.hint}</Typography>
            <Stack direction="row" useFlexGap flexWrap="wrap" spacing={2} sx={{ mt: 0.5 }}>
              {info.links.map((link) => <Link key={link.to} component={RouterLink} to={link.to} sx={{ minHeight: 24 }}>{link.label}</Link>)}
            </Stack>
          </Box>
        </Box>;
      })}
    </Stack>
    <Box sx={{ mt: 1 }}>
      <Button size="small" color="inherit" onClick={() => { hide(teamId, userId); setHidden(true); }}>Hide</Button>
    </Box>
  </Paper>;
}
