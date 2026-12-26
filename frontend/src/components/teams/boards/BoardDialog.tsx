import { useEffect, useState } from 'react';
import axios from 'axios';
import {
  Alert, Autocomplete, Checkbox, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, MenuItem, Radio, RadioGroup, Stack, TextField, Typography,
} from '@mui/material';
import MemberDialog from '../MemberDialog';
import { ManagementButton as Button } from '../manage/ManagementControls';
import { teamApi, type TeamIdentity } from '../../../services/api';
import { tagBoards, type AfterVoid, type Board, type Channel, type Fields, type Opening, type Header, type Person, type Visit } from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';
import { onRosterIn } from '../../../utils/activities';
import { afterVoidText, instant, isOpen, personLabel, zoneName } from '../../../utils/tagBoard';
import { useTagMove } from './useTagMove';

export const channels = { self: 'Self', radio: 'Radio', phone: 'Phone', in_person: 'In person', paper: 'Paper' };
const titles = {
  open: 'Start an activity', guest: 'Add guest', handover: 'Hand over', close: 'Close activity',
  in: 'Tag in', en_route: 'En route', moved: 'Move', out: 'Tag out', edit: 'Edit', void: 'Void', heard: 'Heard from',
  attendee_out: 'Tag out', everyone_out: 'Tag everyone out', claim: 'I was there',
};
export interface Command {
  kind: keyof typeof titles;
  self?: boolean;
  row?: Visit;
  /** Already chosen in the picker. */
  person?: Person;
}
interface Props {
  team: number;
  board?: Header | Board;
  locations?: TeamIdentity[];
  /** The team's check interval, for a new board. */
  checkMinutes?: number;
  command: Command;
  /** With open: what starts it, and the choice of kind above the fields. */
  start?: (data: Opening) => Promise<void>;
  children?: React.ReactNode;
  /** With open: already typed in Add a past activity. */
  name?: string;
  dismiss: () => void;
  done?: (result: Header | Visit | Person) => void;
  /** With guest: they turned out to be this member, so tag the member in. */
  tagIn?: (person: Person) => void;
  reload?: () => void;
}

