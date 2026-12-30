import { useRef, useState, type ReactNode } from 'react';
import { Box, Button, Checkbox, FormControlLabel, MenuItem, Stack, TextField, Typography } from '@mui/material';
import { teamApi, type TeamFollowUpMethod, type TeamFollowUpOutcome, type TeamMemberInviteSummary, type TeamMemberResponse, type TeamUnitResponse } from '../../services/api';
import {
  DISPOSITION_LABELS, FOLLOW_UP_METHOD_LABELS, FOLLOW_UP_OUTCOME_LABELS, hasContactDetails, memberLabel, isCurrentUnit, localDate, MAX_UNIT_NUMBER, memberError, stageChoices, splitAppointments, type AppointmentRecord,
} from '../../utils/teams';
import MemberDialog from './MemberDialog';
import TeamError from './TeamError';
import { FieldGrid, Full, MemberDateField, MemberSelect, recordDate } from './MemberFields';
import HandOverDialog, { LeavingHoldings } from './HandOverDialog';
import MemberAskUpdate from './MemberAskUpdate';
import MemberInvites from './MemberInvites';
import MemberIssuedItems from './MemberIssuedItems';
import MemberTraining from './MemberTraining';
import type { StaffKey } from '../../utils/memberPage';

type Dialog =
  | { kind: 'title' }
  | { kind: 'endTitle'; item: AppointmentRecord }
  | { kind: 'unit' }
  | { kind: 'number' }
  | { kind: 'removeUnit'; id: number; name: string }
  | { kind: 'clearContact'; deleteTraining: boolean }
  | { kind: 'deleteTraining' }
  | { kind: 'followUp' }
  | { kind: 'handOver' };

// Runs one staff call. The dialog or button that started it shows the busy state and the error.
type Submit = (call: () => Promise<unknown>, fallback: string) => Promise<boolean>;

// One titled block of the Staff tab; blocks sit two to a row from md up.
function Section({ title, children }: { title: string; children: ReactNode }) {
  return <Stack spacing={1} component="section" aria-label={title} sx={{ minWidth: 0 }}>
    <Typography variant="subtitle1" component="h3">{title}</Typography>
    {children}
  </Stack>;
}

/** The page's unsaved stage, membership dates and staff note, saved by the page's footer Save. */
export interface StaffFields {
  value: (key: StaffKey) => string;
  set: (key: StaffKey, value: string) => void;
  /** True while the page is saving. */
  saving: boolean;
}

// ========== DIALOGS ==========
function TitleDialog({ units, version, teamId, memberId, busy, error, submit, onClose, onReload }: {
  units: TeamUnitResponse[]; version: number; teamId: number; memberId: number;
  busy: boolean; error: string; submit: Submit; onClose: () => void; onReload: () => void;
}) {
  const [title, setTitle] = useState('');
  const [unitId, setUnitId] = useState<number | ''>('');
  const [by, setBy] = useState('');
  const [start, setStart] = useState('');
  return (
    <MemberDialog title="Add title" action="Add title" busy={busy} error={error} onReload={onReload} disabled={!title.trim()} onClose={onClose}
      onSubmit={() => submit(() => teamApi.createAppointment(teamId, memberId, {
        version, title: title.trim(), unit_id: unitId === '' ? null : unitId, appointed_by: by.trim() || null, starts_on: start || null,
      }), 'Could not add the title.')}>
      <TextField label="Title" required fullWidth value={title} disabled={busy} onChange={(event) => setTitle(event.target.value)} slotProps={{
        htmlInput: { maxLength: 60 }
      }} />
      {units.length > 0 && <TextField select label="Unit" fullWidth value={unitId} disabled={busy} onChange={(event) => setUnitId(event.target.value === '' ? '' : Number(event.target.value))}>
        <MenuItem value="">Whole team</MenuItem>
        {units.map((unit) => <MenuItem key={unit.id} value={unit.id}>{unit.name}</MenuItem>)}
      </TextField>}
      <TextField label="Appointed by" fullWidth value={by} disabled={busy} onChange={(event) => setBy(event.target.value)} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <MemberDateField label="Start date" value={start} disabled={busy} onChange={(event) => setStart(event.target.value)} />
    </MemberDialog>
  );
}

