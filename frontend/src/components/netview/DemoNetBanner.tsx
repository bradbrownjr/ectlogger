import React, { useState } from 'react';
import {
  Alert, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, Typography,
} from '@mui/material';
import ScienceIcon from '@mui/icons-material/Science';
import { demoBannerText, type DemoNetLike } from '../../utils/demoNet';

interface DemoNetBannerProps {
  net: DemoNetLike;
  preferUtc: boolean;
  // actions.delete_demo: the net's closer or manager may delete it now
  canDelete: boolean;
  onDelete: () => Promise<void>;
}

// ========== DEMO NET BANNER ==========
// Shown on every demo net (Net.is_demo). Says when it is deleted: 24 hours
// after it closes, then the exact time. Once the net is closed, a manager gets
// Delete now. Not dismissible, like the other net banners. While the net is
// live, Delete now is part of the Close window instead.
const DemoNetBanner: React.FC<DemoNetBannerProps> = ({ net, preferUtc, canDelete, onDelete }) => {
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const isOver = net.status === 'closed' || net.status === 'archived';

  const confirmDelete = async () => {
    setDeleting(true);
    try {
      await onDelete();
    } finally {
      setDeleting(false);
      setConfirmOpen(false);
    }
  };

  return (
    <>
      <Alert
        variant="filled"
        severity="info"
        icon={<ScienceIcon fontSize="inherit" />}
        action={canDelete && isOver ? (
          <Button color="inherit" variant="outlined" size="small" onClick={() => setConfirmOpen(true)}
            sx={{ whiteSpace: 'nowrap', alignSelf: 'center' }}>
            Delete now
          </Button>
        ) : undefined}
        sx={{ mb: 1, '& .MuiAlert-message': { flexGrow: 1 } }}
        data-testid="demo-net-banner"
      >
        {demoBannerText(net, { preferUtc })}
      </Alert>

      {/* ========== DELETE NOW CONFIRMATION ========== */}
      <Dialog open={confirmOpen} onClose={() => !deleting && setConfirmOpen(false)}>
        <DialogTitle>Delete this demo net?</DialogTitle>
        <DialogContent>
          <Typography>
            The net, its check-ins, chat and reports are deleted now. This can't be undone.
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConfirmOpen(false)} variant="outlined" color="inherit" disabled={deleting}>Cancel</Button>
          <Button
            onClick={confirmDelete}
            variant="contained"
            color="error"
            disabled={deleting}
            startIcon={deleting ? <CircularProgress size={20} color="inherit" /> : undefined}
          >
            Delete
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
};

export default DemoNetBanner;
