import { useEffect, useState } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import {
  Alert, Box, Button, CircularProgress, Container, Dialog, DialogActions, DialogContent, DialogTitle, IconButton,
  Link, MenuItem, Paper, Stack, TextField, Tooltip, Typography,
} from '@mui/material';
import FileDownloadOutlinedIcon from '@mui/icons-material/FileDownloadOutlined';
import PictureAsPdfOutlinedIcon from '@mui/icons-material/PictureAsPdfOutlined';
import BackArrow from '../../components/teams/BackArrow';
import { NeedsAttention } from '../../components/teams/hours/HoursReport';
import ReportActivities from '../../components/teams/report/ReportActivities';
import ReportForm from '../../components/teams/report/ReportForm';
import ReportPrintView from '../../components/teams/report/ReportPrintView';
import { ManagementButton } from '../../components/teams/manage/ManagementControls';
import { useAuth } from '../../contexts/AuthContext';
import { teamReportApi, type MonthlyReportData, type ReportEdit } from '../../services/teamReport';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatShortDateTime } from '../../utils/dateUtils';
import { changeLine, MONTH_NAMES, monthLabel, monthValue } from '../../utils/monthlyReport';
import { exportElementToPdf } from '../../utils/pdfExport';
import { personLabel, zoneName } from '../../utils/tagBoard';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../utils/teamExport';
import { plural, recordPath, yearChoices } from '../../utils/teamHours';
import { teamViewKey } from '../../utils/teams';

const PRINT_ID = 'monthly-report-print';
const titleSx = { typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 1, overflowWrap: 'anywhere' } as const;
const iconButton = { minWidth: 44, minHeight: 44 } as const;

// ========== MONTHLY REPORT ==========
// Remounted (key) for each team, account, admin mode and month, so nothing
// typed for one month or seen by one viewer carries to the next.
export default function TeamMonthlyReport() {
  const { teamId } = useParams();
  const [params] = useSearchParams();
  const { user, adminModeOpen } = useAuth();
  const view = teamViewKey({ teamId, userId: user?.id, adminMode: adminModeOpen });
  return <MonthlyReportPage key={`${view}:${params.get('month') ?? ''}`} />;
}

// ========== MONTH PICKER ==========
// Months that haven't started can't be chosen: there is nothing in them yet.
function MonthPicker({ month, today, onChange }: { month: string; today: string; onChange: (month: string) => void }) {
  const year = Number(month.slice(0, 4));
  const number = Number(month.slice(5, 7));
  const thisYear = Number(today.slice(0, 4));
  const choose = (nextYear: number, next: number) => {
    const chosen = monthValue(nextYear, next);
    onChange(chosen > today ? today : chosen);
  };
  return <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5 }}>
    <TextField select size="small" label="Month" value={number} sx={{ minWidth: 140 }}
      onChange={(event) => choose(year, Number(event.target.value))}>
      {MONTH_NAMES.map((name, index) => <MenuItem key={name} value={index + 1}
        disabled={monthValue(year, index + 1) > today}>{name}</MenuItem>)}
    </TextField>
    <TextField select size="small" label="Year" value={year} sx={{ minWidth: 100 }}
      onChange={(event) => choose(Number(event.target.value), number)}>
      {yearChoices(thisYear, year).map((choice) => <MenuItem key={choice} value={choice}>{choice}</MenuItem>)}
    </TextField>
  </Box>;
}

