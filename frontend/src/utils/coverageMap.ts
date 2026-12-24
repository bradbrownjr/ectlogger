import type { CoverageLocation, CoveragePath, CoverageResult, CoverageStatus } from '../services/api';
import { writeSpreadsheetCsv } from './csv';
import { describeRadio } from './radioSetup';
import { RESULT_LABELS, STATUS_LABELS } from './teamCoverage';
import { locationTypeLabel } from './teamLocations';

// ========== COVERAGE MAP AND COPIES ==========
// These read only the locations and results the server already sent to this viewer.
const RESULT_RANK: Record<CoverageResult, number> = { two_way: 3, heard: 2, heard_by: 2, not_reached: 1 };
const channelKey = (path: CoveragePath) => path.channel_key ?? (path.channel ?? '').toLowerCase();

function compareResults(a: CoveragePath, b: CoveragePath): number {
  return b.tested_on.localeCompare(a.tested_on) || RESULT_RANK[b.result] - RESULT_RANK[a.result];
}

export function newestCoveragePaths(paths: CoveragePath[]): CoveragePath[] {
  const newest = new Map<string, CoveragePath>();
  for (const path of paths) {
    // A listed repeater has a location ID. Other ends are identified by kind and name.
    const end = path.to_location_id ?? [path.to_kind, path.to_name.toUpperCase()];
    const key = JSON.stringify([end, channelKey(path)]);
    const current = newest.get(key);
    if (!current || compareResults(path, current) < 0) newest.set(key, path);
  }
  // Same rule as coverage.newest on the server: newer date, then better result.
  return [...newest.values()].sort(compareResults);
}

/** The type and status, once when they read the same ("EOC"). */
export const coverageKind = ({ location_type, status }: CoverageLocation): string =>
  [...new Set([locationTypeLabel(location_type), STATUS_LABELS[status]])].join(' · ');

export type MapPoint = [lat: number, lon: number];
export interface CoverageMarkerGroup { key: string; point: MapPoint; locations: CoverageLocation[] }
export const positionKey = ([lat, lon]: MapPoint) => `${lat},${lon}`;

export function coverageMarkers(locations: CoverageLocation[]): CoverageMarkerGroup[] {
  const groups = new Map<string, CoverageMarkerGroup>();
  for (const location of locations) {
    if (!location.position) continue;
    const point: MapPoint = [location.position.lat, location.position.lon];
    const key = positionKey(point);
    const group = groups.get(key);
    if (group) group.locations.push(location);
    else groups.set(key, { key, point, locations: [location] });
  }
  return [...groups.values()];
}

export const COVERAGE_MARKER_LABELS: Record<CoverageStatus, string> = {
  hub: 'EOC', repeater: 'RP', two_way: '2', relay: 'R', one_way: '1', no_path: '×', untested: '?', tested: 'T',
};

export type CoverageLineKind = 'two_way' | 'one_way' | 'not_reached';
export const COVERAGE_LINE_STYLES = {
  two_way: { label: 'Both ways', borderStyle: 'solid', dashArray: undefined },
  one_way: { label: 'One way', borderStyle: 'dashed', dashArray: '9 6' },
  not_reached: { label: 'Tried, not reached', borderStyle: 'dotted', dashArray: '1 7' },
} as const;

interface CoverageLineResult { from: CoverageLocation; path: CoveragePath }
export interface CoverageLine {
  key: string;
  points: [MapPoint, MapPoint];
  results: CoverageLineResult[];
  kind: CoverageLineKind;
}

export function coverageLines(markers: CoverageMarkerGroup[], showNotReached: boolean): CoverageLine[] {
  const mapped = new Map(markers.flatMap(({ point, locations }) => locations.map((location) => [location.id, point] as const)));
  const pairs = new Map<string, { points: CoverageLine['points']; channels: Map<string, CoverageLineResult> }>();
  for (const { locations, point: start } of markers) {
    for (const from of locations) {
      for (const path of newestCoveragePaths(from.paths)) {
        const to = path.to_location_id;
        const endpoint = to === null ? undefined : mapped.get(to);
        if (to === null || to === from.id || !endpoint) continue;
        const key = to < from.id ? `${to}:${from.id}` : `${from.id}:${to}`;
        const pair = pairs.get(key) ?? { points: [start, endpoint], channels: new Map() };
        pairs.set(key, pair);
        // The server reports both ends of a path. List its result once per channel.
        const channel = channelKey(path);
        const current = pair.channels.get(channel);
        if (!current || compareResults(path, current.path) < 0) pair.channels.set(channel, { from, path });
      }
    }
  }
  const lines: CoverageLine[] = [];
  for (const [key, { points, channels }] of pairs) {
    const results = [...channels.values()].sort((a, b) => compareResults(a.path, b.path));
    const best = results.reduce((rank, { path }) => Math.max(rank, RESULT_RANK[path.result]), 0);
    const kind = best === 3 ? 'two_way' : best === 2 ? 'one_way' : 'not_reached';
    if (showNotReached || kind !== 'not_reached') lines.push({ key, points, results, kind });
  }
  return lines;
}

/** The words say who heard whom, even when a line has no direction of its own. */
export function coverageResultWords(from: string, path: CoveragePath): string {
  if (path.result === 'heard') return `${from} heard ${path.to_name} (one way)`;
  if (path.result === 'heard_by') return `${path.to_name} heard ${from} (one way)`;
  return `${from} / ${path.to_name} · ${RESULT_LABELS[path.result]}`;
}

export const coverageChannel = (path: CoveragePath): string =>
  path.channel ?? (path.to_kind === 'repeater' ? '' : 'Channel not recorded');

export const coverageSource = (path: CoveragePath): string =>
  path.net_name ?? path.source ?? 'Entered by hand';

export const coverageRadio = (path: CoveragePath): string =>
  path.radios.map((radio) => [radio.callsign, describeRadio(radio)].filter(Boolean).join(': ')).filter(Boolean).join('; ');

export function coverageCsvRows(locations: CoverageLocation[]): (string | number | null)[][] {
  const rows: (string | number | null)[][] = [[
    'Location', 'Type', 'Status', 'Last tested', 'Other end', 'Channel', 'Result', 'Date', 'Net or source', 'Radio', 'Supported',
    'Latitude', 'Longitude', 'Position',
  ]];
  for (const location of locations) {
    const { name, location_type, status, last_tested, is_supported, position } = location;
    const newest = newestCoveragePaths(location.paths);
    for (const path of newest.length ? newest : [null]) {
      rows.push([
        name, locationTypeLabel(location_type), STATUS_LABELS[status], last_tested,
        path?.to_name ?? null, path?.channel ?? null, path ? RESULT_LABELS[path.result] : null,
        path?.tested_on ?? null, path ? coverageSource(path) : null, path ? coverageRadio(path) : null,
        is_supported ? 'Yes' : 'No', position?.lat ?? null, position?.lon ?? null,
        position ? (position.approximate ? 'Approximate' : 'Exact') : null,
      ]);
    }
  }
  return rows;
}

export const coverageCsv = (locations: CoverageLocation[]): string => writeSpreadsheetCsv(coverageCsvRows(locations));
