import { useState } from 'react';
import { Button, MenuItem, TextField } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import RadioFields from '../../shared/RadioFields';
import { teamCoverageApi, type CoverageEntry, type CoverageResult, type TeamLocationChoice } from '../../../services/api';
import { radioDraftFrom, radioPayload } from '../../../utils/radioSetup';
import { todayInput } from '../../../utils/teamOwnership';
import { RESULT_LABELS, RESULTS } from '../../../utils/teamCoverage';

const OTHER = 'other';

// ========== A RESULT TYPED IN: from an older report, or a test made without a net ==========
// Team administrators only. What a net recorded is corrected on the net, never here.
export default function ResultDialog({ teamId, entry, locations, onClose, onSaved }: {
  teamId: number;
  /** The result to correct; absent to add one. */
  entry?: CoverageEntry;
  locations: Pick<TeamLocationChoice, 'id' | 'name'>[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [from, setFrom] = useState<number | ''>(entry?.from_location_id ?? '');
  const [to, setTo] = useState<number | typeof OTHER | ''>(entry ? entry.to_location_id ?? OTHER : '');
  const [toText, setToText] = useState(entry?.to_text ?? '');
  const [result, setResult] = useState<CoverageResult>(entry?.result ?? 'two_way');
  const [channel, setChannel] = useState(entry?.channel ?? '');
  const [testedOn, setTestedOn] = useState(entry?.tested_on ?? '');
  const [source, setSource] = useState(entry?.source ?? '');
  const [note, setNote] = useState(entry?.note ?? '');
  const [radio, setRadio] = useState(() => radioDraftFrom(entry ?? {}));
  const { busy, error, run } = useManagementMutation();
  const ready = from !== '' && testedOn !== '' && (to === OTHER ? toText.trim() !== '' : to !== '');

  const submit = () => void run('save', 'Could not save the result.', async () => {
    const data = {
      from_location_id: from as number, to_location_id: to === OTHER ? null : to as number, to_text: to === OTHER ? toText.trim() : null,
      result, channel: channel.trim() || null, tested_on: testedOn, source: source.trim() || null, note: note.trim() || null, ...radioPayload(radio),
    };
    if (entry) await teamCoverageApi.update(teamId, entry.id, { ...data, version: entry.version });
    else await teamCoverageApi.add(teamId, data);
    onSaved();
    onClose();
  });
  const remove = () => void run('remove', 'Could not remove the result.', async () => {
    await teamCoverageApi.remove(teamId, (entry as CoverageEntry).id, (entry as CoverageEntry).version);
    onSaved();
    onClose();
  });

  return (
    <MemberDialog title={entry ? 'Edit a result' : 'Add a result'} action={entry ? 'Save' : 'Add'} busy={Boolean(busy)} error={error} disabled={!ready}
      onClose={onClose} onSubmit={submit} onReload={() => { onSaved(); onClose(); }} maxWidth="sm">
      <TextField select required label="Location" value={from} onChange={(e) => setFrom(Number(e.target.value))} fullWidth>
        {locations.map((l) => <MenuItem key={l.id} value={l.id}>{l.name}</MenuItem>)}
      </TextField>
      <TextField select required label="Other end" value={to} onChange={(e) => setTo(e.target.value === OTHER ? OTHER : Number(e.target.value))} fullWidth>
        {locations.filter((l) => l.id !== from).map((l) => <MenuItem key={l.id} value={l.id}>{l.name}</MenuItem>)}
        <MenuItem value={OTHER}>A station or place not on the list</MenuItem>
      </TextField>
      {to === OTHER && <TextField required label="Who was at the other end" value={toText} onChange={(e) => setToText(e.target.value)} fullWidth
        helperText="A callsign, a repeater or a place" slotProps={{
        htmlInput: { maxLength: 100 }
      }} />}
      <TextField select required label="Result" value={result} onChange={(e) => setResult(e.target.value as CoverageResult)} fullWidth helperText="From the first location's end">
        {RESULTS.map((r) => <MenuItem key={r} value={r}>{RESULT_LABELS[r]}</MenuItem>)}
      </TextField>
      <TextField
        label="Channel"
        placeholder="146.52 simplex"
        value={channel}
        onChange={(e) => setChannel(e.target.value)}
        fullWidth
        slotProps={{
          htmlInput: { maxLength: 100 },
          inputLabel: { shrink: true }
        }} />
      <TextField
        required
        type="date"
        label="Date tested"
        value={testedOn}
        onChange={(e) => setTestedOn(e.target.value)}
        fullWidth
        slotProps={{
          htmlInput: { max: todayInput() },
          inputLabel: { shrink: true }
        }} />
      <TextField
        label="Where this came from"
        placeholder="2024 SET report"
        value={source}
        onChange={(e) => setSource(e.target.value)}
        fullWidth
        slotProps={{
          htmlInput: { maxLength: 200 },
          inputLabel: { shrink: true }
        }} />
      <RadioFields value={radio} onChange={setRadio} />
      <TextField label="Note" value={note} onChange={(e) => setNote(e.target.value)} fullWidth multiline minRows={2} helperText="Only team staff see it" slotProps={{
        htmlInput: { maxLength: 1000 }
      }} />
      {entry && <Button color="error" sx={{ alignSelf: 'flex-start', minHeight: 44 }} disabled={Boolean(busy)} onClick={remove}>Remove this result</Button>}
    </MemberDialog>
  );
}
