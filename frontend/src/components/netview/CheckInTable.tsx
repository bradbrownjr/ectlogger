import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { fieldLabel, shownDetailFields } from '../../utils/checkInFields';
import { Box, IconButton, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Tooltip } from '@mui/material';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import PictureInPictureAltIcon from '@mui/icons-material/PictureInPictureAlt';
import { useFollowArrivals, useOffscreenArrivalIndicator } from './sneakInHighlight';
import CheckInHeading, { RowNumberHeading } from './CheckInHeading';
import { ListOrder } from '../../hooks/useCheckInListData';
import OffscreenArrivalArrow from './OffscreenArrivalArrow';
import { netHasSites } from './SiteField';
import { StationRow } from '../../utils/stationRows';
import CheckInTableRow, { ACTION_SLOTS, ActionSlot, actionSlotsFor, CheckInRowSharedProps } from './CheckInTableRow';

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

// What each row also needs is in CheckInTableRow.tsx::CheckInRowSharedProps.
interface CheckInTableProps extends CheckInRowSharedProps {
  // The site's field list, for each built-in field's heading (utils/checkInFields.ts::fieldLabel).
  fieldDefinitions?: { name: string; label?: string | null }[];
  // One row per station per place (utils/stationRows.ts), filtered and
  // sorted by the page. Each row's own check-ins are its timeline.
  stationRows: StationRow<any>[];
  listOrder: ListOrder;
  onlineUserIds: number[];
  activeSpeakerId: number | null;
  // When true, render for the popped-out floating window: no mobile-hide media
  // query, floating-window border radius, and no in-header "detach" icon (the
  // FloatingWindow chrome already provides re-attach). Everything else — inline
  // editing, status, actions, coloring — is identical to the attached placement.
  detached?: boolean;
  inlineEditingId: number | null;
  inlineEditValues: any;
  inlineEditFocusField: string | null;
  isFieldRequired: (fieldName: string) => boolean;
  handleDetachCheckInList: () => void;
  handlePopOutCheckInList?: () => void;
  canHearReporterCheckInIds: number[];
  // Check-in ids currently playing the "sneak-in" arrival flash -- see
  // sneakInHighlight.ts. Optional so existing callers aren't forced to wire
  // it up immediately.
  highlightedCheckInIds?: Set<number>;
}

// Actions stays pinned at every width: net control works the list from it. In a
// narrow window the cells tighten, then the buttons stack three across, so the
// column doesn't cover the status or callsign.
const FIT_WHEN_NARROW = {
  '@container (max-width: 560px)': { '& td, & th': { px: 0.5 } },
  '@container (max-width: 440px)': { '& tbody [data-pinned] > div': { flexWrap: 'wrap', width: 90 } },
} as const;

