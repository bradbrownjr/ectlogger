import { useCallback, useEffect, useState } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Paper, Stack, Typography } from '@mui/material';
import BackArrow from '../../components/teams/BackArrow';
import MemberDialog from '../../components/teams/MemberDialog';
import DecisionLog from '../../components/teams/setup/DecisionLog';
import { AppointmentStep, BackupStep, ProgramsStep } from '../../components/teams/setup/PeopleSteps';
import SettingsStep from '../../components/teams/setup/SettingsStep';
import StepFrame from '../../components/teams/setup/StepFrame';
import SetupSummary, { type SummaryLines } from '../../components/teams/setup/SetupSummary';
import { useTeamHints } from '../../components/teams/setup/useTeamHints';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, type TeamDetail, type TeamGrantResponse, type TeamMemberResponse, type TeamSettingResponse } from '../../services/api';
import { teamSetupApi, type SetupStepKey, type TeamSetupState } from '../../services/teamSetup';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { countryName } from '../../utils/teamPlaces';
import { nextStep, SETUP_STEPS, settingLines, setupStep, stepAfter, stepBefore } from '../../utils/teamSetup';
import { localDate, PROGRAMS, splitAppointments } from '../../utils/teams';

const panel = { p: { xs: 2, sm: 3 } };

/** Everything the steps show, read together so the summary is never half filled in. */
interface SetupData {
  state: TeamSetupState;
  settings: TeamSettingResponse[];
  members: TeamMemberResponse[];
  grants: TeamGrantResponse[];
  me: TeamMemberResponse | null;
}

async function loadSetup(team: TeamDetail): Promise<SetupData> {
  const { data: state } = await teamSetupApi.get(team.id);
  const [settings, roster, grants, me] = await Promise.all([
    teamApi.settings(team.id), teamApi.roster(team.id),
    // The API lists permissions only on a team that is not archived.
    state.may_change ? teamApi.grants(team.id).then(({ data }) => data) : Promise.resolve([]),
    state.my_membership_id === null ? Promise.resolve(null) : teamApi.member(team.id, state.my_membership_id).then(({ data }) => data),
  ]);
  return { state, settings: settings.data, members: roster.data.members, grants, me };
}

