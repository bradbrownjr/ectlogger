import { useCallback, useEffect, useRef, useState } from 'react';
import { Link as RouterLink, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import {
  Alert, Box, Chip, CircularProgress, ListItemButton, ListItemText, Stack, ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import History from '@mui/icons-material/History';
import SortByAlpha from '@mui/icons-material/SortByAlpha';
import { ManagementButton as Button, ManagementList, stripedRows } from '../manage/ManagementControls';
import type { TeamIdentity } from '../../../services/api';
import { tagBoards, type ActivityList, type Header } from '../../../services/teamTagBoards';
import { activityAddress, activityPath, kindLabel, openFor } from '../../../utils/activities';
import { getErrorMessage } from '../../../utils/apiErrors';
import { attendance, teamTime } from '../../../utils/tagBoard';
import { openTeamSocket } from '../../../utils/teamSocket';
import MeetingDialog from './MeetingDialog';
import RosterLayoutsDialog from './RosterLayoutsDialog';
import SheetDialog from './SheetDialog';
import StartActivity from './StartActivity';
import TagBoard from './TagBoard';

type Props = { team: number; locations: TeamIdentity[] };
const wrap = { display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' };

// ========== THE ACTIVITIES TAB ==========
/** The address says what shows: the list, or one activity. Opening the tab always lands on the list. */
export default function Activities({ team, locations }: Props) {
  const [params, setParams] = useSearchParams();
  const { id } = activityAddress(params);
  const go = (next?: number) => setParams(current => {
    const updated = new URLSearchParams(current);
    updated.set('tab', 'activities');
    updated.delete('board');
    if (next) updated.set('activity', String(next));
    else updated.delete('activity');
    return updated;
  });
  return id ? <OneActivity key={id} team={team} id={id} locations={locations} back={() => go()} />
    : <List team={team} locations={locations} go={go} />;
}

// ========== ONE ACTIVITY ==========
function OneActivity({ team, id, locations, back }: Props & { id: number; back: () => void }) {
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
  if (error) return <Alert severity="error" action={<Button color="inherit" onClick={back}>All activities</Button>}>{error}</Alert>;
  if (!board) return <CircularProgress aria-label="Loading the activity" />;
  return <TagBoard team={team} initial={board} locations={locations} back={back} />;
}

// ========== THE LIST ==========
function List({ team, locations, go }: Props & { go: (id: number) => void }) {
  const [list, setList] = useState<ActivityList>();
  const [error, setError] = useState('');
  const [offline, setOffline] = useState(false);
  const [dialog, setDialog] = useState<'start' | 'log' | 'sheet' | 'layouts'>();
  const [sort, setSort] = useState('recent');
  const [now, setNow] = useState(Date.now);
  // Only the latest answer counts when two reads overlap.
  const request = useRef(0);
  const load = useCallback(async (background = false) => {
    const mine = ++request.current;
    try {
      const { data } = await tagBoards(team).list(background);
      if (mine !== request.current) return;
      setList(data);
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
      opened: retried => { setOffline(false); if (retried) soon(); },
      received: event => { if (JSON.parse(event.data).type === 'tag_boards_changed') soon(); },
      dropped: () => setOffline(true),
    });
    return () => { window.clearTimeout(timer); close(); };
  }, [team, load]);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60000);
    return () => window.clearInterval(timer);
  }, []);

  if (!list) return error ? <Alert severity="error" action={<Button color="inherit" onClick={() => { setError(''); void load(); }}>Retry</Button>}>{error}</Alert>
    : <CircularProgress aria-label="Loading activities" />;
  const open = list.boards.filter(item => !item.closed_at);
  const closed = list.boards.filter(item => item.closed_at);
  const past = sort === 'recent' ? closed : [...closed].sort((a, b) => a.name.localeCompare(b.name));
  const names = [...new Set(list.boards.map(item => item.name))];
  const dismiss = () => setDialog(undefined);
  const row = (item: Header) => <li key={item.id}>
    <ListItemButton component={RouterLink} to={activityPath(team, item.id)} sx={{ flexWrap: 'wrap', gap: 1, minHeight: 48 }}>
      <ListItemText sx={{ overflowWrap: 'anywhere', flex: '1 1 200px' }} primary={item.name} primaryTypographyProps={{ color: 'primary' }}
        secondary={(item.closed_at ? [kindLabel(item.kind), teamTime(item.opened_at, item.timezone), item.keeper, attendance(item)]
          : [kindLabel(item.kind), item.keeper && `Run by ${item.keeper}`, attendance(item), openFor(item.opened_at, now)]).filter(Boolean).join(' · ')} />
      {!!item.pending_count && <Chip size="small" color="warning" label={`${item.pending_count} to confirm`} />}
    </ListItemButton>
  </li>;

  return <Stack spacing={2}>
    {/* The start button is here rather than a FAB: DESIGN.md "List Page Header". */}
    {/* Each shows for those who may start one, type in a past meeting, make a blank sheet, or set up its layouts. */}
    {(list.actions.open || list.actions.log_meeting || list.actions.sheet || list.actions.manage_templates) && <Box sx={wrap}>
      {list.actions.open && <Button variant="contained" startIcon={<AddIcon />} onClick={() => setDialog('start')}>Start an activity</Button>}
      {list.actions.log_meeting && <Button variant="outlined" onClick={() => setDialog('log')}>Log a meeting</Button>}
      {list.actions.sheet && <Button variant="outlined" onClick={() => setDialog('sheet')}>Sign-in sheet</Button>}
      {list.actions.manage_templates && <Button onClick={() => setDialog('layouts')}>Sheet layouts</Button>}
    </Box>}
    {error && <Alert severity="error">{error}</Alert>}
    {offline && <Alert severity="warning">Live updates paused. Reconnecting…</Alert>}
    {/* ---------- Open now ---------- */}
    <Box component="section">
      <Typography component="h2" variant="h6" gutterBottom>Open now</Typography>
      {open.length ? <Stack component="ul" spacing={0.5} sx={stripedRows}>{open.map(row)}</Stack>
        : <Typography color="text.secondary">Nothing is open.</Typography>}
    </Box>
    {/* ---------- Past activities ---------- */}
    <Box component="section">
      <Box sx={{ ...wrap, justifyContent: 'space-between', mb: 1 }}>
        <Typography component="h2" variant="h6">Past activities</Typography>
        <ToggleButtonGroup exclusive size="small" value={sort} onChange={(_, next) => next && setSort(next)}>
          <Tooltip title="Newest first"><ToggleButton value="recent" aria-label="Newest first"><History fontSize="small" /></ToggleButton></Tooltip>
          <Tooltip title="Sort alphabetically"><ToggleButton value="name" aria-label="Sort alphabetically"><SortByAlpha fontSize="small" /></ToggleButton></Tooltip>
        </ToggleButtonGroup>
      </Box>
      <ManagementList items={past} label="past activities" empty="No past activities."
        matches={(item, query) => `${item.name} ${kindLabel(item.kind)}`.toLowerCase().includes(query)} render={row} />
    </Box>
    {/* ---------- Dialogs ---------- */}
    {dialog === 'start' && <StartActivity team={team} open={open} checkMinutes={list.check_minutes} locations={locations} names={names} dismiss={dismiss} go={go} />}
    {dialog === 'log' && <MeetingDialog team={team} mode="log" locations={locations} names={names} dismiss={dismiss} done={result => go(result.id)} />}
    {dialog === 'sheet' && <SheetDialog team={team} names={names} dismiss={dismiss} />}
    {dialog === 'layouts' && <RosterLayoutsDialog team={team} dismiss={dismiss} />}
  </Stack>;
}
