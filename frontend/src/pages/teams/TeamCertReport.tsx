import { useEffect, useState, type ReactNode } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Chip, CircularProgress, Container, Link, Paper, Stack, TextField, Typography } from '@mui/material';
import FileDownloadIcon from '@mui/icons-material/FileDownload';
import BackArrow from '../../components/teams/BackArrow';
import { ManagementList } from '../../components/teams/manage/ManagementControls';
import TeamTrail from '../../components/teams/TeamTrail';
import { useAuth } from '../../contexts/AuthContext';
import { teamCertReportApi, type CertReportData } from '../../services/teamCertReport';
import { getErrorMessage } from '../../utils/apiErrors';
import { completeDate } from '../../utils/certReport';
import { recordDate } from '../../utils/dateUtils';
import { usePageName } from '../../utils/pageTitle';
import { zoneName } from '../../utils/tagBoard';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../utils/teamExport';
import { plural } from '../../utils/teamHours';
import { teamViewKey } from '../../utils/teams';

const panel = { p: { xs: 2, sm: 3 }, overflowWrap: 'anywhere' } as const;
const figureGrid = { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: 2, m: 0 } as const;

const SUMMARY: [keyof CertReportData['summary'], string][] = [
  ['members', 'Current members'], ['exercises', 'Exercises'], ['deployments', 'Deployments'],
  ['training_events', 'Training events'], ['nets', 'Nets'], ['person_hours', 'Person-hours'], ['courses', 'Courses completed'],
];

const has = (query: string, ...values: string[]) => values.join(' ').toLocaleLowerCase().includes(query);
const personName = (row: { name: string; callsign: string }) => [row.name, row.callsign].filter(Boolean).join(' · ');
const span = (first: string, last: string) => `${recordDate(first)} to ${recordDate(last)}`;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <Paper component="section" aria-label={title} sx={panel}>
    <Stack spacing={1}>
      <Typography variant="h6" component="h2">{title}</Typography>
      {children}
    </Stack>
  </Paper>;
}

function Line({ title, details }: { title: ReactNode; details: string[] }) {
  return (
    <Box component="li">
      <Typography component="div">{title}</Typography>
      {details.filter(Boolean).map((text, index) => <Typography key={index} variant="body2" sx={{
        color: "text.secondary"
      }}>{text}</Typography>)}
    </Box>
  );
}

// ========== ANNUAL CERT REPORT ==========
// Remounted (key) for each team, account and admin mode, so one viewer's report
// is never shown to the next.
export default function TeamCertReport() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <CertReportPage key={teamViewKey({ teamId, userId: user?.id, adminMode: adminModeOpen })} />;
}

