import { useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Alert, Box, Button as LinkButton, Chip, Paper, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from '@mui/material';
import HowToRegOutlinedIcon from '@mui/icons-material/HowToRegOutlined';
import { ManagementButton as Button } from './manage/ManagementControls';
import { useTagMove } from './boards/useTagMove';
import BoardDialog, { type Command } from './boards/BoardDialog';
import { VisitButtons, VisitMoreButtons } from './boards/VisitActions';
import TitleLink from '../shared/TitleLink';
import { useTagBoard } from '../../hooks/useTagBoard';
import type { TeamIdentity } from '../../services/api';
import { tagBoards, type Header, type Visit } from '../../services/teamTagBoards';
import { activityPath } from '../../utils/activities';
import { getErrorMessage } from '../../utils/apiErrors';
import { isOpen, personLabel, teamTime } from '../../utils/tagBoard';
import { dashboardHeading } from './dashboardHeading';

const desktop = { display: { xs: 'none', lg: 'table-cell' } };
const phone = { display: { xs: 'table-cell', lg: 'none' } };
const SHOWN = 8;
const rowActions = { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 0.5 };

// ========== OPEN NOW ==========
export default function OpenNow({ teamId, boards, locations, reload }: {
  teamId: number; boards?: readonly Header[]; locations: TeamIdentity[]; reload: () => void;
}) {
  const open = boards?.filter((board) => !board.closed_at) ?? [];
  if (!open.length) return null;
  return <Stack spacing={1.5} component="section" aria-label="Open now">
    {open.map((board) => <OpenActivity key={`${board.id}:${board.actions.see_people}`} teamId={teamId}
      initial={board} locations={locations} reload={reload} />)}
  </Stack>;
}

function OpenActivity({ teamId, initial, locations, reload }: {
  teamId: number; initial: Header; locations: TeamIdentity[]; reload: () => void;
}) {
  // The existing activity hook requests visits only when the server permits them.
  // Keep the initial header stable as list updates arrive, so the visit socket stays connected.
  const [start] = useState(initial);
  const { view, error, refresh, saved } = useTagBoard(teamId, start);
  const move = useTagMove();
  const [command, setCommand] = useState<Command>();
  const [acting, setActing] = useState(false);
  const [failure, setFailure] = useState('');
  const api = tagBoards(teamId);
  const board = view.actions.see_people && !view.closed_at ? ('tags' in view ? view : undefined) : undefined;
  // A big drill can have dozens in. Whoever is overdue or hasn't been heard from comes first, then the viewer's own row, and the
  // activity's page has everyone.
  const everyone = board?.tags.filter((row) => isOpen(row) && row.state === 'in') ?? [];
  const rank = (row: Visit) => (row.overdue || row.not_heard ? 0 : row.actions.tag_out ? 1 : 2);
  const people = [...everyone].sort((a, b) => rank(a) - rank(b)).slice(0, SHOWN);
  const link = activityPath(teamId, view.id);
  // The list can supply a newer count for a viewer whose detail is still loading.
  const counts = board ?? initial;
  const when = (time: string | null) => teamTime(time, view.timezone);
  if (view.closed_at) return null;

  const act = async (write: () => Promise<void>) => {
    setActing(true);
    setFailure('');
    try { await write(); }
    catch (err) { setFailure(getErrorMessage(err, 'Could not save the change.')); void refresh(false, true); }
    finally { setActing(false); }
  };
  const changed = (result: Header | Visit) => { saved(result); reload(); };
  const tagIn = () => {
    if (!view.is_meeting) { setCommand({ kind: 'in', self: true }); return; }
    // At a meeting the place is known, so arriving takes one tap.
    void act(() => move.ask('in', undefined, async (moving_from) => changed((await api.change(view.id, {
      kind: 'in', channel: 'self', membership_id: view.my_membership_id, at: null, moving_from,
    })).data)));
  };
  const actions = (row: Visit) => ({
    row, acting, run: setCommand,
    imOk: () => void act(async () => changed((await api.heard(view.id, row.id, { channel: 'self' })).data)),
    confirm: () => void act(async () => changed((await api.confirm(view.id, row.id, row.version)).data)),
  });

  return (
    <Paper variant="outlined" sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>
      <Box sx={dashboardHeading}>
        <HowToRegOutlinedIcon color="primary" fontSize="small" />
        <Typography component="h2" variant="subtitle1" sx={{ flex: 1 }}>
          <Box component="span" sx={{ display: { xs: 'none', sm: 'inline' } }}>Open now · </Box>
          <TitleLink to={link}>{view.name}</TitleLink>
        </Typography>
        {!!counts.overdue_count && <Chip size="small" color="warning" label={`${counts.overdue_count} overdue`} />}
        <Chip size="small" color="success" variant="outlined" label={`${counts.in_count} in`} />
      </Box>
      {(failure || error) && <Alert severity="error">{failure || error}</Alert>}
      {!!people.length && <Table size="small" aria-label={`People in ${view.name}`} sx={{ tableLayout: 'fixed',
        '& td, & th': { px: 1, verticalAlign: 'top' }, '& tbody tr:nth-of-type(even)': { bgcolor: 'action.hover' },
      }}>
        <TableHead sx={{ display: { xs: 'none', lg: 'table-header-group' } }}><TableRow>
          <TableCell sx={{ width: '19%' }}>Callsign / Name</TableCell>
          <TableCell>Place</TableCell><TableCell>Task</TableCell><TableCell>In since</TableCell><TableCell>Last heard</TableCell>
          <TableCell sx={{ width: '28%' }}>Actions</TableCell>
        </TableRow></TableHead>
        <TableBody>{people.map((row) => <TableRow key={row.id}>
          <TableCell sx={desktop}>
            <Typography variant="body2" sx={{
              fontWeight: "bold"
            }}>{row.callsign}</Typography>
            <Typography variant="body2">{row.name ?? (!row.callsign && personLabel(row))}</Typography>
          </TableCell>
          <TableCell sx={desktop}>{row.place}</TableCell>
          <TableCell sx={desktop}>{row.task_label}</TableCell>
          <TableCell sx={desktop}>{when(row.in_at)}</TableCell>
          <TableCell sx={desktop}><LastHeard row={row} when={when} /></TableCell>
          <TableCell colSpan={6} sx={phone}>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 0.5 }}>
              <Typography variant="body2"><strong>{row.callsign}</strong>{row.callsign && row.name && ' '}{row.name ?? (!row.callsign && personLabel(row))}</Typography>
              {row.last_heard_at && <Box sx={{ color: 'text.secondary' }}><LastHeard row={row} when={when} /></Box>}
            </Box>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {[row.place, row.task_label, row.in_at && `In since ${when(row.in_at)}`].filter(Boolean).join(' · ')}
            </Typography>
            <AttendanceActions {...actions(row)} />
          </TableCell>
          <TableCell sx={desktop}><AttendanceActions {...actions(row)} /></TableCell>
        </TableRow>)}</TableBody>
      </Table>}
      {/* An activity with private attendance still shows the count and its offered actions. */}
      {!people.length && board && <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          px: 1.5,
          pt: 1
        }}>
        {view.place || (!board.in_count && 'No one in yet.')}
      </Typography>}
      <Box sx={{ ...rowActions, p: 1 }}>
        {view.actions.tag_in && <Button variant="contained" busy={acting} onClick={tagIn}>Tag me in</Button>}
        {board?.actions.start_roll_call && <Button variant="outlined" busy={acting}
          onClick={() => void act(async () => changed((await api.startRollCall(view.id)).data))}>Roll call</Button>}
        <LinkButton component={RouterLink} to={link} variant="outlined" sx={{ minHeight: 44 }}>{everyone.length > SHOWN ? `Open activity, all ${everyone.length} in` : 'Open activity'}</LinkButton>
      </Box>
      {move.prompt}
      {command && <BoardDialog key={command.kind} team={teamId} board={view} locations={locations} command={command}
        dismiss={() => setCommand(undefined)} reload={() => { setCommand(undefined); void refresh(false, true); reload(); }}
        done={(result) => { setCommand(undefined); if ('state' in result || 'opened_at' in result) changed(result); }} />}
    </Paper>
  );
}

function LastHeard({ row, when }: { row: Visit; when: (time: string | null) => string }) {
  return row.last_heard_at ? <Typography variant="body2" color={row.not_heard ? 'warning.main' : 'text.secondary'}>
    <Box component="span" sx={{ display: { xs: 'inline', lg: 'none' } }}>Heard </Box>{when(row.last_heard_at)}
  </Typography> : null;
}

function AttendanceActions(props: Parameters<typeof VisitButtons>[0]) {
  return <Box sx={rowActions}><VisitButtons {...props} /><VisitMoreButtons row={props.row} run={props.run} menu /></Box>;
}
