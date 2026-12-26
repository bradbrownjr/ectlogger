import { Autocomplete, Checkbox, Chip, TextField } from '@mui/material';
import type { HTMLAttributes, Key } from 'react';
import type { CalloutPerson } from '../../../services/teamCallouts';
import { personLabel } from '../../../utils/tagBoard';

// ========== CHOOSE PEOPLE ==========
// Several team members by name or callsign, each option with its checkbox (DESIGN.md "Multi-Select Menus").
export default function PeoplePicker({ label, people, value, onChange, helperText, error }: {
  label: string;
  people: readonly CalloutPerson[];
  value: readonly number[];
  onChange: (ids: number[]) => void;
  helperText?: string;
  error?: boolean;
}) {
  return (
    <Autocomplete multiple disableCloseOnSelect options={people} value={people.filter((person) => value.includes(person.membership_id))}
      onChange={(_, chosen) => onChange(chosen.map((person) => person.membership_id))}
      getOptionLabel={personLabel} getOptionKey={(person) => person.membership_id}
      isOptionEqualToValue={(a, b) => a.membership_id === b.membership_id}
      renderValue={(chosen, tag) => chosen.map((person, index) => <Chip size="small" {...tag({ index })} key={person.membership_id} label={personLabel(person)} />)}
      renderOption={({ key, ...props }: HTMLAttributes<HTMLLIElement> & { key?: Key }, person, { selected }) =>
        <li key={key} {...props}><Checkbox checked={selected} sx={{ mr: 1 }} />{personLabel(person)}</li>}
      renderInput={(params) => <TextField {...params} label={label} helperText={helperText} error={error} />} />
  );
}
