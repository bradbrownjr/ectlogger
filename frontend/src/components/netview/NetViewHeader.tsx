import RevisionDialog from './RevisionDialog';
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Box,
  Typography,
  Chip,
  Tooltip,
  Button,
  Menu,
  MenuItem,
  ListItemIcon,
  ListItemText,
  useTheme,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogContentText,
  DialogActions,
  Popover,
  Avatar,
  Divider,
} from '@mui/material';
import DownloadIcon from '@mui/icons-material/Download';
import EditNoteIcon from '@mui/icons-material/EditNote';
import SettingsInputAntennaIcon from '@mui/icons-material/SettingsInputAntenna';
// Envelope, matching what Navbar.tsx already uses for the Traffic section.
import DescriptionIcon from '@mui/icons-material/Description';
import AssessmentIcon from '@mui/icons-material/Assessment';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import ArticleIcon from '@mui/icons-material/Article';
import CampaignIcon from '@mui/icons-material/Campaign';
import SpeakerNotesIcon from '@mui/icons-material/SpeakerNotes';
import HistoryIcon from '@mui/icons-material/History';
import InfoIcon from '@mui/icons-material/Info';
import TimerIcon from '@mui/icons-material/Timer';
import AccessTimeIcon from '@mui/icons-material/AccessTime';
import MoreTimeIcon from '@mui/icons-material/MoreTime';
import ForwardToInboxIcon from '@mui/icons-material/ForwardToInbox';
import ParticipantsOnlyChip from './ParticipantsOnlyChip';
import TeamOnlyChip from './TeamOnlyChip';
import DemoChip from '../DemoChip';
import { isDemoNet } from '../../utils/demoNet';
import type { UseDialogResult } from '../../hooks/useDialog';
import ImageLightbox from '../ImageLightbox';
import { NetActions } from '../../utils/netActions';
import type { TopicPollAction } from './NetControlDialogs';
import { formatHeaderFrequencyChip, frequencyChipTooltip } from '../../utils/frequencyList';
import { isLogDue } from '../../utils/netLog';
import WatchersChip from './WatchersChip';
import WaitingCheckInsChip from './WaitingCheckInsChip';
import NetToolbarBar from './NetToolbarBar';
import { getNetToolbarItems } from './netToolbarItems';

// ========== NET VIEW HEADER ==========
// Title row (name, description, status/stat/frequency chips) plus a full-width
// command bar toolbar below it. Purely presentational — the parent owns all
// net state and handlers. NetToolbarBar measures the chosen arrangement.
// See docs/DESIGN.md "Net View Toolbar" for both layouts.

type NcsColor = { bg: string; border: string; text: string } | null;

// The net's own documents, each downloadable from the Reports menu.
export type NetDocKind = 'script' | 'announcements' | 'notes';

interface ReportMenuItem {
  key: string;
  label: string;
  Icon: React.ElementType;
  onClick: () => void;
}

export interface NetViewHeaderProps {
  net: any;
  netId: string | undefined;
  // Per-action permissions used by the shared toolbar definitions.
  actions: NetActions;
  canManageCheckIns: boolean | undefined;
  canStartNet: boolean;
  isAuthenticated: boolean;
  isAssignedNCS: boolean;
  isNCS: boolean;
  hasNCS: boolean;
  otherActiveNCSExists: boolean;
  user: any;
  userNetRole: any;
  userActiveCheckIn: any;
  netStats: any;
  // Opens the profile popup (UserProfileDialog) for a station in the
  // watchers list (WatchersChip).
  onShowProfile: (userId: number) => void;
  // For WaitingCheckInsChip: field names, and reading the list again
  fieldDefinitions: { name: string; label?: string | null }[];
  onQueuedCheckInsSent: () => void;
  // Names of the net's sites with a station on right now; null on a net with no sites.
  activeSites: string[] | null;
  countdownTime: string | null;
  lobbyOpensCountdown: string | null;
  durationTime: string | null;
  checkInsCount: number;
  searchQuery: string;
  filteredFrequencyIds: number[];
  setFilteredFrequencyIds: React.Dispatch<React.SetStateAction<number[]>>;
  startingNet: boolean;
  highlightStartNet: boolean;
  highlightCheckIn: boolean;
  needsTopicPollConfig: () => boolean | undefined;

