import { useEffect, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import {
  Alert, Box, Chip, CircularProgress, Fab, IconButton, Link, ListItemButton, ListItemText,
  Stack, ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import ArrowBack from '@mui/icons-material/ArrowBack';
import History from '@mui/icons-material/History';
import SortByAlpha from '@mui/icons-material/SortByAlpha';
import { ManagementButton as Button, ManagementList, stripedRows } from '../manage/ManagementControls';
import { useTagBoard } from '../../../hooks/useTagBoard';
import type { TeamIdentity } from '../../../services/api';
import { tagBoards, type Header, type Visit } from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';
import { byPlace, isOpen, personLabel, teamTime } from '../../../utils/tagBoard';
import BoardDialog, { channels, type Command } from './BoardDialog';

type Props = { team: number; locations: TeamIdentity[] };
const states = { in: 'In', out: 'Out', en_route: 'En route' };
const events: Record<string, string> = {
  ...states, moved: 'Moved', edited: 'Edited', voided: 'Voided', expected_out_changed: 'Expected out changed',
};
const wrap = { display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' };

// ========== BOARD LIST ==========
export default function TagBoard({ team, locations }: Props) {
  const [list, setList] = useState<Header[]>();
  const [mayOpen, setMayOpen] = useState(false);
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
      select(data.boards.find(item => !item.closed_at));
      setError('');
    }).catch(err => {
      if (active) setError(getErrorMessage(err, 'Could not load tag boards.'));
    });
    return () => { active = false; };
  }, [team, revision]);
  const reload = () => {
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
    <ManagementList items={past} label="boards" empty="No past boards." matches={(item, query) => item.name.toLowerCase().includes(query)}
      render={item => <li key={item.id}><ListItemButton onClick={() => select(item)}>
        <ListItemText sx={{ overflowWrap: 'anywhere' }} primary={item.name}
          secondary={`${teamTime(item.opened_at, item.timezone)} · ${item.keeper} · ${item.in_count} in`} />
      </ListItemButton></li>} />
    {/* The list grants opening even when there are no past boards. */}
    {mayOpen && <Tooltip title="Open board"><Fab color="primary" aria-label="Open board"
      sx={{ position: 'fixed', bottom: 16, right: 16 }} onClick={() => setOpening(true)}><AddIcon /></Fab></Tooltip>}
    {opening && <BoardDialog team={team} command={{ kind: 'open' }} dismiss={() => setOpening(false)} reload={reload}
      done={result => { setOpening(false); if ('opened_at' in result) select(result); }} />}
  </Stack>;
}

// ========== CURRENT OR PAST BOARD ==========
function BoardView({ team, locations, initial, back }: Props & { initial: Header; back: () => void }) {
  const { view, offline, error, refresh, saved, pickerDirty, guestAdded } = useTagBoard(team, initial);
  const [command, setCommand] = useState<Command>();
  const [notice, setNotice] = useState('');
  const detail = 'tags' in view ? view : undefined;
  const actions = view.actions;
  const departed = detail?.tags.filter(row => !isOpen(row)) ?? [];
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
        Opened by {view.opened_by} · {when(view.opened_at)}{view.closed_at && ` · Closed ${when(view.closed_at)}`} · {view.timezone}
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
        </>}
      </Box>
    </Stack>
    {notice && <Alert onClose={() => setNotice('')} severity="info">{notice}</Alert>}
    {offline && <Alert severity="warning">Live updates paused. Reconnecting…</Alert>}
    {error && <Alert severity="error" action={<Button onClick={reload}>Retry</Button>}>{error}</Alert>}
    {/* Each action is independent, including the two ways to record a visit. */}
    <Box sx={wrap}>
      {actions.tag_in && <Button variant="contained" onClick={() => setCommand({ kind: 'in', self: true })}>Tag me in</Button>}
      {actions.en_route && <Button variant="outlined" onClick={() => setCommand({ kind: 'en_route', self: true })}>En route</Button>}
      {detail && <>
        {actions.tag_others && <Button variant="contained" onClick={() => assist('in')}>Tag in</Button>}
        {actions.assisted_en_route && <Button variant="outlined" onClick={() => assist('en_route')}>Tag someone en route</Button>}
        {actions.add_guest && <Button onClick={() => setCommand({ kind: 'guest' })}>Add guest</Button>}
        {actions.handover && <Button onClick={() => setCommand({ kind: 'handover' })}>Hand over</Button>}
        {actions.close && <Button color="error" onClick={() => setCommand({ kind: 'close' })}>Close</Button>}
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
          {rows.map(row => <VisitRow key={row.id} row={row} when={when} run={setCommand} />)}
        </Stack>
      </Box>)}
      {/* Shows once anyone has left or a visit was voided; open on a closed board, where it is the record. */}
      {!!departed.length && <Box component="details" open={Boolean(view.closed_at)}>
        <Typography component="summary" variant="h6" sx={{ cursor: 'pointer', py: 1 }}>Left ({departed.length})</Typography>
        <Stack component="ul" sx={stripedRows}>
          {departed.map(row => <VisitRow key={row.id} row={row} when={when} run={setCommand} showPlace />)}
        </Stack>
      </Box>}
    </>}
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

// ========== VISIT AND RECORDER HISTORY ==========
function VisitRow({ row, when, run, showPlace }: {
  row: Visit; when: (time: string | null) => string; run: (command: Command) => void; showPlace?: boolean;
}) {
  const latest = row.events[row.events.length - 1];
  const a = row.actions;
  return <Stack component="li" spacing={0.75}>
    <Box sx={wrap}>
      <Typography variant="subtitle1" component="h4" sx={{ textDecoration: row.voided_at ? 'line-through' : undefined }}>
        {personLabel(row)}
      </Typography>
      <Chip size="small" label={row.voided_at ? 'Void' : states[row.state]} />
      {row.overdue && <Chip size="small" color="warning" label="Overdue" />}
      {row.open_at_close && <Chip size="small" variant="outlined" label="Open at close" />}
    </Box>
    <Typography variant="body2">
      Since {when(row.out_at ?? row.in_at ?? row.en_route_at)}{showPlace && row.place && ` · ${row.place}`}{row.task_label && ` · ${row.task_label}`}
      {row.expected_out_at && ` · Expected out ${when(row.expected_out_at)}`}
      {row.travel_minutes != null && ` · Round trip ${row.travel_minutes} min`}
    </Typography>
    {/* The server supplies both the list and the warning independently. */}
    {!!row.held_equipment.length && <Typography variant="body2">Holding · {row.held_equipment.join(', ')}</Typography>}
    {row.equipment_note && <Alert severity="warning">{row.equipment_note}</Alert>}
    {latest && <Box component="details">
      <Typography component="summary" variant="body2" sx={{ cursor: 'pointer', color: 'text.secondary' }}>
        {latest.recorded_by} · {channels[latest.channel]} · History ({row.events.length})
      </Typography>
      {row.events.map(item => <Box key={item.id} sx={{ my: 1 }}>
        <Typography variant="body2">{events[item.kind]} · {when(item.at)} · {channels[item.channel]}</Typography>
        <Typography variant="caption">Recorded by {item.recorded_by} · {when(item.recorded_at)}</Typography>
        {item.note && <Typography sx={{ whiteSpace: 'pre-wrap' }}>{item.note}</Typography>}
      </Box>)}
    </Box>}
    {/* On your own row the self button stands in for the assisted one, so each action appears once. */}
    <Box sx={wrap}>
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
