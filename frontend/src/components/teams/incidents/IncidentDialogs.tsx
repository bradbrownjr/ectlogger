import { useEffect, useState, type ReactNode } from 'react';
import { Box, Button, Checkbox, CircularProgress, FormControlLabel, IconButton, MenuItem, Stack, TextField, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import DeleteIcon from '@mui/icons-material/Delete';
import MemberDialog from '../MemberDialog';
import GroupsField from '../GroupsField';
import { useManagementMutation } from '../manage/managementRequests';
import { incidentApi, type Incident, type IncidentFields, type IncidentKind, type IncidentOptions, type IncidentRecord } from '../../../services/teamIncidents';
import { getErrorMessage } from '../../../utils/apiErrors';
import { wallTime, zoneNote } from '../../../utils/callouts';
import { INCIDENT_KINDS, MEMBER_GROUPS, minutesText, REMIND_MINUTES, runOfNets } from '../../../utils/incidents';
import { instant, teamTime } from '../../../utils/tagBoard';

interface DialogProps {
  teamId: number;
  incident: Incident;
  onClose: () => void;
  onSaved: (incident: Incident) => void;
  onReload: () => void;
}
const HOUR = 3600_000;

function useOptions(teamId: number, incidentId: number) {
  const [options, setOptions] = useState<IncidentOptions>();
  const [failed, setFailed] = useState('');
  useEffect(() => {
    let active = true;
    incidentApi(teamId).options(incidentId).then(({ data }) => { if (active) setOptions(data); })
      .catch((err) => { if (active) setFailed(getErrorMessage(err, 'Could not load the choices.')); });
    return () => { active = false; };
  }, [teamId, incidentId]);
  return { options, failed };
}
const note = (text: ReactNode) => <Typography variant="body2" sx={{ color: 'text.secondary' }}>{text}</Typography>;

// ========== OPEN OR CHANGE ==========
export function IncidentDialog({ teamId, incident, onClose, onSaved, onReload }: Omit<DialogProps, 'incident' | 'onReload'> & { incident?: Incident; onReload?: () => void }) {
  const [draft, setDraft] = useState<IncidentFields>({
    name: incident?.name ?? '', kind: incident?.kind ?? 'real', agency: incident?.agency ?? '', agency_reference: incident?.agency_reference ?? '',
  });
  const { busy, error, run } = useManagementMutation();
  const text = (name: 'name' | 'agency' | 'agency_reference', max: number) => ({
    value: draft[name] ?? '', fullWidth: true, onChange: (e: { target: { value: string } }) => setDraft((now) => ({ ...now, [name]: e.target.value })),
    slotProps: { htmlInput: { maxLength: max } },
  });
  return <MemberDialog title={incident ? 'Change the incident' : 'Open an incident'} action={incident ? 'Save' : 'Open'} maxWidth="sm" busy={Boolean(busy)} error={error}
    disabled={!draft.name.trim()} onClose={onClose} onReload={onReload}
    onSubmit={() => void run('save', 'Could not save the incident.', async () => {
      const api = incidentApi(teamId);
      onSaved((incident ? await api.update(incident.id, { ...draft, version: incident.version, closed: Boolean(incident.closed_at) }) : await api.open(draft)).data);
      onClose();
    })}>
    <TextField label="Name" required autoFocus placeholder="December wind storm" {...text('name', 200)} />
    <TextField select label="Kind" value={draft.kind} fullWidth onChange={(e) => setDraft((now) => ({ ...now, kind: e.target.value as IncidentKind }))}>
      {Object.entries(INCIDENT_KINDS).map(([kind, label]) => <MenuItem key={kind} value={kind}>{label}</MenuItem>)}
    </TextField>
    <TextField label="Agency in charge" {...text('agency', 200)} />
    <TextField label="Agency's incident number" {...text('agency_reference', 100)} />
  </MemberDialog>;
}

// ========== OPERATIONAL PERIODS ==========
export function PeriodsDialog({ teamId, incident, onClose, onSaved, onReload }: DialogProps) {
  const zone = incident.timezone;
  const [rows, setRows] = useState(incident.periods.map((period) => ({ key: period.id, id: period.id as number | null, from: wallTime(period.starts_at, zone), until: wallTime(period.ends_at, zone) })));
  const { busy, error, run } = useManagementMutation();
  // A new period starts where the last one ends, and is as long; the first is 12 hours.
  const add = () => setRows((now) => {
    const last = now[now.length - 1];
    let [start, length] = [Math.floor(Date.now() / HOUR) * HOUR, 12 * HOUR];
    try {
      if (last) [start, length] = [Date.parse(instant(last.until, zone)!), Date.parse(instant(last.until, zone)!) - Date.parse(instant(last.from, zone)!)];
    } catch { /* Times not filled in yet. */ }
    if (!(length > 0)) length = 12 * HOUR;
    if (!Number.isFinite(start)) start = Date.now();
    return [...now, { key: Math.max(0, ...now.map((row) => row.key)) + 1, id: null, from: wallTime(new Date(start).toISOString(), zone), until: wallTime(new Date(start + length).toISOString(), zone) }];
  });
  const change = (key: number, part: { from?: string; until?: string }) => setRows((now) => now.map((row) => row.key === key ? { ...row, ...part } : row));
  return <MemberDialog title="Operational periods" action="Save" maxWidth="sm" busy={Boolean(busy)} error={error} disabled={rows.some((row) => !row.from || !row.until)} onClose={onClose} onReload={onReload}
    onSubmit={() => void run('save', 'Could not save the periods.', async () => {
      onSaved((await incidentApi(teamId).periods(incident.id, incident.version, rows.map((row) => ({ id: row.id, starts_at: instant(row.from, zone)!, ends_at: instant(row.until, zone)! })))).data);
      onClose();
    })}>
    {note(`Each net goes in the period it starts in, and each period has its own status board. ${zoneNote(zone)}`)}
    {rows.map((row, index) => <Box key={row.key} sx={{ display: 'grid', gap: 1, alignItems: 'center', gridTemplateColumns: { xs: 'minmax(0, 1fr) auto', sm: 'minmax(0, 1fr) minmax(0, 1fr) auto' } }}>
      <TextField type="datetime-local" label={`Period ${index + 1} starts`} value={row.from} onChange={(e) => change(row.key, { from: e.target.value })} slotProps={{ inputLabel: { shrink: true } }} />
      <TextField type="datetime-local" label="Ends" value={row.until} onChange={(e) => change(row.key, { until: e.target.value })} slotProps={{ inputLabel: { shrink: true } }} sx={{ gridColumn: { xs: 1, sm: 'auto' } }} />
      <Tooltip title={`Remove period ${index + 1}`}><IconButton color="error" aria-label={`Remove period ${index + 1}`} sx={{ minWidth: 44, minHeight: 44, gridRow: { xs: 'span 1', sm: 'auto' } }} onClick={() => setRows((now) => now.filter((item) => item.key !== row.key))}><DeleteIcon /></IconButton></Tooltip>
    </Box>)}
    <Button startIcon={<AddIcon />} sx={{ alignSelf: 'flex-start', minHeight: 44 }} disabled={rows.length >= 60} onClick={add}>Add a period</Button>
  </MemberDialog>;
}

// ========== A DAY'S NETS ==========
export function CreateNetsDialog({ teamId, incident, onClose, onSaved, onReload }: DialogProps) {
  const zone = incident.timezone;
  const { options, failed } = useOptions(teamId, incident.id);
  const [schedule, setSchedule] = useState('');
  const [first, setFirst] = useState(() => wallTime(new Date((Math.floor(Date.now() / HOUR) + 1) * HOUR).toISOString(), zone));
  const [every, setEvery] = useState(2);
  const [count, setCount] = useState(6);
  const { busy, error, run } = useManagementMutation();
  let starts: string[] = [];
  try { starts = first ? runOfNets(instant(first, zone)!, every, count) : []; } catch { /* A time the clock change skips. */ }
  const chosen = schedule || (options?.schedules.length === 1 ? String(options.schedules[0].id) : '');
  return <MemberDialog title="Make nets" action={starts.length === 1 ? 'Make 1 net' : `Make ${starts.length} nets`} maxWidth="sm" busy={Boolean(busy)} error={error || failed}
    disabled={!chosen || !starts.length} onClose={onClose} onReload={onReload}
    onSubmit={() => void run('make', 'Could not make the nets.', async () => { onSaved((await incidentApi(teamId).createNets(incident.id, Number(chosen), starts)).data); onClose(); })}>
    {!options && !failed && <CircularProgress aria-label="Loading the schedules" />}
    {options && !options.schedules.length && <Typography>This needs a schedule linked to the team that you manage or are on the staff of. An Ad-Hoc schedule works well for emergency nets.</Typography>}
    {options && options.schedules.length > 0 && <>
      <TextField select label="Schedule" value={chosen} fullWidth onChange={(e) => setSchedule(e.target.value)} helperText="The nets get its name, frequencies and settings">
        {options.schedules.map((item) => <MenuItem key={item.id} value={String(item.id)}>{item.name}</MenuItem>)}
      </TextField>
      <TextField type="datetime-local" label="First net" value={first} fullWidth onChange={(e) => setFirst(e.target.value)} helperText={zoneNote(zone)} slotProps={{ inputLabel: { shrink: true } }} />
      <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' }}>
        <TextField select label="One every" value={every} onChange={(e) => setEvery(Number(e.target.value))}>
          {[1, 2, 3, 4, 6, 8, 12, 24].map((hours) => <MenuItem key={hours} value={hours}>{hours === 1 ? 'hour' : `${hours} hours`}</MenuItem>)}
        </TextField>
        <TextField select label="How many" value={count} onChange={(e) => setCount(Number(e.target.value))}>
          {Array.from({ length: 24 }, (_, index) => <MenuItem key={index} value={index + 1}>{index + 1}</MenuItem>)}
        </TextField>
      </Box>
      {starts.length > 0 && <Typography variant="body2">{/* The date shows where the day changes. */}{starts.map((at, index) => teamTime(at, zone, index ? new Date(starts[index - 1]) : new Date(0))).join(' · ')}</Typography>}
      {note('Each net waits to be started, and whoever runs it takes net control then.')}
    </>}
  </MemberDialog>;
}

// ========== ATTACH WHAT ALREADY EXISTS ==========
const RECORD_KINDS: Record<IncidentRecord['kind'], string> = { net: 'Net', activity: 'Activity', deployment: 'Deployment' };
export function AttachDialog({ teamId, incident, onClose, onSaved, onReload }: DialogProps) {
  const { options, failed } = useOptions(teamId, incident.id);
  const [picked, setPicked] = useState<string[]>([]);
  const { busy, error, run } = useManagementMutation();
  const key = (record: IncidentRecord) => `${record.kind}-${record.id}`;
  return <MemberDialog title="Attach to the incident" action="Attach" maxWidth="sm" busy={Boolean(busy)} error={error || failed} disabled={!picked.length} onClose={onClose} onReload={onReload}
    onSubmit={() => void run('attach', 'Could not attach them.', async () => {
      for (const record of options!.records.filter((item) => picked.includes(key(item)))) {
        onSaved((await incidentApi(teamId).link(incident.id, record, true)).data);
        setPicked((now) => now.filter((item) => item !== key(record)));
      }
      onClose();
    })}>
    {note(incident.team.id === teamId ? 'The records themselves do not change.'
      : `${incident.team.name} sees a net you attach. It doesn't see your activities or deployments.`)}
    {!options && !failed && <CircularProgress aria-label="Loading the team's records" />}
    {options && !options.records.length && <Typography>Nothing to attach. Everything your team has is already on an incident.</Typography>}
    <Stack>{options?.records.map((record) => <FormControlLabel key={key(record)} sx={{ minHeight: 44, mr: 0 }}
      control={<Checkbox checked={picked.includes(key(record))} onChange={(_, on) => setPicked((now) => on ? [...now, key(record)] : now.filter((item) => item !== key(record)))} />}
      label={<>{record.name}<Typography variant="body2" sx={{ color: 'text.secondary' }}>{[RECORD_KINDS[record.kind], record.starts_at && teamTime(record.starts_at, incident.timezone), record.closed && 'closed'].filter(Boolean).join(', ')}</Typography></>} />)}</Stack>
  </MemberDialog>;
}

// ========== WHOM THE TEAM REMINDS ==========
export function RemindersDialog({ teamId, incident, onClose, onSaved, onReload }: DialogProps) {
  const saved = incident.reminders!;
  const { options, failed } = useOptions(teamId, incident.id);
  const [minutes, setMinutes] = useState(saved.minutes ?? 15);
  const [who, setWho] = useState({ groups: saved.groups, unitIds: saved.unit_ids });
  const on = who.groups.length > 0 || who.unitIds.length > 0;
  const { busy, error, run } = useManagementMutation();
  return <MemberDialog title="Net reminders" action="Save" maxWidth="sm" busy={Boolean(busy)} error={error || failed} disabled={!options} onClose={onClose} onReload={onReload}
    onSubmit={() => void run('save', 'Could not save the reminders.', async () => {
      onSaved((await incidentApi(teamId).reminders(incident.id, { version: saved.version, minutes: on ? minutes : null, groups: who.groups, unit_ids: who.unitIds })).data);
      onClose();
    })}>
    {note('An email and a notice in the app before every net on this incident, including nets added later. Each person can change or stop their own.')}
    {options ? <GroupsField label="Who to remind" wholeTeam groups={who.groups} unitIds={who.unitIds} units={options.units} countyLeaders={options.county_leaders} onChange={setWho} /> : !failed && <CircularProgress aria-label="Loading the units" />}
    <TextField select label="When" value={minutes} disabled={!on} fullWidth onChange={(e) => setMinutes(Number(e.target.value))}>
      {REMIND_MINUTES.map((value) => <MenuItem key={value} value={value}>{minutesText(value)}</MenuItem>)}
    </TextField>
    {!on && note('With nobody chosen, your team sends no reminders.')}
  </MemberDialog>;
}

export function remindersLine(incident: Incident, unitsCount = incident.reminders?.unit_ids.length ?? 0) {
  const saved = incident.reminders;
  if (!saved?.minutes) return 'Your team sends no reminders for this incident.';
  const who = [...saved.groups.map((group) => MEMBER_GROUPS[group]), unitsCount > 0 && (unitsCount === 1 ? '1 unit' : `${unitsCount} units`)].filter(Boolean).join(', ');
  return `${who}: ${minutesText(saved.minutes)} each net. Reaches ${saved.people === 1 ? '1 person' : `${saved.people ?? 0} people`} by email.`;
}
