import { useEffect, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Box, Button, Link, Paper, Stack, Typography } from '@mui/material';
import ChecklistIcon from '@mui/icons-material/Checklist';
import RadioButtonUncheckedIcon from '@mui/icons-material/RadioButtonUnchecked';
import { dashboardHeading } from './dashboardHeading';
import { teamApi, type TeamGettingStartedStep } from '../../services/api';
import { hide, isHidden, SETUP_STEP, showGettingStarted, stepInfo, stepsToDo } from '../../utils/teamGettingStarted';

// ========== GETTING STARTED ==========
// One checklist for the team's administrator: Setup, while it is unfinished, then the steps ticked from the
// team's real records. Mounted only for a team administrator of a team that is not archived; it disappears
// when every step is done or when this administrator hides it (remembered in this browser).
export default function GettingStarted({ teamId, userId, setupUnfinished }: { teamId: number; userId?: number; setupUnfinished?: boolean }) {
  const [steps, setSteps] = useState<TeamGettingStartedStep[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [hidden, setHidden] = useState(() => isHidden(teamId, userId));

  useEffect(() => {
    let active = true;
    // The panel is an extra: a failed read leaves it out rather than showing an error on the home page.
    teamApi.gettingStarted(teamId).then((response) => { if (active) setSteps(response.data.steps); }).catch(() => undefined)
      .finally(() => { if (active) setLoaded(true); });
    return () => { active = false; };
  }, [teamId]);

  // Waits for the steps, so the count never starts at Setup's one and then jumps.
  if (!loaded || hidden || !(setupUnfinished || showGettingStarted(steps, hidden))) return null;
  const setup = setupUnfinished ? 1 : 0;
  const todo = [...(setupUnfinished ? [SETUP_STEP(teamId)] : []), ...stepsToDo(steps).map((step) => stepInfo(step.key, teamId))];
  return (
    <Paper component="section" aria-labelledby="team-getting-started" variant="outlined">
      <Box sx={dashboardHeading}>
        <ChecklistIcon color="primary" fontSize="small" />
        <Typography id="team-getting-started" variant="subtitle1" component="h2" sx={{ flex: 1 }}>Getting started</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{todo.length} of {steps.length + setup} to do</Typography>
      </Box>
      <Stack component="ul" spacing={1.5} sx={{ listStyle: 'none', m: 0, px: 2, pt: 1.5, pb: 0 }}>
        {todo.map((info) => <Box component="li" key={info.title} sx={{ display: 'flex', gap: 1.5, alignItems: 'flex-start' }}>
            <RadioButtonUncheckedIcon color="action" fontSize="small" aria-label="To do" sx={{ mt: 0.25 }} />
            <Box sx={{ minWidth: 0 }}>
              <Typography sx={{ overflowWrap: 'anywhere' }}>{info.title}</Typography>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>{info.hint}</Typography>
              <Stack
                direction="row"
                useFlexGap
                spacing={2}
                sx={{
                  flexWrap: "wrap",
                  mt: 0.5
                }}>
                {info.links.map((link) => <Link key={link.to} component={RouterLink} to={link.to} sx={{ minHeight: 24 }}>{link.label}</Link>)}
              </Stack>
            </Box>
          </Box>)}
      </Stack>
      <Box sx={{ px: 1, py: 0.5 }}>
        <Button color="inherit" sx={{ minHeight: 44 }} onClick={() => { hide(teamId, userId); setHidden(true); }}>Hide</Button>
      </Box>
    </Paper>
  );
}
