import { useEffect, useState, type FormEvent } from 'react';
import { Alert, Autocomplete, Box, Checkbox, CircularProgress, FormControlLabel, MenuItem, Stack, Switch, TextField, Typography } from '@mui/material';
import { allTimeZones } from '../../../utils/timeZones';
import { teamAgencyApi, teamApi, teamLibraryApi, type TeamSettingResponse } from '../../../services/api';
import { rosterLayouts } from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';
import {
  CHECK_MINUTES_MAX, EXERCISE_GOAL_MAX, RENEW_MONTHS_MAX, RENEW_MONTHS_MIN, RETENTION_DAYS_MAX, RETENTION_DAYS_MIN, retentionSettings, REVIEW_PERIOD_MAX, REVIEW_PERIOD_MIN, SETTING_SECTIONS, settingChips,
  settingSectionStartsOpen, settingsForTab, settingsInSection, ungroupedSettings, type SettingSectionId,
} from '../../../utils/teams';
import FoldingFormSection from '../../forms/FoldingFormSection';
import { hintFor } from '../../../utils/teamSetup';
import HintNote, { ReasonField } from '../setup/HintNote';
import { useTeamHints } from '../setup/useTeamHints';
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
  return JSON.stringify(value) === JSON.stringify(setting.default) ? undefined : `Default: ${setting.default == null && setting.key.startsWith('retention.') ? 'Kept' : formatSetting(setting.default)}`;
}

export function SettingSwitch({ setting, checked, disabled, pending, onChange }: {
  setting: TeamSettingResponse;
  checked: boolean;
  disabled?: boolean;
  pending?: boolean;
  onChange: (checked: boolean) => void;
}) {
  const caption = defaultText(setting, checked);
  return (
    <Box>
      <FormControlLabel label={setting.label} sx={{ minHeight: 44, mr: 0 }}
        control={<Box sx={{ position: 'relative', display: 'inline-flex' }}>
          <Switch checked={checked} disabled={disabled || !setting.may_change} onChange={(_, next) => onChange(next)}
            slotProps={{
              input: { 'aria-label': setting.label, role: 'switch', 'aria-busy': pending }
            }} />
          {/* An immediately saved switch shows progress on the switch itself. */}
          {pending && <CircularProgress size={20} sx={{ position: 'absolute', inset: 0, m: 'auto', pointerEvents: 'none' }} />}
        </Box>} />
      {caption && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{caption}</Typography>}
    </Box>
  );
}

// Numbers whose default is unset: an empty box saves null (no first unit number; no review period,
// so no record is ever called due or overdue).
// Blank renewal: an approved background check never comes due again.
const OPTIONAL_NUMBER_SETTINGS = new Set(['unit_number_start', 'review_period_days', 'background_check.renew_months',
  'exercises.team_goal', 'exercises.member_goal']);

// Settings that name a record of the team, chosen from a list. Each list is the team's own: its agencies,
// the library items members can read, and its published sign-in sheet layouts.
const PICKER_SETTINGS: Record<string, { none: string; hint: string }> = {
  'background_check.agency_id': { none: 'None chosen', hint: 'Members are told to send the form here. Add agencies under Manage > Agencies.' },
  'background_check.form_id': { none: 'None chosen', hint: 'Members download it from the library. It must be adopted and visible to members.' },
  'tag_board.roster_template': { none: 'Plain headings', hint: 'Add layouts on the Activities tab, under Sheet layouts.' },
};
export type PickerOptions = Record<string, { id: number; name: string }[]>;

function numericSetting(setting: TeamSettingResponse) {
  return OPTIONAL_NUMBER_SETTINGS.has(setting.key) || typeof setting.default === 'number';
}

