import { useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Alert, Box, Link, Paper, Stack, TextField, Typography } from '@mui/material';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import { ManagementButton as Button } from '../manage/ManagementControls';
import MemberDialog from '../MemberDialog';
import { useTeamWorkspace } from '../teamWorkspaceContext';
import { draftOf, ReportFields, ReportText, saveOf } from '../afterAction/ReportFields';
import { AttachButton, FileList, type AttachedFile } from '../afterAction/ReportFiles';
import { pdfName, useReportPdf } from '../afterAction/useReportPdf';
import { tagBoards, type Header, type RecordSection } from '../../../services/teamTagBoards';
import { hasText } from '../../../utils/afterAction';
import { getErrorMessage } from '../../../utils/apiErrors';

const headings: Record<RecordSection, string> = { notes: 'Notes', after_action: 'After-action report' };
// FEMA's After-Action Report/Improvement Plan: strengths, areas for improvement, corrective actions
// (backend app/teams/activity_records.py). The rest is the Maine Section's form (utils/afterAction.ts).
const labels = { went_well: 'What went well', to_improve: 'What to improve' };
const NEXT = 'What happens next';
const readers = 'Everyone on the team can read this, including people who weren\'t there. Leave out medical and other private details about a person.';

// ========== NOTES, OR THE AFTER-ACTION REPORT ==========
// What somebody who missed the activity reads to catch up: the text and any files. Every teammate sees it;
// whoever ran the activity and roster staff write it.
export function RecordSectionCard({ team, board, section, edit, saved }: {
  team: number; board: Header; section: RecordSection; edit: () => void; saved: (result: Header) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<number>();
  const [error, setError] = useState('');
  const { team: teamInfo } = useTeamWorkspace();
  const pdf = useReportPdf();
  const api = tagBoards(team);
  const files = board.files?.filter(item => item.section === section) ?? [];
  const report = saveOf(draftOf(board));
  const next = board.follow_up?.trim();
  // The date and names are filled in ready for whoever writes it, so they alone aren't a report.
  const written = section === 'notes' ? Boolean(board.notes) : hasText(report) || Boolean(next);
  const may = board.actions.write_record;
  const load = (file: AttachedFile) => api.file(board.id, file.id).then(({ data }) => data);

  const act = async (send: () => Promise<{ data: Header }>, fallback: string) => {
    setBusy(true);
    setError('');
    try {
      saved((await send()).data);
    } catch (err) {
      setError(getErrorMessage(err, fallback));
    } finally {
      setBusy(false);
      setProgress(undefined);
    }
  };
  const print = () => void pdf.make(pdfName(board.name), [{
    key: String(board.id), group: teamInfo?.name ?? '', event: board.name, exercise: board.kind === 'drill', report, followUp: next, files, load }]);
  const failure = error || pdf.error;

  return (
    <Paper component="section" aria-label={headings[section]} sx={{ p: { xs: 2, sm: 3 } }}>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center', justifyContent: 'space-between' }}>
        <Typography component="h2" variant="h6">{headings[section]}</Typography>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
          {may && <Button variant="outlined" onClick={edit}>{written ? 'Edit' : 'Write'}</Button>}
          {may && <AttachButton label="Attach a file" describes={`Attach a file to ${headings[section].toLowerCase()}`} busy={busy} progress={progress} multiple={false}
            onProblem={setError} onFiles={([file]) => void act(() => api.addFile(board.id, section, file, setProgress), 'Could not attach the file.')} />}
          {section === 'after_action' && (written || files.length > 0) && <Button variant="outlined" startIcon={<PictureAsPdfIcon />} busy={pdf.busy} onClick={print}>Download PDF</Button>}
        </Box>
      </Box>
      <Stack spacing={1.5} sx={{ mt: 1, overflowWrap: 'anywhere' }}>
        {failure && <Alert severity="error" onClose={error ? () => setError('') : undefined}>{failure}</Alert>}
        {!written && !files.length && <Typography sx={{
          color: "text.secondary"
        }}>{section === 'notes' ? 'No notes yet.' : 'No report yet.'}</Typography>}
        {section === 'notes' && board.notes && <Typography sx={{ whiteSpace: 'pre-wrap' }}>{board.notes}</Typography>}
        {section === 'after_action' && written && <ReportText report={report} labels={labels} after={next ? [[NEXT, next]] : []} />}
        <FileList files={files} zone={board.timezone} load={load} busy={busy} error={error}
          remove={may ? file => act(() => api.removeFile(board.id, file.id), 'Could not remove the file.') : undefined} />
      </Stack>
      {pdf.node}
    </Paper>
  );
}

// ========== WRITING EITHER ONE ==========
export function RecordDialog({ team, board, section, dismiss, done }: {
  team: number; board: Header; section: RecordSection; dismiss: () => void; done: (result: Header) => void;
}) {
  // As it was when this opened. A newer save by somebody else is refused and never replaced.
  const [version] = useState((section === 'notes' ? board.notes_version : board.report_version) ?? 0);
  const [text, setText] = useState({ notes: board.notes ?? '', follow_up: board.follow_up ?? '' });
  const [report, setReport] = useState(() => draftOf(board));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const sent = (key: keyof typeof text) => text[key].trim() || null;
  const submit = async () => {
    setBusy(true);
    setError('');
    try {
      const api = tagBoards(team);
      done((section === 'notes' ? await api.saveNotes(board.id, sent('notes'), version)
        : await api.saveReport(board.id, { ...saveOf(report), follow_up: sent('follow_up') }, version)).data);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save the change.'));
      setBusy(false);
    }
  };
  const field = (key: keyof typeof text, label: string, rows: number) => <TextField key={key} multiline minRows={rows} label={label}
    value={text[key]} onChange={event => setText({ ...text, [key]: event.target.value })} slotProps={{
    htmlInput: { maxLength: 10000 }
  }} />;
  return (
    <MemberDialog title={headings[section]} action="Save" maxWidth="sm" busy={busy} error={error} onClose={dismiss} onSubmit={submit}>
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{readers}</Typography>
      {section === 'notes' ? field('notes', 'Notes', 10) : <>
        <ReportFields draft={report} onChange={setReport} labels={labels} event={board.name} after={field('follow_up', NEXT, 3)} />
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          To give somebody a task with a due date, add it to <Link component={RouterLink} to={`/teams/${team}/open-actions`} target="_blank" rel="noopener">Open actions</Link> (opens in a new tab).
        </Typography>
      </>}
    </MemberDialog>
  );
}
