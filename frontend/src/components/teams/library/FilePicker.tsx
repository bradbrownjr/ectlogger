import { Alert, Box, Button, LinearProgress, Typography } from '@mui/material';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import type { TeamLibraryFileSummary } from '../../../services/api';
import { FILE_ACCEPT, formatFileSize } from '../../../utils/teamLibrary';

// ========== FILE PICKER ==========
// Choose a file for the library, with what is there now, why a choice would be refused, and the
// upload's progress. The server decides what is allowed (backend/app/teams/library.py); the check
// shown here only spares a long upload that is certain to be refused.
export default function FilePicker({ file, current, problem, busy, progress, onPick }: {
  file: File | null;
  /** The file in the library now, when replacing one. */
  current?: TeamLibraryFileSummary | null;
  problem: string | null;
  busy: boolean;
  /** Percent sent, while an upload is under way. */
  progress: number | null;
  onPick: (file: File | null) => void;
}) {
  return <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
    {current && <Typography variant="body2" color="text.secondary">Now: {current.file_name} ({formatFileSize(current.size)})</Typography>}
    <Box>
      <Button component="label" variant="outlined" color="inherit" disabled={busy} startIcon={<UploadFileIcon />} sx={{ minHeight: 44 }}>
        {file ? 'Choose a different file' : 'Choose a file'}
        <input type="file" hidden accept={FILE_ACCEPT} onChange={(event) => { onPick(event.target.files?.[0] ?? null); event.target.value = ''; }} />
      </Button>
    </Box>
    {file && <Typography sx={{ overflowWrap: 'anywhere' }}>{file.name} ({formatFileSize(file.size)})</Typography>}
    {problem && <Alert severity="error">{problem}</Alert>}
    {/* Shown while the file is on its way; at 100% the server is still saving it. */}
    {busy && progress !== null && <Box aria-live="polite">
      <Typography variant="body2" color="text.secondary">{progress < 100 ? `Uploading ${progress}%` : 'Saving'}</Typography>
      <LinearProgress variant="determinate" value={progress} />
    </Box>}
    <Typography variant="body2" color="text.secondary">PDF, office document, text file or image, up to 20 MB.</Typography>
  </Box>;
}
