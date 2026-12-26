import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AxiosError } from 'axios';

vi.mock('../services/api', () => ({ checkInApi: { create: vi.fn() } }));

// ========== A BROWSER'S STORAGE AND EVENTS ==========
const store: Record<string, string> = {};
const storage = new Proxy(store, {
  get: (target, key: string) => ({
    getItem: (k: string) => target[k] ?? null,
    setItem: (k: string, v: string) => { if (full) throw new Error('QuotaExceededError'); target[k] = v; },
    removeItem: (k: string) => { delete target[k]; },
  } as any)[key] ?? target[key],
});
let full = false;
const events: string[] = [];
vi.stubGlobal('localStorage', storage);
vi.stubGlobal('window', { dispatchEvent: (event: Event) => { events.push(event.type); return true; } });

import { checkInApi } from '../services/api';
import {
  isConnectionFailure, newEntryId, QUEUE_SEND_EVENT, queuedCheckIns, QueuedCheckIn, removeEntry, retryEntry,
  saveEntry, secondsWaited, sendOrQueue, sendSummary, sendWaiting, waitingCheckIns,
} from './checkInQueue';

const create = vi.mocked(checkInApi.create);
const target = { netId: 5, netName: 'Tuesday Net', userId: 7, paperLog: false };
const noConnection = () => new AxiosError('Network Error', 'ERR_NETWORK');
const answered = (status: number, detail?: string) =>
  new AxiosError('refused', 'ERR', undefined, undefined, { status, data: { detail } } as any);
const signIn = (id: number) => { store.token = `x.${btoa(JSON.stringify({ sub: String(id) }))}.y`; };

beforeEach(() => {
  Object.keys(store).forEach((key) => delete store[key]);
  events.length = 0;
  full = false;
  create.mockReset();
  signIn(7);
});

const queue = async (callsign: string, data = {}) => {
  create.mockRejectedValueOnce(noConnection());
  await sendOrQueue(target, { callsign, ...data });
};

describe('sendOrQueue', () => {
  it('sends straight away with a connection', async () => {
    create.mockResolvedValue({ data: { id: 1 } } as any);
    expect(await sendOrQueue(target, { callsign: 'W1AW' })).toEqual({ queued: false, checkIn: { id: 1 } });
    expect(create.mock.calls[0][1]).toEqual({ callsign: 'W1AW', client_id: expect.stringMatching(/^[0-9a-f-]{36}$/) });
    expect(queuedCheckIns(7)).toEqual([]);
  });

  it('keeps it, under the id it was already sent with, when the connection drops', async () => {
    await queue('W1AW');
    const [entry] = waitingCheckIns(7, 5);
    expect(entry.data.callsign).toBe('W1AW');
    expect(entry.id).toBe((create.mock.calls[0][1] as any).client_id);
  });

  it('waits behind entries that are still waiting', async () => {
    await queue('W1AW');
    expect(await sendOrQueue(target, { callsign: 'K1ABC' })).toEqual({ queued: true });
    expect(create).toHaveBeenCalledTimes(1);
    expect(waitingCheckIns(7).map((e) => e.data.callsign)).toEqual(['W1AW', 'K1ABC']);
    expect(events).toContain(QUEUE_SEND_EVENT);
  });

  it('passes on a refusal, keeping nothing', async () => {
    create.mockRejectedValue(answered(400, 'W1AW is already checked in'));
    await expect(sendOrQueue(target, { callsign: 'W1AW' })).rejects.toThrow('refused');
    expect(queuedCheckIns(7)).toEqual([]);
  });

  it('keeps the frequency in use when it was typed', async () => {
    create.mockRejectedValue(noConnection());
    await sendOrQueue({ ...target, frequencyId: 3 }, { callsign: 'W1AW', available_frequency_ids: [] });
    await sendOrQueue({ ...target, frequencyId: 3 }, { callsign: 'K1ABC', frequency_id: 4, available_frequency_ids: [4] });
    await sendOrQueue({ ...target, frequencyId: 3 }, { callsign: 'N1XYZ', status: 'in_person' });
    expect(waitingCheckIns(7).map((e) => [e.data.frequency_id, e.data.available_frequency_ids]))
      .toEqual([[3, [3]], [4, [4]], [undefined, undefined]]);
  });

  it('fails as before when the device has no room', async () => {
    create.mockRejectedValue(noConnection());
    full = true;
    await expect(sendOrQueue(target, { callsign: 'W1AW' })).rejects.toThrow('Network Error');
  });
});

