import { useState } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import {
  Alert, Box, Button, CircularProgress, Container, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, Link, MenuItem,
  Paper, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, Tooltip, Typography,
} from '@mui/material';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import ReportFooter from '../../components/report/ReportFooter';
import ReportMasthead from '../../components/report/ReportMasthead';
import ReportPaper from '../../components/report/ReportPaper';
import ReportSectionTitle from '../../components/report/ReportSectionTitle';
import TitleLink from '../../components/shared/TitleLink';
import ExerciseDialog from '../../components/teams/exercises/ExerciseDialog';
import { ManagementList, managementRow, stripedRows } from '../../components/teams/manage/ManagementControls';
import ReportHeader from '../../components/teams/report/ReportHeader';
import { table } from '../../components/teams/report/reportPrint';
import { useMonthReport } from '../../components/teams/report/useMonthReport';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import {
  exercisesApi, type ExerciseCounty, type ExerciseLine, type ExerciseYear, type TeamExercise,
} from '../../services/teamExercises';
import { recordDate } from '../../utils/dateUtils';
import { countyStatus, exerciseSummary, messagesLine, messagesText, progressText, reportText, typeLabel } from '../../utils/exercises';
import { frozenCellTint, frozenTableProps, frozenTableSx } from '../../utils/frozenTable';
import { personLabel } from '../../utils/tagBoard';
import { yearChoices } from '../../utils/teamHours';
import { teamViewKey } from '../../utils/teams';

const PRINT_ID = 'exercise-year-print';
const panel = { p: { xs: 2, sm: 3 }, overflowWrap: 'anywhere' } as const;
const phone = { display: { xs: 'block', md: 'none' } } as const;
const wide = { display: { xs: 'none', md: 'block' } } as const;

// ========== A TEAM'S EXERCISE YEAR ==========
// Remounted (key) for each team, year and viewer, so one viewer's figures are never shown to the next.
export default function TeamExercises() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const [params] = useSearchParams();
  return <ExercisesPage key={`${teamViewKey({ teamId, userId: user?.id, adminMode: adminModeOpen })}-${params.get('year') ?? ''}`} teamId={Number(teamId)} />;
}

function EditButton({ line, edit }: { line: TeamExercise; edit: (line: TeamExercise) => void }) {
  return line.may_edit ? <Tooltip title="Exercise details">
    <IconButton aria-label={`Exercise details for ${line.name}`} sx={{ minWidth: 44, minHeight: 44 }} onClick={() => edit(line)}>
      <EditOutlinedIcon fontSize="small" />
    </IconButton>
  </Tooltip> : null;
}

// The number, which opens the names for whoever may read them on the activity itself.
function TookPart({ line, open, words }: { line: TeamExercise; open: (line: TeamExercise) => void; words?: boolean }) {
  const text = words ? `${line.took_part} took part` : String(line.took_part);
  return line.people?.length ? <Button size="small" aria-label={`${line.took_part} took part in ${line.name}`}
    sx={{ minWidth: 44, minHeight: 44, px: 1, ml: -1, my: -1, justifyContent: 'flex-start', font: 'inherit', textTransform: 'none' }} onClick={() => open(line)}>{text}</Button> : <>{text}</>;
}

type LineProps = { lines: TeamExercise[]; edit: (line: TeamExercise) => void; open: (line: TeamExercise) => void };

