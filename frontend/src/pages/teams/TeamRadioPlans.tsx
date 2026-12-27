import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Card, CardContent, Chip, CircularProgress, Container, Fab, IconButton, Paper, Stack, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import FileUploadOutlinedIcon from '@mui/icons-material/FileUploadOutlined';
import BackArrow from '../../components/teams/BackArrow';
import { MethodDetail } from '../../components/teams/radio/PlanVersionView';
import { SensitiveText } from '../../components/shared/Sensitive';
import TitleLink from '../../components/shared/TitleLink';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { type TeamDetail } from '../../services/api';
import { teamRadioPlanApi, type RadioPlan, type RadioPlanList } from '../../services/teamRadioPlans';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { byRole, channelTitle, PLAN_KINDS, shownVersion, versionLine } from '../../utils/radioPlan';

// ========== ONE PLAN ==========
// Its name, what it is for, its version, and the lines under each role.
function PlanCard({ plan, to }: { plan: RadioPlan; to: string }) {
  const version = shownVersion(plan);
  if (!version) return null;
  return (
    <Card variant="outlined" sx={{ width: '100%', opacity: plan.archived ? 0.75 : 1 }}><CardContent>
      <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1, flexWrap: 'wrap', mb: 0.5 }}>
        <Typography variant="h6" component="h2" sx={{ flex: '1 1 auto', minWidth: 0, overflowWrap: 'anywhere', lineHeight: 1.3 }}>
          <TitleLink to={to}>{version.name}</TitleLink>
        </Typography>
        {/* Staff only: the server sends a draft to nobody else. */}
        {plan.draft && <Chip size="small" color="warning" variant="outlined" label={plan.adopted ? 'Newer draft' : 'Draft'} />}
        {plan.archived && <Chip size="small" variant="outlined" label="Archived" />}
      </Box>
      {plan.adopted && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{versionLine(plan.adopted, plan.adopted.timezone)}</Typography>}
      {version.purpose && <Typography variant="body2" sx={{ mt: 0.5, overflowWrap: 'anywhere' }}><SensitiveText text={version.purpose} /></Typography>}
      <Box component="dl" sx={{ m: 0, mt: 1, display: 'grid', gridTemplateColumns: 'max-content minmax(0, 1fr)', columnGap: 1.5, rowGap: 0.5 }}>
        {byRole(version.entries).map((group) => <Box key={group.role} sx={{ display: 'contents' }}>
          <Typography component="dt" variant="body2" sx={{
            color: "text.secondary"
          }}>{group.label}</Typography>
          <Box component="dd" sx={{ m: 0, minWidth: 0 }}>
            {group.entries.map((entry) => <Typography key={entry.id} variant="body2" sx={{ overflowWrap: 'anywhere' }}>
              {entry.channel ? channelTitle(entry.channel) : <>{PLAN_KINDS[entry.kind]}: <MethodDetail entry={entry} /></>}
            </Typography>)}
          </Box>
        </Box>)}
      </Box>
    </CardContent></Card>
  );
}

// ========== TEAM RADIO PLANS ==========
// Teammates read the adopted plans; staff also see drafts and archived ones; team administrators and
// library editors (`may_edit`) add and change them.
function PlansPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const navigate = useNavigate();
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [list, setList] = useState<RadioPlanList>();
  const [error, setError] = useState('');
  const [showArchived, setShowArchived] = useState(false);

  const load = useCallback(() => {
    let active = true;
    teamRadioPlanApi.list(teamId, showArchived).then(({ data }) => { if (active) { setList(data); setError(''); } }).catch((err) => {
      if (!active) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      setError(status === 404 ? 'Team unavailable.' : status === 403 ? "Only this team's members can see its radio plans."
        : getErrorMessage(err, 'Could not load the radio plans.'));
    });
    return () => { active = false; };
  }, [teamId, showArchived]);
  useEffect(() => load(), [load]);
  useEffect(() => {
    let active = true;
    readTeam().then(({ data }) => { if (active) setTeam(data); }).catch(() => undefined);
    return () => { active = false; };
  }, [readTeam, teamId]);

  const add = () => navigate(`/teams/${teamId}/radio-plans/new`);
  return (
    <Stack spacing={2}>
      {/* ========== TITLE ROW: back to the team; Show archived on the right ========== */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
          {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
          Radio plans
          {!hasBar && team && <Typography
            component="span"
            variant="subtitle1"
            sx={{
              color: "text.secondary",
              minWidth: 0
            }}>{team.name}</Typography>}
        </Typography>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
          {/* Shows to staff when the team has archived a plan. */}
          {Boolean(list?.archived_count) && <Chip size="small" clickable color={showArchived ? 'primary' : 'default'} variant={showArchived ? 'filled' : 'outlined'}
            label={`Show archived (${list?.archived_count})`} aria-pressed={showArchived} onClick={() => setShowArchived((v) => !v)} />}
          {/* Shows when the team response allows a radio plan import. */}
          {team?.may_import_kinds?.includes('radio_plans') && <Tooltip title="Import radio plans">
            <IconButton size="small" aria-label="Import radio plans" onClick={() => navigate(`/teams/${teamId}/roster/import?kind=radio_plans`)}><FileUploadOutlinedIcon fontSize="small" /></IconButton>
          </Tooltip>}
        </Box>
      </Box>
      {error && <Alert severity="error">{error}</Alert>}
      {!list && !error && <CircularProgress aria-label="Loading the radio plans" />}
      {list && team?.archived && <Alert severity="info">This team is archived. Its radio plans can be read but not changed.</Alert>}

      {/* ========== EMPTY STATE ========== */}
      {list && !list.plans.length && <Paper sx={{ p: { xs: 2, sm: 3 } }}>
        {list.may_edit ? <Stack spacing={1.5} sx={{
          alignItems: "flex-start"
        }}>
          <Typography>List the channels your team uses in an emergency, what to try when one fails, and when to listen.</Typography>
          <Button variant="contained" startIcon={<AddIcon />} sx={{ minHeight: 44 }} onClick={add}>Add a radio plan</Button>
        </Stack> : <Typography sx={{
          color: "text.secondary"
        }}>No radio plans yet.</Typography>}
      </Paper>}

      {/* ========== PLAN CARDS (DESIGN.md "Card Grids") ========== */}
      {Boolean(list?.plans.length) && <Box sx={{ display: 'grid', gap: { xs: 2, sm: 3 }, gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(auto-fit, minmax(300px, 1fr))' } }}>
        {list?.plans.map((plan) => <Box key={plan.id} sx={{ display: 'flex', minWidth: 0 }}><PlanCard plan={plan} to={`/teams/${teamId}/radio-plans/${plan.id}`} /></Box>)}
      </Box>}

      {/* ========== FLOATING ACTION BUTTON: editors add a plan ========== */}
      {list?.may_edit && <Tooltip title="Add a radio plan"><Fab color="primary" aria-label="Add a radio plan" sx={{ position: 'fixed', bottom: 16, right: 16 }} onClick={add}><AddIcon /></Fab></Tooltip>}
    </Stack>
  );
}

export default function TeamRadioPlans() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <PlansPage key={`${teamId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} />
  </Container>;
}
