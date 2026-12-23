import { useEffect, useState } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CardActionArea, Chip, CircularProgress, Container, Divider, Link, List, ListItem, ListItemButton, ListItemText, Paper, Stack, Typography } from '@mui/material';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import GroupsIcon from '@mui/icons-material/Groups';
import LibraryBooksIcon from '@mui/icons-material/LibraryBooks';
import Inventory2OutlinedIcon from '@mui/icons-material/Inventory2Outlined';
import AccountBalanceOutlinedIcon from '@mui/icons-material/AccountBalanceOutlined';
import PlaceOutlinedIcon from '@mui/icons-material/PlaceOutlined';
import SettingsInputAntennaIcon from '@mui/icons-material/SettingsInputAntenna';
import AssignmentTurnedInOutlinedIcon from '@mui/icons-material/AssignmentTurnedInOutlined';
import ChecklistIcon from '@mui/icons-material/Checklist';
import SettingsIcon from '@mui/icons-material/Settings';
import PersonAddAltIcon from '@mui/icons-material/PersonAddAlt';
import CampaignOutlinedIcon from '@mui/icons-material/CampaignOutlined';
import ScheduleIcon from '@mui/icons-material/Schedule';
import TeamTabs from '../../components/teams/TeamTabs';
import Activities from '../../components/teams/boards/Activities';
import TeamNets from '../../components/teams/TeamNets';
import SectionSummary from '../../components/teams/SectionSummary';
import SetupOffer from '../../components/teams/setup/SetupOffer';
import GettingStarted from '../../components/teams/GettingStarted';
import AdminRequestPanel from '../../components/teams/AdminRequestPanel';
import NeedsAttention from '../../components/teams/NeedsAttention';
import { ProgramChips } from '../../components/teams/TeamIdentity';
import { useAuth } from '../../contexts/AuthContext';
import { teamAgencyApi, teamApi, teamAssetApi, teamLibraryApi, teamLocationApi, type TeamAgency, type TeamAsset, type TeamDetail, type TeamLibraryItem, type TeamLocationList, type TeamSectionLinkResponse, type TeamSectionShare } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { mayManageTeam } from '../../utils/teams';
import { formatStatHours, hoursTileText } from '../../utils/teamHours';
import { teamAdminRequestApi, type AdminRequestState } from '../../services/teamAdminRequests';
import { teamCalloutApi, type CalloutList } from '../../services/teamCallouts';
import { teamOpenActionApi, type OpenAction } from '../../services/teamOpenActions';
import { teamRadioPlanApi, type RadioPlan } from '../../services/teamRadioPlans';
import { calloutsTileText, EXERCISE_HEADING, waitingForMe } from '../../utils/callouts';
import { radioPlansTileText } from '../../utils/radioPlan';
import { agenciesTileText, equipmentTileText, libraryTileText, locationsTileText, membersTileText, openActionsTileText } from '../../utils/teamHome';
import { activityAddress, activityPath } from '../../utils/activities';
import HomeTile from '../../components/teams/HomeTile';

const panelPadding = { p: { xs: 2, sm: 3 } };

// ========== LINKED TEAMS ==========
function SectionLinks({ links }: { links: TeamSectionLinkResponse[] }) {
  return <Paper component="section" sx={panelPadding}>
    <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Teams</Typography>
    {links.length ? <List disablePadding>{links.map((link, index) => {
      const content = <><ListItemText primary={link.name} secondary={link.region} sx={{ minWidth: 0, overflowWrap: 'anywhere' }} />{link.may_open && link.status === 'pending' && <Chip size="small" label="Pending" variant="outlined" />}{!link.may_open && <Typography variant="body2" color="text.secondary">{link.status === 'pending' ? 'Pending' : 'Linked'}</Typography>}{link.may_open && <ChevronRightIcon fontSize="small" color="action" />}</>;
      return <ListItem key={link.id} disablePadding divider={index < links.length - 1}>
        {/* Only rows the API says are visible link to the team page. */}
        {link.may_open ? <ListItemButton component={RouterLink} to={`/teams/${link.team_id}`} sx={{ minHeight: 48, gap: 1 }}>{content}</ListItemButton> : <Box sx={{ display: 'flex', alignItems: 'center', minHeight: 48, width: '100%', px: 2, gap: 1 }}>{content}</Box>}
      </ListItem>;
    })}</List> : <Typography variant="body2" color="text.secondary">No teams linked.</Typography>}
  </Paper>;
}

