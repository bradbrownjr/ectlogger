import { useState } from 'react';
import {
  Box, Button, CardActions, Chip, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Paper, Stack, TextField,
  Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import CheckBoxIcon from '@mui/icons-material/CheckBox';
import CheckBoxOutlineBlankIcon from '@mui/icons-material/CheckBoxOutlineBlank';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import CardActionButton from '../CardActionButton';
import TeamError from './TeamError';
import { teamApi, type TeamMemberResponse, type TeamStationFields, type TeamStationResponse } from '../../services/api';
import { memberError } from '../../utils/teams';
import {
  backupText, emptyStation, kindLabel, listOrNotStated, POWER_SOURCES, powerSourceLabel, STATION_BANDS, STATION_KINDS,
  STATION_MODES, toggleChoice, wattsText,
} from '../../utils/teamStations';

type Draft = ReturnType<typeof emptyStation>;

// ========== CHECKBOX CHIPS ==========
// One chip per choice, with a checkbox icon so a chosen chip never looks like a hovered one.
function ChoiceChips({ label, options, chosen, onChange, disabled }: {
  label: string; options: { id: string; label: string }[]; chosen: string[]; onChange: (next: string[]) => void; disabled: boolean;
}) {
  const order = options.map((option) => option.id);
  return <Box component="fieldset" sx={{ border: 0, p: 0, m: 0 }}>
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
    {!chosen.length && <Typography variant="caption" color="text.secondary">None chosen: shown as not stated.</Typography>}
  </Box>;
}

const asOptions = (values: string[]) => values.map((value) => ({ id: value, label: value }));
const numberOrNull = (text: string) => (text.trim() === '' ? null : Number(text));

// ========== ADD OR EDIT DIALOG ==========
function StationDialog({ teamId, memberId, station, onClose, onSaved }: {
  teamId: number; memberId: number; station: TeamStationResponse | null; onClose: () => void; onSaved: () => void;
}) {
  const [draft, setDraft] = useState<Draft>(() => (station ? {
    kind: station.kind, name: station.name, bands: station.bands, modes: station.modes,
    max_power_watts: station.max_power_watts, power_sources: station.power_sources, backup_hours: station.backup_hours,
    antenna: station.antenna, notes: station.notes,
  } : emptyStation()));
  const [watts, setWatts] = useState(station?.max_power_watts?.toString() ?? '');
  const [hours, setHours] = useState(station?.backup_hours?.toString() ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((current) => ({ ...current, [key]: value }));
  const wattsValue = numberOrNull(watts);
  const hoursValue = numberOrNull(hours);
  const badWatts = wattsValue !== null && !(wattsValue > 0 && wattsValue <= 1500);
  const badHours = hoursValue !== null && !(hoursValue >= 0 && hoursValue <= 1000);
  const canSave = draft.name.trim() !== '' && !badWatts && !badHours && !busy;

  const save = async () => {
    setBusy(true); setError('');
    const body: TeamStationFields = {
      ...draft, name: draft.name.trim(), max_power_watts: wattsValue, backup_hours: hoursValue,
      antenna: draft.antenna?.trim() || null, notes: draft.notes?.trim() || null,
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

  return <Dialog open onClose={busy ? undefined : onClose} fullWidth maxWidth="sm">
    <DialogTitle>{station ? 'Edit station' : 'Add station'}</DialogTitle>
    <DialogContent>
      <Stack spacing={2} sx={{ pt: 1 }}>
        {error && <TeamError message={error} onReload={onSaved} />}
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField select label="Kind" value={draft.kind} disabled={busy} sx={{ minWidth: 160 }}
            onChange={(event) => set('kind', event.target.value as Draft['kind'])}>
            {STATION_KINDS.map((kind) => <MenuItem key={kind.id} value={kind.id}>{kind.label}</MenuItem>)}
          </TextField>
          <TextField label="Name" value={draft.name} required fullWidth disabled={busy} placeholder="Home station, Truck"
            inputProps={{ maxLength: 60 }} onChange={(event) => set('name', event.target.value)} />
        </Stack>
        <ChoiceChips label="Bands" options={asOptions(STATION_BANDS)} chosen={draft.bands} disabled={busy}
          onChange={(next) => set('bands', next)} />
        <ChoiceChips label="Modes" options={asOptions(STATION_MODES)} chosen={draft.modes} disabled={busy}
          onChange={(next) => set('modes', next)} />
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
        <TextField label="Antenna" value={draft.antenna ?? ''} disabled={busy} fullWidth inputProps={{ maxLength: 1000 }}
          onChange={(event) => set('antenna', event.target.value)} />
        <TextField label="Notes" value={draft.notes ?? ''} disabled={busy} fullWidth multiline minRows={2}
          inputProps={{ maxLength: 2000 }} helperText="Radios, and whether they also go in another station."
          onChange={(event) => set('notes', event.target.value)} />
      </Stack>
    </DialogContent>
    <DialogActions>
      <Button color="inherit" onClick={onClose} disabled={busy} sx={{ minHeight: 44 }}>Cancel</Button>
      <Button variant="contained" onClick={save} disabled={!canSave} sx={{ minHeight: 44 }}>Save</Button>
    </DialogActions>
  </Dialog>;
}

// ========== ONE STATION CARD ==========
function StationCard({ station, editable, onEdit, onRemove }: {
  station: TeamStationResponse; editable: boolean; onEdit: () => void; onRemove: () => void;
}) {
  const sources = station.power_sources.map(powerSourceLabel);
  const backup = backupText(station.backup_hours);
  const line = (label: string, value: string) => <Typography variant="body2"><strong>{label}:</strong> {value}</Typography>;
  return <Paper variant="outlined" sx={{ p: 2 }}>
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap', mb: 1 }}>
      <Typography variant="subtitle1" component="h3" sx={{ overflowWrap: 'anywhere' }}>{station.name}</Typography>
      <Chip size="small" label={kindLabel(station.kind)} />
    </Box>
    <Stack spacing={0.5}>
      {line('Bands', listOrNotStated(station.bands))}
      {line('Modes', listOrNotStated(station.modes))}
      {line('Most power', wattsText(station.max_power_watts))}
      {line('Power sources', [listOrNotStated(sources), backup].filter(Boolean).join('; '))}
      {station.antenna && line('Antenna', station.antenna)}
      {station.notes && line('Notes', station.notes)}
      <Typography variant="caption" color="text.secondary">Reported, not tested</Typography>
    </Stack>
    {/* Shows for the member and roster staff over the record. */}
    {editable && <CardActions disableSpacing sx={{ px: 0, pb: 0, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
      <CardActionButton icon={<DeleteOutlineIcon />} label="Remove" color="error" onClick={onRemove} />
      <CardActionButton icon={<EditOutlinedIcon />} label="Edit" onClick={onEdit} />
    </CardActions>}
  </Paper>;
}

// ========== STATIONS SECTION ==========
// Home, vehicle, portable and deployable stations. Read and changed like skills: the member and
// roster staff over the record. Each station is a discrete change in its own dialog, apart from
// the page's Save.
export default function MemberStations({ teamId, member, onChanged }: {
  teamId: number; member: TeamMemberResponse; onChanged: () => void;
}) {
  const stations = member.stations ?? [];
  const editable = Boolean(member.write_groups?.includes('skills'));
  const [editing, setEditing] = useState<TeamStationResponse | null | 'new'>(null);
  const [removing, setRemoving] = useState<TeamStationResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const remove = async () => {
    if (!removing) return;
    setBusy(true); setError('');
    try {
      await teamApi.removeStation(teamId, member.id, removing.id, removing.version);
      setRemoving(null);
      onChanged();
    } catch (err) {
      setError(memberError(err, 'Could not remove the station.', true).message);
    } finally {
      setBusy(false);
    }
  };

  return <Stack spacing={2} component="section" aria-label="Stations">
    <Typography variant="body2" color="text.secondary">
      Ways to operate: at home, in a vehicle, or set up at another site. A list left empty shows as not stated.
    </Typography>
    {error && <TeamError message={error} onReload={() => { setError(''); onChanged(); }} />}
    {!stations.length && <Typography color="text.secondary">No stations stated.</Typography>}
    {STATION_KINDS.map((kind) => {
      const group = stations.filter((station) => station.kind === kind.id);
      if (!group.length) return null;
      return <Stack key={kind.id} spacing={1}>
        <Typography variant="subtitle1" component="h2">{kind.label}</Typography>
        {/* Cards sit two to a row from md up. */}
        <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: 'repeat(2, minmax(0, 1fr))' }, gap: 2 }}>
          {group.map((station) => <StationCard key={station.id} station={station} editable={editable}
            onEdit={() => setEditing(station)} onRemove={() => setRemoving(station)} />)}
        </Box>
      </Stack>;
    })}
    {/* Shows for the member and roster staff over the record. */}
    {editable && <Box><Button variant="outlined" startIcon={<AddIcon />} sx={{ minHeight: 44 }} onClick={() => setEditing('new')}>Add station</Button></Box>}
    {editing && <StationDialog teamId={teamId} memberId={member.id} station={editing === 'new' ? null : editing}
      onClose={() => setEditing(null)} onSaved={() => { setEditing(null); onChanged(); }} />}
    {removing && <Dialog open onClose={busy ? undefined : () => setRemoving(null)}>
      <DialogTitle>Remove {removing.name}?</DialogTitle>
      <DialogActions>
        <Button color="inherit" onClick={() => setRemoving(null)} disabled={busy} sx={{ minHeight: 44 }}>Cancel</Button>
        <Button color="error" variant="contained" onClick={remove} disabled={busy} sx={{ minHeight: 44 }}>Remove</Button>
      </DialogActions>
    </Dialog>}
  </Stack>;
}
