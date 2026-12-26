import { useEffect, useRef, useState } from 'react';
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, IconButton, Paper, Stack, TextField, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import TeamError from '../../components/teams/TeamError';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import NewFrequencyDialog from '../../components/teams/radio/NewFrequencyDialog';
import PlanEntryFields, { type SharedFrequency } from '../../components/teams/radio/PlanEntryFields';
import { SharedNotes } from '../../components/teams/radio/PlanVersionView';
import { useAuth } from '../../contexts/AuthContext';
import api from '../../services/api';
import { teamRadioPlanApi, type RadioPlan, type RadioPlanWindow } from '../../services/teamRadioPlans';
import { getErrorMessage } from '../../utils/apiErrors';
import { moveEntry, PLAN_ROLES, type PlanRole } from '../../utils/channelPlan';
import { newEntry, PLAN_LIMITS, planDraft, planPayload, planProblem, type EntryDraft, type PlanDraft } from '../../utils/radioPlan';
import { zoneName } from '../../utils/tagBoard';

const EMPTY_WINDOW: RadioPlanWindow = { when: null, start: null, end: null };

// ========== RADIO PLAN EDITOR ==========
// Writes a plan's draft: a new plan's, the one already started, or one beside the adopted plan, which
// stays in force until the draft is adopted on the plan's page.
function Editor({ teamId, planId }: { teamId: number; planId?: number }) {
  const navigate = useNavigate();
  const [plan, setPlan] = useState<RadioPlan>();
  const [timeZone, setTimeZone] = useState('');
  const [frequencies, setFrequencies] = useState<SharedFrequency[]>([]);
  const [draft, setDraft] = useState<PlanDraft>();
  const [changed, setChanged] = useState(false);
  const [error, setError] = useState('');
  const [problem, setProblem] = useState('');
  // The line the New frequency window was opened from
  const [adding, setAdding] = useState<number>();
  const nextKey = useRef(-1);
  const action = useManagementMutation();

  useEffect(() => {
    let active = true;
    Promise.all([
      teamRadioPlanApi.list(teamId),
      planId === undefined ? undefined : teamRadioPlanApi.get(teamId, planId),
      // The whole shared list; the default reply stops at 100.
      api.get<SharedFrequency[]>('/frequencies', { params: { limit: 1000 } }),
    ]).then(([list, saved, shared]) => {
      if (!active) return;
      if (!list.data.may_edit) {
        setError("Only the team's administrators and library editors can change its radio plans.");
        return;
      }
      const source = saved?.data.draft ?? saved?.data.adopted;
      setPlan(saved?.data);
      setTimeZone(list.data.timezone);
      setFrequencies(shared.data);
      setDraft(planDraft(source));
    }).catch((err) => {
      if (active) setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'This radio plan is not available.' : getErrorMessage(err, 'Could not load the radio plan.'));
    });
    return () => { active = false; };
  }, [teamId, planId]);

  // Closing the tab with unsaved changes asks first.
  useEffect(() => {
    if (!changed) return undefined;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [changed]);

  const back = planId === undefined ? `/teams/${teamId}/radio-plans` : `/teams/${teamId}/radio-plans/${planId}`;
  const title = planId === undefined ? 'New radio plan' : 'Edit radio plan';
  const edit = (change: (current: PlanDraft) => PlanDraft) => {
    setDraft((current) => current && change(current));
    setChanged(true);
    setProblem('');
  };
  const set = (change: Partial<PlanDraft>) => edit((current) => ({ ...current, ...change }));
  const setWindow = (index: number, change: Partial<RadioPlanWindow>) =>
    edit((current) => ({ ...current, windows: current.windows.map((window, i) => (i === index ? { ...window, ...change } : window)) }));
  const setLine = (key: number, change: Partial<EntryDraft>) =>
    edit((current) => ({ ...current, entries: current.entries.map((entry) => (entry.key === key ? { ...entry, ...change } : entry)) }));
  // Lines move among those with the same role; the roles keep their order.
  const moveLine = (role: PlanRole, index: number, delta: -1 | 1) => edit((current) => ({
    ...current, entries: PLAN_ROLES.flatMap(({ value }) => {
      const lines = current.entries.filter((entry) => entry.role === value);
      return value === role ? moveEntry(lines, index, delta) : lines;
    }),
  }));
  const addLine = (role: PlanRole) => { const key = nextKey.current--; edit((current) => ({ ...current, entries: [...current.entries, newEntry(key, role)] })); };

  const save = () => {
    if (!draft) return;
    const missing = planProblem(draft);
    if (missing) {
      setProblem(missing);
      return;
    }
    void action.run('save', 'Could not save the draft.', async () => {
      const { data } = planId === undefined
        ? await teamRadioPlanApi.add(teamId, planPayload(draft))
        : await teamRadioPlanApi.saveDraft(teamId, planId, planPayload(draft), plan?.draft?.version ?? null);
      setChanged(false);
      navigate(`/teams/${teamId}/radio-plans/${data.id}?view=draft`, { replace: true });
    });
  };

  return (
    <Stack spacing={2}>
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}>
        <BackArrow to={back} label={planId === undefined ? 'Back to the radio plans' : 'Back to the plan'} />{title}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!draft && !error && <CircularProgress aria-label="Loading the radio plan" />}
      {draft && <Box component="form" noValidate onSubmit={(event) => { event.preventDefault(); save(); }}><Stack spacing={2}>
        {/* Shows when this starts or continues a draft beside a plan in force. */}
        {plan?.adopted && <Alert severity="info">Version {plan.adopted.number} stays in force until this draft is adopted.</Alert>}

        {/* ========== WHEN IT IS USED ========== */}
        <Paper sx={{ p: { xs: 2, sm: 3 } }}><Stack spacing={2}>
          <TextField label="Name" required value={draft.name} fullWidth placeholder="Storm activation" onChange={(e) => set({ name: e.target.value })} slotProps={{
            htmlInput: { maxLength: PLAN_LIMITS.name }
          }} />
          <TextField label="For" value={draft.purpose ?? ''} fullWidth multiline placeholder="Coastal storms and wide power outages" onChange={(e) => set({ purpose: e.target.value })} slotProps={{
            htmlInput: { maxLength: PLAN_LIMITS.text }
          }} />
          <TextField label="Start listening" value={draft.start_when ?? ''} fullWidth multiline placeholder="When the county EMA calls, or when phones are out" onChange={(e) => set({ start_when: e.target.value })} slotProps={{
            htmlInput: { maxLength: PLAN_LIMITS.text }
          }} />
          {/* ---------- Listening windows ---------- */}
          <Box role="group" aria-label="Listening windows">
            <Typography variant="subtitle2">Listening windows</Typography>
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                mb: 1
              }}>Times are {zoneName(timeZone)}, from the team's settings.</Typography>
            <Stack spacing={1.5}>
              {draft.windows.map((window, index) => <Box key={index} sx={{ display: 'grid', gap: 1, alignItems: 'center', gridTemplateColumns: { xs: '1fr 1fr 44px', sm: '1fr 150px 150px 44px' } }}>
                <TextField label="When" value={window.when ?? ''} placeholder="First ten minutes of each hour" sx={{ gridColumn: { xs: '1 / -1', sm: 'auto' } }} onChange={(e) => setWindow(index, { when: e.target.value })} slotProps={{
                  htmlInput: { maxLength: PLAN_LIMITS.when }
                }} />
                <TextField label="From" type="time" value={window.start ?? ''} onChange={(e) => setWindow(index, { start: e.target.value || null })} slotProps={{
                  inputLabel: { shrink: true }
                }} />
                <TextField label="To" type="time" value={window.end ?? ''} disabled={!window.start} onChange={(e) => setWindow(index, { end: e.target.value || null })} slotProps={{
                  inputLabel: { shrink: true }
                }} />
                <Tooltip title="Remove"><IconButton aria-label={`Remove listening window ${index + 1}`} color="error" sx={{ width: 44, height: 44 }}
                  onClick={() => set({ windows: draft.windows.filter((_, i) => i !== index) })}><DeleteOutlineIcon fontSize="small" /></IconButton></Tooltip>
              </Box>)}
            </Stack>
            {draft.windows.length < PLAN_LIMITS.windows && <Button startIcon={<AddIcon />} sx={{ mt: 1, minHeight: 44 }} onClick={() => set({ windows: [...draft.windows, EMPTY_WINDOW] })}>Add a window</Button>}
          </Box>
          <TextField label="If nobody is heard" value={draft.if_unheard ?? ''} fullWidth multiline placeholder="Call twice, wait five minutes, then go to the alternate" onChange={(e) => set({ if_unheard: e.target.value })} slotProps={{
            htmlInput: { maxLength: PLAN_LIMITS.text }
          }} />
          <TextField label="Who may order a switch" value={draft.switch_authority ?? ''} fullWidth multiline placeholder="Net control or the emergency coordinator" onChange={(e) => set({ switch_authority: e.target.value })} slotProps={{
            htmlInput: { maxLength: PLAN_LIMITS.text }
          }} />
        </Stack></Paper>

        {/* ========== THE LINES, BY ROLE ========== */}
        <SharedNotes entries={draft.entries} />
        {PLAN_ROLES.map(({ value: role, label }) => {
          const lines = draft.entries.filter((entry) => entry.role === role);
          return (
            <Paper key={role} component="section" aria-label={label} sx={{ p: { xs: 2, sm: 3 } }}><Stack spacing={1.5} sx={{
              alignItems: "stretch"
            }}>
              <Typography variant="h6" component="h2">{label}</Typography>
              {lines.map((entry, index) => <PlanEntryFields key={entry.key} entry={entry} label={`${label} ${index + 1}`} frequencies={frequencies}
                known={draft.entries.flatMap((other) => other.depends_on)} first={index === 0} last={index === lines.length - 1}
                onChange={(change) => setLine(entry.key, change)} onMove={(delta) => moveLine(role, index, delta)}
                onRemove={() => set({ entries: draft.entries.filter((other) => other.key !== entry.key) })}
                onNewFrequency={() => setAdding(entry.key)} />)}
              {/* Hidden at the limit that keeps the card on one page. */}
              {draft.entries.length < PLAN_LIMITS.entries && <Button startIcon={<AddIcon />} sx={{ alignSelf: 'flex-start', minHeight: 44 }} onClick={() => addLine(role)}>Add {label.toLowerCase()}</Button>}
            </Stack></Paper>
          );
        })}

        {/* ========== SAVE ========== */}
        {problem && <Alert severity="error">{problem}</Alert>}
        {action.error && <TeamError message={action.error} onReload={() => window.location.reload()} />}
        <Stack direction="row" spacing={1} sx={{
          justifyContent: "flex-end"
        }}>
          <Button component={RouterLink} to={back} variant="outlined" color="inherit" sx={{ minHeight: 44 }}>Cancel</Button>
          <Button type="submit" variant="contained" disabled={Boolean(action.busy)} sx={{ minHeight: 44 }}>Save draft</Button>
        </Stack>
      </Stack></Box>}
      {adding !== undefined && <NewFrequencyDialog onClose={() => setAdding(undefined)} onAdded={(added) => {
        setFrequencies((list) => [...list, added]);
        setLine(adding, { frequency_id: added.id, channel: added });
        setAdding(undefined);
      }} />}
    </Stack>
  );
}

export default function TeamRadioPlanEdit() {
  const { teamId, planId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 8 }}>
    <TeamTrail />
    <Editor key={`${teamId}-${planId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} planId={planId === undefined ? undefined : Number(planId)} />
  </Container>;
}
