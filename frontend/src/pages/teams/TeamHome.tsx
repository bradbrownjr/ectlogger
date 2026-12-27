import { useEffect, useState } from 'react';
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Chip, CircularProgress, Container, Link, List, ListItem, ListItemButton, ListItemText, Paper, Stack, Typography } from '@mui/material';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import HistoryIcon from '@mui/icons-material/History';
import OpenNow from '../../components/teams/OpenNow';
import ComingUp from '../../components/teams/boards/ComingUp';
import { StartPlanned } from '../../components/teams/boards/PlannedActions';
import { dashboardHeading } from '../../components/teams/dashboardHeading';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { activitySections } from '../../components/teams/teamAreas';
import type { Planned } from '../../services/teamPlanned';
import type { Header } from '../../services/teamTagBoards';
import TeamArchivedNotice from '../../components/teams/TeamArchivedNotice';
import TeamNets from '../../components/teams/TeamNets';
import SectionSummary from '../../components/teams/SectionSummary';
import GettingStarted from '../../components/teams/GettingStarted';
import AdminRequestPanel from '../../components/teams/AdminRequestPanel';
import NeedsAttention from '../../components/teams/NeedsAttention';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, type TeamSectionLinkResponse, type TeamSectionShare } from '../../services/api';
import { teamAdminRequestApi, type AdminRequestState } from '../../services/teamAdminRequests';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { EXERCISE_HEADING, waitingForMe } from '../../utils/callouts';
import { activityPath } from '../../utils/activities';
import { teamTime } from '../../utils/tagBoard';

const panelPadding = { p: { xs: 2, sm: 3 } };

// ========== LINKED TEAMS ==========
function SectionLinks({ links }: { links: TeamSectionLinkResponse[] }) {
  return (
    <Paper component="section" sx={panelPadding}>
      <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Teams</Typography>
      {links.length ? <List disablePadding>{links.map((link, index) => {
        const content = <><ListItemText primary={link.name} secondary={link.region} sx={{ minWidth: 0, overflowWrap: 'anywhere' }} />{link.may_open && link.status === 'pending' && <Chip size="small" label="Pending" variant="outlined" />}{!link.may_open && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{link.status === 'pending' ? 'Pending' : 'Linked'}</Typography>}{link.may_open && <ChevronRightIcon fontSize="small" color="action" />}</>;
        return <ListItem key={link.id} disablePadding divider={index < links.length - 1}>
          {/* Only rows the API says are visible link to the team page. */}
          {link.may_open ? <ListItemButton component={RouterLink} to={`/teams/${link.team_id}`} sx={{ minHeight: 48, gap: 1 }}>{content}</ListItemButton> : <Box sx={{ display: 'flex', alignItems: 'center', minHeight: 48, width: '100%', px: 2, gap: 1 }}>{content}</Box>}
        </ListItem>;
      })}</List> : <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>No teams linked.</Typography>}
    </Paper>
  );
}

// ========== RECENT ACTIVITY RECORDS ==========
function RecentRecords({ teamId, boards }: { teamId: number; boards?: Header[] }) {
  // The activity list already says whether there is anything for this viewer to read.
  const records = (boards ?? []).filter((board) => board.closed_at && (board.has_notes || board.has_report))
    .sort((a, b) => Date.parse(b.closed_at!) - Date.parse(a.closed_at!)).slice(0, 3);
  if (!records.length) return null;
  return <Paper component="section" variant="outlined" aria-labelledby="recent-records">
    <Box sx={dashboardHeading}>
      <HistoryIcon color="primary" fontSize="small" />
      <Typography component="h2" variant="subtitle1" id="recent-records" sx={{ flex: 1 }}>What you missed</Typography>
      <Link component={RouterLink} to={`${activityPath(teamId)}#${activitySections.past}`}
        sx={{ minHeight: 44, display: 'inline-flex', alignItems: 'center' }}>Past activities</Link>
    </Box>
    <List disablePadding>{records.map((board, index) => <ListItem key={board.id} disablePadding divider={index < records.length - 1}>
      <ListItemButton component={RouterLink} to={activityPath(teamId, board.id)} sx={{ minHeight: 48, gap: 1, overflowWrap: 'anywhere' }}>
        <ListItemText primary={board.name} secondary={[
          teamTime(board.opened_at, board.timezone), board.has_notes && 'Notes', board.has_report && 'After-action report',
        ].filter(Boolean).join(' · ')} />
        <Typography variant="body2" color="primary">Read</Typography>
      </ListItemButton>
    </ListItem>)}</List>
  </Paper>;
}

