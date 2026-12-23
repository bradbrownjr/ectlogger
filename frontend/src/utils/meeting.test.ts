import { describe, expect, it } from 'vitest';
import { meetingWindow, notOver, personTime, placeFields, placeValue } from './meeting';

const zone = 'America/New_York';
describe('meeting times', () => {
  const evening = meetingWindow('2026-01-08', '19:00', '21:00');
  const arrival = (time: string, window = evening) => personTime(time, window, 'start', zone);
  const departure = (time: string, window = evening) => personTime(time, window, 'end', zone);
  it('keeps a blank time blank, so the meeting supplies it', () => {
    expect(arrival('')).toBeNull();
  });
  it('puts early, late and staying-on times on the evening of the meeting', () => {
    expect(arrival('18:45')).toBe('2026-01-08T23:45:00.000Z');
    expect(arrival('20:30')).toBe('2026-01-09T01:30:00.000Z');
    expect(departure('21:40')).toBe('2026-01-09T02:40:00.000Z');
  });
  it('knows a meeting that is still going on, in the team\'s zone', () => {
    // 21:00 Eastern is 02:00 UTC the next day.
    expect(notOver(evening, zone, Date.parse('2026-01-09T01:59:00Z'))).toBe(true);
    expect(notOver(evening, zone, Date.parse('2026-01-09T02:00:00Z'))).toBe(false);
    expect(notOver(undefined, zone)).toBe(false);
    // An hour that doesn't exist is reported when it is saved, not here.
    expect(notOver(meetingWindow('2027-03-14', '01:00', '02:30'), zone, 0)).toBe(false);
  });
  it('carries a session past midnight', () => {
    const night = meetingWindow('2026-01-08', '22:00', '02:00');
    expect(night).toEqual({ start: '2026-01-08T22:00', end: '2026-01-09T02:00' });
    expect(arrival('01:00', night)).toBe('2026-01-09T06:00:00.000Z');
    expect(arrival('21:30', night)).toBe('2026-01-09T02:30:00.000Z');
    expect(departure('02:15', night)).toBe('2026-01-09T07:15:00.000Z');
  });
  it('keeps a late arrival inside a long day', () => {
    const day = meetingWindow('2026-01-08', '06:00', '20:00');
    expect(arrival('19:00', day)).toBe('2026-01-09T00:00:00.000Z');
    expect(departure('06:30', day)).toBe('2026-01-08T11:30:00.000Z');
  });
  it('does not turn equal times into a full day', () => {
    expect(meetingWindow('2026-01-08', '19:00', '19:00').end).toBe('2026-01-08T19:00');
  });
});

describe('meeting place', () => {
  it('reads back what it stores', () => {
    for (const fields of [{ site: 'online', text: 'Zoom' }, { site: 'online', text: '' }, { site: 'text', text: 'Fire station' }]) {
      const value = placeValue(fields) as { place_text: string };
      expect(placeFields({ location_id: null, ...value }, [])).toEqual(fields);
    }
    expect(placeValue({ site: '4', text: '' })).toEqual({ location_id: 4 });
  });
  it('drops a location that is no longer in use', () => {
    const last = { location_id: 4, place_text: null };
    expect(placeFields(last, [{ id: 4 }])).toEqual({ site: '4', text: '' });
    expect(placeFields(last, [{ id: 5 }])).toEqual({ site: 'text', text: '' });
  });
});
