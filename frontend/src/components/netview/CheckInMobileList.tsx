import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { fieldLabel, shownDetailFields } from '../../utils/checkInFields';
import { Box, Table, TableBody, TableCell, TableContainer, TableHead, TableRow } from '@mui/material';
import { useFollowArrivals, useOffscreenArrivalIndicator } from './sneakInHighlight';
import CheckInHeading, { RowNumberHeading } from './CheckInHeading';
import { ListOrder } from '../../hooks/useCheckInListData';
import OffscreenArrivalArrow from './OffscreenArrivalArrow';
import { StationRow } from '../../utils/stationRows';
import { ActionSlot, tableSlotsFor } from './CheckInRowActions';
import CheckInMobileRow, { MobileRowSharedProps } from './CheckInMobileRow';

// ========== CHECK-IN LIST TABLE 2: Mobile View ==========
// The small-screen (xs only) check-in table. Intentionally simpler than the
// desktop/detached tables: cells are read-only (no click-to-edit) so a
// station's fields aren't changed by accident while scrolling a phone. Status
// can still be changed via the Select, and net control has the same row actions
// as on a desktop (CheckInRowActions.tsx).
// Purely presentational — the parent owns all state, derived flags, and actions.

// Room for every row action, finger-sized, beside the status and callsign. A
// phone held upright has less, so the row's actions open from a menu there.
const ROOM_FOR_ALL_ACTIONS = 560;

// What each row also needs is in CheckInMobileRow.tsx::MobileRowSharedProps.
interface CheckInMobileListProps extends MobileRowSharedProps {
  // The site's field list, for each built-in field's heading (utils/checkInFields.ts::fieldLabel).
  fieldDefinitions?: { name: string; label?: string | null }[];
  // One row per station per place (utils/stationRows.ts), same as the desktop table.
  stationRows: StationRow<any>[];
  listOrder: ListOrder;
  onlineUserIds: number[];
  activeSpeakerId: number | null;
  isFieldRequired: (fieldName: string) => boolean;
  // Which check-ins already have at least one "can hear" report (for the row indicator).
  canHearReporterCheckInIds: number[];
  // Check-in ids currently playing the "sneak-in" arrival flash -- see
  // sneakInHighlight.ts.
  highlightedCheckInIds?: Set<number>;
}

