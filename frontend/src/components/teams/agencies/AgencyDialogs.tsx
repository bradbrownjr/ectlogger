import { useEffect, useState } from 'react';
import { Box, Button, Checkbox, FormControlLabel, MenuItem, Stack, TextField, Typography } from '@mui/material';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import MemberDialog from '../MemberDialog';
import { MemberDateField } from '../MemberFields';
import PeoplePicker from '../callouts/PeoplePicker';
import { SensitiveTextField } from '../../shared/Sensitive';
import { useManagementMutation } from '../manage/managementRequests';
import { teamAgencyApi, type TeamAgency, type TeamAgencyContact } from '../../../services/api';
import { teamCalloutApi, type CalloutPerson } from '../../../services/teamCallouts';
import {
  AGENCY_KINDS, AGENCY_KIND_LABELS, agencyDraftFrom, agencyFields, changedFields, CONTACT_ROLE_LABELS, contactDraftFrom,
  contactFields, emailProblem, emptyAgencyDraft, emptyContactDraft, nameProblem, type AgencyDraft, type ContactDraft,
} from '../../../utils/teamAgencies';

// ========== ADD OR EDIT AN AGENCY ==========
// The agreement, its review date and the note are staff fields: shown and sent only when the
// server says this viewer reads them (withNotes), so a save never clears what it was not sent.
// A 409 (someone saved first) shows the stale message with Reload, as other Teams forms do.
export function AgencyDialog({ teamId, agency, withNotes, onClose, onSaved }: {
  teamId: number;
  /** The agency to edit; absent to add one. */
  agency?: TeamAgency;
  withNotes: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [draft, setDraft] = useState<AgencyDraft>(() => agency ? agencyDraftFrom(agency) : emptyAgencyDraft());
  const [touched, setTouched] = useState(false);
  const { busy, error, run } = useManagementMutation();
  const set = <K extends keyof AgencyDraft>(key: K, value: AgencyDraft[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const problem = nameProblem(draft.name);
  // Everyone who may change agencies may call the whole team, so the callout form's list is this one too.
  const [people, setPeople] = useState<CalloutPerson[]>(agency?.acceptors ?? []);
  useEffect(() => {
    let active = true;
    teamCalloutApi(teamId).options().then(({ data }) => { if (active) setPeople(data.people); }).catch(() => undefined);
    return () => { active = false; };
  }, [teamId]);

  const submit = () => {
    setTouched(true);
    if (problem) return;
    void run('save', 'Could not save the agency.', async () => {
      const fields = agencyFields(draft, withNotes);
      if (agency) {
        await teamAgencyApi.update(teamId, agency.id, {
          version: agency.version, ...changedFields(agencyFields(agencyDraftFrom(agency), withNotes), fields),
        });
      } else {
        await teamAgencyApi.add(teamId, fields);
      }
      onSaved();
      onClose();
    });
  };

  return (
    <MemberDialog title={agency ? `Edit ${agency.name}` : 'Add an agency'} action={agency ? 'Save' : 'Add'} busy={Boolean(busy)}
      error={error} onClose={onClose} onSubmit={submit} onReload={() => { onSaved(); onClose(); }} maxWidth="sm">
      <TextField label="Name" value={draft.name} onChange={(e) => set('name', e.target.value)} required autoFocus={!agency} fullWidth
        error={touched && Boolean(problem)} helperText={touched && problem ? problem : 'For example Cumberland County EMA'}
        slotProps={{
          htmlInput: { maxLength: 200 }
        }} />
      <TextField select label="Type" value={draft.kind} onChange={(e) => set('kind', e.target.value as AgencyDraft['kind'])} fullWidth>
        {AGENCY_KINDS.map((kind) => <MenuItem key={kind} value={kind}>{AGENCY_KIND_LABELS[kind]}</MenuItem>)}
      </TextField>
      {/* ---------- Activating the team: a record that grants nothing in the app ---------- */}
      <Typography variant="subtitle2" component="h3">Activating the team</Typography>
      <TextField label="Who there may activate the team" value={draft.activation_by} onChange={(e) => set('activation_by', e.target.value)} fullWidth multiline
        helperText="For anyone you can't mark on their own contact, such as whoever is on duty" slotProps={{
        htmlInput: { maxLength: 300 }
      }} />
      <TextField label="What the team may do" value={draft.mission_scope} onChange={(e) => set('mission_scope', e.target.value)} fullWidth multiline
        helperText="For example radio at the EOC and at open shelters" slotProps={{
        htmlInput: { maxLength: 1000 }
      }} />
      <TextField label="Reports to" value={draft.reporting_chain} onChange={(e) => set('reporting_chain', e.target.value)} fullWidth multiline
        helperText="Who the team answers to while it is activated" slotProps={{
        htmlInput: { maxLength: 500 }
      }} />
      <PeoplePicker label="Team members who may accept a request" people={people} value={draft.acceptor_ids} onChange={(ids) => set('acceptor_ids', ids)}
        helperText="A record of what you agreed. It gives them no access in ECTLogger." />
      {/* Shows for agency staff only: the agreement and the note are theirs. */}
      {withNotes && <>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField label="Agreement" value={draft.agreement} onChange={(e) => set('agreement', e.target.value)} fullWidth
            helperText="The MOU or procedure, for example MOU 2024" slotProps={{
            htmlInput: { maxLength: 200 }
          }} />
          <MemberDateField label="Review by" value={draft.agreement_review_on} onChange={(e) => set('agreement_review_on', e.target.value)} />
        </Stack>
        <TextField label="Note" value={draft.notes} onChange={(e) => set('notes', e.target.value)} fullWidth multiline minRows={2}
          helperText="Only team staff see it" slotProps={{
          htmlInput: { maxLength: 1000 }
        }} />
      </>}
    </MemberDialog>
  );
}

// ========== ADD OR EDIT A CONTACT ==========
// A person at the agency. Never a team member: they are on this list only.
export function ContactDialog({ teamId, agency, contact, withNotes, onClose, onSaved, onRemove }: {
  teamId: number;
  agency: TeamAgency;
  /** Asks before removing the contact being edited. */
  onRemove?: () => void;
  /** The contact to edit; absent to add one. */
  contact?: TeamAgencyContact;
  withNotes: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [draft, setDraft] = useState<ContactDraft>(() => contact ? contactDraftFrom(contact) : emptyContactDraft());
  const [touched, setTouched] = useState(false);
  const { busy, error, run } = useManagementMutation();
  const set = <K extends keyof ContactDraft>(key: K, value: ContactDraft[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const problem = nameProblem(draft.name);
  const badEmail = emailProblem(draft.email);
  const otherPrimary = agency.contacts.find((c) => c.contact_role === 'primary' && c.id !== contact?.id);

  const submit = () => {
    setTouched(true);
    if (problem || badEmail) return;
    void run('save', 'Could not save the contact.', async () => {
      const fields = contactFields(draft, withNotes);
      if (contact) {
        await teamAgencyApi.updateContact(teamId, agency.id, contact.id, {
          version: contact.version, ...changedFields(contactFields(contactDraftFrom(contact), withNotes), fields),
        });
      } else {
        await teamAgencyApi.addContact(teamId, agency.id, fields);
      }
      onSaved();
      onClose();
    });
  };

  return (
    <MemberDialog title={contact ? `Edit ${contact.name}` : `Add a contact at ${agency.name}`} action={contact ? 'Save' : 'Add'}
      busy={Boolean(busy)} error={error} onClose={onClose} onSubmit={submit} onReload={() => { onSaved(); onClose(); }} maxWidth="sm">
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
        <TextField label="Name" value={draft.name} onChange={(e) => set('name', e.target.value)} required autoFocus={!contact} fullWidth
          error={touched && Boolean(problem)} helperText={touched && problem ? problem : undefined} slotProps={{
          htmlInput: { maxLength: 200 }
        }} />
        <TextField label="Title" value={draft.title} onChange={(e) => set('title', e.target.value)} fullWidth
          helperText="For example Director or EOC duty officer" slotProps={{
          htmlInput: { maxLength: 100 }
        }} />
      </Stack>
      <TextField select label="Primary or alternate" value={draft.contact_role} fullWidth
        onChange={(e) => set('contact_role', e.target.value as ContactDraft['contact_role'])}
        helperText={draft.contact_role === 'primary' && otherPrimary ? `${otherPrimary.name} becomes the alternate.` : undefined}>
        <MenuItem value="">Neither</MenuItem>
        <MenuItem value="primary">{CONTACT_ROLE_LABELS.primary}</MenuItem>
        <MenuItem value="alternate">{CONTACT_ROLE_LABELS.alternate}</MenuItem>
      </TextField>
      <FormControlLabel control={<Checkbox checked={draft.may_activate} onChange={(e) => set('may_activate', e.target.checked)} />} label="May activate the team" />
      {/* Phone and email go through SensitiveTextField, which hides them in Public mode. */}
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
        <SensitiveTextField kind="phone" label="Phone" type="tel" value={draft.phone} onChange={(e) => set('phone', e.target.value)}
          fullWidth slotProps={{ htmlInput: { maxLength: 40 } }} />
        <SensitiveTextField kind="phone" label="Second phone" type="tel" value={draft.phone_alt} onChange={(e) => set('phone_alt', e.target.value)}
          fullWidth slotProps={{ htmlInput: { maxLength: 40 } }} />
      </Stack>
      <SensitiveTextField kind="email" label="Email" type="email" value={draft.email} onChange={(e) => set('email', e.target.value)}
        fullWidth error={touched && Boolean(badEmail)} helperText={touched && badEmail ? badEmail : undefined} slotProps={{ htmlInput: { maxLength: 255 } }} />
      {/* Shows for agency staff only. */}
      {withNotes && <TextField label="Note" value={draft.notes} onChange={(e) => set('notes', e.target.value)} fullWidth multiline minRows={2}
        helperText="Only team staff see it" slotProps={{
        htmlInput: { maxLength: 500 }
      }} />}
      {/* Shows while editing, never while adding. */}
      {contact && onRemove && <Box><Button color="error" startIcon={<DeleteOutlineIcon />} disabled={Boolean(busy)} onClick={onRemove} sx={{ minHeight: 44 }}>Remove contact</Button></Box>}
    </MemberDialog>
  );
}
