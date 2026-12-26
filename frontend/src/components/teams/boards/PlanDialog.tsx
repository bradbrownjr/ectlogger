import { useEffect, useRef, useState } from 'react';
import { Autocomplete, Box, Checkbox, FormControlLabel, FormHelperText, MenuItem, Radio, RadioGroup, TextField, Typography } from '@mui/material';
import axios from 'axios';
import MemberDialog from '../MemberDialog';
import type { TeamIdentity } from '../../../services/api';
import { plannedApi, type Planned, type PlanScope } from '../../../services/teamPlanned';
import { tagBoards, type ActivityKind, type Purpose } from '../../../services/teamTagBoards';
import { activityKinds, kindLabels, runsAsMeeting } from '../../../utils/activities';
import { getErrorMessage } from '../../../utils/apiErrors';
import { meetingWindow, optionalPlace, placeFields, type PlaceFields } from '../../../utils/meeting';
import { repeatChoice, repeatChoices } from '../../../utils/planned';
import { instant, zoneName } from '../../../utils/tagBoard';
import { emptySession, SessionFields, sessionInput } from './SessionFields';
import { PlaceChoice, PurposeChoices } from './MeetingFields';

interface Props {
  team: number;
  mayShare?: boolean;
  /** Left out: a new one. */
  plan?: Planned;
  locations: TeamIdentity[];
  /** Earlier activity names. */
  names?: string[];
  dismiss: () => void;
  done: (result: Planned) => void;
}

