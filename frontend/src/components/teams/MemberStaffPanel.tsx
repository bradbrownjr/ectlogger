import { useRef, useState } from 'react';
import { Box, Button, Checkbox, Divider, FormControlLabel, MenuItem, Paper, Stack, TextField, Typography } from '@mui/material';
import { teamApi, type TeamDisposition, type TeamFollowUpMethod, type TeamFollowUpOutcome, type TeamMemberInviteSummary, type TeamMemberResponse, type TeamStage, type TeamUnitResponse } from '../../services/api';
import {
  DISPOSITION_LABELS, FOLLOW_UP_METHOD_LABELS, FOLLOW_UP_OUTCOME_LABELS, hasContactDetails, memberLabel, isCurrentUnit, localDate, memberError, STAGE_LABELS, splitAppointments, type AppointmentRecord,
} from '../../utils/teams';
import MemberDialog from './MemberDialog';
import TeamError from './TeamError';
import { MemberDateField, MemberSelect, recordDate } from './MemberFields';
import MemberInvites from './MemberInvites';

type Dialog =
  | { kind: 'title' }
  | { kind: 'endTitle'; item: AppointmentRecord }
  | { kind: 'unit' }
  | { kind: 'number' }
  | { kind: 'removeUnit'; id: number; name: string }
  | { kind: 'clearContact' }
  | { kind: 'followUp' };

// Runs one staff call. The dialog or button that started it shows the busy state and the error.
type Submit = (call: () => Promise<unknown>, fallback: string) => Promise<boolean>;

const heading = (text: string) => <Typography variant="subtitle1" component="h3">{text}</Typography>;

// ========== DIALOGS ==========
function TitleDialog({ units, version, teamId, memberId, busy, error, submit, onClose, onReload }: {
  units: TeamUnitResponse[]; version: number; teamId: number; memberId: number;
  busy: boolean; error: string; submit: Submit; onClose: () => void; onReload: () => void;
}) {
  const [title, setTitle] = useState('');
  const [unitId, setUnitId] = useState<number | ''>('');
  const [by, setBy] = useState('');
  const [start, setStart] = useState('');
  return <MemberDialog title="Add title" action="Add title" busy={busy} error={error} onReload={onReload} disabled={!title.trim()} onClose={onClose}
    onSubmit={() => submit(() => teamApi.createAppointment(teamId, memberId, {
      version, title: title.trim(), unit_id: unitId === '' ? null : unitId, appointed_by: by.trim() || null, starts_on: start || null,
    }), 'Could not add the title.')}>
    <TextField label="Title" required fullWidth value={title} disabled={busy} inputProps={{ maxLength: 60 }} onChange={(event) => setTitle(event.target.value)} />
    {units.length > 0 && <TextField select label="Unit" fullWidth value={unitId} disabled={busy} onChange={(event) => setUnitId(event.target.value === '' ? '' : Number(event.target.value))}>
      <MenuItem value="">Whole team</MenuItem>
      {units.map((unit) => <MenuItem key={unit.id} value={unit.id}>{unit.name}</MenuItem>)}
    </TextField>}
    <TextField label="Appointed by" fullWidth value={by} disabled={busy} inputProps={{ maxLength: 200 }} onChange={(event) => setBy(event.target.value)} />
    <MemberDateField label="Start date" value={start} disabled={busy} onChange={(event) => setStart(event.target.value)} />
  </MemberDialog>;
}

function EndTitleDialog({ item, version, teamId, memberId, busy, error, submit, onClose, onReload }: {
  item: AppointmentRecord; version: number; teamId: number; memberId: number;
  busy: boolean; error: string; submit: Submit; onClose: () => void; onReload: () => void;
}) {
  const [ends, setEnds] = useState(localDate());
  const early = Boolean(item.starts_on && ends < item.starts_on);
  return <MemberDialog title={`End title: ${item.title}`} action="End title" busy={busy} error={error} onReload={onReload} disabled={!ends || early} onClose={onClose}
    onSubmit={() => submit(() => teamApi.endAppointment(teamId, memberId, item.id, { version, ends_on: ends }), 'Could not end the title.')}>
    <Typography variant="body2" color="text.secondary">The title stays in the member&apos;s history.</Typography>
    <MemberDateField label="End date" required value={ends} disabled={busy} error={early}
      helperText={early ? 'The end date is before the start date.' : undefined} onChange={(event) => setEnds(event.target.value)} />
  </MemberDialog>;
}

