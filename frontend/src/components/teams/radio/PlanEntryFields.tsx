import { useState } from 'react';
import { Autocomplete, Box, Button, Chip, createFilterOptions, IconButton, MenuItem, Paper, Stack, TextField, Tooltip, Typography } from '@mui/material';
import ArrowUpwardIcon from '@mui/icons-material/ArrowUpward';
import ArrowDownwardIcon from '@mui/icons-material/ArrowDownward';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import { FieldGrid, Full, MemberDateField } from '../MemberFields';
import { SensitiveTextField } from '../../shared/Sensitive';
import type { FrequencyItem } from '../../forms/CommunicationPlanPanel';
import type { RadioPlanKind } from '../../../services/teamRadioPlans';
import { PLAN_ROLES, type PlanRole } from '../../../utils/channelPlan';
import { channelLine, channelTitle, PLAN_KINDS, PLAN_LIMITS, type EntryDraft } from '../../../utils/radioPlan';

export type SharedFrequency = FrequencyItem & { id: number };

const DETAIL_LABELS: Record<Exclude<RadioPlanKind, 'radio'>, string> = { telephone: 'Telephone number', winlink: 'Winlink address', other: 'Method' };
const COMMON_DEPENDENCIES = ['Commercial power', 'Internet'];
const MOVE_BUTTON_SX = { width: 44, height: 44 };

const matches = createFilterOptions<SharedFrequency>({ stringify: (f) => `${channelTitle(f)} ${channelLine(f)}` });

// ========== WHAT A LINE DEPENDS ON ==========
// Free text, offering what the plan already names so two lines on one site read the same. A name typed
// and left is kept, as Enter would.
function DependencyField({ value, known, onChange }: { value: string[]; known: string[]; onChange: (value: string[]) => void }) {
  const [typed, setTyped] = useState('');
  const change = (names: string[]) => {
    const seen = new Set<string>();
    onChange(names.map((name) => name.trim().slice(0, PLAN_LIMITS.dependency))
      .filter((name) => name && !seen.has(name.toLowerCase()) && seen.add(name.toLowerCase())).slice(0, PLAN_LIMITS.dependencies));
  };
  return (
    <Autocomplete multiple freeSolo options={[...new Set([...known, ...COMMON_DEPENDENCIES])].filter((name) => !value.includes(name))}
      value={value} inputValue={typed} onInputChange={(_, next) => setTyped(next)} onChange={(_, names) => change(names)}
      onBlur={() => { if (typed.trim()) change([...value, typed]); setTyped(''); }}
      renderValue={(names, tagProps) => names.map((name, index) => {
        const { key, ...props } = tagProps({ index });
        return <Chip key={key} size="small" label={name} {...props} />;
      })}
      renderInput={(params) => <TextField {...params} label="Depends on" helperText="Such as a repeater site, power or internet. Press Enter after each." />} />
  );
}

