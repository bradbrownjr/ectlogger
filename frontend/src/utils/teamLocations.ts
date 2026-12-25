import type { TeamBackupPower, TeamLocation, TeamLocationFields, TeamLocationType } from '../services/api';
import { parseLocation } from './locationParser';
import { emptyRadioDraft, linesToSend, radioDraftFrom, siteLineText, type SiteRadioDraft } from './siteRadio';

// ========== TEAM LOCATIONS: LABELS, FILTERING AND THE LOCATION FORM ==========
// Pure helpers for pages/teams/TeamLocations.tsx. The values match backend/app/teams/locations.py; what a viewer
// may read is the server's call (a member is sent supported locations by name, type and what works by radio from them).

export const LOCATION_TYPE_LABELS: Record<TeamLocationType, string> = {
  eoc: 'EOC',
  ema_office: 'EMA office',
  shelter: 'Shelter',
  pod: 'POD',
  staging: 'Staging area',
  hospital: 'Hospital',
  fire_station: 'Fire station',
  warming_cooling: 'Warming or cooling center',
  repeater_site: 'Repeater site',
  other: 'Other',
};
export const LOCATION_TYPES = Object.keys(LOCATION_TYPE_LABELS) as TeamLocationType[];

export const locationTypeLabel = (type: string) => LOCATION_TYPE_LABELS[type as TeamLocationType] ?? type;

// ---------- Setting up a radio there ----------
// Montana's Disaster Facility Survey asks the same four about power (TEAM-ROSTER-DATA-POINTS.md section 5).
export const BACKUP_POWER_LABELS: Record<TeamBackupPower, string> = {
  none: 'None',
  generator_spot: 'Place for a portable generator',
  generator_inlet: 'Inlet for a portable generator',
  fixed: 'Generator on site',
};
export const BACKUP_POWERS = Object.keys(BACKUP_POWER_LABELS) as TeamBackupPower[];

/** The radio details recorded for a location, label and text, for its row and for search. */
export const radioFacts = (location: Pick<TeamLocation, 'backup_power' | 'radio_position' | 'antenna_options' | 'installed_radio'>): [string, string][] =>
  ([['Backup power', location.backup_power && BACKUP_POWER_LABELS[location.backup_power]], ['Best spot for a radio', location.radio_position],
    ['Antenna', location.antenna_options], ['Radio there now', location.installed_radio]] as [string, string | null][])
    .filter((fact): fact is [string, string] => Boolean(fact[1]));

// ---------- Sorting and filtering ----------
export type LocationSort = 'name' | 'type';
export type LocationChip = 'all' | 'supported' | 'not_supported' | 'archived';
export const LOCATION_CHIP_LABELS: Record<LocationChip, string> = {
  all: 'All', supported: 'Supported', not_supported: 'Not supported', archived: 'Archived',
};

/** Archived locations last; then by name, or by type (in the order the types are listed) and name. */
export function sortLocations(items: TeamLocation[], sort: LocationSort): TeamLocation[] {
  const byName = (a: TeamLocation, b: TeamLocation) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }) || a.id - b.id;
  return [...items].sort((a, b) => {
    if (a.archived !== b.archived) return a.archived ? 1 : -1;
    if (sort === 'type') {
      const order = LOCATION_TYPES.indexOf(a.location_type) - LOCATION_TYPES.indexOf(b.location_type);
      if (order) return order;
    }
    return byName(a, b);
  });
}

export function matchesChip(location: Pick<TeamLocation, 'archived' | 'is_supported'>, chip: LocationChip): boolean {
  if (chip === 'archived') return location.archived;
  if (chip === 'all') return !location.archived;
  if (location.archived) return false;
  return chip === 'supported' ? location.is_supported : !location.is_supported;
}

