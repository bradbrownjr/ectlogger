import { describe, expect, it } from 'vitest';
import type { PlannedPerson } from '../services/teamPlanned';
import type { Header } from '../services/teamTagBoards';
import { answerGroups, comingText, isToday, kindCounts, lastOfEachKind, planEvent, planTimes, planWhen, repeatChoice, repeatChoices, repeatLabel } from './planned';

const evening = { starts_at: '2027-01-28T19:00:00-05:00', ends_at: '2027-01-28T21:00:00-05:00', timezone: 'America/New_York' };

describe('repeating dates', () => {
  it('says them in words', () => {
    expect(repeatLabel('weekly', false, '2026-12-24')).toBe('Every Thursday');
    expect(repeatLabel('two_weeks', false, '2026-12-24')).toBe('Every other Thursday');
    expect(repeatLabel('monthly', false, '2026-11-26')).toBe('4th Thursday of each month');
    expect(repeatLabel('monthly', true, '2026-11-26')).toBe('Last Thursday of each month');
    expect(repeatLabel('quarterly', false, '2026-12-07')).toBe('1st Monday, every 3 months');
    expect(repeatLabel('yearly', false, '2026-10-03')).toBe('1st Saturday of October, every year');
  });
  it('offers the last one only when the date is the last, and nothing else for a 5th', () => {
    const keys = (date: string) => repeatChoices(date).map(item => item.key);
    expect(keys('2026-12-03')).toEqual(['weekly', 'two_weeks', 'monthly', 'quarterly', 'yearly']);
    expect(keys('2026-11-26')).toContain('monthly');
    expect(keys('2026-11-26')).toContain('monthly-last');
    expect(keys('2026-12-31')).toEqual(['weekly', 'two_weeks', 'monthly-last', 'quarterly-last', 'yearly-last']);
    expect(keys('')).toEqual([]);
  });
  it('keeps the interval when the date moves', () => {
    expect(repeatChoice('2026-12-03', 'monthly-last')?.key).toBe('monthly');
    expect(repeatChoice('2026-12-31', 'monthly')?.key).toBe('monthly-last');
    expect(repeatChoice('2026-12-31', '')).toBeUndefined();
  });
});

describe('when a planned activity is', () => {
  // Some Node versions put a narrow space before PM.
  const when = (...args: Parameters<typeof planWhen>) => planWhen(...args).replace(/\u202f/g, ' ');
  it('names today by the team\'s clock', () => {
    // 9 PM Eastern is the next day in UTC.
    expect(when(evening, new Date('2027-01-29T01:00:00Z'))).toBe('Today, 7:00 PM to 9:00 PM');
    expect(when(evening, new Date('2027-01-20T01:00:00Z'))).toBe('Thu, Jan 28, 2027, 7:00 PM to 9:00 PM');
    expect(when({ ...evening, ends_at: '2027-01-29T01:00:00-05:00' }, new Date('2027-01-20T01:00:00Z')))
      .toBe('Thu, Jan 28, 2027, 7:00 PM to Fri, Jan 29, 2027, 1:00 AM');
  });
  it('gives only the times for a repeating sign', () => {
    expect(planTimes(evening).replace(/\u202f/g, ' ')).toBe('7:00 PM to 9:00 PM');
  });
  it('is startable from the list on its day and until it ends', () => {
    expect(isToday(evening, new Date('2027-01-28T13:00:00Z'))).toBe(true);
    expect(isToday(evening, new Date('2027-01-27T23:00:00Z'))).toBe(false);
    expect(isToday(evening, new Date('2027-01-29T03:00:00Z'))).toBe(false);
  });
  it('goes on a calendar with its own end and address', () => {
    const event = planEvent(3, { ...evening, id: 8, name: 'Monthly', place: null, details: null } as never, 'https://example.test');
    expect(event).toMatchObject({ end: evening.ends_at, url: 'https://example.test/teams/3/activities/planned/8', location: '' });
  });
});

describe('what was missed', () => {
  const board = (id: number, kind: string | null, opened_at: string) => (({
    id,
    kind,
    opened_at
  }) as Header);
  const closed = [board(1, 'drill', '2026-10-01T00:00Z'), board(4, 'meeting', '2026-11-01T00:00Z'),
    // Typed in later, so its number is higher and its date is not.
    board(9, 'meeting', '2019-01-01T00:00Z'), board(5, null, '2026-12-01T00:00Z')];
  it('finds the newest of each kind by its own date', () => {
    expect(lastOfEachKind(closed).map(item => item.id)).toEqual([4, 1]);
  });
  it('counts only the kinds there are', () => {
    expect(kindCounts(closed).map(item => [item.label, item.count])).toEqual([['Meeting', 2], ['Drill', 1]]);
  });
});

describe("who's coming", () => {
  const person = (membership_id: number, answer: PlannedPerson['answer'], current = true): PlannedPerson => ({ membership_id, name: `Person ${membership_id}`, callsign: null, answer, current });
  it('counts them on one line, and says nothing before anyone answers', () => {
    expect(comingText({ answers: { going: 4, maybe: 0, no: 1 } })).toBe("4 going, 1 can't make it");
    expect(comingText({ answers: { going: 0, maybe: 0, no: 0 } })).toBe('');
  });
  it('keeps an answer for the earlier time apart', () => {
    expect(answerGroups([person(1, 'no'), person(2, 'going'), person(3, 'going', false)]).map(group => [group.key, group.people.map(p => p.membership_id)]))
      .toEqual([['going', [2]], ['no', [1]], ['earlier', [3]]]);
  });
});
