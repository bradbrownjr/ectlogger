import { useEffect, useState } from 'react';
import { Autocomplete, Box, Chip, TextField, type TextFieldProps } from '@mui/material';
import { KIND_LABELS, pickRepresents, representsText, sectionNetApi, type Represents, type SectionNetChoices } from '../../utils/sectionNet';

// ========== CHECKING IN FOR ==========
// The check-in form's box on a section's net: a county, another agency typed
// in, an independent support station, or general. Team member and Remote
// appear once one is chosen. Left alone, the server uses what the station
// said last time, which the box shows as its hint.

interface SectionNetFieldProps<T> {
  netId: number;
  form: T;
  setForm: (updater: (prev: T) => T) => void;
  /** An existing check-in: nothing is carried over from last time. */
  editing?: boolean;
  textFieldProps?: TextFieldProps;
}

function SectionNetField<T extends Represents & { callsign?: string }>({ netId, form, setForm, editing, textFieldProps }: SectionNetFieldProps<T>) {
  const [choices, setChoices] = useState<SectionNetChoices | null>(null);
  const callsign = editing ? '' : (form.callsign ?? '').trim();
  // Asked again for each callsign, once typing stops.
  useEffect(() => {
    let current = true;
    const timer = setTimeout(() => {
      sectionNetApi.choices(netId, callsign.length > 2 ? callsign : undefined)
        .then(({ data }) => { if (current) setChoices(data); })
        .catch(() => { /* The box still takes a typed name. */ });
    }, callsign ? 400 : 0);
    return () => { current = false; clearTimeout(timer); };
  }, [netId, callsign]);

  const counties = choices?.counties ?? [];
  const kind = form.represents_as ?? null;
  const value = form.represents || (kind ? KIND_LABELS[kind] : '');
  const last = !kind && callsign.length > 2 ? representsText(choices?.last) : '';
  const set = (choice: string | null) => setForm((prev) => ({ ...prev, ...pickRepresents(prev, choice, counties) }));
  const chip = (label: string, on: boolean, change: Represents) => (
    <Chip size="small" label={label} color={on ? 'primary' : 'default'} variant={on ? 'filled' : 'outlined'} aria-pressed={on}
      onClick={() => setForm((prev) => ({ ...prev, ...change }))} />
  );
  return (
    <Box sx={{ width: '100%' }}>
      <Autocomplete
        freeSolo autoHighlight
        options={[...counties.map((county) => county.name), KIND_LABELS.iss, KIND_LABELS.general]}
        value={value || null}
        onChange={(_, choice) => set(choice)}
        // A name typed and left is kept; one still being typed isn't sent anywhere.
        onBlur={(event) => {
          const typed = (event.target as HTMLInputElement).value ?? '';
          if (typed.trim() !== value) set(typed);
        }}
        size={textFieldProps?.size === 'small' ? 'small' : 'medium'}
        renderInput={(params) => (
          <TextField
            {...textFieldProps}
            {...params}
            placeholder={last ? `${last} (last time)` : textFieldProps?.placeholder}
            helperText={textFieldProps?.label && last ? `Last time: ${last}. Used unless you change it.` : textFieldProps?.helperText}
            slotProps={{ ...params.slotProps, htmlInput: { 'aria-label': textFieldProps?.label ? undefined : 'Checking in for', ...params.slotProps.htmlInput, ...textFieldProps?.slotProps?.htmlInput, maxLength: 200 } }}
          />
        )}
      />
      {kind && <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mt: 0.5 }}>
        {form.represents && chip('Team member', kind === 'member', { represents_as: kind === 'member' ? 'agency' : 'member' })}
        {chip('Remote', !!form.represents_remote, { represents_remote: !form.represents_remote })}
      </Box>}
    </Box>
  );
}

export default SectionNetField;
