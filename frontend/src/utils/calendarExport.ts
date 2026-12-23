// Calendar format: RFC 5545 https://www.rfc-editor.org/rfc/rfc5545
// Sections 3.1, 3.3.11, 3.6, 3.6.5 and 3.8.5 specify CRLF, 75-octet
// folding, TEXT escaping, VCALENDAR, VEVENT, VTIMEZONE, RRULE and EXDATE.
export const CALENDAR_DURATION_MINUTES = 60;

export interface CalendarEvent {
  uid: string;
  title: string;
  start: string;
  /** Left out: an hour after the start, as for a net. */
  end?: string;
  description: string;
  location: string;
  url: string;
}
export interface CalendarSchedule {
  id: number;
  name: string;
  description: string;
  schedule_type?: string;
  schedule_config?: { time?: string; timezone?: string; day_of_week?: number; week_of_month?: number[] };
}
const days = ['SU', 'MO', 'TU', 'WE', 'TH', 'FR', 'SA'];
const eventEnd = (event: CalendarEvent) => event.end ? new Date(event.end) : new Date(Date.parse(event.start) + CALENDAR_DURATION_MINUTES * 60000);
const compact = (date: Date) => date.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '');
const escapeText = (s: string) => s.replace(/\\/g, '\\\\').replace(/\r\n|\r|\n/g, '\\n').replace(/,/g, '\\,').replace(/;/g, '\\;');
// Count UTF-8 bytes rather than JavaScript characters, and never split a code point.
export function foldCalendarLine(line: string): string {
  const encoder = new TextEncoder();
  const lines: string[] = [];
  let part = '';
  let size = 0;
  for (const character of line) {
    const bytes = encoder.encode(character).length;
    if (size + bytes > 75) { lines.push(part); part = ' '; size = 1; }
    part += character;
    size += bytes;
  }
  lines.push(part);
  return lines.join('\r\n');
}
const calendar = (lines: string[]) => [...['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//ECTLogger//Calendar//EN', 'CALSCALE:GREGORIAN'], ...lines, 'END:VCALENDAR'].map(foldCalendarLine).join('\r\n') + '\r\n';
const eventFields = (event: CalendarEvent) => [`UID:${event.uid}`, `DTSTAMP:${compact(new Date())}`, `SUMMARY:${escapeText(event.title)}`, `DESCRIPTION:${escapeText(event.description)}`, `LOCATION:${escapeText(event.location)}`, `URL:${event.url}`];
export function netCalendar(event: CalendarEvent): string {
  const start = new Date(event.start);
  return calendar(['BEGIN:VEVENT', ...eventFields(event), `DTSTART:${compact(start)}`, `DTEND:${compact(eventEnd(event))}`, 'END:VEVENT']);
}
// Google has not published a reference for these Calendar TEMPLATE parameters.
// https://support.google.com/calendar/answer/41207 documents creating an event;
// action, text, dates, details, location and ctz remain unverified parameters.
// `ctz` is the zone Google shows the event in. The dates are UTC either way;
// without the viewer's own zone Google showed a 10 AM Eastern net as 3 PM UTC.
const browserZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
export function googleCalendarUrl(event: CalendarEvent, displayZone = browserZone()): string {
  const start = new Date(event.start);
  const params = new URLSearchParams({ action: 'TEMPLATE', text: event.title, dates: `${compact(start)}/${compact(eventEnd(event))}`, details: [event.description, event.url].filter(Boolean).join('\n'), location: event.location, ctz: displayZone });
  return `https://calendar.google.com/calendar/render?${params}`;
}
export function recurrenceRule(schedule: CalendarSchedule): string | null {
  const config = schedule.schedule_config || {};
  const day = days[config.day_of_week ?? 0];
  if (schedule.schedule_type === 'daily') return 'FREQ=DAILY';
  if (schedule.schedule_type === 'weekly' && day) return `FREQ=WEEKLY;BYDAY=${day}`;
  if (schedule.schedule_type === 'monthly' && day) {
    const weeks = config.week_of_month ?? [1];
    if (!weeks.length || weeks.some(w => !Number.isInteger(w) || w < 1 || w > 5)) return null;
    return `FREQ=MONTHLY;BYDAY=${weeks.map(w => `${w === 5 ? -1 : w}${day}`).join(',')}`;
  }
  return null;
}
const formatters = new Map<string, Intl.DateTimeFormat>();
const localParts = (date: Date, zone: string): number[] => {
  let formatter = formatters.get(zone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat('en-CA', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' });
    formatters.set(zone, formatter);
  }
  const parts = formatter.formatToParts(date);
  return ['year', 'month', 'day', 'hour', 'minute', 'second'].map(k => Number(parts.find(p => p.type === k)?.value));
};
const localStamp = (d: Date) => compact(d).replace('Z', '');
const offsetAt = (date: Date, zone: string) => {
  const [y, m, d, h, min, s] = localParts(date, zone);
  return Math.round((Date.UTC(y, m - 1, d, h, min, s) - date.getTime()) / 60000);
};
const offsetText = (minutes: number) => `${minutes < 0 ? '-' : '+'}${String(Math.floor(Math.abs(minutes) / 60)).padStart(2, '0')}${String(Math.abs(minutes) % 60).padStart(2, '0')}`;
// Intl supplies the browser's timezone database. Enumerate changes over a
// bounded window, including an initial observance, rather than guessing DST rules.
function timezoneLines(zone: string, year: number): string[] {
  const start = Date.UTC(year - 1, 0, 1);
  const end = Date.UTC(year + 51, 0, 1);
  let previous = offsetAt(new Date(start), zone);
  const lines = ['BEGIN:VTIMEZONE', `TZID:${zone}`, 'BEGIN:STANDARD', `DTSTART:${year - 1}0101T000000`, `TZOFFSETFROM:${offsetText(previous)}`, `TZOFFSETTO:${offsetText(previous)}`, 'END:STANDARD'];
  for (let t = start + 86400000; t < end; t += 86400000) {
    const next = offsetAt(new Date(t), zone);
    if (next !== previous) {
      let low = t - 86400000, high = t;
      while (high - low > 60000) {
        const mid = Math.floor((low + high) / 120000) * 60000;
        if (offsetAt(new Date(mid), zone) === previous) low = mid; else high = mid;
      }
      const wall = new Date(high + previous * 60000);
      const kind = next > previous ? 'DAYLIGHT' : 'STANDARD';
      lines.push(`BEGIN:${kind}`, `DTSTART:${localStamp(wall)}`, `TZOFFSETFROM:${offsetText(previous)}`, `TZOFFSETTO:${offsetText(next)}`, `END:${kind}`);
      previous = next;
    }
  }
  return [...lines, 'END:VTIMEZONE'];
}
// Wall-clock time in `zone` (held in a Date's UTC fields) to the real instant.
const zonedWallToUtc = (wall: Date, zone: string): Date => {
  const guess = new Date(wall.getTime() - offsetAt(wall, zone) * 60000);
  return new Date(wall.getTime() - offsetAt(guess, zone) * 60000);
};
// ========== NEXT DATE OF A SCHEDULE ==========
// The schedule's next start after `now`, as local wall time in its zone.
// Skip dates are not in the schedule data, so a skipped date can come back.
function nextLocalStart(schedule: CalendarSchedule, now: Date): { zone: string; wall: Date } {
  const config = schedule.schedule_config || {};
  let zone = config.timezone || 'America/New_York';
  try { localParts(now, zone); } catch { zone = 'America/New_York'; }
  const [y, m, d, h, min] = localParts(now, zone);
  const time = /^(\d{1,2}):(\d{2})$/.exec(config.time || '19:00');
  const hour = time ? Number(time[1]) : 19, minute = time ? Number(time[2]) : 0;
  const cursor = new Date(Date.UTC(y, m - 1, d, hour, minute));
  if (hour * 60 + minute <= h * 60 + min) cursor.setUTCDate(cursor.getUTCDate() + 1);
  const target = config.day_of_week ?? 0;
  while (true) {
    const nth = Math.ceil(cursor.getUTCDate() / 7);
    const last = new Date(cursor.getTime() + 7 * 86400000).getUTCMonth() !== cursor.getUTCMonth();
    if (schedule.schedule_type === 'daily' || (cursor.getUTCDay() === target && (schedule.schedule_type === 'weekly' || (config.week_of_month ?? [1]).some(w => w === nth || (w === 5 && last))))) break;
    cursor.setUTCDate(cursor.getUTCDate() + 1);
  }
  return { zone, wall: cursor };
}
export function nextScheduleEvent(schedule: CalendarSchedule, origin: string, location: string, now = new Date()): CalendarEvent | null {
  if (!recurrenceRule(schedule)) return null;
  const { zone, wall } = nextLocalStart(schedule, now);
  const start = zonedWallToUtc(wall, zone);
  return { uid: `schedule-${schedule.id}-${compact(start)}@${new URL(origin).host}`, title: schedule.name, description: schedule.description || '', location, url: `${origin}/scheduler/${schedule.id}`, start: start.toISOString() };
}
// ========== EVERY DATE OF A SCHEDULE ==========
export function scheduleCalendar(schedule: CalendarSchedule, origin: string, location: string, now = new Date()): string | null {
  const rule = recurrenceRule(schedule);
  if (!rule) return null;
  const { zone, wall: cursor } = nextLocalStart(schedule, now);
  const [y] = localParts(now, zone);
  const url = `${origin}/scheduler/${schedule.id}`;
  const event: CalendarEvent = { uid: `schedule-${schedule.id}@${new URL(origin).host}`, title: schedule.name, description: schedule.description || '', location, url, start: '' };
  const end = new Date(cursor.getTime() + CALENDAR_DURATION_MINUTES * 60000);
  return calendar([...timezoneLines(zone, y), 'BEGIN:VEVENT', ...eventFields(event), `DTSTART;TZID=${zone}:${localStamp(cursor)}`, `DTEND;TZID=${zone}:${localStamp(end)}`, `RRULE:${rule}`, 'END:VEVENT']);
}
