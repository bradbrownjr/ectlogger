import { useState, type ReactElement } from 'react';
import {
  Box, Button, CardActions, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, IconButton,
  ListItemText, MenuItem, Paper, Radio, RadioGroup, Stack, TextField, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import CheckBoxIcon from '@mui/icons-material/CheckBox';
import CheckBoxOutlineBlankIcon from '@mui/icons-material/CheckBoxOutlineBlank';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import CardActionButton from '../CardActionButton';
import TitleLink from '../shared/TitleLink';
import FoldingFormSection from '../forms/FoldingFormSection';
import { managementRow, stripedRows } from './manage/ManagementControls';
import MemberDialog from './MemberDialog';
import MemberEquipment, { ItemDialog } from './MemberEquipment';
import { MemberDateField, recordDate } from './MemberFields';
import TeamError from './TeamError';
import {
  teamApi, type TeamEquipmentResponse, type TeamMemberResponse, type TeamStationCombination, type TeamStationCombinationResponse, type TeamStationFields,
  type TeamStationPath, type TeamStationResponse, type TeamStationTest, type TeamStationTestResult,
} from '../../services/api';
import { localDate, memberError } from '../../utils/teams';
import {
  categoryLabel, isOutOfService, needsRepairText, sharedTexts, stationItemIds, stationSections,
} from '../../utils/teamMemberEquipment';
import {
  backupText, changedText, combinationText, combinationToSend, emptyStation, isWinlink, kindLabel, listOrNotStated,
  pathLabel, POWER_SOURCES, powerSourceLabel, readinessChip, sameCombination, STATION_BANDS, STATION_FUNCTIONS,
  STATION_KINDS, STATION_MODES, STATION_PATHS, TEST_RESULTS, testLine, testsSummary, toggleChoice, wattsText,
} from '../../utils/teamStations';

type Draft = ReturnType<typeof emptyStation>;

// ========== CHECKBOX CHIPS ==========
// One chip per choice, with a checkbox icon so a chosen chip never looks like a hovered one.
function ChoiceChips({ label, options, chosen, onChange, disabled }: {
  label: string; options: { id: string; label: string }[]; chosen: string[]; onChange: (next: string[]) => void; disabled: boolean;
}) {
  const order = options.map((option) => option.id);
  return (
    <Box component="fieldset" sx={{ border: 0, p: 0, m: 0 }}>
      <Typography component="legend" variant="subtitle2" sx={{ mb: 0.5 }}>{label}</Typography>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
        {options.map((option) => {
          const on = chosen.includes(option.id);
          return <Chip key={option.id} label={option.label} clickable disabled={disabled}
            color={on ? 'primary' : 'default'} variant={on ? 'filled' : 'outlined'}
            icon={on ? <CheckBoxIcon /> : <CheckBoxOutlineBlankIcon />}
            role="checkbox" aria-checked={on}
            onClick={() => onChange(toggleChoice(chosen, option.id, order))} />;
        })}
      </Box>
      {!chosen.length && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>None chosen: shown as not stated.</Typography>}
    </Box>
  );
}

const asOptions = (values: string[]) => values.map((value) => ({ id: value, label: value }));
const numberOrNull = (text: string) => (text.trim() === '' ? null : Number(text));
const MAX_COMBINATIONS = 40;

// ========== COMBINATION EDITOR (inside the station dialog) ==========
// One row per band and mode that work together, with what they are used for and, on a Winlink
// combination, the path. Four selects in a row from sm up; two to a row on a phone.
function CombinationRows({ rows, onChange, disabled }: {
  rows: TeamStationCombination[]; onChange: (next: TeamStationCombination[]) => void; disabled: boolean;
}) {
  const set = (index: number, part: Partial<TeamStationCombination>) => onChange(rows.map((row, at) => {
    if (at !== index) return row;
    const next = { ...row, ...part };
    // A path belongs only to a Winlink combination.
    return isWinlink(next.mode, next.function) ? next : { ...next, path: null };
  }));
  const add = () => onChange([...rows, { band: '', mode: '', function: null, path: null }]);
  return (
    <Box component="fieldset" sx={{ border: 0, p: 0, m: 0, minWidth: 0 }}>
      <Typography component="legend" variant="subtitle2">What works here</Typography>
      <Typography
        variant="body2"
        component="p"
        sx={{
          color: "text.secondary",
          mb: 1
        }}>
        Each line is a band and mode that work together on this station. Add a line for each pairing you use.
      </Typography>
      <Stack spacing={1} sx={stripedRows} component="ul">
        {rows.map((row, index) => {
          const twice = rows.some((other, at) => at < index && other.band && other.mode && sameCombination(other, row));
          return <Box component="li" key={row.id ?? `new-${index}`} sx={{ '&&': { py: 1 } }}>
            <Box sx={{ display: 'grid', gap: 1, alignItems: 'center',
              gridTemplateColumns: { xs: 'minmax(0, 1fr) minmax(0, 1fr) auto', sm: 'repeat(4, minmax(0, 1fr)) auto' } }}>
              <TextField select size="small" label="Band" value={row.band} required disabled={disabled}
                onChange={(event) => set(index, { band: event.target.value })}>
                {STATION_BANDS.map((band) => <MenuItem key={band} value={band}>{band}</MenuItem>)}
              </TextField>
              <TextField select size="small" label="Mode" value={row.mode} required disabled={disabled}
                onChange={(event) => set(index, { mode: event.target.value })}>
                {STATION_MODES.map((mode) => <MenuItem key={mode} value={mode}>{mode}</MenuItem>)}
              </TextField>
              {/* On a phone the remove button ends the first row; Used for and Path take the second. */}
              <Box sx={{ gridColumn: { xs: 3, sm: 5 }, gridRow: 1 }}>
                <Tooltip title="Remove this line"><span><IconButton aria-label={`Remove line ${index + 1}`} color="error" disabled={disabled}
                  onClick={() => onChange(rows.filter((_, at) => at !== index))}
                  sx={{ minWidth: 44, minHeight: 44 }}><DeleteOutlineIcon /></IconButton></span></Tooltip>
              </Box>
              <TextField select size="small" label="Used for" value={row.function ?? ''} disabled={disabled}
                onChange={(event) => set(index, { function: (event.target.value || null) as TeamStationCombination['function'] })}>
                <MenuItem value=""><em>Not stated</em></MenuItem>
                {STATION_FUNCTIONS.map((item) => <MenuItem key={item.id} value={item.id}>{item.label}</MenuItem>)}
              </TextField>
              {/* Shows on a Winlink combination only. */}
              {isWinlink(row.mode, row.function) ? <TextField select size="small" label="Path" value={row.path ?? ''} disabled={disabled}
                onChange={(event) => set(index, { path: (event.target.value || null) as TeamStationPath | null })}>
                <MenuItem value=""><em>Not stated</em></MenuItem>
                {STATION_PATHS.map((item) => <MenuItem key={item.id} value={item.id}>{item.label}</MenuItem>)}
              </TextField> : <Box />}
            </Box>
            {twice && <Typography variant="body2" color="error">This line is listed twice.</Typography>}
          </Box>;
        })}
      </Stack>
      {rows.length < MAX_COMBINATIONS && <Button startIcon={<AddIcon />} disabled={disabled} onClick={add}
        sx={{ mt: 1, minHeight: 44 }}>Add a line</Button>}
    </Box>
  );
}

// ========== ADD OR EDIT DIALOG ==========
function StationDialog({ teamId, memberId, station, items, onClose, onSaved }: {
  teamId: number; memberId: number; station: TeamStationResponse | null; items: TeamEquipmentResponse[];
  onClose: () => void; onSaved: () => void;
}) {
  const [draft, setDraft] = useState<Draft>(() => (station ? {
    kind: station.kind, name: station.name, bands: station.bands, modes: station.modes,
    max_power_watts: station.max_power_watts, power_sources: station.power_sources, backup_hours: station.backup_hours,
    antenna: station.antenna, notes: station.notes,
    combinations: (station.combinations ?? []).map(({ id, band, mode, function: fn, path }) => ({ id, band, mode, function: fn, path })),
  } : emptyStation()));
  // The member's items this station uses (the whole list is sent), and any item added from here.
  const [itemIds, setItemIds] = useState<number[]>(() => stationItemIds(station));
  const [added, setAdded] = useState<TeamEquipmentResponse[]>([]);
  const [addingItem, setAddingItem] = useState(false);
  const options = [...items, ...added];
  const [watts, setWatts] = useState(station?.max_power_watts?.toString() ?? '');
  const [hours, setHours] = useState(station?.backup_hours?.toString() ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((current) => ({ ...current, [key]: value }));
  const wattsValue = numberOrNull(watts);
  const hoursValue = numberOrNull(hours);
  const badWatts = wattsValue !== null && !(wattsValue > 0 && wattsValue <= 1500);
  const badHours = hoursValue !== null && !(hoursValue >= 0 && hoursValue <= 1000);
  const combos = draft.combinations;
  const badCombos = combos.some((row, index) => !row.band || !row.mode
    || combos.some((other, at) => at < index && sameCombination(other, row)));
  const canSave = draft.name.trim() !== '' && !badWatts && !badHours && !badCombos && !busy;

  const save = async () => {
    setBusy(true); setError('');
    const body: TeamStationFields = {
      ...draft, name: draft.name.trim(), max_power_watts: wattsValue, backup_hours: hoursValue,
      antenna: draft.antenna?.trim() || null, notes: draft.notes?.trim() || null,
      combinations: combos.map(combinationToSend), item_ids: itemIds,
    };
    try {
      if (station) await teamApi.updateStation(teamId, memberId, station.id, { ...body, version: station.version });
      else await teamApi.addStation(teamId, memberId, body);
      onSaved();
    } catch (err) {
      setError(memberError(err, 'Could not save the station.', true).message);
      setBusy(false);
    }
  };

  return (
    <Dialog open onClose={busy ? undefined : onClose} fullWidth maxWidth="md">
      <DialogTitle>{station ? 'Edit station' : 'Add station'}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          {error && <TeamError message={error} onReload={onSaved} />}
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <TextField select label="Type" value={draft.kind} disabled={busy} sx={{ minWidth: 160 }}
              onChange={(event) => set('kind', event.target.value as Draft['kind'])}>
              {STATION_KINDS.map((kind) => <MenuItem key={kind.id} value={kind.id}>{kind.label}</MenuItem>)}
            </TextField>
            <TextField label="Name" value={draft.name} required fullWidth disabled={busy} placeholder="Home station, Truck"
              onChange={(event) => set('name', event.target.value)} slotProps={{
              htmlInput: { maxLength: 60 }
            }} />
          </Stack>
          <ChoiceChips label="Bands" options={asOptions(STATION_BANDS)} chosen={draft.bands} disabled={busy}
            onChange={(next) => set('bands', next)} />
          <ChoiceChips label="Modes" options={asOptions(STATION_MODES)} chosen={draft.modes} disabled={busy}
            onChange={(next) => set('modes', next)} />
          <CombinationRows rows={combos} disabled={busy} onChange={(next) => set('combinations', next)} />
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <TextField label="Most power (watts)" type="number" value={watts} disabled={busy} fullWidth
              error={badWatts} helperText={badWatts ? 'Enter 1 to 1500 watts.' : 'Leave blank if not known.'}
              onChange={(event) => setWatts(event.target.value)} />
            <TextField label="Hours on backup power" type="number" value={hours} disabled={busy} fullWidth
              error={badHours} helperText={badHours ? 'Enter 0 to 1000 hours.' : 'Leave blank if not known.'}
              onChange={(event) => setHours(event.target.value)} />
          </Stack>
          <ChoiceChips label="Power sources" options={POWER_SOURCES} chosen={draft.power_sources} disabled={busy}
            onChange={(next) => set('power_sources', next)} />
          {/* ========== EQUIPMENT (the member's items this station uses) ========== */}
          <Box>
            {options.length > 0 && <TextField select label="Equipment" value={itemIds} disabled={busy} fullWidth
              helperText="The items this station uses. An item can be in more than one station."
              onChange={(event) => setItemIds(event.target.value as unknown as number[])}
              slotProps={{
                select: {
                  multiple: true,
                  renderValue: (chosen) => options.filter((item) => (chosen as number[]).includes(item.id)).map((item) => item.make_model).join(', '),
                }
              }}>
              {/* A checkbox on every option, so a chosen item never looks like the hovered one (DESIGN.md "Multi-Select Menus"). */}
              {options.map((item) => <MenuItem key={item.id} value={item.id}>
                <Checkbox checked={itemIds.includes(item.id)} tabIndex={-1} disableRipple />
                <ListItemText primary={item.make_model}
                  secondary={[categoryLabel(item.category), isOutOfService(item) ? 'Out of service' : ''].filter(Boolean).join(' · ')} />
              </MenuItem>)}
            </TextField>}
            {!options.length && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>No equipment listed yet.</Typography>}
            <Button startIcon={<AddIcon />} disabled={busy} onClick={() => setAddingItem(true)} sx={{ mt: 0.5, minHeight: 44 }}>Add an item</Button>
          </Box>
          <TextField label="Antenna" value={draft.antenna ?? ''} disabled={busy} fullWidth onChange={(event) => set('antenna', event.target.value)}
            slotProps={{
              htmlInput: { maxLength: 1000 }
            }} />
          <TextField label="Notes" value={draft.notes ?? ''} disabled={busy} fullWidth multiline minRows={2}
            onChange={(event) => set('notes', event.target.value)} slotProps={{
            htmlInput: { maxLength: 2000 }
          }} />
        </Stack>
      </DialogContent>
      <DialogActions>
        {/* An item added here is already saved, so closing the dialog still refreshes the list. */}
        <Button color="inherit" onClick={added.length ? onSaved : onClose} disabled={busy} sx={{ minHeight: 44 }}>Cancel</Button>
        <Button variant="contained" onClick={save} disabled={!canSave} sx={{ minHeight: 44 }}>Save</Button>
      </DialogActions>
      {addingItem && <ItemDialog teamId={teamId} memberId={memberId} item={null} onClose={() => setAddingItem(false)}
        onReload={() => setAddingItem(false)}
        onSaved={(saved) => { setAdded((current) => [...current, saved]); setItemIds((current) => [...current, saved.id]); setAddingItem(false); }} />}
    </Dialog>
  );
}

// ========== RECORD OR EDIT A TEST ==========
// The date, the result, the path on a Winlink combination, who was reached, and notes. Staff
// over the record record it as reviewed; the member as reported.
type TestTarget = { station: TeamStationResponse; combination: TeamStationCombinationResponse; test?: undefined }
  | { station: TeamStationResponse; test: TeamStationTest; combination?: undefined };

function TestDialog({ teamId, memberId, target, reviewer, onClose, onSaved }: {
  teamId: number; memberId: number; target: TestTarget; reviewer: boolean; onClose: () => void; onSaved: () => void;
}) {
  const { station, test } = target;
  const tested = test ? test.combination : target.combination;
  const [draft, setDraft] = useState({
    tested_on: test?.tested_on ?? localDate(), result: (test?.result ?? 'worked') as TeamStationTestResult,
    path: (test ? test.path : target.combination.path) ?? '', endpoint: test?.endpoint ?? '', notes: test?.notes ?? '',
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const future = draft.tested_on > localDate();
  const winlink = isWinlink(tested.mode, tested.function);
  const submit = async () => {
    setBusy(true); setError('');
    const fields = {
      tested_on: draft.tested_on, result: draft.result, endpoint: draft.endpoint.trim() || null, notes: draft.notes.trim() || null,
      ...(winlink ? { path: (draft.path || null) as TeamStationPath | null } : {}),
    };
    try {
      if (test) await teamApi.updateStationTest(teamId, memberId, station.id, test.id, { ...fields, version: test.version });
      else await teamApi.addStationTest(teamId, memberId, station.id, { ...fields, combination_id: target.combination.id });
      onSaved();
    } catch (err) {
      setError(memberError(err, 'Could not save the test.', true).message);
      setBusy(false);
    }
  };
  return (
    <MemberDialog title={`${test ? 'Edit test' : 'Record a test'}: ${combinationText(tested)}`} action={test ? 'Save' : 'Record'}
      busy={busy} error={error} disabled={!draft.tested_on || future} onClose={onClose} onSubmit={submit} onReload={onSaved}>
      <MemberDateField label="Date tested" value={draft.tested_on} required disabled={busy} error={future}
        helperText={future ? 'The date can’t be in the future.' : undefined}
        onChange={(event) => setDraft({ ...draft, tested_on: event.target.value })} />
      <Box component="fieldset" sx={{ border: 0, p: 0, m: 0 }}>
        <Typography component="legend" variant="subtitle2">Result</Typography>
        <RadioGroup row value={draft.result} onChange={(event) => setDraft({ ...draft, result: event.target.value as TeamStationTestResult })}>
          {TEST_RESULTS.map((item) => <FormControlLabel key={item.id} value={item.id} disabled={busy} control={<Radio />} label={item.label} />)}
        </RadioGroup>
      </Box>
      {/* A Winlink test says how it got through: a Telnet success is not RF readiness. */}
      {winlink && (tested.path
        ? <Typography variant="body2">Path: {pathLabel(tested.path)}</Typography>
        : <TextField select label="Path" value={draft.path} disabled={busy} fullWidth
          onChange={(event) => setDraft({ ...draft, path: event.target.value })}>
          <MenuItem value=""><em>Not stated</em></MenuItem>
          {STATION_PATHS.map((item) => <MenuItem key={item.id} value={item.id}>{item.label}</MenuItem>)}
        </TextField>)}
      <TextField label="Who you reached" value={draft.endpoint} disabled={busy} fullWidth helperText="A station, gateway or net. Leave blank if none."
        onChange={(event) => setDraft({ ...draft, endpoint: event.target.value })}
        slotProps={{
          htmlInput: { maxLength: 100 }
        }} />
      <TextField label="Notes" value={draft.notes} disabled={busy} fullWidth multiline minRows={2} onChange={(event) => setDraft({ ...draft, notes: event.target.value })}
        slotProps={{
          htmlInput: { maxLength: 2000 }
        }} />
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        {reviewer ? 'Recorded as reviewed.' : 'Recorded as reported. Team staff review it.'}
      </Typography>
    </MemberDialog>
  );
}

// ========== ONE STATION CARD ==========
function StationCard({ station, editable, reviewer, busy, historyOpen, onHistory, onEdit, onRemove, onRecord, onEditTest,
  onRemoveTest, onReview }: {
  station: TeamStationResponse; editable: boolean; reviewer: boolean; busy: boolean; historyOpen: boolean;
  onHistory: (open: boolean) => void; onEdit: () => void; onRemove: () => void;
  onRecord: (combination: TeamStationCombinationResponse) => void; onEditTest: (test: TeamStationTest) => void;
  onRemoveTest: (test: TeamStationTest) => void; onReview: (test: TeamStationTest) => void;
}) {
  const sources = station.power_sources.map(powerSourceLabel);
  const backup = backupText(station.backup_hours);
  const combinations = station.combinations ?? [];
  const tests = station.tests ?? [];
  const repair = needsRepairText(station);
  const shared = sharedTexts(station);
  const line = (label: string, value: string) => <Typography variant="body2"><strong>{label}:</strong> {value}</Typography>;
  const icon = (test: TeamStationTest, label: string, child: ReactElement, onClick: () => void, color?: 'error') =>
    <Tooltip title={label}><span><IconButton aria-label={`${label}: ${testLine(test, recordDate)}`} color={color} disabled={busy}
      onClick={onClick} sx={{ minWidth: 44, minHeight: 44 }}>{child}</IconButton></span></Tooltip>;
  return (
    <Paper variant="outlined" sx={{ p: 2, minWidth: 0 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap', mb: 1 }}>
        <Typography variant="subtitle1" component="h3" sx={{ overflowWrap: 'anywhere' }}>
          <TitleLink onClick={editable ? onEdit : undefined}>{station.name}</TitleLink>
        </Typography>
        <Chip size="small" label={kindLabel(station.kind)} />
      </Box>
      <Stack spacing={0.5}>
        {line('Bands', listOrNotStated(station.bands))}
        {line('Modes', listOrNotStated(station.modes))}
        {line('Most power', wattsText(station.max_power_watts))}
        {line('Power sources', [listOrNotStated(sources), backup].filter(Boolean).join('; '))}
        {station.antenna && line('Antenna', station.antenna)}
        {station.equipment && line('Equipment', station.equipment.map((item) => item.make_model).join(', '))}
        {station.notes && line('Notes', station.notes)}
      </Stack>

      {/* ========== WHAT DEPLOYING COSTS ========== */}
      {/* Derived by the server from the items stations share; shows only where there is something to say. */}
      {(repair || shared.length > 0) && <Stack spacing={0.5} sx={{ mt: 1 }}>
        {repair && <Box><Chip size="small" color="warning" label={repair} sx={{ height: 'auto', '& .MuiChip-label': { whiteSpace: 'normal', py: 0.25 } }} /></Box>}
        {shared.map((entry) => <Typography key={entry.key} variant="body2">{entry.text}</Typography>)}
      </Stack>}

      {/* ========== WHAT WORKS HERE ========== */}
      {/* Each combination with its readiness, worked out from its tests. */}
      <Typography variant="subtitle2" component="h4" sx={{ mt: 2, mb: 0.5 }}>What works here</Typography>
      {!combinations.length && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        No combinations listed.{editable ? ' Edit the station to add the band and mode pairings you use.' : ''}
      </Typography>}
      {combinations.length > 0 && <Stack component="ul" spacing={0.5} sx={stripedRows}>
        {combinations.map((combination) => {
          const chip = readinessChip(combination.readiness, recordDate);
          const changed = combination.readiness.state === 'retest' ? changedText(combination.readiness.changed) : null;
          return (
            <Box component="li" key={combination.id} sx={managementRow}>
              <Box sx={{ minWidth: 0, flex: '1 1 12rem' }}>
                <Typography variant="body2">{combinationText(combination)}</Typography>
                <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mt: 0.5 }}>
                  <Chip size="small" color={chip.color} variant={chip.color === 'default' ? 'outlined' : 'filled'} label={chip.label} />
                  {/* The newest test was reviewed by team staff. */}
                  {combination.readiness.reviewed && combination.readiness.state !== 'not_tested' &&
                    <Chip size="small" variant="outlined" label="Reviewed" />}
                </Box>
                {changed && <Typography variant="body2" component="p" sx={{
                  color: "text.secondary"
                }}>{changed}</Typography>}
              </Box>
              {/* Shows for the member and roster staff over the record. */}
              {editable && <Button variant="outlined" disabled={busy} sx={{ minHeight: 44, flexShrink: 0 }}
                aria-label={`Record a test: ${combinationText(combination)}`} onClick={() => onRecord(combination)}>Record a test</Button>}
            </Box>
          );
        })}
      </Stack>}

      {/* ========== TEST HISTORY (folded) ========== */}
      {tests.length > 0 && <FoldingFormSection captionVariant="body2" id={`station-${station.id}-tests`} title="Test history" summary={testsSummary(tests)}
        showLabel="Show" optionCount={tests.length} chips={[]} expanded={historyOpen} onExpandedChange={onHistory}>
        <Stack component="ul" spacing={0.5} sx={stripedRows}>
          {tests.map((test) => <Box component="li" key={test.id} sx={managementRow}>
            <Box sx={{ minWidth: 0, flex: '1 1 12rem' }}>
              <Typography variant="body2">{testLine(test, recordDate)}</Typography>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>
                {[test.endpoint && `Reached ${test.endpoint}`,
                  test.status === 'reviewed'
                    ? `Reviewed${test.reviewed_by ? ` by ${test.reviewed_by}` : ''}`
                    : `Reported${test.recorded_by ? ` by ${test.recorded_by}` : ''}, not reviewed`]
                  .filter(Boolean).join(' · ')}
              </Typography>
              {test.notes && <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>{test.notes}</Typography>}
            </Box>
            <Stack
              direction="row"
              sx={{
                alignItems: "center",
                flexShrink: 0
              }}>
              {/* Team staff over the record review a reported test. */}
              {reviewer && test.status === 'reported' && <Button variant="outlined" color="success" disabled={busy} sx={{ minHeight: 44 }}
                aria-label={`Review: ${testLine(test, recordDate)}`} onClick={() => onReview(test)}>Review</Button>}
              {test.may_change && icon(test, 'Edit', <EditOutlinedIcon />, () => onEditTest(test))}
              {test.may_change && icon(test, 'Remove', <DeleteOutlineIcon />, () => onRemoveTest(test), 'error')}
            </Stack>
          </Box>)}
        </Stack>
      </FoldingFormSection>}

      {/* Shows for the member and roster staff over the record. */}
      {editable && <CardActions disableSpacing sx={{ px: 0, pb: 0, pt: 1, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
        <CardActionButton icon={<DeleteOutlineIcon />} label="Remove" color="error" onClick={onRemove} />
        <CardActionButton icon={<EditOutlinedIcon />} label="Edit" onClick={onEdit} />
      </CardActions>}
    </Paper>
  );
}

// ========== STATIONS SECTION ==========
// Home, vehicle, portable and deployable stations, what works on each, and its tests. Read and
// changed like skills: the member and roster staff over the record. Each station and each test
// is a discrete change in its own dialog, apart from the page's Save.
export default function MemberStations({ teamId, member, onChanged }: {
  teamId: number; member: TeamMemberResponse; onChanged: () => void;
}) {
  const stations = member.stations ?? [];
  const items = member.equipment ?? [];
  const editable = Boolean(member.write_groups?.includes('skills'));
  const reviewer = Boolean(member.actions?.review_station_tests);
  const [editing, setEditing] = useState<TeamStationResponse | null | 'new'>(null);
  const [removing, setRemoving] = useState<TeamStationResponse | null>(null);
  const [testing, setTesting] = useState<TestTarget | null>(null);
  const [removingTest, setRemovingTest] = useState<{ station: TeamStationResponse; test: TeamStationTest } | null>(null);
  // Test history starts folded on every station.
  const [openHistory, setOpenHistory] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const run = async (call: () => Promise<unknown>, failure: string, done: () => void) => {
    setBusy(true); setError('');
    try {
      await call();
      done();
      onChanged();
    } catch (err) {
      setError(memberError(err, failure, true).message);
    } finally {
      setBusy(false);
    }
  };
  const remove = () => removing && run(() => teamApi.removeStation(teamId, member.id, removing.id, removing.version),
    'Could not remove the station.', () => setRemoving(null));
  const removeTest = () => removingTest && run(
    () => teamApi.removeStationTest(teamId, member.id, removingTest.station.id, removingTest.test.id, removingTest.test.version),
    'Could not remove the test.', () => setRemovingTest(null));
  const review = (station: TeamStationResponse, test: TeamStationTest) => run(
    () => teamApi.reviewStationTest(teamId, member.id, station.id, test.id, test.version), 'Could not review the test.', () => undefined);

  return (
    <Stack spacing={2} component="section" aria-label="Stations">
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        Ways to operate: at home, in a vehicle, or set up at another site. A list left empty shows as not stated.
        A test records how a band and mode did on a given day. The items a station uses come from your equipment, below.
      </Typography>
      {error && <TeamError message={error} onReload={() => { setError(''); onChanged(); }} />}
      {!stations.length && <Typography sx={{
        color: "text.secondary"
      }}>No stations stated.</Typography>}
      {/* Home, Vehicles and Deployable (portable and deployable together); a section shows once it has a station.
          From md up two sections sit side by side, and a section with two or more stations takes the whole row
          and lays its cards two to a row, so a lone station never leaves half the page empty. */}
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: 'repeat(2, minmax(0, 1fr))' }, gap: 2, alignItems: 'start' }}>
        {stationSections(stations).map((section) => {
          const group = section.stations;
          const wide = group.length > 1;
          return <Stack key={section.id} spacing={1} sx={{ minWidth: 0, gridColumn: { md: wide ? '1 / -1' : 'auto' } }}>
            <Typography variant="subtitle1" component="h2">{section.label}</Typography>
            <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: wide ? 'repeat(2, minmax(0, 1fr))' : 'minmax(0, 1fr)' }, gap: 2, alignItems: 'start' }}>
              {group.map((station) => <StationCard key={station.id} station={station} editable={editable} reviewer={reviewer} busy={busy}
                historyOpen={openHistory.has(station.id)}
                onHistory={(open) => setOpenHistory((current) => {
                  const next = new Set(current);
                  if (open) next.add(station.id); else next.delete(station.id);
                  return next;
                })}
                onEdit={() => setEditing(station)} onRemove={() => setRemoving(station)}
                onRecord={(combination) => setTesting({ station, combination })}
                onEditTest={(test) => setTesting({ station, test })}
                onRemoveTest={(test) => setRemovingTest({ station, test })}
                onReview={(test) => void review(station, test)} />)}
            </Box>
          </Stack>;
        })}
      </Box>
      {/* Shows for the member and roster staff over the record. */}
      {editable && <Box><Button variant="outlined" startIcon={<AddIcon />} sx={{ minHeight: 44 }} onClick={() => setEditing('new')}>Add station</Button></Box>}
      {/* Shows for the member and roster staff over the record, and to anyone who reads items there are. */}
      {(editable || items.length > 0) && <MemberEquipment teamId={teamId} member={member} items={items} editable={editable}
        mayGive={Boolean(member.actions?.give_equipment)} onChanged={onChanged} />}
      {editing && <StationDialog teamId={teamId} memberId={member.id} station={editing === 'new' ? null : editing} items={items}
        onClose={() => setEditing(null)} onSaved={() => { setEditing(null); onChanged(); }} />}
      {testing && <TestDialog teamId={teamId} memberId={member.id} target={testing} reviewer={reviewer}
        onClose={() => setTesting(null)} onSaved={() => { setTesting(null); onChanged(); }} />}
      {removing && <Dialog open onClose={busy ? undefined : () => setRemoving(null)}>
        <DialogTitle>Remove {removing.name}?</DialogTitle>
        <DialogContent><Typography variant="body2">Its combinations and tests go with it.</Typography></DialogContent>
        <DialogActions>
          <Button color="inherit" onClick={() => setRemoving(null)} disabled={busy} sx={{ minHeight: 44 }}>Cancel</Button>
          <Button color="error" variant="contained" onClick={remove} disabled={busy} sx={{ minHeight: 44 }}>Remove</Button>
        </DialogActions>
      </Dialog>}
      {removingTest && <Dialog open onClose={busy ? undefined : () => setRemovingTest(null)}>
        <DialogTitle>Remove this test?</DialogTitle>
        <DialogContent><Typography variant="body2">{testLine(removingTest.test, recordDate)}</Typography></DialogContent>
        <DialogActions>
          <Button color="inherit" onClick={() => setRemovingTest(null)} disabled={busy} sx={{ minHeight: 44 }}>Cancel</Button>
          <Button color="error" variant="contained" onClick={removeTest} disabled={busy} sx={{ minHeight: 44 }}>Remove</Button>
        </DialogActions>
      </Dialog>}
    </Stack>
  );
}
