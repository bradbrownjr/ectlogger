import type { ReactNode } from 'react';
import {
  Alert, Checkbox, FormControl, FormControlLabel, FormGroup, FormHelperText, FormLabel, MenuItem, Radio, RadioGroup, Stack, Switch,
  TextField, Typography,
} from '@mui/material';
import type { TeamMemberCustomValue, TeamMemberResponse } from '../../services/api';
import {
  DEPLOYMENT_LABELS, memberLabel, PARTICIPATION_LABELS, type ProfileKey,
} from '../../utils/teams';
import Sensitive, { SensitiveTextField } from '../shared/Sensitive';
import type { SensitiveKind } from '../../utils/sensitiveFields';
import { MemberBadges, MemberDateField, MemberFieldValue, MemberSelect, recordDate } from './MemberFields';

// ========== THE PROFILE FORM ==========
// The page owns the unsaved changes. value() reads a field with its unsaved change applied,
// and canEdit() is true only for a field the API sent and the viewer may write.
export interface ProfileForm {
  member: TeamMemberResponse;
  busy: boolean;
  value: (key: ProfileKey) => unknown;
  set: (key: ProfileKey, value: unknown) => void;
  canEdit: (key: ProfileKey) => boolean;
  /** Staff on someone else's record: a sharing change needs the member's request. */
  requestNeeded: boolean;
  asked: boolean;
  setAsked: (asked: boolean) => void;
  /** A team field's value with its unsaved change applied (null is unknown), and the setter. */
  customValue: (field: TeamMemberCustomValue) => string | null;
  setCustom: (field: TeamMemberCustomValue, value: string | null) => void;
}

// ========== TABS THE VIEWER SEES ==========
// A tab appears only when the API sent at least one field for it (or, for About, staff tools).
const present = (member: TeamMemberResponse, keys: (keyof TeamMemberResponse)[]) => keys.some((key) => member[key] !== undefined);

export function memberTabs(member: TeamMemberResponse) {
  const tabs: { id: 'about' | 'contact' | 'participation' | 'stations'; label: string }[] = [];
  if (member.actions.manage || present(member, ['name', 'callsign', 'gmrs_callsign', 'titles', 'unit_number', 'stage', 'skills', 'other_memberships'])
    || Boolean(member.custom_fields?.length)) {
    tabs.push({ id: 'about', label: 'About' });
  }
  if (present(member, ['email', 'phone_cell', 'phone_home', 'ok_to_text', 'ok_to_call', 'address', 'town', 'county',
    'share_with_team', 'share_with_section', 'background_check', 'background_check_on'])) {
    tabs.push({ id: 'contact', label: 'Contact and sharing' });
  }
  // M3: a Training tab arrives with its records.
  if (present(member, ['deployment', 'participation'])) tabs.push({ id: 'participation', label: 'Participation' });
  // The API sends stations to the member and roster staff over the record (read like skills).
  if (member.stations !== undefined) tabs.push({ id: 'stations', label: 'Stations' });
  return tabs;
}

// ========== FIELD BUILDING BLOCKS ==========
function TextValue({ form, field, label, multiline, maxLength, type, sensitive }: {
  form: ProfileForm; field: ProfileKey; label: string; multiline?: boolean; maxLength?: number; type?: string; sensitive?: SensitiveKind;
}) {
  if (form.member[field] === undefined) return null;
  const text = (form.value(field) as string | null | undefined) ?? '';
  // Email, phone and street address go through Sensitive, which hides them in Public mode.
  if (!form.canEdit(field)) {
    return <MemberFieldValue label={label}>{sensitive && text ? <Sensitive kind={sensitive} value={text} /> : (text || 'None')}</MemberFieldValue>;
  }
  const props = {
    fullWidth: true, label, type, value: text, multiline, minRows: multiline ? 3 : undefined,
    disabled: form.busy, inputProps: { maxLength },
    onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => form.set(field, event.target.value),
  };
  return sensitive ? <SensitiveTextField kind={sensitive} {...props} /> : <TextField {...props} />;
}

