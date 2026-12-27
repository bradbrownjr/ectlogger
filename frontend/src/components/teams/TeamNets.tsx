import { useEffect, useState } from 'react';
import { Alert, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogContentText,
  DialogTitle, List, ListItem, ListItemText, Paper, Stack, Typography } from '@mui/material';
import SettingsInputAntennaIcon from '@mui/icons-material/SettingsInputAntenna';
import { dashboardHeading } from './dashboardHeading';
import { teamApi, type TeamIdentity, type TeamLinkedActivity } from '../../services/api';
import TeamOnlyChip from '../netview/TeamOnlyChip';
import TitleLink from '../shared/TitleLink';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatShortDateTime } from '../../utils/dateUtils';

type Activity = TeamIdentity & { kind: 'net' | 'schedule'; team_only: boolean };

export default function TeamNets({ team, preferUtc }: { team: TeamIdentity; preferUtc?: boolean }) {
  const [linked, setLinked] = useState<TeamLinkedActivity | null>(null);
  const [selected, setSelected] = useState<Activity | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    teamApi.linked(team.id).then(({ data }) => { if (active) setLinked(data); })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load nets and schedules.')); });
    return () => { active = false; };
  }, [team.id, reload]);

  const unlink = async () => {
    if (!selected || saving) return;
    setSaving(true);
    setError('');
    try {
      await teamApi.unlink(team.id, selected.kind, selected.id);
      setSelected(null);
      setLinked(null);
      // Reload the twenty most recent: an older net may now belong in the list.
      setReload((value) => value + 1);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not unlink this item.'));
    } finally {
      setSaving(false);
    }
  };

  // The same rows become outlined cards on phones and a divided list on desktop.
  const row = (activity: Activity, label?: string, date?: string | null) => (
    <ListItem key={activity.id} sx={{
      gap: 1, flexWrap: 'wrap', border: { xs: 1, md: 0 }, borderBottom: 1, borderColor: 'divider',
      borderRadius: { xs: 1, md: 0 }, mb: { xs: 1, md: 0 }, px: { xs: 1.5, md: 0 },
    }}>
      <ListItemText sx={{ minWidth: 0, overflowWrap: 'anywhere', flexBasis: '45%' }}
        primary={<TitleLink to={`/${activity.kind === 'schedule' ? 'scheduler' : 'nets'}/${activity.id}`}>{activity.name}</TitleLink>}
        secondary={date && formatShortDateTime(date, preferUtc)} />
      {activity.team_only && <TeamOnlyChip />}
      {label && <Chip label={label} size="small" variant="outlined" />}
      {linked?.may_unlink && <Button variant="text" sx={{ minHeight: 44 }} onClick={() => {
        setError(''); setSelected(activity);
      }}>Unlink</Button>}
    </ListItem>
  );

  return (
    <Paper component="section" variant="outlined" aria-labelledby="team-nets">
      <Box sx={dashboardHeading}>
        <SettingsInputAntennaIcon color="primary" fontSize="small" />
        <Typography id="team-nets" variant="subtitle1" component="h2">Team nets</Typography>
      </Box>
      <Stack spacing={1} sx={{ p: 1.5 }}>
        {error && !selected && <Alert severity="error">{error}</Alert>}
        {!linked && !error && <CircularProgress size={20} aria-label="Loading nets and schedules" />}
        {linked && !linked.schedules.length && !linked.nets.length &&
          <Typography sx={{
            color: "text.secondary"
          }}>{linked.may_unlink ? 'No nets yet. Link a net or schedule to this team.' : 'No nets yet.'}</Typography>}
        {!!linked?.schedules.length && <>
          <Typography variant="subtitle1" component="h3">Schedules</Typography>
          <List disablePadding>{linked.schedules.map((schedule) => row({ ...schedule, kind: 'schedule' },
            schedule.is_active ? undefined : 'Not active'))}</List>
        </>}
        {!!linked?.nets.length && <>
          <Typography variant="subtitle1" component="h3">Recent nets</Typography>
          <List disablePadding>{linked.nets.map((net) => row({ ...net, kind: 'net' },
            net.status.charAt(0).toUpperCase() + net.status.slice(1), net.started_at ?? net.scheduled_start_time))}</List>
        </>}
      </Stack>

      {/* ========== CONFIRM UNLINK ========== */}
      <Dialog open={!!selected} onClose={() => { if (!saving) setSelected(null); }}
        aria-labelledby="team-unlink-title" aria-describedby="team-unlink-description">
        <DialogTitle id="team-unlink-title" sx={{ overflowWrap: 'anywhere' }}>{selected?.team_only ? `Can't unlink ${selected.name}` : `Unlink ${selected?.name}?`}</DialogTitle>
        <DialogContent>
          <DialogContentText id="team-unlink-description">{selected?.team_only
            ? `This ${selected.kind} is team only, and unlinking it would open it to everyone. Ask its manager to turn Team only off first.`
            : `It stops counting toward ${team.name}. Nothing else about it changes.`}</DialogContentText>
          {error && <Alert severity="error">{error}</Alert>}
        </DialogContent>
        <DialogActions sx={{ flexWrap: 'wrap' }}>
          <Button variant="outlined" color="inherit" disabled={saving} sx={{ minHeight: 44 }} onClick={() => setSelected(null)}>{selected?.team_only ? 'Close' : 'Cancel'}</Button>
          {/* The server refuses a team only one (backend teams/activity.py) */}
          {!selected?.team_only && <Button variant="contained" color="error" disabled={saving} sx={{ minHeight: 44 }}
            startIcon={saving ? <CircularProgress size={20} /> : undefined} onClick={unlink}>Unlink</Button>}
        </DialogActions>
      </Dialog>
    </Paper>
  );
}
