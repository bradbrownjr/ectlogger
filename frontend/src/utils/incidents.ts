import type { Incident, IncidentKind, CountyLeaders, IncidentPeriod, MemberGroup, StatusReport } from '../services/teamIncidents';
import { span, teamTime } from './tagBoard';

// ========== INCIDENTS ==========
export const INCIDENT_KINDS: Record<IncidentKind, string> = {
  real: 'Real event', drill: 'Drill', exercise: 'Exercise', event: 'Planned event',
};
export const isPractice = (kind: IncidentKind) => kind === 'drill' || kind === 'exercise';

// Each member is in one of these (backend teams/callouts.py member_group).
export const MEMBER_GROUPS: Record<MemberGroup, string> = {
  active: 'Active', iss: 'ISS', reserve: 'Reserve', trainee: 'Trainees', county_leaders: 'County leaders',
};
export const GROUPS: readonly MemberGroup[] = ['active', 'iss', 'reserve', 'trainee'];
/** In the order they are shown. */
export const ALL_GROUPS: readonly MemberGroup[] = [...GROUPS, 'county_leaders'];
const LEFT_OUT = [['no_leader', 'no leader listed'], ['not_shared', 'not shared'], ['no_team', 'no team linked']] as const;
/** "14 people in 9 counties. Not included: Knox (no leader listed); Franklin, York (no team linked)." */
export function countyLeadersText({ membership_ids: { length: people }, counties, left_out }: CountyLeaders): string {
  const who = people ? `${people === 1 ? '1 person' : `${people} people`} in ${counties === 1 ? '1 county' : `${counties} counties`}.` : 'Nobody yet.';
  // By reason, since a section may have most of its counties still to link.
  const missing = LEFT_OUT.map(([key, words]) => [left_out.filter(({ reason }) => reason === key).map(({ name }) => name.replace(/ County$/, '')).join(', '), words])
    .filter(([names]) => names).map(([names, words]) => `${names} (${words})`);
  return missing.length ? `${who} Not included: ${missing.join('; ')}.` : who;
}
export const ISS_NOTE = 'ISS (independent support stations) are active or reserve members who take part only from home or remotely.';

export const REMIND_MINUTES = [5, 10, 15, 30, 60] as const;
export const minutesText = (minutes: number) => minutes === 60 ? '1 hour before' : `${minutes} minutes before`;

/** The period now is in, else the last one that has started, else the first. */
export function currentPeriod(periods: readonly IncidentPeriod[], now = Date.now()): number | null {
  const started = periods.filter((period) => Date.parse(period.starts_at) <= now);
  return (started[started.length - 1] ?? periods[0])?.id ?? null;
}

export const periodLabel = (periods: readonly IncidentPeriod[], id: number | null, zone: string): string => {
  const index = periods.findIndex((period) => period.id === id);
  return index < 0 ? 'No operational period' : `Period ${index + 1}, ${span(periods[index].starts_at, periods[index].ends_at, zone)}`;
};

/** The nets in each period, in order, then those in none. Empty periods stay. */
export function netsByPeriod(incident: Pick<Incident, 'nets' | 'periods'>) {
  const outside = incident.nets.filter((net) => net.period_id === null);
  return [...incident.periods.map((period) => ({ id: period.id as number | null, nets: incident.nets.filter((net) => net.period_id === period.id) })),
    ...(outside.length || !incident.periods.length ? [{ id: null, nets: outside }] : [])];
}

/** The times of a run of nets, as instants. Hours are counted on the clock's own time line, so 24 hours is a day of 24 hours. */
export function runOfNets(first: string, everyHours: number, count: number): string[] {
  const start = Date.parse(first);
  return Array.from({ length: count }, (_, index) => new Date(start + index * everyHours * 3600_000).toISOString());
}

export const answerTo = (report: StatusReport | undefined, question: string) =>
  report?.answers.find((item) => item.question === question)?.answer ?? '';

/** Every question the board shows: the ones asked now, then any older ones a report on it answers. */
export function boardQuestions(asked: readonly { question: string }[], reports: readonly (StatusReport | undefined)[]): string[] {
  return [...new Set([...asked.map((item) => item.question), ...reports.flatMap((report) => report?.answers.map((item) => item.question) ?? [])])];
}

export const NET_STATUS: Record<string, string> = {
  draft: 'Not started', scheduled: 'Not started', lobby: 'Lobby open', active: 'On the air', closed: 'Closed', archived: 'Closed',
};

/** "in 12 minutes" for the notice in the app; a net already due reads "now". */
export function startsIn(at: string, now = Date.now()) {
  const minutes = Math.ceil((Date.parse(at) - now) / 60_000);
  return minutes <= 0 ? 'now' : `in ${minutes} minute${minutes === 1 ? '' : 's'}`;
}

export const openedLine = (incident: Pick<Incident, 'opened_at' | 'closed_at' | 'opened_by'>, zone: string) =>
  [`Opened ${teamTime(incident.opened_at, zone)}${incident.opened_by ? ` by ${incident.opened_by}` : ''}`,
    incident.closed_at && `closed ${teamTime(incident.closed_at, zone)}`].filter(Boolean).join(', ');
