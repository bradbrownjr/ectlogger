import HomeOutlinedIcon from '@mui/icons-material/HomeOutlined';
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
import NotificationsNoneIcon from '@mui/icons-material/NotificationsNone';
import CampaignOutlinedIcon from '@mui/icons-material/CampaignOutlined';
import SchoolOutlinedIcon from '@mui/icons-material/SchoolOutlined';
import ScheduleIcon from '@mui/icons-material/Schedule';
import BadgeOutlinedIcon from '@mui/icons-material/BadgeOutlined';
import HowToRegOutlinedIcon from '@mui/icons-material/HowToRegOutlined';
import GroupsIcon from '@mui/icons-material/Groups';
import HistoryIcon from '@mui/icons-material/History';
import PodcastsIcon from '@mui/icons-material/Podcasts';
import StormIcon from '@mui/icons-material/Storm';
import FlagOutlinedIcon from '@mui/icons-material/FlagOutlined';
import ContactPhoneOutlinedIcon from '@mui/icons-material/ContactPhoneOutlined';
import type { TeamDetail } from '../../services/api';
import type { CalloutList } from '../../services/teamCallouts';
import { agenciesTileText, equipmentTileText, libraryTileText, locationsTileText, openActionsTileText, rosterTileText } from '../../utils/teamHome';
import { countiesTileText } from '../../utils/countySheets';
import { radioPlansTileText } from '../../utils/radioPlan';
import { coverageTileText } from '../../utils/teamCoverage';
import { hoursTileText } from '../../utils/teamHours';
import { calloutsTileText } from '../../utils/callouts';
import { mayManageTeam } from '../../utils/teams';
import type { ToolbarItem } from '../shared/PageToolbar';

export const activitySections = { open: 'open-now', coming: 'coming-up', past: 'past-activities' };

export interface AreaSummaries {
  counties?: string;
  open?: string;
  coming?: string;
  past?: string;
  library?: string;
  equipment?: string;
  agencies?: string;
  openActions?: string;
  radioPlans?: string;
  locations?: string;
  coverage?: string;
  callouts?: CalloutList;
  myRecord?: number;
}

