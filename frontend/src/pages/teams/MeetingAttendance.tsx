import { useState, type FormEvent } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, CircularProgress, Container,
  Dialog, DialogActions, DialogContent, DialogTitle, Paper, Stack, Table, TableBody, TableCell,
  TableContainer, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ReportFooter from '../../components/report/ReportFooter';
import ReportMasthead from '../../components/report/ReportMasthead';
import ReportPaper from '../../components/report/ReportPaper';
import ReportSectionTitle from '../../components/report/ReportSectionTitle';
import TitleLink from '../../components/shared/TitleLink';
import MonthPicker from '../../components/teams/report/MonthPicker';
import ReportHeader from '../../components/teams/report/ReportHeader';
import { table } from '../../components/teams/report/reportPrint';
import { useMonthReport } from '../../components/teams/report/useMonthReport';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import {
  attendanceLabels, representativeLabel, sectionMeetingsApi, type AttendanceCell, type AttendanceCounty,
  type AttendanceMeeting, type MeetingAttendance as AttendanceData,
} from '../../services/sectionMeetings';
import { recordDate } from '../../utils/dateUtils';
import { frozenCellTint, frozenTableProps, frozenTableSx } from '../../utils/frozenTable';
import { monthLabel } from '../../utils/monthlyReport';
import { teamViewKey } from '../../utils/teams';

