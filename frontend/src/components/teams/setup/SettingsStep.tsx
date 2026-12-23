import { useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Box, Button, Stack, Typography } from '@mui/material';
import { teamApi, type TeamSettingResponse } from '../../../services/api';
import type { TeamHint } from '../../../services/teamSetup';
import { getErrorMessage } from '../../../utils/apiErrors';
import { hintFor, settingText, type SetupStepInfo } from '../../../utils/teamSetup';
import { RetentionField, SettingField, settingValue } from '../manage/SettingsTab';
import { useManagementMutation } from '../manage/managementRequests';
import TeamError from '../TeamError';
import HintNote, { ReasonField } from './HintNote';
import StepFrame, { type StepProps } from './StepFrame';

// ========== SETTINGS IN SETUP ==========
// The Settings tab's own fields and its own save, a few at a time. Changing one here or there is the
// same change.
export default function SettingsStep({ step, settings, hints, onSaved, onReload, teamId, onDone, onSkip, onPrevious, onDirty }: StepProps & {
  step: SetupStepInfo;
  settings: TeamSettingResponse[];
  hints: TeamHint[];
  onSaved: (setting: TeamSettingResponse) => void;
  onReload: () => void;
}) {
  const [drafts, setDrafts] = useState<Record<string, unknown>>({});
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const { busy, error, run } = useManagementMutation();

  const shown = step.settings.flatMap((key) => settings.filter((setting) => setting.key === key));
  const inputFor = (setting: TeamSettingResponse) => (setting.key in drafts ? drafts[setting.key] : setting.value);
  const reasonFor = (key: string) => reasons[key]?.trim() ?? '';
  // A changed value, or a reason for keeping the value as it is.
  const changes = shown.filter((setting) => setting.may_change && (reasonFor(setting.key) !== ''
    || JSON.stringify(settingValue(setting, inputFor(setting))) !== JSON.stringify(setting.value)));

  const save = () => void run('save', 'Could not save this step.', async () => {
    const failed: Record<string, string> = {};
    for (const setting of changes) {
      const reason = reasonFor(setting.key);
      try {
        const { data } = await teamApi.setSetting(teamId, setting.key, {
          value: settingValue(setting, inputFor(setting)), version: setting.version, ...(reason ? { reason } : {}),
        });
        onSaved(data);
        setDrafts(({ [setting.key]: _saved, ...rest }) => rest);
        setReasons(({ [setting.key]: _said, ...rest }) => rest);
      } catch (err) {
        failed[setting.key] = getErrorMessage(err, 'Could not save this setting.');
      }
    }
    setErrors(failed);
    if (!Object.keys(failed).length) await onDone();
  });

  const reloadStep = () => { setDrafts({}); setReasons({}); setErrors({}); onReload(); };

  return <StepFrame busy={Boolean(busy)} error={error} dirty={changes.length > 0} onSubmit={save} onSkip={onSkip} onPrevious={onPrevious} onDirty={onDirty}>
    {shown.map((setting) => {
      const hint = hintFor(hints, setting.key);
      const change = (value: unknown) => setDrafts((current) => ({ ...current, [setting.key]: value }));
      const props = { setting, input: inputFor(setting), busy: Boolean(busy), onChange: change };
      return <Stack key={setting.key} spacing={1}>
        {/* The training list is chosen on its own tab, since choosing one replaces the team's courses. */}
        {setting.key === 'training.start'
          ? <Box>
            <Typography>Training list: <strong>{settingText(setting.key, setting.value)}</strong></Typography>
            <Button component={RouterLink} to={`/teams/${teamId}/manage?tab=training`} variant="outlined" sx={{ minHeight: 44, mt: 1 }}>
              {setting.value == null ? 'Choose courses' : 'Open the training list'}</Button>
          </Box>
          : setting.key.startsWith('retention.') ? <RetentionField {...props} /> : <SettingField {...props} options={{}} />}
        {/* Offers Reload when someone else saved this setting first; that drops what was typed here. */}
        {errors[setting.key] && <TeamError message={errors[setting.key]} onReload={reloadStep} />}
        <HintNote hint={hint} />
        {hint && setting.may_change && <ReasonField value={reasons[setting.key] ?? ''} disabled={Boolean(busy)}
          onChange={(reason) => setReasons((current) => ({ ...current, [setting.key]: reason }))} />}
      </Stack>;
    })}
  </StepFrame>;
}
