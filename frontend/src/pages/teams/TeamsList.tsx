import { useEffect, useState } from 'react';
import { Link as RouterLink, useNavigate } from 'react-router-dom';
import { Alert, Box, Button, Card, CardActions, CardContent, Chip, CircularProgress, Container, Fab, Stack, ToggleButton, ToggleButtonGroup, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import ArrowForwardIcon from '@mui/icons-material/ArrowForward';
import AssignmentOutlinedIcon from '@mui/icons-material/AssignmentOutlined';
import GroupsIcon from '@mui/icons-material/Groups';
import LibraryBooksIcon from '@mui/icons-material/LibraryBooks';
import PeopleAltOutlinedIcon from '@mui/icons-material/PeopleAltOutlined';
import PersonAddAltIcon from '@mui/icons-material/PersonAddAlt';
import PlaceOutlinedIcon from '@mui/icons-material/PlaceOutlined';
import SortByAlphaIcon from '@mui/icons-material/SortByAlpha';
import CardActionButton from '../../components/CardActionButton';
import TitleLink from '../../components/shared/TitleLink';
import StartTeamDialog from '../../components/teams/StartTeamDialog';
import { ProgramChips, TeamAvatar, TeamCallsign } from '../../components/teams/TeamIdentity';
import { useAuth } from '../../contexts/AuthContext';
import useLocalStorage from '../../hooks/useLocalStorage';
import { teamApi, type TeamList, type TeamListItem } from '../../services/api';
import { teamAdminRequestApi, type AdminRequest } from '../../services/teamAdminRequests';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatReportShortDate } from '../../utils/dateUtils';
import { STORAGE_KEYS } from '../../utils/localStorageKeys';
import { sortTeams, type TeamSortOrder } from '../../utils/teams';

const actionGroup = { display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-start', gap: 0.5 };

// ========== DIRECTORY CARD ==========
function TeamCard({ team }: { team: TeamListItem & { stage?: string } }) {
  const navigate = useNavigate();
  const path = `/teams/${team.id}`;
  return (
    <Card component="article" sx={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
      <CardContent sx={{ flex: 1 }}>
        <Stack spacing={1.25}>
          <Stack direction="row" spacing={1.5} sx={{
            alignItems: "center"
          }}>
            <TeamAvatar name={team.name} />
            <Box sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>
              <Typography variant="subtitle1" component="h3" sx={{
                fontWeight: "medium"
              }}><TitleLink to={path}>{team.name}</TitleLink><TeamCallsign callsign={team.callsign} /></Typography>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>{[team.region, team.country].filter(Boolean).join(', ')}</Typography>
            </Box>
          </Stack>
          {/* A membership stage is returned only for the viewer's teams. */}
          {(team.stage || team.archived) && <Stack direction="row" useFlexGap spacing={0.5} sx={{
            flexWrap: "wrap"
          }}>
            {team.stage && <Chip size="small" label={team.stage.replace(/_/g, ' ')} sx={{ textTransform: 'capitalize' }} />}
            {team.archived && <Chip size="small" variant="outlined" color={team.delete_after ? 'warning' : 'default'}
              label={team.delete_after ? `Deleting ${formatReportShortDate(team.delete_after)}` : 'Archived'} />}
          </Stack>}
          <ProgramChips programs={team.programs} />
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{team.member_count} {team.member_count === 1 ? 'member' : 'members'}</Typography>
        </Stack>
      </CardContent>
      {/* ========== STAFF AND STANDARD CARD ACTIONS ========== */}
      <CardActions disableSpacing sx={{ flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 0.5 }}>
        {/* Applications opens the applications tab without changing a record. */}
        {team.actions.review_applications && <Box sx={actionGroup}><CardActionButton icon={<AssignmentOutlinedIcon />} label="Applications" tooltip="Review applications" onClick={() => navigate(`${path}/roster?tab=applications`)} /></Box>}
        <Box sx={actionGroup}>
          <CardActionButton icon={<ArrowForwardIcon />} label="Open" color={team.actions.apply ? 'inherit' : 'primary'} tooltip={`Open ${team.name}`} onClick={() => navigate(path)} />
          {/* Apply opens a page and does not submit an application. */}
          {team.actions.apply && <CardActionButton icon={<PersonAddAltIcon />} label="Apply" color="primary" tooltip={`Apply to ${team.name}`} onClick={() => navigate(`${path}/apply`)} />}
        </Box>
      </CardActions>
    </Card>
  );
}

function TeamGroup({ title, teams, empty }: { title: string; teams: (TeamListItem & { stage?: string })[]; empty: string }) {
  return (
    <Box component="section">
      <Typography variant="h6" component="h2" sx={{ mb: 1 }}>{title}</Typography>
      {/* An empty group has a message in place of the card grid. */}
      {teams.length ? <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: 'repeat(auto-fit, minmax(max(300px, calc(100% / 6 - 20px)), 1fr))' }, gap: { xs: 2, sm: 3 } }}>
        {teams.map((team) => <TeamCard key={team.id} team={team} />)}
      </Box> : <Typography sx={{
        color: "text.secondary"
      }}>{empty}</Typography>}
    </Box>
  );
}

