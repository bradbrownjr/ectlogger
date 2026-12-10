import type { ReactNode } from 'react';
import { Box, Chip, MenuItem, Stack, TextField, Typography, type TextFieldProps } from '@mui/material';
import type { TeamMemberResponse } from '../../services/api';
import { DISPOSITION_LABELS, memberLabel, PARTICIPATION_LABELS, STAGE_LABELS } from '../../utils/teams';

// Stage chips. The member page header leaves out the participation chips: its own tab shows them.
export function MemberBadges({ member, participation = true }: { member: TeamMemberResponse; participation?: boolean }) {
  return <Stack direction="row" useFlexGap flexWrap="wrap" spacing={0.5}>
    {member.stage && <Chip size="small" label={memberLabel(STAGE_LABELS, member.stage)} />}
    {member.historical_disposition && <Chip size="small" variant="outlined" label={memberLabel(DISPOSITION_LABELS, member.historical_disposition)} />}
    {participation && member.participation?.map((place) => <Chip key={place} size="small" variant="outlined" label={memberLabel(PARTICIPATION_LABELS, place)} />)}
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
// "Mar 4, 2026", as the record's header writes dates. A bare date is a calendar
// date, so it is read in UTC and never shifts a day.
const RECORD_DATE: Intl.DateTimeFormatOptions = { year: 'numeric', month: 'short', day: 'numeric' };
export function recordDate(value?: string | null) {
  if (!value) return 'Unknown';
  return value.length === 10
    ? new Date(value + 'T00:00:00Z').toLocaleDateString(undefined, { ...RECORD_DATE, timeZone: 'UTC' })
    : new Date(value).toLocaleDateString(undefined, RECORD_DATE);
}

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
