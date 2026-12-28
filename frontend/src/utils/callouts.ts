import type {
  AnswerInput, Callout, CalloutAnswer, CalloutAnswerKind, CalloutCounts, CalloutList, CalloutListedPerson, CalloutOptions,
  CalloutRevision, CalloutStage, CalloutVoice, AudienceKind, RequestMethod, ServiceRequest, ServiceRequestFields, TextPreview, TextPreviewInput,
} from '../services/teamCallouts';
import type { MemberGroup } from '../services/teamIncidents';
import { instant, teamTime, zoneName } from './tagBoard';

// ========== CALLOUTS ==========
// The words and arithmetic for the callout pages (pages/teams/TeamCallout*.tsx) and the printed call list.
// "Reaching someone is not the same as them answering, answering is not the same as being available, being
// available is not the same as being assigned, and none of those is deployment authority." No function here
// works one of these out from another, and silence reads "No answer yet".

/** The heading over a callout that is for practice, on every page and print. */
export const EXERCISE_HEADING = 'EXERCISE';
export const EXERCISE_TEXT = 'This deployment is for practice. It is not a real emergency.';

// ---------- Stages ----------
// The stored value's name and what it asks people to do (TEAM-ACTIVATION-CALLOUTS.md 5.14). A team's own words
// for the task are the callout's instructions, shown under this.
export const STAGES: Record<CalloutStage, { label: string; asks: string }> = {
  normal: { label: 'Normal', asks: 'Nothing is asked of you.' },
  advisory: { label: 'Advisory', asks: "Watch conditions and listen on the team's channels. Stay where you are." },
  standby: { label: 'Standby', asks: 'Say whether you are available, and wait for an assignment.' },
  activated: { label: 'Activated', asks: 'Go only to the assignment you are given.' },
  demobilizing: { label: 'Demobilizing', asks: 'Finish your assignment and report out.' },
  closed: { label: 'Closed', asks: 'Nothing more is asked of you.' },
};
/** A callout opens at any stage but closed. */
export const OPEN_STAGES = (Object.keys(STAGES) as CalloutStage[]).filter((stage) => stage !== 'closed');

// ---------- Answers ----------
export const ANSWERS: Record<CalloutAnswerKind, { label: string; own: string; means: string }> = {
  available: { label: 'Available', own: "I'm available", means: 'This is not an assignment. Wait to be given one.' },
  unavailable: { label: 'Unavailable', own: "I'm not available", means: '' },
  acknowledged: { label: 'Acknowledged', own: "I've read it", means: "You haven't said whether you are available." },
  needs_call: { label: 'Needs a call', own: 'Call me', means: 'You go on the list of people to call.' },
};
export const ANSWER_ORDER: CalloutAnswerKind[] = ['available', 'unavailable', 'acknowledged', 'needs_call'];
export const VOICES: Record<CalloutVoice, string> = { phone: 'Phone', radio: 'Radio' };
export const METHODS: Record<RequestMethod, string> = { phone: 'By phone', radio: 'By radio', in_person: 'In person', written: 'In writing' };
export const NOT_RECORDED = 'Not recorded';
export const NO_ANSWER = 'No answer yet';

const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** "Available, 6:00 PM to 10:00 PM". */
export function answerText(answer: Pick<CalloutAnswer, 'answer' | 'available_from' | 'available_until'> | null | undefined, zone: string, now = new Date()): string {
  if (!answer) return NO_ANSWER;
  const from = teamTime(answer.available_from, zone, now);
  const until = teamTime(answer.available_until, zone, now);
  const times = from && until ? `${from} to ${until}` : from ? `from ${from}` : until && `until ${until}`;
  return [ANSWERS[answer.answer].label, times].filter(Boolean).join(', ');
}

