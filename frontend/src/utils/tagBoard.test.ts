import { describe, expect, it } from 'vitest';
import type { Board, Entry, Header, Visit } from '../services/teamTagBoards';
import { attendance, afterVoidText, applyUpdate, byPlace, changesPicker, hasTimer, instant, isOverdue, newlyOverdue, personLabel, span, teamTime, zoneName } from './tagBoard';

const first = { id: 1, version: 2, place: 'Gym', state: 'in', overdue: false, events: [] as Entry[] } as Visit;
const next = { id: 2, version: 1, place: 'Mobile', state: 'in', overdue: false, events: [] as Entry[] } as Visit;
const board = { id: 4, tags: [first, next], handovers: [], in_count: 2, keeper: 'Alex' } as unknown as Board;
const header = { id: 4, in_count: 1, keeper: 'Pat', actions: { close: false } } as Header;

describe('Tag Board', () => {
  it('keeps people without callsigns or linked accounts in the picker', () => {
    const guest = { membership_id: 5, name: 'Pat', callsign: null };
    expect(personLabel(guest)).toBe('Pat');
    expect(personLabel({ ...guest, callsign: 'W1PINE' })).toBe('Pat · W1PINE');
    expect(personLabel({ ...guest, name: null })).toBe('Member #5');
  });
  it('groups repeated visits and retains rows after whereabouts cleanup', () => {
    const back = { ...first, id: 3 };
    const cleared = { ...next, place: null };
    expect(byPlace([next, first, back, cleared])).toEqual([
      ['Gym', [first, back]], ['Mobile', [next]], ['No place recorded', [cleared]],
    ]);
    expect(byPlace([])).toEqual([]);
  });
  it('writes the date of a meeting once', () => {
    const now = new Date('2026-03-01T12:00:00Z');
    const zone = 'America/New_York';
    const plain = (from: string, to: string) => span(from, to, zone, now).replace(/\u202f/g, ' ');
    expect(plain('2026-01-09T00:00:00Z', '2026-01-09T02:00:00Z')).toBe('Jan 8, 2026, 7:00 PM to 9:00 PM');
    expect(plain('2026-01-09T03:00:00Z', '2026-01-09T07:00:00Z')).toBe('Jan 8, 2026, 10:00 PM to Jan 9, 2026, 2:00 AM');
  });
  it('lists overdue people first and never lists someone who left at a place', () => {
    const late = { ...first, id: 6, overdue: true };
    const left = { ...first, id: 7, state: 'out' as const };
    const voided = { ...first, id: 8, voided_at: '2026-03-01T02:00:00Z' };
    expect(byPlace([first, left, voided, late])).toEqual([['Gym', [late, first]]]);
  });
  it('sorts someone not heard from with the overdue, inside their own place', () => {
    const silent = { ...first, id: 9, not_heard: true };
    const late = { ...next, id: 10, overdue: true };
    expect(byPlace([first, next, silent, late])).toEqual([['Gym', [silent, first]], ['Mobile', [late, next]]]);
    expect(isOverdue({ ...silent, state: 'out' })).toBe(false);
  });
  it('reports each person once as they become overdue', () => {
    const silent = { ...first, not_heard: true };
    const ids = (seen: number[] | undefined, rows: Visit[]) => newlyOverdue(seen && new Set(seen), rows).map(row => row.id);
    expect(ids(undefined, [silent])).toEqual([]);
    expect(ids([], [silent, next])).toEqual([1]);
    expect(ids([1], [{ ...silent, overdue: true }, next])).toEqual([]);
    expect(ids([1], [silent, { ...next, overdue: true }])).toEqual([2]);
    expect(ids([], [silent])).toEqual([1]);
  });
  it('runs the timer only when time can change an open board', () => {
    const quiet = { ...board, check_minutes: 0 };
    expect(hasTimer(quiet)).toBe(false);
    expect(hasTimer({ ...quiet, check_minutes: 20 })).toBe(true);
    expect(hasTimer({ ...quiet, roll_call_started_at: '2026-03-01T02:00:00Z' })).toBe(true);
    expect(hasTimer({ ...quiet, net_id: 3 })).toBe(true);
    expect(hasTimer({ ...quiet, tags: [{ ...first, expected_out_at: '2026-03-01T02:00:00Z' }] })).toBe(true);
    // An expected arrival matters only while they are still on the way.
    const due = { ...first, expected_in_at: '2026-03-01T02:00:00Z' };
    expect(hasTimer({ ...quiet, tags: [{ ...due, state: 'en_route' }] })).toBe(true);
    expect(hasTimer({ ...quiet, tags: [due] })).toBe(false);
    expect(hasTimer({ ...quiet, check_minutes: 20, closed_at: '2026-03-01T02:00:00Z' })).toBe(false);
    expect(hasTimer({ ...quiet, check_minutes: 20, tags: [{ ...first, state: 'out' }] })).toBe(false);
  });
  it('keeps the row with more entries when versions match', () => {
    const entry = { kind: 'in' } as Entry;
    const older = { ...first, events: [entry] };
    const newer = { ...first, events: [entry, { ...entry, kind: 'heard' }] };
    const withRow = (row: Visit) => ({ ...board, tags: [row] });
    expect(applyUpdate(withRow(newer), { type: 'member_tag_changed', data: older, header }).tags).toEqual([newer]);
    expect(applyUpdate(withRow(older), { type: 'member_tag_changed', data: newer, header }).tags).toEqual([newer]);
  });
  it('only invalidates the assisted picker for a new, departed or voided visit', () => {
    const entry = { kind: 'en_route' } as Entry;
    expect(changesPicker({ ...first, events: [entry] })).toBe(true);
    for (const kind of ['in', 'moved', 'edited', 'out', 'voided', 'restored']) {
      expect(changesPicker({ ...first, events: [entry, { ...entry, kind }] })).toBe(['out', 'voided', 'restored'].includes(kind));
    }
  });
  it('says where striking a mistaken move leaves someone', () => {
    const back = { state: 'in' as const, activity: null, nowhere: false };
    expect(afterVoidText({ ...back, state: 'elsewhere' }, 'Avery')).toBe('Avery goes back to the activity they were moved from.');
    expect(afterVoidText({ ...back, state: 'en_route', activity: 'Shelter drill' }, 'Avery', true)).toBe('Avery is back to being en route to Shelter drill.');
    expect(afterVoidText({ state: null, activity: null, nowhere: true }, 'Avery', true)).toBe("Avery isn't tagged in anywhere now.");
    expect(afterVoidText({ state: null, activity: null, nowhere: false }, 'Avery')).toBeUndefined();
  });
  it('replaces the header and appends each handover once', () => {
    const handover = { id: 18, note: 'Change of shift' } as Entry;
    const message = { type: 'tag_board_changed' as const, data: header, handover };
    const changed = applyUpdate(board, message);
    expect(changed.keeper).toBe('Pat');
    expect(changed.tags).toBe(board.tags);
    expect(applyUpdate(changed, message).handovers).toEqual([handover]);
    expect(applyUpdate(changed, { type: 'tag_board_changed', data: header }).handovers).toEqual([handover]);
  });
  it('replaces one whole row and header without retaining old equipment or permissions', () => {
    const old = { ...first, held_equipment: ['Kit'], equipment_note: 'Old' };
    const data = { ...first, version: 3, held_equipment: [], equipment_note: null };
    const changed = applyUpdate({ ...board, tags: [old, next] }, { type: 'member_tag_changed', data, header });
    expect(changed.tags).toEqual([data, next]);
    expect(changed.tags[1]).toBe(next);
    expect(changed.in_count).toBe(1);
    expect(changed.actions).toEqual(header.actions);
    expect(applyUpdate(changed, { type: 'member_tag_changed', data: old, header: board })).toBe(changed);
  });
  it('appends a new visit once even when the HTTP response and socket both arrive', () => {
    const data = { ...first, id: 5 };
    const message = { type: 'member_tag_changed' as const, data, header };
    expect(applyUpdate(applyUpdate(board, message), message).tags).toEqual([first, next, data]);
  });
  it('uses the team day across midnight and the offset on the entered date', () => {
    const zone = 'America/New_York';
    expect(instant('2026-02-28T21:00', zone)).toBe('2026-03-01T02:00:00.000Z');
    expect(instant('2026-07-01T09:30', zone)).toBe('2026-07-01T13:30:00.000Z');
    expect(instant('2026-07-01T09:30', 'Asia/Kathmandu')).toBe('2026-07-01T03:45:00.000Z');
    expect(teamTime('2026-03-01T02:00:00Z', zone)).toBe(teamTime('2026-02-28T21:00:00Z', 'UTC'));
    expect(teamTime(null, zone)).toBe('');
    expect(instant('', zone)).toBeNull();
    expect(() => instant('2026-03-08T02:30', zone)).toThrow('Choose a valid time');
  });
});

