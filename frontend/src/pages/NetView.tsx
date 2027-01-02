import { revisionFooter } from '../utils/logRevision';
import { usePageName } from '../utils/pageTitle';
import { parseUtc } from '../utils/dateUtils';
import { formDate } from '../utils/ics214';
import React, { useCallback, useEffect, useMemo, useState, useRef } from 'react';
import CheckInLegend from '../components/netview/CheckInLegend';
import { MULTILINE_FIELDS, fieldLabel, shownDetailFields } from '../utils/checkInFields';
import { useDeleteCheckInPrompt } from '../hooks/useDeleteCheckInPrompt';
import { formatFrequencyDisplay } from '../utils/frequencyList';
import useDialog from '../hooks/useDialog';
import { useNetWebSocket } from '../hooks/useNetWebSocket';
import { useNetData } from '../hooks/useNetData';
import { usePoppedOutWindow } from '../hooks/usePoppedOutWindow';
import CsvImportDialog from '../components/netview/CsvImportDialog';
import ArchiveDialogs from '../components/netview/ArchiveDialogs';
import ReopenNetDialog from '../components/netview/ReopenNetDialog';
import RoleAssignmentDialog from '../components/netview/RoleAssignmentDialog';
import CheckInFormDialog, { CheckInFormState } from '../components/netview/CheckInFormDialog';
import NetControlDialogs, { type ClosingAction, type TopicPollAction } from '../components/netview/NetControlDialogs';
import LongStaysDialog from '../components/netview/LongStaysDialog';
import { useLongStays, useUnconfirmedStays } from '../hooks/useLongStays';
import { unconfirmedIds } from '../utils/longStays';
import ResendLogDialog from '../components/netview/ResendLogDialog';
import EarlyStartDialog from '../components/EarlyStartDialog';
import NetViewHeader, { NetDocKind } from '../components/netview/NetViewHeader';
import AutoCloseWarningBanner from '../components/netview/AutoCloseWarningBanner';
import DraftLogBanner from '../components/netview/DraftLogBanner';
import LogDueBanner from '../components/netview/LogDueBanner';
import DemoNetBanner from '../components/netview/DemoNetBanner';
import { DEMO_NET_DELETED_NOTICE, deletedNetDestination, isDemoNet } from '../utils/demoNet';
import { showFlashNotice } from '../utils/flashNotice';
import { useCheckInListData } from '../hooks/useCheckInListData';
import { useLatestHandlers } from '../hooks/useLatestHandlers';
import { compareCheckInsByRole } from '../components/netview/checkInSort';
import { roleMatchesCheckIn } from '../utils/stationRoles';
import { useSneakInHighlight } from '../components/netview/sneakInHighlight';
import { STATUS_SELECT_MENU_PROPS } from '../components/netview/statusSelectMenuProps';
import { getCheckInActions, type CheckInActions, type LookupFilled } from '../components/netview/checkInActions';
import LookupNotice from '../components/netview/LookupNotice';
import CheckInMobileList from '../components/netview/CheckInMobileList';
import CheckInTable from '../components/netview/CheckInTable';
import NetViewSidePanels from '../components/netview/NetViewSidePanels';
import NetViewLeftPanels from '../components/netview/NetViewLeftPanels';
import ResizeHandle from '../components/ResizeHandle';
import useResizableSplit from '../hooks/useResizableSplit';
import useLayoutTier from '../hooks/useLayoutTier';
import useNetViewLayoutStorage from '../hooks/useNetViewLayoutStorage';
import usePersistedDialog from '../hooks/usePersistedDialog';
import { STORAGE_KEYS } from '../utils/localStorageKeys';
import { displayCallsign } from '../utils/userDisplay';
import { getErrorMessage } from '../utils/apiErrors';
import { getMarkerRoleIds } from '../utils/checkInMarkers';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Container,
  Paper,
  Typography,
  Box,
  Button,
  Table,
  TableBody,
  TableCell,
  TableRow,
  TextField,
  IconButton,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Checkbox,
  FormControlLabel,
  List,
  ListItem,
  ListItemText,
  Snackbar,
  Autocomplete,
  Grid,
  Tooltip,
  Collapse,
  Alert,
  useMediaQuery,
  useTheme,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import { netApi, checkInApi, netRoleApi, templateApi, canHearApi, offNetLogApi } from '../services/api';
import { activeSiteNames, reportingSites } from '../utils/coverageSites';
import api from '../services/api';
import { exportPagesToPdf } from '../utils/pdfExport';
import { fetchPdfToolsEarly } from '../utils/loadPdfTools';
import ICS309PrintView, { Ics309LogData } from '../components/traffic/print/ICS309PrintView';
import { exportNetDocPdf } from '../utils/markdownDocsPdf';
import { useAuth } from '../contexts/AuthContext';
import NetClosedNotice from '../components/netview/NetClosedNotice';
import { useLocation } from '../contexts/LocationContext';
import CheckInMap from '../components/CheckInMap';
import BulkCheckIn from '../components/BulkCheckIn';
import SearchCheckIns from '../components/SearchCheckIns';
import NetScript from '../components/NetScript';
import Announcements from '../components/Announcements';
import ScheduleAnnouncements from '../components/ScheduleAnnouncements';
import TopicHistory from '../components/TopicHistory';
import OffNetLogDialog from '../components/netview/OffNetLogDialog';
import FloatingWindow from '../components/FloatingWindow';
import UserProfileDialog from '../components/UserProfileDialog';
import NetInfoDialog from '../components/netview/NetInfoDialog';
import { PARTICIPANTS_ONLY_HINT } from '../components/netview/ParticipantsOnlyChip';
import { TEAM_ONLY_NO_CHECK_IN } from '../components/netview/TeamOnlyChip';
import IdentityVerifyDialog from '../components/netview/IdentityVerifyDialog';
import CanHearDialog from '../components/netview/CanHearDialog';
import { useSiteCoverage } from '../hooks/useSiteCoverage';
import SiteField, { netHasSites } from '../components/netview/SiteField';
import SectionNetField from '../components/netview/SectionNetField';
import SitesBoard from '../components/netview/SitesBoard';
import EditOwnCheckInDialog from '../components/netview/EditOwnCheckInDialog';
import CustomFieldInput from '../components/netview/CustomFieldInput';
import CompactDetailFields from '../components/netview/CompactDetailFields';
import FileTrafficDialog from '../components/netview/FileTrafficDialog';
import { watchZoomAwarePopovers } from '../utils/zoomAwarePopovers';
import { getNetActions } from '../utils/netActions';
import { canOpenLobby, isBeforeScheduledStart } from '../utils/netStart';
import { canArchiveNet, isLogDue, isLogHeld, isLogOpen, NCS_NEEDED_DETAIL, canReopenNet, closedAsBefore } from '../utils/netLog';
import HeldLogTimeField from '../components/netview/HeldLogTimeField';
import { coverageFrequencyLabels } from '../utils/coverageFrequencies';
import { signInPath } from '../utils/redirectPath';
import type { FrequencyRadioFields } from '../utils/channelPlan';

// offset, tx_tone, rx_tone and bandwidth: a repeater's details, shown on
// its chips (utils/channelPlan.ts)
interface Frequency extends FrequencyRadioFields {
  id: number;
  frequency?: string;
  mode: string;
  network?: string;
  talkgroup?: string;
  description?: string;
}

interface CheckIn {
  id: number;
  callsign: string;
  name: string;
  location: string;
  grid_square?: string | null;
  skywarn_number?: string;
  weather_observation?: string;
  power_source?: string;
  power?: string;
  notes?: string;
  custom_fields?: Record<string, string>;
  relayed_by?: string;
  topic_response?: string;
  poll_response?: string;
  status: string;
  is_recheck: boolean;
  parent_check_in_id?: number;
  checked_in_at: string;
  time_not_recorded?: boolean;
  frequency_id?: number;
  available_frequencies?: number[];
  user_id?: number;
  hand_raised?: boolean;
  avatar_url?: string | null;
}

// How far ahead of net.auto_close_at (see the auto-close countdown effect
// below) the warning banner starts showing.
const AUTO_CLOSE_WARNING_WINDOW_MS = 15 * 60 * 1000;

// 12-column grid split across up to 3 docked slots: left (Script/
// Announcements, ultrawide-only), center (check-in list), right (Chat/
// Activity Log/Map). Preserves today's exact 8/4 split when only center+
// right are active - the default, pre-ultrawide-docking case - so existing
// users see no layout change.
function getColumnWidths(leftActive: boolean, centerActive: boolean, rightActive: boolean): { left: number; center: number; right: number } {
  if (leftActive && centerActive && rightActive) return { left: 3, center: 6, right: 3 };
  if (!leftActive && centerActive && rightActive) return { left: 0, center: 8, right: 4 };
  if (leftActive && centerActive && !rightActive) return { left: 4, center: 8, right: 0 };
  if (leftActive && !centerActive && rightActive) return { left: 6, center: 0, right: 6 };
  if (!leftActive && centerActive && !rightActive) return { left: 0, center: 12, right: 0 };
  if (leftActive && !centerActive && !rightActive) return { left: 12, center: 0, right: 0 };
  return { left: 0, center: 0, right: 12 }; // only right active (or none - harmless)
}


