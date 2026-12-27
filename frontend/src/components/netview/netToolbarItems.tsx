import { CircularProgress, type Theme } from '@mui/material';
import { keyframes } from '@mui/system';
import type { NavigateFunction } from 'react-router-dom';
import EditIcon from '@mui/icons-material/Edit';
import MeetingRoomIcon from '@mui/icons-material/MeetingRoom';
import DeleteIcon from '@mui/icons-material/Delete';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import ArchiveIcon from '@mui/icons-material/Archive';
import ReplayIcon from '@mui/icons-material/Replay';
import UnarchiveIcon from '@mui/icons-material/Unarchive';
import MapIcon from '@mui/icons-material/Map';
import HearingIcon from '@mui/icons-material/Hearing';
import HeadphonesIcon from '@mui/icons-material/Headphones';
import EditNoteIcon from '@mui/icons-material/EditNote';
import AssignmentIcon from '@mui/icons-material/Assignment';
import MailIcon from '@mui/icons-material/Mail';
import VolumeUpIcon from '@mui/icons-material/VolumeUp';
import BarChartIcon from '@mui/icons-material/BarChart';
import FastForwardIcon from '@mui/icons-material/FastForward';
import SearchIcon from '@mui/icons-material/Search';
import PanToolIcon from '@mui/icons-material/PanTool';
import DescriptionIcon from '@mui/icons-material/Description';
import ArticleIcon from '@mui/icons-material/Article';
import CampaignIcon from '@mui/icons-material/Campaign';
import SpeakerNotesIcon from '@mui/icons-material/SpeakerNotes';
import HistoryIcon from '@mui/icons-material/History';
import GroupIcon from '@mui/icons-material/Group';
import LoginIcon from '@mui/icons-material/Login';
import LogoutIcon from '@mui/icons-material/Logout';
import CloseIcon from '@mui/icons-material/Close';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import LanguageIcon from '@mui/icons-material/Language';
import InfoIcon from '@mui/icons-material/Info';
import PauseCircleOutlineIcon from '@mui/icons-material/PauseCircleOutlineOutlined';
import WorkspacePremiumIcon from '@mui/icons-material/WorkspacePremium';
import CellTowerIcon from '@mui/icons-material/CellTower';
import PlaceIcon from '@mui/icons-material/Place';
import { TEAM_ONLY_NO_CHECK_IN } from './TeamOnlyChip';
import { canOpenLobby } from '../../utils/netStart';
import { canArchiveNet, canReopenNet, isLogOpen } from '../../utils/netLog';
import type { NetViewHeaderProps } from './NetViewHeader';
import type { ToolbarItemDef } from './netToolbarLayout';
import { attention } from '../../utils/motion';

const pulseAnimationGreen = keyframes`
  0% { box-shadow: 0 0 0 0 rgba(46, 125, 50, 0.7); }
  70% { box-shadow: 0 0 0 10px rgba(46, 125, 50, 0); }
  100% { box-shadow: 0 0 0 0 rgba(46, 125, 50, 0); }
`;
const PULSE_GREEN = attention(`${pulseAnimationGreen} 1s infinite`, { boxShadow: '0 0 0 3px rgba(46, 125, 50, 0.5)' });

type NetToolbarInputs = Pick<NetViewHeaderProps,
  | 'net' | 'netId' | 'actions' | 'canManageCheckIns' | 'canStartNet'
  | 'isAuthenticated' | 'isAssignedNCS' | 'isNCS' | 'hasNCS' | 'otherActiveNCSExists'
  | 'userActiveCheckIn' | 'checkInsCount' | 'searchQuery' | 'startingNet' | 'highlightStartNet'
  | 'highlightCheckIn' | 'bulkCheckIn' | 'search' | 'map' | 'coverage'
  | 'traffic' | 'canViewTraffic' | 'offNetLog' | 'sitesBoard' | 'netInfo'
  | 'hasSites' | 'canUseOffNetLog' | 'script' | 'scheduleAnnouncements' | 'announcements'
  | 'topicHistory' | 'importDialog' | 'closeNetDialog' | 'onOpenRoleDialog' | 'onOpenCheckIn'
  | 'onStartNetClick' | 'onOpenLobbyClick' | 'onClaimNCS' | 'onToggleHand' | 'onStatusChange'
  | 'onToggleNCSRole' | 'onCheckOut' | 'onOpenCanHearDialog' | 'onOpenEditCheckIn' | 'onGoLive'
  | 'onReopen' | 'onArchive' | 'onUnarchive' | 'onDelete'
