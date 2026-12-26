import { useEffect, useRef, useState, type ReactNode } from 'react';
import axios from 'axios';
import { Alert, Autocomplete, Box, Checkbox, FormControlLabel, IconButton, MenuItem, Radio, RadioGroup, Stack, TextField, Tooltip, Typography } from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import MemberDialog from '../MemberDialog';
import { ManagementButton as Button, stripedRows } from '../manage/ManagementControls';
import { teamApi, type TeamIdentity } from '../../../services/api';
import type { Planned } from '../../../services/teamPlanned';
import { tagBoards, type Board, type ActivityKind, type Header, type MeetingOpening, type MeetingOptions, type Person, type Purpose, type TrainingSession } from '../../../services/teamTagBoards';
import { activityKinds, kindLabels, runsAsMeeting } from '../../../utils/activities';
import { getErrorMessage } from '../../../utils/apiErrors';
import { meetingWindow, notOver, optionalPlace, personTime, placeFields, placeValue, type PlaceFields } from '../../../utils/meeting';
import { sheetDate } from '../../../utils/signInSheet';
import { instant, personLabel, zoneName } from '../../../utils/tagBoard';
import { emptySession, SessionFields, sessionInput } from './SessionFields';
import { PlaceChoice, PurposeChoices } from './MeetingFields';

/** What was typed in one of these windows, carried to the other. */
export interface MeetingDraft { kind: ActivityKind; name: string; place: PlaceFields; purposes: Purpose[]; training_session?: TrainingSession }
interface Props {
  team: number;
  /** live: start a meeting or work session now. log: type in any activity that is over. add: people left out of a logged one. */
  mode: 'live' | 'log' | 'add';
  board?: Board;
  locations: TeamIdentity[];
  /** Earlier activity names. */
  names?: string[];
  /** With live: which of the two, and what starts it. */
  kind?: ActivityKind;
  start?: (data: MeetingOpening) => Promise<void>;
  /** With live: already typed in Add a past activity. */
  draft?: MeetingDraft;
  /** With log: the planned activity this was, when nobody started it here. */
  planned?: Planned;
  /** With log: it is still going on, so start it instead. */
  startInstead?: (draft: MeetingDraft) => void;
  /** With live: the choice of kind, above the fields. */
  children?: ReactNode;
  dismiss: () => void;
  done?: (result: Header) => void;
}
interface Times { in: string; out: string; travel: string }
interface GuestRow extends Times { key: number; name: string; agency: string; title: string; phone: string; email: string }
const noTimes: Times = { in: '', out: '', travel: '' };
const titles = { live: 'Start an activity', log: 'Add a past activity', add: 'Add attendees' };
const actionLabels = { live: 'Start', log: 'Save', add: 'Add' };

