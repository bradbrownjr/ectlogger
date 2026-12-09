import { useCallback, useEffect, useRef, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import {
  Box, Button, Card, CardContent, CircularProgress, Stack, Table, TableBody, TableCell, TableContainer, TableHead,
  TableRow, Typography,
} from '@mui/material';
import { useAuth } from '../../../contexts/AuthContext';
import { teamApi, type TeamHistoryEntry } from '../../../services/api';
import { getErrorMessage } from '../../../utils/apiErrors';
import { formatDateTime } from '../../../utils/dateUtils';
import { describeTeamHistory } from '../../../utils/teamHistory';
import { SensitiveText } from '../../shared/Sensitive';
import TeamError from '../TeamError';

const PAGE_SIZE = 50;

// The record a row is about, linked to its page while the record exists.
function MemberCell({ teamId, member }: { teamId: number; member: TeamHistoryEntry['member'] }) {
  if (!member) return null;
  const label = [member.name, member.callsign].filter(Boolean).join(' · ') || 'Unnamed';
  if (member.id == null) return <>{label}</>;
  return <Button component={RouterLink} to={`/teams/${teamId}/members/${member.id}`}
    sx={{ minHeight: 44, textTransform: 'none', textAlign: 'left', justifyContent: 'flex-start', minWidth: 0 }}>
    {label}
  </Button>;
}

// The actor's label is a callsign, or an email address when the account has no callsign.
const who = (entry: TeamHistoryEntry) => entry.actor_label ? <SensitiveText text={entry.actor_label} /> : <>Not recorded</>;

// ========== TEAM HISTORY ==========
// Newest first, fifty at a time. The team's history is kept for the life of the team,
// so this only ever grows; there is nothing to filter or delete here.
export default function HistoryTab({ teamId }: { teamId: number }) {
  const { user } = useAuth();
  const [entries, setEntries] = useState<TeamHistoryEntry[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const requests = useRef(0);

  // Load the first page, or the page before `before`. A reply from an older request is ignored.
  const load = useCallback((before?: number) => {
    const request = ++requests.current;
    setLoading(true);
    setError('');
    teamApi.history(teamId, { limit: PAGE_SIZE, ...(before ? { before_id: before } : {}) }).then(({ data }) => {
      if (request !== requests.current) return;
      setEntries((current) => before ? [...current, ...data.entries] : data.entries);
      setNext(data.next_before_id);
    }).catch((err) => {
      if (request === requests.current) setError(getErrorMessage(err, 'Could not load the history.'));
    }).finally(() => {
      if (request === requests.current) setLoading(false);
    });
  }, [teamId]);

  useEffect(() => { load(); return () => { requests.current += 1; }; }, [load]);

  const when = (entry: TeamHistoryEntry) => formatDateTime(entry.created_at, user?.prefer_utc);

  return <Stack spacing={2}>
    {error && <TeamError message={error} />}
    {/* Empty states always have a message. */}
    {!loading && !error && entries.length === 0 && <Typography color="text.secondary">Nothing has been recorded yet.</Typography>}

    {entries.length > 0 && <>
      {/* ========== HISTORY LIST 1: Table (md and wider) ========== */}
      <TableContainer sx={{ display: { xs: 'none', md: 'block' } }}>
        <Table size="small" aria-label="Team history">
          <TableHead><TableRow>
            <TableCell>When</TableCell>
            <TableCell>Who</TableCell>
            <TableCell>What</TableCell>
            <TableCell>Member</TableCell>
          </TableRow></TableHead>
          <TableBody>{entries.map((entry) => <TableRow key={entry.id} hover>
            <TableCell sx={{ whiteSpace: 'nowrap' }}>{when(entry)}</TableCell>
            <TableCell sx={{ whiteSpace: 'nowrap' }}>{who(entry)}</TableCell>
            <TableCell sx={{ overflowWrap: 'anywhere' }}>{describeTeamHistory(entry)}</TableCell>
            <TableCell sx={{ overflowWrap: 'anywhere', minWidth: 180 }}><MemberCell teamId={teamId} member={entry.member} /></TableCell>
          </TableRow>)}</TableBody>
        </Table>
      </TableContainer>

      {/* ========== HISTORY LIST 2: Stacked cards (below md) ========== */}
      <Stack spacing={1} component="ul" aria-label="Team history" sx={{ display: { xs: 'flex', md: 'none' }, listStyle: 'none', m: 0, p: 0 }}>
        {entries.map((entry) => <Card key={entry.id} variant="outlined" component="li">
          <CardContent sx={{ overflowWrap: 'anywhere' }}>
            <Typography variant="body2" color="text.secondary">{when(entry)}</Typography>
            <Typography>{describeTeamHistory(entry)}</Typography>
            <Typography variant="body2" color="text.secondary">{who(entry)}</Typography>
            {entry.member && <Box><MemberCell teamId={teamId} member={entry.member} /></Box>}
          </CardContent>
        </Card>)}
      </Stack>
    </>}

    {loading && <Box sx={{ display: 'flex', justifyContent: 'center' }}><CircularProgress aria-label="Loading history" /></Box>}
    {/* Shows while an older page exists. */}
    {next != null && !loading && <Box><Button variant="outlined" color="inherit" sx={{ minHeight: 44 }} onClick={() => load(next)}>Load more</Button></Box>}
  </Stack>;
}
