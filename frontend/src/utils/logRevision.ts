// The date formatter follows the document that owns the footer.
export function revisionFooter(
  number: number | null | undefined,
  at: string | null | undefined,
  formatDate: (date: string) => string,
  /** When the log this one replaces was sent, for a net reopened after closing. */
  replaces?: string | null,
): string {
  // The log as sent is revision 0 and prints no revision mark; the first
  // correction is Revision 1.
  return [number && at ? `Revision ${number}, ${formatDate(at)}` : '', replaces ? `Replaces the log sent ${formatDate(replaces)}` : ''].filter(Boolean).join('. ');
}

export interface RevisionRow {
  corrected?: boolean;
  deleted?: boolean;
  original_values?: Record<string, any> | null;
  [field: string]: any;
}

/** Compare a displayed field with the values on the first sent log. */
export function revisionPair(row: RevisionRow, path: string[]): { current: any; original: any | undefined } {
  const read = (value: any) => path.reduce((part, key) => part?.[key], value);
  const current = read(row);
  const original = read(row.original_values);
  const same = (a: any, b: any): boolean => {
    if (a == null && b == null) return true;
    if (typeof a !== 'object' || typeof b !== 'object' || a == null || b == null) return a === b;
    const keys = Object.keys(a).sort();
    return keys.length === Object.keys(b).length && keys.every((key) => Object.prototype.hasOwnProperty.call(b, key) && same(a[key], b[key]));
  };
  return { current, original: row.corrected && !row.deleted && row.original_values && !same(current, original) ? original ?? '' : undefined };
}

/** Channels that were present in the first sent copy but no longer in a group. */
export function removedChannels(rows: RevisionRow[]): number[] {
  const channels = (source: RevisionRow[]) => new Set(source.flatMap((row) => [
    ...(row.frequency_id == null ? [] : [row.frequency_id]), ...(row.available_frequencies || []),
  ]));
  const current = channels(rows);
  const original = channels(rows.map((row) => row.original_values || row));
  return [...original].filter((id) => !current.has(id));
}

const CHECK_IN_FIELDS = [
  'callsign', 'name', 'location', 'grid_square', 'skywarn_number', 'weather_observation',
  'power_source', 'power', 'feedback', 'notes', 'relayed_by', 'topic_response', 'poll_response',
  'status', 'frequency_id', 'available_frequencies', 'operating_position', 'coverage_site_id',
  'represents', 'represents_as', 'represents_remote',
  'checked_in_at', 'checked_out_at', 'time_not_recorded', 'in_person',
];

/** Changed fields on a grouped check-in that is not the group's newest row. */
export function changedRevisionFields(row: RevisionRow): { path: string[]; current: any; original: any }[] {
  const custom = new Set([...Object.keys(row.custom_fields || {}), ...Object.keys(row.original_values?.custom_fields || {})]);
  return [...CHECK_IN_FIELDS.map((field) => [field]), ...[...custom].map((field) => ['custom_fields', field])]
    .map((path) => ({ path, ...revisionPair(row, path) }))
    .filter((field) => field.original !== undefined);
}

/** Compare the text a view derives from several fields, such as a place or time. */
export function revisionProjection(row: RevisionRow, project: (value: RevisionRow) => string): { current: string; original: any | undefined } {
  return revisionPair({
    corrected: row.corrected,
    deleted: row.deleted,
    value: project(row),
    original_values: row.original_values ? { value: project(row.original_values) } : null,
  }, ['value']);
}

/** Read an optional revision from a report URL. Invalid values are rejected. */
export function parseRevision(value: string | null): number | null {
  if (value === null) return null;
  if (!/^(0|[1-9]\d*)$/.test(value)) throw new Error('Invalid revision');
  const revision = Number(value);
  if (!Number.isSafeInteger(revision)) throw new Error('Invalid revision');
  return revision;
}

/** Normalize an explicit offset for date formatters that expect UTC or a naive UTC value. */
export function revisionDateInput(value: string): string {
  return /[+-]\d\d:\d\d$/.test(value) ? new Date(value).toISOString() : value;
}

// ========== ROW NUMBERS AND COUNTS THAT SKIP DELETED CHECK-INS ==========
// A deleted check-in stays in a corrected log, struck through, but is not
// counted and takes no row number, so the numbers match the count.

/** Row number per station row, or null for a deleted one. */
export function liveRowNumbers(groups: { row: { deleted?: boolean } }[]): (number | null)[] {
  let n = 0;
  return groups.map((group) => (group.row.deleted ? null : ++n));
}

/** How many rows are not deleted. */
export const liveCount = (rows: { deleted?: boolean }[]): number => rows.filter((row) => !row.deleted).length;
