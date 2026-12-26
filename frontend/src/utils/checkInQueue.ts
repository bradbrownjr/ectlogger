import axios from 'axios';
import { checkInApi } from '../services/api';
import { getErrorMessage } from './apiErrors';

// ========== CHECK-INS WAITING FOR A CONNECTION ==========
// A check-in that can't reach the server waits here, on the device, and is
// sent when the connection returns (components/CheckInQueueSender.tsx). The
// server places it in the log when it was typed, and joins it to a check-in
// somebody else logged meanwhile (backend services/queued_check_ins.py).
//
// Each entry has its own localStorage key, so two windows never overwrite
// each other's, and it survives a reload or a closed tab. Every check-in
// carries an id made here, so one sent twice is logged once.

export const QUEUE_PREFIX = 'checkInQueue_';
// The list changed, in this window (another window's changes arrive as
// 'storage' events).
export const QUEUE_CHANGED_EVENT = 'checkInQueueChanged';
// Try to send now.
export const QUEUE_SEND_EVENT = 'checkInQueueSend';
// Entries reached the log; detail: { netIds }.
export const QUEUE_SENT_EVENT = 'checkInQueueSent';

// Long enough for a slow mobile link. Past it the entry waits here instead;
// if the server did get it, sending it again returns the same check-in.
export const SEND_TIMEOUT_MS = 10000;

export interface CheckInDifference { field: string; logged: string; entered: string }

export interface QueuedCheckIn {
  id: string;
  netId: number;
  netName: string;
  // Only this account may see and send it: computers get shared.
  userId: number;
  data: Record<string, any>;
  enteredAt: number;
  // Entered on the page's own running clock, see secondsWaited.
  page: number;
  pageAt: number;
  // For a log being finished after its net closed: the time comes from the
  // paper log, not from when it was typed.
  paperLog: boolean;
  // refused: the server said no, and why. differs: the station was already
  // logged, with other details.
  state: 'waiting' | 'refused' | 'differs';
  reason?: string;
  differences?: CheckInDifference[];
}

export interface QueueTarget {
  netId: number;
  netName: string;
  userId: number;
  paperLog: boolean;
  // The frequency the server would log it on now (create_check_in's default);
  // by the time it is sent, net control may be on another.
  frequencyId?: number | null;
}

// crypto.randomUUID needs https; a club's server on its own network may not have it.
export const newEntryId = (): string => {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  const hex = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
};

// ========== STORAGE ==========
const changed = () => window.dispatchEvent(new CustomEvent(QUEUE_CHANGED_EVENT));

export const saveEntry = (entry: QueuedCheckIn): void => {
  localStorage.setItem(QUEUE_PREFIX + entry.id, JSON.stringify(entry));
  changed();
};

export const removeEntry = (id: string): void => {
  localStorage.removeItem(QUEUE_PREFIX + id);
  changed();
};

/** This account's entries, in the order they were typed. */
export const queuedCheckIns = (userId: number | undefined, netId?: number): QueuedCheckIn[] => {
  if (userId == null) return [];
  const entries: QueuedCheckIn[] = [];
  try {
    for (const key of Object.keys(localStorage)) {
      if (!key.startsWith(QUEUE_PREFIX)) continue;
      const entry = JSON.parse(localStorage.getItem(key) || 'null');
      if (entry?.userId === userId && (netId === undefined || entry.netId === netId)) entries.push(entry);
    }
  } catch (error) {
    console.error('Could not read the check-ins waiting on this device:', error);
  }
  return entries.sort((a, b) => a.enteredAt - b.enteredAt);
};

export const waitingCheckIns = (userId: number | undefined, netId?: number): QueuedCheckIn[] =>
  queuedCheckIns(userId, netId).filter((entry) => entry.state === 'waiting');

// ========== HOW LONG AGO ==========
/** Seconds since the entry was typed. The device's clock can be set back
 * while it waits (a laptop finding the time once it is online), so on the
 * same page the page's own clock, which only runs forward, is a floor. */
export const secondsWaited = (entry: QueuedCheckIn, now = Date.now(), page = performance.timeOrigin, pageNow = performance.now()): number => {
  const byClock = now - entry.enteredAt;
  const byPage = entry.page === page ? pageNow - entry.pageAt : 0;
  return Math.max(byClock, byPage, 0) / 1000;
};

/** The server couldn't be reached, as opposed to it saying no. 502 to 504
 * come from the proxy while the server restarts. */
