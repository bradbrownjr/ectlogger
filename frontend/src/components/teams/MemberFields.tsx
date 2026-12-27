import type { ReactNode } from 'react';
import { Box, Chip, MenuItem, Stack, TextField, Typography, type TextFieldProps } from '@mui/material';
import type { TeamMemberResponse } from '../../services/api';
import { DISPOSITION_LABELS, memberLabel, PARTICIPATION_LABELS, STAGE_LABELS } from '../../utils/teams';
import { recordDate } from '../../utils/dateUtils';

// Stage chips. The member page header leaves out the participation chips: its own tab shows them.
export function MemberBadges({ member, participation = true }: { member: TeamMemberResponse; participation?: boolean }) {
  return (
    <Stack direction="row" useFlexGap spacing={0.5} sx={{
      flexWrap: "wrap"
    }}>
      {member.stage && <Chip size="small" label={memberLabel(STAGE_LABELS, member.stage)} />}
      {member.historical_disposition && <Chip size="small" variant="outlined" label={memberLabel(DISPOSITION_LABELS, member.historical_disposition)} />}
      {participation && member.participation?.map((place) => <Chip key={place} size="small" variant="outlined" label={memberLabel(PARTICIPATION_LABELS, place)} />)}
    </Stack>
  );
}

export function MemberFieldValue({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Box sx={{ overflowWrap: 'anywhere' }}>
      <Typography component="div" variant="body2" sx={{
        color: "text.secondary"
      }}>{label}</Typography>
      <Typography component="div" sx={{ whiteSpace: 'pre-wrap' }}>{children}</Typography>
    </Box>
  );
}

export function MemberSelect({ choices, ...props }: TextFieldProps & { choices: Readonly<Record<string, string>> }) {
  return <TextField {...props} select fullWidth>
    {Object.entries(choices).map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
  </TextField>;
}

export function MemberDateField({ slotProps, ...props }: TextFieldProps) {
  return (
    <TextField {...props} type="date" fullWidth slotProps={{
      ...slotProps, inputLabel: { shrink: true }
    }} />
  );
}

export { recordDate };

// ========== FIELD GRID ==========
// Short fields sit two to a row from md up; one column on a phone. A multiline field or a section
// heading spans the row (Full).
export function FieldGrid({ children }: { children: ReactNode }) {
  return <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: 'repeat(2, minmax(0, 1fr))' }, gap: 2, alignItems: 'start' }}>
    {children}
  </Box>;
}

export function Full({ children }: { children: ReactNode }) {
  return <Box sx={{ gridColumn: '1 / -1', minWidth: 0 }}>{children}</Box>;
}
