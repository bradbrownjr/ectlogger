import type {
  HoursActivity, HoursEntry, HoursEntryFields, HoursFigures, HoursIssue, HoursPerson, HoursReportData,
} from '../services/teamHours';
import type { Purpose } from '../services/teamTagBoards';
import { activityPath } from './activities';
import { personLabel } from './tagBoard';

// ========== TEAM HOURS ==========
// Words and links for the Hours page. What counts is the server's (app/teams/hours.py);
// nothing here adds, drops or re-judges a minute.

// ---------- Figures ----------
// One decimal from the whole minutes, rounded as the server rounds the team page's
// figures (Python's round(minutes / 60, 1)), so the two never differ.
export function formatHours(minutes: number): string {
  const hours = minutes / 60;
  // x.25 is exact in binary: Python rounds it to the even x.2, toFixed alone would give x.3.
  return `${(minutes % 60 === 15 ? hours - 0.05 : hours).toFixed(1)} h`;
}

/** A team page figure, which the server has already rounded to one decimal. */
export const formatStatHours = (hours: number) => `${hours.toFixed(1)} h`;

export function hoursTileText(stats: { hours_this_month: number | null; hours_this_year?: number | null } | null | undefined): string {
  const month = stats?.hours_this_month;
  if (month == null) return 'Time on nets and activities';
  const year = stats?.hours_this_year;
  return `${formatStatHours(month)} this month${year == null ? '' : `, ${formatStatHours(year)} this year`}`;
}

export const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** The second line of a person's row: which source the hours came from, and what is beside them. */
export function breakdownText(row: HoursFigures, activities?: number): string {
  const overlap = row.overlap_here_minutes + row.overlap_elsewhere_minutes;
  return [
    activities != null && plural(activities, 'activity', 'activities'),
    row.net_minutes > 0 && `Net ${formatHours(row.net_minutes)}`,
    row.board_minutes > 0 && `Tag board ${formatHours(row.board_minutes)}`,
    row.reported_minutes > 0 && `Reported ${formatHours(row.reported_minutes)}`,
    overlap > 0 && `Already counted ${formatHours(overlap)}`,
    row.travel_minutes > 0 && `Travel ${formatHours(row.travel_minutes)}`,
  ].filter(Boolean).join(' · ');
}

/** The one line that explains overlap, or null when nothing was left out. */
export function overlapLine(figures: HoursFigures): string | null {
  const minutes = figures.overlap_here_minutes + figures.overlap_elsewhere_minutes;
  if (!minutes) return null;
  // Under 3 minutes would read as 0.0 h.
  const amount = minutes < 3 ? plural(minutes, 'minute', 'minutes') : formatHours(minutes);
  return `Left out as already counted: ${amount}, when one person had more than one net, tag board or logged time at once.`;
}

/** Most hours first, then by name. */
export function byHours(people: readonly HoursPerson[]): HoursPerson[] {
  return [...people].sort((a, b) => b.minutes - a.minutes || personLabel(a).localeCompare(personLabel(b)));
}

// ---------- Periods ----------
// The period lives in the page address as the API reads it. "" is this month.
export type PeriodMode = 'this-month' | 'last-month' | 'month' | 'quarter' | 'year' | 'dates';

export const PERIOD_LABELS: Record<PeriodMode, string> = {
  'this-month': 'This month',
  'last-month': 'Last month',
  month: 'Month',
  quarter: 'Quarter',
  year: 'Year',
  dates: 'Two dates',
};

const DATES = /^(\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2})$/;

/** Which picker a period belongs to; null for one the API will refuse. */
export function periodMode(period: string): PeriodMode | null {
  if (!period) return 'this-month';
  if (period === 'last-month') return 'last-month';
  if (period === 'this-year' || /^\d{4}$/.test(period)) return 'year';
  if (/^\d{4}-(0[1-9]|1[0-2])$/.test(period)) return 'month';
  if (/^\d{4}-Q[1-4]$/.test(period)) return 'quarter';
  if (DATES.test(period)) return 'dates';
  return null;
}

