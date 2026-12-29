import { useCallback, useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Paper, Stack, Typography } from '@mui/material';
import BackArrow from '../../components/teams/BackArrow';
import PostOfficeEditor from '../../components/teams/postOffices/PostOfficeEditor';
import PostOfficeView from '../../components/teams/postOffices/PostOfficeView';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamPostOfficeApi, type PostOffice, type TeamPostOfficeList } from '../../services/teamPostOffices';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { postOfficeProblem } from '../../utils/postOffices';

// ========== THE TEAM'S POST OFFICES ==========
function PostOfficesPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const [teamName, setTeamName] = useState<string>();
  usePageName(teamName);
  const [list, setList] = useState<TeamPostOfficeList>();
  const [nodes, setNodes] = useState<PostOffice[]>([]);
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
    readTeam().then(({ data }) => { if (!controller.signal.aborted) setTeamName(data.name); }).catch(() => undefined);
    return () => controller.abort();
  }, [load, readTeam]);

  const changed = JSON.stringify(nodes) !== JSON.stringify(list?.nodes);
  const save = async () => {
    if (!list?.may_edit || !changed || conflict || submitting.current || postOfficeProblem(nodes)) return;
    submitting.current = true;
    setSaving(true);
    setError('');
    try {
      const { data } = await teamPostOfficeApi.save(teamId, list.version, nodes);
      setList(data);
      setNodes(data.nodes);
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
    <Typography>Where to leave and pick up Winlink and packet mail when the internet is down. Try them in this order.</Typography>
    {error && <Alert severity="error">{error}</Alert>}
    {(conflict || (!list && error)) && <Button sx={{ minHeight: 44, alignSelf: 'flex-start' }} disabled={loading}
      onClick={() => void load()}>Reload</Button>}
    {loading && <CircularProgress aria-label="Loading post offices" />}

    {/* ========== SAVED LIST AND EDITOR ========== */}
    {list && <Paper sx={{ p: { xs: 2, sm: 3 }, minWidth: 0 }}>
      {editing ? <Stack spacing={2}>
        <PostOfficeEditor nodes={nodes} onChange={setNodes} disabled={saving || loading} />
        <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1 }}>
          <Button sx={{ minHeight: 44 }} disabled={saving || loading} onClick={() => {
            setNodes(list.nodes); setEditing(false);
            if (!conflict) setError('');
          }}>Discard</Button>
          <Button variant="contained" sx={{ minHeight: 44 }} disabled={saving || loading || conflict || !changed || Boolean(postOfficeProblem(nodes))}
            onClick={() => void save()}>Save</Button>
        </Box>
      </Stack> : <Stack spacing={2}>
        <PostOfficeView nodes={list.nodes} />
        {list.may_edit && <Button variant="outlined" sx={{ minHeight: 44, alignSelf: 'flex-start' }}
          disabled={loading || conflict} onClick={() => setEditing(true)}>Edit post offices</Button>}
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
