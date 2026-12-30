import { useEffect, useRef, useState, type FormEvent } from 'react';
import {
  Alert,
  Button,
  Checkbox,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  IconButton,
  MenuItem,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import RemoveCircleOutline from '@mui/icons-material/RemoveCircleOutlineOutlined';
import {
  teamApi,
  teamLibraryApi,
  type TeamAssetList,
  type TeamLibraryPerson,
  type TeamLibraryItem,
} from '../../../services/api';
import { antennaApi, purposes, type Antenna, type Sweep, type SweepInput } from '../../../services/teamSweeps';
import { results, type Result } from '../../../services/teamMaintenance';
import { sweepTask } from '../../../utils/teamSweeps';
import { getErrorMessage } from '../../../utils/apiErrors';
import { localDate } from '../../../utils/teams';

// ========== PRIVATE EVIDENCE ==========
export function Upload({ team, id, row, done }: { team: number; id: number; row: Sweep; done: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (!row.actions.upload) return null;
  return (
    <Stack spacing={1}>
      <Typography variant="body2">PDF, PNG, JPG, CSV, TXT, S1P or S2P</Typography>
      <Button component="label" variant="outlined" disabled={busy}>
        Attach file
        <input
          hidden
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.csv,.txt,.s1p,.s2p"
          onChange={async (e) => {
            const file = e.target.files?.[0];
            if (!file) return;
            e.target.value = '';
            setBusy(true);
            try {
              await antennaApi(team).upload(id, row.id, file);
              done();
            } catch (err) {
              setError(getErrorMessage(err, 'Could not attach the file.'));
              setBusy(false);
            }
          }}
        />
      </Button>
      {error && <Alert severity="error">{error}</Alert>}
    </Stack>
  );
}

type Props = {
  team: number;
  system: Antenna;
  register: TeamAssetList;
  original?: Sweep;
  close: () => void;
  saved: () => void;
};
const fields = {
  instrument: 'Instrument make and model',
  calibration: 'Calibration or reference',
  measurement_point: 'Measurement point',
  antenna_position_height: 'Antenna position and height',
  feed_line_arrangement: 'Feed line arrangement',
  tuner_state: 'Tuner or matching state',
  weather_surroundings: 'Weather and surroundings',
};

// ========== RECORD OR CORRECT ==========
export default function SweepForm({ team, system, register, original, close, saved }: Props) {
  const [people, setPeople] = useState<TeamLibraryPerson[]>(register.holder_choices ?? []);
  const [items, setItems] = useState<TeamLibraryItem[]>([]);
  const [operator, setOperator] = useState(original?.operator_id ?? 0);
  const [limit, setLimit] = useState(original?.limit_library_item_id ?? 0);
  const [past, setPast] = useState(original?.past_record ?? false);
  const [keys, setKeys] = useState((original?.readings ?? [null]).map((_, i) => i));
  const next = useRef(keys.length);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [created, setCreated] = useState<Sweep>();
  useEffect(() => {
    // Load choices once. Typed sources and operators also work without directory access.
    teamLibraryApi
      .list(team)
      .then((r) => setItems(r.data.items))
      .catch(() => setError('Could not load library items.'));
    if (!register.holder_choices)
      teamApi
        .get(team)
        .then(async (r) => {
          if (r.data.actions.see_directory) {
            const roster = await teamApi.roster(team);
            setPeople(
              roster.data.members.map((m) => ({
                membership_id: m.id,
                name: m.name ?? null,
                callsign: m.callsign ?? null,
              })),
            );
          }
        })
        .catch(() => setError('Could not load operators.'));
  }, [team, register]);
  const submit = async (e: FormEvent<HTMLElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget as HTMLFormElement);
    const value = (key: string) => String(form.get(key) ?? '').trim();
    const optional = (key: string) => (value(key) ? Number(value(key)) : null);
    const task = sweepTask(system, optional('task'), original);
    if (task === undefined) {
      setError('Choose a maintenance task.');
      return;
    }
    const data: SweepInput = {
      tested_on: value('tested_on'),
      operator_id: operator || null,
      operator_name: operator ? null : value('operator_name'),
      purpose: value('purpose') as SweepInput['purpose'],
      instrument: value('instrument'),
      calibration: value('calibration'),
      measurement_point: value('measurement_point'),
      start_mhz: Number(value('start_mhz')),
      end_mhz: Number(value('end_mhz')),
      sample_spacing_khz: optional('spacing'),
      antenna_position_height: value('antenna_position_height'),
      feed_line_arrangement: value('feed_line_arrangement'),
      tuner_state: value('tuner_state'),
      weather_surroundings: value('weather_surroundings'),
      readings: keys.map((k) => ({
        frequency_mhz: Number(value('frequency' + k)),
        swr: Number(value('swr' + k)),
        upper_limit: optional('limit' + k),
      })),
      limit_library_item_id: limit || null,
      limit_from: limit ? null : value('limit_from') || null,
      result: value('result') as Result,
      summary: value('summary'),
      past_record: past,
      source: past ? value('source') : null,
      task_id: task,
    };
    setBusy(true);
    const api = antennaApi(team);
    try {
      const { data: record } = await api.record(system.id, data, original?.id);
      // The new row carries its own upload permission. Never resubmit a saved sweep.
      try {
        const { data: row } = await api.read(system.id, record.id);
        if (row.actions.upload) {
          setCreated(row);
          return;
        }
      } catch {
        saved();
        return;
      }
      saved();
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save the sweep.'));
      setBusy(false);
    }
  };
  if (created)
    return (
      <Dialog open onClose={saved}>
        <DialogTitle>Sweep saved</DialogTitle>
        <DialogContent>
          <Upload team={team} id={system.id} row={created} done={saved} />
        </DialogContent>
        <DialogActions>
          <Button onClick={saved}>Done</Button>
        </DialogActions>
      </Dialog>
    );
  const tasks = system.tasks ?? [];
  return (
    <Dialog open fullWidth onClose={busy ? undefined : close} slotProps={{
      paper: { component: 'form', onSubmit: submit }
    }}>
      <DialogTitle>{original ? 'Correct sweep' : 'Record sweep'}</DialogTitle>
      <DialogContent dividers>
        <Stack spacing={2} sx={{
          mt: 1
        }}>
          <Typography>
            {system.name}
            {original ? ' · Version ' + original.version : ''}
          </Typography>
          <TextField
            required
            name="tested_on"
            type="date"
            label="Date tested"
            defaultValue={original?.tested_on ?? localDate()}
            slotProps={{
              inputLabel: { shrink: true }
            }}
          />
          <TextField select label="Operator" value={operator} onChange={(e) => setOperator(Number(e.target.value))}>
            <MenuItem value={0}>Enter a name</MenuItem>
            {operator !== 0 && !people.some((p) => p.membership_id === operator) && (
              <MenuItem value={operator}>{original?.operator_label}</MenuItem>
            )}
            {people.map((p) => (
              <MenuItem key={p.membership_id} value={p.membership_id}>
                {[p.callsign, p.name].filter(Boolean).join(' · ')}
              </MenuItem>
            ))}
          </TextField>
          {!operator && (
            <TextField required name="operator_name" label="Operator name" defaultValue={original?.operator_name} />
          )}
          <TextField select required name="purpose" label="Purpose" defaultValue={original?.purpose ?? ''}>
            {Object.entries(purposes).map(([k, v]) => (
              <MenuItem key={k} value={k}>
                {v}
              </MenuItem>
            ))}
          </TextField>
          {Object.entries(fields).map(([name, label]) => (
            <TextField
              key={name}
              required={name === 'instrument' || name === 'measurement_point'}
              name={name}
              label={label}
              defaultValue={original?.[name as keyof typeof fields]}
            />
          ))}
          <Stack direction="row" spacing={1}>
            {(['start_mhz', 'end_mhz'] as const).map((k) => (
              <TextField
                key={k}
                required
                name={k}
                type="number"
                label={k === 'start_mhz' ? 'Start (MHz)' : 'End (MHz)'}
                defaultValue={original?.[k]}
                slotProps={{
                  htmlInput: { step: 'any', min: 0 }
                }}
              />
            ))}
          </Stack>
          <TextField
            name="spacing"
            type="number"
            label="Sample spacing (kHz)"
            defaultValue={original?.sample_spacing_khz}
            slotProps={{
              htmlInput: { step: 'any', min: 0 }
            }}
          />
          {/* ---------- Readings have stable keys so deleting a row keeps its neighbors intact. ---------- */}
          <Typography variant="h6">Readings</Typography>
          <Stack direction="row" spacing={1} sx={{
            pr: "48px"
          }}>
            {['MHz', 'SWR', 'Upper limit'].map((label) => (
              <Typography variant="body2" key={label} sx={{
                flex: 1
              }}>
                {label}
              </Typography>
            ))}
          </Stack>
          {keys.map((k, i) => (
            <Stack key={k} direction="row" spacing={1}>
              {(['frequency', 'swr', 'limit'] as const).map((name, j) => {
                const row = original?.readings[k];
                return (
                  <TextField
                    key={name}
                    required={j < 2}
                    size="small"
                    type="number"
                    name={name + k}
                    defaultValue={row && [row.frequency_mhz, row.swr, row.upper_limit][j]}
                    slotProps={{
                      htmlInput: {
                        step: 'any',
                        min: j ? 1 : 0,
                        'aria-label': ['Frequency (MHz)', 'SWR', 'Upper limit'][j] + ' ' + (i + 1),
                      }
                    }}
                  />
                );
              })}
              <IconButton aria-label={'Remove reading ' + (i + 1)} onClick={() => setKeys(keys.filter((n) => n !== k))}>
                <RemoveCircleOutline />
              </IconButton>
            </Stack>
          ))}
          <Button onClick={() => setKeys([...keys, next.current++])}>Add row</Button>
          <TextField select label="Limit procedure" value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
            <MenuItem value={0}>No library item</MenuItem>
            {limit !== 0 && !items.some((item) => item.id === limit) && (
              <MenuItem value={limit}>{original?.limit_library_title}</MenuItem>
            )}
            {items.map((item) => (
              <MenuItem key={item.id} value={item.id}>
                {item.title}
              </MenuItem>
            ))}
          </TextField>
          {!limit && <TextField name="limit_from" label="Limit from" defaultValue={original?.limit_from} />}
          <TextField select required label="Result" name="result" defaultValue={original?.result ?? ''}>
            {Object.entries(results).map(([k, v]) => (
              <MenuItem value={k} key={k}>
                {v}
              </MenuItem>
            ))}
          </TextField>
          <TextField name="summary" multiline label="Summary" defaultValue={original?.summary} />
          <FormControlLabel
            control={<Checkbox checked={past} onChange={(e) => setPast(e.target.checked)} />}
            label="Entered from a past record"
          />
          {past && <TextField required name="source" label="Source" defaultValue={original?.source} />}
          {/* ---------- Only the server's eligible tasks can create maintenance work. ---------- */}
          {original?.task_id && <Typography>Corrects maintenance record #{original.record_id}</Typography>}
          {!original && tasks.length > 0 && (
            <TextField
              select
              required={!system.actions.record_without_task}
              name="task"
              label="Maintenance task"
              defaultValue={system.actions.record_without_task ? 0 : ''}
            >
              {system.actions.record_without_task && <MenuItem value={0}>No task</MenuItem>}
              {tasks.map((t) => (
                <MenuItem key={t.task_id} value={t.task_id} sx={{ whiteSpace: 'normal' }}>
                  {t.name} · {register.items.find((a) => a.id === t.asset_id)?.name}
                </MenuItem>
              ))}
            </TextField>
          )}
          <Typography variant="body2">Save the sweep first to attach a file.</Typography>
        </Stack>
      </DialogContent>
      {error && <Alert severity="error">{error}</Alert>}
      <DialogActions>
        <Button disabled={busy} onClick={close}>
          Cancel
        </Button>
        <Button type="submit" disabled={busy} sx={{ minHeight: 44 }} variant="contained">
          Save
        </Button>
      </DialogActions>
    </Dialog>
  );
}
