import React, { useEffect, useRef, useState } from 'react';
import { Alert, Box, Button } from '@mui/material';
import ScheduleSendIcon from '@mui/icons-material/ScheduleSend';
import { logDueRecheckDelay, logDueTime } from '../../utils/netLog';

interface LogDueBannerProps {
  // Net.log_due_at: when the log goes out by itself
  dueAt: string;
  preferUtc: boolean;
  onUndo: () => Promise<void>;
  onSendNow: () => Promise<void>;
  // Reads the net again once the time has passed, in case the live update was missed
  onElapsed: () => void;
}

// ========== LOG DUE BANNER ==========
// Shown to whoever may close the net (actions.close) for the few minutes
// between a net closing and its log being emailed (backend
// services/net_log_due.py). Undo is one click, with no confirmation: nobody
// has been emailed and the net carries on as it was. Not dismissible, like the
// other net banners; it goes when the log does.
const LogDueBanner: React.FC<LogDueBannerProps> = ({ dueAt, preferUtc, onUndo, onSendNow, onElapsed }) => {
  const [busy, setBusy] = useState(false);
  const onElapsedRef = useRef(onElapsed);
  onElapsedRef.current = onElapsed;

  useEffect(() => {
    const timer = setTimeout(() => onElapsedRef.current(), logDueRecheckDelay(dueAt));
    return () => clearTimeout(timer);
  }, [dueAt]);

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
    } finally {
      setBusy(false);
    }
  };

  return (
    <Alert
      variant="filled"
      severity="info"
      icon={<ScheduleSendIcon fontSize="inherit" />}
      action={
        <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1, alignSelf: 'center' }}>
          <Button color="inherit" variant="outlined" size="small" disabled={busy} onClick={() => run(onUndo)}
            sx={{ whiteSpace: 'nowrap' }}>
            Undo
          </Button>
          <Button color="inherit" variant="outlined" size="small" disabled={busy} onClick={() => run(onSendNow)}
            sx={{ whiteSpace: 'nowrap' }}>
            Send now
          </Button>
        </Box>
      }
      sx={{ mb: 1, '& .MuiAlert-message': { flexGrow: 1 } }}
      data-testid="log-due-banner"
    >
      Net closed. Its log goes out at {logDueTime(dueAt, preferUtc)}.
    </Alert>
  );
};

export default LogDueBanner;
