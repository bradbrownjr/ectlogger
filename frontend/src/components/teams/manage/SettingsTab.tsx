import { useState, type FormEvent } from 'react';
import { Alert, Box, Checkbox, CircularProgress, FormControlLabel, Stack, Switch, TextField, Typography } from '@mui/material';
import { teamApi, type TeamSettingResponse } from '../../../services/api';
import { getErrorMessage } from '../../../utils/apiErrors';
import { RETENTION_DAYS_MAX, RETENTION_DAYS_MIN, retentionSettings, REVIEW_PERIOD_MAX, REVIEW_PERIOD_MIN, settingsForTab } from '../../../utils/teams';
import TeamError from '../TeamError';
import { ManagementFeedback, ManagementFooter } from './ManagementControls';
import { useManagementData, useManagementMutation } from './managementRequests';

export async function loadSettings(id: number) {
  return (await teamApi.settings(id)).data;
}

function formatSetting(value: unknown): string {
  if (value == null || value === '') return 'None';
  if (typeof value === 'boolean') return value ? 'On' : 'Off';
  if (Array.isArray(value)) return value.join(', ');
  return String(value);
}

function defaultText(setting: TeamSettingResponse, value: unknown) {
  return JSON.stringify(value) === JSON.stringify(setting.default) ? undefined : `Default: ${formatSetting(setting.default)}`;
}

export function SettingSwitch({ setting, checked, disabled, pending, onChange }: {
  setting: TeamSettingResponse;
  checked: boolean;
  disabled?: boolean;
  pending?: boolean;
  onChange: (checked: boolean) => void;
}) {
  const caption = defaultText(setting, checked);
  return <Box>
    <FormControlLabel label={setting.label} sx={{ minHeight: 44, mr: 0 }}
      control={<Box sx={{ position: 'relative', display: 'inline-flex' }}>
        <Switch checked={checked} disabled={disabled || !setting.may_change} onChange={(_, next) => onChange(next)}
          inputProps={{ 'aria-label': setting.label, role: 'switch', 'aria-busy': pending }} />
        {/* An immediately saved switch shows progress on the switch itself. */}
        {pending && <CircularProgress size={20} sx={{ position: 'absolute', inset: 0, m: 'auto', pointerEvents: 'none' }} />}
      </Box>} />
    {caption && <Typography variant="body2" color="text.secondary">{caption}</Typography>}
  </Box>;
}

// Numbers whose default is unset: an empty box saves null (no first unit number; no review period,
// so no record is ever called due or overdue).
const OPTIONAL_NUMBER_SETTINGS = new Set(['unit_number_start', 'review_period_days']);

function numericSetting(setting: TeamSettingResponse) {
  return OPTIONAL_NUMBER_SETTINGS.has(setting.key) || typeof setting.default === 'number';
}

// The range the API accepts for each numeric setting (backend routers/teams_core.py::set_setting).
function numberRange(key: string): { min: number; max?: number } {
  if (key === 'needs_attention_days') return { min: 1, max: 365 };
  if (key === 'review_period_days') return { min: REVIEW_PERIOD_MIN, max: REVIEW_PERIOD_MAX };
  return { min: 1 };
}

function settingValue(setting: TeamSettingResponse, input: unknown) {
  // Retention is days or null (keep). An emptied field is not "keep": it stays a number the API refuses.
  if (setting.key.startsWith('retention.')) return input === null ? null : Number(input);
  if (numericSetting(setting)) return input == null || input === '' ? null : Number(input);
  if (Array.isArray(input)) {
    const names = input.map((name: string) => name.trim());
    while (names[names.length - 1] === '') names.pop();
    return names;
  }
  return input;
}

