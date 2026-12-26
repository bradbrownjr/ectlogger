import { useCallback, useEffect, useState } from 'react';
import { Alert, Box, Button, Chip, CircularProgress, Collapse, List, ListItem, ListItemText, Paper, Stack, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import TeamError from '../TeamError';
import { useManagementMutation } from '../manage/managementRequests';
import { useAuth } from '../../../contexts/AuthContext';
import { teamLibraryApi, type TeamLibraryConfirmations, type TeamLibraryItemDetail } from '../../../services/api';
import { getErrorMessage } from '../../../utils/apiErrors';
import { formatDate } from '../../../utils/dateUtils';
import { libraryPersonLabel } from '../../../utils/teamLibrary';

type Person = NonNullable<TeamLibraryConfirmations['people']>[number];

// ========== READ AND UNDERSTOOD ==========
// Shows only while a library editor has this item asking teammates to confirm they have read it. A member
// sees their own answer; staff also see who has answered, and record it for a member with no account. It is
// not training: nothing else reads it and nothing waits for it.
export default function ReadAndUnderstood({ teamId, item, onChanged, onReload }: {
  teamId: number;
  item: TeamLibraryItemDetail;
  onChanged: (item: TeamLibraryItemDetail) => void;
  onReload: () => void;
}) {
  const { user } = useAuth();
  const [team, setTeam] = useState<TeamLibraryConfirmations>();
  const [loadError, setLoadError] = useState('');
  const [open, setOpen] = useState(false);
  const [recording, setRecording] = useState<Person>();
  const { busy, error, run, clearError } = useManagementMutation();
  const mine = item.confirmation;
  const version = item.adoption;
  const staff = item.actions.see_confirmations;

  const load = useCallback(() => {
    if (!staff) { setTeam(undefined); return () => undefined; }
    let active = true;
    teamLibraryApi.confirmations(teamId, item.id).then(({ data }) => { if (active) { setTeam(data); setLoadError(''); } })
      .catch((err) => { if (active) setLoadError(getErrorMessage(err, 'Could not load who has read this.')); });
    return () => { active = false; };
    // The version in force and the viewer's own answer both change the list.
  }, [teamId, item.id, staff, version?.version_id, mine?.confirmed_at]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => load(), [load]);

  if (!version || (!mine && !staff)) return null;
  const confirm = () => void run('confirm', 'Could not save your answer.', async () =>
    onChanged((await teamLibraryApi.confirm(teamId, item.id, version.version_id)).data));
  const record = () => recording && void run('record', 'Could not record it.', async () => {
    setTeam((await teamLibraryApi.recordConfirmation(teamId, item.id, recording.member.membership_id, version.version_id)).data);
    setRecording(undefined);
  });
  const said = (row: { confirmed_at: string | null; number: number | null; recorded_by: string | null }) =>
    `Version ${row.number}, ${formatDate(row.confirmed_at ?? '', user?.prefer_utc)}${row.recorded_by ? `, recorded by ${row.recorded_by}` : ''}`;

  return (
    <Paper component="section" aria-labelledby="read-and-understood" sx={{ p: { xs: 2, sm: 3 } }}>
      <Stack spacing={1.5}>
        <Typography id="read-and-understood" variant="h6" component="h2">Read and understood</Typography>
        {error && !recording && <TeamError message={error} onReload={() => { clearError(); onReload(); }} />}
        {/* ---------- The viewer's own answer ---------- */}
        {mine && (mine.confirmed_at
          ? <Typography>You confirmed this. {said(mine)}.</Typography>
          : <Box>
            <Typography sx={{ mb: 1 }}>Your team asks you to confirm that you have read this and understand it.</Typography>
            <Button variant="contained" color="success" disabled={Boolean(busy) || !item.actions.confirm} onClick={confirm} sx={{ minHeight: 44 }}>I have read and understood this</Button>
          </Box>)}
        {/* ---------- Staff: the count, and the names when they are asked for ---------- */}
        {loadError && <Alert severity="error">{loadError}</Alert>}
        {staff && !team && !loadError && <CircularProgress size={24} aria-label="Loading who has read this" />}
        {team && <Box>
          <Stack
            direction="row"
            useFlexGap
            spacing={1}
            sx={{
              flexWrap: "wrap",
              alignItems: "center"
            }}>
            <Typography>{team.confirmed} confirmed, {team.not_confirmed} not confirmed yet</Typography>
            {/* Names go only to viewers who may see the directory. */}
            {team.people && team.people.length > 0 && <Button variant="outlined" color="inherit" aria-expanded={open} onClick={() => setOpen(!open)} sx={{ minHeight: 44 }}>{open ? 'Hide names' : 'Show names'}</Button>}
          </Stack>
          <Collapse in={open} unmountOnExit>
            <List disablePadding>
              {(team.people ?? []).map((person) => <ListItem key={person.member.membership_id} disableGutters divider sx={{ gap: 1, flexWrap: 'wrap', minHeight: 56 }}>
                <ListItemText primary={libraryPersonLabel(person.member) || 'Unnamed member'} secondary={person.confirmed_at ? said(person) : undefined} sx={{ minWidth: 0, flex: '1 1 160px', overflowWrap: 'anywhere' }} />
                {!person.confirmed_at && <Chip size="small" variant="outlined" label="Not confirmed yet" />}
                {/* A member with no account can't answer here, so staff write it down for them. */}
                {person.may_record && <Button variant="outlined" onClick={() => { clearError(); setRecording(person); }} sx={{ minHeight: 44 }}>Record</Button>}
              </ListItem>)}
            </List>
          </Collapse>
        </Box>}
      </Stack>
      {recording && <MemberDialog title="Record that they have read it?" action="Record" busy={Boolean(busy)} error={error} onClose={() => setRecording(undefined)} onSubmit={record}
        onReload={() => { setRecording(undefined); clearError(); onReload(); }}>
        <Typography>{libraryPersonLabel(recording.member) || 'This member'} has no account. This records that they told you they have read version {version.number} and understand it, with your callsign.</Typography>
      </MemberDialog>}
    </Paper>
  );
}