export interface PeriodParts {
  year: number;
  month: number;
  quarter: number;
  from: string;
  to: string;
}

/** What the pickers show. shown is the range on screen (or today when there is none). */
export function periodParts(period: string, shown: { first_day: string; last_day: string }): PeriodParts {
  const [, from, to] = DATES.exec(period) ?? [];
  const month = Number(shown.first_day.slice(5, 7));
  return {
    year: Number(shown.first_day.slice(0, 4)),
    month,
    quarter: Math.ceil(month / 3),
    from: from ?? shown.first_day,
    to: to ?? shown.last_day,
  };
}

/** The address value for a newly chosen picker, filled from what is on screen. */
export function periodFor(mode: PeriodMode, parts: PeriodParts): string {
  if (mode === 'this-month') return '';
  if (mode === 'last-month') return 'last-month';
  if (mode === 'month') return `${parts.year}-${String(parts.month).padStart(2, '0')}`;
  if (mode === 'quarter') return `${parts.year}-Q${parts.quarter}`;
  if (mode === 'year') return String(parts.year);
  return `${parts.from}..${parts.to}`;
}

/** This year back ten, plus the chosen one when it is outside that. */
export function yearChoices(thisYear: number, chosen: number): number[] {
  const years = Array.from({ length: 11 }, (_, index) => thisYear - index);
  return years.includes(chosen) ? years : [...years, chosen].sort((a, b) => b - a);
}

// ---------- Time that is not in the hours ----------
// Reasons that are about the person's record, not the net or board they were on.
export const RECORD_REASONS: readonly string[] = ['membership_unknown', 'dates_conflict', 'shared_callsign', 'account_not_linked'];
// Of those, the ones staff change on the record's Staff tab (stage, dates, the account invite).
const STAFF_TAB_REASONS: readonly string[] = ['membership_unknown', 'dates_conflict', 'account_not_linked'];

// Logged time is only ever listed for a reason about the person's record.
export type FixPlace = 'record' | HoursIssue['source'];

export interface IssueGroup {
  key: string;
  message: string;
  place: FixPlace;
  reason: string;
  people: HoursIssue[];
}

/** An activity's missing, unconfirmed and unresolved entries, one group per reason and place to fix it. */
export function issueGroups(activity: Pick<HoursActivity, 'missing' | 'unconfirmed' | 'unresolved'>): IssueGroup[] {
  const groups = new Map<string, IssueGroup>();
  for (const issue of [...activity.missing, ...(activity.unconfirmed ?? []), ...activity.unresolved]) {
    const place: FixPlace = RECORD_REASONS.includes(issue.reason) ? 'record' : issue.source;
    const key = `${issue.reason}:${place}`;
    let group = groups.get(key);
    if (!group) {
      group = { key, message: issue.message, place, reason: issue.reason, people: [] };
      groups.set(key, group);
    }
    // The same person can be listed once for the net and once for the board.
    if (!group.people.some((person) => person.membership_id === issue.membership_id)) group.people.push(issue);
  }
  return [...groups.values()];
}

/** What Needs attention reads of an activity, from the Hours page or the Monthly report. */
export type AttentionActivity = Pick<HoursActivity, 'key' | 'name' | 'date' | 'open' | 'net_id' | 'board_ids' | 'missing' | 'unconfirmed' | 'unresolved'>;

/** Activities with something to fix, newest first, and how many entries they hold. */
export function needsAttention<T extends Pick<HoursActivity, 'missing' | 'unconfirmed' | 'unresolved'>>(activities: readonly T[]) {
  const rows = activities.map((activity) => ({ activity, groups: issueGroups(activity) }))
    .filter((row) => row.groups.length).reverse();
  const count = rows.reduce((total, row) => total + row.groups.reduce((sum, group) => sum + group.people.length, 0), 0);
  return { rows, count };
}

