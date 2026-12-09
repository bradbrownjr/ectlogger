import { useState } from 'react';
import { Alert, Box, Button, CircularProgress, Stack } from '@mui/material';
import { teamApi } from '../../services/api';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../utils/teamExport';

// ========== DOWNLOAD MY RECORD ==========
// A member's own copy of what this team holds about them, as a JSON file. Shown only on the
// member's own record, and available to former members too.
export default function DownloadMyRecord({ teamId }: { teamId: number }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const download = async () => {
    if (busy) return;
    setBusy(true); setError('');
    try {
      const response = await teamApi.exportMyRecord(teamId);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'], 'my-record.json'));
    } catch (err) {
      setError(await blobErrorMessage(err, 'Could not download your record.'));
    } finally {
      setBusy(false);
    }
  };

  return <Stack spacing={1}>
    {error && <Alert severity="error">{error}</Alert>}
    <Box><Button color="inherit" disabled={busy} onClick={() => void download()} sx={{ minHeight: 44 }}
      startIcon={busy ? <CircularProgress size={20} /> : undefined}>Download my record</Button></Box>
  </Stack>;
}
