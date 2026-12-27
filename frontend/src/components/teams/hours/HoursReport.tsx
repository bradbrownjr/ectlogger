import { useId, useState, type ReactNode } from 'react';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import { Link as RouterLink } from 'react-router-dom';
import { Box, Button, Chip, Collapse, IconButton, Link, ListItemButton, Paper, Stack, Tooltip, Typography } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import WarningAmberIcon from '@mui/icons-material/WarningAmber';
import { ManagementList, managementRow, stripedRows } from '../manage/ManagementControls';
import { recordDate } from '../MemberFields';
import type { HoursActivity, HoursEntry, HoursPerson, HoursReportData, HoursRow } from '../../../services/teamHours';
import { purposeLabels } from '../../../utils/meeting';
import { personLabel } from '../../../utils/tagBoard';
import {
  boardPath, breakdownText, byHours, entryText, formatHours, needsAttention, netPath, notCountedRows, overlapLine, plural, recordPath,
  type AttentionActivity, type IssueGroup,
} from '../../../utils/teamHours';

const panel = { p: { xs: 2, sm: 3 }, overflowWrap: 'anywhere' } as const;
const figureGrid = { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))', gap: 2 } as const;
const linkButton = { minHeight: 44, ml: -1 } as const;

const matchesPerson = (person: { name: string | null; callsign: string | null }, query: string) =>
  personLabel({ membership_id: 0, ...person }).toLocaleLowerCase().includes(query);
const matchesActivity = (activity: Pick<HoursActivity, 'name' | 'date'>, query: string) =>
  `${activity.name} ${activity.date} ${recordDate(activity.date)}`.toLocaleLowerCase().includes(query);

// ========== A PERSON'S HOURS ==========
// Used for the People list, the guests and each opened activity. Every name links
// to the record: the server sends only rows whose record the viewer may open.
function PersonRow({ teamId, row, activities }: { teamId: number; row: HoursRow; activities?: number }) {
  return (
    <Box component="li" sx={{ ...managementRow, flexWrap: 'nowrap', alignItems: 'baseline' }}>
      <Box sx={{ minWidth: 0 }}>
        <Link component={RouterLink} to={recordPath(teamId, row.membership_id)}>{personLabel(row)}</Link>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{breakdownText(row, activities)}</Typography>
      </Box>
      <Typography component="span" sx={{ whiteSpace: 'nowrap' }}>{formatHours(row.minutes)}</Typography>
    </Box>
  );
}

function PeopleList({ teamId, people, label, empty }: { teamId: number; people: HoursPerson[]; label: string; empty: string }) {
  return <ManagementList items={byHours(people)} label={label} empty={empty} matches={matchesPerson}
    render={(person) => <PersonRow key={person.membership_id} teamId={teamId} row={person} activities={person.activities} />} />;
}

// ========== NEEDS ATTENTION ==========
// Time somebody may have given that is not in the hours. Each line says why, who,
// and links to where it is fixed: the name (their record), or the net or board.
function FixLine({ teamId, activity, group, staff }: { teamId: number; activity: AttentionActivity; group: IssueGroup; staff: boolean }) {
  return (
    <Box>
      <Typography variant="body2">{group.message}</Typography>
      <Typography variant="body2" component="div" sx={{
        color: "text.secondary"
      }}>
        {group.people.map((person, index) => <span key={person.membership_id}>
          {index > 0 && ', '}
          {group.place === 'record'
            ? <Link component={RouterLink} to={recordPath(teamId, person.membership_id, group.reason, staff)}>{personLabel(person)}</Link>
            : personLabel(person)}
        </span>)}
      </Typography>
      {group.place === 'net' && activity.net_id != null &&
        <Button component={RouterLink} to={netPath(activity.net_id, group.reason)} sx={linkButton}>Open the net</Button>}
      {group.place === 'board' && <Button component={RouterLink} to={boardPath(teamId, activity.board_ids)} sx={linkButton}>Open the activity</Button>}
    </Box>
  );
}

