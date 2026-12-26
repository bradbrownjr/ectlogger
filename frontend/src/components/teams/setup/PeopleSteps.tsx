import { useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Alert, Autocomplete, Box, Button, Stack, TextField, Typography } from '@mui/material';
import { teamApi, type TeamDetail, type TeamGrantResponse, type TeamMemberResponse } from '../../../services/api';
import type { TeamHint, TeamSetupState } from '../../../services/teamSetup';
import { hintFor, titleDay, titleSuggestions } from '../../../utils/teamSetup';
import { countryValue } from '../../../utils/teamPlaces';
import { splitAppointments } from '../../../utils/teams';
import CountryRegionFields from '../CountryRegionFields';
import { MemberDateField, recordDate } from '../MemberFields';
import TeamProgramsField from '../TeamProgramsField';
import { ManagementButton } from '../manage/ManagementControls';
import { useManagementMutation } from '../manage/managementRequests';
import HintNote from './HintNote';
import StepFrame, { type StepProps } from './StepFrame';

const memberName = (member: { name?: string | null; callsign?: string | null }) =>
  [member.name, member.callsign].filter(Boolean).join(' · ') || 'Unnamed';
const TEAMMATES = ['trainee', 'active', 'reserve'];

// ========== BACKUP LEADER ==========
// Saved as an ordinary title on the member's record, which gives no permission. Giving one is a
// separate question, asked after the save.
export function BackupStep({ teamId, state, members, grants, hints, onSaved, onDone, onSkip, onPrevious, onDirty }: StepProps & {
  state: TeamSetupState;
  members: TeamMemberResponse[];
  grants: TeamGrantResponse[];
  hints: TeamHint[];
  /** Read the backup, roster and permissions again. */
  onSaved: () => Promise<void>;
}) {
  const current = state.backup?.membership_id ?? null;
  const [chosen, setChosen] = useState<number | null>(current);
  // The member just named, while the page asks about permissions.
  const [asking, setAsking] = useState<TeamMemberResponse>();
  const { busy, error, run } = useManagementMutation();

  const others = members.filter((member) => member.id !== state.my_membership_id && TEAMMATES.includes(member.stage ?? ''));
  const dirty = chosen !== current;
  const isAdmin = (id: number) => grants.some((grant) => grant.membership_id === id && grant.kind === 'team_admin');

  const save = () => void run('save', 'Could not save the backup leader.', async () => {
    if (!dirty) { await onDone(); return; }
    const next = others.find((member) => member.id === chosen);
    const previous = members.find((member) => member.id === current);
    // The new one first: if the second call fails the newest title still counts.
    if (next) await teamApi.createAppointment(teamId, next.id, { version: next.version ?? 1, title: state.backup_title, starts_on: titleDay() });
    if (state.backup && previous) {
      await teamApi.endAppointment(teamId, previous.id, state.backup.appointment_id, { version: previous.version ?? 1, ends_on: titleDay() });
    }
    await onSaved();
    // Only an account that isn't an administrator already can be given the permission.
    if (next?.has_account && !isAdmin(next.id)) setAsking(next);
    else await onDone();
  });

  const giveAdmin = () => void run('grant', 'Could not give the permission.', async () => {
    if (!asking) return;
    await teamApi.createGrant(teamId, { membership_id: asking.id, kind: 'team_admin', unit_id: null, include_descendants: false });
    await onSaved();
    await onDone();
  });

  // ---------- After the save: permissions, asked on their own ----------
  if (asking) {
    return (
      <Stack spacing={2}>
        <Alert severity="success">{memberName(asking)} is the backup leader.</Alert>
        {error && <Alert severity="error">{error}</Alert>}
        <Typography>Being the backup gives no permissions. Also make {memberName(asking)} a team administrator? Administrators can change settings, permissions and every record.</Typography>
        <Stack
          direction="row"
          useFlexGap
          spacing={1}
          sx={{
            flexWrap: "wrap",
            justifyContent: "flex-end"
          }}>
          <ManagementButton variant="outlined" busy={busy === 'grant'} disabled={Boolean(busy)} onClick={giveAdmin}>Make administrator</ManagementButton>
          <ManagementButton variant="contained" disabled={Boolean(busy)} onClick={() => void run('done', 'Could not continue.', onDone)}>No, continue</ManagementButton>
        </Stack>
      </Stack>
    );
  }

  return (
    <StepFrame busy={Boolean(busy)} error={error} onReload={() => void run('reload', 'Could not load Setup.', onSaved)} dirty={dirty} disabled={!dirty && current === null}
      onSubmit={save} onSkip={onSkip} onPrevious={onPrevious} onDirty={onDirty}>
      <Typography>Who takes over when you&apos;re away?</Typography>
      {/* A new team has only its founder on the roster. */}
      {!others.length
        ? <Box>
          <Typography
            sx={{
              color: "text.secondary",
              mb: 1
            }}>Nobody else is on the roster yet. Add someone, then come back to this step.</Typography>
          <Stack direction="row" useFlexGap spacing={1} sx={{
            flexWrap: "wrap"
          }}>
            <Button component={RouterLink} to={`/teams/${teamId}/roster`} variant="outlined" sx={{ minHeight: 44 }}>Open the roster</Button>
            <Button component={RouterLink} to={`/teams/${teamId}/roster/import`} variant="outlined" sx={{ minHeight: 44 }}>Import a roster</Button>
          </Stack>
        </Box>
        : <Autocomplete options={others} value={others.find((member) => member.id === chosen) ?? null} disabled={Boolean(busy)}
          getOptionLabel={memberName} isOptionEqualToValue={(a, b) => a.id === b.id} getOptionKey={(member) => member.id}
          onChange={(_, member) => setChosen(member?.id ?? null)}
          renderInput={(params) => <TextField {...params} label="Backup leader" helperText="Shown as a title on their record. It gives no permissions." />} />}
      <HintNote hint={hintFor(hints, 'backup_leader')} />
    </StepFrame>
  );
}

