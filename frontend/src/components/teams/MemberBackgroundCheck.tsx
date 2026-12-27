import { useEffect, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Alert, Button, Stack, Typography } from '@mui/material';
import { teamAgencyApi, teamApi, type TeamAgency, type TeamMemberResponse } from '../../services/api';
import {
  BACKGROUND_STEP_CHOICES, backgroundDates, backgroundReasonLabel, backgroundRecordText, STEP_DATE_KEYS,
} from '../../utils/teamBackgroundCheck';
import { memberError } from '../../utils/teams';
import TeamError from './TeamError';
import { FieldGrid, Full, MemberDateField, MemberFieldValue, MemberSelect, recordDate } from './MemberFields';
import type { ProfileForm } from './MemberTabs';

const STEP_ORDER = ['not_started', 'sent', 'submitted', 'approved'] as const;

/** A step the record has reached, so its date is worth showing. */
const reached = (step: string, upTo: typeof STEP_ORDER[number]) => STEP_ORDER.indexOf(step as typeof STEP_ORDER[number]) >= STEP_ORDER.indexOf(upTo);

// Today as the date input writes it (the viewer's own calendar day).
const localToday = () => {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
};

// ========== BACKGROUND CHECK ==========
// The step, each step's date, and the agency that checked (backend teams/background_check.py). The app never
// holds the form, a date of birth or a result: the agency keeps those. Staff over the record set any step on
// the page's own Save. The member may only say they sent the form, which saves at once. A step never blocks
// anything, and while the team does not ask for a check the steps are for information only.
export default function MemberBackgroundCheck({ form, teamId, onSent }: {
  form: ProfileForm;
  teamId: number;
  /** The record after "I sent the form" saved. */
  onSent: (member: TeamMemberResponse) => void;
}) {
  const { member } = form;
  const info = member.background_check_info;
  const editable = form.canEdit('background_check');
  const step = (form.value('background_check') as string | null | undefined) ?? 'unknown';
  const [agencies, setAgencies] = useState<TeamAgency[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  // Checked by: the team's agencies, for whoever may change it (the list is the teammates' own view).
  useEffect(() => {
    if (!editable) return undefined;
    let active = true;
    teamAgencyApi.list(teamId, true).then(({ data }) => { if (active) setAgencies(data.agencies); }).catch(() => { /* The select then lists only the current agency. */ });
    return () => { active = false; };
  }, [editable, teamId]);

  const sent = async () => {
    if (member.profile_version == null) return;
    setBusy(true); setError('');
    try {
      const { data } = await teamApi.updateProfile(teamId, member.id, { version: member.profile_version, background_check: 'submitted', background_check_submitted_on: localToday() });
      onSent(data);
    } catch (err) {
      setError(memberError(err, 'Could not save this.').message);
    } finally {
      setBusy(false);
    }
  };

  const choose = (next: string) => {
    form.set('background_check', next);
    // The new step's date starts as today, as the server would fill it; edit it if it was another day.
    const dateKey = STEP_DATE_KEYS[next as keyof typeof STEP_DATE_KEYS];
    if (dateKey && !form.value(dateKey)) form.set(dateKey, localToday());
  };

  const agencyId = form.value('background_check_agency_id') as number | null | undefined;
  const agencyChoices: Record<string, string> = { '': 'None', ...Object.fromEntries(agencies.filter((agency) => !agency.archived || agency.id === agencyId)
    .map((agency) => [String(agency.id), agency.archived ? `${agency.name} (archived)` : agency.name])) };
  // The record's own agency stays selectable while the list loads or when staff cannot read it.
  if (agencyId != null && !(String(agencyId) in agencyChoices)) agencyChoices[String(agencyId)] = member.background_check_agency ?? 'Agency';

  // On the viewer's own record the line is addressed to them; on someone else's it only says what is left.
  const mine = member.actions.request_change;
  const summary = mine ? backgroundRecordText(info, member.background_check)
    : info?.required && info.needed ? `Still needs a background check: ${backgroundReasonLabel(info.needed)}.` : null;
  const library = info?.form ? (info.form.kind === 'page' ? `/teams/${teamId}/library/${info.form.id}` : `/teams/${teamId}/library`) : null;
  const dates = backgroundDates(member);
  // The step repeats what the action text above already says, so it is left out while that text is a task
  // (not for "submitted" or "approved", or while the team asks nothing).
  const actionShowing = Boolean(mine && info?.required && summary && info.needed && info.needed !== 'submitted');

  return (
    <Full><Stack spacing={1.5} component="section" aria-label="Background check">
      <Typography variant="subtitle1" component="h2">Background check</Typography>
      {/* ========== WHAT THE TEAM ASKS (setting on) ========== */}
      {info?.required && summary && <Alert severity={info.needed === 'submitted' ? 'info' : 'warning'} icon={false}>{summary}</Alert>}
      {info?.required && !summary && member.background_check === 'approved' && <Typography sx={{
        color: "text.secondary"
      }}>
        {info.renewal_due_on ? `Approved. Due again ${recordDate(info.renewal_due_on)}.` : 'Approved.'}
      </Typography>}
      {info?.required && info.needed === 'renewal' && info.renewal_due_on && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>Due since {recordDate(info.renewal_due_on)}.</Typography>}
      {/* ========== THE MEMBER'S OWN BUTTONS ========== */}
      {mine && (info?.may_submit || (info?.required && library && info.needed && info.needed !== 'submitted')) && <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
        {library && info?.needed && info.needed !== 'submitted' && <Button component={RouterLink} to={library} variant="outlined" sx={{ minHeight: 44 }}>Get the form</Button>}
        {info?.may_submit && <Button variant="contained" disabled={busy} onClick={() => void sent()} sx={{ minHeight: 44 }}>I sent the form</Button>}
      </Stack>}
      {error && <TeamError message={error} onReload={() => setError('')} />}
      {/* ========== STAFF: STEP, DATES, CHECKED BY ========== */}
      {editable ? <FieldGrid>
        <MemberSelect label="Step" choices={BACKGROUND_STEP_CHOICES} value={step} disabled={form.busy}
          onChange={(event) => choose(event.target.value)} />
        {form.member.background_check_sent_on !== undefined && (reached(step, 'sent') || Boolean(form.value('background_check_sent_on'))) &&
          <MemberDateField label="Sent on" value={(form.value('background_check_sent_on') as string | null) ?? ''} disabled={form.busy}
            onChange={(event) => form.set('background_check_sent_on', event.target.value)} />}
        {form.member.background_check_submitted_on !== undefined && (reached(step, 'submitted') || Boolean(form.value('background_check_submitted_on'))) &&
          <MemberDateField label="Submitted on" value={(form.value('background_check_submitted_on') as string | null) ?? ''} disabled={form.busy}
            onChange={(event) => form.set('background_check_submitted_on', event.target.value)} />}
        {(reached(step, 'approved') || Boolean(form.value('background_check_on'))) &&
          <MemberDateField label="Approved on" value={(form.value('background_check_on') as string | null) ?? ''} disabled={form.busy}
            onChange={(event) => form.set('background_check_on', event.target.value)} />}
        {(reached(step, 'submitted') || agencyId != null) &&
          <MemberSelect label="Checked by" choices={agencyChoices} value={agencyId == null ? '' : String(agencyId)} disabled={form.busy}
            onChange={(event) => form.set('background_check_agency_id', event.target.value === '' ? null : Number(event.target.value))} />}
      </FieldGrid>
        /* ========== READ-ONLY: THE MEMBER, OR A SUPPORT VIEW ========== */
        : member.background_check !== undefined && (!actionShowing || dates.length > 0 || member.background_check_agency) && <FieldGrid>
          {!actionShowing && <MemberFieldValue label="Step">{BACKGROUND_STEP_CHOICES[member.background_check ?? 'unknown']}</MemberFieldValue>}
          {dates.map(([label, day]) => <MemberFieldValue key={label} label={label}>{recordDate(day)}</MemberFieldValue>)}
          {member.background_check_agency && <MemberFieldValue label="Checked by">{member.background_check_agency}</MemberFieldValue>}
        </FieldGrid>}
      {member.background_check !== undefined && !info?.required && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        Background check: for information only.
      </Typography>}
    </Stack></Full>
  );
}
