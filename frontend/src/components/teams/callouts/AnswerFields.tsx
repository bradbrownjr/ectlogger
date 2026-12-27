import { FormControl, FormControlLabel, FormLabel, Radio, RadioGroup, Stack, TextField, Typography } from '@mui/material';
import { ANSWERS, ANSWER_ORDER, zoneNote, type AnswerDraft } from '../../../utils/callouts';
import type { CalloutAnswerKind } from '../../../services/teamCallouts';

// ========== AN ANSWER ==========
// The same choices for a member answering and for staff writing down what they heard. Times show for Available only.
export default function AnswerFields({ draft, onChange, zone, own, none }: {
  draft: AnswerDraft;
  onChange: (draft: AnswerDraft) => void;
  zone: string;
  /** The member's own words ("I'm available") and what each means for them. */
  own?: boolean;
  /** Offers "No answer", for a call that got none. */
  none?: boolean;
}) {
  const kind = draft.answer;
  return (
    <Stack spacing={2}>
      <FormControl>
        <FormLabel>{own ? 'Your answer' : 'Their answer'}</FormLabel>
        <RadioGroup value={kind} onChange={(e) => onChange({ ...draft, answer: e.target.value as CalloutAnswerKind | '' })}>
          {none && <FormControlLabel value="" control={<Radio />} label="No answer given" sx={{ minHeight: 44 }} />}
          {ANSWER_ORDER.map((value) => <FormControlLabel key={value} value={value} control={<Radio />} label={own ? ANSWERS[value].own : ANSWERS[value].label} sx={{ minHeight: 44 }} />)}
        </RadioGroup>
        {own && kind && ANSWERS[kind].means && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{ANSWERS[kind].means}</Typography>}
      </FormControl>
      {kind === 'available' && <>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField label="From (optional)" type="datetime-local" value={draft.from} fullWidth onChange={(e) => onChange({ ...draft, from: e.target.value })} slotProps={{
            inputLabel: { shrink: true }
          }} />
          <TextField label="Until (optional)" type="datetime-local" value={draft.until} fullWidth onChange={(e) => onChange({ ...draft, until: e.target.value })} slotProps={{
            inputLabel: { shrink: true }
          }} />
        </Stack>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{zoneNote(zone)}</Typography>
      </>}
      {kind && <TextField label={own ? 'Note (optional)' : 'Note on their answer (optional)'} value={draft.note} fullWidth multiline helperText={own ? "Only you and your team's staff see it." : 'Staff only. They are not shown it.'}
        onChange={(e) => onChange({ ...draft, note: e.target.value })} slotProps={{
        htmlInput: { maxLength: 1000 }
      }} />}
    </Stack>
  );
}