function CertReportPage() {
  const { teamId } = useParams();
  const id = Number(teamId);
  const [params, setParams] = useSearchParams();
  const ending = params.get('ending') ?? '';
  // What is in the date box, which may be part typed.
  const [typed, setTyped] = useState<string>();
  // Kept with the date it was asked for, so old figures never sit under a new one.
  const [answer, setAnswer] = useState<{ ending: string; data?: CertReportData; error?: string }>();
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState('');
  const current = answer?.ending === ending ? answer : undefined;
  const data = current?.data;
  usePageName(data?.team_name);
  const today = new Date().toLocaleDateString('en-CA');

  useEffect(() => {
    let active = true;
    setDownloadError('');
    teamCertReportApi.get(id, ending).then((response) => {
      if (active) setAnswer({ ending, data: response.data });
    }).catch((err) => {
      if (!active) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      setAnswer({ ending, error: status === 403 ? 'Only team administrators and roster managers over the whole team can see this report.'
        : status === 404 ? 'Page unavailable.' : getErrorMessage(err, 'Could not load the report.') });
    });
    return () => { active = false; };
  }, [id, ending]);

  const download = async () => {
    if (!data) return;
    setDownloading(true); setDownloadError('');
    try {
      const response = await teamCertReportApi.xlsx(id, data.ending);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'], `cert-report-${data.ending}.xlsx`));
    } catch (err) {
      setDownloadError(await blobErrorMessage(err, 'Could not make the spreadsheet.'));
    } finally {
      setDownloading(false);
    }
  };

  const pickEnding = (value: string) => {
    setTyped(value);
    if (completeDate(value, today)) setParams({ ending: value }, { replace: true });
  };

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}>
      <TeamTrail />
      <Stack spacing={2}>
        {/* ========== PAGE HEADER ========== */}
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
          <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, minWidth: 0 }}>
            <BackArrow to={`/teams/${teamId}/hours`} label="Back to Hours" />Annual CERT report
          </Typography>
          {data && <Button color="inherit" startIcon={downloading ? <CircularProgress size={20} color="inherit" /> : <FileDownloadIcon />}
            disabled={downloading} sx={{ minHeight: 44 }} onClick={() => void download()}>Spreadsheet</Button>}
        </Box>

        {/* ========== PERIOD ========== */}
        <Paper sx={{ p: 2 }}><Stack spacing={1}>
          <TextField
            type="date"
            label="12 months ending"
            size="small"
            sx={{ maxWidth: 220 }}
            value={typed ?? (ending || data?.ending || '')}
            onChange={(event) => pickEnding(event.target.value)}
            slotProps={{
              htmlInput: { max: today },
              inputLabel: { shrink: true }
            }} />
          {data && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            {span(data.first_day, data.last_day)} · {zoneName(data.timezone)}
          </Typography>}
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            The Maine Emergency Management Agency&apos;s CERT Guidebook asks for this report by July 31 each year. Check the
            spreadsheet, add to it, then send it to the State CERT Coordinator.
          </Typography>
          <Typography variant="body2">ECTLogger doesn&apos;t keep dates of birth. Fill in that column in the spreadsheet.</Typography>
        </Stack></Paper>

        {downloadError && <Alert severity="error" onClose={() => setDownloadError('')}>{downloadError}</Alert>}
        {current?.error && <Alert severity="error">{current.error}</Alert>}
        {!current && <CircularProgress aria-label="Loading the report" />}
        {data && <>
          <Section title="Summary">
            <Box component="dl" sx={figureGrid}>
              {SUMMARY.map(([key, label]) => <Box key={key}>
                <Typography component="dt" variant="body2" sx={{
                  color: "text.secondary"
                }}>{label}</Typography>
                <Typography component="dd" variant="h5" sx={{ m: 0 }}>{data.summary[key]}</Typography>
              </Box>)}
            </Box>
            {data.unrecorded > 0 && <Typography variant="body2">
              People and hours leave out {plural(data.unrecorded, 'entry', 'entries')} that can&apos;t be counted yet.{' '}
              <Link component={RouterLink} to={`/teams/${teamId}/hours?period=${data.first_day}..${data.last_day}`}>See Hours</Link>
            </Typography>}
          </Section>

          <Section title="Activities">
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>Regular nets are counted in the summary and not listed here.</Typography>
            <ManagementList items={data.activities} label="activities" empty="No activities in these 12 months."
              matches={(row, query) => has(query, row.name, row.type, row.date, recordDate(row.date))}
              render={(row) => <Line key={row.key} title={row.name} details={[
                `${recordDate(row.date)} · ${row.type} · ${plural(row.people, 'person', 'people')} · ${plural(row.person_hours, 'person-hour', 'person-hours')}`,
                row.details,
              ]} />} />
          </Section>

          <Section title="Training completed">
            <ManagementList items={data.completed} label="courses completed" empty="No courses recorded in these 12 months."
              matches={(row, query) => has(query, row.name, row.callsign, row.course)}
              render={(row) => <Line key={`${row.membership_id}-${row.course}-${row.completed_on}`} title={row.course} details={[
                `${personName(row)} · ${recordDate(row.completed_on)} · ${row.checked ? 'Checked by staff' : 'Not checked by staff'}`,
              ]} />} />
          </Section>

          <Section title="Training scheduled">
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {span(data.next_first_day, data.next_last_day)}. A repeating activity lists its next date only.
            </Typography>
            <ManagementList items={data.scheduled} label="planned dates" empty="No training planned."
              matches={(row, query) => has(query, row.name, row.courses, row.place)}
              render={(row) => <Line key={row.id} title={row.name} details={[
                [recordDate(row.date), row.place, row.repeats].filter(Boolean).join(' · '),
                row.courses && `Courses: ${row.courses}`,
              ]} />} />
          </Section>

          <Section title="Roster">
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              The spreadsheet has these columns: name, callsign, member status, date of birth, street address, town, county,
              certifications, unit and duties.
            </Typography>
            <ManagementList items={data.roster} label="members" empty="No current members."
              matches={(row, query) => has(query, row.name, row.callsign, row.certifications, row.unit, row.duties)}
              render={(row) => <Line key={row.membership_id} title={<>
                {personName(row)}
                {row.status === 'Trainee' && <Chip size="small" label="Trainee" sx={{ ml: 1 }} />}
              </>} details={[
                `Certifications: ${row.certifications || 'none recorded'}`,
                `Unit: ${row.unit || 'none'}`,
                row.duties && `Duties: ${row.duties}`,
              ]} />} />
          </Section>
        </>}
      </Stack>
    </Container>
  );
}
