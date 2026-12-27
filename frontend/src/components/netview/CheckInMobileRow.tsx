import { representsText } from '../../utils/sectionNet';
import { CoverageSite } from '../../utils/coverageSites';
import { placeChoiceLabel } from '../../utils/stationPlace';
import RevisionProjected from './RevisionProjected';
import EarlierCorrections from './EarlierCorrections';
import { removedChannels } from '../../utils/logRevision';
import RevisionOriginal from './RevisionOriginal';
import React from 'react';
import { shownDetailFields } from '../../utils/checkInFields';
import { Box, TableCell, TableRow, Select, MenuItem, IconButton, Tooltip, useTheme } from '@mui/material';
import LockIcon from '@mui/icons-material/Lock';
import LockOpenIcon from '@mui/icons-material/LockOpen';
import UserAvatar from '../UserAvatar';
import { formatTimeWithDate } from '../../utils/dateUtils';
import { STATUS_SELECT_MENU_PROPS } from './statusSelectMenuProps';
import { inPersonRowTint, STATUS_SELECT_VALUES } from './checkInStatusHelpers';
import { sneakInFade, SNEAK_IN_HIGHLIGHT_MS } from './sneakInHighlight';
import CheckInLocation from './CheckInLocation';
import HandRaisedIndicator from './HandRaisedIndicator';
import { findCheckInRole, roleMatchesCheckIn, StationRole } from '../../utils/stationRoles';
import { checkInTimeText, isLogOpen } from '../../utils/netLog';
import { sameRowProps, StationRow } from '../../utils/stationRows';
import CheckInRowActions, { ActionSlot, actionSlotsFor } from './CheckInRowActions';
import StationChannels from './StationChannels';
import StationTimeline from './StationTimeline';
import StayNotConfirmed from './StayNotConfirmed';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import { NcsColor } from './ncsColors';

// ========== ONE STATION IN THE PHONE CHECK-IN LIST ==========
// A station's row, and under it its channels and timeline. Memoized the same
// way as the desktop row, with the same two rules: see CheckInTableRow.tsx.

const NO_SITES: CoverageSite[] = [];

// What the list hands to every row as it is.
export interface MobileRowSharedProps {
  // The net's sites, for the names of the places a correction mentions.
  sites?: CoverageSite[];
  net: any;
  // Account and callsign-only roles merged (utils/stationRoles.ts).
  netRoles: StationRole[];
  ncsRoles: StationRole[];
  user: any;
  // Relayed By column: the net has the field on, or it's in use (utils/checkInFields.ts::isRelayedByShown)
  showRelayedBy: boolean;
  canManage: boolean;
  canManageCheckIns: boolean | undefined;
  getNcsColor: (station: { user_id?: number | null; callsign?: string | null }) => NcsColor;
  getEnabledCustomFields: () => any[];
  getStatusIcon: (status: string, checkIn?: any) => string;
  getStatusLabel: (status: string) => string;
  getNcsIcon: (checkIn: any) => string;
  onStatusChange: (checkInId: number, newStatus: string) => Promise<any> | void;
  onRefreshRoles: () => Promise<any> | void;
  onRefreshCheckIns: () => Promise<any> | void;
  onDeleteCheckIn: (checkInId: number, groupIds?: number[]) => void;
  onToggleHand: (checkInId: number) => Promise<any> | void;
  onSetActiveSpeaker: (checkInId: number) => void;
  // May record what any station hears (NCS, Logger, Relay)
  canReportCanHear: boolean;
  // Net control marks a station's channel offline or back (StationChannels).
  onMarkChannel?: (checkInId: number, frequencyId: number, offline: boolean) => void;
  formatFrequencyDisplay: (freq: any) => string;
  onShowProfile: (userId: number) => void;
  // Opens the guest/accountless profile popup for a check-in with no linked
  // user_id. Only offered to standard/view-only users, matching the desktop
  // table -- staff use the callsign cell to correct entries, not to browse.
  onShowGuestProfile?: (callsign: string) => void;
  onOpenCanHearDialog: (checkInId: number) => void;
  // Authenticated nets (net.authenticated): opens IdentityVerifyDialog for a
  // row's padlock icon. Optional so existing callers aren't forced to wire it.
  onOpenIdentityVerify?: (checkIn: any) => void;
  // Check-ins that read "Not confirmed" (hooks/useLongStays.ts), and what a
  // click on the mark opens.
  unconfirmedCheckInIds?: Set<number>;
  onFixCheckOuts?: () => void;
}

