import React from 'react';
import { Button, Dialog, DialogActions, DialogContent, DialogTitle, Typography } from '@mui/material';

// ========== REOPEN NET CONFIRMATION ==========
// For a net closed by mistake or by its inactivity timer. Offered for 24 hours
// (utils/netLog.ts::canReopenNet) to whoever may close the net, from the
// toolbar and from the notice shown right after closing.

interface ReopenNetDialogProps {
  open: boolean;
  /** Its closing log has gone out, so the next one replaces it. */
  logSent: boolean;
  busy: boolean;
  onClose: () => void;
  onReopen: () => void;
}

const ReopenNetDialog: React.FC<ReopenNetDialogProps> = ({ open, logSent, busy, onClose, onReopen }) => (
  <Dialog open={open} onClose={busy ? undefined : onClose} maxWidth="xs" fullWidth slotProps={{
    paper: { sx: { m: { xs: 1, sm: 4 } } }
  }}>
    <DialogTitle>Reopen this net?</DialogTitle>
    <DialogContent>
      <Typography sx={{ mb: logSent ? 2 : 0 }}>
        It goes back on the air with the same start time, check-ins and chat, and stations can check in again.
      </Typography>
      {logSent && (
        <Typography>
          Its log has already been emailed. If anything changes before you close the net again, a corrected log goes out
          that says it replaces the first one.
        </Typography>
      )}
    </DialogContent>
    <DialogActions>
      <Button onClick={onClose} color="inherit" disabled={busy}>Cancel</Button>
      <Button onClick={onReopen} variant="contained" disabled={busy}>Reopen net</Button>
    </DialogActions>
  </Dialog>
);

export default ReopenNetDialog;
