import { useEffect, useState } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Paper, Stack, Typography } from '@mui/material';
import ChecklistIcon from '@mui/icons-material/Checklist';
import BackArrow from '../../components/teams/BackArrow';
import TeamTabs from '../../components/teams/TeamTabs';
import FieldsTab from '../../components/teams/manage/FieldsTab';
import HistoryTab from '../../components/teams/manage/HistoryTab';
import PermissionsTab from '../../components/teams/manage/PermissionsTab';
import SectionTab from '../../components/teams/manage/SectionTab';
import SettingsTab from '../../components/teams/manage/SettingsTab';
import TabletsTab from '../../components/teams/manage/TabletsTab';
import TeamDetailsTab from '../../components/teams/manage/TeamDetailsTab';
import TrainingTab from '../../components/teams/manage/TrainingTab';
import UnitsTab from '../../components/teams/manage/UnitsTab';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, type TeamDetail } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { managementTabs } from '../../utils/teams';

// ========== TEAM MANAGEMENT ==========
function ManagementPage({ teamId }: { teamId: number }) {
  const [params, setParams] = useSearchParams();
  const [team, setTeam] = useState<TeamDetail>();
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const [visited, setVisited] = useState<string[]>([]);
  const refreshTeam = () => setRevision((value) => value + 1);

  useEffect(() => {
    if (!Number.isSafeInteger(teamId) || teamId < 1) return;
    let active = true;
    teamApi.get(teamId).then(({ data }) => {
      if (active) { setTeam(data); setError(''); }
    }).catch((err) => {
      if (!active) return;
      setTeam(undefined);
      setError(axios.isAxiosError(err) && err.response?.status === 404
        ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the team.'));
    });
    return () => { active = false; };
  }, [teamId, revision]);

  const tabs = team ? managementTabs(team.actions) : [];
  const requested = params.get('tab');
  const tabId = tabs.find(({ id }) => id === requested)?.id ?? tabs[0]?.id;

  // Replace a missing or disallowed URL tab with the first available tab.
  useEffect(() => {
    if (tabId) setVisited((current) => current.includes(tabId) ? current : [...current, tabId]);
    if (tabId && tabId !== requested) {
      setParams((current) => {
        const next = new URLSearchParams(current);
        next.set('tab', tabId);
        return next;
      }, { replace: true });
    }
  }, [requested, setParams, tabId]);

  const selectTab = (nextTab: string) => {
    setParams((current) => {
      const next = new URLSearchParams(current);
      next.set('tab', nextTab);
      return next;
    });
  };

  if (!Number.isSafeInteger(teamId) || teamId < 1) return <Alert severity="info">Team unavailable.</Alert>;

  return <Stack spacing={2}>
    {/* ========== TITLE AND TEAM BACK LINK ========== */}
    <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex',
      alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
      <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />
      Manage team
      {team && <Typography component="span" variant="subtitle1" color="text.secondary" sx={{ minWidth: 0 }}>{team.name}</Typography>}
    </Typography>
    {/* Guided setup can be opened again at any time (team administrators). */}
    {team?.actions.see_setup && <Box><Button component={RouterLink} to={`/teams/${teamId}/setup`} variant="outlined"
      startIcon={<ChecklistIcon />} sx={{ minHeight: 44 }}>Setup</Button></Box>}
    {error && <Alert severity="error">{error}</Alert>}
    {!team && !error && <CircularProgress aria-label="Loading team" />}
    {/* A direct URL still needs at least one management action from the API. */}
    {team && !tabId && <Paper sx={{ p: { xs: 2, sm: 3 } }}><Typography>You do not have permission to manage this team.</Typography></Paper>}
    {team && tabId && <TeamTabs label="Manage team" tabs={tabs} value={tabId} onChange={selectTab}>
      {/* The two forms keep their unsaved edits between tabs while access still allows them. */}
      {team.actions.edit_team && (tabId === 'team' || visited.includes('team')) &&
        <div hidden={tabId !== 'team'}><TeamDetailsTab team={team} onUpdate={setTeam} /></div>}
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
    </TeamTabs>}
  </Stack>;
}

export default function TeamManage() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();

  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <ManagementPage key={`${teamId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} />
  </Container>;
}
