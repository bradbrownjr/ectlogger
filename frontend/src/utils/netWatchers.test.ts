import { describe, expect, it } from 'vitest';
import { hasWatchers, watcherCountLines } from './netWatchers';

describe('watcherCountLines', () => {
  it('leaves out zero counts', () => {
    expect(watcherCountLines({ watchers: [], hidden_count: 0, guest_count: 0 })).toEqual([]);
  });

  it('uses the singular for one', () => {
    expect(watcherCountLines({ watchers: [], hidden_count: 1, guest_count: 1 })).toEqual(['1 other', '1 guest']);
  });

  it('puts hidden watchers before guests', () => {
    expect(watcherCountLines({ watchers: [], hidden_count: 2, guest_count: 3 })).toEqual(['2 others', '3 guests']);
  });
});

describe('hasWatchers', () => {
  it('is false only when nobody is listed or counted', () => {
    expect(hasWatchers({ watchers: [], hidden_count: 0, guest_count: 0 })).toBe(false);
    expect(hasWatchers({ watchers: [{ user_id: 1, callsign: 'W1AW' }], hidden_count: 0, guest_count: 0 })).toBe(true);
    expect(hasWatchers({ watchers: [], hidden_count: 1, guest_count: 0 })).toBe(true);
    expect(hasWatchers({ watchers: [], hidden_count: 0, guest_count: 1 })).toBe(true);
  });
});