  getNcsColor: (station: { user_id?: number | null; callsign?: string | null }) => NcsColor;
  getNcsColorForFrequency: (frequencyId: number) => NcsColor;
  getNcsForFrequency: (frequencyId: number) => string | null;
  onFrequencyChipClick: (frequencyId: number, event: React.MouseEvent) => void;

  // Dialogs opened directly with no pre-processing
  bulkCheckIn: UseDialogResult;
  search: UseDialogResult;
  map: UseDialogResult;
  coverage: UseDialogResult;
  traffic: UseDialogResult;
  // Whether this viewer may see the net's traffic at all -- net.traffic_enabled
  // plus NCS/logger/owner/admin, derived in NetView.tsx (canViewNetTraffic).
  canViewTraffic: boolean;
  offNetLog: UseDialogResult;
  // The Sites board (SitesBoard.tsx), offered on a net with sites
  sitesBoard: UseDialogResult;
  netInfo: UseDialogResult;
  hasSites: boolean;
  // Signed in, and checked in or net control staff (derived in NetView.tsx)
  canUseOffNetLog: boolean;
  script: UseDialogResult;
  scheduleAnnouncements: UseDialogResult;
  announcements: UseDialogResult;
  topicHistory: UseDialogResult;
  importDialog: UseDialogResult;
  closeNetDialog: UseDialogResult;

  // Actions requiring parent-owned pre-processing or API calls
  onOpenTopicPollConfig: (action?: TopicPollAction) => void;
  onOpenRoleDialog: () => void;
  onOpenCheckIn: () => void;
  onStartNetClick: () => void;
  onOpenLobbyClick: () => void;
  onClaimNCS: () => void;
  onToggleHand: (checkInId: number) => void;
  onStatusChange: (checkInId: number, newStatus: string) => void;
  onToggleNCSRole: () => void;
  onCheckOut: () => void;
  onOpenCanHearDialog: (checkInId: number) => void;
  // Edit your own check-in (EditOwnCheckInDialog).
  onOpenEditCheckIn: (checkInId: number) => void;
  onGoLive: () => void;
  onExportCSV: () => void;
  // Opens Email log again (ResendLogDialog), for a closed net whose log went out
  onResendLog: () => void;
  // Opens Check-out times; set only while a long stay is unanswered
  onFixCheckOuts?: () => void;
  onExportICS309: () => void;
  onExportICS309Pdf: () => void;
  // Which of the net's documents have something to print, and the download
  // for each (Reports menu).
  netDocs: Record<NetDocKind, boolean>;
  onExportNetDocPdf: (doc: NetDocKind) => void;
  onReopen: () => void;
  onArchive: () => void;
  onUnarchive: () => void;
  onDelete: () => void;
}

