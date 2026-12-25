import { describe, expect, it } from 'vitest';
import { showNumber } from './textNumbers';

describe('showNumber', () => {
  it('writes a stored number the way people read one', () => {
    expect(showNumber('+12075550123')).toBe('(207) 555-0123');
  });
  it('leaves anything else alone', () => {
    expect(showNumber('207-555-0123')).toBe('207-555-0123');
    expect(showNumber(null)).toBe('');
  });
});
