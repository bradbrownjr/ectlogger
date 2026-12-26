import { useEffect, useState } from 'react';
import {
  Box, Button, Checkbox, CircularProgress, FormControlLabel, FormGroup, FormLabel, ListItemText, MenuItem, Switch, TextField, Typography,
} from '@mui/material';
import MemberDialog from '../MemberDialog';
import { exercisesApi, type ExerciseEditor, type ExerciseKind, type ExerciseMode, type ExerciseType } from '../../../services/teamExercises';
import { getErrorMessage } from '../../../utils/apiErrors';
import { exerciseModes, exerciseTypes, typeLabel } from '../../../utils/exercises';

const number = (text: string) => text.trim() === '' ? null : Number(text);

// ========== WHAT AN EXERCISE ADDS TO A DATE, AN ACTIVITY OR A NET ==========
// Opened from the Exercises page, an activity, or a planned one. Everything is optional.
export default function ExerciseDialog({ team, kind, id, name, dismiss, done }: {
  team: number; kind: ExerciseKind; id: number; name: string; dismiss: () => void; done: () => void;
}) {
  const [data, setData] = useState<ExerciseEditor>();
  const [goal, setGoal] = useState('');
  const [passed, setPassed] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    exercisesApi(team).read(kind, id).then(({ data: next }) => {
      if (!active) return;
      setData(next);
      setGoal(next.message_goal?.toString() ?? '');
      setPassed(next.messages_passed?.toString() ?? '');
    }).catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load the exercise details.')); });
    return () => { active = false; };
  }, [team, kind, id]);
  const change = (fields: Partial<ExerciseEditor>) => setData((current) => current && { ...current, ...fields });

  const submit = async () => {
    if (!data) return;
    setBusy(true);
    setError('');
    try {
      const { exercise_type, modes, counts_as_exercise, version } = data;
      await exercisesApi(team).save(kind, id, {
        exercise_type, modes, counts_as_exercise, version, message_goal: number(goal), messages_passed: number(passed) });
      done();
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save the exercise details.'));
      setBusy(false);
    }
  };
  const countBox = { type: 'number', size: 'small', disabled: busy, slotProps: { htmlInput: { min: 0, max: 1000000, step: 1 } }, sx: { flex: '1 1 130px' } } as const;

  return (
    <MemberDialog title="Exercise details" action="Save" busy={busy} disabled={!data} error={error} onClose={dismiss} onSubmit={() => void submit()}>
      <Typography>{name}</Typography>
      {!data && !error && <CircularProgress aria-label="Loading exercise details" />}
      {data && <>
        {/* Shows when its kind and purposes don't already make it one, such as Field Day. */}
        {data.may_mark && <FormControlLabel label="Counts as an exercise" sx={{ minHeight: 44 }}
          control={<Switch checked={data.counts_as_exercise} disabled={busy} onChange={(_, value) => change({ counts_as_exercise: value })} />} />}
        <TextField select size="small" label="Type" value={data.exercise_type ?? ''} disabled={busy}
          onChange={(event) => change({ exercise_type: (event.target.value || null) as ExerciseType | null })}
          helperText={data.exercise_type ? exerciseTypes[data.exercise_type].about : undefined}
          slotProps={{
            select: { renderValue: (value) => typeLabel(value as ExerciseType) }
          }}>
          <MenuItem value="">None</MenuItem>
          {Object.entries(exerciseTypes).map(([type, { label, about }]) => <MenuItem key={type} value={type}>
            <ListItemText primary={label} secondary={about} slotProps={{
              secondary: { sx: { whiteSpace: 'normal' } }
            }} />
          </MenuItem>)}
        </TextField>
        <Box component="fieldset" sx={{ m: 0, p: 0, border: 0 }}>
          <FormLabel component="legend">How people take part</FormLabel>
          <FormGroup>
            {(Object.keys(exerciseModes) as ExerciseMode[]).map((mode) => <FormControlLabel key={mode} label={exerciseModes[mode]}
              control={<Checkbox checked={data.modes.includes(mode)} disabled={busy}
                onChange={(_, on) => change({ modes: (Object.keys(exerciseModes) as ExerciseMode[]).filter((item) => item === mode ? on : data.modes.includes(item)) })} />} />)}
          </FormGroup>
        </Box>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5 }}>
          <TextField {...countBox} label="Message goal" value={goal} onChange={(event) => setGoal(event.target.value)} />
          {/* A date still to come has no result. */}
          {kind !== 'planned' && <TextField {...countBox} label="Messages passed" value={passed} onChange={(event) => setPassed(event.target.value)} />}
        </Box>
        {/* A suggestion from its net. Nothing is filled in until it is chosen. */}
        {!!data.filed_messages && <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: 1 }}>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>Drill messages logged on the net: {data.filed_messages}</Typography>
          <Button size="small" disabled={busy || passed === String(data.filed_messages)} sx={{ minHeight: 44 }}
            onClick={() => setPassed(String(data.filed_messages))}>Use {data.filed_messages}</Button>
        </Box>}
      </>}
    </MemberDialog>
  );
}