const PRINT_ID = 'meeting-attendance-print';
const countyKey = (county: AttendanceCounty) => county.county_id === null ? `team-${county.team_id}` : `county-${county.county_id}`;
const count = (county: AttendanceCounty) => `${county.attended} of ${county.counted}`;
// The table covers twelve months, so the month and day say which meeting. Its year is in the details.
const shortDate = (meeting: AttendanceMeeting) =>
  new Date(`${meeting.date}T00:00:00Z`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', timeZone: 'UTC' });
const meetingLabel = (meeting: AttendanceMeeting) => `${recordDate(meeting.date)} · ${meeting.name}`;

// Ids, not rows: a refused save reloads the grid, and the dialog then shows
// what is there now.
interface Selection {
  countyId: number | null;
  teamId: number | null;
  meetingId: number;
}

function findSelected(data?: AttendanceData, selection?: Selection) {
  if (!data || !selection) return undefined;
  const { countyId, teamId, meetingId } = selection;
  const county = data.counties.find((row) => (countyId !== null && row.county_id === countyId)
    || (teamId !== null && row.team_id === teamId));
  const index = data.meetings.findIndex((meeting) => meeting.id === meetingId);
  return county && index >= 0 ? { county, meeting: data.meetings[index], cell: county.cells[index] } : undefined;
}

// One line per meeting on paper.
function cellText(cell: AttendanceCell) {
  const who = cell.who.length ? cell.who.map(representativeLabel).join('; ')
    : cell.represented_by && `${cell.represented_by} (entered by the section)`;
  return [attendanceLabels[cell.status], who].filter(Boolean).join(': ');
}

function MeetingTitle({ sectionId, meeting }: { sectionId: number; meeting: AttendanceMeeting }) {
  return <Box sx={{ overflowWrap: 'anywhere' }}>
    <TitleLink to={meeting.may_open ? `/teams/${sectionId}/activities/${meeting.id}` : undefined}>{meeting.name}</TitleLink>
    <Typography variant="body2">{recordDate(meeting.date)}{meeting.open && ' · In progress'}</Typography>
  </Box>;
}

// A column heading is the date alone when every meeting has the same name.
function MeetingHeading({ sectionId, meeting, named }: { sectionId: number; meeting: AttendanceMeeting; named: boolean }) {
  return (
    <TableCell sx={{ px: 1, whiteSpace: 'nowrap' }} title={meetingLabel(meeting)}>
      <TitleLink to={meeting.may_open ? `/teams/${sectionId}/activities/${meeting.id}` : undefined}>{shortDate(meeting)}</TitleLink>
      {(named || meeting.open) && <Typography
        variant="caption"
        noWrap
        sx={{
          color: "text.secondary",
          display: "block",
          maxWidth: 110
        }}>
        {meeting.open ? 'In progress' : meeting.name}
      </Typography>}
    </TableCell>
  );
}

function CellDetails({ cell }: { cell: AttendanceCell }) {
  return <Stack spacing={0.5}>
    <Typography>{attendanceLabels[cell.status]}</Typography>
    {cell.who.map((person, index) => <Typography variant="body2" key={index}>{representativeLabel(person)}</Typography>)}
    {/* The section's entry is used when there is no matching sign-in. */}
    {!cell.who.length && cell.represented_by && <Typography variant="body2">{cell.represented_by} · Entered by the section</Typography>}
  </Stack>;
}

export default function MeetingAttendance() {
  const { teamId } = useParams();
  const [params] = useSearchParams();
  const { user, adminModeOpen } = useAuth();
  const view = teamViewKey({ teamId, userId: user?.id, adminMode: adminModeOpen });
  return <AttendancePage key={`${view}:${params.get('month') ?? ''}`} sectionId={Number(teamId)} />;
}

function AttendancePage({ sectionId }: { sectionId: number }) {
  const { hasBar } = useTeamWorkspace();
  const [params, setParams] = useSearchParams();
  const asked = params.get('month') ?? '';
  const [selection, setSelection] = useState<Selection>();
  const [typed, setTyped] = useState('');
  const { data, loadError, error, clearError, busy, printing, send, download, print } = useMonthReport<AttendanceData>({
    get: sectionMeetingsApi(sectionId, asked).get,
    refused: "Only this section's leaders can see meeting attendance.",
    printId: PRINT_ID,
    pdf: (report) => ({
      filename: `meeting-attendance-${report.month}`,
      pageFooter: `${report.section_name} · Meeting attendance through ${monthLabel(report.month)}`,
    }),
  });
  const month = data?.month ?? asked;
  const attendance = sectionMeetingsApi(sectionId, month);

  const sameName = new Set(data?.meetings.map((meeting) => meeting.name)).size < 2;
  const selected = findSelected(data, selection);

  const change = async (remove: boolean) => {
    if (!selected || busy) return;
    const { county, meeting, cell } = selected;
    const countyId = county.county_id;
    if (remove && countyId === null) return;
    const saved = await send(() => remove && countyId !== null
      ? attendance.remove(meeting.id, countyId, cell.version)
      : attendance.save(meeting.id, county, cell.version, typed), remove ? 'Could not remove the entry.' : 'Could not save the entry.');
    // After a failure the dialog stays open, with what was typed.
    if (saved) setSelection(undefined);
  };
  const close = () => { clearError(); setSelection(undefined); };
  const cellButton = (county: AttendanceCounty, meeting: AttendanceMeeting, cell: AttendanceCell) =>
    <Button sx={{ minHeight: 44, minWidth: 44, px: 0, justifyContent: 'flex-start', textTransform: 'none', whiteSpace: 'nowrap',
      color: cell.status === 'present' ? 'success.main' : 'text.secondary' }}
      aria-label={`${county.name}, ${meetingLabel(meeting)}, ${attendanceLabels[cell.status]}`}
      onClick={() => { clearError(); setTyped(cell.represented_by ?? '');
        setSelection({ countyId: county.county_id, teamId: county.team_id, meetingId: meeting.id }); }}>
      {attendanceLabels[cell.status]}
    </Button>;

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}>
      <Stack spacing={2}>
        {/* ========== PAGE HEADER ========== */}
        <ReportHeader title="Meeting attendance" back={hasBar ? undefined : { to: `/teams/${sectionId}`, label: 'Back to the section' }}
          ready={Boolean(data?.meetings.length)} printing={Boolean(printing)} onPdf={print}
          onCsv={() => void download(attendance.csv, `meeting-attendance-${month}.csv`)} />
        {loadError && <Alert severity="error">{loadError}</Alert>}
        {!data && !loadError && <CircularProgress aria-label="Loading meeting attendance" />}
        {error && !selected && <Alert severity="error" onClose={clearError}>{error}</Alert>}
        {data && <>
          <MonthPicker month={data.month} timezone={data.timezone} onChange={(next) => setParams({ month: next })} />
          {/* Shows when the selected year has no meetings. */}
          {data.meetings.length === 0 && <Alert severity="info">
            Start a meeting from Activities.
            ECs and alternates who sign in count for their county.
          </Alert>}
          {data.meetings.length > 0 && data.counties.length === 0 && <Alert severity="info">Add counties from Counties.</Alert>}

          {/* ========== DESKTOP GRID ========== */}
          {/* The meetings' one name is given once, not over every column. */}
          {data.meetings.length > 0 && data.counties.length > 0 && sameName &&
            <Typography
              sx={{
                color: "text.secondary",
                display: { xs: 'none', md: 'block' }
              }}>{data.meetings[0].name}</Typography>}
          {data.meetings.length > 0 && data.counties.length > 0 &&
            <TableContainer component={Paper} {...frozenTableProps}
              sx={(theme) => ({ ...frozenTableSx(theme), display: { xs: 'none', md: 'block' } })}>
              <Table size="small" aria-label="Meeting attendance by county">
                <TableHead><TableRow>
                  <TableCell>County</TableCell>
                  {/* Before the meetings, so a full year doesn't push it off the screen. */}
                  <TableCell>Attended</TableCell>
                  {data.meetings.map((meeting) => <MeetingHeading key={meeting.id} sectionId={sectionId} meeting={meeting} named={!sameName} />)}
                </TableRow></TableHead>
                <TableBody>{data.counties.map((county) => <TableRow key={countyKey(county)} sx={(theme) => ({
                  '&:nth-of-type(odd)': { backgroundColor: theme.palette.action.hover, ...frozenCellTint(theme.palette.action.hover) },
                })}>
                  <TableCell scope="row" role="rowheader" sx={{ minWidth: 190, maxWidth: 240, overflowWrap: 'anywhere' }}>{county.name}</TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>{county.counted ? count(county) : '-'}</TableCell>
                  {data.meetings.map((meeting, index) => <TableCell key={meeting.id} sx={{ px: 1 }}>{cellButton(county, meeting, county.cells[index])}</TableCell>)}
                </TableRow>)}</TableBody>
              </Table>
            </TableContainer>}

          {/* ========== PHONE CARDS ========== */}
          {data.meetings.length > 0 && <Box sx={{ display: { xs: 'block', md: 'none' } }}>
            {data.counties.map((county) => {
              const last = data.meetings[county.cells.findIndex((cell) => cell.status === 'present')];
              return (
                <Accordion key={countyKey(county)} disableGutters>
                  <AccordionSummary expandIcon={<ExpandMoreIcon />} sx={{ minHeight: 44, overflowWrap: 'anywhere' }}>
                    <Stack>
                      <Typography>{county.name}</Typography>
                      <Typography variant="body2" sx={{
                        color: "text.secondary"
                      }}>
                        {county.counted ? `Attended ${count(county)}${last ? `, last ${recordDate(last.date)}` : ''}` : attendanceLabels[county.cells[0].status]}
                      </Typography>
                    </Stack>
                  </AccordionSummary>
                  <AccordionDetails><Stack spacing={1}>
                    {data.meetings.map((meeting, index) => <Box key={meeting.id} sx={{ display: 'grid', alignItems: 'center', gap: 1,
                      gridTemplateColumns: 'minmax(0, 1fr) auto', justifyItems: 'start' }}>
                      <MeetingTitle sectionId={sectionId} meeting={meeting} />
                      {cellButton(county, meeting, county.cells[index])}
                    </Box>)}
                  </Stack></AccordionDetails>
                </Accordion>
              );
            })}
          </Box>}

          {/* ========== COUNTY AT ONE MEETING ========== */}
          {selected && <Dialog open fullWidth maxWidth="xs" aria-labelledby="attendance-detail-title"
            onClose={busy ? undefined : close}
            slotProps={{
              paper: { component: 'form', onSubmit: (event: FormEvent) => { event.preventDefault(); if (typed.trim()) void change(false); } }
            }}>
            <DialogTitle id="attendance-detail-title">{selected.county.name}</DialogTitle>
            <DialogContent><Stack spacing={2} sx={{ pt: 1, overflowWrap: 'anywhere' }}>
              <MeetingTitle sectionId={sectionId} meeting={selected.meeting} />
              <CellDetails cell={selected.cell} />
              {error && <Alert severity="error">{error}</Alert>}
              {data.actions.edit && <TextField label="Entered by the section" value={typed} disabled={busy}
                placeholder="Pat Example, W1PINE" onChange={(event) => setTyped(event.target.value)} slotProps={{
                htmlInput: { maxLength: 200 }
              }} />}
            </Stack></DialogContent>
            <DialogActions sx={{ flexWrap: 'wrap' }}>
              <Button disabled={busy} sx={{ minHeight: 44 }} onClick={close}>Close</Button>
              {data.actions.edit && selected.cell.version > 0 &&
                <Button color="error" disabled={busy} sx={{ minHeight: 44 }} onClick={() => void change(true)}>Remove entry</Button>}
              {data.actions.edit && <Button variant="contained" type="submit" disabled={busy || !typed.trim()} sx={{ minHeight: 44 }}>Save entry</Button>}
            </DialogActions>
          </Dialog>}

          {/* ========== PDF COPY ========== */}
          {printing && <Box aria-hidden sx={{ position: 'fixed', top: 0, left: '-10000px', width: 800 }}>
            <ReportPaper id={PRINT_ID}>
              <ReportMasthead eyebrow="Meeting attendance by county" title={data.section_name} when={`Year ending ${monthLabel(data.month)}`} />
              {data.counties.map((county) => <Box key={countyKey(county)} data-pdf-avoid-break="true" sx={{ overflowWrap: 'anywhere' }}>
                <ReportSectionTitle>{county.name}{county.counted > 0 && ` · attended ${count(county)}`}</ReportSectionTitle>
                <Box component="table" sx={{ ...table, tableLayout: 'fixed' }}><tbody>
                  {data.meetings.map((meeting, index) => <tr key={meeting.id}>
                    <td>{meetingLabel(meeting)}{meeting.open && ' · In progress'}</td>
                    <td>{cellText(county.cells[index])}</td>
                  </tr>)}
                </tbody></Box>
              </Box>)}
              <ReportFooter generatedAt={printing} />
            </ReportPaper>
          </Box>}
        </>}
      </Stack>
    </Container>
  );
}
