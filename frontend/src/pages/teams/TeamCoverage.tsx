import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Chip, CircularProgress, Container, Fab, FormControlLabel, Link, Paper, Stack, Switch, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import AddLinkIcon from '@mui/icons-material/AddLink';
import DownloadIcon from '@mui/icons-material/Download';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import AdminFilterBar from '../../components/admin/AdminFilterBar';
import PageToolbar from '../../components/shared/PageToolbar';
import BackArrow from '../../components/teams/BackArrow';
import CoverageRow from '../../components/teams/coverage/CoverageRow';
import MatchSitesDialog from '../../components/teams/coverage/MatchSitesDialog';
import ResultDialog from '../../components/teams/coverage/ResultDialog';
import { stripedRows } from '../../components/teams/manage/ManagementControls';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamCoverageApi, type CoverageEntry, type CoverageNet, type CoverageStatus, type TeamCoverageData, type TeamDetail } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { localDayKey } from '../../utils/calendarGrid';
import { coverageCsv } from '../../utils/coverageMap';
import { saveBlob } from '../../utils/teamExport';
import { usePageName } from '../../utils/pageTitle';
import { coverageGaps, filterCoverage, STATUS_LABELS, STATUS_ORDER } from '../../utils/teamCoverage';

const TeamCoverageMap = lazy(() => import('../../components/teams/coverage/TeamCoverageMap'));
const CoveragePdfExport = lazy(() => import('../../components/teams/coverage/CoveragePdfExport'));

const panelPadding = { p: { xs: 2, sm: 3 } };
type Dialog = { type: 'match'; nets: CoverageNet[] } | { type: 'result'; entry?: CoverageEntry };

