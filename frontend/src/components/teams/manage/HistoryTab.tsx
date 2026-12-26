import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Box, Button, Chip, CircularProgress, Divider, IconButton, Link, Stack, Tooltip, Typography } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import { useAuth } from '../../../contexts/AuthContext';
import { teamApi, type TeamHistoryEntry } from '../../../services/api';
import { getErrorMessage } from '../../../utils/apiErrors';
import {
  describeHistoryGroup, describeTeamHistory, formatHistoryWhen, groupHistory, HISTORY_FILTERS, matchesHistoryFilter,
  type HistoryFilter, type HistoryGroup,
} from '../../../utils/teamHistory';
import { SensitiveText } from '../../shared/Sensitive';
import TeamError from '../TeamError';

const PAGE_SIZE = 50;

// The record a row is about, linked to its page while the record exists.
function MemberLink({ teamId, member }: { teamId: number; member: TeamHistoryEntry['member'] }) {
  if (!member) return null;
  const label = [member.name, member.callsign].filter(Boolean).join(' · ') || 'Unnamed';
  if (member.id == null) return <>{label}</>;
  return <Link component={RouterLink} to={`/teams/${teamId}/members/${member.id}`}>{label}</Link>;
}

// The actor's label is a callsign, or an email address when the account has no callsign.
const who = (entry: TeamHistoryEntry) => entry.actor_label ? <SensitiveText text={entry.actor_label} /> : <>Not recorded</>;

// One row's columns: when, who, then what (with the member inline). Narrow screens put when and who on a line above.
const rowGrid = { display: 'grid', gridTemplateColumns: { xs: '1fr', md: '150px 140px minmax(0, 1fr)' }, columnGap: 2, alignItems: 'baseline' };

function HistoryRow({ teamId, group, when }: { teamId: number; group: HistoryGroup; when: (e: TeamHistoryEntry) => string }) {
  const [open, setOpen] = useState(false);
  const first = group.entries[0];
  const many = group.entries.length > 1;
  // One member for the whole group is named on its row; several are counted.
  // Entries about no member (equipment, library, settings) aren't counted.
  const ids = new Set(group.entries.filter((e) => e.member).map((e) => e.member?.id ?? `${e.member?.name}${e.member?.callsign}`));
  const sharedMember = !many || (ids.size === 1 && first.member) ? first.member : null;
  return (
    <Box component="li" sx={{ listStyle: 'none', py: 0.75, overflowWrap: 'anywhere' }}>
      <Box sx={rowGrid}>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            whiteSpace: 'nowrap'
          }}>{when(first)}</Typography>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            minWidth: 0
          }}>{who(first)}</Typography>
        <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 1, minWidth: 0 }}>
          <Typography component="span" sx={{ minWidth: 0 }}>
            {describeHistoryGroup(group)}
            {sharedMember && <> · <MemberLink teamId={teamId} member={sharedMember} /></>}
            {many && !sharedMember && ids.size > 1 && <Typography component="span" sx={{
              color: "text.secondary"
            }}> · {ids.size} members</Typography>}
          </Typography>
          {/* Shows when several entries were folded into this row. */}
          {many && <Tooltip title={open ? 'Hide the entries' : 'Show the entries'}>
            <IconButton size="small" aria-expanded={open} aria-label={open ? 'Hide the entries' : `Show the ${group.entries.length} entries`}
              onClick={() => setOpen(!open)} sx={{ alignSelf: 'center', transform: open ? 'rotate(180deg)' : undefined }}>
              <ExpandMoreIcon fontSize="small" />
            </IconButton>
          </Tooltip>}
        </Box>
      </Box>
      {many && open && <Box component="ul" sx={{ m: 0, mt: 0.5, p: 0, pl: { xs: 2, md: '306px' } }}>
        {group.entries.map((entry) => <Typography
          key={entry.id}
          component="li"
          variant="body2"
          sx={{
            color: "text.secondary",
            listStyle: 'none'
          }}>
          {describeTeamHistory(entry)}{entry.member && <> · <MemberLink teamId={teamId} member={entry.member} /></>}
        </Typography>)}
      </Box>}
    </Box>
  );
}

// ========== TEAM HISTORY ==========
// Newest first, fifty at a time. The team's history is kept for the life of the team,
// so this only ever grows; the chips narrow the entries loaded so far, and nothing here deletes.
export default function HistoryTab({ teamId }: { teamId: number }) {
  const { user } = useAuth();
  const [entries, setEntries] = useState<TeamHistoryEntry[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const requests = useRef(0);

  // Load the first page, or the page before `before`. A reply from an older request is ignored.
  const load = useCallback((before?: number) => {
    const request = ++requests.current;
    setLoading(true);
    setError('');
    teamApi.history(teamId, { limit: PAGE_SIZE, ...(before ? { before_id: before } : {}) }).then(({ data }) => {
      if (request !== requests.current) return;
      setEntries((current) => before ? [...current, ...data.entries] : data.entries);
      setNext(data.next_before_id);
    }).catch((err) => {
      if (request === requests.current) setError(getErrorMessage(err, 'Could not load the history.'));
    }).finally(() => {
      if (request === requests.current) setLoading(false);
    });
  }, [teamId]);

  useEffect(() => { load(); return () => { requests.current += 1; }; }, [load]);

  const when = (entry: TeamHistoryEntry) => formatHistoryWhen(entry.created_at, user?.prefer_utc);
  const [filter, setFilter] = useState<HistoryFilter>('all');
  const groups = useMemo(() => groupHistory(entries.filter((entry) => matchesHistoryFilter(entry.action, filter))), [entries, filter]);

  return (
    <Stack spacing={1.5}>
      {error && <TeamError message={error} />}
      {/* Empty states always have a message. */}
      {!loading && !error && entries.length === 0 && <Typography sx={{
        color: "text.secondary"
      }}>Nothing has been recorded yet.</Typography>}

      {/* ========== FILTER CHIPS: one row of small chips (DESIGN.md "Filter Rows") ========== */}
      {entries.length > 0 && <Stack direction="row" spacing={1} role="group" aria-label="Filter the history" sx={{ flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5, scrollbarWidth: 'thin' }}>
        {HISTORY_FILTERS.map((item) => <Chip key={item.id} size="small" clickable sx={{ flexShrink: 0 }} label={item.label}
          color={filter === item.id ? 'primary' : 'default'} variant={filter === item.id ? 'filled' : 'outlined'}
          aria-pressed={filter === item.id} onClick={() => setFilter(item.id)} />)}
      </Stack>}

      {/* ========== HISTORY LIST: date, who, what, with a run of like entries folded into one row ========== */}
      {entries.length > 0 && groups.length === 0 && <Typography sx={{
        color: "text.secondary"
      }}>Nothing of this kind in the entries loaded so far.</Typography>}
      {groups.length > 0 && <Box component="ul" aria-label="Team history" sx={{ m: 0, p: 0 }}>
        {groups.map((group, index) => <Box key={group.key}>
          <HistoryRow teamId={teamId} group={group} when={when} />
          {index < groups.length - 1 && <Divider component="li" sx={{ listStyle: 'none' }} />}
        </Box>)}
      </Box>}

      {loading && <Box sx={{ display: 'flex', justifyContent: 'center' }}><CircularProgress aria-label="Loading history" /></Box>}
      {/* Shows while an older page exists. */}
      {next != null && !loading && <Box><Button variant="outlined" color="inherit" sx={{ minHeight: 44 }} onClick={() => load(next)}>Load more</Button></Box>}
    </Stack>
  );
}