/** A person's roster record. staff: the viewer keeps the roster, so a stage or date problem opens their Staff tab. */
export function recordPath(teamId: number, membershipId: number, reason?: string, staff = false): string {
  const tab = staff && reason && STAFF_TAB_REASONS.includes(reason) ? '?tab=staff' : '';
  return `/teams/${teamId}/members/${membershipId}${tab}`;
}

// A long stay opens the net on its Check-out times window (NetView's long_stays).
const LONG_STAY_REASONS: readonly string[] = ['long_net', 'unconfirmed_stay'];
export const netPath = (netId: number, reason?: string) =>
  `/nets/${netId}${reason && LONG_STAY_REASONS.includes(reason) ? '?long_stays=1' : ''}`;
// The one tag board a line has. With several, the Activities tab, where they are all listed.
export const boardPath = (teamId: number, boardIds: readonly number[]) =>
  activityPath(teamId, boardIds.length === 1 ? boardIds[0] : undefined);

export const notCountedRows = (data: Pick<HoursReportData, 'activities'>) =>
  data.activities.filter((activity) => activity.not_counted.length).reverse();

// ---------- Logged time ----------
/** The Log time form as typed. The number boxes hold text, so an empty one isn't 0. */
export interface EntryDraft {
  what: string; purpose: Purpose; day: string; timed: boolean; start: string; end: string;
  hours: string; minutes: string; travelHours: string; travelMinutes: string;
}

const hoursPart = (minutes: number) => (minutes >= 60 ? String(Math.floor(minutes / 60)) : '');
const minutesPart = (minutes: number) => (minutes % 60 ? String(minutes % 60) : '');

export function entryDraft(entry: HoursEntry | undefined, today: string): EntryDraft {
  const total = entry && !entry.start ? entry.minutes : 0;
  const travel = entry?.travel_minutes ?? 0;
  return {
    what: entry?.what ?? '', purpose: entry?.purpose ?? 'other', day: entry?.day ?? today, timed: !entry || !!entry.start,
    start: entry?.start?.slice(0, 5) ?? '', end: entry?.end?.slice(0, 5) ?? '',
    hours: hoursPart(total), minutes: minutesPart(total), travelHours: hoursPart(travel), travelMinutes: minutesPart(travel),
  };
}

function wholeMinutes(hours: string, minutes: string): number | null {
  const [h, m] = [Number(hours || 0), Number(minutes || 0)];
  const total = h * 60 + m;
  return Number.isInteger(h) && Number.isInteger(m) && h >= 0 && m >= 0 && m < 60 && total <= 24 * 60 ? total : null;
}

/** What to send, or null while something is missing or can't be right. */
export function entryFields(draft: EntryDraft): HoursEntryFields | null {
  const travel = wholeMinutes(draft.travelHours, draft.travelMinutes);
  if (!draft.what.trim() || !draft.day || travel === null) return null;
  const about = { what: draft.what.trim(), purpose: draft.purpose, day: draft.day, travel_minutes: travel };
  if (draft.timed) return draft.start && draft.end && draft.start !== draft.end ? { ...about, start: draft.start, end: draft.end } : null;
  const minutes = wholeMinutes(draft.hours, draft.minutes);
  return minutes ? { ...about, minutes } : null;
}

/** "Equipment maintenance · 09:00 to 10:30", or the purpose alone for a total. */
export const entryText = (entry: HoursEntry, purpose: string) =>
  [purpose, entry.start && entry.end && `${entry.start.slice(0, 5)} to ${entry.end.slice(0, 5)}`].filter(Boolean).join(' · ');

/** An activity's own page: its net, its tag board, or for logged time the Hours page on that day. */
export const recordsPath = (teamId: number, activity: Pick<HoursActivity, 'net_id' | 'board_ids' | 'date'>) =>
  activity.net_id != null ? netPath(activity.net_id)
    : activity.board_ids.length ? boardPath(teamId, activity.board_ids)
      : `/teams/${teamId}/hours?period=${activity.date}..${activity.date}`;
