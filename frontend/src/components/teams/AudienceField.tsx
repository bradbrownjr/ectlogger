import { FormControl, FormControlLabel, FormLabel, Radio, RadioGroup, Typography } from '@mui/material';
import type { AudienceInput, AudienceKind, CalloutOptions } from '../../services/teamCallouts';
import type { MemberGroup } from '../../services/teamIncidents';
import { chosenIds, leftOutText } from '../../utils/callouts';
import PeoplePicker from './callouts/PeoplePicker';
import GroupsField from './GroupsField';

// ========== WHO A DEPLOYMENT OR AN ANNOUNCEMENT GOES TO ==========
export interface Audience {
  /** 'same' keeps the people already on a deployment. */
  audience: AudienceKind | 'same' | '';
  groups: MemberGroup[]; units: number[]; people: number[];
}
export const NO_AUDIENCE: Audience = { audience: '', groups: [], units: [], people: [] };

export const audienceInput = ({ audience: kind, groups, units, people }: Audience): AudienceInput | null => kind === 'same' || kind === '' ? null
  : { kind, groups: kind === 'units' ? groups : [], unit_ids: kind === 'units' ? units : [], membership_ids: kind === 'people' ? people : [] };
/** Who that is now. Undefined until somebody chooses, or for the people already on it. */
export const audienceIds = (options: CalloutOptions | undefined, { audience, groups, units, people }: Audience) =>
  options && audience && audience !== 'same' ? chosenIds(options, audience, units, people, groups) : undefined;

export default function AudienceField({ options, value, already, error, note, onChange }: {
  options: CalloutOptions; value: Audience; already?: number; error?: boolean; note: string; onChange: (change: Partial<Audience>) => void;
}) {
  const chosen = audienceIds(options, value);
  const kinds = options.county_leaders ? 'Kinds of member, county leaders or units' : options.whole_team ? 'Kinds of member or units' : 'Units';
  return <>
    <FormControl required error={error}>
      <FormLabel>Who it goes to</FormLabel>
      <RadioGroup value={value.audience} onChange={(e) => onChange({ audience: e.target.value as Audience['audience'] })}>
        {already !== undefined && <FormControlLabel value="same" control={<Radio />} label={`The ${already} already on it`} sx={{ minHeight: 44 }} />}
        {options.whole_team && <FormControlLabel value="team" control={<Radio />} label="The whole team" sx={{ minHeight: 44 }} />}
        {(options.whole_team || options.units.length > 0) && <FormControlLabel value="units" control={<Radio />} label={kinds} sx={{ minHeight: 44 }} />}
        <FormControlLabel value="people" control={<Radio />} label="People you pick" sx={{ minHeight: 44 }} />
      </RadioGroup>
    </FormControl>
    {value.audience === 'units' && <GroupsField label="Kinds of member" wholeTeam={options.whole_team} groups={value.groups} unitIds={value.units} units={options.units}
      countyLeaders={options.county_leaders} onChange={({ groups, unitIds }) => onChange({ groups, units: unitIds })} />}
    {value.audience === 'people' && <PeoplePicker label="People" people={options.people} value={value.people} onChange={(people) => onChange({ people })} />}
    {chosen && <Typography variant="body2">{chosen.length === 1 ? '1 person' : `${chosen.length} people`}. {note}</Typography>}
    {/* Whoever it never goes to, so the number above can be checked against the roster. */}
    {value.audience === 'team' && leftOutText(options.left_out) && <Typography variant="body2" sx={{ color: 'text.secondary' }}>Not included: {leftOutText(options.left_out)}.</Typography>}
  </>;
}
