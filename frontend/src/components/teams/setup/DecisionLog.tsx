import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, Box, Button, CircularProgress, Link, Stack, Typography } from '@mui/material';
import { useAuth } from '../../../contexts/AuthContext';
import { teamSetupApi, type TeamDecision } from '../../../services/teamSetup';
import { getErrorMessage } from '../../../utils/apiErrors';
import { formatDate } from '../../../utils/dateUtils';
import { decisionLabel, settingText } from '../../../utils/teamSetup';
import { SensitiveText } from '../../shared/Sensitive';
import { stripedRows } from '../manage/ManagementControls';
import { StrengthChip } from './HintNote';

// ========== ONE DECISION ==========
export function DecisionRow({ entry, preferUtc }: { entry: TeamDecision; preferUtc?: boolean }) {
  const value = settingText(entry.setting, entry.value);
  const previous = settingText(entry.setting, entry.previous);
  return (
    <Box component="li" sx={{ overflowWrap: 'anywhere' }}>
      <Typography>{decisionLabel(entry)}: <strong>{value}</strong>
        {/* A setting kept as it was, with a reason, has nothing to compare. */}
        {previous !== value && <Typography component="span" sx={{
          color: "text.secondary"
        }}> (was {previous})</Typography>}
      </Typography>
      {entry.reason && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>{entry.reason}</Typography>}
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        {formatDate(entry.created_at, preferUtc)}, {entry.actor_label ? <SensitiveText text={entry.actor_label} /> : 'not recorded'}
      </Typography>
      {/* The hint and edition that were on screen at the time. */}
      {entry.hint && <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1, mt: 0.5 }}>
        <StrengthChip strength={entry.hint.strength} />
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          <Link href={entry.hint.url} target="_blank" rel="noopener noreferrer">{entry.hint.source_title}</Link>, {entry.hint.edition}
        </Typography>
      </Box>}
    </Box>
  );
}

// ========== DECISION LOG ==========
// Newest first. Nobody can change an entry; saving a setting again adds one.
export default function DecisionLog({ teamId }: { teamId: number }) {
  const { user } = useAuth();
  const [entries, setEntries] = useState<TeamDecision[]>();
  const [next, setNext] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const mounted = useRef(true);

  const load = useCallback(async (beforeId?: number) => {
    setBusy(true);
    setError('');
    try {
      const { data } = await teamSetupApi.decisions(teamId, beforeId);
      if (!mounted.current) return;
      setEntries((current) => (beforeId ? [...(current ?? []), ...data.entries] : data.entries));
      setNext(data.next_before_id);
    } catch (err) {
      if (mounted.current) setError(getErrorMessage(err, 'Could not load the decisions.'));
    } finally {
      if (mounted.current) setBusy(false);
    }
  }, [teamId]);

  useEffect(() => {
    mounted.current = true;
    void load();
    return () => { mounted.current = false; };
  }, [load]);

  return (
    <Stack spacing={1}>
      {error && <Alert severity="error">{error}</Alert>}
      {!entries && !error && <CircularProgress aria-label="Loading decisions" />}
      {entries && !entries.length && <Typography sx={{
        color: "text.secondary"
      }}>No decisions recorded.</Typography>}
      {entries && entries.length > 0 && <Stack component="ul" sx={stripedRows}>
        {entries.map((entry) => <DecisionRow key={entry.id} entry={entry} preferUtc={user?.prefer_utc} />)}
      </Stack>}
      {next !== null && <Box><Button disabled={busy} onClick={() => void load(next)} sx={{ minHeight: 44 }}
        startIcon={busy ? <CircularProgress size={20} /> : undefined}>Show older</Button></Box>}
    </Stack>
  );
}
