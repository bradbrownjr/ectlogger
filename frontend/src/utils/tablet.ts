import type { TabletPerson } from '../services/tablet';

// What the sign-in tablet says and reads, kept apart from its screens
// (pages/Tablet.tsx) so it can be tested without a browser.

export const TABLET_PATH = '/tablet';
export const isTabletPath = (pathname: string) => pathname.replace(/\/+$/, '') === TABLET_PATH;

/** The pairing code in an address's fragment, or ''. */
export function codeFromHash(hash: string) {
  const code = hash.replace(/^#/, '');
  return /^[A-Za-z0-9]{5}-?[A-Za-z0-9]{5}$/.test(code) ? code.toUpperCase() : '';
}

/** The server searches from two letters or digits (tag_devices.SEARCH_MIN). */
export const searchable = (text: string) => (text.match(/[\p{L}\p{N}]/gu)?.length ?? 0) >= 2;

export const personName = (person: Pick<TabletPerson, 'name' | 'callsign'>) =>
  [person.name, person.callsign].filter(Boolean).join(', ') || 'this person';

export const tagQuestion = (person: Pick<TabletPerson, 'name' | 'callsign' | 'action'>) =>
  `Tag ${person.action} ${personName(person)}?`;

export const tagDone = (person: Pick<TabletPerson, 'name' | 'callsign' | 'action'>) =>
  `${person.name || person.callsign || 'You'} tagged ${person.action}`;

export const noMatch = (keeper: string | null) =>
  `No match. See ${keeper ? `${keeper}, who is` : 'whoever is'} running the meeting.`;

export interface Failure {
  /** The key no longer works: forget it and pair again. */
  unpaired: boolean;
  /** No answer from the server. */
  offline: boolean;
  message: string;
}

/** What a failed request means here. Takes an axios error. */
export function tabletFailure(error: unknown): Failure {
  const response = (error as { response?: { status: number; data?: { detail?: unknown } } } | null)?.response;
  // No response, or a proxy answering for a server that is down.
  if (!response || response.status >= 500) return { unpaired: false, offline: true, message: 'No connection. Trying again…' };
  if (response.status === 401) return { unpaired: true, offline: false, message: 'This tablet is no longer paired. Pair it again to use it.' };
  if (response.status === 429) return { unpaired: false, offline: false, message: 'Too many tries. Wait a minute, then try again.' };
  const detail = response.data?.detail;
  return { unpaired: false, offline: false, message: typeof detail === 'string' ? detail : 'That did not work. Try again.' };
}
