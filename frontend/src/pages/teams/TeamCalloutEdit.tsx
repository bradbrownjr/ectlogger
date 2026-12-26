import { useEffect, useState, type HTMLAttributes, type Key } from 'react';
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Autocomplete, Box, Button, Checkbox, Chip, CircularProgress, Container, FormControl, FormControlLabel, FormLabel, MenuItem, Paper, Radio, RadioGroup, Stack, TextField, Typography } from '@mui/material';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import FoldingFormSection from '../../components/forms/FoldingFormSection';
import TeamError from '../../components/teams/TeamError';
import AlsoText from '../../components/teams/callouts/AlsoText';
import { LinkFields } from '../../components/teams/callouts/CalloutDialogs';
import { ExerciseBanner } from '../../components/teams/callouts/CalloutNotice';
import PeoplePicker from '../../components/teams/callouts/PeoplePicker';
import { RequestFields } from '../../components/teams/callouts/ServiceRequest';
import { ManagementButton } from '../../components/teams/manage/ManagementControls';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamCalloutApi, type AudienceKind, type Callout, type CalloutOptions, type CalloutStage } from '../../services/teamCallouts';
import { getErrorMessage } from '../../utils/apiErrors';
import { chosenIds, EMPTY_REQUEST, leftOutText, OPEN_STAGES, requestInput, requestIsBlank, STAGES, wallTime, zoneNote, type RequestDraft } from '../../utils/callouts';
import { instant } from '../../utils/tagBoard';
import { PROGRAMS } from '../../utils/teams';

interface Draft {
  exercise: '' | 'exercise' | 'real';
  title: string; stage: CalloutStage; program: string; instructions: string;
  /** 'same' keeps the people already on it. */
  audience: AudienceKind | 'same' | '';
  units: number[]; people: number[];
  answer_by: string; valid_until: string; next_update_at: string;
  plan: string; activity: string; net: string;
}
const NEW: Draft = {
  exercise: '', title: '', stage: 'standby', program: '', instructions: '', audience: '', units: [], people: [],
  answer_by: '', valid_until: '', next_update_at: '', plan: '', activity: '', net: '',
};

