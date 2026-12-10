import { useState } from 'react';
import { CircularProgress, IconButton, Tooltip } from '@mui/material';
import DownloadIcon from '@mui/icons-material/Download';
import { teamApi } from '../../services/api';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../utils/teamExport';

// ========== DOWNLOAD MY RECORD ==========
// A member's own copy of what this team holds about them, as a JSON file. Shown only on the
// member's own record, and available to former members too. An icon button in the page's title
// row (DESIGN.md "Toolbar Icon Buttons"); the page shows any error.
export default function DownloadMyRecord({ teamId, onError }: { teamId: number; onError: (message: string) => void }) {
  const [busy, setBusy] = useState(false);

  const download = async () => {
    if (busy) return;
    setBusy(true); onError('');
    try {
      const response = await teamApi.exportMyRecord(teamId);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'], 'my-record.json'));
    } catch (err) {
      onError(await blobErrorMessage(err, 'Could not download your record.'));
    } finally {
      setBusy(false);
    }
  };

  return <Tooltip title="Download my record">
    <span>
      <IconButton aria-label="Download my record" disabled={busy} onClick={() => void download()} sx={{ width: 44, height: 44 }}>
        {busy ? <CircularProgress size={20} /> : <DownloadIcon />}
      </IconButton>
    </span>
  </Tooltip>;
}
