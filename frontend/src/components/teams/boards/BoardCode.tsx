import { useEffect, useState } from 'react';
import { Alert, Box, ButtonBase, Dialog, DialogActions, DialogContent, DialogTitle, Stack, Typography } from '@mui/material';
import { ManagementButton as Button } from '../manage/ManagementControls';
import ShareLinkField from '../../scheduler/ShareLinkField';
import { tagBoards, type Header } from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';

// ========== ACTIVITY QR CODE ==========
/** The code opens this activity. Whoever scans it signs in and taps Tag me in themselves.
 * The keeper has it on the page; for everyone else it is a button. */
export default function BoardCode({ team, board, onBoard }: { team: number; board: Header; onBoard: boolean }) {
  const [code, setCode] = useState<{ url: string; image: string }>();
  const [error, setError] = useState('');
  const [open, setOpen] = useState(false);
  const wanted = onBoard || open;
  useEffect(() => {
    if (!wanted) return;
    let active = true;
    tagBoards(team).code(board.id)
      .then(({ data }) => { if (active) setCode(data); })
      .catch(err => { if (active) setError(getErrorMessage(err, 'Could not load the QR code.')); });
    return () => { active = false; };
  }, [team, board.id, wanted]);
  return <>
    {onBoard && code && <Stack alignItems="center" spacing={0.5}>
      <ButtonBase onClick={() => setOpen(true)} aria-label="Enlarge the QR code" sx={{ borderRadius: 1, overflow: 'hidden' }}>
        <Box component="img" src={code.image} alt="QR code that opens this activity" sx={{ width: 144, height: 144, display: 'block' }} />
      </ButtonBase>
      <Typography variant="body2" color="text.secondary">Scan, then tap Tag me in</Typography>
    </Stack>}
    {!onBoard && <Box><Button variant="outlined" onClick={() => setOpen(true)}>QR code</Button></Box>}
    {error && <Alert severity="error">{error}</Alert>}
    {open && code && <Dialog open fullWidth maxWidth="sm" onClose={() => setOpen(false)} aria-labelledby="board-code-title">
      <DialogTitle id="board-code-title" sx={{ overflowWrap: 'anywhere' }}>{board.name}</DialogTitle>
      <DialogContent>
        <Box component="img" src={code.image} alt="QR code that opens this activity"
          sx={{ width: '100%', maxWidth: 480, display: 'block', mx: 'auto', borderRadius: 1 }} />
        <Typography align="center" sx={{ my: 2 }}>Scan, sign in, then tap Tag me in.</Typography>
        <ShareLinkField link={code.url} label="Link" copiedMessage="Link copied." />
      </DialogContent>
      <DialogActions><Button onClick={() => setOpen(false)}>Close</Button></DialogActions>
    </Dialog>}
  </>;
}
