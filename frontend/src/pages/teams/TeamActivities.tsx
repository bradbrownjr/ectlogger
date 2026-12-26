import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, CircularProgress, Container, Stack, Typography } from '@mui/material';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import PlannedActivity from '../../components/teams/boards/PlannedActivity';
import { ActivitiesList, OneActivity } from '../../components/teams/boards/Activities';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamLocationApi, type TeamDetail, type TeamLocationList } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';

// ========== A TEAM'S ACTIVITIES ==========
// /teams/3/activities is the list, /teams/3/activities/12 is one of them and /teams/3/activities/planned/5 is one
// that hasn't started. QR codes and the overdue email open the last two, often on a phone that isn't signed in yet:
// PrivateRoute (App.tsx) sends it straight to sign-in and back.
function ActivitiesPage({ teamId, activityId, plannedId }: { teamId: number; activityId?: number; plannedId?: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const one = activityId ?? plannedId;
  const [team, setTeam] = useState<TeamDetail>();
  // One activity puts its own name there.
  usePageName(one ? undefined : team?.name);
  const [locations, setLocations] = useState<TeamLocationList['locations']>([]);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    readTeam().then(({ data }) => { if (active) setTeam(data); }).catch((err) => {
      if (active) setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the team.'));
    });
    // The places to choose from. Without them a place can still be typed.
    teamLocationApi.list(teamId).then(({ data }) => { if (active) setLocations(data.locations); }).catch(() => undefined);
    return () => { active = false; };
  }, [readTeam, teamId]);

  // An activity draws its own title row, with its name in it.
  const allowed = team?.actions.see_tag_boards;
  return (
    <Stack spacing={2}>
      {!(one && allowed) && <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
        {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
        Activities
        {!hasBar && team && <Typography
          component="span"
          variant="subtitle1"
          sx={{
            color: "text.secondary",
            minWidth: 0
          }}>{team.name}</Typography>}
      </Typography>}
      {error && <Alert severity="error">{error}</Alert>}
      {!team && !error && <Box><CircularProgress aria-label="Loading team" /></Box>}
      {team && !allowed && <Alert severity="info">Only this team's members can see its activities.</Alert>}
      {allowed && (plannedId ? <PlannedActivity key={plannedId} team={teamId} id={plannedId} locations={locations} />
        : activityId ? <OneActivity key={activityId} team={teamId} id={activityId} locations={locations} />
        : <ActivitiesList team={teamId} locations={locations} />)}
    </Stack>
  );
}

export default function TeamActivities() {
  const { teamId, activityId, plannedId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const team = Number(teamId);
  const activity = activityId === undefined ? undefined : Number(activityId);
  const planned = plannedId === undefined ? undefined : Number(plannedId);
  const isId = (value: number) => Number.isSafeInteger(value) && value > 0;
  const valid = isId(team) && (activity === undefined || isId(activity)) && (planned === undefined || isId(planned));
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <TeamTrail />
    {valid ? <ActivitiesPage key={`${team}-${user?.id}-${adminModeOpen}`} teamId={team} activityId={activity} plannedId={planned} />
      : <Alert severity="info">Activity not found.</Alert>}
  </Container>;
}
