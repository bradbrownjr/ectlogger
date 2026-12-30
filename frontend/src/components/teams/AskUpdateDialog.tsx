import { useEffect, useRef, useState } from 'react';
import { Box, CircularProgress, Typography } from '@mui/material';
import { teamApi, type TeamAskUpdateResult } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { askLines, emailsText, skippedGroups } from '../../utils/teamAskUpdate';
import Sensitive from '../shared/Sensitive';
import MemberDialog from './MemberDialog';

// ========== ASK MEMBERS TO UPDATE THEIR RECORDS ==========
// Asks the server who would get what before anything is sent, so the lead sees who is left out and why.
export default function AskUpdateDialog({ teamId, memberIds, nameFor, onClose, onSent }: {
  teamId: number;
  memberIds: number[];
  nameFor: (membershipId: number) => string;
  onClose: () => void;
  onSent: (result: TeamAskUpdateResult) => void;
}) {
  const [preview, setPreview] = useState<TeamAskUpdateResult>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const working = useRef(false);
  const key = memberIds.join(',');

  useEffect(() => {
    let active = true;
    teamApi.askUpdate(teamId, key.split(',').map(Number), false).then(({ data }) => { if (active) setPreview(data); })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not check who can be asked.')); });
    return () => { active = false; };
  }, [teamId, key]);

  const count = preview ? preview.invites + preview.asks : 0;
  const send = async () => {
    if (working.current) return;
    working.current = true;
    setBusy(true); setError('');
    try {
      const { data } = await teamApi.askUpdate(teamId, memberIds, true);
      onSent(data);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not send the emails.'));
      setBusy(false);
    } finally { working.current = false; }
  };

  return (
    <MemberDialog title="Ask to update" action={count ? `Send ${emailsText(count)}` : 'Send'} color="success" maxWidth="sm"
      busy={busy} disabled={!count} error={error} onClose={onClose} onSubmit={() => void send()}>
      {!preview && !error && <CircularProgress size={24} aria-label="Checking who can be asked" />}
      {preview && <>
        {askLines(preview).map((line) => <Typography key={line}>{line}</Typography>)}
        {!count && <Typography>Nobody here can be emailed.</Typography>}
        {/* ========== LEFT OUT ========== */}
        {preview.skipped.length > 0 && <Box>
          <Typography variant="subtitle2" component="h3">Not emailed ({preview.skipped.length})</Typography>
          {skippedGroups(preview.skipped, nameFor).map((group) => <Typography key={group.reason} variant="body2" sx={{ color: 'text.secondary', mt: 0.5 }}>
            {group.label}: {group.names.join(', ')}
          </Typography>)}
        </Box>}
        {count > 0 && <Typography variant="body2" sx={{ color: 'text.secondary' }}>
          Each email shows your name and the team's. Replies go to <Sensitive kind="email" value={preview.reply_to} />.
        </Typography>}
      </>}
    </MemberDialog>
  );
}
