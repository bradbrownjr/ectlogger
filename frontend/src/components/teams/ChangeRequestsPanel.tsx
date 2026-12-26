import { useRef, useState } from 'react';
import axios from 'axios';
import { Box, Button, Paper, Stack, Typography } from '@mui/material';
import { teamApi, type TeamChangeResponse } from '../../services/api';
import { CHANGE_FIELD_LABELS, memberError, proposedChangeLabel, STALE_MEMBER_MESSAGE } from '../../utils/teams';
import MemberDialog from './MemberDialog';
import TitleLink from '../shared/TitleLink';
import TeamError from './TeamError';

// ========== PENDING CHANGE REQUESTS (STAFF) ==========
// Members ask staff to change their stage, a title or their unit number. Staff approve
// or decline each one here. Shown only when GET /teams/{id}/change-requests returned any.
export default function ChangeRequestsPanel({ teamId, requests, nameFor, versionFor, onChanged }: {
  teamId: number;
  requests: TeamChangeResponse[];
  nameFor: (membershipId: number) => string;
  /** The member's current record version, from the roster row. */
  versionFor: (membershipId: number) => number | null | undefined;
  /** Called after any decision, and by the stale-record Reload button, so the page reloads. */
  onChanged: () => void;
}) {
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [declining, setDeclining] = useState<TeamChangeResponse | null>(null);
  const working = useRef(false);
  // Fetch the current requests and records, and clear the stale-record message.
  const reload = () => { setError(''); setDeclining(null); onChanged(); };

  const run = async (request: TeamChangeResponse, action: () => Promise<unknown>, fallback: string) => {
    if (working.current) return false;
    working.current = true;
    setBusyId(request.id);
    setError('');
    try {
      await action();
      onChanged();
      return true;
    } catch (err) {
      const { message } = memberError(err, fallback);
      setError(message);
      // A stale record offers Reload. Any other conflict (already decided) means the list is out of date, so refresh it.
      if (message !== STALE_MEMBER_MESSAGE && axios.isAxiosError(err) && err.response?.status === 409) onChanged();
      return false;
    } finally {
      working.current = false;
      setBusyId(null);
    }
  };

  // Approve sends the record version the roster row carries, so a record that changed since the
  // page loaded is refused with the stale-record message.
  const approve = (request: TeamChangeResponse) => run(request, async () => {
    const version = versionFor(request.membership_id);
    if (version == null) throw new Error('Missing version');
    await teamApi.approveChange(teamId, request.membership_id, request.id, { version });
  }, 'Could not approve the change.');

  const decline = async (request: TeamChangeResponse) => {
    if (await run(request, () => teamApi.declineChange(teamId, request.membership_id, request.id), 'Could not decline the change.')) {
      setDeclining(null);
    }
  };

  return (
    <Paper variant="outlined" component="section" aria-label="Changes waiting" sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="h6" component="h2" sx={{ mb: 1 }}>
        {requests.length} {requests.length === 1 ? 'change' : 'changes'} waiting
      </Typography>
      {error && <TeamError message={error} onReload={reload} sx={{ mb: 1 }} />}
      <Stack spacing={1.5} divider={<Box sx={{ borderTop: 1, borderColor: 'divider' }} />}>
        {requests.map((request) => (
          <Stack
            key={request.id}
            direction={{ xs: 'column', sm: 'row' }}
            spacing={1}
            sx={{
              alignItems: { sm: 'center' },
              justifyContent: "space-between"
            }}>
            <Box sx={{ overflowWrap: 'anywhere' }}>
              <Typography><TitleLink to={`/teams/${teamId}/members/${request.membership_id}`}>{nameFor(request.membership_id)}</TitleLink></Typography>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>
                {CHANGE_FIELD_LABELS[request.field as keyof typeof CHANGE_FIELD_LABELS] ?? request.field}: {proposedChangeLabel(request)}
              </Typography>
              {request.note && <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>Note: {request.note}</Typography>}
            </Box>
            <Stack direction="row" spacing={1} sx={{
              flexShrink: 0
            }}>
              <Button variant="outlined" color="inherit" disabled={busyId !== null} onClick={() => setDeclining(request)} sx={{ minHeight: 44 }}>Decline</Button>
              <Button variant="contained" disabled={busyId !== null} onClick={() => approve(request)} sx={{ minHeight: 44 }}>Approve</Button>
            </Stack>
          </Stack>
        ))}
      </Stack>
      {/* Declining asks first: the member has to ask again, and the API has no place for a note. */}
      {declining && <MemberDialog title="Decline this change?" action="Decline" color="error" busy={busyId !== null} error={error} onReload={reload}
        onClose={() => setDeclining(null)} onSubmit={() => decline(declining)}>
        <Typography>
          {nameFor(declining.membership_id)} asked for {CHANGE_FIELD_LABELS[declining.field as keyof typeof CHANGE_FIELD_LABELS]?.toLowerCase() ?? declining.field}
          {' '}to change to {proposedChangeLabel(declining)}. They will have to ask again.
        </Typography>
      </MemberDialog>}
    </Paper>
  );
}