// ========== PLAN AN ACTIVITY, OR CHANGE ONE ==========
export default function PlanDialog({ team, plan, mayShare, locations, names = [], dismiss, done }: Props) {
  const [kind, setKind] = useState<ActivityKind>(plan?.kind ?? 'meeting');
  const [name, setName] = useState(plan?.name ?? '');
  // The server sends times on the team's clock, so the first 16 characters are what the clock says.
  const [when, setWhen] = useState({ date: plan?.starts_at.slice(0, 10) ?? '', start: plan?.starts_at.slice(11, 16) ?? '', end: plan?.ends_at.slice(11, 16) ?? '' });
  const [place, setPlace] = useState<PlaceFields>(plan ? placeFields(plan, locations) : { site: 'text', text: '' });
  const [chosen, setChosen] = useState<Purpose[]>(plan?.purposes ?? []);
  const [session, setSession] = useState(plan?.training_session ?? emptySession);
  const [details, setDetails] = useState(plan?.details ?? '');
  const [repeat, setRepeat] = useState(plan?.repeat ? `${plan.repeat}${plan.repeat_last ? '-last' : ''}` : '');
  const [ask, setAsk] = useState(plan?.ask_answers ?? false);
  const [share, setShare] = useState<boolean | undefined>(plan ? Boolean(plan.on_section_calendar) : undefined);
  const [scope, setScope] = useState<PlanScope>('one');
  const [zone, setZone] = useState(plan?.timezone);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  // ========== STARTING FROM THE LAST ONE ==========
  // What was typed here is never replaced.
  const touched = useRef({ name: Boolean(plan), place: Boolean(plan), purposes: Boolean(plan) });
  const [lookup, setLookup] = useState<string>();
  const known = useRef(locations);
  known.current = locations;
  const editing = Boolean(plan);
  useEffect(() => {
    if (editing) return undefined;
    let active = true;
    tagBoards(team).meetingOptions({ name: lookup, kind }).then(({ data }) => {
      if (!active) return;
      setZone(data.timezone);
      if (!touched.current.name) setName(data.name);
      if (!touched.current.place) setPlace(placeFields(data.last, known.current));
      if (!touched.current.purposes) setChosen(data.last?.purposes ?? []);
    }).catch(err => { if (active) setError(getErrorMessage(err, 'Could not load the choices.')); });
    return () => { active = false; };
  }, [team, lookup, kind, editing]);
  const findLast = (value: string) => { if (value.trim()) setLookup(value.trim()); };

  // ========== SAVE ==========
  const meeting = runsAsMeeting(kind);
  // One date of a repeating activity keeps the pattern it came from.
  const patterned = Boolean(plan?.repeat) && scope === 'one';
  const choices = repeatChoices(when.date);
  const picked = repeatChoice(when.date, repeat);
  const window = when.date && when.start && when.end ? meetingWindow(when.date, when.start, when.end) : undefined;
  const nextDay = window && window.end.slice(0, 10) > window.start.slice(0, 10);
  const submit = async () => {
    setBusy(true);
    setError('');
    try {
      const data = { kind, name, starts_at: instant(window!.start, zone!)!, ends_at: instant(window!.end, zone!)!, place: optionalPlace(place),
        purposes: chosen, training_session: sessionInput(chosen, session), details: details.trim() || null, repeat: picked?.repeat ?? null, repeat_last: picked?.last ?? false, ask_answers: ask,
        ...(mayShare ? { on_section_calendar: share ?? kind === 'meeting' } : {}) };
      done((plan ? await plannedApi(team).change(plan.id, { ...data, version: plan.version, scope }) : await plannedApi(team).add(data)).data);
    } catch (err) {
      setError(getErrorMessage(err, err instanceof Error && !axios.isAxiosError(err) ? err.message : 'Could not save the plan.'));
      setBusy(false);
    }
  };

  return (
    <MemberDialog title={plan ? 'Change plan' : 'Plan an activity'} action={plan ? 'Save' : 'Plan it'} maxWidth="sm" busy={busy} error={error}
      disabled={!zone} onClose={dismiss} onSubmit={submit}>
      {/* ---------- Which dates: only for a repeating one ---------- */}
      {plan?.repeat && <RadioGroup aria-label="Which dates to change" value={scope} onChange={(_, value) => setScope(value as PlanScope)}>
        <FormControlLabel value="one" control={<Radio />} label="Only this date" />
        <FormControlLabel value="all" control={<Radio />} label="This date and all later ones" />
      </RadioGroup>}
      <RadioGroup aria-label="Kind" value={kind} sx={{ display: 'grid', gridTemplateColumns: 'auto 1fr' }} onChange={(_, value) => setKind(value as ActivityKind)}>
        {activityKinds.map(value => <FormControlLabel key={value} value={value} control={<Radio />} label={kindLabels[value]} />)}
      </RadioGroup>
      <Autocomplete freeSolo options={names} inputValue={name}
        onInputChange={(_, value, reason) => { if (reason !== 'reset') touched.current.name = true; setName(value); }}
        onChange={(_, value) => { touched.current.name = true; findLast(value ?? ''); }}
        renderInput={params => <TextField {...params} required label="Name" onBlur={() => findLast(name)} />} />
      {/* ---------- When ---------- */}
      <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: '1fr 1fr', sm: '1fr 1fr 1fr' } }}>
        {(['date', 'start', 'end'] as const).map(key => <TextField key={key} required type={key === 'date' ? 'date' : 'time'}
          label={{ date: 'Date', start: 'Start', end: 'End' }[key]} value={when[key]} sx={key === 'date' ? { gridColumn: { xs: '1 / -1', sm: 'auto' } } : undefined}
          onChange={event => setWhen({ ...when, [key]: event.target.value })}
          slotProps={{
            inputLabel: { shrink: true }
          }} />)}
      </Box>
      {zone && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>Times are in {zoneName(zone)}.{nextDay && ' It ends the next day.'}</Typography>}
      {!patterned && <TextField
        select
        label="Repeats"
        value={picked?.key ?? ''}
        onChange={event => setRepeat(event.target.value)}
        disabled={!choices.length}
        helperText={choices.length ? undefined : 'Choose the date first.'}
        slotProps={{
          select: { displayEmpty: true },
          inputLabel: { shrink: true }
        }}>
        <MenuItem value="">Doesn't repeat</MenuItem>
        {choices.map(item => <MenuItem key={item.key} value={item.key}>{item.label}</MenuItem>)}
      </TextField>}
      {/* Members can always answer. This only adds the email. */}
      <Box>
        <FormControlLabel control={<Checkbox checked={ask} onChange={event => setAsk(event.target.checked)} />} label="Ask who's coming" />
        <FormHelperText sx={{ ml: 4, mt: 0 }}>Emails the team a week before{picked ? ' each date' : ''}. If it's sooner than that, the email goes out in about 10 minutes.</FormHelperText>
      </Box>
      {/* Only sections and teams with an active section link can share a plan. */}
      {mayShare && <Box>
        <FormControlLabel control={<Checkbox checked={share ?? kind === 'meeting'}
          onChange={event => setShare(event.target.checked)} slotProps={{
          input: { 'aria-describedby': 'plan-section-calendar-help' }
        }} />}
          label="Show on the section calendar" />
        <FormHelperText id="plan-section-calendar-help" sx={{ ml: 4, mt: 0 }}>
          Anyone with the section's calendar link sees its name, kind, date and time. The place and details stay with the team.
        </FormHelperText>
      </Box>}
      {/* ---------- Where and what for ---------- */}
      <PlaceChoice value={place} optional={!meeting} onChange={value => { touched.current.place = true; setPlace(value); }} locations={locations} />
      <PurposeChoices value={chosen} onChange={value => { touched.current.purposes = true; setChosen(value); }} />
      <SessionFields team={team} purposes={chosen} initial={plan?.training_session} value={session} onChange={setSession} />
      <TextField multiline minRows={3} label="Agenda or details" value={details} helperText="What it's about, or what to bring. Everyone on the team can read it."
        onChange={event => setDetails(event.target.value)} slotProps={{
        htmlInput: { maxLength: 5000 }
      }} />
    </MemberDialog>
  );
}
