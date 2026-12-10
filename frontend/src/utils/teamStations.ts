// ========== MEMBER STATIONS AND THE CAN DO FILTER ==========
// The fixed lists mirror backend app/teams/stations.py (the server rejects anything else).
// An empty band, mode or power-source list means "not stated", never "none".
import type { TeamCanDoQuery, TeamCanDoResponse, TeamStationKind, TeamStationResponse } from '../services/api';

export const STATION_KINDS: { id: TeamStationKind; label: string }[] = [
  { id: 'home', label: 'Home' },
  { id: 'vehicle', label: 'Vehicle' },
  { id: 'portable', label: 'Portable' },
  { id: 'deployable', label: 'Deployable' },
];
export const STATION_BANDS = ['160m', '80m', '60m', '40m', '30m', '20m', '17m', '15m', '12m', '10m', '6m', '2m', '1.25m',
  '70cm', '33cm', '23cm', 'GMRS', 'MURS'];
export const STATION_MODES = ['FM voice', 'SSB', 'CW', 'AM', 'DMR', 'D-STAR', 'System Fusion', 'P25', 'Packet', 'APRS',
  'Winlink', 'VARA', 'JS8Call', 'FT8', 'fldigi/NBEMS'];
export const POWER_SOURCES: { id: string; label: string }[] = [
  { id: 'grid', label: 'Grid' },
  { id: 'battery', label: 'Battery' },
  { id: 'generator', label: 'Generator' },
  { id: 'solar', label: 'Solar' },
  { id: 'vehicle', label: 'Vehicle' },
];

export const kindLabel = (kind: string) => STATION_KINDS.find((item) => item.id === kind)?.label ?? kind;
export const powerSourceLabel = (id: string) => POWER_SOURCES.find((item) => item.id === id)?.label ?? id;

/** A list as shown on a station card: "Not stated" when empty, never "None". */
export const listOrNotStated = (values: string[]) => (values.length ? values.join(', ') : 'Not stated');

/** "100 W", or "Not stated". */
export const wattsText = (watts: number | null) => (watts == null ? 'Not stated' : `${watts} W`);

/** "12 hours on backup power", or null when not stated. */
export function backupText(hours: number | null): string | null {
  if (hours == null) return null;
  return `${hours} ${hours === 1 ? 'hour' : 'hours'} on backup power`;
}

/** Toggle one value in a chosen list, keeping the fixed list's order. */
export function toggleChoice(chosen: string[], value: string, order: string[]): string[] {
  const next = chosen.includes(value) ? chosen.filter((item) => item !== value) : [...chosen, value];
  return order.filter((item) => next.includes(item));
}

/** The filter is on once anything is asked. */
export const canDoActive = (query: TeamCanDoQuery) => query.bands.length + query.modes.length + query.kinds.length > 0;

/** The sentence under a matching row: which station matched. */
export function matchExplanation(stations: { name: string; kind: string }[]): string {
  if (!stations.length) return '';
  const named = stations.map((station) => `${station.name} (${kindLabel(station.kind).toLowerCase()})`);
  return `${named.length === 1 ? 'Station' : 'Stations'}: ${named.join(', ')}`;
}

/**
 * Split the roster rows shown by the other filters into the Can do result: matching rows (with
 * the station that matched), and rows with nothing stated, kept apart so they are never shown
 * as not matching. Rows the server did not list match nothing they stated, or were not searched.
 */
export function splitByCanDo<T extends { id: number }>(rows: T[], result: TeamCanDoResponse) {
  const matched = new Map(result.matches.map((match) => [match.membership_id, match.stations]));
  const notStated = new Set(result.not_stated);
  return {
    matches: rows.filter((row) => matched.has(row.id)).map((row) => ({ row, explanation: matchExplanation(matched.get(row.id) ?? []) })),
    notStated: rows.filter((row) => notStated.has(row.id)),
  };
}

/** A blank station for the Add dialog. */
export const emptyStation = (): Omit<TeamStationResponse, 'id' | 'status' | 'updated_at' | 'version'> => ({
  kind: 'home', name: '', bands: [], modes: [], max_power_watts: null, power_sources: [], backup_hours: null,
  antenna: null, notes: null,
});
