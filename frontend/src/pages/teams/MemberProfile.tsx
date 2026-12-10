import BackArrow from '../../components/teams/BackArrow';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Paper, Stack, Typography } from '@mui/material';
import FormWizardFooter from '../../components/forms/FormWizardFooter';
import DownloadMyRecord from '../../components/teams/DownloadMyRecord';
import { MemberBadges } from '../../components/teams/MemberFields';
import MemberRequests from '../../components/teams/MemberRequests';
import MemberStaffPanel from '../../components/teams/MemberStaffPanel';
import MemberStations from '../../components/teams/MemberStations';
import { AboutTab, ContactTab, memberTabs, ParticipationTab, type ProfileForm } from '../../components/teams/MemberTabs';
import TeamError from '../../components/teams/TeamError';
import TeamTabs from '../../components/teams/TeamTabs';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, type TeamMemberResponse, type TeamProfileUpdateWithCustom, type TeamUnitResponse } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { customValueToSend, sameCustomValue } from '../../utils/teamFields';
import {
  canEditMemberField, confirmedText, memberError, needsMemberRequest, reviewText, sameFieldValue, teamViewKey, type ProfileKey,
} from '../../utils/teams';

// An account supplies these; only a record with no account holds its own copy.
const ACCOUNT_NAME_FIELDS: ProfileKey[] = ['first_name', 'last_name', 'callsign', 'gmrs_callsign'];
const SHARING_FIELDS: ProfileKey[] = ['share_with_team', 'share_with_section'];

type Draft = Partial<Record<ProfileKey, unknown>>;

