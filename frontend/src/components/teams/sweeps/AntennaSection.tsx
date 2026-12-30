import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert,
  Button,
  Checkbox,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  ListItemText,
  MenuItem,
  Pagination,
  Paper,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import type { TeamAsset, TeamAssetList } from '../../../services/api';
import { antennaApi, type Antenna, type Directory } from '../../../services/teamSweeps';
import { results, type Result } from '../../../services/teamMaintenance';
import { getErrorMessage } from '../../../utils/apiErrors';
import { libraryDate } from '../../../utils/teamLibrary';
import AdminFilterBar from '../../admin/AdminFilterBar';
import TitleLink from '../../shared/TitleLink';
import { stripedRows } from '../manage/ManagementControls';
import SweepForm from './SweepForm';

export function ResultChip({ value }: { value: Result }) {
  return (
    <Chip
      size="small"
      color={value === 'pass' ? 'success' : value === 'fail' ? 'error' : 'default'}
      label={results[value]}
    />
  );
}

export function Needed({ system }: { system: Antenna }) {
  if (!system.sweep_needed) return null;
  return (
    <Typography variant="body2" sx={{
      color: "warning.main"
    }}>
      {system.reasons?.length ? 'Sweep needed: ' + system.reasons.join(' · ') : 'Sweep needed'}
    </Typography>
  );
}

type Props = { team: number; register: TeamAssetList; asset?: TeamAsset };