// ========== EXERCISES HELD ==========
function Held({ lines, edit, open }: LineProps) {
  const editable = lines.some((line) => line.may_edit);
  return (
    <>
      {/* ---------- Wide screens: a table ---------- */}
      <TableContainer component={Paper} {...frozenTableProps} sx={(theme) => ({ ...frozenTableSx(theme), ...wide })}>
        <Table size="small" aria-label="Exercises held">
          <TableHead><TableRow>
            <TableCell>Exercise</TableCell><TableCell>Type</TableCell><TableCell>Took part</TableCell><TableCell>Messages</TableCell>
            <TableCell>Report</TableCell><TableCell>To fix</TableCell>{editable && <TableCell aria-label="Change" />}
          </TableRow></TableHead>
          <TableBody>{lines.map((line) => <TableRow key={`${line.kind}-${line.id}`} sx={(theme) => ({
            '& td': { whiteSpace: 'nowrap' },
            '&:nth-of-type(odd)': { backgroundColor: theme.palette.action.hover, ...frozenCellTint(theme.palette.action.hover) },
          })}>
            <TableCell scope="row" role="rowheader" sx={{ '&&': { whiteSpace: 'normal' }, minWidth: 220, overflowWrap: 'anywhere' }}>
              <TitleLink to={line.url ?? undefined}>{line.name}</TitleLink>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>{recordDate(line.date)}{line.status === 'started' && ' · In progress'}</Typography>
            </TableCell>
            <TableCell>{typeLabel(line.exercise_type)}</TableCell>
            <TableCell><TookPart line={line} open={open} /></TableCell>
            <TableCell>{messagesText(line)}</TableCell>
            <TableCell>{reportText(line.report_written)}</TableCell>
            <TableCell>{line.to_fix || ''}</TableCell>
            {editable && <TableCell padding="none"><EditButton line={line} edit={edit} /></TableCell>}
          </TableRow>)}</TableBody>
        </Table>
      </TableContainer>
      {/* ---------- Phones: a card each ---------- */}
      <Stack spacing={1} sx={{ '&&': phone, '& > * + *': { mt: 1 } }}>
        {lines.map((line) => <Card key={`${line.kind}-${line.id}`} line={line} edit={edit} open={open} />)}
      </Stack>
    </>
  );
}

function Card({ line, edit, open }: { line: TeamExercise; edit: LineProps['edit']; open: LineProps['open'] }) {
  const rest = [
    typeLabel(line.exercise_type), messagesLine(line),
    line.report_written !== null && `Report: ${reportText(line.report_written).toLowerCase()}`, line.to_fix > 0 && `${line.to_fix} to fix`,
  ].filter(Boolean).join(' · ');
  return (
    <Paper sx={{ p: 2, display: 'flex', justifyContent: 'space-between', gap: 1, overflowWrap: 'anywhere' }}>
      <Box sx={{ minWidth: 0 }}>
        <TitleLink to={line.url ?? undefined}>{line.name}</TitleLink>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{recordDate(line.date)}{line.status === 'started' && ' · In progress'}</Typography>
        {rest && <Typography variant="body2">{rest}</Typography>}
        {line.status !== 'planned' && <Typography variant="body2" component="div"><TookPart line={line} open={open} words /></Typography>}
      </Box>
      <EditButton line={line} edit={edit} />
    </Paper>
  );
}

// ========== THE SECTION'S COUNTIES ==========
const figure = (value: number | null) => value ?? '';

function Counties({ counties, open }: { counties: ExerciseCounty[]; open: (county: ExerciseCounty) => void }) {
  // A county with nothing to list has nothing to open.
  const name = (county: ExerciseCounty) => county.exercises.length
    ? <Link component="button" type="button" sx={{ textAlign: 'left', minHeight: 44, font: 'inherit' }} onClick={() => open(county)}>{county.name}</Link>
    : county.name;
  return (
    <Box component="section" aria-labelledby="exercise-counties">
      <Typography id="exercise-counties" variant="h6" component="h2" sx={{ mb: 1 }}>Counties</Typography>
      {!counties.length && <Alert severity="info">Add counties from Counties.</Alert>}
      {/* ---------- Wide screens ---------- */}
      {!!counties.length && <TableContainer component={Paper} {...frozenTableProps} sx={(theme) => ({ ...frozenTableSx(theme), ...wide })}>
        <Table size="small" aria-label="Exercises by county">
          <TableHead><TableRow>
            <TableCell>County</TableCell><TableCell>Finished</TableCell><TableCell>Planned</TableCell><TableCell>Members</TableCell><TableCell>Messages</TableCell>
          </TableRow></TableHead>
          <TableBody>{counties.map((county, index) => <TableRow key={index} sx={(theme) => ({
            '&:nth-of-type(odd)': { backgroundColor: theme.palette.action.hover, ...frozenCellTint(theme.palette.action.hover) },
          })}>
            <TableCell scope="row" role="rowheader" sx={{ minWidth: 190, overflowWrap: 'anywhere' }}>{name(county)}</TableCell>
            {county.status === 'shared'
              ? <><TableCell>{figure(county.finished)}</TableCell><TableCell>{figure(county.planned)}</TableCell>
                <TableCell>{figure(county.took_part)}</TableCell><TableCell>{figure(county.messages_passed)}</TableCell></>
              : <TableCell colSpan={4} sx={{ color: 'text.secondary' }}>{countyStatus[county.status]}</TableCell>}
          </TableRow>)}</TableBody>
        </Table>
      </TableContainer>}
      {/* ---------- Phones ---------- */}
      {!!counties.length && <Paper sx={{ ...phone, px: 2 }}><Stack component="ul" sx={(theme) => ({ ...stripedRows(theme), m: 0, p: 0, listStyle: 'none' })}>
        {counties.map((county, index) => <Box component="li" key={index} sx={{ py: 1, overflowWrap: 'anywhere' }}>
          {name(county)}
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{countyText(county)}</Typography>
        </Box>)}
      </Stack></Paper>}
      <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mt: 1
        }}>Members who took part in a finished exercise are counted once.</Typography>
    </Box>
  );
}

