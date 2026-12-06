import { describe, expect, it } from 'vitest';
import { googleCalendarFeedUrl } from './calendarFeed';

describe('googleCalendarFeedUrl', () => {
  it('encodes the entire calendar link as a single cid parameter', () => {
    const webcalUrl = 'webcal://example.test/api/calendar-feed/a+b/c.ics?source=one&two=é';
    const url = new URL(googleCalendarFeedUrl(webcalUrl));
    expect(url.origin + url.pathname).toBe('https://calendar.google.com/calendar/r');
    expect([...url.searchParams.keys()]).toEqual(['cid']);
    expect(url.searchParams.get('cid')).toBe(webcalUrl);
    expect(url.search).toContain('webcal%3A%2F%2F');
  });
});