function EndTitleDialog({ item, version, teamId, memberId, busy, error, submit, onClose, onReload }: {
  item: AppointmentRecord; version: number; teamId: number; memberId: number;
  busy: boolean; error: string; submit: Submit; onClose: () => void; onReload: () => void;
}) {
  const [ends, setEnds] = useState(localDate());
  const early = Boolean(item.starts_on && ends < item.starts_on);
  return (
    <MemberDialog title={`End title: ${item.title}`} action="End title" busy={busy} error={error} onReload={onReload} disabled={!ends || early} onClose={onClose}
      onSubmit={() => submit(() => teamApi.endAppointment(teamId, memberId, item.id, { version, ends_on: ends }), 'Could not end the title.')}>
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>The title stays in the member&apos;s history.</Typography>
      <MemberDateField label="End date" required value={ends} disabled={busy} error={early}
        helperText={early ? 'The end date is before the start date.' : undefined} onChange={(event) => setEnds(event.target.value)} />
    </MemberDialog>
  );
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
  const valid = Number.isInteger(number) && number >= 1 && number <= MAX_UNIT_NUMBER;
  return (
    <MemberDialog title="Enter a unit number" action="Set number" busy={busy} error={error} onReload={onReload} disabled={!valid} onClose={onClose}
      onSubmit={() => submit(() => teamApi.issueNumber(teamId, memberId, { version, number }), 'Could not set the unit number.')}>
      <TextField label="Unit number" required fullWidth type="number" value={value} disabled={busy} onChange={(event) => setValue(event.target.value)}
        slotProps={{
          htmlInput: { min: 1, max: MAX_UNIT_NUMBER, step: 1 }
        }} />
    </MemberDialog>
  );
}

function FollowUpDialog({ version, teamId, memberId, busy, error, submit, onClose, onReload }: {
  version: number; teamId: number; memberId: number; busy: boolean; error: string; submit: Submit; onClose: () => void; onReload: () => void;
}) {
  const [method, setMethod] = useState<TeamFollowUpMethod | ''>('');
  const [outcome, setOutcome] = useState<TeamFollowUpOutcome | ''>('');
  const [on, setOn] = useState(localDate());
  const [note, setNote] = useState('');
  const confirms = outcome === 'confirmed' || outcome === 'updated';
  return (
    <MemberDialog title="Record a follow-up" action="Record" busy={busy} error={error} onReload={onReload} disabled={!method || !outcome || !on} onClose={onClose}
      onSubmit={() => submit(() => teamApi.recordFollowUp(teamId, memberId, {
        version, method: method as TeamFollowUpMethod, outcome: outcome as TeamFollowUpOutcome, contacted_on: on, note: note.trim() || null,
      }), 'Could not record the follow-up.')}>
      <MemberSelect label="How" required choices={FOLLOW_UP_METHOD_LABELS} value={method} disabled={busy} onChange={(event) => setMethod(event.target.value as TeamFollowUpMethod)} />
      <MemberDateField label="Date" required value={on} disabled={busy} onChange={(event) => setOn(event.target.value)} />
      <MemberSelect label="Outcome" required choices={FOLLOW_UP_OUTCOME_LABELS} value={outcome} disabled={busy} onChange={(event) => setOutcome(event.target.value as TeamFollowUpOutcome)}
        helperText={confirms ? 'This also confirms the record, as you.' : undefined} />
      <TextField label="Note" fullWidth multiline minRows={2} value={note} disabled={busy} helperText="Only team staff can read this."
        onChange={(event) => setNote(event.target.value)} slotProps={{
        htmlInput: { maxLength: 500 }
      }} />
    </MemberDialog>
  );
}