const countyText = (county: ExerciseCounty) => county.status !== 'shared' ? countyStatus[county.status] : [
  `${county.finished} finished`, `${county.planned} planned`, `${county.took_part} ${county.took_part === 1 ? 'member' : 'members'} took part`,
  county.messages_passed !== null && `Messages: ${county.messages_passed}`,
].filter(Boolean).join(' · ');

function CountyLines({ lines }: { lines: ExerciseLine[] }) {
  return (
    <Stack spacing={1.5} component="ul" sx={{ listStyle: 'none', p: 0, m: 0, overflowWrap: 'anywhere' }}>
      {lines.map((line, index) => <Box component="li" key={index}>
        <Typography>{line.name}</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{recordDate(line.date)}</Typography>
        <Typography variant="body2">{exerciseSummary(line)}</Typography>
      </Box>)}
    </Stack>
  );
}

// ========== PDF COPY OF A SECTION'S YEAR ==========
function PrintTable({ lines }: { lines: ExerciseLine[] }) {
  return <Box component="table" sx={{ ...table, tableLayout: 'fixed', overflowWrap: 'anywhere' }}><tbody>
    {lines.map((line, index) => <tr key={index}>
      <td>{line.name}<br />{recordDate(line.date)}</td>
      <td>{exerciseSummary(line)}</td>
    </tr>)}
  </tbody></Box>;
}

function PrintView({ data, printing }: { data: ExerciseYear; printing: string }) {
  return <Box aria-hidden sx={{ position: 'fixed', top: 0, left: '-10000px', width: 800 }}>
    <ReportPaper id={PRINT_ID}>
      <ReportMasthead eyebrow="Exercises by county" title={data.team_name} when={String(data.year)} />
      {data.exercises.length > 0 && <Box data-pdf-avoid-break="true">
        <ReportSectionTitle>{data.team_name}</ReportSectionTitle>
        <PrintTable lines={data.exercises} />
      </Box>}
      {data.counties?.map((county, index) => <Box key={index} data-pdf-avoid-break="true" sx={{ overflowWrap: 'anywhere' }}>
        <ReportSectionTitle>{county.name}</ReportSectionTitle>
        <Box sx={{ fontSize: 12, mb: 0.5 }}>{countyText(county)}</Box>
        <PrintTable lines={county.exercises} />
      </Box>)}
      <ReportFooter generatedAt={printing} />
    </ReportPaper>
  </Box>;
}

