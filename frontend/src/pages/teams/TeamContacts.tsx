import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Paper, Stack, Typography } from '@mui/material';
import BackArrow from '../../components/teams/BackArrow';
import MemberContacts from '../../components/teams/contacts/MemberContacts';
import PostOfficeEditor from '../../components/teams/contacts/PostOfficeEditor';
import PostOfficeView from '../../components/teams/contacts/PostOfficeView';
import TeamStationEditor from '../../components/teams/contacts/TeamStationEditor';
import TeamStationView from '../../components/teams/contacts/TeamStationView';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamContactsApi, type PostOffice, type TeamOwnStation, type TeamContactLists } from '../../services/teamContacts';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { postOfficeProblem, stationProblem } from '../../utils/teamContacts';

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return <Paper component="section" aria-labelledby={id} sx={{ p: { xs: 2, sm: 3 }, minWidth: 0 }}>
    <Stack spacing={1.5}>
      <Typography id={id} variant="h6" component="h2">{title}</Typography>
      {children}
    </Stack>
  </Paper>;
}

// ========== THE TEAM'S CONTACTS ==========
function ContactsPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const [teamName, setTeamName] = useState<string>();
  const [callsign, setCallsign] = useState('');
  usePageName(teamName);
  const [list, setList] = useState<TeamContactLists>();
  const [nodes, setNodes] = useState<PostOffice[]>([]);
  const [stations, setStations] = useState<TeamOwnStation[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState<'stations' | 'nodes' | null>(null);
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState('');
  const submitting = useRef(false);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError('');
    try {
      const { data } = await teamContactsApi.get(teamId);
      if (signal?.aborted) return;
      setList(data);
      setNodes(data.nodes);
      setStations(data.stations);
      setConflict(false);
      setEditing(null);
    } catch (err) {
      if (!signal?.aborted) setError(getErrorMessage(err, 'Could not load the contacts.'));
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
      const { data } = await teamContactsApi.save(teamId, list.version, nodes, stations);
      setList(data);
      setNodes(data.nodes);
      setStations(data.stations);
      setEditing(null);
    } catch (err) {
      const stale = axios.isAxiosError(err) && err.response?.status === 409;
      setConflict(stale);
      setError(stale ? 'Someone else saved this list. Reload to discard your changes and see theirs.'
        : getErrorMessage(err, 'Could not save the contacts.'));
    } finally {
      submitting.current = false;
      setSaving(false);
    }
  };

  // Both lists save together, so one is edited at a time.
  const editButton = (part: 'stations' | 'nodes', label: string) => list?.may_edit && <Button variant="outlined"
    sx={{ minHeight: 44, alignSelf: 'flex-start' }} disabled={loading || conflict || editing !== null} onClick={() => setEditing(part)}>{label}</Button>;
  const formButtons = <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1 }}>
    <Button sx={{ minHeight: 44 }} disabled={saving || loading} onClick={() => {
      if (list) { setNodes(list.nodes); setStations(list.stations); }
      setEditing(null);
      if (!conflict) setError('');
    }}>Discard</Button>
    <Button variant="contained" sx={{ minHeight: 44 }} disabled={saving || loading || conflict || !changed || Boolean(problem)}
      onClick={() => void save()}>Save</Button>
  </Box>;

  return <Stack spacing={2}>
    {/* ========== PAGE HEADER ========== */}
    <Typography variant="h4" component="h1" sx={{
      typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0,
    }}>
      {!hasBar && <BackArrow to={`/teams/${teamId}`} label={teamName ? `Back to ${teamName}` : 'Back to the team'} />}
      Contacts
      {!hasBar && teamName && <Typography component="span" variant="subtitle1" sx={{ color: 'text.secondary', minWidth: 0 }}>{teamName}</Typography>}
    </Typography>
    <Typography>How to reach the team's stations and members, and where to leave mail when the internet is down.</Typography>
    {error && <Alert severity="error">{error}</Alert>}
    {(conflict || (!list && error)) && <Button sx={{ minHeight: 44, alignSelf: 'flex-start' }} disabled={loading}
      onClick={() => void load()}>Reload</Button>}
    {loading && <CircularProgress aria-label="Loading contacts" />}

    {/* ========== TEAM CONTACTS ========== */}
    {/* A reader sees the stations only once there are some. */}
    {list && (list.stations.length > 0 || list.may_edit) && <Section id="team-stations" title="Team contacts">
      {editing === 'stations' ? <>
        <TeamStationEditor stations={stations} onChange={setStations} disabled={saving || loading} callsign={callsign} />
        {formButtons}
      </> : <>
        {list.stations.length ? <TeamStationView stations={list.stations} />
          : <Typography sx={{ color: 'text.secondary' }}>None listed</Typography>}
        {editButton('stations', 'Edit stations')}
      </>}
    </Section>}

    {/* ========== MEMBERS ========== */}
    {list && <Section id="team-members" title="Members"><MemberContacts teamId={teamId} /></Section>}

    {/* ========== MAIL WITH NO INTERNET ========== */}
    {list && <Section id="team-nodes" title="Post offices and BBS nodes">
      <Typography variant="body2" sx={{ color: 'text.secondary' }}>Where to leave and pick up Winlink and packet mail when the internet is down, in the order to try them.</Typography>
      {editing === 'nodes' ? <>
        <PostOfficeEditor nodes={nodes} onChange={setNodes} disabled={saving || loading} />
        {formButtons}
      </> : <>
        <PostOfficeView nodes={list.nodes} />
        {editButton('nodes', 'Edit nodes')}
      </>}
    </Section>}
  </Stack>;
}

export default function TeamContacts() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <ContactsPage key={`${teamId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} />
  </Container>;
}
