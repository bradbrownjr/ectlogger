import { describe, expect, it } from 'vitest';
import type { CalloutAnswer, CalloutAttempt, CalloutCounts, CalloutList, CalloutListedPerson, CalloutOptions } from '../services/teamCallouts';
import {
  ANSWERS, answered, answerInput, answerSource, answerText, audienceText, callsFirst, calloutsTileText, chosenIds, countItems, EMPTY_REQUEST, leftOutText, leftTeam,
  openCalloutsNote, OPEN_STAGES, reachedText, requestDraft, requestInput, requestIsBlank, requestLines, STAGES, textCost, textedText, timeLines, toCall, toCallReason, waitingForMe, wallTime, wasTexted,
} from './callouts';
import { describeTeamHistory, historyCategory } from './teamHistory';

const ZONE = 'America/New_York';
const NOW = new Date('2026-12-23T23:00:00Z'); // 6:00 PM in Maine
const answer = (extra: Partial<CalloutAnswer> = {}): CalloutAnswer => ({
  id: 1, revision: 1, answer: 'available', available_from: null, available_until: null, note: null, channel: 'app', at: '2026-12-23T22:30:00Z',
  recorded_at: '2026-12-23T22:30:00Z', recorded_by: null, ...extra,
});
const attempt = (extra: Partial<CalloutAttempt> = {}): CalloutAttempt => ({
  id: 1, channel: 'phone', reached: true, at: '2026-12-23T22:10:00Z', note: null, recorded_at: '2026-12-23T22:10:00Z', recorded_by: 'Dana', ...extra,
});
const person = (id: number, extra: Partial<CalloutListedPerson> = {}): CalloutListedPerson => ({
  membership_id: id, name: `Person ${id}`, callsign: null, left_team: false, added_at: null, added_by: null, emailed_at: null, text: null, replies: [], phones: null, ok_to_call: null,
  attempts: [], answers: [], to_call: null, may_record: true, ...extra,
});
const counts: CalloutCounts = { people: 5, reached: 2, no_answer: 1, acknowledged: 1, available: 1, unavailable: 1, needs_call: 1, earlier: 0, left_team: 1 };

describe('deployment words', () => {
  it('says what each stage asks, and opens at any but closed', () => {
    expect(OPEN_STAGES).toEqual(['normal', 'advisory', 'standby', 'activated', 'demobilizing']);
    expect(Object.values(STAGES).every((stage) => stage.label && stage.asks)).toBe(true);
  });

  it('reads silence as no answer yet, whatever the calls did', () => {
    expect(answerText(undefined, ZONE)).toBe('No answer yet');
    expect(reachedText(person(1), ZONE, NOW)).toBe('Not called yet');
    const reached = person(1, { attempts: [attempt()], to_call: 'no_answer' });
    expect(reachedText(reached, ZONE, NOW)).toMatch(/^Reached by phone, 5:10\sPM · 1 call$/);
    expect(toCallReason(reached)).toBe('No answer yet');
    expect(reachedText(person(1, { attempts: [attempt({ reached: false }), attempt({ id: 2, reached: false })] }), ZONE, NOW)).toMatch(/^Not reached · 2 calls, last 5:10\sPM$/);
  });

  it('tells a member that available is not an assignment', () => {
    expect(ANSWERS.available.means).toBe('This is not an assignment. Wait to be given one.');
  });

  it('gives available its times', () => {
    expect(answerText(answer(), ZONE, NOW)).toBe('Available');
    expect(answerText(answer({ available_from: '2026-12-24T00:00:00Z', available_until: '2026-12-24T03:00:00Z' }), ZONE, NOW)).toMatch(/^Available, 7:00\sPM to 10:00\sPM$/);
    expect(answerText(answer({ available_until: '2026-12-24T03:00:00Z' }), ZONE, NOW)).toMatch(/^Available, until 10:00\sPM$/);
  });

  it('keeps each count apart', () => {
    expect(countItems(counts).map(({ label, value }) => `${label} ${value}`)).toEqual([
      'Reached 2', 'No answer yet 1', 'Acknowledged 1', 'Available 1', 'Unavailable 1', 'Need a call 1']);
  });

  it('says who it went to', () => {
    const audience = { unit_ids: [], groups: [], units: ['North', 'South'], count: 1, people: null };
    expect(audienceText({ ...audience, kind: 'team', count: 12 })).toBe('The whole team, 12 people');
    expect(audienceText({ ...audience, kind: 'units' })).toBe('North, South, 1 person');
    expect(audienceText({ ...audience, kind: 'people' })).toBe('Picked by name, 1 person');
  });
});

