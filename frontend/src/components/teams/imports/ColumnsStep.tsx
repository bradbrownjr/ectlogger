import { Box, FormControl, FormControlLabel, FormLabel, ListSubheader, MenuItem, Radio, RadioGroup, Stack, TextField, Typography } from '@mui/material';
import type { TeamImportDetail, TeamImportMapping } from '../../../services/api';
import {
  columnSamples, DATE_FORMATS, groupTargets, keyColumnOf, NOT_IMPORTED, setColumnTarget, setKeyColumn, UPDATE_POLICIES, usedTargets,
} from '../../../utils/teamImports';
import { SensitiveText } from '../../shared/Sensitive';

const NO_KEY = '';
// One layout for the list of columns: a row of three cells from md up, stacked cards below.
const rowSx = {
  display: 'grid', gridTemplateColumns: { xs: '1fr', md: 'minmax(0, 1fr) minmax(0, 1.2fr) minmax(0, 1fr)' },
  gap: { xs: 1, md: 2 }, alignItems: 'center', p: 1.5, border: 1, borderColor: 'divider', borderRadius: 1,
  '&:nth-of-type(even)': { bgcolor: 'action.hover' },
} as const;

// ========== STEP 1: COLUMNS ==========
// One row per column of the file: its heading, three sample values, and what it holds. The choices are the
// page's own draft until Next saves them. Samples come from the draft's first rows and are shown through
// SensitiveText, so Public mode hides a contact detail whichever column it sits in.
export default function ColumnsStep({ detail, columns, dateFormat, updatePolicy, disabled, onColumns, onDateFormat, onUpdatePolicy }: {
  detail: TeamImportDetail;
  columns: Record<string, string>;
  dateFormat: TeamImportMapping['date_format'];
  updatePolicy: TeamImportMapping['update_policy'];
  disabled: boolean;
  onColumns: (columns: Record<string, string>) => void;
  onDateFormat: (value: TeamImportMapping['date_format']) => void;
  onUpdatePolicy: (value: TeamImportMapping['update_policy']) => void;
}) {
  const groups = groupTargets(detail.targets);
  const keyColumn = keyColumnOf(columns);

  return (
    <Stack spacing={3}>
      <Typography sx={{
        color: "text.secondary"
      }}>Choose what each column of your file holds. Columns set to "Don't import" are left out.</Typography>

      {/* ========== KEY COLUMN ========== */}
      {/* Capabilities are found by their station, radio plans by their name. */}
      {detail.kind !== 'capabilities' && detail.kind !== 'radio_plans' && <TextField select size="small" label="Key column" value={keyColumn ?? NO_KEY} disabled={disabled} fullWidth sx={{ maxWidth: { sm: 420 } }}
        onChange={(event) => onColumns(setKeyColumn(columns, event.target.value === NO_KEY ? null : event.target.value))}
        helperText={detail.kind === 'members' ? "A key is a value that stays the same for each person, such as a member ID. With one, a re-import finds the same people. Without one, names and callsigns are only suggestions." : "Use a stable key to find the same record on a later import."}>
        <MenuItem value={NO_KEY} disabled={detail.kind === 'assets' || detail.kind === 'sweeps' || detail.kind === 'past_activities'}>No key column</MenuItem>
        {detail.headers.map((header) => <MenuItem key={header} value={header}>{header}</MenuItem>)}
      </TextField>}

      {/* ========== COLUMNS ========== */}
      <Stack spacing={1} component="ul" aria-label="Columns in the file" sx={{ listStyle: 'none', p: 0, m: 0 }}>
        <Box component="li" aria-hidden sx={{ display: { xs: 'none', md: 'grid' }, gridTemplateColumns: rowSx.gridTemplateColumns, gap: 2, px: 1.5 }}>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>Column in your file</Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>First values</Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>Holds</Typography>
        </Box>
        {detail.headers.map((header) => {
          const samples = columnSamples(detail.headers, detail.sample_rows, header);
          const used = usedTargets(columns, header);
          return (
            <Box component="li" key={header} sx={rowSx}>
              <Typography sx={{ overflowWrap: 'anywhere', fontWeight: 500 }}>{header}</Typography>
              <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  overflowWrap: 'anywhere'
                }}>
                {samples.length
                  ? samples.map((sample, i) => <span key={i}>{i > 0 && ' | '}<SensitiveText text={sample} /></span>)
                  : 'No values in the first rows'}
              </Typography>
              <TextField select size="small" fullWidth disabled={disabled} value={columns[header] ?? NOT_IMPORTED}
                onChange={(event) => onColumns(setColumnTarget(columns, header, event.target.value))}
                slotProps={{
                  htmlInput: { 'aria-label': `What "${header}" holds` }
                }}>
                <MenuItem value={NOT_IMPORTED}>Don't import</MenuItem>
                {/* A target takes one column, so one another column holds is greyed out. */}
                {groups.flatMap((group) => [
                  <ListSubheader key={`group-${group.group}`}>{group.label}</ListSubheader>,
                  ...group.targets.map((target) => <MenuItem key={target.key} value={target.key} disabled={used.has(target.key)}>{target.label}</MenuItem>),
                ])}
              </TextField>
            </Box>
          );
        })}
      </Stack>

      {/* ========== DATE FORMAT ========== */}
      {(detail.kind === 'members' || detail.kind === 'radio_plans' || detail.kind === 'past_activities') && <FormControl disabled={disabled}>
        <FormLabel id="import-date-format">Date format</FormLabel>
        <RadioGroup row aria-labelledby="import-date-format" value={dateFormat}
          onChange={(event) => onDateFormat(event.target.value as TeamImportMapping['date_format'])}>
          {DATE_FORMATS.map((item) => <FormControlLabel key={item.value} value={item.value} control={<Radio />} label={item.label} />)}
        </RadioGroup>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>How the dates in your file are written.</Typography>
      </FormControl>}

      {/* ========== UPDATE POLICY ========== */}
      {/* Sweeps use keys to recognize past tests but never overwrite one. A radio plan's lines are taken whole. */}
      {detail.kind !== 'capabilities' && detail.kind !== 'sweeps' && detail.kind !== 'radio_plans' && detail.kind !== 'past_activities' && <FormControl disabled={disabled}>
        <FormLabel id="import-update-policy">{detail.kind === 'members' ? 'When a person is already on the roster' : 'When a record already exists'}</FormLabel>
        <RadioGroup aria-labelledby="import-update-policy" value={updatePolicy}
          onChange={(event) => onUpdatePolicy(event.target.value as TeamImportMapping['update_policy'])}>
          {UPDATE_POLICIES.map((item) => <FormControlLabel key={item.value} value={item.value} control={<Radio />}
            label={<><Typography component="span">{item.label}</Typography>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>{item.caption}</Typography></>} />)}
        </RadioGroup>
      </FormControl>}
    </Stack>
  );
}
