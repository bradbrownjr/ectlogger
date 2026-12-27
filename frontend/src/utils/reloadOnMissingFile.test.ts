import { afterEach, describe, expect, it, vi } from 'vitest';
import { isNewRelease, mayReload } from './reloadOnMissingFile';

describe('mayReload', () => {
  it('reloads once, then not again for a minute', () => {
    const now = 1_800_000_000_000;
    expect(mayReload(null, now)).toBe(true);
    expect(mayReload(String(now - 5_000), now)).toBe(false);
    expect(mayReload(String(now - 61_000), now)).toBe(true);
  });
});

describe('isNewRelease', () => {
  afterEach(() => vi.unstubAllGlobals());
  const answer = (fetched: () => Promise<unknown>) => vi.stubGlobal('fetch', vi.fn(fetched));

  it('is true only when the server is on another build', async () => {
    answer(async () => new Response('{"buildId":"new"}'));
    expect(await isNewRelease('old')).toBe(true);
    expect(await isNewRelease('new')).toBe(false);
  });

  it('is false with no connection, so a dropped connection never reloads a net', async () => {
    answer(async () => { throw new TypeError('Failed to fetch'); });
    expect(await isNewRelease('old')).toBe(false);
  });

  it('is false when the server sends the app page instead of the file', async () => {
    answer(async () => new Response('<!doctype html>'));
    expect(await isNewRelease('old')).toBe(false);
  });
});
