import { describe, expect, it } from 'vitest';
import {
  applyToEveryone, buildAnswers, fromTimeInput, LongStay, LongStayPerson, stayError, stayLength, stayTime,
  toTimeInput, unconfirmedIds,
} from './longStays';

const stay = (id: number, earliest: string, latest: string): LongStay => ({
  check_in_ids: [id, id + 100], started_at: earliest, ended_at: latest, seconds: 117000,
  last_heard_at: earliest, last_heard_in: 'check_in', suggested_at: earliest, earliest_at: earliest, latest_at: latest,
});

// Forgot to check out on both days of the event
const people: LongStayPerson[] = [{
  callsign: 'W1AW',
  stays: [
    stay(1, '2026-12-19T14:00:39Z', '2026-12-20T13:00:00Z'),
    stay(2, '2026-12-20T13:00:00Z', '2026-12-21T02:00:00Z'),
  ],
}];

describe('long stay answers', () => {
  it('sends only what was answered', () => {
    expect(buildAnswers(people, {}, true)).toEqual([]);
    expect(buildAnswers(people, { 1: { time: '2026-12-19T21:40', whole: false }, 2: { time: '', whole: true } }, true)).toEqual([
      { check_in_ids: [1, 101], checked_out_at: '2026-12-19T21:40:00.000Z' },
      { check_in_ids: [2, 102], whole_time: true },
    ]);
  });

  it('puts one time on the stays it fits and leaves the others', () => {
    const drafts = applyToEveryone(people, { 2: { time: '', whole: true } }, '2026-12-19T22:00', true);
    expect(drafts).toEqual({ 1: { time: '2026-12-19T22:00', whole: false }, 2: { time: '', whole: true } });
    expect(applyToEveryone(people, drafts, '', true)).toBe(drafts);
  });

  it('takes the check-in minute and refuses a time outside the stay', () => {
    const first = people[0].stays[0];
    const typed = (time: string) => stayError({ time, whole: false }, first, true);
    expect(typed('2026-12-19T14:00')).toBeNull();
    expect(typed('2026-12-19T13:59')).toMatch(/after Sat, Dec 19/);
    expect(typed('2026-12-20T13:01')).toMatch(/before Sun, Dec 20/);
    expect(typed('')).toBeNull();
    expect(stayError({ time: '2026-12-25T00:00', whole: true }, first, true)).toBeNull();
  });

  it('reads and writes the box in either zone', () => {
    const iso = '2026-12-19T21:40:39';
    expect(toTimeInput(iso, true)).toBe('2026-12-19T21:40');
    expect(fromTimeInput(toTimeInput(iso, false), false)?.toISOString()).toBe('2026-12-19T21:40:00.000Z');
    expect(fromTimeInput('2026-12-19T', true)).toBeNull();
  });

  it('formats lengths and times', () => {
    expect(stayLength(117000)).toBe('32h 30m');
    expect(stayTime('2026-12-19T21:40:00Z', true)).toBe('Sat, Dec 19, 9:40 PM UTC');
    expect([...unconfirmedIds(people)]).toEqual([1, 101, 2, 102]);
  });
});
