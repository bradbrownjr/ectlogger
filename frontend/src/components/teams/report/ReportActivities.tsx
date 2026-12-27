import { useState, type FormEvent } from 'react';
import { Box, MenuItem, Paper, Stack, TextField, Typography } from '@mui/material';
import { ManagementButton, ManagementList } from '../manage/ManagementControls';
import { ActivityName } from './ReportRecords';
import { recordDate } from '../MemberFields';
import type { MonthlyReportData, ReportActivity, ReportEdit, ReportRow } from '../../../services/teamReport';
import { rowChoices, rowLabel } from '../../../utils/monthlyReport';

type Save = (edit: ReportEdit) => Promise<boolean>;

// ========== ONE ACTIVITY ==========
// Every event is counted in one place. Leaving one off needs a reason, so
// choosing that asks for it before anything is saved.
function ActivityPlace({ teamId, data, activity, busy, save }: {
  teamId: number;
  data: MonthlyReportData;
  activity: ReportActivity;
  busy: boolean;
  save: Save;
}) {
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState('');
  const choose = (row: ReportRow) => {
    setAsking(row === 'off');
    if (row === 'off') return;
    void save({ placements: { [activity.key]: { row } } });
  };
  const leaveOff = async (event: FormEvent) => {
    event.preventDefault();
    if (await save({ placements: { [activity.key]: { row: 'off', reason: reason.trim() } } })) setAsking(false);
  };
  const row = asking ? 'off' : activity.row;
  return (
    <li>
      <Stack spacing={0.5} sx={{ py: 0.5 }}>
        <Typography variant="body2" sx={{ overflowWrap: 'anywhere' }}><ActivityName teamId={teamId} activity={activity} /></Typography>
        {data.actions.edit
          ? <TextField select size="small" label="Counted in" value={row} disabled={busy} fullWidth
            onChange={(event) => choose(event.target.value as ReportRow)} slotProps={{
          htmlInput: { 'aria-label': `Counted in, ${activity.name}` }
        }}>
            {rowChoices(activity, data.categories).map((choice) =>
              <MenuItem key={choice} value={choice}>{rowLabel(choice, data.categories)}</MenuItem>)}
          </TextField>
          : <Typography variant="body2">{rowLabel(activity.row, data.categories)}</Typography>}
        {/* Why it is where it is, or why it was left off. */}
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          {activity.row === 'off' ? `Left off: ${activity.reason ?? ''}`
            : activity.moved ? `Moved here. ECTLogger would use ${rowLabel(activity.default_row, data.categories)}.`
              : activity.why}
          {activity.open && ' Still open.'}
        </Typography>
        {asking && <Box component="form" onSubmit={leaveOff} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
          <TextField size="small" label="Why leave it off?" value={reason} autoFocus required onChange={(event) => setReason(event.target.value)}
            sx={{ flex: '1 1 180px' }} slotProps={{
            htmlInput: { maxLength: 200 }
          }} />
          <ManagementButton type="submit" variant="outlined" busy={busy} disabled={!reason.trim()}>Leave it off</ManagementButton>
          <ManagementButton onClick={() => setAsking(false)}>Cancel</ManagementButton>
        </Box>}
      </Stack>
    </li>
  );
}

// ========== THE MONTH'S ACTIVITIES ==========
export default function ReportActivities({ teamId, data, busy, save }: {
  teamId: number;
  data: MonthlyReportData;
  busy: boolean;
  save: Save;
}) {
  return (
    <Paper component="section" aria-label="Activities" sx={{ p: { xs: 1.5, sm: 2.5 } }}>
      <Typography variant="h6" component="h2">Activities</Typography>
      <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mb: 1
        }}>
        Choose where each one is counted. A net and the activity linked to it are one line.
      </Typography>
      <ManagementList items={data.activities} label="activities" empty="No nets or activities in this month."
        matches={(activity, query) => `${activity.name} ${activity.date} ${recordDate(activity.date)}`.toLocaleLowerCase().includes(query)}
        render={(activity) => <ActivityPlace key={activity.key} teamId={teamId} data={data} activity={activity} busy={busy} save={save} />} />
    </Paper>
  );
}
