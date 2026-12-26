import { useCallback, useEffect, useRef, useState } from 'react';
import { Link as RouterLink, useLocation, useNavigate } from 'react-router-dom';
import axios from 'axios';
import {
  Alert, Box, Chip, CircularProgress, ListItemButton, ListItemText, Paper, Stack, ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import EventIcon from '@mui/icons-material/Event';
import History from '@mui/icons-material/History';
import SortByAlpha from '@mui/icons-material/SortByAlpha';
import { ManagementButton as Button, ManagementList, stripedRows } from '../manage/ManagementControls';
import type { TeamIdentity } from '../../../services/api';
import { plannedApi, type Planned, type PlannedList } from '../../../services/teamPlanned';
import { tagBoards, type ActivityKind, type ActivityList, type Header } from '../../../services/teamTagBoards';
import { activityPath, kindLabel, openFor, plannedPath } from '../../../utils/activities';
import { getErrorMessage } from '../../../utils/apiErrors';
import { kindCounts, lastOfEachKind } from '../../../utils/planned';
import { attendance, teamTime } from '../../../utils/tagBoard';
import { openTeamSocket } from '../../../utils/teamSocket';
import { activitySections } from '../teamAreas';
import MoreMenu from '../../shared/MoreMenu';
import ComingUp from './ComingUp';
import MeetingDialog, { type MeetingDraft } from './MeetingDialog';
import PlanDialog from './PlanDialog';
import { StartPlanned } from './PlannedActions';
import RosterLayoutsDialog from './RosterLayoutsDialog';
import SheetDialog from './SheetDialog';
import StartActivity from './StartActivity';
import TagBoard from './TagBoard';

type Props = { team: number; locations: TeamIdentity[] };
const panelPadding = { p: { xs: 2, sm: 3 } };
const wrap = { display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' };

// ========== ONE ACTIVITY ==========
export function OneActivity({ team, id, locations }: Props & { id: number }) {
  const navigate = useNavigate();
  const [board, setBoard] = useState<Header>();
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    tagBoards(team).header(id, false).then(({ data }) => {
      if (active) setBoard(data);
    }).catch(err => {
      if (!active) return;
      const missing = axios.isAxiosError(err) && err.response?.status === 404;
      setError(missing ? 'This activity is not here. The link may be for another team.' : getErrorMessage(err, 'Could not load the activity.'));
    });
    return () => { active = false; };
  }, [team, id]);
  if (error) return <Alert severity="error" action={<Button color="inherit" onClick={() => navigate(activityPath(team))}>All activities</Button>}>{error}</Alert>;
  if (!board) return <CircularProgress aria-label="Loading the activity" />;
  return <TagBoard team={team} initial={board} locations={locations} />;
}

/** Up to this many past activities, the newest of each kind is in plain sight. */
const FEW = 5;

