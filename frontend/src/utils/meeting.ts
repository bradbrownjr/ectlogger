import type { MeetingPlace, Purpose } from '../services/teamTagBoards';
import { instant } from './tagBoard';

/** In the order of the backend's MeetingPurpose (app/schemas.py). */
export const purposeLabels: Record<Purpose, string> = {
  business_meeting: 'Business meeting', training: 'Training', exercise: 'Exercise',
  equipment_maintenance: 'Equipment maintenance', public_service: 'Public service', community_service: 'Community service',
  emergency: 'Emergency', skywarn: 'SKYWARN', other: 'Other',
};
export const purposes = Object.keys(purposeLabels) as Purpose[];

// ========== PLACE ==========
export interface PlaceFields {
  /** 'text', 'online' or a team location's id. */
  site: string;
  text: string;
}
/** An online meeting is stored as typed text: "Online (Zoom)". */
export function placeValue({ site, text }: PlaceFields): MeetingPlace {
  if (site === 'online') return { place_text: text.trim() ? `Online (${text.trim()})` : 'Online' };
  return site === 'text' ? { place_text: text.trim() } : { location_id: Number(site) };
}
/** A drill or activation may have had several places, so its own can be left blank. */
export const optionalPlace = (place: PlaceFields) => place.site === 'text' && !place.text.trim() ? null : placeValue(place);
export function placeFields(place: { location_id: number | null; place_text: string | null } | null | undefined,
  locations: { id: number }[]): PlaceFields {
  // A location archived since the last meeting can't be chosen again.
  if (place?.location_id && locations.some(item => item.id === place.location_id)) return { site: String(place.location_id), text: '' };
  const online = place?.place_text?.match(/^Online(?: \((.*)\))?$/);
  return online ? { site: 'online', text: online[1] ?? '' } : { site: 'text', text: place?.place_text ?? '' };
}

// ========== TIMES ==========
const wallTime = (value: string) => Date.parse(`${value}Z`);
function onDay(date: string, days: number, time: string) {
  return `${new Date(wallTime(`${date}T00:00`) + days * 86400000).toISOString().slice(0, 10)}T${time}`;
}
/** A meeting's start and end as typed. An end earlier in the day than the start is the next day. */
export function meetingWindow(date: string, start: string, end: string) {
  return { start: `${date}T${start}`, end: onDay(date, end < start ? 1 : 0, end) };
}
/** Whether a meeting typed in as past ends later than now. A time that doesn't exist is left for Save to report. */
export function notOver(window: { end: string } | undefined, zone: string, now = Date.now()) {
  if (!window) return false;
  try {
    return Date.parse(instant(window.end, zone) ?? '') > now;
  } catch {
    return false;
  }
}
/** The day somebody's own time falls on: during the meeting if it can be, else the nearest day to its start or end. */
export function personTime(time: string, window: { start: string; end: string }, side: 'start' | 'end', zone: string) {
  if (!time) return null;
  const days = [-1, 0, 1, 2].map(day => onDay(window.start.slice(0, 10), day, time));
  const during = days.find(value => value >= window.start && value <= window.end);
  const distance = (value: string) => Math.abs(wallTime(value) - wallTime(window[side]));
  return instant(during ?? days.reduce((best, value) => distance(value) < distance(best) ? value : best), zone);
}
