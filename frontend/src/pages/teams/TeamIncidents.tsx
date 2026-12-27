import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Card, CardContent, Chip, CircularProgress, Container, Fab, Paper, Stack, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import BackArrow from '../../components/teams/BackArrow';
import TitleLink from '../../components/shared/TitleLink';
import { IncidentDialog } from '../../components/teams/incidents/IncidentDialogs';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { incidentApi, type IncidentSummary } from '../../services/teamIncidents';
import { getErrorMessage } from '../../utils/apiErrors';
import { INCIDENT_KINDS } from '../../utils/incidents';
import { teamTime } from '../../utils/tagBoard';

// ========== A TEAM'S INCIDENTS ==========
// Its own and its section's, open ones first.
function IncidentsPage({ teamId }: { teamId: number }) {
  const { hasBar } = useTeamWorkspace();
  const navigate = useNavigate();
  const [list, setList] = useState<{ incidents: IncidentSummary[]; timezone: string; may_open: boolean }>();
  const [error, setError] = useState('');
  const [adding, setAdding] = useState(false);
  useEffect(() => {
    let active = true;
    incidentApi(teamId).list().then(({ data }) => { if (active) setList(data); }).catch((err) => {
      if (!active) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      setError(status === 404 ? 'Team unavailable.' : status === 403 ? "Only this team's members can see its incidents." : getErrorMessage(err, 'Could not load the incidents.'));
    });
    return () => { active = false; };
  }, [teamId]);
  return <Stack spacing={2}>
    <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}>
      {!hasBar && <BackArrow to={`/teams/${teamId}`} label="Back to the team" />}Incidents
    </Typography>
    {error && <Alert severity="error">{error}</Alert>}
    {!list && !error && <CircularProgress aria-label="Loading the incidents" />}
    {list && !list.incidents.length && <Paper sx={{ p: { xs: 2, sm: 3 } }}><Stack spacing={1.5} sx={{ alignItems: 'flex-start' }}>
      <Typography>{list.may_open ? 'An incident keeps the nets, activities and deployments of one storm, drill or event together.' : 'No incidents yet.'}</Typography>
      {list.may_open && <Button variant="contained" startIcon={<AddIcon />} sx={{ minHeight: 44 }} onClick={() => setAdding(true)}>Open an incident</Button>}
    </Stack></Paper>}
    {Boolean(list?.incidents.length) && <Box sx={{ display: 'grid', gap: { xs: 2, sm: 3 }, gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(auto-fill, minmax(300px, 1fr))' } }}>
      {list?.incidents.map((item) => <Card key={item.id} variant="outlined" sx={{ opacity: item.closed_at ? 0.75 : 1 }}><CardContent>
        <Typography variant="h6" component="h2" sx={{ overflowWrap: 'anywhere', lineHeight: 1.3 }}><TitleLink to={`/teams/${teamId}/incidents/${item.id}`}>{item.name}</TitleLink></Typography>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, my: 1 }}>
          <Chip size="small" label={INCIDENT_KINDS[item.kind]} color={item.kind === 'real' ? 'primary' : 'default'} />
          {item.closed_at && <Chip size="small" variant="outlined" label="Closed" />}
        </Box>
        <Typography variant="body2" sx={{ color: 'text.secondary' }}>
          Opened {teamTime(item.opened_at, list.timezone)}{item.team.id !== teamId && ` by ${item.team.name}`}{item.closed_at && `, closed ${teamTime(item.closed_at, list.timezone)}`}
        </Typography>
        <Typography variant="body2">{item.nets === 1 ? '1 net' : `${item.nets} nets`}</Typography>
      </CardContent></Card>)}
    </Box>}
    {list?.may_open && <Tooltip title="Open an incident"><Fab color="primary" aria-label="Open an incident" sx={{ position: 'fixed', bottom: 16, right: 16 }} onClick={() => setAdding(true)}><AddIcon /></Fab></Tooltip>}
    {adding && <IncidentDialog teamId={teamId} onClose={() => setAdding(false)} onSaved={(incident) => navigate(`/teams/${teamId}/incidents/${incident.id}`)} />}
  </Stack>;
}

export default function TeamIncidents() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <IncidentsPage key={`${teamId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} />
  </Container>;
}