const CheckInTable: React.FC<CheckInTableProps> = ({
  net,
  stationRows,
  listOrder,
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
  sites,
  onInlineValuesChange,
}) => {
  const showSite = netHasSites(sites ?? []);
  // Spotter # through Notes, as the net has them on (utils/checkInFields.ts)
  const detailFields = shownDetailFields(net?.field_config);
  // Frozen (sticky) trailing column: Actions and the hide-duplicates/detach
  // icons share a single pinned column at the right edge so per-row controls
  // stay reachable on wide nets or narrow screens, with no dead space between
  // it and the true right edge.

  // A shadow on the frozen column's left edge signals "there's more to the
  // left" only while that's actually true — it fades out once scrolled all
  // the way to the right, since at that point nothing is hidden behind the
  // frozen column anymore. Re-measured on scroll and on resize (column set
  // changes with net.field_config, so content width can change too).
  const containerRef = useRef<HTMLDivElement>(null);
  const [hasMoreToScroll, setHasMoreToScroll] = useState(false);
  const stickyShadow = hasMoreToScroll ? '-4px 0 6px -4px rgba(0,0,0,0.3)' : 'none';

  // Every button any row has (actionSlotsFor). Kept as the same array while
  // the buttons stay the same, or every row would redraw with the table.
  const slotNames = ACTION_SLOTS.filter((slot) => stationRows.some((group) => actionSlotsFor(group.row, {
    net, user, canManage, canReportCanHear, canEditOwn: !!onEditOwnCheckIn,
  })[slot])).join(' ');
  const tableSlots = useMemo(() => slotNames.split(' ').filter(Boolean) as ActionSlot[], [slotNames]);

  // Which stations have their timeline open, by station key.
  const [openTimelines, setOpenTimelines] = useState<Set<string>>(new Set());
  const toggleTimeline = useCallback((key: string) => setOpenTimelines((prev) => {
    const next = new Set(prev);
    if (next.has(key)) next.delete(key); else next.add(key);
    return next;
  }), []);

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
  const registerRow = useCallback((checkInId: number, el: HTMLTableRowElement | null) => {
    if (el) rowElRefs.current.set(checkInId, el);
    else rowElRefs.current.delete(checkInId);
  }, []);
  const offscreenArrival = useOffscreenArrivalIndicator(containerRef, rowElRefs, highlightedCheckInIds);
  useFollowArrivals(containerRef, { stationRows, listOrder, paused: inlineEditingId !== null });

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
    ? { containerType: 'inline-size', position: 'relative' as const, flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' as const }
    : { containerType: 'inline-size', position: 'relative' as const, flex: { xs: 'none', md: 1 }, minHeight: 0, display: { xs: 'none', md: 'flex' }, flexDirection: 'column' as const };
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
              <TableContainer ref={containerRef} sx={{ ...containerSx, ...FIT_WHEN_NARROW }}>
                {/* ========== CHECK-IN LIST TABLE 1: Desktop Inline (attached) ========== */}
                {/* This table displays when check-in list is NOT detached, on medium+ screens */}
                <Table size="small" sx={{ borderCollapse: 'collapse' }}>
                  {/* Above the rows' pinned Actions cells (zIndex 1), which would otherwise be drawn over it */}
                  <TableHead sx={{ position: 'sticky', top: 0, backgroundColor: 'background.default', zIndex: 2 }}>
                    <TableRow>
                      <RowNumberHeading listOrder={listOrder} />
                      <CheckInHeading field="status" listOrder={listOrder}>Status</CheckInHeading>
                      <CheckInHeading field="callsign" listOrder={listOrder}>Callsign *</CheckInHeading>
                      {net?.field_config?.name?.enabled && <CheckInHeading field="name" listOrder={listOrder}>{fieldLabel(fieldDefinitions, 'name')} {net.field_config.name.required && '*'}</CheckInHeading>}
                      {net?.section_net && <CheckInHeading field="represents" listOrder={listOrder}>For</CheckInHeading>}
                      {showSite && <CheckInHeading field="site" listOrder={listOrder}>Site</CheckInHeading>}
                      {net?.field_config?.location?.enabled && <CheckInHeading field="location" listOrder={listOrder}>{fieldLabel(fieldDefinitions, 'location')} {net.field_config.location.required && '*'}</CheckInHeading>}
                      {/* Spotter # through Notes, as the net has them on (utils/checkInFields.ts) */}
                      {detailFields.map((field) => (
                        <CheckInHeading key={field} field={field} listOrder={listOrder}>{fieldLabel(fieldDefinitions, field)} {isFieldRequired(field) && '*'}</CheckInHeading>
                      ))}
                      {/* Custom fields */}
                      {getEnabledCustomFields().map((field) => (
                        <CheckInHeading key={field.name} field={`custom_${field.name}`} listOrder={listOrder}>
                          {field.label} {isFieldRequired(field.name) && '*'}
                        </CheckInHeading>
                      ))}
                      {net?.topic_of_week_enabled && (
                        <CheckInHeading field="topic_response" listOrder={listOrder}>
                          <Tooltip title={net.topic_of_week_prompt ? `Topic of the Week: ${net.topic_of_week_prompt}` : 'No topic set yet'}>
                            <span>Topic</span>
                          </Tooltip>
                        </CheckInHeading>
                      )}
                      {net?.poll_enabled && (
                        <CheckInHeading field="poll_response" listOrder={listOrder}>
                          <Tooltip title={net.poll_question ? `Poll: ${net.poll_question}` : 'No poll set yet'}>
                            <span>Poll</span>
                          </Tooltip>
                        </CheckInHeading>
                      )}
                      {showRelayedBy && <CheckInHeading field="relayed_by" listOrder={listOrder}>{fieldLabel(fieldDefinitions, 'relayed_by')}</CheckInHeading>}
                      <CheckInHeading field="time" listOrder={listOrder}>Time</CheckInHeading>
                      <TableCell
                        data-pinned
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
                  {stationRows.map((group) => (
                    <CheckInTableRow
                      key={group.key}
                      group={group}
                      rowNumber={listOrder.numbers.get(group.key) ?? null}
                      isActiveSpeaker={group.row.id === activeSpeakerId}
                      isOnline={!!group.row.user_id && onlineUserIds.includes(group.row.user_id)}
                      hasHeardReports={group.rows.some((r) => canHearReporterCheckInIds.includes(r.id))}
                      isSneakInHighlighted={!!highlightedCheckInIds?.has(group.row.id)}
                      timelineOpen={openTimelines.has(group.key)}
                      toggleTimeline={toggleTimeline}
                      tableSlots={tableSlots}
                      stickyShadow={stickyShadow}
                      registerRow={registerRow}
                      isInlineEditing={inlineEditingId === group.row.id}
                      inlineEditValues={inlineEditingId === group.row.id ? inlineEditValues : null}
                      inlineEditFocusField={inlineEditingId === group.row.id ? inlineEditFocusField : null}
                      net={net}
                      netRoles={netRoles}
                      ncsRoles={ncsRoles}
                      user={user}
                      showRelayedBy={showRelayedBy}
                      canManage={canManage}
                      canManageCheckIns={canManageCheckIns}
                      inlineEditRowRef={inlineEditRowRef}
                      getNcsColor={getNcsColor}
                      getNcsColorForFrequency={getNcsColorForFrequency}
                      getEnabledCustomFields={getEnabledCustomFields}
                      formatFrequencyDisplay={formatFrequencyDisplay}
                      getStatusIcon={getStatusIcon}
                      getStatusTooltip={getStatusTooltip}
                      getStatusLabel={getStatusLabel}
                      getNcsIcon={getNcsIcon}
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
                      onShowGuestProfile={onShowGuestProfile}
                      canReportCanHear={canReportCanHear}
                      onOpenCanHearDialog={onOpenCanHearDialog}
                      onEditOwnCheckIn={onEditOwnCheckIn}
                      onOpenIdentityVerify={onOpenIdentityVerify}
                      unconfirmedCheckInIds={unconfirmedCheckInIds}
                      onFixCheckOuts={onFixCheckOuts}
                      sites={sites}
                      onInlineValuesChange={onInlineValuesChange}
                    />
                  ))}
                </TableBody>
              </Table>
              </TableContainer>
            </Box>
  );
};

// Memoized, so a key in the check-in form or the page's clock doesn't redraw
// it (GitHub #26). What it's given has to keep its identity for that: see
// hooks/useCheckInListData.ts and hooks/useLatestHandlers.ts.
export default React.memo(CheckInTable);