// ========== SETUP EDITOR ==========
export function SetupDialog({
  team,
  register,
  asset,
  system,
  close,
  saved,
}: Props & { system?: Antenna; close: () => void; saved: (id: number) => void }) {
  const [kit, setKit] = useState(system?.kit_id ?? (asset?.category === 'kit' ? asset.id : asset?.parent?.id));
  const [components, setComponents] = useState(
    system?.components?.map((c) => c.id) ?? (asset && asset.category !== 'kit' ? [asset.id] : []),
  );
  const [location, setLocation] = useState(system?.location_id ?? 0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const items = register.items.filter((a) => a.id !== kit);
  const submit = async (e: FormEvent<HTMLElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget as HTMLFormElement);
    const field = (name: string) => String(form.get(name) ?? '').trim();
    const data = {
      name: field('name'),
      installation: field('installation'),
      notes: field('notes'),
      component_ids: components,
      kit_id: kit || null,
      location_id: location || null,
      place: field('place') || null,
    };
    setBusy(true);
    try {
      const api = antennaApi(team);
      const response = system ? await api.edit(system, data) : await api.create(data);
      saved(response.data.id);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save the antenna system.'));
      setBusy(false);
    }
  };
  return (
    <Dialog open fullWidth onClose={busy ? undefined : close} slotProps={{
      paper: { component: 'form', onSubmit: submit }
    }}>
      <DialogTitle>{system ? 'Edit antenna system' : 'Add antenna system'}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{
          mt: 1
        }}>
          {error && <Alert severity="error">{error}</Alert>}
          <TextField required label="System name" name="name" defaultValue={system?.name} />
          <TextField
            select
            label="Kit"
            value={kit || 0}
            onChange={(e) => {
              const id = Number(e.target.value);
              setKit(id);
              setComponents(components.filter((c) => c !== id));
            }}
          >
            <MenuItem value={0}>No kit</MenuItem>
            {register.kits?.map((k) => (
              <MenuItem key={k.id} value={k.id}>
                {k.name}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            select
            required
            label="Components"
            value={components}
            slotProps={{
              select: {
                multiple: true,
                renderValue: () =>
                  items
                    .filter((a) => components.includes(a.id))
                    .map((a) => a.name)
                    .join(', '),
                onChange: (e) => setComponents(e.target.value as number[]),
              }
            }}
          >
            {items.map((a) => (
              <MenuItem key={a.id} value={a.id}>
                <Checkbox size="small" checked={components.includes(a.id)} />
                <ListItemText primary={a.name} secondary={a.asset_tag} />
              </MenuItem>
            ))}
          </TextField>
          <TextField
            select
            label="Team location"
            value={location}
            onChange={(e) => setLocation(Number(e.target.value))}
          >
            <MenuItem value={0}>Other or unspecified</MenuItem>
            {register.location_choices?.map((l) => (
              <MenuItem key={l.id} value={l.id}>
                {l.name}
              </MenuItem>
            ))}
          </TextField>
          {!location && <TextField label="Place" name="place" defaultValue={system?.place} />}
          <TextField
            label="Installation"
            name="installation"
            multiline
            minRows={2}
            helperText="Mounting, height and feed line route"
            defaultValue={system?.installation}
          />
          <TextField label="Notes" multiline name="notes" defaultValue={system?.notes} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button disabled={busy} onClick={close}>
          Cancel
        </Button>
        <Button type="submit" sx={{ minHeight: 44 }} variant="contained" disabled={busy || !components.length}>
          Save
        </Button>
      </DialogActions>
    </Dialog>
  );
}

// ========== SYSTEM DIRECTORY ==========
export default function AntennaSection({ team, register, asset }: Props) {
  const navigate = useNavigate();
  const [list, setList] = useState<Directory>();
  const [error, setError] = useState('');
  const [adding, setAdding] = useState(false);
  const [record, setRecord] = useState<Antenna>();
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const kit = asset?.category === 'kit' ? asset.id : undefined;
  useEffect(() => {
    let active = true;
    antennaApi(team)
      .list(kit)
      .then((r) => {
        if (active) setList(r.data);
      })
      .catch((err) => {
        if (active) setError(getErrorMessage(err, 'Could not load antenna systems.'));
      });
    return () => {
      active = false;
    };
  }, [team, kit, register]);
  if (error) return <Alert severity="error">{error}</Alert>;
  if (!list) return null;
  // A summary hides component ids. Keep these discoverable in the team directory.
  const rows = list.items.filter((s) => !asset || kit || s.components?.some((c) => c.id === asset.id));
  if (!rows.length && !list.actions.create) return null;
  const filtered = rows.filter((s) =>
    [s.name, ...(s.components ?? []).map((c) => c.name)].join(' ').toLowerCase().includes(query.toLowerCase()),
  );
  const path = (id: number) => `/teams/${team}/equipment/antenna-systems/${id}`;
  return (
    <Paper component="section" sx={{ p: { xs: 2, sm: 3 }, overflowWrap: 'anywhere' }}>
      <Stack
        direction="row"
        sx={{
          alignItems: "center",
          flexWrap: "wrap",
          gap: 1,
          mb: 1
        }}>
        <Typography variant="h6" sx={{ flex: 1 }}>
          Antenna systems
        </Typography>
        {/* The directory grants creation independently of the visible rows. */}
        {list.actions.create && (
          <Button sx={{ minHeight: 44 }} onClick={() => setAdding(true)}>
            Add antenna system
          </Button>
        )}
      </Stack>
      {rows.length > 0 && (
        <AdminFilterBar
          value={query}
          onChange={(v) => {
            setQuery(v);
            setPage(1);
          }}
          placeholder="Search antenna systems…"
        />
      )}
      {!filtered.length && (
        <Typography sx={{
          color: "text.secondary"
        }}>
          {query ? 'No matching antenna systems.' : 'No antenna systems yet.'}
        </Typography>
      )}
      <Stack component="ul" sx={stripedRows}>
        {filtered.slice((page - 1) * 10, page * 10).map((s) => (
          <Stack component="li" key={s.id} spacing={0.5}>
            <Stack
              direction="row"
              sx={{
                flexWrap: "wrap",
                gap: 1,
                alignItems: "center"
              }}>
              <Typography sx={{
                mr: "auto"
              }}>
                <TitleLink to={s.actions.read_setup || s.actions.list_sweeps ? path(s.id) : undefined}>{s.name}</TitleLink>
              </Typography>
              {s.latest_result && (
                <>
                  <Typography variant="body2">{libraryDate(s.latest_sweep_date)}</Typography>
                  <ResultChip value={s.latest_result} />
                </>
              )}
              {s.actions.record_sweep && (
                <Button sx={{ minHeight: 44 }} onClick={() => setRecord(s)}>
                  Record sweep
                </Button>
              )}
            </Stack>
            {s.actions.read_setup && (
              <Typography variant="body2">
                {s.components?.map((c, i) => (
                  <span key={c.id}>{i ? ' · ' : ''}<TitleLink to={`/teams/${team}/equipment/${c.id}`}>{c.name}</TitleLink></span>
                ))}
              </Typography>
            )}
            <Needed system={s} />
          </Stack>
        ))}
      </Stack>
      {filtered.length > 10 && (
        <Pagination count={Math.ceil(filtered.length / 10)} page={page} onChange={(_, n) => setPage(n)} size="small" />
      )}
      {adding && (
        <SetupDialog
          team={team}
          register={register}
          asset={asset}
          close={() => setAdding(false)}
          saved={(id) => navigate(path(id))}
        />
      )}
      {record && (
        <SweepForm
          team={team}
          system={record}
          register={register}
          close={() => setRecord(undefined)}
          saved={() => navigate(path(record.id))}
        />
      )}
    </Paper>
  );
}
