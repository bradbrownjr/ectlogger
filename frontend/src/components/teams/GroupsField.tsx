import type { HTMLAttributes, Key } from 'react';
import { Autocomplete, Checkbox, Chip, FormControl, FormControlLabel, FormGroup, FormLabel, Stack, TextField, Typography } from '@mui/material';
import type { TeamIdentity } from '../../services/api';
import type { MemberGroup } from '../../services/teamIncidents';
import { GROUPS, ISS_NOTE, MEMBER_GROUPS } from '../../utils/incidents';

// ========== WHICH MEMBERS TO NOTIFY ==========
// Kinds of member, units, or both, for a deployment and for an incident's
// reminders. Somebody in more than one is counted once.
export default function GroupsField({ label, groups, unitIds, units, wholeTeam, onChange }: {
  label: string;
  groups: MemberGroup[];
  unitIds: number[];
  units: readonly TeamIdentity[];
  /** Kinds of member reach across the team, so only somebody who may notify all of it is offered them. */
  wholeTeam: boolean;
  onChange: (next: { groups: MemberGroup[]; unitIds: number[] }) => void;
}) {
  return <Stack spacing={2}>
    {wholeTeam && <FormControl component="fieldset">
      <FormLabel component="legend">{label}</FormLabel>
      <FormGroup row>{GROUPS.map((group) => <FormControlLabel key={group} sx={{ minHeight: 44 }} label={MEMBER_GROUPS[group]}
        control={<Checkbox checked={groups.includes(group)}
          onChange={(_, on) => onChange({ unitIds, groups: GROUPS.filter((item) => item === group ? on : groups.includes(item)) })} />} />)}</FormGroup>
      <Typography variant="body2" sx={{ color: 'text.secondary' }}>{ISS_NOTE}</Typography>
    </FormControl>}
    {units.length > 0 && <Autocomplete multiple disableCloseOnSelect options={[...units]} value={units.filter((unit) => unitIds.includes(unit.id))}
      getOptionLabel={(unit) => unit.name} getOptionKey={(unit) => unit.id} isOptionEqualToValue={(a, b) => a.id === b.id}
      onChange={(_, next) => onChange({ groups, unitIds: next.map((unit) => unit.id) })}
      renderValue={(chosen, tag) => chosen.map((unit, index) => <Chip size="small" {...tag({ index })} key={unit.id} label={unit.name} />)}
      renderOption={({ key, ...props }: HTMLAttributes<HTMLLIElement> & { key?: Key }, unit, { selected }) => <li key={key} {...props}><Checkbox checked={selected} sx={{ mr: 1 }} />{unit.name}</li>}
      renderInput={(params) => <TextField {...params} label="Units" helperText="Each includes the units under it" />} />}
  </Stack>;
}