const CheckInMobileList: React.FC<CheckInMobileListProps> = ({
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
  getNcsColor,
  getEnabledCustomFields,
  fieldDefinitions,
  isFieldRequired,
  getStatusIcon,
  getStatusLabel,
  getNcsIcon,
  onStatusChange,
  onRefreshRoles,
  onRefreshCheckIns,
  onDeleteCheckIn,
  onToggleHand,
  onSetActiveSpeaker,
  onMarkChannel,
  formatFrequencyDisplay,
  onShowProfile,
  onShowGuestProfile,
  canReportCanHear,
  canHearReporterCheckInIds,
  onOpenCanHearDialog,
  highlightedCheckInIds,
  onOpenIdentityVerify,
  unconfirmedCheckInIds,
  onFixCheckOuts,
  sites,
}) => {
  // The Actions column is for staff acting on stations' rows: active speaker,
  // hand, step away and delete (NCS/Logger) and "who can this station hear?" (Relay too, only on a net
  // that logs coverage). A station's own controls (hand, step away, I hear)
  // live in the toolbar. Until 2026-10-04 the column also appeared for
  // anyone with their own check-in, for a self "can hear" icon that only
  // existed when coverage logging was on, so on most nets a participant got
  // an empty column on their own row and nothing on anyone else's.
  const showCanHear = !!net?.propagation_logging_enabled && canReportCanHear;
  const showActions = canManage || showCanHear;
  // The same array while the buttons stay the same, as in CheckInTable.tsx.
  const slotNames = tableSlotsFor(stationRows, { net, user, canManage, canReportCanHear, canEditOwn: false, staffOnly: true }).join(' ');
  const tableSlots = useMemo(() => slotNames.split(' ').filter(Boolean) as ActionSlot[], [slotNames]);
  const [compact, setCompact] = useState(true);
  // Every column, for the channels and timeline row under a station.
  const columnCount = 4 + (net?.field_config?.name?.enabled ? 1 : 0) + (net?.field_config?.location?.enabled ? 1 : 0)
    + (net?.section_net ? 1 : 0) + shownDetailFields(net?.field_config).length + getEnabledCustomFields().length
    + (net?.topic_of_week_enabled ? 1 : 0) + (net?.poll_enabled ? 1 : 0) + (showRelayedBy ? 1 : 0) + (showActions ? 1 : 0);
  // Which stations have their timeline open, by station key.
  const [openTimelines, setOpenTimelines] = useState<Set<string>>(new Set());
  const toggleTimeline = useCallback((key: string) => setOpenTimelines((prev) => {
    const next = new Set(prev);
    if (next.has(key)) next.delete(key); else next.add(key);
    return next;
  }), []);

  // A shadow on the frozen Actions column's left edge signals "there's more
  // to the left" only while that's actually true — see CheckInTable.tsx for
  // the full rationale; same technique here.
  const containerRef = useRef<HTMLDivElement>(null);
  const [hasMoreToScroll, setHasMoreToScroll] = useState(false);
  const stickyShadow = hasMoreToScroll ? '-4px 0 6px -4px rgba(0,0,0,0.3)' : 'none';

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const update = () => {
      const maxScrollLeft = el.scrollWidth - el.clientWidth;
      setHasMoreToScroll(maxScrollLeft > 1 && el.scrollLeft < maxScrollLeft - 1);
      if (el.clientWidth) setCompact(el.clientWidth < ROOM_FOR_ALL_ACTIONS);
    };
    update();
    el.addEventListener('scroll', update, { passive: true });
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => {
      el.removeEventListener('scroll', update);
      observer.disconnect();
    };
  }, [stationRows.length]);

  // Sneak-in off-screen arrow -- see sneakInHighlight.ts for the shared
  // arrival-detection/dismissal hook, and OffscreenArrivalArrow.tsx for the
  // shared visual, both used identically by CheckInTable.tsx.
  const rowElRefs = useRef<Map<number, HTMLTableRowElement>>(new Map());
  const registerRow = useCallback((checkInId: number, el: HTMLTableRowElement | null) => {
    if (el) rowElRefs.current.set(checkInId, el);
    else rowElRefs.current.delete(checkInId);
  }, []);
  const offscreenArrival = useOffscreenArrivalIndicator(containerRef, rowElRefs, highlightedCheckInIds);
  useFollowArrivals(containerRef, { stationRows, listOrder, paused: false });

  return (
    <Box sx={{ position: 'relative', display: { xs: 'block', md: 'none' }, maxHeight: 400 }}>
      {/* ========== SNEAK-IN OFF-SCREEN ARROW ========== */}
      {/* Says "a new check-in just landed outside the visible area" and
          scrolls it into view on click. See sneakInHighlight.ts. */}
      <OffscreenArrivalArrow
        visible={offscreenArrival.visible}
        direction={offscreenArrival.direction}
        onClick={offscreenArrival.onClick}
      />
      <TableContainer ref={containerRef} sx={{
      overflow: 'auto',
      border: 1,
      borderColor: 'divider',
      borderRadius: '4px',
      maxHeight: 400,
      '&::-webkit-scrollbar': {
        width: 8,
        height: 8,
      },
      '&::-webkit-scrollbar-track': {
        backgroundColor: (theme) => theme.palette.mode === 'dark' ? 'rgba(255,255,255,0.05)' : 'rgba(0,0,0,0.05)',
      },
      '&::-webkit-scrollbar-thumb': {
        backgroundColor: (theme) => theme.palette.mode === 'dark' ? 'rgba(255,255,255,0.2)' : 'rgba(0,0,0,0.2)',
        borderRadius: 4,
        '&:hover': {
          backgroundColor: (theme) => theme.palette.mode === 'dark' ? 'rgba(255,255,255,0.3)' : 'rgba(0,0,0,0.3)',
        },
      },
    }}>
      <Table size="small" sx={compact ? { '& td, & th': { px: 0.5 } } : undefined}>
        {/* Above the rows' pinned Actions cells (zIndex 1), which would otherwise be drawn over it */}
        <TableHead sx={{ position: 'sticky', top: 0, backgroundColor: 'background.default', zIndex: 2 }}>
          <TableRow>
            <RowNumberHeading listOrder={listOrder} />
            <CheckInHeading field="status" listOrder={listOrder}>Status</CheckInHeading>
            <CheckInHeading field="callsign" listOrder={listOrder}>Callsign *</CheckInHeading>
            {net?.field_config?.name?.enabled && <CheckInHeading field="name" listOrder={listOrder}>{fieldLabel(fieldDefinitions, 'name')} {net.field_config.name.required && '*'}</CheckInHeading>}
            {net?.section_net && <CheckInHeading field="represents" listOrder={listOrder}>For</CheckInHeading>}
            {net?.field_config?.location?.enabled && <CheckInHeading field="location" listOrder={listOrder}>{fieldLabel(fieldDefinitions, 'location')} {net.field_config.location.required && '*'}</CheckInHeading>}
            {/* Spotter # through Notes, as the net has them on (utils/checkInFields.ts) */}
            {shownDetailFields(net?.field_config).map((field) => (
              <CheckInHeading key={field} field={field} listOrder={listOrder}>{fieldLabel(fieldDefinitions, field)} {isFieldRequired(field) && '*'}</CheckInHeading>
            ))}
            {getEnabledCustomFields().map((field) => (
              <CheckInHeading key={field.name} field={`custom_${field.name}`} listOrder={listOrder}>
                {field.label} {isFieldRequired(field.name) && '*'}
              </CheckInHeading>
            ))}
            {net?.topic_of_week_enabled && <CheckInHeading field="topic_response" listOrder={listOrder}>Topic</CheckInHeading>}
            {net?.poll_enabled && <CheckInHeading field="poll_response" listOrder={listOrder}>Poll</CheckInHeading>}
            {showRelayedBy && <CheckInHeading field="relayed_by" listOrder={listOrder}>{fieldLabel(fieldDefinitions, 'relayed_by')}</CheckInHeading>}
            <CheckInHeading field="time" listOrder={listOrder}>Time</CheckInHeading>
            {/* Actions column: staff only (see showActions) */}
            {showActions && (
              <TableCell
                sx={{
                  whiteSpace: 'nowrap',
                  position: 'sticky',
                  right: 0,
                  zIndex: 2,
                  backgroundColor: 'background.default',
                  boxShadow: stickyShadow,
                }}
              >
                Actions
              </TableCell>
            )}
          </TableRow>
        </TableHead>
        <TableBody>
          {stationRows.map((group) => (
            <CheckInMobileRow
              key={group.key}
              group={group}
              rowNumber={listOrder.numbers.get(group.key) ?? null}
              isActiveSpeaker={group.row.id === activeSpeakerId}
              isOnline={!!group.row.user_id && onlineUserIds.includes(group.row.user_id)}
              hasHeardReports={group.rows.some((r) => canHearReporterCheckInIds.includes(r.id))}
              isSneakInHighlighted={!!highlightedCheckInIds?.has(group.row.id)}
              timelineOpen={openTimelines.has(group.key)}
              toggleTimeline={toggleTimeline}
              stickyShadow={stickyShadow}
              registerRow={registerRow}
              columnCount={columnCount}
              showActions={showActions}
              tableSlots={tableSlots}
              compact={compact}
              canReportCanHear={canReportCanHear}
              sites={sites}
              net={net}
              netRoles={netRoles}
              ncsRoles={ncsRoles}
              user={user}
              showRelayedBy={showRelayedBy}
              canManage={canManage}
              canManageCheckIns={canManageCheckIns}
              getNcsColor={getNcsColor}
              getEnabledCustomFields={getEnabledCustomFields}
              getStatusIcon={getStatusIcon}
              getStatusLabel={getStatusLabel}
              getNcsIcon={getNcsIcon}
              onStatusChange={onStatusChange}
              onRefreshRoles={onRefreshRoles}
              onRefreshCheckIns={onRefreshCheckIns}
              onDeleteCheckIn={onDeleteCheckIn}
              onToggleHand={onToggleHand}
              onSetActiveSpeaker={onSetActiveSpeaker}
              onMarkChannel={onMarkChannel}
              formatFrequencyDisplay={formatFrequencyDisplay}
              onShowProfile={onShowProfile}
              onShowGuestProfile={onShowGuestProfile}
              onOpenCanHearDialog={onOpenCanHearDialog}
              onOpenIdentityVerify={onOpenIdentityVerify}
              unconfirmedCheckInIds={unconfirmedCheckInIds}
              onFixCheckOuts={onFixCheckOuts}
            />
          ))}
        </TableBody>
      </Table>
      </TableContainer>
    </Box>
  );
};

// Memoized like CheckInTable, and for the same reason.
export default React.memo(CheckInMobileList);
