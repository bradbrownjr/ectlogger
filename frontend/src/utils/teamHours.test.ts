import { describe, expect, it } from 'vitest';
import type { HoursActivity, HoursFigures, HoursIssue } from '../services/teamHours';
import {
  breakdownText, byHours, entryDraft, entryFields, entryText, formatHours, formatStatHours, hoursTileText, issueGroups, needsAttention, overlapLine, periodFor,
  periodMode, periodParts, recordPath, recordsPath, yearChoices,
} from './teamHours';

const figures = (over: Partial<HoursFigures> = {}): HoursFigures => ({
  minutes: 0, board_minutes: 0, net_minutes: 0, reported_minutes: 0, overlap_here_minutes: 0, overlap_elsewhere_minutes: 0, travel_minutes: 0, ...over,
});
const issue = (membership_id: number, reason: string, source: 'net' | 'board' = 'net'): HoursIssue => ({
  membership_id, name: `Person ${membership_id}`, callsign: null, source, reason, message: reason,
});
const activity = (key: string, missing: HoursIssue[], unresolved: HoursIssue[] = []): HoursActivity => ({
  key, name: key, net_id: 1, board_ids: [], started_at: '2026-03-10T19:00:00', date: '2026-03-10', open: false,
  people: [], missing, unresolved, not_counted: [], entries: [],
});

describe('figures', () => {
  // The expected values are Python's format(round(minutes / 60, 1), '.1f').
  it('rounds whole minutes as the server rounds the team page', () => {
    expect([0, 2, 3, 15, 45, 50, 63, 69, 75, 135, 750].map(formatHours)).toEqual(
      ['0.0 h', '0.0 h', '0.1 h', '0.2 h', '0.8 h', '0.8 h', '1.1 h', '1.1 h', '1.2 h', '2.2 h', '12.5 h']);
    expect(formatStatHours(12)).toBe('12.0 h');
  });

  it('words the tile and a row', () => {
    expect(hoursTileText({ hours_this_month: 2.5 })).toBe('2.5 h this month');
    expect(hoursTileText({ hours_this_month: 2.5, hours_this_year: 31 })).toBe('2.5 h this month, 31.0 h this year');
    expect(hoursTileText({ hours_this_month: null })).toBe('Time on nets and activities');
    expect(hoursTileText(undefined)).toBe('Time on nets and activities');
    expect(breakdownText(figures({ net_minutes: 60, travel_minutes: 30 }), 1)).toBe('1 activity · Net 1.0 h · Travel 0.5 h');
    expect(breakdownText(figures({ board_minutes: 180, overlap_here_minutes: 60, overlap_elsewhere_minutes: 30 })))
      .toBe('Tag board 3.0 h · Already counted 1.5 h');
  });

  it('explains overlap only when there is some', () => {
    expect(overlapLine(figures())).toBeNull();
    expect(overlapLine(figures({ overlap_here_minutes: 1 }))).toContain('1 minute,');
    expect(overlapLine(figures({ overlap_here_minutes: 60, overlap_elsewhere_minutes: 30 }))).toContain('1.5 h');
  });

  it('puts the most hours first', () => {
    const person = (membership_id: number, name: string, minutes: number) => ({
      ...figures({ minutes }), membership_id, name, callsign: null, activities: 1,
    });
    expect(byHours([person(1, 'B', 10), person(2, 'C', 90), person(3, 'A', 10)]).map((p) => p.name)).toEqual(['C', 'A', 'B']);
  });
});

