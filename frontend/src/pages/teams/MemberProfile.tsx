import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Paper, Stack, Tooltip, Typography } from '@mui/material';
import FormWizardFooter from '../../components/forms/FormWizardFooter';
import DownloadMyRecord from '../../components/teams/DownloadMyRecord';
import { MemberBadges, recordDate } from '../../components/teams/MemberFields';
import { IssuedItemsList } from '../../components/teams/MemberIssuedItems';
import MemberTraining from '../../components/teams/MemberTraining';
import MemberRequests from '../../components/teams/MemberRequests';
import MemberStaffPanel from '../../components/teams/MemberStaffPanel';
import MemberStations from '../../components/teams/MemberStations';
import { extensionProblem, postOfficeProblem } from '../../utils/teamContacts';
import type { HamExtension, PostOffice } from '../../services/teamContacts';
import { AboutTab, ContactTab, memberTabs, ParticipationTab, type ProfileForm } from '../../components/teams/MemberTabs';
import TeamError from '../../components/teams/TeamError';
import TeamTabs from '../../components/teams/TeamTabs';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, type TeamMemberResponse, type TeamProfileUpdateWithCustom, type TeamUnitResponse } from '../../services/api';
import { usePageName } from '../../utils/pageTitle';
import { getErrorMessage } from '../../utils/apiErrors';
import { customValueToSend, sameCustomValue } from '../../utils/teamFields';
import {
  headerFacts, membershipIncomplete, membershipUpdate, setStaffDraft, staffNoteUpdate, staffValue, type StaffDraft, type StaffKey,
} from '../../utils/memberPage';
import {
  canEditMemberField, confirmedText, memberError, needsMemberRequest, reviewText, sameFieldValue, teamViewKey, type ProfileKey,
} from '../../utils/teams';

// An account supplies these; only a record with no account holds its own copy.
const ACCOUNT_NAME_FIELDS: ProfileKey[] = ['first_name', 'last_name', 'callsign', 'gmrs_callsign'];
const SHARING_FIELDS: ProfileKey[] = ['share_with_team', 'share_with_section'];

type Draft = Partial<Record<ProfileKey, unknown>>;

