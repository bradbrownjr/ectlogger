import type { TeamLocationFields, TeamLocationType } from '../services/api';
import { guessColumns, guessHeaderRow, readImportedSites, type ColumnMap } from './siteImport';

// ========== TEAM LOCATIONS: IMPORT AN AGENCY'S SITE LIST ==========
// The server reads the file into rows of text (POST /teams/{id}/locations/read-file, nothing saved). Matching its
// columns is the net sites' mapping (utils/siteImport.ts, shared and unchanged); this adds the one thing a team's
// list has that a net's does not, a "supported" column, and shapes each row as a location. The preview and the
// import itself are the server's (POST .../import/preview and .../import).

export { guessColumns, guessHeaderRow };
export type { ColumnMap };

/** Must match backend app/teams/locations.py MAX_IMPORT_ROWS. */
export const MAX_IMPORT_ROWS = 500;

// "Supported", "Staffed", "We staff", "Team supports": a heading that says whether the team staffs the site.
const SUPPORTED_HEADING = /^(supported|staffed|we staff|team supports?|our site)\b/i;
const YES = /^(y|yes|true|1|x|supported|staffed)$/i;

/** The column whose heading says the team staffs the site, or null. */
export function guessSupportedColumn(headers: string[]): number | null {
  const at = headers.findIndex((h) => SUPPORTED_HEADING.test(h.trim()));
  return at < 0 ? null : at;
}

/** A guess at the type from the file's name: "Cumberland PODs.xlsx" is PODs. Shelter is the likeliest list. */
export function typeFromFileName(name: string): TeamLocationType {
  if (/\bpods?\b|distribution/i.test(name)) return 'pod';
  if (/hospital/i.test(name)) return 'hospital';
  if (/fire/i.test(name)) return 'fire_station';
  if (/warming|cooling/i.test(name)) return 'warming_cooling';
  return 'shelter';
}

export type ImportItem = Partial<TeamLocationFields> & Pick<TeamLocationFields, 'name'>;

const cut = (value: string, n: number) => (value.length > n ? value.slice(0, n) : value);

/**
 * The file's rows as locations. The street address, then the town and state, make the address (the place the map
 * and a geocoder read); latitude and longitude, when both are there, make the coordinates. A row is not supported
 * unless the supported column says yes. Rows with no name are counted as skipped.
 */
export function readImportedLocations(
  rows: string[][], headerRow: number, map: ColumnMap, supportedColumn: number | null, defaultState: string, type: TeamLocationType,
): { items: ImportItem[]; skipped: number } {
  const { sites, skipped } = readImportedSites(rows, headerRow, map, defaultState);
  // readImportedSites keeps a row exactly when its name cell has text, in file order, so the rows line up.
  const named = map.name == null ? [] : rows.slice(headerRow + 1).filter((row) => (row[map.name as number] || '').trim());
  const supportedLabel = supportedColumn == null ? '' : cut((rows[headerRow]?.[supportedColumn] || '').trim(), 90);
  const items = sites.map((site, index): ImportItem => {
    const details = site.details ? { ...site.details } : null;
    // The supported column is read into the flag, so it is not also kept as an extra column.
    if (details && supportedLabel) delete details[supportedLabel];
    return {
      name: site.name,
      location_type: type,
      address: cut([site.address, site.location].filter(Boolean).join(', '), 255) || null,
      coordinates: site.latitude && site.longitude ? `${site.latitude}, ${site.longitude}` : null,
      notes: site.notes || null,
      details: details && Object.keys(details).length ? details : null,
      is_supported: supportedColumn != null && YES.test((named[index]?.[supportedColumn] || '').trim()),
    };
  });
  return { items, skipped };
}
