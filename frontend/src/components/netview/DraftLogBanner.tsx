import React, { useState } from 'react';
import {
  Alert, AlertTitle, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, Typography,
} from '@mui/material';
import EditNoteIcon from '@mui/icons-material/EditNote';
import { DRAFT_LOG_NOTICE } from '../../utils/netLog';
import WhoRanNetField from './WhoRanNetField';

interface DraftLogBannerProps {
  // Net control (actions.close) gets Send the log; everyone else the notice.
  canSend: boolean;
  // ncsCheckInId answers "Who ran this net?" when checkNcsNeeded says so
  onSendLog: (ncsCheckInId?: number | null) => Promise<void>;
  checkNcsNeeded: () => Promise<boolean>;
  // Opens Check-out times, when stations with a long stay are still unanswered
  onFixCheckOuts?: () => void;
  checkIns: { id: number; callsign: string; name?: string | null }[];
}

// ========== DRAFT LOG BANNER ==========
// Shown on a net closed with "Finish the log later" (utils/netLog.ts::isLogHeld)
// until its log is sent. Not dismissible: it is the only way to send it.
const DraftLogBanner: React.FC<DraftLogBannerProps> = ({ canSend, onSendLog, checkNcsNeeded, onFixCheckOuts, checkIns }) => {
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [sending, setSending] = useState(false);
  const [ncsNeeded, setNcsNeeded] = useState(false);
  const [ncsCheckInId, setNcsCheckInId] = useState<number | null>(null);

  const openConfirm = async () => {
    setNcsCheckInId(null);
    setNcsNeeded(await checkNcsNeeded());
    setConfirmOpen(true);
  };

  const send = async () => {
    setSending(true);
    try {
      await onSendLog(ncsNeeded ? ncsCheckInId : null);
    } finally {
      setSending(false);
      setConfirmOpen(false);
    }
  };

  return (
    <>
      <Alert
        variant="filled"
        severity="info"
        icon={<EditNoteIcon fontSize="inherit" />}
        action={canSend ? (
          <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1, alignSelf: 'center' }}>
            {onFixCheckOuts && (
              <Button color="inherit" variant="outlined" size="small" onClick={onFixCheckOuts}
                sx={{ whiteSpace: 'nowrap' }}>
                Check-out times
              </Button>
            )}
            <Button color="inherit" variant="outlined" size="small" onClick={openConfirm}
              sx={{ whiteSpace: 'nowrap' }}>
              Send the log
            </Button>
          </Box>
        ) : undefined}
        sx={{ mb: 1, '& .MuiAlert-message': { flexGrow: 1 } }}
        data-testid="draft-log-banner"
      >
        {canSend ? (
          <>
            <AlertTitle sx={{ mb: 0 }}>The log hasn't been sent</AlertTitle>
            This net is closed. Add offline logs and fix entries, then send the log. Until then the
            report is a draft and the net can't be archived.
          </>
        ) : <><strong>Draft copy.</strong> {DRAFT_LOG_NOTICE}</>}
      </Alert>

      {/* Confirms before the closing email goes out, since it can't be recalled */}
      <Dialog open={confirmOpen} onClose={() => !sending && setConfirmOpen(false)}>
        <DialogTitle>Send the log?</DialogTitle>
        <DialogContent>
          <Typography>
            The closing email and ICS-309 go to subscribers and net control, built from the log as it is now.
            The report stops being a draft, and the net can then be archived.
          </Typography>
          {/* Shows when nobody would be credited as NCS */}
          {ncsNeeded && (
            <WhoRanNetField checkIns={checkIns} value={ncsCheckInId} onChange={setNcsCheckInId} disabled={sending} />
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConfirmOpen(false)} disabled={sending}>Cancel</Button>
          <Button onClick={send} variant="contained" disabled={sending || (ncsNeeded && ncsCheckInId == null)}>
            Send the log
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
};

export default DraftLogBanner;