/** "In the app, 6:04 PM" or "By phone, 6:04 PM, recorded by Dana". */
export function answerSource(answer: CalloutAnswer, zone: string, now = new Date()): string {
  const how = answer.channel === 'app' ? 'In the app' : answer.channel === 'text' ? 'By text' : `By ${VOICES[answer.channel].toLowerCase()}`;
  return [how, teamTime(answer.at, zone, now), answer.recorded_by && `recorded by ${answer.recorded_by}`].filter(Boolean).join(', ');
}

/** The calls to one person: "Reached by phone, 6:02 PM. 2 calls." or "Not reached, 1 call." or "Not called yet." It says
 * nothing about what they answered. */
export function reachedText(person: Pick<CalloutListedPerson, 'attempts'>, zone: string, now = new Date()): string {
  const { attempts } = person;
  if (!attempts.length) return 'Not called yet';
  const reached = attempts.find((attempt) => attempt.reached);
  const calls = count(attempts.length, 'call');
  return reached ? `Reached by ${VOICES[reached.channel].toLowerCase()}, ${teamTime(reached.at, zone, now)} · ${calls}`
    : `Not reached · ${calls}, last ${teamTime(attempts[0].at, zone, now)}`;
}

// ---------- Texts ----------
const TEXT_STATUS = { sending: 'sending', sent: 'sent', delivered: 'delivered', failed: "didn't go through", unknown: 'may not have gone' } as const;
/** "Texted 6:02 PM, delivered". Delivered is about the phone; it is not being reached, or an answer. */
export function textedText({ text }: Pick<CalloutListedPerson, 'text'>, zone: string, now = new Date()): string {
  if (!text) return '';
  if (text.stopped) return 'No longer takes texts';
  if (text.status === 'not_sent') return 'Text not sent';
  return `Texted ${teamTime(text.at, zone, now)}, ${TEXT_STATUS[text.status]}`;
}
/** A text about it went to this person, so one saying it is closed makes sense. */
export const wasTexted = ({ text }: Pick<CalloutListedPerson, 'text'>) => text !== null && !text.stopped && !['not_sent', 'failed'].includes(text.status);
/** What the version in force says, to preview its text. Everyone on it, until an audience is named. */
export const textAsk = ({ id, exercise, revision }: Pick<Callout, 'id' | 'exercise' | 'revision'>): TextPreviewInput => ({
  callout_id: id, exercise, title: revision.title, stage: revision.stage, answer_by: revision.answer_by, audience: null,
});
export const WITHOUT_TEXT: Record<TextPreview['without'][number]['reason'], string> = {
  no_account: 'no ECTLogger account', not_signed_up: 'not signed up for texts', same_phone: 'shares a phone with someone here',
  other_team: "on their county's team, not yours",
};
/** Said beside the cost, to whoever is about to send (wording: Brad, 2026-12-25). */
export const textCost = (dollars: number) => 'Texts cost money to send, so please keep them for emergencies and important events. '
  + `This one costs about $${Math.max(dollars, 0.01).toFixed(2)}.`;

/** Why somebody is on the call list. */
export function toCallReason(person: Pick<CalloutListedPerson, 'to_call' | 'answers'>): string {
  if (person.to_call === 'asked') return 'Asked for a call';
  if (person.to_call === 'earlier') return `Answered version ${person.answers[0]?.revision}, not this one`;
  return person.to_call ? NO_ANSWER : '';
}

// ---------- The page's order ----------
const CALL_ORDER = { asked: 0, no_answer: 1, earlier: 2 } as const;
/** People to call: whoever asked for one, then no answer, then an answer to an earlier version. Each keeps the server's
 * name order. */
export const toCall = (people: readonly CalloutListedPerson[]) =>
  people.filter((person) => person.to_call).sort((a, b) => CALL_ORDER[a.to_call!] - CALL_ORDER[b.to_call!]);
export const answered = (people: readonly CalloutListedPerson[]) => people.filter((person) => !person.to_call && !person.left_team);
export const leftTeam = (people: readonly CalloutListedPerson[]) => people.filter((person) => person.left_team);

