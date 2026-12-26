import { useRef, useState } from 'react';
import { Box, Button, Stack, TextField, Typography } from '@mui/material';
import { teamApi, type TeamChangeCreate, type TeamChangeResponse, type TeamMemberResponse, type TeamStage } from '../../services/api';
import { CHANGE_FIELD_LABELS, memberError, proposedChangeLabel, STAGE_LABELS, MAX_UNIT_NUMBER } from '../../utils/teams';
import MemberDialog from './MemberDialog';
import { MemberSelect } from './MemberFields';

type Field = TeamChangeCreate['field'];

// Stage changes a member may ask for. Historical is left out: it needs a disposition and a date,
// which only staff record.
const REQUESTABLE_STAGES = Object.fromEntries(Object.entries(STAGE_LABELS).filter(([stage]) => stage !== 'historical' && stage !== 'external'));

const BUTTON_LABELS: Record<Field, string> = {
  stage: 'Request a status change', title: 'Request a title', unit_number: 'Request a unit number',
};

function RequestDialog({ field, teamId, memberId, onClose, onDone }: {
  field: Field; teamId: number; memberId: number; onClose: () => void; onDone: () => void;
}) {
  const [value, setValue] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const working = useRef(false);
  const number = Number(value);
  // A blank unit number asks staff to issue the next one.
  const valid = field === 'unit_number' ? value === '' || (Number.isInteger(number) && number >= 1 && number <= MAX_UNIT_NUMBER) : value.trim() !== '';

  const send = async () => {
    if (working.current) return;
    working.current = true;
    setBusy(true); setError('');
    try {
      const proposed = field === 'unit_number' ? (value === '' ? null : number) : field === 'stage' ? { stage: value } : { title: value.trim() };
      await teamApi.requestChange(teamId, memberId, { field, proposed, note: note.trim() || null });
      onDone();
    } catch (err) {
      setError(memberError(err, 'Could not send the request.').message);
    } finally {
      working.current = false;
      setBusy(false);
    }
  };

  return (
    <MemberDialog title={BUTTON_LABELS[field]} action="Send request" busy={busy} error={error} disabled={!valid} onClose={onClose} onSubmit={send}>
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>Team staff review this before it changes.</Typography>
      {field === 'stage' && <MemberSelect label="New status" choices={REQUESTABLE_STAGES} value={value} required disabled={busy}
        onChange={(event) => setValue(event.target.value as TeamStage)} />}
      {field === 'title' && <TextField label="Title" required fullWidth value={value} disabled={busy} onChange={(event) => setValue(event.target.value)} slotProps={{
        htmlInput: { maxLength: 60 }
      }} />}
      {field === 'unit_number' && <TextField label="Unit number" type="number" fullWidth value={value} disabled={busy} helperText="Leave blank to ask for the next number."
        onChange={(event) => setValue(event.target.value)} slotProps={{
        htmlInput: { min: 1, max: MAX_UNIT_NUMBER, step: 1 }
      }} />}
      <TextField label="Note for staff" fullWidth multiline minRows={2} value={note} disabled={busy} onChange={(event) => setNote(event.target.value)} slotProps={{
        htmlInput: { maxLength: 4000 }
      }} />
    </MemberDialog>
  );
}

// ========== CHANGE REQUESTS ON A MEMBER'S OWN RECORD ==========
// Stage, titles and the unit number change only after staff review. The member asks here and
// can withdraw a request that is still waiting. Anyone who may see requests sees the waiting list.
export default function MemberRequests({ teamId, member, onChanged }: {
  teamId: number; member: TeamMemberResponse; onChanged: () => void;
}) {
  const [field, setField] = useState<Field | null>(null);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState<number | null>(null);
  const canRequest = member.actions.request_change;
  const waiting: TeamChangeResponse[] = member.change_requests ?? [];
  if (!canRequest && !waiting.length) return null;

  const withdraw = async (request: TeamChangeResponse) => {
    setBusyId(request.id); setError('');
    try {
      await teamApi.withdrawChange(teamId, member.id, request.id);
      onChanged();
    } catch (err) {
      setError(memberError(err, 'Could not withdraw the request.').message);
      onChanged();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <Stack spacing={1} component="section" aria-label="Changes for review">
      <Typography variant="h6" component="h2">Changes for review</Typography>
      {waiting.map((request) => <Stack
        key={request.id}
        direction="row"
        spacing={1}
        sx={{
          alignItems: "center",
          justifyContent: "space-between"
        }}>
        <Box sx={{ overflowWrap: 'anywhere' }}>
          <Typography>Waiting for review: {CHANGE_FIELD_LABELS[request.field as Field] ?? request.field} to {proposedChangeLabel(request)}</Typography>
          {request.note && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{request.note}</Typography>}
        </Box>
        {canRequest && <Button variant="outlined" disabled={busyId !== null} sx={{ minHeight: 44, flexShrink: 0 }} onClick={() => withdraw(request)}>Withdraw</Button>}
      </Stack>)}
      {error && <Typography color="error" variant="body2">{error}</Typography>}
      {canRequest && <Stack direction="row" useFlexGap spacing={1} sx={{
        flexWrap: "wrap"
      }}>
        {(Object.keys(BUTTON_LABELS) as Field[]).map((key) => <Button key={key} variant="outlined" sx={{ minHeight: 44 }} onClick={() => setField(key)}>{BUTTON_LABELS[key]}</Button>)}
      </Stack>}
      {field && <RequestDialog field={field} teamId={teamId} memberId={member.id} onClose={() => setField(null)} onDone={() => { setField(null); onChanged(); }} />}
    </Stack>
  );
}
