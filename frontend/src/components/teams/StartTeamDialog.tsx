import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Alert, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Stack, TextField, Typography } from '@mui/material';
import { teamApi } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import TeamProgramsField from './TeamProgramsField';
import CountryRegionFields from './CountryRegionFields';
import { DEFAULT_COUNTRY, countryValue } from '../../utils/teamPlaces';

export default function StartTeamDialog({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [kind, setKind] = useState<'team' | 'section'>('team');
  const [country, setCountry] = useState(DEFAULT_COUNTRY);
  const [region, setRegion] = useState('');
  const [description, setDescription] = useState('');
  const [programs, setPrograms] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim() || saving) return;
    setSaving(true);
    setError('');
    try {
      const response = await teamApi.create({ timezone: Intl.DateTimeFormat().resolvedOptions().timeZone, name: name.trim(), kind, country: countryValue(country), region: region.trim() || null, description: description.trim() || null, programs });
      navigate(`/teams/${response.data.id}`);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not start the team.'));
      setSaving(false);
    }
  };

  return (
    <Dialog open onClose={saving ? undefined : onClose} fullWidth maxWidth="xs" aria-labelledby="teams-start-title">
      <form onSubmit={save}>
        <DialogTitle id="teams-start-title">Start a team</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            {error && <Alert severity="error">{error}</Alert>}
            <TextField label="Team name" required value={name} onChange={(event) => setName(event.target.value)} inputProps={{ maxLength: 200 }} autoFocus />
            <TextField select label="Type" value={kind} onChange={(event) => setKind(event.target.value as 'team' | 'section')} helperText="A section team is a team that county or district teams report to.">
              <MenuItem value="team">Team</MenuItem><MenuItem value="section">Section team</MenuItem>
            </TextField>
            <CountryRegionFields country={country} region={region} disabled={saving} onChange={(next) => { setCountry(next.country); setRegion(next.region); }} />
            <TeamProgramsField programs={programs} onChange={setPrograms} />
            <TextField label="Description" multiline minRows={3} value={description} onChange={(event) => setDescription(event.target.value)} />
            <Typography variant="body2" color="text.secondary">A new team is not listed until its team administrator chooses to list it.</Typography>
          </Stack>
        </DialogContent>
        <DialogActions sx={{ flexWrap: 'wrap' }}>
          <Button variant="outlined" color="inherit" onClick={onClose} disabled={saving} sx={{ minHeight: 44 }}>Cancel</Button>
          <Button type="submit" variant="contained" disabled={saving || !name.trim()} startIcon={saving ? <CircularProgress size={20} /> : undefined} sx={{ minHeight: 44 }}>Save</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