describe('times and zones in words', () => {
  const zone = 'America/New_York';
  // 01:30 UTC on March 2 is still March 1 in New York.
  const now = new Date('2026-03-02T01:30:00Z');

  it('leaves the date off a time that is today in the team zone', () => {
    const today = teamTime('2026-03-01T13:05:00Z', zone, now);
    expect(today).toBe(new Date('2026-03-01T13:05:00Z').toLocaleTimeString(undefined, { timeStyle: 'short', timeZone: zone }));
    expect(teamTime('2026-03-01T01:00:00Z', zone, now)).toContain('2026');
  });

  it('names the zone in plain words', () => {
    expect(zoneName(zone)).toBe('Eastern time');
    expect(zoneName('America/Chicago')).toBe('Central time');
    expect(zoneName('UTC')).toBe('UTC');
  });
});

describe('attendance', () => {
  const board = (fields: object) => attendance({ closed_at: '2026-12-01', in_count: 0, attended_count: 0, is_meeting: false, ...fields } as never);
  it('says who is in while it is open, and who came once it is over', () => {
    expect(board({ closed_at: null, in_count: 3 })).toBe('3 in');
    expect(board({ attended_count: 4 })).toBe('4 attended');
    expect(board({ attended_count: 4, in_count: 1 })).toBe('4 attended, 1 still in');
    expect(board({ attended_count: 4, in_count: 1, is_meeting: true })).toBe('4 attended');
  });
  it('says nothing when none was recorded, or it is not this viewer\'s to see', () => {
    expect(board({})).toBeUndefined();
    expect(board({ attended_count: null })).toBeUndefined();
  });
});
