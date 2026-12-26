import { useState } from 'react';
import { Checkbox, FormControlLabel, FormHelperText, MenuItem, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import SiteRadioEditor, { SharesField } from '../SiteRadioEditor';
import { SensitiveTextField } from '../../shared/Sensitive';
import { useManagementMutation } from '../manage/managementRequests';
import { teamLocationApi, type TeamLocation } from '../../../services/api';
import { changedFields } from '../../../utils/teamAgencies';
import { siteRadioProblem } from '../../../utils/siteRadio';
import {
  BACKUP_POWER_LABELS, BACKUP_POWERS, coordinatesHint, emptyLocationDraft, LOCATION_TYPES, LOCATION_TYPE_LABELS, locationDraftFrom, locationFields,
  locationNameProblem, type LocationDraft,
} from '../../../utils/teamLocations';

// ========== ADD OR EDIT A LOCATION ==========
// Team administrators only. The address, coordinates and notes are for team staff: members never receive them, so this
// form is the only place they are typed. The extra columns of an imported list are kept as they are and not edited here.
// A 409 (someone saved first) shows the stale message with Reload, as other Teams forms do.
export default function LocationDialog({ teamId, location, onClose, onSaved }: {
  teamId: number;
  /** The location to edit; absent to add one. */
  location?: TeamLocation;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [draft, setDraft] = useState<LocationDraft>(() => location ? locationDraftFrom(location) : emptyLocationDraft());
  const [touched, setTouched] = useState(false);
  const { busy, error, run } = useManagementMutation();
  const set = <K extends keyof LocationDraft>(key: K, value: LocationDraft[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const problem = locationNameProblem(draft.name);
  const radioProblem = siteRadioProblem(draft.radio);

  const submit = () => {
    setTouched(true);
    if (problem || radioProblem) return;
    void run('save', 'Could not save the location.', async () => {
      const fields = locationFields(draft);
      if (location) {
        await teamLocationApi.update(teamId, location.id, { version: location.version, ...changedFields(locationFields(locationDraftFrom(location)), fields) });
      } else {
        await teamLocationApi.add(teamId, fields);
      }
      onSaved();
      onClose();
    });
  };

  return (
    <MemberDialog title={location ? `Edit ${location.name}` : 'Add a location'} action={location ? 'Save' : 'Add'} busy={Boolean(busy)}
      error={error} onClose={onClose} onSubmit={submit} onReload={() => { onSaved(); onClose(); }} maxWidth="sm">
      <TextField label="Name" value={draft.name} onChange={(e) => set('name', e.target.value)} required autoFocus={!location} fullWidth
        error={touched && Boolean(problem)} helperText={touched && problem ? problem : 'For example Example County EOC'} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <TextField select label="Type" value={draft.location_type} onChange={(e) => set('location_type', e.target.value as LocationDraft['location_type'])} fullWidth
        helperText={draft.location_type === 'pod' ? 'POD means point of distribution.' : undefined}>
        {LOCATION_TYPES.map((type) => <MenuItem key={type} value={type}>{LOCATION_TYPE_LABELS[type]}</MenuItem>)}
      </TextField>
      {/* The address goes through SensitiveTextField, which hides it in Public mode. */}
      <SensitiveTextField kind="address" label="Address" value={draft.address} onChange={(e) => set('address', e.target.value)} fullWidth
        helperText="Only team staff see it" slotProps={{ htmlInput: { maxLength: 255 } }} />
      <TextField
        label="Coordinates or grid square"
        value={draft.coordinates}
        onChange={(e) => set('coordinates', e.target.value)}
        fullWidth
        helperText={coordinatesHint(draft.coordinates) || 'For example 43.1001, -70.2002 or FN43pc. Only team staff see it.'}
        slotProps={{
          htmlInput: { maxLength: 100 },
          formHelperText: { sx: coordinatesHint(draft.coordinates) ? { color: 'warning.main' } : undefined }
        }} />
      <TextField label="Note" value={draft.notes} onChange={(e) => set('notes', e.target.value)} fullWidth multiline minRows={2}
        helperText="Who holds the key, parking, which door to use. Only team staff see it." slotProps={{
        htmlInput: { maxLength: 4000 }
      }} />
      {/* ---------- Setting up a radio there ---------- */}
      <Typography variant="subtitle2" component="h3">Setting up a radio there</Typography>
      <TextField
        select
        label="Backup power"
        value={draft.backup_power}
        onChange={(e) => set('backup_power', e.target.value as LocationDraft['backup_power'])}
        fullWidth
        slotProps={{
          select: { displayEmpty: true },
          inputLabel: { shrink: true }
        }}>
        <MenuItem value=""><em>Not recorded</em></MenuItem>
        {BACKUP_POWERS.map((power) => <MenuItem key={power} value={power}>{BACKUP_POWER_LABELS[power]}</MenuItem>)}
      </TextField>
      <TextField label="Best spot for a radio" value={draft.radio_position} onChange={(e) => set('radio_position', e.target.value)} fullWidth multiline slotProps={{
        htmlInput: { maxLength: 1000 }
      }} />
      <TextField label="Antenna" value={draft.antenna_options} onChange={(e) => set('antenna_options', e.target.value)} fullWidth multiline
        helperText="One already up, or where one can go and how the coax gets in" slotProps={{
        htmlInput: { maxLength: 1000 }
      }} />
      <TextField label="Radio there now" value={draft.installed_radio} onChange={(e) => set('installed_radio', e.target.value)} fullWidth multiline
        helperText="Only team staff see these" slotProps={{
        htmlInput: { maxLength: 1000 }
      }} />
      {/* ---------- What works by radio from there ---------- */}
      <SiteRadioEditor value={draft.radio} onChange={(radio) => set('radio', radio)} disabled={Boolean(busy)} />
      <SharesField value={draft.shares_station} onChange={(value) => set('shares_station', value)} />
      {/* An EOC's lines go on the county sheet (backend app/teams/site_radio.py). */}
      {draft.location_type === 'eoc' && <FormHelperText>{draft.is_supported
        ? 'A linked section sees what works here, the backup power and SHARES on your county sheet. Turn that off on Manage, under Section.'
        : 'A linked section sees an EOC only when the team supports it.'}</FormHelperText>}
      <div>
        <FormControlLabel control={<Checkbox checked={draft.is_supported} onChange={(e) => set('is_supported', e.target.checked)} />}
          label="The team supports this location" />
        <FormHelperText sx={{ mt: -0.5, ml: 4 }}>Members see only the locations you mark supported: the name, type and what works by radio.</FormHelperText>
      </div>
    </MemberDialog>
  );
}