// ========== ONE LINE OF THE PLAN, BEING EDITED ==========
export default function PlanEntryFields({ entry, label, frequencies, known, first, last, onChange, onMove, onRemove, onNewFrequency }: {
  entry: EntryDraft;
  /** "Primary 1", which names the line's fields and buttons for a screen reader. */
  label: string;
  frequencies: SharedFrequency[];
  /** Dependencies named elsewhere in the plan. */
  known: string[];
  first: boolean;
  last: boolean;
  onChange: (change: Partial<EntryDraft>) => void;
  onMove: (delta: -1 | 1) => void;
  onRemove: () => void;
  onNewFrequency: () => void;
}) {
  const chosen = frequencies.find((f) => f.id === entry.frequency_id) ?? null;
  // A saved line whose shared entry was deleted keeps its settings until another is chosen.
  const saved = entry.kind === 'radio' && !chosen && entry.channel;
  return (
    <Paper variant="outlined" role="group" aria-label={label} sx={{ p: { xs: 1.5, sm: 2 } }}><Stack spacing={2}>
        {/* ---------- The line's place, and its buttons ---------- */}
        <Box sx={{ display: 'flex', alignItems: 'center' }}>
          <Typography variant="subtitle2" sx={{ flex: 1 }}>{label}</Typography>
          <Tooltip title="Move up"><span><IconButton sx={MOVE_BUTTON_SX} disabled={first} aria-label={`Move ${label} up`} onClick={() => onMove(-1)}><ArrowUpwardIcon fontSize="small" /></IconButton></span></Tooltip>
          <Tooltip title="Move down"><span><IconButton sx={MOVE_BUTTON_SX} disabled={last} aria-label={`Move ${label} down`} onClick={() => onMove(1)}><ArrowDownwardIcon fontSize="small" /></IconButton></span></Tooltip>
          <Tooltip title="Remove"><IconButton sx={MOVE_BUTTON_SX} color="error" aria-label={`Remove ${label}`} onClick={onRemove}><DeleteOutlineIcon fontSize="small" /></IconButton></Tooltip>
        </Box>
        <FieldGrid>
          <TextField select label="Role" value={entry.role} fullWidth onChange={(e) => onChange({ role: e.target.value as PlanRole })}>
            {PLAN_ROLES.map((role) => <MenuItem key={role.value} value={role.value}>{role.label}</MenuItem>)}
          </TextField>
          <TextField select label="Method" value={entry.kind} fullWidth
            onChange={(e) => onChange({ kind: e.target.value as RadioPlanKind, frequency_id: null, channel: null, detail: null })}>
            {Object.entries(PLAN_KINDS).map(([value, name]) => <MenuItem key={value} value={value}>{name}</MenuItem>)}
          </TextField>
          <Full>
            {entry.kind === 'radio' ? <Stack spacing={0.5} sx={{
              alignItems: "flex-start"
            }}>
              <Autocomplete fullWidth options={frequencies} value={chosen} filterOptions={matches} getOptionLabel={channelTitle}
                isOptionEqualToValue={(option, value) => option.id === value.id}
                onChange={(_, next) => onChange({ frequency_id: next?.id ?? null, channel: next })}
                renderOption={(props, option) => <Box component="li" {...props} key={option.id}>
                  <Box sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>{channelTitle(option)}
                    {channelLine(option) && <Typography variant="body2" sx={{
                      color: "text.secondary"
                    }}>{channelLine(option)}</Typography>}</Box>
                </Box>}
                renderInput={(params) => <TextField {...params} label="Frequency" required={!saved}
                  helperText={saved ? `${channelTitle(saved)} is no longer in the shared list. Choose another, or keep it as it is.` : chosen ? channelLine(chosen) : undefined} />} />
              <Button size="small" onClick={onNewFrequency} sx={{ minHeight: 44 }}>New frequency</Button>
            </Stack> : <SensitiveTextField kind={entry.kind === 'telephone' ? 'phone' : 'email'} mask={entry.kind !== 'other'} required fullWidth
              label={DETAIL_LABELS[entry.kind]} value={entry.detail ?? ''} slotProps={{ htmlInput: { maxLength: PLAN_LIMITS.detail } }}
              onChange={(e) => onChange({ detail: e.target.value })} />}
          </Full>
          <Full><TextField label="Switch to it when" value={entry.switch_when ?? ''} fullWidth multiline placeholder="No answer after two calls"
            onChange={(e) => onChange({ switch_when: e.target.value })} slotProps={{
            htmlInput: { maxLength: PLAN_LIMITS.switchWhen }
          }} /></Full>
          <Full><DependencyField value={entry.depends_on} known={known} onChange={(depends_on) => onChange({ depends_on })} /></Full>
          <MemberDateField label="Last tested" value={entry.tested_on ?? ''} onChange={(e) => onChange({ tested_on: e.target.value || null })} />
          <TextField label="Test result" value={entry.test_result ?? ''} fullWidth onChange={(e) => onChange({ test_result: e.target.value })}
            slotProps={{
              htmlInput: { maxLength: PLAN_LIMITS.testResult }
            }} />
        </FieldGrid>
      </Stack></Paper>
  );
}
