import { Box, MenuItem, TextField } from '@mui/material';
import { RADIO_PLACEMENTS, RADIO_PLACEMENT_LABELS, type RadioDraft } from '../../utils/radioSetup';

// ========== RADIO USED: how it was set up, which radio, its power ==========
// Shared by the net's coverage dialog and a team's typed-in coverage result.
// All three are optional, and '' means not recorded.
export default function RadioFields({ value, onChange, disabled }: { value: RadioDraft; onChange: (next: RadioDraft) => void; disabled?: boolean }) {
  const set = (patch: Partial<RadioDraft>) => onChange({ ...value, ...patch });
  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1.2fr 1.4fr 0.8fr' }, gap: 1.5 }}>
      <TextField
        select
        size="small"
        label="Radio setup"
        value={value.radio_placement}
        disabled={disabled}
        onChange={(e) => set({ radio_placement: e.target.value as RadioDraft['radio_placement'] })}
        slotProps={{
          select: { displayEmpty: true },
          inputLabel: { shrink: true }
        }}>
        <MenuItem value=""><em>Not recorded</em></MenuItem>
        {RADIO_PLACEMENTS.map((p) => <MenuItem key={p} value={p}>{RADIO_PLACEMENT_LABELS[p]}</MenuItem>)}
      </TextField>
      <TextField
        size="small"
        label="Radio"
        placeholder="FT-991A"
        value={value.radio_model}
        disabled={disabled}
        onChange={(e) => set({ radio_model: e.target.value })}
        slotProps={{
          htmlInput: { maxLength: 100 },
          inputLabel: { shrink: true }
        }} />
      <TextField
        size="small"
        label="Power"
        placeholder="50W"
        value={value.power}
        disabled={disabled}
        onChange={(e) => set({ power: e.target.value })}
        slotProps={{
          htmlInput: { maxLength: 100 },
          inputLabel: { shrink: true }
        }} />
    </Box>
  );
}
