import { Box, Button, Checkbox, ListItemText, MenuItem, TextField, ToggleButton, ToggleButtonGroup } from '@mui/material';
import type { TeamCanDoQuery } from '../../services/api';
import { canDoActive, STATION_BANDS, STATION_KINDS, STATION_MODES } from '../../utils/teamStations';

// ========== MULTI-SELECT (Checkmarks pattern, DESIGN.md "Multi-Select Menus") ==========
function MultiSelect({ label, options, value, onChange }: {
  label: string; options: { id: string; label: string }[]; value: string[]; onChange: (next: string[]) => void;
}) {
  const order = options.map((option) => option.id);
  return <TextField select size="small" label={label} value={value} sx={{ minWidth: 140, flex: '1 1 140px', maxWidth: 260 }}
    SelectProps={{
      multiple: true,
      renderValue: (selected) => (selected as string[]).map((id) => options.find((option) => option.id === id)?.label ?? id).join(', '),
      onChange: (event) => {
        const next = event.target.value as string[];
        onChange(order.filter((id) => next.includes(id)));
      },
    }}>
    {options.map((option) => <MenuItem key={option.id} value={option.id}>
      <Checkbox size="small" checked={value.includes(option.id)} sx={{ p: 0.5, mr: 1 }} />
      <ListItemText primary={option.label} />
    </MenuItem>)}
  </TextField>;
}

const asOptions = (values: string[]) => values.map((value) => ({ id: value, label: value }));

// ========== CAN DO FILTER (roster staff) ==========
// Bands, modes and station kinds a member's stations must have. "In one station": a single
// station has all of them. "Across stations": the member's stations between them.
export default function RosterCanDoFilter({ query, onChange }: { query: TeamCanDoQuery; onChange: (next: TeamCanDoQuery) => void }) {
  return <Box role="group" aria-label="Can do" sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center', mt: 1 }}>
    <MultiSelect label="Bands" options={asOptions(STATION_BANDS)} value={query.bands} onChange={(bands) => onChange({ ...query, bands })} />
    <MultiSelect label="Modes" options={asOptions(STATION_MODES)} value={query.modes} onChange={(modes) => onChange({ ...query, modes })} />
    <MultiSelect label="Station type" options={STATION_KINDS} value={query.kinds}
      onChange={(kinds) => onChange({ ...query, kinds: kinds as TeamCanDoQuery['kinds'] })} />
    <ToggleButtonGroup size="small" exclusive value={query.together} aria-label="Match in"
      onChange={(_, together) => { if (together) onChange({ ...query, together }); }}>
      <ToggleButton value="one">In one station</ToggleButton>
      <ToggleButton value="across">Across stations</ToggleButton>
    </ToggleButtonGroup>
    {/* Shows once anything is chosen. */}
    {canDoActive(query) && <Button size="small" color="inherit" onClick={() => onChange({ bands: [], modes: [], kinds: [], together: query.together })}>Clear</Button>}
  </Box>;
}