// ========== YOUR APPOINTMENT ==========
export function AppointmentStep({ team, state, me, hints, today, onSaved, onDone, onSkip, onPrevious, onDirty }: Omit<StepProps, 'teamId'> & {
  team: TeamDetail;
  state: TeamSetupState;
  /** The administrator's own record. */
  me: TeamMemberResponse;
  hints: TeamHint[];
  today: string;
  onSaved: () => Promise<void>;
}) {
  const [title, setTitle] = useState('');
  const [by, setBy] = useState('');
  const [starts, setStarts] = useState('');
  const { busy, error, run } = useManagementMutation();
  const held = splitAppointments(me.appointments, today).current.filter((item) => item.title !== state.backup_title);
  const dirty = Boolean(title.trim() || by.trim() || starts);

  const save = () => void run('save', 'Could not save your appointment.', async () => {
    if (dirty) {
      await teamApi.createAppointment(team.id, me.id, {
        version: me.version ?? 1, title: title.trim(), appointed_by: by.trim() || null, starts_on: starts || null,
      });
      setTitle(''); setBy(''); setStarts('');
      await onSaved();
    }
    await onDone();
  });

  return (
    <StepFrame busy={Boolean(busy)} error={error} onReload={() => void run('reload', 'Could not load Setup.', onSaved)} dirty={dirty} disabled={dirty ? !title.trim() : !held.length}
      onSubmit={save} onSkip={onSkip} onPrevious={onPrevious} onDirty={onDirty}>
      <Typography>ECTLogger records an appointment. It doesn&apos;t make one or change what you can do here.</Typography>
      {/* Titles already on the record; they are ended on the member's own page. */}
      {held.length > 0 && <Box>
        {held.map((item) => <Typography key={item.id}><strong>{item.title}</strong>
          {item.appointed_by && `, appointed by ${item.appointed_by}`}{item.starts_on && `, from ${recordDate(item.starts_on)}`}</Typography>)}
        <Button component={RouterLink} to={`/teams/${team.id}/members/${me.id}`} sx={{ minHeight: 44, px: 0 }}>Your record</Button>
      </Box>}
      <Autocomplete freeSolo options={titleSuggestions(team.kind, team.programs)} inputValue={title} disabled={Boolean(busy)}
        onInputChange={(_, value) => setTitle(value)}
        renderInput={(params) => <TextField {...params} label={held.length ? 'Another title' : 'Title'} required={dirty}
          slotProps={{
            ...params.slotProps,
            htmlInput: { ...params.slotProps.htmlInput, maxLength: 60 }
          }} />} />
      <TextField label="Appointed by" value={by} disabled={Boolean(busy)} onChange={(event) => setBy(event.target.value)} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <MemberDateField label="Effective date" value={starts} disabled={Boolean(busy)} onChange={(event) => setStarts(event.target.value)} />
      <HintNote hint={hintFor(hints, 'appointment')} />
    </StepFrame>
  );
}

// ========== PROGRAMS AND COUNTRY ==========
export function ProgramsStep({ team, hints, onSaved, onReload, onDone, onSkip, onPrevious, onDirty }: Omit<StepProps, 'teamId'> & {
  team: TeamDetail;
  hints: TeamHint[];
  onSaved: (team: TeamDetail) => void;
  onReload: () => Promise<void>;
}) {
  const saved = { programs: team.programs, country: team.country ?? '', region: team.region ?? '' };
  const [draft, setDraft] = useState(saved);
  const { busy, error, run } = useManagementMutation();
  const dirty = JSON.stringify(draft) !== JSON.stringify(saved);

  const save = () => void run('save', 'Could not save the programs.', async () => {
    if (!dirty) { await onDone(); return; }
    const { data } = await teamApi.update(team.id, {
      version: team.version ?? 1, programs: draft.programs, country: countryValue(draft.country), region: draft.region.trim() || null,
    });
    // The page reads everything again for the changed team, so the progress is stored first.
    try { await onDone(); } finally { onSaved(data); }
  });

  return (
    <StepFrame busy={Boolean(busy)} error={error} onReload={() => void run('reload', 'Could not load the team.', onReload)} dirty={dirty} onSubmit={save} onSkip={onSkip} onPrevious={onPrevious} onDirty={onDirty}>
      <TeamProgramsField programs={draft.programs} disabled={Boolean(busy)} onChange={(programs) => setDraft({ ...draft, programs })} />
      <CountryRegionFields country={draft.country} region={draft.region} disabled={Boolean(busy)} onChange={(next) => setDraft({ ...draft, ...next })} />
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>These decide which hints you see. With no program chosen there are none.</Typography>
      <HintNote hint={hintFor(hints, 'programs')} />
    </StepFrame>
  );
}