// The range the API accepts for each numeric setting (backend routers/teams_core.py::set_setting).
function numberRange(key: string): { min: number; max?: number } {
  if (key === 'needs_attention_days') return { min: 1, max: 365 };
  if (key === 'review_period_days') return { min: REVIEW_PERIOD_MIN, max: REVIEW_PERIOD_MAX };
  if (key === 'background_check.renew_months') return { min: RENEW_MONTHS_MIN, max: RENEW_MONTHS_MAX };
  if (key === 'tag_board.check_minutes') return { min: 0, max: CHECK_MINUTES_MAX };
  if (key.startsWith('exercises.')) return { min: 1, max: EXERCISE_GOAL_MAX };
  return { min: 1 };
}

export function settingValue(setting: TeamSettingResponse, input: unknown) {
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

export function SettingField({ setting, input, busy, options, onChange }: {
  setting: TeamSettingResponse;
  input: unknown;
  busy: boolean;
  /** The lists the agency and form pickers choose from. */
  options: PickerOptions;
  onChange: (value: unknown) => void;
}) {
  const readOnly = !setting.may_change;
  const caption = defaultText(setting, settingValue(setting, input));
  const picker = PICKER_SETTINGS[setting.key];

  if (setting.key === 'tag_board.who_may_open') {
    return <TextField select label={setting.label} value={input} disabled={busy || readOnly}
      onChange={event => onChange(event.target.value)} helperText="Staff includes team administrators and roster managers.">
      <MenuItem value="members">Members</MenuItem>
      <MenuItem value="staff">Staff</MenuItem>
    </TextField>;
  }
  if (setting.key === 'binder.paper_size') {
    return <TextField select label={setting.label} value={input} disabled={busy || readOnly}
      onChange={(event) => onChange(event.target.value)}>
      <MenuItem value="letter">Letter</MenuItem>
      <MenuItem value="a4">A4</MenuItem>
    </TextField>;
  }
  if (setting.key === 'timezone') {
    const zone = String(input);
    return <Autocomplete options={Array.from(new Set([zone, 'UTC', ...allTimeZones()]))} value={zone}
      onChange={(_, value) => onChange(value)} disableClearable disabled={busy} readOnly={readOnly}
      renderInput={(params) => <TextField {...params} label={setting.label} helperText={caption} />} />;
  }
  if (typeof input === 'boolean') {
    return <SettingSwitch setting={setting} checked={input} disabled={busy || readOnly} onChange={onChange} />;
  }
  // ---------- Agency and form: choose one of the team's own, or none ----------
  if (picker) {
    const choices = options[setting.key] ?? [];
    const chosen = input == null || input === '' ? '' : String(input);
    // A value that is no longer on the list (an archived agency) stays visible so the box never shows a blank for it.
    const missing = chosen !== '' && !choices.some((choice) => String(choice.id) === chosen);
    return (
      <TextField
        select
        fullWidth
        size="small"
        label={setting.label}
        value={chosen}
        disabled={busy || readOnly}
        helperText={[picker.hint, caption].filter(Boolean).join(' ')}
        onChange={(event) => onChange(event.target.value === '' ? null : Number(event.target.value))}
        slotProps={{
          select: { displayEmpty: true },
          inputLabel: { shrink: true }
        }}>
        <MenuItem value="">{picker.none}</MenuItem>
        {missing && <MenuItem value={chosen}>No longer available</MenuItem>}
        {choices.map((choice) => <MenuItem key={choice.id} value={String(choice.id)}>{choice.name}</MenuItem>)}
      </TextField>
    );
  }
  if (Array.isArray(input)) {
    // New teams have three levels. Keep any extra levels already stored by the API.
    const levelCount = Math.max(3, input.length);
    return (
      <Box component="fieldset" sx={{ m: 0, p: 0, border: 0, minInlineSize: 0 }}>
        <Typography component="legend" sx={{ p: 0, mb: 1 }}>{setting.label}</Typography>
        {/* Three short names fit one row on a wide screen. */}
        <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', md: 'repeat(3, minmax(0, 1fr))' }, gap: 1.5 }}>
        {Array.from({ length: levelCount }, (_, index) =>
          <TextField
            key={index}
            size="small"
            label={`Level ${index + 1}`}
            value={input[index] ?? ''}
            required={index === 0 && !readOnly}
            disabled={busy}
            onChange={(event) => {
              const levels = Array.from({ length: levelCount }, (_, position) => input[position] ?? '');
              levels[index] = event.target.value;
              onChange(levels);
            }}
            slotProps={{
              input: { readOnly },
              htmlInput: { maxLength: 60 }
            }} />)}
        </Box>
        {caption && <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mt: 0.5
          }}>{caption}</Typography>}
      </Box>
    );
  }
  if (numericSetting(setting)) {
    const range = numberRange(setting.key);
    // Blank review period: records are not reviewed. Say so rather than show an empty box.
    const hint = setting.key === 'review_period_days'
      ? [input == null || input === '' ? 'Blank: records are not reviewed' : `${REVIEW_PERIOD_MIN} to ${REVIEW_PERIOD_MAX}`, caption].filter(Boolean).join('. ')
      : setting.key === 'background_check.renew_months'
        ? [input == null || input === '' ? 'Blank: an approved check never comes due again' : `${RENEW_MONTHS_MIN} to ${RENEW_MONTHS_MAX} months`, caption].filter(Boolean).join('. ')
        : setting.key === 'tag_board.check_minutes'
          ? ['Without contact. 0 turns this off', caption].filter(Boolean).join('. ')
          : setting.key.startsWith('exercises.')
            ? [(input == null || input === '') && 'Blank: no goal', caption].filter(Boolean).join('. ')
            : caption;
    const hintId = `setting-hint-${setting.key}`;
    return (
      <Box>
        <TextField
          label={setting.label}
          type="number"
          size="small"
          value={input == null ? '' : String(input)}
          required={!OPTIONAL_NUMBER_SETTINGS.has(setting.key) && !readOnly}
          disabled={busy}
          sx={{ width: { xs: '100%', sm: 200 } }}
          onChange={(event) => onChange(event.target.value)}
          slotProps={{
            input: { readOnly },
            htmlInput: { ...range, step: 1, 'aria-describedby': hint ? hintId : undefined },
            inputLabel: { shrink: true }
          }} />
        {hint && <Typography
          id={hintId}
          variant="body2"
          component="p"
          sx={{
            color: "text.secondary",
            mt: 0.5,
            mx: 1.75
          }}>{hint}</Typography>}
      </Box>
    );
  }
  return (
    <TextField
      label={setting.label}
      value={input == null ? '' : String(input)}
      helperText={caption}
      disabled={busy}
      onChange={(event) => onChange(event.target.value)}
      slotProps={{
        input: { readOnly },
        htmlInput: { maxLength: setting.key === 'unit_number_label' ? 60 : undefined }
      }} />
  );
}

