import { useEffect, useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Stack, Typography } from '@mui/material';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import { ActivitiesList, OneActivity } from '../../components/teams/boards/Activities';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, teamLocationApi, type TeamDetail, type TeamLocationList } from '../../services/api';
import { activityPath } from '../../utils/activities';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';

// ========== A TEAM'S ACTIVITIES ==========
// /teams/3/activities is the list and /teams/3/activities/12 is one of them. Meeting QR codes and the
// overdue email open the second, often on a phone that isn't signed in yet.
function ActivitiesPage({ teamId, activityId }: { teamId: number; activityId?: number }) {
  const { isAuthenticated } = useAuth();
  const [team, setTeam] = useState<TeamDetail>();
  // One activity puts its own name there.
  usePageName(activityId ? undefined : team?.name);
  const [locations, setLocations] = useState<TeamLocationList['locations']>([]);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!isAuthenticated) return undefined;
    let active = true;
    teamApi.get(teamId).then(({ data }) => { if (active) setTeam(data); }).catch((err) => {
      if (active) setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the team.'));
    });
    // The places to choose from. Without them a place can still be typed.
    teamLocationApi.list(teamId).then(({ data }) => { if (active) setLocations(data.locations); }).catch(() => undefined);
    return () => { active = false; };
  }, [teamId, isAuthenticated]);

  // An activity draws its own title row, with its name in it.
  const allowed = team?.actions.see_tag_boards;
  return <Stack spacing={2}>
    {!(activityId && allowed) && <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
      <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />
      Activities
      {team && <Typography component="span" variant="subtitle1" color="text.secondary" sx={{ minWidth: 0 }}>{team.name}</Typography>}
    </Typography>}
    {/* A signed-out visitor who followed a link, to a public or a hidden team. */}
    {!isAuthenticated && <Alert severity="info" action={<Button color="inherit" component={RouterLink} sx={{ minHeight: 44 }}
      to={`/login?redirect=${encodeURIComponent(activityPath(teamId, activityId))}`}>Sign in</Button>}>
      Sign in to see this team's activities.
    </Alert>}
    {error && <Alert severity="error">{error}</Alert>}
    {isAuthenticated && !team && !error && <Box><CircularProgress aria-label="Loading team" /></Box>}
    {team && !allowed && <Alert severity="info">Only this team's members can see its activities.</Alert>}
    {allowed && (activityId ? <OneActivity key={activityId} team={teamId} id={activityId} locations={locations} />
      : <ActivitiesList team={teamId} locations={locations} />)}
  </Stack>;
}

export default function TeamActivities() {
  const { teamId, activityId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const team = Number(teamId);
  const activity = activityId === undefined ? undefined : Number(activityId);
  const valid = Number.isSafeInteger(team) && team > 0 && (activity === undefined || (Number.isSafeInteger(activity) && activity > 0));
  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <TeamTrail />
    {valid ? <ActivitiesPage key={`${team}-${user?.id}-${adminModeOpen}`} teamId={team} activityId={activity} />
      : <Alert severity="info">Activity not found.</Alert>}
  </Container>;
}
