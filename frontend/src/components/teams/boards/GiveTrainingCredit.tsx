import { useEffect, useState } from 'react';
import { Checkbox, FormControl, FormControlLabel, FormGroup, FormLabel, Typography } from '@mui/material';
import { tagBoards, type CreditOptions } from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';
import { personLabel } from '../../../utils/tagBoard';
import { courseReference, creditCourseKey, defaultCredit } from '../../../utils/trainingCredit';
import MemberDialog from '../MemberDialog';
import { stripedRows } from '../manage/ManagementControls';

function toggle<T>(values: T[], value: T, checked: boolean): T[] {
  return checked ? [...values, value] : values.filter(item => item !== value);
}

export default function GiveTrainingCredit({ team, board, close, done }: {
  team: number; board: number; close: () => void; done: () => void;
}) {
  const [options, setOptions] = useState<CreditOptions>();
  const [selected, setSelected] = useState({ people: [] as number[], courses: [] as string[] });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    tagBoards(team).creditOptions(board).then(({ data }) => {
      if (active) {
        setOptions(data);
        setSelected(defaultCredit(data));
      }
    }).catch(err => { if (active) setError(getErrorMessage(err, 'Could not load training credit.')); });
    return () => { active = false; };
  }, [team, board]);

  const submit = async () => {
    if (!options) return;
    setBusy(true);
    setError('');
    try {
      await tagBoards(team).giveCredit(board, {
        courses: options.courses.filter(course => selected.courses.includes(creditCourseKey(course))).map(courseReference),
        membership_ids: selected.people,
      });
      done();
    } catch (err) {
      setError(getErrorMessage(err, 'Could not give training credit.'));
    } finally {
      setBusy(false);
    }
  };

  return <MemberDialog title="Give training credit" action="Give credit" maxWidth="sm" busy={busy} error={error}
    disabled={!selected.people.length || !selected.courses.length} onClose={close} onSubmit={submit}>
    {/* Courses taught on this date. */}
    {options && <FormControl component="fieldset">
      <FormLabel component="legend">Courses</FormLabel>
      {options.courses.length === 0 && <Typography>Add courses to this activity before giving credit.</Typography>}
      <FormGroup sx={stripedRows}>{options.courses.map(course => {
        const key = creditCourseKey(course);
        return <FormControlLabel key={key} label={course.name} sx={{ m: 0 }}
          control={<Checkbox checked={selected.courses.includes(key)}
            onChange={(_, checked) => setSelected(current => ({ ...current, courses: toggle(current.courses, key, checked) }))} />} />;
      })}</FormGroup>
    </FormControl>}
    {/* Waiting self sign-ins appear here until someone confirms them on the board. */}
    {options && <FormControl component="fieldset">
      <FormLabel component="legend">People</FormLabel>
      {options.people.length === 0 && <Typography>There are no people you can give credit to.</Typography>}
      <FormGroup sx={stripedRows}>{options.people.map(person => <FormControlLabel key={person.membership_id} sx={{ m: 0 }}
        label={`${personLabel(person)}${person.taught ? ' · Trainer' : ''}${person.confirmed ? '' : ' · Not confirmed yet'}`}
        control={<Checkbox checked={selected.people.includes(person.membership_id)} disabled={!person.confirmed}
          onChange={(_, checked) => setSelected(current => ({
            ...current, people: toggle(current.people, person.membership_id, checked),
          }))} />} />)}</FormGroup>
    </FormControl>}
  </MemberDialog>;
}