export default function BoardDialog({ team, board, locations, checkMinutes, command, start, children, name = '', dismiss, done, tagIn, reload }: Props) {
  const { kind, self, row } = command;
  const detail = board && 'tags' in board ? board : undefined;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [choices, setChoices] = useState<TeamIdentity[]>([]);
  const [member, setMember] = useState<Person | null>(command.person ?? null);
  const [checked, setChecked] = useState<number[]>([]);
  const [afterVoid, setAfterVoid] = useState<AfterVoid>();
  const [creditChoice, setCreditChoice] = useState<boolean>();
  const credit = afterVoid?.training_credit;
  const [known, setKnown] = useState<Person[]>();
  const move = useTagMove();
  const [values, setValues] = useState<Record<string, string>>({
    channel: self ? 'self' : board?.is_meeting ? 'in_person' : 'radio', task: row?.task_label ?? '', travel: row?.travel_minutes?.toString() ?? '',
    expected: row?.expected_out_at?.slice(0, 16) ?? '', arrival: row?.expected_in_at?.slice(0, 16) ?? '', place: row?.place_text ?? '',
    // Someone new to a meeting is at its place unless changed here.
    site: row?.mobile ? 'mobile' : row?.location_id?.toString() ?? (board?.is_meeting && !row ? 'board' : 'text'),
    in_at: (kind === 'claim' && board?.is_meeting ? board.opened_at : row?.in_at)?.slice(0, 16) ?? '',
    out_at: (kind === 'claim' && board?.is_meeting ? board.closed_at : row?.out_at)?.slice(0, 16) ?? '',
    en_route_at: row?.en_route_at?.slice(0, 16) ?? '', check: checkMinutes?.toString() ?? '', name,
  });
  const api = tagBoards(team);
  const id = board?.id ?? 0;
  const zone = board?.timezone ?? 'UTC';
  const transition = kind === 'in' || kind === 'out' || kind === 'en_route' || kind === 'moved';
  const picker = kind === 'handover' || (transition && !row && !self);
  const options = (kind === 'handover' ? detail?.keeper_choices : detail?.tag_choices) ?? [];
  const pending = detail?.tags.filter(isOpen) ?? [];
  const needsUnit = !!detail?.guest_unit_ids.length;
  useEffect(() => {
    // Load a single list for the optional linked net or the unit names.
    if (kind !== 'open' && !(kind === 'guest' && needsUnit)) return;
    const request = kind === 'open' ? teamApi.linked(team).then(res => res.data.nets) : teamApi.units(team).then(res => res.data);
    request.then(setChoices).catch(err => setError(getErrorMessage(err, 'Could not load choices.')));
  }, [team, kind, needsUnit]);

  // Striking a visit that began as a move puts the person back.
  const struck = kind === 'void' && !row?.pending ? row?.id : undefined;
  useEffect(() => {
    if (!struck) return;
    // Without the answer the dialog still works, and the result says what happened.
    tagBoards(team).afterVoid(id, struck).then(res => setAfterVoid(res.data)).catch(() => undefined);
  }, [team, id, struck]);

  const field = (key: string) => ({
    value: values[key] ?? '',
    onChange: (event: React.ChangeEvent<HTMLInputElement>) => setValues({ ...values, [key]: event.target.value }),
  });
  const time = (key: string, label: string) => <TextField {...field(key)} label={label} type="datetime-local"
    required={key.endsWith('_at')} slotProps={{
    inputLabel: { shrink: true }
  }} />;
  const channel = values.channel as Channel;
  const title = kind === 'void' && row?.pending ? 'Decline' : titles[kind];
  const inside = detail?.tags.filter(person => !person.voided_at && person.state === 'in').length ?? 0;
  const selected = member?.membership_id;
  // Hearing from someone doesn't depend on the visit's other details.
  const stale = row && kind !== 'heard' && detail?.tags.find(item => item.id === row.id)?.version !== row.version;
  const disabled = stale || (picker && !options.some(person => person.membership_id === selected)) ||
    (kind === 'close' && pending.some(person => !checked.includes(person.id))) ||
    (kind === 'void' && credit?.may_remove && creditChoice === undefined);

  // ========== BOARD AND VISIT WRITES ==========
  const submit = async (notOnRoster = false) => {
    setBusy(true);
    setError('');
    const text = (key: string) => values[key]?.trim() || null;
    try {
      if (kind === 'open') {
        await start?.({ name: values.name, check_minutes: values.check === '' ? undefined : Number(values.check), net_id: Number(values.net) || null, incident_label: text('reference'),
          authorized_by_name: text('authority'), authorized_by_role: text('role'), authorized_by_agency: text('agency') });
      } else if (kind === 'guest') {
        done?.((await api.guest(id, { name: values.name, agency: text('agency'), title: text('title'),
          phone: text('phone'), email: text('email'), unit_id: Number(values.unit) || null, not_on_roster: notOnRoster })).data);
      } else if (kind === 'handover') {
        done?.((await api.handover(id, { membership_id: selected!, briefing: values.note, effective_at: instant(values.at, zone) })).data);
      } else if (kind === 'close') {
        done?.((await api.close(id, pending.map(person => person.membership_id))).data);
      } else if (kind === 'heard') {
        done?.((await api.heard(id, row!.id, { channel, at: instant(values.at, zone), note: text('note') })).data);
      } else if (kind === 'attendee_out') {
        done?.((await api.attendeeOut(id, row!.id, row!.version)).data);
      } else if (kind === 'everyone_out') {
        done?.((await api.everyoneOut(id, instant(values.at, zone))).data);
      } else if (kind === 'claim') {
        done?.((await api.claim(id, { in_at: instant(values.in_at, zone)!, out_at: instant(values.out_at, zone)!,
          travel_minutes: text('travel') ? Number(values.travel) : null, note: text('note') })).data);
      } else if (kind === 'void') {
        done?.((await api.void(id, row!.id, { version: row!.version, reason: values.note, channel, remove_training_credit: creditChoice })).data);
      } else {
        const fields: Fields = { channel, note: text('note') };
        // Preserve seconds on existing times and leave an archived place alone unless changed.
        if (values.travel !== (row?.travel_minutes?.toString() ?? '')) fields.travel_minutes = text('travel') ? Number(values.travel) : null;
        if (kind !== 'out') {
          if (values.task !== (row?.task_label ?? '')) fields.task_label = text('task');
          if (values.expected !== (row?.expected_out_at?.slice(0, 16) ?? '')) fields.expected_out_at = instant(values.expected, zone);
          // Only the En route and Edit forms show it, so no other change sends it.
          if (values.arrival !== (row?.expected_in_at?.slice(0, 16) ?? '')) fields.expected_in_at = instant(values.arrival, zone);
          if (values.site !== 'board' && (!row || kind === 'moved' || values.site !== (row.mobile ? 'mobile' : row.location_id?.toString() ?? 'text')
            || values.place !== (row.place_text ?? ''))) {
            fields.place = values.site === 'mobile' ? { mobile: true } : values.site === 'text'
              ? { place_text: values.place } : { location_id: Number(values.site) };
          }
        }
        if (kind === 'edit') {
          const changes = { ...fields, version: row!.version } as Fields & { version: number; in_at?: string; out_at?: string; en_route_at?: string };
          for (const key of ['en_route_at', 'in_at', 'out_at'] as const) {
            if (row![key] && values[key] !== row![key]?.slice(0, 16)) changes[key] = instant(values[key], zone)!;
          }
          done?.((await api.edit(id, row!.id, changes)).data);
        } else {
          const at = instant(values.at, zone);
          const send = async (moving_from?: string, now = false) => {
            done?.((await api.change(id, { ...fields, kind, membership_id: row?.membership_id ?? selected ?? board!.my_membership_id,
              at: now ? null : at, member_tag_id: row?.id, version: row?.version, moving_from })).data);
          };
          // Only a new visit can find them at another activity.
          if (kind === 'in' || kind === 'en_route') await move.ask(kind, self ? undefined : personLabel((row ?? member)!), send, !!at);
          else await send();
        }
      }
    } catch (err) {
      const conflict = axios.isAxiosError(err) && err.response?.status === 409 && err.response.data.detail;
      // The set still present changed.
      if (conflict?.open_tags) {
        reload?.();
        return;
      }
      if (kind === 'void' && conflict?.code === 'training_credit_choice') {
        const preview = await api.afterVoid(id, row!.id).catch(() => undefined);
        if (preview) {
          setAfterVoid(preview.data);
          setCreditChoice(undefined);
          return;
        }
      }
      const members = onRosterIn(err);
      if (members?.length) {
        setKnown(members);
        return;
      }
      setError(getErrorMessage(err, err instanceof Error && !axios.isAxiosError(err) ? err.message : 'Could not save the change.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <><MemberDialog title={row ? `${title} · ${personLabel(row)}` : title} action={kind === 'open' ? 'Start' : kind === 'edit' || kind === 'heard' ? 'Save' : kind === 'claim' ? 'Send' : title}
      color={kind === 'void' || kind === 'close' ? 'error' : 'primary'} busy={busy} error={error} disabled={disabled}
      onClose={dismiss} onSubmit={() => void submit()} onReload={reload}>
      {children}
      {stale && <Alert severity="warning">This visit changed. Cancel and open the latest row.</Alert>}
      {/* ========== OPENING AND GUEST DETAILS ========== */}
      {(kind === 'open' || kind === 'guest') && <TextField required label="Name" {...field('name')} />}
      {kind === 'open' && <>
        <TextField select label="Linked net" {...field('net')}>
          <MenuItem value="">None</MenuItem>
          {choices.map(net => <MenuItem key={net.id} value={net.id}>{net.name} (#{net.id})</MenuItem>)}
        </TextField>
        <TextField
          type="number"
          label="Check interval (minutes)"
          {...field('check')}
          helperText="Someone not heard from for this long is overdue. 0 turns this off."
          slotProps={{
            htmlInput: { min: 0, max: 1440, step: 1 }
          }} />
        <TextField label="Incident reference" {...field('reference')} />
        <TextField label="Authorized by" {...field('authority')} />
        <TextField label="Role" {...field('role')} />
        <TextField label="Agency" {...field('agency')} />
      </>}
      {kind === 'guest' && <>
        <TextField label="Agency" {...field('agency')} />
        <TextField label="Title" {...field('title')} />
        <TextField label="Phone" type="tel" {...field('phone')} />
        <TextField label="Email" type="email" {...field('email')} />
        {needsUnit && <TextField select required={!board?.actions.add_guest_without_unit} label="Unit" {...field('unit')}>
          {board?.actions.add_guest_without_unit && <MenuItem value="">None</MenuItem>}
          {detail?.guest_unit_ids.map(unit => <MenuItem key={unit} value={unit}>{choices.find(item => item.id === unit)?.name ?? `Unit #${unit}`}</MenuItem>)}
        </TextField>}
      </>}
      {kind === 'void' && afterVoid && afterVoidText(afterVoid, personLabel(row!)) &&
        <Alert severity={afterVoid.nowhere ? 'warning' : 'info'}>{afterVoidText(afterVoid, personLabel(row!))}</Alert>}
      {/* Voiding the last confirmed visit may also remove its training records. */}
      {kind === 'void' && credit && <Alert severity="info">
        {credit.count} {credit.count === 1 ? 'training record came' : 'training records came'} from this activity.
        {credit.courses.map(course => <Typography key={course} variant="body2">{course}</Typography>)}
        {credit.may_remove ? <RadioGroup aria-label="Training credit" value={creditChoice === undefined ? '' : String(creditChoice)}
          onChange={(_, value) => setCreditChoice(value === 'true')}>
          <FormControlLabel value="false" control={<Radio />} label="Keep training credit" />
          <FormControlLabel value="true" control={<Radio />} label="Remove training credit" />
        </RadioGroup> : <Typography variant="body2">Training credit stays. Team staff who manage this member’s training records can remove it.</Typography>}
      </Alert>}
      {/* ========== KEEPER AND ASSISTED PICKERS ========== */}
      {picker && <Autocomplete options={options} value={member} onChange={(_, value) => setMember(value)}
        getOptionLabel={personLabel} getOptionKey={person => person.membership_id}
        isOptionEqualToValue={(a, b) => a.membership_id === b.membership_id}
        renderInput={params => <TextField {...params} required label={kind === 'handover' ? 'Who runs it next' : 'Person'} />} />}
      {/* ========== MEETINGS ========== */}
      {kind === 'attendee_out' && <Typography>This records that they left now, in person, entered by you.</Typography>}
      {kind === 'everyone_out' && <Typography>
        This tags out {inside === 1 ? 'the 1 person' : `the ${inside} people`} who {inside === 1 ? 'is' : 'are'} in. People en route stay listed.
      </Typography>}
      {kind === 'claim' && <Typography>{board?.keeper ? `${board.keeper} or a team lead` : 'A team lead'} confirms your entry before it counts.</Typography>}
      {(transition || kind === 'handover' || kind === 'edit' || kind === 'heard' || kind === 'everyone_out' || kind === 'claim') && <Typography variant="body2">
        Times are in {zoneName(zone)}.{kind !== 'edit' && kind !== 'claim' && ' Leave the time blank to use the current time.'}
      </Typography>}
      {!self && (transition || kind === 'edit' || kind === 'void' || kind === 'heard') &&
        <TextField select label="Channel" {...field('channel')}>
          {Object.entries(channels).filter(([key]) => key !== 'self' && !(kind === 'heard' && key === 'paper')).map(([key, name]) => <MenuItem value={key} key={key}>{name}</MenuItem>)}
        </TextField>}
      {(transition || kind === 'handover' || kind === 'heard' || kind === 'everyone_out') && time('at', kind === 'handover' ? 'Effective time' : 'Time')}
      {kind === 'claim' && <>
        {time('in_at', 'Time in')}
        {time('out_at', 'Time out')}
      </>}
      {kind === 'edit' && <>
        {row?.en_route_at && time('en_route_at', 'En route')}
        {row?.in_at && time('in_at', 'Tagged in')}
        {row?.out_at && time('out_at', 'Tagged out')}
      </>}
      {/* ========== PLACE AND TRAVEL ========== */}
      {(transition || kind === 'edit') && <>
        {kind !== 'out' && <>
          <TextField select label="Place" {...field('site')}>
            {board?.is_meeting && !row && <MenuItem value="board">{board.place ? `Meeting place (${board.place})` : 'Meeting place'}</MenuItem>}
            <MenuItem value="text">Enter a place</MenuItem>
            <MenuItem value="mobile">Mobile</MenuItem>
            {locations?.map(place => <MenuItem key={place.id} value={String(place.id)}>{place.name}</MenuItem>)}
            {row?.location_id && !locations?.some(place => place.id === row.location_id) &&
              <MenuItem disabled value={String(row.location_id)}>{row.place}</MenuItem>}
          </TextField>
          {values.site === 'text' && <TextField required label="Place name" {...field('place')} />}
          <TextField label="Task" {...field('task')} />
          {/* A new En route, or a correction for someone who is or was expected. */}
          {(kind === 'en_route' || (kind === 'edit' && row?.en_route_at && (row.state === 'en_route' || row.expected_in_at))) &&
            time('arrival', 'Expected arrival')}
          {time('expected', 'Expected out')}
        </>}
      </>}
      {(transition || kind === 'edit' || kind === 'claim') &&
        <TextField
          type="number"
          label="Round trip travel (minutes)"
          {...field('travel')}
          slotProps={{
            htmlInput: { min: 0, step: 1 }
          }} />}
      {(transition || kind === 'claim' || kind === 'void' || kind === 'handover' || kind === 'edit' || kind === 'heard') &&
        <TextField multiline minRows={2} required={kind === 'void' || kind === 'handover'} {...field('note')}
          label={kind === 'void' ? 'Reason' : kind === 'handover' ? 'Briefing' : 'Note'} />}
      {/* Each open visit needs its own acknowledgment, including people en route. */}
      {kind === 'close' && <>
        <Alert severity="warning">Closing leaves open tags in place. Confirm each person still in or en route.</Alert>
        {pending.map(person => <FormControlLabel key={person.id}
          label={[personLabel(person), person.state === 'in' ? 'In' : 'En route', person.place].filter(Boolean).join(' · ')}
          control={<Checkbox checked={checked.includes(person.id)} onChange={(_, on) =>
            setChecked(on ? [...checked, person.id] : checked.filter(id => id !== person.id))} />} />)}
      </>}
    </MemberDialog>
    {move.prompt}
    {/* ========== IS THE GUEST A MEMBER? ========== */}
    {/* Shows when a teammate this viewer can tag in has the name or callsign typed for a guest. */}
    {known && <Dialog open fullWidth maxWidth="xs" onClose={busy ? undefined : () => setKnown(undefined)} aria-labelledby="guest-known">
      <DialogTitle id="guest-known">Already on the roster?</DialogTitle>
      <DialogContent><Stack spacing={2} sx={{ overflowWrap: 'anywhere' }}>
        {error && <Alert severity="error">{error}</Alert>}
        <Typography>{known.map(personLabel).join(', ')} {known.length === 1 ? 'is on the roster. Tag in the member instead?' : 'are on the roster. Tag in one of them instead?'}</Typography>
      </Stack></DialogContent>
      <DialogActions sx={{ flexWrap: 'wrap', gap: 1 }}>
        <Button variant="outlined" color="inherit" busy={busy} onClick={() => void submit(true)}>Add as a guest</Button>
        {known.map(person => <Button key={person.membership_id} variant="contained" disabled={busy} onClick={() => tagIn?.(person)}>
          {known.length === 1 ? 'Tag in member' : `Tag in ${personLabel(person)}`}
        </Button>)}
      </DialogActions>
    </Dialog>}
    </>
  );
}
