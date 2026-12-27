import { useState } from 'react';
import {
  Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, MenuItem, Paper, Stack, Table, TableBody, TableCell,
  TableContainer, TableHead, TableRow, TextField, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import DeleteIcon from '@mui/icons-material/Delete';
import MemberDialog from '../MemberDialog';
import { useManagementData, useManagementMutation } from '../manage/managementRequests';
import { incidentApi, type Incident, type StatusBoardData, type StatusQuestion } from '../../../services/teamIncidents';
import { answerTo, boardQuestions, periodLabel } from '../../../utils/incidents';
import { frozenTableProps, frozenTableSx } from '../../../utils/frozenTable';
import { teamTime } from '../../../utils/tagBoard';

type County = StatusBoardData['counties'][number];
export const NOT_HEARD = 'Not heard';

// ========== STATUS BOARD ==========
// What each county last said, for one operational period. A county with no
// report reads "Not heard": silence is never shown as all is well.
export default function StatusBoard({ teamId, incident, board, onPeriod, onSaved }: {
  teamId: number; incident: Incident; board: StatusBoardData | undefined; onPeriod: (id: number | null) => void; onSaved: (incident: Incident) => void;
}) {
  const [open, setOpen] = useState<number>();
  const [adding, setAdding] = useState<number>();
  const zone = incident.timezone;
  const boards = incident.status ?? [];
  if (!board) return <Typography sx={{ color: 'text.secondary' }}>{incident.own_county_id === null && incident.team.id !== teamId
    ? `Your team isn't on ${incident.team.name}'s list of counties yet. Ask the section to add it.` : 'Add counties to the section first, from Counties.'}</Typography>;
  // Linked teams the section hasn't put on its list of counties: they count in the totals, but have no row here.
  const unlisted = incident.participation?.lines.filter((line) => line.listed && line.county_id === null).map((line) => line.name) ?? [];
  const heard = board.counties.filter((county) => county.reports.length > 0);
  const questions = boardQuestions(incident.questions ?? [], board.counties.map((county) => county.reports[0]));
  const may = incident.actions.report_status;
  const county = board.counties.find((item) => item.county_id === open);
  const open44 = (item: County, label: string) => <Button onClick={() => setOpen(item.county_id)} aria-label={`${item.name}, ${label}`}
    sx={{ minHeight: 44, minWidth: 44, px: 0, textTransform: 'none', textAlign: 'left', justifyContent: 'flex-start' }}>{item.name}</Button>;
  return <Stack spacing={2}>
    {boards.length > 1 && <TextField select size="small" label="Operational period" value={String(board.period_id)} sx={{ maxWidth: 480 }}
      onChange={(e) => onPeriod(e.target.value === 'null' ? null : Number(e.target.value))}>
      {boards.map((item) => <MenuItem key={String(item.period_id)} value={String(item.period_id)}>{periodLabel(incident.periods, item.period_id, zone)}</MenuItem>)}
    </TextField>}
    {board.counties.length > 1 && <Typography>Heard from {heard.length} of {board.counties.length}</Typography>}
    {unlisted.length > 0 && <Typography variant="body2" sx={{ color: 'text.secondary' }}>Not on this board: {unlisted.join(', ')}. To add {unlisted.length === 1 ? 'it' : 'them'}, choose the county {unlisted.length === 1 ? 'it covers' : 'each covers'} on the Counties page.</Typography>}
    {/* Desktop table */}
    <TableContainer component={Paper} variant="outlined" {...frozenTableProps} sx={(theme) => ({ ...frozenTableSx(theme), display: { xs: 'none', md: 'block' } })}>
      <Table size="small" aria-label="Status by county">
        <TableHead><TableRow><TableCell>County</TableCell><TableCell>Last report</TableCell>{questions.map((question) => <TableCell key={question}>{question}</TableCell>)}</TableRow></TableHead>
        <TableBody>{board.counties.map((item) => { const latest = item.reports[0]; return <TableRow key={item.county_id}>
          <TableCell scope="row" role="rowheader" sx={{ minWidth: 150 }}>{open44(item, latest ? 'reports' : NOT_HEARD)}</TableCell>
          <TableCell sx={{ whiteSpace: 'nowrap' }}>{latest ? teamTime(latest.reported_at, zone) : <Chip size="small" variant="outlined" color="warning" label={NOT_HEARD} />}</TableCell>
          {questions.map((question) => <TableCell key={question} sx={{ overflowWrap: 'break-word', minWidth: 100 }}>{answerTo(latest, question)}</TableCell>)}
        </TableRow>; })}</TableBody>
      </Table>
    </TableContainer>
    {/* Phone list */}
    <Stack spacing={1} sx={{ display: { xs: 'flex', md: 'none' } }}>{board.counties.map((item) => { const latest = item.reports[0]; return <Box key={item.county_id} sx={{ overflowWrap: 'anywhere' }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1 }}>{open44(item, latest ? 'reports' : NOT_HEARD)}
        {latest ? <Typography variant="body2">{teamTime(latest.reported_at, zone)}</Typography> : <Chip size="small" variant="outlined" color="warning" label={NOT_HEARD} />}</Box>
      {latest && <Typography variant="body2" sx={{ color: 'text.secondary' }}>{latest.answers.map((answer) => `${answer.question}: ${answer.answer}`).join(' · ')}</Typography>}
    </Box>; })}</Stack>

    {/* ========== ONE COUNTY'S REPORTS ========== */}
    {county && <Dialog open fullWidth maxWidth="sm" aria-labelledby="status-county" onClose={() => setOpen(undefined)}>
      <DialogTitle id="status-county">{county.name}</DialogTitle>
      <DialogContent><Stack spacing={2} sx={{ overflowWrap: 'anywhere' }}>
        <Typography variant="body2" sx={{ color: 'text.secondary' }}>{periodLabel(incident.periods, board.period_id, zone)}</Typography>
        {!county.reports.length && <Typography>{NOT_HEARD}. No report has been entered for this period.</Typography>}
        {county.reports.map((report, index) => <Box key={report.id}>
          <Typography sx={{ fontWeight: 600 }}>{teamTime(report.reported_at, zone)}{index > 0 && ' (earlier)'}</Typography>
          {report.answers.map((answer) => <Typography key={answer.question} variant="body2">{answer.question}: {answer.answer}</Typography>)}
          <Typography variant="body2" sx={{ color: 'text.secondary' }}>{[report.reported_by && `From ${report.reported_by}`, report.entered_by && `Entered by ${report.entered_by}`].filter(Boolean).join('. ')}</Typography>
        </Box>)}
      </Stack></DialogContent>
      <DialogActions>
        <Button sx={{ minHeight: 44 }} onClick={() => setOpen(undefined)}>Close</Button>
        {may && <Button variant="contained" sx={{ minHeight: 44 }} onClick={() => { setAdding(county.county_id); setOpen(undefined); }}>Add a report</Button>}
      </DialogActions>
    </Dialog>}
    {may && <Button variant="outlined" startIcon={<AddIcon />} sx={{ alignSelf: 'flex-start', minHeight: 44 }} onClick={() => setAdding(board.counties.length === 1 ? board.counties[0].county_id : 0)}>Add a report</Button>}
    {adding !== undefined && <ReportDialog teamId={teamId} incident={incident} board={board} countyId={adding} onClose={() => setAdding(undefined)} onSaved={onSaved} />}
  </Stack>;
}