const passed = (time: string | null, now: Date) => time !== null && new Date(time) <= now;
/** The call list comes first once the answer-by time has passed, or when there is none to wait for. */
export const callsFirst = (callout: Pick<Callout, 'closed_at'> & { revision: Pick<CalloutRevision, 'answer_by'> }, now = new Date()) =>
  !callout.closed_at && (callout.revision.answer_by === null || passed(callout.revision.answer_by, now));

/** Its times, each in words: "Answer by 6:00 PM (passed)". */
export function timeLines(revision: Pick<CalloutRevision, 'answer_by' | 'valid_until' | 'next_update_at'>, zone: string, now = new Date()) {
  const line = (label: string, time: string | null, after: string) =>
    time && { label, text: `${teamTime(time, zone, now)}${passed(time, now) ? ` (${after})` : ''}`, late: passed(time, now) };
  return [line('Answer by', revision.answer_by, 'passed'), line('Valid until', revision.valid_until, 'expired'),
    line('Next update', revision.next_update_at, 'due')].filter((item): item is { label: string; text: string; late: boolean } => Boolean(item));
}
export const isExpired = (item: Pick<CalloutRevision, 'valid_until'>, now = new Date()) => passed(item.valid_until, now);

/** Each fact by its own number, in the order they are worked. They overlap and add up to nothing. */
export function countItems(counts: CalloutCounts): { label: string; value: number }[] {
  return [
    { label: 'Reached', value: counts.reached }, { label: NO_ANSWER, value: counts.no_answer },
    { label: 'Acknowledged', value: counts.acknowledged }, { label: 'Available', value: counts.available },
    { label: 'Unavailable', value: counts.unavailable }, { label: 'Need a call', value: counts.needs_call },
  ];
}
export const peopleText = (counts: CalloutCounts) =>
  [count(counts.people, 'person', 'people'), counts.left_team > 0 && `${counts.left_team} left the team`].filter(Boolean).join(', ');

export function audienceText(audience: NonNullable<CalloutRevision['audience']>): string {
  const who = count(audience.count, 'person', 'people');
  if (audience.kind === 'team') return `The whole team, ${who}`;
  return audience.kind === 'units' ? `${audience.units.join(', ')}, ${who}` : `Picked by name, ${who}`;
}

// ---------- The team's page ----------
/** "2 open" for staff; a member is told of the ones that name them. */
export function calloutsTileText(list: CalloutList): string {
  const all = [...list.callouts, ...list.from_section ?? []];
  const open = all.filter((item) => !item.closed_at).length;
  return open ? `${open} open` : all.length ? 'None open' : 'None yet';
}
/** Open callouts that ask this person and have no answer from them, or one only to an earlier version. */
export const waitingForMe = (list: CalloutList | undefined) =>
  list?.callouts.filter((item) => item.included && !item.closed_at && (item.my_answer?.revision ?? 0) < item.asked_number) ?? [];

// ---------- Forms ----------
/** An ISO time as a datetime-local box shows it in the team's zone. The other way is tagBoard.ts instant(). */
export function wallTime(value: string | null, zone: string): string {
  return value ? new Date(value).toLocaleString('sv-SE', { timeZone: zone, dateStyle: 'short', timeStyle: 'short' }).replace(' ', 'T') : '';
}
export const zoneNote = (zone: string) => `Times are ${zoneName(zone)}.`;
const blank = (value: string) => value.trim() || null;

export interface AnswerDraft { answer: CalloutAnswerKind | ''; from: string; until: string; note: string }
export const EMPTY_ANSWER: AnswerDraft = { answer: '', from: '', until: '', note: '' };
/** Times are sent only with Available. */
export function answerInput(draft: AnswerDraft & { answer: CalloutAnswerKind }, zone: string): AnswerInput {
  const available = draft.answer === 'available';
  return { answer: draft.answer, available_from: available ? instant(draft.from, zone) : null,
    available_until: available ? instant(draft.until, zone) : null, note: blank(draft.note) };
}

