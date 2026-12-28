import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import axios from 'axios';
import {
  Alert, Box, Button, Chip, CircularProgress, Container, IconButton, MenuItem, Paper, Snackbar, Stack, TextField, Tooltip, Typography,
} from '@mui/material';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import LinkOffIcon from '@mui/icons-material/LinkOff';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import TeamError from '../../components/teams/TeamError';
import TitleLink from '../../components/shared/TitleLink';
import { AttachDialog, CreateNetsDialog, IncidentDialog, PeriodsDialog, RemindersDialog, remindersLine } from '../../components/teams/incidents/IncidentDialogs';
import StatusBoard, { QuestionsDialog } from '../../components/teams/incidents/StatusBoard';
import { CountyNets, TotalsTable } from '../../components/teams/incidents/Totals';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useAuth } from '../../contexts/AuthContext';
import ReportFooter from '../../components/report/ReportFooter';
import ReportMasthead from '../../components/report/ReportMasthead';
import ReportPaper from '../../components/report/ReportPaper';
import { table } from '../../components/teams/report/reportPrint';
import { incidentApi, sectionNetsApi, type Incident, type IncidentRecord } from '../../services/teamIncidents';
import { ownLine, receivedLine } from '../../utils/afterAction';
import { getErrorMessage } from '../../utils/apiErrors';
import { currentPeriod, INCIDENT_KINDS, isPractice, minutesText, NET_STATUS, netsByPeriod, openedLine, periodLabel, REMIND_MINUTES } from '../../utils/incidents';
import { exportElementToPdf } from '../../utils/pdfExport';
import { usePageName } from '../../utils/pageTitle';
import { teamTime } from '../../utils/tagBoard';

const REFRESH = 30_000;
const SHEET_ID = 'status-sheet-print';
const RECORD_PATH = { net: 'nets', activity: 'activities', deployment: 'deployments' };
type DialogName = 'change' | 'periods' | 'nets' | 'attach' | 'reminders' | 'questions';

function Section({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  return <Paper sx={{ p: { xs: 2, sm: 3 } }}><Stack spacing={2}>
    <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 1 }}>
      <Typography variant="h6" component="h2">{title}</Typography>
      {actions && <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>{actions}</Box>}
    </Box>
    {children}
  </Stack></Paper>;
}

