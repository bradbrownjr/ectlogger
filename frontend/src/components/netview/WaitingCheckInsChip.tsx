import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Divider, Stack, Typography,
} from '@mui/material';
import CloudOffIcon from '@mui/icons-material/CloudOff';
import { useAuth } from '../../contexts/AuthContext';
import { fieldLabel } from '../../utils/checkInFields';
import {
  QUEUE_CHANGED_EVENT, QUEUE_SEND_EVENT, QUEUE_SENT_EVENT, QueuedCheckIn, queuedCheckIns, removeEntry, retryEntry,
} from '../../utils/checkInQueue';
import { formatTime } from '../../utils/dateUtils';
import { getStatusLabel } from './checkInStatusHelpers';

interface WaitingCheckInsChipProps {
  netId: number;
  fieldDefinitions?: { name: string; label?: string | null }[];
  // Entries of this net reached the log: read the list again. The live
  // connection may come back after they were sent.
  onSent: () => void;
}

const FIELD_NAMES: Record<string, string> = {
  status: 'Status', topic_response: 'Topic answer', poll_response: 'Poll answer',
  radio_placement: 'Radio setup', radio_model: 'Radio',
};

// ========== CHECK-INS WAITING ON THIS DEVICE ==========
// A chip on the net page while check-ins typed on this device wait for a
// connection, or need a look because the server refused them or already had
// the station with other details. Opens the list. Draws nothing otherwise.
const WaitingCheckInsChip: React.FC<WaitingCheckInsChipProps> = ({ netId, fieldDefinitions, onSent }) => {
  const { user } = useAuth();
  const userId = user?.id;
  const [entries, setEntries] = useState<QueuedCheckIn[]>(() => queuedCheckIns(userId, netId));
  const [open, setOpen] = useState(false);
  const onSentRef = useRef(onSent);
  onSentRef.current = onSent;

  const read = useCallback(() => setEntries(queuedCheckIns(userId, netId)), [userId, netId]);
  useEffect(() => {
    read();
    const sent = (event: Event) => {
      if ((event as CustomEvent).detail?.netIds?.includes(netId)) onSentRef.current();
    };
    window.addEventListener(QUEUE_CHANGED_EVENT, read);
    window.addEventListener('storage', read);
    window.addEventListener(QUEUE_SENT_EVENT, sent);
    return () => {
      window.removeEventListener(QUEUE_CHANGED_EVENT, read);
      window.removeEventListener('storage', read);
      window.removeEventListener(QUEUE_SENT_EVENT, sent);
    };
  }, [read, netId]);

  // Nothing left to list: closed, so the next entry doesn't open it by itself
  const empty = entries.length === 0;
  useEffect(() => { if (empty) setOpen(false); }, [empty]);
  if (empty) return null;

  const waiting = entries.filter((entry) => entry.state === 'waiting');
  const refused = entries.filter((entry) => entry.state === 'refused');
  const differs = entries.filter((entry) => entry.state === 'differs');
  const review = refused.length + differs.length;
  const label = [waiting.length && `${waiting.length} waiting to send`, review && `${review} to review`]
    .filter(Boolean).join(', ');

  const valueOf = (field: string, value: string) => (field === 'status' ? getStatusLabel(value) : value);

  const row = (entry: QueuedCheckIn, detail: React.ReactNode, buttons: React.ReactNode) => (
    <Box key={entry.id} sx={{ py: 1, display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1 }}>
      <Box sx={{ flex: '1 1 200px', minWidth: 0 }}>
        <Typography variant="body2">
          <strong>{entry.data.callsign}</strong>
          {entry.data.name ? ` ${entry.data.name}` : ''}
          {`, entered ${formatTime(new Date(entry.enteredAt).toISOString(), user?.prefer_utc || false)}`}
        </Typography>
        {detail}
      </Box>
      <Stack direction="row" spacing={1}>{buttons}</Stack>
    </Box>
  );
  const discard = (entry: QueuedCheckIn) => (
    <Button size="small" color="error" onClick={() => removeEntry(entry.id)}
      aria-label={`Discard ${entry.data.callsign}`}>Discard</Button>
  );
  const section = (title: string, note: string, rows: React.ReactNode) => (
    <Box component="section" sx={{ mb: 2 }}>
      <Typography variant="subtitle2" component="h3">{title}</Typography>
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{note}</Typography>
      <Stack divider={<Divider flexItem />}>{rows}</Stack>
    </Box>
  );

  return (
    <>
      <Chip
        icon={<CloudOffIcon />}
        label={label}
        size="small"
        color={review ? 'error' : 'warning'}
        onClick={() => setOpen(true)}
        aria-haspopup="dialog"
        sx={{
          position: 'relative',
          // 24 px chip + 10 px above and below = 44 px target
          '&::after': { content: '""', position: 'absolute', top: -10, bottom: -10, left: 0, right: 0 },
        }}
      />
      <Dialog open={open} onClose={() => setOpen(false)} fullWidth maxWidth="sm">
        <DialogTitle>Check-ins on this device</DialogTitle>
        <DialogContent>
          {/* Shows while the server can't be reached */}
          {waiting.length > 0 && section(
            'Waiting to send', 'They send themselves when the connection returns.',
            waiting.map((entry) => row(entry, null, discard(entry))),
          )}
          {/* Shows when the server refused an entry */}
          {refused.length > 0 && section(
            'Not logged', 'The reason is with each one.',
            refused.map((entry) => row(
              entry,
              <Typography variant="body2" color="error">{entry.reason}</Typography>,
              <>
                <Button size="small" onClick={() => retryEntry(entry)} aria-label={`Retry ${entry.data.callsign}`}>Retry</Button>
                {discard(entry)}
              </>,
            )),
          )}
          {/* Shows when somebody else had logged the station with other details */}
          {differs.length > 0 && section(
            'Already logged, with other details', 'The log kept what it had. Edit the check-in if yours is right.',
            differs.map((entry) => row(
              entry,
              entry.differences?.map(({ field, logged, entered }) => (
                <Typography key={field} variant="body2">
                  {`${FIELD_NAMES[field] || fieldLabel(fieldDefinitions, field)}: the log has "${valueOf(field, logged)}", you entered "${valueOf(field, entered)}"`}
                </Typography>
              )),
              <Button size="small" onClick={() => removeEntry(entry.id)} aria-label={`Done with ${entry.data.callsign}`}>Done</Button>,
            )),
          )}
        </DialogContent>
        <DialogActions>
          {waiting.length > 0 && (
            <Button onClick={() => window.dispatchEvent(new CustomEvent(QUEUE_SEND_EVENT))}>Send now</Button>
          )}
          <Button onClick={() => setOpen(false)}>Close</Button>
        </DialogActions>
      </Dialog>
    </>
  );
};

export default WaitingCheckInsChip;
