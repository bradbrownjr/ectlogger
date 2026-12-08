import { Link as RouterLink } from 'react-router-dom';
import { Box, Button, Paper, Typography } from '@mui/material';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import { TeamsMockFrame, useTeamsMock } from './TeamsMockLayout';

export function BackLink({ path, label }: { path: string; label: string }) {
  const { linkTo } = useTeamsMock();
  return <Box><Button component={RouterLink} to={linkTo(path)} startIcon={<ArrowBackIcon />} sx={{ minHeight: 44 }}>{label}</Button></Box>;
}

export function Unavailable() {
  return (
    <TeamsMockFrame>
      <BackLink path="/teams" label="Teams" />
      <Paper sx={{ p: { xs: 2, sm: 3 } }}>
        <Typography variant="h5" component="h1">Team unavailable</Typography>
      </Paper>
    </TeamsMockFrame>
  );
}
