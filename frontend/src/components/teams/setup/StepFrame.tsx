import type { FormEvent, ReactNode } from 'react';
import { Box, Stack } from '@mui/material';
import FormWizardFooter from '../../forms/FormWizardFooter';
import { ManagementButton } from '../manage/ManagementControls';
import TeamError from '../TeamError';

// ========== ONE SETUP STEP ==========
// The error, the step's own fields and the footer. Every step can be skipped; the main button saves
// what changed, or marks the step done as it stands.

/** What a step needs from the page. */
export interface StepProps {
  teamId: number;
  /** Mark the step done and open the next one. */
  onDone: () => Promise<void>;
  onSkip: () => void;
  onPrevious?: () => void;
}

export default function StepFrame({ busy, error, onReload, dirty, disabled, onSubmit, onSkip, onPrevious, children }: {
  busy: boolean;
  error: string;
  onReload?: () => void;
  /** Something on the step has changed, so the button says Save. */
  dirty: boolean;
  disabled?: boolean;
  onSubmit: () => void;
  onSkip: () => void;
  onPrevious?: () => void;
  children: ReactNode;
}) {
  const submit = (event: FormEvent) => { event.preventDefault(); onSubmit(); };
  return <Box component="form" onSubmit={submit}>
    <Stack spacing={2}>
      {error && <TeamError message={error} onReload={onReload} />}
      {children}
    </Stack>
    <Box component="fieldset" disabled={busy} sx={{ m: 0, p: 0, border: 0, minInlineSize: 0, '& .MuiButton-root': { minHeight: 44 } }}>
      <FormWizardFooter cancelLabel="Skip" onCancel={onSkip} onPrevious={onPrevious}>
        <ManagementButton variant="contained" type="submit" busy={busy} disabled={disabled}>{dirty ? 'Save and continue' : 'Continue'}</ManagementButton>
      </FormWizardFooter>
    </Box>
  </Box>;
}