// ========== TEAMS DIRECTORY ==========
export default function TeamsList() {
  const { isAuthenticated, adminModeOpen } = useAuth();
  const [sort, setSort] = useLocalStorage<TeamSortOrder>(STORAGE_KEYS.TEAMS_SORT_ORDER, 'name');
  const [teams, setTeams] = useState<TeamList | null>(null);
  const [error, setError] = useState('');
  const [requests, setRequests] = useState<AdminRequest[]>([]);
  const [showStart, setShowStart] = useState(false);

  useEffect(() => {
    let active = true;
    setTeams(null);
    setError('');
    teamApi.list().then((response) => { if (active) setTeams(response.data); }).catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load teams.')); });
    setRequests([]);
    if (adminModeOpen) teamAdminRequestApi.all().then(({ data }) => { if (active) setRequests(data); }).catch(() => undefined);
    return () => { active = false; };
  }, [isAuthenticated, adminModeOpen]);

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
      <Stack spacing={2}>
        {/* ========== PAGE TITLE AND SORT ========== */}
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
          <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}><GroupsIcon sx={{ fontSize: { xs: 24, sm: 32 }, color: 'text.primary' }} />Teams</Typography>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
            {/* The shared library (public documents every team can pin) is a page under this list. */}
            <Button component={RouterLink} to="/teams/library" size="small" color="inherit" startIcon={<LibraryBooksIcon />} sx={{ minHeight: 44 }}>Shared library</Button>
            <ToggleButtonGroup value={sort} exclusive onChange={(_, next: TeamSortOrder | null) => { if (next) setSort(next); }} size="small">
              <ToggleButton value="name" aria-label="Sort alphabetically"><Tooltip title="Sort alphabetically"><SortByAlphaIcon fontSize="small" /></Tooltip></ToggleButton>
              <ToggleButton value="size" aria-label="Sort by number of members"><Tooltip title="Sort by number of members"><PeopleAltOutlinedIcon fontSize="small" /></Tooltip></ToggleButton>
              <ToggleButton value="region" aria-label="Sort by region"><Tooltip title="Sort by region"><PlaceOutlinedIcon fontSize="small" /></Tooltip></ToggleButton>
            </ToggleButtonGroup>
          </Box>
        </Box>
        {/* ========== REQUESTS FOR AN ADMINISTRATOR ========== */}
        {/* Shows for a site administrator in admin mode: a hidden team isn't in the list below. */}
        {requests.map((request) => <Alert key={request.id} severity="warning" action={<Button color="inherit" component={RouterLink}
          to={`/teams/${request.team_id}`} sx={{ minHeight: 44 }}>Review</Button>}>{request.team_name}: a request for a new administrator</Alert>)}
        {/* ========== TEAMS BY MEMBERSHIP ========== */}
        {error && <Alert severity="error">{error}</Alert>}
        {!teams && !error && <CircularProgress aria-label="Loading teams" />}
        {teams && <><TeamGroup title="Your teams" teams={sortTeams(teams.my_teams, sort)} empty="You have no teams." /><TeamGroup title="Other teams" teams={sortTeams(teams.other_teams, sort)} empty="No other teams are listed." /></>}
      </Stack>
      {/* ========== FLOATING ACTION BUTTON ========== */}
      {/* Signed-in users can start a team. */}
      {isAuthenticated && <Tooltip title="Start a team"><Fab color="primary" aria-label="Start a team" sx={{ position: 'fixed', bottom: 16, right: 16 }} onClick={() => setShowStart(true)}><AddIcon /></Fab></Tooltip>}
      {isAuthenticated && showStart && <StartTeamDialog onClose={() => setShowStart(false)} />}
    </Container>
  );
}
