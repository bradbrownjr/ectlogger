import { Avatar, Box, Chip, Stack } from '@mui/material';
import { PROGRAMS } from '../../utils/teams';

export function TeamAvatar({ name }: { name: string }) {
  const initials = name.trim().split(/\s+/).slice(0, 2).map((word) => word[0]).join('').toUpperCase();
  return <Avatar variant="rounded" aria-hidden="true" sx={{ bgcolor: 'primary.main', color: 'primary.contrastText', flexShrink: 0 }}>{initials}</Avatar>;
}

/** The team's callsign after its name. Nothing for a team without one. */
export function TeamCallsign({ callsign }: { callsign: string | null }) {
  return callsign ? <>{' '}<Box component="span" sx={{ color: 'text.secondary', whiteSpace: 'nowrap' }}>{callsign}</Box></> : null;
}

export function ProgramChips({ programs }: { programs: readonly string[] }) {
  if (!programs.length) return null;
  return (
    <Stack direction="row" useFlexGap spacing={0.75} sx={{
      flexWrap: "wrap"
    }}>
      {programs.map((program) => <Chip key={program} label={PROGRAMS[program] ?? program} size="small" variant="outlined" />)}
    </Stack>
  );
}
