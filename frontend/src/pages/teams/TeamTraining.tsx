import { useParams } from 'react-router-dom';
import { Alert, Box, CircularProgress, Container, Paper, Stack, Typography } from '@mui/material';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import TitleLink from '../../components/shared/TitleLink';
import { SessionDetails } from '../../components/teams/boards/SessionFields';
import { stripedRows } from '../../components/teams/manage/ManagementControls';
import { plannedPath } from '../../utils/activities';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { planWhen } from '../../utils/planned';
import { comingTraining } from '../../utils/trainingCredit';

function TrainingPage({ team }: { team: number }) {
  const { team: info, plans, plansError, error } = useTeamWorkspace();
  usePageName(info?.name);
  const sessions = plans && comingTraining(plans);
  const failure = error || plansError;
  const denied = info && !info.actions.see_tag_boards;

  return <Stack spacing={2}>
    <Typography component="h1" variant="h4" sx={{ typography: { xs: 'h5', sm: 'h4' } }}>Training</Typography>
    {Boolean(failure) && <Alert severity="error">{getErrorMessage(failure, 'Could not load training sessions.')}</Alert>}
    {denied && <Alert severity="info">Only this team’s members can see its training sessions.</Alert>}
    {!sessions && !failure && !denied && <Box><CircularProgress aria-label="Loading training sessions" /></Box>}
    {/* Coming sessions use the same list and location visibility as Coming up. */}
    {sessions && <Paper component="section" aria-label="Coming sessions" sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography component="h2" variant="h6" sx={{ mb: 1 }}>Coming sessions</Typography>
      {sessions.length === 0 && <Typography>No training sessions are planned.</Typography>}
      <Box sx={stripedRows}>
        {sessions.map(plan => <Stack key={plan.id} spacing={0.5} sx={{ p: 1, overflowWrap: 'anywhere' }}>
          <TitleLink to={plannedPath(team, plan.id)}>{plan.name}</TitleLink>
          <Typography variant="body2">{planWhen(plan)}</Typography>
          <SessionDetails session={plan.training_session} />
          {plan.place && <Typography variant="body2">{plan.place}</Typography>}
        </Stack>)}
      </Box>
    </Paper>}
  </Stack>;
}

export default function TeamTraining() {
  const { teamId } = useParams();
  const team = Number(teamId);
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4 }}>
    {Number.isSafeInteger(team) && team > 0 ? <TrainingPage key={team} team={team} />
      : <Alert severity="info">Team unavailable.</Alert>}
  </Container>;
}
