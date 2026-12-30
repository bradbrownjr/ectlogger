import { useRef, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import axios from 'axios';
import { Box, Button, Link, Stack, Typography } from '@mui/material';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, type TeamMemberInviteSummary, type TeamMemberResponse } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatDate } from '../../utils/dateUtils';
import { CLAIMS_SECTION_ID, inviteStatusMessage } from '../../utils/teamInvites';
import Sensitive, { SensitiveText, SensitiveTextField } from '../shared/Sensitive';
import MemberDialog from './MemberDialog';

const touchTarget = { minHeight: 44 };

// ========== ACCOUNT ROW FOR MANAGED, UNLINKED RECORDS ==========
export default function MemberInvites({ teamId, member, onChanged }: {
  teamId: number;
  member: TeamMemberResponse;
  onChanged: (invite?: TeamMemberInviteSummary) => void;
}) {
  const { user } = useAuth();
  const [dialog, setDialog] = useState<'send' | 'revoke'>();
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const working = useRef(false);
  const { invite } = member;

  const openSend = () => {
    setEmail(member.email ?? '');
    setError('');
    setDialog('send');
  };
  const close = () => setDialog(undefined);
  const submit = async (action: () => Promise<{ data: TeamMemberInviteSummary }>, fallback: string) => {
    if (working.current) return;
    working.current = true;
    setBusy(true);
    setError('');
    try {
      const { data } = await action();
      close();
      onChanged(data);
    } catch (err) {
      setError(getErrorMessage(err, fallback));
      if (axios.isAxiosError(err) && err.response?.status === 409) onChanged();
    } finally {
      working.current = false;
      setBusy(false);
    }
  };

  return (
    <Stack spacing={1} sx={{ overflowWrap: 'anywhere' }}>
      <Typography variant="subtitle1" component="h3">Account</Typography>
      {/* ========== INVITE ACTIONS BY STATUS ========== */}
      {invite?.status === 'open' && <>
        <Typography>
          Invite sent to <Sensitive kind="email" value={invite.email} /> on {formatDate(invite.sent_at, user?.prefer_utc)}.
          {' '}Expires {formatDate(invite.expires_at, user?.prefer_utc)}.
        </Typography>
        <Stack direction="row" spacing={1} useFlexGap sx={{
          flexWrap: "wrap"
        }}>
          <Button variant="outlined" color="error" sx={touchTarget} onClick={() => { setError(''); setDialog('revoke'); }}>Revoke</Button>
          <Button variant="outlined" sx={touchTarget} onClick={openSend}>Send again</Button>
        </Stack>
      </>}
      {invite?.status === 'held' && <Typography>
        Waiting for review.{' '}
        <Link component={RouterLink} to={`/teams/${teamId}/roster#${CLAIMS_SECTION_ID}`}>Accounts to confirm</Link>
      </Typography>}
      {invite?.status === 'used' && <Typography>{inviteStatusMessage('used')}</Typography>}
      {(!invite || invite.status === 'expired' || invite.status === 'revoked' || invite.status === 'declined') &&
        <Box><Button variant="outlined" sx={touchTarget} onClick={openSend}>Invite</Button></Box>}

      {/* ========== SEND AND REVOKE DIALOGS ========== */}
      {dialog === 'send' && <MemberDialog title="Invite to the team" action="Send invite" color="success"
        busy={busy} disabled={!email.trim()} error={error && <SensitiveText text={error} />} onClose={close}
        onSubmit={() => submit(() => teamApi.sendInvite(teamId, member.id, email.trim()), 'Could not send the invite.')}>
        <SensitiveTextField kind="email" label="Email" type="email" value={email} disabled={busy}
          onChange={(event) => setEmail(event.target.value)} slotProps={{ htmlInput: { maxLength: 255 } }}
          helperText="We'll email a link that works once and expires in 14 days. Replies go to you." />
      </MemberDialog>}
      {dialog === 'revoke' && <MemberDialog title="Revoke this invite?" action="Revoke" color="error"
        busy={busy} disabled={invite?.status !== 'open'} error={error && <SensitiveText text={error} />} onClose={close}
        onSubmit={() => {
          if (invite?.status === 'open') void submit(() => teamApi.revokeInvite(teamId, member.id, invite.id), 'Could not revoke the invite.');
        }}>
        <Typography>The link in the email will stop working.</Typography>
      </MemberDialog>}
    </Stack>
  );
}