function UnitDialog({ units, version, teamId, memberId, busy, error, submit, onClose, onReload }: {
  units: TeamUnitResponse[]; version: number; teamId: number; memberId: number;
  busy: boolean; error: string; submit: Submit; onClose: () => void; onReload: () => void;
}) {
  const [unitId, setUnitId] = useState<number | ''>('');
  const [primary, setPrimary] = useState(false);
  return <MemberDialog title="Add to a unit" action="Add to unit" busy={busy} error={error} onReload={onReload} disabled={unitId === ''} onClose={onClose}
    onSubmit={() => submit(() => teamApi.addAssignment(teamId, memberId, { version, unit_id: Number(unitId), is_primary: primary }), 'Could not add the unit.')}>
    <TextField select required label="Unit" fullWidth value={unitId} disabled={busy} onChange={(event) => setUnitId(Number(event.target.value))}>
      {units.map((unit) => <MenuItem key={unit.id} value={unit.id}>{unit.name}</MenuItem>)}
    </TextField>
    <FormControlLabel control={<Checkbox checked={primary} disabled={busy} onChange={(event) => setPrimary(event.target.checked)} />} label="Primary unit" />
  </MemberDialog>;
}

function NumberDialog({ version, teamId, memberId, busy, error, submit, onClose, onReload }: {
  version: number; teamId: number; memberId: number; busy: boolean; error: string; submit: Submit; onClose: () => void; onReload: () => void;
}) {
  const [value, setValue] = useState('');
  const number = Number(value);
  const valid = Number.isInteger(number) && number >= 1;
  return <MemberDialog title="Enter a unit number" action="Set number" busy={busy} error={error} onReload={onReload} disabled={!valid} onClose={onClose}
    onSubmit={() => submit(() => teamApi.issueNumber(teamId, memberId, { version, number }), 'Could not set the unit number.')}>
    <TextField label="Unit number" required fullWidth type="number" value={value} disabled={busy} inputProps={{ min: 1, step: 1 }}
      onChange={(event) => setValue(event.target.value)} />
  </MemberDialog>;
}

function FollowUpDialog({ version, teamId, memberId, busy, error, submit, onClose, onReload }: {
  version: number; teamId: number; memberId: number; busy: boolean; error: string; submit: Submit; onClose: () => void; onReload: () => void;
}) {
  const [method, setMethod] = useState<TeamFollowUpMethod | ''>('');
  const [outcome, setOutcome] = useState<TeamFollowUpOutcome | ''>('');
  const [on, setOn] = useState(localDate());
  const [note, setNote] = useState('');
  const confirms = outcome === 'confirmed' || outcome === 'updated';
  return <MemberDialog title="Record a follow-up" action="Record" busy={busy} error={error} onReload={onReload} disabled={!method || !outcome || !on} onClose={onClose}
    onSubmit={() => submit(() => teamApi.recordFollowUp(teamId, memberId, {
      version, method: method as TeamFollowUpMethod, outcome: outcome as TeamFollowUpOutcome, contacted_on: on, note: note.trim() || null,
    }), 'Could not record the follow-up.')}>
    <MemberSelect label="How" required choices={FOLLOW_UP_METHOD_LABELS} value={method} disabled={busy} onChange={(event) => setMethod(event.target.value as TeamFollowUpMethod)} />
    <MemberDateField label="Date" required value={on} disabled={busy} onChange={(event) => setOn(event.target.value)} />
    <MemberSelect label="Outcome" required choices={FOLLOW_UP_OUTCOME_LABELS} value={outcome} disabled={busy} onChange={(event) => setOutcome(event.target.value as TeamFollowUpOutcome)}
      helperText={confirms ? 'This also confirms the record, as you.' : undefined} />
    <TextField label="Note" fullWidth multiline minRows={2} value={note} disabled={busy} inputProps={{ maxLength: 500 }}
      helperText="Only team staff can read this." onChange={(event) => setNote(event.target.value)} />
  </MemberDialog>;
}