function SettingField({ setting, input, busy, onChange }: {
  setting: TeamSettingResponse;
  input: unknown;
  busy: boolean;
  onChange: (value: unknown) => void;
}) {
  const readOnly = !setting.may_change;
  const caption = defaultText(setting, settingValue(setting, input));

  if (typeof input === 'boolean') {
    return <SettingSwitch setting={setting} checked={input} disabled={busy || readOnly} onChange={onChange} />;
  }
  if (Array.isArray(input)) {
    // New teams have three levels. Keep any extra levels already stored by the API.
    const levelCount = Math.max(3, input.length);
    return <Stack component="fieldset" spacing={1.5} sx={{ m: 0, p: 0, border: 0, minInlineSize: 0 }}>
      <Typography component="legend" sx={{ p: 0, mb: 1 }}>{setting.label}</Typography>
      {Array.from({ length: levelCount }, (_, index) =>
        <TextField key={index} label={`Level ${index + 1}`} value={input[index] ?? ''}
          required={index === 0 && !readOnly} disabled={busy} InputProps={{ readOnly }} inputProps={{ maxLength: 60 }}
          onChange={(event) => {
            const levels = Array.from({ length: levelCount }, (_, position) => input[position] ?? '');
            levels[index] = event.target.value;
            onChange(levels);
          }} />)}
      {caption && <Typography variant="body2" color="text.secondary">{caption}</Typography>}
    </Stack>;
  }
  if (numericSetting(setting)) {
    const range = numberRange(setting.key);
    // Blank review period: records are not reviewed. Say so rather than show an empty box.
    const hint = setting.key === 'review_period_days'
      ? [input == null || input === '' ? 'Blank: records are not reviewed' : `${REVIEW_PERIOD_MIN} to ${REVIEW_PERIOD_MAX}`, caption].filter(Boolean).join('. ')
      : caption;
    return <TextField label={setting.label} type="number" value={input == null ? '' : String(input)}
      required={!OPTIONAL_NUMBER_SETTINGS.has(setting.key) && !readOnly} helperText={hint}
      disabled={busy} InputProps={{ readOnly }} InputLabelProps={{ shrink: true }}
      inputProps={{ ...range, step: 1 }}
      onChange={(event) => onChange(event.target.value)} />;
  }
  return <TextField label={setting.label} value={input == null ? '' : String(input)} helperText={caption}
    disabled={busy} InputProps={{ readOnly }} inputProps={{ maxLength: setting.key === 'unit_number_label' ? 60 : undefined }}
    onChange={(event) => onChange(event.target.value)} />;
}

// ========== KEEPING RECORDS ==========
// Each retention setting is a number of days with a Keep box, which saves null. Turning Keep off
// starts from the last saved number, or the default when the setting was on keep.
function RetentionField({ setting, input, busy, onChange }: {
  setting: TeamSettingResponse;
  input: unknown;
  busy: boolean;
  onChange: (value: unknown) => void;
}) {
  const readOnly = !setting.may_change;
  const keep = input === null;
  const caption = defaultText(setting, settingValue(setting, input));
  const labelId = `retention-${setting.key}`;
  return <Stack spacing={0.5}>
    <Typography id={labelId}>{setting.label}</Typography>
    <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1.5} alignItems="flex-start">
      <TextField label="Days" type="number" value={keep ? '' : String(input ?? '')} disabled={busy || keep}
        required={!keep && !readOnly} InputProps={{ readOnly }} InputLabelProps={{ shrink: true }}
        inputProps={{ min: RETENTION_DAYS_MIN, max: RETENTION_DAYS_MAX, step: 1, 'aria-labelledby': labelId }}
        helperText={keep ? undefined : `${RETENTION_DAYS_MIN} to ${RETENTION_DAYS_MAX}`} sx={{ width: 160 }}
        onChange={(event) => onChange(event.target.value)} />
      <FormControlLabel label="Keep" sx={{ minHeight: 44, mr: 0 }}
        control={<Checkbox checked={keep} disabled={busy || readOnly}
          onChange={(_, next) => onChange(next ? null : (setting.value ?? setting.default))} />} />
    </Stack>
    {caption && <Typography variant="body2" color="text.secondary">{caption}</Typography>}
  </Stack>;
}

