import { useState } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import {
  Alert, Box, Button, CircularProgress, Container, Dialog, DialogActions, DialogContent, DialogTitle,
  Link, Paper, Stack, Typography,
} from '@mui/material';
import TeamTrail from '../../components/teams/TeamTrail';
import { NeedsAttention } from '../../components/teams/hours/HoursReport';
import MonthPicker from '../../components/teams/report/MonthPicker';
import ReportActivities from '../../components/teams/report/ReportActivities';
import ReportForm from '../../components/teams/report/ReportForm';
import ReportHeader from '../../components/teams/report/ReportHeader';
import ReportPrintView from '../../components/teams/report/ReportPrintView';
import { useMonthReport } from '../../components/teams/report/useMonthReport';
import { ManagementButton } from '../../components/teams/manage/ManagementControls';
import { useAuth } from '../../contexts/AuthContext';
import { teamReportApi, type MonthlyReportData, type ReportEdit } from '../../services/teamReport';
import { formatShortDateTime } from '../../utils/dateUtils';
import { changeLine, monthLabel } from '../../utils/monthlyReport';
import { personLabel, zoneName } from '../../utils/tagBoard';
import { plural, recordPath } from '../../utils/teamHours';
import { teamViewKey } from '../../utils/teams';

const PRINT_ID = 'monthly-report-print';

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

function MonthlyReportPage() {
  const { teamId } = useParams();
  const id = Number(teamId);
  const [params, setParams] = useSearchParams();
  const month = params.get('month') ?? '';
  const [confirming, setConfirming] = useState<'submit' | 'reopen' | null>(null);
  const { data, loadError, error, clearError, busy, printing, send, download, print } = useMonthReport<MonthlyReportData>({
    get: () => teamReportApi.get(id, month),
    refused: 'Only team administrators and roster managers can see the monthly report.',
    printId: PRINT_ID,
    pdf: (report) => ({ filename: `form2-${report.month}`, pageFooter: `${report.team_name} · Form 2, ${monthLabel(report.month)}` }),
  });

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

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}>
      <TeamTrail />
      <Stack spacing={2}>
      {/* ========== PAGE HEADER ========== */}
      <ReportHeader title="Monthly report" back={{ to: `/teams/${teamId}/hours`, label: 'Back to Hours' }} ready={Boolean(data)}
        printing={Boolean(printing)} onPdf={print}
        onCsv={data?.actions.export_csv ? () => void download(() => teamReportApi.csv(id, shownMonth), `form2-${shownMonth}.csv`) : undefined} />

      {loadError && <Alert severity="error">{loadError}</Alert>}
      {!data && !loadError && <CircularProgress aria-label="Loading the report" />}
      {data && <>
        {/* ========== MONTH ========== */}
        <Paper sx={{ p: 2 }}><Stack spacing={1}>
          <MonthPicker month={data.month} timezone={data.timezone} onChange={(next) => setParams({ month: next })} />
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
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
        {error && <Alert severity="error" onClose={clearError}>{error}</Alert>}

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
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              mt: 0.5
            }}>
            Do this once you have reviewed the figures and entered them in ARES Form 2 on ARRL&apos;s site. ECTLogger doesn&apos;t send it for you.
            {/* The section linked to the team, while the team shares this report. */}
            {data.section_reads && ` ${data.section_reads} can then read the figures and both texts here.`}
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
                {data.section_reads && <Typography>{data.section_reads} can then read the figures and both texts. It doesn&apos;t see the activities or people behind them.</Typography>}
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
    </Stack></Container>
  );
}
