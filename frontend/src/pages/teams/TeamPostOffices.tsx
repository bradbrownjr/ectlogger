import { useCallback, useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Paper, Stack, Typography } from '@mui/material';
import BackArrow from '../../components/teams/BackArrow';
import PostOfficeEditor from '../../components/teams/postOffices/PostOfficeEditor';
import PostOfficeView from '../../components/teams/postOffices/PostOfficeView';
import TeamStationEditor from '../../components/teams/postOffices/TeamStationEditor';
import TeamStationView from '../../components/teams/postOffices/TeamStationView';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamPostOfficeApi, type PostOffice, type TeamOwnStation, type TeamPostOfficeList } from '../../services/teamPostOffices';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { postOfficeProblem, stationProblem } from '../../utils/postOffices';

// ========== THE TEAM'S POST OFFICES ==========
function PostOfficesPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const [teamName, setTeamName] = useState<string>();
  const [callsign, setCallsign] = useState('');
  usePageName(teamName);
  const [list, setList] = useState<TeamPostOfficeList>();
  const [nodes, setNodes] = useState<PostOffice[]>([]);
  const [stations, setStations] = useState<TeamOwnStation[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState('');
  const submitting = useRef(false);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError('');
    try {
      const { data } = await teamPostOfficeApi.get(teamId);
      if (signal?.aborted) return;
      setList(data);
      setNodes(data.nodes);
      setStations(data.stations);
      setConflict(false);
      setEditing(false);
    } catch (err) {
      if (!signal?.aborted) setError(getErrorMessage(err, 'Could not load the post offices.'));
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [teamId]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    readTeam().then(({ data }) => { if (!controller.signal.aborted) { setTeamName(data.name); setCallsign(data.callsign ?? ''); } }).catch(() => undefined);
    return () => controller.abort();
  }, [load, readTeam]);

  const changed = JSON.stringify([nodes, stations]) !== JSON.stringify([list?.nodes, list?.stations]);
  const problem = postOfficeProblem(nodes) || stationProblem(stations);
  const save = async () => {
    if (!list?.may_edit || !changed || conflict || submitting.current || problem) return;
    submitting.current = true;
    setSaving(true);
    setError('');
    try {
      const { data } = await teamPostOfficeApi.save(teamId, list.version, nodes, stations);
      setList(data);
      setNodes(data.nodes);
      setStations(data.stations);
      setEditing(false);
    } catch (err) {
      const stale = axios.isAxiosError(err) && err.response?.status === 409;
      setConflict(stale);
      setError(stale ? 'Someone else saved this list. Reload to discard your changes and see theirs.'
        : getErrorMessage(err, 'Could not save the post offices.'));
    } finally {
      submitting.current = false;
      setSaving(false);
    }
  };

  return <Stack spacing={2}>
    {/* ========== PAGE HEADER ========== */}
    <Typography variant="h4" component="h1" sx={{
      typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0,
    }}>
      {!hasBar && <BackArrow to={`/teams/${teamId}`} label={teamName ? `Back to ${teamName}` : 'Back to the team'} />}
      Post offices
      {!hasBar && teamName && <Typography component="span" variant="subtitle1" sx={{ color: 'text.secondary', minWidth: 0 }}>{teamName}</Typography>}
    </Typography>
    <Typography>The team's own stations, and where to leave and pick up Winlink and packet mail when the internet is down.</Typography>
    {error && <Alert severity="error">{error}</Alert>}
    {(conflict || (!list && error)) && <Button sx={{ minHeight: 44, alignSelf: 'flex-start' }} disabled={loading}
      onClick={() => void load()}>Reload</Button>}
    {loading && <CircularProgress aria-label="Loading post offices" />}

    {/* ========== SAVED LIST AND EDITOR ========== */}
    {list && <Paper sx={{ p: { xs: 2, sm: 3 }, minWidth: 0 }}>
      {editing ? <Stack spacing={2}>
        <Typography variant="h6" component="h2">Team stations</Typography>
        <TeamStationEditor stations={stations} onChange={setStations} disabled={saving || loading} callsign={callsign} />
        <Typography variant="h6" component="h2">Nodes, in the order to try them</Typography>
        <PostOfficeEditor nodes={nodes} onChange={setNodes} disabled={saving || loading} />
        <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1 }}>
          <Button sx={{ minHeight: 44 }} disabled={saving || loading} onClick={() => {
            setNodes(list.nodes); setStations(list.stations); setEditing(false);
            if (!conflict) setError('');
          }}>Discard</Button>
          <Button variant="contained" sx={{ minHeight: 44 }} disabled={saving || loading || conflict || !changed || Boolean(problem)}
            onClick={() => void save()}>Save</Button>
        </Box>
      </Stack> : <Stack spacing={2}>
        {/* A reader sees the stations only once there are some. */}
        {(list.stations.length > 0 || list.may_edit) && <Box component="section" aria-labelledby="team-stations">
          <Typography id="team-stations" variant="h6" component="h2" sx={{ mb: 1 }}>Team stations</Typography>
          {list.stations.length ? <TeamStationView stations={list.stations} />
            : <Typography sx={{ color: 'text.secondary' }}>None listed</Typography>}
        </Box>}
        <Box component="section" aria-labelledby="team-nodes">
          <Typography id="team-nodes" variant="h6" component="h2" sx={{ mb: 1 }}>Nodes, in the order to try them</Typography>
          <PostOfficeView nodes={list.nodes} />
        </Box>
        {list.may_edit && <Button variant="outlined" sx={{ minHeight: 44, alignSelf: 'flex-start' }}
          disabled={loading || conflict} onClick={() => setEditing(true)}>Edit stations and nodes</Button>}
      </Stack>}
    </Paper>}
  </Stack>;
}

export default function TeamPostOffices() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <PostOfficesPage key={`${teamId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} />
  </Container>;
}
