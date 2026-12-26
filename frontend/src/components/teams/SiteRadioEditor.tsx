import { Box, Button, Checkbox, FormHelperText, IconButton, ListItemText, MenuItem, Stack, TextField, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import { stripedRows } from './manage/ManagementControls';
import type { SiteRadioLine, TeamStationFunction, TeamStationPath, TeamStationTestResult } from '../../services/api';
import { addPicked, canAdd, siteLineText, siteRadioProblem, type SiteRadioAdding, type SiteRadioDraft } from '../../utils/siteRadio';
import { todayInput } from '../../utils/teamOwnership';
import { isWinlink, STATION_BANDS, STATION_FUNCTIONS, STATION_MODES, STATION_PATHS, TEST_RESULTS } from '../../utils/teamStations';

// ========== SHARES: whether the site takes part, and nothing more about it ==========
// CISA keeps the program's frequencies and stations For Official Use Only, so no field asks for them.
export function SharesField({ value, onChange }: { value: boolean | null; onChange: (value: boolean | null) => void }) {
  return (
    <TextField
      select
      label="Takes part in SHARES"
      value={value === null ? '' : value ? 'yes' : 'no'}
      fullWidth
      helperText="Only yes or no. Don't enter SHARES frequencies or call signs anywhere on this site."
      onChange={(event) => onChange(event.target.value === '' ? null : event.target.value === 'yes')}
      slotProps={{
        select: { displayEmpty: true },
        inputLabel: { shrink: true }
      }}>
      <MenuItem value=""><em>Not stated</em></MenuItem>
      <MenuItem value="yes">Yes</MenuItem>
      <MenuItem value="no">No</MenuItem>
    </TextField>
  );
}

// ========== WHAT WORKS BY RADIO FROM A PLACE ==========
// On the location form and the section's county form. Pick a mode and its bands once and each band gets its own line,
// then each line takes its last test. What is still picked when the form is saved is added too (siteRadio.ts::linesToSend).
export default function SiteRadioEditor({ title = 'What works by radio from here', value, onChange, disabled }: {
  title?: string; value: SiteRadioDraft; onChange: (value: SiteRadioDraft) => void; disabled?: boolean;
}) {
  const { lines, adding } = value;
  const problem = siteRadioProblem(value);
  const pick = (part: Partial<SiteRadioAdding>) => onChange({ lines, adding: { ...adding, ...part } });
  const change = (index: number, part: Partial<SiteRadioLine>) =>
    onChange({ adding, lines: lines.map((line, at) => (at === index ? { ...line, ...part } : line)) });
  return (
    <Box component="fieldset" sx={{ border: 0, p: 0, m: 0, minWidth: 0 }}>
      <Typography component="legend" variant="subtitle2">{title}</Typography>
      <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mb: 1
        }}>What you can do from there, not the equipment.</Typography>
      {/* ---------- One row per band and mode, with its last test ---------- */}
      {lines.length > 0 && <Stack component="ul" spacing={0.5} sx={[stripedRows, { mb: 1.5 }]}>
        {lines.map((line, index) => {
          const name = siteLineText(line);
          return (
            <Box component="li" key={name} sx={{ '&&': { py: 1 }, display: 'grid', gap: 1, alignItems: 'center', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr) auto' }}>
              <Typography variant="body2" sx={{ gridColumn: '1 / 3', overflowWrap: 'anywhere' }}>{name}</Typography>
              <Tooltip title="Remove this line"><span><IconButton aria-label={`Remove ${name}`} color="error" disabled={disabled} sx={{ minWidth: 44, minHeight: 44 }}
                onClick={() => onChange({ adding, lines: lines.filter((_, at) => at !== index) })}><DeleteOutlineIcon /></IconButton></span></Tooltip>
              {/* On a phone the date and the result each take the full width, or both are cut off. */}
              <TextField
                type="date"
                size="small"
                label="Last tested"
                sx={{ gridColumn: { xs: '1 / -1', sm: 'auto' } }}
                value={line.tested_on ?? ''}
                disabled={disabled}
                onChange={(event) => change(index, { tested_on: event.target.value || null })}
                slotProps={{
                  htmlInput: { max: todayInput(), 'aria-label': `Last tested: ${name}` },
                  inputLabel: { shrink: true }
                }} />
              <TextField
                select
                size="small"
                label="Result"
                sx={{ gridColumn: { xs: '1 / -1', sm: 'auto' } }}
                value={line.result ?? ''}
                disabled={disabled}
                onChange={(event) => change(index, { result: (event.target.value || null) as TeamStationTestResult | null })}
                slotProps={{
                  select: { displayEmpty: true },
                  inputLabel: { shrink: true }
                }}>
                <MenuItem value=""><em>Not tested</em></MenuItem>
                {TEST_RESULTS.map((result) => <MenuItem key={result.id} value={result.id}>{result.label}</MenuItem>)}
              </TextField>
            </Box>
          );
        })}
      </Stack>}
      {/* ---------- The add row ---------- */}
      <Box sx={{ display: 'grid', gap: 1, gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' }}>
        <TextField select size="small" label="Mode" value={adding.mode} disabled={disabled} onChange={(event) => pick({ mode: event.target.value })}>
          {STATION_MODES.map((mode) => <MenuItem key={mode} value={mode}>{mode}</MenuItem>)}
        </TextField>
        {/* Checkmarks pattern, DESIGN.md "Multi-Select Menus". */}
        <TextField select size="small" label="Bands" value={adding.bands} disabled={disabled} slotProps={{
          select: {
            multiple: true, renderValue: (selected) => (selected as string[]).join(', '),
            onChange: (event) => { const next = event.target.value as string[]; pick({ bands: STATION_BANDS.filter((band) => next.includes(band)) }); },
          }
        }}>
          {STATION_BANDS.map((band) => <MenuItem key={band} value={band}>
            <Checkbox size="small" checked={adding.bands.includes(band)} sx={{ p: 0.5, mr: 1 }} /><ListItemText primary={band} />
          </MenuItem>)}
        </TextField>
        <TextField
          select
          size="small"
          label="Used for"
          value={adding.function ?? ''}
          disabled={disabled}
          onChange={(event) => pick({ function: (event.target.value || null) as TeamStationFunction | null })}
          slotProps={{
            select: { displayEmpty: true },
            inputLabel: { shrink: true }
          }}>
          <MenuItem value=""><em>Not stated</em></MenuItem>
          {STATION_FUNCTIONS.map((item) => <MenuItem key={item.id} value={item.id}>{item.label}</MenuItem>)}
        </TextField>
        {/* Shows for Winlink only. */}
        {isWinlink(adding.mode, adding.function) && <TextField
          select
          size="small"
          label="Path"
          value={adding.path ?? ''}
          disabled={disabled}
          onChange={(event) => pick({ path: (event.target.value || null) as TeamStationPath | null })}
          slotProps={{
            select: { displayEmpty: true },
            inputLabel: { shrink: true }
          }}>
          <MenuItem value=""><em>Not stated</em></MenuItem>
          {STATION_PATHS.map((item) => <MenuItem key={item.id} value={item.id}>{item.label}</MenuItem>)}
        </TextField>}
      </Box>
      <Button startIcon={<AddIcon />} disabled={disabled || !canAdd(adding)} sx={{ mt: 1, minHeight: 44 }} onClick={() => onChange(addPicked(value))}>Add</Button>
      {problem && <FormHelperText error>{problem}</FormHelperText>}
    </Box>
  );
}
