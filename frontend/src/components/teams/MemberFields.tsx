import type { ReactNode } from 'react';
import { Box, Chip, MenuItem, Stack, TextField, Typography, type TextFieldProps } from '@mui/material';
import type { TeamMemberResponse } from '../../services/api';
import { DISPOSITION_LABELS, memberLabel, PARTICIPATION_LABELS, STAGE_LABELS } from '../../utils/teams';

export function MemberBadges({ member }: { member: TeamMemberResponse }) {
  return <Stack direction="row" useFlexGap flexWrap="wrap" spacing={0.5}>
    {member.stage && <Chip size="small" label={memberLabel(STAGE_LABELS, member.stage)} />}
    {member.historical_disposition && <Chip size="small" variant="outlined" label={memberLabel(DISPOSITION_LABELS, member.historical_disposition)} />}
    {member.participation?.map((place) => <Chip key={place} size="small" variant="outlined" label={memberLabel(PARTICIPATION_LABELS, place)} />)}
  </Stack>;
}

export function MemberFieldValue({ label, children }: { label: string; children: ReactNode }) {
  return <Box sx={{ overflowWrap: 'anywhere' }}>
    <Typography component="div" variant="body2" color="text.secondary">{label}</Typography>
    <Typography component="div" sx={{ whiteSpace: 'pre-wrap' }}>{children}</Typography>
  </Box>;
}

export function MemberSelect({ choices, ...props }: TextFieldProps & { choices: Readonly<Record<string, string>> }) {
  return <TextField {...props} select fullWidth>
    {Object.entries(choices).map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
  </TextField>;
}

export function MemberDateField(props: TextFieldProps) {
  return <TextField {...props} type="date" InputLabelProps={{ shrink: true }} fullWidth />;
}

// Date-only API fields should keep their calendar day in every time zone.
export function recordDate(value?: string | null) {
  if (!value) return 'Unknown';
  return value.length === 10
    ? new Date(value + 'T00:00:00Z').toLocaleDateString(undefined, { timeZone: 'UTC' })
    : new Date(value).toLocaleDateString();
}
