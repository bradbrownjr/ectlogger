import { useEffect, useState } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, CircularProgress, Container, List, ListItem, ListItemButton, ListItemText, Paper, Stack, Typography } from '@mui/material';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import FieldsTab from '../../components/teams/manage/FieldsTab';
import HistoryTab from '../../components/teams/manage/HistoryTab';
import PermissionsTab from '../../components/teams/manage/PermissionsTab';
import SectionTab from '../../components/teams/manage/SectionTab';
import SettingsTab from '../../components/teams/manage/SettingsTab';
import TabletsTab from '../../components/teams/manage/TabletsTab';
import TeamDetailsTab from '../../components/teams/manage/TeamDetailsTab';
import TrainingTab from '../../components/teams/manage/TrainingTab';
import UnitsTab from '../../components/teams/manage/UnitsTab';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { type TeamDetail } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { managementTabs } from '../../utils/teams';

// ========== TEAM MANAGEMENT ==========
function ManagementPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam, updateTeam } = useTeamWorkspace();
  const [params] = useSearchParams();
  const [team, setTeam] = useState<TeamDetail>();
  const [error, setError] = useState('');
  const [visited, setVisited] = useState<string[]>([]);
  const refreshTeam = () => {
    void readTeam(true).then(({ data }) => { setTeam(data); setError(''); }).catch((err) => {
      setTeam(undefined);
      setError(getErrorMessage(err, 'Could not load the team.'));
    });
  };

  useEffect(() => {
    if (!Number.isSafeInteger(teamId) || teamId < 1) return;
    let active = true;
    readTeam().then(({ data }) => {
      if (active) { setTeam(data); setError(''); }
    }).catch((err) => {
      if (!active) return;
      setTeam(undefined);
      setError(axios.isAxiosError(err) && err.response?.status === 404
        ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the team.'));
    });
    return () => { active = false; };
  }, [readTeam, teamId]);

  const tabs = team ? managementTabs(team.actions) : [];
  const requested = params.get('tab');
  // ?tab=settings opens one section; anything else, or one this viewer may not open, is the list.
  const section = tabs.find(({ id }) => id === requested);
  const tabId = section?.id;
  usePageName(team?.name);

  // The two forms keep unsaved edits while the viewer goes back to the list and in again.
  useEffect(() => {
    if (tabId) setVisited((current) => current.includes(tabId) ? current : [...current, tabId]);
  }, [tabId]);

  if (!Number.isSafeInteger(teamId) || teamId < 1) return <Alert severity="info">Team unavailable.</Alert>;

  return (
    <Stack spacing={2}>
      {/* ========== TITLE AND TEAM BACK LINK ========== */}
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex',
        alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
        {section ? <BackArrow to={`/teams/${teamId}/manage`} label="Back to Manage team" />
          : !hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
        {section?.label ?? 'Manage team'}
        {!hasBar && team && !section && <Typography
          component="span"
          variant="subtitle1"
          sx={{
            color: "text.secondary",
            minWidth: 0
          }}>{team.name}</Typography>}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!team && !error && <CircularProgress aria-label="Loading team" />}
      {/* A direct URL still needs at least one management action from the API. */}
      {team && !tabs.length && <Paper sx={{ p: { xs: 2, sm: 3 } }}><Typography>You do not have permission to manage this team.</Typography></Paper>}
      {/* ========== THE LIST: every section in view, each with what it is for (DESIGN.md "Section Lists") ========== */}
      {team && !section && !!tabs.length && <Paper component="nav" aria-label="Manage team">
        <List disablePadding>
          {/* Guided setup can be opened again at any time (team administrators). */}
          {[...(team.actions.see_setup ? [{ id: 'setup', label: 'Setup', about: 'The first questions about how your team works, and the reasons for its choices.', to: `/teams/${teamId}/setup` }] : []),
            ...tabs.map(({ id, label, about }) => ({ id, label, about, to: `/teams/${teamId}/manage?tab=${id}` }))]
            .map((row, index, rows) => <ListItem key={row.id} disablePadding divider={index < rows.length - 1}>
              <ListItemButton component={RouterLink} to={row.to} sx={{ minHeight: 64, px: { xs: 2, sm: 3 }, gap: 1 }}>
                <ListItemText primary={row.label} secondary={row.about} slotProps={{
                  primary: { sx: { fontWeight: 'bold' } }
                }} />
                <ChevronRightIcon color="action" />
              </ListItemButton>
            </ListItem>)}
        </List>
      </Paper>}
      {/* ========== ONE SECTION ========== */}
      {team && <Paper sx={section ? { p: { xs: 2, sm: 3 } } : { display: 'none' }}>
        {/* The two forms keep their unsaved edits between tabs while access still allows them. */}
        {team.actions.edit_team && (tabId === 'team' || visited.includes('team')) &&
          <div hidden={tabId !== 'team'}><TeamDetailsTab team={team} onUpdate={(detail) => { setTeam(detail); updateTeam(detail); }} /></div>}
        {tabId === 'units' && <UnitsTab teamId={teamId} />}
        {tabId === 'permissions' && <PermissionsTab teamId={teamId} refreshTeam={refreshTeam} />}
        {team.actions.change_settings && (tabId === 'settings' || visited.includes('settings')) &&
          <div hidden={tabId !== 'settings'}><SettingsTab teamId={teamId} hintBasis={`${team.programs.join()}/${team.country}`} /></div>}
        {/* ========== TEAM FIELDS ========== */}
        {tabId === 'fields' && team.actions.change_settings && <FieldsTab teamId={teamId} />}
        {/* ========== TRAINING ========== */}
        {/* The team's training list (team administrators and whole-team roster managers). */}
        {tabId === 'training' && team.actions.manage_training && <TrainingTab teamId={teamId} />}
        {/* ========== SIGN-IN TABLETS ========== */}
        {tabId === 'tablets' && team.actions.manage_tag_devices && <TabletsTab teamId={teamId} />}
        {/* The team's own record of changes; the API sends it only to administrators and support. */}
        {tabId === 'history' && team.actions.see_history && <HistoryTab teamId={teamId} />}
        {/* Keep a new team-side request visible when moving between management tabs. */}
        {team.kind === 'team' && team.actions.link_section && (tabId === 'section' || visited.includes('section')) &&
          <div hidden={tabId !== 'section'}><SectionTab team={team} refreshTeam={refreshTeam} /></div>}
        {tabId === 'section' && team.kind === 'section' && <SectionTab team={team} refreshTeam={refreshTeam} />}
      </Paper>}
    </Stack>
  );
}

export default function TeamManage() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();

  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <TeamTrail />
    <ManagementPage key={`${teamId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} />
  </Container>;
}
