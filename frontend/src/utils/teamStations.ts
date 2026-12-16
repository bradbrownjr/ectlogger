// ========== MEMBER STATIONS, COMBINATIONS, TESTS AND THE STATION SEARCH ==========
// The fixed lists mirror backend app/teams/stations.py (the server rejects anything else).
// An empty band, mode or power-source list means "not stated", never "none".
import type {
  TeamStationCombination, TeamStationFunction, TeamStationKind, TeamStationPart, TeamStationPath, TeamStationReadiness,
  TeamStationRequirement, TeamStationResponse, TeamStationSearch, TeamStationSearchMember, TeamStationSearchResponse,
  TeamStationTest, TeamStationTestResult,
} from '../services/api';
import { equipmentReason } from './teamMemberEquipment';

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

/** A blank station for the Add dialog. */
export const emptyStation = (): Omit<TeamStationResponse, 'id' | 'status' | 'updated_at' | 'version' | 'tests' | 'combinations'>
  & { combinations: TeamStationCombination[] } => ({
  kind: 'home', name: '', bands: [], modes: [], max_power_watts: null, power_sources: [], backup_hours: null,
  antenna: null, notes: null, combinations: [],
});

// ========== COMBINATIONS (5.9 "Capabilities are combinations") ==========
export const STATION_FUNCTIONS: { id: TeamStationFunction; label: string }[] = [
  { id: 'net_control', label: 'Voice net control' },
  { id: 'relay', label: 'Relay' },
  { id: 'messages', label: 'Message origination and delivery' },
  { id: 'winlink_client', label: 'Winlink client' },
  { id: 'winlink_rms', label: 'Winlink RMS gateway' },
  { id: 'packet_bbs', label: 'Packet BBS' },
  { id: 'aprs', label: 'APRS' },
  { id: 'other', label: 'Other' },
];
// A Telnet success is not RF readiness, and a gateway success is not peer-to-peer.
export const STATION_PATHS: { id: TeamStationPath; label: string }[] = [
  { id: 'telnet', label: 'Telnet (internet)' },
  { id: 'rf_gateway', label: 'RF to a gateway' },
  { id: 'rf_peer', label: 'RF peer-to-peer' },
];
export const functionLabel = (id: string | null) => STATION_FUNCTIONS.find((item) => item.id === id)?.label ?? id ?? '';
export const pathLabel = (id: string | null) => STATION_PATHS.find((item) => item.id === id)?.label ?? id ?? '';

/** A Winlink combination (its function is a Winlink one, or its mode is Winlink): only these have a path. */
export const isWinlink = (mode: string | null, fn: string | null) =>
  fn === 'winlink_client' || fn === 'winlink_rms' || mode === 'Winlink';

/** "2m · FM voice · Voice net control", with the path last on a Winlink combination. */
export function combinationText(combination: Pick<TeamStationCombination, 'band' | 'mode' | 'function' | 'path'>): string {
  return [combination.band, combination.mode, functionLabel(combination.function), pathLabel(combination.path)]
    .filter(Boolean).join(' · ');
}

/** The same band, mode, function and path: the server refuses a combination listed twice. */
export const sameCombination = (a: TeamStationCombination, b: TeamStationCombination) =>
  a.band === b.band && a.mode === b.mode && (a.function ?? null) === (b.function ?? null) && (a.path ?? null) === (b.path ?? null);

/** A combination's band, mode, function and path for a station edit: id kept, a path dropped where it can't apply. */
export const combinationToSend = (combination: TeamStationCombination): TeamStationCombination => ({
  ...(combination.id != null ? { id: combination.id } : {}),
  band: combination.band, mode: combination.mode, function: combination.function ?? null,
  path: isWinlink(combination.mode, combination.function) ? combination.path ?? null : null,
});

// ========== READINESS AND TESTS (5.9 "Demonstrated Station Readiness") ==========
type ChipColor = 'default' | 'success' | 'warning' | 'error';

