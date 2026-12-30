import { Alert, Box, Button, Stack, TextField } from '@mui/material';
import type { TeamOwnStation } from '../../../services/teamPostOffices';
import { emptyStation, MAX_STATIONS, stationProblem } from '../../../utils/postOffices';

const target = { minHeight: 44, minWidth: 44 };

// ========== EDIT THE TEAM'S OWN STATIONS ==========
// The parent owns the draft and saves it with the rest of its form.
export default function TeamStationEditor({ stations, onChange, disabled, callsign = '' }: {
  stations: TeamOwnStation[];
  onChange: (stations: TeamOwnStation[]) => void;
  disabled?: boolean;
  /** The team's callsign, filled in on the first station. */
  callsign?: string;
}) {
  const update = (index: number, change: Partial<TeamOwnStation>) =>
    onChange(stations.map((station, i) => i === index ? { ...station, ...change } : station));
  const problem = stationProblem(stations);
  return <Stack spacing={2} sx={{ minWidth: 0 }}>
    {stations.map((station, index) => <Box key={index} component="fieldset" disabled={disabled} sx={{
      m: 0, p: { xs: 1.5, sm: 2 }, minWidth: 0, border: 1, borderColor: 'divider', borderRadius: 1,
    }}>
      <Box component="legend" sx={{ px: 0.5, typography: 'body2' }}>Station {index + 1}</Box>
      <Box sx={{
        display: 'grid', gap: 2, gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(2, minmax(0, 1fr))' },
        '& .MuiInputBase-root': { minHeight: 44 },
      }}>
        <TextField label="Callsign" value={station.callsign} disabled={disabled} fullWidth
          onChange={(event) => update(index, { callsign: event.target.value.toUpperCase() })} slotProps={{ htmlInput: { maxLength: 20 } }} />
        <TextField label="Where or when it is used" value={station.use} disabled={disabled} fullWidth
          onChange={(event) => update(index, { use: event.target.value })} slotProps={{ htmlInput: { maxLength: 200 } }} />
        <TextField label="Station's Winlink address" value={station.winlink_address} disabled={disabled} fullWidth
          onChange={(event) => update(index, { winlink_address: event.target.value })} slotProps={{ htmlInput: { maxLength: 100 } }} />
        <TextField label="Station's packet address" value={station.packet_address} disabled={disabled} fullWidth
          onChange={(event) => update(index, { packet_address: event.target.value.toUpperCase() })} slotProps={{ htmlInput: { maxLength: 100 } }} />
      </Box>
      <Button sx={{ ...target, mt: 1 }} color="error" disabled={disabled} aria-label={`Remove station ${index + 1}`}
        onClick={() => onChange(stations.filter((_, i) => i !== index))}>Remove</Button>
    </Box>)}
    {problem && <Alert severity="warning">{problem}</Alert>}
    <Button variant="outlined" sx={{ ...target, alignSelf: 'flex-start' }} disabled={disabled || stations.length >= MAX_STATIONS}
      onClick={() => onChange([...stations, { ...emptyStation(), callsign: stations.length ? '' : callsign }])}>Add a station</Button>
  </Stack>;
}