// ========== ADD A REPORT ==========
// Starts from the county's last report, so a net controller changes only what is new.
function ReportDialog({ teamId, incident, board, countyId, onClose, onSaved }: {
  teamId: number; incident: Incident; board: StatusBoardData; countyId: number; onClose: () => void; onSaved: (incident: Incident) => void;
}) {
  const before = (id: number) => { const last = board.counties.find((item) => item.county_id === id)?.reports[0];
    return Object.fromEntries((incident.questions ?? []).map(({ question }) => [question, answerTo(last, question)])); };
  const [county, setCounty] = useState(countyId ? String(countyId) : '');
  const [answers, setAnswers] = useState<Record<string, string>>(() => before(countyId));
  const [from, setFrom] = useState('');
  const { busy, error, run } = useManagementMutation();
  const pick = (id: string) => { setCounty(id); setAnswers(before(Number(id))); };
  return <MemberDialog title="Add a status report" action="Save" maxWidth="sm" busy={Boolean(busy)} error={error}
    disabled={!county || !Object.values(answers).some((answer) => answer.trim())} onClose={onClose}
    onSubmit={() => void run('save', 'Could not save the report.', async () => {
      onSaved((await incidentApi(teamId).reportStatus(incident.id, { period_id: board.period_id, county_id: Number(county), reported_by: from.trim() || null,
        answers: Object.entries(answers).map(([question, answer]) => ({ question, answer })) })).data);
      onClose();
    })}>
    <Typography variant="body2" sx={{ color: 'text.secondary' }}>{periodLabel(incident.periods, board.period_id, incident.timezone)}. The time is recorded when you save. Earlier reports stay.</Typography>
    {board.counties.length > 1 && <TextField select required label="County" value={county} fullWidth onChange={(e) => pick(e.target.value)}>
      {board.counties.map((item) => <MenuItem key={item.county_id} value={String(item.county_id)}>{item.name}{!item.reports.length && ` (${NOT_HEARD.toLowerCase()})`}</MenuItem>)}
    </TextField>}
    <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(2, minmax(0, 1fr))' } }}>
      {(incident.questions ?? []).map(({ question, choices }) => {
        const value = answers[question] ?? '';
        const set = (e: { target: { value: string } }) => setAnswers((now) => ({ ...now, [question]: e.target.value }));
        return choices.length ? <TextField key={question} select label={question} value={value} onChange={set}>
          <MenuItem value="">Not said</MenuItem>
          {[...choices, ...(value && !choices.includes(value) ? [value] : [])].map((choice) => <MenuItem key={choice} value={choice}>{choice}</MenuItem>)}
        </TextField> : <TextField key={question} label={question} value={value} onChange={set} slotProps={{ htmlInput: { maxLength: 500 } }} />;
      })}
      <TextField label="Reported by" value={from} placeholder="Callsign" onChange={(e) => setFrom(e.target.value)} slotProps={{ htmlInput: { maxLength: 100 } }} />
    </Box>
  </MemberDialog>;
}