// ========== THE LIST ==========
export function ActivitiesList({ team, locations }: Props) {
  const navigate = useNavigate();
  const { hash, key } = useLocation();
  const go = (id: number) => navigate(activityPath(team, id));
  const [list, setList] = useState<ActivityList>();
  const [error, setError] = useState('');
  const [offline, setOffline] = useState(false);
  const [dialog, setDialog] = useState<'start' | 'plan' | 'log' | 'sheet' | 'layouts'>();
  const [plans, setPlans] = useState<PlannedList>();
  // The planned activity being started, or recorded as a past one.
  const [starting, setStarting] = useState<Planned>();
  const [recording, setRecording] = useState<Planned>();
  const [kind, setKind] = useState<ActivityKind>();
  // Typed in Add a past activity for one that isn't over, and carried into Start an activity.
  const [draft, setDraft] = useState<MeetingDraft>();
  const [sort, setSort] = useState('recent');
  const [now, setNow] = useState(Date.now);
  // Only the latest answer counts when two reads overlap.
  const request = useRef(0);
  const load = useCallback(async (background = false) => {
    const mine = ++request.current;
    try {
      const [{ data }, planned] = await Promise.all([tagBoards(team).list(background), plannedApi(team).list(background)]);
      if (mine !== request.current) return;
      setList(data);
      setPlans(planned.data);
      setNow(Date.now());
      setError('');
    } catch (err) {
      if (mine === request.current) setError(getErrorMessage(err, 'Could not load the activities.'));
    }
  }, [team]);
  useEffect(() => {
    void load();
    return () => { request.current++; };
  }, [load]);

  // ---------- Live: any activity opening, closing or changing reads the list again ----------
  useEffect(() => {
    let timer = 0;
    // Thirty people arriving in a minute is one read a second, not thirty.
    const soon = () => { timer ||= window.setTimeout(() => { timer = 0; void load(true); }, 1000); };
    const close = openTeamSocket(`tag-boards/team/${team}`, {
      opened: () => { setOffline(false); soon(); },
      received: event => { if (JSON.parse(event.data).type === 'tag_boards_changed') soon(); },
      dropped: () => setOffline(true),
    });
    return () => { window.clearTimeout(timer); close(); };
  }, [team, load]);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60000);
    return () => window.clearInterval(timer);
  }, []);

  const ready = Boolean(list && plans);
  useEffect(() => {
    if (!ready || !Object.values(activitySections).includes(hash.slice(1))) return;
    // The list may have loaded after navigation to a section.
    const heading = document.getElementById(hash.slice(1));
    heading?.focus({ preventScroll: true });
    // The first section is already in view under the page's title.
    heading?.scrollIntoView({ block: hash.slice(1) === activitySections.open ? 'nearest' : 'start' });
  }, [ready, hash, key]);

  if (!list || !plans) return error ? <Alert severity="error" action={<Button color="inherit" onClick={() => { setError(''); void load(); }}>Retry</Button>}>{error}</Alert>
    : <CircularProgress aria-label="Loading activities" />;
  const open = list.boards.filter(item => !item.closed_at);
  const closed = list.boards.filter(item => item.closed_at);
  const counts = kindCounts(closed);
  // A kind that is gone from the list, after a correction, filters nothing.
  const chosen = counts.some(item => item.kind === kind) ? kind : undefined;
  const shown = chosen ? closed.filter(item => item.kind === chosen) : closed;
  const newest = [...shown].sort((a, b) => Date.parse(b.opened_at) - Date.parse(a.opened_at));
  const last = lastOfEachKind(closed);
  const past = sort === 'recent' ? newest : [...shown].sort((a, b) => a.name.localeCompare(b.name));
  const names = [...new Set(list.boards.map(item => item.name))];
  const dismiss = () => { setDialog(undefined); setDraft(undefined); setStarting(undefined); setRecording(undefined); };
  const row = (item: Header) => <li key={item.id}>
    <ListItemButton component={RouterLink} to={activityPath(team, item.id)} 
      sx={{ flexWrap: 'wrap', gap: 1, minHeight: 48, width: 'calc(100% + 16px)', mx: -1, my: -0.5, px: 1, py: 0.5, borderRadius: 1 }}>
      <ListItemText sx={{ overflowWrap: 'anywhere', flex: '1 1 200px' }} primary={item.name} 
        secondary={(item.closed_at ? [kindLabel(item.kind), teamTime(item.opened_at, item.timezone), item.keeper, attendance(item)]
          : [kindLabel(item.kind), item.keeper && `Run by ${item.keeper}`, attendance(item), openFor(item.opened_at, now)]).filter(Boolean).join(' · ')}
        slotProps={{
          primary: { sx: { color: theme => theme.palette.primary[theme.palette.mode === 'light' ? 'dark' : 'main'] } }
        }} />
      {/* What there is to read, for whoever missed it. */}
      {item.closed_at && item.has_notes && <Chip size="small" variant="outlined" label="Notes" />}
      {item.closed_at && item.has_report && <Chip size="small" variant="outlined" label="After-action report" />}
      {!!item.pending_count && <Chip size="small" color="warning" label={`${item.pending_count} to confirm`} />}
    </ListItemButton>
  </li>;

  return (
    <Stack spacing={2}>
      {/* The start button is here rather than a FAB: DESIGN.md "List Page Header". */}
      {/* Each shows for those who may start one, make a blank sheet, or set up its layouts. */}
      {(list.actions.open || list.actions.sheet || list.actions.manage_templates) && <Box sx={wrap}>
        {list.actions.open && <Button variant="contained" startIcon={<AddIcon />} onClick={() => setDialog('start')}>Start an activity</Button>}
        {plans.actions.plan && <Button variant="outlined" startIcon={<EventIcon />} onClick={() => setDialog('plan')}>Plan an activity</Button>}
        <MoreMenu items={[
          list.actions.sheet && { label: 'Sign-in sheet', onClick: () => setDialog('sheet') },
          list.actions.manage_templates && { label: 'Sheet layouts', onClick: () => setDialog('layouts') },
        ]} />
      </Box>}
      {error && <Alert severity="error">{error}</Alert>}
      {offline && <Alert severity="warning">Live updates paused. Reconnecting…</Alert>}
      {/* ---------- Open now ---------- */}
      <Paper component="section" sx={panelPadding}>
        <Typography id={activitySections.open} tabIndex={-1} component="h2" variant="h6" gutterBottom>Open now</Typography>
        {open.length ? <Stack component="ul" spacing={0.5} sx={stripedRows}>{open.map(row)}</Stack>
          : <Typography sx={{
          color: "text.secondary"
        }}>Nothing is open.</Typography>}
      </Paper>
      <ComingUp team={team} plans={plans.planned} empty="Nothing is planned." start={setStarting} record={setRecording} answered={() => void load()} />
      {/* ---------- The last one of each kind ---------- */}
      {/* With only a few, the past list just below shows them all already. */}
      {closed.length > FEW && <Paper component="section" sx={panelPadding}>
        <Typography component="h2" variant="h6" gutterBottom>Last of each kind</Typography>
        <Stack component="ul" spacing={0.5} sx={stripedRows}>{last.map(row)}</Stack>
      </Paper>}
      {/* ---------- Past activities ---------- */}
      <Paper component="section" sx={panelPadding}>
        <Box sx={{ ...wrap, justifyContent: 'space-between', mb: 1 }}>
          <Typography id={activitySections.past} tabIndex={-1} component="h2" variant="h6">Past activities</Typography>
          <Box sx={wrap}>
            {/* Here, and not beside Start an activity, so it isn't taken for the way to start one. */}
            {list.actions.log_meeting && <Button variant="outlined" onClick={() => setDialog('log')}>Add a past activity</Button>}
            <ToggleButtonGroup exclusive size="small" value={sort} onChange={(_, next) => next && setSort(next)}>
              <Tooltip title="Newest first"><ToggleButton value="recent" aria-label="Newest first"><History fontSize="small" /></ToggleButton></Tooltip>
              <Tooltip title="Sort alphabetically"><ToggleButton value="name" aria-label="Sort alphabetically"><SortByAlpha fontSize="small" /></ToggleButton></Tooltip>
            </ToggleButtonGroup>
          </Box>
        </Box>
        {counts.length > 1 && <Box role="group" aria-label="Kind" sx={{ display: 'flex', gap: 1, overflowX: 'auto', mb: 1 }}>
          {counts.map(item => <Chip key={item.kind} size="small" clickable label={`${item.label} (${item.count})`} aria-pressed={chosen === item.kind} sx={{ flexShrink: 0 }}
            color={chosen === item.kind ? 'primary' : 'default'} variant={chosen === item.kind ? 'filled' : 'outlined'}
            onClick={() => setKind(chosen === item.kind ? undefined : item.kind)} />)}
        </Box>}
        <ManagementList items={past} label="past activities" empty="No past activities."
          matches={(item, query) => `${item.name} ${kindLabel(item.kind)}`.toLowerCase().includes(query)} render={row} />
      </Paper>
      {/* ---------- Dialogs ---------- */}
      {dialog === 'start' && <StartActivity team={team} open={open} checkMinutes={list.check_minutes} locations={locations} names={names} draft={draft} dismiss={dismiss} go={go} />}
      {dialog === 'plan' && <PlanDialog team={team} mayShare={plans.actions.share_on_section_calendar} locations={locations} names={names} dismiss={dismiss} done={plan => navigate(plannedPath(team, plan.id))} />}
      {starting && <StartPlanned team={team} plan={starting} dismiss={dismiss} go={go} />}
      {recording && <MeetingDialog team={team} mode="log" planned={recording} locations={locations} names={names} dismiss={dismiss} done={result => go(result.id)} />}
      {dialog === 'log' && <MeetingDialog team={team} mode="log" locations={locations} names={names} dismiss={dismiss} done={result => go(result.id)}
        startInstead={list.actions.open ? typed => { setDraft(typed); setDialog('start'); } : undefined} />}
      {dialog === 'sheet' && <SheetDialog team={team} names={names} dismiss={dismiss} />}
      {dialog === 'layouts' && <RosterLayoutsDialog team={team} dismiss={dismiss} />}
    </Stack>
  );
}
