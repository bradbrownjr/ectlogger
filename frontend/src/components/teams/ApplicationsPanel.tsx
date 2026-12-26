import { useEffect, useId, useState } from 'react';
import {
  Alert, Autocomplete, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle,
  Divider, MenuItem, Pagination, Stack, TextField, Typography,
} from '@mui/material';
import {
  teamApi, type TeamApplicationApprove, type TeamApplicationResponse, type TeamApplicationSummary, type TeamMemberResponse,
} from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatDate } from '../../utils/dateUtils';
import { APPLICATION_SECTIONS, applicationSectionChips, NEXT_STEPS, STAGE_LABELS } from '../../utils/teams';
import AdminFilterBar from '../admin/AdminFilterBar';
import { SensitiveText } from '../shared/Sensitive';
import ApplicationAnswer from './ApplicationAnswer';
import TeamError from './TeamError';
import TitleLink from '../shared/TitleLink';

const pageSize = 25;
const touchTarget = { minHeight: 44 };
const approvalStages = ['interested', 'trainee', 'active', 'reserve'] as const;

// ========== PENDING APPLICATIONS ==========
export default function ApplicationsPanel({ teamId, members, preferUtc, onChanged }: {
  teamId: number; members: TeamMemberResponse[]; preferUtc?: boolean; onChanged: () => void;
}) {
  const [applications, setApplications] = useState<TeamApplicationSummary[]>();
  const [selected, setSelected] = useState<TeamApplicationSummary>();
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);

  useEffect(() => {
    let active = true;
    setError('');
    teamApi.applications(teamId).then(({ data }) => {
      if (active) setApplications(data);
    }).catch((err) => {
      if (active) setError(getErrorMessage(err, 'Could not load the applications.'));
    });
    return () => { active = false; };
  }, [teamId, refresh]);

  const filtered = (applications ?? []).filter(({ name, interests }) =>
    `${name ?? ''} ${interests ?? ''}`.toLowerCase().includes(query.trim().toLowerCase()));
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const currentPage = Math.min(page, pageCount);

  return (
    <Stack spacing={2}>
      {/* Shows while the queue is loading or if the request fails. */}
      {error && <Alert severity="error"><SensitiveText text={error} /></Alert>}
      {!applications && !error && <CircularProgress aria-label="Loading applications" size={24} />}
      {applications?.length === 0 && <Typography sx={{
        color: "text.secondary"
      }}>No pending applications.</Typography>}
      {/* ========== SEARCH AND APPLICATION SUMMARIES ========== */}
      {!!applications?.length && <>
        <AdminFilterBar value={query} onChange={(value) => { setQuery(value); setPage(1); }} placeholder="Search applications" />
        {!filtered.length && <Typography align="center" sx={{
          color: "text.secondary"
        }}>No applications match “{query}”.</Typography>}
        <Stack spacing={1.5} divider={<Divider />}>
          {filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize).map((item) => <Stack key={item.id} spacing={1}>
            <Stack direction="row" spacing={{ xs: 1, sm: 2 }} sx={{
              alignItems: "baseline"
            }}>
              <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  width: { xs: 86, sm: 100 },
                  flexShrink: 0
                }}>
                {item.submitted_at ? formatDate(item.submitted_at, preferUtc) : 'Unknown date'}
              </Typography>
              <Box sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>
                <Typography sx={{
                  fontWeight: 500
                }}><TitleLink onClick={() => setSelected(item)}>{item.name || 'Applicant'}</TitleLink></Typography>
                {item.interests && <Typography
                  variant="body2"
                  sx={{
                    color: "text.secondary",
                    whiteSpace: 'pre-wrap'
                  }}>{item.interests}</Typography>}
              </Box>
            </Stack>
            <Stack direction="row" spacing={0.5} useFlexGap sx={{
              flexWrap: "wrap"
            }}>
              {applicationSectionChips(item.sections).map(({ id, label, state }) =>
                <Chip key={id} size="small" label={label} variant={state === 'answered' ? 'filled' : 'outlined'}
                  color={state === 'answered' ? 'success' : 'default'} />)}
            </Stack>
            <Box><Button color="inherit" variant="outlined" sx={touchTarget} aria-label={`Review application from ${item.name || 'applicant'}`}
              onClick={() => setSelected(item)}>Review</Button></Box>
          </Stack>)}
        </Stack>
        {pageCount > 1
          ? <Pagination count={pageCount} page={currentPage} onChange={(_, value) => setPage(value)} size="small" color="primary" />
          : filtered.length > 0 && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
            {filtered.length} {filtered.length === 1 ? 'application' : 'applications'}
          </Typography>}
      </>}
      {/* The dialog mounts for the selected applicant and fetches their answers. */}
      {selected && <ApplicationReviewDialog teamId={teamId} item={selected} members={members}
        onClose={() => setSelected(undefined)} onDecided={() => {
          setSelected(undefined);
          setApplications(undefined);
          setRefresh((value) => value + 1);
          onChanged();
        }} />}
    </Stack>
  );
}