/** The readiness chip: "Worked Mar 4, 2026", "Partly worked Mar 4, 2026", "Last test failed", "Retest needed", "Not tested". */
export function readinessChip(readiness: TeamStationReadiness, date: (day: string) => string): { label: string; color: ChipColor } {
  switch (readiness.state) {
    case 'worked': return { label: `Worked ${date(readiness.worked_on ?? readiness.last_tested_on ?? '')}`, color: 'success' };
    case 'partial': return { label: `Partly worked ${date(readiness.last_tested_on ?? '')}`, color: 'warning' };
    case 'failed': return { label: 'Last test failed', color: 'error' };
    case 'retest': return { label: 'Retest needed', color: 'warning' };
    default: return { label: 'Not tested', color: 'default' };
  }
}

// What changed since a test, in words.
const SETUP_FIELD_LABELS: Record<string, string> = {
  bands: 'band list', modes: 'mode list', max_power_watts: 'most power', power_sources: 'power sources',
  antenna: 'antenna', equipment: 'equipment', band: 'band', mode: 'mode', function: 'function', path: 'Winlink path',
};
/** "Changed since the last test: antenna, power sources", or null when nothing changed. */
export function changedText(changed: string[]): string | null {
  if (!changed.length) return null;
  return `Changed since the last test: ${changed.map((field) => SETUP_FIELD_LABELS[field] ?? field).join(', ')}`;
}

export const TEST_RESULTS: { id: TeamStationTestResult; label: string }[] = [
  { id: 'worked', label: 'Worked' },
  { id: 'partial', label: 'Partly worked' },
  { id: 'failed', label: 'Failed' },
];
export const testResultLabel = (id: string) => TEST_RESULTS.find((item) => item.id === id)?.label ?? id;

/** One test's first line: "Mar 4, 2026 · Worked · 2m · FM voice · RF peer-to-peer". */
export function testLine(test: TeamStationTest, date: (day: string) => string): string {
  return [date(test.tested_on), testResultLabel(test.result), combinationText({ ...test.combination, path: test.path ?? test.combination.path })]
    .join(' · ');
}

/** The folded test history's summary: "3 tests, 1 not reviewed". */
export function testsSummary(tests: TeamStationTest[]): string {
  const waiting = tests.filter((test) => test.status === 'reported').length;
  return [`${tests.length} ${tests.length === 1 ? 'test' : 'tests'}`, waiting ? `${waiting} not reviewed` : '']
    .filter(Boolean).join(', ');
}

// ========== THE ROSTER'S STATION SEARCH (5.10) ==========
// Requirement lines, each holding on one station, joined by all or any. The server decides
// every group (backend stations.search_member); these helpers build the question and word
// the answer.

export const emptyRequirement = (): TeamStationRequirement => ({
  kinds: [], band: null, mode: null, function: null, path: null, power: null, min_watts: null,
});
export const emptySearch = (): TeamStationSearch => ({
  lines: [emptyRequirement()], join: 'all', tested: false, reviewed: false, include: [], training: null,
});

/** A line asks something once any part is set. */
export const requirementActive = (line: TeamStationRequirement) => Boolean(
  line.kinds.length || line.band || line.mode || line.function || line.path || line.power || line.min_watts != null,
);

/** What to send: the lines that ask something, or null when the search asks nothing yet. */
export function searchToSend(search: TeamStationSearch): TeamStationSearch | null {
  const lines = search.lines.filter(requirementActive);
  if (!lines.length && !search.training) return null;
  return { ...search, lines, tested: search.tested || search.reviewed };
}

const ORDERED_KINDS = STATION_KINDS.map((kind) => kind.id);

/**
 * An old Can do link (?bands=2m&modes=FM%20voice&kinds=home&together=one) as a search. A single
 * band and mode in one station is one line. "across", or several bands or modes, is one line
 * per value joined by all: a line names one band and one mode, so several in one station can't
 * be one line. Unknown values are dropped; null when nothing usable is named.
 */
