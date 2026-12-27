import { useRef, useState, type ChangeEvent } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Alert, Box, Link, Paper, Stack, TextField, Typography } from '@mui/material';
import AttachFileIcon from '@mui/icons-material/AttachFile';
import { ManagementButton as Button, stripedRows } from '../manage/ManagementControls';
import MemberDialog from '../MemberDialog';
import TitleLink from '../../shared/TitleLink';
import { tagBoards, type ActivityFile, type Header, type RecordSection } from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';
import { teamTime } from '../../../utils/tagBoard';
import { blobErrorMessage, saveBlob } from '../../../utils/teamExport';
import { FILE_ACCEPT, fileProblem, formatFileSize } from '../../../utils/teamLibrary';

const headings: Record<RecordSection, string> = { notes: 'Notes', after_action: 'After-action report' };
// FEMA's After-Action Report/Improvement Plan: strengths, areas for improvement, corrective actions
// (backend app/teams/activity_records.py).
const parts = [['went_well', 'What went well'], ['to_improve', 'What to improve'], ['follow_up', 'What happens next']] as const;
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
  const [removing, setRemoving] = useState<ActivityFile>();
  const input = useRef<HTMLInputElement>(null);
  const api = tagBoards(team);
  const files = board.files?.filter(item => item.section === section) ?? [];
  const filled = parts.filter(([key]) => board[key]);
  const written = section === 'notes' ? Boolean(board.notes) : filled.length > 0;
  const may = board.actions.write_record;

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
  const pick = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    const problem = fileProblem(file.name, file.size);
    if (problem) setError(problem);
    else void act(() => api.addFile(board.id, section, file, setProgress), 'Could not attach the file.');
  };
  const download = async (file: ActivityFile) => {
    setError('');
    try {
      saveBlob((await api.file(board.id, file.id)).data, file.file_name);
    } catch (err) {
      setError(await blobErrorMessage(err, 'Could not download the file.'));
    }
  };

  return (
    <Paper component="section" aria-label={headings[section]} sx={{ p: { xs: 2, sm: 3 } }}>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center', justifyContent: 'space-between' }}>
        <Typography component="h2" variant="h6">{headings[section]}</Typography>
        {may && <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
          <Button variant="outlined" onClick={edit}>{written ? 'Edit' : 'Write'}</Button>
          <Button variant="outlined" startIcon={<AttachFileIcon />} busy={busy} onClick={() => input.current?.click()}>
            {progress === undefined ? 'Attach a file' : progress < 100 ? `Uploading ${progress}%` : 'Saving'}
          </Button>
          <input ref={input} type="file" hidden accept={FILE_ACCEPT} aria-label={`Attach a file to ${headings[section].toLowerCase()}`} onChange={pick} />
        </Box>}
      </Box>
      <Stack spacing={1.5} sx={{ mt: 1, overflowWrap: 'anywhere' }}>
        {error && <Alert severity="error" onClose={() => setError('')}>{error}</Alert>}
        {!written && !files.length && <Typography sx={{
          color: "text.secondary"
        }}>{section === 'notes' ? 'No notes yet.' : 'No report yet.'}</Typography>}
        {section === 'notes' && board.notes && <Typography sx={{ whiteSpace: 'pre-wrap' }}>{board.notes}</Typography>}
        {section === 'after_action' && filled.map(([key, label]) => <Box key={key}>
          <Typography component="h3" variant="subtitle1" sx={{
            fontWeight: "bold"
          }}>{label}</Typography>
          <Typography sx={{ whiteSpace: 'pre-wrap' }}>{board[key]}</Typography>
        </Box>)}
        {!!files.length && <Stack component="ul" sx={stripedRows}>
          {files.map(file => <Box component="li" key={file.id} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center', justifyContent: 'space-between' }}>
            <Box sx={{ minWidth: 0, flex: '1 1 200px' }}>
              <Typography><TitleLink onClick={() => void download(file)}>{file.file_name}</TitleLink></Typography>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>
                {[formatFileSize(file.size), file.added_by && `Added by ${file.added_by}`, teamTime(file.added_at, board.timezone)].filter(Boolean).join(' · ')}
              </Typography>
            </Box>
            {may && <Button aria-label={`Remove ${file.file_name}`} disabled={busy} onClick={() => setRemoving(file)}>Remove</Button>}
          </Box>)}
        </Stack>}
      </Stack>
      {removing && <MemberDialog title="Remove this file?" action="Remove" color="error" busy={busy} error={error} onClose={() => setRemoving(undefined)}
        onSubmit={() => void act(() => api.removeFile(board.id, removing.id), 'Could not remove the file.').then(() => setRemoving(undefined))}>
        <Typography>{removing.file_name} is deleted for everyone and can't be brought back.</Typography>
      </MemberDialog>}
    </Paper>
  );
}

// ========== WRITING EITHER ONE ==========
export function RecordDialog({ team, board, section, dismiss, done }: {
  team: number; board: Header; section: RecordSection; dismiss: () => void; done: (result: Header) => void;
}) {
  // As it was when this opened. A newer save by somebody else is refused and never replaced.
  const [version] = useState((section === 'notes' ? board.notes_version : board.report_version) ?? 0);
  const [text, setText] = useState({ notes: board.notes ?? '', went_well: board.went_well ?? '', to_improve: board.to_improve ?? '', follow_up: board.follow_up ?? '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const sent = (key: keyof typeof text) => text[key].trim() || null;
  const submit = async () => {
    setBusy(true);
    setError('');
    try {
      const api = tagBoards(team);
      done((section === 'notes' ? await api.saveNotes(board.id, sent('notes'), version)
        : await api.saveReport(board.id, { went_well: sent('went_well'), to_improve: sent('to_improve'), follow_up: sent('follow_up') }, version)).data);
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
        {parts.map(([key, label]) => field(key, label, 4))}
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          To give somebody a task with a due date, add it to <Link component={RouterLink} to={`/teams/${team}/open-actions`} target="_blank" rel="noopener">Open actions</Link> (opens in a new tab).
        </Typography>
      </>}
    </MemberDialog>
  );
}
