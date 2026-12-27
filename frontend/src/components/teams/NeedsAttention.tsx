import { useEffect, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Alert, Box, List, ListItem, ListItemButton, ListItemIcon, ListItemText, Paper, Typography } from '@mui/material';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import ErrorOutlineIcon from '@mui/icons-material/ErrorOutlineOutlined';
import HourglassEmptyIcon from '@mui/icons-material/HourglassEmpty';
import ScheduleIcon from '@mui/icons-material/Schedule';
import WarningAmberOutlinedIcon from '@mui/icons-material/WarningAmberOutlined';
import { dashboardHeading } from './dashboardHeading';
import { teamApi } from '../../services/api';
import { attentionRows, type AttentionRow } from '../../utils/teams';

// ========== NEEDS ATTENTION (TEAM-MANAGEMENT-NOTES 5.1) ==========
// What the signed-in viewer may act on, soonest first, each row linking to where it is fixed. The API
// decides who sees which row (backend routers/teams_attention.py); a viewer with nothing to act on
// gets no rows, and then this renders nothing at all, not an empty panel.
export default function NeedsAttention({ teamId }: { teamId: number }) {
  const [rows, setRows] = useState<AttentionRow[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    setRows(null); setFailed(false);
    teamApi.attention(teamId)
      .then(({ data }) => { if (active) setRows(attentionRows(teamId, data.items)); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [teamId]);

  if (failed) return <Alert severity="error">Could not load what needs attention.</Alert>;
  if (!rows?.length) return null;
  return (
    <Paper component="section" aria-labelledby="needs-attention" variant="outlined">
      <Box sx={dashboardHeading}>
        <WarningAmberOutlinedIcon color="primary" fontSize="small" />
        <Typography id="needs-attention" variant="subtitle1" component="h2">Needs attention</Typography>
      </Box>
      <List disablePadding>{rows.map((row, index) => <ListItem key={row.key} disablePadding divider={index < rows.length - 1}>
        <ListItemButton component={RouterLink} to={row.to} sx={{ minHeight: 48, gap: 1 }}>
          {/* Overdue rows carry the error colour and icon; due-soon rows a clock; a row with nothing for the viewer to do an hourglass. */}
          <ListItemIcon sx={{ minWidth: 0 }}>{row.overdue ? <ErrorOutlineIcon color="error" fontSize="small" />
            : row.quiet ? <HourglassEmptyIcon color="action" fontSize="small" /> : <ScheduleIcon color="action" fontSize="small" />}</ListItemIcon>
          <ListItemText primary={row.text} sx={{ minWidth: 0, overflowWrap: 'anywhere' }} slotProps={{
            primary: row.quiet ? { color: 'text.secondary' } : undefined
          }} />
          <ChevronRightIcon fontSize="small" color="action" />
        </ListItemButton>
      </ListItem>)}</List>
    </Paper>
  );
}
