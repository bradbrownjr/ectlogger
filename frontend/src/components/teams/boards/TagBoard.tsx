import { useEffect, useRef, useState } from 'react';
import { Link as RouterLink, useSearchParams } from 'react-router-dom';
import {
  Alert, Box, Chip, CircularProgress, Fab, IconButton, Link, ListItemButton, ListItemText,
  Stack, ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import ArrowBack from '@mui/icons-material/ArrowBack';
import History from '@mui/icons-material/History';
import SortByAlpha from '@mui/icons-material/SortByAlpha';
import VolumeOff from '@mui/icons-material/VolumeOff';
import VolumeUp from '@mui/icons-material/VolumeUp';
import { ManagementButton as Button, ManagementList, stripedRows } from '../manage/ManagementControls';
import useLocalStorage from '../../../hooks/useLocalStorage';
import { useTagBoard } from '../../../hooks/useTagBoard';
import type { TeamIdentity } from '../../../services/api';
import { tagBoards, type Header, type Visit } from '../../../services/teamTagBoards';
import { playAlertTone, readyAlertTone } from '../../../utils/alertTone';
import { getErrorMessage } from '../../../utils/apiErrors';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../../utils/teamExport';
import { STORAGE_KEYS } from '../../../utils/localStorageKeys';
import { byPlace, heardSources, isOpen, isOverdue, newlyOverdue, personLabel, teamTime, zoneName } from '../../../utils/tagBoard';
import BoardDialog, { channels, type Command } from './BoardDialog';
import RosterLayoutsDialog from './RosterLayoutsDialog';
import SheetDialog from './SheetDialog';

type Props = { team: number; locations: TeamIdentity[] };
const states = { in: 'In', out: 'Out', en_route: 'En route' };
const events: Record<string, string> = {
  ...states, moved: 'Moved', edited: 'Edited', voided: 'Voided', expected_out_changed: 'Expected out changed',
  heard: 'Heard from', roll_call_unanswered: 'No answer to roll call',
};
const wrap = { display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' };

// ========== BOARD LIST ==========
export default function TagBoard({ team, locations }: Props) {
  const [list, setList] = useState<Header[]>();
  const [mayOpen, setMayOpen] = useState(false);
  const [may, setMay] = useState({ sheet: false, manage_templates: false });
  const [sheet, setSheet] = useState(false);
  const [layouts, setLayouts] = useState(false);
  // ?board= keeps a past board on screen across a refresh. The open board needs none.
  const [params, setParams] = useSearchParams();
  const wanted = useRef(Number(params.get('board')));
  const [checkMinutes, setCheckMinutes] = useState<number>();
  const [selected, select] = useState<Header>();
  const [opening, setOpening] = useState(false);
  const [sort, setSort] = useState('recent');
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let active = true;
    tagBoards(team).list().then(({ data }) => {
      if (!active) return;
      setList(data.boards);
      setMayOpen(data.actions.open);
      setMay(data.actions);
      setCheckMinutes(data.check_minutes);
      select(data.boards.find(item => item.id === wanted.current) ?? data.boards.find(item => !item.closed_at));
      setError('');
    }).catch(err => {
      if (active) setError(getErrorMessage(err, 'Could not load tag boards.'));
    });
    return () => { active = false; };
  }, [team, revision]);
  const remember = (id?: number) => {
    wanted.current = id ?? 0;
    setParams(current => {
      const next = new URLSearchParams(current);
      if (id) next.set('board', String(id));
      else next.delete('board');
      return next;
    }, { replace: true });
  };
  const reload = () => {
    remember();
    setOpening(false);
    select(undefined);
    setList(undefined);
    setRevision(value => value + 1);
  };
  if (error) return <Alert severity="error" action={<Button onClick={reload}>Retry</Button>}>{error}</Alert>;
  if (!list) return <CircularProgress aria-label="Loading tag boards" />;
  if (selected) return <BoardView key={selected.id} team={team} initial={selected} locations={locations} back={reload} />;
  const past = sort === 'recent' ? list : [...list].sort((a, b) => a.name.localeCompare(b.name));
  return <Stack spacing={2}>
    <Box sx={{ ...wrap, justifyContent: 'space-between' }}>
      <Typography component="h2" variant="h6">Past boards</Typography>
      <ToggleButtonGroup exclusive size="small" value={sort} onChange={(_, next) => next && setSort(next)}>
        <Tooltip title="Newest first"><ToggleButton value="recent" aria-label="Newest first"><History fontSize="small" /></ToggleButton></Tooltip>
        <Tooltip title="Sort alphabetically"><ToggleButton value="name" aria-label="Sort alphabetically"><SortByAlpha fontSize="small" /></ToggleButton></Tooltip>
      </ToggleButtonGroup>
    </Box>
    {/* Shows for those who may make a sheet ahead of a board, and for those who set up its layouts. */}
    {(may.sheet || may.manage_templates) && <Box sx={wrap}>
      {may.sheet && <Button variant="outlined" onClick={() => setSheet(true)}>Sign-in sheet</Button>}
      {may.manage_templates && <Button onClick={() => setLayouts(true)}>Sheet layouts</Button>}
    </Box>}
    {sheet && <SheetDialog team={team} names={[...new Set(list.map(item => item.name))]} dismiss={() => setSheet(false)} />}
    {layouts && <RosterLayoutsDialog team={team} dismiss={() => setLayouts(false)} />}
    <ManagementList items={past} label="boards" empty="No past boards." matches={(item, query) => item.name.toLowerCase().includes(query)}
      render={item => <li key={item.id}><ListItemButton onClick={() => { remember(item.id); select(item); }}>
        <ListItemText sx={{ overflowWrap: 'anywhere' }} primary={item.name}
          secondary={`${teamTime(item.opened_at, item.timezone)} · ${item.keeper} · ${item.in_count} in`} />
      </ListItemButton></li>} />
    {/* The list grants opening even when there are no past boards. */}
    {mayOpen && <Tooltip title="Open board"><Fab color="primary" aria-label="Open board"
      sx={{ position: 'fixed', bottom: 16, right: 16 }} onClick={() => setOpening(true)}><AddIcon /></Fab></Tooltip>}
    {opening && <BoardDialog team={team} checkMinutes={checkMinutes} command={{ kind: 'open' }} dismiss={() => setOpening(false)} reload={reload}
      done={result => { setOpening(false); if ('opened_at' in result) select(result); }} />}
  </Stack>;
}