interface CheckInMobileRowProps extends MobileRowSharedProps {
  group: StationRow<any>;
  // Position among the rows that aren't deleted; null on a deleted row.
  rowNumber: number | null;
  isActiveSpeaker: boolean;
  isOnline: boolean;
  // Someone recorded what this station hears.
  hasHeardReports: boolean;
  // Playing the arrival flash (sneakInHighlight.ts).
  isSneakInHighlighted: boolean;
  timelineOpen: boolean;
  toggleTimeline: (key: string) => void;
  stickyShadow: string;
  // Keeps the row's element for the off-screen arrival arrow.
  registerRow: (checkInId: number, el: HTMLTableRowElement | null) => void;
  // Every column, for the channels and timeline row under a station.
  columnCount: number;
  showActions: boolean;
  // Every button any row has (CheckInRowActions.tsx::tableSlotsFor)
  tableSlots: ActionSlot[];
  // Not enough room for every button: the rest open from a menu.
  compact: boolean;
}

const CheckInMobileRow: React.FC<CheckInMobileRowProps> = ({
  group,
  rowNumber,
  isActiveSpeaker,
  isOnline,
  hasHeardReports,
  isSneakInHighlighted,
  timelineOpen,
  toggleTimeline,
  stickyShadow,
  registerRow,
  columnCount,
  showActions,
  tableSlots,
  compact,
  sites = NO_SITES,
  net,
  netRoles,
  ncsRoles,
  user,
  showRelayedBy,
  canManage,
  canManageCheckIns,
  getNcsColor,
  getEnabledCustomFields,
  getStatusIcon,
  getStatusLabel,
  getNcsIcon,
  onStatusChange,
  onRefreshRoles,
  onRefreshCheckIns,
  onDeleteCheckIn,
  onToggleHand,
  onSetActiveSpeaker,
  canReportCanHear,
  onMarkChannel,
  formatFrequencyDisplay,
  onShowProfile,
  onShowGuestProfile,
  onOpenCanHearDialog,
  onOpenIdentityVerify,
  unconfirmedCheckInIds,
  onFixCheckOuts,
}) => {
  const theme = useTheme();
  const isDarkMode = theme.palette.mode === 'dark';

  // The station's newest check-in at this place
  const checkIn = group.row;
          const showRevision = (net.status === 'closed' || net.status === 'archived') && (net.log_revision || 0) > 0;

  const hasChannels = net.frequencies?.length > 1 && (group.worked.length + group.listed.length > 0 || (showRevision && removedChannels(group.rows).length > 0));
  const isOnActiveFrequency = net.active_frequency_id
    && (group.worked.includes(net.active_frequency_id) || group.listed.includes(net.active_frequency_id));
  // Get NCS color if this user is an NCS
  const ncsColor = getNcsColor(checkIn);
  const isNcsUser = ncsRoles.some((r: any) => roleMatchesCheckIn(r, checkIn));

  // Row background reflects status/role state, resolved (not a function) so
  // the sticky Actions cell can layer it over an opaque backdrop below.
  const rowBgColor = isActiveSpeaker
    ? (isDarkMode ? theme.palette.success.dark : theme.palette.success.light)
    : checkIn.status === 'checked_out' ? theme.palette.action.disabledBackground
    : checkIn.status === 'in_person' ? inPersonRowTint(isDarkMode)
    : isNcsUser && ncsColor ? ncsColor.bg
    : isOnActiveFrequency ? (isDarkMode ? 'rgba(25, 118, 210, 0.15)' : 'rgba(25, 118, 210, 0.08)') : 'inherit';
  // NCS/active-frequency/disabled tints are semi-transparent rgba() values
  // meant to blend over the table's plain background. A sticky cell using
  // one directly still lets the column scrolling underneath show through
  // the alpha gap, so paint an opaque backdrop first and layer the tint on
  // top as a background-image gradient (see CheckInTable.tsx for the same
  // technique in more detail).
  const stickyCellSx = {
    backgroundColor: 'background.default',
    backgroundImage: rowBgColor !== 'inherit' ? `linear-gradient(${rowBgColor}, ${rowBgColor})` : 'none',
  };

  return (
    <>
    <TableRow
      ref={(el: HTMLTableRowElement | null) => {
        registerRow(checkIn.id, el);
      }}
      sx={{
        backgroundColor: rowBgColor,
        opacity: checkIn.status === 'checked_out' ? 0.6 : 1,
        ...(showRevision && checkIn.deleted ? { '& td': { textDecoration: 'line-through' } } : {}),
        ...((hasChannels || timelineOpen) ? { '& td': { borderBottom: 0 } } : {}),
        // Add left border for NCS users
        ...(isNcsUser && ncsColor && checkIn.status !== 'checked_out' && {
          borderLeft: `3px solid ${ncsColor.border}`,
        }),
        // A station checked itself in without staff typing it in --
        // single-shot fade to catch the eye. See sneakInHighlight.ts.
        ...(isSneakInHighlighted && {
          animation: `${sneakInFade} ${SNEAK_IN_HIGHLIGHT_MS}ms ease-out`,
        }),
      }}
    >
      <TableCell sx={{ whiteSpace: 'nowrap' }}>
        {rowNumber ?? ''}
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
      </TableCell>
      <TableCell sx={{ whiteSpace: 'nowrap' }}>
        <RevisionOriginal row={checkIn} path={['status']} enabled={showRevision} format={getStatusLabel} />
        {/* Also editable on a closed/archived net: a backfilled import or a
            misattributed NCS/Logger role still needs correcting after the fact,
            same reasoning as the Edit net and Roles toolbar actions. */}
        {(net.status === 'active' || net.status === 'lobby' || net.status === 'closed' || net.status === 'archived') && !checkIn.deleted && checkIn.status !== 'checked_out' && (canManageCheckIns || checkIn.user_id === user?.id) ? (() => {
          const userRole = findCheckInRole(netRoles, checkIn);
          let selectValue = checkIn.status.toLowerCase();
          // Role only takes over the value while checked in -- same rule as
          // the desktop table and getStatusIcon (see checkInStatusHelpers.ts).
          if (selectValue === 'checked_in' && userRole && ['ncs', 'logger'].includes(userRole.role.toLowerCase())) {
            selectValue = userRole.role.toLowerCase();
          }
          if (!STATUS_SELECT_VALUES.includes(selectValue)) {
            selectValue = 'checked_in';
          }
          return (
            <Select
              size="small"
              value={selectValue}
              onChange={async (e) => {
                await onStatusChange(checkIn.id, e.target.value);
                await onRefreshRoles();
                await onRefreshCheckIns();
              }}
              sx={{ minWidth: 45 }}
              MenuProps={STATUS_SELECT_MENU_PROPS}
              renderValue={(v) => v === 'ncs' ? getNcsIcon(checkIn) : v === 'logger' ? '📋' : getStatusIcon(v as string, checkIn)}
            >
              {((canManageCheckIns || selectValue === 'ncs') && <MenuItem value="ncs">{getNcsIcon(checkIn)}  {getStatusLabel('ncs')}</MenuItem>)}
              {((canManageCheckIns || selectValue === 'logger') && <MenuItem value="logger">📋  {getStatusLabel('logger')}</MenuItem>)}
              <MenuItem value="checked_in">{checkIn.is_recheck ? '🔄' : '✅'}  {checkIn.is_recheck ? 'Re-check' : getStatusLabel('checked_in')}</MenuItem>
              <MenuItem value="listening">👂  {getStatusLabel('listening')}</MenuItem>
              <MenuItem value="relay">📡  {getStatusLabel('relay')}</MenuItem>
              <MenuItem value="away">⏸️  {getStatusLabel('away')}</MenuItem>
              <MenuItem value="has_traffic">🚨  {getStatusLabel('has_traffic')}</MenuItem>
              <MenuItem value="announcements">📢  {getStatusLabel('announcements')}</MenuItem>
              <MenuItem value="mobile">🚗  {getStatusLabel('mobile')}</MenuItem>
              <MenuItem value="in_person">🧍  {getStatusLabel('in_person')}</MenuItem>
              {(canManageCheckIns || checkIn.user_id === user?.id) && <MenuItem value="checked_out">👋  {getStatusLabel('checked_out')}</MenuItem>}
            </Select>
          );
        })() : (
          <span>{getStatusIcon(checkIn.status, checkIn)}</span>
        )}
      </TableCell>
      <TableCell sx={{ whiteSpace: 'nowrap' }}>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
          {/* Avatar opens the profile for everyone, staff included,
              same as the desktop table. */}
          <Box
            onClick={(e) => {
              e.stopPropagation();
              if (checkIn.user_id) onShowProfile(checkIn.user_id);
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
            isOnline={isOnline}
            />
          </Box>
          <Box
            component="span"
            onClick={() => {
              if (canManageCheckIns) return;
              if (checkIn.user_id) onShowProfile(checkIn.user_id);
              else onShowGuestProfile?.(checkIn.callsign);
            }}
            sx={{ cursor: !canManageCheckIns ? 'pointer' : 'default' }}
          >
            <RevisionOriginal row={checkIn} path={['callsign']} enabled={showRevision} />{checkIn.callsign}<EarlierCorrections group={group} preferUtc={user?.prefer_utc || false} enabled={showRevision} site={(id) => placeChoiceLabel(`site:${id}`, sites)} frequency={(id) => { const item = net.frequencies?.find((f: any) => f.id === id); return item ? formatFrequencyDisplay(item) : String(id); }} />
          </Box>
          {checkIn.relayed_by && (
            <Tooltip title={`Relayed by ${checkIn.relayed_by}`} arrow>
              <span>📡</span>
            </Tooltip>
          )}
          {/* Raised hand: read-only, visible to every viewer. Net control
              raises or lowers it from the row's Actions. */}
          <HandRaisedIndicator handRaised={checkIn.hand_raised} status={checkIn.status} />
          {net?.authenticated && (
            canManageCheckIns && checkIn.user_id ? (
              <IconButton
                size="small"
                sx={{ p: 0.25 }}
                disabled={!checkIn.identity_verifiable}
                onClick={() => onOpenIdentityVerify?.(checkIn)}
                color={checkIn.identity_verified ? 'success' : 'default'}
                title={
                  !checkIn.identity_verifiable
                    ? `${checkIn.callsign} has not set up two-factor authentication`
                    : checkIn.identity_verified
                      ? 'Identity verified — tap to re-check'
                      : 'Identity not verified — tap to check TOTP code'
                }
              >
                {checkIn.identity_verified
                  ? <LockIcon fontSize="small" />
                  : <LockOpenIcon fontSize="small" />}
              </IconButton>
            ) : (
              <span
                title={checkIn.identity_verified ? 'Identity verified' : 'Identity not verified'}
                style={{ display: 'inline-flex', opacity: 0.7 }}
              >
                {checkIn.identity_verified
                  ? <LockIcon fontSize="small" color="success" />
                  : <LockOpenIcon fontSize="small" />}
              </span>
            )
          )}
        </Box>
        {/* Shows to people who can fix it, on a long stay nobody answered for */}
        {group.rows.some((r) => unconfirmedCheckInIds?.has(r.id)) && <StayNotConfirmed onOpen={onFixCheckOuts} />}
      </TableCell>
      {net?.field_config?.name?.enabled && <TableCell sx={{ whiteSpace: 'nowrap' }}><RevisionOriginal row={checkIn} path={['name']} enabled={showRevision} />{checkIn.name}</TableCell>}
      {net?.section_net && <TableCell sx={{ whiteSpace: 'nowrap' }}><RevisionProjected row={checkIn} enabled={showRevision} project={(row) => representsText(row as any)} />{representsText(checkIn)}</TableCell>}
      {net?.field_config?.location?.enabled && <TableCell sx={{ whiteSpace: 'nowrap' }}><RevisionOriginal row={checkIn} path={['location']} enabled={showRevision} /><RevisionOriginal row={checkIn} path={['grid_square']} enabled={showRevision} /><CheckInLocation location={checkIn.location} gridSquare={checkIn.grid_square} /></TableCell>}
      {shownDetailFields(net?.field_config).map((field) => (
        <TableCell key={field} sx={{ whiteSpace: 'nowrap' }}><RevisionOriginal row={checkIn} path={[field]} enabled={showRevision} />{checkIn[field]}</TableCell>
      ))}
      {getEnabledCustomFields().map((field) => (
        <TableCell key={field.name} sx={{ whiteSpace: 'nowrap' }}>
          <RevisionOriginal row={checkIn} path={['custom_fields', field.name]} enabled={showRevision} format={(value) => field.field_type === 'checkbox' ? (value === 'true' ? 'Yes' : 'No') : value} />{field.field_type === 'checkbox'
            ? (checkIn.custom_fields?.[field.name] === 'true' ? 'Yes' : 'No')
            : checkIn.custom_fields?.[field.name] || ''}
        </TableCell>
      ))}
      {net?.topic_of_week_enabled && <TableCell sx={{ whiteSpace: 'nowrap' }}><RevisionOriginal row={checkIn} path={['topic_response']} enabled={showRevision} />{checkIn.topic_response || ''}</TableCell>}
      {net?.poll_enabled && <TableCell sx={{ whiteSpace: 'nowrap' }}><RevisionOriginal row={checkIn} path={['poll_response']} enabled={showRevision} />{checkIn.poll_response || ''}</TableCell>}
      {showRelayedBy && <TableCell sx={{ whiteSpace: 'nowrap' }}><RevisionOriginal row={checkIn} path={['relayed_by']} enabled={showRevision} />{checkIn.relayed_by || ''}</TableCell>}
      <TableCell sx={{ whiteSpace: 'nowrap' }}><RevisionProjected row={checkIn} enabled={showRevision} project={(row) => checkInTimeText(row as any, (at) => formatTimeWithDate(at, user?.prefer_utc || false, net?.started_at))} />{checkInTimeText(checkIn, (at) => formatTimeWithDate(at, user?.prefer_utc || false, net?.started_at))}</TableCell>
      {showActions && (
        <TableCell
          sx={{
            whiteSpace: 'nowrap',
            position: 'sticky',
            right: 0,
            zIndex: 1,
            ...stickyCellSx,
            boxShadow: stickyShadow,
          }}
        >
          <CheckInRowActions
            touch
            compact={compact}
            checkIn={checkIn}
            groupIds={group.rows.map((r) => r.id)}
            tableSlots={tableSlots}
            rowSlots={actionSlotsFor(checkIn, { net, user, canManage, canReportCanHear, canEditOwn: false, staffOnly: true })}
            isActiveSpeaker={isActiveSpeaker}
            hasHeardReports={hasHeardReports}
            onStatusChange={onStatusChange}
            onToggleHand={onToggleHand}
            onSetActiveSpeaker={onSetActiveSpeaker}
            onDelete={onDeleteCheckIn}
            onOpenCanHear={onOpenCanHearDialog}
          />
        </TableCell>
      )}
    </TableRow>
    {/* ========== CHANNELS AND TIMELINE under the station ========== */}
    {(hasChannels || timelineOpen) && (
      <TableRow sx={{ backgroundColor: rowBgColor, opacity: checkIn.status === 'checked_out' ? 0.6 : 1, ...(showRevision && checkIn.deleted ? { '& td': { textDecoration: 'line-through' } } : {}) }}>
        <TableCell colSpan={columnCount - (showActions ? 1 : 0)} sx={{ pt: 0, pb: 0.75 }}>
          <Box sx={{ pl: 3, display: 'flex', flexDirection: 'column', gap: 0.5 }}>
            {hasChannels && (
              <StationChannels
                showRevision={showRevision}
                group={group}
                frequencies={net.frequencies}
                formatFrequencyDisplay={formatFrequencyDisplay}
                preferUtc={user?.prefer_utc || false}
                netStartedAt={net?.started_at}
                onMark={!checkIn.deleted && canManageCheckIns && isLogOpen(net) ? onMarkChannel : undefined}
              />
            )}
            {timelineOpen && (
              <StationTimeline
                group={group}
                frequencies={net.frequencies || []}
                formatFrequencyDisplay={formatFrequencyDisplay}
                getStatusLabel={getStatusLabel}
                preferUtc={user?.prefer_utc || false}
                netStartedAt={net?.started_at}
                unconfirmedCheckInIds={unconfirmedCheckInIds}
                onDelete={canManage && !checkIn.deleted ? (id) => onDeleteCheckIn(id) : undefined}
              />
            )}
          </Box>
        </TableCell>
        {showActions && <TableCell sx={{ position: 'sticky', right: 0, zIndex: 1, ...stickyCellSx, pt: 0, pb: 0.75 }} />}
      </TableRow>
    )}
    </>
  );
};

export default React.memo(CheckInMobileRow, sameRowProps);