export type RequestDraft = { [K in keyof ServiceRequestFields]: string };
export const EMPTY_REQUEST: RequestDraft = {
  agency_id: '', requested_by: '', requested_at: '', method: '', authorized_by: '', authorized_at: '', incident_number: '', limits: '',
};
export const requestDraft = (request: ServiceRequest | null, zone: string): RequestDraft => request ? {
  agency_id: request.agency_id?.toString() ?? '', requested_by: request.requested_by ?? '', requested_at: wallTime(request.requested_at, zone),
  method: request.method ?? '', authorized_by: request.authorized_by ?? '', authorized_at: wallTime(request.authorized_at, zone),
  incident_number: request.incident_number ?? '', limits: request.limits ?? '',
} : EMPTY_REQUEST;
export const requestInput = (draft: RequestDraft, zone: string): ServiceRequestFields => ({
  agency_id: Number(draft.agency_id) || null, requested_by: blank(draft.requested_by), requested_at: instant(draft.requested_at, zone),
  method: (draft.method || null) as RequestMethod | null, authorized_by: blank(draft.authorized_by), authorized_at: instant(draft.authorized_at, zone),
  incident_number: blank(draft.incident_number), limits: blank(draft.limits),
});
export const requestIsBlank = (draft: RequestDraft) => Object.values(draft).every((value) => !value.trim());
/** The record's lines. The ones that matter most say "Not recorded" when blank; the rest are left out. */
export function requestLines(request: ServiceRequest | null, zone: string, now = new Date(), authority = ''): { label: string; text: string }[] {
  const when = (time: string | null | undefined) => teamTime(time ?? null, zone, now);
  const line = (label: string, parts: (string | null | undefined | false)[], always = false) => {
    const text = parts.filter(Boolean).join(', ');
    return text || always ? [{ label, text: text || NOT_RECORDED }] : [];
  };
  return [
    ...line('Requested by', [request?.requested_by, request?.agency], true),
    ...line('Request made', [request?.method && METHODS[request.method], when(request?.requested_at)]),
    ...line('Authorized by', [request?.authorized_by || authority, when(request?.authorized_at)], true),
    ...line('Incident number', [request?.incident_number]),
    ...line('Limits', [request?.limits]),
  ];
}

// ---------- Who the form would call ----------
/** The ids a choice covers now. The server works it out again when the callout is saved. */
export function chosenIds(options: CalloutOptions, kind: AudienceKind, unitIds: readonly number[], personIds: readonly number[], groups: readonly MemberGroup[] = []): number[] {
  if (kind === 'people') return options.people.filter((p) => personIds.includes(p.membership_id)).map((p) => p.membership_id);
  if (kind === 'team') return options.people.map((p) => p.membership_id);
  const units = new Set(unitIds.flatMap((id) => options.unit_covers[id] ?? []));
  const chosen = options.people.filter((p) => groups.includes(p.group) || p.unit_ids.some((id) => units.has(id))).map((p) => p.membership_id);
  const leaders = groups.includes('county_leaders') ? options.county_leaders?.membership_ids ?? [] : [];
  return [...new Set([...chosen, ...leaders])];
}
const LEFT_OUT: Record<string, string> = { historical: 'former', interested: 'interested', external: 'external' };
/** "2 former, 1 interested", the records a callout never goes to. */
export const leftOutText = (leftOut: Record<string, number>) =>
  Object.entries(leftOut).map(([stage, n]) => `${n} ${LEFT_OUT[stage] ?? stage}`).join(', ');

/** For the archive confirmation: names the callouts still open, which archiving would freeze. */
export function openCalloutsNote(callouts: readonly { title: string; closed_at: string | null }[]): string {
  const open = callouts.filter((callout) => !callout.closed_at).map((callout) => callout.title);
  if (!open.length) return '';
  return `${open.length === 1 ? 'A deployment is' : `${open.length} deployments are`} still open: ${open.join(', ')}. While the team is archived, nobody can answer or change ${open.length === 1 ? 'it' : 'them'}.`;
}