// ========== KEEPING RECORDS ==========
// Each retention setting is a number of days with a Keep box, which saves null. Turning Keep off
// starts from the last saved number or the default, or three years when both are keep.
export function RetentionField({ setting, input, busy, onChange }: {
  setting: TeamSettingResponse;
  input: unknown;
  busy: boolean;
  onChange: (value: unknown) => void;
}) {
  const readOnly = !setting.may_change;
  const keep = input === null;
  const caption = defaultText(setting, settingValue(setting, input));
  const labelId = `retention-${setting.key}`;
  // One line: the label, a days box, then Keep. The allowed range is in the group's note.
  return (
    <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: 2, rowGap: 0.5 }}>
      <Box sx={{ flex: '1 1 240px', minWidth: 0 }}>
        <Typography id={labelId}>{setting.label}</Typography>
        {caption && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{caption}</Typography>}
      </Box>
      <TextField
        size="small"
        type="number"
        hiddenLabel
        value={keep ? '' : String(input ?? '')}
        disabled={busy || keep}
        required={!keep && !readOnly}
        placeholder={keep ? 'Kept' : undefined}
        sx={{ width: 140 }}
        onChange={(event) => onChange(event.target.value)}
        slotProps={{
          input: { readOnly, endAdornment: keep ? undefined : <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>days</Typography> },
          htmlInput: { min: RETENTION_DAYS_MIN, max: RETENTION_DAYS_MAX, step: 1, 'aria-labelledby': labelId }
        }} />
      <FormControlLabel label="Keep" sx={{ minHeight: 44, mr: 0 }}
        control={<Checkbox checked={keep} disabled={busy || readOnly}
          onChange={(_, next) => onChange(next ? null : (setting.value ?? setting.default ?? 1095))} />} />
    </Box>
  );
}

