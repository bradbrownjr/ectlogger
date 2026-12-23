import type {
  MonthlyReportData, ReportActivity, ReportChange, ReportRow, ReportValueKey,
} from '../services/teamReport';
import { plural } from './teamHours';

// ========== MONTHLY REPORT ==========
// Words for the Monthly report page. The figures are the server's
// (app/teams/monthly_report.py); nothing here counts anything.

// ---------- The form ----------
// Items 4 to 7 as ARRL's instructions name them. Items 8 to 15 come with the report.
export const NET_ITEMS: { key: ReportValueKey; item: string; label: string }[] = [
  { key: 'members', item: '4', label: 'Total ARES members' },
  { key: 'net_sessions', item: '5', label: 'Net sessions held' },
  { key: 'nts_sessions', item: '6', label: 'Net sessions with an NTS liaison' },
  { key: 'net_participants', item: '7', label: 'Participants in nets' },
];

export const categoryRows = (categories: Record<string, string>) =>
  Object.keys(categories).sort((a, b) => Number(a) - Number(b)) as Exclude<ReportRow, 'net' | 'off'>[];

export const isHours = (key: ReportValueKey) => key.startsWith('hours_');

/** As it is shown and copied: person-hours to one decimal, everything else whole. */
export function formatValue(key: ReportValueKey, value: number | null): string {
  if (value === null) return '';
  return isHours(key) ? value.toFixed(1) : String(value);
}

/** The exact time behind a rounded figure. */
export function exactTime(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  const spelled = [hours > 0 && `${hours} h`, (rest > 0 || !hours) && `${rest} min`].filter(Boolean).join(' ');
  return `${spelled} (${plural(minutes, 'minute', 'minutes')})`;
}

/** What somebody typed, or null when it can't be used. An empty box is no figure. */
export function typedNumber(key: ReportValueKey, text: string): number | null {
  const trimmed = text.trim();
  if (!trimmed || !/^\d+(\.\d+)?$/.test(trimmed)) return null;
  const value = Number(trimmed);
  return value <= 1_000_000 && (isHours(key) || Number.isInteger(value)) ? value : null;
}

// ---------- Months ----------
export const MONTH_NAMES = Array.from({ length: 12 }, (_, index) => new Date(Date.UTC(2000, index, 1))
  .toLocaleDateString('en-US', { month: 'long', timeZone: 'UTC' }));

export const monthLabel = (month: string) => `${MONTH_NAMES[Number(month.slice(5, 7)) - 1]} ${month.slice(0, 4)}`;

export const monthValue = (year: number, month: number) => `${year}-${String(month).padStart(2, '0')}`;

// ---------- Where an activity is counted ----------
export function rowLabel(row: ReportRow, categories: Record<string, string>): string {
  if (row === 'net') return 'Net session (items 5 and 7)';
  if (row === 'off') return 'Left off the report';
  return `${row}. ${categories[row]}`;
}

/** The choices for one activity: only a net can be a net session. */
export function rowChoices(activity: Pick<ReportActivity, 'net_id'>, categories: Record<string, string>): ReportRow[] {
  const rows: ReportRow[] = [...categoryRows(categories), 'off'];
  return activity.net_id === null ? rows : ['net', ...rows];
}

export const activitiesIn = (activities: readonly ReportActivity[], row: ReportRow) =>
  activities.filter((activity) => activity.row === row);
export const netSessions = (activities: readonly ReportActivity[]) => activities.filter((activity) => activity.net_session);

/** What to save when a drafted text is edited: null (follow the draft) when it was left as drafted. */
export const typedText = (text: string, drafted: string): string | null => (text.trim() === drafted.trim() ? null : text);

// ---------- Since it was submitted ----------
export function changeLine(change: ReportChange): string {
  const name = change.item ? `Item ${change.item}, ${change.label}` : change.label;
  if (change.was === null && change.now === null) return `${name}: the drafted text is different now.`;
  const show = (value: number | null) => value === null ? 'none' : String(value);
  return `${name}: ${show(change.was)} when submitted, ${show(change.now)} now.`;
}

/** The form's lines for printing: item number, name and what goes in the box. */
export function formLines(data: MonthlyReportData): { item: string; label: string; value: string }[] {
  const value = (key: ReportValueKey) => formatValue(key, data.values[key].value);
  return [
    { item: '1', label: 'Section', value: data.header.section.value },
    { item: '2', label: 'Month and year', value: monthLabel(data.month) },
    { item: '3', label: 'Jurisdiction', value: data.header.jurisdiction.value },
    { item: '', label: 'Emergency Coordinator', value: data.header.ec_name.value },
    ...NET_ITEMS.map(({ key, item, label }) => ({ item, label, value: value(key) })),
  ];
}
