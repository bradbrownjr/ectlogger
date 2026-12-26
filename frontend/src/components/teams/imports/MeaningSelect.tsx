import { Checkbox, ListItemText, MenuItem, Stack, TextField } from '@mui/material';
import type { TeamImportMeaning, TeamImportTarget } from '../../../services/api';
import { decodeMeaning, encodeMeaning, stageMeaning, stageParts } from '../../../utils/teamImports';
import { DISPOSITION_LABELS, PARTICIPATION_LABELS, STAGE_LABELS } from '../../../utils/teams';

const NONE = '';

// ========== WHAT A SOURCE VALUE MEANS ==========
// One control per kind of target (backend teams/imports/targets.py): a stage with the disposition or
// participation it may carry, yes or no, a choice code, participation settings, or a unit by name. The
// empty choice means "not chosen": there is no choice for blank, since a blank cell is unknown and
// changes nothing. onChange gets undefined for "not chosen".
export default function MeaningSelect({ target, value, units, label, disabled, onChange }: {
  target: TeamImportTarget;
  value: TeamImportMeaning | undefined;
  units: { value: number; label: string }[];
  /** Names the control for assistive technology: the source value it is for. */
  label: string;
  disabled: boolean;
  onChange: (meaning: TeamImportMeaning | undefined) => void;
}) {
  const none = <MenuItem value={NONE}>Not chosen</MenuItem>;
  const common = { size: 'small', fullWidth: true, select: true, disabled } as const;

  // ---------- Stage, with a disposition for Former and participation for the others ----------
  if (target.kind === 'stage') {
    const parts = stageParts(value);
    const change = (next: Partial<typeof parts>) => {
      const merged = { ...parts, ...next };
      // Moving to another stage drops what belonged to the old one.
      onChange(stageMeaning(merged.stage, merged.stage === parts.stage ? merged.disposition : '', merged.stage === parts.stage ? merged.participation : []));
    };
    return (
      <Stack spacing={1}>
        <TextField {...common} value={parts.stage} onChange={(event) => change({ stage: event.target.value })} slotProps={{
          htmlInput: { 'aria-label': `Member status for "${label}"` }
        }}>
          {none}
          {Object.entries(STAGE_LABELS).map(([code, text]) => <MenuItem key={code} value={code}>{text}</MenuItem>)}
        </TextField>
        {parts.stage === 'historical' && <TextField {...common} value={parts.disposition} label="Disposition"
          onChange={(event) => change({ disposition: event.target.value })}>
          {none}
          {Object.entries(DISPOSITION_LABELS).map(([code, text]) => <MenuItem key={code} value={code}>{text}</MenuItem>)}
        </TextField>}
        {parts.stage !== '' && parts.stage !== 'historical' && <ParticipationSelect value={parts.participation} disabled={disabled}
          label="Participation" onChange={(next) => change({ participation: next })} />}
      </Stack>
    );
  }

  // ---------- Participation settings ----------
  if (target.kind === 'participation') {
    const selected = Array.isArray(value) ? value.filter((entry): entry is string => typeof entry === 'string') : [];
    return <ParticipationSelect value={selected} disabled={disabled} label={`Participation for "${label}"`}
      onChange={(next) => onChange(next.length ? next : undefined)} />;
  }

  // ---------- Yes or no, a choice code, or a unit ----------
  const options = target.kind === 'yesno' ? [{ value: 'yes', label: 'Yes' }, { value: 'no', label: 'No' }]
    : target.kind === 'unit' ? units.map((unit) => ({ value: String(unit.value), label: unit.label }))
      : target.choices;
  return (
    <TextField {...common} value={encodeMeaning(value)} onChange={(event) => onChange(decodeMeaning(target.kind, event.target.value))}
      slotProps={{
        htmlInput: { 'aria-label': `Meaning of "${label}"` }
      }}>
      {none}
      {options.map((option) => <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>)}
    </TextField>
  );
}

// A multi-select shows a checkbox on every option (DESIGN.md "Multi-Select Menus").
function ParticipationSelect({ value, label, disabled, onChange }: {
  value: string[]; label: string; disabled: boolean; onChange: (next: string[]) => void;
}) {
  return (
    <TextField
      select
      size="small"
      fullWidth
      disabled={disabled}
      label={label}
      value={value}
      onChange={(event) => {
        const next = event.target.value as unknown;
        onChange(typeof next === 'string' ? next.split(',') : (next as string[]));
      }}
      slotProps={{
        select: {
          multiple: true,
          displayEmpty: true,
          renderValue: (selected) => (selected as string[]).length
            ? (selected as string[]).map((code) => PARTICIPATION_LABELS[code as keyof typeof PARTICIPATION_LABELS] ?? code).join(', ')
            : 'None chosen',
        },

        inputLabel: { shrink: true }
      }}>
      {Object.entries(PARTICIPATION_LABELS).map(([code, text]) => <MenuItem key={code} value={code}>
        <Checkbox checked={value.includes(code)} sx={{ mr: 1 }} />
        <ListItemText primary={text} />
      </MenuItem>)}
    </TextField>
  );
}
