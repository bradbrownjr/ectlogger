import { Box, Button, Chip, Stack, Typography } from '@mui/material';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutlineOutlined';
import type { SetupStepKey, SetupStepStatus } from '../../../services/teamSetup';
import { SETUP_STEPS } from '../../../utils/teamSetup';
import { stripedRows } from '../manage/ManagementControls';

export type SummaryLines = Record<SetupStepKey, { label?: string; value: string }[]>;

// ========== SUMMARY ==========
// What the team has, step by step, whether or not Setup was ever used. Edit is missing on an
// archived team.
export default function SetupSummary({ steps, lines, mayChange, onEdit }: {
  steps: readonly { key: SetupStepKey; status: SetupStepStatus | null }[];
  lines: SummaryLines;
  mayChange: boolean;
  onEdit: (step: SetupStepKey) => void;
}) {
  return (
    <Stack component="ul" sx={stripedRows}>
      {SETUP_STEPS.map(({ key, title }) => {
        const status = steps.find((step) => step.key === key)?.status;
        return (
          <Box component="li" key={key} sx={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 1 }}>
            <Box sx={{ minWidth: 0, py: 0.75, overflowWrap: 'anywhere' }}>
              <Typography component="h3" variant="subtitle1" sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: 1 }}>
                {title}
                {status === 'done' && <CheckCircleOutlineIcon color="success" fontSize="small" titleAccess="Done" />}
                {status === 'skipped' && <Chip size="small" variant="outlined" label="Skipped" />}
              </Typography>
              {lines[key].map((line, index) => <Typography key={index} variant="body2" sx={{
                color: "text.secondary"
              }}>
                {line.label && `${line.label}: `}{line.value}</Typography>)}
            </Box>
            {mayChange && <Button onClick={() => onEdit(key)} aria-label={`Edit ${title}`} sx={{ minHeight: 44, minWidth: 44, flexShrink: 0 }}>Edit</Button>}
          </Box>
        );
      })}
    </Stack>
  );
}
