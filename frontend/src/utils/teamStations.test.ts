import { describe, expect, it } from 'vitest';
import {
  backupText, canDoActive, listOrNotStated, matchExplanation, splitByCanDo, STATION_BANDS, toggleChoice, wattsText,
} from './teamStations';

describe('station text', () => {
  it('shows an empty list as not stated, never none', () => {
    expect(listOrNotStated([])).toBe('Not stated');
    expect(listOrNotStated(['2m', '70cm'])).toBe('2m, 70cm');
    expect(wattsText(null)).toBe('Not stated');
    expect(wattsText(5)).toBe('5 W');
    expect(backupText(null)).toBeNull();
    expect(backupText(1)).toBe('1 hour on backup power');
  });

  it('keeps chosen bands in the fixed order', () => {
    expect(toggleChoice(['2m'], '40m', STATION_BANDS)).toEqual(['40m', '2m']);
    expect(toggleChoice(['40m', '2m'], '40m', STATION_BANDS)).toEqual(['2m']);
  });
});

describe('Can do filter', () => {
  it('is on once anything is asked', () => {
    expect(canDoActive({ bands: [], modes: [], kinds: [], together: 'one' })).toBe(false);
    expect(canDoActive({ bands: [], modes: [], kinds: ['home'], together: 'one' })).toBe(true);
  });

  it('names the station that matched', () => {
    expect(matchExplanation([{ name: 'Truck', kind: 'vehicle' }])).toBe('Station: Truck (vehicle)');
    expect(matchExplanation([{ name: 'Home', kind: 'home' }, { name: 'Truck', kind: 'vehicle' }]))
      .toBe('Stations: Home (home), Truck (vehicle)');
  });

  it('keeps not-stated rows apart and drops the rest', () => {
    const rows = [{ id: 1 }, { id: 2 }, { id: 3 }, { id: 4 }];
    const split = splitByCanDo(rows, {
      matches: [{ membership_id: 2, stations: [{ id: 9, name: 'Go kit', kind: 'portable' }] }],
      not_stated: [3, 5],
      not_searched: 0,
    });
    expect(split.matches).toEqual([{ row: { id: 2 }, explanation: 'Station: Go kit (portable)' }]);
    // Row 5 is not on the rows shown (another filter hid it), so it stays hidden.
    expect(split.notStated).toEqual([{ id: 3 }]);
  });
});