> & {
  theme: Theme;
  navigate: NavigateFunction;
  hasReports: boolean;
  onOpenReports: ToolbarItemDef['onClick'];
  onConfirmStepAway: () => void;
};

export function getNetToolbarItems({
  net,
  netId,
  actions,
  canManageCheckIns,
  canStartNet,
  isAuthenticated,
  isAssignedNCS,
  isNCS,
  hasNCS,
  otherActiveNCSExists,
  userActiveCheckIn,
  checkInsCount,
  searchQuery,
  startingNet,
  highlightStartNet,
  highlightCheckIn,
  bulkCheckIn,
  search,
  map,
  coverage,
  traffic,
  canViewTraffic,
  offNetLog,
  sitesBoard,
  netInfo,
  hasSites,
  canUseOffNetLog,
  script,
  scheduleAnnouncements,
  announcements,
  topicHistory,
  importDialog,
  closeNetDialog,
  onOpenRoleDialog,
  onOpenCheckIn,
  onStartNetClick,
  onOpenLobbyClick,
  onClaimNCS,
  onToggleHand,
  onStatusChange,
  onToggleNCSRole,
  onCheckOut,
  onOpenCanHearDialog,
  onOpenEditCheckIn,
  onGoLive,
  onReopen,
  onArchive,
  onUnarchive,
  onDelete,
  hasReports,
  onOpenReports,
  onConfirmStepAway,
  theme,
  navigate,
}: NetToolbarInputs): ToolbarItemDef[] {
  const isActiveOrLobby = net.status === 'active' || net.status === 'lobby';
  const isDraftOrScheduled = net.status === 'draft' || net.status === 'scheduled';
  const mayTakePart = net.may_take_part !== false;
  const startingUpNet = canStartNet && isDraftOrScheduled;
  // Open lobby sits beside Start net until the scheduled start time passes
  // (utils/netStart.ts). Re-evaluated on every render, and NetView re-renders
  // each second for its countdown, so it drops off on time.
  const offerOpenLobby = startingUpNet && canOpenLobby(net);

  // Neutral (non-brand-colored) toolbar icon color — the dark-mode value
  // must be light enough to read against the dark command bar background.
  const neutralIconColor = theme.palette.mode === 'dark' ? '#b0b7c0' : '#4a4f55';

  // The definition order and group reproduce the earlier bar. Grouped slots
  // place the same actions in the new bar without rechecking permissions.
  return [
    {
      // Left of Start net: the two ways to begin a net, gather first or
      // start now. Same priority so neither collapses before the other.
      key: 'open-lobby', grouped: ['left', 0], group: 'info', priority: 4,
      visible: offerOpenLobby,
      Icon: MeetingRoomIcon, color: theme.palette.warning.main, label: 'Open lobby',
      tooltip: 'Open the lobby so stations can check in and chat before the net starts',
      onClick: onOpenLobbyClick,
      disabled: startingNet,
    },
    {
      // Placed first (ahead of Net info and every other info-group item,
      // not just management ones) so NCS sees it immediately on a
      // draft/scheduled net rather than having to scan past read-only
      // info actions to find the primary "start the net" action.
      key: 'start-net', grouped: ['left', 1], group: 'info', priority: 4,
      visible: startingUpNet,
      Icon: PlayArrowIcon, color: '#2e7d32', groupedColor: 'success.main', label: 'Start net',
      tooltip: 'Start the net now', onClick: onStartNetClick,
      disabled: startingNet,
      iconOverride: startingNet ? <CircularProgress size={16} color="inherit" /> : undefined,
      extraSx: highlightStartNet ? PULSE_GREEN : undefined,
    },
    {
      key: 'bulk', grouped: ['left', 2], group: 'info', priority: 3,
      visible: isLogOpen(net) && checkInsCount > 0 && !!canManageCheckIns,
      Icon: FastForwardIcon, color: theme.palette.primary.main, label: 'Bulk add',
      tooltip: 'Bulk add multiple check-ins', onClick: () => bulkCheckIn.onOpen(),
    },
    {
      key: 'search', grouped: ['left', 3], group: 'info', priority: 3,
      visible: checkInsCount > 0,
      Icon: SearchIcon, color: theme.palette.primary.main, label: 'Search',
      tooltip: 'Search check-ins', onClick: () => search.onOpen(),
      active: !!searchQuery, activeTone: 'primary',
    },
    {
      key: 'map', grouped: ['left', 4], group: 'info', priority: 3,
      visible: checkInsCount > 0,
      Icon: MapIcon, color: theme.palette.primary.main, label: 'Map',
      tooltip: 'View check-in locations on map', onClick: map.onToggle,
    },
    {
      // Who is at each site right now. Any status, like Map: a closed
      // net's board shows where everyone was when it ended.
      key: 'sites', grouped: ['left', 5], group: 'info', priority: 3,
      visible: hasSites && checkInsCount > 0,
      Icon: PlaceIcon, color: theme.palette.primary.main, label: 'Sites',
      tooltip: 'See who is at each site', onClick: sitesBoard.onToggle,
      active: sitesBoard.open, activeTone: 'primary',
    },
    {
      // No other gate beyond the net-level toggle - matches the inline
      // Station Coverage block this replaces, which showed for any status
      // so NCS can watch coverage build as reports come in, not only once
      // the net is closed.
      key: 'coverage', grouped: ['panels', 3], group: 'info', priority: 2,
      visible: net.propagation_logging_enabled,
      Icon: HearingIcon, color: theme.palette.primary.main, label: 'Coverage',
      tooltip: 'View station-to-station coverage reports', onClick: coverage.onToggle,
      checked: coverage.open,
    },
    {
      // Same "watch it build as it happens" rationale as coverage above: the
      // panel is useful all through the net, not only once it's closed. Gated
      // only by the net-level toggle plus who may see traffic at all -- the
      // Information group per DESIGN.md's decision rule, since the pane is a
      // view of the net's traffic (filing happens in a dialog inside it).
      key: 'traffic', grouped: ['left', 6], group: 'info', priority: 2,
      visible: canViewTraffic,
      Icon: MailIcon, color: theme.palette.primary.main, label: 'Traffic',
      tooltip: 'View and file traffic for this net', onClick: traffic.onToggle,
    },
    {
      // A station's activity away from this net, for its ICS-309. Open,
      // lobby or closed (a late entry or a review after the net ends).
      key: 'off-net-log', grouped: ['net-details', 6], group: 'info', priority: 2,
      visible: canUseOffNetLog && (isActiveOrLobby || net.status === 'closed'),
      Icon: CellTowerIcon, color: theme.palette.primary.main, label: 'Off-net',
      tooltip: 'Log activity on other nets, talkgroups and Winlink', onClick: offNetLog.onOpen,
    },
    {
      // Opens in its own tab, so net control can keep the net and the plan
      // side by side. Only once the net has a plan (it's created from Edit
      // net), and only for those running the drill: the schedule and the
      // prepared messages aren't for the stations being tested.
      key: 'drill-plan', grouped: ['net-details', 5], group: 'info', priority: 2,
      visible: !!net.has_drill_plan && (actions.run_drill || actions.edit),
      Icon: AssignmentIcon, color: theme.palette.primary.main, label: 'Drill plan',
      tooltip: 'Open the drill plan', onClick: () => window.open(`/nets/${net.id}/drill-plan`, '_blank'),
    },
    {
      key: 'audio', grouped: ['net-details', 3], group: 'info', priority: 1,
      // From the lobby on, so people can listen while they wait for it to start
      visible: !!net.stream_url && (net.status === 'lobby' || checkInsCount > 0),
      Icon: VolumeUpIcon, color: '#9c27b0', groupedColor: 'secondary.main', label: 'Audio',
      tooltip: 'Listen to net audio', onClick: () => window.open(net.stream_url, '_blank'),
    },
    {
      key: 'script', grouped: ['panels', 1], group: 'info', priority: 2,
      visible: checkInsCount > 0 && !!net.script,
      Icon: ArticleIcon, color: neutralIconColor, groupedColor: 'primary.main', label: 'Script',
      tooltip: 'View net script', onClick: () => script.onToggle(),
      checked: script.open,
    },
    {
      key: 'schedule-announcements', grouped: ['panels', 2], group: 'info', priority: 2,
      visible: checkInsCount > 0 && !!net.template_id,
      Icon: CampaignIcon, color: neutralIconColor, groupedColor: 'primary.main', label: 'Announcements',
      tooltip: 'View schedule announcements', onClick: () => scheduleAnnouncements.onToggle(),
      checked: scheduleAnnouncements.open,
    },
    {
      key: 'notes', grouped: ['panels', 0], group: 'info', priority: 2,
      visible: checkInsCount > 0,
      Icon: SpeakerNotesIcon, color: neutralIconColor, groupedColor: 'primary.main', label: 'Notes',
      tooltip: 'View net notes', onClick: () => announcements.onToggle(),
      checked: announcements.open,
    },
    {
      key: 'topics', grouped: ['net-details', 4], group: 'info', priority: 2,
      // Net control sees it before anyone checks in too, since Topics is
      // where this net's question is set (TopicHistory.tsx).
      visible: !!net.template_id && (checkInsCount > 0 || (actions.edit && !!net.topic_of_week_enabled)),
      Icon: HistoryIcon, color: neutralIconColor, groupedColor: 'primary.main', label: 'Topics',
      tooltip: 'View prior topics', onClick: () => topicHistory.onOpen(),
    },
    {
      key: 'stats', grouped: ['net-details', 1], group: 'info', priority: 3,
      visible: checkInsCount > 0,
      Icon: BarChartIcon, color: '#ed6c02', groupedColor: 'warning.main', label: 'Stats',
      tooltip: 'Net statistics', onClick: () => navigate(`/statistics/nets/${netId}`),
    },
    {
      key: 'website', grouped: ['net-details', 2], group: 'info', priority: 1,
      visible: !!net.info_url,
      Icon: LanguageIcon, color: theme.palette.primary.main, label: 'Website',
      tooltip: 'Net/Club info', onClick: () => window.open(net.info_url, '_blank'),
    },
    {
      // Everyone, at every status: a card for the net (NetInfoDialog.tsx),
      // not the Edit Net form.
      key: 'net-info', grouped: ['net-details', 0], group: 'info', priority: 1,
      visible: true,
      Icon: InfoIcon, color: theme.palette.primary.main, label: 'Net info',
      tooltip: 'About this net', onClick: netInfo.onOpen,
    },
    {
      // Import writes check-in records, and on a draft/scheduled net it can also
      // close the net, so it belongs with the state-changing actions rather than
      // the read-only Information group. Available at every status: a net that ran off-app is exactly
      // the one that needs backfilling.
      key: 'import', grouped: ['net-manage', 2], group: 'management', priority: 1,
      visible: actions.import_check_ins,
      Icon: UploadFileIcon, color: '#2e7d32', groupedColor: 'success.main', label: 'Import',
      tooltip: isDraftOrScheduled
        ? 'Backfill check-ins from a CSV for a net that ran off-app'
        : 'Import check-ins from CSV',
      onClick: importDialog.onOpen,
    },
    {
      key: 'edit-net', grouped: ['net-manage', 0], group: 'management', priority: 3,
      // A closed or archived net stays editable too -- staff still need to
      // fix a typo or a wrong setting after the fact, whether or not the
      // net is part of a recurring schedule. CreateNet.tsx shows a notice
      // in this state: logs/notifications have already gone out, so a
      // change here updates the record only and won't re-trigger them.
      visible: actions.edit,
      Icon: EditIcon, color: neutralIconColor, groupedColor: 'primary.main', label: 'Edit net',
      tooltip: 'Edit net settings', onClick: () => navigate(`/nets/${netId}/edit`),
    },
    {
      key: 'roles', grouped: ['net-manage', 1], group: 'management', priority: 3,
      // Stays available on a closed/archived net too, same reasoning as
      // edit-net above: a backfilled or misattributed NCS/Logger role still
      // needs fixing after the fact, and the API has no status guard on
      // assigning or removing a NetRole.
      //
      // actions.manage_roles, not canManage: assign_net_role/remove_net_role
      // need an active NCS or LOGGER role on this net on top of staff
      // membership, so gating on canManage offered the dialog to staff whose
      // every click then 403'd with a generic toast (net 90, reported
      // 2026-09-11). The same mismatch on Close, Import, Edit and the
      // lifecycle buttons is why every button here now has its own flag.
      visible: actions.manage_roles,
      Icon: GroupIcon, color: '#9c27b0', groupedColor: 'secondary.main', label: 'Roles',
      tooltip: isDraftOrScheduled
        ? 'Assign NCS and logger roles (any assigned NCS can start the net)'
        : 'Manage NCS and logger roles',
      onClick: onOpenRoleDialog,
    },
    {
      key: 'ncs-role', grouped: ['you-role', 0], group: 'management', priority: 3,
      visible: isAuthenticated && isActiveOrLobby && !!userActiveCheckIn && isAssignedNCS,
      Icon: WorkspacePremiumIcon, color: theme.palette.primary.main, label: isNCS ? 'Role: NCS' : 'Role: Standard',
      tooltip: isNCS ? 'Acting as NCS. Click to step down to Standard' : 'Acting as Standard. Click to step up to NCS',
      onClick: onToggleNCSRole,
      active: isNCS, activeTone: 'primary',
    },
    {
      key: 'claim-ncs', grouped: ['right', 3], group: 'management', priority: 2,
      visible: actions.claim_ncs && isActiveOrLobby && !hasNCS,
      Icon: WorkspacePremiumIcon, color: '#ed6c02', groupedColor: 'warning.main', label: 'Claim NCS',
      tooltip: 'Claim NCS role for this net', onClick: onClaimNCS,
    },
    {
      // Not offered to the acting NCS — raising a hand to get NCS's own
      // attention doesn't make sense; they run the queue, they don't join it.
      key: 'raise-hand', grouped: ['right', 1], group: 'management', priority: 3,
      visible: isAuthenticated && isActiveOrLobby && !!userActiveCheckIn && !isNCS,
      Icon: PanToolIcon, color: neutralIconColor, groupedColor: 'warning.main',
      label: userActiveCheckIn?.hand_raised ? 'Lower hand' : 'Raise hand',
      tooltip: userActiveCheckIn?.hand_raised ? 'Lower hand' : 'Raise hand',
      onClick: () => onToggleHand(userActiveCheckIn?.id),
      active: !!userActiveCheckIn?.hand_raised, activeTone: 'warning',
    },
    {
      key: 'step-away', grouped: ['you-status', 1], group: 'management', priority: 3,
      visible: isAuthenticated && isActiveOrLobby && !!userActiveCheckIn,
      Icon: PauseCircleOutlineIcon, color: neutralIconColor, groupedColor: 'primary.main',
      label: userActiveCheckIn?.status === 'away' ? 'Return' : 'Step away',
      tooltip: userActiveCheckIn?.status === 'away'
        ? 'Return from break'
        : (isNCS && !otherActiveNCSExists ? 'Step away (you are the only active NCS)' : 'Step away'),
      onClick: () => {
        const goingAway = userActiveCheckIn?.status !== 'away';
        if (goingAway && isNCS && !otherActiveNCSExists) {
          onConfirmStepAway();
          return;
        }
        onStatusChange(userActiveCheckIn?.id, goingAway ? 'away' : 'checked_in');
      },
      active: userActiveCheckIn?.status === 'away', activeTone: 'warning',
    },
    {
      // Self-service status toggle for a station that's monitoring only, not
      // transmitting -- added so people stop typing "just listening" into the
      // Topic of the Week answer field instead of setting their own status.
      // Deliberately a different icon (headphones, not an ear) and tone from
      // "I hear" below (HearingIcon, propagation/coverage reporting) so the
      // two don't get confused with each other.
      key: 'just-listening', grouped: ['you-status', 2], group: 'management', priority: 3,
      visible: isAuthenticated && isActiveOrLobby && !!userActiveCheckIn,
      Icon: HeadphonesIcon, color: neutralIconColor, groupedColor: 'primary.main',
      label: userActiveCheckIn?.status === 'listening' ? 'Listening' : 'Just listening',
      tooltip: userActiveCheckIn?.status === 'listening' ? 'Back to checked in' : 'Mark yourself as just listening (not transmitting)',
      onClick: () => {
        const goingListening = userActiveCheckIn?.status !== 'listening';
        onStatusChange(userActiveCheckIn?.id, goingListening ? 'listening' : 'checked_in');
      },
      active: userActiveCheckIn?.status === 'listening', activeTone: 'primary',
    },
    {
      // Self-service path to the same "can hear" dialog available per-row in
      // the check-in table, for a station that wants to log its own reception
      // without hunting for its own row. Gated by both the net-level feature
      // toggle and self_can_hear_enabled -- if a net has restricted "can hear"
      // reporting to staff, this button shouldn't offer a save that will 403.
      // Goes into More before Raise hand on a phone.
      key: 'can-hear', grouped: ['right', 2], group: 'management', priority: 3, groupedPriority: 2,
      visible: isAuthenticated && isActiveOrLobby && !!userActiveCheckIn
        && net.propagation_logging_enabled && net.self_can_hear_enabled !== false,
      Icon: HearingIcon, color: neutralIconColor, groupedColor: 'primary.main', label: 'I hear',
      tooltip: 'Record which stations you can hear', onClick: () => onOpenCanHearDialog(userActiveCheckIn?.id),
    },
    {
      key: 'check-out', grouped: ['you-exit', 0], group: 'management', priority: 3,
      visible: isAuthenticated && isActiveOrLobby && !!userActiveCheckIn,
      Icon: LogoutIcon, color: '#d32f2f', groupedColor: 'error.main', label: 'Check out',
      tooltip: 'Check out of net', onClick: onCheckOut,
    },
    {
      key: 'check-in', grouped: ['right', 0], group: 'management', priority: 4,
      visible: isAuthenticated && isActiveOrLobby && !userActiveCheckIn
        && !!(net.self_checkin_enabled !== false || canManageCheckIns),
      // Outside a team only net's team the button stays, grayed, and pressing
      // it says why (NetView's handleOpenCheckIn): a disabled one explains
      // nothing on a phone.
      Icon: LoginIcon, color: mayTakePart ? theme.palette.primary.main : theme.palette.text.disabled, label: 'Check in',
      tooltip: mayTakePart ? 'Check into net' : TEAM_ONLY_NO_CHECK_IN, onClick: onOpenCheckIn,
      active: mayTakePart, activeTone: 'success',
      extraSx: !mayTakePart ? { color: 'text.disabled' } : highlightCheckIn ? PULSE_GREEN : undefined,
    },
    {
      // Takes Check in's place once you're checked in: reopens the check-in
      // form on your own row, to fix anything you missed or answer the topic
      // of the week. Same dialog as the pencil on your row.
      key: 'edit-check-in', grouped: ['you-status', 0], group: 'management', priority: 4,
      visible: isAuthenticated && isActiveOrLobby && !!userActiveCheckIn,
      Icon: EditNoteIcon, color: theme.palette.primary.main, label: 'Edit check-in',
      tooltip: 'Edit your check-in', onClick: () => onOpenEditCheckIn(userActiveCheckIn.id),
    },
    {
      key: 'go-live', grouped: ['right', 4], group: 'management', priority: 4,
      visible: actions.edit && net.status === 'lobby',
      Icon: PlayArrowIcon, color: '#2e7d32', groupedColor: 'success.main', label: 'Go live',
      tooltip: 'Go live - Start the net officially and notify subscribers', onClick: onGoLive,
    },
    {
      key: 'close-net', grouped: ['right', 6], group: 'management', priority: 4, emphasis: true,
      visible: actions.close && isActiveOrLobby,
      Icon: CloseIcon, color: '#d32f2f', groupedColor: 'error.main', label: 'Close net',
      tooltip: 'Close net', onClick: () => closeNetDialog.onOpen(),
    },
    {
      // Every download for this net in one menu (Brad, 2026-10-30: Export,
      // ICS-309, ICS-309 PDF and Report were four buttons; 2026-11-15: the
      // Paperwork button became one item per document). Shown whenever the
      // menu has something in it; see REPORTS MENU below for what and when.
      key: 'reports', grouped: ['reports', 0], group: 'management', priority: 2,
      visible: hasReports,
      Icon: DescriptionIcon, color: '#009688', groupedColor: 'primary.main', label: 'Reports',
      tooltip: 'Reports and downloads',
      onClick: onOpenReports,
    },
    {
      // Closed by mistake or by the inactivity timer: whoever may close it, for 24 hours
      key: 'reopen', grouped: ['right', 5], group: 'management', priority: 3,
      visible: actions.close && canReopenNet(net),
      Icon: ReplayIcon, color: theme.palette.primary.main, label: 'Reopen',
      tooltip: 'Reopen net', onClick: onReopen,
    },
    {
      key: 'archive', grouped: ['net-lifecycle', 0], group: 'management', priority: 2,
      visible: actions.lifecycle && canArchiveNet(net),
      Icon: ArchiveIcon, color: neutralIconColor, groupedColor: 'primary.main', label: 'Archive',
      tooltip: 'Archive net', onClick: onArchive,
    },
    {
      key: 'unarchive', grouped: ['net-lifecycle', 1], group: 'management', priority: 2,
      visible: actions.lifecycle && net.status === 'archived',
      Icon: UnarchiveIcon, color: neutralIconColor, groupedColor: 'primary.main', label: 'Unarchive',
      tooltip: 'Unarchive net - restore to closed status', onClick: onUnarchive,
    },
    {
      // Anyone who may change the net's lifecycle (manager, admin, active
      // NCS, schedule manager or co-manager) may delete it. Until 2026-09-25
      // a closed net's Delete was admin-only here, though the server and the
      // dashboard card already allowed its manager. The confirmation spells
      // out that the check-ins, chat and statistics go with it.
      key: 'delete', grouped: ['net-lifecycle', 2], group: 'management', priority: 2,
      visible: actions.lifecycle && (net.status === 'draft' || net.status === 'closed' || net.status === 'archived'),
      Icon: DeleteIcon, color: '#d32f2f', groupedColor: 'error.main', label: 'Delete',
      tooltip: 'Delete net', onClick: onDelete,
    },
  ];
}