const NetView: React.FC = () => {
  const { netId } = useParams<{ netId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const {
    net, setNet,
    checkIns, setCheckIns,
    channelMarks,
    netRoles,
    callsignRoles,
    netStats,
    onlineUserIds,
    fieldDefinitions,
    allUsers,
    owner,
    pollResponses,
    pollResults,
    topicResponses,
    fetchNet,
    fetchCheckIns,
    fetchNetRoles,
    fetchNetStats,
    fetchAllUsers,
  } = useNetData(netId);
  usePageName(net?.name);
  // Coverage sites, contacts and repeater/node results (coverage drills)
  const siteCoverage = useSiteCoverage(netId ? Number(netId) : null, !!net?.propagation_logging_enabled);
  const roleDialog = useDialog();
  const [selectedUserId, setSelectedUserId] = useState<number | ''>('');
  const [selectedRole, setSelectedRole] = useState<string>('NCS');
  const [activeSpeakerId, setActiveSpeakerId] = useState<number | null>(null);
  const [toastMessage, setToastMessage] = useState<string>('');
  const [lookupMessage, setLookupMessage] = useState('');
  // Email log again (Reports menu, closed nets)
  const [resendLogOpen, setResendLogOpen] = useState(false);
  // Live presence signal from BulkCheckIn.tsx (see useNetWebSocket.ts's
  // 'bulk_check_in_status' handling) -- drives the "may arrive in bursts"
  // notice below the check-in table.
  const [bulkCheckInActive, setBulkCheckInActive] = useState(false);
  const checkInDialog = useDialog();
  // Mobile-only: collapsed-by-default New Check-in form. NCS/Loggers attending
  // someone else's net don't need the form expanded by default; they can open
  // it on demand when they want to log a check-in.
  const [mobileCheckInExpanded, setMobileCheckInExpanded] = useState(false);
  const frequencyDialog = useDialog();
  const map = usePersistedDialog(STORAGE_KEYS.MAP_OPEN);
  const coverage = usePersistedDialog(STORAGE_KEYS.COVERAGE_OPEN);
  const traffic = usePersistedDialog(STORAGE_KEYS.TRAFFIC_OPEN);
  // Composing traffic for this net. Page-level, like every other net dialog:
  // the Traffic panel that opens it is remounted when it moves between the
  // docked column and a floating window, and a dialog owned by the panel
  // would be destroyed mid-radiogram. See FileTrafficDialog.tsx.
  const [fileTrafficOpen, setFileTrafficOpen] = useState(false);
  const bulkCheckIn = useDialog();
  const search = useDialog();
  const [searchQuery, setSearchQuery] = useState('');
  const closeNetDialog = useDialog();
  const archiveReminder = useDialog();
  const archiveHelp = useDialog();
  const archiveDeleteConfirm = useDialog();
  const [profileUserId, setProfileUserId] = useState<number | null>(null);
  // Guest/accountless popup (check-in with no user_id) -- callsign-keyed
  // counterpart to profileUserId, shown by the same UserProfileDialog.
  const [profileCallsign, setProfileCallsign] = useState<string | null>(null);
  // "Can hear" propagation logging: the check-in currently being reported for
  // (dialog open when non-null), and the full list of reports for this net.
  // A save can insert/delete/touch a variable number of edges, so the WebSocket
  // reaction is always a full refetch rather than a local patch (see fetchCanHearReports).
  const [canHearDialogCheckInId, setCanHearDialogCheckInId] = useState<number | null>(null);
  const [canHearReports, setCanHearReports] = useState<any[]>([]);
  // Self-service edit of the current user's own topic-of-week answer
  // (dialog open when non-null).
  const [editOwnCheckInId, setEditOwnCheckInId] = useState<number | null>(null);
  // Authenticated nets: the check-in currently being identity-verified
  // (dialog open when non-null). Holds {id, callsign} directly rather than
  // just an id since IdentityVerifyDialog only needs those two fields.
  const [identityVerifyCheckIn, setIdentityVerifyCheckIn] = useState<{ id: number; callsign: string } | null>(null);
  const [startingNet, setStartingNet] = useState(false);
  const script = usePersistedDialog(STORAGE_KEYS.SCRIPT_OPEN);
  const announcements = usePersistedDialog(STORAGE_KEYS.ANNOUNCEMENTS_OPEN);
  const scheduleAnnouncements = usePersistedDialog(STORAGE_KEYS.SCHEDULE_ANNOUNCEMENTS_OPEN);
  const topicHistory = useDialog();
  const offNetLog = useDialog();
  const sitesBoard = useDialog();
  const netInfo = useDialog();
  const importDialog = useDialog();
  const [highlightCheckIn, setHighlightCheckIn] = useState(false);
  const [highlightStartNet, setHighlightStartNet] = useState(false);
  // Countdown and duration timer state
  const [countdownTime, setCountdownTime] = useState<string | null>(null);
  const [durationTime, setDurationTime] = useState<string | null>(null);
  const [lobbyOpensCountdown, setLobbyOpensCountdown] = useState<string | null>(null);
  // Auto-close-on-inactivity warning: mm:ss remaining, only set once inside
  // AUTO_CLOSE_WARNING_WINDOW_MS of net.auto_close_at (server-computed, see
  // services/net_closure.py::compute_auto_close_at). Null hides the banner.
  const [autoCloseCountdown, setAutoCloseCountdown] = useState<string | null>(null);
  // Topic/Poll configuration dialog state
  const topicPollDialog = useDialog();
  const [tempTopicPrompt, setTempTopicPrompt] = useState('');
  const [tempPollQuestion, setTempPollQuestion] = useState('');
  // Which action to run once the dialog is saved -- it's opened from both the
  // draft/scheduled "Start" flow and the lobby "Go live" flow.
  const [topicPollAction, setTopicPollAction] = useState<TopicPollAction>('start');
  const earlyStartDialog = useDialog();
  // Check-in prompt for authenticated users viewing active/lobby nets
  const checkInPrompt = useDialog();
  const checkInPromptShownRef = useRef(false);
  const archiveReminderShownRef = useRef(false);
  // Inline editing state
  const [inlineEditingId, setInlineEditingId] = useState<number | null>(null);
  const [inlineEditValues, setInlineEditValues] = useState<Partial<CheckIn>>({});
  const [inlineEditFocusField, setInlineEditFocusField] = useState<string | null>(null);
  const inlineEditRowRef = useRef<HTMLTableRowElement | null>(null);
  // What callsign lookup last filled into the check-in form (see checkInActions.ts)
  const lookupFilledRef = useRef<LookupFilled>({});
  const [checkInListDetached, setCheckInListDetached] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.FLOATING_CHECKIN_LIST, false);
  const [chatDetached, setChatDetached] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.FLOATING_CHAT, false);
  const [chatMinimized, setChatMinimized] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.DOCKED_CHAT_MINIMIZED, false);
  // activityLog defaults to minimized (true) when no stored preference exists
  const [activityLogMinimized, setActivityLogMinimized] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.DOCKED_ACTIVITY_LOG_MINIMIZED, true);
  // Mobile gets its own independent minimize preference (also defaulting
  // collapsed) instead of sharing the desktop one — the stacked mobile
  // layout has much less room, so a desktop session's "expanded" choice
  // shouldn't force every phone visit to start expanded too.
  const theme = useTheme();
  const isMobileLayout = useMediaQuery(theme.breakpoints.down('md'));
  const [mobileActivityLogMinimized, setMobileActivityLogMinimized] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.MOBILE_ACTIVITY_LOG_MINIMIZED, true);
  const effectiveActivityLogMinimized = isMobileLayout ? mobileActivityLogMinimized : activityLogMinimized;
  const setEffectiveActivityLogMinimized = isMobileLayout ? setMobileActivityLogMinimized : setActivityLogMinimized;

  // Ultrawide layout: Script, Notes, and Schedule Announcements dock to a
  // NEW LEFT column. The dock option itself (and the docked rendering) only
  // appears once the viewport is xl-wide - below that, docking is not
  // offered at all (see the "Width gating" decision) and these three stay
  // purely on-demand floating dialogs like they've always been. Default to
  // docked (true) at xl+ so a first-time ultrawide user sees them land in
  // the layout immediately, matching Chat/Activity Log's default-docked
  // behavior, rather than defaulting to floating like a narrower screen.
  //
  // The xl gate is a LEFT-column-only rule. Map, Coverage, and Traffic dock
  // to the EXISTING right column, alongside Chat and Activity Log, which
  // have never needed an xl gate -- the two-column layout (check-ins +
  // right) already works from md up (see isMdUp below), so gating these
  // three to xl was reserved width the right column never actually needed.
  // See DESIGN.md "Docked Pane Width Gating".
  const isXlUp = useMediaQuery(theme.breakpoints.up('xl'));
  // Column widths become resizable as soon as two of the three slots can sit
  // side by side, which starts at the md breakpoint (left only ever joins
  // at xl - see scriptDocked etc. below). Below md everything stacks full
  // width and there's nothing to resize.
  const isMdUp = useMediaQuery(theme.breakpoints.up('md'));
  const layoutTier = useLayoutTier();
  const { containerRef: columnsRef, getWeight: getColumnWeight, startDrag: startColumnDrag } = useResizableSplit(`${STORAGE_KEYS.COLUMN_SPLIT}_${layoutTier}`, 'row');
  const [scriptDockedPref, setScriptDockedPref] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.SCRIPT_DOCKED, true);
  const [announcementsDockedPref, setAnnouncementsDockedPref] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.ANNOUNCEMENTS_DOCKED, true);
  const [scheduleAnnouncementsDockedPref, setScheduleAnnouncementsDockedPref] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.SCHEDULE_ANNOUNCEMENTS_DOCKED, true);
  // Map and Coverage open floating until someone docks them (Brad,
  // 2026-10-31): in the right column beside Chat they were too squeezed to
  // read, the coverage grids most of all. A saved choice still wins.
  const [mapDockedPref, setMapDockedPref] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.MAP_DOCKED, false);
  const [coverageDockedPref, setCoverageDockedPref] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.COVERAGE_DOCKED, false);
  const [trafficDockedPref, setTrafficDockedPref] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.TRAFFIC_DOCKED, true);
  const scriptDocked = scriptDockedPref && isXlUp;
  const announcementsDocked = announcementsDockedPref && isXlUp;
  const scheduleAnnouncementsDocked = scheduleAnnouncementsDockedPref && isXlUp;
  // Right column - no xl gate, matching Chat/Activity Log (see above).
  const mapDocked = mapDockedPref;
  const coverageDocked = coverageDockedPref;
  const trafficDocked = trafficDockedPref;
  const handleDockScript = () => setScriptDockedPref(true);
  const handleUndockScript = () => setScriptDockedPref(false);
  const handleDockAnnouncements = () => setAnnouncementsDockedPref(true);
  const handleUndockAnnouncements = () => setAnnouncementsDockedPref(false);
  const handleDockScheduleAnnouncements = () => setScheduleAnnouncementsDockedPref(true);
  const handleUndockScheduleAnnouncements = () => setScheduleAnnouncementsDockedPref(false);
  const handleDockMap = () => setMapDockedPref(true);
  const handleUndockMap = () => setMapDockedPref(false);
  const handleDetachCoverage = () => setCoverageDockedPref(false);
  const handleAttachCoverage = () => setCoverageDockedPref(true);
  const handleDetachTraffic = () => setTrafficDockedPref(false);
  const handleAttachTraffic = () => setTrafficDockedPref(true);
  // Minimize state for the four docked-only panes above, persisted like
  // Chat/Activity Log's DOCKED_*_MINIMIZED keys.
  const [scriptMinimized, setScriptMinimized] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.SCRIPT_MINIMIZED, false);
  const [announcementsMinimized, setAnnouncementsMinimized] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.ANNOUNCEMENTS_MINIMIZED, false);
  const [scheduleAnnouncementsMinimized, setScheduleAnnouncementsMinimized] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.SCHEDULE_ANNOUNCEMENTS_MINIMIZED, false);
  const [mapMinimized, setMapMinimized] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.MAP_MINIMIZED, false);
  const [coverageMinimized, setCoverageMinimized] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.COVERAGE_MINIMIZED, false);
  const [trafficMinimized, setTrafficMinimized] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.TRAFFIC_MINIMIZED, false);
  // Phase 4 "can hear" coverage overlay on/off, and which callsign (if any)
  // is currently highlighted/filtered - both lifted here (from CheckInMap's
  // former local state) so the new Coverage panel and the map overlay can
  // read/drive the same values (see docs for the cross-linking rationale).
  const [coverageOverlayOn, setCoverageOverlayOn] = useState(false);
  const [highlightedCallsign, setHighlightedCallsign] = useState<string | null>(null);
  const handleToggleCoverageOverlay = () => setCoverageOverlayOn(v => !v);
  // "Show on map" from the Coverage panel's title bar: reveal the map if
  // it's closed, and ensure the overlay is on either way - an idempotent
  // "make sure I can see this on the map" action, not a toggle.
  const handleShowCoverageOnMap = () => {
    if (!map.open) map.onOpen();
    setCoverageOverlayOn(true);
  };
  const [activityLogDetached, setActivityLogDetached] = useNetViewLayoutStorage<boolean>(STORAGE_KEYS.FLOATING_ACTIVITY_LOG, false);
  // Frequency filter state - allows filtering check-ins by selected frequencies
  const [filteredFrequencyIds, setFilteredFrequencyIds] = useState<number[]>([]);
  // Auto-start ref to prevent multiple go-live triggers
  const autoStartTriggeredRef = useRef(false);
  const { user, isAuthenticated } = useAuth();
  // Delete confirmation, with Remove and block for net control.
  const deletePrompt = useDeleteCheckInPrompt(getNetActions(net).block_station);
  const { gridSquare, town } = useLocation();
  // Location pre-filled into the user's own check-in: with location awareness
  // on, the town their GPS position is in (net control reads it on the air),
  // or the grid square if the town lookup failed; otherwise the profile location.
  const selfCheckInLocation = (user?.location_awareness && (town || gridSquare)) || user?.location || '';
  const navigate = useNavigate();

  // Which check-ins are currently mid-flash for having self-checked-in
  // without staff aid -- see sneakInHighlight.ts. Called unconditionally,
  // same rule as every other hook here, ahead of the `if (!net) return`
  // below (checkInStatusHelpers avoids this by being a plain factory
  // function instead of a hook -- see its own comment for why).
  const sneakInHighlightIds = useSneakInHighlight(checkIns, user?.id);

  // Check-in form state - includes custom_fields for dynamic fields
  const [checkInForm, setCheckInForm] = useState<CheckInFormState>({
    callsign: '',
    name: '',
    location: '',
    skywarn_number: '',
    weather_observation: '',
    power_source: '',
    power: '',
    feedback: '',
    notes: '',
    relayed_by: '',
    available_frequency_ids: [] as number[],
    custom_fields: {} as Record<string, string>,
    topic_response: '',
    poll_response: '',
    status: 'checked_in',
    // Standard, not NCS or Logger. This is also the state the inline
    // check-in form (staff logging stations by voice) starts in, so an
    // eligible co-manager/rotation member typing their own callsign here
    // must not be silently promoted -- becoming NCS or Logger is only ever
    // an affirmative choice via the "Check in as NCS"/"Check in as Logger"
    // control.
    // 'participant' (Check In as Participant) also steps down from a role held here
    self_role_choice: 'standard' as 'standard' | 'participant' | 'ncs' | 'logger',
  });

  // Fetches the full "can hear" report list for this net. Called once on mount
  // (below) and again whenever the can_hear_changed WebSocket message arrives -
  // never patched locally, since a single save can insert/delete/touch an
  // arbitrary number of edges at once.
  const fetchCanHearReports = async (background = false) => {
    if (!netId) return;
    // Sites, contacts and repeater/node results ride the same
    // can_hear_changed event, so they refresh here too.
    siteCoverage.refresh(background);
    try {
      const response = await canHearApi.list(parseInt(netId), background);
      setCanHearReports(response.data);
    } catch (error) {
      console.error('Failed to fetch can-hear reports:', error);
    }
  };

  useEffect(() => {
    fetchCanHearReports();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [netId]);

  // Panel states are persisted automatically by useLocalStorage; no explicit persist effects needed.

  // Apply viewport-height-based zoom on the net view so the logging panel fits on
  // short/portrait desktop screens (e.g. 13" MacBooks, small Win11 laptops, iPads).
  // Zoom is applied to document.body so MUI portals (dropdowns, dialogs) scale too.
  // Restored to 1 on unmount so other pages are unaffected.
  useEffect(() => {
    const applyZoom = () => {
      const h = window.innerHeight;
      let zoom = 1;
      if (h < 700) zoom = 0.8;
      else if (h < 800) zoom = 0.9;
      // Zoom body so all MUI portals (dropdowns, dialogs) scale with it.
      // --ect-app-h compensates the App shell's height so the layout still
      // fills the full viewport after the zoom shrinks it (100vh alone does
      // not account for CSS zoom, leaving a gap at the bottom).
      (document.body.style as any).zoom = String(zoom);
      document.documentElement.style.setProperty('--ect-app-h', zoom === 1 ? '100vh' : `${h / zoom}px`);
    };
    applyZoom();
    window.addEventListener('resize', applyZoom);
    // Menu/Select dropdowns (MUI Popover-family) need the same zoom
    // compensation Tooltips get in App.tsx, but Popover has no modifier
    // pipeline to hook into -- see zoomAwarePopovers.ts. Scoped to this
    // effect's own lifetime so the MutationObserver only runs while a net
    // (the only place this zoom applies) is actually being viewed.
    const stopWatchingPopovers = watchZoomAwarePopovers();
    return () => {
      window.removeEventListener('resize', applyZoom);
      (document.body.style as any).zoom = '1';
      document.documentElement.style.removeProperty('--ect-app-h');
      stopWatchingPopovers();
    };
  }, []);

  // Show start net reminder when viewing a draft/scheduled net that user can start
  // Only runs once when net data is first loaded
  useEffect(() => {
    if (!net || !user) return;
    if (net.status !== 'draft' && net.status !== 'scheduled') return;
    
    const isOwner = net.owner_id === user.id;
    const isAdmin = user.role === 'admin';
    // net.is_owner_or_ncs is server-computed (owner, template staff, or active
    // rotation NCS) and already available without a separate netRoles fetch,
    // so a rotating NCS who isn't the template owner still gets this nudge.
    const canManageNet = !!net.is_owner_or_ncs;

    if (isOwner || isAdmin || canManageNet) {
      const timer = setTimeout(() => {
        // Build reminder message with topic/poll hints
        let message = canOpenLobby(net)
          ? 'Ready? Click Open lobby to let stations gather, or Start net to begin the net.'
          : 'Ready to start? Click Start net to begin the net!';
        const needsConfig: string[] = [];
        if (net.topic_of_week_enabled && !net.topic_of_week_prompt) {
          needsConfig.push('topic');
        }
        if (net.poll_enabled && !net.poll_question) {
          needsConfig.push('poll question');
        }
        if (needsConfig.length > 0) {
          message += ` Don't forget to set the ${needsConfig.join(' and ')}!`;
        }
        setToastMessage(message);
        setHighlightStartNet(true);
        setTimeout(() => setHighlightStartNet(false), 10000);
      }, 500);
      return () => clearTimeout(timer);
    }
  }, [net?.id]); // Only depend on net.id to run once

  // Auto-open lobby when ?open_lobby=1 is present (from staff reminder email button).
  // Fires once after the net and user permissions are loaded. Uses
  // net.is_owner_or_ncs (server-computed, includes template staff); the
  // separate isOwnerOrAdmin term below covers the owner, and an admin while
  // admin mode is open (user.role, AuthContext).
  useEffect(() => {
    if (!net || !user) return;
    if (searchParams.get('open_lobby') !== '1') return;
    if (net.status !== 'draft' && net.status !== 'scheduled') return;
    const serverSaysCanManage = !!net.is_owner_or_ncs;
    const isOwnerOrAdmin = net.owner_id === user.id || user.role === 'admin';
    if (!serverSaysCanManage && !isOwnerOrAdmin) return;

    // Remove the param so a refresh doesn't re-trigger
    setSearchParams(prev => { prev.delete('open_lobby'); return prev; }, { replace: true });
    // The email button says Open Lobby. Once the scheduled time has passed
    // there is nothing to gather for, so it starts the net, as it always has.
    const action: TopicPollAction =
      !net.scheduled_start_time || isBeforeScheduledStart(net) ? 'open-lobby' : 'start';
    // A topic/poll not yet configured gets the same dialog the in-page
    // buttons would show, instead of silently starting without one.
    if (needsTopicPollConfig()) {
      handleOpenTopicPollConfig(action);
    } else {
      handleStartNet(action === 'open-lobby' ? 'lobby' : 'live');
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [net?.id, net?.is_owner_or_ncs, user?.id]); // Re-check when server permissions arrive

  // ?info=1 opens the Net info card: where the retired /nets/{id}/info page
  // now sends an old link or bookmark (App.tsx).
  useEffect(() => {
    if (!net || searchParams.get('info') !== '1') return;
    setSearchParams(prev => { prev.delete('info'); return prev; }, { replace: true });
    netInfo.onOpen();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [net?.id]);

  // Auto-open the check-in dialog when ?check_in=1 is present (from the reminder
  // and net-starting email buttons).
  useEffect(() => {
    if (!net || !user) return;
    if (searchParams.get('check_in') !== '1') return;

    // Remove the param so a refresh doesn't re-trigger
    setSearchParams(prev => { prev.delete('check_in'); return prev; }, { replace: true });

    // Self check-in may be disabled for this net — an emailed link can outlive a
    // setting change, and the toolbar hides this action from non-staff in that
    // case too (see the self_checkin_enabled check in NetViewHeader.tsx).
    // Duplicates the canManageCheckIns test inline (declared later) for the same
    // null-safety reason the check-in prompt effect below does.
    const isStaffForNet = user.id === net.owner_id || user.role === 'admin' || net.is_owner_or_ncs
      || netRoles.some((r: any) => r.user_id === user.id && (r.role === 'NCS' || r.role === 'LOGGER') && r.is_active !== false);
    if (net.self_checkin_enabled === false && !isStaffForNet) return;

    handleOpenCheckIn();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [net?.id, net?.is_owner_or_ncs, net?.self_checkin_enabled, user?.id, netRoles]);

  // Countdown and duration timer effect - updates every second
  useEffect(() => {
    if (!net) return;
    // Reset auto-start flag when net becomes active (e.g., triggered by another client)
    if (net.status === 'active') {
      autoStartTriggeredRef.current = false;
    }
    
    const updateTimers = () => {
      const now = new Date();
      
      // Countdown timer: show time until scheduled start (for draft/scheduled/lobby nets)
      if (net.scheduled_start_time && (net.status === 'draft' || net.status === 'scheduled' || net.status === 'lobby')) {
        const scheduledTime = parseUtc(net.scheduled_start_time);
        const diff = scheduledTime.getTime() - now.getTime();
        
        if (diff > 0) {
          const hours = Math.floor(diff / (1000 * 60 * 60));
          const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
          const seconds = Math.floor((diff % (1000 * 60)) / 1000);
          
          if (hours > 0) {
            setCountdownTime(`${hours}h ${minutes}m ${seconds}s`);
          } else if (minutes > 0) {
            setCountdownTime(`${minutes}m ${seconds}s`);
          } else {
            setCountdownTime(`${seconds}s`);
          }
        } else {
          // Past scheduled time — auto-start the net if in LOBBY mode
          // Only for someone the server lets go live (the Go Live button's own
          // rule: manager, admin, or an *active* NCS), so it fires only while
          // net control is present. Nobody there means the net stays in the
          // lobby. This checked any NCS role until 2026-10-28, so an NCS who
          // had stepped down fired a refused request every second.
          const canAutoStart = getNetActions(net).edit;
          
          if (net.status === 'lobby' && canAutoStart && !autoStartTriggeredRef.current) {
            autoStartTriggeredRef.current = true;
            setCountdownTime('Starting...');
            api.post(`/nets/${net.id}/go-live`).then(() => {
              fetchNet();
              setToastMessage('Net auto-started at scheduled time!');
            }).catch((err: any) => {
              // Already active or other issue — reset so it can retry
              console.debug('Auto-start not triggered:', err?.response?.data?.detail);
              autoStartTriggeredRef.current = false;
              setCountdownTime('Starting soon');
            });
          } else {
            setCountdownTime('Starting soon');
          }
        }
      } else {
        setCountdownTime(null);
      }

      // Lobby-opens countdown: only meaningful before the lobby has actually
      // opened (draft/scheduled), for a net with a real offset to count down to
      // (auto_lobby_minutes > 0 - the 0 sentinel means "opens on manual Start",
      // which has no target time). Once status flips to 'lobby' this hides
      // itself; the LOBBY status chip already says the lobby is open.
      if (
        net.scheduled_start_time &&
        (net.auto_lobby_minutes ?? 0) > 0 &&
        (net.status === 'draft' || net.status === 'scheduled')
      ) {
        const scheduledTime = parseUtc(net.scheduled_start_time);
        const opensAt = scheduledTime.getTime() - net.auto_lobby_minutes * 60 * 1000;
        const diff = opensAt - now.getTime();

        if (diff > 0) {
          const hours = Math.floor(diff / (1000 * 60 * 60));
          const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
          const seconds = Math.floor((diff % (1000 * 60)) / 1000);

          if (hours > 0) {
            setLobbyOpensCountdown(`${hours}h ${minutes}m ${seconds}s`);
          } else if (minutes > 0) {
            setLobbyOpensCountdown(`${minutes}m ${seconds}s`);
          } else {
            setLobbyOpensCountdown(`${seconds}s`);
          }
        } else {
          // Past the offset - the background check runs every minute
          // (NCSReminderService.CHECK_INTERVAL_MINUTES), so there can be a
          // brief lag between this moment and the status actually flipping.
          setLobbyOpensCountdown('Opening any moment');
        }
      } else {
        setLobbyOpensCountdown(null);
      }

      // Duration timer: show elapsed time since net started, minus any time
      // spent with no NCS actively present (only for active nets).
      if (net.started_at && net.status === 'active') {
        const startTime = parseUtc(net.started_at);
        let pausedMs = (net.total_paused_seconds || 0) * 1000;
        if (net.paused_at) {
          pausedMs += Math.max(0, now.getTime() - parseUtc(net.paused_at).getTime());
        }
        const diff = now.getTime() - startTime.getTime() - pausedMs;

        // Only show duration if it's positive (started_at is in the past)
        if (diff > 0) {
          const hours = Math.floor(diff / (1000 * 60 * 60));
          const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
          const seconds = Math.floor((diff % (1000 * 60)) / 1000);
          
          if (hours > 0) {
            setDurationTime(`${hours}:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`);
          } else {
            setDurationTime(`${minutes}:${seconds.toString().padStart(2, '0')}`);
          }
        } else {
          // Edge case: started_at is in the future (shouldn't happen, but handle gracefully)
          setDurationTime(null);
        }
      } else {
        setDurationTime(null);
      }

      // Auto-close-on-inactivity warning: net.auto_close_at is a
      // server-computed timestamp (services/net_closure.py::
      // compute_auto_close_at) already null unless the net is ACTIVE with
      // the feature on, so no extra status/feature check is needed here.
      // Only surfaced once inside the warning window -- outside it (or once
      // it's passed, since the scheduler itself only ticks once a minute)
      // the banner stays hidden rather than showing a stale/negative time.
      if (net.auto_close_at) {
        const diff = parseUtc(net.auto_close_at).getTime() - now.getTime();

        if (diff > 0 && diff <= AUTO_CLOSE_WARNING_WINDOW_MS) {
          const minutes = Math.floor(diff / (1000 * 60));
          const seconds = Math.floor((diff % (1000 * 60)) / 1000);
          setAutoCloseCountdown(`${minutes}:${seconds.toString().padStart(2, '0')}`);
        } else {
          setAutoCloseCountdown(null);
        }
      } else {
        setAutoCloseCountdown(null);
      }
    };

    // Update immediately
    updateTimers();

    // Update every second
    const interval = setInterval(updateTimers, 1000);

    return () => clearInterval(interval);
  }, [net?.scheduled_start_time, net?.started_at, net?.status, net?.owner_id, net?.id, net?.paused_at, net?.total_paused_seconds, net?.auto_close_at, net?.actions, user?.id, user?.role, netRoles]);

  // Show check-in prompt for authenticated users viewing an active/lobby net they haven't checked into
  useEffect(() => {
    if (!net || !isAuthenticated || checkInPromptShownRef.current) return;
    if (net.status !== 'active' && net.status !== 'lobby') return;
    // Team only, and this viewer is outside the team: nothing to offer.
    if (net.may_take_part === false) return;
    // Self check-in may be disabled for this net — staff still check in via manage forms.
    // Duplicates the canManageCheckIns test (declared later, post-null-check) since this
    // effect runs before that guard and must stay null-safe.
    const isStaffForNet = user?.id === net.owner_id || user?.role === 'admin' || net.is_owner_or_ncs
      || netRoles.some((r: any) => r.user_id === user?.id && (r.role === 'NCS' || r.role === 'LOGGER') && r.is_active !== false);
    if (net.self_checkin_enabled === false && !isStaffForNet) return;
    const alreadyCheckedIn = checkIns.some(
      (ci: any) => ci.user_id === user?.id && ci.status !== 'checked_out'
    );
    if (!alreadyCheckedIn) {
      checkInPromptShownRef.current = true;
      // Delay so it doesn't flash during initial data load
      const timer = setTimeout(() => checkInPrompt.onOpen(), 2000);
      return () => clearTimeout(timer);
    }
  }, [net?.status, isAuthenticated, checkIns, user?.id, netRoles]);

  // Show archive reminder once per page load for closed nets when viewed by a manager or staff member.
  // user?.role is 'admin' only while admin mode is open (AuthContext).
  useEffect(() => {
    const canManageThisNet = user?.role === 'admin' || !!net?.is_owner_or_ncs;
    if (canArchiveNet(net) && canManageThisNet && !archiveReminderShownRef.current) {
      archiveReminderShownRef.current = true;
      // Delayed so this modal doesn't pop up right on top of a toast that just
      // fired for the same status change (e.g. a CSV import that closes the net
      // as part of the same action) -- the toast gets a moment on screen first.
      const timer = setTimeout(() => archiveReminder.onOpen(), 1500);
      return () => clearTimeout(timer);
    }
  }, [net?.status, net?.log_held_since, net?.is_owner_or_ncs, user?.role]);

  // Tracks the net's previously-seen status so the effect below can tell a live
  // status transition (someone just archived it) apart from simply loading a
  // page that was already archived, which should stay silent.
  const prevNetStatusRef = useRef<string | undefined>(undefined);

  // If another client archives this net (or this client's own archive request
  // completes) while the archive reminder, help, or delete-confirm dialog is
  // still open here, close the stale prompts instead of leaving them pointing
  // at an action that has already happened.
  useEffect(() => {
    const prevStatus = prevNetStatusRef.current;
    prevNetStatusRef.current = net?.status;
    // Reopened, here or by someone else: the notice after closing is stale,
    // and so is a Delete confirmation, which would now delete a running net.
    if (prevStatus === 'closed' && (net?.status === 'active' || net?.status === 'lobby')) {
      if (archiveReminder.open) archiveReminder.onClose();
      if (archiveHelp.open) archiveHelp.onClose();
      if (archiveDeleteConfirm.open) {
        archiveDeleteConfirm.onClose();
        setToastMessage('This net has been reopened.');
      }
    }
    if (net?.status === 'archived' && prevStatus && prevStatus !== 'archived') {
      if (archiveReminder.open) archiveReminder.onClose();
      if (archiveDeleteConfirm.open) archiveDeleteConfirm.onClose();
      if (archiveHelp.open) archiveHelp.onClose();
      setToastMessage('This net has been archived.');
    }
  }, [net?.status]);

  // Someone else closed the net while this Close Net dialog was open: take
  // the dialog down and say so. UFB New England (net 139, 2026-10-25): the
  // NCS closed and archived the net while the Logger's dialog stayed up, and
  // each of the Logger's clicks was refused as "already closed" with nothing
  // on screen. closingAction is set while this client's own close runs.
  useEffect(() => {
    if (closeNetDialog.open && !closingAction && net?.status && net.status !== 'active' && net.status !== 'lobby') {
      closeNetDialog.onClose();
      setToastMessage('Another operator just closed this net.');
    }
  }, [net?.status]);

  const detachCheckInList = () => setCheckInListDetached(true);
  const handleAttachCheckInList = () => setCheckInListDetached(false);
  const handleDetachChat = () => setChatDetached(true);
  const handleAttachChat = () => setChatDetached(false);
  const handleAttachActivityLog = () => setActivityLogDetached(false);

  // Pop Chat / Activity Log / Check-In List out into a real, separate
  // browser window (for dual-monitor setups) — distinct from the in-page
  // floating overlay above.
  const chatPopout = usePoppedOutWindow(`/nets/${netId}/pane/chat`, `ectlogger-chat-${netId}`, 'chat');
  const activityLogPopout = usePoppedOutWindow(`/nets/${netId}/pane/activity-log`, `ectlogger-activity-log-${netId}`, 'activityLog');
  // 1200 wide fits with margin on a 1366px-wide laptop display (a common
  // "smaller screen" baseline) while still being roomier than the 1100
  // default the check-in table's columns were still cramped at. Storage key
  // bumped to v2: an earlier, taller/wider saved size from testing this
  // default before it was tuned down would otherwise keep winning over the
  // new default forever, since the min-size floor only guards against too
  // small, not too large.
  const checkInsPopout = usePoppedOutWindow(`/nets/${netId}/pane/check-ins`, `ectlogger-check-ins-${netId}`, 'checkInList-v3', 1200, 800, 900, 400);
  const handlePopOutChat = () => {
    if (!chatPopout.open()) setToastMessage('Popup blocked — please allow popups for this site.');
  };
  const handlePopOutActivityLog = () => {
    if (!activityLogPopout.open()) setToastMessage('Popup blocked — please allow popups for this site.');
  };
  const popOutCheckIns = () => {
    if (!checkInsPopout.open()) setToastMessage('Popup blocked — please allow popups for this site.');
  };
  const mapPopout = usePoppedOutWindow(`/nets/${netId}/pane/map`, `ectlogger-map-${netId}`, 'map', 900, 700);
  // The map dialog (unlike Chat/Activity Log/Check-ins) isn't a persistent
  // docked panel with its own detached state - it's a one-off overlay opened
  // from the toolbar, so popping it out closes the overlay outright instead
  // of leaving both open at once (same fix applied to Script/Announcements).
  const handlePopOutMap = () => {
    if (mapPopout.open()) map.onClose();
    else setToastMessage('Popup blocked — please allow popups for this site.');
  };
  // Wide enough by default to fit the coverage table's five columns without
  // wrapping headers -- matches the floating window's default in
  // NetViewSidePanels.tsx.
  const coveragePopout = usePoppedOutWindow(`/nets/${netId}/pane/coverage`, `ectlogger-coverage-${netId}`, 'coverage', 900, 500);
  const handlePopOutCoverage = () => {
    if (coveragePopout.open()) coverage.onClose();
    else setToastMessage('Popup blocked — please allow popups for this site.');
  };
  const handleFloatToWindowCoverage = () => { handleAttachCoverage(); handlePopOutCoverage(); };
  // Wide enough by default to fit TrafficTable's seven columns without
  // wrapping headers or scrolling -- matches the floating window's default
  // in NetViewSidePanels.tsx.
  const trafficPopout = usePoppedOutWindow(`/nets/${netId}/pane/traffic`, `ectlogger-traffic-${netId}`, 'traffic', 950, 650);
  const handlePopOutTraffic = () => {
    if (trafficPopout.open()) traffic.onClose();
    else setToastMessage('Popup blocked — please allow popups for this site.');
  };
  const handleFloatToWindowTraffic = () => { handleAttachTraffic(); handlePopOutTraffic(); };
  // Script, Announcements and Notes in their own real windows (NetPaneWindow
  // renders the same panel there). Like Map/Traffic these are one-off panels
  // opened from the toolbar, so popping one out closes it here.
  const scriptPopout = usePoppedOutWindow(`/nets/${netId}/pane/script`, `ectlogger-script-${netId}`, 'script', 700, 800);
  const scheduleAnnouncementsPopout = usePoppedOutWindow(`/nets/${netId}/pane/announcements`, `ectlogger-announcements-${netId}`, 'scheduleAnnouncements', 700, 800);
  const notesPopout = usePoppedOutWindow(`/nets/${netId}/pane/notes`, `ectlogger-notes-${netId}`, 'notes', 700, 800);
  const handlePopOutScript = () => {
    if (scriptPopout.open()) script.onClose();
    else setToastMessage('Popup blocked — please allow popups for this site.');
  };
  const handlePopOutScheduleAnnouncements = () => {
    if (scheduleAnnouncementsPopout.open()) scheduleAnnouncements.onClose();
    else setToastMessage('Popup blocked — please allow popups for this site.');
  };
  const handlePopOutNotes = () => {
    if (notesPopout.open()) announcements.onClose();
    else setToastMessage('Popup blocked — please allow popups for this site.');
  };
  // A popped-out window can edit the script or notes, which this window only
  // holds in `net` - reload it when such a window closes so reopening the
  // panel (or the combined PDF) shows what was saved there. Announcements
  // need nothing: that panel fetches its own text each time it opens.
  const docPopoutOpen = scriptPopout.isOpen || notesPopout.isOpen;
  const prevDocPopoutOpen = React.useRef(false);
  React.useEffect(() => {
    if (prevDocPopoutOpen.current && !docPopoutOpen) fetchNet();
    prevDocPopoutOpen.current = docPopoutOpen;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [docPopoutOpen]);
  // Lets a pane jump directly from the in-page floating overlay to a real
  // window in one click, instead of re-docking first and then popping out.
  const handleFloatToWindowChat = () => { handleAttachChat(); handlePopOutChat(); };
  const handleFloatToWindowActivityLog = () => { handleAttachActivityLog(); handlePopOutActivityLog(); };
  const handleFloatToWindowCheckIns = () => { handleAttachCheckInList(); popOutCheckIns(); };
  const showMapDocked = map.open && mapDocked;
  const showCoverageDocked = coverage.open && coverageDocked;
  // Traffic panel visibility: net.traffic_enabled AND that net's NCS/logger/
  // owner/admin (TRAFFIC-HANDLING-DESIGN.md D3 rule 4), computed here (ahead
  // of the `if (!net) return` guard below) rather than reusing
  // canManageCheckIns, which is computed after that guard. Mirrors
  // canManageCheckIns's own boolean exactly -- see that computation further
  // down for the canonical version.
  const userTrafficRole = netRoles.find((role: any) => role.user_id === user?.id);
  const canViewNetTraffic = user?.id === net?.owner_id
    || user?.role === 'admin'
    || !!net?.is_owner_or_ncs
    || (userTrafficRole?.role === 'NCS' && userTrafficRole?.is_active !== false)
    || userTrafficRole?.role === 'LOGGER';
  // The PDF libraries download with the first PDF. Net control gets them once
  // the net has settled, so a PDF still works if the connection drops.
  const isRunningNet = !!canViewNetTraffic && ['active', 'lobby'].includes(net?.status ?? '');
  useEffect(() => {
    if (!isRunningNet) return;
    const timer = setTimeout(fetchPdfToolsEarly, 10_000);
    return () => clearTimeout(timer);
  }, [isRunningNet]);
  // Whether the toolbar even offers Traffic. The pane itself is on-demand
  // from there (traffic.open), like Map and Coverage -- it is no longer
  // force-docked whenever the net has traffic turned on.
  const canOpenTraffic = !!net?.traffic_enabled && !!canViewNetTraffic;
  const showTraffic = canOpenTraffic && traffic.open && trafficDocked;
  // True once neither Chat, Activity Log, Map, Coverage, nor Traffic has
  // anything docked — the side column disappears entirely in that case, so
  // the check-in list should expand to fill it.
  const sidePanelsEmpty = (chatDetached || chatPopout.isOpen) && (activityLogDetached || activityLogPopout.isOpen) && !showMapDocked && !showCoverageDocked && !showTraffic;

  const leftPanelsActive = (script.open && scriptDocked) || (announcements.open && announcementsDocked) || (scheduleAnnouncements.open && scheduleAnnouncementsDocked);
  const centerActive = !checkInListDetached && !checkInsPopout.isOpen;
  const rightActive = !sidePanelsEmpty;
  const columnWidths = getColumnWidths(leftPanelsActive, centerActive, rightActive);
  // Resizable weight override for each column, seeded from the fixed split
  // above so a first drag starts from today's proportions. Only takes effect
  // once columns can sit side by side (md+); below that Grid's own xs={12}
  // stacking is left alone.
  const leftColumnStyle = isMdUp && leftPanelsActive
    ? { flexGrow: getColumnWeight('left', columnWidths.left), flexBasis: 0, maxWidth: 'none', minWidth: 0 } as React.CSSProperties
    : undefined;
  const centerColumnStyle = isMdUp && centerActive
    ? { flexGrow: getColumnWeight('center', columnWidths.center), flexBasis: 0, maxWidth: 'none', minWidth: 0 } as React.CSSProperties
    : undefined;
  const rightColumnStyle = isMdUp && rightActive
    ? { flexGrow: getColumnWeight('right', columnWidths.right), flexBasis: 0, maxWidth: 'none', minWidth: 0 } as React.CSSProperties
    : undefined;


  // Live message socket (connection, reconnect, message routing, cleanup).
  // Returns the socket so send-sites below can broadcast active speaker /
  // frequency / check-in events. Placed after the fetch functions so they can
  // be passed in as message handlers.
  const ws = useNetWebSocket({
    netId,
    user,
    autoCloseEnabled: net?.auto_close_after_minutes != null,
    sentLog: !!net?.log_sent_at,
    fetchCheckIns,
    fetchNet,
    fetchNetRoles,
    fetchNetStats,
    setActiveSpeakerId,
    setCheckIns,
    setToastMessage,
    setHighlightCheckIn,
    setBulkCheckInActive,
    fetchCanHearReports,
    onNetDeleted: (data) => leaveDeletedNet(data.template_id ?? net?.template_id),
  });

  const handleAssignRole = async () => {
    if (!selectedUserId) {
      setToastMessage('Please select a user');
      return;
    }

    try {
      // Remove any existing role for this user
      const existingRole = netRoles.find((r: any) => r.user_id === selectedUserId);
      if (existingRole) {
        await api.delete(`/nets/${netId}/roles/${existingRole.id}`);
      }
      // Assign new role
      await api.post(`/nets/${netId}/roles`, null, {
        params: {
          user_id: selectedUserId,
          role: selectedRole
        }
      });
      setSelectedUserId('');
      setSelectedRole('NCS');
      // Auto-refresh roles and check-ins for all users
      await fetchNetRoles();
      await fetchCheckIns();
    } catch (error: any) {
      console.error('Failed to assign role:', error);
      setToastMessage(getErrorMessage(error, 'Failed to assign role'));
    }
  };

  const handleRemoveRole = async (roleId: number) => {
    if (!confirm('Remove this role assignment?')) return;

    try {
      await api.delete(`/nets/${netId}/roles/${roleId}`);
      fetchNetRoles();
    } catch (error: any) {
      console.error('Failed to remove role:', error);
      setToastMessage(getErrorMessage(error, 'Failed to remove role'));
    }
  };

  // Check if topic/poll config is needed before starting
  const needsTopicPollConfig = () => {
    if (!net) return false;
    const needsTopic = net.topic_of_week_enabled && !net.topic_of_week_prompt;
    const needsPoll = net.poll_enabled && !net.poll_question;
    return needsTopic || needsPoll;
  };

  // Start net before the scheduled time asks first: it used to open the
  // lobby then, and now begins the net (see utils/netStart.ts).
  const handleStartNetClick = () => {
    if (net && isBeforeScheduledStart(net)) {
      earlyStartDialog.onOpen();
    } else {
      proceedStartNet();
    }
  };

  const proceedStartNet = () => {
    if (needsTopicPollConfig()) {
      handleOpenTopicPollConfig('start');
    } else {
      handleStartNet('live');
    }
  };

  const handleOpenLobbyClick = () => {
    if (needsTopicPollConfig()) {
      handleOpenTopicPollConfig('open-lobby');
    } else {
      handleStartNet('lobby');
    }
  };

  // "Go live" (LOBBY -> ACTIVE) needs the same topic/poll check as starting a
  // draft/scheduled net -- a net that auto-opened its lobby never went
  // through handleStartNetClick, so this is often the first and only chance
  // to catch an unset topic before check-ins start.
  const handleGoLiveClick = () => {
    if (needsTopicPollConfig()) {
      handleOpenTopicPollConfig('go-live');
    } else {
      handleGoLive();
    }
  };

  const handleTopicPollSave = async () => {
    // Save the topic/poll configuration first
    try {
      const updates: any = {};
      if (net?.topic_of_week_enabled) {
        updates.topic_of_week_prompt = tempTopicPrompt || null;
      }
      if (net?.poll_enabled) {
        updates.poll_question = tempPollQuestion || null;
      }
      await netApi.update(Number(netId), updates);
      topicPollDialog.onClose();
      // Then resume whichever action opened this dialog
      if (topicPollAction === 'go-live') {
        handleGoLive();
      } else {
        handleStartNet(topicPollAction === 'open-lobby' ? 'lobby' : 'live');
      }
    } catch (error) {
      console.error('Failed to save topic/poll config:', error);
      setToastMessage('Failed to save configuration');
    }
  };

  // Open lobby ('lobby') and Start net ('live') are separate endpoints that
  // share everything else: NCS role, auto check-in, and the form reset below.
  const handleStartNet = async (to: 'lobby' | 'live') => {
    setStartingNet(true);
    try {
      await (to === 'lobby' ? netApi.openLobby(Number(netId)) : netApi.start(Number(netId)));
      fetchNet();
      fetchCheckIns();
      fetchNetRoles();  // Fetch roles since NCS is assigned when starting
      // Clear the form so it's ready for the next check-in
      setCheckInForm({
        callsign: '',
        name: '',
        location: '',
        skywarn_number: '',
        weather_observation: '',
        power_source: '',
        power: '',
        feedback: '',
        notes: '',
        relayed_by: '',
        available_frequency_ids: [],
        custom_fields: {},
        topic_response: '',
        poll_response: '',
        status: 'checked_in',
        self_role_choice: 'standard',  // Standard by default -- see the initial form state above
      });
    } catch (error) {
      console.error('Failed to start net:', error);
      setStartingNet(false);
    }
  };

  // Closing with stations' off-net entries still awaiting review: the close
  // dialog says so and offers Review or Accept all. Pending entries are left
  // off the emailed ICS-309, and can still be accepted after the net closes.
  const [pendingOffNetCount, setPendingOffNetCount] = useState(0);
  useEffect(() => {
    if (!closeNetDialog.open || !net?.actions?.review_off_net_log) {
      setPendingOffNetCount(0);
      return;
    }
    offNetLogApi.list(net.id)
      .then(({ data }) => setPendingOffNetCount(data.pending_count))
      .catch(() => setPendingOffNetCount(0));
  }, [closeNetDialog.open, net?.id, net?.actions?.review_off_net_log]);

  const handleReviewOffNet = () => {
    closeNetDialog.onClose();
    offNetLog.onOpen();
  };

  // The Close Net button that is running. Its buttons wait while it does,
  // so a second click can't reach a net the first one already closed.
  const [closingAction, setClosingAction] = useState<ClosingAction | null>(null);

  // ========== WHO RAN THIS NET? ==========
  // Asked in the Close window when nobody would be credited as NCS. Checked
  // each time the window opens, since check-ins and roles change during a net.
  const [ncsNeeded, setNcsNeeded] = useState(false);
  const [ncsCheckInId, setNcsCheckInId] = useState<number | null>(null);
  const checkNcsNeeded = async (): Promise<boolean> => {
    try {
      const needed = (await netApi.ncsNeeded(Number(netId))).data.needed;
      setNcsNeeded(needed);
      return needed;
    } catch (error) {
      console.error('Failed to check whether an NCS is needed:', error);
      return false;
    }
  };
  useEffect(() => {
    if (!closeNetDialog.open) return;
    setNcsCheckInId(null);
    checkNcsNeeded();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [closeNetDialog.open]);

  // ========== LONG STAYS NOBODY ENDED ==========
  // Asked about in the Close window when there are any (backend
  // services/long_stays.py), and from the net's page once it has closed.
  const preferUtc = user?.prefer_utc || false;
  const closeLongStays = useLongStays(Number(netId), closeNetDialog.open && !!net?.actions?.confirm_stays, preferUtc);
  const [checkOutTimesOpen, setCheckOutTimesOpen] = useState(false);
  const { people: unconfirmedPeople, setPeople: setUnconfirmedPeople } = useUnconfirmedStays(net, checkIns);
  // Marks only on a net somebody was asked about; the Reports menu offers the
  // list on any closed net that has one.
  const unconfirmedCheckInIds = useMemo(
    () => (net?.long_stays_asked ? unconfirmedIds(unconfirmedPeople) : undefined),
    [net?.long_stays_asked, unconfirmedPeople],
  );
  const showCheckOutTimes = useCallback(() => setCheckOutTimesOpen(true), []);
  const openCheckOutTimes = unconfirmedPeople.length > 0 ? showCheckOutTimes : undefined;

  // ?long_stays=1: the button in the email about them. Signed out, it goes
  // through sign-in and comes back.
  useEffect(() => {
    if (!net || searchParams.get('long_stays') !== '1') return;
    if (!isAuthenticated) {
      navigate(signInPath(`/nets/${net.id}?long_stays=1`));
      return;
    }
    if (!user) return;
    setSearchParams(prev => { prev.delete('long_stays'); return prev; }, { replace: true });
    if (net.actions?.confirm_stays) setCheckOutTimesOpen(true);
    else setToastMessage('Only net control and the net\'s managers can fix its check-out times.');
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [net?.id, isAuthenticated, user?.id]);

  // A refused close keeps the window open when the answers were the problem:
  // the net is still running. Returns whether it is.
  const stillRunningAfterRefusal = async (): Promise<boolean> => {
    if (closeLongStays.answers.length === 0 && !closeLongStays.endedAt) return false;
    const { data } = await netApi.get(Number(netId));
    if (data.status !== 'active' && data.status !== 'lobby') return false;
    await closeLongStays.reload();
    return true;
  };

  const handleAcceptOffNetAndClose = async () => {
    setClosingAction('accept-and-send');
    try {
      await offNetLogApi.acceptPending(Number(netId));
    } catch (error) {
      console.error('Failed to accept off-net entries:', error);
      setToastMessage(getErrorMessage(error, 'Failed to accept the off-net entries'));
      setClosingAction(null);
      return;
    }
    await handleCloseNet(false, 'accept-and-send');
  };

  // A demo net is gone (deleted by someone here, or by the server's sweep):
  // say so and go to its schedule's page, else the home page. Called by the
  // 'net_deleted' WebSocket message and by this page's own delete, so a
  // function declaration (hoisted) keeps it usable above the socket setup.
  function leaveDeletedNet(templateId?: number | null) {
    showFlashNotice(DEMO_NET_DELETED_NOTICE);
    navigate(deletedNetDestination(templateId));
  }

  // Close window of a demo net: Delete now closes and deletes it at once (the
  // server answers 204 with no body), Keep 24 hours is the normal close.
  const handleCloseDemoNet = async (deleteNow: boolean) => {
    setClosingAction(deleteNow ? 'delete-demo' : 'keep-demo');
    try {
      await netApi.close(Number(netId), false, deleteNow ? null : (ncsNeeded ? ncsCheckInId : null), deleteNow,
        deleteNow ? undefined : closeLongStays);
      closeNetDialog.onClose();
      if (deleteNow) {
        leaveDeletedNet(net?.template_id);
        return;
      }
      await fetchNet();
      setToastMessage('Net closed. It is deleted in 24 hours.');
    } catch (error: any) {
      console.error('Failed to close demo net:', error);
      setToastMessage(getErrorMessage(error, 'Failed to close the net'));
      if (error?.response?.data?.detail === NCS_NEEDED_DETAIL) {
        setNcsNeeded(true);
        return;
      }
      if (error?.response?.status === 400) {
        if (await stillRunningAfterRefusal()) return;
        closeNetDialog.onClose();
        await fetchNet();
      }
    } finally {
      setClosingAction(null);
    }
  };

  // Banner's Delete now on a closed demo net (after its confirmation)
  const handleDeleteDemoNow = async () => {
    try {
      await netApi.delete(Number(netId), net?.status);
      leaveDeletedNet(net?.template_id);
    } catch (error) {
      console.error('Failed to delete demo net:', error);
      setToastMessage(getErrorMessage(error, 'Failed to delete the net'));
    }
  };

  const handleCloseNet = async (holdLog = false, action?: ClosingAction) => {
    setClosingAction(action ?? (holdLog ? 'hold' : 'send'));
    try {
      archiveReminderShownRef.current = true; // opened below, not by the page's own effect
      const { data: closedNet } = await netApi.close(Number(netId), holdLog, ncsNeeded ? ncsCheckInId : null, false, closeLongStays);
      closeNetDialog.onClose();
      // Poll results and topic answers are derived from the check-in list
      // (utils/netResponses.ts), so they need no fetch of their own here
      await fetchNet();
      
      // A held log can't be archived yet; the banner offers Send the log.
      if (holdLog) {
        setToastMessage('Net closed. Send the log when it is finished.');
      } else {
        // One notice at a time: they share the bottom of the screen
        if (closedAsBefore(closedNet)) {
          setToastMessage('Net closed. Nothing changed since its log was sent, so no new log went out.');
        } else {
          archiveReminder.onOpen();
        }
      }
    } catch (error: any) {
      console.error('Failed to close net:', error);
      archiveReminderShownRef.current = false;
      setToastMessage(getErrorMessage(error, 'Failed to close the net'));
      // Nobody is credited as NCS any more (a role changed since the window
      // opened): keep it open with the question showing.
      if (error?.response?.data?.detail === NCS_NEEDED_DETAIL) {
        setNcsNeeded(true);
        return;
      }
      // Already closed (from another tab, or by someone else): show it as
      // it is rather than leaving the dialog up.
      if (error?.response?.status === 400) {
        if (await stillRunningAfterRefusal()) return;
        closeNetDialog.onClose();
        await fetchNet();
      }
    } finally {
      setClosingAction(null);
    }
  };

  // Send the log of a net closed with "Finish the log later", then offer
  // archive as a normal close does.
  const handleSendLog = async (sendNcsCheckInId?: number | null) => {
    try {
      await netApi.sendLog(Number(netId), sendNcsCheckInId);
      await fetchNet();
      setToastMessage('Net log sent.');
      archiveReminderShownRef.current = true;
      archiveReminder.onOpen();
    } catch (error: any) {
      console.error('Failed to send net log:', error);
      setToastMessage(getErrorMessage(error, 'Failed to send the net log'));
    }
  };

  // Go Live: Transition from LOBBY to ACTIVE mode
  const handleGoLive = async () => {
    try {
      await api.post(`/nets/${netId}/go-live`);
      await fetchNet();
      setToastMessage('Net is now LIVE! Subscribers have been notified.');
    } catch (error: any) {
      console.error('Failed to go live:', error);
      setToastMessage(getErrorMessage(error, 'Failed to go live'));
    }
  };

  const handleExportCSV = async () => {
    try {
      const response = await api.get(`/nets/${netId}/export/csv`, {
        responseType: 'blob',
      });
      
      // Create download link
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${net?.name.replace(/ /g, '_')}_${new Date().toISOString().split('T')[0]}.csv`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Failed to export CSV:', error);
    }
  };

  const handleExportICS309 = async () => {
    try {
      const response = await api.get(`/nets/${netId}/export/ics309`, {
        responseType: 'blob',
      });

      // Create download link
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `ICS309_${net?.name.replace(/ /g, '_')}_${new Date().toISOString().split('T')[0]}.csv`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Failed to export ICS-309:', error);
    }
  };

  // Form-accurate ICS-309 PDF, via ICS309PrintView + utils/pdfExport.ts (same
  // pipeline as TrafficDetail.tsx's radiogram/ICS-213 PDFs). Unlike those, the
  // data isn't already on the page -- fetch it, mount the off-screen print
  // view below, then export it once the effect confirms it painted.
  const [ics309PrintData, setIcs309PrintData] = useState<Ics309LogData | null>(null);

  const handleExportICS309Pdf = async () => {
    try {
      const response = await netApi.getIcs309Log(Number(netId));
      setIcs309PrintData(response.data);
    } catch (error) {
      console.error('Failed to export ICS-309 PDF:', error);
    }
  };

  // The view lays out its own pages (blocks 1-4 and 6-7 on each), then
  // calls this; each page becomes one PDF page.
  const exportIcs309Pages = () => {
    exportPagesToPdf('ics309-print-view', {
      filename: `ICS309_${net?.name.replace(/ /g, '_') || 'net'}`,
    })
      .catch((error) => console.error('Failed to export ICS-309 PDF:', error))
      .finally(() => setIcs309PrintData(null));
  };

  // Combined PDF of the net's three Markdown documents (script, the
  // schedule's announcements, the net's notes) -- the same print layout each
  // panel's own PDF button uses (utils/markdownDocsPdf.tsx). The schedule's
  // announcements aren't part of the net, so they are fetched at click time.
  // ========== NET DOCUMENT PDFs (Reports menu) ==========
  // The schedule's announcements live on the schedule, not the net, so they
  // are loaded once here: the Reports menu offers "Announcements PDF" only
  // when there is something to print.
  const [scheduleAnnouncementsText, setScheduleAnnouncementsText] = useState('');
  useEffect(() => {
    setScheduleAnnouncementsText('');
    if (!net?.template_id) return;
    let alive = true;
    templateApi.get(net.template_id)
      .then((res) => { if (alive) setScheduleAnnouncementsText(res.data.announcements || ''); })
      .catch(() => { /* no announcements item rather than an error */ });
    return () => { alive = false; };
  }, [net?.template_id]);

  // One document per download, the same PDF its panel's own button makes.
  const handleExportNetDocPdf = async (doc: NetDocKind) => {
    if (!net) return;
    const { title, content } = {
      script: { title: 'Net Script', content: net.script || '' },
      announcements: { title: 'Announcements', content: scheduleAnnouncementsText },
      notes: { title: 'Net Notes', content: net.announcements || '' },
    }[doc];
    try {
      await exportNetDocPdf({ net, title, content, preferUtc: user?.prefer_utc || false });
    } catch (error) {
      console.error(`Failed to export ${title} PDF:`, error);
    }
  };

  // State for archive undo functionality
  const [pendingArchive, setPendingArchive] = React.useState<boolean>(false);
  const archiveTimeoutRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);

  const handleArchive = async () => {
    // Show actionable toast with undo option
    setPendingArchive(true);
    setToastMessage('Net archived. Click UNDO to restore.');
    
    // Set timeout to actually perform archive after 5 seconds
    archiveTimeoutRef.current = setTimeout(async () => {
      try {
        await api.post(`/nets/${netId}/archive`);
        setPendingArchive(false);
        navigate('/dashboard');
      } catch (error) {
        console.error('Failed to archive net:', error);
        setPendingArchive(false);
        setToastMessage('Failed to archive net');
      }
    }, 5000);
  };

  const handleUndoArchive = () => {
    if (archiveTimeoutRef.current) {
      clearTimeout(archiveTimeoutRef.current);
      archiveTimeoutRef.current = null;
    }
    setPendingArchive(false);
    setToastMessage('Archive cancelled');
  };

  // ========== REOPEN ==========
  // The notice after closing goes away with the net's closed state (effect below).
  const reopenDialog = useDialog();
  const [reopening, setReopening] = useState(false);
  const handleReopen = async () => {
    setReopening(true);
    try {
      await netApi.reopen(Number(netId));
      setToastMessage('Net reopened.');
    } catch (error) {
      console.error('Failed to reopen net:', error);
      setToastMessage(getErrorMessage(error, 'Failed to reopen the net'));
    } finally {
      reopenDialog.onClose();
      setReopening(false);
      await fetchNet();
    }
  };

  // Undo on the banner after closing (LogDueBanner): the same action, in one
  // click, while nobody has been emailed. Refused if the log has just gone.
  const handleUndoClose = async () => {
    try {
      await netApi.reopen(Number(netId), true);
      setToastMessage('The net is open again. Nobody was emailed.');
    } catch (error) {
      console.error('Failed to undo closing the net:', error);
      setToastMessage(getErrorMessage(error, 'Failed to undo closing the net'));
    } finally {
      await fetchNet();
    }
  };

  // Send now on that banner. The archive reminder is already up from the close.
  const handleSendLogNow = async () => {
    try {
      await netApi.sendLog(Number(netId));
      setToastMessage('Net log sent.');
    } catch (error) {
      console.error('Failed to send net log:', error);
      setToastMessage(getErrorMessage(error, 'Failed to send the net log'));
    } finally {
      await fetchNet();
    }
  };

  const handleUnarchive = async () => {
    try {
      await api.post(`/nets/${netId}/unarchive`);
      setToastMessage('Net unarchived and moved back to closed status');
      fetchNet(); // Refresh net data to update status
    } catch (error) {
      console.error('Failed to unarchive net:', error);
      setToastMessage('Failed to unarchive net');
    }
  };

  const handleDeleteConfirmed = async () => {
    try {
      await netApi.delete(Number(netId), net?.status);
      navigate('/dashboard');
    } catch (error) {
      console.error('Failed to delete net:', error);
      setToastMessage(getErrorMessage(error, 'Failed to delete net'));
      fetchNet();
    }
  };

  // Opens the shared delete confirmation (ArchiveDialogs), which spells out
  // that the check-ins, chat and statistics go with it.
  const handleDelete = () => archiveDeleteConfirm.onOpen();

  // A built-in field's label, as the admin named it (utils/checkInFields.ts).
  const labelOf = (name: string) => fieldLabel(fieldDefinitions as any[], name);

  // Get appropriate callsign based on active frequency mode
  const getAppropriateCallsign = (): string => {
    if (!user) return '';
    
    // Check if active frequency is GMRS mode
    const activeFreq = net?.frequencies?.find((f: Frequency) => f.id === net?.active_frequency_id);
    const isGmrsFrequency = activeFreq?.mode === 'GMRS';
    
    // If GMRS frequency and user has a GMRS callsign, use it
    if (isGmrsFrequency && user.gmrs_callsign) {
      return user.gmrs_callsign;
    }
    
    // Otherwise use primary (amateur) callsign
    return user.callsign || '';
  };


  // Check-in ids that already have at least one outgoing "can hear" report,
  // for the ear icon's row indicator color. Must be above the early return
  // below so hook count never changes between renders.
  const canHearReporterCheckInIds = React.useMemo(() => {
    return Array.from(new Set(canHearReports.map((r: any) => r.reporter_check_in_id)));
  }, [canHearReports]);

  // What the check-in list draws, each piece redrawn only when its own data
  // changes. Hooks, so above the early return below.
  const {
    stationRoles, ncsRoles, staffRoleRank,
    getStatusIcon, getStatusTooltip, getStatusLabel, getNcsIcon,
    getNcsColor, getNcsColorForFrequency, getEnabledCustomFields, isFieldRequired, showRelayedBy, stationRows, listOrder,
  } = useCheckInListData({
    net, checkIns, channelMarks, netRoles, callsignRoles, fieldDefinitions, searchQuery, frequencyIds: filteredFrequencyIds,
    sites: siteCoverage.sites,
  });
  // Row handlers that keep one identity, so the list isn't redrawn with the page
  const keepIdentity = useLatestHandlers<CheckInActions & Record<
    'handleDetachCheckInList' | 'handlePopOutCheckIns', () => void
  > & Record<'refreshRoles' | 'refreshCheckIns', () => Promise<void>>>();

  if (!net) {
    return <Container><Typography>Loading...</Typography></Container>;
  }

  const isOwner = user?.id === net.owner_id;
  const isAdmin = user?.role === 'admin';
  
  // Check if user has NCS or Logger role
  const userNetRole = netRoles.find((role: any) => role.user_id === user?.id);
  // isAssignedNCS: has the NCS role record regardless of active state (used for toggle button visibility)
  const isAssignedNCS = userNetRole?.role === 'NCS';
  // isNCS: actively operating as NCS (has role AND is_active is not false)
  const isNCS = isAssignedNCS && userNetRole?.is_active !== false;
  // Role is stored as uppercase 'NCS' or 'LOGGER' in the database
  const isNCSOrLogger = userNetRole && (userNetRole.role === 'NCS' && userNetRole.is_active !== false || userNetRole.role === 'LOGGER');
  
  // NCS users can manage the net (edit settings, close, etc.) - they're co-owners.
  // net.is_owner_or_ncs is also true for active template staff (set
  // server-side). isAdmin comes from user.role, which is 'admin' only while
  // admin mode is open (AuthContext).
  const canManage = isOwner || isAdmin || isNCS || !!net?.is_owner_or_ncs;
  const canManageCheckIns = canManage || isNCSOrLogger;


  // The check-in the "Who can this station hear?" dialog is currently open
  // for, resolved from the full (unfiltered) check-in list. Null when the
  // dialog is closed or the check-in it was opened for has since been removed.
  const canHearDialogCheckIn = canHearDialogCheckInId !== null
    ? checkIns.find((ci: CheckIn) => ci.id === canHearDialogCheckInId) || null
    : null;

  // The check-in the "Edit your check-in" dialog is open for (pencil on the
  // station's own row, or the toolbar's Edit check-in).
  const editOwnCheckIn = editOwnCheckInId !== null
    ? checkIns.find((ci: CheckIn) => ci.id === editOwnCheckInId) || null
    : null;

  // Per-action permissions from the server (utils/netActions.ts): each
  // management button is gated on the flag for its own action.
  const actions = getNetActions(net);
  const canStartNet = actions.start;
  // Off-net log: net control staff, or a signed-in station checked in here,
  // on a net that keeps an ICS-309 (the only place its entries go; an ARES
  // tool, not for a social net -- Brad, 2026-11-01). The server applies the
  // same rule (routers/off_net_log.py).
  const canUseOffNetLog = isAuthenticated && !!net?.ics309_enabled && (
    actions.log_off_net || checkIns.some((ci: CheckIn) => ci.user_id === user?.id)
  );
  // Recording "who can this station hear?" for any row: NCS, Logger, Relay
  // and the net's managers, not the broad canManage, which also includes
  // schedule staff who hold no role here and would be refused.
  const canReportCanHear = actions.record_coverage;
  
  // Check if net has any actively-serving NCS (a stepped-down NCS's role row
  // stays in netRoles with is_active=false, not deleted -- see toggle_self_net_role).
  const hasNCS = netRoles.some((role: any) => role.role === 'NCS' && role.is_active !== false);

  // Is there an NCS other than the current user actively acting as NCS right
  // now? Used to warn before stepping away leaves the net with no one
  // actively running it.
  const otherActiveNCSExists = netRoles.some(
    (role: any) => role.role === 'NCS' && role.user_id !== user?.id && role.is_active !== false
  );

  // Helper to get NCS callsign for a frequency
  const getNcsForFrequency = (frequencyId: number) => {
    const role = ncsRoles.find((r: any) => r.active_frequency_id === frequencyId);
    // Never falls back to the email: this label sits in a tooltip, where Public mode cannot hide it
    return role ? (displayCallsign(role, false) || null) : null;
  };

  // Check-in row action handlers: create/edit/delete, status + role changes,
  // inline-edit save/cancel/field-change/keydown/blur, active-speaker/hand
  // toggles, and frequency claim/filter/set-active. Plain factory (not a
  // hook) since some handlers need canManage/ncsRoles/userNetRole, which are
  // computed after the `if (!net) return` above.
  const {
    handleDetachCheckInList,
    handlePopOutCheckIns,
    refreshRoles,
    refreshCheckIns,
    handleCallsignLookup,
    handleCheckIn,
    submitCheckIn,
    handleStatusChange,
    handleDeleteCheckIn,
    handleMarkChannel,
    handleStartInlineEdit,
    handleInlineFieldChange,
    handleInlineKeyDown,
    handleInlineBlur,
    handleSetActiveSpeaker,
    handleToggleHand,
    handleFrequencyChipClick,
  } = keepIdentity({
    handleDetachCheckInList: detachCheckInList,
    handlePopOutCheckIns: popOutCheckIns,
    refreshRoles: fetchNetRoles,
    refreshCheckIns: fetchCheckIns,
    ...getCheckInActions({
      netId, net, checkIns, netRoles: stationRoles, user, isOwner, isAdmin, owner,
      canManageCheckIns, userNetRole, ws,
      checkInForm, inlineEditingId, inlineEditValues, activeSpeakerId, inlineEditRowRef, lookupFilledRef,
      setCheckInForm, setToastMessage, setLookupMessage, setInlineEditingId, setInlineEditFocusField,
      setInlineEditValues, setCheckIns, setActiveSpeakerId, setNet, setFilteredFrequencyIds,
      fetchCheckIns, fetchNetRoles, askDelete: deletePrompt.ask,
    }),
  });

  // Filter check-ins based on search query AND frequency filter
  const filteredCheckIns = checkIns.filter((checkIn: CheckIn) => {
    // First apply search filter
    if (searchQuery.trim()) {
      const query = searchQuery.toLowerCase();
      const matchesSearch = (
        checkIn.callsign?.toLowerCase().includes(query) ||
        checkIn.name?.toLowerCase().includes(query) ||
        checkIn.location?.toLowerCase().includes(query)
      );
      if (!matchesSearch) return false;
    }
    
    // Then apply frequency filter (if any frequencies are selected)
    if (filteredFrequencyIds.length > 0) {
      // Always show NCS operators regardless of frequency filter
      const isNcsUser = ncsRoles.some((r) => roleMatchesCheckIn(r, checkIn));
      if (isNcsUser) return true;
      
      // Check if the check-in has any of the filtered frequencies in available_frequencies
      const checkInFreqs = checkIn.available_frequencies || [];
      const hasMatchingFreq = filteredFrequencyIds.some(fid => checkInFreqs.includes(fid));
      if (!hasMatchingFreq) return false;
    }

    return true;
  }).sort((a: CheckIn, b: CheckIn) =>
    compareCheckInsByRole(a, b, staffRoleRank, net?.mobile_priority_sort !== false)
  );

  // Shared by the floating and docked CheckInMap instances below. The split
  // itself lives in utils/checkInMarkers.ts so this page, the net report
  // and the statistics page all resolve roles the same way -- this copy used
  // to test `r.role === 'Relay'` against an API that returns 'RELAY' (so a
  // relay station was never colored, and the legend entry never appeared) and
  // ignored is_active (so a station kept its NCS color after stepping down).
  const { ncsUserIds, loggerUserIds, relayUserIds } = getMarkerRoleIds(netRoles);

  // Find the user's active check-in (not checked out)
  const userActiveCheckIn = checkIns.find(
    (checkIn: any) => checkIn.user_id === user?.id && checkIn.status !== 'checked_out'
  );

  const handleCheckOut = async () => {
    if (!userActiveCheckIn) return;
    
    // Check if user is NCS and if there are other NCS members
    const isUserNCS = netRoles.some((role: any) => role.user_id === user?.id && role.role === 'NCS');
    if (isUserNCS) {
      const otherNCS = netRoles.filter((role: any) => 
        role.role === 'NCS' && 
        role.user_id !== user?.id &&
        checkIns.some((ci: any) => ci.user_id === role.user_id && ci.status !== 'checked_out')
      );
      if (otherNCS.length === 0) {
        setToastMessage('Cannot check out: You are the only active NCS. Please assign another NCS first.');
        return;
      }
    }
    
    try {
      await checkInApi.update(userActiveCheckIn.id, {
        status: 'checked_out',
        checked_out_at: new Date().toISOString(),
      });
      fetchCheckIns();
    } catch (error) {
      console.error('Failed to check out:', error);
      setToastMessage('Failed to check out');
    }
  };

  const handleClaimNCS = async () => {
    try {
      await netApi.claimNcs(Number(netId));
      // fetchNet too: the toolbar's per-action flags come from the net.
      await Promise.all([fetchNetRoles(), fetchNet()]);
      setToastMessage('You are now NCS');
    } catch (error: any) {
      console.error('Failed to claim NCS:', error);
      setToastMessage(getErrorMessage(error, 'Failed to claim NCS'));
    }
  };

  // Step up/down as NCS for this net (self-service role toggle)
  const handleToggleNCSRole = async () => {
    try {
      await netRoleApi.toggleSelf(Number(netId));
      // fetchNet too: stepping down removes toolbar actions server-side.
      await Promise.all([fetchNetRoles(), fetchNet()]);
    } catch (err: any) {
      setToastMessage(getErrorMessage(err, 'Could not toggle NCS role'));
    }
  };

  // Open the Topic/Poll configuration dialog, seeded with current values.
  // `action` is which button triggered this, so saving can resume the right one.
  const handleOpenTopicPollConfig = (action: TopicPollAction = 'start') => {
    setTempTopicPrompt(net?.topic_of_week_prompt || '');
    setTempPollQuestion(net?.poll_question || '');
    setTopicPollAction(action);
    topicPollDialog.onOpen();
  };

  // Open the NCS/Logger role management dialog (needs the current user list)
  const handleOpenRoleDialog = () => {
    fetchAllUsers();
    roleDialog.onOpen();
  };

  // Open the check-in dialog, pre-filled with the user's profile data
  const handleOpenCheckIn = () => {
    // Outside a team only net's team, say why instead of opening a form the
    // server would refuse
    if (net?.may_take_part === false) {
      setToastMessage(TEAM_ONLY_NO_CHECK_IN);
      return;
    }
    if (user) {
      setCheckInForm({
        callsign: getAppropriateCallsign(),
        name: user.name || '',
        location: selfCheckInLocation,
        skywarn_number: '',
        weather_observation: '',
        power_source: '',
        power: '',
        feedback: '',
        notes: '',
        relayed_by: '',
        available_frequency_ids: [],
        custom_fields: {},
        topic_response: '',
        poll_response: '',
        status: 'checked_in',
        // Defaults to Standard participant, not NCS or Logger. This dialog
        // can be reached without going through the Snackbar prompt (e.g.
        // the plain "Check In" button), so if the person doesn't touch the
        // role radio in CheckInFormDialog (shown when
        // net.current_user_ncs_eligible or current_user_logger_eligible is
        // true), submitting should never silently grant a role -- becoming
        // NCS or Logger must be an active choice.
        self_role_choice: 'standard',
      });
    }
    checkInDialog.onOpen();
  };

  return (
    <Container maxWidth={false} sx={{ height: { xs: 'auto', md: '100%' }, py: 0, px: { xs: 0.5, sm: 0 }, display: 'flex', flexDirection: 'column' }}>
      {/* Frames the whole browser viewport (not just this card) so a paused
          net is unmistakable even above the navbar — see app/net_pause.py */}
      {!!net.paused_at && (
        <Box
          aria-hidden
          sx={{
            position: 'fixed', inset: 0, border: '3px solid', borderColor: 'info.main',
            pointerEvents: 'none', zIndex: (theme) => theme.zIndex.appBar + 1,
          }}
        />
      )}
      <Paper
        sx={{
          p: 0.5, flex: { xs: 'none', md: 1 }, display: 'flex', flexDirection: 'column',
          // A live/lobby net keeps the fixed-viewport "dashboard" layout --
          // overflow:hidden here, so the check-in table/chat/activity log
          // each scroll independently inside their own fixed-height panel.
          // A closed/archived net adds the Poll Results/Topic Responses
          // summary Box (and, on some nets, more) *after* the check-in
          // table in this same flex column -- but the check-in table's
          // FloatingWindow wrapper is height:'100%', so it always claims
          // the whole column's height regardless of content, leaving zero
          // room for anything after it. With this stuck at 'hidden', that
          // summary was clipped out of the page entirely, with no
          // scrollbar anywhere able to reach it (reported on the ME Dirigo
          // Net, 2026-09-06). Closed/archived nets don't need the
          // independently-scrolling-panels treatment anymore -- there's no
          // live check-in entry happening -- so let the whole column
          // scroll as one normal page instead.
          overflow: { xs: 'visible', md: (net.status === 'closed' || net.status === 'archived') ? 'auto' : 'hidden' },
          minHeight: 0,
        }}
      >
      {autoCloseCountdown && (
        <AutoCloseWarningBanner autoCloseAt={net.auto_close_at} remainingLabel={autoCloseCountdown} />
      )}
      {/* Shows on every demo net: when it is deleted, and Delete now once it has closed */}
      {isDemoNet(net) && (
        <DemoNetBanner
          net={net}
          preferUtc={user?.prefer_utc || false}
          canDelete={actions.delete_demo}
          onDelete={handleDeleteDemoNow}
        />
      )}
      {/* Shows on a net closed with "Finish the log later" until its log is sent */}
      {isLogHeld(net) && (
        <DraftLogBanner
          canSend={actions.close}
          onSendLog={handleSendLog}
          checkNcsNeeded={checkNcsNeeded}
          onFixCheckOuts={openCheckOutTimes}
          checkIns={checkIns}
        />
      )}
      {/* Shows to whoever may close the net, for the few minutes before its log goes out */}
      {isLogDue(net) && actions.close && (
        <LogDueBanner
          dueAt={net.log_due_at!}
          preferUtc={user?.prefer_utc || false}
          onUndo={handleUndoClose}
          onSendNow={handleSendLogNow}
          onElapsed={fetchNet}
        />
      )}
      <NetViewHeader
        net={net}
        netId={netId}
        actions={actions}
        canManageCheckIns={canManageCheckIns}
        canStartNet={canStartNet}
        isAuthenticated={isAuthenticated}
        isAssignedNCS={isAssignedNCS}
        isNCS={isNCS}
        hasNCS={hasNCS}
        otherActiveNCSExists={otherActiveNCSExists}
        user={user}
        userNetRole={userNetRole}
        userActiveCheckIn={userActiveCheckIn}
        netStats={netStats}
        onShowProfile={(userId: number) => { setProfileCallsign(null); setProfileUserId(userId); }}
        fieldDefinitions={fieldDefinitions as any[]}
        onQueuedCheckInsSent={fetchCheckIns}
        activeSites={reportingSites(siteCoverage.sites).length > 0 ? activeSiteNames(checkIns, siteCoverage.sites) : null}
        countdownTime={countdownTime}
        lobbyOpensCountdown={lobbyOpensCountdown}
        durationTime={durationTime}
        checkInsCount={checkIns.length}
        searchQuery={searchQuery}
        filteredFrequencyIds={filteredFrequencyIds}
        setFilteredFrequencyIds={setFilteredFrequencyIds}
        startingNet={startingNet}
        highlightStartNet={highlightStartNet}
        highlightCheckIn={highlightCheckIn}
        needsTopicPollConfig={needsTopicPollConfig}
        getNcsColor={getNcsColor}
        getNcsColorForFrequency={getNcsColorForFrequency}
        getNcsForFrequency={getNcsForFrequency}
        onFrequencyChipClick={handleFrequencyChipClick}
        bulkCheckIn={bulkCheckIn}
        search={search}
        map={map}
        coverage={coverage}
        traffic={traffic}
        canViewTraffic={canOpenTraffic}
        offNetLog={offNetLog}
        sitesBoard={sitesBoard}
        netInfo={netInfo}
        hasSites={netHasSites(siteCoverage.sites)}
        canUseOffNetLog={canUseOffNetLog}
        script={script}
        scheduleAnnouncements={scheduleAnnouncements}
        announcements={announcements}
        topicHistory={topicHistory}
        importDialog={importDialog}
        closeNetDialog={closeNetDialog}
        onOpenTopicPollConfig={handleOpenTopicPollConfig}
        onOpenRoleDialog={handleOpenRoleDialog}
        onOpenCheckIn={handleOpenCheckIn}
        onStartNetClick={handleStartNetClick}
        onOpenLobbyClick={handleOpenLobbyClick}
        onClaimNCS={handleClaimNCS}
        onToggleHand={handleToggleHand}
        onStatusChange={handleStatusChange}
        onToggleNCSRole={handleToggleNCSRole}
        onCheckOut={handleCheckOut}
        onOpenCanHearDialog={setCanHearDialogCheckInId}
        onOpenEditCheckIn={setEditOwnCheckInId}
        onGoLive={handleGoLiveClick}
        onExportCSV={handleExportCSV}
        onResendLog={() => setResendLogOpen(true)}
        onFixCheckOuts={openCheckOutTimes}
        onExportICS309={handleExportICS309}
        onExportICS309Pdf={handleExportICS309Pdf}
        netDocs={{
          script: !!net.script?.trim(),
          announcements: !!scheduleAnnouncementsText.trim(),
          notes: !!net.announcements?.trim(),
        }}
        onExportNetDocPdf={handleExportNetDocPdf}
        onReopen={reopenDialog.onOpen}
        onArchive={handleArchive}
        onUnarchive={handleUnarchive}
        onDelete={handleDelete}
      />

      {/* Off-screen form-accurate ICS-309 print view, mounted only while
          handleExportICS309Pdf's fetch is resolving/exporting -- see the
          view's onReady, which captures its pages via exportPagesToPdf. */}
      {ics309PrintData && (
        <Box sx={{ position: 'fixed', top: 0, left: -9999, width: 0, height: 0, overflow: 'hidden' }}>
          <ICS309PrintView id="ics309-print-view" data={ics309PrintData} revision={revisionFooter(net?.log_revision, net?.log_revision_at, (date) => formDate(date, !!user?.prefer_utc), net?.log_replaces_sent_at)} onReady={exportIcs309Pages} />
        </Box>
      )}

      {/* Persistent banner while no NCS is actively present — see app/net_pause.py */}
      {!!net.paused_at && (
        <Alert variant="filled" severity="info" sx={{ borderRadius: 0 }}>
          Net Control has stepped away — this net has been paused until they return.
        </Alert>
      )}

        {(net.status === 'active' || net.status === 'lobby' || net.status === 'closed' || net.status === 'archived') && (
          <Grid container spacing={0} ref={columnsRef} sx={{ mt: 0.5, flex: { xs: 'none', md: 1 }, minHeight: 0 }}>
            <NetViewLeftPanels
              netId={netId}
              net={net}
              canManage={canManage}
              canEditNet={actions.edit}
              width={columnWidths.left}
              columnStyle={leftColumnStyle}
              scriptOpen={script.open}
              scriptDocked={scriptDocked}
              scriptMinimized={scriptMinimized}
              announcementsOpen={announcements.open}
              announcementsDocked={announcementsDocked}
              announcementsMinimized={announcementsMinimized}
              scheduleAnnouncementsOpen={scheduleAnnouncements.open}
              scheduleAnnouncementsDocked={scheduleAnnouncementsDocked}
              scheduleAnnouncementsMinimized={scheduleAnnouncementsMinimized}
              onCloseScript={script.onClose}
              onCloseAnnouncements={announcements.onClose}
              onCloseScheduleAnnouncements={scheduleAnnouncements.onClose}
              onUndockScript={handleUndockScript}
              onUndockAnnouncements={handleUndockAnnouncements}
              onUndockScheduleAnnouncements={handleUndockScheduleAnnouncements}
              onPopOutScript={handlePopOutScript}
              onPopOutAnnouncements={handlePopOutNotes}
              onPopOutScheduleAnnouncements={handlePopOutScheduleAnnouncements}
              onMinimizeScript={() => setScriptMinimized(true)}
              onRestoreScript={() => setScriptMinimized(false)}
              onMinimizeAnnouncements={() => setAnnouncementsMinimized(true)}
              onRestoreAnnouncements={() => setAnnouncementsMinimized(false)}
              onMinimizeScheduleAnnouncements={() => setScheduleAnnouncementsMinimized(true)}
              onRestoreScheduleAnnouncements={() => setScheduleAnnouncementsMinimized(false)}
              onScriptSaved={(newScript) => setNet((prev: any) => prev ? { ...prev, script: newScript } : prev)}
              onAnnouncementsSaved={(newAnnouncements) => setNet((prev: any) => prev ? { ...prev, announcements: newAnnouncements } : prev)}
            />
            {isMdUp && leftPanelsActive && centerActive && (
              <ResizeHandle direction="row" onDragStart={startColumnDrag('left', 'center', columnWidths.left, columnWidths.center)} />
            )}
            {isMdUp && leftPanelsActive && !centerActive && rightActive && (
              <ResizeHandle direction="row" onDragStart={startColumnDrag('left', 'right', columnWidths.left, columnWidths.right)} />
            )}
            {/* Check-in list - hide Grid if detached or popped to a real window */}
            {!checkInListDetached && !checkInsPopout.isOpen && (
            <Grid
              data-pane-key="center"
              style={centerColumnStyle}
              sx={{ pr: { md: 0.25 }, display: 'flex', flexDirection: 'column', minHeight: { xs: 'auto', md: 0 }, height: { xs: 'auto', md: '100%' }, mb: { xs: 2, md: 0 } }}
              size={{
                xs: 12,
                md: columnWidths.center
              }}>
              <FloatingWindow
                title="Check-in List"
                isDetached={false}
                onAttach={handleAttachCheckInList}
                onPopOut={handlePopOutCheckIns}
                defaultWidth={900}
                defaultHeight={600}
                minWidth={400}
                minHeight={300}
                storageKey="checkInList"
              >
              {/* Only the list for this width is drawn: the other was hidden by CSS
                  and still redrawn, doubling the work on a big net. */}
              {/* ========== CHECK-IN LIST TABLE 1: Desktop Inline (attached) ========== */}
              {isMdUp && <CheckInTable
                net={net}
                stationRows={stationRows}
                listOrder={listOrder}
                netRoles={stationRoles}
                ncsRoles={ncsRoles}
                user={user}
                onlineUserIds={onlineUserIds}
                activeSpeakerId={activeSpeakerId}
                showRelayedBy={showRelayedBy}
                canManage={canManage}
                canManageCheckIns={canManageCheckIns}
                inlineEditingId={inlineEditingId}
                inlineEditValues={inlineEditValues}
                inlineEditFocusField={inlineEditFocusField}
                inlineEditRowRef={inlineEditRowRef}
                getNcsColor={getNcsColor}
                getNcsColorForFrequency={getNcsColorForFrequency}
                getEnabledCustomFields={getEnabledCustomFields}
                fieldDefinitions={fieldDefinitions as any[]}
                isFieldRequired={isFieldRequired}
                formatFrequencyDisplay={formatFrequencyDisplay}
                getStatusIcon={getStatusIcon}
                getStatusTooltip={getStatusTooltip}
                getStatusLabel={getStatusLabel}
                getNcsIcon={getNcsIcon}
                handleDetachCheckInList={handleDetachCheckInList}
                handlePopOutCheckInList={handlePopOutCheckIns}
                handleStartInlineEdit={handleStartInlineEdit}
                handleInlineFieldChange={handleInlineFieldChange}
                handleInlineKeyDown={handleInlineKeyDown}
                handleInlineBlur={handleInlineBlur}
                handleStatusChange={handleStatusChange}
                handleToggleHand={handleToggleHand}
                handleSetActiveSpeaker={handleSetActiveSpeaker}
                handleDeleteCheckIn={handleDeleteCheckIn}
                handleMarkChannel={handleMarkChannel}
                setProfileUserId={setProfileUserId}
                onShowGuestProfile={setProfileCallsign}
                canReportCanHear={canReportCanHear}
                canHearReporterCheckInIds={canHearReporterCheckInIds}
                onOpenCanHearDialog={setCanHearDialogCheckInId}
                onEditOwnCheckIn={setEditOwnCheckInId}
                sites={siteCoverage.sites}
                onInlineValuesChange={setInlineEditValues}
                onOpenIdentityVerify={setIdentityVerifyCheckIn}
                unconfirmedCheckInIds={unconfirmedCheckInIds}
                onFixCheckOuts={openCheckOutTimes}
                highlightedCheckInIds={sneakInHighlightIds}
              />}

            {/* ========== CHECK-IN LIST TABLE 2: Mobile View (xs only) ========== */}
            {!isMdUp && <CheckInMobileList
              sites={siteCoverage.sites}
              net={net}
              stationRows={stationRows}
              listOrder={listOrder}
              netRoles={stationRoles}
              ncsRoles={ncsRoles}
              user={user}
              onlineUserIds={onlineUserIds}
              activeSpeakerId={activeSpeakerId}
              showRelayedBy={showRelayedBy}
              canManage={canManage}
              canManageCheckIns={canManageCheckIns}
              getNcsColor={getNcsColor}
              getEnabledCustomFields={getEnabledCustomFields}
              fieldDefinitions={fieldDefinitions as any[]}
              isFieldRequired={isFieldRequired}
              getStatusIcon={getStatusIcon}
              getStatusLabel={getStatusLabel}
              getNcsIcon={getNcsIcon}
              onStatusChange={handleStatusChange}
              onRefreshRoles={refreshRoles}
              onRefreshCheckIns={refreshCheckIns}
              onDeleteCheckIn={handleDeleteCheckIn}
              onToggleHand={handleToggleHand}
              onSetActiveSpeaker={handleSetActiveSpeaker}
              onMarkChannel={handleMarkChannel}
              formatFrequencyDisplay={formatFrequencyDisplay}
              onShowProfile={setProfileUserId}
              onShowGuestProfile={setProfileCallsign}
              canReportCanHear={canReportCanHear}
              canHearReporterCheckInIds={canHearReporterCheckInIds}
              onOpenCanHearDialog={setCanHearDialogCheckInId}
              onOpenIdentityVerify={setIdentityVerifyCheckIn}
              unconfirmedCheckInIds={unconfirmedCheckInIds}
              onFixCheckOuts={openCheckOutTimes}
              highlightedCheckInIds={sneakInHighlightIds}
            />}

            {/* Bulk check-in burst notice - see BulkCheckIn.tsx / useNetWebSocket.ts
                'bulk_check_in_status'. Not breakpoint-gated: relevant on mobile too. */}
            {bulkCheckInActive && (
              <Box sx={{ p: 0.5, backgroundColor: 'action.hover', border: 1, borderColor: 'divider', borderTop: 0, flexShrink: 0 }}>
                <Typography variant="caption" align="center" sx={{ display: 'block', color: 'info.main', fontWeight: 600 }}>
                  ⚡ Bulk check-in in progress — new check-ins may arrive in bursts.
                </Typography>
              </Box>
            )}

            {/* Legend - desktop only */}
            <Box sx={{ p: 0.5, backgroundColor: 'action.hover', border: 1, borderColor: 'divider', borderTop: 0, borderBottom: 0, flexShrink: 0, display: { xs: 'none', md: 'block' } }}>
              <CheckInLegend showActiveFrequency={!!(net.frequencies && net.frequencies.length > 1 && net.active_frequency_id)} showEditHint={isLogOpen(net) && canManageCheckIns} />
            </Box>
            
            {/* Poll Results and Topic Responses Summary - shown for closed/archived nets */}
            {(net.status === 'closed' || net.status === 'archived') && (net.poll_enabled || net.topic_of_week_enabled) && (
              <Box sx={{ border: 1, borderColor: 'divider', borderTop: 0, p: 2, backgroundColor: 'background.paper' }}>
                <Grid container spacing={2}>
                  {/* Poll Results */}
                  {net.poll_enabled && pollResults.question && pollResults.results.length > 0 && (
                    <Grid
                      size={{
                        xs: 12,
                        md: net.topic_of_week_enabled ? 6 : 12
                      }}>
                      <Typography variant="subtitle2" gutterBottom>📊 Poll Results: {pollResults.question}</Typography>
                      <Box sx={{ mt: 1 }}>
                        {pollResults.results.map((result, idx) => {
                          const totalVotes = pollResults.results.reduce((sum, r) => sum + r.count, 0);
                          const percentage = totalVotes > 0 ? (result.count / totalVotes) * 100 : 0;
                          return (
                            <Box key={idx} sx={{ mb: 1 }}>
                              <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 0.5 }}>
                                <Typography variant="body2">{result.response}</Typography>
                                <Typography variant="body2" sx={{
                                  color: "text.secondary"
                                }}>{result.count} ({percentage.toFixed(0)}%)</Typography>
                              </Box>
                              <Box sx={{ width: '100%', backgroundColor: 'action.hover', borderRadius: 1, height: 8 }}>
                                <Box sx={{ width: `${percentage}%`, backgroundColor: 'primary.main', borderRadius: 1, height: '100%' }} />
                              </Box>
                            </Box>
                          );
                        })}
                      </Box>
                    </Grid>
                  )}
                  
                  {/* Topic Responses */}
                  {net.topic_of_week_enabled && topicResponses.prompt && topicResponses.responses.length > 0 && (
                    <Grid
                      size={{
                        xs: 12,
                        md: net.poll_enabled ? 6 : 12
                      }}>
                      <Typography variant="subtitle2" gutterBottom>💬 Topic of the Week: {topicResponses.prompt}</Typography>
                      <List dense sx={{ maxHeight: 200, overflow: 'auto' }}>
                        {topicResponses.responses.map((resp, idx) => (
                          <ListItem key={idx} sx={{ py: 0.5 }}>
                            <ListItemText
                              primary={
                                <Typography variant="body2">
                                  <strong>{resp.callsign}</strong>
                                  {resp.name && ` (${resp.name})`}: {resp.response}
                                </Typography>
                              }
                            />
                          </ListItem>
                        ))}
                      </List>
                    </Grid>
                  )}
                </Grid>
              </Box>
            )}

            {/* New check-in form - desktop only */}
            {isLogOpen(net) && canManageCheckIns && (
              <Paper sx={{ border: 1, borderColor: 'divider', borderTop: 0, borderRadius: '0 0 4px 4px', p: 1, flexShrink: 0, display: { xs: 'none', md: 'block' } }}>
                <Table size="small" sx={{ display: 'block' }}>
                  <TableBody sx={{ display: 'block' }}>
                  {/* Tight cell padding: MUI's default 16px per side spent most of
                      the row on gaps, leaving the inputs too narrow to read.
                      The boxes keep a width that can be read and wrap onto a second
                      line when the column is narrow. The row number, status and
                      buttons keep their own size. */}
                  <TableRow sx={{
                    display: 'flex', flexWrap: 'wrap', alignItems: 'center',
                    '& .MuiTableCell-root': { border: 0, py: 0.25, px: 0.5, flex: '1 1 92px' },
                    '& .MuiTableCell-root:first-of-type, & .MuiTableCell-root:nth-last-of-type(-n+2)': { flex: '0 0 auto' },
                    '& .MuiTableCell-root:last-of-type': { ml: 'auto' },
                  }}>
                    <TableCell>{checkIns.length + 1}</TableCell>
                    {/* Time from a paper log, while the log is being finished after the net */}
                    {isLogHeld(net) && (
                      <TableCell sx={{ minWidth: 110 }}>
                        <HeldLogTimeField
                          value={checkInForm.held_time || ''}
                          onChange={(held_time) => setCheckInForm({ ...checkInForm, held_time })}
                          preferUtc={user?.prefer_utc || false}
                          onEnter={handleCheckIn}
                          textFieldProps={{ fullWidth: true, slotProps: { htmlInput: { style: { fontSize: '0.875rem' } } } }}
                        />
                      </TableCell>
                    )}
                    {/* Callsign keeps room for a full portable call even when the row is crowded */}
                    <TableCell sx={{ minWidth: 110 }}>
                      <TextField
                        size="small"
                        value={checkInForm.callsign}
                        onChange={(e) => setCheckInForm({ ...checkInForm, callsign: e.target.value.toUpperCase() })}
                        onBlur={(e) => handleCallsignLookup(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault();
                            handleCheckIn();
                          }
                        }}
                        placeholder="Callsign"
                        fullWidth
                        required
                        slotProps={{
                          htmlInput: { style: { textTransform: 'uppercase', fontSize: '0.875rem' } }
                        }}
                      />
                    </TableCell>
                    {net?.field_config?.name?.enabled && (
                      <TableCell>
                        <TextField
                          size="small"
                          value={checkInForm.name}
                          onChange={(e) => setCheckInForm({ ...checkInForm, name: e.target.value })}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') {
                              e.preventDefault();
                              handleCheckIn();
                            }
                          }}
                          placeholder={labelOf('name')}
                          autoComplete="off"
                          fullWidth
                          required={net.field_config.name.required}
                          slotProps={{
                            htmlInput: { style: { fontSize: '0.875rem' } }
                          }}
                        />
                      </TableCell>
                    )}
                    {/* Whom it is for, on a section's net */}
                    {net?.section_net && (
                      <TableCell sx={{ minWidth: 170 }}>
                        <SectionNetField
                          netId={net.id}
                          form={checkInForm}
                          setForm={setCheckInForm}
                          textFieldProps={{ size: 'small', placeholder: 'Checking in for', slotProps: { htmlInput: { style: { fontSize: '0.875rem' } } }, fullWidth: true }}
                        />
                      </TableCell>
                    )}
                    {/* Site, ahead of Location, on a net with sites. No Enter-to-submit:
                        Enter picks the highlighted site (same as the poll box below). */}
                    {netHasSites(siteCoverage.sites) && (
                      <TableCell sx={{ minWidth: 150 }}>
                        <SiteField
                          sites={siteCoverage.sites}
                          form={checkInForm}
                          setForm={setCheckInForm}
                          savedTown={lookupFilledRef.current.location}
                          compact
                          textFieldProps={{ size: 'small', placeholder: 'Site', slotProps: { htmlInput: { style: { fontSize: '0.875rem' } } }, fullWidth: true }}
                        />
                      </TableCell>
                    )}
                    {net?.field_config?.location?.enabled && (
                      <TableCell>
                        <TextField
                          size="small"
                          value={checkInForm.location}
                          onChange={(e) => setCheckInForm({ ...checkInForm, location: e.target.value })}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') {
                              e.preventDefault();
                              handleCheckIn();
                            }
                          }}
                          placeholder={labelOf('location')}
                          fullWidth
                          required={net.field_config.location.required}
                          slotProps={{
                            htmlInput: { style: { fontSize: '0.875rem' } }
                          }}
                        />
                      </TableCell>
                    )}
                    {/* Spotter # through Notes, as the net has them on (utils/checkInFields.ts) */}
                    {shownDetailFields(net?.field_config).map((field) => (
                      <TableCell key={field}>
                        <TextField
                          size="small"
                          value={checkInForm[field]}
                          onChange={(e) => setCheckInForm({ ...checkInForm, [field]: e.target.value })}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') {
                              e.preventDefault();
                              handleCheckIn();
                            }
                          }}
                          placeholder={labelOf(field)}
                          fullWidth
                          required={isFieldRequired(field)}
                          slotProps={{
                            htmlInput: { style: { fontSize: '0.875rem' } }
                          }}
                        />
                      </TableCell>
                    ))}
                    {/* Custom field inputs */}
                    {getEnabledCustomFields().map((field) => (
                      <TableCell key={field.name}>
                        {field.field_type === 'select' && field.options ? (
                          <FormControl size="small" fullWidth>
                            <Select
                              value={checkInForm.custom_fields[field.name] || ''}
                              onChange={(e) => setCheckInForm({ 
                                ...checkInForm, 
                                custom_fields: { 
                                  ...checkInForm.custom_fields, 
                                  [field.name]: e.target.value as string 
                                } 
                              })}
                              displayEmpty
                            >
                              <MenuItem value="">
                                <em>{field.placeholder || field.label}</em>
                              </MenuItem>
                              {field.options.map((option) => (
                                <MenuItem key={option} value={option}>{option}</MenuItem>
                              ))}
                            </Select>
                          </FormControl>
                        ) : field.field_type === 'checkbox' ? (
                          // Labeled like the text boxes' placeholders, or the
                          // box reads as nothing in particular and gets missed.
                          <FormControlLabel
                            sx={{ m: 0, whiteSpace: 'nowrap' }}
                            slotProps={{ typography: { variant: 'body2', color: 'text.secondary' } }}
                            control={
                              <Checkbox
                                size="small"
                                checked={checkInForm.custom_fields[field.name] === 'true'}
                                onChange={(e) => setCheckInForm({
                                  ...checkInForm,
                                  custom_fields: {
                                    ...checkInForm.custom_fields,
                                    [field.name]: e.target.checked ? 'true' : 'false'
                                  }
                                })}
                              />
                            }
                            label={field.label}
                          />
                        ) : (
                          <TextField
                            size="small"
                            value={checkInForm.custom_fields[field.name] || ''}
                            onChange={(e) => setCheckInForm({
                              ...checkInForm,
                              custom_fields: {
                                ...checkInForm.custom_fields,
                                [field.name]: e.target.value
                              }
                            })}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter') {
                                e.preventDefault();
                                handleCheckIn();
                              }
                            }}
                            placeholder={field.placeholder || field.label}
                            fullWidth
                            required={isFieldRequired(field.name)}
                            type={field.field_type === 'number' ? 'number' : 'text'}
                            multiline={field.field_type === 'textarea'}
                            rows={field.field_type === 'textarea' ? 2 : 1}
                            slotProps={{
                              htmlInput: { style: { fontSize: '0.875rem' } }
                            }}
                          />
                        )}
                      </TableCell>
                    ))}
                    {/* Topic of the Week input -- title shows the live question text,
                        since "Topic response" alone gave whoever is logging check-ins
                        no way to know what's actually being asked (see the Chat.tsx
                        banner for the same fix in the chat panel). */}
                    {net?.topic_of_week_enabled && (
                      <TableCell title={net.topic_of_week_prompt ? `Topic of the Week: ${net.topic_of_week_prompt}` : undefined}>
                        <TextField
                          size="small"
                          value={checkInForm.topic_response}
                          onChange={(e) => setCheckInForm({ ...checkInForm, topic_response: e.target.value })}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') {
                              e.preventDefault();
                              handleCheckIn();
                            }
                          }}
                          placeholder={net.topic_of_week_prompt || 'Topic response'}
                          fullWidth
                          multiline
                          maxRows={2}
                          slotProps={{
                            htmlInput: { style: { fontSize: '0.875rem' } }
                          }}
                        />
                      </TableCell>
                    )}
                    {/* Poll response input with autocomplete */}
                    {/* NOTE: No onKeyDown Enter handler here - selecting from dropdown would submit prematurely */}
                    {/* User should press Enter in another field or click Add button */}
                    {net?.poll_enabled && (
                      <TableCell title={net.poll_question ? `Poll: ${net.poll_question}` : undefined}>
                        <Autocomplete
                          freeSolo
                          size="small"
                          options={pollResponses}
                          value={checkInForm.poll_response}
                          onChange={(_, newValue) => setCheckInForm({ ...checkInForm, poll_response: newValue || '' })}
                          onInputChange={(_, newInputValue) => setCheckInForm({ ...checkInForm, poll_response: newInputValue })}
                          renderInput={(params) => (
                            <TextField
                              {...params}
                              placeholder={net.poll_question || 'Poll answer'}
                              slotProps={{
                                ...params.slotProps,
                                htmlInput: { ...params.slotProps.htmlInput, style: { fontSize: '0.875rem' } }
                              }}
                            />
                          )}
                          sx={{ minWidth: 120 }}
                        />
                      </TableCell>
                    )}
                    {showRelayedBy && (
                      <TableCell>
                        <TextField
                          size="small"
                          value={checkInForm.relayed_by}
                          onChange={(e) => setCheckInForm({ ...checkInForm, relayed_by: e.target.value.toUpperCase() })}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') {
                              e.preventDefault();
                              handleCheckIn();
                            }
                          }}
                          placeholder={labelOf('relayed_by')}
                          fullWidth
                          slotProps={{
                            htmlInput: { style: { textTransform: 'uppercase', fontSize: '0.75rem' } }
                          }}
                        />
                      </TableCell>
                    )}
                    <TableCell>
                      <Select
                        size="small"
                        value={checkInForm.status}
                        onChange={(e) => setCheckInForm({ ...checkInForm, status: e.target.value })}
                        sx={{ fontSize: '0.75rem', minWidth: 90 }}
                        MenuProps={STATUS_SELECT_MENU_PROPS}
                      >
                        <MenuItem value="checked_in">✅ In</MenuItem>
                        <MenuItem value="listening">👂 Listening</MenuItem>
                        <MenuItem value="mobile">🚗 Mobile</MenuItem>
                        <MenuItem value="in_person">🧍 In person</MenuItem>
                        <MenuItem value="relay">📡 Relay</MenuItem>
                        <MenuItem value="has_traffic">🚨 Traffic</MenuItem>
                        <MenuItem value="announcements">📢 Announce</MenuItem>
                        <MenuItem value="away">⏸️ Away</MenuItem>
                      </Select>
                    </TableCell>
                    <TableCell>
                      <Box sx={{ display: 'flex', gap: 0.5 }}>
                        {net?.frequencies && net.frequencies.length > 1 && (
                          <Button
                            size="small"
                            variant="outlined"
                            onClick={() => frequencyDialog.onOpen()}
                            title="Set available frequencies"
                          >
                            📡
                          </Button>
                        )}
                        <Button
                          size="small"
                          variant="contained"
                          onClick={handleCheckIn}
                          disabled={!checkInForm.callsign}
                        >
                          Add
                        </Button>
                      </Box>
                    </TableCell>
                  </TableRow>
                  </TableBody>
                </Table>
              </Paper>
            )}
            
            {/* Mobile check-in form - full version. Collapsed by default so
                NCS/Loggers attending another operator's net don't have a tall
                form pushing the check-in list off-screen. Header is always
                tappable to expand/collapse. */}
            {isLogOpen(net) && canManageCheckIns && (
              <Paper sx={{ p: 1.5, mt: 1, display: { xs: 'block', md: 'none' } }}>
                <Box
                  onClick={() => setMobileCheckInExpanded((v) => !v)}
                  sx={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    cursor: 'pointer',
                    mb: mobileCheckInExpanded ? 1.5 : 0,
                    userSelect: 'none',
                  }}
                >
                  <Typography variant="subtitle2">New Check-in</Typography>
                  <IconButton size="small" aria-label={mobileCheckInExpanded ? 'Collapse' : 'Expand'}>
                    {mobileCheckInExpanded ? <ExpandLessIcon fontSize="small" /> : <ExpandMoreIcon fontSize="small" />}
                  </IconButton>
                </Box>
                <Collapse in={mobileCheckInExpanded} unmountOnExit>
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.5 }}>
                  {/* Time from a paper log, while the log is being finished after the net */}
                  {isLogHeld(net) && (
                    <HeldLogTimeField
                      value={checkInForm.held_time || ''}
                      onChange={(held_time) => setCheckInForm({ ...checkInForm, held_time })}
                      preferUtc={user?.prefer_utc || false}
                      textFieldProps={{ fullWidth: true, helperText: "Leave blank if it wasn't recorded" }}
                    />
                  )}

                  {/* Callsign - always required */}
                  <TextField
                    size="small"
                    label="Callsign"
                    value={checkInForm.callsign}
                    onChange={(e) => setCheckInForm({ ...checkInForm, callsign: e.target.value.toUpperCase() })}
                    onBlur={(e) => handleCallsignLookup(e.target.value)}
                    placeholder="Callsign"
                    fullWidth
                    required
                    slotProps={{
                      htmlInput: { style: { textTransform: 'uppercase' } }
                    }}
                  />
                  
                  {/* Built-in fields based on net config */}
                  {net?.field_config?.name?.enabled && (
                    <TextField
                      size="small"
                      label={labelOf('name')}
                      value={checkInForm.name}
                      onChange={(e) => setCheckInForm({ ...checkInForm, name: e.target.value })}
                      autoComplete="off"
                      fullWidth
                      required={net.field_config.name.required}
                    />
                  )}
                  
                  {/* Whom it is for, on a section's net */}
                  {net?.section_net && (
                    <SectionNetField
                      netId={net.id}
                      form={checkInForm}
                      setForm={setCheckInForm}
                      textFieldProps={{ size: 'small', label: 'Checking in for', fullWidth: true }}
                    />
                  )}

                  {/* Site, ahead of Location, on a net with sites */}
                  {netHasSites(siteCoverage.sites) && (
                    <SiteField
                      sites={siteCoverage.sites}
                      form={checkInForm}
                      setForm={setCheckInForm}
                      savedTown={lookupFilledRef.current.location}
                      textFieldProps={{ size: 'small', label: 'Site', fullWidth: true }}
                    />
                  )}

                  {net?.field_config?.location?.enabled && (
                    <TextField
                      size="small"
                      label={labelOf('location')}
                      value={checkInForm.location}
                      onChange={(e) => setCheckInForm({ ...checkInForm, location: e.target.value })}
                      fullWidth
                      required={net.field_config.location.required}
                    />
                  )}
                  
                  {/* Spotter # through Notes, as the net has them on (utils/checkInFields.ts) */}
                  {shownDetailFields(net?.field_config).map((field) => (
                    <TextField
                      key={field}
                      size="small"
                      label={labelOf(field)}
                      value={checkInForm[field]}
                      onChange={(e) => setCheckInForm({ ...checkInForm, [field]: e.target.value })}
                      fullWidth
                      multiline={MULTILINE_FIELDS.has(field)}
                      rows={MULTILINE_FIELDS.has(field) ? 2 : undefined}
                      required={isFieldRequired(field)}
                    />
                  ))}

                  {/* Custom fields */}
                  {getEnabledCustomFields().map((field) => (
                    <CustomFieldInput
                      key={field.name}
                      field={field}
                      value={checkInForm.custom_fields[field.name]}
                      required={isFieldRequired(field.name)}
                      onChange={(value) => setCheckInForm({
                        ...checkInForm,
                        custom_fields: { ...checkInForm.custom_fields, [field.name]: value },
                      })}
                    />
                  ))}
                  
                  {/* Relayed By field: shown when the net uses it (isRelayedByShown) */}
                  {showRelayedBy && (
                    <TextField
                      size="small"
                      label={labelOf('relayed_by')}
                      value={checkInForm.relayed_by}
                      onChange={(e) => setCheckInForm({ ...checkInForm, relayed_by: e.target.value.toUpperCase() })}
                      placeholder="Relay callsign"
                      fullWidth
                      helperText="Callsign of station who relayed this check-in"
                      slotProps={{
                        htmlInput: { style: { textTransform: 'uppercase' } }
                      }}
                    />
                  )}
                  
                  {/* Frequency selector if multiple frequencies */}
                  {net?.frequencies && net.frequencies.length > 1 && (
                    <Button
                      size="small"
                      variant="outlined"
                      onClick={() => frequencyDialog.onOpen()}
                      startIcon={<span>📡</span>}
                      fullWidth
                    >
                      Set Available Frequencies
                    </Button>
                  )}
                  
                  {/* Single frequency display */}
                  {net?.frequencies && net.frequencies.length === 1 && (
                    <Box sx={{
                      p: 1.5,
                      bgcolor: 'action.hover',
                      borderRadius: 1,
                      textAlign: 'center',
                      fontSize: '0.9rem',
                      color: 'text.secondary'
                    }}>
                      📡 Frequency: {net.frequencies[0].frequency || net.frequencies[0].network || 'Unknown'}
                    </Box>
                  )}
                  
                  {/* Status selector */}
                  <FormControl size="small" fullWidth>
                    <InputLabel>Status</InputLabel>
                    <Select
                      value={checkInForm.status}
                      label="Status"
                      onChange={(e) => setCheckInForm({ ...checkInForm, status: e.target.value })}
                      MenuProps={STATUS_SELECT_MENU_PROPS}
                    >
                      <MenuItem value="checked_in">✅ Checked In</MenuItem>
                      <MenuItem value="listening">👂 Just Listening</MenuItem>
                      <MenuItem value="mobile">🚗 Mobile</MenuItem>
                      <MenuItem value="in_person">🧍 In person</MenuItem>
                      <MenuItem value="relay">📡 Relay</MenuItem>
                      <MenuItem value="has_traffic">🚨 Has Traffic</MenuItem>
                      <MenuItem value="announcements">📢 Announcements</MenuItem>
                      <MenuItem value="away">⏸️ Away</MenuItem>
                    </Select>
                  </FormControl>
                  
                  {/* Add button */}
                  <Button
                    variant="contained"
                    onClick={handleCheckIn}
                    disabled={!checkInForm.callsign}
                    size="large"
                    fullWidth
                  >
                    Add Check-in
                  </Button>
                </Box>
                </Collapse>
              </Paper>
            )}
              </FloatingWindow>
            </Grid>
            )}
            {isMdUp && centerActive && rightActive && (
              <ResizeHandle direction="row" onDragStart={startColumnDrag('center', 'right', columnWidths.center, columnWidths.right)} />
            )}

            <NetViewSidePanels
              netId={netId}
              net={net}
              canManageCheckIns={canManageCheckIns}
              searchQuery={searchQuery}
              onlineUserIds={onlineUserIds}
              width={columnWidths.right}
              columnStyle={rightColumnStyle}
              chatDetached={chatDetached}
              activityLogDetached={activityLogDetached}
              chatWindowOpen={chatPopout.isOpen}
              activityLogWindowOpen={activityLogPopout.isOpen}
              chatMinimized={chatMinimized}
              activityLogMinimized={effectiveActivityLogMinimized}
              setProfileUserId={setProfileUserId}
              setChatMinimized={setChatMinimized}
              setActivityLogMinimized={setEffectiveActivityLogMinimized}
              setActivityLogDetached={setActivityLogDetached}
              handleAttachChat={handleAttachChat}
              handleDetachChat={handleDetachChat}
              handleAttachActivityLog={handleAttachActivityLog}
              handlePopOutChat={handlePopOutChat}
              handlePopOutActivityLog={handlePopOutActivityLog}
              handleFloatToWindowChat={handleFloatToWindowChat}
              handleFloatToWindowActivityLog={handleFloatToWindowActivityLog}
              mapOpen={map.open}
              mapDocked={mapDocked}
              filteredCheckIns={filteredCheckIns}
              ncsUserIds={ncsUserIds}
              loggerUserIds={loggerUserIds}
              relayUserIds={relayUserIds}
              onCloseMap={map.onClose}
              onUndockMap={handleUndockMap}
              handlePopOutMap={handlePopOutMap}
              mapMinimized={mapMinimized}
              onMinimizeMap={() => setMapMinimized(true)}
              onRestoreMap={() => setMapMinimized(false)}
              canHearReports={canHearReports}
              siteCoverage={siteCoverage.summary}
              coverageOpen={coverage.open}
              coverageDocked={coverageDocked}
              coverageMinimized={coverageMinimized}
              onCloseCoverage={coverage.onClose}
              onUndockCoverage={handleDetachCoverage}
              onAttachCoverage={handleAttachCoverage}
              handlePopOutCoverage={handlePopOutCoverage}
              handleFloatToWindowCoverage={handleFloatToWindowCoverage}
              onMinimizeCoverage={() => setCoverageMinimized(true)}
              onRestoreCoverage={() => setCoverageMinimized(false)}
              coverageOverlayOn={coverageOverlayOn}
              onToggleCoverageOverlay={handleToggleCoverageOverlay}
              canReportCanHear={canReportCanHear}
              onToast={setToastMessage}
              highlightedCallsign={highlightedCallsign}
              setHighlightedCallsign={setHighlightedCallsign}
              onShowCoverageOnMap={handleShowCoverageOnMap}
              currentUserId={user?.id}
              showTraffic={showTraffic}
              trafficOpen={canOpenTraffic && traffic.open}
              trafficDocked={trafficDocked}
              trafficMinimized={trafficMinimized}
              onCloseTraffic={traffic.onClose}
              onComposeTraffic={() => setFileTrafficOpen(true)}
              onUndockTraffic={handleDetachTraffic}
              onAttachTraffic={handleAttachTraffic}
              handlePopOutTraffic={handlePopOutTraffic}
              handleFloatToWindowTraffic={handleFloatToWindowTraffic}
              onMinimizeTraffic={() => setTrafficMinimized(true)}
              onRestoreTraffic={() => setTrafficMinimized(false)}
            />
          </Grid>
        )}

        {/* Floating Check-in List when detached - renders same content as docked version */}
        {checkInListDetached && (net.status === 'active' || net.status === 'lobby' || net.status === 'closed' || net.status === 'archived') && (
          <FloatingWindow
            title="Check-in List"
            isDetached={true}
            onAttach={handleAttachCheckInList}
            onPopOut={handleFloatToWindowCheckIns}
            defaultWidth={1300}
            defaultHeight={600}
            minWidth={600}
            minHeight={400}
            storageKey="checkInList"
          >
            <Box sx={{ height: '100%', display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
              {/* ========== CHECK-IN LIST TABLE 3: Detached Floating Window ========== */}
              {/* This table displays when check-in list is popped out into a floating window */}
              <CheckInTable
                detached
                net={net}
                stationRows={stationRows}
                listOrder={listOrder}
                netRoles={stationRoles}
                ncsRoles={ncsRoles}
                user={user}
                onlineUserIds={onlineUserIds}
                activeSpeakerId={activeSpeakerId}
                showRelayedBy={showRelayedBy}
                canManage={canManage}
                canManageCheckIns={canManageCheckIns}
                inlineEditingId={inlineEditingId}
                inlineEditValues={inlineEditValues}
                inlineEditFocusField={inlineEditFocusField}
                inlineEditRowRef={inlineEditRowRef}
                getNcsColor={getNcsColor}
                getNcsColorForFrequency={getNcsColorForFrequency}
                getEnabledCustomFields={getEnabledCustomFields}
                fieldDefinitions={fieldDefinitions as any[]}
                isFieldRequired={isFieldRequired}
                formatFrequencyDisplay={formatFrequencyDisplay}
                getStatusIcon={getStatusIcon}
                getStatusTooltip={getStatusTooltip}
                getStatusLabel={getStatusLabel}
                getNcsIcon={getNcsIcon}
                handleDetachCheckInList={handleDetachCheckInList}
                handlePopOutCheckInList={handlePopOutCheckIns}
                handleStartInlineEdit={handleStartInlineEdit}
                handleInlineFieldChange={handleInlineFieldChange}
                handleInlineKeyDown={handleInlineKeyDown}
                handleInlineBlur={handleInlineBlur}
                handleStatusChange={handleStatusChange}
                handleToggleHand={handleToggleHand}
                handleSetActiveSpeaker={handleSetActiveSpeaker}
                handleDeleteCheckIn={handleDeleteCheckIn}
                handleMarkChannel={handleMarkChannel}
                setProfileUserId={setProfileUserId}
                onShowGuestProfile={setProfileCallsign}
                canReportCanHear={canReportCanHear}
                canHearReporterCheckInIds={canHearReporterCheckInIds}
                onOpenCanHearDialog={setCanHearDialogCheckInId}
                onEditOwnCheckIn={setEditOwnCheckInId}
                sites={siteCoverage.sites}
                onInlineValuesChange={setInlineEditValues}
                onOpenIdentityVerify={setIdentityVerifyCheckIn}
                unconfirmedCheckInIds={unconfirmedCheckInIds}
                onFixCheckOuts={openCheckOutTimes}
                highlightedCheckInIds={sneakInHighlightIds}
              />

              {/* Bulk check-in burst notice - see BulkCheckIn.tsx / useNetWebSocket.ts
                  'bulk_check_in_status'. Detached-view counterpart of the notice above. */}
              {bulkCheckInActive && (
                <Box sx={{ p: 0.5, backgroundColor: 'action.hover', border: 1, borderColor: 'divider', borderTop: 0, flexShrink: 0 }}>
                  <Typography variant="caption" align="center" sx={{ display: 'block', color: 'info.main', fontWeight: 600 }}>
                    ⚡ Bulk check-in in progress — new check-ins may arrive in bursts.
                  </Typography>
                </Box>
              )}

              {/* Legend */}
              <Box sx={{ p: 0.5, backgroundColor: 'action.hover', border: 1, borderColor: 'divider', borderTop: 0, flexShrink: 0 }}>
                <CheckInLegend showActiveFrequency={!!(net.frequencies && net.frequencies.length > 1 && net.active_frequency_id)} showEditHint={isLogOpen(net) && canManageCheckIns} />
              </Box>
              
              {/* Check-in form */}
              {isLogOpen(net) && canManageCheckIns && (
                <Paper sx={{ border: 1, borderColor: 'divider', borderTop: 0, borderRadius: '0 0 4px 4px', p: 1, flexShrink: 0 }}>
                  <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap', alignItems: 'center' }}>
                    <TextField
                      size="small"
                      value={checkInForm.callsign}
                      onChange={(e) => setCheckInForm({ ...checkInForm, callsign: e.target.value.toUpperCase() })}
                      onBlur={(e) => handleCallsignLookup(e.target.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); handleCheckIn(); } }}
                      placeholder="Callsign *"
                      sx={{ width: 120 }}
                      required
                      slotProps={{
                        htmlInput: { style: { textTransform: 'uppercase' } }
                      }}
                    />
                    {net?.field_config?.name?.enabled && (
                      <TextField size="small" value={checkInForm.name} onChange={(e) => setCheckInForm({ ...checkInForm, name: e.target.value })} placeholder={labelOf('name')} autoComplete="off" sx={{ width: 120 }} />
                    )}
                    {/* Whom it is for, on a section's net */}
                    {net?.section_net && (
                      <Box sx={{ width: 190 }}>
                        <SectionNetField netId={net.id} form={checkInForm} setForm={setCheckInForm} textFieldProps={{ size: 'small', placeholder: 'Checking in for', fullWidth: true }} />
                      </Box>
                    )}
                    {/* Site, ahead of Location, on a net with sites */}
                    {netHasSites(siteCoverage.sites) && (
                      <Box sx={{ width: 150 }}>
                        <SiteField
                          sites={siteCoverage.sites}
                          form={checkInForm}
                          setForm={setCheckInForm}
                          savedTown={lookupFilledRef.current.location}
                          textFieldProps={{ size: 'small', placeholder: 'Site', fullWidth: true }}
                        />
                      </Box>
                    )}
                    {net?.field_config?.location?.enabled && (
                      <TextField size="small" value={checkInForm.location} onChange={(e) => setCheckInForm({ ...checkInForm, location: e.target.value })} placeholder={labelOf('location')} sx={{ width: 150 }} />
                    )}
                    <CompactDetailFields
                      fieldConfig={net?.field_config}
                      customFields={getEnabledCustomFields()}
                      form={checkInForm}
                      setForm={setCheckInForm}
                      labelOf={labelOf}
                    />
                    {net?.topic_of_week_enabled && (
                      <Tooltip title={net.topic_of_week_prompt ? `Topic of the Week: ${net.topic_of_week_prompt}` : ''}>
                        <Autocomplete
                          freeSolo
                          size="small"
                          options={topicResponses.responses.map(r => r.response)}
                          value={checkInForm.topic_response || ''}
                          onChange={(_, newValue) => setCheckInForm({ ...checkInForm, topic_response: newValue || '' })}
                          onInputChange={(_, newInputValue) => setCheckInForm({ ...checkInForm, topic_response: newInputValue })}
                          renderInput={(params) => (
                            <TextField {...params} placeholder={net?.topic_of_week_prompt?.substring(0, 15) + '...' || 'Topic...'} sx={{ width: 120 }} />
                          )}
                          sx={{ width: 120 }}
                        />
                      </Tooltip>
                    )}
                    {net?.poll_enabled && (
                      <Tooltip title={net.poll_question ? `Poll: ${net.poll_question}` : ''}>
                        <Autocomplete
                          freeSolo
                          size="small"
                          options={pollResponses}
                          value={checkInForm.poll_response || ''}
                          onChange={(_, newValue) => setCheckInForm({ ...checkInForm, poll_response: newValue || '' })}
                          onInputChange={(_, newInputValue) => setCheckInForm({ ...checkInForm, poll_response: newInputValue })}
                          renderInput={(params) => (
                            <TextField {...params} placeholder={net?.poll_question?.substring(0, 15) + '...' || 'Poll...'} sx={{ width: 120 }} />
                          )}
                          sx={{ width: 120 }}
                        />
                      </Tooltip>
                    )}
                    {showRelayedBy && (
                      <TextField
                        size="small"
                        value={checkInForm.relayed_by}
                        onChange={(e) => setCheckInForm({ ...checkInForm, relayed_by: e.target.value.toUpperCase() })}
                        placeholder={labelOf('relayed_by')}
                        sx={{ width: 100 }}
                        slotProps={{
                          htmlInput: { style: { textTransform: 'uppercase' } }
                        }}
                      />
                    )}
                    <Button variant="contained" onClick={handleCheckIn} disabled={!checkInForm.callsign} size="small">
                      Add
                    </Button>
                  </Box>
                </Paper>
              )}
            </Box>
          </FloatingWindow>
        )}

      </Paper>

      {/* Email log again: opened from the Reports menu on a closed net */}
      {net && (
        <ResendLogDialog
          open={resendLogOpen}
          netId={net.id}
          hasDistributionList={!!net.has_distribution_list}
          onClose={() => setResendLogOpen(false)}
          onDone={setToastMessage}
        />
      )}

      {/* Check-out times for long stays, once the net has closed */}
      {net && (
        <LongStaysDialog
          open={checkOutTimesOpen}
          netId={net.id}
          preferUtc={preferUtc}
          onClose={() => setCheckOutTimesOpen(false)}
          onSaved={(people, message) => {
            setUnconfirmedPeople(people);
            setToastMessage(message);
            fetchNet();
            fetchCheckIns();
          }}
        />
      )}

      {/* Close Net Confirmation Dialog */}
      <NetControlDialogs
        closeNetDialog={closeNetDialog}
        onCloseNet={handleCloseNet}
        pendingOffNetCount={pendingOffNetCount}
        onReviewOffNet={handleReviewOffNet}
        onAcceptOffNetAndClose={handleAcceptOffNetAndClose}
        isDemo={isDemoNet(net)}
        onCloseDemoNet={handleCloseDemoNet}
        closingAction={closingAction}
        ncsNeeded={ncsNeeded}
        ncsCheckInId={ncsCheckInId}
        onNcsCheckInIdChange={setNcsCheckInId}
        checkIns={checkIns}
        longStays={closeLongStays}
        preferUtc={preferUtc}
        topicPollDialog={topicPollDialog}
        topicEnabled={!!net?.topic_of_week_enabled}
        pollEnabled={!!net?.poll_enabled}
        tempTopicPrompt={tempTopicPrompt}
        setTempTopicPrompt={setTempTopicPrompt}
        tempPollQuestion={tempPollQuestion}
        setTempPollQuestion={setTempPollQuestion}
        onSaveAndStart={handleTopicPollSave}
        topicPollAction={topicPollAction}
        frequencyDialog={frequencyDialog}
        frequencies={net?.frequencies}
        availableFrequencyIds={checkInForm.available_frequency_ids}
        onAvailableFrequencyIdsChange={(ids) => setCheckInForm({ ...checkInForm, available_frequency_ids: ids })}
        formatFrequency={formatFrequencyDisplay}
      />

      {/* Start net clicked before the scheduled start time */}
      <EarlyStartDialog
        open={earlyStartDialog.open}
        scheduledStartTime={net?.scheduled_start_time}
        preferUtc={user?.prefer_utc ?? false}
        onClose={earlyStartDialog.onClose}
        onOpenLobby={() => { earlyStartDialog.onClose(); handleOpenLobbyClick(); }}
        onStartNow={() => { earlyStartDialog.onClose(); proceedStartNet(); }}
      />

      {/* File Traffic Dialog - net-scoped traffic composer */}
      <FileTrafficDialog
        netId={Number(netId)}
        net={net}
        open={fileTrafficOpen}
        onClose={() => setFileTrafficOpen(false)}
      />

      {/* Role Management Dialog */}
      <RoleAssignmentDialog
        dialog={roleDialog}
        allUsers={allUsers}
        netRoles={netRoles}
        onlineUserIds={onlineUserIds}
        selectedUserId={selectedUserId}
        setSelectedUserId={setSelectedUserId}
        selectedRole={selectedRole}
        setSelectedRole={setSelectedRole}
        onAssignRole={handleAssignRole}
        onRemoveRole={handleRemoveRole}
        onShowProfile={setProfileUserId}
      />

      {/* Check-In Dialog for Regular Users */}
      <CheckInFormDialog
        customFields={getEnabledCustomFields()}
        coverageSites={siteCoverage.sites}
        savedTown={lookupFilledRef.current.location || selfCheckInLocation}
        sectionNetId={net?.section_net ? net.id : undefined}
        dialog={checkInDialog}
        participantsOnly={!!net?.participants_only}
        fieldDefinitions={fieldDefinitions as any[]}
        netName={net?.name}
        fieldConfig={net?.field_config}
        frequencies={net?.frequencies}
        checkInForm={checkInForm}
        setCheckInForm={setCheckInForm}
        onCallsignLookup={handleCallsignLookup}
        onCheckIn={handleCheckIn}
        formatFrequency={formatFrequencyDisplay}
        showNcsChoice={!!net?.current_user_ncs_eligible}
        showLoggerChoice={!!net?.current_user_logger_eligible}
        topicOfWeekEnabled={net?.topic_of_week_enabled}
        topicOfWeekPrompt={net?.topic_of_week_prompt}
        pollEnabled={net?.poll_enabled}
        pollQuestion={net?.poll_question}
        pollResponses={pollResponses}
      />

      {/* Check-in Location Map - docked version lives in NetViewSidePanels */}
      {!mapDocked && (
      <CheckInMap
        open={map.open}
        onClose={map.onClose}
        checkIns={filteredCheckIns}
        netName={net?.name || 'Net'}
        ncsUserIds={ncsUserIds}
        loggerUserIds={loggerUserIds}
        relayUserIds={relayUserIds}
        onPopOut={handlePopOutMap}
        onDock={handleDockMap}
        canHearReports={canHearReports}
        frequencyLabels={coverageFrequencyLabels(net?.frequencies)}
        coverageOverlayOn={coverageOverlayOn}
        onToggleCoverageOverlay={handleToggleCoverageOverlay}
        highlightedCallsign={highlightedCallsign}
      />
      )}

      {/* Bulk Check-In Dialog */}
      <BulkCheckIn
        open={bulkCheckIn.open}
        onClose={bulkCheckIn.onClose}
        submitCheckIn={submitCheckIn}
        onCheckInsAdded={fetchCheckIns}
        fieldConfig={net?.field_config}
        ws={ws}
      />

      {/* CSV Import Dialog */}
      <CsvImportDialog
        open={importDialog.open}
        onClose={importDialog.onClose}
        netId={netId}
        netName={net?.name || 'net'}
        sampleFrequencyDisplay={net?.frequencies?.[0] ? formatFrequencyDisplay(net.frequencies[0]) : ''}
        netStatus={net?.status}
        scheduledStartTime={net?.scheduled_start_time}
        startedAt={net?.started_at}
        closedAt={net?.closed_at}
        onToast={setToastMessage}
        onImported={() => Promise.all([fetchCheckIns(), fetchNetStats(), fetchNet()]).then(() => {})}
      />

      {/* Search Dialog */}
      <SearchCheckIns
        open={search.open}
        onClose={search.onClose}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        matchCount={filteredCheckIns.length}
      />

      {/* Net Script Viewer - docked version lives in NetViewLeftPanels */}
      {!scriptDocked && (
      <NetScript
        open={script.open}
        onClose={script.onClose}
        script={net?.script || ''}
        net={net}
        netId={Number(netId)}
        templateId={net?.template_id}
        canEdit={actions.edit && !!net?.template_id}
        onSaved={(newScript) => setNet((prev: any) => prev ? { ...prev, script: newScript } : prev)}
        onDock={isXlUp ? handleDockScript : undefined}
        onPopOut={handlePopOutScript}
      />
      )}

      {/* Per-net notes viewer - docked version lives in NetViewLeftPanels */}
      {!announcementsDocked && (
      <Announcements
        open={announcements.open}
        onClose={announcements.onClose}
        announcements={net?.announcements || ''}
        net={net}
        netId={Number(netId)}
        canEdit={actions.edit}
        onSaved={(newAnnouncements) => setNet((prev: any) => prev ? { ...prev, announcements: newAnnouncements } : prev)}
        onDock={isXlUp ? handleDockAnnouncements : undefined}
        onPopOut={handlePopOutNotes}
      />
      )}

      {/* Schedule announcements viewer - docked version lives in NetViewLeftPanels */}
      {net?.template_id && !scheduleAnnouncementsDocked && (
        <ScheduleAnnouncements
          open={scheduleAnnouncements.open}
          onClose={scheduleAnnouncements.onClose}
          templateId={net.template_id}
          net={net}
          canEdit={canManage}
          onDock={isXlUp ? handleDockScheduleAnnouncements : undefined}
          onPopOut={handlePopOutScheduleAnnouncements}
        />
      )}

      {/* ========== SITES BOARD ========== */}
      {/* Toolbar "Sites" button; floating, beside the check-in table */}
      <SitesBoard
        open={sitesBoard.open}
        onClose={sitesBoard.onClose}
        checkIns={checkIns}
        sites={siteCoverage.sites}
      />

      {/* ========== OFF-NET LOG DIALOG ========== */}
      {/* Toolbar "Off-net" button, and Review from the close dialog */}
      {net && (
        <OffNetLogDialog
          open={offNetLog.open}
          onClose={offNetLog.onClose}
          netId={net.id}
          channelSuggestions={(net.frequencies || []).map(formatFrequencyDisplay)}
          preferUtc={user?.prefer_utc ?? false}
        />
      )}

      {/* Topic History Dialog */}
      {net?.template_id && (
        <TopicHistory
          open={topicHistory.open}
          onClose={topicHistory.onClose}
          templateId={net.template_id}
          templateName={net.name}
          canManage={canManage}
          netId={net.id}
          netTopicEnabled={!!net.topic_of_week_enabled}
          netTopic={net.topic_of_week_prompt}
          canSetNetTopic={actions.edit && !!net.topic_of_week_enabled}
          onNetTopicSaved={fetchNet}
        />
      )}

      {/* ========== DELETE CHECK-IN PROMPT (with Remove and block) ========== */}
      {deletePrompt.dialog}

      {/* ========== NET INFO CARD ========== */}
      <NetInfoDialog
        open={netInfo.open}
        onClose={netInfo.onClose}
        net={net}
        canEdit={actions.edit}
        canBlock={actions.block_station}
        preferUtc={user?.prefer_utc || false}
        onOpenProfile={(userId, callsign) => {
          if (userId) { setProfileCallsign(null); setProfileUserId(userId); }
          else { setProfileUserId(null); setProfileCallsign(callsign); }
        }}
      />

      {/* ========== WHO IS THIS? PROFILE POPUP ========== */}
      <UserProfileDialog
        userId={profileUserId}
        callsign={profileCallsign}
        netId={netId ? Number(netId) : undefined}
        onClose={() => { setProfileUserId(null); setProfileCallsign(null); }}
      />

      {/* ========== AUTHENTICATED NET: IDENTITY VERIFICATION DIALOG ========== */}
      <IdentityVerifyDialog
        checkIn={identityVerifyCheckIn}
        onClose={() => setIdentityVerifyCheckIn(null)}
        onVerified={(updated) => setCheckIns((prev: any[]) => prev.map(ci => (ci.id === updated.id ? updated : ci)))}
      />

      {/* ========== "WHO CAN THIS STATION HEAR?" COVERAGE REPORTING DIALOG ========== */}
      {canHearDialogCheckIn && netId && (
        <CanHearDialog
          key={canHearDialogCheckIn.id}
          open
          onClose={() => setCanHearDialogCheckInId(null)}
          netId={Number(netId)}
          net={net}
          reporterCheckIn={canHearDialogCheckIn}
          canEditRadio={canManageCheckIns || (!!user?.id && canHearDialogCheckIn.user_id === user.id)}
          allCheckIns={checkIns}
          existingReports={canHearReports}
          sites={siteCoverage.sites}
          existingContacts={siteCoverage.contacts}
          existingAccess={siteCoverage.access}
          onSaved={() => setCanHearDialogCheckInId(null)}
          onToast={setToastMessage}
        />
      )}

      {/* ========== EDIT YOUR OWN CHECK-IN ========== */}
      {editOwnCheckIn && (
        <EditOwnCheckInDialog
          key={editOwnCheckIn.id}
          checkIn={editOwnCheckIn}
          net={net}
          customFields={getEnabledCustomFields()}
          fieldDefinitions={fieldDefinitions as any[]}
          coverageSites={siteCoverage.sites}
          savedTown={selfCheckInLocation}
          pollResponses={pollResponses}
          formatFrequency={formatFrequencyDisplay}
          onClose={() => setEditOwnCheckInId(null)}
          onSaved={(updated) => {
            setCheckIns((prev: any[]) => prev.map(ci => (ci.id === updated.id ? updated : ci)));
            setEditOwnCheckInId(null);
            if (net?.log_sent_at) void fetchCheckIns();
          }}
          onToast={setToastMessage}
        />
      )}

      <ArchiveDialogs
        netStatus={net?.status}
        logDue={isLogDue(net)}
        netName={net?.name}
        // Held back while Check-out times is open: on a phone it covers the buttons
        archiveReminder={checkOutTimesOpen ? { ...archiveReminder, open: false } : archiveReminder}
        archiveHelp={archiveHelp}
        archiveDeleteConfirm={archiveDeleteConfirm}
        onArchive={handleArchive}
        onReopen={actions.close && canReopenNet(net) ? reopenDialog.onOpen : undefined}
        onDeleteConfirmed={handleDeleteConfirmed}
      />
      <ReopenNetDialog open={reopenDialog.open} logSent={!!net?.log_sent_at} busy={reopening} onClose={reopenDialog.onClose} onReopen={handleReopen} />

      {/* ========== NET CLOSED NOTICE ========== */}
      {/* Shows to viewers who aren't net staff once the net has closed, with the offer to subscribe */}
      <NetClosedNotice status={net?.status} templateId={net?.template_id} suppressed={canManage} />

      {/* ========== CHECK-IN PROMPT FOR VIEWERS ========== */}
      {/* Shows once for authenticated users viewing an active/lobby net they haven't joined */}
      <Snackbar
        open={checkInPrompt.open}
        autoHideDuration={15000}
        onClose={checkInPrompt.onClose}
        message={
          <Box>
            <Typography variant="body2">
              {net?.status === 'lobby' ? 'The lobby is open! Would you like to check in?' : 'This net is active. Would you like to check in?'}
            </Typography>
            {net?.participants_only && (
              <Typography variant="caption" sx={{ display: 'block', fontWeight: 600 }}>
                Participants only: {PARTICIPANTS_ONLY_HINT}
              </Typography>
            )}
            {net?.self_checkin_enabled === false && (
              // This prompt only ever opens for staff when self check-in is off (see the
              // effect above) -- everyone else never reaches this Snackbar, so no extra
              // staff check is needed here.
              <Typography variant="caption" sx={{ opacity: 0.8 }}>
                Self check-in is off for this net -- you're seeing this because you have staff access.
              </Typography>
            )}
          </Box>
        }
        anchorOrigin={{ vertical: 'top', horizontal: 'center' }}
        action={
          <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
            {(isNCS || net?.current_user_ncs_eligible || net?.current_user_logger_eligible) ? (
              <>
                {(isNCS || net?.current_user_ncs_eligible) && (
                  <Button
                    color="primary"
                    size="small"
                    variant="contained"
                    onClick={() => {
                      checkInPrompt.onClose();
                      if (user) {
                        setCheckInForm({ callsign: getAppropriateCallsign(), name: user.name || '', location: selfCheckInLocation, skywarn_number: '', weather_observation: '', power_source: '', power: '', feedback: '', notes: '', relayed_by: '', available_frequency_ids: [], custom_fields: {}, topic_response: '', poll_response: '', status: 'checked_in', self_role_choice: 'ncs' });
                      }
                      checkInDialog.onOpen();
                    }}
                  >
                    Check In as NCS
                  </Button>
                )}
                {net?.current_user_logger_eligible && (
                  <Button
                    color="primary"
                    size="small"
                    variant="contained"
                    onClick={() => {
                      checkInPrompt.onClose();
                      if (user) {
                        setCheckInForm({ callsign: getAppropriateCallsign(), name: user.name || '', location: selfCheckInLocation, skywarn_number: '', weather_observation: '', power_source: '', power: '', feedback: '', notes: '', relayed_by: '', available_frequency_ids: [], custom_fields: {}, topic_response: '', poll_response: '', status: 'checked_in', self_role_choice: 'logger' });
                      }
                      checkInDialog.onOpen();
                    }}
                  >
                    Check In as Logger
                  </Button>
                )}
                <Button
                  color="success"
                  size="small"
                  variant="contained"
                  onClick={() => {
                    checkInPrompt.onClose();
                    if (user) {
                      setCheckInForm({ callsign: getAppropriateCallsign(), name: user.name || '', location: selfCheckInLocation, skywarn_number: '', weather_observation: '', power_source: '', power: '', feedback: '', notes: '', relayed_by: '', available_frequency_ids: [], custom_fields: {}, topic_response: '', poll_response: '', status: 'checked_in', self_role_choice: 'participant' });
                    }
                    checkInDialog.onOpen();
                  }}
                >
                  Check In as Participant
                </Button>
              </>
            ) : (
              <Button
                color="primary"
                size="small"
                variant="contained"
                onClick={() => {
                  checkInPrompt.onClose();
                  if (user) {
                    setCheckInForm({ callsign: getAppropriateCallsign(), name: user.name || '', location: selfCheckInLocation, skywarn_number: '', weather_observation: '', power_source: '', power: '', feedback: '', notes: '', relayed_by: '', available_frequency_ids: [], custom_fields: {}, topic_response: '', poll_response: '', status: 'checked_in', self_role_choice: 'standard' });
                  }
                  checkInDialog.onOpen();
                }}
              >
                Check In
              </Button>
            )}
            <Button color="inherit" size="small" onClick={checkInPrompt.onClose}>
              Dismiss
            </Button>
          </Box>
        }
      />

      <LookupNotice message={lookupMessage} onClose={() => setLookupMessage('')} />
      <Snackbar
        open={toastMessage !== ''}
        autoHideDuration={pendingArchive ? null : 6000}
        onClose={() => {
          if (!pendingArchive) setToastMessage('');
        }}
        message={toastMessage}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
        action={pendingArchive ? (
          <Button color="secondary" size="small" onClick={handleUndoArchive}>
            UNDO
          </Button>
        ) : undefined}
      />
    </Container>
  );
};

export default NetView;
