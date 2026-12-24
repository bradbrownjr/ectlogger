import { useEffect, useState } from 'react';
import { Link as RouterLink, Navigate, useParams, useSearchParams, useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Chip, CircularProgress, Container, Link, List, ListItem, ListItemButton, ListItemText, Paper, Stack, Typography } from '@mui/material';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import GroupsIcon from '@mui/icons-material/Groups';
import LibraryBooksIcon from '@mui/icons-material/LibraryBooks';
import Inventory2OutlinedIcon from '@mui/icons-material/Inventory2Outlined';
import AccountBalanceOutlinedIcon from '@mui/icons-material/AccountBalanceOutlined';
import CalendarMonthIcon from '@mui/icons-material/CalendarMonth';
import MapOutlinedIcon from '@mui/icons-material/MapOutlined';
import SummarizeOutlinedIcon from '@mui/icons-material/SummarizeOutlined';
import CellTowerIcon from '@mui/icons-material/CellTower';
import PlaceOutlinedIcon from '@mui/icons-material/PlaceOutlined';
import SettingsInputAntennaIcon from '@mui/icons-material/SettingsInputAntenna';
import AssignmentTurnedInOutlinedIcon from '@mui/icons-material/AssignmentTurnedInOutlined';
import ChecklistIcon from '@mui/icons-material/Checklist';
import PrintOutlinedIcon from '@mui/icons-material/PrintOutlined';
import SettingsIcon from '@mui/icons-material/Settings';
import PersonAddAltIcon from '@mui/icons-material/PersonAddAlt';
import CampaignOutlinedIcon from '@mui/icons-material/CampaignOutlined';
import ScheduleIcon from '@mui/icons-material/Schedule';
import BadgeOutlinedIcon from '@mui/icons-material/BadgeOutlined';
import HowToRegOutlinedIcon from '@mui/icons-material/HowToRegOutlined';
import OpenNow, { useActivities } from '../../components/teams/OpenNow';
import ComingUp from '../../components/teams/boards/ComingUp';
import { StartPlanned } from '../../components/teams/boards/PlannedActions';
import type { Planned } from '../../services/teamPlanned';
import { nextPlanned } from '../../utils/planned';
import TeamArchivedNotice from '../../components/teams/TeamArchivedNotice';
import TeamNets from '../../components/teams/TeamNets';
import SectionSummary from '../../components/teams/SectionSummary';
import GettingStarted from '../../components/teams/GettingStarted';
import AdminRequestPanel from '../../components/teams/AdminRequestPanel';
import NeedsAttention from '../../components/teams/NeedsAttention';
import { ProgramChips } from '../../components/teams/TeamIdentity';
import { useAuth } from '../../contexts/AuthContext';
import { countySheetApi, teamAgencyApi, teamApi, teamAssetApi, teamCoverageApi, teamLibraryApi, teamLocationApi, type SectionCountyRow, type TeamAgency, type TeamAsset, type TeamCoverageData, type TeamDetail, type TeamLibraryItem, type TeamLocationList, type TeamSectionLinkResponse, type TeamSectionShare } from '../../services/api';
import { countiesTileText } from '../../utils/countySheets';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { mayManageTeam } from '../../utils/teams';
import { hoursTileText } from '../../utils/teamHours';
import { teamAdminRequestApi, type AdminRequestState } from '../../services/teamAdminRequests';
import { teamCalloutApi, type CalloutList } from '../../services/teamCallouts';
import { teamOpenActionApi, type OpenAction } from '../../services/teamOpenActions';
import { teamRadioPlanApi, type RadioPlan } from '../../services/teamRadioPlans';
import { calloutsTileText, EXERCISE_HEADING, waitingForMe } from '../../utils/callouts';
import { radioPlansTileText } from '../../utils/radioPlan';
import { activitiesTileText, agenciesTileText, equipmentTileText, libraryTileText, locationsTileText, rosterTileText, openActionsTileText } from '../../utils/teamHome';
import { coverageTileText } from '../../utils/teamCoverage';
import { activityPath, movedActivityPath } from '../../utils/activities';
import HomeTile from '../../components/teams/HomeTile';
import PageToolbar from '../../components/shared/PageToolbar';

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
  const [params] = useSearchParams();
  const { teamId } = useParams();
  const { user, isAuthenticated, adminModeOpen } = useAuth();
  // Activities was a tab here, and its links are in emails and on printed QR codes.
  const moved = movedActivityPath(teamId, params);
  const [team, setTeam] = useState<TeamDetail | null>(null);
  usePageName(team?.name);
  const [share, setShare] = useState<TeamSectionShare | null>(null);
  const [links, setLinks] = useState<TeamSectionLinkResponse[] | null>(null);
  const [counties, setCounties] = useState<SectionCountyRow[] | null>(null);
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
  const [coverage, setCoverage] = useState<TeamCoverageData>();
  const [adminRequest, setAdminRequest] = useState<AdminRequestState>();
  // Raised after a request is sent or answered, so the page reads it and the viewer's permissions again.
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true); setLibraryItems(undefined); setAssets(undefined); setAgencies(undefined); setRadioPlans(undefined); setCallouts(undefined); setOpenActions(undefined); setLocations(undefined); setCoverage(undefined); setAdminRequest(undefined); setTeam(null); setShare(null); setLinks(null); setError(''); setExtraError(''); setUnavailable(false);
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
      if (detail.actions.see_counties) requests.push(countySheetApi.counties(id).then((result) => { if (active) setCounties(result.data.counties); }).catch(() => undefined));
      requests.push(teamLibraryApi.list(id).then((result) => { if (active) setLibraryItems(result.data.items); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamAssetApi.list(id).then((result) => { if (active) setAssets(result.data.items); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamRadioPlanApi.list(id).then((result) => { if (active) setRadioPlans(result.data.plans); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamCalloutApi(id).list().then((result) => { if (active) setCallouts(result.data); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamOpenActionApi.list(id).then((result) => { if (active) setOpenActions(result.data.open); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamAgencyApi.list(id).then((result) => { if (active) setAgencies(result.data.agencies); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamLocationApi.list(id).then((result) => { if (active) setLocations(result.data); }).catch(() => undefined));
      if (detail.actions.see_members_view) requests.push(teamCoverageApi.get(id).then((result) => { if (active) setCoverage(result.data); }).catch(() => undefined));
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

  const activities = useActivities(team?.id, Boolean(team?.actions.see_tag_boards));
  const next = nextPlanned(activities.plans);
  const [starting, setStarting] = useState<Planned>();
  const navigate = useNavigate();
  // The viewer's own record. Admin mode reads the team as support and has none.
  const [myRecord, setMyRecord] = useState<number | null>(null);
  const seesMembers = Boolean(team?.actions.see_members_view);
  useEffect(() => {
    setMyRecord(null);
    if (!team?.id || !seesMembers || !isAuthenticated || adminModeOpen) return undefined;
    let active = true;
    teamApi.me(team.id).then(({ data }) => { if (active) setMyRecord(data.membership_id); }).catch(() => undefined);
    return () => { active = false; };
  }, [team?.id, seesMembers, isAuthenticated, adminModeOpen]);

  const mayManage = Boolean(team && mayManageTeam(team.actions));

  const overview = team && <Stack spacing={2}>
      <TeamArchivedNotice team={team} />
      {/* ========== A REQUEST FOR A NEW ADMINISTRATOR ========== */}
      <AdminRequestPanel place="top" teamId={team.id} state={adminRequest} onChanged={() => setReload((value) => value + 1)} />
      {/* ========== CALLOUTS WAITING FOR THE VIEWER ========== */}
      {/* Shows for each open callout that names them and has no answer from them to its current version.
          Not on an archived team, where nobody can answer. */}
      {!team.archived && waitingForMe(callouts).map((item) => <Alert key={item.id} severity="warning" action={<Button color="inherit" component={RouterLink}
        to={`/teams/${team.id}/deployments/${item.id}`} sx={{ minHeight: 44 }}>Answer</Button>}>
        {item.exercise ? `${EXERCISE_HEADING} deployment` : 'Deployment'}: {item.title}. {item.my_answer ? 'It has changed since you answered.' : 'No answer from you yet.'}
      </Alert>)}
      {/* ========== OPEN NOW ========== */}
      <OpenNow teamId={team.id} boards={activities.boards} reload={activities.reload} />
      {extraError && <Alert severity="error">{extraError}</Alert>}
      {/* ========== TILES: the one way into each area (DESIGN.md "One Way In") ========== */}
      <Box component="section" aria-label="Team sections" sx={{ display: 'grid', gridTemplateColumns: { xs: 'repeat(2, minmax(0, 1fr))', sm: 'repeat(auto-fill, minmax(200px, 1fr))' }, gap: { xs: 1.5, sm: 2 } }}>
        {/* Section members and leadership see the calendar. */}
        {team.actions.see_section_calendar && <HomeTile icon={<CalendarMonthIcon />} title="Section calendar" status="Nets and planned activities" to={`/teams/${team.id}/calendar`} />}
        {/* A section's leadership only (access.may_see_counties). */}
        {team.actions.see_counties && <HomeTile icon={<MapOutlinedIcon />} title="Counties" status={countiesTileText(counties)} to={`/teams/${team.id}/counties`} />}
        {/* The same people (access.may_see_section_report). */}
        {team.actions.see_counties && <HomeTile icon={<SummarizeOutlinedIcon />} title="Section report" status="The counties' month, for ARRL Form 4" to={`/teams/${team.id}/section-report`} />}
        {/* Teammates and staff (access.may_see_tag_boards). */}
        {team.actions.see_tag_boards && <HomeTile icon={<HowToRegOutlinedIcon />} title="Activities" status={activitiesTileText(activities.boards)} to={activityPath(team.id)} />}
        {/* Shows for whoever may see the directory; the roster page is its own check. */}
        {team.actions.see_directory && <HomeTile icon={<GroupsIcon />} title="Roster" status={rosterTileText(team.stats?.member_count)} to={`/teams/${team.id}/roster`} />}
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
        {/* The same people; which locations reached each other by radio. */}
        {team.actions.see_members_view && <HomeTile icon={<CellTowerIcon />} title="Coverage" status={coverageTileText(coverage)} to={`/teams/${team.id}/coverage`} />}
      </Box>
      {/* ========== WHAT IS COMING, WHAT NEEDS DOING, AND THE NETS ========== */}
      {/* Two columns on a wide screen. A column with nothing in it takes no room, so the other one fills the row. */}
      <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 420px), 1fr))', gap: 2, alignItems: 'start', '& > :empty': { display: 'none' } }}>
        <Stack spacing={2} sx={{ minWidth: 0 }}>
          {/* ========== THE NEXT PLANNED ACTIVITY ========== */}
          {next && <ComingUp team={team.id} plans={[next]} start={setStarting} answered={activities.reload} />}
          {/* ========== NEEDS ATTENTION ========== */}
          {/* Signed-in viewers only; renders nothing when the viewer has nothing to act on. */}
          {isAuthenticated && <NeedsAttention key={`${team.id}:${user?.id}:${adminModeOpen}`} teamId={team.id} />}
          {/* ========== GETTING STARTED ========== */}
          {/* Team administrators of an open team only (the server applies the same rule: manage_grants). */}
          {isAuthenticated && team.actions.manage_grants && <GettingStarted key={`${team.id}:${user?.id}`} teamId={team.id} userId={user?.id}
            setupUnfinished={Boolean(team.setup_unfinished)} />}
          {/* M3: Add training and capability attention when those records exist. */}
          {/* Section share and section links appear only for eligible viewers. */}
          {share && <SectionSummary share={share} />}
          {links && <SectionLinks links={links} />}
        </Stack>
        <Stack spacing={2} sx={{ minWidth: 0 }}>
          <TeamNets key={`${team.id}:${user?.id}:${adminModeOpen}`} team={team} preferUtc={user?.prefer_utc} />
        </Stack>
      </Box>
      {starting && <StartPlanned team={team.id} plan={starting} dismiss={() => setStarting(undefined)} go={(id) => navigate(activityPath(team.id, id))} />}
      {/* Shows for a member who isn't an administrator, while no request is waiting. */}
      <AdminRequestPanel place="bottom" teamId={team.id} state={adminRequest} onChanged={() => setReload((value) => value + 1)} />
  </Stack>;

  if (moved) return <Navigate replace to={moved} />;

  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}><Stack spacing={2}>
    {/* No back link: the top bar's Teams goes to the list, as Schedule and Nets do. */}
    {/* A 404 covers both hidden and missing teams. */}
    {unavailable && <Paper sx={panelPadding}><Typography variant="h5" component="h1">Team unavailable</Typography></Paper>}
    {error && <Alert severity="error">{error}</Alert>}
    {loading && <CircularProgress aria-label="Loading team" />}
    {team && <>
      {/* ========== TEAM IDENTITY AND LINKS ========== */}
      <Paper component="header" sx={{ p: { xs: 2, sm: 3 } }}><Stack spacing={1.5}>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: 2, rowGap: 1 }}>
          <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, minWidth: 0, overflowWrap: 'anywhere' }}><GroupsIcon sx={{ fontSize: { xs: 24, sm: 32 }, color: 'text.primary', flexShrink: 0 }} />{team.name}</Typography>
          <ProgramChips programs={team.programs} />
        </Box>
        {team.description && <Typography sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{team.description}</Typography>}
        {(team.region || team.country || team.section) && <Typography variant="body2" color="text.secondary">
          {[team.region, team.country].filter(Boolean).join(', ')}
          {team.section && <>{(team.region || team.country) && ' · '}Reports to: <Link component={RouterLink} to={`/teams/${team.section.id}`}>{team.section.name}</Link></>}
        </Typography>}
        {/* The one thing somebody outside the team comes for. */}
        {team.actions.apply && <Box><Button component={RouterLink} to={`/teams/${team.id}/apply`} variant="contained" startIcon={<PersonAddAltIcon />} sx={{ minHeight: 44 }}>Apply</Button></Box>}
        <PageToolbar label="Team actions" items={[
          // Your own details, training, stations and hours. The roster is a card below.
          Boolean(myRecord) && { label: 'My record', icon: <BadgeOutlinedIcon />, to: `/teams/${team.id}/members/${myRecord}`, keep: 3 },
          // The team's records as one PDF.
          team.actions.see_members_view && { label: 'Binder', icon: <PrintOutlinedIcon />, to: `/teams/${team.id}/binder` },
          // Roster managers read the decision log; administrators have it on Setup.
          team.has_decisions && !team.actions.see_setup && { label: 'Decisions', icon: <ChecklistIcon />, to: `/teams/${team.id}/setup` },
          // Management opens only when at least one management tab is available.
          mayManage && { label: 'Manage', icon: <SettingsIcon />, to: `/teams/${team.id}/manage`, keep: 2 },
        ]} />
      </Stack></Paper>
      {overview}
    </>}
  </Stack></Container>;
}