// ========== APPLICATION REVIEW DIALOG ==========
function ApplicationReviewDialog({ teamId, item, members, onClose, onDecided }: {
  teamId: number; item: TeamApplicationSummary; members: TeamMemberResponse[]; onClose: () => void; onDecided: () => void;
}) {
  const titleId = useId();
  const [application, setApplication] = useState<TeamApplicationResponse>();
  const [decision, setDecision] = useState<'approve' | 'decline'>();
  const [stage, setStage] = useState<TeamApplicationApprove['stage']>('trainee');
  const [nextStep, setNextStep] = useState<TeamApplicationApprove['next_step'] | ''>('');
  const [nextStepNote, setNextStepNote] = useState('');
  // "Something else" needs the reviewer's own wording before it can be sent.
  const stepReady = !!nextStep && (nextStep !== 'other' || !!nextStepNote.trim());
  const [record, setRecord] = useState<TeamMemberResponse | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const unlinked = members.filter((member) => member.has_account === false);

  useEffect(() => {
    let active = true;
    teamApi.application(teamId, item.id).then(({ data }) => {
      if (active) setApplication(data);
    }).catch((err) => {
      if (active) setError(getErrorMessage(err, 'Could not load the application.'));
    });
    return () => { active = false; };
  }, [teamId, item.id]);

  // Stale application: fetch the current copy and its version, and keep the reviewer's choices.
  const reloadApplication = () => {
    setError('');
    teamApi.application(teamId, item.id).then(({ data }) => setApplication(data))
      .catch((err) => setError(getErrorMessage(err, 'Could not load the application.')));
  };

  const decide = async () => {
    if (!application || !decision || (decision === 'approve' && !stepReady)) return;
    setBusy(true); setError('');
    try {
      if (decision === 'approve' && nextStep) {
        await teamApi.approveApplication(teamId, item.id, {
          version: application.version, stage, next_step: nextStep, next_step_note: nextStep === 'other' ? nextStepNote.trim() : null, link_membership_id: record?.id ?? null,
        });
      } else if (decision === 'decline') {
        await teamApi.declineApplication(teamId, item.id, { version: application.version, note: note.trim() || null });
      }
      onDecided();
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save the decision.'));
      setBusy(false);
    }
  };
  const goBack = () => { setDecision(undefined); setError(''); };

  return (
    <Dialog open fullWidth maxWidth="sm" aria-labelledby={titleId} onClose={busy ? undefined : onClose}>
      <DialogTitle id={titleId} sx={{ overflowWrap: 'anywhere' }}>
        {decision === 'approve' ? 'Approve application' : decision === 'decline' ? 'Decline application' : item.name || 'Application'}
      </DialogTitle>
      <DialogContent dividers>
        <Stack spacing={2}>
          {error && <TeamError message={error} onReload={reloadApplication}><SensitiveText text={error} /></TeamError>}
          {!application && !error && <CircularProgress size={24} aria-label="Loading answers" />}
          {/* ========== APPLICANT ANSWERS ========== */}
          {application && !decision && APPLICATION_SECTIONS.map(({ id, label }) => <Box key={id}>
            <Typography variant="subtitle2" component="h3">{label}</Typography>
            <ApplicationAnswer id={id} section={application.answers[id]} />
            {id === 'contact' && application.data_use_accepted_at && <Typography variant="body2">Data use statement accepted.</Typography>}
          </Box>)}
          {/* Another reviewer may have acted since this application was listed. */}
          {application && application.status !== 'pending' && <Alert severity="info">This application has already been decided.</Alert>}
          {/* ========== APPROVAL DETAILS ========== */}
          {decision === 'approve' && <>
            <TextField select label="Member status" value={stage} onChange={(e) => setStage(e.target.value as TeamApplicationApprove['stage'])} disabled={busy}>
              {approvalStages.map((value) => <MenuItem key={value} value={value}>{STAGE_LABELS[value]}</MenuItem>)}
            </TextField>
            <TextField select required label="Next step" value={nextStep} onChange={(e) => setNextStep(e.target.value as TeamApplicationApprove['next_step'])} disabled={busy}>
              {Object.entries(NEXT_STEPS).map(([value, label]) => <MenuItem key={value} value={value} sx={{ whiteSpace: 'normal' }}>
                {label[0].toUpperCase() + label.slice(1)}
              </MenuItem>)}
            </TextField>
            {/* Shows when the reviewer picks "Something else". */}
            {nextStep === 'other' && <TextField required label="Describe the next step" value={nextStepNote} disabled={busy}
              onChange={(e) => setNextStepNote(e.target.value)} helperText="Sent to the applicant in the approval email."
              slotProps={{
                htmlInput: { maxLength: 200 }
              }} />}
            <Autocomplete options={unlinked} value={record} onChange={(_, value) => setRecord(value)} disabled={busy}
              noOptionsText="No unlinked records"
              getOptionKey={(member) => member.id}
              getOptionLabel={(member) => [member.name, member.callsign].filter(Boolean).join(' · ') || `Record ${member.id}`}
              renderInput={(params) => <TextField {...params} label="Link to an existing record" />} />
          </>}
          {/* ========== DECLINE NOTE ========== */}
          {decision === 'decline' && <TextField label="Staff note (optional)" multiline minRows={2} value={note} disabled={busy} onChange={(e) => setNote(e.target.value)}
            helperText="The note stays with staff. The applicant is told their application was declined." slotProps={{
            htmlInput: { maxLength: 4000 }
          }} />}
        </Stack>
      </DialogContent>
      <DialogActions disableSpacing sx={{ flexWrap: 'wrap', gap: 1 }}>
        <Button variant="outlined" color="inherit" sx={touchTarget} disabled={busy} onClick={decision ? goBack : onClose}>
          {decision ? 'Back' : 'Close'}
        </Button>
        {/* Decisions start from the answers and are sent only after confirmation. */}
        {!decision && application?.status === 'pending' && <>
          <Button color="error" variant="contained" sx={touchTarget} onClick={() => setDecision('decline')}>Decline</Button>
          <Button variant="contained" sx={touchTarget} onClick={() => setDecision('approve')}>Approve</Button>
        </>}
        {decision && <Button color={decision === 'approve' ? 'success' : 'error'} variant="contained" sx={touchTarget}
          disabled={busy || (decision === 'approve' && !stepReady)} onClick={() => void decide()}
          startIcon={busy ? <CircularProgress size={20} /> : undefined}>
          {decision === 'approve' ? 'Approve and notify' : 'Decline and notify'}
        </Button>}
      </DialogActions>
    </Dialog>
  );
}
