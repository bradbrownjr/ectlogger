// ========== SORTING THE CHECK-IN LIST BY A HEADING ==========
// A click on a heading sorts the viewer's own list and nobody else's
// (GitHub #29, realkinetix). The list opens in the net's own order
// (checkInSort.ts: net control first, then the order stations checked in);
// a heading's last click, or a click on #, goes back to it. The choice isn't
// saved, so a reload never opens a live net in an order that hides who just
// checked in.
import { CoverageSite } from '../../utils/coverageSites';
import { placeChoice, placeChoiceLabel } from '../../utils/stationPlace';
import { parseUtc } from '../../utils/dateUtils';
import { StationRow } from '../../utils/stationRows';
import { findCheckInRole, StationRole } from '../../utils/stationRoles';
import { STATUS_SELECT_VALUES } from './checkInStatusHelpers';

// 'suffix' is the callsign heading's second order. It has a letter to look
// for when that is all net control heard of a call.
export type ListSortMode = 'asc' | 'desc' | 'suffix';

// A column's field name, as in the row's data-field: 'callsign',
// 'custom_<name>' and so on, plus 'status' and 'time'.
export interface ListSort {
  field: string;
  mode: ListSortMode;
}

// Each heading's orders, one per click; after the last, the net's own order.
// Time starts with the newest, since the net's order is already oldest first.
const modesFor = (field: string): ListSortMode[] =>
  field === 'callsign' ? ['asc', 'suffix'] : field === 'time' ? ['desc', 'asc'] : ['asc', 'desc'];

export function nextListSort(current: ListSort | null, field: string): ListSort | null {
  const modes = modesFor(field);
  const mode = modes[current?.field === field ? modes.indexOf(current.mode) + 1 : 0];
  return mode ? { field, mode } : null;
}

/**
 * The letters after a callsign's last digit: JMH in KC1JMH. Of a call with
 * something added by a slash (KC1JMH/M, VE3/W1AW), the part that is a call.
 * Null when there is none, as in a GMRS call (WRZX123) or a tactical one (EOC).
 */
export function callsignSuffix(callsign: string): string | null {
  for (const part of callsign.trim().toUpperCase().split('/')) {
    const match = /^[A-Z0-9]{1,3}\d([A-Z]{1,4})$/.exec(part);
    if (match) return match[1];
  }
  return null;
}

// "5 W" before "100 W", and capitals the same as small letters.
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });

interface SortContext {
  sites: CoverageSite[];
  // Account and callsign-only roles merged (utils/stationRoles.ts).
  stationRoles: StationRole[];
}

// The status a row shows, by its place in the status menu. A role stands in
// for Checked in only, as in checkInStatusHelpers.ts::getStatusIcon.
function statusRank(row: any, roles: StationRole[]): number {
  const status = (row.status || '').toLowerCase();
  const role = status === 'checked_in' ? findCheckInRole(roles, row)?.role?.toLowerCase() : undefined;
  return STATUS_SELECT_VALUES.indexOf(role ?? status);
}

/** What a row sorts by under a heading: what its cell shows, or null when that's empty. */
function sortValue(row: any, { field, mode }: ListSort, { sites, stationRoles }: SortContext): string | number | null {
  if (field === 'status') return statusRank(row, stationRoles);
  if (field === 'time') return row.time_not_recorded ? null : parseUtc(row.checked_in_at).getTime();
  if (field === 'callsign' && mode === 'suffix') return callsignSuffix(row.callsign || '') ?? row.callsign ?? null;
  if (field === 'site') {
    const choice = placeChoice(row);
    return choice ? placeChoiceLabel(choice, sites) : null;
  }
  const value = field.startsWith('custom_') ? row.custom_fields?.[field.slice('custom_'.length)] : row[field];
  const text = value == null ? '' : String(value).trim();
  // An unticked checkbox is stored as 'false' or not at all, and shows No either way.
  return text === '' || text === 'false' ? null : text;
}

/**
 * The list's rows in the chosen order. Rows with nothing under the heading
 * go last either way, and rows that tie keep the net's order between them.
 */
export function sortStationRows<T extends StationRow<any>>(rows: T[], sort: ListSort | null, context: SortContext): T[] {
  if (!sort) return rows;
  const direction = sort.mode === 'desc' ? -1 : 1;
  return rows
    .map((group) => ({ group, value: sortValue(group.row, sort, context) }))
    .sort((a, b) => {
      if (a.value === null || b.value === null) return Number(a.value === null) - Number(b.value === null);
      const order = typeof a.value === 'number' && typeof b.value === 'number'
        ? a.value - b.value
        : collator.compare(String(a.value), String(b.value));
      return order * direction;
    })
    .map(({ group }) => group);
}
