import React, { useState } from 'react';
import { Alert, Box, Button, Checkbox, FormControlLabel, TextField, type TextFieldProps, Typography } from '@mui/material';
import type { LongStaysForm } from '../../hooks/useLongStays';
import {
  applyToEveryone, EMPTY_DRAFT, StayDraft, StayDrafts, stayError, stayKey, stayLength, stayTime, toTimeInput,
} from '../../utils/longStays';

interface LongStaysFieldsProps {
  form: LongStaysForm;
  // Closing now, or fixing a net that already closed: changes the wording only
  closing: boolean;
  // A demo net sends no email about blank ones
  isDemo?: boolean;
  preferUtc: boolean;
  disabled?: boolean;
}

// ========== CHECK-OUT TIMES FOR LONG STAYS ==========
// The list in the Close Net window and in the Check-out times window: each
// person with a long stay nobody ended, the time they would get, and when they
// were last heard. Every time box starts blank. "Use last heard" fills it in
// only when clicked, since the suggestion is a guess.
const LongStaysFields: React.FC<LongStaysFieldsProps> = ({ form, closing, isDemo, preferUtc, disabled }) => {
  const [everyone, setEveryone] = useState('');
  const { data, drafts, setDrafts } = form;
  if (!form.asking || !data) return null;
  const { people } = data;
  const zone = preferUtc ? ' (UTC)' : '';
  const change = (key: string, draft: Partial<StayDraft>) =>
    setDrafts({ ...drafts, [key]: { ...EMPTY_DRAFT, ...drafts[key], ...draft } });

  const useLastHeard = () => {
    const next: StayDrafts = { ...drafts };
    people.forEach((p) => p.stays.forEach((s) => {
      next[stayKey(s)] = { time: toTimeInput(s.suggested_at, preferUtc), whole: false };
    }));
    setDrafts(next);
  };

  const timeBox = (label: string, value: string, onChange: (value: string) => void, { slotProps, ...extra }: TextFieldProps = {}, width = 235) => (
    <TextField
      type="datetime-local"
      size="small"
      label={label + zone}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      disabled={disabled}
      {...extra}
      sx={{ width: { xs: '100%', sm: width } }}
      slotProps={{
        ...slotProps, inputLabel: { shrink: true }
      }} />
  );

  return (
    <Box sx={{ mt: 2 }} data-testid="long-stays">
      <Alert severity="warning">
        {/* The Check-out times window already says this in its title */}
        {closing && <Typography variant="body2" sx={{ fontWeight: 600 }}>Check-out times</Typography>}
        <Typography variant="body2">
          {people.length === 0
            ? `With that end time, no station is over ${data.long_stay_hours} hours.`
            : `${people.length === 1 ? '1 station has' : `${people.length} stations have`} more than ${data.long_stay_hours} hours, and ${people.length === 1 ? "its check-out wasn't" : "their check-outs weren't"} recorded.`}
          {closing && people.length > 0 && ` Leave ${people.length === 1 ? 'it' : 'any'} blank to close with the times as they are${isDemo ? '.' : ', and you get an email about it.'}`}
        </Typography>
      </Alert>

      {/* ===== Did the net end earlier? Shows to people who can change its end ===== */}
      {data.can_change_end && (
        <Box sx={{ mt: 2 }}>
          {timeBox('Net ended', form.endValue, form.setEndValue, {
            error: !!form.endError,
            helperText: form.endError
              ?? (data.check_outs_after_end > 0 && form.endValue
                ? `${data.check_outs_after_end === 1 ? '1 later check-out moves' : `${data.check_outs_after_end} later check-outs move`} to this time.`
                : `Fill in if the net ended before ${closing ? 'now' : stayTime(data.ended_at, preferUtc)}.`),
          }, 320)}
        </Box>
      )}

      {/* ===== One answer for everyone: only with two or more people ===== */}
      {people.length > 1 && (
        <Box sx={{ mt: 2, display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' }}>
          {timeBox('Everyone checked out', everyone, setEveryone)}
          <Button
            variant="outlined" color="inherit" disabled={disabled || !everyone}
            onClick={() => setDrafts(applyToEveryone(people, drafts, everyone, preferUtc))}
          >
            Fill in
          </Button>
          <Button variant="outlined" color="inherit" disabled={disabled} onClick={useLastHeard}>
            Use last heard for all
          </Button>
        </Box>
      )}

      {/* ===== One block per person, one time box per stay ===== */}
      {people.map((person) => (
        <Box key={person.callsign} sx={{ mt: 2, pt: 1.5, borderTop: 1, borderColor: 'divider' }}>
          <Typography component="h3" variant="body1" sx={{ fontWeight: 600 }}>
            {person.callsign}
            {person.name && <Typography component="span" variant="body2" sx={{
              color: "text.secondary"
            }}> {person.name}</Typography>}
          </Typography>
          {person.stays.map((stay) => {
            const key = stayKey(stay);
            const draft = drafts[key] ?? EMPTY_DRAFT;
            const error = stayError(draft, stay, preferUtc);
            return (
              <Box key={key} sx={{ mt: 0.5, mb: 1 }}>
                <Typography variant="body2">
                  {stayLength(stay.seconds)}, from {stayTime(stay.started_at, preferUtc)}
                </Typography>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  Last heard {stayTime(stay.last_heard_at, preferUtc)}
                  {stay.last_heard_in === 'chat' ? ', in chat' : ', checking in'}
                </Typography>
                <Box sx={{ mt: 1, display: 'flex', flexWrap: 'wrap', columnGap: 1, rowGap: 0.5, alignItems: 'flex-start' }}>
                  {timeBox('Checked out', draft.whole ? '' : draft.time, (time) => change(key, { time }), {
                    disabled: disabled || draft.whole, error: !!error, helperText: error ?? undefined,
                    slotProps: { htmlInput: { 'aria-label': `${person.callsign} checked out` } },
                  })}
                  <Button
                    variant="outlined" color="inherit" disabled={disabled || draft.whole} sx={{ minHeight: 40 }}
                    onClick={() => change(key, { time: toTimeInput(stay.suggested_at, preferUtc) })}
                  >
                    Use last heard
                  </Button>
                  <FormControlLabel
                    sx={{ mr: 0 }}
                    control={(
                      <Checkbox checked={draft.whole} disabled={disabled}
                        onChange={(e) => change(key, { whole: e.target.checked })} />
                    )}
                    label="Here the whole time"
                  />
                </Box>
              </Box>
            );
          })}
        </Box>
      ))}
    </Box>
  );
};

export default LongStaysFields;