export default function MeetingDialog({ team, mode, board, locations, names = [], kind: startKind = 'meeting', start, draft, planned, startInstead, children, dismiss, done }: Props) {
  const [options, setOptions] = useState<MeetingOptions>();
  // The name the last meeting was looked up for, so typing doesn't ask on every letter.
  const [lookup, setLookup] = useState<string>();
  // Add a past activity asks here. When starting one, the choice is above, in StartActivity.
  const [pastKind, setPastKind] = useState<ActivityKind>(planned?.kind ?? 'meeting');
  const kind = mode === 'log' ? pastKind : startKind;
  const meeting = runsAsMeeting(kind);
  const [name, setName] = useState(draft?.name ?? planned?.name ?? '');
  const [place, setPlace] = useState<PlaceFields>(draft?.place ?? (planned ? placeFields(planned, locations) : { site: 'text', text: '' }));
  const [session, setSession] = useState(draft?.training_session ?? planned?.training_session ?? emptySession);
  const [chosen, setChosen] = useState<Purpose[]>(draft?.purposes ?? planned?.purposes ?? []);
  // What was typed here is never replaced by the last meeting's.
  const touched = useRef({ name: Boolean(draft ?? planned), place: Boolean(draft ?? planned), purposes: Boolean(draft ?? planned) });
  const [when, setWhen] = useState({ date: planned?.starts_at.slice(0, 10) ?? '', start: planned?.starts_at.slice(11, 16) ?? '', end: planned?.ends_at.slice(11, 16) ?? '' });
  const [people, setPeople] = useState<Person[]>([]);
  const [times, setTimes] = useState<Record<number, Times>>({});
  const [guests, setGuests] = useState<GuestRow[]>([]);
  const nextGuest = useRef(1);
  const [channel, setChannel] = useState<'paper' | 'in_person'>('paper');
  const [notes, setNotes] = useState('');
  const [nets, setNets] = useState<TeamIdentity[]>([]);
  const [net, setNet] = useState('');
  const [check, setCheck] = useState('0');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  // ========== STARTING FROM THE LAST MEETING ==========
  const known = useRef(locations);
  known.current = locations;
  const adding = board?.id;
  useEffect(() => {
    let active = true;
    tagBoards(team).meetingOptions({ name: lookup, kind, board_id: adding }).then(({ data }) => {
      if (!active) return;
      setOptions(data);
      if (!touched.current.name) setName(data.name);
      if (!touched.current.place) setPlace(placeFields(data.last, known.current));
      if (!touched.current.purposes) setChosen(data.last?.purposes ?? []);
    }).catch(err => {
      if (active) setError(getErrorMessage(err, 'Could not load the choices.'));
    });
    return () => { active = false; };
  }, [team, lookup, kind, adding]);
  useEffect(() => {
    if (mode !== 'live') return;
    teamApi.linked(team).then(res => setNets(res.data.nets)).catch(err => setError(getErrorMessage(err, 'Could not load choices.')));
  }, [team, mode]);
  const findLast = (value: string) => {
    if (value.trim() && value.trim() !== (lookup ?? options?.name)) setLookup(value.trim());
  };

  // ========== PEOPLE ==========
  const listed = new Set(board?.tags.filter(row => !row.voided_at).map(row => row.membership_id));
  const choices = options?.people.filter(person => !listed.has(person.membership_id)) ?? [];
  const last = mode === 'log' ? options?.last : undefined;
  const returning = choices.filter(person => last?.ids.includes(person.membership_id)
    && !people.some(item => item.membership_id === person.membership_id));
  const timeFields = (label: string, value: Times, change: (next: Times) => void) => <>
    <TextField
      size="small"
      type="time"
      label="In"
      value={value.in}
      onChange={event => change({ ...value, in: event.target.value })}
      slotProps={{
        htmlInput: { 'aria-label': `Time in, ${label}` },
        inputLabel: { shrink: true }
      }} />
    <TextField
      size="small"
      type="time"
      label="Out"
      value={value.out}
      onChange={event => change({ ...value, out: event.target.value })}
      slotProps={{
        htmlInput: { 'aria-label': `Time out, ${label}` },
        inputLabel: { shrink: true }
      }} />
    <TextField
      size="small"
      type="number"
      label="Travel (min)"
      value={value.travel}
      onChange={event => change({ ...value, travel: event.target.value })}
      slotProps={{
        htmlInput: { min: 0, step: 1, 'aria-label': `Round trip travel in minutes, ${label}` },
        inputLabel: { shrink: true }
      }} />
  </>;
  const rowGrid = { display: 'grid', gap: 1, alignItems: 'center', py: 1,
    gridTemplateColumns: { xs: 'minmax(0, 1fr) minmax(0, 1fr)', sm: 'minmax(0, 1fr) 130px 130px 110px 44px' } };
  const changeGuest = (key: number, next: Partial<GuestRow>) =>
    setGuests(current => current.map(item => item.key === key ? { ...item, ...next } : item));

  // ========== SAVE ==========
  const zone = options?.timezone ?? board?.timezone ?? 'UTC';
  const window = board?.closed_at ? { start: board.opened_at.slice(0, 16), end: board.closed_at.slice(0, 16) }
    : when.date && when.start && when.end ? meetingWindow(when.date, when.start, when.end) : undefined;
  const nextDay = mode === 'log' && window && window.end.slice(0, 10) > window.start.slice(0, 10);
  const submit = async () => {
    setBusy(true);
    setError('');
    try {
      const api = tagBoards(team);
      if (mode === 'live') {
        await start?.({ kind, name, place: placeValue(place), purposes: chosen, training_session: sessionInput(chosen, session),
          net_id: Number(net) || null, check_minutes: Number(check) || 0 });
        return;
      }
      const own = (value: Times) => ({
        in_at: personTime(value.in, window!, 'start', zone), out_at: personTime(value.out, window!, 'end', zone),
        travel_minutes: value.travel === '' ? null : Number(value.travel),
      });
      const attendance = {
        channel,
        attendees: people.map(person => ({ membership_id: person.membership_id, ...own(times[person.membership_id] ?? noTimes) })),
        guests: guests.map(guest => ({ name: guest.name, agency: guest.agency.trim() || null, title: guest.title.trim() || null,
          phone: guest.phone.trim() || null, email: guest.email.trim() || null, ...own(guest) })),
      };
      done?.(mode === 'add' ? (await api.addAttendees(board!.id, attendance)).data
        : (await api.logMeeting({ ...attendance, kind, planned_id: planned?.id, name, place: meeting ? placeValue(place) : optionalPlace(place), purposes: chosen, training_session: sessionInput(chosen, session), notes: notes.trim() || null,
          starts_at: instant(window!.start, zone)!, ends_at: instant(window!.end, zone)! })).data);
    } catch (err) {
      setError(getErrorMessage(err, err instanceof Error && !axios.isAxiosError(err) ? err.message : 'Could not save it.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <MemberDialog title={titles[mode]} action={actionLabels[mode]} maxWidth={mode === 'live' ? 'sm' : 'md'} busy={busy} error={error}
      disabled={!options || (mode === 'add' && !people.length && !guests.length)} onClose={dismiss} onSubmit={submit}>
      {children}
      {/* ========== THE MEETING ========== */}
      {mode === 'log' && <>
        <Typography>For an activity that's already over, from last week's paper sign-in sheet to a drill years ago. Leave out who was there if you don't have it.</Typography>
        <RadioGroup aria-label="Kind" value={kind} sx={{ display: 'grid', gridTemplateColumns: 'auto 1fr' }} onChange={(_, value) => setPastKind(value as ActivityKind)}>
          {activityKinds.map(value => <FormControlLabel key={value} value={value} control={<Radio />} label={kindLabels[value]} />)}
        </RadioGroup>
      </>}
      {mode !== 'add' && <>
        <Autocomplete freeSolo options={names} inputValue={name}
          onInputChange={(_, value, reason) => { if (reason !== 'reset') touched.current.name = true; setName(value); }}
          onChange={(_, value) => { touched.current.name = true; findLast(value ?? ''); }}
          renderInput={params => <TextField {...params} required label="Name" onBlur={() => findLast(name)} />} />
        {mode === 'log' && <>
          <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: '1fr 1fr', sm: '1fr 1fr 1fr' } }}>
            {(['date', 'start', 'end'] as const).map(key => <TextField key={key} required type={key === 'date' ? 'date' : 'time'}
              label={{ date: 'Date', start: 'Start', end: 'End' }[key]} value={when[key]} sx={key === 'date' ? { gridColumn: { xs: '1 / -1', sm: 'auto' } } : undefined}
              onChange={event => setWhen({ ...when, [key]: event.target.value })}
              slotProps={{
                inputLabel: { shrink: true }
              }} />)}
          </Box>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>Times are in {zoneName(zone)}.{nextDay && ' It ends the next day.'}</Typography>
          {/* Shows as soon as the end typed is later than now, before anyone fills in the rest. */}
          {notOver(window, zone) && <Alert severity="warning" action={startInstead && <Button color="inherit"
            onClick={() => startInstead({ kind, name, place, purposes: chosen, training_session: session })}>Start it now</Button>}>
            This isn't over yet. To take attendance while it's going on, start it instead.
          </Alert>}
        </>}
        <PlaceChoice value={place} optional={!meeting} onChange={value => { touched.current.place = true; setPlace(value); }} locations={locations} />
        <PurposeChoices value={chosen} onChange={value => { touched.current.purposes = true; setChosen(value); }} />
      <SessionFields team={team} purposes={chosen} initial={planned?.training_session ?? draft?.training_session} value={session} onChange={setSession} />
      </>}
      {/* ========== A MEETING RUN LIVE ========== */}
      {mode === 'live' && <>
        <TextField select label="Linked net" value={net} onChange={event => setNet(event.target.value)}>
          <MenuItem value="">None</MenuItem>
          {nets.map(item => <MenuItem key={item.id} value={String(item.id)}>{item.name} (#{item.id})</MenuItem>)}
        </TextField>
        <TextField type="number" label="Check interval (minutes)" value={check} onChange={event => setCheck(event.target.value)}
          helperText="0 is off. Otherwise someone not heard from for this long is overdue." slotProps={{
          htmlInput: { min: 0, max: 1440, step: 1 }
        }} />
      </>}
      {/* ========== WHO CAME ========== */}
      {mode !== 'live' && options && <>
        <Typography component="h3" variant="h6">Who was there{!!(people.length + guests.length) && ` (${people.length + guests.length})`}</Typography>
        {last && !!returning.length && <Box>
          <Button variant="outlined" onClick={() => setPeople(current => [...current, ...returning])}>
            Everyone who came last time ({returning.length})
          </Button>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>From the {sheetDate(last.date)} activity of this name.</Typography>
        </Box>}
        <Autocomplete multiple disableCloseOnSelect options={choices} value={people} onChange={(_, value) => setPeople(value)}
          getOptionLabel={personLabel} getOptionKey={person => person.membership_id} renderValue={() => null}
          isOptionEqualToValue={(a, b) => a.membership_id === b.membership_id}
          renderOption={({ key, ...props }: React.HTMLAttributes<HTMLLIElement> & { key?: React.Key }, person, { selected }) =>
            <li key={key} {...props}><Checkbox checked={selected} sx={{ mr: 1 }} />{personLabel(person)}</li>}
          renderInput={params => <TextField {...params} label="Add people by name or callsign" />} />
        {!!(people.length + guests.length) && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          Leave a time blank to use the activity's. Travel is round trip, in minutes.
        </Typography>}
        <Stack component="ul" sx={stripedRows}>
          {people.map(person => <Box component="li" key={person.membership_id} sx={rowGrid}>
            <Typography>{personLabel(person)}</Typography>
            <Remove label={personLabel(person)} remove={() => setPeople(people.filter(item => item !== person))} />
            {timeFields(personLabel(person), times[person.membership_id] ?? noTimes,
              next => setTimes(current => ({ ...current, [person.membership_id]: next })))}
          </Box>)}
          {guests.map(guest => <Box component="li" key={guest.key} sx={rowGrid}>
            <Stack spacing={1} sx={{ gridColumn: { xs: '1 / -1', sm: 'auto' }, order: { xs: -1, sm: 0 } }}>
              <TextField size="small" required label="Guest name" value={guest.name} onChange={event => changeGuest(guest.key, { name: event.target.value })}
                slotProps={{
                  htmlInput: { maxLength: 100 }
                }} />
              <TextField size="small" label="Agency" value={guest.agency} onChange={event => changeGuest(guest.key, { agency: event.target.value })} />
              <Box component="details">
                <Typography component="summary" variant="body2" sx={{ cursor: 'pointer', color: 'text.secondary' }}>Title, phone and email</Typography>
                <Stack spacing={1} sx={{ mt: 1.5 }}>
                  <TextField size="small" label="Title" value={guest.title} onChange={event => changeGuest(guest.key, { title: event.target.value })} />
                  <TextField size="small" label="Phone" type="tel" value={guest.phone} onChange={event => changeGuest(guest.key, { phone: event.target.value })} />
                  <TextField size="small" label="Email" type="email" value={guest.email} onChange={event => changeGuest(guest.key, { email: event.target.value })} />
                </Stack>
              </Box>
            </Stack>
            <Remove last label={guest.name || 'guest'} remove={() => setGuests(guests.filter(item => item !== guest))} />
            {timeFields(guest.name || 'guest', guest, next => changeGuest(guest.key, next))}
          </Box>)}
        </Stack>
        <Box><Button onClick={() => setGuests([...guests, { ...noTimes, key: nextGuest.current++, name: '', agency: '', title: '', phone: '', email: '' }])}>
          Add guest
        </Button></Box>
        <TextField select label="Recorded from" value={channel} onChange={event => setChannel(event.target.value as typeof channel)}>
          <MenuItem value="paper">Paper sheet</MenuItem>
          <MenuItem value="in_person">In person</MenuItem>
        </TextField>
        {mode === 'log' && <TextField multiline minRows={3} label="Notes" value={notes} onChange={event => setNotes(event.target.value)}
          slotProps={{
            htmlInput: { maxLength: 10000 }
          }} />}
      </>}
    </MemberDialog>
  );
}

/** On a phone it sits beside a person's name; last puts it after a guest's fields. */
function Remove({ label, remove, last }: { label: string; remove: () => void; last?: boolean }) {
  return <Tooltip title="Remove"><IconButton aria-label={`Remove ${label}`} onClick={remove}
    sx={{ width: 44, height: 44, justifySelf: 'end', order: { xs: last ? 1 : 0, sm: 1 } }}><CloseIcon /></IconButton></Tooltip>;
}
