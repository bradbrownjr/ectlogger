import { Autocomplete, MenuItem, TextField } from '@mui/material';
import { countryName, countryOptions, regionAfterCountryChange, regionChoices, type CountryOption } from '../../utils/teamPlaces';

const OPTIONS = countryOptions();

// ========== COUNTRY AND REGION ==========
// Country is a list of countries. Region is a list of states or provinces for the US and Canada,
// and free text for everywhere else. Shared by Start a team and the team's own details.
export default function CountryRegionFields({ country, region, onChange, disabled }: {
  country: string;
  region: string;
  onChange: (next: { country: string; region: string }) => void;
  disabled?: boolean;
}) {
  const choices = regionChoices(country);
  const selected: CountryOption | null = country ? { code: country, name: countryName(country) } : null;
  return (
    <>
      <Autocomplete<CountryOption> options={OPTIONS} value={selected} disabled={disabled} fullWidth
        getOptionLabel={(option) => option.name} isOptionEqualToValue={(a, b) => a.code === b.code}
        onChange={(_, option) => {
          const next = option?.code ?? '';
          onChange({ country: next, region: regionAfterCountryChange(next, region) });
        }}
        renderInput={(params) => <TextField {...params} label="Country" />} />
      {choices ? (
        // A region saved before this list (free text) stays selectable, so opening and saving does not erase it.
        <TextField select label="Region" value={region} fullWidth disabled={disabled}
          onChange={(event) => onChange({ country, region: event.target.value })}>
          <MenuItem value="">None</MenuItem>
          {region && !choices.includes(region) && <MenuItem value={region}>{region}</MenuItem>}
          {choices.map((name) => <MenuItem key={name} value={name}>{name}</MenuItem>)}
        </TextField>
      ) : (
        <TextField label="Region" value={region} fullWidth disabled={disabled} onChange={(event) => onChange({ country, region: event.target.value })}
          slotProps={{
            htmlInput: { maxLength: 100 }
          }} />
      )}
    </>
  );
}
