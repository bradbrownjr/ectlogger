import { useEffect, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Checkbox, CircularProgress, Container, FormControlLabel, IconButton, Paper, Snackbar, Stack, TextField, Tooltip, Typography } from '@mui/material';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import FileDownloadOutlinedIcon from '@mui/icons-material/FileDownloadOutlined';
import BackArrow from '../../components/teams/BackArrow';
import { CountyNets, TotalsTable } from '../../components/teams/incidents/Totals';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import type { TeamDetail } from '../../services/api';
import { sectionNetsApi, type CountyNetCheckIns, type SectionNetCheckIns } from '../../services/teamIncidents';
import { getErrorMessage } from '../../utils/apiErrors';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../utils/teamExport';
import { teamTime } from '../../utils/tagBoard';

// ========== NET CHECK-INS ==========
// On a section: totals by county for its nets. On a county's page: its own
// check-ins on the section's nets. The days are in the address, so a reload
// or a shared link shows the same ones.
function NetsPage({ teamId, team }: { teamId: number; team: TeamDetail }) {
  const section = team.kind === 'section';
  const { hasBar } = useTeamWorkspace();
  const [params, setParams] = useSearchParams();
  const [first, last] = [params.get('first') ?? undefined, params.get('last') ?? undefined];
  const [left, setLeft] = useState<number[]>([]);
  const [totals, setTotals] = useState<SectionNetCheckIns>();
  const [county, setCounty] = useState<CountyNetCheckIns>();
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const available = totals?.available ?? [];
  const chosen = available.filter((net) => !left.includes(net.id)).map((net) => net.id);
  const query = { first, last, net_id: left.length ? chosen : undefined };
  const asked = JSON.stringify([first, last, left]);
  useEffect(() => {
    let active = true;
    const api = sectionNetsApi(teamId);
    (section ? api.totals(query).then(({ data }) => { if (active) { setTotals(data); setError(''); } })
      : api.county({ first, last }).then(({ data }) => { if (active) { setCounty(data); setError(''); } })).catch((err) => {
      if (!active) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      setError(status === 403 || status === 404 ? "Only the section's leaders can see these totals." : getErrorMessage(err, 'Could not load the check-ins.'));
    });
    return () => { active = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [teamId, section, asked]);
  const data = section ? totals : county;
  const setDay = (name: 'first' | 'last', value: string) => { if (!value) return; setLeft([]); setParams({ first: first ?? data!.first, last: last ?? data!.last, [name]: value }, { replace: true }); };
  const copy = async () => {
    try {
      await navigator.clipboard.writeText((await sectionNetsApi(teamId).text(query)).data);
      setNotice('Copied. Paste it into a Winlink message or an email.');
    } catch (err) { setNotice(getErrorMessage(err, 'Could not copy the totals.')); }
  };
  const download = async () => {
    try {
      const response = await sectionNetsApi(teamId).csv(query);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'], 'net-check-ins.csv'));
    } catch (err) { setNotice(await blobErrorMessage(err, 'Could not download the totals.')); }
  };
  return <Stack spacing={2}>
    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1 }}>
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}>
        {!hasBar && <BackArrow to={`/teams/${teamId}`} label="Back to the team" />}{section ? 'Net check-ins' : 'Section net check-ins'}
      </Typography>
      {totals && totals.nets.length > 0 && <Box sx={{ display: 'flex', flexShrink: 0 }}>
        <Tooltip title="Copy as text"><IconButton aria-label="Copy as text" sx={{ minWidth: 44, minHeight: 44 }} onClick={() => void copy()}><ContentCopyIcon fontSize="small" /></IconButton></Tooltip>
        <Tooltip title="Download as CSV"><IconButton aria-label="Download as CSV" sx={{ minWidth: 44, minHeight: 44 }} onClick={() => void download()}><FileDownloadOutlinedIcon fontSize="small" /></IconButton></Tooltip>
      </Box>}
    </Box>
    {error && <Alert severity="error">{error}</Alert>}
    {!data && !error && <CircularProgress aria-label="Loading the check-ins" />}
    {data && <>
      {county && !county.section_name && <Alert severity="info">Your team isn't linked to a section, so there are no section nets to show.</Alert>}
      <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: 'repeat(2, minmax(0, 200px))' }}>
        <TextField size="small" type="date" label="From" value={data.first} onChange={(e) => setDay('first', e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
        <TextField size="small" type="date" label="Through" value={data.last} onChange={(e) => setDay('last', e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
      </Box>
      {county?.section_name && <Paper sx={{ p: { xs: 2, sm: 3 } }}>{county.nets.length ? <CountyNets nets={county.nets} zone={county.timezone} /> : <Typography>{county.section_name} had no nets on these days.</Typography>}</Paper>}
      {totals && !available.length && <Alert severity="info">The section had no nets on these days. A net counts here when it's linked to the section, on the net's own settings or its schedule's.</Alert>}
      {totals && available.length > 0 && <>
        <Paper sx={{ p: { xs: 2, sm: 3 } }}>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1 }}>
            <Typography variant="h6" component="h2">Nets counted</Typography>
            {left.length > 0 && <Button sx={{ minHeight: 44 }} onClick={() => setLeft([])}>Count all</Button>}
          </Box>
          <Box sx={{ display: 'grid', columnGap: 2, gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(auto-fill, minmax(280px, 1fr))' }, maxHeight: 320, overflow: 'auto' }}>
            {available.map((net) => <FormControlLabel key={net.id} sx={{ minHeight: 44, mr: 0 }} control={<Checkbox checked={!left.includes(net.id)} disabled={chosen.length === 1 && chosen[0] === net.id}
              onChange={(_, on) => setLeft((now) => on ? now.filter((id) => id !== net.id) : [...now, net.id])} />}
              label={<Box sx={{ overflowWrap: 'anywhere' }}>{net.name}<Typography variant="body2" sx={{ color: 'text.secondary' }}>{teamTime(net.started_at, totals.timezone)} · {net.check_ins === 1 ? '1 check-in' : `${net.check_ins} check-ins`}</Typography></Box>} />)}
          </Box>
        </Paper>
        <Paper sx={{ p: { xs: 2, sm: 3 } }}><TotalsTable data={totals} /></Paper>
      </>}
    </>}
    <Snackbar open={Boolean(notice)} autoHideDuration={5000} onClose={() => setNotice('')} message={notice} />
  </Stack>;
}

export default function SectionNets() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const { readTeam } = useTeamWorkspace();
  const [team, setTeam] = useState<TeamDetail>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    readTeam().then(({ data }) => { if (active) setTeam(data); }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [readTeam]);
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}>
    {failed && <Alert severity="error">Team unavailable.</Alert>}
    {!team && !failed && <CircularProgress aria-label="Loading the team" />}
    {team && <NetsPage key={`${teamId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} team={team} />}
  </Container>;
}
