import axios from 'axios';
import { BACKEND_ORIGIN } from './api';
import { STORAGE_KEYS } from '../utils/localStorageKeys';

// The sign-in tablet's own client. It must never use the shared one in
// api.ts: that sends the browser's sign-in token and answers a 401 by opening
// the sign-in page. This one sends the tablet's key, in its own header, to
// /api/tablet and nowhere else (backend/app/routers/tablet.py).
const client = axios.create({ baseURL: `${BACKEND_ORIGIN}/api/tablet`, timeout: 15000 });

export interface TabletMeeting {
  name: string;
  place: string | null;
  code_image: string;
  /** False while the team keeps its directory from members: only the QR code shows. */
  search: boolean;
}
export interface TabletState {
  team: string;
  device: string;
  meeting: TabletMeeting | null;
  /** Several are open and nobody has said which one this tablet is for. */
  choose: boolean;
}
export interface TabletPerson {
  /** Good for one tap, at this tablet. */
  person: string;
  name: string | null;
  callsign: string | null;
  action: 'in' | 'out';
}
export interface TabletPeople {
  people: TabletPerson[];
  more: boolean;
  keeper_callsign: string | null;
}

const withKey = (key: string) => ({ headers: { 'X-Tag-Device-Key': key } });

export const tablet = {
  pair: (code: string) => client.post<{ key: string }>('/pair', { code }).then(({ data }) => data.key),
  state: (key: string) => client.get<TabletState>('', withKey(key)).then(({ data }) => data),
  search: (key: string, text: string, signal: AbortSignal) =>
    client.post<TabletPeople>('/search', { text }, { ...withKey(key), signal }).then(({ data }) => data),
  tag: (key: string, person: string) =>
    client.post<Omit<TabletPerson, 'person'>>('/tag', { person }, withKey(key)).then(({ data }) => data),
  /** The site's colors, which every visitor can read. */
  theme: () => axios.get(`${BACKEND_ORIGIN}/api/settings/theme`, { timeout: 15000 }).then(({ data }) => data ?? {}),
};

// ========== WHAT THE BROWSER KEEPS ==========
export const tabletKey = {
  read: () => localStorage.getItem(STORAGE_KEYS.TABLET_KEY),
  save: (key: string) => localStorage.setItem(STORAGE_KEYS.TABLET_KEY, key),
  forget: () => localStorage.removeItem(STORAGE_KEYS.TABLET_KEY),
};

export const someoneSignedIn = () => localStorage.getItem(STORAGE_KEYS.TOKEN) !== null;
/** Everything AuthContext.logout and the shared client's 401 handling clear. */
export function signOutHere() {
  for (const key of [STORAGE_KEYS.TOKEN, 'user', STORAGE_KEYS.ADMIN_SIMULATE_USER]) localStorage.removeItem(key);
}
