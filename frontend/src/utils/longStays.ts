import { parseUtc } from './dateUtils';

// ========== LONG STAYS NOBODY ENDED ==========
// A station whose time on the net is unlikely because nobody recorded when it
// left (backend services/long_stays.py, which decides who is listed and why).
// Net control answers in the Close Net window or later from the net's page.
// These helpers turn what was typed into the answers the server takes.

export interface LongStay {
  check_in_ids: number[];
  started_at: string;
  ended_at: string;
  seconds: number;
  last_heard_at: string;
  last_heard_in: 'check_in' | 'chat';
  suggested_at: string;
  earliest_at: string;
  latest_at: string;
}

export interface LongStayPerson {
  callsign: string;
  name?: string | null;
  stays: LongStay[];
}

export interface LongStaysData {
  people: LongStayPerson[];
  started_at?: string | null;
  ended_at: string;
  earliest_end?: string | null;
  can_change_end: boolean;
  check_outs_after_end: number;
  already_answered: string[];
  long_stay_hours: number;
}

export interface LongStayAnswer {
  check_in_ids: number[];
  checked_out_at?: string;
  whole_time?: boolean;
}

/** What is typed for one stay. Neither is an answer yet when both are blank. */
export interface StayDraft {
  time: string; // a datetime-local value, "2026-12-19T16:40"
  whole: boolean;
}

export type StayDrafts = Record<string, StayDraft>;

export const EMPTY_DRAFT: StayDraft = { time: '', whole: false };

/** One stay's key: its first check-in, which no other stay has. */
export const stayKey = (stay: LongStay): string => String(stay.check_in_ids[0]);

const pad = (n: number) => String(n).padStart(2, '0');

/** A server time as a datetime-local value, in the viewer's zone or UTC. */
export const toTimeInput = (iso: string, preferUtc: boolean): string => {
  const d = parseUtc(iso);
  return preferUtc
    ? `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}T${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`
    : `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

/** A datetime-local value as an instant, or null when it is blank or unfinished. */
export const fromTimeInput = (value: string, preferUtc: boolean): Date | null => {
  if (!value) return null;
  const at = new Date(preferUtc ? `${value}Z` : value);
  return Number.isNaN(at.getTime()) ? null : at;
};

const MINUTE = 60000;

/** Whether a typed time can be this stay's check-out. To the minute, as typed. */
export const fitsStay = (at: Date, stay: LongStay): boolean =>
  at.getTime() > parseUtc(stay.earliest_at).getTime() - MINUTE && at.getTime() <= parseUtc(stay.latest_at).getTime();

/** What is wrong with a stay's typed time, or null. */
export const stayError = (draft: StayDraft | undefined, stay: LongStay, preferUtc: boolean): string | null => {
  if (!draft || draft.whole) return null;
  const at = fromTimeInput(draft.time, preferUtc);
  if (!at || fitsStay(at, stay)) return null;
  return at.getTime() < parseUtc(stay.earliest_at).getTime()
    ? `Has to be after ${stayTime(stay.earliest_at, preferUtc)}`
    : `Has to be before ${stayTime(stay.latest_at, preferUtc)}`;
};

/** The answers to send: every listed stay with a time or "whole time" given. */
export const buildAnswers = (people: LongStayPerson[], drafts: StayDrafts, preferUtc: boolean): LongStayAnswer[] =>
  people.flatMap((person) => person.stays).flatMap((stay): LongStayAnswer[] => {
    const draft = drafts[stayKey(stay)];
    if (!draft) return [];
    if (draft.whole) return [{ check_in_ids: stay.check_in_ids, whole_time: true }];
    const at = fromTimeInput(draft.time, preferUtc);
    return at ? [{ check_in_ids: stay.check_in_ids, checked_out_at: at.toISOString() }] : [];
  });

/**
 * One check-out time for everyone listed. A stay it can't belong to, such as
 * Sunday's when the time is on Saturday, keeps what it had.
 */
export const applyToEveryone = (
  people: LongStayPerson[], drafts: StayDrafts, value: string, preferUtc: boolean,
): StayDrafts => {
  const at = fromTimeInput(value, preferUtc);
  if (!at) return drafts;
  const next = { ...drafts };
  people.forEach((person) => person.stays.forEach((stay) => {
    if (fitsStay(at, stay)) next[stayKey(stay)] = { time: value, whole: false };
  }));
  return next;
};

/** "32h 30m" */
export const stayLength = (seconds: number): string => {
  const minutes = Math.floor(seconds / 60);
  return `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
};

/** "Sat, Dec 19, 4:40 PM EST" */
export const stayTime = (iso: string, preferUtc: boolean): string =>
  parseUtc(iso).toLocaleString('en-US', {
    weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short',
    ...(preferUtc ? { timeZone: 'UTC' } : {}),
  });

/** Every check-in id still waiting for an answer, for the "Not confirmed" mark. */
export const unconfirmedIds = (people: LongStayPerson[]): Set<number> =>
  new Set(people.flatMap((person) => person.stays).flatMap((stay) => stay.check_in_ids));