export const isConnectionFailure = (error: unknown): boolean =>
  axios.isAxiosError(error) && (!error.response || [502, 503, 504].includes(error.response.status));

// ========== LOGGING A CHECK-IN ==========
let lastEnteredAt = 0;

/** Send a check-in, or keep it on the device when the server can't be
 * reached. Throws when the server refuses it, as a plain request does.
 * Behind entries still waiting for this net it waits its turn. */
export const sendOrQueue = async (
  target: QueueTarget, data: Record<string, any>,
): Promise<{ queued: false; checkIn: any } | { queued: true }> => {
  const { netId, netName, userId, paperLog, frequencyId } = target;
  const id = newEntryId();
  // Never two at the same millisecond, so the order is always known
  const enteredAt = lastEnteredAt = Math.max(Date.now(), lastEnteredAt + 1);
  const pageAt = performance.now();
  let failure: unknown = null;
  if (waitingCheckIns(userId, netId).length === 0) {
    try {
      const response = await checkInApi.create(netId, { ...data, client_id: id }, { timeout: SEND_TIMEOUT_MS });
      return { queued: false, checkIn: response.data };
    } catch (error) {
      if (!isConnectionFailure(error)) throw error;
      failure = error;
    }
  }
  const onFrequency = data.frequency_id == null && frequencyId != null && data.status !== 'in_person'
    ? {
      frequency_id: frequencyId,
      available_frequency_ids: data.available_frequency_ids?.length ? data.available_frequency_ids : [frequencyId],
    }
    : {};
  try {
    saveEntry({
      id, netId, netName, userId, enteredAt, page: performance.timeOrigin, pageAt, paperLog,
      data: { ...data, ...onFrequency }, state: 'waiting',
    });
  } catch (error) {
    // No room, or storage is turned off: the form keeps what was typed
    throw failure ?? error;
  }
  if (!failure) window.dispatchEvent(new CustomEvent(QUEUE_SEND_EVENT));
  return { queued: true };
};

// ========== SENDING WHAT WAITS ==========
// The account signed in now, from its token: another window may have signed
// in as somebody else since this page loaded.
const signedInAs = (): number | null => {
  try {
    const payload = (localStorage.getItem('token') || '').split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    return Number(JSON.parse(atob(payload)).sub);
  } catch {
    return null;
  }
};

export interface SendResult { sent: QueuedCheckIn[]; review: QueuedCheckIn[] }

/** Send this account's waiting entries in order, stopping when the server
 * can't be reached. */
export const sendWaiting = async (userId: number): Promise<SendResult> => {
  const result: SendResult = { sent: [], review: [] };
  // Read again each time: one may be typed or discarded while this runs.
  // Every pass takes its entry off the waiting list, or stops.
  for (;;) {
    const [entry] = waitingCheckIns(userId);
    if (!entry || signedInAs() !== userId) break;
    try {
      const { data } = await checkInApi.create(entry.netId, {
        ...entry.data, client_id: entry.id,
        ...(entry.paperLog ? {} : { queued_seconds: secondsWaited(entry) }),
      }, { timeout: SEND_TIMEOUT_MS, background: true });
      if (data.differences?.length) {
        const differs: QueuedCheckIn = { ...entry, state: 'differs', differences: data.differences };
        saveEntry(differs);
        result.review.push(differs);
      } else {
        removeEntry(entry.id);
      }
      result.sent.push(entry);
    } catch (error: any) {
      // Signed out and "too many requests" are for later, like no connection
      if (isConnectionFailure(error) || [401, 429].includes(error?.response?.status)) break;
      const refused: QueuedCheckIn = {
        ...entry, state: 'refused', reason: getErrorMessage(error, 'The server had a problem with it.'),
      };
      saveEntry(refused);
      result.review.push(refused);
    }
  }
  return result;
};

export const retryEntry = (entry: QueuedCheckIn): void => {
  saveEntry({ ...entry, state: 'waiting', reason: undefined });
  window.dispatchEvent(new CustomEvent(QUEUE_SEND_EVENT));
};

const plural = (n: number) => `${n} check-in${n === 1 ? '' : 's'}`;

/** What to tell the operator after a round of sending, or '' for nothing. */
export const sendSummary = ({ sent, review }: SendResult): string => {
  const parts: string[] = [];
  if (sent.length) parts.push(`${plural(sent.length)} sent.`);
  if (review.length) {
    const nets = [...new Set(review.map((entry) => entry.netName))].join(', ');
    parts.push(`${plural(review.length)} to review on ${nets}.`);
  }
  return parts.join(' ');
};