// ========== OPEN OR CHANGE A CALLOUT ==========
// Opening asks for everything on one page. A change starts from the version in force and adds the next one;
// reopening a closed one is the same form with a stage to choose.
function Editor({ teamId, calloutId }: { teamId: number; calloutId?: number }) {
  const navigate = useNavigate();
  const { reloadCallouts } = useTeamWorkspace();
  const [options, setOptions] = useState<CalloutOptions>();
  const [callout, setCallout] = useState<Callout>();
  const [draft, setDraft] = useState<Draft>(NEW);
  const [request, setRequest] = useState<RequestDraft>(EMPTY_REQUEST);
  const [requestOpen, setRequestOpen] = useState(false);
  const [alsoText, setAlsoText] = useState(false);
  const [error, setError] = useState('');
  const [tried, setTried] = useState(false);
  const [changed, setChanged] = useState(false);
  const { busy, error: saveError, run } = useManagementMutation();

  useEffect(() => {
    let active = true;
    const api = teamCalloutApi(teamId);
    Promise.all([api.options(), calloutId === undefined ? undefined : api.get(calloutId)]).then(([choices, saved]) => {
      if (!active) return;
      setOptions(choices.data);
      if (!saved) return;
      const { revision, timezone: zone, exercise, actions } = saved.data;
      if (!actions.change && !actions.reopen) {
        setError('You cannot change this deployment.');
        return;
      }
      setCallout(saved.data);
      setDraft({ ...NEW, exercise: exercise ? 'exercise' : 'real', title: revision.title, stage: revision.stage === 'closed' ? 'standby' : revision.stage,
        program: revision.program ?? '', instructions: revision.instructions, audience: 'same', units: revision.audience?.unit_ids ?? [],
        answer_by: wallTime(revision.answer_by, zone), valid_until: wallTime(revision.valid_until, zone), next_update_at: wallTime(revision.next_update_at, zone),
        plan: revision.radio_plan?.version_id.toString() ?? '' });
    }).catch((err) => {
      if (!active) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      setError(status === 403 ? 'Only team administrators and roster managers can open deployments.' : status === 404 ? 'This deployment is not available.' : getErrorMessage(err, 'Could not load the form.'));
    });
    return () => { active = false; };
  }, [teamId, calloutId]);
  // Closing the tab with unsaved changes asks first.
  useEffect(() => {
    if (!changed) return undefined;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [changed]);

  const editing = calloutId !== undefined;
  const back = editing ? `/teams/${teamId}/deployments/${calloutId}` : `/teams/${teamId}/deployments`;
  const heading = !editing ? 'Open a deployment' : callout?.closed_at ? 'Reopen deployment' : 'Change deployment';
  const set = (change: Partial<Draft>) => { setDraft((current) => ({ ...current, ...change })); setChanged(true); };
  const text = (key: 'title' | 'instructions') => ({ value: draft[key], onChange: (e: { target: { value: string } }) => set({ [key]: e.target.value }) });
  const time = (key: 'answer_by' | 'valid_until' | 'next_update_at', label: string) => <TextField label={label} type="datetime-local" value={draft[key]} fullWidth
    onChange={(e) => set({ [key]: e.target.value })} slotProps={{
    inputLabel: { shrink: true }
  }} />;

  const chosen = options && draft.audience && draft.audience !== 'same' ? chosenIds(options, draft.audience, draft.units, draft.people) : undefined;
  const problem = !draft.exercise ? 'Choose whether this is real or an exercise.' : !draft.title.trim() ? 'Enter a title.'
    : !draft.instructions.trim() ? 'Say what people are asked to do.' : !draft.audience ? 'Choose who this goes to.'
      : chosen && !chosen.length ? 'Nobody is in that choice yet.' : '';

  const audienceInput = (kind: AudienceKind | 'same') =>
    kind === 'same' ? null : { kind, unit_ids: kind === 'units' ? draft.units : [], membership_ids: kind === 'people' ? draft.people : [] };
  const save = () => {
    setTried(true);
    const { audience: kind } = draft;
    if (problem || !options || !kind) return;
    void run('save', editing ? 'Could not save the deployment.' : 'Could not open the deployment.', async () => {
      const zone = options.timezone;
      const api = teamCalloutApi(teamId);
      const content = {
        title: draft.title.trim(), stage: draft.stage, program: draft.program || null, instructions: draft.instructions.trim(),
        answer_by: instant(draft.answer_by, zone), valid_until: instant(draft.valid_until, zone), next_update_at: instant(draft.next_update_at, zone),
        radio_plan_version_id: Number(draft.plan) || null,
      };
      const audience = audienceInput(kind);
      const { data } = callout ? await api.revise(callout.id, { ...content, version: callout.version, audience, also_text: alsoText })
        : await api.open({ ...content, exercise: draft.exercise === 'exercise', audience: audience!, activity_id: Number(draft.activity) || null, net_id: Number(draft.net) || null, also_text: alsoText,
          request: requestIsBlank(request) ? null : { version: null, ...requestInput(request, zone) } });
      setChanged(false);
      reloadCallouts();
      navigate(`/teams/${teamId}/deployments/${data.id}`, { replace: true });
    });
  };

  const card = { p: { xs: 2, sm: 3 } };
  const kept = callout?.revision.radio_plan;
  const plans = options ? [...(kept && !options.radio_plans.some((plan) => plan.version_id === kept.version_id) ? [kept] : []), ...options.radio_plans] : [];
  return (
    <Stack spacing={2}>
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}>
        <BackArrow to={back} label={editing ? 'Back to the deployment' : 'Back to the deployments'} />{heading}
      </Typography>
      {draft.exercise === 'exercise' && <ExerciseBanner />}
      {error && <Alert severity="error">{error}</Alert>}
      {(!options || (editing && !callout)) && !error && <CircularProgress aria-label="Loading the form" />}
      {options && !error && (!editing || callout) && <Box component="form" noValidate onSubmit={(event) => { event.preventDefault(); save(); }}><Stack spacing={2}>
        {callout && <Alert severity="info">Saving makes version {callout.revision.number + 1}. Version {callout.revision.number} stays readable, marked replaced, and answers to it are kept.</Alert>}

        {/* ========== WHAT IS ASKED ========== */}
        <Paper sx={card}><Stack spacing={2}>
          {/* Fixed once open: an exercise can't turn into a real callout, or the other way. */}
          {!editing && <FormControl required error={tried && !draft.exercise}>
            <FormLabel>Real or an exercise?</FormLabel>
            <RadioGroup row value={draft.exercise} onChange={(e) => set({ exercise: e.target.value as Draft['exercise'] })}>
              <FormControlLabel value="real" control={<Radio />} label="Real" sx={{ minHeight: 44 }} />
              <FormControlLabel value="exercise" control={<Radio />} label="Exercise" sx={{ minHeight: 44 }} />
            </RadioGroup>
          </FormControl>}
          <TextField label="Title" required fullWidth {...text('title')} error={tried && !draft.title.trim()} placeholder="Coastal storm, Tuesday night" slotProps={{
            htmlInput: { maxLength: 200 }
          }} />
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <TextField select label="Stage" value={draft.stage} fullWidth onChange={(e) => set({ stage: e.target.value as CalloutStage })} helperText={STAGES[draft.stage].asks}>
              {OPEN_STAGES.map((stage) => <MenuItem key={stage} value={stage}>{STAGES[stage].label}</MenuItem>)}
            </TextField>
            <TextField select label="Program" value={draft.program} fullWidth onChange={(e) => set({ program: e.target.value })} helperText="A label only, such as SKYWARN or ARES">
              <MenuItem value="">None</MenuItem>
              {options.programs.map((program) => <MenuItem key={program} value={program}>{PROGRAMS[program] ?? program}</MenuItem>)}
            </TextField>
          </Stack>
          <TextField label="What people are asked to do" required fullWidth multiline minRows={3} {...text('instructions')} error={tried && !draft.instructions.trim()} placeholder="Say whether you can staff the EOC from 6 PM to midnight. Don't travel until you're assigned."
            slotProps={{
              htmlInput: { maxLength: 2000 }
            }} />
        </Stack></Paper>

        {/* ========== WHO ========== */}
        <Paper sx={card}><Stack spacing={2}>
          <FormControl required error={tried && !draft.audience}>
            <FormLabel>Who it goes to</FormLabel>
            <RadioGroup value={draft.audience} onChange={(e) => set({ audience: e.target.value as Draft['audience'] })}>
              {callout && <FormControlLabel value="same" control={<Radio />} label={`The ${callout.people?.length ?? 0} already on it`} sx={{ minHeight: 44 }} />}
              {options.whole_team && <FormControlLabel value="team" control={<Radio />} label="The whole team" sx={{ minHeight: 44 }} />}
              {options.units.length > 0 && <FormControlLabel value="units" control={<Radio />} label="Units" sx={{ minHeight: 44 }} />}
              <FormControlLabel value="people" control={<Radio />} label="People you pick" sx={{ minHeight: 44 }} />
            </RadioGroup>
          </FormControl>
          {draft.audience === 'units' && <Autocomplete multiple disableCloseOnSelect options={options.units} value={options.units.filter((unit) => draft.units.includes(unit.id))}
            getOptionLabel={(unit) => unit.name} getOptionKey={(unit) => unit.id} isOptionEqualToValue={(a, b) => a.id === b.id}
            onChange={(_, units) => set({ units: units.map((unit) => unit.id) })}
            renderValue={(units, tag) => units.map((unit, index) => <Chip size="small" {...tag({ index })} key={unit.id} label={unit.name} />)}
            renderOption={({ key, ...props }: HTMLAttributes<HTMLLIElement> & { key?: Key }, unit, { selected }) => <li key={key} {...props}><Checkbox checked={selected} sx={{ mr: 1 }} />{unit.name}</li>}
            renderInput={(params) => <TextField {...params} label="Units" helperText="Each includes the units under it" />} />}
          {draft.audience === 'people' && <PeoplePicker label="People" people={options.people} value={draft.people} onChange={(people) => set({ people })} />}
          {chosen && <Typography variant="body2">{chosen.length === 1 ? '1 person' : `${chosen.length} people`}. The list is set when you save; someone who joins later is not added.</Typography>}
          {/* Whoever a callout never goes to, so the number above can be checked against the roster. */}
          {draft.audience === 'team' && leftOutText(options.left_out) && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>Not included: {leftOutText(options.left_out)}.</Typography>}
        </Stack></Paper>

        {/* ========== WHEN ========== */}
        <Paper sx={card}>
          <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(3, minmax(0, 1fr))' } }}>
            {time('answer_by', 'Answer by')}{time('valid_until', 'Valid until')}{time('next_update_at', 'Next update')}
          </Box>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{zoneNote(options.timezone)} All optional.</Typography>
        </Paper>

        {/* ========== WHAT GOES WITH IT ========== */}
        <Paper sx={card}><Stack spacing={2}>
          <TextField select label="Radio plan" value={draft.plan} fullWidth onChange={(e) => set({ plan: e.target.value })}>
            <MenuItem value="">None</MenuItem>
            {plans.map((plan) => <MenuItem key={plan.version_id} value={String(plan.version_id)}>{plan.name}, version {plan.number}</MenuItem>)}
          </TextField>
          {/* On an open callout these have their own button, since they are not part of a version. */}
          {!editing && <LinkFields activities={options.activities} nets={options.nets} activity={draft.activity} net={draft.net} onChange={(links) => set(links)} />}
          {!editing && <FoldingFormSection id="deployment-request" title="Who asked for the team" optionCount={8} summary="Optional" showLabel="Show"
            chips={request.requested_by.trim() ? [request.requested_by.trim()] : []} expanded={requestOpen} onExpandedChange={setRequestOpen}>
            <Stack spacing={2}><RequestFields teamId={teamId} draft={request} onChange={(next) => { setRequest(next); setChanged(true); }} zone={options.timezone} /></Stack>
          </FoldingFormSection>}
        </Stack></Paper>

        {/* ========== ALSO TEXT PEOPLE: only while the team can use texts ========== */}
        {options.may_text && <Paper sx={card}><AlsoText teamId={teamId} checked={alsoText} onChange={(checked) => { setAlsoText(checked); setChanged(true); }}
          ask={draft.title.trim() && draft.audience && (!chosen || chosen.length > 0) ? {
            callout_id: calloutId ?? null, exercise: draft.exercise === 'exercise', title: draft.title.trim(), stage: draft.stage,
            answer_by: instant(draft.answer_by, options.timezone), audience: audienceInput(draft.audience) } : null} /></Paper>}

        {/* ========== SAVE ========== */}
        {tried && problem && <Alert severity="error">{problem}</Alert>}
        {saveError && <TeamError message={saveError} onReload={() => window.location.reload()} />}
        {!editing && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Opening it emails the people you chose who have an account and take these emails. You get a list of who to call.</Typography>}
        <Stack direction="row" spacing={1} sx={{
          justifyContent: "flex-end"
        }}>
          <Button component={RouterLink} to={back} variant="outlined" color="inherit" sx={{ minHeight: 44 }}>Cancel</Button>
          <ManagementButton type="submit" variant="contained" busy={Boolean(busy)}>{!editing ? 'Open deployment' : callout?.closed_at ? 'Reopen' : 'Save'}</ManagementButton>
        </Stack>
      </Stack></Box>}
    </Stack>
  );
}

export default function TeamCalloutEdit() {
  const { teamId, calloutId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 8 }}>
    <TeamTrail />
    <Editor key={`${teamId}-${calloutId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} calloutId={calloutId === undefined ? undefined : Number(calloutId)} />
  </Container>;
}
