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
  return `Incomplete: ${data.missing.length} of ${expected} ${expected === 1 ? 'county' : 'counties'} ${data.missing.length === 1 ? 'is' : 'are'} not in the figures. Missing: ${nameList(data.missing)}.`;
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

const PAIR = ['events', 'person-hours'] as const;

/** Who left a line's figures out, one note for both figures when the same counties did. */
export function notGiven(line: FigureLine, totals: SectionReportData['totals']): string[] {
  const names = line.keys.map((key) => nameList(totals[key].not_stated));
  if (names.length === 1 || names[0] === names[1]) return names[0] ? [`Not given by ${names[0]}`] : [];
  return names.flatMap((name, index) => name ? [`${index ? 'Person-hours' : 'Events'} not given by ${name}`] : []);
}

/** The same, a line for each county, for paper: "York: items 7, 9 and 10 person-hours." */
export function notGivenByCounty(data: Pick<SectionReportData, 'categories' | 'totals'>): string[] {
  const found = new Map<string, string[]>();
  for (const { item, keys } of [...netLines, ...eventLines(data.categories)]) {
    const lacking = keys.map((key) => data.totals[key].not_stated);
    for (const name of new Set(lacking.flat())) {
      const only = keys.length === 2 && !lacking.every((names) => names.includes(name)) ? ` ${PAIR[lacking.findIndex((names) => names.includes(name))]}` : '';
      found.set(name, [...(found.get(name) ?? []), `${item}${only}`]);
    }
  }
  return [...found].map(([name, items]) => `${name}: ${items.length === 1 ? 'item' : 'items'} ${nameList(items)}.`);
}

/** One county's part in a line, in words. */
export function countyPart(county: SectionCounty, line: FigureLine): string {
  if (!isCounted(county) || line.keys.length === 1) return countyFigure(county, line.keys[0]);
  const [events, hours] = line.keys.map((key) => county.values[key]);
  if (events === null && hours === null) return 'Not given';
  return [events === null ? 'events not given' : `${events} ${events === 1 ? 'event' : 'events'}`,
    hours === null ? 'person-hours not given' : `${formatValue(line.keys[1], hours)} person-hours`].join(', ');
}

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