function SwitchField({ form, field, label, sharing }: { form: ProfileForm; field: ProfileKey; label: string; sharing?: boolean }) {
  if (form.member[field] === undefined) return null;
  const on = Boolean(form.value(field));
  // A sharing switch stays off-limits to staff until they say the member asked.
  const locked = sharing && form.requestNeeded && !form.asked;
  if (!form.canEdit(field)) return <MemberFieldValue label={label}>{on ? 'Yes' : 'No'}</MemberFieldValue>;
  return <FormControlLabel label={label}
    control={<Switch checked={on} disabled={form.busy || locked} onChange={(event) => form.set(field, event.target.checked)} />} />;
}

function DateValue({ form, field, label }: { form: ProfileForm; field: ProfileKey; label: string }) {
  if (form.member[field] === undefined) return null;
  const text = (form.value(field) as string | null | undefined) ?? '';
  if (!form.canEdit(field)) return <MemberFieldValue label={label}>{text ? recordDate(text) : 'None'}</MemberFieldValue>;
  return <MemberDateField label={label} value={text} disabled={form.busy} onChange={(event) => form.set(field, event.target.value)} />;
}

function ChoiceField({ form, field, label, choices }: {
  form: ProfileForm; field: ProfileKey; label: string; choices: Readonly<Record<string, string>>;
}) {
  if (form.member[field] === undefined) return null;
  const value = (form.value(field) as string | null | undefined) ?? '';
  if (!form.canEdit(field)) return <MemberFieldValue label={label}>{memberLabel(choices, value || null)}</MemberFieldValue>;
  return <MemberSelect label={label} choices={choices} value={value} disabled={form.busy} onChange={(event) => form.set(field, event.target.value)} />;
}

// ========== ABOUT ==========
// Children render below the fields: the staff panel, change requests and the confirm button.
export function AboutTab({ form, children }: { form: ProfileForm; children?: ReactNode }) {
  const { member } = form;
  const account = Boolean(member.has_account);
  return <Stack spacing={2}>
    {/* A record with an account takes its name and callsigns from the account. */}
    {member.name !== undefined && account && <MemberFieldValue label="Name">{member.name || 'None'}</MemberFieldValue>}
    {!account && <>
      <TextValue form={form} field="first_name" label="First name" maxLength={100} />
      <TextValue form={form} field="last_name" label="Last name" maxLength={100} />
    </>}
    <TextValue form={form} field="callsign" label="Callsign" maxLength={50} />
    <TextValue form={form} field="gmrs_callsign" label="GMRS callsign" maxLength={50} />
    {member.stage !== undefined && <MemberFieldValue label="Stage"><MemberBadges member={member} /></MemberFieldValue>}
    {member.joined_on !== undefined && <MemberFieldValue label="Joined">{member.joined_on ? recordDate(member.joined_on) : 'Unknown'}</MemberFieldValue>}
    {member.unit_number !== undefined && <MemberFieldValue label="Unit number">{member.unit_number ?? 'None'}</MemberFieldValue>}
    {member.titles !== undefined && <MemberFieldValue label="Current titles">{member.titles?.length ? member.titles.join(', ') : 'None'}</MemberFieldValue>}
    <TextValue form={form} field="other_memberships" label="Other teams" multiline maxLength={2000} />
    <TextValue form={form} field="skills" label="Background skills" multiline maxLength={2000} />
    <TeamFieldsSection form={form} />
    {children}
  </Stack>;
}