// ========== THE PAGE ==========
function ExercisesPage({ teamId }: { teamId: number }) {
  const { hasBar } = useTeamWorkspace();
  const [params, setParams] = useSearchParams();
  const asked = params.get('year') ?? '';
  const [editing, setEditing] = useState<TeamExercise>();
  const [people, setPeople] = useState<TeamExercise>();
  const [county, setCounty] = useState<ExerciseCounty>();
  const exercises = exercisesApi(teamId);
  const { data, loadError, error, clearError, printing, send, download, print } = useMonthReport<ExerciseYear>({
    get: () => exercises.get(asked),
    refused: "Only this team's members can see its exercises.",
    printId: PRINT_ID,
    pdf: (year) => ({ filename: `exercises-${year.year}`, pageFooter: `${year.team_name} · Exercises ${year.year}` }),
  });
  const year = data?.year ?? asked;
  const coming = data?.exercises.filter((line) => line.status === 'planned') ?? [];
  const held = data?.exercises.filter((line) => line.status !== 'planned') ?? [];
  const lineProps = { edit: setEditing, open: setPeople };

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}>
      <Stack spacing={2}>
        <ReportHeader title="Exercises" back={hasBar ? undefined : { to: `/teams/${teamId}`, label: 'Back to the team' }}
          ready={Boolean(data?.counties)} printing={Boolean(printing)} onPdf={print}
          onCsv={() => void download(() => exercises.csv(String(year)), `exercises-${year}.csv`)} />
        {loadError && <Alert severity="error">{loadError}</Alert>}
        {!data && !loadError && <CircularProgress aria-label="Loading exercises" />}
        {error && <Alert severity="error" onClose={clearError}>{error}</Alert>}
        {data && <>
          {/* ========== THE YEAR, AND PROGRESS ========== */}
          <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: 3, rowGap: 1 }}>
            {/* Next year too, for what is already planned. */}
            <TextField select size="small" label="Year" value={data.year} sx={{ minWidth: 100 }} onChange={(event) => setParams({ year: event.target.value })}>
              {yearChoices(data.current_year + 1, data.year).map((choice) => <MenuItem key={choice} value={choice}>{choice}</MenuItem>)}
            </TextField>
            <Typography>Finished: <strong>{progressText(data.finished, data.goal)}</strong></Typography>
            {data.own && <Typography>You took part in: <strong>{progressText(data.own.count, data.own.goal)}</strong></Typography>}
          </Box>
          {!data.exercises.length && <Alert severity="info">
            No exercises in {data.year}. Drills, activities with the Exercise purpose, and team nets with a drill plan are listed here.
          </Alert>}
          {/* ========== COMING UP ========== */}
          {!!coming.length && <Box component="section" aria-labelledby="exercises-coming">
            <Typography id="exercises-coming" variant="h6" component="h2" sx={{ mb: 1 }}>Coming up</Typography>
            <Stack spacing={1}>{coming.map((line) => <Card key={`${line.kind}-${line.id}`} line={line} {...lineProps} />)}</Stack>
          </Box>}
          {!!held.length && <Box component="section" aria-labelledby="exercises-held">
            <Typography id="exercises-held" variant="h6" component="h2" sx={{ mb: 1 }}>Held</Typography>
            <Held lines={held} {...lineProps} />
          </Box>}
          {/* ========== A SECTION'S COUNTIES ========== */}
          {data.counties && <Counties counties={data.counties} open={setCounty} />}
          {/* ========== COUNTS BY MEMBER ========== */}
          {/* Shows for whoever may read everyone's hours. */}
          {data.members && <Paper component="section" aria-labelledby="exercise-members" sx={panel}>
            <Typography id="exercise-members" variant="h6" component="h2">Members</Typography>
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                mb: 1
              }}>Finished exercises each member took part in.</Typography>
            <ManagementList items={data.members} label="members" empty="No members."
              matches={(person, query) => personLabel(person).toLocaleLowerCase().includes(query)}
              render={(person) => <Box component="li" key={person.membership_id} sx={{ ...managementRow, flexWrap: 'nowrap' }}>
                <Link component={RouterLink} to={`/teams/${teamId}/members/${person.membership_id}`} sx={{ minWidth: 0 }}>{personLabel(person)}</Link>
                <Typography component="span" sx={{ whiteSpace: 'nowrap' }}>{progressText(person.count, data.member_goal)}</Typography>
              </Box>} />
          </Paper>}

          {/* ========== DIALOGS ========== */}
          {editing && <ExerciseDialog team={teamId} kind={editing.kind} id={editing.id} name={editing.name} dismiss={() => setEditing(undefined)}
            done={() => { setEditing(undefined); void send(() => exercises.get(String(data.year)), 'Could not load the exercises.'); }} />}
          {(people || county) && <Dialog open fullWidth maxWidth="xs" aria-labelledby="exercise-detail-title"
            onClose={() => { setPeople(undefined); setCounty(undefined); }}>
            <DialogTitle id="exercise-detail-title" sx={{ overflowWrap: 'anywhere' }}>{people?.name ?? county?.name}</DialogTitle>
            <DialogContent>
              {people?.people && <Stack component="ul" spacing={0.5} sx={{ pl: 2.5, m: 0 }}>
                {people.people.map((person) => <li key={person.membership_id}>{personLabel(person)}</li>)}
              </Stack>}
              {county && <CountyLines lines={county.exercises} />}
            </DialogContent>
            <DialogActions><Button sx={{ minHeight: 44 }} onClick={() => { setPeople(undefined); setCounty(undefined); }}>Close</Button></DialogActions>
          </Dialog>}
          {printing && <PrintView data={data} printing={printing} />}
        </>}
      </Stack>
    </Container>
  );
}