export function searchFromCanDoParams(params: URLSearchParams): TeamStationSearch | null {
  const bands = params.getAll('bands').filter((band) => STATION_BANDS.includes(band));
  const modes = params.getAll('modes').filter((mode) => STATION_MODES.includes(mode));
  const kinds = ORDERED_KINDS.filter((kind) => params.getAll('kinds').includes(kind));
  if (!bands.length && !modes.length && !kinds.length) return null;
  const line = (part: Partial<TeamStationRequirement>) => ({ ...emptyRequirement(), kinds, ...part });
  const one = params.get('together') !== 'across' && bands.length <= 1 && modes.length <= 1;
  const lines = one
    ? [line({ band: bands[0] ?? null, mode: modes[0] ?? null })]
    : [...bands.map((band) => line({ band })), ...modes.map((mode) => line({ mode }))];
  return { ...emptySearch(), lines: lines.length ? lines : [line({})] };
}

/** True when the page address carries an old Can do link. */
export const hasCanDoParams = (params: URLSearchParams) => ['bands', 'modes', 'kinds', 'together'].some((key) => params.has(key));

const PART_LABELS: Record<TeamStationPart, string> = {
  kind: 'station type', band: 'band', mode: 'mode', function: 'function', path: 'Winlink path',
  power: 'power source', watts: 'power in watts',
};
const TEST_GAPS: Record<string, string> = {
  not_tested: 'not tested', failed: 'last test failed', partial: 'last test partly worked', retest: 'retest needed',
  not_reviewed: 'test not reviewed',
};
const stationName = (station: { name: string; kind: string }) => `${station.name} (${kindLabel(station.kind).toLowerCase()})`;

/** One line's result in words, for the secondary text under a member. */
function lineReason(line: TeamStationSearchMember['lines'][number]): string {
  if (line.result === 'no') return `Missing: ${line.missing.map((part) => PART_LABELS[part]).join(', ')}`;
  const where = line.stations.map(stationName).join(', ');
  if (line.result === 'match') return line.from_lists ? `${where}, from its band and mode lists` : where;
  const why = [
    line.lists_only ? 'only its band and mode lists show this' : line.no_combination ? 'no combination recorded for this' : '',
    line.unstated.length ? `not stated: ${line.unstated.map((part) => PART_LABELS[part]).join(', ')}` : '',
    line.test ? TEST_GAPS[line.test] : '',
    equipmentReason(line.equipment),
    line.changed.length ? (changedText(line.changed) ?? '').toLowerCase() : '',
  ].filter(Boolean).join('; ');
  return `${where}: ${why}`;
}

/**
 * Why a member is in their group: the lines that put them there ("Go kit (portable)"; "Line 2:
 * Missing: band") and their required training when it was asked.
 */
export function memberReason(member: TeamStationSearchMember): string {
  if (member.group === 'not_stated') return 'No stations stated';
  const want = member.group === 'matches' ? 'match' : member.group === 'needs_confirmation' ? 'confirm' : 'no';
  const numbered = member.lines.length > 1;
  const lines = member.lines.map((line, index) => ({ line, index })).filter(({ line }) => line.result === want)
    .map(({ line, index }) => `${numbered ? `Line ${index + 1}: ` : ''}${lineReason(line)}`);
  const training = member.training;
  if (training?.result === 'no') lines.push(`Required training: ${training.missing} missing`);
  else if (training?.result === 'confirm') lines.push(`Required training: ${training.unchecked} not checked yet`);
  return lines.join('. ');
}

/**
 * Split the roster rows the other filters keep into the search's groups, each row with its reason.
 * A row the server did not return was not searched (another stage, or outside a unit
 * manager's units), so it is in no group.
 */
export function groupBySearch<T extends { id: number }>(rows: T[], result: TeamStationSearchResponse) {
  const byId = new Map(result.members.map((member) => [member.membership_id, member]));
  const groups: Record<'matches' | 'needs_confirmation' | 'does_not_match' | 'not_stated', { row: T; reason: string }[]> = {
    matches: [], needs_confirmation: [], does_not_match: [], not_stated: [],
  };
  for (const row of rows) {
    const member = byId.get(row.id);
    if (member) groups[member.group].push({ row, reason: memberReason(member) });
  }
  return groups;
}