// ========== CURRENT OR PAST BOARD ==========
function BoardView({ team, locations, initial, back }: Props & { initial: Header; back: () => void }) {
  const { view, offline, error, refresh, saved, pickerDirty, guestAdded } = useTagBoard(team, initial);
  const [command, setCommand] = useState<Command>();
  const [notice, setNotice] = useState('');
  const [acting, setActing] = useState(false);
  const [failure, setFailure] = useState('');
  const [sheet, setSheet] = useState(false);
  const [sound, setSound] = useLocalStorage(STORAGE_KEYS.TAG_BOARD_SOUND, true);
  const detail = 'tags' in view ? view : undefined;
  const actions = view.actions;
  const departed = detail?.tags.filter(row => !isOpen(row)) ?? [];
  const late = detail?.tags.filter(isOverdue) ?? [];
  const unanswered = detail?.tags.filter(row => row.unanswered) ?? [];

  // ========== OVERDUE SOUND ==========
  // One tone when someone becomes overdue. Whoever was already overdue when the
  // board loaded is listed on the page and makes no sound.
  const seenLate = useRef<Set<number>>();
  const tags = detail?.tags;
  const closed = Boolean(view.closed_at);
  useEffect(() => {
    if (!tags) return;
    if (sound && !closed && newlyOverdue(seenLate.current, tags).length) playAlertTone();
    seenLate.current = new Set(tags.filter(isOverdue).map(row => row.id));
  }, [tags, closed, sound]);
  useEffect(() => sound && !closed ? readyAlertTone() : undefined, [sound, closed]);

  // Roll call and "I'm OK" need no form.
  const act = async (send: () => Promise<{ data: Header | Visit }>) => {
    setActing(true);
    setFailure('');
    try {
      saved((await send()).data);
    } catch (err) {
      setFailure(getErrorMessage(err, 'Could not save the change.'));
      void refresh(false, true);
    } finally {
      setActing(false);
    }
  };
  const api = tagBoards(team);
  const exportCsv = async () => {
    setActing(true);
    setFailure('');
    try {
      const response = await api.exportCsv(view.id);
      const name = filenameFromDisposition(response.headers['content-disposition'], 'tag-board.csv');
      saveBlob(response.data, name);
      // The server names a repeat export a re-run.
      setNotice(/-re-run-\d+-of-export-1-/.test(name)
        ? 'Exported again. Rows with a Row ID already in the master sheet are repeats.'
        : 'Exported.');
    } catch (err) {
      setFailure(await blobErrorMessage(err, 'Could not export the board.'));
    } finally {
      setActing(false);
    }
  };
  const imOk = (row: Visit) => act(() => api.heard(view.id, row.id, { channel: 'self' }));
  const when = (value: string | null) => teamTime(value, view.timezone);
  const authority = [view.authorized_by_name, view.authorized_by_role, view.authorized_by_agency].filter(Boolean).join(' · ');
  const dismiss = () => setCommand(undefined);
  const reload = () => {
    dismiss();
    setNotice('The board changed. Check the latest details before trying again.');
    void refresh(false, true);
  };
  const assist = async (kind: 'in' | 'en_route') => {
    if (pickerDirty.current) {
      await refresh(false);
      if (pickerDirty.current) return;
    }
    setCommand({ kind });
  };
  return <Stack spacing={2} sx={{ overflowWrap: 'anywhere' }}>
    <Stack spacing={1}>
      <Box sx={wrap}>
        {view.closed_at && <IconButton aria-label="Back to boards" onClick={back}><ArrowBack /></IconButton>}
        <Typography variant="h5" component="h2">{view.name}</Typography>
        {view.closed_at && <Chip size="small" label="Closed" />}
      </Box>
      <Typography>Keeper · {view.keeper}</Typography>
      <Typography variant="body2" color="text.secondary">
        Opened by {view.opened_by} · {when(view.opened_at)}{view.closed_at && ` · Closed ${when(view.closed_at)}`} · {zoneName(view.timezone)}
      </Typography>
      {/* Limited headers omit operational details. */}
      {authority && <Typography>Authorized by {authority}</Typography>}
      {view.incident_label && <Typography>Reference · {view.incident_label}</Typography>}
      {view.net_id && <Link component={RouterLink} to={`/nets/${view.net_id}`}>Net #{view.net_id}</Link>}
      <Box sx={wrap}>
        <Chip label={`${view.in_count} in`} color="primary" />
        {actions.see_people && <>
          <Chip label={`${view.en_route_count} en route`} />
          <Chip label={`${view.overdue_count} overdue`} color={view.overdue_count ? 'warning' : 'default'} />
          {!closed && <Typography variant="body2" color="text.secondary">
            {view.check_minutes ? `Check interval ${view.check_minutes} min` : 'Check interval off'}
          </Typography>}
        </>}
        {/* An open board can sound when someone becomes overdue. */}
        {detail && !closed && <Tooltip title={sound ? 'Turn overdue sound off' : 'Turn overdue sound on'}>
          <IconButton aria-label="Overdue sound" aria-pressed={sound} sx={{ minWidth: 44, minHeight: 44 }}
            onClick={() => { if (!sound) playAlertTone(); setSound(!sound); }}>
            {sound ? <VolumeUp /> : <VolumeOff />}
          </IconButton>
        </Tooltip>}
      </Box>
    </Stack>
    {notice && <Alert onClose={() => setNotice('')} severity="info">{notice}</Alert>}
    {offline && <Alert severity="warning">Live updates paused. Reconnecting…</Alert>}
    {error && <Alert severity="error" action={<Button onClick={reload}>Retry</Button>}>{error}</Alert>}
    {failure && <Alert severity="error" onClose={() => setFailure('')}>{failure}</Alert>}
    {/* ========== ROLL CALL ========== */}
    {/* Shows while a roll call is open, above everything else on the board. */}
    {detail && view.roll_call_started_at && <Box component="section" aria-label="Roll call"
      sx={{ border: 1, borderColor: 'warning.main', borderRadius: 1, p: 1.5 }}>
      <Box sx={{ ...wrap, justifyContent: 'space-between' }}>
        <Typography component="h3" variant="h6">Roll call · {unanswered.length} not answered</Typography>
        {actions.end_roll_call && <Button variant="outlined" busy={acting} onClick={() => act(() => api.endRollCall(view.id))}>End roll call</Button>}
      </Box>
      <Typography variant="body2" color="text.secondary">Started {when(view.roll_call_started_at)}</Typography>
      {!unanswered.length && <Typography>Everyone has answered.</Typography>}
      <Stack component="ul" sx={stripedRows}>
        {unanswered.map(row => <Box component="li" key={row.id} sx={{ ...wrap, justifyContent: 'space-between' }}>
          <Box sx={{ minWidth: 0 }}>
            <Typography>{personLabel(row)}{row.place && ` · ${row.place}`}</Typography>
            <LastHeard row={row} when={when} />
          </Box>
          <HeardButtons row={row} acting={acting} imOk={imOk} run={setCommand} />
        </Box>)}
      </Stack>
    </Box>}
    {/* Shows while anyone is overdue on an open board. */}
    {!closed && !!late.length && <Alert severity="warning">Overdue: {late.map(personLabel).join(', ')}</Alert>}
    {/* Each action is independent, including the two ways to record a visit. */}
    <Box sx={wrap}>
      {actions.tag_in && <Button variant="contained" onClick={() => setCommand({ kind: 'in', self: true })}>Tag me in</Button>}
      {actions.en_route && <Button variant="outlined" onClick={() => setCommand({ kind: 'en_route', self: true })}>En route</Button>}
      {detail && <>
        {actions.tag_others && <Button variant="contained" onClick={() => assist('in')}>Tag in</Button>}
        {actions.assisted_en_route && <Button variant="outlined" onClick={() => assist('en_route')}>Tag someone en route</Button>}
        {actions.add_guest && <Button onClick={() => setCommand({ kind: 'guest' })}>Add guest</Button>}
        {actions.start_roll_call && <Button busy={acting} onClick={() => act(() => api.startRollCall(view.id))}>Start roll call</Button>}
        {actions.handover && <Button onClick={() => setCommand({ kind: 'handover' })}>Hand over</Button>}
        {actions.close && <Button color="error" onClick={() => setCommand({ kind: 'close' })}>Close</Button>}
        {actions.export && <>
          <Button busy={acting} onClick={exportCsv}>Export CSV</Button>
          <Button onClick={() => setSheet(true)}>Sign-in sheet</Button>
        </>}
      </>}
    </Box>
    {actions.see_people && !detail && !error && <CircularProgress aria-label="Loading people" />}
    {detail && <>
      {detail.handovers.map(item => <Alert severity="info" key={item.id}>
        Handed over by {item.recorded_by} · {when(item.at)}<Typography sx={{ whiteSpace: 'pre-wrap' }}>{item.note}</Typography>
      </Alert>)}
      {!detail.tags.length && <Typography color="text.secondary">No one has tagged in yet.</Typography>}
      {byPlace(detail.tags).map(([place, rows]) => <Box component="section" key={place}>
        <Typography component="h3" variant="h6" gutterBottom>{place}</Typography>
        <Stack component="ul" sx={stripedRows}>
          {rows.map(row => <VisitRow key={row.id} row={row} when={when} run={setCommand} acting={acting} imOk={imOk} />)}
        </Stack>
      </Box>)}
      {/* Shows once anyone has left or a visit was voided; open on a closed board, where it is the record. */}
      {!!departed.length && <Box component="details" open={Boolean(view.closed_at)}>
        <Typography component="summary" variant="h6" sx={{ cursor: 'pointer', py: 1 }}>Left ({departed.length})</Typography>
        <Stack component="ul" sx={stripedRows}>
          {departed.map(row => <VisitRow key={row.id} row={row} when={when} run={setCommand} acting={acting} imOk={imOk} showPlace />)}
        </Stack>
      </Box>}
    </>}
    {sheet && <SheetDialog team={team} board={view} dismiss={() => setSheet(false)} />}
    {command && <BoardDialog team={team} board={view} locations={locations} command={command} dismiss={dismiss} reload={reload}
      done={result => {
        dismiss();
        if ('opened_at' in result || 'state' in result) saved(result);
        else {
          guestAdded();
          setNotice(`${personLabel(result)} added.${actions.tag_others ? ' Choose Tag in to record their arrival.' : ''}`);
        }
      }} />}
  </Stack>;
}

// ========== LAST HEARD ==========
function LastHeard({ row, when }: { row: Visit; when: (time: string | null) => string }) {
  if (!row.last_heard_at) return null;
  return <Typography variant="body2" color="text.secondary">
    Last heard {when(row.last_heard_at)}{row.last_heard_source && ` · ${heardSources[row.last_heard_source]}`}
  </Typography>;
}

interface RowActions {
  row: Visit;
  acting: boolean;
  imOk: (row: Visit) => void;
  run: (command: Command) => void;
}
function HeardButtons({ row, acting, imOk, run }: RowActions) {
  return <>
    {row.actions.im_ok && <Button variant="contained" busy={acting} onClick={() => imOk(row)}>I'm OK</Button>}
    {row.actions.heard && !row.actions.im_ok && <Button onClick={() => run({ row, kind: 'heard' })}>Heard</Button>}
  </>;
}

// ========== VISIT AND RECORDER HISTORY ==========
function VisitRow({ row, when, run, acting, imOk, showPlace }: RowActions & {
  when: (time: string | null) => string; showPlace?: boolean;
}) {
  // The board's own entries have no channel to show.
  const latest = [...row.events].reverse().find(item => item.channel !== 'board');
  const a = row.actions;
  return <Stack component="li" spacing={0.75}>
    <Box sx={wrap}>
      <Typography variant="subtitle1" component="h4" sx={{ textDecoration: row.voided_at ? 'line-through' : undefined }}>
        {personLabel(row)}
      </Typography>
      <Chip size="small" label={row.voided_at ? 'Void' : states[row.state]} />
      {isOverdue(row) && <Chip size="small" color="warning" label={row.not_heard ? 'Overdue: not heard from' : 'Overdue'} />}
      {row.unanswered && <Chip size="small" variant="outlined" color="warning" label="Not answered" />}
      {row.open_at_close && <Chip size="small" variant="outlined" label="Open at close" />}
    </Box>
    <Typography variant="body2">
      Since {when(row.out_at ?? row.in_at ?? row.en_route_at)}{showPlace && row.place && ` · ${row.place}`}{row.task_label && ` · ${row.task_label}`}
      {row.expected_out_at && ` · Expected out ${when(row.expected_out_at)}`}
      {row.travel_minutes != null && ` · Round trip ${row.travel_minutes} min`}
    </Typography>
    <LastHeard row={row} when={when} />
    {/* The server supplies both the list and the warning independently. */}
    {!!row.held_equipment.length && <Typography variant="body2">Holding · {row.held_equipment.join(', ')}</Typography>}
    {row.equipment_note && <Alert severity="warning">{row.equipment_note}</Alert>}
    {latest && <Box component="details">
      <Typography component="summary" variant="body2" sx={{ cursor: 'pointer', color: 'text.secondary' }}>
        {latest.recorded_by} · {latest.channel !== 'board' && `${channels[latest.channel]} · `}History ({row.events.length})
      </Typography>
      {row.events.map(item => <Box key={item.id} sx={{ my: 1 }}>
        <Typography variant="body2">{events[item.kind]} · {when(item.at)}{item.channel !== 'board' && ` · ${channels[item.channel]}`}</Typography>
        <Typography variant="caption">Recorded by {item.recorded_by} · {when(item.recorded_at)}</Typography>
        {item.note && <Typography sx={{ whiteSpace: 'pre-wrap' }}>{item.note}</Typography>}
      </Box>)}
    </Box>}
    {/* On your own row the self button stands in for the assisted one, so each action appears once. */}
    <Box sx={wrap}>
      <HeardButtons row={row} acting={acting} imOk={imOk} run={run} />
      {a.tag_in && <Button variant="contained" onClick={() => run({ row, kind: 'in', self: true })}>Tag me in</Button>}
      {a.move && <Button onClick={() => run({ row, kind: 'moved', self: true })}>Move me</Button>}
      {a.tag_out && <Button variant="contained" onClick={() => run({ row, kind: 'out', self: true })}>Tag me out</Button>}
      {a.assisted_in && !a.tag_in && <Button onClick={() => run({ row, kind: 'in' })}>Tag in</Button>}
      {a.assisted_move && !a.move && <Button onClick={() => run({ row, kind: 'moved' })}>Move</Button>}
      {a.assisted_out && !a.tag_out && <Button onClick={() => run({ row, kind: 'out' })}>Tag out</Button>}
      {a.edit && <Button onClick={() => run({ row, kind: 'edit' })}>Edit</Button>}
      {a.void && <Button color="error" onClick={() => run({ row, kind: 'void' })}>Void</Button>}
    </Box>
  </Stack>;
}
