import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Chip, CircularProgress, Container, Paper, Stack, ToggleButton, ToggleButtonGroup, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import SendIcon from '@mui/icons-material/Send';
import BackArrow from '../../components/teams/BackArrow';
import MemberDialog from '../../components/teams/MemberDialog';
import TeamError from '../../components/teams/TeamError';
import TeamTrail from '../../components/teams/TeamTrail';
import ReportDialog from '../../components/teams/afterAction/ReportDialog';
import { ReportText, saveOf, draftOf } from '../../components/teams/afterAction/ReportFields';
import { AttachButton, FileList } from '../../components/teams/afterAction/ReportFiles';
import { pdfName, useReportPdf } from '../../components/teams/afterAction/useReportPdf';
import { ManagementButton } from '../../components/teams/manage/ManagementControls';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useAuth } from '../../contexts/AuthContext';
import { afterActionApi, type AfterActionPage, type AfterActionReport } from '../../services/teamIncidents';
import { allReports, ATTACHED_ONLY, byQuestion, hasText, listed } from '../../utils/afterAction';
import { getErrorMessage } from '../../utils/apiErrors';
import { isPractice } from '../../utils/incidents';
import { usePageName } from '../../utils/pageTitle';
import { teamTime } from '../../utils/tagBoard';
import { MAX_REPORT_FILES } from '../../utils/teamLibrary';

type Ask = { kind: 'write' } | { kind: 'send' } | { kind: 'add' } | { kind: 'change' | 'delete'; report: AfterActionReport };

function Card({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  return <Paper component="section" aria-label={title} sx={{ p: { xs: 2, sm: 3 } }}><Stack spacing={2}>
    <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 1 }}>
      <Typography variant="h6" component="h2">{title}</Typography>
      {actions && <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>{actions}</Box>}
    </Box>
    {children}
  </Stack></Paper>;
}