/** Search words all appear in the name, type, what works by radio, address, coordinates, notes or an extra column (the last four only when sent). */
export function matchesSearch(location: TeamLocation, query: string): boolean {
  const words = query.toLocaleLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const haystack = [location.name, locationTypeLabel(location.location_type), location.address, location.coordinates, location.notes,
    ...location.radio_capabilities.map(siteLineText), ...radioFacts(location).flat(), ...Object.entries(location.details ?? {}).flat()].filter(Boolean).join(' ').toLocaleLowerCase();
  return words.every((word) => haystack.includes(word));
}

export function filterLocations(items: TeamLocation[], { query, type, chip }: { query: string; type: string; chip: LocationChip }): TeamLocation[] {
  return items.filter((l) => (!type || l.location_type === type) && matchesChip(l, chip) && matchesSearch(l, query));
}

/** The types that appear in the list, in the order the types are listed, for the type chips. */
export const typesInUse = (items: Pick<TeamLocation, 'location_type'>[]): TeamLocationType[] =>
  LOCATION_TYPES.filter((type) => items.some((l) => l.location_type === type));

// ---------- The location form ----------
export interface LocationDraft {
  name: string;
  location_type: TeamLocationType;
  address: string;
  coordinates: string;
  notes: string;
  is_supported: boolean;
  backup_power: TeamBackupPower | '';
  radio_position: string;
  antenna_options: string;
  installed_radio: string;
  radio: SiteRadioDraft;
  shares_station: boolean | null;
}

export const emptyLocationDraft = (): LocationDraft => ({
  name: '', location_type: 'shelter', address: '', coordinates: '', notes: '', is_supported: false,
  backup_power: '', radio_position: '', antenna_options: '', installed_radio: '',
  radio: emptyRadioDraft(), shares_station: null,
});

export const locationDraftFrom = (location: TeamLocation): LocationDraft => ({
  name: location.name, location_type: location.location_type, address: location.address ?? '',
  coordinates: location.coordinates ?? '', notes: location.notes ?? '', is_supported: location.is_supported,
  backup_power: location.backup_power ?? '', radio_position: location.radio_position ?? '', antenna_options: location.antenna_options ?? '',
  installed_radio: location.installed_radio ?? '', radio: radioDraftFrom(location.radio_capabilities), shares_station: location.shares_station,
});

const text = (value: string) => value.trim() || null;

/** What the form sends. The extra columns of an imported list are not edited here, so they are never sent. */
export const locationFields = (draft: LocationDraft): Partial<TeamLocationFields> & Pick<TeamLocationFields, 'name'> => ({
  name: draft.name.trim(), location_type: draft.location_type, address: text(draft.address),
  coordinates: text(draft.coordinates), notes: text(draft.notes), is_supported: draft.is_supported,
  backup_power: draft.backup_power || null, radio_position: text(draft.radio_position), antenna_options: text(draft.antenna_options),
  installed_radio: text(draft.installed_radio), radio_capabilities: linesToSend(draft.radio), shares_station: draft.shares_station,
});

export const locationNameProblem = (name: string) => (name.trim() ? '' : 'Enter a name.');

/**
 * Whether the check-in map would place these coordinates: empty when nothing is typed or it reads, a short
 * warning when it does not. Never blocks the save: a grid square or an address is also fine to keep as text.
 */
export function coordinatesHint(value: string): string {
  if (!value.trim()) return '';
  const parsed = parseLocation(value);
  return parsed && parsed.type !== 'address' ? '' : 'Not read as coordinates or a grid square, so it will not be placed on a map.';
}

// ---------- The team home tile ----------
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** "6 locations, 2 supported" for staff; "2 supported locations" for a member, who is sent only those. */
export function locationsTileText(list: { locations: Pick<TeamLocation, 'archived' | 'is_supported'>[]; may_see_details: boolean } | undefined): string {
  if (!list) return 'Shelters, EOCs and other places';
  const open = list.locations.filter((l) => !l.archived);
  if (!open.length) return 'None yet';
  const supported = open.filter((l) => l.is_supported).length;
  return list.may_see_details
    ? [plural(open.length, 'location', 'locations'), supported > 0 && `${supported} supported`].filter(Boolean).join(', ')
    : `${supported} supported ${supported === 1 ? 'location' : 'locations'}`;
}
