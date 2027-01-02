import RevisionProjected from './RevisionProjected';
import { hamDbNote } from './HamDbNote';
import EarlierCorrections from './EarlierCorrections';
import { liveRowNumbers, removedChannels } from '../../utils/logRevision';
import RevisionOriginal from './RevisionOriginal';
import React, { useEffect, useRef, useState } from 'react';
import { MULTILINE_FIELDS, fieldLabel, shownDetailFields } from '../../utils/checkInFields';
import {
  Autocomplete,
  Box,
  Checkbox,
  IconButton,
  MenuItem,
  Select,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Tooltip,
  useTheme,
} from '@mui/material';
import DeleteIcon from '@mui/icons-material/Delete';
import EditNoteIcon from '@mui/icons-material/EditNote';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import HearingIcon from '@mui/icons-material/Hearing';
import LockIcon from '@mui/icons-material/Lock';
import LockOpenIcon from '@mui/icons-material/LockOpen';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import PanToolIcon from '@mui/icons-material/PanTool';
import PauseCircleOutlineIcon from '@mui/icons-material/PauseCircleOutline';
import PictureInPictureAltIcon from '@mui/icons-material/PictureInPictureAlt';
import UserAvatar from '../UserAvatar';
import { formatTimeWithDate } from '../../utils/dateUtils';
import { STATUS_SELECT_MENU_PROPS } from './statusSelectMenuProps';
import { inPersonRowTint, STATUS_SELECT_VALUES } from './checkInStatusHelpers';
import { sneakInFade, SNEAK_IN_HIGHLIGHT_MS, useOffscreenArrivalIndicator } from './sneakInHighlight';
import OffscreenArrivalArrow from './OffscreenArrivalArrow';
import CheckInLocation from './CheckInLocation';
import SiteField, { netHasSites } from './SiteField';
import { CoverageSite } from '../../utils/coverageSites';
import { placeChoice, placeChoiceLabel } from '../../utils/stationPlace';
import HandRaisedIndicator from './HandRaisedIndicator';
import { looksLikeEmailOrUrl, NAME_FIELD_EMAIL_WARNING } from '../../utils/nameFieldGuard';
import { findCheckInRole, roleMatchesCheckIn, StationRole } from '../../utils/stationRoles';
import { checkInTimeText, isLogOpen } from '../../utils/netLog';
import { StationRow } from '../../utils/stationRows';
import StationChannels from './StationChannels';
import StationTimeline from './StationTimeline';
import StayNotConfirmed from './StayNotConfirmed';

// ========== CHECK-IN LIST TABLE 1: Desktop Inline (attached) ==========
// The full-featured desktop check-in table: sticky header, inline click-to-edit
// per field (data-field targeting + refs/focus/blur), status Select, NCS row
// coloring, active-speaker highlighting, and the per-frequency chip sub-row.
// Purely presentational — the parent owns all state, refs, and handlers; they
// are passed through with their original names so this table body is a verbatim
// lift from NetView (safest form for the riskiest block in the split).
//
// Rendered in the attached <Grid> placement today. Step 4 will also render it in
// the detached <FloatingWindow> so both placements share identical behavior.

type NcsColor = { bg: string; border: string; text: string } | null;

interface CheckInTableProps {
  // The site's field list, for each built-in field's heading (utils/checkInFields.ts::fieldLabel).
  fieldDefinitions?: { name: string; label?: string | null }[];
  net: any;
  // One row per station per place (utils/stationRows.ts), filtered and
  // sorted by the page. Each row's own check-ins are its timeline.
  stationRows: StationRow<any>[];
  // Account and callsign-only roles merged (utils/stationRoles.ts).
  netRoles: StationRole[];
  ncsRoles: StationRole[];
  user: any;
  onlineUserIds: number[];
  activeSpeakerId: number | null;
  // Relayed By column: the net has the field on, or it's in use (utils/checkInFields.ts::isRelayedByShown)
  showRelayedBy: boolean;
  canManage: boolean;
  canManageCheckIns: boolean | undefined;
  // When true, render for the popped-out floating window: no mobile-hide media
  // query, floating-window border radius, and no in-header "detach" icon (the
  // FloatingWindow chrome already provides re-attach). Everything else — inline
  // editing, status, actions, coloring — is identical to the attached placement.
  detached?: boolean;
  inlineEditingId: number | null;
  inlineEditValues: any;
  inlineEditFocusField: string | null;
  inlineEditRowRef: React.Ref<HTMLTableRowElement>;
  getNcsColor: (station: { user_id?: number | null; callsign?: string | null }) => NcsColor;
  getNcsColorForFrequency: (frequencyId: number) => NcsColor;
  getEnabledCustomFields: () => any[];
  isFieldRequired: (fieldName: string) => boolean;
  formatFrequencyDisplay: (freq: any) => string;
  getStatusIcon: (status: string, checkIn?: any) => string;
  getStatusTooltip: (status: string, checkIn?: any) => string;
  getStatusLabel: (status: string) => string;
  getNcsIcon: (checkIn: any) => string;
  handleDetachCheckInList: () => void;
  handlePopOutCheckInList?: () => void;
  handleStartInlineEdit: (checkIn: any, focusField?: string) => void;
  handleInlineFieldChange: (field: string, value: any) => void;
  handleInlineKeyDown: (e: React.KeyboardEvent) => void;
  handleInlineBlur: (e: React.FocusEvent) => void;
  handleStatusChange: (checkInId: number, newStatus: string) => Promise<any> | void;
  handleToggleHand: (checkInId: number) => void;
  handleSetActiveSpeaker: (checkInId: number | null) => void;
  handleDeleteCheckIn: (checkInId: number, groupIds?: number[]) => void;
  // Net control marks a station's channel offline or back (StationChannels).
  handleMarkChannel?: (checkInId: number, frequencyId: number, offline: boolean) => void;
  setProfileUserId: (userId: number | null) => void;
  // Opens the guest/accountless profile popup for a check-in with no linked
  // user_id (callsign-keyed, backed by the Contact table). Only offered to
  // standard/view-only users -- see the callsign-cell onClick below for why.
  onShowGuestProfile?: (callsign: string) => void;
  // "Can hear" propagation logging: whether the current user (NCS/Logger/Relay)
  // may open the reporting dialog, which check-ins already have at least one
  // report (for the row indicator), and the handler to open the dialog for a row.
  canReportCanHear: boolean;
  canHearReporterCheckInIds: number[];
  onOpenCanHearDialog: (checkInId: number) => void;
  // Opens Edit your check-in (EditOwnCheckInDialog) from the pencil on the
  // viewer's own row. Without it, no pencil.
  onEditOwnCheckIn?: (checkInId: number) => void;
  // Check-in ids currently playing the "sneak-in" arrival flash -- see
  // sneakInHighlight.ts. Optional so existing callers aren't forced to wire
  // it up immediately.
  highlightedCheckInIds?: Set<number>;
  // Authenticated nets (net.authenticated): opens IdentityVerifyDialog for a
  // row's padlock icon. Optional so existing callers aren't forced to wire it.
  onOpenIdentityVerify?: (checkIn: any) => void;
  // Check-ins that read "Not confirmed" (hooks/useLongStays.ts), and what a
  // click on the mark opens.
  unconfirmedCheckInIds?: Set<number>;
  onFixCheckOuts?: () => void;
  // The net's sites. On a net with any, a Site column sits ahead of
  // Location, editable in place like the other cells (SiteField), so a site
  // picked by mistake is fixed without re-entering the check-in.
  sites?: CoverageSite[];
  // Replaces the inline edit values at once: picking a site also changes
  // Location and, for Traveling, the status (utils/stationPlace.ts).
  onInlineValuesChange?: (updater: (prev: any) => any) => void;
}