// ========== STAFF PANEL ==========
// Everything staff change on a record by themselves: stage, unit number, titles, units, and the
// staff note. Shown on the About tab when the API says actions.manage. Each change is its own
// request at the record's version, so each saves at once and reloads the record.
export default function MemberStaffPanel({ teamId, member, units, onChanged }: {
  teamId: number;
  member: TeamMemberResponse;
  units: TeamUnitResponse[];
  /** Reload the record after a change, or after the API says it changed under us. */
  onChanged: (invite?: TeamMemberInviteSummary) => void;
}) {
  const version = member.version;
  const today = localDate();
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const working = useRef(false);

  // Membership fields.
  const [stage, setStage] = useState<TeamStage>((member.stage as TeamStage) ?? 'interested');
  const [disposition, setDisposition] = useState<TeamDisposition | ''>((member.historical_disposition as TeamDisposition) ?? '');
  const [historicalOn, setHistoricalOn] = useState(member.historical_on ?? '');
  const [joinedOn, setJoinedOn] = useState(member.joined_on ?? '');
  const [note, setNote] = useState(member.staff_note ?? '');

  if (version == null) return null;
  const historical = stage === 'historical';
  const membershipChanged = stage !== member.stage || joinedOn !== (member.joined_on ?? '')
    || (historical && (disposition !== (member.historical_disposition ?? '') || historicalOn !== (member.historical_on ?? '')));

  const submit: Submit = async (call, fallback) => {
    if (working.current) return false;
    working.current = true;
    setBusy(true); setError('');
    try {
      await call();
      setDialog(null);
      onChanged();
      return true;
    } catch (err) {
      const { message } = memberError(err, fallback);
      setError(message);
      return false;
    } finally {
      working.current = false;
      setBusy(false);
    }
  };
  const open = (next: Dialog) => { setError(''); setDialog(next); };
  const close = () => { if (!busy) { setError(''); setDialog(null); } };

  const unitName = (unitId: number | null | undefined) => units.find((unit) => unit.id === unitId)?.name ?? 'Unit';
  const { current, past, pending } = splitAppointments(member.appointments, today);
  const mayReview = member.actions.review_titles === true;
  const assignments = (member.unit_assignments ?? []).filter((item) => isCurrentUnit(item, today));
  const assigned = new Set(assignments.map((item) => Number(item.unit_id)));
  const addable = units.filter((unit) => !unit.archived_at && !assigned.has(unit.id));
  // Stale record: fetch the other person's version. The page reloads and drops these unsaved edits.
  const reloadRecord = () => { setError(''); setDialog(null); onChanged(); };
  const dialogProps = { version, teamId, memberId: member.id, busy, error, submit, onClose: close, onReload: reloadRecord };

  return <Paper variant="outlined" component="section" aria-label="Staff" sx={{ p: { xs: 2, sm: 3 } }}>
    <Stack spacing={2}>
      <Typography variant="h6" component="h2">Staff</Typography>
      {/* An error from a button outside a dialog shows here; a dialog shows its own. */}
      {error && !dialog && <TeamError message={error} onReload={reloadRecord} />}

      {/* ========== ACCOUNT LINK INVITE ========== */}
      {/* Staff may invite only a current record without an account. */}
      {member.has_account === false && member.stage !== 'historical' && <>
        <MemberInvites key={`${teamId}:${member.id}`} teamId={teamId} member={member} onChanged={onChanged} />
        <Divider />
      </>}

      {/* ========== STAGE AND DATES ========== */}
      <Stack spacing={2}>
        {heading('Membership')}
        <MemberSelect label="Stage" choices={STAGE_LABELS} value={stage} disabled={busy} onChange={(event) => setStage(event.target.value as TeamStage)} />
        {/* Historical records need both a disposition and a date. */}
        {historical && <>
          <MemberSelect label="Historical disposition" choices={DISPOSITION_LABELS} value={disposition} required disabled={busy}
            onChange={(event) => setDisposition(event.target.value as TeamDisposition)} />
          <MemberDateField label="Historical date" required value={historicalOn} disabled={busy} onChange={(event) => setHistoricalOn(event.target.value)} />
        </>}
        <MemberDateField label="Joined" value={joinedOn} disabled={busy} onChange={(event) => setJoinedOn(event.target.value)} />
        <Box><Button variant="contained" disabled={busy || !membershipChanged || (historical && (!disposition || !historicalOn))} sx={{ minHeight: 44 }}
          onClick={() => submit(() => teamApi.updateMembership(teamId, member.id, {
            version, stage,
            ...(historical ? { historical_disposition: disposition || null, historical_on: historicalOn || null } : {}),
            joined_on: joinedOn || null,
          }), 'Could not save the membership.')}>Save membership</Button></Box>
      </Stack>
      <Divider />

      {/* ========== FORMER MEMBER'S CONTACT DETAILS ========== */}
      {/* Shows for a saved historical record that still holds any contact detail. The team's
          retention setting does the same thing on its own schedule. */}
      {member.stage === 'historical' && hasContactDetails(member) && <>
        <Stack spacing={1}>
          {heading('Contact details')}
          <Box><Button variant="outlined" color="error" disabled={busy} sx={{ minHeight: 44 }}
            onClick={() => open({ kind: 'clearContact' })}>Remove contact details</Button></Box>
        </Stack>
        <Divider />
      </>}

      {/* ========== UNIT NUMBER ========== */}
      <Stack spacing={1}>
        {heading('Unit number')}
        <Typography>{member.unit_number ?? 'None'}</Typography>
        <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
          <Button variant="outlined" color="inherit" disabled={busy} sx={{ minHeight: 44 }}
            onClick={() => submit(() => teamApi.issueNumber(teamId, member.id, { version, number: null }), 'Could not issue a number.')}>Issue next</Button>
          <Button variant="outlined" color="inherit" disabled={busy} sx={{ minHeight: 44 }} onClick={() => open({ kind: 'number' })}>Enter a number</Button>
          {/* Clearing keeps the number in the team's ledger; it is not reused. */}
          <Button variant="outlined" color="inherit" disabled={busy || member.unit_number == null} sx={{ minHeight: 44 }}
            onClick={() => submit(() => teamApi.clearNumber(teamId, member.id, { version }), 'Could not clear the number.')}>Clear</Button>
        </Stack>
      </Stack>
      <Divider />

      {/* ========== TITLES ========== */}
      <Stack spacing={1}>
        {heading('Titles')}
        {current.length ? current.map((item) => <Stack key={item.id} direction="row" alignItems="center" justifyContent="space-between" spacing={1}>
          <Box sx={{ overflowWrap: 'anywhere' }}>
            <Typography>{item.title}{item.unit_id != null ? `, ${unitName(item.unit_id)}` : ''}</Typography>
            <Typography variant="body2" color="text.secondary">
              {[item.appointed_by && `Appointed by ${item.appointed_by}`, item.starts_on && `from ${recordDate(item.starts_on)}`].filter(Boolean).join(' · ') || 'No details'}
            </Typography>
          </Box>
          <Button variant="outlined" color="inherit" disabled={busy} sx={{ minHeight: 44, flexShrink: 0 }} onClick={() => open({ kind: 'endTitle', item })}>End title</Button>
        </Stack>) : <Typography color="text.secondary">No current titles.</Typography>}
        {/* Titles an import added wait here until a team administrator approves or declines them.
            Until then they are not titles anywhere else: not on the roster, the section share or exports. */}
        {pending.map((item) => <Stack key={item.id} direction="row" alignItems="center" justifyContent="space-between" spacing={1} useFlexGap flexWrap="wrap">
          <Box sx={{ overflowWrap: 'anywhere' }}>
            <Typography>{item.title}{item.unit_id != null ? `, ${unitName(item.unit_id)}` : ''}</Typography>
            <Typography variant="body2" color="text.secondary">Pending review · added by import</Typography>
          </Box>
          {mayReview && <Stack direction="row" spacing={1} flexShrink={0}>
            <Button variant="outlined" color="inherit" disabled={busy} sx={{ minHeight: 44 }}
              onClick={() => submit(() => teamApi.declineAppointment(teamId, member.id, item.id, { version }), 'Could not decline the title.')}>Decline</Button>
            <Button variant="contained" disabled={busy} sx={{ minHeight: 44 }}
              onClick={() => submit(() => teamApi.approveAppointment(teamId, member.id, item.id, { version }), 'Could not approve the title.')}>Approve</Button>
          </Stack>}
        </Stack>)}
        {/* Past titles stay on the record; nothing deletes them. */}
        {past.length > 0 && <Box>
          <Typography variant="body2" color="text.secondary">Past titles</Typography>
          {past.map((item) => <Typography key={item.id} variant="body2" sx={{ overflowWrap: 'anywhere' }}>
            {item.title}{item.unit_id != null ? `, ${unitName(item.unit_id)}` : ''} · ended {recordDate(item.ends_on)}
          </Typography>)}
        </Box>}
        <Box><Button variant="outlined" color="inherit" disabled={busy} sx={{ minHeight: 44 }} onClick={() => open({ kind: 'title' })}>Add title</Button></Box>
      </Stack>
      <Divider />

      {/* ========== UNITS ========== */}
      <Stack spacing={1}>
        {heading('Units')}
        {assignments.length ? assignments.map((item) => <Stack key={Number(item.id)} direction="row" alignItems="center" justifyContent="space-between" spacing={1}>
          <Typography sx={{ overflowWrap: 'anywhere' }}>{unitName(Number(item.unit_id))}{item.is_primary ? ' (primary)' : ''}</Typography>
          <Stack direction="row" spacing={1} flexShrink={0}>
            {/* Setting one primary clears the member's other primary unit. */}
            {!item.is_primary && <Button variant="outlined" color="inherit" disabled={busy} sx={{ minHeight: 44 }}
              onClick={() => submit(() => teamApi.updateAssignment(teamId, member.id, Number(item.id), { version, is_primary: true }), 'Could not make the unit primary.')}>Make primary</Button>}
            <Button variant="outlined" color="error" disabled={busy} sx={{ minHeight: 44 }}
              onClick={() => open({ kind: 'removeUnit', id: Number(item.id), name: unitName(Number(item.unit_id)) })}>Remove</Button>
          </Stack>
        </Stack>) : <Typography color="text.secondary">Not in a unit.</Typography>}
        <Box><Button variant="outlined" color="inherit" disabled={busy || !addable.length} sx={{ minHeight: 44 }} onClick={() => open({ kind: 'unit' })}>Add to a unit</Button></Box>
      </Stack>

      {/* ========== FOLLOW-UPS (5.11) ========== */}
      {/* Phone, paper and in-person checks of the record, newest first. Sent only to staff over it. */}
      {member.follow_ups !== undefined && <>
        <Divider />
        <Stack spacing={1}>
          {heading('Follow-ups')}
          {member.last_review_reminder_at && <Typography variant="body2" color="text.secondary">Review reminder emailed {recordDate(member.last_review_reminder_at)}</Typography>}
          {member.follow_ups?.length ? member.follow_ups.map((item) => <Box key={item.id} sx={{ overflowWrap: 'anywhere' }}>
            <Typography>{recordDate(item.contacted_on)} · {memberLabel(FOLLOW_UP_METHOD_LABELS, item.method)} · {memberLabel(FOLLOW_UP_OUTCOME_LABELS, item.outcome)}</Typography>
            <Typography variant="body2" color="text.secondary">{[item.recorded_by && `Recorded by ${item.recorded_by}`, item.note].filter(Boolean).join(' · ')}</Typography>
          </Box>) : <Typography color="text.secondary">No follow-ups recorded.</Typography>}
          {member.actions.follow_up && <Box><Button variant="outlined" color="inherit" disabled={busy} sx={{ minHeight: 44 }} onClick={() => open({ kind: 'followUp' })}>Record a follow-up</Button></Box>}
        </Stack>
      </>}

      {/* ========== STAFF NOTE ========== */}
      {/* Restricted: the API sends it only to people who may read it. */}
      {member.staff_note !== undefined && <>
        <Divider />
        <Stack spacing={1}>
          {heading('Staff note')}
          <TextField multiline minRows={3} fullWidth label="Staff note" value={note} disabled={busy} onChange={(event) => setNote(event.target.value)}
            helperText="Only team staff can read this." />
          <Box><Button variant="contained" disabled={busy || note === (member.staff_note ?? '')} sx={{ minHeight: 44 }}
            onClick={() => submit(() => teamApi.updateStaffNote(teamId, member.id, { version, staff_note: note.trim() ? note : null }), 'Could not save the note.')}>Save note</Button></Box>
        </Stack>
      </>}
    </Stack>

    {dialog?.kind === 'title' && <TitleDialog units={units.filter((unit) => !unit.archived_at)} {...dialogProps} />}
    {dialog?.kind === 'endTitle' && <EndTitleDialog item={dialog.item} {...dialogProps} />}
    {dialog?.kind === 'unit' && <UnitDialog units={addable} {...dialogProps} />}
    {dialog?.kind === 'number' && <NumberDialog {...dialogProps} />}
    {dialog?.kind === 'followUp' && <FollowUpDialog {...dialogProps} />}
    {dialog?.kind === 'clearContact' && <MemberDialog title="Remove contact details?" action="Remove" color="error" busy={busy} error={error} onReload={reloadRecord} onClose={close}
      onSubmit={() => submit(() => teamApi.clearContact(teamId, member.id, { version }), 'Could not remove the contact details.')}>
      <Typography>This clears {member.name ?? 'this member'}&apos;s email, phone numbers and address from the team&apos;s record. Their name, callsign, dates and history stay.</Typography>
    </MemberDialog>}
    {dialog?.kind === 'removeUnit' && <MemberDialog title="Remove from unit?" action="Remove" color="error" busy={busy} error={error} onReload={reloadRecord} onClose={close}
      onSubmit={() => submit(() => teamApi.removeAssignment(teamId, member.id, dialog.id, { version }), 'Could not remove the unit.')}>
      <Typography>Remove this member from {dialog.name}?</Typography>
    </MemberDialog>}
  </Paper>;
}