// ========== POLICY REGISTER ==========
export default function SettingsTab({ teamId, hintBasis }: {
  teamId: number;
  /** Changes with the team's programs and country, which decide the hints. */
  hintBasis?: string;
}) {
  const hints = useTeamHints(teamId, hintBasis);
  // Reasons typed beside changed settings that have a hint, for the decision log.
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const { data, error: loadError, reload } = useManagementData(teamId, loadSettings, 'Could not load settings.');
  const { busy, run, error: saveError, clearError } = useManagementMutation();
  const [saved, setSaved] = useState<Record<string, TeamSettingResponse>>({});
  const [drafts, setDrafts] = useState<Record<string, unknown>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [success, setSuccess] = useState(false);
  // The team's agencies and library items for the background check pickers. A list that does not load leaves its picker empty.
  const [options, setOptions] = useState<PickerOptions>({});
  useEffect(() => {
    let active = true;
    Promise.allSettled([teamAgencyApi.list(teamId), teamLibraryApi.list(teamId), rosterLayouts(teamId).list()]).then(([agencies, library, layouts]) => {
      if (!active) return;
      setOptions({
        'background_check.agency_id': agencies.status === 'fulfilled' ? agencies.value.data.agencies.map((agency) => ({ id: agency.id, name: agency.name })) : [],
        // Members must be able to read it: not a draft, not staff-only.
        'background_check.form_id': library.status === 'fulfilled' ? library.value.data.items
          .filter((item) => item.status === 'adopted' && item.visibility !== 'staff').map((item) => ({ id: item.id, name: item.title })) : [],
        'tag_board.roster_template': layouts.status === 'fulfilled' ? layouts.value.data.templates
          .filter((item) => item.published).map((item) => ({ id: item.id, name: item.title })) : [],
      });
    });
    return () => { active = false; };
  }, [teamId]);
  // Which sections are open: decided once, when the settings first load (never folded again by the code).
  const [openSections, setOpenSections] = useState<Partial<Record<SettingSectionId, boolean>>>();
  useEffect(() => {
    if (!data || openSections) return;
    const all = [...settingsForTab(data, 'settings'), ...retentionSettings(data)];
    setOpenSections(Object.fromEntries(SETTING_SECTIONS.map((section) => [section.id, settingSectionStartsOpen(section.id, all)])));
  }, [data, openSections]);
  if (!data) return <ManagementFeedback error={loadError} label="Loading settings" />;

  const settings = settingsForTab(data, 'settings').map((setting) => saved[setting.key] ?? setting);
  const retention = retentionSettings(data).map((setting) => saved[setting.key] ?? setting);
  const hasDraft = (key: string) => Object.prototype.hasOwnProperty.call(drafts, key);
  const inputFor = (setting: TeamSettingResponse) => hasDraft(setting.key) ? drafts[setting.key] : setting.value;
  // Fetch the other person's values and drop the unsaved ones, which were made against old values.
  const reloadSettings = () => { setSaved({}); setDrafts({}); setReasons({}); setErrors({}); setSuccess(false); clearError(); reload(); };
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
          const result = await teamApi.setSetting(teamId, key, { value, version, ...(reasons[key]?.trim() ? { reason: reasons[key].trim() } : {}) });
          setSaved((current) => ({ ...current, [key]: result.data }));
          setDrafts((current) => {
            const next = { ...current };
            delete next[key];
            return next;
          });
          setReasons((current) => ({ ...current, [key]: '' }));
        } catch (err) {
          failed[key] = getErrorMessage(err, 'Could not save this setting.');
        }
      }
      setErrors(failed);
      setSuccess(!Object.keys(failed).length);
    });
  }

  const all = [...settings, ...retention];
  const onChange = (setting: TeamSettingResponse) => (value: unknown) => {
    setDrafts((current) => ({ ...current, [setting.key]: value })); setSuccess(false);
  };
  // The hint for a setting, folded to one line, then Why once its value has changed. Neither affects Save.
  const hintRow = (setting: TeamSettingResponse) => {
    const hint = hintFor(hints, setting.key);
    return hint && <>
      <HintNote hint={hint} folded />
      {changes.some((change) => change.key === setting.key) && <ReasonField value={reasons[setting.key] ?? ''} disabled={Boolean(busy)}
        onChange={(reason) => setReasons((current) => ({ ...current, [setting.key]: reason }))} />}
    </>;
  };
  const fieldRow = (setting: TeamSettingResponse) => <Stack key={setting.key} spacing={1}>
    <SettingField setting={setting} input={inputFor(setting)} busy={Boolean(busy)} options={options} onChange={onChange(setting)} />
    {hintRow(setting)}
    {/* The API may reject one setting while accepting the others. */}
    {errors[setting.key] && <TeamError message={errors[setting.key]} onReload={reloadSettings} />}
  </Stack>;
  // A short field (a number or a picker) sits beside another; a switch and the unit levels take the row.
  const isNumber = (setting: TeamSettingResponse) => typeof inputFor(setting) !== 'boolean' && !Array.isArray(inputFor(setting));

  return (
    <Box component="form" onSubmit={save}>
      <Stack spacing={0}>
        {saveError && <TeamError message={saveError} onReload={reloadSettings} />}
        {success && <Alert severity="success" onClose={() => setSuccess(false)} sx={{ mb: 1 }}>Changes saved.</Alert>}
        {ungroupedSettings(settings).map(fieldRow)}
        {SETTING_SECTIONS.map((section) => {
          const members = settingsInSection(section.id, all);
          if (!members.length) return null;
          const retentionGroup = section.id === 'records';
          return (
            <FoldingFormSection captionVariant="body2" key={section.id} id={`team-settings-${section.id}`} title={section.title} caption={section.caption}
              optionCount={members.length} chips={settingChips(section.id, all)} expanded={Boolean(openSections?.[section.id])}
              onExpandedChange={(next) => setOpenSections((current) => ({ ...current, [section.id]: next }))}>
              {/* Numbers sit two to a row on a wide screen; switches and text rows take the full width. */}
              {/* minmax(0, 1fr): a hint's one-line title would otherwise widen the column past a phone's screen. */}
              <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: retentionGroup ? 'minmax(0, 1fr)' : 'repeat(2, minmax(0, 1fr))' }, columnGap: 3, rowGap: 1.5, alignItems: 'start' }}>
                {members.map((setting) => retentionGroup ? <Box key={setting.key}>
                  <RetentionField setting={setting} input={inputFor(setting)} busy={Boolean(busy)} onChange={onChange(setting)} />
                  <Stack spacing={1} sx={{ '&:not(:empty)': { mt: 1 } }}>{hintRow(setting)}</Stack>
                  {errors[setting.key] && <TeamError message={errors[setting.key]} onReload={reloadSettings} />}
                </Box> : <Box key={setting.key} sx={{ gridColumn: isNumber(setting) ? undefined : { md: '1 / -1' } }}>{fieldRow(setting)}</Box>)}
              </Box>
              {retentionGroup && <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  mt: 1
                }}>
                Days: {RETENTION_DAYS_MIN} to {RETENTION_DAYS_MAX}. Applies once a day. Team history is always kept.
              </Typography>}
            </FoldingFormSection>
          );
        })}
      </Stack>
      <ManagementFooter dirty={changes.length > 0} busy={Boolean(busy)}
        onDiscard={() => { setDrafts({}); setReasons({}); setErrors({}); setSuccess(false); }} />
    </Box>
  );
}
