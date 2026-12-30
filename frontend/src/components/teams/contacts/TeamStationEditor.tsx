import type { ChangeEvent, ReactNode } from 'react';
import { Alert, Box, Button, Stack, TextField, Typography } from '@mui/material';
import type { TeamOwnStation, TeamStationDesk } from '../../../services/teamContacts';
import { emptyDesk, emptyStation, MAX_DESKS, MAX_STATIONS, stationProblem } from '../../../utils/teamContacts';
import { SensitiveTextField } from '../../shared/Sensitive';
import HamExtensionsEditor from './HamExtensionsEditor';

const target = { minHeight: 44, minWidth: 44 };
const replaced = <T,>(list: T[], index: number, change: Partial<T>) => list.map((one, i) => (i === index ? { ...one, ...change } : one));

function Group({ label, disabled, children }: { label: string; disabled?: boolean; children: ReactNode }) {
  return <Box component="fieldset" disabled={disabled} sx={{ m: 0, p: { xs: 1.5, sm: 2 }, minWidth: 0, border: 1, borderColor: 'divider', borderRadius: 1 }}>
    <Box component="legend" sx={{ px: 0.5, typography: 'body2' }}>{label}</Box>
    <Stack spacing={2}>{children}</Stack>
  </Box>;
}

const grid = {
  display: 'grid', gap: 2, gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(2, minmax(0, 1fr))' }, '& .MuiInputBase-root': { minHeight: 44 },
};

// ========== HOW TO REACH A STATION OR DESK ==========
type TextKey = 'name' | 'callsign' | 'use' | 'email' | 'phone' | 'winlink_address' | 'packet_address';
const DESK_FIELDS: [Exclude<TextKey, 'use' | 'email'>, string, number][] = [
  ['name', 'Desk name', 60], ['callsign', 'Desk callsign, if it has its own', 20], ['phone', 'Phone', 40], ['winlink_address', 'Winlink address', 100],
  ['packet_address', 'Packet BBS address', 100],
];
const STATION_FIELDS: [TextKey, string, number][] = [
  ['name', 'Station name', 60], ['callsign', 'Callsign', 20], ['use', 'Where or when it is used', 200], ['email', 'Email', 255], ['phone', 'Phone', 40],
  ['winlink_address', 'Winlink address', 100], ['packet_address', 'Packet BBS address', 100],
];
const HIDDEN: Partial<Record<TextKey, 'email' | 'phone'>> = { email: 'email', winlink_address: 'email', phone: 'phone' }; // in Public mode
const UPPER: TextKey[] = ['callsign', 'packet_address'];

function ReachFields<T extends TeamStationDesk>({ value, fields, onChange, disabled }: {
  value: T; fields: [TextKey & keyof T, string, number][]; onChange: (change: Partial<T>) => void; disabled?: boolean;
}) {
  return <Box sx={grid}>
    {fields.map(([key, label, maxLength]) => {
      const kind = HIDDEN[key];
      const props = {
        label, value: String(value[key]), disabled, fullWidth: true, slotProps: { htmlInput: { maxLength } },
        onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
          onChange({ [key]: UPPER.includes(key) ? event.target.value.toUpperCase() : event.target.value } as Partial<T>),
      };
      return kind ? <SensitiveTextField key={key} kind={kind} {...props} /> : <TextField key={key} {...props} />;
    })}
  </Box>;
}

// ========== EDIT THE TEAM'S OWN STATIONS ==========
// The parent owns the draft and saves it with the rest of its form.
export default function TeamStationEditor({ stations, onChange, disabled, callsign = '' }: {
  stations: TeamOwnStation[];
  onChange: (stations: TeamOwnStation[]) => void;
  disabled?: boolean;
  /** The team's callsign, filled in on a new station. */
  callsign?: string;
}) {
  const problem = stationProblem(stations);
  return <Stack spacing={2} sx={{ minWidth: 0 }}>
    {stations.map((station, index) => {
      const update = (change: Partial<TeamOwnStation>) => onChange(replaced(stations, index, change));
      const number = index + 1;
      return <Group key={index} label={`Station ${number}`} disabled={disabled}>
        <ReachFields value={station} fields={STATION_FIELDS} onChange={update} disabled={disabled} />
        <Typography variant="body2" component="h3">Ham radio phone extensions</Typography>
        <HamExtensionsEditor extensions={station.extensions} owner={`Station ${number} `} showProblem={false} disabled={disabled}
          onChange={(extensions) => update({ extensions })} />
        {/* ---------- Its desks ---------- */}
        {station.desks.map((desk, d) => {
          const updateDesk = (change: Partial<TeamStationDesk>) => update({ desks: replaced(station.desks, d, change) });
          return <Group key={d} label={`Desk ${d + 1}`} disabled={disabled}>
            <ReachFields value={desk} fields={DESK_FIELDS} onChange={updateDesk} disabled={disabled} />
            <HamExtensionsEditor extensions={desk.extensions} owner={`Station ${number} desk ${d + 1} `} showProblem={false} disabled={disabled}
              onChange={(extensions) => updateDesk({ extensions })} />
            <Button sx={{ ...target, alignSelf: 'flex-start' }} color="error" disabled={disabled} aria-label={`Remove desk ${d + 1} from station ${number}`}
              onClick={() => update({ desks: station.desks.filter((_, i) => i !== d) })}>Remove desk</Button>
          </Group>;
        })}
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
          <Button variant="outlined" sx={target} disabled={disabled || station.desks.length >= MAX_DESKS} aria-label={`Add a desk to station ${number}`}
            onClick={() => update({ desks: [...station.desks, emptyDesk()] })}>Add a desk</Button>
          <Button sx={target} color="error" disabled={disabled} aria-label={`Remove station ${number}`}
            onClick={() => onChange(stations.filter((_, i) => i !== index))}>Remove station</Button>
        </Box>
      </Group>;
    })}
    {problem && <Alert severity="warning">{problem}</Alert>}
    <Button variant="outlined" sx={{ ...target, alignSelf: 'flex-start' }} disabled={disabled || stations.length >= MAX_STATIONS}
      onClick={() => onChange([...stations, { ...emptyStation(), callsign }])}>Add a station</Button>
  </Stack>;
}
