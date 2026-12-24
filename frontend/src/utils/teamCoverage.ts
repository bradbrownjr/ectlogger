import type { CoverageLocation, CoverageNet, CoveragePath, CoverageResult, CoverageSiteMatch, CoverageStatus } from '../services/api';
import { describeRadio } from './radioSetup';
import { libraryDate } from './teamLibrary';

// ========== TEAM COVERAGE: WORDS AND FILTERS ==========
// Pure helpers for pages/teams/TeamCoverage.tsx. The server works out each
// location's status (backend/app/teams/coverage.py); this says it in words.

export const STATUS_LABELS: Record<CoverageStatus, string> = {
  hub: 'EOC', repeater: 'Repeater', two_way: 'Reaches the EOC', relay: 'By relay', one_way: 'One way only',
  no_path: 'Not reached', untested: 'Not tested', tested: 'Tested',
};
export const STATUS_COLORS: Record<CoverageStatus, 'default' | 'success' | 'info' | 'warning' | 'error' | 'primary'> = {
  hub: 'primary', repeater: 'default', two_way: 'success', relay: 'info', one_way: 'warning', no_path: 'error', untested: 'default', tested: 'default',
};
// The order the filter chips are in: best to worst, then what isn't measured.
export const STATUS_ORDER: CoverageStatus[] = ['two_way', 'relay', 'one_way', 'no_path', 'untested', 'tested', 'hub', 'repeater'];

export const RESULT_LABELS: Record<CoverageResult, string> = {
  two_way: 'Both ways', heard: 'Hears them, one way', heard_by: 'Heard by them, one way', not_reached: 'Tried, not reached',
};
export const RESULTS = Object.keys(RESULT_LABELS) as CoverageResult[];

export const coverageDay = libraryDate;

// ---------- What's missing ----------
// Only the locations the team supports: an agency's whole list would bury them.
const GAPS: { status: CoverageStatus; label: string }[] = [
  { status: 'untested', label: 'Not tested yet' },
  { status: 'no_path', label: 'Tested, and the EOC wasn’t reached' },
  { status: 'one_way', label: 'Heard one way only' },
];
export const coverageGaps = (locations: CoverageLocation[]) =>
  GAPS.map(({ status, label }) => ({ status, label, names: locations.filter((l) => l.is_supported && l.status === status).map((l) => l.name) }))
    .filter((gap) => gap.names.length > 0);

export function filterCoverage(locations: CoverageLocation[], query: string, status: CoverageStatus | ''): CoverageLocation[] {
  const words = query.toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return locations.filter((l) => (!status || l.status === status)
    && words.every((word) => [l.name, ...l.paths.map((p) => p.to_name)].join(' ').toLocaleLowerCase().includes(word)));
}

// ---------- One location's results, by where they came from ----------
// A drill gives one location a dozen results that share a date, a net and a
// radio, so those are said once, with the names listed by result and channel.
export interface ResultGroup {
  key: string;
  first: CoveragePath;
  lines: { key: string; label: string; names: string[] }[];
  /** "N0ABC: FT-891, 25W, set up for the day". */
  radios: string[];
  /** What was noted about one other end. */
  notes: string[];
}

export function groupResults(paths: CoveragePath[]): ResultGroup[] {
  const groups = new Map<string, ResultGroup>();
  for (const path of paths) {
    const key = path.net_id !== null ? `net-${path.net_id}` : `entry-${path.entry_id}`;
    const group = groups.get(key) ?? { key, first: path, lines: [], radios: [], notes: [] };
    groups.set(key, group);
    // A repeater is its own channel; anything else says when none was recorded.
    const channel = path.channel ?? (path.to_kind === 'repeater' ? null : 'channel not recorded');
    const label = [RESULT_LABELS[path.result], channel].filter(Boolean).join(', ');
    const line = group.lines.find((l) => l.key === label);
    if (line) line.names.push(path.to_name); else group.lines.push({ key: label, label, names: [path.to_name] });
    for (const radio of path.radios) {
      const text = [radio.callsign, describeRadio(radio)].filter(Boolean).join(': ');
      if (!group.radios.includes(text)) group.radios.push(text);
    }
    if (path.note) group.notes.push(`${path.to_name}: ${path.note}`);
  }
  // The server sends the newest first.
  return [...groups.values()];
}

/** "5 locations, 3 reach the EOC" on the team's page. */
export function coverageTileText(list: { locations: Pick<CoverageLocation, 'status'>[]; has_hub: boolean } | undefined): string {
  if (!list) return 'Which locations reach each other';
  const tested = list.locations.filter((l) => !['untested', 'hub', 'repeater'].includes(l.status));
  if (!tested.length) return 'Nothing tested yet';
  if (!list.has_hub) return `${tested.length} tested`;
  const reach = tested.filter((l) => l.status === 'two_way' || l.status === 'relay').length;
  return `${reach} of ${list.locations.filter((l) => l.status !== 'hub' && l.status !== 'repeater').length} reach the EOC`;
}

// ---------- Matching a net's sites ----------
/** A site's choice in the form: a location's id, 'add' for a new one, or '' for not on the list. */
export type MatchChoice = number | 'add' | '';
export const matchChoices = (net: CoverageNet): Record<number, MatchChoice> =>
  Object.fromEntries(net.sites.map((site) => [site.id, site.team_location_id ?? site.suggested_location_id ?? '']));

/** Only the sites whose match differs from what is saved. */
export const changedMatches = (net: CoverageNet, choices: Record<number, MatchChoice>): CoverageSiteMatch[] =>
  net.sites.filter((site) => (choices[site.id] || null) !== site.team_location_id)
    .map((site) => (choices[site.id] === 'add' ? { site_id: site.id, add: true } : { site_id: site.id, location_id: (choices[site.id] as number) || null }));

/** A location chosen for two sites, which the server refuses. */
export function repeatedChoice(choices: Record<number, MatchChoice>): number | undefined {
  const ids = Object.values(choices).filter((c): c is number => typeof c === 'number');
  return ids.find((id, i) => ids.indexOf(id) !== i);
}
