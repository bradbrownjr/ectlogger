import { useEffect, useState, type ReactNode } from 'react';
import {
  Alert, Button, Checkbox, FormControl, FormControlLabel, FormGroup, FormHelperText, FormLabel, MenuItem, Radio, RadioGroup, Stack, Switch,
  TextField, Typography,
} from '@mui/material';
import type { TeamMemberCustomValue, TeamMemberResponse } from '../../services/api';
import {
  DEPLOYMENT_LABELS, memberLabel, PARTICIPATION_LABELS, type ProfileKey,
} from '../../utils/teams';
import { teamContactsApi, type HamExtension, type PostOffice } from '../../services/teamContacts';
import { emptyPostOffice } from '../../utils/teamContacts';
import HamExtensionsEditor from './contacts/HamExtensionsEditor';
import PostOfficeEditor from './contacts/PostOfficeEditor';
import PostOfficeView from './contacts/PostOfficeView';
import { progressText } from '../../utils/exercises';
import Sensitive, { SensitiveTextField } from '../shared/Sensitive';
import type { SensitiveKind } from '../../utils/sensitiveFields';
import { FieldGrid, Full, MemberDateField, MemberFieldValue, MemberSelect, recordDate } from './MemberFields';
import MemberBackgroundCheck from './MemberBackgroundCheck';
import MemberTexts from './MemberTexts';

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
// A tab appears only when the API sent at least one field for it. Staff tools have their own tab.
const present = (member: TeamMemberResponse, keys: (keyof TeamMemberResponse)[]) => keys.some((key) => member[key] !== undefined);

export type MemberTabId = 'about' | 'contact' | 'participation' | 'stations' | 'staff';

export function memberTabs(member: TeamMemberResponse) {
  const tabs: { id: MemberTabId; label: string }[] = [];
  if (member.actions.manage || present(member, ['name', 'callsign', 'gmrs_callsign', 'titles', 'unit_number', 'stage', 'skills', 'other_memberships', 'license_class', 'post_offices'])
    || Boolean(member.custom_fields?.length)) {
    tabs.push({ id: 'about', label: 'About' });
  }
  if (present(member, ['email', 'phone_cell', 'phone_home', 'ok_to_text', 'ok_to_call', 'winlink_address', 'packet_address', 'ham_extensions', 'address', 'town', 'county',
    'share_with_team', 'share_with_section', 'background_check', 'background_check_on'])) {
    tabs.push({ id: 'contact', label: 'Contact and sharing' });
  }
  // Training is a section where issued items sit (MemberTraining): Staff for staff, About for the member.
  if (present(member, ['deployment', 'participation'])) tabs.push({ id: 'participation', label: 'Participation' });
  // The API sends stations to the member and roster staff over the record (read like skills).
  if (member.stations !== undefined) tabs.push({ id: 'stations', label: 'Stations' });
  // Staff over the record (actions.manage); a member never sees this tab on their own record.
  if (member.actions.manage) tabs.push({ id: 'staff', label: 'Staff' });
  return tabs;
}

