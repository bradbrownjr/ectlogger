import { useState } from 'react';
import { Alert, Box, Button, CircularProgress, LinearProgress, Paper, Stack, TextField, Typography } from '@mui/material';
import FileDownloadOutlinedIcon from '@mui/icons-material/FileDownloadOutlined';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import { teamImportApi } from '../../../services/api';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../../utils/teamExport';
import { IMPORT_DEFAULT_SOURCE, importError, importFileProblem } from '../../../utils/teamImports';
import { formatFileSize } from '../../../utils/teamLibrary';
import TeamError from '../TeamError';

const SOURCE_NAME_MAX = 100;

// ========== UPLOAD A ROSTER FILE ==========
// Choose a CSV, name its source, and start a draft import. The server checks the file (2 MB, 2,000 rows,
// CSV UTF-8) and its words are shown as sent; the size check here only spares a wait. The file's rows are
// never kept in the browser beyond the request: the next page loads them from the draft.
export default function ImportUploadCard({ teamId, onUploaded }: { teamId: number; onUploaded: (batchId: number) => void }) {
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
      const { data } = await teamImportApi.upload(teamId, file, sourceName, setProgress);
      onUploaded(data.id);
    } catch (err) {
      setError(importError(err, 'Could not upload the file.').message);
      setBusy(false); setProgress(null);
    }
  };

  const downloadKeys = async () => {
    if (keysBusy) return;
    setKeysBusy(true); setKeysError('');
    try {
      const response = await teamImportApi.referenceKeys(teamId, sourceName);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'], 'reference-keys.csv'));
    } catch (err) {
      setKeysError(await blobErrorMessage(err, 'Could not download the keys.'));
    } finally {
      setKeysBusy(false);
    }
  };

  // The blank template, or the example file with three made-up people; both go through the signed-in API.
  const downloadTemplate = async (example: boolean) => {
    if (templateBusy) return;
    setTemplateBusy(true); setTemplateError('');
    try {
      const response = await teamImportApi.template(teamId, example);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'],
        example ? 'members-example.csv' : 'members-template.csv'));
    } catch (err) {
      setTemplateError(await blobErrorMessage(err, 'Could not download the file.'));
    } finally {
      setTemplateBusy(false);
    }
  };

  return <Paper variant="outlined" component="section" aria-label="Upload a roster file" sx={{ p: { xs: 2, sm: 3 } }}>
    <Stack spacing={2}>
      <Typography variant="h6" component="h2">Import a roster file</Typography>
      {error && <TeamError message={error} />}

      {/* ========== FILE ========== */}
      <Stack spacing={1} alignItems="flex-start">
        <Button component="label" variant="outlined" color="inherit" disabled={busy} startIcon={<UploadFileIcon />} sx={{ minHeight: 44 }}>
          {file ? 'Choose a different file' : 'Choose a CSV file'}
          <input type="file" hidden accept=".csv,text/csv" onChange={(event) => { pick(event.target.files?.[0] ?? null); event.target.value = ''; }} />
        </Button>
        {file && <Typography sx={{ overflowWrap: 'anywhere' }}>{file.name} ({formatFileSize(file.size)})</Typography>}
        {problem && <Alert severity="error" sx={{ alignSelf: 'stretch' }}>{problem}</Alert>}
        <Typography variant="body2" color="text.secondary">
          Up to 2 MB and 2,000 rows. Save the file as CSV UTF-8.
        </Typography>

        {/* ========== TEMPLATE DOWNLOADS ========== */}
        <Typography variant="body2" color="text.secondary">
          Start from the template, or upload your own spreadsheet and match its columns.
        </Typography>
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
          <Button variant="text" disabled={templateBusy || busy} onClick={() => void downloadTemplate(false)}
            sx={{ minHeight: 44, textTransform: 'none', ml: -1 }}
            startIcon={templateBusy ? <CircularProgress size={20} /> : <FileDownloadOutlinedIcon />}>Blank template</Button>
          <Button variant="text" disabled={templateBusy || busy} onClick={() => void downloadTemplate(true)}
            sx={{ minHeight: 44, textTransform: 'none' }} startIcon={<FileDownloadOutlinedIcon />}>Example file</Button>
        </Stack>
        {templateError && <Alert severity="error" sx={{ alignSelf: 'stretch' }}>{templateError}</Alert>}
      </Stack>

      {/* ========== SOURCE NAME ========== */}
      <TextField label="Source name" size="small" value={source} disabled={busy} fullWidth
        onChange={(event) => setSource(event.target.value)} inputProps={{ maxLength: SOURCE_NAME_MAX }}
        helperText="Use the same name each time you import from this spreadsheet, so the same people are found again." />

      {/* ========== PROGRESS ========== */}
      {/* At 100% the server is still reading the file. */}
      {busy && progress !== null && <Box aria-live="polite">
        <Typography variant="body2" color="text.secondary">{progress < 100 ? `Uploading ${progress}%` : 'Reading the file'}</Typography>
        <LinearProgress variant="determinate" value={progress} />
      </Box>}

      <Box>
        <Button variant="contained" color="primary" disabled={!file || Boolean(problem) || busy} onClick={() => void upload()}
          startIcon={busy ? <CircularProgress size={20} /> : undefined} sx={{ minHeight: 44 }}>Upload and continue</Button>
      </Box>

      {/* ========== REFERENCE KEYS ========== */}
      <Box>
        <Button variant="text" disabled={keysBusy || busy} onClick={() => void downloadKeys()} sx={{ minHeight: 44, textTransform: 'none', ml: -1 }}
          startIcon={keysBusy ? <CircularProgress size={20} /> : <FileDownloadOutlinedIcon />}>Download keys for this source</Button>
        <Typography variant="body2" color="text.secondary">A spreadsheet of each record's key. Add its Key column to your file to match rows to records.</Typography>
        {keysError && <Alert severity="error" sx={{ mt: 1 }}>{keysError}</Alert>}
      </Box>
    </Stack>
  </Paper>;
}
