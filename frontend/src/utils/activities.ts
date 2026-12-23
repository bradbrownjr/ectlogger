import axios from 'axios';
import type { ActivityKind, Elsewhere, OpenActivity, Person } from '../services/teamTagBoards';

// The team page's Activities tab: meetings, work sessions, drills and activations. The live list of
// who is at one is its tag board (utils/tagBoard.ts).

// ========== KINDS ==========
/** In the order Start an activity offers them. Mirrors ActivityKind and MEETING_KINDS in app/schemas.py. */
export const kindLabels: Record<ActivityKind, string> = {
  meeting: 'Meeting', drill: 'Drill', activation: 'Activation', work_session: 'Work session',
};
export const activityKinds = Object.keys(kindLabels) as ActivityKind[];
/** One started before there were kinds has none. */
export const kindLabel = (kind: ActivityKind | null | undefined) => kind ? kindLabels[kind] : 'Activity';
/** Run as a meeting: a place of its own, a QR code, and everyone tagged out at the end. */
export const runsAsMeeting = (kind: ActivityKind) => kind === 'meeting' || kind === 'work_session';

// ========== ADDRESSES ==========
/** The list, or one activity when its number is known. The server spells links the same way (tag_boards.activity_url). */
export function activityPath(team: string | number | undefined, activity?: string | number | null) {
  return `/teams/${team}?tab=activities${/^[1-9]\d*$/.test(String(activity ?? '')) ? `&activity=${activity}` : ''}`;
}
/** What the address asks for. ?tab=board&board=12 is how links and printed QR codes were spelled before 2026-12-23. */
export function activityAddress(params: URLSearchParams) {
  const tab = params.get('tab');
  const id = params.get('activity') ?? params.get('board');
  return { onTab: tab === 'activities' || tab === 'board', id: id && /^[1-9]\d*$/.test(id) ? Number(id) : undefined };
}

// ========== HOW LONG IT HAS BEEN OPEN ==========
export function openFor(from: string, now = Date.now()) {
  const minutes = Math.max(0, Math.floor((now - Date.parse(from)) / 60000));
  const days = Math.floor(minutes / 1440);
  const hours = Math.floor(minutes / 60);
  if (days) return `Open ${days} ${days === 1 ? 'day' : 'days'}`;
  if (hours) return `Open ${hours} h${minutes % 60 ? ` ${minutes % 60} min` : ''}`;
  return minutes ? `Open ${minutes} min` : 'Just started';
}

// ========== QUESTIONS THE SERVER ASKS BACK ==========
function conflict(err: unknown): Record<string, unknown> | undefined {
  const detail = axios.isAxiosError(err) && err.response?.status === 409 && err.response.data?.detail;
  return detail && typeof detail === 'object' ? detail : undefined;
}
/** Open activities the person had not been shown when they tried to start another. */
export const openActivitiesIn = (err: unknown) => conflict(err)?.open_activities as OpenActivity[] | undefined;
/** Where somebody is still tagged in; null when they left there after being asked; undefined for any other error. */
export const elsewhereIn = (err: unknown) => conflict(err)?.elsewhere as Elsewhere | null | undefined;

/** Members with the name or callsign just typed for a guest. */
export const onRosterIn = (err: unknown) => conflict(err)?.on_roster as Person[] | undefined;

/** The question before one person's tag moves. person is left out when it is the viewer's own. */
export function moveQuestion(elsewhere: Elsewhere | null, kind: 'in' | 'en_route', person?: string) {
  const here = kind === 'in' ? 'tag in here' : 'report en route to this one';
  if (!elsewhere) return `${person ? `${person} is` : "You're"} no longer in at the other activity. ${here[0].toUpperCase()}${here.slice(1)}?`;
  const who = person ? `${person} is` : "You're";
  const state = elsewhere.state === 'en_route' ? 'still en route to' : elsewhere.state ? 'still in at' : 'still tagged in at';
  return `${who} ${state} ${elsewhere.activity ?? 'another activity'}. Tag out there and ${here}?`;
}
export function alreadyOpenQuestion(open: OpenActivity[]) {
  return open.length === 1 ? `${open[0].name} is already open. Go to it, or start another?`
    : 'These are already open. Go to one, or start another?';
}
