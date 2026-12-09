import { describe, expect, it } from 'vitest';
import { formatDate, parseUtc } from './dateUtils';

// The backend sends UTC with no zone from most columns and with "+00:00" from
// timezone-aware ones (the Teams tables). Both must read as the same instant.
describe('parseUtc', () => {
  it('reads a time with no zone as UTC', () => {
    expect(parseUtc('2026-12-08T20:57:31').toISOString()).toBe('2026-12-08T20:57:31.000Z');
  });

  it('keeps a time that already has a zone', () => {
    expect(parseUtc('2026-12-08T20:57:31Z').toISOString()).toBe('2026-12-08T20:57:31.000Z');
    expect(parseUtc('2026-12-08T20:57:31z').toISOString()).toBe('2026-12-08T20:57:31.000Z');
    expect(parseUtc('2026-12-08T20:57:31.353328+00:00').toISOString()).toBe('2026-12-08T20:57:31.353Z');
    expect(parseUtc('2026-12-08T15:57:31-05:00').toISOString()).toBe('2026-12-08T20:57:31.000Z');
  });
});

describe('formatDate', () => {
  it('formats a time sent with an offset', () => {
    expect(formatDate('2026-12-08T20:57:31.353328+00:00', true)).toBe('Dec 8, 2026');
  });
});