// ========== POLICY REGISTER ==========
export default function SettingsTab({ teamId }: { teamId: number }) {
  const { data, error: loadError, reload } = useManagementData(teamId, loadSettings, 'Could not load settings.');
  const { busy, run, error: saveError, clearError } = useManagementMutation();
  const [saved, setSaved] = useState<Record<string, TeamSettingResponse>>({});
  const [drafts, setDrafts] = useState<Record<string, unknown>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [success, setSuccess] = useState(false);
  if (!data) return <ManagementFeedback error={loadError} label="Loading settings" />;

  const settings = settingsForTab(data, 'settings').map((setting) => saved[setting.key] ?? setting);
  const retention = retentionSettings(data).map((setting) => saved[setting.key] ?? setting);
  const hasDraft = (key: string) => Object.prototype.hasOwnProperty.call(drafts, key);
  const inputFor = (setting: TeamSettingResponse) => hasDraft(setting.key) ? drafts[setting.key] : setting.value;
  // Fetch the other person's values and drop the unsaved ones, which were made against old values.
  const reloadSettings = () => { setSaved({}); setDrafts({}); setErrors({}); setSuccess(false); clearError(); reload(); };
  const changes = [...settings, ...retention].flatMap((setting) => {
    if (!hasDraft(setting.key) || !setting.may_change) return [];
    const value = settingValue(setting, inputFor(setting));
    return JSON.stringify(value) === JSON.stringify(setting.value) ? [] : [{ key: setting.key, value, version: setting.version }];
  });

  function save(event: FormEvent) {
    event.preventDefault();
    if (!changes.length) return;
    void run('save', 'Could not save settings.', async () => {
      setErrors({});
      setSuccess(false);
      const failed: Record<string, string> = {};
      // Each PUT commits independently. Keep failed drafts and record each successful response.
      for (const { key, value, version } of changes) {
        try {
          const result = await teamApi.setSetting(teamId, key, { value, version });
          setSaved((current) => ({ ...current, [key]: result.data }));
          setDrafts((current) => {
            const next = { ...current };
            delete next[key];
            return next;
          });
        } catch (err) {
          failed[key] = getErrorMessage(err, 'Could not save this setting.');
        }
      }
      setErrors(failed);
      setSuccess(!Object.keys(failed).length);
    });
  }

  return <Box component="form" onSubmit={save}>
    <Stack spacing={2.5}>
      {saveError && <TeamError message={saveError} onReload={reloadSettings} />}
      {success && <Alert severity="success" onClose={() => setSuccess(false)}>Changes saved.</Alert>}
      {settings.map((setting) => <Stack key={setting.key} spacing={1}>
        <SettingField setting={setting} input={inputFor(setting)} busy={Boolean(busy)}
          onChange={(value) => { setDrafts((current) => ({ ...current, [setting.key]: value })); setSuccess(false); }} />
        {/* The API may reject one setting while accepting the others. */}
        {errors[setting.key] && <TeamError message={errors[setting.key]} onReload={reloadSettings} />}
      </Stack>)}
      {/* ========== KEEPING RECORDS (retention) ========== */}
      {retention.length > 0 && <Stack component="fieldset" spacing={2} sx={{ m: 0, p: 0, border: 0, minInlineSize: 0 }}>
        <Typography component="legend" variant="h6" sx={{ p: 0, mb: 1 }}>Keeping records</Typography>
        {retention.map((setting) => <Stack key={setting.key} spacing={1}>
          <RetentionField setting={setting} input={inputFor(setting)} busy={Boolean(busy)}
            onChange={(value) => { setDrafts((current) => ({ ...current, [setting.key]: value })); setSuccess(false); }} />
          {errors[setting.key] && <TeamError message={errors[setting.key]} onReload={reloadSettings} />}
        </Stack>)}
        <Typography variant="body2" color="text.secondary">Applies once a day. Team history is always kept.</Typography>
      </Stack>}
    </Stack>
    <ManagementFooter dirty={changes.length > 0} busy={Boolean(busy)}
      onDiscard={() => { setDrafts({}); setErrors({}); setSuccess(false); }} />
  </Box>;
}
