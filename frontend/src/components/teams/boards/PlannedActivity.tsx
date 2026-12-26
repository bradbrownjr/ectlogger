import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Chip, CircularProgress, Link, Paper, Stack, Typography } from '@mui/material';
import { Link as RouterLink } from 'react-router-dom';
import CalendarButton from '../../CalendarButton';
import MoreMenu from '../../shared/MoreMenu';
import BackArrow from '../BackArrow';
import { ManagementButton as Button } from '../manage/ManagementControls';
import type { TeamIdentity } from '../../../services/api';
import { plannedApi, type PlannedDetail } from '../../../services/teamPlanned';
import { activityPath, kindLabel, kindLabels, plannedPath } from '../../../utils/activities';
import { getErrorMessage } from '../../../utils/apiErrors';
import { SessionDetails } from './SessionFields';
import { purposeLabels } from '../../../utils/meeting';
import { usePageName } from '../../../utils/pageTitle';
import { isToday, planEvent, planTimes, planWhen, repeatLabel } from '../../../utils/planned';
import { sheetDate } from '../../../utils/signInSheet';
import { teamTime, zoneName } from '../../../utils/tagBoard';
import { openTeamSocket } from '../../../utils/teamSocket';
import BoardCode from './BoardCode';
import { ComingAnswer, WhosComing } from './ComingAnswer';
import MeetingDialog from './MeetingDialog';
import PlanDialog from './PlanDialog';
import { CancelPlanned, StartPlanned } from './PlannedActions';
import ExerciseDialog from '../exercises/ExerciseDialog';

