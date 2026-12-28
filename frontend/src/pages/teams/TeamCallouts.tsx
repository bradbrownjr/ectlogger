import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Card, CardContent, CircularProgress, Container, Fab, Paper, Stack, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import BackArrow from '../../components/teams/BackArrow';
import { CalloutChips } from '../../components/teams/callouts/CalloutNotice';
import TitleLink from '../../components/shared/TitleLink';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { type TeamDetail } from '../../services/api';
import { teamCalloutApi, type CalloutList, type CalloutListItem } from '../../services/teamCallouts';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { answerText, countItems, EXERCISE_HEADING, isExpired, peopleText, timeLines } from '../../utils/callouts';
import { teamTime } from '../../utils/tagBoard';

// ========== ONE CALLOUT ==========
function CalloutCard({ item, to, zone, from }: { item: CalloutListItem; to: string; zone: string; from?: string }) {
  const late = isExpired(item) && !item.closed_at;
  return (
    <Card variant="outlined" sx={{ width: '100%', opacity: item.closed_at ? 0.75 : 1 }}><CardContent>
      <Typography variant="h6" component="h2" sx={{ overflowWrap: 'anywhere', lineHeight: 1.3 }}>
        {item.exercise && `${EXERCISE_HEADING}: `}<TitleLink to={to}>{item.title}</TitleLink>
      </Typography>
      {from && <Typography variant="body2">{from}</Typography>}
      <Box sx={{ my: 1 }}><CalloutChips exercise={item.exercise} stage={item.closed_at ? 'closed' : item.stage} program={item.program} /></Box>
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        Opened {teamTime(item.opened_at, zone)}{item.closed_at && `, closed ${teamTime(item.closed_at, zone)}`}
      </Typography>
      {!item.closed_at && item.answer_by && timeLines({ answer_by: item.answer_by, valid_until: null, next_update_at: null }, zone)
        .map(({ label, text }) => <Typography key={label} variant="body2">{label} {text}</Typography>)}
      {late && <Typography variant="body2">Expired {teamTime(item.valid_until, zone)}</Typography>}
      {/* The viewer's own answer, when they are on the version in force. */}
      {item.included && <Typography variant="body2" sx={{ mt: 1, fontWeight: 600 }}>Your answer: {answerText(item.my_answer, zone)}
        {item.my_answer && item.my_answer.revision < item.asked_number && `, to version ${item.my_answer.revision}. It has changed since.`}</Typography>}
      {!item.included && !item.counts && <Typography variant="body2" sx={{ mt: 1 }}>This deployment no longer includes you.</Typography>}
      {/* Staff: each fact counted by itself. */}
      {item.counts && <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mt: 1
        }}>
        {[peopleText(item.counts), ...countItems(item.counts).map(({ label, value }) => `${label} ${value}`)].join(' · ')}
      </Typography>}
    </CardContent></Card>
  );
}

// ========== TEAM CALLOUTS ==========
// Open ones first. Staff see all of them; a member sees the ones that name them.
function CalloutsPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const navigate = useNavigate();
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [list, setList] = useState<CalloutList>();
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    teamCalloutApi(teamId).list().then(({ data }) => { if (active) setList(data); }).catch((err) => {
      if (!active) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      setError(status === 404 ? 'Team unavailable.' : status === 403 ? "Only this team's members can see its deployments." : getErrorMessage(err, 'Could not load the deployments.'));
    });
    readTeam().then(({ data }) => { if (active) setTeam(data); }).catch(() => undefined);
    return () => { active = false; };
  }, [readTeam, teamId]);
  const add = () => navigate(`/teams/${teamId}/deployments/new`);
  const grid = { display: 'grid', gap: { xs: 2, sm: 3 }, gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(auto-fill, minmax(300px, 1fr))' } };
  const fromSection = list?.from_section ?? [];

  return (
    <Stack spacing={2}>
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
        {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
        Deployments
        {!hasBar && team && <Typography
          component="span"
          variant="subtitle1"
          sx={{
            color: "text.secondary",
            minWidth: 0
          }}>{team.name}</Typography>}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!list && !error && <CircularProgress aria-label="Loading the deployments" />}
      {list && team?.archived && <Alert severity="info">This team is archived. Its deployments can be read but not changed.</Alert>}
      {/* ========== THE SECTION'S, TO THIS COUNTY'S LEADERS ========== */}
      {fromSection.length > 0 && <Stack component="section" aria-label="From your section" spacing={1.5}>
        <Typography variant="h6" component="h2">From your section</Typography>
        <Box sx={grid}>{fromSection.map((item) => <Box key={item.id} sx={{ display: 'flex', minWidth: 0 }}>
          <CalloutCard item={item} from={item.section.name} to={`/teams/${item.section.id}/deployments/${item.id}`} zone={list!.timezone} /></Box>)}</Box>
        <Typography variant="h6" component="h2">From your team</Typography>
      </Stack>}
      {/* An email may not be seen for hours, so whoever opens one still makes the calls. */}
      {list?.may_open && <Typography sx={{
        color: "text.secondary"
      }}>People with an ECTLogger account are emailed. Call everyone else, and anyone who hasn't answered, and record their answers here.</Typography>}
      {list && !list.callouts.length && <Paper sx={{ p: { xs: 2, sm: 3 } }}>
        {list.may_open ? <Stack spacing={1.5} sx={{
          alignItems: "flex-start"
        }}>
          <Typography>Open a deployment to say what you need and work through a list of who to call.</Typography>
          <Button variant="contained" startIcon={<AddIcon />} sx={{ minHeight: 44 }} onClick={add}>Open a deployment</Button>
        </Stack> : <Typography sx={{
          color: "text.secondary"
        }}>{list.sees_all ? 'No deployments yet.' : 'No deployment has included you.'}</Typography>}
      </Paper>}
      {/* ========== CALLOUT CARDS (DESIGN.md "Card Grids") ========== */}
      {Boolean(list?.callouts.length) && <Box sx={grid}>
        {list?.callouts.map((item) => <Box key={item.id} sx={{ display: 'flex', minWidth: 0 }}><CalloutCard item={item} to={`/teams/${teamId}/deployments/${item.id}`} zone={list.timezone} /></Box>)}
      </Box>}
      {list?.may_open && <Tooltip title="Open a deployment"><Fab color="primary" aria-label="Open a deployment" sx={{ position: 'fixed', bottom: 16, right: 16 }} onClick={add}><AddIcon /></Fab></Tooltip>}
    </Stack>
  );
}

export default function TeamCallouts() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <CalloutsPage key={`${teamId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} />
  </Container>;
}
