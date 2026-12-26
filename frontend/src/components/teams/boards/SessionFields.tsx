import { useEffect, useState } from 'react';
import { Alert, Autocomplete, Checkbox, TextField, Typography } from '@mui/material';
import { tagBoards, type Purpose, type SessionCourse, type TrainingSession } from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';
import { personLabel } from '../../../utils/tagBoard';
import { courseReference, creditCourseKey, sessionTrainers } from '../../../utils/trainingCredit';

export const emptySession: TrainingSession = { courses: [], trainers: [], trainer_ids: [] };

export function sessionInput(purposes: Purpose[], session: TrainingSession) {
  if (!purposes.includes('training')) return undefined;
  return {
    courses: session.courses.map(courseReference),
    trainer_ids: session.trainers.map(person => person.membership_id),
    trainer_name: session.trainer_name?.trim() || null,
    trainer_organization: session.trainer_organization?.trim() || null,
  };
}

// ========== TRAINING COURSES AND TRAINERS ==========
export function SessionFields({ team, purposes, initial, value, onChange }: {
  team: number; purposes: Purpose[]; initial?: TrainingSession | null; value: TrainingSession;
  onChange: (value: TrainingSession) => void;
}) {
  const enabled = purposes.includes('training');
  const [choices, setChoices] = useState<Pick<TrainingSession, 'courses' | 'trainers'>>();
  const [error, setError] = useState('');
  useEffect(() => {
    if (!enabled) return;
    let active = true;
    tagBoards(team).trainingOptions().then(({ data }) => {
      if (active) setChoices(data);
    }).catch(err => { if (active) setError(getErrorMessage(err, 'Could not load courses and trainers.')); });
    return () => { active = false; };
  }, [team, enabled]);

  // Explain what Save removes when the training purpose is cleared.
  if (!enabled) return initial ? <Alert severity="info">Saving will remove the training courses and trainers from this activity.</Alert> : null;
  const courses = choices?.courses ?? [];
  const trainers = choices?.trainers ?? [];
  // Keep a course or trainer already on the date selectable after it leaves the picker's list.
  const courseOptions = [...courses, ...value.courses.filter(course =>
    !courses.some(option => creditCourseKey(option) === creditCourseKey(course)))];
  const trainerOptions = [...trainers, ...value.trainers.filter(trainer =>
    !trainers.some(option => option.membership_id === trainer.membership_id))];
  return (
    <>
      {error && <Alert severity="error">{error}</Alert>}
      <Autocomplete<SessionCourse, true, false, false> multiple disableCloseOnSelect options={courseOptions} value={value.courses}
        onChange={(_, selected) => onChange({ ...value, courses: selected })}
        getOptionKey={creditCourseKey} getOptionLabel={option => option.name}
        isOptionEqualToValue={(left, right) => creditCourseKey(left) === creditCourseKey(right)}
        renderOption={(props, option, { selected }) => {
          const { key, ...item } = props;
          return <li key={key} {...item}><Checkbox checked={selected} tabIndex={-1} disableRipple />{option.name}</li>;
        }}
        renderInput={params => <TextField {...params} label="Courses" />} />
      <Autocomplete multiple disableCloseOnSelect options={trainerOptions} value={value.trainers}
        onChange={(_, selected) => onChange({ ...value, trainers: selected })}
        getOptionKey={person => person.membership_id} getOptionLabel={personLabel}
        isOptionEqualToValue={(left, right) => left.membership_id === right.membership_id}
        renderOption={(props, person, { selected }) => {
          const { key, ...item } = props;
          return <li key={key} {...item}><Checkbox checked={selected} tabIndex={-1} disableRipple />{personLabel(person)}</li>;
        }}
        renderInput={params => <TextField {...params} label="Member trainers" />} />
      <TextField label="Outside trainer" value={value.trainer_name ?? ''} onChange={event => onChange({ ...value, trainer_name: event.target.value })}
        slotProps={{
          htmlInput: { maxLength: 200 }
        }} />
      <TextField label="Outside trainer’s organization" value={value.trainer_organization ?? ''} onChange={event => onChange({ ...value, trainer_organization: event.target.value })}
        slotProps={{
          htmlInput: { maxLength: 200 }
        }} />
    </>
  );
}

export function SessionDetails({ session }: { session?: TrainingSession | null }) {
  if (!session) return null;
  const trainers = sessionTrainers(session);
  return <>
    {/* A line each: course titles have commas in them. */}
    {session.courses.map(course => <Typography key={creditCourseKey(course)} variant="body2">{course.name}</Typography>)}
    {trainers && <Typography variant="body2">Trainer: {trainers}</Typography>}
  </>;
}
