import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Alert, Button, Checkbox, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, ListItemText, MenuItem, Stack, TextField, Typography } from '@mui/material';
import { teamApi } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { PROGRAMS } from '../../utils/teams';

export default function StartTeamDialog({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [kind, setKind] = useState<'team' | 'section'>('team');
  const [country, setCountry] = useState('');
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
      const response = await teamApi.create({ name: name.trim(), kind, country: country.trim().toUpperCase() || null, region: region.trim() || null, description: description.trim() || null, programs });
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
            <TextField select label="Kind" value={kind} onChange={(event) => setKind(event.target.value as 'team' | 'section')} helperText="A section team is a team that county or district teams report to.">
              <MenuItem value="team">Team</MenuItem><MenuItem value="section">Section team</MenuItem>
            </TextField>
            <TextField label="Country" value={country} onChange={(event) => setCountry(event.target.value.toUpperCase())} inputProps={{ maxLength: 2, pattern: '[A-Za-z]{2}' }} helperText="Two-letter country code" />
            <TextField label="Region" value={region} onChange={(event) => setRegion(event.target.value)} inputProps={{ maxLength: 100 }} />
            <TextField select label="Programs" value={programs} onChange={(event) => { const value = event.target.value; setPrograms(typeof value === 'string' ? value.split(',') : value); }} SelectProps={{ multiple: true, renderValue: (selected) => (selected as string[]).map((code) => PROGRAMS[code] ?? code).join(', ') }}>
              {/* A multi-select shows a checkbox on each option (DESIGN.md Multi-Select Menus). */}
              {Object.entries(PROGRAMS).map(([code, label]) => <MenuItem key={code} value={code}><Checkbox size="small" checked={programs.includes(code)} sx={{ p: 0, mr: 1.5 }} /><ListItemText primary={label} /></MenuItem>)}
            </TextField>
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

