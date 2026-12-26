import { useEffect, useState } from 'react';
import { Alert, Box, ButtonBase, Dialog, DialogActions, DialogContent, DialogTitle, Portal, Stack, Typography } from '@mui/material';
import { ManagementButton as Button } from '../manage/ManagementControls';
import ShareLinkField from '../../scheduler/ShareLinkField';
import { plannedApi } from '../../../services/teamPlanned';
import { tagBoards } from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';
import { exportPagesToPdf } from '../../../utils/pdfExport';
import CodeSign from './CodeSign';

const SIGN_ID = 'activity-code-sign';

// ========== ACTIVITY QR CODE ==========
/** The code opens this activity. Whoever scans it signs in and taps Tag me in themselves. One made while it is
 * still planned leads there once it starts. The keeper has it on the page; for everyone else it is a button. */
export default function BoardCode({ team, id, planned = false, name, kind, lines, onBoard, asked, onClose }: {
  team: number;
  /** The activity's number, or the planned activity's with planned. */
  id: number;
  planned?: boolean;
  name: string;
  /** Printed above the name on the sign. */
  kind: string;
  /** Printed under it: when and where. */
  lines: string[];
  onBoard: boolean;
  /** Opened from somewhere else, such as a toolbar: no button here, and onClose puts it away. */
  asked?: boolean;
  onClose?: () => void;
}) {
  const [code, setCode] = useState<{ url: string; image: string }>();
  const [error, setError] = useState('');
  const [own, setOwn] = useState(false);
  const open = asked ?? own;
  const setOpen = (next: boolean) => { setOwn(next); if (!next) onClose?.(); };
  const [printing, setPrinting] = useState(false);
  const wanted = onBoard || open;
  useEffect(() => {
    if (!wanted) return;
    let active = true;
    (planned ? plannedApi(team).code(id) : tagBoards(team).code(id))
      .then(({ data }) => { if (active) setCode(data); })
      .catch(err => { if (active) setError(getErrorMessage(err, 'Could not load the QR code.')); });
    return () => { active = false; };
  }, [team, id, planned, wanted]);
  // Runs once the page is drawn off screen.
  const download = async () => {
    try {
      await exportPagesToPdf(SIGN_ID, { filename: `qr-code-${name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'activity'}`, addTimestamp: false });
    } catch (err) {
      setError(getErrorMessage(err, 'Could not make the PDF.'));
    } finally {
      setPrinting(false);
    }
  };
  return (
    <>
      {onBoard && code && <Stack spacing={0.5} sx={{
        alignItems: "center"
      }}>
        <ButtonBase onClick={() => setOpen(true)} aria-label="Enlarge or print the QR code" sx={{ borderRadius: 1, overflow: 'hidden' }}>
          <Box component="img" src={code.image} alt="QR code that opens this activity" sx={{ width: { xs: 144, md: 200 }, height: 'auto', aspectRatio: '1', display: 'block' }} />
        </ButtonBase>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{planned ? 'Works before and after it starts' : 'Scan, then tap Tag me in'}</Typography>
      </Stack>}
      {!onBoard && asked === undefined && <Box><Button variant="outlined" onClick={() => setOpen(true)}>QR code</Button></Box>}
      {error && <Alert severity="error">{error}</Alert>}
      {code && <Dialog open={open} onClose={() => setOpen(false)} fullWidth maxWidth="sm" aria-labelledby="board-code-title">
        <DialogTitle id="board-code-title" sx={{ overflowWrap: 'anywhere' }}>{name}</DialogTitle>
        <DialogContent>
          <Box component="img" src={code.image} alt="QR code that opens this activity"
            sx={{ width: '100%', maxWidth: 480, display: 'block', mx: 'auto', borderRadius: 1 }} />
          <Typography align="center" sx={{ my: 2 }}>
            {planned ? 'Print it ahead for the door. People can tag in with it once someone starts the activity.' : 'Scan, sign in, then tap Tag me in.'}
          </Typography>
          <ShareLinkField link={code.url} label="Link" copiedMessage="Link copied." />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setOpen(false)}>Close</Button>
          <Button variant="contained" busy={printing} onClick={() => setPrinting(true)}>Download PDF</Button>
        </DialogActions>
      </Dialog>}
      {printing && code && <Portal>
        <div aria-hidden="true" style={{ position: 'fixed', left: -10000, top: 0 }}>
          <CodeSign id={SIGN_ID} sign={{ name, kind, lines, ...code }} onReady={() => void download()} />
        </div>
      </Portal>}
    </>
  );
}