// ========== FIELD BUILDING BLOCKS ==========
function TextValue({ form, field, label, multiline, maxLength, type, sensitive, editOnly }: {
  form: ProfileForm; field: ProfileKey; label: string; multiline?: boolean; maxLength?: number; type?: string; sensitive?: SensitiveKind;
  /** Shown only as a field to edit: the header already shows its value. */
  editOnly?: boolean;
}) {
  if (form.member[field] === undefined) return null;
  const text = (form.value(field) as string | null | undefined) ?? '';
  // Email, phone and street address go through Sensitive, which hides them in Public mode.
  if (!form.canEdit(field)) {
    if (editOnly) return null;
    const shown = <MemberFieldValue label={label}>{sensitive && text ? <Sensitive kind={sensitive} value={text} /> : (text || 'None')}</MemberFieldValue>;
    return multiline ? <Full>{shown}</Full> : shown;
  }
  const props = {
    fullWidth: true, label, type, value: text, multiline, minRows: multiline ? 2 : undefined,
    disabled: form.busy, slotProps: { htmlInput: { maxLength } },
    onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => form.set(field, event.target.value),
  };
  const input = sensitive ? <SensitiveTextField kind={sensitive} {...props} /> : <TextField {...props} />;
  return multiline ? <Full>{input}</Full> : input;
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

function ChoiceField({ form, field, label, choices }: {
  form: ProfileForm; field: ProfileKey; label: string; choices: Readonly<Record<string, string>>;
}) {
  if (form.member[field] === undefined) return null;
  const value = (form.value(field) as string | null | undefined) ?? '';
  if (!form.canEdit(field)) return <MemberFieldValue label={label}>{memberLabel(choices, value || null)}</MemberFieldValue>;
  return <MemberSelect label={label} choices={choices} value={value} disabled={form.busy} onChange={(event) => form.set(field, event.target.value)} />;
}

// ========== MEMBER POST OFFICES ==========
function MemberPostOffices({ form, teamId }: { form: ProfileForm; teamId: number }) {
  const own = form.value('post_offices') as PostOffice[] | null;
  const editable = form.canEdit('post_offices');
  const [inherited, setInherited] = useState<PostOffice[]>();
  const [failed, setFailed] = useState(false);
  const usesTeam = own === null;

  useEffect(() => {
    if (!usesTeam) return;
    let active = true;
    setInherited(undefined);
    setFailed(false);
    teamContactsApi.get(teamId).then(({ data }) => { if (active) setInherited(data.nodes); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [teamId, usesTeam]);

  // An unused list takes no space on a read-only member record.
  if (usesTeam && !editable && !inherited?.length) return null;
  return <Full><Stack component="section" aria-label="Post offices and BBS nodes" spacing={1} sx={{ minWidth: 0 }}>
    <Typography component="h2" variant="subtitle1">Post offices and BBS nodes</Typography>
    {usesTeam ? <>
      <Typography variant="body2">Uses the team&apos;s list</Typography>
      {inherited && <PostOfficeView nodes={inherited} />}
      {failed && <Typography variant="body2" sx={{ color: "text.secondary" }}>Could not load the team&apos;s list.</Typography>}
    </> : editable ? <>
      <PostOfficeEditor nodes={own} onChange={(nodes) => form.set('post_offices', nodes)} disabled={form.busy} />
      {!own.length && <Typography variant="body2">Add a node or use the team&apos;s list.</Typography>}
    </> : <PostOfficeView nodes={own} />}
    {editable && <Button sx={{ minHeight: 44, alignSelf: 'flex-start' }} disabled={form.busy}
      onClick={() => form.set('post_offices', usesTeam ? [emptyPostOffice()] : null)}>
      {usesTeam ? 'Keep a separate list' : "Use the team's list"}
    </Button>}
  </Stack></Full>;
}

// ========== ABOUT ==========
// Name, callsigns, other teams, skills and the team's own fields. Stage, joined date, unit number
// and titles are in the page header, not repeated here. Children render below: change requests.
export function AboutTab({ form, teamId, children }: { form: ProfileForm; teamId: number; children?: ReactNode }) {
  const { member } = form;
  const account = Boolean(member.has_account);
  return <Stack spacing={3}>
    <FieldGrid>
      {/* A record with an account takes its name and callsigns from the account; the header shows them. */}
      {!account && <>
        <TextValue form={form} field="first_name" label="First name" maxLength={100} />
        <TextValue form={form} field="last_name" label="Last name" maxLength={100} />
      </>}
      <TextValue form={form} field="callsign" label="Callsign" maxLength={50} editOnly />
      <TextValue form={form} field="gmrs_callsign" label="GMRS callsign" maxLength={50} />
      <TextValue form={form} field="license_class" label="License class" maxLength={40} />
      {member.post_offices !== undefined && <MemberPostOffices key={`${teamId}:${member.id}`} form={form} teamId={teamId} />}
      <TextValue form={form} field="other_memberships" label="Other teams" multiline maxLength={2000} />
      <TextValue form={form} field="skills" label="Background skills" multiline maxLength={2000} />
    </FieldGrid>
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
      // A compact Yes / No / Unknown row, one grid cell.
      return <FormControl disabled={form.busy}>
        <FormLabel id={`team-field-${field.key}`} sx={{ typography: 'body2' }}>{field.label}</FormLabel>
        <RadioGroup row aria-labelledby={`team-field-${field.key}`} value={value ?? 'unknown'}
          onChange={(event) => set(event.target.value === 'unknown' ? null : event.target.value)}>
          <FormControlLabel value="yes" control={<Radio size="small" />} label="Yes" />
          <FormControlLabel value="no" control={<Radio size="small" />} label="No" />
          <FormControlLabel value="unknown" control={<Radio size="small" />} label="Unknown" />
        </RadioGroup>
        {help && <FormHelperText>{help}</FormHelperText>}
      </FormControl>;
    case 'choice':
      return (
        <TextField
          select
          fullWidth
          label={field.label}
          helperText={help}
          value={value ?? ''}
          disabled={form.busy}
          onChange={(event) => set(event.target.value || null)}
          slotProps={{
            select: { displayEmpty: true },
            inputLabel: { shrink: true }
          }}>
          <MenuItem value="">Unknown</MenuItem>
          {(field.choices ?? []).map((choice) => <MenuItem key={choice.code} value={choice.code}>{choice.label}</MenuItem>)}
        </TextField>
      );
    case 'date':
      return <MemberDateField label={field.label} helperText={help} value={value ?? ''} disabled={form.busy}
        onChange={(event) => set(event.target.value || null)} />;
    case 'number':
      return (
        <TextField fullWidth label={field.label} helperText={help ?? 'A number, like 12 or 3.5.'} value={value ?? ''} disabled={form.busy}
          onChange={(event) => set(event.target.value)} slotProps={{
          htmlInput: { inputMode: 'decimal', maxLength: 40 }
        }} />
      );
    default:
      // Free text may run to several lines, so it spans the row.
      return (
        <Full><TextField fullWidth label={field.label} helperText={help} value={value ?? ''} disabled={form.busy}
          multiline onChange={(event) => set(event.target.value)} slotProps={{
          htmlInput: { maxLength: 500 }
        }} /></Full>
      );
  }
}

export function TeamFieldsSection({ form }: { form: ProfileForm }) {
  // An archived field shows only where the record holds something in it.
  const fields = (form.member.custom_fields ?? []).filter((field) => !field.archived || field.value != null);
  if (!fields.length) return null;
  return <Stack spacing={1.5} component="section" aria-label="Team fields">
    <Typography variant="subtitle1" component="h2">Team fields</Typography>
    <FieldGrid>
      {fields.map((field) => (field.editable
        ? <TeamFieldInput key={field.field_id} form={form} field={field} />
        // A read-only value shows what the server sent; an archived field says so to staff.
        : <MemberFieldValue key={field.field_id} label={field.archived ? `${field.label} (archived)` : field.label}>
          {(field.kind === 'date' && field.value ? recordDate(field.value) : field.display) ?? 'Not recorded'}
        </MemberFieldValue>))}
    </FieldGrid>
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
  // Only the member may choose their sign-in address. Staff see it where the member chose it, and can only move off it.
  const mayFollow = member.actions.use_account_email === true;
  if (!mayFollow && member.email_mode !== 'account') return <TextValue form={form} field="email" label="Email" type="email" maxLength={255} sensitive="email" />;
  return <>
    <TextField select fullWidth label="Email for the team" value={mode} disabled={form.busy} onChange={(event) => form.set('email_mode', event.target.value)}>
      <MenuItem value="account">{mayFollow ? 'Use my sign-in address' : 'Use the member\u2019s sign-in address'}</MenuItem>
      <MenuItem value="own">Use another address</MenuItem>
    </TextField>
    {mode === 'account'
      ? <MemberFieldValue label="Sign-in address">{member.email ? <Sensitive kind="email" value={member.email} /> : 'None'}</MemberFieldValue>
      : <TextValue form={form} field="email" label="Other address" type="email" maxLength={255} sensitive="email" />}
  </>;
}

// ---------- Phone systems run by hams ----------
function MemberExtensions({ form }: { form: ProfileForm }) {
  if (form.member.ham_extensions === undefined) return null;
  const extensions = (form.value('ham_extensions') as HamExtension[] | null | undefined) ?? [];
  if (!form.canEdit('ham_extensions')) {
    return extensions.length ? <MemberFieldValue label="Ham radio phone extensions">
      {extensions.map(({ service, extension }) => <Typography key={`${service}:${extension}`} component="span" variant="inherit" sx={{ display: 'block' }}>
        {service}: <Sensitive kind="phone" value={extension} /></Typography>)}
    </MemberFieldValue> : null;
  }
  return <Full><Stack component="section" aria-label="Ham radio phone extensions" spacing={1.5}>
    <Typography variant="subtitle1" component="h2">Ham radio phone extensions</Typography>
    <HamExtensionsEditor extensions={extensions} disabled={form.busy}
      onChange={(next) => form.set('ham_extensions', next.length ? next : null)} />
  </Stack></Full>;
}

export function ContactTab({ form, teamId, own, onBackgroundSent }: {
  form: ProfileForm;
  teamId: number;
  /** The viewer's own record. */
  own: boolean;
  /** The record after the member's "I sent the form" saved. */
  onBackgroundSent: (member: TeamMemberResponse) => void;
}) {
  const { member } = form;
  const sharingShown = member.share_with_team !== undefined || member.share_with_section !== undefined;
  const sharingEditable = form.canEdit('share_with_team') || form.canEdit('share_with_section');
  const mine = member.actions.request_change;
  return (
    <FieldGrid>
      <EmailField form={form} />
      <TextValue form={form} field="phone_cell" label="Cell phone" type="tel" maxLength={40} sensitive="phone" />
      <TextValue form={form} field="phone_home" label="Home phone" type="tel" maxLength={40} sensitive="phone" />
      <SwitchField form={form} field="ok_to_text" label="Okay to text" />
      <SwitchField form={form} field="ok_to_call" label="Okay to call" />
      <TextValue form={form} field="winlink_address" label="Winlink address" maxLength={100} sensitive="email" />
      <TextValue form={form} field="packet_address" label="Packet BBS address" maxLength={100} />
      <MemberExtensions form={form} />
      <TextValue form={form} field="address" label="Street address" multiline maxLength={4000} sensitive="address" />
      <TextValue form={form} field="town" label="Town" maxLength={100} />
      <TextValue form={form} field="county" label="County" maxLength={100} />
      {/* ========== TEXTS FROM ECTLOGGER ========== */}
      {/* The member's own sign-up, saved at once and apart from the page's Save. Nobody else sees it. */}
      {own && <MemberTexts teamId={teamId} />}
      {/* ========== SHARING ========== */}
      {sharingShown && <Full><Stack spacing={1}>
        <Typography variant="subtitle1" component="h2">Sharing</Typography>
        {sharingEditable && form.requestNeeded && <>
          <FormControlLabel label="The member asked for this change"
            control={<Checkbox checked={form.asked} disabled={form.busy} onChange={(event) => form.setAsked(event.target.checked)} />} />
          {!form.asked && <Alert severity="info">Tick this to change a sharing choice. The change is recorded as made at the member&apos;s request.</Alert>}
        </>}
        <SwitchField form={form} field="share_with_team" label={mine ? 'Share my contact details with the team' : 'Share the member\u2019s contact details with the team'} sharing />
        <SwitchField form={form} field="share_with_section" label={mine ? 'Share my contact details with the section' : 'Share the member\u2019s contact details with the section'} sharing />
        {member.share_changed_at && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          Last changed {recordDate(member.share_changed_at)}{member.share_changed_reason === 'member_request' ? ', at the member\u2019s request' : ''}.
        </Typography>}
      </Stack></Full>}
      {/* ========== BACKGROUND CHECK ========== */}
      {member.background_check !== undefined && <MemberBackgroundCheck form={form} teamId={teamId} onSent={onBackgroundSent} />}
    </FieldGrid>
  );
}

// ========== PARTICIPATION ==========
export function ParticipationTab({ form }: { form: ProfileForm }) {
  const { member } = form;
  const places = (form.value('participation') as string[] | null | undefined) ?? [];
  const toggle = (place: string, on: boolean) => form.set('participation', Object.keys(PARTICIPATION_LABELS).filter((key) => (key === place ? on : places.includes(key))));
  return (
    <FieldGrid>
      <ChoiceField form={form} field="deployment" label="Deployment willingness" choices={DEPLOYMENT_LABELS} />
      {member.participation !== undefined && (form.canEdit('participation')
        ? <FormGroup row aria-label="Where you take part">
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              width: '100%'
            }}>How the member takes part</Typography>
          {Object.entries(PARTICIPATION_LABELS).map(([place, label]) => <FormControlLabel key={place} label={label}
            control={<Checkbox checked={places.includes(place)} disabled={form.busy} onChange={(event) => toggle(place, event.target.checked)} />} />)}
        </FormGroup>
        : <MemberFieldValue label="How the member takes part">{places.length ? places.map((place) => memberLabel(PARTICIPATION_LABELS, place)).join(', ') : 'None'}</MemberFieldValue>)}
      {/* Shows on the member's own record. */}
      {member.exercise_progress && <MemberFieldValue label={`Exercises in ${member.exercise_progress.year}`}>
        {progressText(member.exercise_progress.count, member.exercise_progress.goal)}
      </MemberFieldValue>}
    </FieldGrid>
  );
}
