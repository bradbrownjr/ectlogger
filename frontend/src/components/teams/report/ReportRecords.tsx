import { Link as RouterLink } from 'react-router-dom';
import { Box, Link, Stack, Typography } from '@mui/material';
import TitleLink from '../../shared/TitleLink';
import { recordDate } from '../MemberFields';
import type { MonthlyReportData, ReportActivity, ReportRow, ReportValueKey } from '../../../services/teamReport';
import { activitiesIn, exactTime, netSessions } from '../../../utils/monthlyReport';
import { personLabel } from '../../../utils/tagBoard';
import { recordsPath, plural, recordPath } from '../../../utils/teamHours';

// ========== THE RECORDS BEHIND A VALUE ==========
// What an opened line of the report shows. Everything comes from the report's
// own answer, so a submitted month shows the records as they were sent.
const list = { m: 0, pl: 2.5 } as const;

const Note = ({ children }: { children: React.ReactNode }) =>
  <Typography variant="body2" sx={{
    color: "text.secondary"
  }}>{children}</Typography>;

/** The activity's name, linked to its net or else its own page, after its date. */
export function ActivityName({ teamId, activity }: { teamId: number; activity: ReportActivity }) {
  return <>
    {recordDate(activity.date)}{' · '}
    <TitleLink to={recordsPath(teamId, activity)}>
      {activity.name}
    </TitleLink>
  </>;
}

function Members({ teamId, data }: { teamId: number; data: MonthlyReportData }) {
  const link = (membershipId: number, label: string, reason?: string) =>
    <Link component={RouterLink} to={recordPath(teamId, membershipId, reason, true)}>{label}</Link>;
  return <Stack spacing={1}>
    <Note>Active and reserve members at the end of the month.</Note>
    {data.members.length > 0 && <Box component="ul" sx={list}>
      {data.members.map((member) => <Typography key={member.membership_id} component="li" variant="body2">
        {link(member.membership_id, personLabel(member))}{member.stage === 'reserve' && ' (reserve)'}
      </Typography>)}
    </Box>}
    {data.unknown_members.length > 0 && <>
      <Typography variant="body2">Not counted, because the record can&apos;t say:</Typography>
      <Box component="ul" sx={list}>
        {data.unknown_members.map((member) => <Typography key={member.membership_id} component="li" variant="body2">
          {link(member.membership_id, personLabel(member), member.reason)}: {member.message}
        </Typography>)}
      </Box>
    </>}
  </Stack>;
}

function Sessions({ teamId, data, stations }: { teamId: number; data: MonthlyReportData; stations?: boolean }) {
  const sessions = netSessions(data.activities);
  if (!sessions.length) return <Note>No net sessions this month.</Note>;
  return <Box component="ul" sx={list}>
    {sessions.map((activity) => <Typography key={activity.key} component="li" variant="body2">
      <ActivityName teamId={teamId} activity={activity} />
      {stations && `: ${plural(activity.stations.length, 'station', 'stations')}`}
      {stations && activity.stations.length > 0 && <Box component="span" sx={{ display: 'block', color: 'text.secondary' }}>
        {activity.stations.join(', ')}
      </Box>}
    </Typography>)}
  </Box>;
}

// One of items 8 to 15: each event, and each member's time on it.
function Events({ teamId, data, row }: { teamId: number; data: MonthlyReportData; row: string }) {
  const events = activitiesIn(data.activities, row as ReportRow);
  if (!events.length) return <Note>Nothing counted here this month.</Note>;
  const minutes = events.reduce((total, activity) => total + activity.minutes, 0);
  return (
    <Stack spacing={1}>
      {events.map((activity) => <Box key={activity.key}>
        <Typography variant="body2">
          <ActivityName teamId={teamId} activity={activity} />: {exactTime(activity.minutes)}
        </Typography>
        <Box component="ul" sx={list}>
          {activity.people.map((person) => <Typography key={person.membership_id} component="li" variant="body2">
            {personLabel(person)}: {exactTime(person.minutes)}
          </Typography>)}
          {activity.guests.map((guest) => <Typography key={guest.membership_id} component="li" variant="body2" sx={{
            color: "text.secondary"
          }}>
            {personLabel(guest)}: {exactTime(guest.minutes)}, external guest, not counted
          </Typography>)}
        </Box>
        {!activity.people.length && !activity.guests.length && <Note>No time recorded.</Note>}
      </Box>)}
      <Typography variant="body2">Members&apos; time in all: {exactTime(minutes)}. Travel is not included.</Typography>
    </Stack>
  );
}

export default function ReportRecords({ teamId, data, valueKey }: {
  teamId: number;
  data: MonthlyReportData;
  valueKey: ReportValueKey;
}) {
  if (valueKey === 'members') return <Members teamId={teamId} data={data} />;
  if (valueKey === 'net_sessions') return <Sessions teamId={teamId} data={data} />;
  if (valueKey === 'net_participants') return <Stack spacing={1}>
    <Note>Each station counts once for each net, however often it checked in.</Note>
    <Sessions teamId={teamId} data={data} stations />
  </Stack>;
  if (valueKey === 'nts_sessions') return <Stack spacing={1}>
    <Note>ECTLogger doesn&apos;t record an NTS liaison. Type the number of these sessions that had one.</Note>
    <Sessions teamId={teamId} data={data} />
  </Stack>;
  return <Events teamId={teamId} data={data} row={valueKey.split('_')[1]} />;
}
