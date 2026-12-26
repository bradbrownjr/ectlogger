import { useState } from 'react';
import { MenuItem, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import { EMPTY_DRAFT, toPayload, type FrequencyDraft, type FrequencyItem } from '../../forms/CommunicationPlanPanel';
import FrequencyRadioFieldsEditor from '../../forms/FrequencyRadioFields';
import { frequencyApi } from '../../../services/api';
import { FREQUENCY_MODES, frequencyEntryFor } from '../../../utils/frequencyModes';

// ========== NEW FREQUENCY ==========
// Adds an entry to the site's shared list from a radio plan's editor, through the same call as a net's
// Communication Plan tab, so the server's duplicate check and tone and offset rules apply here too.
export default function NewFrequencyDialog({ onClose, onAdded }: { onClose: () => void; onAdded: (added: FrequencyItem & { id: number }) => void }) {
  const [draft, setDraft] = useState<FrequencyDraft>(EMPTY_DRAFT);
  const action = useManagementMutation();
  const entry = frequencyEntryFor(draft.mode);
  const set = (change: Partial<FrequencyDraft>) => setDraft((prev) => ({ ...prev, ...change }));

  const add = () => void action.run('add', 'Could not add the frequency.', async () => {
    const { data } = await frequencyApi.create(toPayload(draft));
    onAdded(data);
  });

  return (
    <MemberDialog title="New frequency" action="Add" maxWidth="sm" busy={Boolean(action.busy)} error={action.error}
      disabled={!draft.frequency.trim() && !draft.network.trim()} onClose={onClose} onSubmit={add}>
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>It goes in the site's shared list, which every net can use.</Typography>
      <TextField select label="Mode" value={draft.mode} fullWidth onChange={(e) => set({ mode: e.target.value })}>
        {FREQUENCY_MODES.map((mode) => <MenuItem key={mode.value} value={mode.value}>{mode.label}</MenuItem>)}
      </TextField>
      {/* A dial frequency, or the network or room of a digital mode */}
      {entry === 'frequency'
        ? <TextField label="Frequency (MHz)" value={draft.frequency} fullWidth autoFocus onChange={(e) => set({ frequency: e.target.value, network: '', talkgroup: '' })}
          slotProps={{
            htmlInput: { maxLength: 50, inputMode: 'decimal' }
          }} />
        : <TextField label={entry === 'room' ? 'Room' : 'Network'} value={draft.network} fullWidth autoFocus onChange={(e) => set({ network: e.target.value, frequency: '' })}
          slotProps={{
            htmlInput: { maxLength: 100 }
          }} />}
      {/* Modes with talkgroups only */}
      {entry === 'network' && <TextField label="Talkgroup" value={draft.talkgroup} fullWidth onChange={(e) => set({ talkgroup: e.target.value })}
        slotProps={{
          htmlInput: { maxLength: 50 }
        }} />}
      <FrequencyRadioFieldsEditor mode={draft.mode} value={draft} onChange={(radio) => set(radio)} />
      <TextField label="Description" value={draft.description} fullWidth placeholder="Callsign and town of the repeater" onChange={(e) => set({ description: e.target.value })}
        slotProps={{
          htmlInput: { maxLength: 500 }
        }} />
    </MemberDialog>
  );
}