describe('the page order', () => {
  it('calls whoever asked first, then no answer, then an earlier answer, and nobody who left', () => {
    const people = [person(1, { to_call: 'earlier', answers: [answer()] }), person(2, { to_call: 'no_answer' }), person(3), person(4, { to_call: 'asked' }), person(5, { left_team: true })];
    expect(toCall(people).map((p) => p.membership_id)).toEqual([4, 2, 1]);
    expect(answered(people).map((p) => p.membership_id)).toEqual([3]);
    expect(leftTeam(people).map((p) => p.membership_id)).toEqual([5]);
    expect(toCallReason(people[0])).toBe('Answered version 1, not this one');
  });

  it('leads with the calls once the answer-by time passes, or when there is none', () => {
    const at = (answer_by: string | null, closed_at: string | null = null) => callsFirst({ closed_at, revision: { answer_by } }, NOW);
    expect(at('2026-12-24T00:00:00Z')).toBe(false);
    expect(at('2026-12-23T22:00:00Z')).toBe(true);
    expect(at(null)).toBe(true);
    expect(at('2026-12-23T22:00:00Z', '2026-12-23T22:30:00Z')).toBe(false);
  });

  it('says in words when a time has passed', () => {
    const lines = timeLines({ answer_by: '2026-12-23T22:00:00Z', valid_until: '2026-12-24T00:00:00Z', next_update_at: null }, ZONE, NOW);
    expect(lines.map(({ label }) => label)).toEqual(['Answer by', 'Valid until']);
    expect(lines[0].text).toMatch(/^5:00\sPM \(passed\)$/);
    expect(lines[1].text).toMatch(/^7:00\sPM$/);
  });
});

describe('the team page', () => {
  const item = { id: 1, exercise: false, title: 'Storm', stage: 'standby' as const, program: null, number: 3, asked_number: 2, answer_by: null, valid_until: null, opened_at: '', closed_at: null, included: true, my_answer: null, counts: null };
  const list = (...callouts: CalloutList['callouts']): CalloutList => ({ callouts, may_open: false, sees_all: false, timezone: ZONE });
  it('shows a member the open ones that wait for them', () => {
    const all = list(item, { ...item, id: 2, my_answer: answer({ revision: 1 }) }, { ...item, id: 3, my_answer: answer({ revision: 2 }) }, { ...item, id: 4, included: false }, { ...item, id: 5, closed_at: 'x' });
    expect(waitingForMe(all).map(({ id }) => id)).toEqual([1, 2]);
    expect(waitingForMe(undefined)).toEqual([]);
    expect(calloutsTileText(all)).toBe('4 open');
    expect(calloutsTileText(list())).toBe('None yet');
    expect(calloutsTileText(list({ ...item, closed_at: 'x' }))).toBe('None open');
  });
});

describe('deployment forms', () => {
  it('reads and writes times in the team zone', () => {
    expect(wallTime('2026-12-23T23:00:00Z', ZONE)).toBe('2026-12-23T18:00');
    expect(wallTime(null, ZONE)).toBe('');
    const draft = { answer: 'available' as const, from: '2026-12-23T18:00', until: '', note: ' Home ' };
    expect(answerInput(draft, ZONE)).toEqual({ answer: 'available', available_from: '2026-12-23T23:00:00.000Z', available_until: null, note: 'Home' });
    expect(answerInput({ ...draft, answer: 'needs_call' }, ZONE).available_from).toBeNull();
  });

  it('counts who a choice covers', () => {
    const options = { people: [{ membership_id: 1, name: null, callsign: null, unit_ids: [10] }, { membership_id: 2, name: null, callsign: null, unit_ids: [11] }, { membership_id: 3, name: null, callsign: null, unit_ids: [] }],
      unit_covers: { 10: [10, 11], 11: [11] } } as unknown as CalloutOptions;
    expect(chosenIds(options, 'team', [], [])).toEqual([1, 2, 3]);
    expect(chosenIds(options, 'units', [10], [])).toEqual([1, 2]);
    expect(chosenIds(options, 'units', [11], [])).toEqual([2]);
    expect(chosenIds(options, 'people', [], [3, 99])).toEqual([3]);
    expect(leftOutText({ historical: 2, interested: 1 })).toBe('2 former, 1 interested');
  });
});

