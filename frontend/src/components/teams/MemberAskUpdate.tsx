import { useState } from 'react';
import { Alert, Box, Button, Stack, Typography } from '@mui/material';
import { useAuth } from '../../contexts/AuthContext';
import type { TeamMemberResponse } from '../../services/api';
import { askedText } from '../../utils/teamAskUpdate';
import AskUpdateDialog from './AskUpdateDialog';

// ========== ASK ONE MEMBER WITH AN ACCOUNT TO CHECK THEIR RECORD ==========
// A record without an account has the Invite button instead (MemberInvites.tsx).
export default function MemberAskUpdate({ teamId, member, onChanged }: { teamId: number; member: TeamMemberResponse; onChanged: () => void }) {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState(false);
  const asked = askedText(member, user?.prefer_utc);
  return (
    <Stack spacing={1}>
      <Typography variant="subtitle1" component="h3">Record check</Typography>
      {sent ? <Alert severity="success">Sending the email.</Alert>
        : asked && <Typography variant="body2" sx={{ color: 'text.secondary' }}>{asked}{member.update_ask_status === 'waiting' ? '. Not confirmed since.' : ''}</Typography>}
      <Box><Button variant="outlined" sx={{ minHeight: 44 }} onClick={() => setOpen(true)}>Ask to update</Button></Box>
      {open && <AskUpdateDialog teamId={teamId} memberIds={[member.id]} nameFor={() => member.name || 'This member'} onClose={() => setOpen(false)}
        onSent={() => { setOpen(false); setSent(true); onChanged(); }} />}
    </Stack>
  );
}