// ========== SETUP (team administrators) ==========
function AdministratorSetup({ team, onTeam }: { team: TeamDetail; onTeam: (team: TeamDetail) => void }) {
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState<SetupData>();
  const [error, setError] = useState('');
  // Whether the open step has unsaved typing, and what was clicked that would lose it.
  const [dirty, setDirty] = useState(false);
  const [leaving, setLeaving] = useState<() => void>();
  const hints = useTeamHints(team.id, `${team.programs.join()}/${team.country}`);

  const reload = useCallback(async () => { setData(await loadSetup(team)); }, [team]);
  useEffect(() => {
    let active = true;
    loadSetup(team).then((loaded) => { if (active) { setData(loaded); setError(''); } })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load Setup.')); });
    return () => { active = false; };
  }, [team]);

  // Closing the tab with unsaved typing asks first, as All steps, Skip and Previous do.
  useEffect(() => {
    if (!dirty) return undefined;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);
  const leave = (go: () => void) => { if (dirty) setLeaving(() => go); else go(); };

  // The open step is in the address, so Back and a refresh work. No step is the summary.
  const step = setupStep(params.get('step'));
  const open = (key?: SetupStepKey) => { setParams(key ? { step: key } : {}); window.scrollTo(0, 0); };

  if (error && !data) return <Alert severity="error">{error}</Alert>;
  if (!data) return <CircularProgress aria-label="Loading Setup" />;
  const { state, settings, members, grants, me } = data;

  const mark = async (key: SetupStepKey, status: 'done' | 'skipped') => {
    const { data: next } = await teamSetupApi.markStep(team.id, key, status);
    setData((current) => current && { ...current, state: next });
    setError('');
    open(stepAfter(key));
  };

  // ---------- One step ----------
  if (step && state.may_change) {
    const position = SETUP_STEPS.indexOf(step);
    const previous = stepBefore(step.key);
    const common = {
      onDone: () => mark(step.key, 'done'),
      onSkip: () => leave(() => { mark(step.key, 'skipped').catch((err) => setError(getErrorMessage(err, 'Could not skip this step.'))); }),
      onPrevious: previous && (() => leave(() => open(previous))),
      onDirty: setDirty,
    };
    return (
      <Paper sx={panel}>
        <Stack
          direction="row"
          spacing={1}
          sx={{
            alignItems: "center",
            justifyContent: "space-between"
          }}>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>Step {position + 1} of {SETUP_STEPS.length}</Typography>
          <Button onClick={() => leave(() => open())} sx={{ minHeight: 44 }}>All steps</Button>
        </Stack>
        <Typography variant="h6" component="h2" sx={{ mb: 2 }}>{step.title}</Typography>
        {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
        {step.key === 'backup_leader' && <BackupStep {...common} teamId={team.id} state={state} members={members}
          grants={grants} hints={hints} onSaved={reload} />}
        {step.key === 'appointment' && (me
          ? <AppointmentStep {...common} team={team} state={state} me={me} hints={hints} today={localDate()} onSaved={reload} />
          : <StepFrame busy={false} error="" dirty={false} disabled onSubmit={() => undefined} onSkip={common.onSkip} onPrevious={common.onPrevious}>
            <Typography>You have no record on this team&apos;s roster.</Typography>
          </StepFrame>)}
        {step.key === 'programs' && <ProgramsStep key={team.version ?? 0} {...common} team={team} hints={hints} onSaved={onTeam}
          onReload={async () => onTeam((await teamApi.get(team.id)).data)} />}
        {step.settings.length > 0 && <SettingsStep key={step.key} {...common} teamId={team.id} step={step} settings={settings} hints={hints}
          onReload={() => { reload().catch((err) => setError(getErrorMessage(err, 'Could not load Setup.'))); }}
          onSaved={(saved) => setData((current) => current && {
            ...current, settings: current.settings.map((item) => (item.key === saved.key ? saved : item)),
          })} />}
        {/* Shows when All steps, Skip or Previous is clicked with unsaved typing. */}
        {leaving && <MemberDialog title="Discard changes?" action="Discard" color="error" busy={false}
          onClose={() => setLeaving(undefined)} onSubmit={() => { setLeaving(undefined); leaving(); }}>
          <Typography>Your changes to this step aren&apos;t saved.</Typography>
        </MemberDialog>}
      </Paper>
    );
  }

  // ---------- Summary ----------
  const upcoming = nextStep(state.steps);
  const started = state.steps.some(({ status }) => status !== null);
  const titles = splitAppointments(me?.appointments, localDate()).current.filter((item) => item.title !== state.backup_title);
  const lines = Object.fromEntries(SETUP_STEPS.map((info) => [info.key, settingLines(info, settings)])) as SummaryLines;
  lines.backup_leader = [{ value: state.backup ? [state.backup.name, state.backup.callsign].filter(Boolean).join(' · ') : 'Nobody named' }];
  lines.appointment = titles.length
    ? titles.map((item) => ({ value: [item.title, item.appointed_by && `appointed by ${item.appointed_by}`].filter(Boolean).join(', ') }))
    : [{ value: 'Not recorded' }];
  lines.programs = [
    { label: 'Programs', value: team.programs.map((code) => PROGRAMS[code] ?? code).join(', ') || 'None' },
    { label: 'Country', value: [team.region, team.country && countryName(team.country)].filter(Boolean).join(', ') || 'Not set' },
  ];

  return (
    <>
      <Paper component="section" aria-label="Setup" sx={panel}>
        {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
        {!state.may_change && <Alert severity="info" sx={{ mb: 2 }}>This team is archived, so Setup is read only.</Alert>}
        {/* Shows until every step is done or skipped. */}
        {state.may_change && upcoming && <Box sx={{ mb: 2 }}>
          <Typography sx={{ mb: 1.5 }}>Your team works as it is. These are its choices, and you can change or skip any of them.</Typography>
          <Stack direction="row" useFlexGap spacing={1} sx={{
            flexWrap: "wrap"
          }}>
            <Button variant="contained" onClick={() => open(upcoming)} sx={{ minHeight: 44 }}>{started ? 'Continue' : 'Start'}</Button>
            <Button variant="outlined" color="inherit" component={RouterLink} to={`/teams/${team.id}`} sx={{ minHeight: 44 }}>Not now</Button>
          </Stack>
        </Box>}
        <SetupSummary steps={state.steps} lines={lines} mayChange={state.may_change} onEdit={open} />
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mt: 2
          }}>
          Setup records your team&apos;s choices. It doesn&apos;t certify the team or replace your SOP.
        </Typography>
      </Paper>
      <Decisions teamId={team.id} heading />
    </>
  );
}

// ========== DECISIONS (team staff) ==========
// The page is already titled Decisions for staff without Setup, so the heading is only for administrators.
function Decisions({ teamId, heading = false }: { teamId: number; heading?: boolean }) {
  return <Paper component="section" aria-label="Decisions" sx={panel}>
    {heading && <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Decisions</Typography>}
    <DecisionLog teamId={teamId} />
  </Paper>;
}

function SetupPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam, updateTeam } = useTeamWorkspace();
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    readTeam().then(({ data }) => { if (active) setTeam(data); }).catch((err) => {
      if (active) setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the team.'));
    });
    return () => { active = false; };
  }, [readTeam, teamId]);

  const actions = team?.actions;
  return (
    <Stack spacing={2}>
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
        {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
        {actions && !actions.see_setup ? 'Decisions' : 'Setup'}
        {!hasBar && team && <Typography
          component="span"
          variant="subtitle1"
          sx={{
            color: "text.secondary",
            minWidth: 0
          }}>{team.name}</Typography>}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!team && !error && <CircularProgress aria-label="Loading team" />}
      {/* Administrators get Setup, other team staff the decision log; the API applies the same rules. */}
      {team && actions?.see_setup && <AdministratorSetup team={team} onTeam={(detail) => { setTeam(detail); updateTeam(detail); }} />}
      {team && !actions?.see_setup && actions?.see_decisions && <Decisions teamId={team.id} />}
      {team && !actions?.see_setup && !actions?.see_decisions && <Paper sx={panel}><Typography>Only team staff can see this page.</Typography></Paper>}
    </Stack>
  );
}

export default function TeamSetup() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const id = Number(teamId);
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    {Number.isSafeInteger(id) && id > 0
      ? <SetupPage key={`${id}-${user?.id}-${adminModeOpen}`} teamId={id} />
      : <Alert severity="info">Team unavailable.</Alert>}
  </Container>;
}
