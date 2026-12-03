import { describe, expect, it } from 'vitest';
import {
  describeSkipRule,
  emptySkipDate,
  formatSkipDate,
  isRecurringScheduleType,
  nextSkipLine,
  SkipDate,
  skipDatePayload,
  skipDateProblem,
  todayIso,
} from './skipDates';

const saved = (fields: Partial<SkipDate>): SkipDate => ({
  id: 1, template_id: 11, label: 'x', rule: 'date', next_dates: [], skipped_net_dates: [], ...fields,
});

describe('describeSkipRule', () => {
  it('words each kind of rule', () => {
    expect(describeSkipRule({ label: 'Christmas', rule: 'yearly', month: 12, day: 25 })).toBe('Every year on Dec 25');
    expect(describeSkipRule({ label: 'MLK Day', rule: 'nth_weekday', month: 1, weekday: 0, nth: 3 }))
      .toBe('3rd Monday of January every year');
    expect(describeSkipRule({ label: 'Memorial Day', rule: 'nth_weekday', month: 5, weekday: 0, nth: -1 }))
      .toBe('Last Monday of May every year');
    expect(describeSkipRule({ label: 'Victoria Day', rule: 'weekday_before', month: 5, day: 24, weekday: 0 }))
      .toBe('The Monday on or before May 24 every year');
    expect(describeSkipRule({ label: 'One off', rule: 'date', on_date: '2027-01-18' })).toBe('Mon Jan 18, 2027');
  });
});

describe('formatSkipDate', () => {
  it('reads the date as a calendar date, whatever the time zone', () => {
    expect(formatSkipDate('2027-02-15')).toBe('Mon Feb 15, 2027');
    expect(formatSkipDate('2026-12-25')).toBe('Fri Dec 25, 2026');
  });
});

describe('nextSkipLine', () => {
  it('names the next net the rule skips', () => {
    expect(nextSkipLine(saved({ next_dates: ['2027-01-18'], skipped_net_dates: ['2027-01-18'] }), '2026-12-03'))
      .toBe('Next: Mon Jan 18, 2027');
  });
  it('says when the date has no net', () => {
    expect(nextSkipLine(saved({ rule: 'yearly', next_dates: ['2026-12-25'] }), '2026-12-03'))
      .toBe('Next: Fri Dec 25, 2026 (no net that day)');
  });
  it('covers dates that have passed or are far off', () => {
    expect(nextSkipLine(saved({ on_date: '2026-01-01' }), '2026-12-03')).toBe('Date has passed');
    expect(nextSkipLine(saved({ on_date: '2028-06-01' }), '2026-12-03')).toBe('More than a year away');
    expect(nextSkipLine(saved({ rule: 'yearly', month: 2, day: 29 }), '2026-12-03')).toBe('Not in the next 12 months');
  });
});

describe('skipDateProblem', () => {
  it('accepts a complete rule', () => {
    expect(skipDateProblem({ ...emptySkipDate(), label: 'MLK Day' })).toBeNull();
    expect(skipDateProblem({ label: 'Leap', rule: 'yearly', month: 2, day: 29 })).toBeNull();
  });
  it('names what is missing', () => {
    expect(skipDateProblem({ ...emptySkipDate(), label: '  ' })).toBe('Give the date a name.');
    expect(skipDateProblem({ label: 'x', rule: 'date', on_date: null })).toBe('Choose a date.');
    expect(skipDateProblem({ label: 'x', rule: 'yearly', month: 4, day: 31 })).toBe("That month doesn't have that day.");
    expect(skipDateProblem({ label: 'x', rule: 'weekday_before', month: 2, day: 29, weekday: 0 }))
      .toBe("That month doesn't have that day.");
    expect(skipDateProblem({ label: 'x', rule: 'nth_weekday', month: 1, weekday: 0, nth: 6 }))
      .toBe('Choose which week of the month.');
  });
});

describe('skipDatePayload', () => {
  it('sends only the fields the rule uses', () => {
    expect(skipDatePayload({ ...emptySkipDate(), label: ' MLK Day ', nth: 3 }))
      .toEqual({ label: 'MLK Day', rule: 'nth_weekday', month: 1, weekday: 0, nth: 3 });
    expect(skipDatePayload({ ...emptySkipDate(), label: 'x', rule: 'date', on_date: '2027-01-18' }))
      .toEqual({ label: 'x', rule: 'date', on_date: '2027-01-18' });
  });
});

describe('helpers', () => {
  it('knows which schedules repeat', () => {
    expect(isRecurringScheduleType('weekly')).toBe(true);
    expect(isRecurringScheduleType('ad_hoc')).toBe(false);
    expect(isRecurringScheduleType('demo')).toBe(false);
    expect(isRecurringScheduleType('one_time')).toBe(false);
  });
  it('gives today as a calendar date', () => {
    expect(todayIso(new Date(2026, 11, 3, 23, 30))).toBe('2026-12-03');
  });
});