const NetViewHeader: React.FC<NetViewHeaderProps> = ({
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
  user,
  userNetRole,
  userActiveCheckIn,
  netStats,
  onShowProfile,
  fieldDefinitions,
  onQueuedCheckInsSent,
  activeSites,
  countdownTime,
  lobbyOpensCountdown,
  durationTime,
  checkInsCount,
  searchQuery,
  filteredFrequencyIds,
  setFilteredFrequencyIds,
  startingNet,
  highlightStartNet,
  highlightCheckIn,
  needsTopicPollConfig,
  getNcsColor,
  getNcsColorForFrequency,
  getNcsForFrequency,
  onFrequencyChipClick,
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
  onOpenTopicPollConfig,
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
  onExportCSV,
  onResendLog,
  onFixCheckOuts,
  onExportICS309,
  onExportICS309Pdf,
  netDocs,
  onExportNetDocPdf,
  onReopen,
  onArchive,
  onUnarchive,
  onDelete,
}) => {
  const navigate = useNavigate();
  const theme = useTheme();
  const [descriptionAnchorEl, setDescriptionAnchorEl] = useState<HTMLElement | null>(null);
  const descriptionExpanded = !!descriptionAnchorEl;
  const [reportsAnchor, setReportsAnchor] = useState<null | HTMLElement>(null);
  const [revisionsOpen, setRevisionsOpen] = useState(false);
  const [stepAwayConfirmOpen, setStepAwayConfirmOpen] = useState(false);
  const [logoLightboxOpen, setLogoLightboxOpen] = useState(false);

  const isClosedOrArchived = net.status === 'closed' || net.status === 'archived';
  // The net's ICS-205 radio plan (pages/Ics205.tsx), for signed-in viewers
  // when Build an ICS-205 is on. Offered at any status, since the plan is
  // usually handed out before the net.
  const offerIcs205 = isAuthenticated && !!net.ics205_enabled;

  // ========== REPORTS MENU CONTENTS ==========
  // Three groups, in the order they're useful (Brad, 2026-11-15):
  // 1. Running the net: its script, announcements and notes, at any status.
  // 2. For the EMA or an incident: the ICS-205, and once closed the ICS-214
  //    (net control only, who finish it before downloading) and ICS-309.
  // 3. After the net: the net report and the check-ins spreadsheet.
  // Empty groups are dropped; the Reports button hides when all three are.
  const reportGroups: ReportMenuItem[][] = [
    [
      ...(netDocs.script ? [{ key: 'script-pdf', label: 'Net script PDF', Icon: ArticleIcon, onClick: () => onExportNetDocPdf('script') }] : []),
      ...(netDocs.announcements ? [{ key: 'announcements-pdf', label: 'Announcements PDF', Icon: CampaignIcon, onClick: () => onExportNetDocPdf('announcements') }] : []),
      ...(netDocs.notes ? [{ key: 'notes-pdf', label: 'Net notes PDF', Icon: SpeakerNotesIcon, onClick: () => onExportNetDocPdf('notes') }] : []),
    ],
    [
      ...(offerIcs205 ? [{ key: 'ics205', label: 'ICS-205 radio plan', Icon: SettingsInputAntennaIcon, onClick: () => navigate(`/nets/${netId}/ics205`) }] : []),
      ...(isClosedOrArchived && actions.prepare_ics214 ? [{ key: 'ics214', label: 'ICS-214', Icon: EditNoteIcon, onClick: () => navigate(`/nets/${netId}/ics214`) }] : []),
      ...(isClosedOrArchived ? [
        { key: 'ics309-pdf', label: 'ICS-309 PDF', Icon: PictureAsPdfIcon, onClick: onExportICS309Pdf },
        { key: 'ics309', label: 'ICS-309 CSV', Icon: DescriptionIcon, onClick: onExportICS309 },
      ] : []),
    ],
    isClosedOrArchived ? [
      { key: 'report', label: 'Net report', Icon: AssessmentIcon, onClick: () => navigate(`/nets/${netId}/report`) },
      ...((net.log_revision || 0) > 0 ? [{ key: 'revisions', label: 'Revisions', Icon: HistoryIcon, onClick: () => setRevisionsOpen(true) }] : []),
      { key: 'csv', label: 'Check-ins CSV', Icon: DownloadIcon, onClick: onExportCSV },
      ...(onFixCheckOuts ? [{ key: 'check-out-times', label: 'Check-out times', Icon: MoreTimeIcon, onClick: onFixCheckOuts }] : []),
      // Net control, once the log has gone out (a held log uses Send log, one
      // about to go Send now)
      ...(actions.close && !net.log_held_since && !isLogDue(net) ? [
        { key: 'resend-log', label: 'Email log again', Icon: ForwardToInboxIcon, onClick: onResendLog },
      ] : []),
    ] : [],
  ].filter((group) => group.length > 0);

  const items = getNetToolbarItems({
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
    theme,
    navigate,
    hasReports: reportGroups.length > 0,
    onOpenReports: (anchor) => setReportsAnchor(anchor ?? null),
    onConfirmStepAway: () => setStepAwayConfirmOpen(true),
  });
  return (
    <Box sx={{ flexShrink: 0 }}>
      {/* ===== TITLE ROW: net name, description, status/stat/frequency chips ===== */}
      <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 1.25, flexWrap: 'wrap', px: 2, pt: 1.25, pb: 0.75 }}>
        {net.logo_url && (
          <Avatar
            variant="rounded"
            src={net.logo_url}
            onClick={() => setLogoLightboxOpen(true)}
            sx={{ width: 32, height: 32, alignSelf: 'center', cursor: 'pointer' }}
          />
        )}
        <Typography variant="h5" component="h1" sx={{ maxWidth: '100%', overflowWrap: 'anywhere' }}>
          {net.name}
        </Typography>
        {net.description && (
          <>
            <Typography
              variant="body2"
              title={net.description}
              onClick={(e) => setDescriptionAnchorEl(a => a ? null : e.currentTarget)}
              sx={{
                // flex-basis: 0 (not 'auto') is required here — with 'auto',
                // the browser's line-wrap decision uses this item's
                // *unshrunk* content width as its hypothetical size (since
                // the text itself is white-space:nowrap), which for a long
                // description is far wider than the row, so the whole row
                // wraps onto separate lines instead of the description
                // shrinking to fit + ellipsis in place.
                flex: '1 1 0',
                minWidth: 40,
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
                fontStyle: 'italic',
                color: 'text.secondary',
                cursor: 'pointer',
                borderBottom: '1px dotted',
                borderColor: 'divider',
              }}
            >
              — {net.description}
            </Typography>
            <Box
              component="button"
              onClick={(e) => setDescriptionAnchorEl(a => a ? null : e.currentTarget)}
              sx={{
                flex: '0 0 auto',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '3px',
                fontFamily: 'inherit',
                fontSize: 12,
                fontWeight: 500,
                lineHeight: 1,
                color: 'primary.main',
                cursor: 'pointer',
                padding: '3px 5px',
                borderRadius: '3px',
                border: 'none',
                background: 'none',
                '&:hover': { backgroundColor: 'rgba(25,118,210,0.08)' },
              }}
            >
              <InfoIcon sx={{ fontSize: 16 }} />
              {descriptionExpanded ? 'Hide' : 'More'}
            </Box>
          </>
        )}
        {/* ===== STATUS / STAT / FREQUENCY CHIPS (moved here from below the toolbar) ===== */}
        {/* flex-shrink must stay enabled (not '0 0 auto') — a flex:0
            container's hypothetical/max-content width for line-wrap
            purposes is its full all-chips-unwrapped width (same gotcha as
            the description above), so with shrink disabled this box never
            gets constrained down to the row's actual width and its own
            flexWrap never has a reason to kick in, overflowing the whole
            page horizontally on narrow (mobile) screens instead of
            wrapping chips onto additional lines. */}
        <Box sx={{ flex: '0 1 auto', display: 'flex', gap: 0.75, alignItems: 'center', flexWrap: 'wrap', ml: 'auto' }}>
          {isDemoNet(net) && <DemoChip net={net} preferUtc={user?.prefer_utc} />}
          {net.participants_only && <ParticipantsOnlyChip />}
          {net.team_only && <TeamOnlyChip />}
          {(net.log_revision || 0) > 0 && <Chip label={`Revision ${net.log_revision}`} size="small" variant="outlined" />}
          <Chip label={net.status === 'lobby' ? 'LOBBY' : net.status} size="small" color={net.status === 'active' ? 'success' : net.status === 'lobby' ? 'warning' : 'default'} />
          {countdownTime && (
            <Chip
              icon={<TimerIcon />}
              label={countdownTime === 'Starting soon' ? countdownTime : `Starts in ${countdownTime}`}
              size="small"
              color="warning"
              variant="outlined"
              sx={{ fontFamily: 'monospace' }}
            />
          )}
          {lobbyOpensCountdown && (
            <Tooltip title="This net's lobby opens automatically. The check runs every minute, so it may open shortly after this countdown reaches zero.">
              <Chip
                icon={<TimerIcon />}
                label={lobbyOpensCountdown === 'Opening any moment' ? lobbyOpensCountdown : `Lobby opens in ${lobbyOpensCountdown}`}
                size="small"
                color="info"
                variant="outlined"
                sx={{ fontFamily: 'monospace' }}
              />
            </Tooltip>
          )}
          {durationTime && (
            <Chip
              icon={<AccessTimeIcon />}
              label={durationTime}
              size="small"
              color="info"
              variant="outlined"
              sx={{ fontFamily: 'monospace' }}
            />
          )}
          <WaitingCheckInsChip netId={Number(netId)} fieldDefinitions={fieldDefinitions} onSent={onQueuedCheckInsSent} />
          {netStats && (
            <>
              {/* Checked out, then checked in, so the two add up to every
                  station that took part, read left to right. Both count a
                  callsign once, by its latest row. */}
              {netStats.checked_out_count > 0 && (
                <Chip label={`${netStats.checked_out_count} Checked Out`} size="small" color="default" variant="outlined" />
              )}
              <Chip label={`${netStats.unique_stations ?? netStats.total_check_ins} Checked In`} size="small" color="primary" variant="outlined" />
              {/* Shows on a net with sites: how many have a station on now */}
              {activeSites && (
                <Tooltip title={activeSites.length > 0 ? activeSites.join(', ') : 'No site has a station checked in'}>
                  <Chip label={`${activeSites.length} ${activeSites.length === 1 ? 'Site' : 'Sites'} Active`} size="small" color="primary" variant="outlined" />
                </Tooltip>
              )}
              {(netStats.recheck_count ?? 0) > 0 && (
                <Chip label={`${netStats.recheck_count} Rechecks`} size="small" color="warning" variant="outlined" />
              )}
              <WatchersChip
                netId={Number(netId)}
                onlineCount={netStats.online_count}
                canSeeWatchers={actions.see_watchers}
                statsTick={netStats}
                onShowProfile={onShowProfile}
              />
              {netStats.guest_count > 0 && (
                <Chip label={`${netStats.guest_count} ${netStats.guest_count === 1 ? 'Guest' : 'Guests'}`} size="small" color="default" variant="outlined" />
              )}
            </>
          )}
          {net.frequencies && net.frequencies.length > 0 && (
            <>
              {filteredFrequencyIds.length > 0 && (
                <Chip
                  label="Show All"
                  size="small"
                  color="secondary"
                  onClick={() => setFilteredFrequencyIds([])}
                  onDelete={() => setFilteredFrequencyIds([])}
                  sx={{ height: 24 }}
                />
              )}
              {net.frequencies.map((freq: any) => {
                const ncsColor = getNcsColorForFrequency(freq.id);
                const ncsCallsign = getNcsForFrequency(freq.id);
                const isFiltered = filteredFrequencyIds.includes(freq.id);
                const isActive = freq.id === net.active_frequency_id;
                const isMyFrequency = userNetRole?.role === 'NCS' && userNetRole?.active_frequency_id === freq.id;
                const myNcsColor = isMyFrequency && user?.id ? getNcsColor({ user_id: user.id }) : null;
                const isInactiveNet = net.status === 'closed' || net.status === 'archived';

                // Offset, tone and description first; the chip shows only the frequency
                let tooltipText = `${frequencyChipTooltip(freq)}\n`;
                if (isMyFrequency) {
                  tooltipText = '⭐ YOUR claimed frequency\n';
                } else if (ncsCallsign) {
                  tooltipText = `${ncsCallsign} is monitoring this frequency\n`;
                }
                if (!isInactiveNet && canManageCheckIns) {
                  if (userNetRole?.role === 'NCS') {
                    tooltipText += isMyFrequency ? 'Click to release • ' : 'Click to claim • ';
                  } else {
                    tooltipText += isActive ? 'Click to clear • ' : 'Click to set active • ';
                  }
                }
                tooltipText += 'Ctrl+click to filter';

                return (
                  <Tooltip key={freq.id} title={<span style={{ whiteSpace: 'pre-line' }}>{tooltipText}</span>} arrow>
                    <Chip
                      label={formatHeaderFrequencyChip(freq)}
                      size="small"
                      color={isActive ? 'primary' : isFiltered ? 'info' : 'default'}
                      variant={isFiltered ? 'filled' : 'outlined'}
                      onClick={(e) => onFrequencyChipClick(freq.id, e)}
                      clickable
                      sx={{
                        height: 24,
                        cursor: 'pointer',
                        fontWeight: isActive ? 'bold' : 'normal',
                        ...(isMyFrequency && myNcsColor && {
                          backgroundColor: myNcsColor.bg,
                          borderColor: myNcsColor.border,
                          borderWidth: 3,
                          boxShadow: `0 0 8px ${myNcsColor.border}`,
                          '& .MuiChip-label': {
                            color: myNcsColor.text,
                            fontWeight: 'bold',
                          },
                          '&:hover': {
                            backgroundColor: myNcsColor.bg,
                            opacity: 0.9,
                          },
                        }),
                        ...(!isMyFrequency && ncsColor && {
                          backgroundColor: ncsColor.bg,
                          borderColor: ncsColor.border,
                          '& .MuiChip-label': {
                            color: ncsColor.text,
                          },
                          '&:hover': {
                            backgroundColor: ncsColor.bg,
                            opacity: 0.8,
                          },
                        }),
                        ...(isFiltered && {
                          backgroundColor: 'info.main',
                          '& .MuiChip-label': {
                            color: 'white',
                          },
                        }),
                      }}
                    />
                  </Tooltip>
                );
              })}
            </>
          )}
        </Box>
      </Box>

      {/* ===== EXPANDED DESCRIPTION POPOVER — floats over the page instead
          of pushing the toolbar/content down ===== */}
      <Popover
        open={descriptionExpanded}
        anchorEl={descriptionAnchorEl}
        onClose={() => setDescriptionAnchorEl(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
        transformOrigin={{ vertical: 'top', horizontal: 'left' }}
        slotProps={{
          paper: {
            sx: {
              maxWidth: 420,
              mt: 0.5,
              borderRadius: '4px',
              boxShadow: '0 6px 20px rgba(15,23,42,.12)',
              p: '10px 13px',
            },
          },
        }}
      >
        <Typography variant="body2" sx={{ color: 'text.secondary', lineHeight: 1.55 }}>
          {net.description}
        </Typography>
      </Popover>

      <NetToolbarBar
        items={items}
        status={userActiveCheckIn?.status}
        isNCS={isNCS}
        needsTopicPollConfig={!!needsTopicPollConfig()}
        onOpenTopicPollConfig={onOpenTopicPollConfig}
        reportsOpen={!!reportsAnchor}
      />

      {/* ========== REPORTS MENU ========== */}
      {/* Grouped by when each download is useful (reportGroups), with a line
          between groups. */}
      <Menu anchorEl={reportsAnchor} open={!!reportsAnchor} onClose={() => setReportsAnchor(null)}>
        {reportGroups.flatMap((group, i) => [
          ...(i > 0 ? [<Divider key={`divider-${i}`} />] : []),
          ...group.map(({ key, label, Icon, onClick }) => (
            <MenuItem key={key} onClick={() => { setReportsAnchor(null); onClick(); }}>
              <ListItemIcon><Icon sx={{ fontSize: 18 }} /></ListItemIcon>
              <ListItemText>{label}</ListItemText>
            </MenuItem>
          )),
        ])}
      </Menu>

      {revisionsOpen && <RevisionDialog netId={Number(netId)} open onClose={() => setRevisionsOpen(false)} preferUtc={!!user?.prefer_utc} />}

      <Dialog open={stepAwayConfirmOpen} onClose={() => setStepAwayConfirmOpen(false)}>
        <DialogTitle>Step away as the only active NCS?</DialogTitle>
        <DialogContent>
          <DialogContentText>
            No one else is acting as NCS on this net. Stepping away leaves it without anyone
            actively running it until you return or hand the NCS role to someone else. Continue?
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setStepAwayConfirmOpen(false)}>Cancel</Button>
          <Button
            color="warning"
            variant="contained"
            onClick={() => {
              setStepAwayConfirmOpen(false);
              onStatusChange(userActiveCheckIn?.id, 'away');
            }}
          >
            Step Away Anyway
          </Button>
        </DialogActions>
      </Dialog>

      {net.logo_url && (
        <ImageLightbox
          imageUrl={logoLightboxOpen ? net.logo_url : null}
          alt={`${net.name} logo`}
          onClose={() => setLogoLightboxOpen(false)}
        />
      )}
    </Box>
  );
};

export default NetViewHeader;
