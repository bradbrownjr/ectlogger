// ========== SKIP DATES ==========
// How a schedule's skip dates read on screen, and the form's own checks.
// The server decides which dates a rule lands on (backend
// services/skip_dates.py) and sends them as next_dates; this file only words
// a rule and checks the form before it is sent. weekday is Python's:
// 0 = Monday ... 6 = Sunday.

export type SkipRuleKind = 'date' | 'yearly' | 'nth_weekday' | 'weekday_before';

/** What the add and edit form sends. */
export interface SkipDateInput {
  label: string;
  rule: SkipRuleKind;
  on_date?: string | null;   // YYYY-MM-DD
  month?: number | null;     // 1-12
  day?: number | null;
  weekday?: number | null;   // 0 = Monday
  nth?: number | null;       // 1-5, or -1 for last
}

/** One rule as the server returns it. */
export interface SkipDate extends SkipDateInput {
  id: number;
  template_id: number;
  next_dates: string[];        // where it lands in the next 12 months
  skipped_net_dates: string[]; // which of those the schedule meets
}

export interface SkipDatesList {
  template_id: number;
  rotation_skip_mode: RotationSkipMode;
  can_edit: boolean;
  skip_dates: SkipDate[];
}

export type RotationSkipMode = 'sit_out' | 'wait';

/** Recurring schedule types; skip dates don't apply to the others. */
export const RECURRING_SCHEDULE_TYPES = ['daily', 'weekly', 'monthly'];

export const isRecurringScheduleType = (type: string | undefined | null): boolean =>
  !!type && RECURRING_SCHEDULE_TYPES.includes(type);

export const WEEKDAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
export const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];
const WEEKDAY_SHORT_SUNDAY_FIRST = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTH_SHORT = MONTH_NAMES.map((m) => m.slice(0, 3));

export const NTH_OPTIONS: { value: number; label: string }[] = [
  { value: 1, label: '1st' },
  { value: 2, label: '2nd' },
  { value: 3, label: '3rd' },
  { value: 4, label: '4th' },
  { value: 5, label: '5th' },
  { value: -1, label: 'Last' },
];

/** The choices in the form's "Repeats" menu. */
export const RULE_OPTIONS: { value: SkipRuleKind; label: string }[] = [
  { value: 'date', label: 'One date' },
  { value: 'yearly', label: 'Every year on the same date' },
  { value: 'nth_weekday', label: 'Every year on a weekday of a month' },
  { value: 'weekday_before', label: 'Every year on a weekday on or before a date' },
];

/** Days in a month. Feb has 29 for a yearly rule (it lands in leap years). */
export const daysInMonth = (month: number, allowLeapDay: boolean): number =>
  month === 2 ? (allowLeapDay ? 29 : 28) : new Date(2001, month, 0).getDate();

/** "YYYY-MM-DD" as "Mon Jan 18, 2027", read as a calendar date (no time zone shift). */
export function formatSkipDate(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number);
  const weekday = new Date(y, m - 1, d).getDay();
  return `${WEEKDAY_SHORT_SUNDAY_FIRST[weekday]} ${MONTH_SHORT[m - 1]} ${d}, ${y}`;
}

const nthLabel = (nth: number | null | undefined) =>
  NTH_OPTIONS.find((o) => o.value === nth)?.label ?? '';

/** A rule in words: "3rd Monday of January every year". */
export function describeSkipRule(rule: SkipDateInput): string {
  const month = rule.month ? MONTH_NAMES[rule.month - 1] : '';
  const weekday = rule.weekday != null ? WEEKDAY_NAMES[rule.weekday] : '';
  switch (rule.rule) {
    case 'date':
      return rule.on_date ? formatSkipDate(rule.on_date) : '';
    case 'yearly':
      return `Every year on ${month.slice(0, 3)} ${rule.day}`;
    case 'nth_weekday':
      return `${nthLabel(rule.nth)} ${weekday} of ${month} every year`;
    case 'weekday_before':
      return `The ${weekday} on or before ${month.slice(0, 3)} ${rule.day} every year`;
    default:
      return '';
  }
}

/** The line under a rule saying when it next skips the net. */
export function nextSkipLine(rule: SkipDate, today: string): string {
  if (rule.skipped_net_dates.length) return `Next: ${formatSkipDate(rule.skipped_net_dates[0])}`;
  if (rule.next_dates.length) return `Next: ${formatSkipDate(rule.next_dates[0])} (no net that day)`;
  if (rule.rule === 'date' && rule.on_date) {
    return rule.on_date < today ? 'Date has passed' : 'More than a year away';
  }
  return 'Not in the next 12 months';
}

/** A blank form. */
export const emptySkipDate = (): SkipDateInput => ({
  label: '',
  rule: 'nth_weekday',
  on_date: null,
  month: 1,
  day: 1,
  weekday: 0,
  nth: 1,
});

/** What's wrong with the form, or null when it can be saved. Mirrors the
 * server's checks so the message shows before anything is sent. */
export function skipDateProblem(rule: SkipDateInput): string | null {
  if (!rule.label.trim()) return 'Give the date a name.';
  if (rule.label.trim().length > 100) return 'Use 100 characters or fewer for the name.';
  if (rule.rule === 'date') return rule.on_date ? null : 'Choose a date.';
  if (!rule.month || rule.month < 1 || rule.month > 12) return 'Choose a month.';
  if (rule.rule === 'yearly' || rule.rule === 'weekday_before') {
    const max = daysInMonth(rule.month, rule.rule === 'yearly');
    if (!rule.day || rule.day < 1 || rule.day > max) return "That month doesn't have that day.";
  }
  if (rule.rule !== 'yearly' && (rule.weekday == null || rule.weekday < 0 || rule.weekday > 6)) {
    return 'Choose a day of the week.';
  }
  if (rule.rule === 'nth_weekday' && !NTH_OPTIONS.some((o) => o.value === rule.nth)) {
    return 'Choose which week of the month.';
  }
  return null;
}

/** Only the fields the rule uses, ready to send. */
export function skipDatePayload(rule: SkipDateInput): SkipDateInput {
  const base = { label: rule.label.trim(), rule: rule.rule };
  switch (rule.rule) {
    case 'date':
      return { ...base, on_date: rule.on_date };
    case 'yearly':
      return { ...base, month: rule.month, day: rule.day };
    case 'nth_weekday':
      return { ...base, month: rule.month, weekday: rule.weekday, nth: rule.nth };
    case 'weekday_before':
      return { ...base, month: rule.month, day: rule.day, weekday: rule.weekday };
  }
}

/** Today's date as "YYYY-MM-DD" in the browser's time zone. */
export function todayIso(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}
