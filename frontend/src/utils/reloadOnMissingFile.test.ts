import { describe, expect, it } from 'vitest';
import { mayReload } from './reloadOnMissingFile';

describe('mayReload', () => {
  it('reloads once, then not again for a minute', () => {
    const now = 1_800_000_000_000;
    expect(mayReload(null, now)).toBe(true);
    expect(mayReload(String(now - 5_000), now)).toBe(false);
    expect(mayReload(String(now - 61_000), now)).toBe(true);
  });
});