// Also drawn on the Monthly report, which passes its own title and, in extra,
// the lines that aren't about a net or board (more counts them).
export function NeedsAttention({ teamId, activities, wholeTeam, title = 'Needs attention', more = 0, extra }: {
  teamId: number;
  activities: readonly AttentionActivity[];
  wholeTeam: boolean;
  title?: string;
  more?: number;
  extra?: ReactNode;
}) {
  const { rows, count } = needsAttention(activities);
  const heading = useId();
  if (!count && !more) return null;
  return (
    <Paper component="section" aria-labelledby={heading} sx={{ ...panel, border: 2, borderColor: 'warning.main' }}>
      <Typography id={heading} variant="h6" component="h2" sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        <WarningAmberIcon color="warning" aria-hidden />{title} ({count + more})
      </Typography>
      {count > 0 && <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mb: 1
        }}>
        {wholeTeam ? 'This time is not in the hours.' : 'This time of yours is not in the hours. Ask a team lead about it.'}
      </Typography>}
      {count > 0 && <ManagementList items={rows} label="activities" empty=""
        matches={(row, query) => matchesActivity(row.activity, query)
          || row.groups.some((group) => group.people.some((person) => matchesPerson(person, query)))}
        render={({ activity, groups }) => <li key={activity.key}>
          <Stack spacing={1.5}>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1 }}>
              <Typography component="h3" variant="subtitle2">{activity.name} · {recordDate(activity.date)}</Typography>
              {activity.open && <Chip size="small" label="Still open" />}
            </Box>
            {groups.map((group) => <FixLine key={group.key} teamId={teamId} activity={activity} group={group} staff={wholeTeam} />)}
          </Stack>
        </li>} />}
      {extra}
    </Paper>
  );
}

// ========== TOTALS ==========
function Totals({ data }: { data: HoursReportData }) {
  const { totals } = data;
  const overlap = overlapLine(totals);
  const figures = [
    { label: 'Hours', value: formatHours(totals.minutes) },
    { label: 'People', value: totals.people },
    { label: 'Activities', value: totals.activities },
    { label: 'Travel, not in the hours', value: formatHours(totals.travel_minutes) },
  ];
  return (
    <Box component="section" aria-label="Team totals">
      {/* A teammate reads these above their own rows, so say whose they are. */}
      {!data.whole_team && <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Team totals</Typography>}
      <Box sx={figureGrid}>
        {figures.map((figure) => <Paper key={figure.label} sx={{ p: { xs: 1, sm: 2 }, textAlign: 'center' }}>
          <Typography variant="h5" component="div">{figure.value}</Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{figure.label}</Typography>
        </Paper>)}
      </Box>
      {overlap && <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mt: 1
        }}>{overlap}</Typography>}
    </Box>
  );
}

// ========== LOGGED TIME ==========
// One line per entry, for whoever may correct or remove it.
export interface EntryActions { onEdit: (entry: HoursEntry) => void; onRemove: (entry: HoursEntry) => void }

function EntryRow({ entry, who, actions }: { entry: HoursEntry; who: string; actions: EntryActions }) {
  return (
    <Box component="li" sx={{ ...managementRow, flexWrap: 'nowrap' }}>
      <Box sx={{ minWidth: 0 }}>
        <Typography variant="body2">{who}, {formatHours(entry.minutes)}</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{entryText(entry, purposeLabels[entry.purpose])}</Typography>
      </Box>
      {entry.may_change && <Box sx={{ display: 'flex', flexShrink: 0 }}>
        <Tooltip title="Change"><IconButton aria-label={`Change ${who}'s time`} sx={{ minWidth: 44, minHeight: 44 }} onClick={() => actions.onEdit(entry)}>
          <EditOutlinedIcon fontSize="small" /></IconButton></Tooltip>
        <Tooltip title="Remove"><IconButton aria-label={`Remove ${who}'s time`} color="error" sx={{ minWidth: 44, minHeight: 44 }} onClick={() => actions.onRemove(entry)}>
          <DeleteOutlineIcon fontSize="small" /></IconButton></Tooltip>
      </Box>}
    </Box>
  );
}