// ========== TEAM COVERAGE ==========
// Which of the team's locations reached each other by radio. The server works
// it out from the team's nets and the results typed in here, and sends each
// viewer only the locations they may read (backend app/teams/coverage.py).
// Team administrators match a net's sites to the list and type in results.
function CoveragePage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [data, setData] = useState<TeamCoverageData>();
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState<CoverageStatus | ''>('');
  const [dialog, setDialog] = useState<Dialog>();
  const [opening, setOpening] = useState(false);
  const [showNotReached, setShowNotReached] = useState(false);
  const [printing, setPrinting] = useState<{
    data: TeamCoverageData; teamName: string; filename: string; generatedAt: string; showNotReached: boolean;
  }>();

  const load = useCallback(() => {
    teamCoverageApi.get(teamId).then((response) => { setData(response.data); setError(''); })
      .catch((err) => setError(axios.isAxiosError(err) && err.response?.status === 403
        ? "Only this team's members can see its coverage." : getErrorMessage(err, 'Could not load the coverage.')));
  }, [teamId]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    let active = true;
    readTeam().then((response) => { if (active) setTeam(response.data); }).catch((err) => {
      if (active) setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the team.'));
    });
    return () => { active = false; };
  }, [readTeam, teamId]);

  const manage = Boolean(data?.may_manage);
  const all = useMemo(() => data?.locations ?? [], [data]);
  const shown = useMemo(() => filterCoverage(all, query, status), [all, query, status]);
  const gaps = useMemo(() => (data?.has_hub ? coverageGaps(all) : []), [all, data]);
  const unmapped = useMemo(() => all.filter((location) => !location.position), [all]);
  const hasMap = all.length - unmapped.length >= 2;
  const statuses = STATUS_ORDER.map((s) => ({ status: s, count: all.filter((l) => l.status === s).length })).filter((s) => s.count > 0);

  // ---------- Dialogs that need a read first ----------
  const openWith = async (read: () => Promise<Dialog | undefined>, fallback: string) => {
    if (opening) return;
    setOpening(true);
    setError('');
    try { setDialog(await read()); } catch (err) { setError(getErrorMessage(err, fallback)); } finally { setOpening(false); }
  };
  const openMatch = () => openWith(async () => ({ type: 'match', nets: (await teamCoverageApi.nets(teamId)).data }), "Could not load the team's nets.");
  const openEntry = (id: number) => openWith(async () => {
    const entry = (await teamCoverageApi.results(teamId)).data.find((row) => row.id === id);
    return entry && { type: 'result', entry };
  }, 'Could not load the result.');

  // Each copy uses the coverage response for this viewer and the date of the download.
  const filename = (now: Date) => `team-${teamId}-radio-coverage-${localDayKey(now)}`;
  const downloadCsv = () => {
    saveBlob(new Blob([coverageCsv(all)], { type: 'text/csv;charset=utf-8' }), `${filename(new Date())}.csv`);
  };
  const savePdf = () => {
    if (!data || !team || printing) return;
    const now = new Date();
    setError('');
    setPrinting({ data, teamName: team.name, filename: filename(now), generatedAt: now.toLocaleDateString(), showNotReached });
  };
  const finishPdf = useCallback((saved: boolean) => {
    setPrinting(undefined);
    if (!saved) setError('Could not make the PDF.');
  }, []);

  return (
    <Stack spacing={2}>
      {/* ========== PAGE HEADER ========== */}
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
        {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
        Coverage
        {!hasBar && team && <Typography
          component="span"
          variant="subtitle1"
          sx={{
            color: "text.secondary",
            minWidth: 0
          }}>{team.name}</Typography>}
      </Typography>
      {/* The copy buttons use this response. Matching follows the server's manage flag. */}
      {data && <PageToolbar label="Coverage actions" items={[
        manage && { label: "Match a net's sites", icon: <AddLinkIcon />, disabled: opening, onClick: openMatch, keep: 2 },
        { label: 'Save as PDF', icon: <PictureAsPdfIcon />, disabled: !team || Boolean(printing), onClick: savePdf },
        { label: 'Download as CSV', icon: <DownloadIcon />, onClick: downloadCsv },
      ]} />}
      {printing && <Typography role="status" variant="body2">Making the PDF…</Typography>}
      {error && <Alert severity="error">{error}</Alert>}
      {!data && !error && <CircularProgress aria-label="Loading the coverage" />}
      {data && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        Which locations reached each other by radio, from this team&apos;s nets and from older reports.
        {data.may_see_details && ' Members see only the locations marked supported.'}
      </Typography>}
      {/* Nothing to measure against without an EOC on the list. */}
      {data && all.length > 0 && !data.has_hub && <Alert severity="info">
        Add an EOC to <Link component={RouterLink} to={`/teams/${teamId}/locations`}>Locations</Link> to see which of the others can reach it.
      </Alert>}

      {/* ========== WHAT'S MISSING: supported locations only ========== */}
      {gaps.length > 0 && <Paper component="section" aria-label="What's missing" sx={panelPadding}>
        <Typography variant="h6" component="h2" gutterBottom>What&apos;s missing</Typography>
        <Stack component="ul" spacing={0.75} sx={{ m: 0, pl: 2.5 }}>
          {gaps.map((gap) => <Typography key={gap.status} component="li" sx={{ overflowWrap: 'anywhere' }}><strong>{gap.label}:</strong> {gap.names.join(', ')}</Typography>)}
        </Stack>
      </Paper>}

      {/* ========== MAP: the same locations regardless of the list's filters ========== */}
      {hasMap && data && <Paper component="section" aria-label="Coverage map" sx={panelPadding}>
        <Typography variant="h6" component="h2">Coverage map</Typography>
        <FormControlLabel control={<Switch checked={showNotReached} onChange={(_, checked) => setShowNotReached(checked)} />}
          label="Show paths that weren't reached" />
        <Suspense fallback={<Box sx={{ height: { xs: 320, sm: 420 } }}><CircularProgress aria-label="Loading the coverage map" /></Box>}>
          <TeamCoverageMap locations={all} showNotReached={showNotReached} approximate={!data.may_see_details} />
        </Suspense>
        {unmapped.length > 0 && <Typography variant="body2" sx={{ mt: 1, overflowWrap: 'anywhere' }}>
          <strong>Not on the map:</strong> {unmapped.map(({ name }) => name).join(', ')}
          {manage && <>. Add coordinates or a grid square in <Link component={RouterLink} to={`/teams/${teamId}/locations`}>Locations</Link>.</>}
        </Typography>}
      </Paper>}

      {/* Shows to team administrators until two locations can be placed. */}
      {manage && all.length > 1 && !hasMap && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        To see them on a map, add coordinates or a grid square to two or more in <Link component={RouterLink} to={`/teams/${teamId}/locations`}>Locations</Link>.
      </Typography>}

      {/* ========== EVERY LOCATION ========== */}
      {data && <Paper component="section" aria-label="Locations" sx={panelPadding}>
        {all.length === 0 && <Typography sx={{
          color: "text.secondary"
        }}>
          {manage ? <>Coverage is kept for the places on the team&apos;s list. Add them on <Link component={RouterLink} to={`/teams/${teamId}/locations`}>Locations</Link>, or match a net&apos;s sites to start the list from a net.</>
            : 'No supported locations have been listed yet.'}
        </Typography>}
        {all.length > 0 && <>
          <AdminFilterBar value={query} onChange={setQuery} placeholder="Search locations…" />
          {statuses.length > 1 && <Stack direction="row" spacing={1} role="group" aria-label="Filter the locations" sx={{ flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5, mb: 1.5, scrollbarWidth: 'thin' }}>
            {statuses.map((s) => <Chip key={s.status} size="small" clickable sx={{ flexShrink: 0 }} color={status === s.status ? 'primary' : 'default'}
              variant={status === s.status ? 'filled' : 'outlined'} label={`${STATUS_LABELS[s.status]} (${s.count})`} aria-pressed={status === s.status}
              onClick={() => setStatus(status === s.status ? '' : s.status)} />)}
          </Stack>}
          {shown.length === 0 ? <Typography sx={{
            color: "text.secondary"
          }}>Nothing matches.</Typography>
            : <Stack component="ul" spacing={0.5} sx={stripedRows}>
              {shown.map((location) => <CoverageRow key={location.id} location={location} staff={data.may_see_details} onEdit={manage ? openEntry : undefined} />)}
            </Stack>}
        </>}
      </Paper>}

      {/* ========== FLOATING ACTION BUTTON: type in a result ========== */}
      {manage && all.length > 0 && <Tooltip title="Add a result"><Fab color="primary" aria-label="Add a result" sx={{ position: 'fixed', bottom: 16, right: 16 }}
        onClick={() => setDialog({ type: 'result' })}><AddIcon /></Fab></Tooltip>}

      {printing && <Suspense fallback={null}><CoveragePdfExport {...printing} onDone={finishPdf} /></Suspense>}

      {/* ========== DIALOGS ========== */}
      {dialog?.type === 'match' && <MatchSitesDialog teamId={teamId} nets={dialog.nets} locations={all} onClose={() => setDialog(undefined)} onSaved={load} />}
      {dialog?.type === 'result' && <ResultDialog teamId={teamId} entry={dialog.entry} locations={all} onClose={() => setDialog(undefined)} onSaved={load} />}
    </Stack>
  );
}

export default function TeamCoverage() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const id = Number(teamId);
  if (!Number.isSafeInteger(id) || id < 1) return <Container maxWidth="lg" sx={{ mt: 4 }}><Alert severity="info">Team unavailable.</Alert></Container>;
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    {/* Sign-in and admin mode change what the server sends, so the page starts over when either does. */}
    <CoveragePage key={`${id}-${user?.id}-${adminModeOpen}`} teamId={id} />
  </Container>;
}
