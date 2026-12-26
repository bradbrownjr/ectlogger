import { useState } from 'react';
import { Alert, Box, Button, CircularProgress, LinearProgress, MenuItem, Paper, Stack, TextField, Typography } from '@mui/material';
import FileDownloadOutlinedIcon from '@mui/icons-material/FileDownloadOutlined';
import TemplateButtons from './TemplateButtons';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import { teamImportApi, type TeamImportKind } from '../../../services/api';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../../utils/teamExport';
import { IMPORT_DEFAULT_SOURCE, IMPORT_KINDS, PAST_ACTIVITIES_GUIDE, importError, importFileProblem, importHasSource } from '../../../utils/teamImports';
import { formatFileSize } from '../../../utils/teamLibrary';
import TeamError from '../TeamError';

const SOURCE_NAME_MAX = 100;

// ========== UPLOAD A TEAM FILE ==========
// Choose a CSV, name its source, and start a draft import. The server checks the file (2 MB, 2,000 rows,
// CSV UTF-8) and its words are shown as sent; the size check here only spares a wait. The file's rows are
// never kept in the browser beyond the request: the next page loads them from the draft.
export default function ImportUploadCard({ teamId, allowed, initial, onUploaded }: {
  allowed: TeamImportKind[];
  /** The kind to start on, when the page was opened for one. */
  initial?: string | null;
  teamId: number;
  onUploaded: (batchId: number) => void;
}) {
  // Templates and reference keys follow the same server permissions as uploads.
  const kinds = IMPORT_KINDS.filter((entry) => allowed.includes(entry.value));
  const [kind, setKind] = useState<TeamImportKind>((kinds.find((entry) => entry.value === initial) ?? kinds[0]).value);
  const [file, setFile] = useState<File | null>(null);
  const [source, setSource] = useState(IMPORT_DEFAULT_SOURCE);
  const [problem, setProblem] = useState<string | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [keysBusy, setKeysBusy] = useState(false);
  const [keysError, setKeysError] = useState('');
  const [templateBusy, setTemplateBusy] = useState(false);
  const [templateError, setTemplateError] = useState('');
  const sourceName = source.trim() || IMPORT_DEFAULT_SOURCE;

  const pick = (chosen: File | null) => {
    setError('');
    setFile(chosen);
    setProblem(chosen ? importFileProblem(chosen) : null);
  };

  const upload = async () => {
    if (!file || problem || busy) return;
    setBusy(true); setError(''); setProgress(0);
    try {
      const { data } = await teamImportApi.upload(teamId, file, sourceName, setProgress, kind);
      onUploaded(data.id);
    } catch (err) {
      setError(importError(err, 'Could not upload the file.').message);
      setBusy(false); setProgress(null);
    }
  };

  const downloadKeys = async (downloadKind: TeamImportKind) => {
    if (keysBusy) return;
    setKeysBusy(true); setKeysError('');
    try {
      const response = await teamImportApi.referenceKeys(teamId, sourceName, downloadKind);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'], 'reference-keys.csv'));
    } catch (err) {
      setKeysError(await blobErrorMessage(err, 'Could not download the keys.'));
    } finally {
      setKeysBusy(false);
    }
  };

  // The blank template, or the example file with sample rows; both go through the signed-in API.
  const downloadTemplate = async (downloadKind: TeamImportKind, example: boolean) => {
    if (templateBusy) return;
    setTemplateBusy(true); setTemplateError('');
    try {
      const response = await teamImportApi.template(teamId, example, downloadKind);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'],
        example ? `${downloadKind}-example.csv` : `${downloadKind}-template.csv`));
    } catch (err) {
      setTemplateError(await blobErrorMessage(err, 'Could not download the file.'));
    } finally {
      setTemplateBusy(false);
    }
  };

  return (
    <Paper variant="outlined" component="section" aria-label="Upload an import file" sx={{ p: { xs: 2, sm: 3 } }}>
      <Stack spacing={2}>
        <Typography variant="h6" component="h2">Import a file</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          {kind === 'assets' ? 'Give each new item a key and say where it is.'
            : kind === 'sweeps' ? 'Add the antenna system first. Import past tests only.'
            : kind === 'radio_plans' ? 'One row for each line of a plan. Each plan is saved as a draft for you to adopt.'
            : kind === 'past_activities' ? 'Use one row per person at each activity. Give those rows the same activity key.'
            : 'Import members first, then equipment, then stations, then what works on each station.'}
        </Typography>
        <TextField select label="File kind" size="small" value={kind} disabled={busy} onChange={(event) => setKind(event.target.value as TeamImportKind)} fullWidth sx={{ maxWidth: 420, '& .MuiInputBase-root': { minHeight: 44 } }}>
          {kinds.map((entry) => <MenuItem key={entry.value} value={entry.value}>{entry.label}</MenuItem>)}
        </TextField>
        {error && <TeamError message={error} />}

        {/* ========== FILE ========== */}
        <Stack spacing={1} sx={{
          alignItems: "flex-start"
        }}>
          <Button component="label" variant="outlined" color="inherit" disabled={busy} startIcon={<UploadFileIcon />} sx={{ minHeight: 44 }}>
            {file ? 'Choose a different file' : 'Choose a CSV file'}
            <input type="file" hidden accept=".csv,text/csv" onChange={(event) => { pick(event.target.files?.[0] ?? null); event.target.value = ''; }} />
          </Button>
          {file && <Typography sx={{ overflowWrap: 'anywhere' }}>{file.name} ({formatFileSize(file.size)})</Typography>}
          {problem && <Alert severity="error" sx={{ alignSelf: 'stretch' }}>{problem}</Alert>}
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            Up to 2 MB and 2,000 rows. Save the file as CSV UTF-8.
          </Typography>

        </Stack>

        {/* ========== SOURCE NAME ========== */}
        {importHasSource(kind) && <TextField label="Source name" size="small" value={source} disabled={busy} fullWidth
          onChange={(event) => setSource(event.target.value)} helperText="Use the same source name for related files and re-imports."
          slotProps={{
            htmlInput: { maxLength: SOURCE_NAME_MAX }
          }} />}

        {/* ========== PROGRESS ========== */}
        {/* At 100% the server is still reading the file. */}
        {busy && progress !== null && <Box aria-live="polite">
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{progress < 100 ? `Uploading ${progress}%` : 'Reading the file'}</Typography>
          <LinearProgress variant="determinate" value={progress} />
        </Box>}

        <Box>
          <Button variant="contained" color="primary" disabled={!file || Boolean(problem) || busy} onClick={() => void upload()}
            startIcon={busy ? <CircularProgress size={20} /> : undefined} sx={{ minHeight: 44 }}>Upload and continue</Button>
        </Box>

        {/* ========== TEMPLATES AND REFERENCE KEYS ========== */}
        <Box component="section" aria-label="Templates and keys">
          <Typography variant="h6" component="h3">Templates and keys</Typography>
          {/* Radio plans are matched by name and have no source or keys. */}
          {kinds.some((entry) => importHasSource(entry.value)) && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            Reference keys connect files that use the same source name.
          </Typography>}
          {kinds.map((entry) => <Box key={entry.value} sx={{ py: 1, borderBottom: 1, borderColor: 'divider',
            '&:nth-of-type(even)': { bgcolor: 'action.hover' } }}>
            <Typography>{entry.label}</Typography>
            <Stack direction="row" spacing={1} useFlexGap sx={{
              flexWrap: "wrap"
            }}>
              <TemplateButtons label={entry.label} disabled={templateBusy || busy} onDownload={(example) => downloadTemplate(entry.value, example)} />
              <Button variant="text" disabled={keysBusy || busy} onClick={() => void downloadKeys(entry.value)}
                aria-label={`${entry.label} ${entry.value === 'radio_plans' ? 'plan names' : 'reference keys'}`} sx={{ minHeight: 44, textTransform: 'none' }}
                startIcon={<FileDownloadOutlinedIcon />}>{entry.value === 'radio_plans' ? 'Plan names' : 'Reference keys'}</Button>
            </Stack>
            {/* The guide lists the accepted labels and gives a worked attendance example. */}
            {entry.value === 'past_activities' && <Button href={PAST_ACTIVITIES_GUIDE}
              sx={{ minHeight: 44, textTransform: 'none' }}>How to import past activities</Button>}
          </Box>)}
          {templateError && <Alert severity="error" sx={{ mt: 1 }}>{templateError}</Alert>}
          {keysError && <Alert severity="error" sx={{ mt: 1 }}>{keysError}</Alert>}
        </Box>
      </Stack>
    </Paper>
  );
}
