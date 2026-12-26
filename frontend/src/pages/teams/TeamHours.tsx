import { useEffect, useState } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, IconButton, Paper, Stack, Tooltip, Typography } from '@mui/material';
import DescriptionOutlinedIcon from '@mui/icons-material/DescriptionOutlined';
import AddIcon from '@mui/icons-material/Add';
import FileDownloadOutlinedIcon from '@mui/icons-material/FileDownloadOutlined';
import BackArrow from '../../components/teams/BackArrow';
import HoursReport from '../../components/teams/hours/HoursReport';
import PeriodPicker from '../../components/teams/hours/PeriodPicker';
import { RemoveEntryDialog, TimeEntryDialog } from '../../components/teams/hours/TimeEntryDialog';
import { recordDate } from '../../components/teams/MemberFields';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamHoursApi, type HoursEntry, type HoursReportData } from '../../services/teamHours';
import { usePageName } from '../../utils/pageTitle';
import { getErrorMessage } from '../../utils/apiErrors';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../utils/teamExport';
import { zoneName } from '../../utils/tagBoard';
import { periodMode } from '../../utils/teamHours';
import { teamViewKey } from '../../utils/teams';

const titleSx = { typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 1, overflowWrap: 'anywhere' } as const;

// ========== TEAM HOURS ==========
// Remounted (key) for each team, account and admin mode, so one viewer's figures
// are never shown to the next, even for a moment.
export default function TeamHours() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <TeamHoursPage key={teamViewKey({ teamId, userId: user?.id, adminMode: adminModeOpen })} />;
}

function TeamHoursPage() {
  const { hasBar } = useTeamWorkspace();
  const { teamId } = useParams();
  const id = Number(teamId);
  const [params, setParams] = useSearchParams();
  const period = params.get('period') ?? '';
  // The answer is kept with the period it was asked for, so old figures never sit under a new one.
  const [answer, setAnswer] = useState<{ period: string; data?: HoursReportData; error?: string; status?: number }>();
  const [teamName, setTeamName] = useState('');
  usePageName(teamName);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState('');
  // The Log time form: a new entry, one being changed, or one about to be removed.
  const [dialog, setDialog] = useState<{ kind: 'log' | 'remove'; entry?: HoursEntry }>();
  const [reload, setReload] = useState(0);
  const current = answer?.period === period ? answer : undefined;
  const data = current?.data;
  // Hidden or missing, or not this viewer's to read: nothing to pick a period for.
  const refused = current?.status === 404 || current?.status === 403;

  useEffect(() => {
    let active = true;
    setDownloadError('');
    teamHoursApi.get(id, period).then(({ data: next }) => {
      if (!active) return;
      setTeamName(next.team_name);
      setAnswer({ period, data: next });
    }).catch((err) => {
      if (!active) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      setAnswer({ period, status, error: status === 403 ? "Only this team's members can see its hours."
        : status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the hours.') });
    });
    return () => { active = false; };
  }, [id, period, reload]);

  const download = async () => {
    if (!data) return;
    setDownloading(true); setDownloadError('');
    try {
      // The range on screen, so "this month" downloads the month shown.
      const response = await teamHoursApi.csv(id, data.period);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'], `hours-${data.period}.csv`));
    } catch (err) {
      setDownloadError(await blobErrorMessage(err, 'Could not download the hours.'));
    } finally {
      setDownloading(false);
    }
  };

  const saved = () => { setDialog(undefined); setReload((value) => value + 1); };

  // Before an answer, and after a refused period, the pickers start from today.
  const today = new Date().toLocaleDateString('en-CA');
  const shown = data ?? { first_day: today, last_day: today };

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}><Stack spacing={2}>
      {/* ========== PAGE HEADER ========== */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1 }}>
        <Typography variant="h4" component="h1" sx={titleSx}>
          {!hasBar && <BackArrow to={`/teams/${teamId}`} label={teamName ? `Back to ${teamName}` : 'Back to the team'} />}Hours
          {!hasBar && teamName && <Typography component="span" variant="subtitle1" sx={{
            color: "text.secondary"
          }}>{teamName}</Typography>}
        </Typography>
        {/* Shows when the API lets this viewer download the file (team staff). */}
        {data?.actions.export_csv && <Tooltip title="Download as CSV">
          <span><IconButton aria-label="Download as CSV" disabled={downloading} onClick={() => void download()}
            sx={{ minWidth: 44, minHeight: 44 }}>
            {downloading ? <CircularProgress size={20} /> : <FileDownloadOutlinedIcon fontSize="small" />}
          </IconButton></span>
        </Tooltip>}
      </Box>

      {/* ========== PERIOD ========== */}
      {!refused && <Paper sx={{ p: 2 }}><Stack spacing={1}>
        <PeriodPicker period={period} shown={shown} thisYear={Number((data?.as_of ?? today).slice(0, 4))}
          onChange={(next) => setParams(next ? { period: next } : {})} />
        {data && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          {recordDate(data.first_day)} to {recordDate(data.last_day)} · {zoneName(data.timezone)}
        </Typography>}
        {data && (data.actions.log_time || data.actions.monthly_report) && <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
          {/* Shows for anyone on the team: time they put in on their own. */}
          {data.actions.log_time && <Button variant="contained" startIcon={<AddIcon />} sx={{ minHeight: 44 }}
            onClick={() => setDialog({ kind: 'log' })}>Log time</Button>}
          {/* Shows when the API lets this viewer read the report (team staff). A chosen month carries over. */}
          {data.actions.monthly_report && <Button component={RouterLink} variant="outlined" startIcon={<DescriptionOutlinedIcon />} sx={{ minHeight: 44 }}
            to={`/teams/${teamId}/report${periodMode(period) === 'month' || period === 'last-month' ? `?month=${data.period}` : ''}`}>
            Monthly report
          </Button>}
          {/* Shows on a Maine team, to its administrators and whole-team roster managers. */}
          {data.actions.cert_report && <Button component={RouterLink} variant="outlined" startIcon={<DescriptionOutlinedIcon />} sx={{ minHeight: 44 }}
            to={`/teams/${teamId}/cert-report`}>
            Annual CERT report
          </Button>}
        </Box>}
      </Stack></Paper>}

      {downloadError && <Alert severity="error" onClose={() => setDownloadError('')}>{downloadError}</Alert>}
      {current?.error && <Alert severity="error">{current.error}</Alert>}
      {!current && <CircularProgress aria-label="Loading hours" />}
      {data && <HoursReport key={data.period} teamId={id} data={data} actions={{
        onEdit: (entry) => setDialog({ kind: 'log', entry }), onRemove: (entry) => setDialog({ kind: 'remove', entry }),
      }} />}
      {data && dialog?.kind === 'log' && <TimeEntryDialog teamId={id} zone={data.timezone} today={data.as_of.slice(0, 10)} entry={dialog.entry}
        onClose={() => setDialog(undefined)} onSaved={saved} />}
      {dialog?.kind === 'remove' && dialog.entry && <RemoveEntryDialog teamId={id} entry={dialog.entry}
        onClose={() => setDialog(undefined)} onSaved={saved} />}
    </Stack></Container>
  );
}
