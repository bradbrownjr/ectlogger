import { useState } from 'react';
import { Box, MenuItem, TextField, ToggleButton, ToggleButtonGroup, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { MemberDateField } from '../MemberFields';
import { useManagementMutation } from '../manage/managementRequests';
import { teamHoursApi, type HoursEntry } from '../../../services/teamHours';
import type { Purpose } from '../../../services/teamTagBoards';
import { purposeLabels, purposes } from '../../../utils/meeting';
import { entryDraft, entryFields, formatHours, type EntryDraft } from '../../../utils/teamHours';
import { zoneName } from '../../../utils/tagBoard';

interface Props { teamId: number; zone: string; today: string; entry?: HoursEntry; onClose: () => void; onSaved: () => void }

const pair = { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 2 } as const;

// ========== LOG TIME, OR CHANGE AN ENTRY ==========
export function TimeEntryDialog({ teamId, zone, today, entry, onClose, onSaved }: Props) {
  const [draft, setDraft] = useState<EntryDraft>(() => entryDraft(entry, today));
  const { busy, error, run } = useManagementMutation();
  const set = <K extends keyof EntryDraft>(key: K, value: EntryDraft[K]) => setDraft((current) => ({ ...current, [key]: value }));
  const fields = entryFields(draft);
  const number = (key: 'hours' | 'minutes' | 'travelHours' | 'travelMinutes', label: string) => <TextField type="number" label={label}
    value={draft[key]} disabled={Boolean(busy)} onChange={(event) => set(key, event.target.value)}
    slotProps={{
      htmlInput: { min: 0, max: key.endsWith('inutes') ? 59 : 24, inputMode: 'numeric' }
    }} />;

  return (
    <MemberDialog title={entry ? 'Change logged time' : 'Log time'} action="Save" busy={Boolean(busy)} error={error} disabled={!fields}
      onClose={onClose} onReload={onSaved} onSubmit={() => fields && void run('save', 'Could not save the time.', async () => {
        if (entry) await teamHoursApi.changeTime(teamId, entry.id, { ...fields, version: entry.version });
        else await teamHoursApi.logTime(teamId, fields);
        onSaved();
      })}>
      {!entry && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        For time you put in on your own. Time on the team&apos;s nets and activities is already in the hours.
      </Typography>}
      <TextField label="What you did" required autoFocus value={draft.what} disabled={Boolean(busy)} placeholder="Returned a radio to the EMA"
        onChange={(event) => set('what', event.target.value)} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <TextField select label="Purpose" value={draft.purpose} disabled={Boolean(busy)} onChange={(event) => set('purpose', event.target.value as Purpose)}>
        {purposes.map((purpose) => <MenuItem key={purpose} value={purpose}>{purposeLabels[purpose]}</MenuItem>)}
      </TextField>
      <MemberDateField label="Date" required value={draft.day} disabled={Boolean(busy)} slotProps={{ htmlInput: { max: today } }} onChange={(event) => set('day', event.target.value)} />
      <ToggleButtonGroup exclusive fullWidth size="small" value={draft.timed} disabled={Boolean(busy)} aria-label="How to enter the time"
        onChange={(_, value: boolean | null) => { if (value !== null) set('timed', value); }}>
        <ToggleButton value={true} sx={{ minHeight: 44 }}>Start and end</ToggleButton>
        <ToggleButton value={false} sx={{ minHeight: 44 }}>Total</ToggleButton>
      </ToggleButtonGroup>
      {draft.timed ? <Box>
        <Box sx={pair}>
          {(['start', 'end'] as const).map((key) => <TextField key={key} type="time" label={key === 'start' ? 'Start' : 'End'} value={draft[key]}
            disabled={Boolean(busy)} onChange={(event) => set(key, event.target.value)} slotProps={{
            inputLabel: { shrink: true }
          }} />)}
        </Box>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mt: 0.5
          }}>
          {zoneName(zone)}{draft.start && draft.end && draft.end < draft.start && ' · Ends the next day'}
        </Typography>
      </Box> : <Box sx={pair}>{number('hours', 'Hours')}{number('minutes', 'Minutes')}</Box>}
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>Travel, not in the hours (optional)</Typography>
      <Box sx={pair}>{number('travelHours', 'Travel hours')}{number('travelMinutes', 'Travel minutes')}</Box>
    </MemberDialog>
  );
}

// ========== REMOVE AN ENTRY ==========
export function RemoveEntryDialog({ teamId, entry, onClose, onSaved }: Pick<Props, 'teamId' | 'onClose' | 'onSaved'> & { entry: HoursEntry }) {
  const { busy, error, run } = useManagementMutation();
  return <MemberDialog title="Remove this time?" action="Remove" color="error" busy={Boolean(busy)} error={error} onClose={onClose} onReload={onSaved}
    onSubmit={() => void run('remove', 'Could not remove the time.', async () => { await teamHoursApi.removeTime(teamId, entry.id, entry.version); onSaved(); })}>
    <Typography>{entry.what}, {formatHours(entry.minutes)}</Typography>
  </MemberDialog>;
}
