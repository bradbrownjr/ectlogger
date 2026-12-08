import { useRef, useState } from 'react';
import { Alert, Checkbox, FormControl, InputLabel, ListItemText, MenuItem, Select, TextField } from '@mui/material';
import { teamApi, type TeamDisposition, type TeamMemberCreate, type TeamStage, type TeamUnitResponse } from '../../services/api';
import { DISPOSITION_LABELS, memberError, STAGE_LABELS } from '../../utils/teams';
import ContactValue from './ContactValue';
import MemberDialog from './MemberDialog';
import { MemberDateField, MemberSelect } from './MemberFields';

export default function AddMemberDialog({ teamId, units, requireUnit, unitError, onClose, onCreated }: {
  teamId: number;
  units: TeamUnitResponse[];
  requireUnit: boolean;
  unitError: string;
  onClose: () => void;
  onCreated: (id: number) => void;
}) {
  const [draft, setDraft] = useState<TeamMemberCreate>({ stage: 'interested', units: [] });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const submitting = useRef(false);
  const historical = draft.stage === 'historical';
  const hasName = Boolean(draft.first_name?.trim() || draft.last_name?.trim());
  const disabled = !hasName || (requireUnit && !draft.units?.length)
    || (historical && (!draft.historical_disposition || !draft.historical_on));

  const save = async () => {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError('');
    try {
      const { data } = await teamApi.createMember(teamId, {
        ...draft,
        first_name: draft.first_name?.trim() || null,
        last_name: draft.last_name?.trim() || null,
        historical_disposition: historical ? draft.historical_disposition : undefined,
        historical_on: historical ? draft.historical_on : undefined,
      });
      onCreated(data.id);
    } catch (err) {
      setError(memberError(err, 'Could not add the member.').message);
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  };

  const field = (key: 'first_name' | 'last_name' | 'callsign' | 'email' | 'phone_cell' | 'phone_home',
    label: string, maxLength: number, type = 'text') => (
    <TextField fullWidth label={label} type={type} value={draft[key] ?? ''} disabled={busy}
      inputProps={{ maxLength }} onChange={(event) => setDraft({ ...draft, [key]: event.target.value || null })} />
  );

  return <MemberDialog title="Add member" action="Add member" onClose={onClose} onSubmit={save}
    busy={busy} error={error} disabled={disabled}>
    {field('first_name', 'First name', 100)}
    {field('last_name', 'Last name', 100)}
    {!hasName && <Alert severity="info">Enter a first or last name.</Alert>}
    {field('callsign', 'Callsign', 50)}
    <ContactValue>{field('email', 'Email', 255, 'email')}</ContactValue>
    <ContactValue>{field('phone_cell', 'Cell phone', 40, 'tel')}</ContactValue>
    <ContactValue>{field('phone_home', 'Home phone', 40, 'tel')}</ContactValue>
    <MemberSelect label="Stage" choices={STAGE_LABELS} value={draft.stage} disabled={busy}
      onChange={(event) => setDraft({ ...draft, stage: event.target.value as TeamStage })} />
    {/* Historical records require both details at creation. */}
    {historical && <>
      <MemberSelect label="Historical disposition" choices={DISPOSITION_LABELS} value={draft.historical_disposition ?? ''}
        disabled={busy} required onChange={(event) => setDraft({ ...draft, historical_disposition: event.target.value as TeamDisposition })} />
      <MemberDateField label="Historical date" value={draft.historical_on ?? ''} disabled={busy} required
        onChange={(event) => setDraft({ ...draft, historical_on: event.target.value })} />
    </>}
    {unitError && <Alert severity="error">{unitError}</Alert>}
    {/* A unit-scoped manager must pick a unit, and the page offers only the units their grant covers. */}
    {requireUnit && units.length === 0 && !unitError && <Alert severity="warning">Your access covers no active units, so you cannot add a member.</Alert>}
    {units.length > 0 && <FormControl fullWidth required={requireUnit} disabled={busy}>
      <InputLabel id="new-member-units-label">Units</InputLabel>
      <Select multiple labelId="new-member-units-label" label="Units" value={draft.units ?? []}
        renderValue={(selected) => units.filter((unit) => selected.includes(unit.id)).map((unit) => unit.name).join(', ')}
        onChange={(event) => {
          const values = event.target.value;
          setDraft({ ...draft, units: typeof values === 'string' ? values.split(',').map(Number) : values });
        }}>
        {/* A checkbox beside each option shows what is selected. */}
        {units.map((unit) => <MenuItem key={unit.id} value={unit.id}>
          <Checkbox size="small" checked={(draft.units ?? []).includes(unit.id)} sx={{ p: 0, mr: 1.5 }} />
          <ListItemText primary={unit.name} />
        </MenuItem>)}
      </Select>
    </FormControl>}
  </MemberDialog>;
}