// ========== STAFF TAB ==========
// What staff hold on a record: account invite, stage and dates, unit number, titles, units,
// issued items, follow-ups and the staff note. Shown as its own tab when the API says actions.manage.
// Stage, dates and the note are fields saved by the page's one Save (fields). The rest are
// discrete actions: each is its own request at the record's version and reloads the record.
export default function MemberStaffPanel({ teamId, member, own = false, units, fields, onChanged }: {
  teamId: number;
  member: TeamMemberResponse;
  /** The viewer's own record: adds a hint in the level sign-off dialog. */
  own?: boolean;
  units: TeamUnitResponse[];
  fields: StaffFields;
  /** Reload the record after a change, or after the API says it changed under us. */
  onChanged: (invite?: TeamMemberInviteSummary) => void;
}) {
  const version = member.version;
  const today = localDate();
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const working = useRef(false);
  // Counts what was handed over, so the list of what is left is read again.
  const [handed, setHanded] = useState(0);

  if (version == null) return null;
  const stage = fields.value('stage');
  const historical = stage === 'historical';
  const contactLeft = member.stage === 'historical' && (member.actions.clear_contact === true || hasContactDetails(member));
  const fieldBusy = busy || fields.saving;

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
  // Stale record: fetch the other person's version.
  const reloadRecord = () => { setError(''); setDialog(null); onChanged(); };
  const dialogProps = { version, teamId, memberId: member.id, busy, error, submit, onClose: close, onReload: reloadRecord };
  const action = { variant: 'outlined' as const, disabled: busy, sx: { minHeight: 44 } };

  return (
    <Box>
      {/* An error from a button outside a dialog shows here; a dialog shows its own. */}
      {error && !dialog && <Box sx={{ mb: 2 }}><TeamError message={error} onReload={reloadRecord} /></Box>}
      <FieldGrid>
        {/* ========== STAGE AND DATES (saved by the page's Save) ========== */}
        <Full><Section title="Membership">
          <FieldGrid>
            {/* The choices that would switch the person's permissions on or off are a team administrator's. */}
            <MemberSelect label="Member status" choices={stageChoices(member)} value={stage} disabled={fieldBusy}
              helperText={member.actions.stage_needs_admin ? 'This person has permissions on the team, so only a team administrator can make some status changes.' : undefined}
              onChange={(event) => fields.set('stage', event.target.value)} />
            <MemberDateField label="Joined" value={fields.value('joined_on')} disabled={fieldBusy} onChange={(event) => fields.set('joined_on', event.target.value)} />
            {/* A former member needs both a reason and a date. */}
            {historical && <>
              <MemberSelect label="Why they left" choices={DISPOSITION_LABELS} value={fields.value('historical_disposition')} required disabled={fieldBusy}
                error={!fields.value('historical_disposition')} onChange={(event) => fields.set('historical_disposition', event.target.value)} />
              <MemberDateField label="Date left" required value={fields.value('historical_on')} disabled={fieldBusy}
                error={!fields.value('historical_on')} onChange={(event) => fields.set('historical_on', event.target.value)} />
            </>}
          </FieldGrid>
          {/* Team administrators: what this person holds. Named when they are leaving, and never in the way of the save. */}
          {member.actions.hand_over && historical && <LeavingHoldings key={handed} teamId={teamId} memberId={member.id} version={version} onHandOver={() => open({ kind: 'handOver' })} />}
          {member.actions.hand_over && !historical && <Box><Button {...action} onClick={() => open({ kind: 'handOver' })}>Hand over</Button></Box>}
        </Section></Full>

        {/* ========== ACCOUNT LINK INVITE ========== */}
        {/* Staff may invite only a current record without an account. */}
        {member.has_account === false && member.stage !== 'historical'
          && <MemberInvites key={`${teamId}:${member.id}`} teamId={teamId} member={member} onChanged={onChanged} />}
        {/* Staff may ask a current teammate with an account to check their record. */}
        {member.has_account && !own && member.actions.manage && ['trainee', 'active', 'reserve'].includes(member.stage ?? '')
          && <MemberAskUpdate teamId={teamId} member={member} onChanged={() => onChanged()} />}

        {/* ========== FORMER MEMBER'S CONTACT DETAILS ========== */}
        {/* Shows for a saved former record that still holds any contact detail. The team's
            retention setting does the same thing on its own schedule. */}
        {contactLeft && <Section title="Contact details">
          <Box><Button {...action} color="error" onClick={() => open({ kind: 'clearContact', deleteTraining: false })}>Remove contact details</Button></Box>
        </Section>}
        {/* ========== FORMER MEMBER'S TRAINING ========== */}
        {/* Shows once the contact details are gone (often by the retention setting) but the record still
            holds training: staff delete it only when the member asks. The server decides (actions.delete_training). */}
        {member.stage === 'historical' && !contactLeft && member.actions.delete_training && <Section title="Training records">
          <Box><Button {...action} color="error" onClick={() => open({ kind: 'deleteTraining' })}>Delete training records</Button></Box>
        </Section>}

        {/* ========== UNIT NUMBER ========== */}
        <Section title="Unit number">
          <Typography>{member.unit_number ?? 'None'}</Typography>
          <Stack direction="row" useFlexGap spacing={1} sx={{
            flexWrap: "wrap"
          }}>
            <Button {...action} onClick={() => submit(() => teamApi.issueNumber(teamId, member.id, { version, number: null }), 'Could not issue a number.')}>Issue next</Button>
            <Button {...action} onClick={() => open({ kind: 'number' })}>Enter a number</Button>
            {/* Clearing keeps the number in the team's ledger; it is not reused. */}
            <Button {...action} disabled={busy || member.unit_number == null}
              onClick={() => submit(() => teamApi.clearNumber(teamId, member.id, { version }), 'Could not clear the number.')}>Clear</Button>
          </Stack>
        </Section>

        {/* ========== UNITS ========== */}
        <Section title="Units">
          {assignments.length ? assignments.map((item) => <Stack
            key={Number(item.id)}
            direction="row"
            spacing={1}
            useFlexGap
            sx={{
              alignItems: "center",
              justifyContent: "space-between",
              flexWrap: "wrap"
            }}>
            <Typography sx={{ overflowWrap: 'anywhere' }}>{unitName(Number(item.unit_id))}{item.is_primary ? ' (primary)' : ''}</Typography>
            <Stack direction="row" spacing={1} sx={{
              flexShrink: 0
            }}>
              {/* Setting one primary clears the member's other primary unit. */}
              {!item.is_primary && <Button {...action}
                onClick={() => submit(() => teamApi.updateAssignment(teamId, member.id, Number(item.id), { version, is_primary: true }), 'Could not make the unit primary.')}>Make primary</Button>}
              <Button {...action} color="error"
                onClick={() => open({ kind: 'removeUnit', id: Number(item.id), name: unitName(Number(item.unit_id)) })}>Remove</Button>
            </Stack>
          </Stack>) : <Typography sx={{
            color: "text.secondary"
          }}>Not in a unit.</Typography>}
          <Box><Button {...action} disabled={busy || !addable.length} onClick={() => open({ kind: 'unit' })}>Add to a unit</Button></Box>
        </Section>

        {/* ========== TITLES ========== */}
        <Section title="Titles">
          {current.length ? current.map((item) => <Stack
            key={item.id}
            direction="row"
            spacing={1}
            useFlexGap
            sx={{
              alignItems: "center",
              justifyContent: "space-between",
              flexWrap: "wrap"
            }}>
            <Box sx={{ overflowWrap: 'anywhere' }}>
              <Typography>{item.title}{item.unit_id != null ? `, ${unitName(item.unit_id)}` : ''}</Typography>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>
                {[item.appointed_by && `Appointed by ${item.appointed_by}`, item.starts_on && `from ${recordDate(item.starts_on)}`].filter(Boolean).join(' · ') || 'No details'}
              </Typography>
            </Box>
            <Button {...action} sx={{ minHeight: 44, flexShrink: 0 }} onClick={() => open({ kind: 'endTitle', item })}>End title</Button>
          </Stack>) : <Typography sx={{
            color: "text.secondary"
          }}>No current titles.</Typography>}
          {/* Titles an import added wait here until a team administrator approves or declines them.
              Until then they are not titles anywhere else: not on the roster, the section share or exports. */}
          {pending.map((item) => <Stack
            key={item.id}
            direction="row"
            spacing={1}
            useFlexGap
            sx={{
              alignItems: "center",
              justifyContent: "space-between",
              flexWrap: "wrap"
            }}>
            <Box sx={{ overflowWrap: 'anywhere' }}>
              <Typography>{item.title}{item.unit_id != null ? `, ${unitName(item.unit_id)}` : ''}</Typography>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>Pending review · added by import</Typography>
            </Box>
            {mayReview && <Stack direction="row" spacing={1} sx={{
              flexShrink: 0
            }}>
              <Button {...action} color="error"
                onClick={() => submit(() => teamApi.declineAppointment(teamId, member.id, item.id, { version }), 'Could not decline the title.')}>Decline</Button>
              <Button {...action}
                onClick={() => submit(() => teamApi.approveAppointment(teamId, member.id, item.id, { version }), 'Could not approve the title.')}>Approve</Button>
            </Stack>}
          </Stack>)}
          {/* Past titles stay on the record; nothing deletes them. */}
          {past.length > 0 && <Box>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>Past titles</Typography>
            {past.map((item) => <Typography key={item.id} variant="body2" sx={{ overflowWrap: 'anywhere' }}>
              {item.title}{item.unit_id != null ? `, ${unitName(item.unit_id)}` : ''} · ended {recordDate(item.ends_on)}
            </Typography>)}
          </Box>}
          <Box><Button {...action} onClick={() => open({ kind: 'title' })}>Add title</Button></Box>
        </Section>

        {/* ========== ISSUED ITEMS ========== */}
        {/* Badge, shirt, vest, helmet, door access, kit: staff over the record add and change them.
            The member sees the same list, without notes, on their own About tab. */}
        {member.actions.issued_items && member.issued_items !== undefined && <Section title="Issued items">
          <MemberIssuedItems teamId={teamId} member={member} onChanged={() => onChanged()} />
        </Section>}

        {/* ========== TRAINING ========== */}
        {/* Records, per-level progress and the required courses with no record. Shows once the team has
            chosen its training or the member holds a record; each change is its own request. */}
        <MemberTraining teamId={teamId} memberId={member.id} own={own} heading="h3" onChanged={() => onChanged()} />

        {/* ========== FOLLOW-UPS (5.11) ========== */}
        {/* Phone, paper and in-person checks of the record, newest first. Sent only to staff over it. */}
        {member.follow_ups !== undefined && <Section title="Follow-ups">
          {member.last_review_reminder_at && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>Review reminder emailed {recordDate(member.last_review_reminder_at)}</Typography>}
          {member.follow_ups?.length ? member.follow_ups.map((item) => <Box key={item.id} sx={{ overflowWrap: 'anywhere' }}>
            <Typography>{recordDate(item.contacted_on)} · {memberLabel(FOLLOW_UP_METHOD_LABELS, item.method)} · {memberLabel(FOLLOW_UP_OUTCOME_LABELS, item.outcome)}</Typography>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{[item.recorded_by && `Recorded by ${item.recorded_by}`, item.note].filter(Boolean).join(' · ')}</Typography>
          </Box>) : <Typography sx={{
            color: "text.secondary"
          }}>No follow-ups recorded.</Typography>}
          {member.actions.follow_up && <Box><Button {...action} onClick={() => open({ kind: 'followUp' })}>Record a follow-up</Button></Box>}
        </Section>}

        {/* ========== STAFF NOTE (saved by the page's Save) ========== */}
        {/* Restricted: the API sends it only to people who may read it. */}
        {member.staff_note !== undefined && <Full>
          <TextField multiline minRows={2} fullWidth label="Staff note" value={fields.value('staff_note')} disabled={fieldBusy} onChange={(event) => fields.set('staff_note', event.target.value)}
            helperText="Only team staff can read this." slotProps={{
            htmlInput: { maxLength: 4000 }
          }} />
        </Full>}
      </FieldGrid>

      {dialog?.kind === 'title' && <TitleDialog units={units.filter((unit) => !unit.archived_at)} {...dialogProps} />}
      {dialog?.kind === 'endTitle' && <EndTitleDialog item={dialog.item} {...dialogProps} />}
      {dialog?.kind === 'unit' && <UnitDialog units={addable} {...dialogProps} />}
      {dialog?.kind === 'number' && <NumberDialog {...dialogProps} />}
      {dialog?.kind === 'handOver' && <HandOverDialog teamId={teamId} memberId={member.id} onClose={() => setDialog(null)} onChanged={() => { setHanded((n) => n + 1); onChanged(); }} />}
      {dialog?.kind === 'followUp' && <FollowUpDialog {...dialogProps} />}
      {dialog?.kind === 'clearContact' && <MemberDialog title="Remove contact details?" action="Remove" color="error" busy={busy} error={error} onReload={reloadRecord} onClose={close}
        onSubmit={() => submit(() => teamApi.clearContact(teamId, member.id, {
          version, ...(dialog.deleteTraining ? { delete_training: true } : {}),
        }), 'Could not remove the contact details.')}>
        <Typography>This clears {member.name ?? 'this member'}&apos;s email, phone numbers and address from the team&apos;s record and any application they sent. Their name, callsign, dates and history stay.</Typography>
        {/* Off by default: training stays when a member leaves, and goes only when the member asks.
            Offered only while the record holds training. */}
        {member.actions.delete_training && <FormControlLabel sx={{ minHeight: 44 }} label="Also delete their training records and certificates"
          control={<Checkbox checked={dialog.deleteTraining} disabled={busy}
            onChange={(event) => setDialog({ kind: 'clearContact', deleteTraining: event.target.checked })} />} />}
        {dialog.deleteTraining && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Only when the member asks. This deletes every training record, level sign-off and certificate file on this record, and can&apos;t be undone.</Typography>}
      </MemberDialog>}
      {dialog?.kind === 'deleteTraining' && <MemberDialog title="Delete their training records?" action="Delete" color="error" busy={busy} error={error} onReload={reloadRecord} onClose={close}
        onSubmit={() => submit(() => teamApi.clearContact(teamId, member.id, { version, delete_training: true }), 'Could not delete the training records.')}>
        <Typography>This deletes {member.name ?? 'this member'}&apos;s training records, level sign-offs and certificate files from the team&apos;s record.</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Only when the member asks. This can&apos;t be undone.</Typography>
      </MemberDialog>}
      {dialog?.kind === 'removeUnit' && <MemberDialog title="Remove from unit?" action="Remove" color="error" busy={busy} error={error} onReload={reloadRecord} onClose={close}
        onSubmit={() => submit(() => teamApi.removeAssignment(teamId, member.id, dialog.id, { version }), 'Could not remove the unit.')}>
        <Typography>Remove this member from {dialog.name}?</Typography>
      </MemberDialog>}
    </Box>
  );
}
