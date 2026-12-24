import type { CountyStatus, SectionCounty, SectionReportData } from '../services/sectionReport';
import type { ReportValueKey } from '../services/teamReport';
import { formatValue, NET_ITEMS, typedNumber, categoryRows } from './monthlyReport';

// ========== SECTION REPORT ==========
// Words for the Section report page. The sums are the server's
// (app/teams/section_report.py); nothing here adds anything up.

export const STATUS_LABELS: Record<CountyStatus, string> = {
  reported: 'Reported', entered: 'Entered by the section', waiting: 'Not submitted yet',
  not_shared: 'Not shared', no_report: 'No report', vacant: 'No EC',
};

/** Its figures are in the totals. */
export const isCounted = (county: Pick<SectionCounty, 'status'>) => county.status === 'reported' || county.status === 'entered';

export const nameList = (names: readonly string[]) => names.length < 3 ? names.join(' and ')
  : `${names.slice(0, -1).join(', ')}, and ${names[names.length - 1]}`;

/** What the totals lack, or '' when every awaited county is in them. */
export function incompleteText(data: Pick<SectionReportData, 'missing' | 'counties' | 'vacant'>): string {
  if (!data.missing.length) return '';
  const expected = data.counties.length - data.vacant.length;
  return `Incomplete: ${data.missing.length} of ${expected} ${expected === 1 ? 'county is' : 'counties are'} not in the figures. Missing: ${nameList(data.missing)}.`;
}

/** What one county gave for one figure, in words when it gave none. */
export function countyFigure(county: SectionCounty, key: ReportValueKey): string {
  if (!isCounted(county)) return STATUS_LABELS[county.status];
  return formatValue(key, county.values[key]) || 'Not given';
}

const CHANGES = { added: 'reported since', changed: 'changed its report', removed: 'no longer has a report' } as const;
export const changedText = (change: SectionReportData['changed'][number]) => `${change.name} ${CHANGES[change.what]}.`;

/** A line of the form. Items 8 to 15 hold the number of events, then person-hours. */
export interface FigureLine { item: string; label: string; keys: ReportValueKey[] }
export const netLines: FigureLine[] = NET_ITEMS.map(({ key, item, label }) => ({ item, label, keys: [key] }));
export const eventLines = (categories: Record<string, string>): FigureLine[] => categoryRows(categories).map((row) => ({
  item: row, label: categories[row].replace(/ events$/, ''), keys: [`count_${row}`, `hours_${row}`],
}));

// ---------- Typing in what a county reported ----------
export type TypedValues = Partial<Record<ReportValueKey, string>>;

export const typedValues = (county: SectionCounty): TypedValues => Object.fromEntries(
  Object.entries(county.values).filter(([, value]) => value !== null).map(([key, value]) => [key, String(value)]));

/** The figures to send, and the boxes that can't be read. An empty box is a figure the county didn't give. */
export function readValues(typed: TypedValues): { values: Partial<Record<ReportValueKey, number>>; wrong: ReportValueKey[] } {
  const values: Partial<Record<ReportValueKey, number>> = {};
  const wrong: ReportValueKey[] = [];
  for (const [name, text] of Object.entries(typed)) {
    const key = name as ReportValueKey;
    if (!text.trim()) continue;
    const value = typedNumber(key, text);
    if (value === null) wrong.push(key);
    else values[key] = value;
  }
  return { values, wrong };
}

/** Item 3: a whole number up to 1,000, null to clear it, undefined when it can't be read. */
export function typedPositions(text: string): number | null | undefined {
  if (!text.trim()) return null;
  const value = /^\d{1,4}$/.test(text.trim()) ? Number(text) : NaN;
  return value <= 1000 ? value : undefined;
}
