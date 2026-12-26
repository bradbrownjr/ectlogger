import { useState } from 'react';
import { Box, Button, Checkbox, FormControlLabel, ListItemText, MenuItem, Stack, Switch, TextField } from '@mui/material';
import SearchIcon from '@mui/icons-material/Search';
import type { CapabilitySearch } from '../../services/sectionCapabilities';
import { CAPABILITY_BANDS, bandLabel, canSearchCapabilities, readCapabilitySearch } from '../../utils/sectionCapabilities';
import { STATION_FUNCTIONS, STATION_MODES, STATION_PATHS } from '../../utils/teamStations';

const fieldWidth = { minWidth: 0, maxWidth: '100%', flex: { xs: '1 1 45%', sm: '1 1 152px' } } as const;

// ========== CAPABILITY FILTERS ==========
// Both the grid and the search use the same two switches.
export function CapabilitySwitches({ backupPower, tested, onBackup, onTested }: {
  backupPower: boolean; tested: boolean; onBackup: (value: boolean) => void; onTested: (value: boolean) => void;
}) {
  return (
    <Stack direction="row" spacing={1} useFlexGap sx={{
      flexWrap: "wrap"
    }}>
      <FormControlLabel control={<Switch checked={backupPower} onChange={(_, next) => onBackup(next)} />} label="On backup power" />
      <FormControlLabel control={<Switch checked={tested} onChange={(_, next) => onTested(next)} />} label="Tested only" />
    </Stack>
  );
}

function Choices({ label, options, selected, onChange, display = (value) => value }: {
  label: string; options: string[]; selected: string[]; onChange: (values: string[]) => void; display?: (value: string) => string;
}) {
  return (
    <TextField select size="small" label={label} value={selected} sx={fieldWidth} slotProps={{
      select: {
        multiple: true, renderValue: (values) => (values as string[]).map(display).join(', '),
        onChange: (event) => {
          const values = event.target.value as string[];
          onChange(options.filter((value) => values.includes(value)));
        },
      }
    }}>
      {options.map((value) => <MenuItem value={value} key={value}>
        <Checkbox size="small" checked={selected.includes(value)} sx={{ p: 0.5, mr: 1 }} />
        <ListItemText primary={display(value)} />
      </MenuItem>)}
    </TextField>
  );
}

export default function CapabilitySearchForm({ q, onSearch }: { q: string | null; onSearch: (search: CapabilitySearch) => void }) {
  const [draft, setDraft] = useState(() => readCapabilitySearch(q));
  const change = (patch: Partial<CapabilitySearch>) => setDraft((prior) => ({ ...prior, ...patch }));
  const ready = canSearchCapabilities(draft) && draft.bands.length <= 18;

  return (
    <Stack component="form" spacing={0.5} onSubmit={(event) => { event.preventDefault(); if (ready) onSearch(draft); }}>
      {/* Each band can be paired with each mode. Use and path apply to every pairing. */}
      <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
        <Choices label="Bands" options={CAPABILITY_BANDS} selected={draft.bands} display={bandLabel}
          onChange={(bands) => change({ bands })} />
        <Choices label="Modes" options={STATION_MODES} selected={draft.modes} onChange={(modes) => change({ modes })} />
        <TextField
          select
          size="small"
          label="Used for"
          value={draft.function ?? ''}
          sx={fieldWidth}
          onChange={(event) => change({ function: STATION_FUNCTIONS.find(({ id }) => id === event.target.value)?.id ?? null })}
          slotProps={{
            select: { displayEmpty: true },
            inputLabel: { shrink: true }
          }}>
          <MenuItem value="">Any use</MenuItem>
          {STATION_FUNCTIONS.map(({ id, label }) => <MenuItem key={id} value={id}>{label}</MenuItem>)}
        </TextField>
        <TextField
          select
          size="small"
          label="Path"
          value={draft.path ?? ''}
          sx={fieldWidth}
          onChange={(event) => change({ path: STATION_PATHS.find(({ id }) => id === event.target.value)?.id ?? null })}
          slotProps={{
            select: { displayEmpty: true },
            inputLabel: { shrink: true }
          }}>
          <MenuItem value="">Any path</MenuItem>
          {STATION_PATHS.map(({ id, label }) => <MenuItem key={id} value={id}>{label}</MenuItem>)}
        </TextField>
      </Box>
      {draft.bands.length > 18 && <Box role="alert" sx={{ color: 'error.main' }}>Choose up to 18 bands.</Box>}
      <Stack
        direction="row"
        spacing={1}
        useFlexGap
        sx={{
          alignItems: "center",
          flexWrap: "wrap"
        }}>
        <CapabilitySwitches backupPower={draft.backup_power} tested={draft.tested}
          onBackup={(backup_power) => change({ backup_power })} onTested={(tested) => change({ tested })} />
        <Button type="submit" variant="contained" disabled={!ready} startIcon={<SearchIcon />} sx={{ minHeight: 44 }}>Search</Button>
      </Stack>
    </Stack>
  );
}