// ========== TEAM FIELDS ==========
// The team's own fields the API sent for this viewer, in the team's order. Editable ones save
// with the rest of the form (same version, same Save). Unknown is no value.
function TeamFieldInput({ form, field }: { form: ProfileForm; field: TeamMemberCustomValue }) {
  const value = form.customValue(field);
  const help = field.help ?? undefined;
  const set = (next: string | null) => form.setCustom(field, next);
  switch (field.kind) {
    case 'yes_no':
      return <FormControl disabled={form.busy}>
        <FormLabel id={`team-field-${field.key}`}>{field.label}</FormLabel>
        <RadioGroup row aria-labelledby={`team-field-${field.key}`} value={value ?? 'unknown'}
          onChange={(event) => set(event.target.value === 'unknown' ? null : event.target.value)}>
          <FormControlLabel value="yes" control={<Radio />} label="Yes" />
          <FormControlLabel value="no" control={<Radio />} label="No" />
          <FormControlLabel value="unknown" control={<Radio />} label="Unknown" />
        </RadioGroup>
        {help && <FormHelperText>{help}</FormHelperText>}
      </FormControl>;
    case 'choice':
      return <TextField select fullWidth label={field.label} helperText={help} value={value ?? ''} disabled={form.busy}
        SelectProps={{ displayEmpty: true }} InputLabelProps={{ shrink: true }}
        onChange={(event) => set(event.target.value || null)}>
        <MenuItem value="">Unknown</MenuItem>
        {(field.choices ?? []).map((choice) => <MenuItem key={choice.code} value={choice.code}>{choice.label}</MenuItem>)}
      </TextField>;
    case 'date':
      return <MemberDateField label={field.label} helperText={help} value={value ?? ''} disabled={form.busy}
        onChange={(event) => set(event.target.value || null)} />;
    case 'number':
      return <TextField fullWidth label={field.label} helperText={help ?? 'A number, like 12 or 3.5.'} value={value ?? ''} disabled={form.busy}
        inputProps={{ inputMode: 'decimal', maxLength: 40 }} onChange={(event) => set(event.target.value)} />;
    default:
      return <TextField fullWidth label={field.label} helperText={help} value={value ?? ''} disabled={form.busy}
        multiline inputProps={{ maxLength: 500 }} onChange={(event) => set(event.target.value)} />;
  }
}

export function TeamFieldsSection({ form }: { form: ProfileForm }) {
  const fields = form.member.custom_fields ?? [];
  if (!fields.length) return null;
  return <Stack spacing={2} component="section" aria-label="Team fields">
    <Typography variant="h6" component="h2">Team fields</Typography>
    {fields.map((field) => (field.editable
      ? <TeamFieldInput key={field.field_id} form={form} field={field} />
      // A read-only value shows what the server sent; an archived field says so to staff.
      : <MemberFieldValue key={field.field_id} label={field.archived ? `${field.label} (archived)` : field.label}>
        {(field.kind === 'date' && field.value ? recordDate(field.value) : field.display) ?? 'Unknown'}
      </MemberFieldValue>))}
  </Stack>;
}

// ========== CONTACT AND SHARING ==========
function EmailField({ form }: { form: ProfileForm }) {
  const { member } = form;
  if (member.email === undefined) return null;
  if (!form.canEdit('email')) {
    const email = form.value('email') as string | null;
    return <MemberFieldValue label="Email">{email ? <Sensitive kind="email" value={email} /> : 'None'}</MemberFieldValue>;
  }
  // A record with an account can follow the sign-in address; one with no account has just a field.
  if (!member.has_account) return <TextValue form={form} field="email" label="Email" type="email" maxLength={255} sensitive="email" />;
  const mode = (form.value('email_mode') as string | null | undefined) ?? 'own';
  const mine = member.actions.request_change;
  return <Stack spacing={2}>
    <TextField select fullWidth label="Email for the team" value={mode} disabled={form.busy} onChange={(event) => form.set('email_mode', event.target.value)}>
      <MenuItem value="account">{mine ? 'Use my sign-in address' : 'Use the member\u2019s sign-in address'}</MenuItem>
      <MenuItem value="own">Use another address</MenuItem>
    </TextField>
    {mode === 'account'
      ? <MemberFieldValue label="Sign-in address">{member.email ? <Sensitive kind="email" value={member.email} /> : 'None'}</MemberFieldValue>
      : <TextValue form={form} field="email" label="Other address" type="email" maxLength={255} sensitive="email" />}
  </Stack>;
}