// ========== ONE ACTIVITY ==========
// Closed, it shows the hours; opened, the people and the way to its net or board.
function ActivityRow({ teamId, activity, wholeTeam, actions }: { teamId: number; activity: HoursActivity; wholeTeam: boolean; actions: EntryActions }) {
  const [open, setOpen] = useState(false);
  const body = useId();
  const minutes = activity.totals?.minutes ?? activity.people[0]?.minutes ?? 0;
  const guests = activity.externals ?? [];
  const everyone = [...activity.people, ...guests, ...activity.not_counted, ...activity.unresolved];
  const who = (entry: HoursEntry) => personLabel(everyone.find((row) => row.membership_id === entry.membership_id)
    ?? { membership_id: entry.membership_id, name: null, callsign: null });
  return (
    <li>
      <ListItemButton onClick={() => setOpen(!open)} aria-expanded={open} aria-controls={body} sx={{ px: 0, gap: 1, minHeight: 48 }}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography>{activity.name}</Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            {[recordDate(activity.date), !!activity.totals?.people && plural(activity.totals.people, 'person', 'people'),
              guests.length > 0 && plural(guests.length, 'guest', 'guests')].filter(Boolean).join(' · ')}
          </Typography>
          {activity.open && <Chip size="small" label="Still open" />}
          {activity.entries.length > 0 && <Chip size="small" variant="outlined" label="Reported" />}
        </Box>
        <Typography component="span" sx={{ whiteSpace: 'nowrap' }}>{formatHours(minutes)}</Typography>
        <ExpandMoreIcon color="action" sx={{ transform: open ? 'rotate(180deg)' : 'none' }} />
      </ListItemButton>
      <Collapse in={open} id={body} unmountOnExit>
        <Stack spacing={1} sx={{ pb: 1 }}>
          {activity.people.length
            ? <Stack component="ul" sx={stripedRows}>{activity.people.map((row) => <PersonRow key={row.membership_id} teamId={teamId} row={row} />)}</Stack>
            : <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{wholeTeam ? 'Nobody on the team has hours here.' : 'You have no hours here.'}</Typography>}
          {guests.length > 0 && <>
            <Typography variant="subtitle2" component="h3">External guests</Typography>
            <Stack component="ul" sx={stripedRows}>{guests.map((row) => <PersonRow key={row.membership_id} teamId={teamId} row={row} />)}</Stack>
          </>}
          {/* Shows for time members logged: each entry as typed. */}
          {activity.entries.length > 0 && <>
            <Typography variant="subtitle2" component="h3">Logged time</Typography>
            <Stack component="ul" sx={stripedRows}>{activity.entries.map((entry) =>
              <EntryRow key={entry.id} entry={entry} who={who(entry)} actions={actions} />)}</Stack>
          </>}
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 2 }}>
            {activity.net_id != null && <Button component={RouterLink} to={netPath(activity.net_id)} sx={linkButton}>Open the net</Button>}
            {activity.board_ids.length > 0 && <Button component={RouterLink} to={boardPath(teamId, activity.board_ids)} sx={linkButton}>Open the activity</Button>}
          </Box>
        </Stack>
      </Collapse>
    </li>
  );
}

// ========== THE REPORT ==========
export default function HoursReport({ teamId, data, actions }: { teamId: number; data: HoursReportData; actions: EntryActions }) {
  const notCounted = notCountedRows(data);
  const guests = data.externals ?? [];
  return (
    <Stack spacing={2}>
      <Totals data={data} />
      <NeedsAttention teamId={teamId} activities={data.activities} wholeTeam={data.whole_team} />

      {/* ========== PEOPLE ========== */}
      <Paper component="section" sx={panel}>
        <Typography variant="h6" component="h2">{data.whole_team ? 'People' : 'Your hours'}</Typography>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mb: 1
          }}>Travel is shown beside the hours and is not part of them.</Typography>
        <PeopleList teamId={teamId} people={data.people} label="people"
          empty={data.whole_team ? 'No hours recorded in this period.' : 'You have no hours recorded in this period.'} />
      </Paper>

      {/* ========== ACTIVITIES ========== */}
      <Paper component="section" sx={panel}>
        <Typography variant="h6" component="h2" sx={{ mb: 1 }}>{data.whole_team ? 'Activities' : 'Your activities'}</Typography>
        {/* Newest first; the server sends them oldest first. */}
        <ManagementList items={[...data.activities].reverse()} label="activities" matches={matchesActivity}
          empty={data.whole_team ? 'No nets or activities in this period.' : 'You have no nets or activities in this period.'}
          render={(activity) => <ActivityRow key={activity.key} teamId={teamId} activity={activity} wholeTeam={data.whole_team} actions={actions} />} />
      </Paper>

      {/* ========== EXTERNAL GUESTS ========== */}
      {/* Sent with the whole team's result only. */}
      {guests.length > 0 && data.external_totals && <Paper component="section" sx={panel}>
        <Typography variant="h6" component="h2">External guests</Typography>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mb: 1
          }}>
          {`${formatHours(data.external_totals.minutes)} from ${plural(data.external_totals.people, 'guest', 'guests')}, not in the team's totals.`}
        </Typography>
        <PeopleList teamId={teamId} people={guests} label="guests" empty="" />
      </Paper>}

      {/* ========== NOT COUNTED ========== */}
      {/* Present, but neither a teammate nor a guest that day. Nothing to fix. */}
      {notCounted.length > 0 && <Paper component="section" sx={{ ...panel, color: 'text.secondary' }}>
        <Typography variant="subtitle1" component="h2" sx={{ mb: 1 }}>Not counted</Typography>
        <ManagementList items={notCounted} label="activities" empty="" matches={matchesActivity}
          render={(activity) => <li key={activity.key}>
            <Typography variant="body2">{activity.name} · {recordDate(activity.date)}</Typography>
            {activity.not_counted.map((entry) => <Typography key={`${entry.membership_id}:${entry.source}:${entry.reason}`} variant="body2">
              {personLabel(entry)}: {entry.message}
            </Typography>)}
          </li>} />
      </Paper>}
    </Stack>
  );
}