const CheckInTable: React.FC<CheckInTableProps> = ({
  net,
  stationRows,
  netRoles,
  ncsRoles,
  user,
  onlineUserIds,
  activeSpeakerId,
  showRelayedBy,
  canManage,
  canManageCheckIns,
  detached = false,
  inlineEditingId,
  inlineEditValues,
  inlineEditFocusField,
  inlineEditRowRef,
  getNcsColor,
  getNcsColorForFrequency,
  getEnabledCustomFields,
  fieldDefinitions,
  isFieldRequired,
  formatFrequencyDisplay,
  getStatusIcon,
  getStatusTooltip,
  getStatusLabel,
  getNcsIcon,
  handleDetachCheckInList,
  handlePopOutCheckInList,
  handleStartInlineEdit,
  handleInlineFieldChange,
  handleInlineKeyDown,
  handleInlineBlur,
  handleStatusChange,
  handleToggleHand,
  handleSetActiveSpeaker,
  handleDeleteCheckIn,
  handleMarkChannel,
  setProfileUserId,
  onShowGuestProfile,
  canReportCanHear,
  canHearReporterCheckInIds,
  onOpenCanHearDialog,
  onEditOwnCheckIn,
  highlightedCheckInIds,
  onOpenIdentityVerify,
  unconfirmedCheckInIds,
  onFixCheckOuts,
  sites = [],
  onInlineValuesChange,
}) => {
  const showSite = netHasSites(sites);
  // Spotter # through Notes, as the net has them on (utils/checkInFields.ts)
  const detailFields = shownDetailFields(net?.field_config);
  // Frozen (sticky) trailing column: Actions and the hide-duplicates/detach
  // icons share a single pinned column at the right edge so per-row controls
  // stay reachable on wide nets or narrow screens, with no dead space between
  // it and the true right edge.
  const theme = useTheme();
  const isDarkMode = theme.palette.mode === 'dark';

  // A shadow on the frozen column's left edge signals "there's more to the
  // left" only while that's actually true — it fades out once scrolled all
  // the way to the right, since at that point nothing is hidden behind the
  // frozen column anymore. Re-measured on scroll and on resize (column set
  // changes with net.field_config, so content width can change too).
  const containerRef = useRef<HTMLDivElement>(null);
  const [hasMoreToScroll, setHasMoreToScroll] = useState(false);
  const stickyShadow = hasMoreToScroll ? '-4px 0 6px -4px rgba(0,0,0,0.3)' : 'none';

  // ========== ROW ACTION SLOTS ==========
  // Which per-row buttons a check-in gets. A button any row in the table has
  // keeps its slot on every row (an invisible stand-in where that row doesn't
  // get it), so Delete and the rest line up down the column instead of
  // shifting left on a checked-out row that only has Delete.
  type ActionSlot = 'edit' | 'away' | 'hand' | 'speaker' | 'delete' | 'hear';
  const ACTION_SLOTS: ActionSlot[] = ['edit', 'away', 'hand', 'speaker', 'delete', 'hear'];
  const actionSlotsFor = (checkIn: any): Record<ActionSlot, boolean> => {
    const own = checkIn.user_id === user?.id;
    const live = (net.status === 'active' || net.status === 'lobby') && checkIn.status !== 'checked_out';
    return {
      // Your own row only: a station fixes its own check-in here, which net
      // control does by clicking the row.
      edit: own && live && !!onEditOwnCheckIn,
      away: (canManage || own) && live,
      hand: (canManage || own) && live,
      speaker: canManage && live,
      delete: canManage,
      // Relay staff can report without managing check-ins, and a station can
      // report what it itself hears unless the net turned that off.
      hear: !!net.propagation_logging_enabled
        && (canReportCanHear || (own && net.self_can_hear_enabled !== false))
        && isLogOpen(net) && checkIn.status !== 'checked_out',
    };
  };
  const tableSlots = ACTION_SLOTS.filter((slot) => stationRows.some((group) => actionSlotsFor(group.row)[slot]));

  // Which stations have their timeline open, by station key.
  const [openTimelines, setOpenTimelines] = useState<Set<string>>(new Set());
  const toggleTimeline = (key: string) => setOpenTimelines((prev) => {
    const next = new Set(prev);
    if (next.has(key)) next.delete(key); else next.add(key);
    return next;
  });
  const markChannel = canManageCheckIns && isLogOpen(net) ? handleMarkChannel : undefined;

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const update = () => {
      const maxScrollLeft = el.scrollWidth - el.clientWidth;
      setHasMoreToScroll(maxScrollLeft > 1 && el.scrollLeft < maxScrollLeft - 1);
    };
    update();
    el.addEventListener('scroll', update, { passive: true });
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => {
      el.removeEventListener('scroll', update);
      observer.disconnect();
    };
  }, [detached, stationRows.length]);

  // Every row registers its DOM node here (cheap -- just a ref write) so
  // that when a row starts a sneak-in flash, we can check whether it's
  // actually visible in the current scroll position. See sneakInHighlight.ts.
  const rowElRefs = useRef<Map<number, HTMLTableRowElement>>(new Map());
  const offscreenArrival = useOffscreenArrivalIndicator(containerRef, rowElRefs, highlightedCheckInIds);

  // Outer container styling differs by placement. Attached: hidden on mobile
  // (CheckInMobileList shows instead) with a fully-rounded border. Detached:
  // always visible, fills the floating window, top-rounded border only. Both
  // preserve the exact styling each placement had before unification.
  //
  // Split into an outer non-scrolling wrapper (owns the flex sizing plus
  // `position: relative`) and the inner scrolling TableContainer, so the
  // off-screen arrival arrow can be a sibling of the scroll container rather
  // than a descendant of it -- an absolutely positioned child of the scroll
  // container itself scrolls away with the table content instead of staying
  // pinned to the visible edge.
  const wrapperSx = detached
    ? { position: 'relative' as const, flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' as const }
    : { position: 'relative' as const, flex: { xs: 'none', md: 1 }, minHeight: 0, display: { xs: 'none', md: 'flex' }, flexDirection: 'column' as const };
  const containerSx = detached
    ? {
        flex: 1,
        overflow: 'auto',
        minHeight: 0,
        border: 1,
        borderColor: 'divider',
        borderRadius: '4px 4px 0 0',
        '&::-webkit-scrollbar': { width: 8, height: 8 },
        '&::-webkit-scrollbar-track': { backgroundColor: (thm: any) => thm.palette.mode === 'dark' ? 'rgba(255,255,255,0.05)' : 'rgba(0,0,0,0.05)' },
        '&::-webkit-scrollbar-thumb': { backgroundColor: (thm: any) => thm.palette.mode === 'dark' ? 'rgba(255,255,255,0.2)' : 'rgba(0,0,0,0.2)', borderRadius: 4 },
      }
    : {
        flex: 1,
        overflow: 'auto',
        border: 1,
        borderColor: 'divider',
        borderRadius: '4px',
        minHeight: 0,
        '&::-webkit-scrollbar': { width: 8, height: 8 },
        '&::-webkit-scrollbar-track': { backgroundColor: (theme: any) => theme.palette.mode === 'dark' ? 'rgba(255,255,255,0.05)' : 'rgba(0,0,0,0.05)' },
        '&::-webkit-scrollbar-thumb': { backgroundColor: (theme: any) => theme.palette.mode === 'dark' ? 'rgba(255,255,255,0.2)' : 'rgba(0,0,0,0.2)', borderRadius: 4, '&:hover': { backgroundColor: (theme: any) => theme.palette.mode === 'dark' ? 'rgba(255,255,255,0.3)' : 'rgba(0,0,0,0.3)' } },
      };
  return (
            <Box sx={wrapperSx}>
              {/* ========== SNEAK-IN OFF-SCREEN ARROW ========== */}
              {/* Says "a new check-in just landed outside the visible area"
                  and scrolls it into view on click. See sneakInHighlight.ts. */}
              <OffscreenArrivalArrow
                visible={offscreenArrival.visible}
                direction={offscreenArrival.direction}
                onClick={offscreenArrival.onClick}
              />
              <TableContainer ref={containerRef} sx={containerSx}>
                {/* ========== CHECK-IN LIST TABLE 1: Desktop Inline (attached) ========== */}
                {/* This table displays when check-in list is NOT detached, on medium+ screens */}
                <Table size="small" sx={{ borderCollapse: 'collapse' }}>
                  <TableHead sx={{ position: 'sticky', top: 0, backgroundColor: 'background.default', zIndex: 1 }}>
                    <TableRow>
                      <TableCell sx={{ whiteSpace: 'nowrap' }}>#</TableCell>
                      <TableCell sx={{ whiteSpace: 'nowrap' }}>Status</TableCell>
                      <TableCell sx={{ whiteSpace: 'nowrap' }}>Callsign *</TableCell>
                      {net?.field_config?.name?.enabled && <TableCell sx={{ whiteSpace: 'nowrap' }}>{fieldLabel(fieldDefinitions, 'name')} {net.field_config.name.required && '*'}</TableCell>}
                      {showSite && <TableCell sx={{ whiteSpace: 'nowrap' }}>Site</TableCell>}
                      {net?.field_config?.location?.enabled && <TableCell sx={{ whiteSpace: 'nowrap' }}>{fieldLabel(fieldDefinitions, 'location')} {net.field_config.location.required && '*'}</TableCell>}
                      {/* Spotter # through Notes, as the net has them on (utils/checkInFields.ts) */}
                      {detailFields.map((field) => (
                        <TableCell key={field} sx={{ whiteSpace: 'nowrap' }}>{fieldLabel(fieldDefinitions, field)} {isFieldRequired(field) && '*'}</TableCell>
                      ))}
                      {/* Custom fields */}
                      {getEnabledCustomFields().map((field) => (
                        <TableCell key={field.name} sx={{ whiteSpace: 'nowrap' }}>
                          {field.label} {isFieldRequired(field.name) && '*'}
                        </TableCell>
                      ))}
                      {net?.topic_of_week_enabled && (
                        <TableCell sx={{ whiteSpace: 'nowrap' }}>
                          <Tooltip title={net.topic_of_week_prompt ? `Topic of the Week: ${net.topic_of_week_prompt}` : 'No topic set yet'}>
                            <span>Topic</span>
                          </Tooltip>
                        </TableCell>
                      )}
                      {net?.poll_enabled && (
                        <TableCell sx={{ whiteSpace: 'nowrap' }}>
                          <Tooltip title={net.poll_question ? `Poll: ${net.poll_question}` : 'No poll set yet'}>
                            <span>Poll</span>
                          </Tooltip>
                        </TableCell>
                      )}
                      {showRelayedBy && <TableCell sx={{ whiteSpace: 'nowrap' }}>{fieldLabel(fieldDefinitions, 'relayed_by')}</TableCell>}
                      <TableCell sx={{ whiteSpace: 'nowrap' }}>Time</TableCell>
                      <TableCell
                        sx={{
                          whiteSpace: 'nowrap',
                          p: 0.5,
                          position: 'sticky',
                          right: 0,
                          zIndex: 2,
                          backgroundColor: 'background.default',
                          boxShadow: stickyShadow,
                        }}
                      >
                        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 0.25 }}>
                          {canManage ? <Box component="span">Actions</Box> : <Box component="span" />}
                          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.25 }}>
                            {!detached && (
                              <>
                                <IconButton
                                  size="small"
                                  onClick={handleDetachCheckInList}
                                  title="Detach to floating window"
                                  sx={{ p: 0.25 }}
                                >
                                  <PictureInPictureAltIcon sx={{ fontSize: 14 }} />
                                </IconButton>
                                {handlePopOutCheckInList && (
                                  <IconButton
                                    size="small"
                                    onClick={handlePopOutCheckInList}
                                    title="Open in new window"
                                    sx={{ p: 0.25 }}
                                  >
                                    <OpenInNewIcon sx={{ fontSize: 14 }} />
                                  </IconButton>
                                )}
                              </>
                            )}
                          </Box>
                        </Box>
                      </TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                  {/* Existing check-ins: one row per station per place */}
                  {stationRows.map((group, index) => {
                    // The station's newest check-in here: its status, fields and actions
                    const checkIn = group.row;
                    const showRevision = (net.status === 'closed' || net.status === 'archived') && (net.log_revision || 0) > 0;
                    const timelineOpen = openTimelines.has(group.key);
                    // Check if this station is available on the active frequency
                    const isOnActiveFrequency = net.active_frequency_id &&
                      (group.worked.includes(net.active_frequency_id) || group.listed.includes(net.active_frequency_id));
                    // Get NCS color if this user is an NCS
                    const ncsColor = getNcsColor(checkIn);
                    const isNcsUser = ncsRoles.some((r: any) => roleMatchesCheckIn(r, checkIn));
                    
                    // Calculate column count for frequency chip row colspan
                    const hasFrequencyChips = net.frequencies && net.frequencies.length > 1 && (group.worked.length + group.listed.length > 0 || (showRevision && removedChannels(group.rows).length > 0));
                    // The timeline row follows when it's open
                    const hasSubRow = hasFrequencyChips || timelineOpen;
                    const rowSlots = actionSlotsFor(checkIn);
                    let columnCount = 5; // #, Status, Callsign, Time, Actions (merged with pop-out icon column)
                    if (net?.field_config?.name?.enabled) columnCount++;
                    if (showSite) columnCount++;
                    if (net?.field_config?.location?.enabled) columnCount++;
                    columnCount += detailFields.length;
                    columnCount += getEnabledCustomFields().length;
                    if (showRelayedBy) columnCount++;
                    
                    // Check if this row is being inline edited
                    const isInlineEditing = inlineEditingId === checkIn.id;
                    
                    // Row background reflects status/role state (active speaker, checked-out,
                    // away, NCS coloring, active-frequency highlight). Extracted to a resolved
                    // (non-function) value so the sticky Actions/utility cells can layer it
                    // explicitly over an opaque backdrop below — see stickyCellSx.
                    const rowBgColor = checkIn.id === activeSpeakerId
                      ? (isDarkMode ? theme.palette.success.dark : theme.palette.success.light)
                      : checkIn.status === 'checked_out'
                      ? theme.palette.action.disabledBackground
                      : checkIn.status === 'away'
                      ? (isDarkMode ? 'rgba(255, 193, 7, 0.18)' : 'rgba(255, 193, 7, 0.22)')
                      : checkIn.status === 'in_person'
                      ? inPersonRowTint(isDarkMode)
                      : isNcsUser && ncsColor ? ncsColor.bg
                      : isOnActiveFrequency
                      ? (isDarkMode ? 'rgba(25, 118, 210, 0.15)' : 'rgba(25, 118, 210, 0.08)')
                      : 'transparent';
                    // Most row tints (NCS color, away, active-frequency, disabled) are
                    // semi-transparent rgba() values, meant to blend over the table's plain
                    // background. Setting one directly as a sticky cell's background still
                    // lets the column scrolling underneath show through the alpha gap. Paint
                    // an opaque backdrop first, then layer the (possibly transparent) tint on
                    // top as a background-image gradient — gradients paint over background-
                    // color within the same element, so the tint blends against the opaque
                    // backdrop instead of whatever is scrolled behind it.
                    const stickyCellSx = {
                      backgroundColor: 'background.default',
                      backgroundImage: rowBgColor !== 'transparent' ? `linear-gradient(${rowBgColor}, ${rowBgColor})` : 'none',
                    };

                    const isSneakInHighlighted = !!highlightedCheckInIds?.has(checkIn.id);

                    // The rows under this one (frequency chips, or their editor): same
                    // color and fading as the row above, so the two read as one check-in.
                    const subRowSx = {
                      backgroundColor: rowBgColor,
                      opacity: checkIn.status === 'checked_out' ? 0.6 : 1,
                      ...(showRevision && checkIn.deleted ? { '& td': { textDecoration: 'line-through' } } : {}),
                      // Add left border for NCS users
                      ...(isNcsUser && ncsColor && checkIn.status !== 'checked_out' && {
                        borderLeft: `3px solid ${ncsColor.border}`,
                      }),
                    };
                    const editFrequencies = isInlineEditing && net.frequencies?.length > 1 && checkIn.status !== 'in_person';

                    return (
                    <React.Fragment key={group.key}>
                    <TableRow
                      ref={(el: HTMLTableRowElement | null) => {
                        if (isInlineEditing && inlineEditRowRef && typeof inlineEditRowRef !== 'function') {
                          (inlineEditRowRef as { current: HTMLTableRowElement | null }).current = el;
                        }
                        if (el) rowElRefs.current.set(checkIn.id, el);
                        else rowElRefs.current.delete(checkIn.id);
                      }}
                      onClick={(e) => {
                        // Don't start editing if clicking on interactive elements
                        const target = e.target as HTMLElement;
                        if (target.closest('button, select, input, .MuiSelect-root, .MuiIconButton-root')) return;
                        // Don't start editing if already editing this row
                        if (isInlineEditing) return;
                        // Determine which field was clicked based on the cell's data-field attribute
                        const cell = target.closest('td[data-field]') as HTMLElement | null;
                        const focusField = cell?.dataset.field || 'callsign';
                        // Start inline editing
                        if (!checkIn.deleted && canManageCheckIns && checkIn.status !== 'checked_out') {
                          handleStartInlineEdit(checkIn, focusField);
                        }
                      }}
                      sx={{
                        backgroundColor: rowBgColor,
                        opacity: checkIn.status === 'checked_out' ? 0.6 : 1,
                  ...(showRevision && checkIn.deleted ? { '& td': { textDecoration: 'line-through' } } : {}),
                        border: checkIn.id === activeSpeakerId ? 2 : 0,
                        borderColor: checkIn.id === activeSpeakerId ? 'success.main' : 'transparent',
                        // Add left border for NCS users
                        ...(isNcsUser && ncsColor && checkIn.status !== 'checked_out' && {
                          borderLeft: `3px solid ${ncsColor.border}`,
                        }),
                        // Cursor pointer when row is editable
                        cursor: canManageCheckIns && checkIn.status !== 'checked_out' && !isInlineEditing ? 'pointer' : 'default',
                        // Highlight row being edited
                        ...(isInlineEditing && {
                          outline: '2px solid',
                          outlineColor: 'primary.main',
                        }),
                        // A station checked itself in without staff typing it in --
                        // single-shot fade to catch the eye, then settle back to
                        // rowBgColor. See sneakInHighlight.ts.
                        ...(isSneakInHighlighted && {
                          animation: `${sneakInFade} ${SNEAK_IN_HIGHLIGHT_MS}ms ease-out`,
                        }),
                        '& td, & th': {
                          ...(checkIn.id === activeSpeakerId ? { fontWeight: 'bold' } : {}),
                          verticalAlign: 'middle',
                          whiteSpace: 'nowrap',
                          // Remove bottom border and padding if frequency chips row follows
                          ...(hasSubRow ? { border: 0, paddingBottom: 0 } : {}),
                        }
                      }}
                    >
                      <TableCell sx={{ width: 35 }} onClick={group.rows.length > 1 ? (e) => e.stopPropagation() : undefined}>
                        <Box sx={{ display: 'flex', alignItems: 'center' }}>
                          {liveRowNumbers(stationRows)[index] ?? ''}
                          {/* Shows when the station has checked in more than once here */}
                          {group.rows.length > 1 && (
                            <IconButton
                              size="small"
                              onClick={() => toggleTimeline(group.key)}
                              title={timelineOpen ? 'Hide timeline' : `Show all ${group.rows.length} check-ins here`}
                              sx={{ p: 0.25 }}
                            >
                              {timelineOpen ? <ExpandLessIcon sx={{ fontSize: 16 }} /> : <ExpandMoreIcon sx={{ fontSize: 16 }} />}
                            </IconButton>
                          )}
                        </Box>
                      </TableCell>
                      <TableCell sx={{ width: 75 }} onClick={(e) => e.stopPropagation()}>
                        <RevisionOriginal row={checkIn} path={['status']} enabled={showRevision} format={getStatusLabel} />
                  {/* Also editable on a closed/archived net: a backfilled import or a
                            misattributed NCS/Logger role still needs correcting after the fact,
                            same reasoning as the Edit net and Roles toolbar actions. */}
                        {(net.status === 'active' || net.status === 'lobby' || net.status === 'closed' || net.status === 'archived') && !checkIn.deleted && checkIn.status !== 'checked_out' && (canManageCheckIns || checkIn.user_id === user?.id) ? (() => {
                          // Calculate value once

                          // Ensure selectValue matches MenuItem values exactly
                          // Determine selectValue: show role if present, else status
                          const userRole = findCheckInRole(netRoles, checkIn);
                          let selectValue = checkIn.status.toLowerCase();
                          // The role only takes over the control's value while the station
                          // is in the default checked-in state, mirroring getStatusIcon's
                          // rule -- otherwise setting a status on a station that holds a
                          // role leaves the control showing the role, so the change the
                          // operator just made appears not to have happened.
                          if (selectValue === 'checked_in' && userRole && ['ncs', 'logger'].includes(userRole.role.toLowerCase())) {
                            selectValue = userRole.role.toLowerCase();
                          }
                          // Only allow lowercase values for Select and MenuItem
                          if (!STATUS_SELECT_VALUES.includes(selectValue)) {
                            selectValue = 'checked_in';
                          }

                          return (
                            <Tooltip title={getStatusTooltip(checkIn.status, checkIn)} placement="right" arrow>
                              <Select
                                size="small"
                                value={selectValue}
                                onChange={(e) => {
                                  // handleStatusChange already refreshes whatever the
                                  // change actually touched (roles only on the role
                                  // branch, the row itself either way). Re-awaiting a
                                  // second roles+check-ins pair here doubled the
                                  // round trips before the control could repaint, so
                                  // the operator watched the old icon for the whole
                                  // trip and concluded the change hadn't taken.
                                  handleStatusChange(checkIn.id, e.target.value);
                                }}
                                sx={{ minWidth: 50 }}
                                MenuProps={{
                                  ...STATUS_SELECT_MENU_PROPS,
                                  disableAutoFocusItem: false,
                                  autoFocus: true,
                                }}
                                renderValue={(v) => v === 'ncs' ? getNcsIcon(checkIn) : v === 'logger' ? '📋' : getStatusIcon(v as string, checkIn)}
                              >
                                {/* Always render the current value as an option to prevent MUI errors.
                                    Each option shows icon + text label so new NCS users can pick the
                                    correct status without memorizing the icon legend. */}
                                {((canManageCheckIns || selectValue === 'ncs') && <MenuItem value="ncs">{getNcsIcon(checkIn)}  {getStatusLabel('ncs')}</MenuItem>)}
                                {((canManageCheckIns || selectValue === 'logger') && <MenuItem value="logger">📋  {getStatusLabel('logger')}</MenuItem>)}
                                <MenuItem value="checked_in">{checkIn.is_recheck ? '🔄' : '✅'}  {checkIn.is_recheck ? 'Re-check' : getStatusLabel('checked_in')}</MenuItem>
                                <MenuItem value="listening">👂  {getStatusLabel('listening')}</MenuItem>
                                <MenuItem value="relay">📡  {getStatusLabel('relay')}</MenuItem>
                                <MenuItem value="away">⏸️  {getStatusLabel('away')}</MenuItem>
                                <MenuItem value="has_traffic">🚨  {getStatusLabel('has_traffic')}</MenuItem>
                                <MenuItem value="announcements">📢  {getStatusLabel('announcements')}</MenuItem>
                                <MenuItem value="mobile">🚗  {getStatusLabel('mobile')}</MenuItem>
                                <MenuItem value="in_person">🧍  {getStatusLabel('in_person')}</MenuItem>
                                {(canManageCheckIns || checkIn.user_id === user?.id) && <MenuItem value="checked_out">👋  {getStatusLabel('checked_out')}</MenuItem>}
                              </Select>
                            </Tooltip>
                          );
                        })() : (
                          <Tooltip title={getStatusTooltip(checkIn.status, checkIn)} placement="right" arrow>
                            <span style={{ cursor: 'help' }}>{getStatusIcon(checkIn.status, checkIn)}</span>
                          </Tooltip>
                        )}
                      </TableCell>
                      {/* Callsign cell - inline editable */}
                      <TableCell data-field="callsign" sx={{ width: 140 }}>
                        {isInlineEditing ? (
                          <TextField
                            size="small"
                            value={inlineEditValues.callsign || ''}
                            onChange={(e) => handleInlineFieldChange('callsign', e.target.value.toUpperCase())}
                            onKeyDown={handleInlineKeyDown}
                            onBlur={handleInlineBlur}
                            autoFocus={inlineEditFocusField === 'callsign'}
                            inputProps={{ style: { textTransform: 'uppercase', padding: '4px 8px' } }}
                            sx={{ width: '100%' }}
                          />
                        ) : (
                          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
                            {/* Avatar: opens the station's profile for everyone,
                                staff included. stopPropagation keeps the row's
                                onClick from starting inline edit; staff click the
                                callsign beside it to correct it. */}
                            <Box
                              onClick={(e) => {
                                e.stopPropagation();
                                if (checkIn.user_id) setProfileUserId(checkIn.user_id);
                                else onShowGuestProfile?.(checkIn.callsign);
                              }}
                              sx={{ cursor: 'pointer', display: 'inline-flex' }}
                            >
                              <UserAvatar
                                avatarUrl={checkIn.avatar_url}
                                callsign={checkIn.callsign}
                                name={checkIn.name}
                                size={24}
                                hasProfile={!!checkIn.user_id}
                              isOnline={!!(checkIn.user_id && onlineUserIds.includes(checkIn.user_id))}
                              />
                            </Box>
                            <Box
                              onClick={() => {
                                // Staff click the callsign to correct it (row onClick
                                // above starts inline edit) -- don't also open a popup.
                                if (canManageCheckIns) return;
                                if (checkIn.user_id) setProfileUserId(checkIn.user_id);
                                else onShowGuestProfile?.(checkIn.callsign);
                              }}
                              sx={{ fontWeight: 500, cursor: !canManageCheckIns ? 'pointer' : 'default' }}
                            >
                              <RevisionOriginal row={checkIn} path={['callsign']} enabled={showRevision} />{checkIn.callsign}<EarlierCorrections group={group} preferUtc={user?.prefer_utc || false} enabled={showRevision} site={(id) => placeChoiceLabel(`site:${id}`, sites)} frequency={(id) => { const item = net.frequencies?.find((f: any) => f.id === id); return item ? formatFrequencyDisplay(item) : String(id); }} />
                            </Box>
                            {checkIn.relayed_by && (
                              <Tooltip title={`Relayed by ${checkIn.relayed_by}`} arrow>
                                <span style={{ cursor: 'help' }}>📡</span>
                              </Tooltip>
                            )}
                            {/* Raised hand: read-only, visible to every viewer */}
                            <HandRaisedIndicator handRaised={checkIn.hand_raised} status={checkIn.status} />
                            {/* Authenticated net: identity padlock. Visible to everyone;
                                clickable (opens IdentityVerifyDialog) only for NCS/Logger
                                on a station with MFA enrolled. */}
                            {net?.authenticated && (
                              canManageCheckIns && checkIn.user_id ? (
                                <Tooltip
                                  title={
                                    !checkIn.identity_verifiable
                                      ? `${checkIn.callsign} has not set up two-factor authentication`
                                      : checkIn.identity_verified
                                        ? 'Identity verified — click to re-check'
                                        : 'Identity not verified — click to check TOTP code'
                                  }
                                  arrow
                                >
                                  <span>
                                    <IconButton
                                      size="small"
                                      sx={{ p: 0.25 }}
                                      disabled={!checkIn.identity_verifiable}
                                      onClick={() => onOpenIdentityVerify?.(checkIn)}
                                      color={checkIn.identity_verified ? 'success' : 'default'}
                                    >
                                      {checkIn.identity_verified
                                        ? <LockIcon fontSize="small" />
                                        : <LockOpenIcon fontSize="small" />}
                                    </IconButton>
                                  </span>
                                </Tooltip>
                              ) : (
                                <Tooltip
                                  title={checkIn.identity_verified ? 'Identity verified' : 'Identity not verified'}
                                  arrow
                                >
                                  <span style={{ display: 'inline-flex', cursor: 'help', opacity: 0.7 }}>
                                    {checkIn.identity_verified
                                      ? <LockIcon fontSize="small" color="success" />
                                      : <LockOpenIcon fontSize="small" />}
                                  </span>
                                </Tooltip>
                              )
                            )}
                          </Box>
                        )}
                        {/* Shows to people who can fix it, on a long stay nobody answered for */}
                        {group.rows.some((r) => unconfirmedCheckInIds?.has(r.id)) && <StayNotConfirmed onOpen={onFixCheckOuts} />}
                      </TableCell>
                      {/* Name cell - inline editable */}
                      {net?.field_config?.name?.enabled && (
                        <TableCell data-field="name">
                          {isInlineEditing ? (
                            <Tooltip title={looksLikeEmailOrUrl(inlineEditValues.name || '') ? NAME_FIELD_EMAIL_WARNING : ''} open={looksLikeEmailOrUrl(inlineEditValues.name || '')} placement="top" arrow>
                              <TextField
                                size="small"
                                value={inlineEditValues.name || ''}
                                onChange={(e) => handleInlineFieldChange('name', e.target.value)}
                                helperText={hamDbNote('name', inlineEditValues, inlineEditValues.lookup_filled)}
                                onKeyDown={handleInlineKeyDown}
                                onBlur={handleInlineBlur}
                                autoFocus={inlineEditFocusField === 'name'}
                                error={looksLikeEmailOrUrl(inlineEditValues.name || '')}
                                inputProps={{ style: { padding: '4px 8px' } }}
                                sx={{ width: '100%' }}
                              />
                            </Tooltip>
                          ) : <><RevisionOriginal row={checkIn} path={['name']} enabled={showRevision} />{checkIn.name}</>}
                        </TableCell>
                      )}
                      {/* Site cell - inline editable (nets with sites only) */}
                      {showSite && (
                        <TableCell data-field="site" sx={{ minWidth: isInlineEditing ? 150 : undefined }}>
                          {isInlineEditing && onInlineValuesChange ? (
                            <SiteField
                              sites={sites}
                              form={inlineEditValues}
                              setForm={onInlineValuesChange}
                              compact
                              textFieldProps={{
                                size: 'small',
                                placeholder: 'Site',
                                autoFocus: inlineEditFocusField === 'site',
                                onBlur: handleInlineBlur,
                                // Enter saves and Escape cancels, like every other cell, except
                                // while the list is open: then Enter picks a site and Escape
                                // closes the list (the list marks those keys handled).
                                onKeyDown: (e) => { if (!e.defaultPrevented) handleInlineKeyDown(e); },
                                inputProps: { style: { padding: '4px 8px' } },
                                fullWidth: true,
                              }}
                            />
                          ) : (() => {
                            const choice = placeChoice(checkIn);
                            return <><RevisionProjected row={checkIn} enabled={showRevision} project={(row) => { const previous = placeChoice(row as any); return previous ? placeChoiceLabel(previous, sites) : ''; }} />{choice ? placeChoiceLabel(choice, sites) : null}</>;
                          })()}
                        </TableCell>
                      )}
                      {/* Location cell - inline editable */}
                      {net?.field_config?.location?.enabled && (
                        <TableCell data-field="location">
                          {isInlineEditing ? (
                            <TextField
                              size="small"
                              value={inlineEditValues.location || ''}
                              onChange={(e) => handleInlineFieldChange('location', e.target.value)}
                              helperText={hamDbNote('location', inlineEditValues, inlineEditValues.lookup_filled)}
                              onKeyDown={handleInlineKeyDown}
                              onBlur={handleInlineBlur}
                              autoFocus={inlineEditFocusField === 'location'}
                              inputProps={{ style: { padding: '4px 8px' } }}
                              sx={{ width: '100%' }}
                            />
                          ) : <><RevisionOriginal row={checkIn} path={['location']} enabled={showRevision} /><RevisionOriginal row={checkIn} path={['grid_square']} enabled={showRevision} /><CheckInLocation location={checkIn.location} gridSquare={checkIn.grid_square} /></>}
                        </TableCell>
                      )}
                      {/* Spotter # through Notes - inline editable */}
                      {detailFields.map((field) => (
                        <TableCell key={field} data-field={field} sx={MULTILINE_FIELDS.has(field) ? undefined : { width: 70 }}>
                          {isInlineEditing ? (
                            <TextField
                              size="small"
                              value={inlineEditValues[field] || ''}
                              onChange={(e) => handleInlineFieldChange(field, e.target.value)}
                              onKeyDown={handleInlineKeyDown}
                              onBlur={handleInlineBlur}
                              autoFocus={inlineEditFocusField === field}
                              inputProps={{ style: { padding: '4px 8px' } }}
                              sx={{ width: '100%' }}
                            />
                          ) : <><RevisionOriginal row={checkIn} path={[field]} enabled={showRevision} />{checkIn[field]}</>}
                        </TableCell>
                      ))}
                      {/* Custom field values - inline editable */}
                      {getEnabledCustomFields().map((field) => (
                        <TableCell key={field.name} data-field={`custom_${field.name}`}>
                          {isInlineEditing ? (
                            field.field_type === 'checkbox' ? (
                              <Checkbox
                                size="small"
                                checked={inlineEditValues.custom_fields?.[field.name] === 'true'}
                                onChange={(e) => handleInlineFieldChange(`custom_${field.name}`, e.target.checked ? 'true' : 'false')}
                                onBlur={handleInlineBlur}
                                autoFocus={inlineEditFocusField === `custom_${field.name}`}
                              />
                            ) : (
                              <TextField
                                size="small"
                                value={inlineEditValues.custom_fields?.[field.name] || ''}
                                onChange={(e) => handleInlineFieldChange(`custom_${field.name}`, e.target.value)}
                                onKeyDown={handleInlineKeyDown}
                                onBlur={handleInlineBlur}
                                autoFocus={inlineEditFocusField === `custom_${field.name}`}
                                inputProps={{ style: { padding: '4px 8px' } }}
                                sx={{ width: '100%' }}
                              />
                            )
                          ) : <><RevisionOriginal row={checkIn} path={['custom_fields', field.name]} enabled={showRevision} format={(value) => field.field_type === 'checkbox' ? (value === 'true' ? 'Yes' : 'No') : value} />{field.field_type === 'checkbox' ? (
                            checkIn.custom_fields?.[field.name] === 'true' ? 'Yes' : 'No'
                          ) : checkIn.custom_fields?.[field.name] || ''}</>}
                        </TableCell>
                      ))}
                      {/* Topic response - inline editable */}
                      {net?.topic_of_week_enabled && (
                        <TableCell data-field="topic_response" sx={{ whiteSpace: 'nowrap' }}>
                          {isInlineEditing ? (
                            <TextField
                              size="small"
                              value={inlineEditValues.topic_response || ''}
                              onChange={(e) => handleInlineFieldChange('topic_response', e.target.value)}
                              onKeyDown={handleInlineKeyDown}
                              onBlur={handleInlineBlur}
                              autoFocus={inlineEditFocusField === 'topic_response'}
                              inputProps={{ style: { padding: '4px 8px' } }}
                              sx={{ width: '100%' }}
                            />
                          ) : <><RevisionOriginal row={checkIn} path={['topic_response']} enabled={showRevision} />{checkIn.topic_response || ''}</>}
                        </TableCell>
                      )}
                      {/* Poll response - inline editable */}
                      {net?.poll_enabled && (
                        <TableCell data-field="poll_response" sx={{ whiteSpace: 'nowrap' }}>
                          {isInlineEditing ? (
                            <TextField
                              size="small"
                              value={inlineEditValues.poll_response || ''}
                              onChange={(e) => handleInlineFieldChange('poll_response', e.target.value)}
                              onKeyDown={handleInlineKeyDown}
                              onBlur={handleInlineBlur}
                              autoFocus={inlineEditFocusField === 'poll_response'}
                              inputProps={{ style: { padding: '4px 8px' } }}
                              sx={{ width: '100%' }}
                            />
                          ) : <><RevisionOriginal row={checkIn} path={['poll_response']} enabled={showRevision} />{checkIn.poll_response || ''}</>}
                        </TableCell>
                      )}
                      {/* Relayed By - inline editable */}
                      {showRelayedBy && (
                        <TableCell data-field="relayed_by" sx={{ width: 80 }}>
                          {isInlineEditing ? (
                            <TextField
                              size="small"
                              value={inlineEditValues.relayed_by || ''}
                              onChange={(e) => handleInlineFieldChange('relayed_by', e.target.value.toUpperCase())}
                              onKeyDown={handleInlineKeyDown}
                              onBlur={handleInlineBlur}
                              autoFocus={inlineEditFocusField === 'relayed_by'}
                              inputProps={{ style: { textTransform: 'uppercase', padding: '4px 8px' } }}
                              sx={{ width: '100%' }}
                            />
                          ) : <><RevisionOriginal row={checkIn} path={['relayed_by']} enabled={showRevision} />{checkIn.relayed_by || ''}</>}
                        </TableCell>
                      )}
                      <TableCell sx={{ whiteSpace: 'nowrap' }}>
                        <RevisionProjected row={checkIn} enabled={showRevision} project={(row) => checkInTimeText(row as any, (at) => formatTimeWithDate(at, user?.prefer_utc || false, net?.started_at))} />{checkInTimeText(checkIn, (at) => formatTimeWithDate(at, user?.prefer_utc || false, net?.started_at))}
                      </TableCell>
                      {/* Actions column - hand raise, active speaker and delete. Always
                          rendered (matching the header's always-present merged cell) so
                          table columns stay aligned even on a row where neither canManage
                          nor "own check-in" applies; the cell is simply empty then. */}
                      <TableCell
                        sx={{
                          position: 'sticky',
                          right: 0,
                          zIndex: 1,
                          ...stickyCellSx,
                          boxShadow: stickyShadow,
                        }}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <Box sx={{ display: 'flex', alignItems: 'center' }}>
                        {tableSlots.map((slot) => {
                          const button = slot === 'edit' ? (
                            <IconButton
                              size="small"
                              onClick={() => onEditOwnCheckIn?.(checkIn.id)}
                              color="primary"
                              title="Edit your check-in"
                            >
                              <EditNoteIcon fontSize="small" />
                            </IconButton>
                          ) : slot === 'away' ? (
                            <IconButton
                              size="small"
                              onClick={() => handleStatusChange(checkIn.id, checkIn.status === 'away' ? 'checked_in' : 'away')}
                              color={checkIn.status === 'away' ? 'warning' : 'default'}
                              title={checkIn.status === 'away' ? 'Return from break' : 'Step away'}
                              sx={{ opacity: checkIn.status === 'away' ? 1 : 0.4 }}
                            >
                              <PauseCircleOutlineIcon fontSize="small" />
                            </IconButton>
                          ) : slot === 'hand' ? (
                            <IconButton
                              size="small"
                              onClick={() => handleToggleHand(checkIn.id)}
                              color={checkIn.hand_raised ? 'warning' : 'default'}
                              title={checkIn.hand_raised ? 'Lower hand' : 'Raise hand'}
                              sx={{ opacity: checkIn.hand_raised ? 1 : 0.4 }}
                            >
                              <PanToolIcon fontSize="small" />
                            </IconButton>
                          ) : slot === 'speaker' ? (
                            <IconButton
                              size="small"
                              onClick={() => handleSetActiveSpeaker(checkIn.id)}
                              color={checkIn.id === activeSpeakerId ? 'primary' : 'default'}
                              title="Mark as active speaker"
                              sx={{ width: 30, height: 30, fontSize: '1rem' }}
                            >
                              🗣️
                            </IconButton>
                          ) : slot === 'delete' ? (
                            <IconButton
                              size="small"
                              onClick={() => handleDeleteCheckIn(checkIn.id, group.rows.map((r) => r.id))}
                              title={group.rows.length > 1 ? `Delete all ${group.rows.length} check-ins here` : 'Delete check-in'}
                            >
                              <DeleteIcon fontSize="small" />
                            </IconButton>
                          ) : (
                            <IconButton
                              size="small"
                              onClick={() => onOpenCanHearDialog(checkIn.id)}
                              color={group.rows.some((r) => canHearReporterCheckInIds.includes(r.id)) ? 'info' : 'default'}
                              title="Who can this station hear?"
                              sx={{ opacity: group.rows.some((r) => canHearReporterCheckInIds.includes(r.id)) ? 1 : 0.4 }}
                            >
                              <HearingIcon fontSize="small" />
                            </IconButton>
                          );
                          // This row doesn't get the button: hold its 30px slot
                          return !checkIn.deleted && rowSlots[slot]
                            ? <React.Fragment key={slot}>{button}</React.Fragment>
                            : <Box key={slot} aria-hidden sx={{ width: 30, height: 30, flexShrink: 0 }} />;
                        })}
                        </Box>
                      </TableCell>
                    </TableRow>
                    {/* ========== FREQUENCY EDIT ROW: inline edit, multi-frequency nets ========== */}
                    {/* Replaces the chips row below while this row is being edited, so net
                        control can fix a frequency missed at check-in. Not for an In person
                        station, which has no radio. data-inline-edit-row keeps focus here
                        from counting as leaving the row (checkInActions.ts::handleInlineBlur). */}
                    {editFrequencies && (
                      <TableRow data-inline-edit-row sx={subRowSx}>
                        <TableCell colSpan={columnCount - 1} sx={{ pt: 1.5, pb: 1, borderBottom: 1, borderColor: 'divider' }}>
                          <Box sx={{ display: 'inline-flex', gap: 1, flexWrap: 'wrap', ml: 4 }}>
                            <Autocomplete
                              size="small"
                              options={net.frequencies}
                              value={net.frequencies.find((f: any) => f.id === inlineEditValues.frequency_id) ?? null}
                              onChange={(_e, f: any) => {
                                handleInlineFieldChange('frequency_id', f ? f.id : null);
                                // The frequency checked in on is one the station can be reached on
                                const reachable: number[] = inlineEditValues.available_frequency_ids || [];
                                if (f && !reachable.includes(f.id)) handleInlineFieldChange('available_frequency_ids', [...reachable, f.id]);
                              }}
                              getOptionLabel={(f: any) => formatFrequencyDisplay(f)}
                              isOptionEqualToValue={(a: any, b: any) => a.id === b.id}
                              onBlur={handleInlineBlur}
                              sx={{ width: 220 }}
                              renderInput={(params) => <TextField {...params} label="Checked in on" />}
                            />
                            <Autocomplete
                              multiple
                              size="small"
                              options={net.frequencies}
                              value={net.frequencies.filter((f: any) => (inlineEditValues.available_frequency_ids || []).includes(f.id))}
                              onChange={(_e, fs: any[]) => handleInlineFieldChange('available_frequency_ids', fs.map(f => f.id))}
                              getOptionLabel={(f: any) => formatFrequencyDisplay(f)}
                              isOptionEqualToValue={(a: any, b: any) => a.id === b.id}
                              onBlur={handleInlineBlur}
                              sx={{ width: 360 }}
                              renderInput={(params) => <TextField {...params} label="Also reachable on" />}
                            />
                          </Box>
                        </TableCell>
                        <TableCell sx={{ position: 'sticky', right: 0, zIndex: 1, ...stickyCellSx, boxShadow: stickyShadow, pt: 0, pb: 0.5, borderBottom: 1, borderColor: 'divider' }} />
                      </TableRow>
                    )}
                    {/* Frequency chips row - only show if net has multiple frequencies */}
                    {hasFrequencyChips && !editFrequencies && (
                      <TableRow sx={subRowSx}>
                        {/* One column short: the row's own Actions cell closes it below. */}
                        <TableCell colSpan={columnCount - 1} sx={{ pt: 0, pb: 0.5, ...(timelineOpen ? { border: 0 } : { borderBottom: 1, borderColor: 'divider' }) }}>
                          <Box sx={{ pl: 4 }}>
                            <StationChannels
                              showRevision={showRevision}
                              group={group}
                              frequencies={net.frequencies}
                              formatFrequencyDisplay={formatFrequencyDisplay}
                              getNcsColorForFrequency={getNcsColorForFrequency}
                              preferUtc={user?.prefer_utc || false}
                              netStartedAt={net?.started_at}
                              onMark={checkIn.deleted ? undefined : markChannel}
                            />
                          </Box>
                        </TableCell>
                        {/* The frozen Actions column continues under the buttons, painted
                            exactly like the cell above. One cell stretched over both rows
                            was drawn in two shades on a faded row: the faded chips row is
                            its own layer and painted over the stretched cell's lower half. */}
                        <TableCell sx={{ position: 'sticky', right: 0, zIndex: 1, ...stickyCellSx, boxShadow: stickyShadow, pt: 0, pb: 0.5, ...(timelineOpen ? { border: 0 } : { borderBottom: 1, borderColor: 'divider' }) }} />
                      </TableRow>
                    )}
                    {/* ========== STATION TIMELINE: every check-in here, when opened ========== */}
                    {timelineOpen && (
                      <TableRow sx={subRowSx}>
                        <TableCell colSpan={columnCount - 1} sx={{ pt: 0.5, pb: 1, borderBottom: 1, borderColor: 'divider' }}>
                          <Box sx={{ pl: 4 }}>
                            <StationTimeline
                              group={group}
                              frequencies={net.frequencies || []}
                              formatFrequencyDisplay={formatFrequencyDisplay}
                              getStatusLabel={getStatusLabel}
                              preferUtc={user?.prefer_utc || false}
                              netStartedAt={net?.started_at}
                              unconfirmedCheckInIds={unconfirmedCheckInIds}
                              onDelete={canManage && !checkIn.deleted ? (id) => handleDeleteCheckIn(id) : undefined}
                            />
                          </Box>
                        </TableCell>
                        <TableCell sx={{ position: 'sticky', right: 0, zIndex: 1, ...stickyCellSx, boxShadow: stickyShadow, pt: 0, pb: 0.5, borderBottom: 1, borderColor: 'divider' }} />
                      </TableRow>
                    )}
                    </React.Fragment>
                  )})}
                </TableBody>
              </Table>
              </TableContainer>
            </Box>
  );
};

export default CheckInTable;