function AfterAction({ teamId, incidentId }: { teamId: number; incidentId: number }) {
  const [page, setPage] = useState<AfterActionPage>();
  const [error, setError] = useState('');
  const [ask, setAsk] = useState<Ask>();
  const [view, setView] = useState<'team' | 'question'>('team');
  const [problem, setProblem] = useState('');
  const [upload, setUpload] = useState<{ id: number; percent: number }>();
  const { busy, error: actionError, run, clearError } = useManagementMutation();
  const pdf = useReportPdf();
  usePageName(page && `After-action report, ${page.incident.name}`);

  const load = useCallback(() => afterActionApi(teamId, incidentId).get().then(({ data }) => { setPage(data); setError(''); }).catch((err) => {
    const status = axios.isAxiosError(err) ? err.response?.status : undefined;
    setError(status === 404 ? 'This report is not available.' : status === 403 ? "Only this team's members can see its reports." : getErrorMessage(err, 'Could not load the report.'));
  }), [teamId, incidentId]);
  useEffect(() => { void load(); }, [load]);

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!page) return <CircularProgress aria-label="Loading the report" />;
  const { own, received, waiting, actions, incident } = page;
  const { timezone: zone } = incident;
  const api = afterActionApi(teamId, incidentId);
  const isSection = incident.team.id === teamId;
  const change = (name: string, failed: string, request: () => Promise<{ data: AfterActionPage }>) => run(name, failed, async () => setPage((await request()).data));
  const loadFile = (report: AfterActionReport) => (file: { id: number }) => api.file(report.id, file.id).then(({ data }) => data);
  const print = (reports: readonly AfterActionReport[], name: string) => void pdf.make(pdfName(incident.name, name), reports.map((report) => ({
    key: String(report.id), group: report.group_name, event: incident.name, exercise: isPractice(incident.kind), report, files: report.files, load: loadFile(report) })));
  const attach = (files: File[], report?: AfterActionReport) => void run('attach', 'Could not attach the file.', async () => {
    setProblem('');
    let target = report;
    if (!target) {
      // The form is the report, so nothing is copied into the questions.
      const blank = page.blank!;
      const { data } = await api.save({ ...saveOf({ ...draftOf(null), written_on: blank.written_on ?? '', completed_by: blank.completed_by ?? '', position: blank.position ?? '' }),
        group_name: blank.group_name, version: 0 });
      setPage(data);
      target = data.own!;
    }
    try {
      for (const file of files) setPage((await api.addFile(target.id, file, (percent) => setUpload({ id: target!.id, percent }))).data);
    } finally { setUpload(undefined); }
  });
  const attachTo = (report?: AfterActionReport, label = 'Attach a file') => (report?.files.length ?? 0) < MAX_REPORT_FILES && <AttachButton key="attach" label={label}
    describes={`Attach files to ${report?.group_name ?? 'the report'}`} busy={Boolean(busy)} progress={report && upload?.id === report.id ? upload.percent : undefined}
    onFiles={(files) => attach(files, report)} onProblem={setProblem} />;
  const files = (report: AfterActionReport, may: boolean) => <FileList files={report.files} zone={zone} load={loadFile(report)} busy={Boolean(busy)} error={actionError}
    remove={may ? (file) => change('remove', 'Could not remove the file.', () => api.removeFile(report.id, file.id)) : undefined} />;
  const words = (report: AfterActionReport) => <>
    <ReportText report={report} />
    {!hasText(report) && report.files.length > 0 && <Typography>{ATTACHED_ONLY}</Typography>}
    {!hasText(report) && !report.files.length && <Typography sx={{ color: 'text.secondary' }}>Nothing written yet.</Typography>}
  </>;
  const pdfButton = (label: string, reports: readonly AfterActionReport[], name: string) => <ManagementButton key={label} variant="outlined" startIcon={<PictureAsPdfIcon />}
    busy={pdf.busy} onClick={() => print(reports, name)}>{label}</ManagementButton>;
  const failure = problem || pdf.error || (!ask && actionError);
  const grouped = byQuestion(received);
  const anchor = (report: AfterActionReport) => `report-${report.id}`;

  return <Stack spacing={2}>
    <TeamTrail />
    <Box>
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}>
        <BackArrow to={`/teams/${teamId}/incidents/${incidentId}`} label="Back to the incident" />After-action report
      </Typography>
      <Typography sx={{ overflowWrap: 'anywhere' }}>{incident.name}</Typography>
    </Box>
    {isPractice(incident.kind) && <Alert severity="warning"><strong>EXERCISE.</strong> This is practice, not a real emergency.</Alert>}
    {failure && <TeamError message={failure} onReload={problem || pdf.error ? undefined : () => { clearError(); void load(); }} />}

    {/* ========== THE TEAM'S OWN ========== */}
    <Card title={isSection ? "Your section's report" : "Your team's report"} actions={own && <>
      {actions.write && <ManagementButton variant="outlined" disabled={Boolean(busy)} onClick={() => setAsk({ kind: 'write' })}>Edit</ManagementButton>}
      {actions.write && attachTo(own)}
      {pdfButton('Download PDF', [own], own.group_name)}
      {actions.send && <ManagementButton variant="contained" startIcon={<SendIcon />} disabled={Boolean(busy) || (!hasText(own) && !own.files.length)} onClick={() => setAsk({ kind: 'send' })}>Send to {incident.team.name}</ManagementButton>}
    </>}>
      {!own && <Typography sx={{ color: 'text.secondary' }}>No report yet.</Typography>}
      {!own && actions.write && <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
        <Button variant="outlined" sx={{ minHeight: 44 }} disabled={Boolean(busy)} onClick={() => setAsk({ kind: 'write' })}>Write it here</Button>
        {attachTo(undefined, 'Attach a filled-in form')}
      </Box>}
      {own && <>
        {own.sent_at && <Box><Chip size="small" color="success" label={`Sent to ${incident.team.name} ${teamTime(own.sent_at, zone)}`} sx={{ height: 'auto', '& .MuiChip-label': { whiteSpace: 'normal', py: 0.5 } }} /></Box>}
        {words(own)}
        {files(own, actions.write)}
      </>}
    </Card>

    {/* ========== RECEIVED BY THE SECTION ========== */}
    {isSection && (received.length > 0 || waiting.length > 0 || actions.enter) && <Card title="Reports received" actions={<>
      {received.length > 1 && <ToggleButtonGroup size="small" exclusive value={view} aria-label="Show the reports" onChange={(_, next) => { if (next) setView(next); }}>
        <ToggleButton value="team" sx={{ minHeight: 44 }}>By team</ToggleButton>
        <ToggleButton value="question" sx={{ minHeight: 44 }}>By question</ToggleButton>
      </ToggleButtonGroup>}
      {received.length > 0 && pdfButton('Download all as PDF', allReports(page), 'all')}
      {actions.enter && <ManagementButton variant="outlined" startIcon={<AddIcon />} disabled={Boolean(busy)} onClick={() => setAsk({ kind: 'add' })}>Add a report</ManagementButton>}
    </>}>
      {waiting.length > 0 && <Typography>No report yet from {listed(waiting.map(({ name }) => name))}.</Typography>}
      {!received.length && !waiting.length && <Typography sx={{ color: 'text.secondary' }}>Each linked team's report shows here once it is sent.</Typography>}
      {(view === 'team' || received.length < 2) && received.map((report) => <Box key={report.id} id={anchor(report)} component="article" aria-label={report.group_name} sx={{ borderTop: 1, borderColor: 'divider', pt: 2, scrollMarginTop: 80 }}>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 1, mb: 1 }}>
          <Box sx={{ minWidth: 0 }}>
            <Typography component="h3" sx={{ fontSize: '1.15rem', fontWeight: 600, overflowWrap: 'anywhere' }}>{report.group_name}</Typography>
            <Typography variant="body2" sx={{ color: 'text.secondary' }}>{report.on_behalf ? `Entered by ${report.updated_by}` : `Sent ${teamTime(report.sent_at, zone)}`}</Typography>
          </Box>
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
            {report.on_behalf && actions.enter && <>
              <ManagementButton disabled={Boolean(busy)} onClick={() => setAsk({ kind: 'change', report })}>Edit</ManagementButton>
              {attachTo(report)}
              <ManagementButton color="error" disabled={Boolean(busy)} onClick={() => setAsk({ kind: 'delete', report })}>Delete</ManagementButton>
            </>}
            {pdfButton('PDF', [report], report.group_name)}
          </Box>
        </Box>
        <Stack spacing={1.5}>{words(report)}{files(report, report.on_behalf && actions.enter)}</Stack>
      </Box>)}
      {view === 'question' && received.length > 1 && <>
        {grouped.attached.length > 0 && <Typography>Attached forms: {listed(grouped.attached.map((report) => report.group_name))}. See them under <strong>By team</strong>.</Typography>}
        {grouped.questions.map(({ key, label, answers }) => <Box key={key} component="article" aria-label={label} sx={{ borderTop: 1, borderColor: 'divider', pt: 2 }}>
          <Typography component="h3" sx={{ fontSize: '1.15rem', fontWeight: 600 }}>{label}</Typography>
          <Stack component="dl" spacing={1.5} sx={{ m: 0, mt: 1 }}>{answers.map(({ report, text }) => <Box key={report.id}>
            <Typography component="dt" sx={{ fontWeight: 600, overflowWrap: 'anywhere' }}>{report.group_name}</Typography>
            <Typography component="dd" sx={{ m: 0, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{text}</Typography>
          </Box>)}</Stack>
        </Box>)}
      </>}
    </Card>}

    {/* ========== DIALOGS ========== */}
    {ask?.kind === 'write' && <ReportDialog teamId={teamId} page={page} onSaved={setPage} onClose={() => setAsk(undefined)} />}
    {ask?.kind === 'add' && <ReportDialog teamId={teamId} page={page} received={null} onSaved={setPage} onClose={() => setAsk(undefined)} />}
    {ask?.kind === 'change' && <ReportDialog teamId={teamId} page={page} received={ask.report} onSaved={setPage} onClose={() => setAsk(undefined)} />}
    {ask?.kind === 'send' && own && <MemberDialog title={`Send to ${incident.team.name}?`} action="Send" busy={Boolean(busy)} error={actionError} onClose={() => { clearError(); setAsk(undefined); }}
      onSubmit={() => void run('send', 'Could not send the report.', async () => { setPage((await api.send(own.version)).data); setAsk(undefined); })}>
      <Typography>{incident.team.name}'s leaders will be able to read it. Other counties won't.</Typography>
    </MemberDialog>}
    {ask?.kind === 'delete' && <MemberDialog title="Delete this report?" action="Delete" color="error" busy={Boolean(busy)} error={actionError} onClose={() => { clearError(); setAsk(undefined); }}
      onSubmit={() => void run('delete', 'Could not delete the report.', async () => { setPage((await api.remove(ask.report.id, ask.report.version)).data); setAsk(undefined); })}>
      <Typography>The report from {ask.report.group_name} and its files are deleted for everyone and can't be brought back.</Typography>
    </MemberDialog>}
    {pdf.node}
  </Stack>;
}

export default function IncidentAfterAction() {
  const { teamId, incidentId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}>
    <AfterAction key={`${teamId}-${incidentId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} incidentId={Number(incidentId)} />
  </Container>;
}
