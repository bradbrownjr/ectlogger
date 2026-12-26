import React from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
  Box,
  Typography,
  Snackbar,
  SnackbarContent,
  IconButton,
  Tooltip,
} from '@mui/material';
import ArchiveIcon from '@mui/icons-material/Archive';
import DeleteIcon from '@mui/icons-material/Delete';
import HelpOutlineIcon from '@mui/icons-material/HelpOutlineOutlined';
import type { UseDialogResult } from '../../hooks/useDialog';
import DeleteNetWarning from '../DeleteNetWarning';

// ========== ARCHIVE DIALOGS ==========
// The post-close archive cluster: the "please archive" reminder snackbar, the
// Archive-vs-Delete explainer, and the delete confirmation. Extracted verbatim
// from NetView; the parent owns the dialog flags and the archive/delete actions.

interface ArchiveDialogsProps {
  netName: string | undefined;
  // Archive Instead is offered only for a closed net, the one status the
  // archive action accepts. The toolbar's Delete also opens this dialog for
  // draft and archived nets.
  netStatus: string | undefined;
  // Its closing log hasn't gone out yet (utils/netLog.ts::isLogDue)
  logDue?: boolean;
  archiveReminder: UseDialogResult;
  archiveHelp: UseDialogResult;
  archiveDeleteConfirm: UseDialogResult;
  onArchive: () => void;
  /** Left out when the viewer can't reopen the net. */
  onReopen?: () => void;
  onDeleteConfirmed: () => void | Promise<void>;
}

const ArchiveDialogs: React.FC<ArchiveDialogsProps> = ({
  netStatus,
  logDue,
  netName,
  archiveReminder,
  archiveHelp,
  archiveDeleteConfirm,
  onArchive,
  onReopen,
  onDeleteConfirmed,
}) => {
  return (
    <>
      {/* ========== ARCHIVE REMINDER SNACKBAR ========== */}
      {/* Shown to net managers after closing a net, offering archive or delete */}
      <Snackbar
        open={archiveReminder.open}
        autoHideDuration={null}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <SnackbarContent
          message={
            <Box>
              <Box sx={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', mb: 1 }}>
                <Typography variant="body2" component="span">
                  Net closed. Archive it when you're done to hide it from the Active Nets dashboard and keep your log and statistics.
                </Typography>
                <Tooltip title="What's the difference between archive and delete?">
                  <IconButton size="small" color="inherit" onClick={() => archiveHelp.onOpen()} sx={{ ml: 1, mt: -0.5, flexShrink: 0 }}>
                    <HelpOutlineIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              </Box>
              <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, justifyContent: 'flex-end' }}>
                {/* Closed by mistake: the way back, where the person already is */}
                {onReopen && <Button size="small" variant="outlined" color="inherit" onClick={onReopen}>Reopen</Button>}
                <Button size="small" variant="contained" color="error" onClick={() => archiveDeleteConfirm.onOpen()}>
                  Delete
                </Button>
                <Button size="small" variant="contained" color="success" onClick={() => { archiveReminder.onClose(); onArchive(); }}>
                  Archive Now
                </Button>
                <Button size="small" variant="contained" color="primary" onClick={archiveReminder.onClose}>
                  Dismiss
                </Button>
              </Box>
            </Box>
          }
        />
      </Snackbar>

      {/* ========== ARCHIVE vs DELETE HELP DIALOG ========== */}
      <Dialog
        open={archiveHelp.open}
        onClose={archiveHelp.onClose}
        maxWidth="sm"
        slotProps={{
          paper: { sx: { m: { xs: 1, sm: 4 } } }
        }}
      >
        <DialogTitle>Archive vs. Delete</DialogTitle>
        <DialogContent>
          <Typography variant="subtitle2" gutterBottom sx={{ color: 'success.main', fontWeight: 'bold' }}>
            Archive (recommended)
          </Typography>
          <Typography variant="body2" sx={{ mb: 2 }}>
            Archiving hides the net from the active list but preserves everything: all check-ins, chat
            messages, statistics, and PDF reports. Archived nets are fully searchable in the Archived
            Nets list and remain available in net history. You can unarchive at any time.
          </Typography>
          <Typography variant="subtitle2" gutterBottom sx={{ color: 'error.main', fontWeight: 'bold' }}>
            Delete (permanent)
          </Typography>
          <Typography variant="body2">
            Deleting permanently removes the net and all its data — check-ins, chat, and statistics —
            with no way to recover it. Use this only for test runs or entries you never want stored.
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={archiveHelp.onClose} variant="contained">Got It</Button>
        </DialogActions>
      </Dialog>

      {/* ========== DELETE CONFIRMATION (toolbar Delete, and the archive reminder) ========== */}
      <Dialog
        open={archiveDeleteConfirm.open}
        onClose={archiveDeleteConfirm.onClose}
        maxWidth="sm"
        fullWidth
        slotProps={{
          paper: { sx: { m: { xs: 1, sm: 4 } } }
        }}
      >
        <DialogTitle>
          <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            Delete "{netName}"?
            <Tooltip title="Learn about archive vs. delete">
              <IconButton size="small" onClick={() => archiveHelp.onOpen()}>
                <HelpOutlineIcon fontSize="small" />
              </IconButton>
            </Tooltip>
          </Box>
        </DialogTitle>
        <DialogContent>
          <DeleteNetWarning logDue={logDue} />
          {/* Shows only for a closed net, the one status Archive accepts */}
          {netStatus === 'closed' && (
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              If you only want to hide this net from the active list while keeping the log, choose
              <strong> Archive Instead</strong>. Archived nets stay searchable in the Archived Nets
              list and can be restored at any time.
            </Typography>
          )}
        </DialogContent>
        <DialogActions sx={{ flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1, px: 3, pb: 2 }} disableSpacing>
          <Button
            onClick={archiveDeleteConfirm.onClose}
            variant="outlined"
            color="inherit"
          >
            Cancel
          </Button>
          {netStatus === 'closed' && (
            <Button
              onClick={() => {
                archiveDeleteConfirm.onClose();
                archiveReminder.onClose();
                onArchive();
              }}
              variant="contained"
              color="primary"
              startIcon={<ArchiveIcon />}
            >
              Archive Instead
            </Button>
          )}
          <Button
            onClick={async () => {
              archiveDeleteConfirm.onClose();
              archiveReminder.onClose();
              await onDeleteConfirmed();
            }}
            variant="contained"
            color="error"
            startIcon={<DeleteIcon />}
          >
            Delete Permanently
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
};

export default ArchiveDialogs;
