import { Avatar, Chip, Stack } from '@mui/material';
import type { Team } from './fixtures';

export function TeamAvatar({ team }: { team: Team }) {
  return (
    <Avatar
      variant="rounded"
      aria-hidden="true"
      sx={{ bgcolor: 'primary.main', color: 'primary.contrastText', flexShrink: 0 }}
    >
      {team.initials}
    </Avatar>
  );
}

export function ProgramChips({ programs }: { programs: Team['programs'] }) {
  if (!programs.length) return null;

  return (
    <Stack direction="row" useFlexGap flexWrap="wrap" spacing={0.75}>
      {programs.map((program) => <Chip key={program} label={program} size="small" variant="outlined" />)}
    </Stack>
  );
}
