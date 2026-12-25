import type { Planned, PlannedAnswer, PlannedPerson, Repeat } from '../services/teamPlanned';
import type { Header } from '../services/teamTagBoards';
import type { CalendarEvent } from './calendarExport';
import { activityKinds, kindLabels, plannedPath } from './activities';

// Activities planned ahead: how their dates and repeats read (app/teams/planned.py makes the dates).

// ========== REPEATING ==========
const ordinals = ['', '1st', '2nd', '3rd', '4th'];
// A calendar day, read in UTC so the browser's own zone can't move it.
const dayOf = (date: string) => new Date(`${date}T00:00Z`);
const nthOf = (date: string) => Math.floor((dayOf(date).getUTCDate() - 1) / 7) + 1;
const isLast = (date: string) => new Date(dayOf(date).getTime() + 7 * 86400000).getUTCMonth() !== dayOf(date).getUTCMonth();
const name = (date: string, options: Intl.DateTimeFormatOptions) => dayOf(date).toLocaleDateString('en-US', { ...options, timeZone: 'UTC' });

/** "Every Thursday", "4th Thursday of each month". date is the first one, as YYYY-MM-DD. */
export function repeatLabel(repeat: Repeat, last: boolean, date: string): string {
  const weekday = name(date, { weekday: 'long' });
  if (repeat === 'weekly') return `Every ${weekday}`;
  if (repeat === 'two_weeks') return `Every other ${weekday}`;
  // A 5th one can only mean the last: most months have four.
  const which = `${last || nthOf(date) > 4 ? 'Last' : ordinals[nthOf(date)]} ${weekday}`;
  if (repeat === 'monthly') return `${which} of each month`;
  return repeat === 'quarterly' ? `${which}, every 3 months` : `${which} of ${name(date, { month: 'long' })}, every year`;
}

export interface RepeatChoice { key: string; repeat: Repeat; last: boolean; label: string }
/** What a date can repeat as. The 4th Thursday is sometimes also the last, and then both are offered. */
export function repeatChoices(date: string): RepeatChoice[] {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return [];
  const make = (repeat: Repeat, last: boolean) => ({ key: last ? `${repeat}-last` : repeat, repeat, last, label: repeatLabel(repeat, last, date) });
  const fifth = nthOf(date) > 4;
  return [make('weekly', false), make('two_weeks', false),
    ...(['monthly', 'quarterly', 'yearly'] as const).flatMap(repeat => [
      ...(fifth ? [] : [make(repeat, false)]), ...(isLast(date) ? [make(repeat, true)] : [])])];
}
/** The choice kept when the date moves: the same one, or the same interval when it can't be the last any more. */
export function repeatChoice(date: string, key: string): RepeatChoice | undefined {
  const choices = repeatChoices(date);
  const interval = key.replace('-last', '');
  return choices.find(item => item.key === key) ?? choices.find(item => item.repeat === interval);
}

// ========== WHEN ==========
/** "Today, 7:00 PM to 9:00 PM", "Thu, Jan 28, 2027, 7:00 PM to 9:00 PM". */
export function planWhen(plan: Pick<Planned, 'starts_at' | 'ends_at' | 'timezone'>, now = new Date()): string {
  const timeZone = plan.timezone;
  const key = (at: Date) => at.toLocaleDateString('en-CA', { timeZone });
  const day = (at: Date) => key(at) === key(now) ? 'Today'
    : at.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric', timeZone });
  const time = (at: Date) => at.toLocaleTimeString(undefined, { timeStyle: 'short', timeZone });
  const [start, end] = [new Date(plan.starts_at), new Date(plan.ends_at)];
  return `${day(start)}, ${time(start)} to ${key(start) === key(end) ? '' : `${day(end)}, `}${time(end)}`;
}
/** "7:00 PM to 9:00 PM", for a sign that serves every date of a repeating activity. */
export function planTimes({ starts_at, ends_at, timezone: timeZone }: Pick<Planned, 'starts_at' | 'ends_at' | 'timezone'>): string {
  return [starts_at, ends_at].map(at => new Date(at).toLocaleTimeString(undefined, { timeStyle: 'short', timeZone })).join(' to ');
}
/** Due today by the team's clock, or already under way, so Start belongs in the list. */
export function isToday(plan: Pick<Planned, 'starts_at' | 'ends_at' | 'timezone'>, now = new Date()): boolean {
  const day = (at: Date) => at.toLocaleDateString('en-CA', { timeZone: plan.timezone });
  return day(new Date(plan.starts_at)) <= day(now) && Date.parse(plan.ends_at) > now.getTime();
}
/** The next one that is going ahead. */
export const nextPlanned = (plans: readonly Planned[] | undefined) => plans?.find(plan => !plan.cancelled && !plan.past);

export function planEvent(team: number, plan: Planned, origin: string): CalendarEvent {
  return {
    uid: `planned-activity-${plan.id}@${new URL(origin).host}`, title: plan.name, start: plan.starts_at, end: plan.ends_at,
    description: [plan.details, ...(plan.training_session?.courses.map(course => course.name) ?? [])].filter(Boolean).join('\n'), location: plan.place ?? '', url: `${origin}${plannedPath(team, plan.id)}`,
  };
}

// ========== WHO'S COMING ==========
export const plannedAnswers: PlannedAnswer[] = ['going', 'maybe', 'no'];
export const answerLabels: Record<PlannedAnswer, string> = { going: 'Going', maybe: 'Maybe', no: "Can't make it" };
/** "4 going, 1 maybe", or nothing before anyone has answered. */
export function comingText({ answers }: Pick<Planned, 'answers'>): string {
  return [answers.going && `${answers.going} going`, answers.maybe && `${answers.maybe} maybe`, answers.no && `${answers.no} can't make it`].filter(Boolean).join(', ');
}
/** People by answer. Those who answered before the time changed are counted with nobody. */
export function answerGroups(people: readonly PlannedPerson[]): { key: string; label: string; people: PlannedPerson[] }[] {
  return [
    ...plannedAnswers.map(answer => ({ key: answer as string, label: answerLabels[answer], people: people.filter(person => person.current && person.answer === answer) })),
    { key: 'earlier', label: 'Answered before the time changed', people: people.filter(person => !person.current) },
  ].filter(group => group.people.length);
}

// ========== THE LAST ONE OF EACH KIND ==========
/** The newest closed activity of each kind, in the order the kinds are offered. */
export function lastOfEachKind(closed: readonly Header[]): Header[] {
  return activityKinds.flatMap(kind => {
    const found = closed.filter(item => item.kind === kind).sort((a, b) => Date.parse(b.opened_at) - Date.parse(a.opened_at))[0];
    return found ? [found] : [];
  });
}
/** The kinds a list holds, with how many of each, for its filter. */
export const kindCounts = (items: readonly Header[]) => activityKinds
  .map(kind => ({ kind, label: kindLabels[kind], count: items.filter(item => item.kind === kind).length })).filter(item => item.count);