// ========== THE SECTION'S QUESTIONS ==========
const loadQuestions = (teamId: number) => incidentApi(teamId).questions().then(({ data }) => data);
export function QuestionsDialog({ teamId, onClose, onSaved }: { teamId: number; onClose: () => void; onSaved: () => void }) {
  const { data, error, reload } = useManagementData(teamId, loadQuestions, 'Could not load the questions.');
  const [edited, setEdited] = useState<{ question: string; choices: string }[]>();
  const saving = useManagementMutation();
  const rows = edited ?? data?.questions.map((item: StatusQuestion) => ({ question: item.question, choices: item.choices.join(', ') })) ?? [];
  const change = (index: number, part: { question?: string; choices?: string }) => setEdited(rows.map((row, at) => at === index ? { ...row, ...part } : row));
  const save = (questions: StatusQuestion[]) => void saving.run('save', 'Could not save the questions.', async () => {
    await incidentApi(teamId).saveQuestions(data!.version, questions);
    onSaved(); onClose();
  });
  return <MemberDialog title="Status board questions" action="Save" maxWidth="sm" busy={Boolean(saving.busy)} error={saving.error || error} disabled={!data || !rows.length || rows.some((row) => !row.question.trim())}
    onClose={onClose} onReload={() => { setEdited(undefined); saving.clearError(); reload(); }}
    onSubmit={() => save(rows.map((row) => ({ question: row.question.trim(), choices: row.choices.split(',').map((choice) => choice.trim()).filter(Boolean) })))}>
    <Typography variant="body2" sx={{ color: 'text.secondary' }}>For every incident your section opens. Reports already entered keep the questions they answered.</Typography>
    {rows.map((row, index) => <Box key={index} sx={{ display: 'grid', gap: 1, alignItems: 'center', gridTemplateColumns: { xs: 'minmax(0, 1fr) auto', sm: 'minmax(0, 1fr) minmax(0, 1.3fr) auto' } }}>
      <TextField size="small" label="Question" value={row.question} onChange={(e) => change(index, { question: e.target.value })} slotProps={{ htmlInput: { maxLength: 200 } }} />
      <TextField size="small" label="Choices" placeholder="Leave empty to type an answer" value={row.choices} onChange={(e) => change(index, { choices: e.target.value })} sx={{ gridColumn: { xs: 1, sm: 'auto' } }} />
      <Tooltip title="Remove"><IconButton color="error" aria-label={`Remove ${row.question || 'question'}`} sx={{ minWidth: 44, minHeight: 44 }} onClick={() => setEdited(rows.filter((_, at) => at !== index))}><DeleteIcon /></IconButton></Tooltip>
    </Box>)}
    <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
      <Button startIcon={<AddIcon />} sx={{ minHeight: 44 }} disabled={!data || rows.length >= 20} onClick={() => setEdited([...rows, { question: '', choices: '' }])}>Add a question</Button>
      {Boolean(data?.version) && <Button sx={{ minHeight: 44 }} onClick={() => save([])}>Use the starting questions</Button>}
    </Box>
  </MemberDialog>;
}