// ========== CONFIRM RECORD ==========
// Freshness (TEAM-MANAGEMENT-NOTES 5.11): when the record was last confirmed and by whom, its review
// date once the team set a review period, and the one-click confirm. On their own record the member
// sees "Still correct"; staff confirm on the member's behalf. Editing a field is not a confirmation.
function ConfirmRecord({ teamId, member, own, onChanged }: { teamId: number; member: TeamMemberResponse; own: boolean; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const confirm = async () => {
    if (member.version == null) return;
    setBusy(true); setError('');
    try {
      await teamApi.confirmMember(teamId, member.id, member.version);
      onChanged();
    } catch (err) {
      setError(memberError(err, 'Could not confirm the record.').message);
    } finally {
      setBusy(false);
    }
  };
  const review = reviewText(member);
  return <Stack spacing={1} component="section" aria-label="Confirm record">
    <Typography variant="h6" component="h2">Record</Typography>
    <Typography variant="body2" color="text.secondary">{confirmedText(member)}</Typography>
    {/* Shows only once the team has a review period; overdue reads in the error colour. */}
    {review && <Typography variant="body2" color={member.review_status === 'overdue' ? 'error' : 'text.secondary'}>{review}</Typography>}
    {own && <Typography variant="body2" color="text.secondary">If nothing on your record has changed, choose Still correct.</Typography>}
    {error && <TeamError message={error} onReload={onChanged} />}
    <Box><Button variant={own ? 'contained' : 'outlined'} color={own ? 'primary' : 'inherit'} disabled={busy} sx={{ minHeight: 44 }} onClick={confirm}>{own ? 'Still correct' : 'Confirm record'}</Button></Box>
  </Stack>;
}

// ========== MEMBER PROFILE ==========
// Remounted (key) for each team, record, account and admin mode, so a record, a half-typed draft or
// a staff editor never carries over to another person's record or another viewer.
export default function MemberProfile() {
  const { teamId, memberId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <MemberProfilePage key={teamViewKey({ teamId, memberId, userId: user?.id, adminMode: adminModeOpen })} />;
}

function MemberProfilePage() {
  const { teamId, memberId } = useParams();
  const [params, setParams] = useSearchParams();
  const { isAuthenticated, adminModeOpen } = useAuth();
  const tid = Number(teamId);
  const mid = Number(memberId);
  const validIds = Number.isSafeInteger(tid) && tid >= 1 && Number.isSafeInteger(mid) && mid >= 1;

  const [member, setMember] = useState<TeamMemberResponse | null>(null);
  // The viewer's own record on this team, so only they are offered "Download my record".
  const [ownMembershipId, setOwnMembershipId] = useState<number | null>(null);
  const [units, setUnits] = useState<TeamUnitResponse[]>([]);
  const [error, setError] = useState('');
  const [unavailable, setUnavailable] = useState(!validIds);
  const [refresh, setRefresh] = useState(0);
  const [draft, setDraft] = useState<Draft>({});
  // Unsaved team field values, by field key (null is unknown).
  const [customDraft, setCustomDraft] = useState<Record<string, string | null>>({});
  const [asked, setAsked] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [saved, setSaved] = useState(false);
  const submitting = useRef(false);

  // ---------- Load the record, and the team's units for staff ----------
  useEffect(() => {
    if (!validIds) return undefined;
    let active = true;
    setError(''); setUnavailable(false);
    // Admin mode reads a record as support, which never downloads it, and a second read would be logged.
    if (!adminModeOpen) {
      teamApi.me(tid).then(({ data }) => { if (active) setOwnMembershipId(data.membership_id); })
        .catch(() => { if (active) setOwnMembershipId(null); });
    }
    teamApi.member(tid, mid).then(async (response) => {
      if (!active) return;
      setMember(response.data);
      if (response.data.actions.manage) {
        try {
          const list = await teamApi.units(tid);
          if (active) setUnits(list.data);
        } catch { /* The staff panel still works; unit names fall back to "Unit". */ }
      }
    }).catch((err) => {
      if (!active) return;
      // A failed reload shows no earlier copy of the record: a write may have taken this viewer's
      // access away. Drop the record, any unsaved draft and the staff panel's units with it.
      setMember(null); setDraft({}); setCustomDraft({}); setAsked(false); setUnits([]); setOwnMembershipId(null);
      // A 404 covers a missing record and one this viewer may not read.
      if (axios.isAxiosError(err) && err.response?.status === 404) setUnavailable(true);
      else setError(getErrorMessage(err, 'Could not load the member.'));
    });
    return () => { active = false; };
  }, [tid, mid, validIds, isAuthenticated, adminModeOpen, refresh]);

  const reload = () => setRefresh((value) => value + 1);
  const tabs = useMemo(() => (member ? memberTabs(member) : []), [member]);
  const tabId = tabs.find((tab) => tab.id === params.get('tab'))?.id ?? tabs[0]?.id;
  const tabIndex = tabs.findIndex((tab) => tab.id === tabId);
  const setTab = (next: string) => {
    const nextParams = new URLSearchParams(params);
    if (next === tabs[0]?.id) nextParams.delete('tab'); else nextParams.set('tab', next);
    setParams(nextParams);
  };

  // ---------- The form: what the viewer may change, and what they have changed ----------
  const form: ProfileForm | null = member && {
    member,
    busy: saving,
    requestNeeded: needsMemberRequest(member),
    asked,
    setAsked: (next) => {
      setAsked(next);
      // Unticking drops any sharing change that was made under it.
      if (!next) setDraft((current) => Object.fromEntries(Object.entries(current).filter(([key]) => !SHARING_FIELDS.includes(key as ProfileKey))));
    },
    value: (key) => (key in draft ? draft[key] : member[key]),
    canEdit: (key) => canEditMemberField(member, key)
      && !(member.has_account && ACCOUNT_NAME_FIELDS.includes(key)),
    set: (key, value) => setDraft((current) => {
      const next = { ...current };
      if (sameFieldValue(member[key], value)) delete next[key]; else next[key] = value;
      // Choosing the sign-in address makes the typed address moot.
      if (key === 'email_mode' && value === 'account') delete next.email;
      return next;
    }),
    customValue: (field) => (field.key in customDraft ? customDraft[field.key] : field.value),
    setCustom: (field, value) => setCustomDraft((current) => {
      const next = { ...current };
      if (sameCustomValue(field.value, value)) delete next[field.key]; else next[field.key] = value;
      return next;
    }),
  };
  const changed = Object.keys(draft) as ProfileKey[];
  const sharingChanged = changed.some((key) => SHARING_FIELDS.includes(key));
  // A record with no account must keep a first or last name.
  const nameless = member != null && !member.has_account
    && !String(((draft.first_name ?? member.first_name) ?? '')).trim() && !String(((draft.last_name ?? member.last_name) ?? '')).trim();
  const customChanged = Object.keys(customDraft);
  const canSave = (changed.length > 0 || customChanged.length > 0) && !nameless && !(sharingChanged && form?.requestNeeded && !asked);
  const editable = Boolean(member?.write_groups?.length) || Boolean(member?.custom_fields?.some((field) => field.editable));

  const discard = () => { setDraft({}); setCustomDraft({}); setAsked(false); setSaveError(''); setSaved(false); };

  const save = async () => {
    if (!member || submitting.current || member.profile_version == null) return;
    submitting.current = true;
    setSaving(true); setSaveError(''); setSaved(false);
    try {
      const body: Record<string, unknown> = {};
      for (const key of changed) body[key] = draft[key] === '' ? null : draft[key];
      // Switching from the sign-in address to another one saves the address shown in the box.
      if (body.email_mode === 'own' && !('email' in body)) body.email = member.email ?? null;
      const payload = {
        version: member.profile_version, ...body,
        ...(sharingChanged && form?.requestNeeded ? { at_member_request: true } : {}),
        // Team fields save in the same request, under the same version.
        ...(customChanged.length ? {
          custom_fields: Object.fromEntries(customChanged.map((key) => [key, customValueToSend(customDraft[key])])),
        } : {}),
      } as TeamProfileUpdateWithCustom;
      const { data } = await teamApi.updateProfile(tid, mid, payload);
      setMember(data); setDraft({}); setCustomDraft({}); setAsked(false); setSaved(true);
    } catch (err) {
      const { message } = memberError(err, 'Could not save the changes.', true);
      setSaveError(message);
    } finally {
      submitting.current = false;
      setSaving(false);
    }
  };

  const heading = member?.name || 'Member';
  const callsignLine = [member?.callsign, member?.titles?.length ? member.titles.join(', ') : ''].filter(Boolean).join(' · ');

  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}><Stack spacing={2}>
    {unavailable && <Paper sx={{ p: { xs: 2, sm: 3 } }}><Typography variant="h5" component="h1" sx={{ display: 'flex', alignItems: 'center', gap: 1 }}><BackArrow to={`/teams/${teamId}/roster`} label="Back to the roster" />Member unavailable</Typography></Paper>}
    {error && <Alert severity="error">{error}</Alert>}
    {!member && !error && !unavailable && <CircularProgress aria-label="Loading member" />}
    {member && form && <>
      {/* ========== HEADER: NAME, CALLSIGN, TITLES, STAGE ========== */}
      <Stack spacing={1}>
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere' }}>
          <BackArrow to={`/teams/${teamId}/roster`} label="Back to the roster" />{heading}
        </Typography>
        {callsignLine && <Typography color="text.secondary" sx={{ overflowWrap: 'anywhere' }}>{callsignLine}</Typography>}
        {member.stage !== undefined && <MemberBadges member={member} />}
        {/* ========== OWN-RECORD DOWNLOAD ========== */}
        {/* Shows only on the viewer's own record, including after they have left the team. */}
        {ownMembershipId === member.id && <DownloadMyRecord teamId={tid} />}
      </Stack>
      {saved && <Alert severity="success" onClose={() => setSaved(false)}>Changes saved.</Alert>}
      {saveError && <TeamError message={saveError} onReload={() => { setDraft({}); setCustomDraft({}); setAsked(false); setSaveError(''); reload(); }} />}
      {!tabs.length && <Paper sx={{ p: { xs: 2, sm: 3 } }}><Typography color="text.secondary">No details are shared with you.</Typography></Paper>}
      {tabId && <TeamTabs label="Member sections" tabs={tabs} value={tabId} onChange={setTab}>
        {/* ========== ABOUT ========== */}
        {tabId === 'about' && <AboutTab form={form}>
          {/* Staff panel: shown when the API says the viewer manages this record. */}
          {member.actions.manage && <MemberStaffPanel key={member.version} teamId={tid} member={member} units={units} onChanged={(invite) => {
            if (invite) setMember((current) => current?.id === mid ? { ...current, invite } : current);
            reload();
          }} />}
          <MemberRequests teamId={tid} member={member} onChanged={reload} />
          {member.actions.confirm && <ConfirmRecord teamId={tid} member={member} own={ownMembershipId === member.id} onChanged={reload} />}
        </AboutTab>}
        {/* ========== CONTACT AND SHARING ========== */}
        {tabId === 'contact' && <ContactTab form={form} />}
        {/* ========== PARTICIPATION ========== */}
        {tabId === 'participation' && <ParticipationTab form={form} />}
        {/* ========== STATIONS ========== */}
        {/* Saves each station on its own; the footer's Save covers the other tabs. */}
        {tabId === 'stations' && <MemberStations teamId={tid} member={member} onChanged={reload} />}
        {/* ========== TABBED FORM FOOTER ========== */}
        {/* Only people who may change something here get a Save button. */}
        {editable && <FormWizardFooter cancelLabel="Discard" onCancel={discard}
          onPrevious={tabIndex > 0 ? () => setTab(tabs[tabIndex - 1].id) : undefined}
          onNext={tabIndex < tabs.length - 1 ? () => setTab(tabs[tabIndex + 1].id) : undefined}>
          <Button variant="contained" color="primary" disabled={!canSave || saving} onClick={save} sx={{ minHeight: 44 }}>Save changes</Button>
        </FormWizardFooter>}
      </TeamTabs>}
    </>}
  </Stack></Container>;
}