describe('sendWaiting', () => {
  it('sends in order, with how long each waited, and clears them', async () => {
    await queue('W1AW');
    await queue('K1ABC'); // queued behind the first
    create.mockReset();
    create.mockResolvedValue({ data: { id: 1, differences: [] } } as any);
    const result = await sendWaiting(7);
    expect(create.mock.calls.map((c) => (c[1] as any).callsign)).toEqual(['W1AW', 'K1ABC']);
    expect((create.mock.calls[0][1] as any).queued_seconds).toBeGreaterThanOrEqual(0);
    expect(create.mock.calls[0][2]).toMatchObject({ background: true });
    expect(result.sent).toHaveLength(2);
    expect(queuedCheckIns(7)).toEqual([]);
  });

  it('stops at the first one with no connection and keeps the rest', async () => {
    await queue('W1AW');
    await queue('K1ABC');
    create.mockReset();
    create.mockRejectedValue(noConnection());
    await sendWaiting(7);
    expect(create).toHaveBeenCalledTimes(1);
    expect(waitingCheckIns(7)).toHaveLength(2);
  });

  it.each([401, 429, 502, 503, 504])('waits again after a %i', async (status) => {
    await queue('W1AW');
    create.mockRejectedValue(answered(status));
    await sendWaiting(7);
    expect(waitingCheckIns(7)).toHaveLength(1);
  });

  it('puts a refused one aside with the reason and goes on', async () => {
    await queue('W1AW');
    await queue('K1ABC');
    create.mockReset();
    create.mockRejectedValueOnce(answered(400, 'This net has closed.')).mockResolvedValue({ data: { id: 2 } } as any);
    const result = await sendWaiting(7);
    const [refused] = queuedCheckIns(7);
    expect([refused.data.callsign, refused.state, refused.reason]).toEqual(['W1AW', 'refused', 'This net has closed.']);
    expect(sendSummary(result)).toBe('1 check-in sent. 1 check-in to review on Tuesday Net.');
    // Not sent again until somebody asks
    create.mockClear();
    await sendWaiting(7);
    expect(create).not.toHaveBeenCalled();
    retryEntry(refused);
    expect(waitingCheckIns(7)).toHaveLength(1);
  });

  it('keeps what differed for a look', async () => {
    await queue('W1AW');
    const differences = [{ field: 'name', logged: 'Robert', entered: 'Bob' }];
    create.mockResolvedValue({ data: { id: 1, merged: true, differences } } as any);
    await sendWaiting(7);
    expect(queuedCheckIns(7)[0]).toMatchObject({ state: 'differs', differences });
    removeEntry(queuedCheckIns(7)[0].id);
    expect(queuedCheckIns(7)).toEqual([]);
  });

  it("never sends or shows another account's", async () => {
    await queue('W1AW');
    create.mockClear();
    expect(queuedCheckIns(8)).toEqual([]);
    signIn(8);
    await sendWaiting(8);
    await sendWaiting(7); // a window still showing the first account
    expect(create).not.toHaveBeenCalled();
    signIn(7);
    expect(waitingCheckIns(7)).toHaveLength(1);
  });

  it('gives no age for a paper log, whose time is written on it', async () => {
    create.mockRejectedValueOnce(noConnection());
    await sendOrQueue({ ...target, paperLog: true }, { callsign: 'W1AW' });
    create.mockResolvedValue({ data: { id: 1 } } as any);
    await sendWaiting(7);
    expect(create.mock.calls[1][1]).not.toHaveProperty('queued_seconds');
  });
});

describe('secondsWaited', () => {
  const entry = { enteredAt: 1_000_000, page: 50, pageAt: 2_000 } as QueuedCheckIn;
  it('goes by the clock', () => expect(secondsWaited(entry, 1_600_000, 99, 0)).toBe(600));
  it('counts time asleep, which the page clock may not', () => expect(secondsWaited(entry, 1_600_000, 50, 5_000)).toBe(600));
  it('is right on the same page after the clock is set back', () => expect(secondsWaited(entry, 400_000, 50, 302_000)).toBe(300));
  it('is never negative', () => expect(secondsWaited(entry, 400_000, 99, 0)).toBe(0));
});

it('makes ids without https', () => {
  const uuid = crypto.randomUUID;
  (crypto as any).randomUUID = undefined;
  try { expect(newEntryId()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/); } finally { (crypto as any).randomUUID = uuid; }
});

it('tells no connection from a refusal or a bug', () => {
  expect(isConnectionFailure(noConnection())).toBe(true);
  expect(isConnectionFailure(answered(400))).toBe(false);
  expect(isConnectionFailure(answered(500))).toBe(false);
  expect(isConnectionFailure(new TypeError('x'))).toBe(false);
});

it('skips an entry it cannot read', () => {
  saveEntry({ id: 'a', userId: 7, netId: 5, enteredAt: 1, state: 'waiting', data: {} } as any);
  store.checkInQueue_bad = 'null';
  expect(queuedCheckIns(7)).toHaveLength(1);
});
