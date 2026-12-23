import { Button, Dialog, DialogActions, DialogContent, DialogTitle, Stack, Typography } from '@mui/material';
import TeamError from '../TeamError';
import type { OpenActivity } from '../../../services/teamTagBoards';
import { alreadyOpenQuestion } from '../../../utils/activities';

// ========== SOMETHING IS ALREADY OPEN ==========
/** Asked before starting an activity while another one is open, whether it was planned or not. */
export default function AlreadyOpen({ open, busy, error, dismiss, another, go }: {
  open: OpenActivity[]; busy: boolean; error: string; dismiss: () => void; another: () => void; go: (id: number) => void;
}) {
  return <Dialog open fullWidth maxWidth="xs" onClose={busy ? undefined : dismiss} aria-labelledby="already-open-title">
    <DialogTitle id="already-open-title">Already open</DialogTitle>
    <DialogContent>
      <Stack spacing={2} sx={{ overflowWrap: 'anywhere' }}>
        {error && <TeamError message={error} />}
        <Typography>{alreadyOpenQuestion(open)}</Typography>
        {open.map(item => <Button key={item.id} variant="contained" disabled={busy} onClick={() => go(item.id)}
          sx={{ minHeight: 44, textTransform: 'none' }}>Go to {item.name}</Button>)}
      </Stack>
    </DialogContent>
    <DialogActions sx={{ flexWrap: 'wrap', gap: 1 }}>
      <Button variant="outlined" color="inherit" disabled={busy} onClick={dismiss} sx={{ minHeight: 44 }}>Cancel</Button>
      <Button variant="outlined" disabled={busy} onClick={another} sx={{ minHeight: 44 }}>Start another</Button>
    </DialogActions>
  </Dialog>;
}