describe('the request record', () => {
  it('says when the request or the authorization is not recorded', () => {
    expect(requestLines(null, ZONE)).toEqual([{ label: 'Requested by', text: 'Not recorded' }, { label: 'Authorized by', text: 'Not recorded' }]);
  });
  it('reads the name an activity already carries, until the request has its own', () => {
    const authorized = (request: Parameters<typeof requestLines>[0]) => requestLines(request, ZONE, NOW, 'Pat Moody').find(({ label }) => label === 'Authorized by')?.text;
    expect(authorized(null)).toBe('Pat Moody');
    expect(authorized({ ...requestInput({ ...EMPTY_REQUEST, authorized_by: 'Director' }, ZONE), agency: null, recorded_at: '', recorded_by: null, version: 1 })).toBe('Director');
  });
  it('keeps what is entered', () => {
    expect(requestIsBlank(EMPTY_REQUEST)).toBe(true);
    const draft = { ...EMPTY_REQUEST, agency_id: '4', requested_by: ' Duty officer ', method: 'phone', requested_at: '2026-12-23T17:00' };
    expect(requestIsBlank(draft)).toBe(false);
    const sent = requestInput(draft, ZONE);
    expect(sent).toEqual({ agency_id: 4, requested_by: 'Duty officer', requested_at: '2026-12-23T22:00:00.000Z', method: 'phone', authorized_by: null, authorized_at: null, incident_number: null, limits: null });
    const saved = { ...sent, agency: 'County EMA', recorded_at: '', recorded_by: null, version: 1 };
    expect(requestDraft(saved, ZONE)).toEqual({ ...draft, requested_by: 'Duty officer' });
    expect(requestLines(saved, ZONE, NOW).map(({ label }) => label)).toEqual(['Requested by', 'Request made', 'Authorized by']);
    expect(requestLines(saved, ZONE, NOW)[0].text).toBe('Duty officer, County EMA');
  });
});

describe('openCalloutsNote', () => {
  const item = (title: string, closed_at: string | null = null) => ({ title, closed_at });
  it('names only the open ones, and says nothing without any', () => {
    expect(openCalloutsNote([])).toBe('');
    expect(openCalloutsNote([item('Old storm', '2026-12-01T00:00:00Z')])).toBe('');
    expect(openCalloutsNote([item('Storm'), item('Old storm', '2026-12-01T00:00:00Z')]))
      .toBe('A deployment is still open: Storm. While the team is archived, nobody can answer or change it.');
    expect(openCalloutsNote([item('Storm'), item('Drill')]))
      .toBe('2 deployments are still open: Storm, Drill. While the team is archived, nobody can answer or change them.');
  });
});

describe('deployment history', () => {
  it('names the deployment and says it was an exercise', () => {
    expect(describeTeamHistory({ action: 'callout.opened', details: { callout_id: 1, name: 'Storm', number: 1, exercise: true } })).toBe('Opened a deployment: Storm, version 1, exercise');
    expect(describeTeamHistory({ action: 'callout.emailed', details: { callout_id: 1, name: 'Storm', number: 2, exercise: false, people: 3 } })).toBe('Emailed people about a deployment: Storm, version 2, 3 emails');
    expect(describeTeamHistory({ action: 'callout.revised', details: { name: 'Storm', number: 2, exercise: false } })).toBe('Changed a deployment: Storm, version 2');
    expect(historyCategory('callout.list_printed')).toBe('callouts');
  });
});

describe('texts about a deployment', () => {
  const text = (extra: Partial<NonNullable<CalloutListedPerson['text']>> = {}) =>
    person(1, { text: { status: 'delivered', at: '2026-12-23T22:02:00Z', revision: 1, stopped: false, ...extra } });

  it('says what became of it, and never that they were reached', () => {
    expect(textedText(person(1), ZONE, NOW)).toBe('');
    expect(textedText(text(), ZONE, NOW)).toBe('Texted 5:02 PM, delivered');
    expect(textedText(text({ status: 'unknown' }), ZONE, NOW)).toBe('Texted 5:02 PM, may not have gone');
    expect(textedText(text({ status: 'not_sent' }), ZONE, NOW)).toBe('Text not sent');
    expect(textedText(text({ status: 'failed', stopped: true }), ZONE, NOW)).toBe('No longer takes texts');
    expect(reachedText(text(), ZONE, NOW)).toBe('Not called yet');
  });

  it('offers a closing text only for someone who got one', () => {
    expect([person(1), text(), text({ status: 'failed' }), text({ status: 'not_sent' }), text({ stopped: true })].map(wasTexted)).toEqual([false, true, false, false, false]);
  });

  it('names an answer by text as their own', () => {
    expect(answerSource(answer({ channel: 'text' }), ZONE, NOW)).toBe('By text, 5:30 PM');
  });

  it('shows the cost in dollars, never as nothing', () => {
    expect(textCost(1.35)).toContain('about $1.35.');
    expect(textCost(0.001)).toContain('about $0.01.');
  });
});