function IncidentPage({ teamId, incidentId }: { teamId: number; incidentId: number }) {
  const [incident, setIncident] = useState<Incident>();
  const [error, setError] = useState('');
  const [dialog, setDialog] = useState<DialogName>();
  const [period, setPeriod] = useState<number | null>();
  const [printing, setPrinting] = useState('');
  const [notice, setNotice] = useState('');
  const { busy, error: actionError, run } = useManagementMutation();
  usePageName(incident?.name);

  const load = useCallback((background = false) => incidentApi(teamId).get(incidentId, background).then(({ data }) => { setIncident(data); setError(''); }).catch((err) => {
    if (background) return;
    const status = axios.isAxiosError(err) ? err.response?.status : undefined;
    setError(status === 404 ? 'This incident is not available.' : status === 403 ? "Only this team's members can see its incidents." : getErrorMessage(err, 'Could not load the incident.'));
  }), [teamId, incidentId]);
  useEffect(() => { void load(); }, [load]);
  // Several people enter reports at once during one, so the page keeps up. Not while a dialog is open.
  const open = Boolean(incident && !incident.closed_at);
  useEffect(() => {
    if (!open || dialog) return undefined;
    const timer = setInterval(() => { if (!document.hidden) void load(true); }, REFRESH);
    return () => clearInterval(timer);
  }, [open, dialog, load]);
  // The blank sheet is drawn only while its PDF is being made.
  useEffect(() => {
    if (!printing || !incident) return;
    exportElementToPdf(SHEET_ID, { filename: 'status-sheet', pageFooter: `${incident.team.name} · ${incident.name}`, addTimestamp: false })
      .catch(() => setNotice('Could not make the PDF.')).finally(() => setPrinting(''));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [printing]);

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!incident) return <CircularProgress aria-label="Loading the incident" />;
  const { actions, timezone: zone } = incident;
  const own = incident.team.id === teamId;
  const api = incidentApi(teamId);
  const change = (name: string, failed: string, request: () => Promise<{ data: Incident }>) => void run(name, failed, async () => setIncident((await request()).data));
  const button = (name: DialogName, label: string) => <Button key={name} variant="outlined" sx={{ minHeight: 44 }} disabled={Boolean(busy)} onClick={() => setDialog(name)}>{label}</Button>;
  const detach = (record: Pick<IncidentRecord, 'kind' | 'id' | 'name'>) => <Tooltip title="Take off the incident"><IconButton aria-label={`Take ${record.name} off the incident`} disabled={Boolean(busy)} sx={{ minWidth: 44, minHeight: 44 }}
    onClick={() => change('detach', 'Could not take it off.', () => api.link(incident.id, record, false))}><LinkOffIcon fontSize="small" /></IconButton></Tooltip>;
  const copyText = () => void run('copy', 'Could not copy the totals.', async () => {
    const nets = incident.participation!.nets;
    const day = (at: string) => new Date(at).toLocaleDateString('en-CA', { timeZone: zone });
    const { data } = await sectionNetsApi(teamId).text({ first: day(nets[0].started_at), last: day(nets[nets.length - 1].started_at), net_id: nets.map((net) => net.id) });
    await navigator.clipboard.writeText(data);
    setNotice('Copied. Paste it into a Winlink message or an email.');
  });
  const props = { teamId, incident, onClose: () => setDialog(undefined), onSaved: setIncident, onReload: () => { setDialog(undefined); void load(); } };
  // The board on screen, and the one the blank sheet is for.
  const shownPeriod = period === undefined ? currentPeriod(incident.periods) : period;
  const board = incident.status?.find((item) => item.period_id === shownPeriod) ?? incident.status?.[0];

  return <Stack spacing={2}>
    <TeamTrail />
    <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
      <BackArrow to={`/teams/${teamId}/incidents`} label="Back to the incidents" />{incident.name}
    </Typography>
    {isPractice(incident.kind) && <Alert severity="warning"><strong>EXERCISE.</strong> This is practice, not a real emergency.</Alert>}
    {actionError && <TeamError message={actionError} onReload={() => void load()} />}

    {/* ========== WHAT IT IS ========== */}
    <Paper sx={{ p: { xs: 2, sm: 3 } }}><Stack spacing={1.5}>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
        <Chip size="small" label={INCIDENT_KINDS[incident.kind]} color={incident.kind === 'real' ? 'primary' : 'default'} />
        {incident.closed_at && <Chip size="small" variant="outlined" label="Closed" />}
      </Box>
      <Typography variant="body2">{openedLine(incident, zone)}{!own && `. Run by ${incident.team.name}`}</Typography>
      {(incident.agency || incident.agency_reference) && <Typography variant="body2">{[incident.agency, incident.agency_reference && `Incident number ${incident.agency_reference}`].filter(Boolean).join(' · ')}</Typography>}
      {incident.teams.length > 0 && <Typography variant="body2">Also taking part: {incident.teams.map((team) => team.name).join(', ')}</Typography>}
      {/* Whoever is reading: their own reminders, over the team's choice. */}
      {!incident.closed_at && <TextField select size="small" label="Remind me before each net" value={incident.own_minutes === null ? 'team' : String(incident.own_minutes)} sx={{ maxWidth: 360 }} disabled={Boolean(busy)}
        onChange={(e) => change('remind', 'Could not save your reminder.', () => api.ownReminder(incident.id, e.target.value === 'team' ? null : Number(e.target.value)))} helperText="By email, and on screen while ECTLogger is open">
        <MenuItem value="team">{incident.team_minutes ? "Follow my team's choice" : "Follow my team's choice (none set)"}</MenuItem>
        {REMIND_MINUTES.map((minutes) => <MenuItem key={minutes} value={String(minutes)}>{minutesText(minutes)}</MenuItem>)}
        <MenuItem value="0">Don't remind me</MenuItem>
      </TextField>}
      {actions.manage && <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
        {!incident.closed_at && <Button variant="outlined" startIcon={<EditOutlinedIcon />} sx={{ minHeight: 44 }} onClick={() => setDialog('change')}>Change</Button>}
        <Button variant="outlined" sx={{ minHeight: 44 }} disabled={Boolean(busy)} onClick={() => change('close', 'Could not change the incident.', () => api.update(incident.id, {
          name: incident.name, kind: incident.kind, agency: incident.agency, agency_reference: incident.agency_reference, version: incident.version, closed: !incident.closed_at }))}>
          {incident.closed_at ? 'Reopen' : 'Close the incident'}</Button>
      </Box>}
      {actions.manage && !incident.closed_at && <Typography variant="body2" sx={{ color: 'text.secondary' }}>Closing the incident stops its reminders. It closes none of its nets, activities or deployments.</Typography>}
    </Stack></Paper>

    {/* ========== NETS ========== */}
    <Section title="Nets" actions={actions.attach && <>{button('nets', 'Make nets')}{button('attach', 'Attach')}{actions.manage && button('periods', incident.periods.length ? 'Change periods' : 'Set periods')}</>}>
      {!incident.nets.length && !incident.periods.length && <Typography sx={{ color: 'text.secondary' }}>No nets yet.</Typography>}
      {(incident.nets.length > 0 || incident.periods.length > 0) && netsByPeriod(incident).map((group) => <Box key={String(group.id)}>
        {incident.periods.length > 0 && <Typography sx={{ fontWeight: 600 }}>{periodLabel(incident.periods, group.id, zone)}</Typography>}
        {!group.nets.length && <Typography variant="body2" sx={{ color: 'text.secondary' }}>No nets in this period</Typography>}
        {group.nets.map((net) => <Box key={net.id} sx={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) auto', alignItems: 'center', gap: 1, minHeight: 44, overflowWrap: 'anywhere' }}>
          <Box><TitleLink to={`/nets/${net.id}`}>{net.name}</TitleLink>
            <Typography variant="body2" sx={{ color: 'text.secondary' }}>{[net.starts_at && teamTime(net.starts_at, zone), NET_STATUS[net.status], net.check_ins > 0 && (net.check_ins === 1 ? '1 check-in' : `${net.check_ins} check-ins`),
              net.team.id !== incident.team.id && net.team.name].filter(Boolean).join(' · ')}</Typography></Box>
          {actions.attach && net.team.id === teamId && detach({ kind: 'net', id: net.id, name: net.name })}
        </Box>)}
      </Box>)}
    </Section>

    {/* ========== REMINDERS ========== */}
    {actions.attach && <Section title="Net reminders" actions={button('reminders', 'Choose who')}><Typography>{remindersLine(incident)}</Typography></Section>}

    {/* ========== STATUS BOARD ========== */}
    {incident.status && <Section title={own ? 'County status' : "Your county's status"} actions={own && <>
      {board && <Button variant="outlined" sx={{ minHeight: 44 }} disabled={Boolean(printing)} onClick={() => setPrinting(new Date().toLocaleString())}>Print a blank sheet</Button>}
      {actions.manage && button('questions', 'Questions')}</>}>
      <StatusBoard teamId={teamId} incident={incident} board={board} onPeriod={setPeriod} onSaved={setIncident} />
    </Section>}

    {/* ========== CHECK-INS ========== */}
    {incident.participation && <Section title="Check-ins by county" actions={incident.participation.nets.length > 0 && <Button variant="outlined" startIcon={<ContentCopyIcon />} sx={{ minHeight: 44 }} disabled={Boolean(busy)} onClick={copyText}>Copy as text</Button>}>
      {incident.participation.nets.length ? <TotalsTable data={incident.participation} /> : <Typography sx={{ color: 'text.secondary' }}>Totals start with the section's first net on the incident.</Typography>}
    </Section>}
    {incident.own_check_ins && <Section title="Your county's check-ins">
      {incident.own_check_ins.length ? <CountyNets nets={incident.own_check_ins} zone={zone} /> : <Typography sx={{ color: 'text.secondary' }}>None of {incident.team.name}'s nets on the incident have started.</Typography>}
    </Section>}

    {/* ========== THE TEAM'S OTHER RECORDS ========== */}
    {(incident.records.length > 0 || actions.attach) && <Section title="Activities and deployments" actions={actions.attach && button('attach', 'Attach')}>
      {!incident.records.length && <Typography sx={{ color: 'text.secondary' }}>None attached.</Typography>}
      {incident.records.map((record) => <Box key={`${record.kind}-${record.id}`} sx={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) auto', alignItems: 'center', gap: 1, minHeight: 44, overflowWrap: 'anywhere' }}>
        <Box><TitleLink to={`/teams/${teamId}/${RECORD_PATH[record.kind]}/${record.id}`}>{record.name}</TitleLink>
          <Typography variant="body2" sx={{ color: 'text.secondary' }}>{record.kind === 'activity' ? 'Activity' : 'Deployment'}{record.closed && ', closed'}</Typography></Box>
        {actions.attach && detach(record)}
      </Box>)}
    </Section>}

    {/* ========== AFTER-ACTION REPORT ========== */}
    <Section title="After-action report" actions={<Button component={RouterLink} to={`/teams/${teamId}/incidents/${incident.id}/after-action`} variant="outlined" sx={{ minHeight: 44 }}>
      {incident.after_action.own === 'none' && actions.manage ? 'Write or attach' : 'Open'}</Button>}>
      <Typography>{[ownLine(incident.after_action.own, incident.team.name, !own && incident.questions !== null), receivedLine(incident.after_action)].filter(Boolean).join(' ')}</Typography>
    </Section>

    {dialog === 'change' && <IncidentDialog {...props} />}
    {dialog === 'periods' && <PeriodsDialog {...props} />}
    {dialog === 'nets' && <CreateNetsDialog {...props} />}
    {dialog === 'attach' && <AttachDialog {...props} />}
    {dialog === 'reminders' && <RemindersDialog {...props} />}
    {dialog === 'questions' && <QuestionsDialog teamId={teamId} onClose={props.onClose} onSaved={() => void load()} />}
    <Snackbar open={Boolean(notice)} autoHideDuration={5000} onClose={() => setNotice('')} message={notice} />

    {/* ========== BLANK STATUS SHEET (PDF) ========== */}
    {printing && board && <Box aria-hidden sx={{ position: 'fixed', top: 0, left: '-10000px', width: 800 }}>
      <ReportPaper id={SHEET_ID}>
        <ReportMasthead eyebrow={isPractice(incident.kind) ? 'EXERCISE · Status by county' : 'Status by county'} title={incident.name} when={periodLabel(incident.periods, board.period_id, zone)} />
        <Box component="table" sx={{ ...table, tableLayout: 'auto', '& td, & th': { border: '1px solid #999', p: 0.5, verticalAlign: 'top', overflowWrap: 'break-word', textAlign: 'left' }, '& th': { fontSize: 11 } }}>
          <thead><tr><th style={{ width: 96 }}>County</th><th style={{ width: 48 }}>Time</th>{incident.questions?.map(({ question, choices }, _, all) => <th key={question} style={{ width: `${Math.floor(80 / all.length)}%` }}>{question}
            {choices.length > 0 && <div style={{ fontWeight: 400, fontSize: 10 }}>{choices.join(' / ')}</div>}</th>)}</tr></thead>
          <tbody>{board.counties.map((county) => <tr key={county.county_id} style={{ height: 40 }} data-pdf-avoid-break="true"><td>{county.name}</td><td />{incident.questions?.map(({ question }) => <td key={question} />)}</tr>)}</tbody>
        </Box>
        <ReportFooter generatedAt={printing} />
      </ReportPaper>
    </Box>}
  </Stack>;
}

export default function TeamIncident() {
  const { teamId, incidentId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}>
    <IncidentPage key={`${teamId}-${incidentId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} incidentId={Number(incidentId)} />
  </Container>;
}
