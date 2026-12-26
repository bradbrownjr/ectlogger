import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Chip, CircularProgress, Container, Fab, Paper, Stack, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import BackArrow from '../../components/teams/BackArrow';
import MemberDialog from '../../components/teams/MemberDialog';
import AgencyCard from '../../components/teams/agencies/AgencyCard';
import { AgencyDialog, ContactDialog } from '../../components/teams/agencies/AgencyDialogs';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamAgencyApi, type TeamAgency, type TeamAgencyContact, type TeamAgencyList, type TeamDetail } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';

type Dialog =
  | { type: 'agency'; agency?: TeamAgency }
  | { type: 'archive'; agency: TeamAgency }
  | { type: 'contact'; agency: TeamAgency; contact?: TeamAgencyContact }
  | { type: 'remove'; agency: TeamAgency; contact: TeamAgencyContact };

// ========== TEAM AGENCIES ==========
// The agencies the team works for and the people there. Teammates read it (a member at a shelter
// needs the shelter manager's number); team administrators and whole-team roster managers
// (`may_manage`) change it. The agreement and notes come from the server only for them. People here
// are never team members: they are on this list only, never on the roster.
function AgenciesPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [list, setList] = useState<TeamAgencyList>();
  const [error, setError] = useState('');
  const [showArchived, setShowArchived] = useState(false);
  const [dialog, setDialog] = useState<Dialog>();
  const action = useManagementMutation();

  // ---------- Reading the list again after a change ----------
  const load = useCallback(() => {
    teamAgencyApi.list(teamId, showArchived)
      .then(({ data }) => { setList(data); setError(''); })
      .catch((err) => setError(axios.isAxiosError(err) && err.response?.status === 403
        ? "Only this team's members can see its agencies."
        : getErrorMessage(err, 'Could not load the agencies.')));
  }, [teamId, showArchived]);

  useEffect(() => {
    let active = true;
    readTeam().then(({ data }) => { if (active) setTeam(data); }).catch((err) => {
      if (active) setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the team.'));
    });
    return () => { active = false; };
  }, [readTeam, teamId]);
  useEffect(() => { load(); }, [load]);

  const manage = Boolean(list?.may_manage);
  const withNotes = Boolean(list?.may_see_notes);
  const agencies = list?.agencies ?? [];
  const open = (next: Dialog) => { action.clearError(); setDialog(next); };
  const closeDialog = () => { setDialog(undefined); action.clearError(); };

  const archive = (agency: TeamAgency) => void action.run('archive', 'Could not archive the agency.', async () => {
    await teamAgencyApi.archive(teamId, agency.id, agency.version);
    setDialog(undefined);
    load();
  });
  const restore = (agency: TeamAgency) => void action.run('restore', 'Could not restore the agency.', async () => {
    await teamAgencyApi.restore(teamId, agency.id, agency.version);
    load();
  });
  const remove = (agency: TeamAgency, contact: TeamAgencyContact) => void action.run('remove', 'Could not remove the contact.', async () => {
    await teamAgencyApi.removeContact(teamId, agency.id, contact.id, contact.version);
    setDialog(undefined);
    load();
  });

  return (
    <Stack spacing={2}>
      {/* ========== TITLE ROW: back to the team; Show archived on the right ========== */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
          {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
          Agencies
          {!hasBar && team && <Typography
            component="span"
            variant="subtitle1"
            sx={{
              color: "text.secondary",
              minWidth: 0
            }}>{team.name}</Typography>}
        </Typography>
        {/* Shows when the team has archived any agency. */}
        {Boolean(list?.archived_count) && <Chip size="small" clickable color={showArchived ? 'primary' : 'default'} variant={showArchived ? 'filled' : 'outlined'}
          label={`Show archived (${list?.archived_count})`} aria-pressed={showArchived} onClick={() => setShowArchived((v) => !v)} />}
      </Box>
      {error && <Alert severity="error">{error}</Alert>}
      {/* Restore errors show here; the others stay in their dialog. */}
      {action.error && !dialog && <Alert severity="error" onClose={action.clearError}>{action.error}</Alert>}
      {!list && !error && <CircularProgress aria-label="Loading the agencies" />}
      {team?.archived && <Alert severity="info">This team is archived. Its agencies can be read but not changed.</Alert>}

      {/* ========== EMPTY STATE ========== */}
      {list && !agencies.length && <Paper sx={{ p: { xs: 2, sm: 3 } }}>
        {manage ? <Stack spacing={1.5} sx={{
          alignItems: "flex-start"
        }}>
          <Typography>Record your county EMA and any other agency the team works for, with the people members may need to call.</Typography>
          <Button variant="contained" startIcon={<AddIcon />} sx={{ minHeight: 44 }} onClick={() => open({ type: 'agency' })}>Add an agency</Button>
        </Stack> : <Typography sx={{
          color: "text.secondary"
        }}>No agencies recorded yet.</Typography>}
      </Paper>}

      {/* ========== AGENCY CARDS (DESIGN.md "Card Grids") ========== */}
      {agencies.length > 0 && <Box sx={{
        display: 'grid', gap: { xs: 2, sm: 3 },
        gridTemplateColumns: { xs: '1fr', sm: 'repeat(auto-fit, minmax(max(300px, calc(100% / 6 - 20px)), 1fr))' },
      }}>
        {agencies.map((agency) => <Box key={agency.id} sx={{ display: 'flex', minWidth: 0 }}>
          <AgencyCard agency={agency} manage={manage}
            onEdit={() => open({ type: 'agency', agency })}
            onArchive={() => open({ type: 'archive', agency })}
            onRestore={() => restore(agency)}
            onAddContact={() => open({ type: 'contact', agency })}
            onEditContact={(contact) => open({ type: 'contact', agency, contact })} />
        </Box>)}
      </Box>}

      {/* ========== FLOATING ACTION BUTTON: agency staff add an agency ========== */}
      {manage && <Tooltip title="Add an agency"><Fab color="primary" aria-label="Add an agency" sx={{ position: 'fixed', bottom: 16, right: 16 }}
        onClick={() => open({ type: 'agency' })}><AddIcon /></Fab></Tooltip>}

      {/* ========== DIALOGS ========== */}
      {dialog?.type === 'agency' && <AgencyDialog teamId={teamId} agency={dialog.agency} withNotes={withNotes} onClose={closeDialog} onSaved={load} />}
      {dialog?.type === 'contact' && <ContactDialog teamId={teamId} agency={dialog.agency} contact={dialog.contact} withNotes={withNotes}
        onRemove={() => { if (dialog.contact) open({ type: 'remove', agency: dialog.agency, contact: dialog.contact }); }}
        onClose={closeDialog} onSaved={load} />}
      {dialog?.type === 'archive' && <MemberDialog title={`Archive ${dialog.agency.name}?`} action="Archive" color="error" busy={Boolean(action.busy)}
        error={action.error} onClose={closeDialog} onSubmit={() => archive(dialog.agency)} onReload={() => { closeDialog(); load(); }}>
        <Typography>It leaves the list and keeps its contacts. You can restore it from Show archived.</Typography>
      </MemberDialog>}
      {dialog?.type === 'remove' && <MemberDialog title={`Remove ${dialog.contact.name}?`} action="Remove" color="error" busy={Boolean(action.busy)}
        error={action.error} onClose={closeDialog} onSubmit={() => remove(dialog.agency, dialog.contact)} onReload={() => { closeDialog(); load(); }}>
        <Typography>Their name and contact details are deleted from {dialog.agency.name}.</Typography>
      </MemberDialog>}
    </Stack>
  );
}

export default function TeamAgencies() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const id = Number(teamId);
  if (!Number.isSafeInteger(id) || id < 1) return <Container maxWidth="lg" sx={{ mt: 4 }}><Alert severity="info">Team unavailable.</Alert></Container>;
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    {/* Sign-in and admin mode change what the server sends, so the page starts over when either does. */}
    <AgenciesPage key={`${id}-${user?.id}-${adminModeOpen}`} teamId={id} />
  </Container>;
}