// ========== TEAM AREAS ==========
// The same offers feed the bar and its overflow. Section and roster grants come from the team response.
// Deployments are offered only when the viewer can list all of them or a deployment names them.
export function teamAreas(team: TeamDetail, summaries: AreaSummaries, current: string | undefined): ToolbarItem[] {
  const a = team.actions;
  const base = `/teams/${team.id}`;
  const area = (path: string, label: string, icon: ToolbarItem['icon'], status?: string) => ({
    to: path ? `${base}/${path}` : base, label, icon, status, current: current === path,
  });
  const items: (ToolbarItem | false | undefined)[] = [
    area('', 'Overview', <HomeOutlinedIcon />),
    a.see_section_calendar && area('calendar', 'Calendar', <CalendarMonthIcon />, 'Nets and planned activities'),
    a.see_counties && area('counties', 'Counties', <MapOutlinedIcon />, summaries.counties ?? countiesTileText(null)),
    a.see_counties && area('section-report', 'Section report', <SummarizeOutlinedIcon />, "The counties' month, for ARRL Form 4"),
    team.kind === 'section' && a.see_section_meeting_attendance &&
      area('meeting-attendance', 'Meeting attendance', <ChecklistIcon />, 'County representation at section meetings'),
    team.kind === 'section' && a.see_section_check_ins &&
      area('net-check-ins', 'Net check-ins', <PodcastsIcon />, 'Who checked in for each county'),
    team.kind === 'section' && a.see_section_capabilities &&
      area('capabilities', 'Capabilities', <SettingsInputAntennaIcon />, 'What each county can do by radio'),
    { label: 'Activities', icon: <HowToRegOutlinedIcon />, keep: 4, menu: [
      a.see_tag_boards && area(`activities#${activitySections.open}`, 'Open now', <HowToRegOutlinedIcon />, summaries.open),
      a.see_tag_boards && area(`activities#${activitySections.coming}`, 'Coming up', <CalendarMonthIcon />, summaries.coming),
      a.see_tag_boards && area(`activities#${activitySections.past}`, 'Past activities', <HistoryIcon />, summaries.past),
      summaries.callouts && (summaries.callouts.sees_all || summaries.callouts.callouts.length > 0 || Boolean(summaries.callouts.from_section?.length)) &&
        area('deployments', 'Deployments', <CampaignOutlinedIcon />, calloutsTileText(summaries.callouts)),
      a.see_tag_boards && area('announcements', 'Announcements', <NotificationsNoneIcon />, 'Sent by your team, with no answer needed'),
      a.see_incidents && area('incidents', 'Incidents', <StormIcon />, 'Nets, status and reminders for a storm or drill'),
      a.see_exercises && area('exercises', 'Exercises', <FlagOutlinedIcon />, 'Drills and other exercises, by year'),
      team.section && a.see_members_view && area('net-check-ins', 'Section net check-ins', <PodcastsIcon />, `Your county on ${team.section.name}'s nets`),
      a.see_members_view && area('open-actions', 'Open actions', <AssignmentTurnedInOutlinedIcon />, summaries.openActions ?? openActionsTileText(undefined)),
      a.see_hours && area('hours', 'Hours', <ScheduleIcon />, hoursTileText(team.stats)),
    ] },
    a.see_tag_boards && area('training', 'Training', <SchoolOutlinedIcon />),
    a.see_directory && { ...area('roster', 'Roster', <GroupsIcon />, rosterTileText(team.stats?.member_count)), keep: 3 },
    a.see_members_view && area('equipment', 'Equipment', <Inventory2OutlinedIcon />, summaries.equipment ?? equipmentTileText(undefined)),
    { label: 'Radio', icon: <SettingsInputAntennaIcon />, menu: [
      a.see_members_view && area('radio-plans', 'Radio plans', <SettingsInputAntennaIcon />, summaries.radioPlans ?? radioPlansTileText(undefined)),
      a.see_members_view && area('coverage', 'Coverage', <CellTowerIcon />, summaries.coverage ?? coverageTileText(undefined)),
      a.see_members_view && area('locations', 'Locations', <PlaceOutlinedIcon />, summaries.locations ?? locationsTileText(undefined)),
    ] },
    { label: 'Reference', icon: <LibraryBooksIcon />, menu: [
      area('library', 'Library', <LibraryBooksIcon />, summaries.library ?? libraryTileText(undefined)),
      a.see_members_view && area('contacts', 'Contacts', <ContactPhoneOutlinedIcon />, 'Stations, members and post offices'),
      a.see_members_view && area('agencies', 'Agencies', <AccountBalanceOutlinedIcon />, summaries.agencies ?? agenciesTileText(undefined)),
      a.see_members_view && area('binder', 'Binder', <PrintOutlinedIcon />),
    ] },
    Boolean(summaries.myRecord) && { ...area(`members/${summaries.myRecord}`, 'My record', <BadgeOutlinedIcon />), alignRight: true },
    mayManageTeam(a) && { ...area('manage', 'Manage', <SettingsIcon />), alignRight: true },
    Boolean(team.has_decisions) && !a.see_setup && { ...area('setup', 'Decisions', <ChecklistIcon />), alignRight: true },
  ];
  return items.filter((item): item is ToolbarItem => Boolean(item));
}

// Deeper pages and management forms keep their trail. A plain Activities URL starts at Open now.
export function teamAreaAt(pathname: string, search: string, hash: string): string | undefined {
  const match = /^\/teams\/\d+(?:\/([^/]+))?\/?$/.exec(pathname);
  if (!match || (match[1] === 'manage' && new URLSearchParams(search).get('tab'))) return undefined;
  const path = match[1] ?? '';
  if (path === 'apply' || path === 'report' || path === 'cert-report') return undefined;
  if (path !== 'activities') return path;
  const section = Object.values(activitySections).includes(hash.slice(1)) ? hash.slice(1) : activitySections.open;
  return `activities#${section}`;
}

export function isCurrentArea(items: ToolbarItem[]) {
  return items.some((item) => item.current || item.menu?.some((entry) => entry && entry.current));
}
