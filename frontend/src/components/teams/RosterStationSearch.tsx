import {
  Box, Button, Checkbox, Chip, FormControlLabel, IconButton, ListItemText, MenuItem, Stack, Switch, TextField, ToggleButton,
  ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import BookmarkAddOutlinedIcon from '@mui/icons-material/BookmarkAddOutlined';
import CloseIcon from '@mui/icons-material/Close';
import type { TeamStationRequirement, TeamStationSearch } from '../../services/api';
import { stripedRows } from './manage/ManagementControls';
import {
  emptyRequirement, emptySearch, isWinlink, STATION_BANDS, STATION_FUNCTIONS, STATION_KINDS, STATION_MODES, STATION_PATHS,
} from '../../utils/teamStations';

const MAX_LINES = 10;
const ANY = '';
const POWER = [{ id: 'battery', label: 'Battery' }, { id: 'backup', label: 'Backup power' }];
// Compact selects: a line's selects wrap two or three to a row on a phone.
const selectSx = { flex: '1 1 130px', minWidth: 0, maxWidth: { sm: 200 } };

// ========== ONE-VALUE SELECT ("Any" when blank) ==========
function OneSelect({ label, value, options, onChange }: {
  label: string; value: string | null; options: { id: string; label: string }[]; onChange: (next: string | null) => void;
}) {
  return (
    <TextField
      select
      size="small"
      label={label}
      value={value ?? ANY}
      sx={selectSx}
      onChange={(event) => onChange(event.target.value || null)}
      slotProps={{
        select: { displayEmpty: true },
        inputLabel: { shrink: true }
      }}>
      <MenuItem value={ANY}><em>Any</em></MenuItem>
      {options.map((option) => <MenuItem key={option.id} value={option.id}>{option.label}</MenuItem>)}
    </TextField>
  );
}

// ========== STATION TYPE (Checkmarks pattern, DESIGN.md "Multi-Select Menus") ==========
function KindSelect({ value, onChange }: { value: string[]; onChange: (next: TeamStationRequirement['kinds']) => void }) {
  const order = STATION_KINDS.map((kind) => kind.id);
  return (
    <TextField
      select
      size="small"
      label="Station type"
      value={value}
      sx={selectSx}
      slotProps={{
        select: {
          multiple: true, displayEmpty: true,
          renderValue: (selected) => ((selected as string[]).length
            ? (selected as string[]).map((id) => STATION_KINDS.find((kind) => kind.id === id)?.label ?? id).join(', ')
            : <em>Any</em>),
          onChange: (event) => {
            const next = event.target.value as string[];
            onChange(order.filter((id) => next.includes(id)));
          },
        },

        inputLabel: { shrink: true }
      }}>
      {STATION_KINDS.map((kind) => <MenuItem key={kind.id} value={kind.id}>
        <Checkbox size="small" checked={value.includes(kind.id)} sx={{ p: 0.5, mr: 1 }} />
        <ListItemText primary={kind.label} />
      </MenuItem>)}
    </TextField>
  );
}

const asOptions = (values: string[]) => values.map((value) => ({ id: value, label: value }));

// ========== STATION SEARCH (roster staff) ==========
// One line per requirement; each line holds on one station. The lines are joined by all or any.
// The server sorts members into Matches, Needs confirmation, Does not match and Not stated.
export default function RosterStationSearch({ search, onChange, offerTraining, onSaveView, saveViewBlocked }: {
  search: TeamStationSearch; onChange: (next: TeamStationSearch) => void;
  /** The team has chosen its training: offers Required training. */
  offerTraining: boolean;
  /** Roster staff: opens Save as view for the roster's view and this search. Absent where views can't be saved. */
  onSaveView?: () => void;
  /** Why Save as view is unavailable right now (the team's limit), shown as its tooltip. */
  saveViewBlocked?: string;
}) {
  const setLine = (index: number, part: Partial<TeamStationRequirement>) => onChange({
    ...search, lines: search.lines.map((line, at) => {
      if (at !== index) return line;
      const next = { ...line, ...part };
      // A path asks about a Winlink combination only.
      return isWinlink(next.mode, next.function) ? next : { ...next, path: null };
    }),
  });
  const removeLine = (index: number) => onChange({
    ...search, lines: search.lines.length > 1 ? search.lines.filter((_, at) => at !== index) : [emptyRequirement()],
  });
  const include = (stage: 'reserve' | 'trainee') => onChange({
    ...search, include: search.include.includes(stage) ? search.include.filter((item) => item !== stage) : [...search.include, stage],
  });

  return (
    <Box role="group" aria-label="Station search" sx={{ mt: 1 }}>
      <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mb: 1
        }}>
        Each line is something one station must do. Leave a part on Any when it does not matter.
      </Typography>
      {/* ========== REQUIREMENT LINES ========== */}
      <Stack component="ul" spacing={0.5} sx={stripedRows} aria-label="Requirements">
        {search.lines.map((line, index) => <Box component="li" key={index} sx={{ '&&': { py: 1 } }}>
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' }}>
            <Typography variant="body2" sx={{ fontWeight: 500, flex: { xs: '1 1 100%', sm: '0 0 auto' } }}>
              {search.lines.length > 1 ? `Line ${index + 1}` : 'Needs'}
            </Typography>
            <KindSelect value={line.kinds} onChange={(kinds) => setLine(index, { kinds })} />
            <OneSelect label="Band" value={line.band} options={asOptions(STATION_BANDS)} onChange={(band) => setLine(index, { band })} />
            <OneSelect label="Mode" value={line.mode} options={asOptions(STATION_MODES)} onChange={(mode) => setLine(index, { mode })} />
            <OneSelect label="Used for" value={line.function} options={STATION_FUNCTIONS}
              onChange={(fn) => setLine(index, { function: fn as TeamStationRequirement['function'] })} />
            {/* Shows once the line names a Winlink mode or use. */}
            {isWinlink(line.mode, line.function) && <OneSelect label="Path" value={line.path} options={STATION_PATHS}
              onChange={(path) => setLine(index, { path: path as TeamStationRequirement['path'] })} />}
            <OneSelect label="Power" value={line.power} options={POWER}
              onChange={(power) => setLine(index, { power: power as TeamStationRequirement['power'] })} />
            <TextField
              size="small"
              type="number"
              label="At least (watts)"
              value={line.min_watts ?? ''}
              sx={selectSx}
              placeholder="Any"
              onChange={(event) => {
                const watts = event.target.value === '' ? null : Number(event.target.value);
                setLine(index, { min_watts: watts != null && watts > 0 && watts <= 1500 ? watts : null });
              }}
              slotProps={{
                htmlInput: { min: 1, max: 1500 },
                inputLabel: { shrink: true }
              }} />
            <Tooltip title="Remove this line"><IconButton size="small" aria-label={`Remove line ${index + 1}`}
              onClick={() => removeLine(index)}><CloseIcon fontSize="small" /></IconButton></Tooltip>
          </Box>
        </Box>)}
      </Stack>

      {/* ========== JOIN, EVIDENCE AND SCOPE ========== */}
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center', mt: 1 }}>
        {search.lines.length < MAX_LINES && <Button size="small" startIcon={<AddIcon />}
          onClick={() => onChange({ ...search, lines: [...search.lines, emptyRequirement()] })}>Add a line</Button>}
        {/* Shows once there is more than one line. */}
        {search.lines.length > 1 && <ToggleButtonGroup size="small" exclusive value={search.join} aria-label="Lines to match"
          onChange={(_, join) => { if (join) onChange({ ...search, join }); }}>
          <ToggleButton value="all">All lines</ToggleButton>
          <ToggleButton value="any">Any line</ToggleButton>
        </ToggleButtonGroup>}
        <FormControlLabel sx={{ mr: 0 }} control={<Switch size="small" checked={search.tested || search.reviewed}
          onChange={(event) => onChange({ ...search, tested: event.target.checked, reviewed: event.target.checked && search.reviewed })} />}
          label="Tested only" />
        <FormControlLabel sx={{ mr: 0 }} control={<Switch size="small" checked={search.reviewed}
          onChange={(event) => onChange({ ...search, reviewed: event.target.checked, tested: event.target.checked || search.tested })} />}
          label="Reviewed only" />
        {/* Roster staff: saves the roster's chip and this search as the team's view. */}
        {onSaveView && <Tooltip title={saveViewBlocked ?? ''}><span>
          <Button size="small" startIcon={<BookmarkAddOutlinedIcon />} sx={{ whiteSpace: 'nowrap' }} disabled={Boolean(saveViewBlocked)} onClick={onSaveView}>Save as view</Button>
        </span></Tooltip>}
        {offerTraining && <TextField
          select
          size="small"
          label="Required training"
          value={search.training ?? ANY}
          sx={selectSx}
          onChange={(event) => onChange({ ...search, training: (event.target.value || null) as TeamStationSearch['training'] })}
          slotProps={{
            select: { displayEmpty: true },
            inputLabel: { shrink: true }
          }}>
          <MenuItem value={ANY}><em>Any</em></MenuItem>
          <MenuItem value="recorded">Recorded</MenuItem>
          <MenuItem value="checked">Checked by staff</MenuItem>
        </TextField>}
      </Box>
      {/* Active members are always searched; these add reserve and trainee records. Former records never are. */}
      <Stack direction="row" spacing={1} aria-label="Also search" sx={{ flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5, mt: 1, alignItems: 'center' }}>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            flexShrink: 0
          }}>Also search:</Typography>
        {(['reserve', 'trainee'] as const).map((stage) => {
          const on = search.include.includes(stage);
          return <Chip key={stage} size="small" clickable color={on ? 'primary' : 'default'} variant={on ? 'filled' : 'outlined'}
            label={stage === 'reserve' ? 'Reserve' : 'Trainees'} aria-pressed={on} onClick={() => include(stage)} sx={{ flexShrink: 0 }} />;
        })}
        <Button size="small" color="inherit" sx={{ flexShrink: 0 }} onClick={() => onChange(emptySearch())}>Clear</Button>
      </Stack>
    </Box>
  );
}
