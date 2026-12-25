import type { CapabilityCell, CapabilityCounts, CapabilityCounty, CapabilityEoc, CapabilitySearch } from '../services/sectionCapabilities';
import { STATION_BANDS, STATION_FUNCTIONS, STATION_MODES, STATION_PATHS } from './teamStations';

export const ALL_HF = 'all_hf';
export const CAPABILITY_BANDS = [ALL_HF, ...STATION_BANDS];
export const bandLabel = (band: string) => band === ALL_HF ? 'All HF' : band;

export function readCapabilitySearch(q: string | null): CapabilitySearch {
  let search: Partial<CapabilitySearch> = {};
  try {
    search = JSON.parse(q ?? '{}') ?? {};
  } catch {
    // The API explains an invalid search link. Use empty choices in the form.
  }
  const choices = (values: unknown, allowed: string[]) =>
    Array.isArray(values) ? allowed.filter((value) => values.includes(value)) : [];
  return {
    bands: choices(search.bands, CAPABILITY_BANDS),
    modes: choices(search.modes, STATION_MODES),
    function: STATION_FUNCTIONS.find(({ id }) => id === search.function)?.id ?? null,
    path: STATION_PATHS.find(({ id }) => id === search.path)?.id ?? null,
    backup_power: search.backup_power === true,
    tested: search.tested === true,
  };
}

export const canSearchCapabilities = (search: CapabilitySearch) =>
  Boolean(search.bands.length || search.modes.length || search.function || search.path || search.backup_power || search.tested);

const MEMBER_LABELS = { not_shared: 'Not shared', no_team: 'No team on ECTLogger' };
export const LINE_STATUS = { reported: 'Reported', tested: 'Tested', not_sure: 'Not sure' };
// With "Tested only" on, there may be reports without a test, so it can't say none were reported.
export const noneText = (testedOnly: boolean) => testedOnly ? 'None tested' : 'None reported';
export const eocStatus = (status: CapabilityEoc['status'], testedOnly: boolean) =>
  status === 'none_reported' ? noneText(testedOnly) : status === 'not_stated' ? 'Not stated' : LINE_STATUS[status];

export function capabilityCountyKey(county: CapabilityCounty) {
  return county.county_id === null ? `team-${county.team_id}` : `county-${county.county_id}`;
}

/** One word for a table cell: the best answer from the county's members or its EOCs. Its details say which, and how many. */
export function cellWord(cell: CapabilityCell, status: CapabilityCounty['member_status'], testedOnly: boolean) {
  const { members } = cell;
  const eocs = cell.eocs?.map((eoc) => eoc.status) ?? [];
  if (members?.tested || eocs.includes('tested')) return 'Tested';
  if (!testedOnly && (members?.reported || eocs.includes('reported'))) return 'Reported';
  if (!testedOnly && (members?.needs_confirmation || eocs.includes('not_sure'))) return 'Not sure';
  // A county that shares nothing, and has no team here, says so under its name.
  return status === 'shared' ? 'None' : '-';
}

export function memberDetail(counts: CapabilityCounts | null, status: CapabilityCounty['member_status']) {
  if (status !== 'shared') return MEMBER_LABELS[status];
  if (!counts) return noneText(false);
  return [
    counts.reported ? `${counts.reported} reported` : 'None reported',
    counts.tested && `${counts.tested} tested`,
    counts.needs_confirmation && `${counts.needs_confirmation} not sure`,
    counts.not_stated && `${counts.not_stated} not stated`,
  ].filter(Boolean).join(', ');
}

export function eocPower(power: CapabilityEoc['backup_power']) {
  if (power === 'fixed') return 'Fixed backup power';
  if (power === 'none') return 'Backup power unavailable';
  return power === null ? 'Backup power not stated' : 'Needs a generator brought in';
}