describe('periods', () => {
  const shown = { first_day: '2026-05-01', last_day: '2026-05-31' };

  it('reads the picker from the address', () => {
    expect(['', 'last-month', 'this-year', '2025', '2026-03', '2026-Q2', '2026-01-15..2026-02-03', '2026-13', 'March']
      .map(periodMode)).toEqual(['this-month', 'last-month', 'year', 'year', 'month', 'quarter', 'dates', null, null]);
  });

  it('fills a newly chosen picker from what is on screen', () => {
    const parts = periodParts('', shown);
    expect((['this-month', 'last-month', 'month', 'quarter', 'year', 'dates'] as const).map((mode) => periodFor(mode, parts)))
      .toEqual(['', 'last-month', '2026-05', '2026-Q2', '2026', '2026-05-01..2026-05-31']);
    expect(periodParts('2026-01-15..2026-02-03', shown)).toMatchObject({ from: '2026-01-15', to: '2026-02-03' });
  });

  it('offers ten years back and keeps an older choice', () => {
    expect(yearChoices(2026, 2026)).toHaveLength(11);
    expect(yearChoices(2026, 2001)[11]).toBe(2001);
  });
});

describe('needs attention', () => {
  it('groups one activity by reason and place to fix', () => {
    const groups = issueGroups(activity('a', [issue(1, 'still_tagged_in', 'board'), issue(2, 'long_net'), issue(3, 'long_net')],
      [issue(4, 'membership_unknown'), issue(4, 'membership_unknown', 'board'), issue(5, 'other_callsign')]));
    expect(groups.map((g) => [g.reason, g.place, g.people.map((p) => p.membership_id)])).toEqual([
      ['still_tagged_in', 'board', [1]], ['long_net', 'net', [2, 3]], ['membership_unknown', 'record', [4]],
      ['other_callsign', 'net', [5]],
    ]);
  });

  it('lists only activities with something to fix, newest first, and counts the entries', () => {
    const { rows, count } = needsAttention([
      activity('old', [issue(1, 'net_open')]), activity('clean', []), activity('new', [], [issue(2, 'shared_callsign'), issue(3, 'shared_callsign')]),
    ]);
    expect(rows.map((row) => row.activity.key)).toEqual(['new', 'old']);
    expect(count).toBe(3);
  });

  it('opens the Staff tab only for staff and only for what is changed there', () => {
    expect(recordPath(2, 7, 'dates_conflict', true)).toBe('/teams/2/members/7?tab=staff');
    expect(recordPath(2, 7, 'dates_conflict', false)).toBe('/teams/2/members/7');
    expect(recordPath(2, 7, 'shared_callsign', true)).toBe('/teams/2/members/7');
    expect(recordPath(2, 7)).toBe('/teams/2/members/7');
  });
});

describe('logged time', () => {
  const entry = { id: 1, membership_id: 1, what: 'Van', purpose: 'other' as const, day: '2026-03-10', start: '09:00:00', end: '10:30:00',
    minutes: 90, travel_minutes: 75, version: 1, may_change: true };
  it('reads an entry into the form and back', () => {
    expect(entryFields(entryDraft(entry, '2026-04-01'))).toEqual({ what: 'Van', purpose: 'other', day: '2026-03-10', travel_minutes: 75, start: '09:00', end: '10:30' });
    expect(entryFields(entryDraft({ ...entry, start: null, end: null }, '2026-04-01'))).toMatchObject({ minutes: 90 });
    expect(entryText(entry, 'Other')).toBe('Other · 09:00 to 10:30');
  });
  it('sends nothing until it is complete', () => {
    const draft = { ...entryDraft(undefined, '2026-04-01'), what: 'Van' };
    expect(entryFields(draft)).toBeNull();
    for (const typed of [{ start: '09:00' }, { start: '09:00', end: '09:00' }, { timed: false }, { timed: false, minutes: '60' },
      { timed: false, hours: '24', minutes: '1' }, { timed: false, hours: '1.5' }, { start: '09:00', end: '10:00', travelMinutes: '-1' }]) {
      expect(entryFields({ ...draft, ...typed })).toBeNull();
    }
    expect(entryFields({ ...draft, start: '22:00', end: '01:00' })).toMatchObject({ start: '22:00', end: '01:00' });
  });
  it('opens on its own day', () => {
    expect(recordsPath(2, { net_id: null, board_ids: [], date: '2026-03-10' })).toBe('/teams/2/hours?period=2026-03-10..2026-03-10');
    expect(recordsPath(2, { net_id: 5, board_ids: [3], date: '2026-03-10' })).toBe('/nets/5');
  });
});