// ========== HEADER SUMMARY ==========
// One wrapping line under the name: callsign, stage, joined date, unit number, current titles,
// and freshness (TEAM-MANAGEMENT-NOTES 5.11): when the record was last confirmed and by whom, its
// review date once the team set a review period, and the one-click confirm. On their own record
// the member confirms it themselves; staff confirm on the member's behalf. Editing a field is not a
// confirmation. About no longer repeats these as rows.
function MemberSummary({ teamId, member, own, onChanged }: { teamId: number; member: TeamMemberResponse; own: boolean; onChanged: () => void }) {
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
  const facts = headerFacts(member, recordDate);
  return (
    <Stack spacing={1}>
      <Box sx={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', columnGap: 2, rowGap: 0.5, overflowWrap: 'anywhere' }}>
        {member.callsign && <Typography sx={{ fontWeight: 500 }}>{member.callsign}</Typography>}
        {member.stage !== undefined && <MemberBadges member={member} participation={false} />}
        {facts.map((fact) => <Typography key={fact} sx={{
          color: "text.secondary"
        }}>{fact}</Typography>)}
        {/* ========== CONFIRM RECORD ========== */}
        {/* Shows when the API lets this viewer confirm the record. Overdue reads in the error colour. */}
        {member.actions.confirm && <>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{confirmedText(member)}</Typography>
          {review && <Typography variant="body2" color={member.review_status === 'overdue' ? 'error' : 'textSecondary'}>{review}</Typography>}
          <Tooltip title={own ? 'If everything on your record is still right, choose Confirm record.' : 'Confirm the record is correct, on the member\u2019s behalf.'}>
            <span><Button size="small" variant="outlined" disabled={busy} onClick={confirm} sx={{ minHeight: { xs: 44, sm: 32 } }}>
              Confirm record
            </Button></span>
          </Tooltip>
        </>}
      </Box>
      {error && <TeamError message={error} onReload={onChanged} />}
    </Stack>
  );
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
  // Unsaved stage, membership dates and staff note from the Staff tab.
  const [staffDraft, setStaffDraftState] = useState<StaffDraft>({});
  const [downloadError, setDownloadError] = useState('');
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
      setMember(null); setDraft({}); setCustomDraft({}); setStaffDraftState({}); setAsked(false); setUnits([]); setOwnMembershipId(null);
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
  const profileChanged = changed.length > 0 || customChanged.length > 0;
  const staffChanged = Object.keys(staffDraft).length > 0;
  const staffBlocked = member != null && membershipIncomplete(member, staffDraft);
  const ownNodes = draft.post_offices as PostOffice[] | null | undefined;
  // An empty member list would save as the team default. Make that choice explicit.
  const nodesBlocked = ownNodes != null && (!ownNodes.length || Boolean(postOfficeProblem(ownNodes)));
  const extensionsBlocked = Boolean(extensionProblem((draft.ham_extensions as HamExtension[] | null | undefined) ?? []));
  const canSave = !nodesBlocked && !extensionsBlocked && (profileChanged || staffChanged) && !nameless && !staffBlocked && !(sharingChanged && form?.requestNeeded && !asked);
  const editable = Boolean(member?.write_groups?.length) || Boolean(member?.custom_fields?.some((field) => field.editable))
    || Boolean(member?.actions.manage);
  const staffFields = member && {
    value: (key: StaffKey) => staffValue(member, staffDraft, key),
    set: (key: StaffKey, value: string) => setStaffDraftState((current) => setStaffDraft(member, current, key, value)),
    saving,
  };

  const clearDrafts = () => { setDraft({}); setCustomDraft({}); setStaffDraftState({}); setAsked(false); };
  const discard = () => { clearDrafts(); setSaveError(''); setSaved(false); };

  // ---------- The one Save ----------
  // Three routes, called in turn, each at the version the one before it returned: the profile
  // (with team fields, at profile_version), then stage and dates (membership, at the record's
  // version), then the staff note (at the record's version; it also moves the profile version, so
  // it goes last). Each part's draft clears once it is saved, so after a failure Save retries only
  // what is left; a stale version on any of them shows the Reload message.
  const save = async () => {
    if (!member || !canSave || submitting.current) return;
    submitting.current = true;
    setSaving(true); setSaveError(''); setSaved(false);
    let current = member;
    let reloadAfter = false;
    try {
      if (profileChanged && current.profile_version != null) {
        current = await saveProfile(current);
        setMember(current); setDraft({}); setCustomDraft({}); setAsked(false);
      }
      const membership = membershipUpdate(member, staffDraft);
      if (membership && current.version != null) {
        const { data } = await teamApi.updateMembership(tid, mid, { version: current.version, ...membership });
        current = data;
        setMember(data);
        setStaffDraftState((draft) => Object.fromEntries(Object.entries(draft).filter(([key]) => key === 'staff_note')));
      }
      const note = staffNoteUpdate(staffDraft);
      if (note && current.version != null) {
        await teamApi.updateStaffNote(tid, mid, { version: current.version, ...note });
        setStaffDraftState({});
        reloadAfter = true;
      }
      setSaved(true);
      // The staff note's reply carries only the new version; read the record again.
      if (reloadAfter) reload();
    } catch (err) {
      const { message } = memberError(err, 'Could not save the changes.', true);
      setSaveError(message);
    } finally {
      submitting.current = false;
      setSaving(false);
    }
  };

  // The profile and team fields, in one request under the profile version. Returns the record.
  const saveProfile = async (record: TeamMemberResponse) => {
    const body: Record<string, unknown> = {};
    for (const key of changed) body[key] = draft[key] === '' ? null : draft[key];
    // Switching from the sign-in address to another one saves the address shown in the box.
    if (body.email_mode === 'own' && !('email' in body)) body.email = record.email ?? null;
    const payload = {
      version: record.profile_version, ...body,
      ...(sharingChanged && form?.requestNeeded ? { at_member_request: true } : {}),
      // Team fields save in the same request, under the same version.
      ...(customChanged.length ? {
        custom_fields: Object.fromEntries(customChanged.map((key) => [key, customValueToSend(customDraft[key])])),
      } : {}),
    } as TeamProfileUpdateWithCustom;
    const { data } = await teamApi.updateProfile(tid, mid, payload);
    return data;
  };

  const heading = member?.name || 'Member';
  usePageName(member?.name);
  const own = member != null && ownMembershipId === member.id;

  // Wide (lg, as the roster): the tabs lay short fields two to a row from md up.
  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
      <TeamTrail />
      <Stack spacing={2}>
      {unavailable && <Paper sx={{ p: { xs: 2, sm: 3 } }}><Typography variant="h5" component="h1" sx={{ display: 'flex', alignItems: 'center', gap: 1 }}><BackArrow to={`/teams/${teamId}/roster`} label="Back to the roster" />Member unavailable</Typography></Paper>}
      {error && <Alert severity="error">{error}</Alert>}
      {!member && !error && !unavailable && <CircularProgress aria-label="Loading member" />}
      {member && form && <>
        {/* ========== HEADER: NAME AND DOWNLOAD, THEN ONE SUMMARY LINE ========== */}
        <Stack spacing={1}>
          <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 1 }}>
            <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
              <BackArrow to={`/teams/${teamId}/roster`} label="Back to the roster" />{heading}
            </Typography>
            {/* ========== OWN-RECORD DOWNLOAD ========== */}
            {/* Shows only on the viewer's own record, including after they have left the team. */}
            {own && <DownloadMyRecord teamId={tid} onError={setDownloadError} />}
          </Box>
          <MemberSummary teamId={tid} member={member} own={own} onChanged={reload} />
        </Stack>
        {downloadError && <Alert severity="error" onClose={() => setDownloadError('')}>{downloadError}</Alert>}
        {saved && <Alert severity="success" onClose={() => setSaved(false)}>Changes saved.</Alert>}
        {saveError && <TeamError message={saveError} onReload={() => { clearDrafts(); setSaveError(''); reload(); }} />}
        {!tabs.length && <Paper sx={{ p: { xs: 2, sm: 3 } }}><Typography sx={{
          color: "text.secondary"
        }}>No details are shared with you.</Typography></Paper>}
        {tabId && <TeamTabs label="Member sections" tabs={tabs} value={tabId} onChange={setTab}>
          {/* ========== ABOUT ========== */}
          {tabId === 'about' && <AboutTab form={form} teamId={tid}>
            {/* What the team issued, read-only, for whoever reads it here but can't change it (the member
                on their own record). Staff over the record change items on the Staff tab. */}
            {!member.actions.issued_items && member.issued_items && <IssuedItemsList items={member.issued_items} />}
            {/* The member's own training: they add courses (as reported) and change them until staff check them. */}
            {own && !member.actions.manage && <MemberTraining teamId={tid} memberId={member.id} />}
            <MemberRequests teamId={tid} member={member} onChanged={reload} />
          </AboutTab>}
          {/* ========== CONTACT AND SHARING ========== */}
          {tabId === 'contact' && <ContactTab form={form} teamId={tid} own={own} onBackgroundSent={(data) => { setMember(data); setSaved(true); }} />}
          {/* ========== PARTICIPATION ========== */}
          {tabId === 'participation' && <ParticipationTab form={form} />}
          {/* ========== STATIONS ========== */}
          {/* Each station is added, changed or removed in its own dialog; the footer's Save covers the other tabs. */}
          {tabId === 'stations' && <MemberStations teamId={tid} member={member} onChanged={reload} />}
          {/* ========== STAFF ========== */}
          {/* Shown when the API says the viewer manages this record (memberTabs). */}
          {tabId === 'staff' && staffFields && <MemberStaffPanel teamId={tid} member={member} own={own} units={units} fields={staffFields} onChanged={(invite) => {
            if (invite) setMember((current) => current?.id === mid ? { ...current, invite } : current);
            reload();
          }} />}
          {/* ========== TABBED FORM FOOTER ========== */}
          {/* Only people who may change something here get a Save button. */}
          {editable && <FormWizardFooter cancelLabel="Discard" onCancel={discard}
            onPrevious={tabIndex > 0 ? () => setTab(tabs[tabIndex - 1].id) : undefined}
            onNext={tabIndex < tabs.length - 1 ? () => setTab(tabs[tabIndex + 1].id) : undefined}>
            <Button variant="contained" color="primary" disabled={!canSave || saving} onClick={save} sx={{ minHeight: 44 }}>Save changes</Button>
          </FormWizardFooter>}
        </TeamTabs>}
      </>}
    </Stack></Container>
  );
}
