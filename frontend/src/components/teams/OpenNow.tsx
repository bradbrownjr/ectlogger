import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Alert, Box, Chip, Paper, Stack, Typography } from '@mui/material';
import { ManagementButton as Button, stripedRows } from './manage/ManagementControls';
import { useTagMove } from './boards/useTagMove';
import TitleLink from '../shared/TitleLink';
import { plannedApi, type Planned } from '../../services/teamPlanned';
import { tagBoards, type Header } from '../../services/teamTagBoards';
import { activityPath, kindLabel, openFor } from '../../utils/activities';
import { getErrorMessage } from '../../utils/apiErrors';
import { attendance } from '../../utils/tagBoard';

// ========== OPEN NOW ==========
// What is happening on the team at this moment, at the top of its page, so someone arriving at a meeting
// can tag in without looking for it. Shows nothing when nothing is open.
export default function OpenNow({ teamId, boards, reload }: { teamId: number; boards: readonly Header[] | undefined; reload: () => void }) {
  const navigate = useNavigate();
  const move = useTagMove();
  const [busy, setBusy] = useState<number>();
  const [error, setError] = useState('');
  const open = boards?.filter((board) => !board.closed_at) ?? [];
  if (!open.length) return null;

  // Only a meeting offers this here: its place is known, so it is one tap. Anywhere else, the activity's
  // own page asks where you are.
  const tagIn = async (board: Header) => {
    setBusy(board.id);
    setError('');
    try {
      await move.ask('in', undefined, async (moving_from) => {
        await tagBoards(teamId).change(board.id, { kind: 'in', channel: 'self', membership_id: board.my_membership_id, at: null, moving_from });
        reload();
      });
    } catch (err) {
      setError(getErrorMessage(err, 'Could not tag you in.'));
      reload();
    } finally {
      setBusy(undefined);
    }
  };

  return <Paper component="section" aria-labelledby="open-now" sx={{ p: { xs: 2, sm: 3 }, borderLeft: 4, borderColor: 'primary.main' }}>
    <Typography id="open-now" variant="h6" component="h2" sx={{ mb: 1 }}>Open now</Typography>
    {error && <Alert severity="error" onClose={() => setError('')} sx={{ mb: 1 }}>{error}</Alert>}
    <Stack component="ul" spacing={0.5} sx={stripedRows}>
      {open.map((board) => <Box component="li" key={board.id} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center', justifyContent: 'space-between' }}>
        <Box sx={{ minWidth: 0, flex: '1 1 200px' }}>
          <Typography component="h3"><TitleLink to={activityPath(teamId, board.id)}>{board.name}</TitleLink></Typography>
          <Typography variant="body2" color="text.secondary">
            {[kindLabel(board.kind), board.place, attendance(board), openFor(board.opened_at)].filter(Boolean).join(' · ')}
          </Typography>
        </Box>
        {!!board.overdue_count && <Chip size="small" color="warning" label={`${board.overdue_count} overdue`} />}
        {/* The server offers it only while the viewer isn't in there already. */}
        {board.actions.tag_in && board.is_meeting
          ? <Button variant="contained" busy={busy === board.id} onClick={() => void tagIn(board)}>Tag me in</Button>
          : <Button variant="outlined" onClick={() => navigate(activityPath(teamId, board.id))}>Open</Button>}
      </Box>)}
    </Stack>
    {move.prompt}
  </Paper>;
}

/** The team's activities for its page: undefined until read, or when the viewer may not read them. */
export function useActivities(teamId: number | undefined, allowed: boolean) {
  const [boards, setBoards] = useState<Header[]>();
  const [plans, setPlans] = useState<Planned[]>();
  const load = useCallback(() => {
    if (!teamId || !allowed) return;
    tagBoards(teamId).list(false).then(({ data }) => setBoards(data.boards)).catch(() => undefined);
    plannedApi(teamId).list().then(({ data }) => setPlans(data.planned)).catch(() => undefined);
  }, [teamId, allowed]);
  useEffect(() => { setBoards(undefined); setPlans(undefined); load(); }, [load]);
  return { boards, plans, reload: load };
}
