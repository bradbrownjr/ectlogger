import { Alert, Box, Button, MenuItem, Stack, TextField } from '@mui/material';
import type { PostOffice, PostOfficeKind } from '../../../services/teamPostOffices';
import { emptyPostOffice, MAX_POST_OFFICES, movePostOffice, POST_OFFICE_KINDS, postOfficeProblem } from '../../../utils/postOffices';

const target = { minHeight: 44, minWidth: 44 };
const textFields = [
  ['reach', 'Frequency and mode'], ['place', 'Place'], ['check', 'When checked'], ['no_internet_by', 'Confirmed by'],
] as const;
const dateFields = [['no_internet_on', 'Confirmed without internet on'], ['tested_on', 'Tested on']] as const;

// ========== EDIT AN ORDERED LIST ==========
// The parent owns the draft and saves it with the rest of its form.
export default function PostOfficeEditor({ nodes, onChange, disabled }: {
  nodes: PostOffice[];
  onChange: (nodes: PostOffice[]) => void;
  disabled?: boolean;
}) {
  const update = (index: number, change: Partial<PostOffice>) =>
    onChange(nodes.map((node, i) => i === index ? { ...node, ...change } : node));
  const problem = postOfficeProblem(nodes);
  return <Stack spacing={2} sx={{ minWidth: 0 }}>
    {nodes.map((node, index) => <Box key={index} component="fieldset" disabled={disabled} sx={{
      m: 0, p: { xs: 1.5, sm: 2 }, minWidth: 0, border: 1, borderColor: 'divider', borderRadius: 1,
    }}>
      <Box component="legend" sx={{ px: 0.5, typography: 'body2' }}>Node {index + 1}</Box>
      <Box sx={{
        display: 'grid', gap: 2, gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(2, minmax(0, 1fr))' },
        '& .MuiInputBase-root': { minHeight: 44 },
      }}>
        <TextField label="Callsign" value={node.callsign} disabled={disabled} fullWidth
          onChange={(event) => update(index, { callsign: event.target.value.toUpperCase() })}
          slotProps={{ htmlInput: { maxLength: 13 } }} />
        <TextField label="Type" select value={node.kind} disabled={disabled} fullWidth
          onChange={(event) => update(index, { kind: event.target.value as PostOfficeKind })}>
          {Object.entries(POST_OFFICE_KINDS).map(([kind, label]) =>
            <MenuItem key={kind} value={kind} sx={{ minHeight: 44, whiteSpace: 'normal' }}>{label}</MenuItem>)}
        </TextField>
        {textFields.map(([key, label]) => <TextField key={key} label={label} value={node[key]} disabled={disabled} fullWidth
          onChange={(event) => update(index, { [key]: event.target.value })} slotProps={{ htmlInput: { maxLength: 200 } }} />)}
        {dateFields.map(([key, label]) => <TextField key={key} label={label} type="date" value={node[key] ?? ''} disabled={disabled} fullWidth
          onChange={(event) => update(index, { [key]: event.target.value || null })}
          slotProps={{ inputLabel: { shrink: true } }} />)}
      </Box>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mt: 1 }}>
        <Button sx={target} disabled={disabled || index === 0} aria-label={`Move node ${index + 1} up`}
          onClick={() => onChange(movePostOffice(nodes, index, -1))}>Move up</Button>
        <Button sx={target} disabled={disabled || index === nodes.length - 1} aria-label={`Move node ${index + 1} down`}
          onClick={() => onChange(movePostOffice(nodes, index, 1))}>Move down</Button>
        <Button sx={target} color="error" disabled={disabled} aria-label={`Remove node ${index + 1}`}
          onClick={() => onChange(nodes.filter((_, i) => i !== index))}>Remove</Button>
      </Box>
    </Box>)}
    {problem && <Alert severity="warning">{problem}</Alert>}
    <Button variant="outlined" sx={{ ...target, alignSelf: 'flex-start' }} disabled={disabled || nodes.length >= MAX_POST_OFFICES}
      onClick={() => onChange([...nodes, emptyPostOffice()])}>Add a node</Button>
  </Stack>;
}