export function ContactTab({ form }: { form: ProfileForm }) {
  const { member } = form;
  const sharingShown = member.share_with_team !== undefined || member.share_with_section !== undefined;
  const sharingEditable = form.canEdit('share_with_team') || form.canEdit('share_with_section');
  const mine = member.actions.request_change;
  return <Stack spacing={2}>
    <EmailField form={form} />
    <TextValue form={form} field="phone_cell" label="Cell phone" type="tel" maxLength={40} sensitive="phone" />
    <TextValue form={form} field="phone_home" label="Home phone" type="tel" maxLength={40} sensitive="phone" />
    <SwitchField form={form} field="ok_to_text" label="Okay to text" />
    <SwitchField form={form} field="ok_to_call" label="Okay to call" />
    <TextValue form={form} field="address" label="Street address" multiline sensitive="address" />
    <TextValue form={form} field="town" label="Town" maxLength={100} />
    <TextValue form={form} field="county" label="County" maxLength={100} />
    {/* ========== SHARING ========== */}
    {sharingShown && <Stack spacing={1}>
      <Typography variant="h6" component="h2">Sharing</Typography>
      {sharingEditable && form.requestNeeded && <>
        <FormControlLabel label="The member asked for this change"
          control={<Checkbox checked={form.asked} disabled={form.busy} onChange={(event) => form.setAsked(event.target.checked)} />} />
        {!form.asked && <Alert severity="info">Tick this to change a sharing choice. The change is recorded as made at the member&apos;s request.</Alert>}
      </>}
      <SwitchField form={form} field="share_with_team" label={mine ? 'Share my contact details with the team' : 'Share the member\u2019s contact details with the team'} sharing />
      <SwitchField form={form} field="share_with_section" label={mine ? 'Share my contact details with the section' : 'Share the member\u2019s contact details with the section'} sharing />
      {member.share_changed_at && <Typography variant="body2" color="text.secondary">
        Last changed {recordDate(member.share_changed_at)}{member.share_changed_reason === 'member_request' ? ', at the member\u2019s request' : ''}.
      </Typography>}
    </Stack>}
    {/* ========== BACKGROUND CHECK ========== */}
    <ChoiceField form={form} field="background_check" label="Background check done" choices={{ yes: 'Yes', no: 'No', unknown: 'Unknown' }} />
    <DateValue form={form} field="background_check_on" label="Background check date" />
    {member.background_check !== undefined && <Typography variant="body2" color="text.secondary">For information only.</Typography>}
  </Stack>;
}

// ========== PARTICIPATION ==========
export function ParticipationTab({ form }: { form: ProfileForm }) {
  const { member } = form;
  const places = (form.value('participation') as string[] | null | undefined) ?? [];
  const toggle = (place: string, on: boolean) => form.set('participation', Object.keys(PARTICIPATION_LABELS).filter((key) => (key === place ? on : places.includes(key))));
  return <Stack spacing={2}>
    <ChoiceField form={form} field="deployment" label="Deployment willingness" choices={DEPLOYMENT_LABELS} />
    {member.participation !== undefined && (form.canEdit('participation')
      ? <FormGroup aria-label="Where you take part">
        <Typography variant="body2" color="text.secondary">How the member takes part</Typography>
        {Object.entries(PARTICIPATION_LABELS).map(([place, label]) => <FormControlLabel key={place} label={label}
          control={<Checkbox checked={places.includes(place)} disabled={form.busy} onChange={(event) => toggle(place, event.target.checked)} />} />)}
      </FormGroup>
      : <MemberFieldValue label="How the member takes part">{places.length ? places.map((place) => memberLabel(PARTICIPATION_LABELS, place)).join(', ') : 'None'}</MemberFieldValue>)}
    {/* M3: hours this month and this year, and attendance, arrive with net and meeting records. */}
  </Stack>;
}