// ========== TEAM DASHBOARD ==========
export default function TeamHome() {
  const { teamId } = useParams();
  const { user, isAuthenticated } = useAuth();
  const { team, error, readTeam, boards, plans, locations, callouts, reloadActivities } = useTeamWorkspace();
  usePageName(team?.name);
  const navigate = useNavigate();
  const [share, setShare] = useState<TeamSectionShare>();
  const [links, setLinks] = useState<TeamSectionLinkResponse[]>();
  const [extraError, setExtraError] = useState('');
  const [adminRequest, setAdminRequest] = useState<AdminRequestState>();
  const [starting, setStarting] = useState<Planned>();
  const [reload, setReload] = useState(0);

  // Section leadership reads the share here. The team's roster staff have the roster instead.
  const readsShare = team?.kind === 'team' && team.actions.see_section_share && !team.actions.see_full_roster;
  const readsLinks = team?.kind === 'section' && team.actions.see_members_view;
  const readsRequest = isAuthenticated && team?.actions.see_members_view;
  const loaded = team?.id;
  useEffect(() => {
    if (!loaded) return;
    let active = true;
    setExtraError('');
    const fail = () => { if (active) setExtraError('Could not load all team information.'); };
    if (readsShare) void teamApi.sectionShare(loaded, false, false, false).then(({ data }) => { if (active) setShare(data); }).catch(fail);
    if (readsLinks) void teamApi.sectionLinks(loaded).then(({ data }) => { if (active) setLinks(data); }).catch(fail);
    if (readsRequest) void teamAdminRequestApi.get(loaded).then(({ data }) => { if (active) setAdminRequest(data); }).catch(() => undefined);
    return () => { active = false; };
  }, [loaded, readsShare, readsLinks, readsRequest, reload]);

  const requestChanged = () => {
    setReload((value) => value + 1);
    void readTeam(true).catch(() => undefined);
  };
  const id = Number(teamId);
  const unavailable = !Number.isSafeInteger(id) || id < 1 || (axios.isAxiosError(error) && error.response?.status === 404);
  const upcoming = plans?.filter((plan) => !plan.cancelled && !plan.past).slice(0, 2) ?? [];

  return <Container maxWidth={false} sx={{ px: { xs: 1.5, sm: 2 }, mt: 1.5, mb: 4, pb: 12 }}><Stack spacing={1.5}>
    {unavailable && <Paper sx={panelPadding}><Typography variant="h5" component="h1">Team unavailable</Typography></Paper>}
    {!unavailable && Boolean(error) && <Alert severity="error">{getErrorMessage(error, 'Could not load the team.')}</Alert>}
    {!team && !error && !unavailable && <Box><CircularProgress aria-label="Loading team" /></Box>}
    {team && <>
      {/* ========== WARNINGS AND REQUESTS ========== */}
      {/* An unanswered or changed deployment comes first while this viewer can still answer. */}
      {!team.archived && waitingForMe(callouts).map((item) => <Alert key={item.id} severity="warning" action={<Button color="inherit" component={RouterLink}
        to={`/teams/${team.id}/deployments/${item.id}`} sx={{ minHeight: 44 }}>Answer</Button>}>
        {item.exercise ? `${EXERCISE_HEADING} deployment` : 'Deployment'}: {item.title}. {item.my_answer ? 'It has changed since you answered.' : 'No answer from you yet.'}
      </Alert>)}
      <TeamArchivedNotice team={team} />
      <AdminRequestPanel place="top" teamId={team.id} state={adminRequest} onChanged={requestChanged} />
      {extraError && <Alert severity="error">{extraError}</Alert>}
      {/* ========== DASHBOARD PANELS ========== */}
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'minmax(0, 2fr) minmax(0, 1fr)' },
        alignItems: 'start', gap: 1.5, '& > :empty': { display: 'none' }, '& > :only-child, & > :first-child:has(+ :empty)': { gridColumn: '1 / -1' } }}>
        <Stack spacing={1.5} sx={{ minWidth: 0 }}>
          <OpenNow teamId={team.id} boards={boards} locations={locations} reload={reloadActivities} />
          <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(2, minmax(0, 1fr))' },
            alignItems: 'start', gap: 1.5, '& > :only-child': { gridColumn: '1 / -1' } }}>
            {!!upcoming.length && <ComingUp team={team.id} plans={upcoming} start={setStarting} answered={reloadActivities} dashboard />}
            <TeamNets team={team} preferUtc={user?.prefer_utc} />
          </Box>
        </Stack>
        <Stack spacing={1.5} sx={{ minWidth: 0 }}>
          {/* First steps come before other work. Only team administrators of an open team may work through setup. */}
          {isAuthenticated && team.actions.manage_grants && <GettingStarted teamId={team.id} userId={user?.id}
            setupUnfinished={Boolean(team.setup_unfinished)} />}
          {/* Attention is personal, and leaves the space free for viewers with nothing due. */}
          {isAuthenticated && <NeedsAttention teamId={team.id} />}
          <RecentRecords teamId={team.id} boards={boards} />
        </Stack>
      </Box>
      {share && readsShare && <SectionSummary share={share} />}
      {links && readsLinks && <SectionLinks links={links} />}
      {starting && <StartPlanned team={team.id} plan={starting} dismiss={() => setStarting(undefined)} go={(started) => {
        reloadActivities(); navigate(activityPath(team.id, started));
      }} />}
      <AdminRequestPanel place="bottom" teamId={team.id} state={adminRequest} onChanged={requestChanged} />
    </>}
  </Stack></Container>;
}
