import { useState } from 'react';
import { Alert, Box, Button, MenuItem, Stack, TextField } from '@mui/material';
import { SensitiveTextField } from '../../shared/Sensitive';
import type { HamExtension } from '../../../services/teamContacts';
import { extensionProblem, HAM_SERVICES, MAX_EXTENSIONS } from '../../../utils/teamContacts';

const target = { minHeight: 44, minWidth: 44 };

// ========== EXTENSIONS ON HAM RADIO PHONE SYSTEMS ==========
// The parent owns the draft and saves it. Stations show the problem in their own form (showProblem).
export default function HamExtensionsEditor({ extensions, onChange, disabled, owner = '', showProblem = true }: {
  extensions: HamExtension[];
  onChange: (extensions: HamExtension[]) => void;
  disabled?: boolean;
  /** Whose they are, for a page with several lists: "Station 1 ". */
  owner?: string;
  showProblem?: boolean;
}) {
  const update = (index: number, change: Partial<HamExtension>) =>
    onChange(extensions.map((one, i) => (i === index ? { ...one, ...change } : one)));
  const problem = showProblem && extensionProblem(extensions);
  return <Stack spacing={1.5} sx={{ minWidth: 0 }}>
    {extensions.map((one, index) => <Box key={index} role="group" aria-label={`${owner}Extension ${index + 1}`} sx={{
      display: 'grid', gap: 1.5, alignItems: 'start', gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'minmax(0, 1fr) minmax(0, 1fr) auto' },
    }}>
      <ServiceField value={one.service} disabled={disabled} onChange={(service) => update(index, { service })} />
      <SensitiveTextField kind="phone" label="Extension" value={one.extension} disabled={disabled} fullWidth
        onChange={(event) => update(index, { extension: event.target.value })} slotProps={{ htmlInput: { maxLength: 20 } }} />
      <Button color="error" sx={{ ...target, justifySelf: 'start', mt: { sm: 0.75 } }} disabled={disabled} aria-label={`Remove ${owner}extension ${index + 1}`}
        onClick={() => onChange(extensions.filter((_, i) => i !== index))}>Remove</Button>
    </Box>)}
    {problem && <Alert severity="warning">{problem}</Alert>}
    <Button variant="outlined" sx={{ ...target, alignSelf: 'flex-start' }} disabled={disabled || extensions.length >= MAX_EXTENSIONS}
      aria-label={owner ? `Add an extension to ${owner.trim()}` : undefined}
      onClick={() => onChange([...extensions, { service: HAM_SERVICES[0], extension: '' }])}>Add an extension</Button>
  </Stack>;
}

// ---------- A listed service, or Other and its name ----------
function ServiceField({ value, onChange, disabled }: { value: string; onChange: (service: string) => void; disabled?: boolean }) {
  const listed = HAM_SERVICES.includes(value);
  const [other, setOther] = useState(!listed);
  const typed = other || !listed;
  return <Stack spacing={1.5} sx={{ minWidth: 0 }}>
    <TextField select label="Phone service" value={typed ? 'other' : value} disabled={disabled} fullWidth onChange={(event) => {
      const next = event.target.value;
      setOther(next === 'other');
      onChange(next === 'other' ? '' : next);
    }}>
      {HAM_SERVICES.map((service) => <MenuItem key={service} value={service} sx={{ minHeight: 44 }}>{service}</MenuItem>)}
      <MenuItem value="other" sx={{ minHeight: 44 }}>Other</MenuItem>
    </TextField>
    {typed && <TextField label="Service name" value={value} disabled={disabled} fullWidth
      onChange={(event) => onChange(event.target.value)} slotProps={{ htmlInput: { maxLength: 60 } }} />}
  </Stack>;
}