const wrap = { display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' };

// ========== ONE PLANNED ACTIVITY ==========
// Where a printed QR code leads. Once somebody starts the activity it goes to the activity itself, by itself,
// so whoever scanned the code early only has to wait. A repeating activity's code works on every date.
export default function PlannedActivity({ team, id, locations }: { team: number; id: number; locations: TeamIdentity[] }) {
  const navigate = useNavigate();
  const [plan, setPlan] = useState<PlannedDetail>();
  const [error, setError] = useState('');
  const [failure, setFailure] = useState('');
  const [busy, setBusy] = useState(false);
  const [dialog, setDialog] = useState<'start' | 'change' | 'cancel' | 'record' | 'exercise'>();
  usePageName(plan?.name);
  // Only the latest answer counts when two reads overlap.
  const request = useRef(0);
  const load = useCallback(async (background = false) => {
    const mine = ++request.current;
    try {
      const { data } = await plannedApi(team).read(id, background);
      if (mine !== request.current) return;
      const board = data.open_board_id ?? (data.next ? null : data.board_id);
      if (board) navigate(activityPath(team, board), { replace: true });
      else setPlan(data);
      setError('');
    } catch (err) {
      if (mine !== request.current) return;
      const missing = axios.isAxiosError(err) && err.response?.status === 404;
      if (missing || !background) setError(missing ? 'This planned activity is not here. It may have been removed.' : getErrorMessage(err, 'Could not load the plan.'));
    }
  }, [team, id, navigate]);
  useEffect(() => {
    void load();
    return () => { request.current++; };
  }, [load]);
  // Somebody starting it takes everyone here to it. The timer covers a dropped connection.
  useEffect(() => {
    const close = openTeamSocket(`tag-boards/team/${team}`, {
      opened: () => undefined,
      received: event => { if (JSON.parse(event.data).type === 'tag_boards_changed') void load(true); },
      dropped: () => undefined,
    });
    const timer = window.setInterval(() => void load(true), 30000);
    return () => { close(); window.clearInterval(timer); };
  }, [team, load]);

  if (error && !plan) return <Alert severity="error" action={<Button color="inherit" onClick={() => navigate(activityPath(team))}>All activities</Button>}>{error}</Alert>;
  if (!plan) return <CircularProgress aria-label="Loading the plan" />;
  const act = async (send: () => Promise<unknown>, after: () => void) => {
    setBusy(true);
    setFailure('');
    try {
      await send();
      after();
    } catch (err) {
      setFailure(getErrorMessage(err, 'Could not save the change.'));
      void load(true);
    } finally {
      setBusy(false);
    }
  };
  const go = (board: number) => navigate(activityPath(team, board), { replace: true });
  const { actions } = plan;
  const over = Boolean(plan.board_id);
  const waiting = !over && !plan.cancelled && !plan.past;
  const repeats = plan.repeat && repeatLabel(plan.repeat, plan.repeat_last, plan.repeat_from);
  const code = { team, id, planned: true, name: plan.name, kind: kindLabels[plan.kind],
    lines: [repeats ? `${repeats}, ${planTimes(plan)}` : planWhen(plan, new Date(0)), plan.place].filter((line): line is string => Boolean(line)) };

  return (
    <Stack spacing={2} sx={{ overflowWrap: 'anywhere' }}>
      <Box sx={wrap}>
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, minWidth: 0 }}>
          <BackArrow to={activityPath(team)} label="Back to activities" />{plan.name}
        </Typography>
        {plan.cancelled ? <Chip size="small" color="warning" label="Cancelled" /> : waiting && <Chip size="small" label="Planned" />}
      </Box>
      {failure && <Alert severity="error" onClose={() => setFailure('')}>{failure}</Alert>}
      {/* ---------- A date that is over, cancelled or was never started ---------- */}
      {over && <Alert severity="info" action={<Button color="inherit" onClick={() => go(plan.board_id!)}>See what happened</Button>}>This date is over.</Alert>}
      {plan.past && !over && !plan.cancelled && <Alert severity="info" action={actions.record && <Button color="inherit" onClick={() => setDialog('record')}>Add to past</Button>}>
        This date has passed, and it wasn't started in ECTLogger.
      </Alert>}
      {plan.next && <Alert severity="info" action={<Button color="inherit" onClick={() => navigate(plannedPath(team, plan.next!.id))}>Next date</Button>}>
        The next one is {teamTime(plan.next.starts_at, plan.timezone)}.
      </Alert>}
      {/* Whoever scanned the code at the door before anyone pressed Start. */}
      {waiting && isToday(plan) && <Alert severity="info">Not started yet. This page changes when it starts, and you can tag in then.</Alert>}

      {/* ========== WHAT, WHEN AND WHERE ========== */}
      <Paper component="section" aria-label="About this activity" sx={{ p: { xs: 2, sm: 3 } }}>
        <Box sx={{ display: 'flex', gap: 3, justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <Stack spacing={0.5} sx={{ minWidth: 0 }}>
            <Typography sx={{
              fontWeight: "bold"
            }}>{planWhen(plan)}</Typography>
            <Typography>{[kindLabels[plan.kind], plan.place].filter(Boolean).join(' · ')}</Typography>
            {repeats && <Typography>{repeats}</Typography>}
            <SessionDetails session={plan.training_session} />
            {!!plan.purposes.length && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{plan.purposes.map(item => purposeLabels[item]).join(', ')}</Typography>}
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{plan.planned_by && `Planned by ${plan.planned_by}. `}Times are in {zoneName(plan.timezone)}.</Typography>
            {plan.details && <Typography sx={{ whiteSpace: 'pre-wrap', pt: 1 }}>{plan.details}</Typography>}
          </Stack>
          {waiting && actions.code && <Box sx={{ display: { xs: 'none', sm: 'block' }, flexShrink: 0 }}><BoardCode {...code} onBoard /></Box>}
        </Box>
        {actions.answer && <Box sx={{ mt: 2 }}>
          <Typography component="h2" variant="subtitle2" gutterBottom>Are you coming?</Typography>
          <ComingAnswer team={team} plan={plan} done={setPlan} />
        </Box>}
        <Box sx={{ ...wrap, mt: 2 }}>
          {/* It stands out on the day. */}
          {actions.start && <Button variant={isToday(plan) ? 'contained' : 'outlined'} onClick={() => setDialog('start')}>Start</Button>}
          {waiting && actions.code && <Box sx={{ display: { sm: 'none' } }}><BoardCode {...code} onBoard={false} /></Box>}
          {waiting && <CalendarButton event={planEvent(team, plan, window.location.origin)} feed={false} />}
          {actions.change && waiting && <Button variant="outlined" onClick={() => setDialog('change')}>Change</Button>}
          {actions.restore && <Button variant="outlined" busy={busy} onClick={() => act(() => plannedApi(team).restore(plan.id, plan.version), () => void load())}>Put it back</Button>}
          <MoreMenu items={[
            actions.change && { label: 'Exercise details', onClick: () => setDialog('exercise') },
            actions.change && plan.past && { label: 'Move to a new date', onClick: () => setDialog('change') },
            actions.remove && { label: 'Remove from the list', danger: true, disabled: busy,
              onClick: () => void act(() => plannedApi(team).remove(plan.id, plan.version), () => navigate(activityPath(team))) },
            actions.cancel && { label: 'Cancel this activity', danger: true, onClick: () => setDialog('cancel') },
          ]} />
        </Box>
      </Paper>
      {waiting && <WhosComing plan={plan} />}
      {/* ---------- Something to read before coming ---------- */}
      {plan.last && plan.last.id !== plan.board_id && <Typography>
        Last {kindLabel(plan.last.kind).toLowerCase()}: <Link component={RouterLink} to={activityPath(team, plan.last.id)}>{plan.last.name}</Link>, {sheetDate(plan.last.date)}
      </Typography>}

      {dialog === 'start' && <StartPlanned team={team} plan={plan} dismiss={() => setDialog(undefined)} go={go} />}
      {dialog === 'change' && <PlanDialog team={team} plan={plan} mayShare={plan.actions.share_on_section_calendar} locations={locations} dismiss={() => setDialog(undefined)} done={() => { setDialog(undefined); void load(); }} />}
      {dialog === 'cancel' && <CancelPlanned team={team} plan={plan} dismiss={() => setDialog(undefined)} done={() => { setDialog(undefined); void load(); }} />}
      {dialog === 'exercise' && <ExerciseDialog team={team} kind="planned" id={plan.id} name={plan.name} dismiss={() => setDialog(undefined)} done={() => setDialog(undefined)} />}
      {dialog === 'record' && <MeetingDialog team={team} mode="log" planned={plan} locations={locations} dismiss={() => setDialog(undefined)} done={result => go(result.id)} />}
    </Stack>
  );
}
