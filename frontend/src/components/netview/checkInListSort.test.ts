import { describe, expect, it } from 'vitest';
import { callsignSuffix, ListSort, nextListSort, sortStationRows } from './checkInListSort';
import { isAtEnd } from './sneakInHighlight';

const at = (minutes: number) => new Date(Date.UTC(2026, 11, 25, 12, minutes)).toISOString();
const station = (id: number, callsign: string, extra: object = {}) => {
  const row = { id, callsign, status: 'checked_in', checked_in_at: at(id), ...extra };
  return { key: callsign, row, rows: [row], worked: [], listed: [], offline: {}, marks: [] };
};
const order = (rows: any[], sort: ListSort | null, context: object = {}) =>
  sortStationRows(rows, sort, { sites: [], stationRoles: [], ...context }).map((group) => group.key);

describe('nextListSort', () => {
  it('goes through a heading\'s orders and back to the net\'s', () => {
    const first = nextListSort(null, 'name');
    const second = nextListSort(first, 'name');
    expect([first?.mode, second?.mode, nextListSort(second, 'name')]).toEqual(['asc', 'desc', null]);
  });

  it('sorts callsigns by the whole call, then by the suffix', () => {
    const first = nextListSort(null, 'callsign');
    expect(first?.mode).toBe('asc');
    expect(nextListSort(first, 'callsign')?.mode).toBe('suffix');
  });

  it('starts Time with the newest, and another heading from its first order', () => {
    expect(nextListSort(null, 'time')?.mode).toBe('desc');
    expect(nextListSort({ field: 'name', mode: 'desc' }, 'location')).toEqual({ field: 'location', mode: 'asc' });
  });
});

describe('callsignSuffix', () => {
  it.each([
    ['KC1JMH', 'JMH'], ['w1aw', 'AW'], ['KC1JMH/M', 'JMH'], ['VE3/W1AW', 'AW'], ['WS1EC/HF', 'EC'],
    ['4X1ABC', 'ABC'], ['3DA0RS', 'RS'], ['WRZX123', null], ['EOC', null], ['', null],
  ])('reads %s as %s', (callsign, suffix) => expect(callsignSuffix(callsign)).toBe(suffix));
});

describe('sortStationRows', () => {
  const rows = [
    station(1, 'KC1JMH', { name: 'Brad', power: '100 W' }),
    station(2, 'W1AW', { name: '', power: '5 W', custom_fields: { radio: 'HT' } }),
    station(3, 'N1KWG', { name: 'ken', power: null, custom_fields: { radio: 'base' } }),
    station(4, 'WRZX123', { name: 'Ken', time_not_recorded: true }),
  ];

  it('leaves the net\'s order alone without a sort', () => {
    expect(sortStationRows(rows, null, { sites: [], stationRoles: [] })).toBe(rows);
  });

  it('sorts by callsign and by suffix', () => {
    expect(order(rows, { field: 'callsign', mode: 'asc' })).toEqual(['KC1JMH', 'N1KWG', 'W1AW', 'WRZX123']);
    expect(order(rows, { field: 'callsign', mode: 'suffix' })).toEqual(['W1AW', 'KC1JMH', 'N1KWG', 'WRZX123']);
  });

  it('puts blanks last either way and keeps ties in the net\'s order', () => {
    expect(order(rows, { field: 'name', mode: 'asc' })).toEqual(['KC1JMH', 'N1KWG', 'WRZX123', 'W1AW']);
    expect(order(rows, { field: 'name', mode: 'desc' })).toEqual(['N1KWG', 'WRZX123', 'KC1JMH', 'W1AW']);
  });

  it('reads numbers as numbers, and custom fields', () => {
    expect(order(rows, { field: 'power', mode: 'asc' }).slice(0, 2)).toEqual(['W1AW', 'KC1JMH']);
    expect(order(rows, { field: 'custom_radio', mode: 'asc' }).slice(0, 2)).toEqual(['N1KWG', 'W1AW']);
  });

  it('puts a time that wasn\'t recorded last', () => {
    expect(order(rows, { field: 'time', mode: 'desc' })).toEqual(['N1KWG', 'W1AW', 'KC1JMH', 'WRZX123']);
  });

  it('sorts Status by what the row shows: the role only while Checked in', () => {
    const role = (id: number, callsign: string, name: string) => ({ id, role: name, assigned_at: at(0), user_id: null, callsign, callsign_only: true });
    const list = [
      station(1, 'W1OUT', { status: 'checked_out' }), station(2, 'W1STD'),
      station(3, 'W1LOG'), station(4, 'W1NCS'), station(5, 'W1AWY', { status: 'away' }),
    ];
    const stationRoles = [role(1, 'W1LOG', 'LOGGER'), role(2, 'W1NCS', 'NCS'), role(3, 'W1AWY', 'NCS')];
    expect(order(list, { field: 'status', mode: 'asc' }, { stationRoles })).toEqual(['W1NCS', 'W1LOG', 'W1STD', 'W1AWY', 'W1OUT']);
  });

  it('sorts Site by the name shown', () => {
    const list = [station(1, 'A1A', { coverage_site_id: 1 }), station(2, 'B1B', { coverage_site_id: 2 }), station(3, 'C1C')];
    const sites: any[] = [{ id: 1, name: 'Windham' }, { id: 2, name: 'Bridgton' }];
    expect(order(list, { field: 'site', mode: 'asc' }, { sites })).toEqual(['B1B', 'A1A', 'C1C']);
  });
});

describe('isAtEnd', () => {
  it('counts a list with nothing to scroll, and one within a row of its end', () => {
    expect(isAtEnd({ scrollHeight: 200, scrollTop: 0, clientHeight: 400 })).toBe(true);
    expect(isAtEnd({ scrollHeight: 1000, scrollTop: 570, clientHeight: 400 })).toBe(true);
    expect(isAtEnd({ scrollHeight: 1000, scrollTop: 0, clientHeight: 400 })).toBe(false);
  });
});
