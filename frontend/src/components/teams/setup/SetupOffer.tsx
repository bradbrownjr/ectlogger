import { useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Alert, Button, CircularProgress, Link, Paper, Typography } from '@mui/material';
import { teamSetupApi } from '../../../services/teamSetup';
import { getErrorMessage } from '../../../utils/apiErrors';

// ========== FINISH SETTING UP ==========
// One line on the team page. Dismissing it is for the team, so no other administrator sees it either.
export default function SetupOffer({ teamId }: { teamId: number }) {
  const [gone, setGone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (gone) return null;

  const dismiss = async () => {
    setBusy(true);
    setError('');
    try {
      await teamSetupApi.dismiss(teamId);
      setGone(true);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not dismiss this.'));
      setBusy(false);
    }
  };

  return <Paper component="section" aria-label="Setup" sx={{ px: { xs: 2, sm: 3 }, py: 0.5 }}>
    <Typography component="div" sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1 }}>
      <Link component={RouterLink} to={`/teams/${teamId}/setup`} sx={{ py: 1.25 }}>Finish setting up</Link>
      <Button color="inherit" disabled={busy} onClick={() => void dismiss()} sx={{ minHeight: 44 }}
        startIcon={busy ? <CircularProgress size={20} /> : undefined}>Dismiss</Button>
    </Typography>
    {error && <Alert severity="error" sx={{ mb: 1 }}>{error}</Alert>}
  </Paper>;
}
