import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Divider, Paper, Stack, Typography } from '@mui/material';
import { teamApi, type TeamHeldClaim } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatShortDateTime } from '../../utils/dateUtils';
import { CLAIMS_SECTION_ID } from '../../utils/teamInvites';
import Sensitive, { SensitiveText } from '../shared/Sensitive';
import MemberDialog from './MemberDialog';
import TitleLink from '../shared/TitleLink';

const touchTarget = { minHeight: 44 };

// ========== ACCOUNT LINKS TO REVIEW (ROSTER STAFF) ==========
export default function ClaimsPanel({ teamId, claims, preferUtc, onChanged }: {
  teamId: number;
  claims: TeamHeldClaim[];
  preferUtc?: boolean;
  onChanged: (inviteId: number) => void;
}) {
  const { hash } = useLocation();
  const section = useRef<HTMLElement>(null);
  const working = useRef(false);
  const [busyId, setBusyId] = useState<number>();
  const [declining, setDeclining] = useState<TeamHeldClaim>();
  const [error, setError] = useState('');
  // Several claims fold into one line; the member's own review link opens them.
  const [expanded, setExpanded] = useState(hash === `#${CLAIMS_SECTION_ID}`);
  const hasClaims = claims.length > 0;
  const showRows = claims.length === 1 || expanded;

  // The member's review link may arrive before the list has loaded.
  useEffect(() => {
    if (hasClaims && hash === `#${CLAIMS_SECTION_ID}`) section.current?.scrollIntoView();
  }, [hasClaims, hash]);

  const decide = async (claim: TeamHeldClaim, decision: 'approve' | 'decline') => {
    if (working.current) return;
    working.current = true;
    setBusyId(claim.invite_id);
    setError('');
    const submit = decision === 'approve' ? teamApi.approveClaim : teamApi.declineClaim;
    try {
      await submit(teamId, claim.invite_id, claim.version);
      setDeclining(undefined);
      onChanged(claim.invite_id);
    } catch (err) {
      setError(getErrorMessage(err, decision === 'approve' ? 'Could not approve the link.' : 'Could not decline the link.'));
      // A stale decision closes the dialog and refreshes the list under the API's message.
      if (axios.isAxiosError(err) && err.response?.status === 409) {
        setDeclining(undefined);
        onChanged(claim.invite_id);
      }
    } finally {
      working.current = false;
      setBusyId(undefined);
    }
  };

  // Keep a stale-decision message visible even when the refreshed queue is empty.
  if (!hasClaims) return error ? <Alert severity="error"><SensitiveText text={error} /></Alert> : null;

  return (
    <Paper ref={section} id={CLAIMS_SECTION_ID} variant="outlined" component="section" aria-label="Accounts to confirm"
      sx={{ p: { xs: 1.5, sm: 2 } }}>
      {/* One line with the count; shows a toggle when there is more than one claim. */}
      <Box sx={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 1, justifyContent: 'space-between', mb: showRows ? 1 : 0 }}>
        <Typography variant="h6" component="h2" sx={{ typography: 'subtitle1', fontWeight: 'bold' }}>
          {claims.length === 1 ? '1 account to confirm' : `${claims.length} accounts to confirm`}
        </Typography>
        {claims.length > 1 && <Button size="small" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>{expanded ? 'Hide' : 'Review'}</Button>}
      </Box>
      {error && !declining && <Alert severity="error" sx={{ mb: 1 }}><SensitiveText text={error} /></Alert>}
      {/* ========== HELD CLAIM ROWS ==========
          Narrow screens give each claim its own card with the actions below the details. */}
      {showRows && <Stack spacing={1.5} divider={<Divider sx={{ display: { xs: 'none', sm: 'block' } }} />}>
        {claims.map((claim) => {
          const record = [claim.record_name, claim.record_callsign].filter(Boolean).join(' · ');
          const claimant = [claim.claimant_callsign, claim.claimant_name].filter(Boolean).join(' ');
          return (
            <Stack
              key={claim.invite_id}
              direction={{ xs: 'column', sm: 'row' }}
              spacing={1}
              sx={{
                alignItems: { sm: 'center' },
                justifyContent: "space-between",
                border: { xs: 1, sm: 0 },
                borderColor: 'divider',
                borderRadius: 1,
                p: { xs: 1.5, sm: 0 }
              }}>
              <Box sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>
                <Typography><TitleLink to={`/teams/${teamId}/members/${claim.membership_id}`}>{record || `Record ${claim.membership_id}`}</TitleLink></Typography>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  Invite sent to <Sensitive kind="email" value={claim.invite_email} />
                </Typography>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  Signed in as {claimant && `${claimant}, `}<Sensitive kind="email" value={claim.claimant_email} />
                </Typography>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>Waiting since {formatShortDateTime(claim.held_at, preferUtc)}</Typography>
              </Box>
              <Stack
                direction="row"
                spacing={1}
                useFlexGap
                sx={{
                  flexWrap: "wrap",
                  flexShrink: 0
                }}>
                <Button variant="outlined" color="inherit" disabled={busyId !== undefined} sx={touchTarget}
                  onClick={() => { setError(''); setDeclining(claim); }}>Decline</Button>
                <Button variant="contained" disabled={busyId !== undefined} sx={touchTarget} onClick={() => decide(claim, 'approve')}
                  startIcon={busyId === claim.invite_id && !declining ? <CircularProgress size={20} /> : undefined}>Approve</Button>
              </Stack>
            </Stack>
          );
        })}
      </Stack>}
      {/* ========== DECLINE CONFIRMATION ========== */}
      {declining && <MemberDialog title="Decline this link?" action="Decline" color="error" busy={busyId !== undefined}
        error={error && <SensitiveText text={error} />} onClose={() => { setError(''); setDeclining(undefined); }}
        onSubmit={() => decide(declining, 'decline')}>
        <Typography>The record stays without an account, and you can send a new invite.</Typography>
      </MemberDialog>}
    </Paper>
  );
}
