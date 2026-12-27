import { useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { Alert, Box, Button, CircularProgress, Container, Paper, Stack, Typography } from '@mui/material';
import MemberDialog from '../../components/teams/MemberDialog';
import { ManagementButton } from '../../components/teams/manage/ManagementControls';
import MonthPicker from '../../components/teams/report/MonthPicker';
import ReportHeader from '../../components/teams/report/ReportHeader';
import SectionReportCounties from '../../components/teams/report/SectionReportCounties';
import SectionReportForm from '../../components/teams/report/SectionReportForm';
import SectionReportPrintView from '../../components/teams/report/SectionReportPrintView';
import { useMonthReport } from '../../components/teams/report/useMonthReport';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { sectionReportApi, type SectionReportData } from '../../services/sectionReport';
import { formatShortDateTime } from '../../utils/dateUtils';
import { monthLabel } from '../../utils/monthlyReport';
import { changedText, incompleteText, nameList } from '../../utils/sectionReport';
import { teamViewKey } from '../../utils/teams';

const PRINT_ID = 'section-report-print';

// ========== SECTION REPORT ==========
// ARRL Form 4 for a section: its counties' reports added up. A section team can
// keep a Form 2 of its own under Hours, so this one is never called "monthly report".
// Remounted (key) for each section, account, admin mode and month.
export default function SectionReport() {
  const { teamId } = useParams();
  const [params] = useSearchParams();
  const { user, adminModeOpen } = useAuth();
  const view = teamViewKey({ teamId, userId: user?.id, adminMode: adminModeOpen });
  return <SectionReportPage key={`${view}:${params.get('month') ?? ''}`} sectionId={Number(teamId)} />;
}

function SectionReportPage({ sectionId }: { sectionId: number }) {
  const { hasBar } = useTeamWorkspace();
  const [params, setParams] = useSearchParams();
  const asked = params.get('month') ?? '';
  const [confirming, setConfirming] = useState<'submit' | 'reopen' | null>(null);
  const { data, loadError, error, clearError, busy, printing, send, download, print } = useMonthReport<SectionReportData>({
    get: () => sectionReportApi(sectionId, asked).get(),
    refused: "Only this section's leaders can see its report.",
    printId: PRINT_ID,
    pdf: (report) => ({ filename: `form4-${report.month}`, pageFooter: `${report.section_name} · Form 4, ${monthLabel(report.month)}` }),
  });
  const month = data?.month ?? asked;
  const report = sectionReportApi(sectionId, month);

  const confirm = async () => {
    if (!data) return;
    const done = confirming === 'submit'
      ? await send(() => report.submit(data.fingerprint, data.missing.length), 'Could not mark the month as submitted.')
      : await send(report.reopen, 'Could not reopen the month.');
    setConfirming(null);
    if (done) window.scrollTo({ top: 0 });
  };
  const incomplete = data ? incompleteText(data) : '';

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}><Stack spacing={2}>
      {/* ========== PAGE HEADER ========== */}
      <ReportHeader title="Section report" back={hasBar ? undefined : { to: `/teams/${sectionId}`, label: 'Back to the section' }} ready={Boolean(data)}
        printing={Boolean(printing)} onPdf={print} onCsv={() => void download(report.csv, `form4-${month}.csv`)} />
      {loadError && <Alert severity="error">{loadError}</Alert>}
      {!data && !loadError && <CircularProgress aria-label="Loading the report" />}
      {data && <>
        {/* ========== MONTH ========== */}
        <Paper sx={{ p: 2 }}><Stack spacing={1}>
          <MonthPicker month={data.month} timezone={data.timezone} onChange={(next) => setParams({ month: next })} />
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            ARRL ARES Form 4, the monthly SEC report, added up from the counties&apos; reports. ARRL&apos;s site has no import, so copy each value into it.
          </Typography>
        </Stack></Paper>

        {/* ========== STATE OF THE MONTH ========== */}
        {!data.over && <Alert severity="info">{monthLabel(data.month)} isn&apos;t over, so it can&apos;t be marked as submitted yet.</Alert>}
        {data.submitted && <Alert severity="success" action={data.actions.reopen
          ? <Button color="inherit" sx={{ minHeight: 44 }} onClick={() => setConfirming('reopen')}>Reopen</Button> : undefined}>
          Entered in ARES Form 4 {formatShortDateTime(data.submitted.at, false)}{data.submitted.by && ` by ${data.submitted.by}`}.
          This page shows the figures as they were then.
        </Alert>}
        {/* Shows when a county's report is different from what was submitted. */}
        {data.changed.length > 0 && <Alert severity="warning">
          The counties&apos; reports have changed since then:
          <Box component="ul" sx={{ m: 0, pl: 2.5 }}>{data.changed.map((change) => <li key={`${change.what}-${change.name}`}>{changedText(change)}</li>)}</Box>
        </Alert>}
        {incomplete && <Alert severity="warning">{incomplete}</Alert>}
        {data.vacant.length > 0 && <Alert severity="info">No EC, so no report is expected: {nameList(data.vacant)}.</Alert>}
        {error && <Alert severity="error" onClose={clearError}>{error}</Alert>}

        {/* ========== THE FORM AND THE COUNTIES ========== */}
        <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'minmax(0, 7fr) minmax(0, 5fr)' }, gap: 2, alignItems: 'start' }}>
          <SectionReportForm data={data} busy={busy} save={(edit) => send(() => report.change(data.version, edit), 'Could not save that.')} />
          <SectionReportCounties sectionId={sectionId} data={data}
            onSaved={(saved) => void send(async () => (saved ? { data: saved } : report.get()), 'Could not load the report.')} />
        </Box>

        {data.actions.submit && <Box>
          <ManagementButton variant="contained" busy={busy} onClick={() => setConfirming('submit')}>Mark as submitted</ManagementButton>
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              mt: 0.5
            }}>
            Do this once the figures are entered in ARES Form 4 on ARRL&apos;s site. ECTLogger doesn&apos;t send it for you.
          </Typography>
        </Box>}

        {/* ========== CONFIRM: SUBMITTED OR REOPEN ========== */}
        {confirming && <MemberDialog title={`${confirming === 'reopen' ? 'Reopen' : 'Mark as submitted'}: ${monthLabel(data.month)}`}
          action={confirming === 'reopen' ? 'Reopen' : 'Mark as submitted'} busy={busy} onClose={() => setConfirming(null)} onSubmit={() => void confirm()}>
          {confirming === 'reopen'
            ? <Typography>The page goes back to the counties&apos; current reports and can be changed. The figures kept when it was submitted are discarded.</Typography>
            : <>
              {incomplete && <Alert severity="warning">{incomplete}</Alert>}
              <Typography>This records that you entered the figures in ARES Form 4. They are kept as they are now.</Typography>
            </>}
        </MemberDialog>}

        {printing && <Box aria-hidden sx={{ position: 'fixed', top: 0, left: '-10000px', width: 800 }}>
          <SectionReportPrintView id={PRINT_ID} data={data} generatedAt={printing} />
        </Box>}
      </>}
    </Stack></Container>
  );
}