function MonthlyReportPage() {
  const { teamId } = useParams();
  const id = Number(teamId);
  const [params, setParams] = useSearchParams();
  const month = params.get('month') ?? '';
  const [data, setData] = useState<MonthlyReportData>();
  const [loadError, setLoadError] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState<'submit' | 'reopen' | null>(null);
  const [printing, setPrinting] = useState('');

  useEffect(() => {
    let active = true;
    teamReportApi.get(id, month).then(({ data: next }) => {
      if (active) setData(next);
    }).catch((err) => {
      if (!active) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      setLoadError(status === 403 ? 'Only team administrators and roster managers can see the monthly report.'
        : status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the report.'));
    });
    return () => { active = false; };
  }, [id, month]);

  // A change answers with the whole report. A refusal because it changed under
  // the reader (409) reloads it, so the next try is against what is there.
  const send = async (request: () => Promise<{ data: MonthlyReportData }>, failed: string) => {
    setBusy(true); setError('');
    try {
      setData((await request()).data);
      return true;
    } catch (err) {
      setError(getErrorMessage(err, failed));
      if (axios.isAxiosError(err) && err.response?.status === 409) {
        await teamReportApi.get(id, month).then(({ data: next }) => setData(next)).catch(() => undefined);
      }
      return false;
    } finally {
      setBusy(false);
    }
  };

  const shownMonth = data?.month ?? month;
  const save = (edit: ReportEdit) => send(() => teamReportApi.change(id, shownMonth, edit), 'Could not save that.');

  const confirm = async () => {
    if (!data) return;
    const done = confirming === 'submit'
      ? await send(() => teamReportApi.submit(id, shownMonth, {
        fingerprint: data.fingerprint, confirmed_attention: data.attention_count,
      }), 'Could not mark the month as submitted.')
      : await send(() => teamReportApi.reopen(id, shownMonth), 'Could not reopen the month.');
    setConfirming(null);
    if (done) window.scrollTo({ top: 0 });
  };

  const download = async () => {
    setError('');
    try {
      const response = await teamReportApi.csv(id, shownMonth);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'], `form2-${shownMonth}.csv`));
    } catch (err) {
      setError(await blobErrorMessage(err, 'Could not download the report.'));
    }
  };

  // The print view is drawn only while a PDF is being made.
  useEffect(() => {
    if (!printing || !data) return;
    exportElementToPdf(PRINT_ID, {
      filename: `form2-${data.month}`, addTimestamp: false, pageFooter: `${data.team_name} · Form 2, ${monthLabel(data.month)}`,
    })
      .catch(() => setError('Could not make the PDF.'))
      .finally(() => setPrinting(''));
  }, [printing, data]);

  // The team's month now: the latest one that can be chosen.
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: data?.timezone, year: 'numeric', month: '2-digit' })
    .format(new Date()).slice(0, 7);

  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}><Stack spacing={2}>
    {/* ========== PAGE HEADER ========== */}
    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1 }}>
      <Typography variant="h4" component="h1" sx={titleSx}>
        <BackArrow to={`/teams/${teamId}/hours`} label="Back to Hours" />Monthly report
        {data && <Typography component="span" variant="subtitle1" color="text.secondary">{data.team_name}</Typography>}
      </Typography>
      {data && <Box sx={{ display: 'flex', flexShrink: 0 }}>
        <Tooltip title="Save as PDF">
          <span><IconButton aria-label="Save as PDF" disabled={!!printing} sx={iconButton}
            onClick={() => setPrinting(new Date().toLocaleString())}>
            {printing ? <CircularProgress size={20} /> : <PictureAsPdfOutlinedIcon fontSize="small" />}
          </IconButton></span>
        </Tooltip>
        {data.actions.export_csv && <Tooltip title="Download as CSV">
          <IconButton aria-label="Download as CSV" sx={iconButton} onClick={() => void download()}>
            <FileDownloadOutlinedIcon fontSize="small" />
          </IconButton>
        </Tooltip>}
      </Box>}
    </Box>

    {loadError && <Alert severity="error">{loadError}</Alert>}
    {!data && !loadError && <CircularProgress aria-label="Loading the report" />}
    {data && <>
      {/* ========== MONTH ========== */}
      <Paper sx={{ p: 2 }}><Stack spacing={1}>
        <MonthPicker month={data.month} today={today} onChange={(next) => setParams({ month: next })} />
        <Typography variant="body2" color="text.secondary">
          ARRL ARES Form 2, the monthly EC report. ARRL&apos;s site has no import, so copy each value into it.
          Dates are in {zoneName(data.timezone)}.
        </Typography>
      </Stack></Paper>

      {/* ========== STATE OF THE MONTH ========== */}
      {!data.over && <Alert severity="info">{monthLabel(data.month)} isn&apos;t over, so it can&apos;t be marked as submitted yet.</Alert>}
      {data.submitted && <Alert severity="success" action={data.actions.reopen
        ? <Button color="inherit" sx={{ minHeight: 44 }} onClick={() => setConfirming('reopen')}>Reopen</Button> : undefined}>
        Reviewed and entered in ARES Form 2 {formatShortDateTime(data.submitted.at, false)}{data.submitted.by && ` by ${data.submitted.by}`}.
        This page shows the figures as they were then.
      </Alert>}
      {/* Shows when the records count differently from what was submitted. */}
      {data.changed.length > 0 && <Alert severity="warning">
        The records have changed since then:
        <Box component="ul" sx={{ m: 0, pl: 2.5 }}>{data.changed.map((change) => <li key={change.key}>{changeLine(change)}</li>)}</Box>
      </Alert>}
      {error && <Alert severity="error" onClose={() => setError('')}>{error}</Alert>}

      {/* ========== NEEDS ATTENTION ========== */}
      <NeedsAttention teamId={id} activities={data.activities} wholeTeam
        title={data.submitted ? 'Unresolved when submitted' : 'Needs attention'} more={data.unknown_members.length}
        extra={data.unknown_members.length > 0 && <Box sx={{ mt: 1.5 }}>
          <Typography variant="body2">Not counted in item 4, because the record can&apos;t say whether they were a member:</Typography>
          <Typography variant="body2" component="div">
            {data.unknown_members.map((member, index) => <span key={member.membership_id}>
              {index > 0 && ', '}
              <Link component={RouterLink} to={recordPath(id, member.membership_id, member.reason, true)}>{personLabel(member)}</Link>
            </span>)}
          </Typography>
        </Box>} />

      {/* ========== THE FORM AND ITS ACTIVITIES ========== */}
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'minmax(0, 7fr) minmax(0, 5fr)' }, gap: 2, alignItems: 'start' }}>
        <ReportForm teamId={id} data={data} busy={busy} save={save} />
        <ReportActivities teamId={id} data={data} busy={busy} save={save} />
      </Box>

      {data.actions.submit && <Box>
        <ManagementButton variant="contained" busy={busy} onClick={() => setConfirming('submit')}>Mark as submitted</ManagementButton>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
          Do this once you have reviewed the figures and entered them in ARES Form 2 on ARRL&apos;s site. ECTLogger doesn&apos;t send it for you.
        </Typography>
      </Box>}

      <Dialog open={!!confirming} onClose={() => setConfirming(null)} maxWidth="xs" fullWidth>
        <DialogTitle>{confirming === 'reopen' ? 'Reopen' : 'Mark as submitted'}: {monthLabel(data.month)}</DialogTitle>
        <DialogContent>
          {confirming === 'reopen'
            ? <Typography>The page goes back to the current records and can be changed. What was submitted is kept.</Typography>
            : <Stack spacing={1.5}>
              {data.attention_count > 0 && <Alert severity="warning">
                {plural(data.attention_count, 'entry under Needs attention is', 'entries under Needs attention are')} not resolved.
              </Alert>}
              <Typography>This records that you reviewed the figures and entered them in ARES Form 2. They are kept as they are now.</Typography>
            </Stack>}
        </DialogContent>
        <DialogActions>
          <ManagementButton onClick={() => setConfirming(null)}>Cancel</ManagementButton>
          <ManagementButton variant="contained" busy={busy} onClick={() => void confirm()}>
            {confirming === 'reopen' ? 'Reopen' : 'Mark as submitted'}
          </ManagementButton>
        </DialogActions>
      </Dialog>

      {printing && <Box aria-hidden sx={{ position: 'fixed', top: 0, left: '-10000px', width: 800 }}>
        <ReportPrintView id={PRINT_ID} data={data} generatedAt={printing} />
      </Box>}
    </>}
  </Stack></Container>;
}