// ========== TEAM HOME ==========
export default function TeamHome() {
  // The open tab is in the address, so a refresh and the overdue email's button land on the right activity.
  const [params, setParams] = useSearchParams();
  const address = activityAddress(params);
  const tab = address.onTab ? 'activities' : 'overview';
  const setTab = (next: string) => setParams((current) => {
    const updated = new URLSearchParams(current);
    // Opening the tab lands on the list; an activity's own address opens it.
    updated.delete('board');
    updated.delete('activity');
    if (next === 'activities') updated.set('tab', next);
    else updated.delete('tab');
    return updated;
  });
  const { teamId } = useParams();
  const { user, isAuthenticated, adminModeOpen } = useAuth();
  const [team, setTeam] = useState<TeamDetail | null>(null);
  const [share, setShare] = useState<TeamSectionShare | null>(null);
  const [links, setLinks] = useState<TeamSectionLinkResponse[] | null>(null);
  const [error, setError] = useState('');
  const [extraError, setExtraError] = useState('');
  const [unavailable, setUnavailable] = useState(false);
  const [loading, setLoading] = useState(true);
  // What each tile counts. Undefined until read, or when the viewer may not read it: the tile then shows its plain description.
  const [libraryItems, setLibraryItems] = useState<TeamLibraryItem[]>();
  const [assets, setAssets] = useState<TeamAsset[]>();
  const [agencies, setAgencies] = useState<TeamAgency[]>();
  const [radioPlans, setRadioPlans] = useState<RadioPlan[]>();
  const [openActions, setOpenActions] = useState<OpenAction[]>();
  const [callouts, setCallouts] = useState<CalloutList>();
  const [locations, setLocations] = useState<TeamLocationList>();
  const [adminRequest, setAdminRequest] = useState<AdminRequestState>();
  // Raised after a request is sent or answered, so the page reads it and the viewer's permissions again.
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true); setLibraryItems(undefined); setAssets(undefined); setAgencies(undefined); setRadioPlans(undefined); setCallouts(undefined); setOpenActions(undefined); setLocations(undefined); setAdminRequest(undefined); setTeam(null); setShare(null); setLinks(null); setError(''); setExtraError(''); setUnavailable(false);
    const id = Number(teamId);
    if (!Number.isSafeInteger(id) || id < 1) { setUnavailable(true); setLoading(false); return () => { active = false; }; }
    teamApi.get(id).then(async (response) => {
      if (!active) return;
      const detail = response.data;
      setTeam(detail);
      setLoading(false);
      const requests: Promise<void>[] = [];
      // Section leadership reads the share here. The team's own roster staff have the
      // roster; their preview of the share belongs on the management page.
      if (detail.kind === 'team' && detail.actions.see_section_share && !detail.actions.see_full_roster) requests.push(teamApi.sectionShare(id).then((result) => { if (active) setShare(result.data); }));
      if (detail.kind === 'section' && detail.actions.see_members_view) requests.push(teamApi.sectionLinks(id).then((result) => { if (active) setLinks(result.data); }));
      // Tile counts are extras: a refused or failed read leaves that tile's plain description.
      requests.push(teamLibraryApi.list(id).then((result) => { if (active) setLibraryItems(result.data.items); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamAssetApi.list(id).then((result) => { if (active) setAssets(result.data.items); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamRadioPlanApi.list(id).then((result) => { if (active) setRadioPlans(result.data.plans); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamCalloutApi(id).list().then((result) => { if (active) setCallouts(result.data); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamOpenActionApi.list(id).then((result) => { if (active) setOpenActions(result.data.open); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamAgencyApi.list(id).then((result) => { if (active) setAgencies(result.data.agencies); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamLocationApi.list(id).then((result) => { if (active) setLocations(result.data); }).catch(() => undefined));
      if (isAuthenticated && detail.actions.see_members_view) requests.push(teamAdminRequestApi.get(id).then((result) => { if (active) setAdminRequest(result.data); }).catch(() => undefined));
      const results = await Promise.allSettled(requests);
      if (active && results.some((result) => result.status === 'rejected')) setExtraError('Could not load all team information.');
    }).catch((err) => {
      if (!active) return;
      if (axios.isAxiosError(err) && err.response?.status === 404) setUnavailable(true);
      else setError(getErrorMessage(err, 'Could not load the team.'));
      setLoading(false);
    });
    return () => { active = false; };
  }, [teamId, isAuthenticated, adminModeOpen, reload]);

  const mayManage = Boolean(team && mayManageTeam(team.actions));

  const overview = team && <Stack spacing={2}>
      {/* ========== A REQUEST FOR A NEW ADMINISTRATOR ========== */}
      <AdminRequestPanel place="top" teamId={team.id} state={adminRequest} onChanged={() => setReload((value) => value + 1)} />
      {/* ========== CALLOUTS WAITING FOR THE VIEWER ========== */}
      {/* Shows for each open callout that names them and has no answer from them to its current version. */}
      {waitingForMe(callouts).map((item) => <Alert key={item.id} severity="warning" action={<Button color="inherit" component={RouterLink}
        to={`/teams/${team.id}/deployments/${item.id}`} sx={{ minHeight: 44 }}>Answer</Button>}>
        {item.exercise ? `${EXERCISE_HEADING} deployment` : 'Deployment'}: {item.title}. {item.my_answer ? 'It has changed since you answered.' : 'No answer from you yet.'}
      </Alert>)}
      {/* ========== HOURS ========== */}
      {/* The member count is on the Members tile below. */}
      {team.stats && [team.stats.hours_this_month, team.stats.hours_this_year].some((hours) => hours != null) && <Box component="section" aria-label="Team hours" sx={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))', gap: 2 }}>
        {[{ label: 'Hours this month', value: team.stats.hours_this_month, period: '' }, { label: 'Hours this year', value: team.stats.hours_this_year, period: '?period=this-year' }].map(({ label, value, period }) => {
          if (value == null) return null;
          const figure = <><Typography variant="h5" component="div">{formatStatHours(value)}</Typography><Typography variant="body2" color="text.secondary">{label}</Typography></>;
          const padding = { p: { xs: 1, sm: 2 }, textAlign: 'center' };
          // A link only for those the API lets onto the Hours page.
          return <Paper key={label}>{team.actions.see_hours
            ? <CardActionArea component={RouterLink} to={`/teams/${team.id}/hours${period}`} sx={padding}>{figure}</CardActionArea>
            : <Box sx={padding}>{figure}</Box>}</Paper>;
        })}
      </Box>}
      {/* ========== SETUP ========== */}
      {/* Sent only to a team administrator, until Setup is finished or dismissed for the team. */}
      {isAuthenticated && team.setup_unfinished && <SetupOffer teamId={team.id} />}
      {/* ========== GETTING STARTED ========== */}
      {/* Team administrators of an open team only (the server applies the same rule: manage_grants). */}
      {isAuthenticated && team.actions.manage_grants && <GettingStarted key={`${team.id}:${user?.id}`} teamId={team.id} userId={user?.id} />}
      {/* ========== NEEDS ATTENTION ========== */}
      {/* Signed-in viewers only; renders nothing when the viewer has nothing to act on. */}
      {isAuthenticated && <NeedsAttention key={`${team.id}:${user?.id}:${adminModeOpen}`} teamId={team.id} />}
      {/* M3: Add training and capability attention when those records exist. */}
      {extraError && <Alert severity="error">{extraError}</Alert>}
      {/* Section share and section links appear only for eligible viewers. */}
      {share && <SectionSummary share={share} />}
      {links && <SectionLinks links={links} />}
      {/* ========== TILES: Members, Hours, Library, Equipment, Agencies, Callouts, Open actions, Radio plans, Locations (DESIGN.md "Card Grids") ========== */}
      <Box component="section" aria-label="Team sections" sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: 'repeat(auto-fit, minmax(180px, 1fr))' }, gap: { xs: 1.5, sm: 2 } }}>
        {/* Shows for whoever may see the directory; the roster page is its own check. */}
        {team.actions.see_directory && <HomeTile icon={<GroupsIcon />} title="Members" status={membersTileText(team.stats?.member_count)} to={`/teams/${team.id}/roster`} />}
        {/* Teammates and staff (access.may_see_hours), whether or not any time is recorded yet. */}
        {team.actions.see_hours && <HomeTile icon={<ScheduleIcon />} title="Hours" status={hoursTileText(team.stats)} to={`/teams/${team.id}/hours`} />}
        {/* What the viewer may read is the server's call, on the library page. */}
        <HomeTile icon={<LibraryBooksIcon />} title="Library" status={libraryTileText(libraryItems)} to={`/teams/${team.id}/library`} />
        {/* Teammates and staff only: the register is never public. */}
        {team.actions.see_members_view && <HomeTile icon={<Inventory2OutlinedIcon />} title="Equipment" status={equipmentTileText(assets)} to={`/teams/${team.id}/equipment`} />}
        {/* Teammates and staff only, the same people as the members' view (access.may_see_agencies). */}
        {team.actions.see_members_view && <HomeTile icon={<AccountBalanceOutlinedIcon />} title="Agencies" status={agenciesTileText(agencies)} to={`/teams/${team.id}/agencies`} />}
        {/* Staff always; a member once a callout has named them. */}
        {callouts && (callouts.sees_all || callouts.callouts.length > 0) && <HomeTile icon={<CampaignOutlinedIcon />} title="Deployments" status={calloutsTileText(callouts)} to={`/teams/${team.id}/deployments`} />}
        {/* Teammates and staff only (access.may_see_open_actions). */}
        {team.actions.see_members_view && <HomeTile icon={<AssignmentTurnedInOutlinedIcon />} title="Open actions" status={openActionsTileText(openActions)} to={`/teams/${team.id}/open-actions`} />}
        {/* Teammates and staff only (access.may_see_radio_plans). */}
        {team.actions.see_members_view && <HomeTile icon={<SettingsInputAntennaIcon />} title="Radio plans" status={radioPlansTileText(radioPlans)} to={`/teams/${team.id}/radio-plans`} />}
        {/* Teammates and staff only (access.may_see_locations); the page shows each viewer only what the server sent. */}
        {team.actions.see_members_view && <HomeTile icon={<PlaceOutlinedIcon />} title="Locations" status={locationsTileText(locations)} to={`/teams/${team.id}/locations`} />}
      </Box>
      <TeamNets key={`${team.id}:${user?.id}:${adminModeOpen}`} team={team} preferUtc={user?.prefer_utc} />
      {/* Shows for a member who isn't an administrator, while no request is waiting. */}
      <AdminRequestPanel place="bottom" teamId={team.id} state={adminRequest} onChanged={() => setReload((value) => value + 1)} />
  </Stack>;

  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}><Stack spacing={2}>
    {/* No back link: the top bar's Teams goes to the list, as Schedule and Nets do. */}
    {/* A 404 covers both hidden and missing teams. */}
    {unavailable && <Paper sx={panelPadding}><Typography variant="h5" component="h1">Team unavailable</Typography></Paper>}
    {error && <Alert severity="error">{error}</Alert>}
    {loading && <CircularProgress aria-label="Loading team" />}
    {/* A signed-out visitor who followed a link to an activity, to a public or a hidden team. */}
    {address.onTab && !isAuthenticated && !loading && <Alert severity="info"
      action={<Button color="inherit" component={RouterLink} sx={{ minHeight: 44 }}
        to={`/login?redirect=${encodeURIComponent(activityPath(teamId, address.id))}`}>Sign in</Button>}>
      Sign in to see this team's activities.
    </Alert>}
    {team && <>
      {/* ========== TEAM IDENTITY AND LINKS ========== */}
      <Paper component="header" sx={{ p: { xs: 2, sm: 4 } }}><Stack spacing={1.5}>
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere' }}><GroupsIcon sx={{ fontSize: { xs: 24, sm: 32 }, color: 'text.primary', flexShrink: 0 }} />{team.name}</Typography>
        {team.description && <Typography sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{team.description}</Typography>}
        <Stack spacing={0.75}>
          {(team.region || team.country) && <Typography variant="body2" color="text.secondary">{[team.region, team.country].filter(Boolean).join(', ')}</Typography>}
          {team.section && <Typography variant="body2" color="text.secondary">Reports to: <Link component={RouterLink} to={`/teams/${team.section.id}`}>{team.section.name}</Link></Typography>}
        </Stack>
        <ProgramChips programs={team.programs} />
        {(team.actions.see_directory || mayManage || team.actions.apply) && <><Divider /><Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
          {team.actions.see_directory && <Button component={RouterLink} to={`/teams/${team.id}/roster`} variant="contained" startIcon={<GroupsIcon />} sx={{ minHeight: 44 }}>Roster</Button>}
          {/* Management opens only when at least one management tab is available. */}
          {mayManage && <Button component={RouterLink} to={`/teams/${team.id}/manage`} variant="outlined" startIcon={<SettingsIcon />} sx={{ minHeight: 44 }}>Manage</Button>}
          {/* Roster managers read the decision log; administrators have it on Setup. */}
          {team.has_decisions && !team.actions.see_setup && <Button component={RouterLink} to={`/teams/${team.id}/setup`} variant="outlined" startIcon={<ChecklistIcon />} sx={{ minHeight: 44 }}>Decisions</Button>}
          {team.actions.apply && <Button component={RouterLink} to={`/teams/${team.id}/apply`} variant="contained" startIcon={<PersonAddAltIcon />} sx={{ minHeight: 44 }}>Apply</Button>}
        </Stack></>}
      </Stack></Paper>
      {/* Public visitors keep the existing overview without a private tab. */}
      {team.actions.see_tag_boards
        ? <TeamTabs label="Team" tabs={[{ id: 'overview', label: 'Overview' }, { id: 'activities', label: 'Activities' }]}
            value={tab} onChange={setTab}>
            {tab === 'activities' ? <Activities key={`${team.id}:${user?.id}`} team={team.id} locations={locations?.locations ?? []} /> : overview}
          </TeamTabs>
        : overview}
    </>}
  </Stack></Container>;
}
