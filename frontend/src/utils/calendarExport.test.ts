import { describe, expect, it } from 'vitest';
import { foldCalendarLine, googleCalendarUrl, netCalendar, nextScheduleEvent, recurrenceRule, scheduleCalendar } from './calendarExport';

const event = { uid: 'net-1@example.test', title: 'Net, one; two\\three', start: '2026-03-08T12:00:00Z', description: 'First\nSecond', location: '146.52', url: 'https://example.test/nets/1' };

describe('calendar export', () => {
  it('escapes text and emits UTC start and one-hour end with CRLF', () => {
    const result = netCalendar(event);
    expect(result).toContain('SUMMARY:Net\\, one\\; two\\\\three\r\n');
    expect(result).toContain('DESCRIPTION:First\\nSecond\r\n');
    expect(result).toContain('DTSTART:20260308T120000Z\r\nDTEND:20260308T130000Z');
    expect(result.replace(/\r\n/g, '')).not.toContain('\n');
  });
  it('folds multibyte lines without exceeding 75 octets', () => {
    const line = 'SUMMARY:' + 'é'.repeat(80);
    const folded = foldCalendarLine(line);
    expect(folded.split('\r\n').every(part => new TextEncoder().encode(part).length <= 75)).toBe(true);
    expect(folded.replace(/\r\n /g, '')).toBe(line);
  });
  it('maps the backend weekday and last-week rules', () => {
    expect(recurrenceRule({ id: 1, name: '', description: '', schedule_type: 'weekly', schedule_config: { day_of_week: 0 } })).toBe('FREQ=WEEKLY;BYDAY=SU');
    expect(recurrenceRule({ id: 1, name: '', description: '', schedule_type: 'monthly', schedule_config: { day_of_week: 2, week_of_month: [1, 3, 5] } })).toBe('FREQ=MONTHLY;BYDAY=1TU,3TU,-1TU');
    expect(recurrenceRule({ id: 1, name: '', description: '', schedule_type: 'demo' })).toBeNull();
  });
  it('keeps the local start and includes DST transitions in its timezone', () => {
    const result = scheduleCalendar({ id: 2, name: 'Net', description: '', schedule_type: 'weekly', schedule_config: { day_of_week: 0, time: '19:00', timezone: 'America/New_York' } }, 'https://example.test', '', new Date('2026-03-01T12:00:00Z'))!;
    expect(result).toContain('DTSTART;TZID=America/New_York:20260301T190000');
    expect(result).toContain('RRULE:FREQ=WEEKLY;BYDAY=SU');
    expect(result).toContain('BEGIN:VTIMEZONE');
    expect(result).toContain('DTSTART:20260308T020000\r\nTZOFFSETFROM:-0500\r\nTZOFFSETTO:-0400');
    expect(result).toContain('DTSTART:20261101T020000\r\nTZOFFSETFROM:-0400\r\nTZOFFSETTO:-0500');
  });
  it('encodes a Google event link', () => {
    const params = new URL(googleCalendarUrl(event, 'America/New_York')).searchParams;
    expect(params.get('ctz')).toBe('America/New_York');
    expect(params.get('action')).toBe('TEMPLATE');
    expect(params.get('text')).toBe(event.title);
    expect(params.get('dates')).toBe('20260308T120000Z/20260308T130000Z');
    expect(params.get('details')).toContain(event.url);
  });
  it('gives the next date in UTC on either side of a DST change', () => {
    const schedule = { id: 3, name: 'Net', description: '', schedule_type: 'weekly', schedule_config: { day_of_week: 2, time: '19:00', timezone: 'America/New_York' } };
    // Tuesday 2026-03-03 is still EST (UTC-5); Tuesday 2026-03-10 is EDT (UTC-4)
    expect(nextScheduleEvent(schedule, 'https://example.test', '', new Date('2026-03-01T12:00:00Z'))!.start).toBe('2026-03-04T00:00:00.000Z');
    expect(nextScheduleEvent(schedule, 'https://example.test', '', new Date('2026-03-05T12:00:00Z'))!.start).toBe('2026-03-10T23:00:00.000Z');
    expect(nextScheduleEvent({ ...schedule, schedule_type: 'ad_hoc' }, 'https://example.test', '')).toBeNull();
  });
});
