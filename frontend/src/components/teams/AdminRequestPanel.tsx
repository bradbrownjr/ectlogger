import { useEffect, useState } from 'react';
import { Alert, Autocomplete, Box, Button, Paper, Stack, TextField, Typography } from '@mui/material';
import MemberDialog from './MemberDialog';
import { useManagementMutation } from './manage/managementRequests';
import { recordDate } from './MemberFields';
import { teamAdminRequestApi, type AdminRequest, type AdminRequestState } from '../../services/teamAdminRequests';
import type { TeamLibraryPerson } from '../../services/api';
import { libraryPersonLabel } from '../../utils/teamLibrary';

const touch = { minHeight: 44 } as const;
const nameOf = (person: TeamLibraryPerson) => libraryPersonLabel(person) || 'Unnamed member';

// ========== ASK ==========
function AskDialog({ teamId, people, onClose, onSaved }: { teamId: number; people: TeamLibraryPerson[]; onClose: () => void; onSaved: () => void }) {
  const [person, setPerson] = useState<TeamLibraryPerson | null>(null);
  const [reason, setReason] = useState('');
  const { busy, error, run } = useManagementMutation();
  return (
    <MemberDialog title="Request a new administrator" action="Send" busy={Boolean(busy)} error={error} disabled={!person || !reason.trim()}
      onClose={onClose} onReload={onSaved} onSubmit={() => person && void run('ask', 'Could not send the request.', async () => {
        await teamAdminRequestApi.ask(teamId, person.membership_id, reason.trim());
        onSaved();
      })}>
      <Typography variant="body2">
        For when this team&apos;s administrators can&apos;t act. They have 7 days to answer. After that, or sooner if it can&apos;t wait,
        a site administrator can approve it. Nobody loses a permission.
      </Typography>
      <Autocomplete options={people} value={person} disabled={Boolean(busy)} getOptionLabel={nameOf} getOptionKey={(option) => option.membership_id}
        isOptionEqualToValue={(a, b) => a.membership_id === b.membership_id} noOptionsText="No one else on the team has an account."
        onChange={(_, next) => setPerson(next)} renderInput={(params) => <TextField {...params} label="Who should it be?" required />} />
      <TextField label="Reason" required multiline minRows={2} value={reason} disabled={Boolean(busy)} placeholder="Our EC hasn't been reachable since November"
        onChange={(event) => setReason(event.target.value)} helperText="The team and the site's administrators can read this. Leave out medical details."
        slotProps={{
          htmlInput: { maxLength: 500 }
        }} />
    </MemberDialog>
  );
}

// ========== APPROVE ==========
function ApproveDialog({ request, onClose, onSaved }: { request: AdminRequest; onClose: () => void; onSaved: () => void }) {
  const [reason, setReason] = useState('');
  const { busy, error, run } = useManagementMutation();
  const early = request.needs_early_reason;
  return (
    <MemberDialog title={`Make ${nameOf(request.person)} an administrator?`} action="Approve" busy={Boolean(busy)} error={error} disabled={early && !reason.trim()}
      onClose={onClose} onReload={onSaved} onSubmit={() => void run('approve', 'Could not approve the request.', async () => {
        await teamAdminRequestApi.approve(request, early ? reason.trim() : null);
        onSaved();
      })}>
      <Typography>They will be able to manage everything in {request.team_name}. Nobody else&apos;s permissions change.</Typography>
      {/* Shows for a site administrator while the team's own still have time to answer. */}
      {early && request.waits_until && <>
        <Alert severity="warning">The team&apos;s administrators have until {recordDate(request.waits_until)} to answer.</Alert>
        <TextField label="Why it can't wait" required multiline minRows={2} value={reason} disabled={Boolean(busy)} placeholder="Silent key, confirmed by the SEC"
          helperText="Kept in the team's history and the activity log." onChange={(event) => setReason(event.target.value)} slotProps={{
          htmlInput: { maxLength: 500 }
        }} />
      </>}
    </MemberDialog>
  );
}

// ========== DECLINE OR WITHDRAW ==========
function EndDialog({ request, what, onClose, onSaved }: { request: AdminRequest; what: 'decline' | 'withdraw'; onClose: () => void; onSaved: () => void }) {
  const { busy, error, run } = useManagementMutation();
  const word = what === 'decline' ? 'Decline' : 'Withdraw';
  return <MemberDialog title={`${word} this request?`} action={word} color="error" busy={Boolean(busy)} error={error} onClose={onClose} onReload={onSaved}
    onSubmit={() => void run(what, 'Could not save that.', async () => { await teamAdminRequestApi.answer(request, what); onSaved(); })}>
    <Typography>{nameOf(request.person)} won&apos;t become an administrator.{what === 'decline' && request.requested_by && ` ${request.requested_by} is emailed.`}</Typography>
  </MemberDialog>;
}

// ========== ON THE TEAM PAGE ==========
// place "top": the request waiting for an answer, for everyone who may see it.
// place "bottom": the way to ask, for a member who isn't an administrator.
export function AdminRequestView({ request, onAct }: { request: AdminRequest; onAct: (what: 'approve' | 'decline' | 'withdraw') => void }) {
  return (
    <Paper component="section" aria-labelledby="admin-request" sx={{ p: { xs: 2, sm: 3 }, border: 2, borderColor: 'warning.main', overflowWrap: 'anywhere' }}>
      <Stack spacing={1}>
        <Typography id="admin-request" variant="h6" component="h2">Request for a new administrator</Typography>
        <Typography>{request.requested_by ?? 'A member'} asked for {nameOf(request.person)} on {recordDate(request.requested_at)}.</Typography>
        <Typography sx={{ whiteSpace: 'pre-wrap' }}>{request.reason}</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          {request.waits_until ? `The team's administrators have until ${recordDate(request.waits_until)} to answer. After that a site administrator can approve it.`
            : 'This team has no administrator who can sign in, so a site administrator can approve it now.'}
        </Typography>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
          {request.may_withdraw && <Button variant="outlined" color="inherit" sx={touch} onClick={() => onAct('withdraw')}>Withdraw</Button>}
          {request.may_decline && <Button variant="outlined" color="error" sx={touch} onClick={() => onAct('decline')}>Decline</Button>}
          {request.may_approve && <Button variant="contained" sx={touch} onClick={() => onAct('approve')}>Approve</Button>}
        </Box>
      </Stack>
    </Paper>
  );
}

export default function AdminRequestPanel({ teamId, state, place, onChanged }: { teamId: number; state: AdminRequestState | undefined; place: 'top' | 'bottom'; onChanged: () => void }) {
  const [open, setOpen] = useState<'ask' | 'approve' | 'decline' | 'withdraw'>();
  const pending = state?.pending;
  useEffect(() => { setOpen(undefined); }, [state]);
  const done = { onClose: () => setOpen(undefined), onSaved: onChanged };
  if (place === 'bottom') return state?.may_request ? <Box>
    <Button color="inherit" sx={touch} onClick={() => setOpen('ask')}>Request a new administrator</Button>
    {open === 'ask' && <AskDialog teamId={teamId} people={state.people} {...done} />}
  </Box> : null;
  return pending ? <>
    <AdminRequestView request={pending} onAct={setOpen} />
    {open === 'approve' && <ApproveDialog request={pending} {...done} />}
    {(open === 'decline' || open === 'withdraw') && <EndDialog request={pending} what={open} {...done} />}
  </> : null;
}
