import { useCallback, useMemo } from 'react';
import { buildStaffRoleRank, compareCheckInsByRole } from '../components/netview/checkInSort';
import { getCheckInStatusHelpers, isPrimaryNcsCheckedIn } from '../components/netview/checkInStatusHelpers';
import { ncsColorFor, ncsColorForFrequency } from '../components/netview/ncsColors';
import { isRelayedByShown } from '../utils/checkInFields';
import { ChannelMark, visibleStationRows } from '../utils/stationRows';
import { activeNcsRoles, CallsignRole, mergeStationRoles, roleMatchesCheckIn } from '../utils/stationRoles';

// One entry of the site's check-in field list (GET /settings/fields).
interface FieldDefinition {
  id: number;
  name: string;
  label: string;
  field_type: string;
  options?: string[];
  placeholder?: string;
  default_enabled: boolean;
  default_required: boolean;
  is_builtin: boolean;
  is_archived: boolean;
  sort_order: number;
}

// ========== WHAT THE CHECK-IN LIST DRAWS ==========
// Everything the list works out from the net's data: roles, colors, status
// icons, columns, and one row per station per place. Shared by the net page
// and the popped-out check-in window, which kept a copy each.
//
// Each piece is memoized on the data it reads, so the list redraws when that
// data changes and not when the page redraws for another reason: a key typed
// in the check-in form, or the once-a-second clock (GitHub #26: with 50
// stations a key took 0.8 s to appear). The react-hooks lint rule checks the
// dependency lists; a missing one would leave an old color or icon on screen.
interface CheckInListInput {
  net: any;
  checkIns: any[];
  channelMarks: ChannelMark[];
  netRoles: any[];
  callsignRoles: CallsignRole[];
  fieldDefinitions: FieldDefinition[];
  searchQuery?: string;
  // The toolbar's frequency filter; empty shows every station.
  frequencyIds: number[];
}

export function useCheckInListData({
  net, checkIns, channelMarks, netRoles, callsignRoles, fieldDefinitions, searchQuery = '', frequencyIds,
}: CheckInListInput) {
  const fieldConfig = net?.field_config;
  const mobileFirst = net?.mobile_priority_sort !== false;

  // Every station's role, account or callsign-only, for display. Permission
  // checks about the signed-in user keep using netRoles (accounts only).
  const stationRoles = useMemo(() => mergeStationRoles(netRoles, callsignRoles), [netRoles, callsignRoles]);

  // Currently-active NCS, sorted by assigned_at for consistent color assignment.
  // A stepped-down NCS's role row persists as inactive rather than being
  // deleted, so without that filter they'd keep the crown icon and stay pinned
  // to the top of the list. Includes stations with no account that hold NCS
  // (credit only; see utils/stationRoles.ts).
  const ncsRoles = useMemo(() => activeNcsRoles(stationRoles), [stationRoles]);

  // Rank by staffed role (NCS -> Logger -> Relay -> unstaffed), used to order
  // the check-in list. See checkInSort.ts.
  const staffRoleRank = useMemo(() => buildStaffRoleRank(stationRoles), [stationRoles]);

  // Status icon, tooltip and label, and the NCS crown. A yes or no rather than
  // the whole list, so a new station doesn't redraw every other one.
  const primaryNcsCheckedIn = isPrimaryNcsCheckedIn(ncsRoles, checkIns);
  const statusHelpers = useMemo(
    () => getCheckInStatusHelpers({ netRoles: stationRoles, ncsRoles, primaryNcsCheckedIn }),
    [stationRoles, ncsRoles, primaryNcsCheckedIn],
  );

  const getNcsColor = useCallback(
    (station: { user_id?: number | null; callsign?: string | null }) => ncsColorFor(ncsRoles, station),
    [ncsRoles],
  );
  const getNcsColorForFrequency = useCallback(
    (frequencyId: number) => ncsColorForFrequency(ncsRoles, frequencyId),
    [ncsRoles],
  );

  // Custom fields (non-builtin) that are enabled for this net
  const enabledCustomFields = useMemo(
    () => fieldDefinitions.filter((field) => !field.is_builtin && fieldConfig?.[field.name]?.enabled),
    [fieldDefinitions, fieldConfig],
  );
  const getEnabledCustomFields = useCallback(() => enabledCustomFields, [enabledCustomFields]);
  const isFieldRequired = useCallback(
    (fieldName: string): boolean => fieldConfig?.[fieldName]?.required ?? false,
    [fieldConfig],
  );

  // Relayed By box and column: on when the net turns the field on, or once a
  // station is marked Relay or a check-in carries a relayed-by callsign.
  const showRelayedBy = useMemo(() => isRelayedByShown(fieldConfig, checkIns), [fieldConfig, checkIns]);

  // The check-in list itself: one row per station per place, with its
  // channels and its check-ins as a timeline (utils/stationRows.ts). It
  // replaced the "Hide duplicate rows" toggle, which kept only the newest
  // row per callsign and with it only the newest row's channel.
  const stationRows = useMemo(() => visibleStationRows(checkIns, channelMarks, {
    searchQuery,
    frequencyIds,
    alwaysShow: (row) => ncsRoles.some((r) => roleMatchesCheckIn(r, row)),
    compare: (a, b) => compareCheckInsByRole(a as any, b as any, staffRoleRank, mobileFirst),
  }), [checkIns, channelMarks, searchQuery, frequencyIds, ncsRoles, staffRoleRank, mobileFirst]);

  return {
    stationRoles, ncsRoles, staffRoleRank, ...statusHelpers, getNcsColor, getNcsColorForFrequency,
    getEnabledCustomFields, isFieldRequired, showRelayedBy, stationRows,
  };
}
