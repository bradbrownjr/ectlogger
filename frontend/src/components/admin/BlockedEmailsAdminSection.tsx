import { useCallback, useEffect, useId, useState } from 'react';
import { isAxiosError } from 'axios';
import {
  Alert, Box, Button, CircularProgress, Dialog, DialogActions, DialogContent,
  DialogContentText, DialogTitle, Link, Paper, Stack, Table, TableBody, TableCell,
  TableContainer, TableHead, TableRow, Typography, useMediaQuery, useTheme,
} from '@mui/material';
import { emailBlockApi, type EmailBlockList, type EmailBlockResponse } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatDateTime } from '../../utils/dateUtils';
import Sensitive, { SensitiveText } from '../shared/Sensitive';

const fieldLabels = ['Address', 'Account', 'Reply', 'Blocked', 'Skipped'];

interface Props {
  preferUtc: boolean;
  onOpenProfile: (id: number) => void;
  onUnblocked: () => void;
}

// ========== BLOCKED EMAIL ADDRESSES ==========
export default function BlockedEmailsAdminSection({ preferUtc, onOpenProfile, onUnblocked }: Props) {
  const [list, setList] = useState<EmailBlockList>();
  const [loadError, setLoadError] = useState('');
  const [selected, setSelected] = useState<EmailBlockResponse | null>(null);
  const [unblocking, setUnblocking] = useState(false);
  const [unblockError, setUnblockError] = useState('');
  const headingId = useId();
  const dialogTitleId = useId();
  const dialogBodyId = useId();
  const theme = useTheme();
  const mobile = useMediaQuery(theme.breakpoints.down('sm'));

  const loadBlocks = useCallback(async () => {
    try {
      const { data } = await emailBlockApi.list();
      setList(data);
      setLoadError('');
    } catch (err) {
      setLoadError(getErrorMessage(err, 'Could not load blocked email addresses.'));
    }
  }, []);

  useEffect(() => { void loadBlocks(); }, [loadBlocks]);

  const handleUnblock = async () => {
    if (!selected || unblocking) return;
    setUnblocking(true);
    setUnblockError('');
    try {
      await emailBlockApi.unblock(selected.id);
    } catch (err) {
      // A sign-in or a different admin may have lifted the block already.
      if (!isAxiosError(err) || err.response?.status !== 404) {
        setUnblockError(getErrorMessage(err, 'Could not unblock this address.'));
        setUnblocking(false);
        return;
      }
    }
    // Remove the confirmed block even if the follow-up list request fails.
    setList((previous) => previous && {
      ...previous,
      blocks: previous.blocks.filter((block) => block.id !== selected.id),
    });
    setSelected(null);
    onUnblocked();
    await loadBlocks();
    setUnblocking(false);
  };

  // Only show the section when there is a block or a pause to report.
  if (!list || (!list.blocks.length && !list.paused_at)) {
    return loadError ? (
      <Alert severity="error" sx={{ mt: 2 }}><SensitiveText text={loadError} /></Alert>
    ) : null;
  }

  const rows = list.blocks.map((block) => {
    const account = block.account;
    const fields = [
      <Box component="span" sx={{ overflowWrap: 'anywhere' }}><Sensitive kind="email" value={block.email} /></Box>,
      account ? (
        <>
          {account.callsign && (
            <Link component="button" type="button" underline="hover" onClick={() => onOpenProfile(account.id)} sx={{ fontWeight: 500 }}>
              {account.callsign}
            </Link>
          )}
          {account.name && <Box><SensitiveText text={account.name} /></Box>}
          {!account.callsign && !account.name && `Account ${account.id}`}
        </>
      ) : 'No account',
      <Box component="span" sx={{ overflowWrap: 'anywhere' }}><SensitiveText text={block.smtp_reply} /></Box>,
      formatDateTime(block.blocked_at, preferUtc),
      block.skipped_count,
    ];
    const action = (
      <Button
        variant="outlined"
        disabled={unblocking}
        sx={{ minHeight: 44, whiteSpace: 'nowrap' }}
        onClick={() => {
          setUnblockError('');
          setSelected(block);
        }}
      >
        Unblock
      </Button>
    );
    return { id: block.id, fields, action };
  });

  return (
    <Box component="section" aria-labelledby={headingId} sx={{ mt: 3, pb: 8 }}>
      <Typography id={headingId} component="h2" variant="h6" gutterBottom>
        Blocked email addresses
      </Typography>
      <Typography variant="body2" sx={{ mb: 2 }}>
        Our mail server refused email to these addresses outright, so ECTLogger stopped sending to them.
        Unblock one after the address or its mail filter is fixed.
      </Typography>
      {/* The API reports the time of a recent pause, even when the list is empty. */}
      {list.paused_at && (
        <Alert severity="warning" sx={{ mb: 2, '& .MuiAlert-message': { minWidth: 0 } }}>
          Blocking paused at {formatDateTime(list.paused_at, preferUtc)}: more than 5 addresses were refused within an hour.
          That usually means a problem with our mail server, not the addresses. Check the mail server settings.
        </Alert>
      )}
      {loadError && <Alert severity="error" sx={{ mb: 2 }}><SensitiveText text={loadError} /></Alert>}

      {/* ========== BLOCKED EMAIL CARDS (below sm) ========== */}
      {rows.length > 0 && mobile && (
        <Stack spacing={1.5}>
          {rows.map(({ id, fields, action }) => (
            <Paper key={id} variant="outlined" sx={{ p: 2 }}>
              <Box component="dl" sx={{ m: 0, mb: 1 }}>
                {fields.map((field, index) => (
                  <Box key={fieldLabels[index]} sx={{ mb: 1 }}>
                    <Typography component="dt" variant="caption" sx={{
                      color: "text.secondary"
                    }}>{fieldLabels[index]}</Typography>
                    <Typography component="dd" variant="body2" sx={{ m: 0 }}>{field}</Typography>
                  </Box>
                ))}
              </Box>
              {action}
            </Paper>
          ))}
        </Stack>
      )}

      {/* ========== BLOCKED EMAIL TABLE (sm and up) ========== */}
      {rows.length > 0 && !mobile && (
        <TableContainer>
          <Table size="small" aria-labelledby={headingId}>
            <TableHead>
              <TableRow>
                {fieldLabels.map((label) => <TableCell key={label} scope="col" sx={{ whiteSpace: 'nowrap' }}>{label}</TableCell>)}
                <TableCell scope="col" aria-label="Actions" />
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map(({ id, fields, action }) => (
                <TableRow key={id}>
                  {fields.map((field, index) => <TableCell key={fieldLabels[index]}>{field}</TableCell>)}
                  <TableCell align="right">{action}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}

      {/* ========== UNBLOCK CONFIRMATION ========== */}
      <Dialog
        open={selected !== null}
        onClose={unblocking ? undefined : () => setSelected(null)}
        aria-labelledby={dialogTitleId}
        aria-describedby={dialogBodyId}
      >
        <DialogTitle id={dialogTitleId}>Unblock this address?</DialogTitle>
        <DialogContent>
          <DialogContentText id={dialogBodyId} sx={{ overflowWrap: 'anywhere' }}>
            ECTLogger will send to <Sensitive kind="email" value={selected?.email} /> again.
            If its mail server refuses again, it is blocked again.
          </DialogContentText>
          {unblockError && <Alert severity="error" sx={{ mt: 2 }}><SensitiveText text={unblockError} /></Alert>}
        </DialogContent>
        <DialogActions sx={{ flexWrap: 'wrap' }}>
          <Button variant="outlined" color="inherit" disabled={unblocking} onClick={() => setSelected(null)} sx={{ minHeight: 44 }}>
            Cancel
          </Button>
          <Button
            variant="contained"
            disabled={unblocking}
            startIcon={unblocking ? <CircularProgress size={20} color="inherit" /> : undefined}
            onClick={handleUnblock}
            sx={{ minHeight: 44 }}
          >
            Unblock
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
